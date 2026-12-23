"""Verrou, sauvegardes, publication des classeurs, journal et reprise."""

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
from .fichiers import nom_portable, octets_sains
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
    temoins, trouvees = {}, set()
    for chemin in chemins.values():
        if chemin.parent not in temoins:
            try:
                noms = os.listdir(chemin.parent)
            except OSError:
                noms = ()
            temoins[chemin.parent] = {unicodedata.normalize("NFC", n) for n in noms if n.startswith(("~$", ".~lock."))}
        nom = unicodedata.normalize("NFC", chemin.name)
        trouvees |= {f"~${nom}", f"~${nom[2:]}", f".~lock.{nom}#"} & temoins[chemin.parent]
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
    try:
        _mettre_a_l_abri(historique.parent, a_supprimer)
    except (OSError, ValueError, Erreur):
        return ["Rotation des sauvegardes suspendue : une sauvegarde à garder n'a pas pu être complétée."]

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


MANIFESTE_SAUVEGARDE = "manifeste.json"


def _relatif(chemin, dossier):
    return Path(os.path.relpath(chemin, dossier)).as_posix()


def _chemin_permis(relatif):
    """« Nom.xlsx » ou « pièce/Nom.xlsx », dans le dossier du logiciel ou dans son parent : rien d'autre."""
    morceaux = relatif.split("/")
    if morceaux[0] == "..":
        morceaux = morceaux[1:]
    return (1 <= len(morceaux) <= 2 and morceaux[-1].endswith(".xlsx") and "\\" not in relatif
            and all(m not in ("", ".", "..") for m in morceaux))


