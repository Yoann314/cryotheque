"""Verrou, sauvegardes, publication des trois classeurs, journal et reprise."""

import csv
import hashlib
import io
import json
import os
import re
import shutil
import socket
import time
import unicodedata
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from modeles.generateur.ecriture import ENTETE_JOURNAL
from modeles.generateur.texte_securise import lire_csv, proteger_csv

from .erreurs import Erreur
from .lecture import chemins, empreinte, empreinte_fichier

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
    trouvees = []
    for chemin in chemins.values():
        nom = unicodedata.normalize("NFC", chemin.name)
        attendus = {f"~${nom}", f"~${nom[2:]}", f".~lock.{nom}#"}
        for autre in chemin.parent.iterdir():
            if unicodedata.normalize("NFC", autre.name) in attendus:
                trouvees.append(autre.name)
    return sorted(set(trouvees))


def exiger_excel_ferme(chemins):
    marques = marques_excel(chemins)
    if marques:
        raise Erreur("EXCEL_OUVERT", "Un classeur est ouvert dans Excel ou LibreOffice "
                     f"({', '.join(marques)}). Fermez-le puis recommencez.", marques)


# --- Verrou ---------------------------------------------------------------------

def lire_verrou(dossier):
    chemin = Path(dossier) / NOM_VERROU
    if not chemin.exists():
        return None
    try:
        v = json.loads(chemin.read_text(encoding="utf-8"))
        v["age_minutes"] = int((datetime.now().timestamp() - chemin.stat().st_mtime) // 60)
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


class Verrou:
    """Un seul écrivain à la fois dans un dossier d'inventaire. reprendre : passe outre un verrou abandonné."""

    def __init__(self, dossier, auteur, delai_minutes=15, reprendre=False):
        self.chemin = Path(dossier) / NOM_VERROU
        self.dossier, self.auteur = Path(dossier), auteur
        self.delai, self.reprendre = delai_minutes, reprendre
        self.session = uuid.uuid4().hex

    def __enter__(self):
        contenu = json.dumps(dict(auteur=self.auteur, poste=socket.gethostname(), session=self.session,
                                  machine=_machine(), pid=os.getpid(),
                                  heure=datetime.now().isoformat(timespec="seconds")), ensure_ascii=False)
        for _essai in range(2):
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

    def __exit__(self, *exc):
        v = lire_verrou(self.dossier)
        if v and v.get("session") == self.session:
            insister(lambda: self.chemin.unlink(missing_ok=True))
        return False


# --- Journal --------------------------------------------------------------------

def lire_journal(dossier):
    historique = Path(dossier) / "historique"
    chemins = [historique / "journal.csv"]
    operations = historique / "journal-operations"
    if operations.is_symlink():
        raise Erreur("FICHIERS_INVALIDES", "Le dossier du journal ne doit pas être un lien symbolique.")
    if operations.exists():
        fichiers = [p for p in operations.iterdir() if NOM_JOURNAL_OPERATION.fullmatch(p.name)]
        if any(p.is_symlink() for p in fichiers):
            raise Erreur("FICHIERS_INVALIDES", "Un journal d'opération est un lien symbolique.")
        chemins.extend(sorted(fichiers))
    lignes = []
    for chemin in chemins:
        if chemin.exists():
            with open(chemin, encoding="utf-8-sig", newline="") as f:
                lignes.extend({k: lire_csv(v) for k, v in ligne.items()} for ligne in csv.DictReader(f, delimiter=";"))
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


def ajouter_journal(dossier, lignes):
    """Publie un fichier par opération sous le verrou de publication. Les reprises sont idempotentes."""
    groupes = {}
    for ligne in lignes:
        groupes.setdefault(ligne["operation"], []).append(ligne)
    if not groupes:
        return
    operations = Path(dossier) / "historique" / "journal-operations"
    if operations.is_symlink():
        raise Erreur("FICHIERS_INVALIDES", "Le dossier du journal ne doit pas être un lien symbolique.")
    operations.mkdir(parents=True, exist_ok=True)
    ancien = Path(dossier) / "historique" / "journal.csv"
    deja = set()
    if ancien.exists():
        with ancien.open(encoding="utf-8-sig", newline="") as f:
            deja = {(l.get("operation"), str(l.get("effet"))) for l in csv.DictReader(f, delimiter=";")}
    dernier = max((int(p.name[:20]) for p in operations.iterdir()
                   if NOM_JOURNAL_OPERATION.fullmatch(p.name)), default=0)
    for operation, effets in groupes.items():
        effets = [l for l in effets if (operation, str(l["effet"])) not in deja]
        if not effets:
            continue
        empreinte_operation = hashlib.sha256(str(operation).encode("utf-8")).hexdigest()
        existants = list(operations.glob(f"*-{empreinte_operation}.csv"))
        if len(existants) > 1:
            raise Erreur("REPRISE_REQUISE", "Plusieurs journaux portent la même opération.")
        dernier = max(time.time_ns(), dernier + 1)
        chemin = existants[0] if existants else operations / f"{dernier:020d}-{empreinte_operation}.csv"
        if chemin.is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Un journal d'opération est un lien symbolique.")
        tampon = io.StringIO(newline="")
        w = csv.writer(tampon, delimiter=";")
        w.writerow(ENTETE_JOURNAL)
        for ligne in effets:
            w.writerow([proteger_csv(ligne.get(k, "")) for k in ENTETE_JOURNAL])
        contenu = tampon.getvalue().encode("utf-8-sig")
        if chemin.exists():
            if chemin.read_bytes() != contenu:
                raise Erreur("REPRISE_REQUISE", "Le journal de cette opération existe avec un contenu différent.")
            continue
        temporaire = operations / (uuid.uuid4().hex + ".tmp")
        try:
            _ecrire_sur(temporaire, contenu)
            remplacer(temporaire, chemin)
        finally:
            temporaire.unlink(missing_ok=True)


# --- Publication -------------------------------------------------------------------

def _ecrire_sur(chemin, donnees):
    with open(chemin, "wb") as f:
        f.write(donnees)
        f.flush()
        os.fsync(f.fileno())


def _remplacer_texte(chemin, texte):
    temp = chemin.with_name(chemin.name + ".tmp")
    _ecrire_sur(temp, texte.encode("utf-8"))
    remplacer(temp, chemin)


def _manifeste(dossier):
    return Path(dossier) / "historique" / "transaction.json"


def lire_operation_client(dossier, identifiant):
    """Retourne le résultat durable d'une écriture de navigateur rejouable."""
    if (not isinstance(identifiant, str) or not 1 <= len(identifiant) <= 80
            or not all(c.isalnum() or c in "-_" for c in identifiant)):
        return None
    chemin = Path(dossier) / "historique" / "operations-client" / f"{identifiant}.json"
    if not chemin.exists():
        return None
    try:
        resultat = json.loads(chemin.read_text(encoding="utf-8"))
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
    dossier_recus.mkdir(parents=True, exist_ok=True)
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


def _date_dossier_sauvegarde(dossier):
    correspondance = re.match(r"^(\d{4}-\d{2}-\d{2})_(\d{6})_", dossier.name)
    if not correspondance:
        return None
    try:
        return datetime.strptime("_".join(correspondance.groups()), "%Y-%m-%d_%H%M%S")
    except ValueError:
        return None


def _rotation_sauvegardes(historique, parametres):
    """Garde chaque sauvegarde récente, puis une par semaine et par mois."""
    racine = historique / "sauvegardes"
    if not racine.is_dir():
        return []
    jours = _jours_parametre(parametres, "sauvegardes_journalieres_jours", 30, 3650)
    semaines = _jours_parametre(parametres, "sauvegardes_hebdomadaires_semaines", 52, 1040)
    maintenant = datetime.now()
    limite_journaliere = maintenant - timedelta(days=jours)
    limite_hebdomadaire = limite_journaliere - timedelta(weeks=semaines)
    sauvegardes = []
    for dossier in racine.iterdir():
        if dossier.is_symlink() or not dossier.is_dir():
            continue
        date_sauvegarde = _date_dossier_sauvegarde(dossier)
        if date_sauvegarde is not None:
            sauvegardes.append((date_sauvegarde, dossier))

    garder = {dossier.name for date_sauvegarde, dossier in sauvegardes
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
    garder.update(dossier.name for _, dossier in par_semaine.values())
    garder.update(dossier.name for _, dossier in par_mois.values())
    a_supprimer = [dossier for _, dossier in sauvegardes if dossier.name not in garder]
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
                ecrivain.writerow([maintenant.isoformat(timespec="seconds"), dossier.name,
                                   "suppression prévue", jours, semaines])
            fichier.flush()
            os.fsync(fichier.fileno())
    except OSError:
        return ["Rotation des sauvegardes suspendue : impossible d'écrire historique/rotations.csv."]

    for dossier in a_supprimer:
        try:
            shutil.rmtree(dossier)
        except OSError:
            avertissements.append(f"Une sauvegarde ancienne n'a pas pu être tournée : {dossier.name}.")
            etat = "conservée : suppression impossible"
        else:
            etat = "supprimée"
        try:
            with open(journal_rotation, "a", encoding="utf-8", newline="") as fichier:
                csv.writer(fichier, delimiter=";").writerow(
                    [datetime.now().isoformat(timespec="seconds"), dossier.name, etat, jours, semaines])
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
    while _manifeste(dossier).exists() and time.monotonic() < limite:
        # Un verrou récent : quelqu'un enregistre en ce moment même. Sans lui, c'est une panne.
        verrou = lire_verrou(dossier)
        if not verrou or verrou_abandonne(verrou, 1):
            break
        time.sleep(0.05)
    if _manifeste(dossier).exists():
        raise Erreur("REPRISE_REQUISE", "Un enregistrement précédent a été interrompu. "
                     "Rouvrez Cryothèque pour l'achever.")


def publier(lot, nouveaux, reference, journal, operation, verrou):
    """Remplace les trois classeurs après sauvegarde et applique la politique de rotation."""
    dossier = lot.dossier
    historique = dossier / "historique"
    horodatage = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    sauvegarde = historique / "sauvegardes" / f"{horodatage}_{operation}"
    temporaires = historique / "temporaire" / operation
    sauvegarde.mkdir(parents=True)
    temporaires.mkdir(parents=True)

    fichiers = {}
    for role, chemin in lot.chemins.items():
        _ecrire_sur(sauvegarde / chemin.name, lot.octets[role])
        if empreinte_fichier(sauvegarde / chemin.name) != lot.empreintes[role]:
            raise Erreur("ERREUR", f"La sauvegarde de {chemin.name} est incorrecte. Rien n'a été modifié.")
        _ecrire_sur(temporaires / chemin.name, nouveaux[role])
        # « chemin » est relatif au dossier du logiciel : Cryothèque.xlsx peut être dans le dossier parent.
        fichiers[role] = dict(nom=chemin.name, chemin=Path(os.path.relpath(chemin, dossier)).as_posix(),
                              avant=lot.empreintes[role], apres=empreinte(nouveaux[role]))
    ref_actuelle = historique / "reference.json"
    if ref_actuelle.exists():
        shutil.copy2(ref_actuelle, sauvegarde / "reference.json")

    # Dernier contrôle avant de toucher aux originaux.
    verrou.verifier()
    exiger_excel_ferme(lot.chemins)
    for role, chemin in lot.chemins.items():
        if empreinte_fichier(chemin) != lot.empreintes[role]:
            raise Erreur("SOURCE_MODIFIEE", f"{chemin.name} a été modifié pendant l'opération. "
                         "Rien n'a été écrit : relancez la commande.")

    manifeste = dict(operation=operation, fichiers=fichiers, reference=reference, journal=journal,
                     sauvegarde=sauvegarde.name)
    _remplacer_texte(_manifeste(dossier), json.dumps(manifeste, ensure_ascii=False))
    _terminer(dossier, manifeste)
    try:
        avertissements = _rotation_sauvegardes(historique, lot.parametres)
    except OSError:
        avertissements = ["Rotation des sauvegardes impossible ; les fichiers précédents ont été conservés."]
    return sauvegarde, avertissements


def _terminer(dossier, manifeste):
    """Achève une publication décrite par son manifeste (rejouable sans effet de bord)."""
    historique = dossier / "historique"
    temporaires = historique / "temporaire" / manifeste["operation"]
    a_faire = []
    for f in manifeste["fichiers"].values():
        relatif = f.get("chemin") or f["nom"]
        if relatif not in (f["nom"], f"../{f['nom']}"):
            raise Erreur("REPRISE_REQUISE", f"Chemin inattendu pour {f['nom']} dans l'enregistrement interrompu.")
        final, temp = dossier / relatif, temporaires / f["nom"]
        actuelle = empreinte_fichier(final)
        if actuelle == f["apres"]:
            continue
        if actuelle == f["avant"] and empreinte_fichier(temp) == f["apres"]:
            a_faire.append((temp, final))
            continue
        raise Erreur("REPRISE_REQUISE", f"{f['nom']} ne correspond ni à l'ancienne ni à la nouvelle version. "
                     "Rien n'est écrasé. Les originaux sont dans "
                     f"historique/sauvegardes/{manifeste['sauvegarde']}.")
    for temp, final in a_faire:
        remplacer(temp, final)
    ajouter_journal(dossier, manifeste["journal"])
    _remplacer_texte(historique / "reference.json",
                     json.dumps(manifeste["reference"], ensure_ascii=False, indent=1))
    _noter_operation_client(dossier, manifeste)
    insister(_manifeste(dossier).unlink)
    shutil.rmtree(temporaires, ignore_errors=True)


def reprendre(dossier, auteur):
    """Achève un enregistrement interrompu (panne, coupure de courant) sans intervention."""
    dossier = Path(dossier)
    if not _manifeste(dossier).exists():
        return None
    with Verrou(dossier, auteur, reprendre=True):
        if not _manifeste(dossier).exists():    # un autre programme l'a achevé entre-temps
            return None
        exiger_excel_ferme(chemins(dossier))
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
