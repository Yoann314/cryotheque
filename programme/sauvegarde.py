"""Sauvegarde portable complète et restauration dans un dossier neuf.

Une archive faite à la main contient tout. Les copies automatiques, faites toutes les quatre heures, laissent dans un
dossier voisin les états d'avant, un fichier chacun : ils ne changent plus une fois faits, donc ne partent qu'une fois.
Les relire tous à chaque copie prendrait, sur un serveur, un peu plus de temps chaque jour.
"""
import hashlib
import io
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from modeles.generateur.ecriture import NOMS_ANCIENS, NOMS_FICHIERS
from modeles.generateur.schema import ONGLETS
from . import application, classeur_rapide, fichiers as fichiers_classeurs, lecture, stockage
from .erreurs import Erreur


NOMS_CLASSEURS = {n for noms in NOMS_FICHIERS.values() for n in noms} | set(NOMS_ANCIENS[0])


HISTORIQUE = ("journal.csv", "reference.json", "rotations.csv", "labguru.json", "tournees.json", "origines.json")
NOM_ETAT = re.compile(r"\d{4}-\d{2}-\d{2}_\d{6}_[\w.-]+")
COPIE = re.compile(r"(configuration|appareil-[\w-]{1,40})\.xlsx")
VERSION = 2         # 1 : trois classeurs réunis
ETATS = "historique"        # à côté des copies automatiques


def est_classeur(nom):
    """Classeur courant de l'inventaire dans une archive : à la racine, ou dans le dossier de sa pièce."""
    return nom in NOMS_CLASSEURS or fichiers_classeurs.nom_de_classeur_sur(nom)


def _autorise(nom):
    p = PurePosixPath(nom)
    if str(p) != nom or p.is_absolute() or "\\" in nom or ".." in p.parts:
        return False
    if p.parts[0] != "historique":
        return est_classeur(nom)
    if len(p.parts) == 2:
        return p.name in HISTORIQUE
    if len(p.parts) == 3 and p.parts[1] == "journal-operations":
        return bool(stockage.NOM_JOURNAL_OPERATION.fullmatch(p.name))
    if len(p.parts) == 3 and p.parts[1] == "copies":
        return bool(COPIE.fullmatch(p.name))
    if len(p.parts) not in (4, 5) or p.parts[1] != "sauvegardes":
        return False
    dedans = "/".join(p.parts[3:])
    return dedans in ("reference.json", stockage.MANIFESTE_SAUVEGARDE) or est_classeur(dedans)


