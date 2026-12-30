"""Le Python livré avec le logiciel : ses versions, ses empreintes, et sa mise à jour.

Une nouvelle version se pose à côté de l'ancienne, jamais à sa place : un collègue qui a l'application ouverte ne perd
aucun fichier. logiciel/python/<système>.txt dit au lanceur laquelle prendre ; s'il ne peut pas, il prend celle d'origine.

    python/mac-aarch64/                         celle du téléchargement
    python/mac-aarch64.txt                      « 3.14.12-20270115 »
    python/nouveau-mac-aarch64-3.14.12-20270115.tgz     Mac et Linux : un seul fichier, déplié sur chaque ordinateur
    python/nouveau-windows-amd64-3.14.12-20270115/      Windows : un petit dossier, pris là où il est

Chaque ordinateur ne prépare que le Python de son propre système : il est le seul à pouvoir l'essayer.
"""
import hashlib
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from .erreurs import Erreur
from .fichiers import ensemble

# Les lanceurs appellent python3.14 : passer à 3.15 demandera de les changer d'abord.
VERSION, EDITION = "3.14.11", "20261215"
PREMIERE = "3.14.11-20261215"       # celle des téléchargements qui ne disent pas la leur
WINDOWS = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embeddable-"
AUTRES = f"https://github.com/astral-sh/python-build-standalone/releases/download/{EDITION}/cpython-{VERSION}%2B{EDITION}-"
FIN = "-install_only_stripped.tar.gz"
# système → (adresse, empreinte SHA-256)
ARCHIVES = {
    "mac-aarch64": (AUTRES + "aarch64-apple-darwin" + FIN, "31560ea435133f1f81691492e56a84471e618ce242a835eb87e24c79c57c993c"),
    "mac-x86_64": (AUTRES + "x86_64-apple-darwin" + FIN, "9e108fdb39f20ebcd1e618c3ece8d34e9b98731429e5f81729c867e94604b191"),
    "windows-amd64": (WINDOWS + "amd64.zip", "516a66eb4ac3e0ae7d3ec16ae637f7857b4e7e50bfd7655a66a3c483cfbc8c47"),
    "windows-arm64": (WINDOWS + "arm64.zip", "1ee103a939207ca6a08889709bdb9b671cad97e15b41a67100794fcdac8cf915"),
    "linux-x86_64": (AUTRES + "x86_64-unknown-linux-gnu" + FIN, "af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19"),
}
NOM = re.compile(r"\d+\.\d+\.\d+-\d{8}")
TAILLE_MAX = 80_000_000
SON_NOM = "version.txt"         # dans le dossier livré, à partir de la 0.6.6
OUBLI = 90 * 86400              # s : un Python déplié sur cet ordinateur et plus jamais ouvert est effacé

INUTILES = ("python/share/", "python/include/", "python/lib/tcl", "python/lib/tk", "python/lib/itcl",
            "python/lib/thread", "python/bin/idle", "python/bin/pydoc")
INUTILES_STDLIB = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data")


def voulue():
    return f"{VERSION}-{EDITION}"


def systeme():
    """Le dossier que le lanceur de cet ordinateur ouvre ; None pour un système sans Python livré."""
    machine = platform.machine().lower()
    arm = machine in ("arm64", "aarch64")
    if sys.platform == "darwin":
        return "mac-aarch64" if arm else "mac-x86_64"
    if os.name == "nt":
        return "windows-arm64" if arm else "windows-amd64"
    return f"linux-{'aarch64' if arm else machine}" if sys.platform.startswith("linux") else None


def _rang(nom):
    return tuple(int(n) for n in re.split(r"[.-]", nom)) if NOM.fullmatch(nom or "") else ()


def _lu(fichier):
    try:
        nom = fichier.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return ""
    return nom if NOM.fullmatch(nom) else ""


def installee(pythons, sys_):
    """Version que le lanceur prend dans logiciel/python ; None si ce système n'y a pas son Python."""
    if sys_ is None or not (pythons / sys_).is_dir():
        return None
    nom = _lu(pythons / f"{sys_}.txt")
    if nom and _place(pythons, sys_, nom).exists():
        return nom
    return _lu(pythons / sys_ / SON_NOM) or PREMIERE


