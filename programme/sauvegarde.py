"""Sauvegarde portable complète et restauration dans un dossier neuf."""
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

from modeles.generateur.ecriture import NOMS_ANCIENS, NOMS_FICHIERS
from modeles.generateur.schema import ONGLETS
from . import application, classeur_rapide, fichiers as fichiers_classeurs, lecture, stockage
from .erreurs import Erreur


NOMS_CLASSEURS = {n for noms in NOMS_FICHIERS.values() for n in noms} | set(NOMS_ANCIENS[0])


HISTORIQUE = ("journal.csv", "reference.json", "rotations.csv", "labguru.json", "tournees.json", "origines.json")
COPIE = re.compile(r"(configuration|appareil-[\w-]{1,40})\.xlsx")
VERSION = 2         # 1 : trois classeurs réunis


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
        sauvegardes = historique / "sauvegardes"
        if sauvegardes.exists():
            candidats.extend(p for dossier in sauvegardes.iterdir() if dossier.is_dir() and not dossier.is_symlink()
                             for p in dossier.rglob("*"))
        # Une copie de contrôle identique au classeur courant se refait à la restauration : inutile de la joindre.
        presentes = {hashlib.sha256(b).hexdigest() for b in fichiers.values()}
        copies = historique / "copies"
        if copies.is_dir() and not copies.is_symlink():
            candidats.extend(p for p in copies.iterdir() if stockage.empreinte_fichier(p) not in presentes)
        for p in candidats:
            nom = p.relative_to(source).as_posix()
            if _autorise(nom) and p.is_file() and not p.is_symlink():
                fichiers[nom] = p.read_bytes()
        manifeste = dict(format="CryothequeSauvegarde", version=VERSION, inventaire=lot.inv.id, revision=lot.revision,
                         fichiers={n: hashlib.sha256(b).hexdigest() for n, b in fichiers.items()})
        if any(stockage.empreinte_fichier(p) != lot.empreintes.get(r) for r, p in lot.chemins.items()):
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