def creer(source, destination):
    """Ne remplace jamais une archive existante. Les sessions restent exclues."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or source == destination or source in destination.parents:
        raise Erreur("NON_VIDE", "Choisissez une nouvelle archive hors du dossier de travail.")
    contenu = rassembler(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    return ecrire(destination, *contenu)


def rassembler(source, telle_quelle=False, etats=True):
    """Contenu de l'archive et son manifeste, lus sous le verrou de l'inventaire.

    telle_quelle : les classeurs partent comme ils sont enregistrés, même ouverts dans Excel ou avec des
    saisies encore à confirmer. Une sauvegarde automatique ne doit pas attendre que quelqu'un ferme Excel.
    etats : joint les états d'avant ; sinon, le manifeste les nomme et copier_etats les range à côté.
    """
    source = Path(source)
    with stockage.Verrou(source, "sauvegarde", reprendre=True):
        stockage.exiger_aucune_transaction(source)
        lot, rapprochement = application.consulter(source)
        if not telle_quelle:
            stockage.exiger_excel_ferme(lot.chemins)
        if not telle_quelle and (rapprochement.conflits or rapprochement.changements):
            raise Erreur("CONFLIT", "Synchronisez les saisies Excel avant la sauvegarde.")
        fichiers = fichiers_classeurs.portables(lot)
        historique = source / "historique"
        if historique.is_symlink() or (historique / "sauvegardes").is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Le dossier historique ne doit pas être un lien symbolique.")
        candidats = [historique / n for n in HISTORIQUE]
        operations = historique / "journal-operations"
        if operations.is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Le dossier du journal ne doit pas être un lien symbolique.")
        if operations.exists():
            candidats.extend(operations.iterdir())
        sauvegardes, noms_etats = historique / "sauvegardes", []
        if not etats:       # sous le verrou : aucun n'est en train de s'écrire
            noms_etats = _etats_presents(source)
        elif sauvegardes.exists():
            candidats.extend(p for dossier in sauvegardes.iterdir() if dossier.is_dir() and not dossier.is_symlink()
                             for p in dossier.rglob("*"))
        # Une copie de contrôle identique au classeur courant se refait à la restauration : inutile de la joindre.
        presentes = {hashlib.sha256(b).hexdigest() for b in fichiers.values()}
        copies = historique / "copies"
        if copies.is_dir() and not copies.is_symlink():
            presents = [p for p in copies.iterdir() if COPIE.fullmatch(p.name)]
            empreintes = fichiers_classeurs.ensemble(stockage.empreinte_fichier, presents)
            candidats.extend(p for p, e in zip(presents, empreintes) if e not in presentes)
        noms = {p.relative_to(source).as_posix(): p for p in candidats}
        lus = fichiers_classeurs.ensemble(_lire, [p for n, p in noms.items() if _autorise(n)])
        fichiers.update((n, b) for n, b in zip((n for n in noms if _autorise(n)), lus) if b is not None)
        manifeste = dict(format="CryothequeSauvegarde", version=VERSION, inventaire=lot.inv.id, revision=lot.revision,
                         contenu=dict(nom=lot.inv.nom, appareils=len(lot.inv.appareils), boites=len(lot.inv.boites),
                                      tubes=len(lot.inv.tubes)),
                         etats=noms_etats,
                         fichiers={n: hashlib.sha256(b).hexdigest() for n, b in fichiers.items()})
        if any(stockage.empreinte_fichier(p) != lot.empreintes.get(r) for r, p in lot.chemins.items()):
            raise Erreur("SOURCE_MODIFIEE", "Un classeur a changé pendant la sauvegarde.")
    return fichiers, manifeste


def _lire(chemin):
    try:
        return chemin.read_bytes() if chemin.is_file() and not chemin.is_symlink() else None
    except FileNotFoundError:
        return None


def _etats_presents(source):
    racine = Path(source) / "historique" / "sauvegardes"
    try:
        with os.scandir(racine) as entrees:
            return sorted(e.name for e in entrees if NOM_ETAT.fullmatch(e.name) and e.is_dir(follow_symlinks=False))
    except (FileNotFoundError, NotADirectoryError):
        return []


def copier_etats(source, rangement, noms, delai=None):
    """Range à côté des archives les états d'avant qui n'y sont pas encore. Vrai si tout y est.

    Un état ne part de la sauvegarde que si l'inventaire l'a lui-même retiré à la date prévue : un historique effacé
    par accident y reste entier. delai : le reste partira la prochaine fois."""
    source, cible = Path(source), Path(rangement) / ETATS
    cible.mkdir(parents=True, exist_ok=True)
    limite = time.monotonic() + delai if delai else None
    ranges = {p.name[:-4] for p in cible.iterdir() if NOM_ETAT.fullmatch(p.name[:-4]) and p.suffix == ".zip"}
    retires = (ranges - set(noms)) & _etats_retires(source)
    a_faire = [n for n in noms if n not in ranges]
    if retires:     # avant de partir, un état rend à ceux qui restent les classeurs qu'il était seul à garder
        a_faire += [n for n in noms if n in ranges and n < max(retires) and _incomplet(source, cible, n)]
    for nom in a_faire:
        if limite and time.monotonic() > limite:
            return False
        _ranger_etat(source / "historique" / "sauvegardes" / nom, cible / f"{nom}.zip")
    for nom in retires:
        (cible / f"{nom}.zip").unlink(missing_ok=True)
    return True


def _etats_retires(source):
    """Noms des états que la rotation de l'inventaire a supprimés."""
    try:
        journal = (source / "historique" / "rotations.csv").read_text(encoding="utf-8-sig")
    except OSError:
        return set()
    return {l.split(";")[1] for l in journal.splitlines() if l.count(";") >= 2 and l.split(";")[2] == "supprimée"}


