"""Sauvegarde portable complète et restauration dans un dossier neuf."""
import hashlib
import json
import zipfile
from pathlib import Path, PurePosixPath

from modeles.generateur.ecriture import NOMS_ANCIENS, NOMS_FICHIERS
from . import application, excel, lecture, metier, stockage
from .erreurs import Erreur


NOMS_CLASSEURS = {n for noms in NOMS_FICHIERS.values() for n in noms} | set(NOMS_ANCIENS[0])


HISTORIQUE = ("journal.csv", "reference.json", "rotations.csv", "labguru.json", "tournees.json")


def _autorise(nom):
    p = PurePosixPath(nom)
    if str(p) != nom or p.is_absolute() or "\\" in nom or ".." in p.parts:
        return False
    if len(p.parts) == 1:
        return nom in NOMS_CLASSEURS
    if len(p.parts) == 2:
        return p.parts[0] == "historique" and p.name in HISTORIQUE
    if len(p.parts) == 3 and p.parts[:2] == ("historique", "journal-operations"):
        return bool(stockage.NOM_JOURNAL_OPERATION.fullmatch(p.name))
    return (len(p.parts) == 4 and p.parts[:2] == ("historique", "sauvegardes")
            and p.name in NOMS_CLASSEURS | {"reference.json"})


def creer(source, destination):
    """Ne remplace jamais une archive existante. Les sessions restent exclues."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or source == destination or source in destination.parents:
        raise Erreur("NON_VIDE", "Choisissez une nouvelle archive hors du dossier de travail.")
    contenu = rassembler(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    return ecrire(destination, *contenu)


def rassembler(source, telle_quelle=False):
    """Contenu de l'archive et son manifeste, lus sous le verrou de l'inventaire.

    telle_quelle : les classeurs partent comme ils sont enregistrés, même ouverts dans Excel ou avec des
    saisies encore à confirmer. Une sauvegarde automatique ne doit pas attendre que quelqu'un ferme Excel.
    """
    source = Path(source)
    with stockage.Verrou(source, "sauvegarde", reprendre=True):
        stockage.exiger_aucune_transaction(source)
        lot, rapprochement = application.consulter(source)
        if not telle_quelle:
            stockage.exiger_excel_ferme(lot.chemins)
        if not telle_quelle and (rapprochement.conflits or rapprochement.changements):
            raise Erreur("CONFLIT", "Synchronisez les saisies Excel avant la sauvegarde.")
        fichiers = {p.name: lot.octets[role] for role, p in lot.chemins.items()}
        historique = source / "historique"
        if historique.is_symlink() or (historique / "sauvegardes").is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Le dossier historique ne doit pas être un lien symbolique.")
        candidats = [historique / n for n in HISTORIQUE]
        operations = historique / "journal-operations"
        if operations.is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Le dossier du journal ne doit pas être un lien symbolique.")
        if operations.exists():
            candidats.extend(operations.iterdir())
        sauvegardes = historique / "sauvegardes"
        if sauvegardes.exists():
            candidats.extend(p for dossier in sauvegardes.iterdir() if dossier.is_dir() and not dossier.is_symlink()
                             for p in dossier.iterdir())
        for p in candidats:
            nom = p.relative_to(source).as_posix()
            if _autorise(nom) and p.is_file() and not p.is_symlink():
                fichiers[nom] = p.read_bytes()
        manifeste = dict(format="CryothequeSauvegarde", version=1, inventaire=lot.inv.id, revision=lot.revision,
                         fichiers={n: hashlib.sha256(b).hexdigest() for n, b in fichiers.items()})
        if any(stockage.empreinte_fichier(p) != lot.empreintes[r] for r, p in lot.chemins.items()):
            raise Erreur("SOURCE_MODIFIEE", "Un classeur a changé pendant la sauvegarde.")
    return fichiers, manifeste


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


def restaurer(archive, destination):
    """Vérifie l’archive avant de créer une destination qui doit être neuve."""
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
            if m.get("format") != "CryothequeSauvegarde" or m.get("version") != 1:
                raise ValueError("format inconnu")
            if not isinstance(m.get("inventaire"), str) or not isinstance(m.get("revision"), int):
                raise ValueError("identité ou révision absente")
            if set(m["fichiers"]) != set(noms) - {"manifeste.json"}:
                raise ValueError("liste des fichiers incohérente")
            racine = {n for n in noms if "/" not in n}
            for i in range(3):
                noms_role = {noms_langue[i] for noms_langue in NOMS_FICHIERS.values()} | set(NOMS_ANCIENS.get(i, ()))
                if len(racine & noms_role) != 1:
                    raise ValueError("classeur absent ou ambigu")
            contenus = {n: z.read(n) for n in m["fichiers"]}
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
    lot = lecture.lire(destination)
    if lot.inv.id != m["inventaire"] or lot.revision != m["revision"]:
        raise Erreur("FICHIERS_INVALIDES", "Identité ou révision inattendue dans la copie restaurée.")
    return destination


def _restaurer_export(z, destination):
    """Un export des trois classeurs ne contient ni historique ni reçus de session."""
    noms = z.namelist()
    if len(noms) != 3 or len(set(noms)) != 3 or any(n not in NOMS_CLASSEURS for n in noms):
        raise ValueError("archive de classeurs invalide")
    for i in range(3):
        noms_role = {n[i] for n in NOMS_FICHIERS.values()} | set(NOMS_ANCIENS.get(i, ()))
        if len(set(noms) & noms_role) != 1:
            raise ValueError("classeur absent ou ambigu")
    contenus = {n: z.read(n) for n in noms}
    destination.mkdir(parents=True, exist_ok=False)
    for nom, contenu in contenus.items():
        with (destination / nom).open("xb") as f:
            f.write(contenu)
    lot = lecture.lire(destination)
    photo = metier.photo(lot.inv)
    _, zones = excel.construire_plans(lot, lot.inv, set(), lot.revision, lot.inv.auteur)
    reference = dict(inventaire_id=lot.inv.id, revision=lot.revision, boites=photo["boites"],
                     objets_poses=photo["objets_poses"],
                     tags=photo["tags"], configuration=photo["config"], zones_plans=zones)
    historique = destination / "historique"
    historique.mkdir(exist_ok=True)
    (historique / "reference.json").write_text(json.dumps(reference, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return destination
