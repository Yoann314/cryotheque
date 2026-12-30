"""Verrou, sauvegardes, publication des classeurs, journal et reprise."""

import csv
import hashlib
import io
import json
import os
import re
import shutil
import socket
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from modeles.generateur.ecriture import ENTETE_JOURNAL
from modeles.generateur.texte_securise import lire_csv, proteger_csv

from . import attente, avancement, etats_avant as etats
from .erreurs import Erreur
from .fichiers import copie, ensemble, lire_octets, nom_portable, octets_sains, retenir_octets
from .lecture import empreinte, empreinte_fichier

NOM_VERROU = "Cryotheque.verrou"
NOM_JOURNAL_OPERATION = re.compile(r"[0-9]{20}-[0-9a-f]{64}\.csv")


# --- Fichiers tenus un instant par Windows ----------------------------------------

def insister(action, delai=5.0):
    """Exécute une action sur un fichier ; sous Windows, recommence tant qu'un autre programme le tient.

    L'antivirus ou l'indexation ouvrent souvent un fichier qui vient d'être écrit : Windows refuse alors
    quelques instants de le remplacer (codes 5 et 32). Ailleurs, un refus est définitif et remonte aussitôt.
    """
    fin, pause = time.monotonic() + delai, 0.01
    while True:
        try:
            return action()
        except PermissionError as e:
            if getattr(e, "winerror", None) not in (5, 32) or time.monotonic() >= fin:
                raise
        time.sleep(pause)
        pause = min(pause * 2, 0.25)


def remplacer(source, cible):
    insister(lambda: os.replace(source, cible))


# --- Excel et LibreOffice -------------------------------------------------------

def marques_excel(chemins):
    """Fichiers témoins montrant qu'un classeur est ouvert dans un tableur."""
    def temoins(dossier):
        try:
            noms = os.listdir(dossier)
        except OSError:
            return set()
        return {unicodedata.normalize("NFC", n) for n in noms if n.startswith(("~$", ".~lock."))}
    dossiers = list({c.parent for c in chemins.values()})
    par_dossier, trouvees = dict(zip(dossiers, ensemble(temoins, dossiers))), set()
    for chemin in chemins.values():
        nom = unicodedata.normalize("NFC", chemin.name)
        trouvees |= {f"~${nom}", f"~${nom[2:]}", f".~lock.{nom}#"} & par_dossier[chemin.parent]
    return sorted(trouvees)


def _tenu(chemin):
    """Sous Windows, un classeur ouvert dans Excel refuse l'écriture même quand son témoin n'est pas visible."""
    if os.name != "nt":
        return False
    try:
        with insister(lambda: open(chemin, "r+b"), delai=1.0):
            return False
    except FileNotFoundError:
        return False
    except PermissionError:
        return True


def exiger_excel_ferme(chemins):
    marques = marques_excel(chemins) or sorted(c.name for c in chemins.values() if _tenu(c))
    if marques:
        raise Erreur("EXCEL_OUVERT", "Un classeur est ouvert dans Excel ou LibreOffice "
                     f"({', '.join(marques)}). Fermez-le puis recommencez.", marques)


# --- Verrou ---------------------------------------------------------------------