def _incomplet(source, cible, nom):
    try:
        with zipfile.ZipFile(cible / f"{nom}.zip") as z:
            return z.read(stockage.MANIFESTE_SAUVEGARDE) != (
                source / "historique" / "sauvegardes" / nom / stockage.MANIFESTE_SAUVEGARDE).read_bytes()
    except (OSError, KeyError, zipfile.BadZipFile):
        return True


def _ranger_etat(etat, archive):
    noms = [p for p in etat.rglob("*") if _autorise(f"historique/sauvegardes/{etat.name}/{p.relative_to(etat).as_posix()}")]
    contenus = [(p, b) for p, b in zip(noms, fichiers_classeurs.ensemble(_lire, noms)) if b is not None]
    if not contenus or not etat.is_dir():        # retiré entre-temps par la rotation
        return
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for p, octets in contenus:
            z.writestr(p.relative_to(etat).as_posix(), octets)
    partiel = archive.with_name(f".{uuid.uuid4().hex}.partiel")
    try:
        partiel.write_bytes(tampon.getvalue())
        stockage.remplacer(partiel, archive)
    finally:
        partiel.unlink(missing_ok=True)


def deballer_etat(archive, cible):
    """Un état rangé par copier_etats, remis en dossier."""
    with zipfile.ZipFile(archive) as z:
        noms = z.namelist()
        if any(not _autorise(f"historique/sauvegardes/{cible.name}/{n}") for n in noms) or sum(i.file_size for i in z.infolist()) > 2 * 1024**3:
            raise ValueError("état d'avant invalide")
        contenus = {n: z.read(n) for n in noms}
    for nom, octets in contenus.items():
        (cible / nom).parent.mkdir(parents=True, exist_ok=True)
        (cible / nom).write_bytes(octets)


def etats_voisins(archive, manifeste):
    """{nom: fichier} des états d'avant d'une copie automatique qui sont bien rangés à côté d'elle."""
    voisins = Path(archive).parent / ETATS
    noms = [n for n in manifeste.get("etats") or [] if isinstance(n, str) and NOM_ETAT.fullmatch(n)]
    return {n: voisins / f"{n}.zip" for n in noms if (voisins / f"{n}.zip").is_file()} if noms and voisins.is_dir() else {}


def ecrire(destination, fichiers, manifeste):
    with destination.open("xb") as fichier:
        try:
            with zipfile.ZipFile(fichier, "w", zipfile.ZIP_DEFLATED) as z:
                for nom, contenu in fichiers.items():
                    z.writestr(nom, contenu)
                z.writestr("manifeste.json", json.dumps(manifeste, ensure_ascii=False))
        except Exception:
            fichier.close()
            destination.unlink()
            raise
    return destination


