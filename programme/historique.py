"""Consultation et chargement isolé des états conservés dans les sauvegardes."""

import hashlib
import re
import shutil
import tempfile
from pathlib import Path

from . import lecture
from .erreurs import Erreur
from .rapprochement import rapprocher


ROLES = ("plans", "details", "configuration")
NOM_SAUVEGARDE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}_.+$")


def _chemin(dossier, ident):
    ident = str(ident or "")
    if not ident or Path(ident).name != ident or ident in (".", ".."):
        raise Erreur("USAGE", "Identifiant de sauvegarde invalide.")
    racine = (Path(dossier) / "historique" / "sauvegardes").resolve()
    chemin = (racine / ident).resolve()
    if chemin.parent != racine or not chemin.is_dir():
        raise Erreur("INTROUVABLE", f"Sauvegarde « {ident} » introuvable.")
    try:
        fichiers = lecture.chemins(chemin)
    except Erreur:
        raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » ne contient pas les trois classeurs.")
    if any(fichier.is_symlink() or fichier.resolve().parent != chemin for fichier in fichiers.values()):
        raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » contient un lien vers un fichier externe.")
    ref = chemin / "reference.json"
    if ref.is_symlink():
        raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » contient un lien technique externe.")
    return chemin, fichiers


def empreinte(dossier, ident):
    """Empreinte des trois classeurs : elle lie l'aperçu à sa source précise."""
    chemin, fichiers = _chemin(dossier, ident)
    h = hashlib.sha256()
    for role in ROLES:
        fichier = fichiers[role]
        h.update(f"{role}:{fichier.name}".encode("utf-8"))
        h.update(b"\0")
        with open(fichier, "rb") as f:
            for bloc in iter(lambda: f.read(1024 * 1024), b""):
                h.update(bloc)
    reference = chemin / "reference.json"
    h.update(b"reference.json\0")
    if reference.is_file():
        with open(reference, "rb") as f:
            for bloc in iter(lambda: f.read(1024 * 1024), b""):
                h.update(bloc)
    else:
        h.update(b"absente")
    return h.hexdigest()


def lister(dossier):
    """Liste les sauvegardes lisibles, de la plus récente à la plus ancienne."""
    racine = Path(dossier) / "historique" / "sauvegardes"
    if not racine.is_dir():
        return []
    lignes = []
    for chemin in racine.iterdir():
        if not NOM_SAUVEGARDE.fullmatch(chemin.name):
            continue
        try:
            _chemin(dossier, chemin.name)
        except Erreur:
            continue
        date_texte, heure, operation = chemin.name.split("_", 2)
        lignes.append(dict(id=chemin.name, date=f"{date_texte} {heure[:2]}:{heure[2:4]}:{heure[4:6]}",
                           operation=operation, modifie_le=chemin.stat().st_mtime))
    return sorted(lignes, key=lambda x: (x["date"], x["id"]), reverse=True)


def lire(dossier, ident, empreinte_attendue=None):
    """Charge les classeurs de sauvegarde sans modifier l'inventaire courant."""
    chemin, fichiers = _chemin(dossier, ident)
    actuelle = empreinte(dossier, ident)
    if empreinte_attendue and actuelle != empreinte_attendue:
        raise Erreur("SOURCE_MODIFIEE", "La sauvegarde a changé depuis l'aperçu. Recommencez.")
    with tempfile.TemporaryDirectory(prefix="cryotheque-historique-") as temporaire:
        cible = Path(temporaire)
        for role in ROLES:
            shutil.copyfile(fichiers[role], cible / fichiers[role].name)
        ref = chemin / "reference.json"
        if ref.is_file():
            (cible / "historique").mkdir()
            shutil.copyfile(ref, cible / "historique" / "reference.json")
        lot = lecture.lire(cible)
        r = rapprocher(lot)
        if r.conflits:
            raise Erreur("FICHIERS_INVALIDES", "La sauvegarde contient des conflits et ne peut pas être restaurée.",
                         r.conflits)
        lot.inv = r.apres
        return lot
