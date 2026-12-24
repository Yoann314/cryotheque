"""Les noms accentués sur un serveur ouvert depuis un Mac, et le Python du paquet gardé sur ce Mac.

« é » s'écrit de deux façons : un signe (NFC) ou deux (NFD). Un disque de Mac accepte les deux. Un partage SMB
monté par macOS ne donne et ne retrouve que la seconde : « Cryothèque.xlsx », écrit dans le programme avec la
première, y est « introuvable ». Le Finder convertit toujours ; Python, jamais. On le fait donc ici, pour les
seuls chemins de ce partage : le programme voit NFC partout, le système reçoit NFD.
"""
import builtins
import functools
import io
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOCAUX = {"apfs", "hfs"}
UN_CHEMIN = ("stat", "lstat", "open", "mkdir", "rmdir", "unlink", "remove", "utime", "chmod", "access", "chdir",
             "statvfs", "truncate", "readlink", "chflags")
DEUX_CHEMINS = ("replace", "rename", "link")
_racines = []


def _nfc(texte):
    return texte if texte.isascii() else unicodedata.normalize("NFC", texte)


def _concerne(texte):
    if not os.path.isabs(texte):
        return True         # nom seul, donné avec le descripteur de son dossier
    nfc = _nfc(texte)
    return any(nfc == r or nfc.startswith(r.rstrip("/") + "/") for r in _racines)


def natif(chemin):
    """Le chemin tel que le système le retrouve ; inchangé hors du partage."""
    if not _racines or not isinstance(chemin, (str, os.PathLike)):
        return chemin
    texte = os.fspath(chemin)
    if isinstance(texte, bytes) or texte.isascii() or not _concerne(texte):
        return chemin
    return unicodedata.normalize("NFD", texte)


class _Entree:
    """Une entrée de os.scandir dont le nom est en NFC."""
    def __init__(self, entree):
        self._entree, self.name, self.path = entree, _nfc(entree.name), _nfc(entree.path)

    def __fspath__(self):
        return self.path

    def __getattr__(self, nom):
        return getattr(self._entree, nom)


class _Entrees:
    def __init__(self, lecteur):
        self._lecteur = lecteur

    def __iter__(self):
        return self

    def __next__(self):
        return _Entree(next(self._lecteur))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._lecteur.close()


def _liste_convertie(chemin):
    if isinstance(chemin, int):
        return True
    texte = os.fspath(chemin)
    return isinstance(texte, str) and _concerne(texte)


def activer(racine):
    """Convertit, dans ce processus, les noms de tout ce qui est sous `racine`. Rend de quoi revenir en arrière."""
    racine = _nfc(str(racine))
    if _racines:
        if racine not in _racines:
            _racines.append(racine)
        return lambda: None
    _racines.append(racine)
    avant = [(os, nom, getattr(os, nom)) for nom in (*UN_CHEMIN, *DEUX_CHEMINS, "listdir", "scandir")
             if hasattr(os, nom)] + [(builtins, "open", builtins.open), (io, "open", io.open)]

    def un(f):
        @functools.wraps(f)
        def appel(chemin, *a, **k):
            return f(natif(chemin), *a, **k)
        return appel

    def deux(f):
        @functools.wraps(f)
        def appel(source, cible, *a, **k):
            return f(natif(source), natif(cible), *a, **k)
        return appel

    def listdir(chemin="."):
        noms = origine["listdir"](natif(chemin))
        return [_nfc(n) if isinstance(n, str) else n for n in noms] if _liste_convertie(chemin) else noms

    def scandir(chemin="."):
        lecteur = origine["scandir"](natif(chemin))
        return _Entrees(lecteur) if _liste_convertie(chemin) else lecteur

    origine = {nom: f for module, nom, f in avant if module is os}
    # shutil et os.walk demandent si ces fonctions acceptent un descripteur, en les cherchant dans ces ensembles.
    ensembles = [getattr(os, n) for n in ("supports_dir_fd", "supports_fd", "supports_follow_symlinks",
                                          "supports_effective_ids") if hasattr(os, n)]
    ajouts = []
    for module, nom, f in avant:
        neuf = {"listdir": listdir, "scandir": scandir}.get(nom) or (deux(f) if nom in DEUX_CHEMINS else un(f))
        setattr(module, nom, neuf)
        for e in ensembles:
            if module is os and f in e:
                e.add(neuf)
                ajouts.append((e, neuf))

    def defaire():
        _racines.clear()
        for module, nom, f in avant:
            setattr(module, nom, f)
        for e, neuf in ajouts:
            e.discard(neuf)
    return defaire