def a_poser(pythons, sys_):
    """Vrai si ce programme connaît un Python plus récent que celui que le lanceur prend."""
    posee = installee(pythons, sys_)
    return bool(posee and sys_ in ARCHIVES and _rang(voulue()) > _rang(posee))


def _place(pythons, sys_, nom):
    return pythons / (f"nouveau-{sys_}-{nom}" + ("" if sys_.startswith("windows") else ".tgz"))


# --- Préparer une archive officielle ------------------------------------------------

def _utile(nom):
    """Écarte du Python portable ce dont Cryothèque n'a pas besoin (et terminfo, dont les liens
    en boucle cassent la décompression sur un disque insensible à la casse)."""
    if nom.startswith(INUTILES):
        return False
    parties = nom.split("/")
    # Un seul exécutable (les lanceurs appellent python3.14) ; pas de pip ni de Tcl/Tk.
    if len(parties) == 3 and parties[1] == "bin" and parties[2] != "python3.14":
        return False
    if len(parties) == 3 and parties[1] == "lib" and (parties[2].startswith(("libtcl", "libtk"))
                                                       or parties[2] == "libpython3.14.so"):
        return False
    if len(parties) > 3 and parties[1] == "lib" and parties[3] == "site-packages":
        return False
    return not (len(parties) > 3 and parties[1] == "lib" and parties[2].startswith("python3")
                and parties[3] in INUTILES_STDLIB)


def _sans_liens(dossier):
    """Remplace les liens symboliques par des copies : un partage réseau ne les garde pas toujours."""
    for lien in sorted((p for p in dossier.rglob("*") if p.is_symlink()), key=lambda p: len(p.parts), reverse=True):
        cible = lien.resolve()
        lien.unlink()
        if cible.is_dir():
            shutil.copytree(cible, lien, symlinks=False)
        elif cible.exists():
            shutil.copy2(cible, lien)