def publier(lot, nouveaux, retraits, reference, journal, operation, verrou):
    """Remplace les classeurs touchés, d'un seul tenant, après avoir sauvegardé leur version actuelle.

    nouveaux : {rôle: (chemin, octets)} ; retraits : {rôle: chemin} des classeurs qui disparaissent (appareil
    archivé, renommé ou changé de pièce, ancien classeur unique). Les autres classeurs ne sont ni lus ni écrits.
    """
    dossier = lot.dossier
    historique = dossier / "historique"
    horodatage = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    sauvegarde = historique / "sauvegardes" / f"{horodatage}_{operation}"
    temporaires = historique / "temporaire" / operation
    anciens = dict(retraits)
    for role, (chemin, _octets) in nouveaux.items():
        if lot.empreintes.get(role) and role not in anciens:
            anciens[role] = lot.chemins[role]
    exiger_excel_ferme({**anciens, **{role: chemin for role, (chemin, _octets) in nouveaux.items()}})
    sauvegarde.mkdir(parents=True)
    temporaires.mkdir(parents=True)

    # La sauvegarde garde la version précédente de chaque classeur touché ; son manifeste dit où sont les autres.
    gardes = {}
    for role, chemin in lot.chemins.items():
        nom, octets = nom_portable(lot, role), octets_sains(lot, role)
        ici = role in anciens or role in lot.ecarts
        if octets is None:
            continue
        gardes[role] = dict(chemin=nom, empreinte=empreinte(octets), ici=ici)
        if ici:
            (sauvegarde / nom).parent.mkdir(exist_ok=True)
            _ecrire_sur(sauvegarde / nom, octets)
            if empreinte_fichier(sauvegarde / nom) != gardes[role]["empreinte"]:
                raise Erreur("ERREUR", f"La sauvegarde de {chemin.name} est incorrecte. Rien n'a été modifié.")
            if role in lot.ecarts and lot.octets.get(role):      # tel qu'il a été trouvé, pour qui voudrait y regarder
                _ecrire_sur(sauvegarde / f"{nom[:-5]} (abîmé).xlsx", lot.octets[role])
    ref_actuelle = historique / "reference.json"
    if ref_actuelle.exists():
        shutil.copy2(ref_actuelle, sauvegarde / "reference.json")
    if not lot.ancien:
        _remplacer_texte(sauvegarde / MANIFESTE_SAUVEGARDE, json.dumps(
            dict(format=1, inventaire=lot.inv.id, fichiers=gardes), ensure_ascii=False, indent=1))

    fichiers = {}
    for role, (chemin, octets) in nouveaux.items():
        temp = role.replace(":", "-") + ".xlsx"
        _ecrire_sur(temporaires / temp, octets)
        remplace = role not in retraits and lot.empreintes.get(role)
        fichiers[role] = dict(nom=chemin.name, chemin=_relatif(chemin, dossier), temp=temp,
                              avant=lot.empreintes[role] if remplace else None, apres=empreinte(octets))
    for role, chemin in retraits.items():
        if lot.empreintes.get(role):
            fichiers["retrait:" + role] = dict(nom=chemin.name, chemin=_relatif(chemin, dossier),
                                               avant=lot.empreintes[role], apres=None)

    # Dernier contrôle avant de toucher aux originaux.
    verrou.verifier()
    exiger_excel_ferme({**anciens, **{role: chemin for role, (chemin, _octets) in nouveaux.items()}})
    for f in fichiers.values():
        if empreinte_fichier(dossier / f["chemin"]) != f["avant"]:
            raise Erreur("SOURCE_MODIFIEE", f"{f['nom']} a été modifié pendant l'opération. "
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
    poses, effaces = [], []
    for role, f in manifeste["fichiers"].items():
        relatif = f.get("chemin") or f["nom"]
        if not _chemin_permis(relatif) or relatif.split("/")[-1] != f["nom"]:
            raise Erreur("REPRISE_REQUISE", f"Chemin inattendu pour {f['nom']} dans l'enregistrement interrompu.")
        final, temp = dossier / relatif, temporaires / Path(f.get("temp") or f["nom"]).name
        actuelle = empreinte_fichier(final)
        if f["apres"] is not None:
            poses.append((role, temp, final, f["apres"], actuelle == f["apres"]))
        if actuelle == f["apres"]:
            continue
        if actuelle == f["avant"] and (f["apres"] is None or empreinte_fichier(temp) == f["apres"]):
            if f["apres"] is None:
                effaces.append(final)
            continue
        raise Erreur("REPRISE_REQUISE", f"{f['nom']} ne correspond ni à l'ancienne ni à la nouvelle version. "
                     "Rien n'est écrasé. Les originaux sont dans "
                     f"historique/sauvegardes/{manifeste['sauvegarde']}.")
    # Copie de contrôle d'abord : quoi qu'il arrive ensuite à un classeur, le logiciel sait le refaire.
    copies = historique / "copies"
    for role, temp, final, apres, deja in poses:
        if role in ("plans", "details"):
            continue
        copies.mkdir(exist_ok=True)
        cible = copies / (role.replace(":", "-") + ".xlsx")
        if empreinte_fichier(cible) != apres:
            provisoire = cible.with_name(cible.name + ".tmp")
            shutil.copyfile(final if deja else temp, provisoire)
            remplacer(provisoire, cible)
    # Détails en dernier : son registre décrit tous les autres.
    for role, temp, final, _apres, deja in sorted(poses, key=lambda x: x[0] == "details"):
        if not deja:
            final.parent.mkdir(exist_ok=True)
            remplacer(temp, final)
    for final in effaces:
        insister(lambda final=final: final.unlink(missing_ok=True))
        if final.parent.resolve() not in (dossier.resolve(), dossier.resolve().parent):
            try:
                final.parent.rmdir()        # pièce vidée : son dossier part, sauf s'il contient autre chose
            except OSError:
                pass
    ajouter_journal(dossier, manifeste["journal"])
    _remplacer_texte(historique / "reference.json",
                     json.dumps(manifeste["reference"], ensure_ascii=False, indent=1))
    _noter_operation_client(dossier, manifeste)
    insister(_manifeste(dossier).unlink)
    shutil.rmtree(temporaires, ignore_errors=True)


def lire_manifeste(sauvegarde):
    """{rôle: {chemin, empreinte, ici}} d'une sauvegarde partielle ; None pour une sauvegarde complète d'avant."""
    try:
        lu = json.loads((Path(sauvegarde) / MANIFESTE_SAUVEGARDE).read_text(encoding="utf-8"))
        fichiers = lu["fichiers"]
        if all(_chemin_permis(f["chemin"]) and not f["chemin"].startswith("..") for f in fichiers.values()):
            return fichiers
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {Path(sauvegarde).name} » est illisible.")


def _sauvegardes_datees(historique):
    racine = historique / "sauvegardes"
    if not racine.is_dir():
        return []
    return sorted(d for d in racine.iterdir() if d.is_dir() and not d.is_symlink() and _date_dossier_sauvegarde(d))


def retrouver_octets(dossier, role, empreinte_voulue, sans=()):
    """Octets d'un classeur d'après son empreinte : copie de contrôle, puis sauvegardes, de la plus récente à la
    plus ancienne. None s'ils n'existent plus nulle part."""
    historique = Path(dossier) / "historique"
    candidats = [historique / "copies" / (role.replace(":", "-") + ".xlsx")]
    for d in reversed(_sauvegardes_datees(historique)):
        if d.name in sans:
            continue
        try:
            f = (lire_manifeste(d) or {}).get(role)
        except Erreur:
            continue
        if f and f.get("ici") and f["empreinte"] == empreinte_voulue:
            candidats.append(d / f["chemin"])
    for chemin in candidats:
        try:
            octets = chemin.read_bytes()
        except OSError:
            continue
        if empreinte(octets) == empreinte_voulue:
            return octets
    return None


def _mettre_a_l_abri(dossier, a_supprimer):
    """Avant d'effacer des sauvegardes, rend à celles qui restent les classeurs qu'elles seules gardaient encore."""
    partantes = {d.name for d in a_supprimer}
    for d in reversed(_sauvegardes_datees(dossier / "historique")):
        if d.name in partantes:
            continue
        fichiers, change = lire_manifeste(d) or {}, False
        for role, f in fichiers.items():
            if f.get("ici") or retrouver_octets(dossier, role, f["empreinte"], partantes) is not None:
                continue
            octets = retrouver_octets(dossier, role, f["empreinte"])
            if octets is None:
                continue
            (d / f["chemin"]).parent.mkdir(exist_ok=True)
            _ecrire_sur(d / f["chemin"], octets)
            f["ici"] = change = True
        if change:
            lu = json.loads((d / MANIFESTE_SAUVEGARDE).read_text(encoding="utf-8"))
            _remplacer_texte(d / MANIFESTE_SAUVEGARDE, json.dumps(dict(lu, fichiers=fichiers), ensure_ascii=False, indent=1))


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