def montage(chemin):
    """(point de montage, système de fichiers) du chemin, sur un Mac."""
    chemin = _nfc(os.path.abspath(str(chemin)))
    try:
        sortie = subprocess.run(["/sbin/mount"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    trouve = None
    for ligne in sortie.splitlines():       # « //personne@serveur/partage on /Volumes/partage (smbfs, nodev) »
        tete, _, options = ligne.rpartition(" (")
        point = _nfc(tete.partition(" on ")[2])
        if point and (chemin + "/").startswith(point.rstrip("/") + "/") and (not trouve or len(point) >= len(trouve[0])):
            trouve = point, options.split(",")[0].strip(") ")
    return trouve


def preparer(*chemins):
    """Au lancement, sur un Mac : adapte les noms si un de ces chemins est sur un serveur. Rend le premier."""
    if sys.platform == "darwin":
        for chemin in filter(None, chemins):
            trouve = montage(chemin)
            if trouve and trouve[1] not in LOCAUX:
                activer(trouve[0])
    return lisible(chemins[0])


def lisible(chemin):
    """Le chemin tel que le programme l'écrit et le compare ; inchangé hors du partage."""
    if not _racines or not isinstance(chemin, (str, Path)) or not _concerne(str(chemin)):
        return chemin
    return type(chemin)(_nfc(str(chemin)))


# --- Le Python du paquet, gardé sur ce Mac -------------------------------------------

def _cache():
    return Path.home() / "Library" / "Caches" / "Cryotheque"


def _bloque(fichier):
    """Le fichier porte-t-il encore la marque des téléchargements de macOS ?"""
    if sys.platform != "darwin":
        return False
    return subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", str(natif(fichier))],
                          capture_output=True, timeout=30).returncode == 0


def garder_python(executable=None, cache=None):
    """Copie le Python du serveur sur ce Mac : le lanceur le prend la fois suivante, au lieu de lire
    un par un des centaines de petits fichiers à travers le réseau. Il est refait quand celui du serveur change."""
    source = Path(executable or sys.executable)     # …/logiciel/python/mac-aarch64/bin/python3.14
    cache = Path(cache or _cache())
    base = source.parent.parent
    if base.parent.name != "python" or base.parent.parent.name != "logiciel":
        return None
    if _bloque(source) or any(_bloque(f) for f in base.glob("lib/python3*/lib-dynload/zlib*.so")):
        return None         # la copie garderait la marque : macOS refuserait ses modules un par un
    etat = source.stat()
    cle = f"{int(etat.st_mtime)}-{etat.st_size}"
    cible = cache / f"python-{cle}"
    if (cible / "complet").exists():
        partager_python(base, cle, cible)
        return cible
    cache.mkdir(parents=True, exist_ok=True)
    provisoire = cache / f"{cible.name}.{os.getpid()}.tmp"
    try:
        fichiers = []
        for dossier, sous, noms in os.walk(base):
            sous[:] = [s for s in sous if s != "__pycache__"]
            vers = provisoire / Path(dossier).relative_to(base)
            vers.mkdir(parents=True, exist_ok=True)
            fichiers += [(Path(dossier) / n, vers / n) for n in noms]

        def copier(paire):
            shutil.copyfile(*paire)
            paire[1].chmod(paire[0].stat().st_mode & 0o777)
        with ThreadPoolExecutor(8) as equipe:
            list(equipe.map(copier, fichiers))
        (provisoire / "complet").write_text(str(len(fichiers)), encoding="utf-8")
        if cible.exists():      # copie incomplète d'une autre fois
            shutil.rmtree(cible, ignore_errors=True)
        provisoire.rename(cible)
        for vieux in cache.glob("python-*"):
            if vieux != cible and not vieux.name.endswith(".tmp"):
                shutil.rmtree(vieux, ignore_errors=True)
        partager_python(base, cle, cible)
        return cible
    finally:
        shutil.rmtree(provisoire, ignore_errors=True)


def partager_python(base, cle, local):
    """Pose à côté du Python du serveur une archive de la copie : la première ouverture d'un collègue lit un seul
    fichier au lieu de centaines."""
    archive = base.with_name(f"{base.name}-{cle}.tgz")
    if archive.exists():
        return
    provisoire = archive.with_name(f".{archive.name}.{os.getpid()}.tmp")
    try:
        with open(provisoire, "wb") as sortie, tarfile.open(fileobj=sortie, mode="w:gz", compresslevel=3) as t:
            t.add(local, arcname=".")
        os.replace(provisoire, archive)
        for vieille in base.parent.glob(f"{base.name}-*.tgz"):
            if vieille != archive:
                vieille.unlink(missing_ok=True)
    except OSError:
        pass        # serveur plein ou en lecture seule : chacun lira les fichiers un par un, la première fois
    finally:
        provisoire.unlink(missing_ok=True)


def garder_python_ensuite(delai=5, attendre=False):
    """En arrière-plan, une fois l'inventaire affiché. Sans effet hors d'un serveur ouvert depuis un Mac."""
    if sys.platform != "darwin" or not _racines:
        return

    def faire():
        try:
            garder_python()
        except (OSError, subprocess.SubprocessError):
            pass            # disque plein, serveur coupé : on lira encore sur le serveur
    if attendre:
        return faire()
    minuteur = threading.Timer(delai, faire)
    minuteur.daemon = True
    minuteur.start()