def restaurer(archive, destination, etats=True):
    """Vérifie l’archive avant de créer une destination qui doit être neuve. etats : avec les états d'avant rangés à côté."""
    destination = Path(destination).absolute()
    if destination.exists():
        raise Erreur("NON_VIDE", "Le dossier de restauration doit être neuf.")
    try:
        with zipfile.ZipFile(archive) as z:
            noms = z.namelist()
            if len(noms) > 100_000 or sum(i.file_size for i in z.infolist()) > 2 * 1024**3:
                raise ValueError("archive trop volumineuse")
            if "manifeste.json" not in noms:
                return _restaurer_export(z, destination)
            if "manifeste.json" in noms and z.getinfo("manifeste.json").file_size > 16 * 1024**2:
                raise ValueError("manifeste trop volumineux")
            if len(noms) != len(set(noms)) or "manifeste.json" not in noms:
                raise ValueError("manifeste absent ou entrées en double")
            if any(not _autorise(n) for n in noms if n != "manifeste.json"):
                raise ValueError("chemin non autorisé")
            m = json.loads(z.read("manifeste.json"))
            if m.get("format") != "CryothequeSauvegarde" or m.get("version") not in (1, VERSION):
                raise ValueError("format inconnu")
            if not isinstance(m.get("inventaire"), str) or not isinstance(m.get("revision"), int):
                raise ValueError("identité ou révision absente")
            if set(m["fichiers"]) != set(noms) - {"manifeste.json"}:
                raise ValueError("liste des fichiers incohérente")
            contenus = {n: z.read(n) for n in m["fichiers"]}
            _verifier_classeurs(contenus)
            if any(hashlib.sha256(b).hexdigest() != m["fichiers"][n] for n, b in contenus.items()):
                raise ValueError("empreinte incorrecte")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as e:
        raise Erreur("FICHIERS_INVALIDES", f"Sauvegarde invalide : {e}") from e
    destination.mkdir(parents=True, exist_ok=False)
    for nom, contenu in contenus.items():
        chemin = destination / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open("xb") as f:
            f.write(contenu)
    _refaire_copies(destination)
    for nom, voisin in etats_voisins(archive, m).items() if etats else ():
        cible = destination / "historique" / "sauvegardes" / nom
        try:
            deballer_etat(voisin, cible)
        except (OSError, ValueError, zipfile.BadZipFile):     # un état abîmé ne prive pas du reste
            shutil.rmtree(cible, ignore_errors=True)
    lot = lecture.lire(destination)
    if lot.inv.id != m["inventaire"] or lot.revision != m["revision"]:
        raise Erreur("FICHIERS_INVALIDES", "Identité ou révision inattendue dans la copie restaurée.")
    return destination


def _verifier_classeurs(contenus):
    """Détails et Configuration une seule fois, puis un classeur par appareil du registre (ou, avant, tous les plans)."""
    registre = {}
    for i in (1, 2, 0):
        noms = {n[i] for n in NOMS_FICHIERS.values()} | set(NOMS_ANCIENS.get(i, ()))
        presents = [n for n in contenus if n in noms]
        if len(presents) != 1 and not (i == 0 and registre):
            raise ValueError("classeur absent ou ambigu")
        if i == 1:
            lignes = classeur_rapide.lignes_d_un_onglet(contenus[presents[0]], ONGLETS["fichiers"])
            registre = fichiers_classeurs.registre_depuis_lignes(lignes) if lignes else {}
    absents = [f["chemin"] for r, f in registre.items() if fichiers_classeurs.est_appareil(r) and f["chemin"] not in contenus]
    if absents:
        raise ValueError(f"il manque « {absents[0]} »")


def _refaire_copies(dossier):
    """Copies de contrôle des classeurs, d'après le registre : l'archive ne les contient pas en double."""
    chemins, registre, _racine = lecture.disposition(dossier)
    for role, f in registre.items():
        cible = fichiers_classeurs.copie(dossier, role)
        if not cible.exists() and stockage.empreinte_fichier(chemins[role]) == f["empreinte"]:
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(chemins[role].read_bytes())


def _restaurer_export(z, destination):
    """Un export des classeurs ne contient ni historique ni reçus de session."""
    noms = z.namelist()
    if len(set(noms)) != len(noms) or any(not est_classeur(n) for n in noms):
        raise ValueError("archive de classeurs invalide")
    contenus = {n: z.read(n) for n in noms}
    _verifier_classeurs(contenus)
    destination.mkdir(parents=True, exist_ok=False)
    for nom, contenu in contenus.items():
        (destination / nom).parent.mkdir(exist_ok=True)
        with (destination / nom).open("xb") as f:
            f.write(contenu)
    _refaire_copies(destination)
    lot = lecture.lire(destination)
    historique = destination / "historique"
    historique.mkdir(exist_ok=True)
    if not lot.ancien:      # un export d'avant est converti à la première ouverture : elle écrira sa référence
        (historique / "reference.json").write_text(json.dumps(application.reference_de(lot.inv, lot.revision),
                                                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return destination
