"""Fichiers livrés avec le programme : sur le disque, ou dans l'archive cryotheque.pyz."""
import importlib
import io
import threading
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
_memoire = None
_archive_lue = None
_verrou = threading.Lock()
origine = None          # là où l'archive est posée pour l'équipe, quand c'est sa copie sur cet ordinateur qui tourne


def archive():
    """Chemin de l'archive d'où tourne le programme, ou None."""
    return getattr(__loader__, "archive", None)


def posee():
    """Chemin de l'archive de l'équipe, celle qu'une mise à jour remplace, ou None."""
    return archive() and (origine or archive())


def lire(nom):
    """Octets d'un fichier livré, par exemple « interface/index.html »."""
    if _memoire is not None:
        with _verrou:
            return _memoire.read(nom)
    try:
        return (RACINE / nom).read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        if not archive():
            raise
        z = _lue()
        with _verrou:
            return z.read(nom)


def _lue():
    """L'archive, lue une seule fois : sur un serveur, la rouvrir pour chaque fichier de la page se voit."""
    global _archive_lue
    with _verrou:
        if _archive_lue is None:
            _archive_lue = zipfile.ZipFile(io.BytesIO(Path(archive()).read_bytes()))
    return _archive_lue


def figer():
    """Garde l'archive et tous ses modules en mémoire : le fichier peut alors être remplacé pendant la marche.

    Sans cela, Python irait chercher plus tard un module à la place qu'il occupait dans l'ancien fichier.
    """
    global _memoire
    if not archive() or _memoire is not None:
        return
    memoire = zipfile.ZipFile(io.BytesIO(Path(archive()).read_bytes()))
    for nom in memoire.namelist():
        if not nom.endswith(".py") or nom.endswith("__main__.py"):
            continue
        module = nom[:-3].replace("/", ".")
        try:
            importlib.import_module(module[:-9] if module.endswith(".__init__") else module)
        except Exception:  # modules facultatifs d'openpyxl (numpy, pandas…)
            pass
    _memoire = memoire