def lire_verrou(dossier):
    try:
        with open(Path(dossier) / NOM_VERROU, encoding="utf-8") as f:
            v = json.loads(f.read())
            v["age_minutes"] = int((datetime.now().timestamp() - os.fstat(f.fileno()).st_mtime) // 60)
    except FileNotFoundError:
        return None
    except (ValueError, OSError):
        v = dict(auteur="inconnu", poste="inconnu", heure="?", session="", age_minutes=0)
    return v


def _machine():
    """Empreinte de cet ordinateur : deux postes peuvent porter le même nom."""
    return hashlib.sha256(f"{socket.gethostname()}\0{uuid.getnode()}".encode("utf-8")).hexdigest()[:16]


def _en_marche(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:    # il existe, mais appartient à quelqu'un d'autre
            pass
        return True
    import ctypes    # sous Windows, os.kill(pid, 0) enverrait Ctrl + C au programme
    noyau = ctypes.WinDLL("kernel32", use_last_error=True)
    noyau.OpenProcess.restype = ctypes.c_void_p
    poignee = noyau.OpenProcess(0x1000, False, pid)
    if not poignee:
        return ctypes.get_last_error() != 87    # 87 : ce numéro n'existe pas
    etat = ctypes.c_ulong()
    lu = noyau.GetExitCodeProcess(ctypes.c_void_p(poignee), ctypes.byref(etat))
    noyau.CloseHandle(ctypes.c_void_p(poignee))
    return not lu or etat.value == 259


def verrou_abandonne(v, delai_minutes):
    """Verrou trop vieux, ou posé sur cet ordinateur par un programme qui ne tourne plus."""
    if v["age_minutes"] >= delai_minutes:
        return True
    pid = v.get("pid")
    return isinstance(pid, int) and pid > 0 and v.get("machine") == _machine() and not _en_marche(pid)


DEMANDE = "demande"                     # dans historique/gestes : quelqu'un attend que le poste qui tient la main la rende
PATIENCE_GESTES = 90                    # s ; un poste qui a des gestes en attente rend la main bien avant


def _demande(dossier):
    return Path(dossier) / "historique" / "gestes" / DEMANDE


def demander_la_main(dossier):
    """Dit au poste qui garde le verrou pour des gestes en attente qu'un collègue veut écrire."""
    try:
        _demande(dossier).touch()
    except OSError:
        pass            # il la rendra de lui-même, un peu plus tard


def main_demandee(dossier):
    return _demande(dossier).exists()


def oublier_la_demande(dossier):
    _demande(dossier).unlink(missing_ok=True)


def garde_pour_des_gestes(dossier):
    """Nom de la personne dont le poste garde le verrou d'un geste à l'autre et va le rendre ; None sinon."""
    v = lire_verrou(dossier)
    if not v or not v.get("gestes") or verrou_abandonne(v, 15) or v.get("machine") == _machine() and v.get("pid") == os.getpid():
        return None
    return v.get("auteur") or "inconnu"


class Verrou:
    """Un seul écrivain à la fois dans un dossier d'inventaire. reprendre : passe outre un verrou abandonné.
    gestes : gardé d'un geste à l'autre par ce poste (voir gestes.py), qui le rend dès qu'on le lui demande."""

    def __init__(self, dossier, auteur, delai_minutes=15, reprendre=False, gestes=False, patience=PATIENCE_GESTES):
        self.gestes, self.patience = gestes, patience
        self.chemin = Path(dossier) / NOM_VERROU
        self.dossier, self.auteur = Path(dossier), auteur
        self.delai, self.reprendre = delai_minutes, reprendre
        self.session = uuid.uuid4().hex

    def __enter__(self):
        if not self.gestes:
            attente.vider(self.dossier)     # ce programme a peut-être lui-même des gestes à écrire d'abord
        contenu = json.dumps(dict(auteur=self.auteur, poste=socket.gethostname(), session=self.session,
                                  machine=_machine(), pid=os.getpid(), **({"gestes": True} if self.gestes else {}),
                                  heure=datetime.now().isoformat(timespec="seconds")), ensure_ascii=False)
        fin, essais = time.monotonic() + self.patience, 2
        while essais:
            essais -= 1
            try:
                fd = os.open(self.chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                v = lire_verrou(self.dossier)
                if v is None:
                    continue
                ancien = verrou_abandonne(v, self.delai)
                if ancien and self.reprendre:
                    if (lire_verrou(self.dossier) or v).get("session") != v.get("session"):
                        continue    # un autre programme vient de le reprendre
                    repris = self.chemin.with_name(f"{NOM_VERROU}.{self.session}.tmp")
                    remplacer(self.chemin, repris)
                    insister(lambda: repris.unlink(missing_ok=True))
                    continue
                if v.get("gestes") and not ancien and time.monotonic() < fin:
                    demander_la_main(self.dossier)      # il attend d'autres gestes : il la rend dès qu'on la lui demande
                    time.sleep(0.5)
                    essais = 2
                    continue
                conseil = " Il semble abandonné : ajoutez --reprendre-verrou." if ancien else ""
                raise Erreur("VERROUILLE", f"Inventaire en cours de modification par {v['auteur']} "
                             f"({v['poste']}, depuis {v['heure']}).{conseil}")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(contenu)
            return self
        raise Erreur("VERROUILLE", "Impossible de prendre le verrou.")

    def verifier(self):
        v = lire_verrou(self.dossier)
        if not v or v.get("session") != self.session:
            raise Erreur("VERROUILLE", "Le verrou a été repris par quelqu'un d'autre.")

    def prolonger(self):
        """Toujours à nous ? Il ne passera pas pour abandonné, même gardé longtemps."""
        self.verifier()
        os.utime(self.chemin)

    def __exit__(self, *exc):
        v = lire_verrou(self.dossier)
        if v and v.get("session") == self.session:
            insister(lambda: self.chemin.unlink(missing_ok=True))
        return False


# --- Journal --------------------------------------------------------------------

_lecture_journal = threading.Lock()     # deux lectures en même temps (ouverture, première action) n'en font qu'une
_journaux = {}          # fichier → (repère ou octets, lignes) ; un fichier d'opération, une fois écrit, ne change plus
DEDUITS_JOURNAL = ("auteur_saisie", "validateur", "fuseau")    # calculés à la lecture, jamais écrits
JOURNAL_REGROUPE = 24   # au-delà, les fichiers d'opération sont réunis dans journal.csv


def _lire_journal_csv(contenu):
    lignes = [{k: lire_csv(v) for k, v in ligne.items()}
              for ligne in csv.DictReader(io.StringIO(contenu.decode("utf-8-sig"), newline=""), delimiter=";")]
    for ligne in lignes:
        # Le nom enregistré désigne l’auteur déclaré de l’opération de synchronisation.
        excel = ligne.get("origine") == "Excel"
        ligne["auteur_saisie"] = "" if excel else ligne.get("auteur", "")
        ligne["validateur"] = ligne.get("auteur", "") if excel else ""
        try:
            instant = datetime.fromisoformat(ligne.get("date", ""))
            ligne["fuseau"] = instant.isoformat(timespec="seconds")[-6:] if instant.utcoffset() is not None else ""
        except ValueError:
            ligne["fuseau"] = ""
    return lignes


def _operations_ecrites(dossier):
    """Noms des journaux d'opération, du plus ancien au plus récent."""
    operations = Path(dossier) / "historique" / "journal-operations"
    if operations.is_symlink():
        raise Erreur("FICHIERS_INVALIDES", "Le dossier du journal ne doit pas être un lien symbolique.")
    try:
        with os.scandir(operations) as entrees:
            trouvees = [e for e in entrees if NOM_JOURNAL_OPERATION.fullmatch(e.name)]
            if any(e.is_symlink() for e in trouvees):
                raise Erreur("FICHIERS_INVALIDES", "Un journal d'opération est un lien symbolique.")
    except (FileNotFoundError, NotADirectoryError):
        return []
    return sorted(e.name for e in trouvees)


def _ancien_journal(dossier):
    chemin = Path(dossier) / "historique" / "journal.csv"
    try:
        marque, contenu = lire_octets(chemin)
    except FileNotFoundError:
        return []
    connu = _journaux.get(str(chemin))
    if not connu or connu[0] != marque:
        connu = _journaux[str(chemin)] = (marque, _lire_journal_csv(contenu))
    return connu[1]


def lire_journal(dossier):
    operations = Path(dossier) / "historique" / "journal-operations"
    with _lecture_journal:
        chemins = [operations / nom for nom in _operations_ecrites(dossier)]
        inconnus = [c for c in chemins if str(c) not in _journaux]
        for chemin, contenu in zip(inconnus, ensemble(_octets_ou_rien, inconnus)):
            if contenu is not None:         # sinon il vient d'être réuni à journal.csv, qui se lit après
                _journaux[str(chemin)] = (contenu, _lire_journal_csv(contenu))
        lues = [_journaux[str(c)][1] for c in chemins if str(c) in _journaux]
    lignes = [dict(l) for l in _ancien_journal(dossier)]
    # Une réunion interrompue laisse des lignes aux deux endroits : elles ne comptent qu'une fois.
    deja = {(l.get("operation"), l.get("effet")) for l in lignes}
    for operation in lues:
        lignes.extend(dict(l) for l in operation if (l.get("operation"), l.get("effet")) not in deja)
    return lignes


def _octets_ou_rien(chemin):
    try:
        return chemin.read_bytes()
    except FileNotFoundError:
        return None


def ajouter_journal(dossier, lignes, nouvelle=False, ensemble_de=None):
    """Publie un fichier par opération sous le verrou de publication. Les reprises sont idempotentes.
    nouvelle : ces opérations viennent d'être créées, inutile de chercher si elles sont déjà écrites.
    ensemble_de : opération sous le nom de laquelle toutes ces lignes, de plusieurs gestes, vont dans un seul fichier."""
    groupes = {}
    for ligne in lignes:
        groupes.setdefault(ensemble_de or ligne["operation"], []).append(ligne)
    if not groupes:
        return
    operations = Path(dossier) / "historique" / "journal-operations"
    noms = _operations_ecrites(dossier)
    deja = set() if nouvelle else {(l.get("operation"), str(l.get("effet"))) for l in _ancien_journal(dossier)}
    dernier = max((int(n[:20]) for n in noms), default=0)
    for operation, effets in groupes.items():
        effets = [l for l in effets if (l["operation"], str(l["effet"])) not in deja]
        if not effets:
            continue
        empreinte_operation = hashlib.sha256(str(operation).encode("utf-8")).hexdigest()
        existants = [operations / n for n in noms if n.endswith(f"-{empreinte_operation}.csv")]
        if len(existants) > 1:
            raise Erreur("REPRISE_REQUISE", "Plusieurs journaux portent la même opération.")
        dernier = max(time.time_ns(), dernier + 1)
        chemin = existants[0] if existants else operations / f"{dernier:020d}-{empreinte_operation}.csv"
        tampon = io.StringIO(newline="")
        w = csv.writer(tampon, delimiter=";")
        w.writerow(ENTETE_JOURNAL)
        for ligne in effets:
            w.writerow([proteger_csv(ligne.get(k, "")) for k in ENTETE_JOURNAL])
        contenu = tampon.getvalue().encode("utf-8-sig")
        if existants:
            if chemin.read_bytes() != contenu:
                raise Erreur("REPRISE_REQUISE", "Le journal de cette opération existe avec un contenu différent.")
            continue
        temporaire = operations / (uuid.uuid4().hex + ".tmp")
        try:
            _ecrire_dans(temporaire, contenu)
            remplacer(temporaire, chemin)
        except BaseException:
            temporaire.unlink(missing_ok=True)
            raise
        _journaux[str(chemin)] = (contenu, _lire_journal_csv(contenu))


def regrouper_journal(dossier):
    """Réunit les fichiers d'opération dans journal.csv : sans cela, une équipe active en ouvrirait des milliers.
    Un fichier réuni mais pas encore effacé ne compte qu'une fois (lire_journal) : on peut s'arrêter n'importe où."""
    noms = _operations_ecrites(dossier)
    if len(noms) <= JOURNAL_REGROUPE:
        return False
    historique = Path(dossier) / "historique"
    chemins, cible = [historique / "journal-operations" / n for n in noms], historique / "journal.csv"

    def brut(chemin):
        connu = chemin != cible and _journaux.get(str(chemin))
        return list(csv.reader(io.StringIO((connu[0] if connu else chemin.read_bytes()).decode("utf-8-sig"), newline=""),
                               delimiter=";"))
    entete, lignes = ENTETE_JOURNAL, []
    try:
        entete, *lignes = brut(cible)
    except (FileNotFoundError, ValueError):
        pass
    deja = {(l.get("operation"), l.get("effet")) for l in _ancien_journal(dossier)}
    for lues in ensemble(brut, chemins):
        for ligne in lues[1:]:
            d = dict(zip(lues[0], ligne))
            if (lire_csv(d.get("operation")), lire_csv(d.get("effet"))) not in deja:
                lignes.append([d.get(k, "") for k in entete])
    tampon = io.StringIO(newline="")
    csv.writer(tampon, delimiter=";").writerows([entete, *lignes])
    contenu = tampon.getvalue().encode("utf-8-sig")
    temporaire = historique / (uuid.uuid4().hex + ".tmp")
    try:
        _ecrire_sur(temporaire, contenu)
        remplacer(temporaire, cible)
    finally:
        temporaire.unlink(missing_ok=True)
    ensemble(lambda c: insister(lambda: c.unlink(missing_ok=True)), chemins)
    with _lecture_journal:
        for chemin in chemins:
            _journaux.pop(str(chemin), None)
    return True


def oublier_journal(dossier):
    """Un dossier provisoire va disparaître : ce qu'on en a lu aussi."""
    for chemin in [c for c in _journaux if Path(dossier) in Path(c).parents]:
        _journaux.pop(chemin, None)


def joindre_journal(dossier, autre):
    """Les opérations du journal d'un autre dossier absentes de celui-ci, remises à leur date dans journal.csv.
    À appeler sous le verrou d'écriture. Vrai s'il y en avait."""
    connues = {(l.get("operation"), l.get("effet")) for l in lire_journal(dossier)}
    manquantes = [l for l in lire_journal(autre) if (l.get("operation"), l.get("effet")) not in connues]
    if not manquantes:
        return False

    def instant(ligne):
        try:
            return datetime.fromisoformat(ligne.get("date", "")).timestamp()
        except (ValueError, OverflowError, OSError):
            return 0.0
    lignes = sorted([*manquantes, *_ancien_journal(dossier)], key=instant)
    entete = list(dict.fromkeys([*ENTETE_JOURNAL, *(k for l in lignes for k in l if k not in DEDUITS_JOURNAL)]))
    tampon = io.StringIO(newline="")
    csv.writer(tampon, delimiter=";").writerows([entete, *([proteger_csv(l.get(k, "")) for k in entete] for l in lignes)])
    historique = Path(dossier) / "historique"
    historique.mkdir(exist_ok=True)
    temporaire = historique / (uuid.uuid4().hex + ".tmp")
    try:
        _ecrire_sur(temporaire, tampon.getvalue().encode("utf-8-sig"))
        remplacer(temporaire, historique / "journal.csv")
    finally:
        temporaire.unlink(missing_ok=True)
    return True


# --- Publication -------------------------------------------------------------------

def _ecrire_sur(chemin, donnees):
    with open(chemin, "wb") as f:
        f.write(donnees)
        f.flush()
        os.fsync(f.fileno())
        if os.fstat(f.fileno()).st_size != len(donnees):
            raise OSError(f"{Path(chemin).name} n'a pas été écrit en entier.")


def _ecrire_dans(chemin, donnees):
    """Comme _ecrire_sur, en créant le dossier s'il manque : le demander d'abord coûterait un aller-retour à chaque fois."""
    try:
        _ecrire_sur(chemin, donnees)
    except FileNotFoundError:
        Path(chemin).parent.mkdir(parents=True, exist_ok=True)
        _ecrire_sur(chemin, donnees)


def _remplacer_texte(chemin, texte):
    temp = chemin.with_name(chemin.name + ".tmp")
    _ecrire_dans(temp, texte.encode("utf-8"))
    remplacer(temp, chemin)


def _manifeste(dossier):
    return Path(dossier) / "historique" / "transaction.json"


def lire_operation_client(dossier, identifiant):
    """Retourne le résultat durable d'une écriture de navigateur rejouable."""
    if (not isinstance(identifiant, str) or not 1 <= len(identifiant) <= 80
            or not all(c.isalnum() or c in "-_" for c in identifiant)):
        return None
    try:
        resultat = json.loads((Path(dossier) / "historique" / "operations-client" / f"{identifiant}.json")
                              .read_text(encoding="utf-8"))
    except FileNotFoundError:       # noté puis écrit avec d'autres gestes : le journal seul en garde la trace
        operation = f"OP-CLIENT-{identifiant}"
        return dict(operation=operation) if any(l.get("operation") == operation for l in lire_journal(dossier)) else None
    except (OSError, ValueError) as e:
        raise Erreur("FICHIERS_INVALIDES", "Le reçu d'une écriture différée est illisible.") from e
    if not isinstance(resultat, dict) or not isinstance(resultat.get("operation"), str):
        raise Erreur("FICHIERS_INVALIDES", "Le reçu d'une écriture différée est invalide.")
    return resultat


def _noter_operation_client(dossier, manifeste):
    prefixe = "OP-CLIENT-"
    operation = manifeste.get("operation", "")
    if not operation.startswith(prefixe):
        return
    identifiant = operation[len(prefixe):]
    if (not 1 <= len(identifiant) <= 80
            or not all(c.isalnum() or c in "-_" for c in identifiant)):
        raise Erreur("FICHIERS_INVALIDES", "L'identifiant de reprise d'une écriture est invalide.")
    dossier_recus = Path(dossier) / "historique" / "operations-client"
    reçu = dict(operation=operation)
    _remplacer_texte(dossier_recus / f"{identifiant}.json",
                     json.dumps(reçu, ensure_ascii=False, indent=1))


def _jours_parametre(lignes, cle, defaut, maximum):
    valeur = next((ligne.get("valeur") for ligne in lignes if ligne.get("cle") == cle), defaut)
    try:
        nombre_reel = float(str(valeur).replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return defaut
    if not nombre_reel.is_integer():
        return defaut
    nombre = int(nombre_reel)
    return nombre if 1 <= nombre <= maximum else defaut


ROTATION_PAR_FOIS = 40      # le reste partira aux enregistrements suivants : aucun ne doit devenir interminable


def _abime(etat):
    try:
        etat.manifeste()
        return False
    except ValueError:
        return True


def _rotation_sauvegardes(historique, parametres):
    """Garde chaque sauvegarde récente, puis une par semaine et par mois."""
    jours = _jours_parametre(parametres, "sauvegardes_journalieres_jours", 30, 3650)
    semaines = _jours_parametre(parametres, "sauvegardes_hebdomadaires_semaines", 52, 1040)
    maintenant = datetime.now()
    limite_journaliere = maintenant - timedelta(days=jours)
    limite_hebdomadaire = limite_journaliere - timedelta(weeks=semaines)
    # Le nom porte la date : interroger chaque état prendrait, sur un serveur, un peu plus de temps chaque jour.
    sauvegardes = [(etat.date, etat) for etat in etats.dates(historique.parent)]
    if all(quand >= limite_journaliere for quand, _etat in sauvegardes):
        return []
    # Coupé par une panne pendant son écriture : il ne doit ni prendre la place d'un bon, ni arrêter le ménage.
    # Il reste là, à part : seule une erreur du réseau (OSError) fait remettre la rotation à plus tard.
    try:
        anciennes = [s for s in sauvegardes if s[0] < limite_journaliere]
        abimees = {etat.nom for (_quand, etat), abime in zip(anciennes, ensemble(lambda s: _abime(s[1]), anciennes)) if abime}
    except OSError:
        return ["Rotation des sauvegardes suspendue : une sauvegarde n'a pas pu être lue."]
    sauvegardes = [s for s in sauvegardes if s[1].nom not in abimees]

    garder = {dossier.nom for date_sauvegarde, dossier in sauvegardes
              if date_sauvegarde >= limite_journaliere}
    par_semaine = {}
    par_mois = {}
    for date_sauvegarde, dossier in sauvegardes:
        if date_sauvegarde >= limite_journaliere:
            continue
        if date_sauvegarde >= limite_hebdomadaire:
            cle = date_sauvegarde.isocalendar()[:2]
            if cle not in par_semaine or date_sauvegarde > par_semaine[cle][0]:
                par_semaine[cle] = (date_sauvegarde, dossier)
        else:
            cle = (date_sauvegarde.year, date_sauvegarde.month)
            if cle not in par_mois or date_sauvegarde > par_mois[cle][0]:
                par_mois[cle] = (date_sauvegarde, dossier)
    garder.update(dossier.nom for _, dossier in par_semaine.values())
    garder.update(dossier.nom for _, dossier in par_mois.values())
    a_supprimer = [dossier for _, dossier in sauvegardes if dossier.nom not in garder][:ROTATION_PAR_FOIS]
    if not a_supprimer:
        return []

    journal_rotation = historique / "rotations.csv"
    avertissements = []
    try:
        nouveau = not journal_rotation.exists()
        with open(journal_rotation, "a", encoding="utf-8-sig" if nouveau else "utf-8", newline="") as fichier:
            ecrivain = csv.writer(fichier, delimiter=";")
            if nouveau:
                ecrivain.writerow(["date", "sauvegarde", "état", "quotidien (jours)", "hebdomadaire (semaines)"])
            for dossier in a_supprimer:
                ecrivain.writerow([maintenant.isoformat(timespec="seconds"), dossier.nom,
                                   "suppression prévue", jours, semaines])
            fichier.flush()
            os.fsync(fichier.fileno())
    except OSError:
        return ["Rotation des sauvegardes suspendue : impossible d'écrire historique/rotations.csv."]
    try:
        _mettre_a_l_abri(historique.parent, a_supprimer)
    except (OSError, ValueError, Erreur):
        return ["Rotation des sauvegardes suspendue : une sauvegarde à garder n'a pas pu être complétée."]

    for dossier in a_supprimer:
        try:
            dossier.supprimer()
        except OSError:
            avertissements.append(f"Une sauvegarde ancienne n'a pas pu être tournée : {dossier.nom}.")
            etat = "conservée : suppression impossible"
        else:
            etat = "supprimée"
        try:
            with open(journal_rotation, "a", encoding="utf-8", newline="") as fichier:
                csv.writer(fichier, delimiter=";").writerow(
                    [datetime.now().isoformat(timespec="seconds"), dossier.nom, etat, jours, semaines])
                fichier.flush()
                os.fsync(fichier.fileno())
        except OSError:
            avertissements.append("Le journal de rotation n'a pas pu être complété.")
    if avertissements:
        return avertissements
    return []


def exiger_aucune_transaction(dossier, patience=5):
    """Attend la fin d'un enregistrement en cours ; refuse s'il a été interrompu."""
    limite = time.monotonic() + patience
    while en_cours := _manifeste(dossier).exists():
        if time.monotonic() >= limite:
            break
        # Un verrou récent : quelqu'un enregistre en ce moment même. Sans lui, c'est une panne.
        verrou = lire_verrou(dossier)
        if not verrou or verrou_abandonne(verrou, 1):
            en_cours = _manifeste(dossier).exists()     # il a pu finir entre les deux questions
            break
        time.sleep(0.05)
    if en_cours:
        raise Erreur("REPRISE_REQUISE", "Un enregistrement précédent a été interrompu. "
                     "Rouvrez Cryothèque pour l'achever.")


MANIFESTE_SAUVEGARDE = etats.MANIFESTE


def _relatif(chemin, dossier):
    return Path(os.path.relpath(chemin, dossier)).as_posix()


def _chemin_permis(relatif):
    """« Nom.xlsx » ou « pièce/Nom.xlsx », dans le dossier de l'inventaire ou dans celui de l'équipe : rien d'autre."""
    morceaux = relatif.split("/")
    for _ in range(3):          # …/Cryothèque (logiciel)/logiciel/inventaire
        if morceaux[0] == "..":
            morceaux = morceaux[1:]
    return (1 <= len(morceaux) <= 2 and morceaux[-1].endswith(".xlsx") and "\\" not in relatif
            and all(m not in ("", ".", "..") for m in morceaux))


PREPARATION = "temporaire"      # dans historique/ ; permanent : le créer et l'effacer coûterait deux demandes de plus


def publier(lot, nouveaux, retraits, reference, journal, operation, verrou, ensemble_de_gestes=False):
    """Remplace les classeurs touchés, d'un seul tenant, après avoir sauvegardé leur version actuelle.
    ensemble_de_gestes : le journal en décrit plusieurs, notés un à un ; il tient quand même dans un seul fichier.

    nouveaux : {rôle: (chemin, octets)} ; retraits : {rôle: chemin} des classeurs qui disparaissent (appareil
    archivé, renommé ou changé de pièce, ancien classeur unique). Les autres classeurs ne sont ni lus ni écrits.
    """
    dossier = lot.dossier
    historique = dossier / "historique"
    horodatage = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    sauvegarde = historique / "sauvegardes" / f"{horodatage}_{operation}.zip"
    preparation = historique / PREPARATION
    anciens = dict(retraits)
    for role, (chemin, _octets) in nouveaux.items():
        if lot.empreintes.get(role) and role not in anciens:
            anciens[role] = lot.chemins[role]

    # La sauvegarde garde la version précédente de chaque classeur touché ; son manifeste dit où sont les autres.
    gardes, avant = {}, {}      # avant : {nom dans la sauvegarde: octets}
    for role in lot.chemins:
        nom, octets = nom_portable(lot, role), octets_sains(lot, role)
        ici = role in anciens or role in lot.ecarts
        if octets is None:
            continue
        gardes[role] = dict(chemin=nom, empreinte=empreinte(octets), ici=ici)
        if ici:
            avant[nom] = octets
            if role in lot.ecarts and lot.octets.get(role):      # tel qu'il a été trouvé, pour qui voudrait y regarder
                avant[f"{nom[:-5]} (abîmé).xlsx"] = lot.octets[role]
    if lot.octets_reference is not None:
        avant[etats.REFERENCE] = lot.octets_reference
    # Sa suite : ce que les classeurs d'appareil deviennent. Quoi qu'il leur arrive ensuite, le logiciel sait les refaire.
    suite = {role: octets for role, (_chemin, octets) in nouveaux.items() if role not in ("plans", "details")}
    if lot.ancien:      # trois classeurs réunis, d'avant les manifestes : l'état complet reste un dossier
        sauvegarde = sauvegarde.with_suffix("")
        a_ecrire = [(sauvegarde / nom, octets) for nom, octets in avant.items()]
        a_ecrire += [(_copie_preparee(historique, role, operation), octets) for role, octets in suite.items()]
    else:
        a_ecrire = [(sauvegarde, etats.coder(avant, dict(
            format=2, inventaire=lot.inv.id, fichiers=gardes, suite={r: empreinte(o) for r, o in suite.items()}), suite))]

    fichiers = {}
    for role, (chemin, octets) in nouveaux.items():
        temp = f"{operation}.{role.replace(':', '-')}.xlsx"
        a_ecrire.append((preparation / temp, octets))
        remplace = role not in retraits and lot.empreintes.get(role)
        fichiers[role] = dict(nom=chemin.name, chemin=_relatif(chemin, dossier), temp=temp,
                              avant=lot.empreintes[role] if remplace else None, apres=empreinte(octets))
    for role, chemin in retraits.items():
        if lot.empreintes.get(role):
            fichiers["retrait:" + role] = dict(nom=chemin.name, chemin=_relatif(chemin, dossier),
                                               avant=lot.empreintes[role], apres=None)

    # Dernier contrôle avant de toucher aux originaux.
    def inchange(f):
        if empreinte_fichier(dossier / f["chemin"]) != f["avant"]:
            raise Erreur("SOURCE_MODIFIEE", f"{f['nom']} a été modifié pendant l'opération. "
                         "Rien n'a été écrit : relancez la commande.")
    manifeste = dict(operation=operation, fichiers=fichiers, reference=reference, journal=journal,
                     sauvegarde=sauvegarde.name, preparation=PREPARATION, copies=lot.ancien, **({"ensemble": True} if ensemble_de_gestes else {}))
    avancement.passer("copies", len(a_ecrire))
    try:
        ensemble(avancement.compter(lambda x: _ecrire_dans(*x)), a_ecrire)
        ensemble(lambda verification: verification(), [
            verrou.verifier,
            lambda: exiger_excel_ferme({**anciens, **{role: chemin for role, (chemin, _octets) in nouveaux.items()}}),
            *(lambda f=f: inchange(f) for f in fichiers.values())])
        _remplacer_texte(_manifeste(dossier), json.dumps(manifeste, ensure_ascii=False))
    except BaseException:       # rien n'a été touché : ce qui était préparé ne sert plus
        if not _manifeste(dossier).exists():
            for fichier, _o in a_ecrire:
                try:
                    fichier.unlink(missing_ok=True)
                except OSError:
                    pass
            if lot.ancien:
                shutil.rmtree(sauvegarde, ignore_errors=True)
        raise
    avancement.passer("pose")
    _terminer(dossier, manifeste, nouvelle=True)
    avancement.passer("fin")
    ensemble(lambda x: retenir_octets(*x), nouveaux.values())   # relus aussitôt après : ce sont ceux qu'on vient d'écrire
    if ensemble_de_gestes:      # le carnet s'en occupe juste après, une fois l'enregistrement annoncé
        return sauvegarde, []
    try:
        avertissements = entretenir_historique(dossier, lot.parametres)
    except OSError:
        avertissements = ["Rotation des sauvegardes impossible ; les fichiers précédents ont été conservés."]
    return sauvegarde, avertissements


@lru_cache(maxsize=16)
def absolu(dossier):
    """Chemin sans lien symbolique, cherché une fois : chaque dossier du chemin serait redemandé au serveur."""
    return Path(dossier).resolve()


ENTRETIEN = 6 * 3600        # s entre deux passages, tant que l'application reste ouverte
_entretenus = {}


def entretenir_historique(dossier, parametres, lot=None):
    """Rotation des sauvegardes et réunion du journal : une fois par séance, puis de temps en temps.
    lot : l'inventaire tel qu'il vient d'être écrit, pour remettre les copies de contrôle à jour."""
    cle, maintenant = str(absolu(dossier)), time.monotonic()
    if maintenant - _entretenus.get(cle, -ENTRETIEN) < ENTRETIEN:
        return []
    avertissements = _rotation_sauvegardes(Path(dossier) / "historique", parametres)
    regrouper_journal(dossier)
    _ranger_preparation(dossier)
    if lot is not None:
        _ranger_copies(lot)
    _entretenus[cle] = maintenant
    return avertissements


def _ranger_preparation(dossier):
    """Un ordinateur éteint pendant qu'il préparait un enregistrement y a laissé des fichiers. À appeler sous le verrou."""
    if _manifeste(dossier).exists():
        return
    try:
        with os.scandir(Path(dossier) / "historique" / PREPARATION) as entrees:
            restes = [e.path for e in entrees if e.is_file(follow_symlinks=False) and time.time() - e.stat().st_mtime > 86400]
    except OSError:
        return
    ensemble(lambda c: Path(c).unlink(missing_ok=True), restes)


def _ranger_copies(lot):
    """Copies de contrôle : tenues à jour ici plutôt qu'à chaque enregistrement. Entre deux passages, la suite de la
    dernière sauvegarde les remplace (retrouver_octets)."""
    roles = [r for r, f in lot.registre.items() if r not in ("plans", "details", *lot.ecarts) and lot.octets.get(r)
             and empreinte(lot.octets[r]) == f["empreinte"]]

    def ranger(role):
        cible = copie(lot.dossier, role)
        if empreinte_fichier(cible) != lot.registre[role]["empreinte"]:
            _garder_copie(cible, lot.octets[role])
    ensemble(ranger, roles)


def _garder_copie(cible, octets):
    provisoire = cible.with_name(uuid.uuid4().hex + ".tmp")
    try:
        _ecrire_dans(provisoire, octets)
        remplacer(provisoire, cible)
    finally:
        provisoire.unlink(missing_ok=True)


def _copie_preparee(historique, role, operation):
    """Future copie de contrôle : écrite avec le reste, elle n'a plus qu'à changer de nom."""
    return historique / "copies" / f"{role.replace(':', '-')}.{operation}.tmp"


def _terminer(dossier, manifeste, nouvelle=False):
    """Achève une publication décrite par son manifeste (rejouable sans effet de bord).

    nouvelle : elle vient d'être préparée et contrôlée par ce programme ; sinon c'est une reprise après une panne,
    et chaque fichier est relu pour savoir où elle s'est arrêtée."""
    historique, operation = dossier / "historique", manifeste["operation"]
    # Jusqu'à la 0.6.5, un dossier de préparation par enregistrement, et une copie de contrôle écrite à chaque fois.
    commune = manifeste.get("preparation") == PREPARATION
    temporaires = historique / PREPARATION if commune else historique / PREPARATION / operation

    def examiner(element):
        role, f = element
        relatif = f.get("chemin") or f["nom"]
        if not _chemin_permis(relatif) or relatif.split("/")[-1] != f["nom"]:
            raise Erreur("REPRISE_REQUISE", f"Chemin inattendu pour {f['nom']} dans l'enregistrement interrompu.")
        final, temp = dossier / relatif, temporaires / Path(f.get("temp") or f["nom"]).name
        actuelle = f["avant"] if nouvelle else empreinte_fichier(final)
        if actuelle != f["apres"] and (actuelle != f["avant"] or (
                f["apres"] is not None and not nouvelle and empreinte_fichier(temp) != f["apres"])):
            raise Erreur("REPRISE_REQUISE", f"{f['nom']} ne correspond ni à l'ancienne ni à la nouvelle version. "
                         "Rien n'est écrasé. Les originaux sont dans "
                         f"historique/sauvegardes/{manifeste['sauvegarde']}.")
        return role, f, temp, final, actuelle == f["apres"]
    examines = ensemble(examiner, manifeste["fichiers"].items())
    poses = [x for x in examines if x[1]["apres"] is not None]
    effaces = [final for _role, f, _temp, final, deja in examines if f["apres"] is None and not deja]

    # Copies de contrôle : quoi qu'il arrive ensuite à un classeur, le logiciel sait le refaire. Elles se posent en
    # même temps que les classeurs : interrompu ici, le manifeste fait tout reprendre au démarrage suivant.
    def garder_copie(element):
        role, f, temp, final, deja = element
        cible, preparee = historique / "copies" / (role.replace(":", "-") + ".xlsx"), _copie_preparee(historique, role, operation)
        if not nouvelle:
            if empreinte_fichier(cible) == f["apres"]:
                preparee.unlink(missing_ok=True)
                return
            if empreinte_fichier(preparee) != f["apres"]:
                cible.parent.mkdir(exist_ok=True)
                shutil.copyfile(final if deja else temp, preparee)
        remplacer(preparee, cible)

    # Détails en dernier : son registre décrit tous les autres.
    def poser(element):
        _role, f, temp, final, deja = element
        if not deja:
            if f["avant"] is None:
                final.parent.mkdir(exist_ok=True)
            remplacer(temp, final)
    ensemble(lambda geste: geste[0](geste[1]),
             [(garder_copie, x) for x in poses if x[0] not in ("plans", "details") and manifeste.get("copies", True)] + [(poser, x) for x in poses if x[0] != "details"])
    ensemble(poser, [x for x in poses if x[0] == "details"])

    reference = json.dumps(manifeste["reference"], ensure_ascii=False, indent=1)
    ensemble(lambda geste: geste(), [
        *(lambda final=final: insister(lambda: final.unlink(missing_ok=True)) for final in effaces),
        lambda: ajouter_journal(dossier, manifeste["journal"], nouvelle, operation if manifeste.get("ensemble") else None),
        lambda: _remplacer_texte(historique / "reference.json", reference),
        *([] if manifeste.get("ensemble") else [lambda: _noter_operation_client(dossier, manifeste)])])
    retenir_octets(historique / "reference.json", reference.encode("utf-8"))
    insister(_manifeste(dossier).unlink)
    for piece in {final.parent for final in effaces}:
        if piece.resolve() not in (dossier.resolve(), *dossier.resolve().parents):
            try:
                piece.rmdir()        # pièce vidée : son dossier part, sauf s'il contient autre chose
            except OSError:
                pass
    if commune:
        if not nouvelle:        # repris après une panne : ce qui était déjà posé n'a plus besoin de sa préparation
            for _role, _f, temp, _final, _deja in poses:
                temp.unlink(missing_ok=True)
    else:
        shutil.rmtree(temporaires, ignore_errors=True)


def lire_manifeste(etat):
    """{rôle: {chemin, empreinte, ici}} d'un état d'avant ; None pour une sauvegarde complète d'avant les manifestes."""
    try:
        lu = etat.manifeste()
        if lu is None:
            return None
        if all(_chemin_permis(f["chemin"]) and not f["chemin"].startswith("..") for f in lu["fichiers"].values()):
            return lu["fichiers"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {etat.nom} » est illisible.")


def retrouver_octets(dossier, role, empreinte_voulue):
    """Octets d'un classeur d'après son empreinte : copie de contrôle, puis sauvegardes, de la plus récente à la
    plus ancienne. None s'ils n'existent plus nulle part."""
    def bons(lire):
        try:
            octets = lire()
        except (OSError, ValueError):
            return None
        return octets if empreinte(octets) == empreinte_voulue else None
    trouves = bons(copie(dossier, role).read_bytes)
    if trouves is not None:
        return trouves
    for relu in (False, True):
        if relu:        # un collègue a pu compléter un état depuis qu'on l'a lu
            etats.oublier(dossier)
        for etat in reversed(etats.dates(dossier)):
            try:
                f = (lire_manifeste(etat) or {}).get(role)
                suite = (etat.manifeste() or {}).get("suite") or {}
            except (Erreur, OSError, ValueError):
                continue
            if suite.get(role) == empreinte_voulue:
                trouves = bons(lambda: etat.suite(role))
            if trouves is None and f and f.get("ici") and f["empreinte"] == empreinte_voulue:
                trouves = bons(lambda: etat.lire(f["chemin"]))
            if trouves is not None:
                return trouves
    return None


def _mettre_a_l_abri(dossier, a_supprimer):
    """Avant d'effacer des sauvegardes, passe à une de celles qui restent chaque classeur qu'elles sont seules à garder
    et qu'une autre cite. Ni l'ordre des noms (les horloges diffèrent), ni les copies de contrôle (réécrites) ne comptent."""
    partantes = {e.nom for e in a_supprimer}

    def contenu(etat):
        """(état, son manifeste, {(rôle, empreinte)} gardés, {(rôle, empreinte)} cités sans être gardés)."""
        try:
            lu = etat.manifeste()
        except ValueError:      # illisible : il n'a rien à donner et ne peut rien recevoir
            return None
        fichiers = (lu and lire_manifeste(etat)) or {}
        gardes = {(r, f["empreinte"]) for r, f in fichiers.items() if f.get("ici") and (etat.reuni or etat.contient(f["chemin"]))}
        cites = {(r, f["empreinte"]) for r, f in fichiers.items() if not f.get("ici")}
        return etat, lu, gardes | set(((lu or {}).get("suite") or {}).items()), cites
    connus = [c for c in ensemble(contenu, etats.dates(dossier)) if c]
    partent, restent = [c for c in connus if c[0].nom in partantes], [c for c in connus if c[0].nom not in partantes]
    seuls = set().union(*(c[2] for c in partent)) - set().union(*(c[2] for c in restent))
    rendus = {}         # nom de l'état qui reçoit → ce qu'il reçoit
    for role, voulue in sorted(seuls):
        # La plus récente qui le cite : elle le gardera le plus longtemps.
        cible = next((c for c in reversed(restent) if (role, voulue) in c[3]), None)
        derniere = next((c for c in reversed(connus) if role in ((c[1] or {}).get("suite") or {})), None)
        if not cible and not (derniere and derniere[1]["suite"][role] == voulue):
            continue            # plus personne n'en a besoin
        octets = retrouver_octets(dossier, role, voulue)
        if octets is None:
            continue
        if cible:
            rendus.setdefault(cible[0].nom, (cible, {}))[1][role] = octets
        else:                   # un appareil auquel personne n'a touché depuis
            _garder_copie(copie(dossier, role), octets)
    for (etat, lu, _gardes, _cites), roles in rendus.values():
        fichiers = {r: dict(f, ici=True) if r in roles else f for r, f in lu["fichiers"].items()}
        etat.completer({fichiers[r]["chemin"]: octets for r, octets in roles.items()}, dict(lu, fichiers=fichiers))


def interrompu(dossier):
    """Vrai si un enregistrement s'est arrêté au milieu."""
    return _manifeste(dossier).exists()


def reprendre(dossier, auteur):
    """Achève un enregistrement interrompu (panne, coupure de courant) sans intervention."""
    dossier = Path(dossier)
    if not _manifeste(dossier).exists():
        return None
    with Verrou(dossier, auteur, reprendre=True):
        if not _manifeste(dossier).exists():    # un autre programme l'a achevé entre-temps
            return None
        manifeste = json.loads(_manifeste(dossier).read_text(encoding="utf-8"))
        exiger_excel_ferme({role: dossier / (f.get("chemin") or f["nom"]) for role, f in manifeste["fichiers"].items()})
        return reparer(dossier)


def avec_reprise(dossier, auteur, fonction):
    """Exécute la demande ; si un enregistrement interrompu la bloque, l'achève puis recommence une fois."""
    try:
        return fonction()
    except Erreur as e:
        if e.code != "REPRISE_REQUISE" or not _manifeste(dossier).exists():
            raise
    reprendre(dossier, auteur)
    return fonction()


def reparer(dossier):
    chemin = _manifeste(dossier)
    if not chemin.exists():
        return None
    manifeste = json.loads(chemin.read_text(encoding="utf-8"))
    _terminer(Path(dossier), manifeste)
    return manifeste["operation"]