def deplier(archive, cible, nom=None):
    """Range une archive officielle dans `cible`, prête pour les lanceurs. Elle dit elle-même sa version."""
    cible = Path(cible)
    cible.mkdir(parents=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(cible)
        # Le fichier ._pth fixe sys.path du Python portable : on y ajoute le programme.
        pth = next(cible.glob("python3*._pth"))
        lignes = pth.read_text(encoding="utf-8").splitlines()
        pth.write_text("\n".join(["..\\..\\cryotheque.pyz", *lignes]) + "\n", encoding="utf-8")
    else:
        # L'archive contient un dossier « python/ » : son contenu devient logiciel/python/<système>/.
        a_cote = cible.with_name(f".{cible.name}")
        with tarfile.open(archive) as t:
            membres = [m for m in t.getmembers() if _utile(m.name)]
            # `filter` n'existe pas avant Python 3.12, sur l'ordinateur qui se sert de son propre Python.
            t.extractall(a_cote, members=membres, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        cible.rmdir()
        shutil.move(str(a_cote / "python"), str(cible))
        a_cote.rmdir()
        _sans_liens(cible)
    (cible / SON_NOM).write_text((nom or voulue()) + "\n", encoding="ascii")


def executable(dossier):
    return dossier / "python.exe" if (dossier / "python.exe").is_file() else dossier / "bin" / "python3.14"


# --- Mettre à jour une installation -------------------------------------------------

def installer(pyz, sys_, ouvrir, essayer, avancer=lambda etape, part=0: None):
    """Reçoit, vérifie, essaie sur cet ordinateur puis pose le Python voulu. Rien ne change avant la dernière ligne."""
    pythons, nom = Path(pyz).parent / "python", voulue()
    adresse, attendue = ARCHIVES[sys_]
    with tempfile.TemporaryDirectory(prefix="cryotheque-python-") as local:
        # La même disposition que dans l'installation : le Python de Windows cherche le programme deux dossiers plus haut.
        logiciel = Path(local) / "logiciel"
        logiciel.mkdir()
        shutil.copyfile(pyz, logiciel / "cryotheque.pyz")
        recu, neuf = Path(local) / "recu", logiciel / "python" / sys_
        avancer("telechargement")
        _recevoir(adresse, attendue, recu, ouvrir, avancer)
        avancer("essai")
        neuf.parent.mkdir()
        deplier(recu, neuf, nom)
        essayer(logiciel / "cryotheque.pyz", executable(neuf))
        for cache in neuf.rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
        avancer("pose")
        place = _place(pythons, sys_, nom)
        if sys_.startswith("windows"):
            _poser_dossier(neuf, place)
        else:
            (neuf / "complet").write_text("oui\n", encoding="ascii")
            un_fichier = Path(local) / "python.tgz"
            with tarfile.open(un_fichier, "w:gz", compresslevel=6) as t:
                t.add(neuf, arcname=".")
            _poser_fichier(un_fichier, place)
    _ecrire(pythons / f"{sys_}.txt", (nom + "\n").encode("ascii"))
    _ranger(pythons, sys_, nom)


def _recevoir(adresse, attendue, cible, ouvrir, avancer):
    h, recu = hashlib.sha256(), 0
    try:
        with ouvrir(adresse) as reponse, open(cible, "wb") as f:
            total = int(reponse.headers.get("Content-Length") or 0) or 30_000_000
            while bloc := reponse.read(1 << 16):
                recu += len(bloc)
                if recu > TAILLE_MAX:
                    break
                h.update(bloc)
                f.write(bloc)
                avancer("telechargement", min(1, recu / total))
    except (OSError, ValueError) as e:
        raise Erreur("MAJ_INJOIGNABLE", "Le téléchargement s'est interrompu. Rien n'a été changé.", [str(e)]) from e
    if h.hexdigest() != attendue:
        raise Erreur("MAJ_REFUSEE", "Le fichier reçu n'est pas celui qui est annoncé : il est refusé. Rien n'a été changé.")


def _empreinte(fichier):
    return hashlib.sha256(Path(fichier).read_bytes()).hexdigest()


def _copier(source, cible):
    shutil.copyfile(source, cible)
    if _empreinte(cible) != _empreinte(source):      # un réseau qui coupe ne laisse pas un Python tronqué
        raise Erreur("MAJ_INJOIGNABLE", "La copie vers le dossier du logiciel est incomplète. Rien n'a été changé ; réessayez.")


def _poser_fichier(source, cible):
    from . import stockage
    provisoire = cible.with_name(f".{cible.name}.{os.getpid()}.tmp")
    try:
        _copier(source, provisoire)
        stockage.remplacer(provisoire, cible)
    finally:
        provisoire.unlink(missing_ok=True)


def _poser_dossier(source, cible):
    from . import stockage
    provisoire = cible.with_name(f".{cible.name}.{os.getpid()}.tmp")
    try:
        fichiers = [f for f in source.rglob("*") if f.is_file()]
        for dossier in sorted({provisoire / f.relative_to(source).parent for f in fichiers}):
            dossier.mkdir(parents=True, exist_ok=True)
        ensemble(lambda f: _copier(f, provisoire / f.relative_to(source)), fichiers)
        if cible.exists():      # posé par une mise à jour interrompue avant de le dire au lanceur
            shutil.rmtree(cible)
        stockage.remplacer(provisoire, cible)
    finally:
        shutil.rmtree(provisoire, ignore_errors=True)


def _ecrire(cible, octets):
    from . import stockage
    provisoire = cible.with_name(f".{cible.name}.{os.getpid()}.tmp")
    try:
        provisoire.write_bytes(octets)
        stockage.remplacer(provisoire, cible)
    finally:
        provisoire.unlink(missing_ok=True)


def _ranger(pythons, sys_, actuel):
    """Garde celui d'origine, le nouveau et celui d'avant, qu'un collègue a peut-être encore ouvert."""
    connus = {}
    for p in pythons.glob(f"nouveau-{sys_}-*"):
        nom = p.name[len(f"nouveau-{sys_}-"):].removesuffix(".tgz")
        if _rang(nom) and nom != actuel:
            connus[nom] = p
    for nom in sorted(connus, key=_rang)[:-1]:
        p = connus[nom]
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        except OSError:
            pass


def ranger_cet_ordinateur(cache, maintenant=None):
    """Mac et Linux : date celui qui tourne, efface ceux que plus rien n'ouvre depuis trois mois."""
    actuel = Path(sys.executable).parent.parent
    for marque in Path(cache).glob("portable-*/complet"):
        try:
            if marque.parent == actuel:
                os.utime(marque)
            elif (maintenant or time.time()) - marque.stat().st_mtime > OUBLI:
                shutil.rmtree(marque.parent, ignore_errors=True)
        except OSError:
            pass
