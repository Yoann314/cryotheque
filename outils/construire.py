"""Construit le dossier à déposer sur le serveur de l'équipe (V1.0, cahier § 4.2).

    .venv/bin/python outils/construire.py [--inventaire DOSSIER] [--vers DOSSIER] [--executable]

Produit :
    Cryothèque/
    ├── Cryothèque.xlsx                 (page d'entrée : chercher, pièces, appareils)
    ├── Salle 204/FIFI.xlsx, …          (un dossier par pièce, un classeur par appareil)
    └── Cryothèque (logiciel)/          (« Cryothèque (software) » en anglais)
        ├── Détails.xlsx, Configuration.xlsx, historique/   (copie de --inventaire)
        ├── Plans (consultation).pdf
        ├── Cryothèque.app, Cryothèque (Windows).vbs, Cryothèque (Linux).desktop   (sans terminal)
        ├── LISEZ-MOI.pdf, READ-ME.pdf  (docs/GUIDE.md, docs/GUIDE-en.md)
        ├── LIRE_MOI_IA.md
        └── logiciel/
            ├── cryotheque.pyz          (tout le programme en un fichier, openpyxl compris)
            ├── mac|windows|linux/      (exécutable autonome, avec --executable, un par système)
            ├── depannage/              (les mêmes lanceurs avec un terminal, pour lire une erreur)
            └── LICENCES/

Le logiciel range les dossiers des pièces dans le dossier parent de son propre dossier.

cryotheque.pyz ne demande que Python 3.9 ou plus récent, sans aucun module à installer.
--executable fabrique en plus, avec PyInstaller, un exécutable qui n'a même pas besoin de
Python, pour le système sur lequel on lance la construction (à refaire sur Mac, Windows
et Linux). Les lanceurs préfèrent cet exécutable quand il est présent.
"""

import argparse
import importlib.metadata
import importlib.util
import json
import marshal
import platform
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

PRINCIPAL = """import sys

from programme.cli import main

sys.exit(main())
"""

UNIX = """#!/bin/sh
# Double-clic : ouvre Cryothèque sur l'inventaire de ce dossier. Rien à installer :
# le programme utilise le Python portable rangé dans logiciel/python/.
ICI=$(cd "$(dirname "$0")@REMONTE@" && pwd)
CIBLE="$ICI@CIBLE@"
PYZ="$ICI/logiciel/cryotheque.pyz"
case "$(uname -m)" in
    arm64|aarch64) ARCH=aarch64 ;;
    x86_64|amd64) ARCH=x86_64 ;;
    *) ARCH=$(uname -m) ;;
esac
PY="$ICI/logiciel/python/@SYSTEME@-$ARCH/bin/python3.14"
if [ -f "$PY" ]; then
    [ -x "$PY" ] || chmod +x "$PY" 2>/dev/null
    exec "$PY" -I "$PYZ" -d "$CIBLE" ouvrir --arret-auto "$@"
fi
if [ -x "$ICI/logiciel/@SYSTEME@/Cryotheque" ]; then
    exec "$ICI/logiciel/@SYSTEME@/Cryotheque" -d "$CIBLE" ouvrir --arret-auto "$@"
fi
for P in python3.14 python3.13 python3.12 python3.11 python3.10 python3 /usr/bin/python3; do
    if command -v "$P" >/dev/null 2>&1 && "$P" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
        exec "$P" -I "$PYZ" -d "$CIBLE" ouvrir --arret-auto "$@"
    fi
done
echo "Aucun Python utilisable pour ce système ($(uname -s) $(uname -m)). Voir LISEZ-MOI.pdf."
read -r _
"""

# pushd accepte un chemin réseau \\serveur\partage (cd /d le refuse) : il lui donne une lettre
# de lecteur provisoire. cmd affiche alors « Les chemins d'accès UNC ne sont pas pris en charge » :
# c'est un simple avertissement, on l'efface. Une erreur garde la fenêtre ouverte (pause).
WINDOWS = r"""@echo off
rem Double-clic : ouvre Cryothèque sur l'inventaire de ce dossier. Rien à installer :
rem le programme utilise le Python portable range dans logiciel\python\.
chcp 65001 >nul
pushd "%~dp0@REMONTE@"
cls
echo Demarrage de Cryotheque... Sur un dossier du serveur, cela peut prendre une minute.
echo Ne fermez pas cette fenetre : le navigateur s'ouvrira tout seul.
echo.
set "ICI=%CD%"
set "CIBLE=%ICI%@CIBLE@"
set "ARCH=amd64"
if /I "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "ARCH=arm64"
set "PY=%ICI%\logiciel\python\windows-%ARCH%\python.exe"
if exist "%PY%" (
    "%PY%" "%ICI%\logiciel\cryotheque.pyz" -d "%CIBLE%" ouvrir --arret-auto
    goto :fin
)
if exist "%ICI%\logiciel\windows\Cryotheque.exe" (
    "%ICI%\logiciel\windows\Cryotheque.exe" -d "%CIBLE%" ouvrir --arret-auto
    goto :fin
)
where py >nul 2>nul && (
    py -3 -I "%ICI%\logiciel\cryotheque.pyz" -d "%CIBLE%" ouvrir --arret-auto
    goto :fin
)
echo Aucun Python utilisable sur ce poste. Voir LISEZ-MOI.pdf.
pause
goto :sortie
:fin
if errorlevel 1 (
    echo.
    echo Cryotheque s'est arretee sur une erreur ^(message ci-dessus^).
    pause
)
:sortie
popd
"""


def lanceur(modele, systeme=None, remonte=""):
    """`remonte` : chemin du lanceur vers le dossier du logiciel, quand il n'y est pas posé directement."""
    texte = modele.replace("@CIBLE@", "").replace("@REMONTE@", remonte)
    return texte.replace("@SYSTEME@", systeme) if systeme else texte


LANCEMENT = RACINE / "outils" / "lancement"
MESSAGES = {
    "fr": dict(DEMARRE="Démarrage… Depuis un dossier du serveur, cela peut prendre une minute.",
               ABSENT="Aucun Python utilisable sur cet ordinateur. Voir LISEZ-MOI.pdf.",
               SEPARE="Cryothèque.app doit rester dans son dossier, à côté du dossier « logiciel ». "
                      "Si elle y est déjà, voir « Premier lancement » dans LISEZ-MOI.pdf."),
    "en": dict(DEMARRE="Starting… From a server folder, this can take a minute.",
               ABSENT="No usable Python on this computer. See READ-ME.pdf.",
               SEPARE="Cryothèque.app must stay in its folder, next to the « logiciel » folder. "
                      "If it is already there, see First launch in READ-ME.pdf."),
}


def lanceurs(vers, langue):
    """Pose les lanceurs sans terminal, et ceux de dépannage dans logiciel/depannage/."""
    from programme import __version__

    def modele(nom):
        texte = (LANCEMENT / nom).read_text(encoding="utf-8").replace("@VERSION@", __version__)
        for cle, message in MESSAGES[langue].items():
            texte = texte.replace(f"@{cle}@", message)
        return texte

    def poser(chemin, octets, mode=0o755):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(octets)
        chemin.chmod(mode)

    contenu = vers / "Cryothèque.app" / "Contents"
    poser(contenu / "MacOS" / "Cryotheque", modele("mac.sh").encode("utf-8"))
    poser(contenu / "Info.plist", modele("Info.plist").encode("utf-8"), 0o644)
    poser(contenu / "Resources" / "Cryotheque.icns", (LANCEMENT / "Cryotheque.icns").read_bytes(), 0o644)
    # Windows Script Host ne lit les accents que dans un fichier UTF-16 avec sa marque d'ordre.
    poser(vers / "Cryothèque (Windows).vbs", modele("windows.vbs").replace("\n", "\r\n").encode("utf-16"))
    poser(vers / "Cryothèque (Linux).desktop", modele("linux.desktop").encode("utf-8"))
    depannage = vers / "logiciel" / "depannage"
    poser(depannage / "Ouvrir Cryothèque (Mac).command", lanceur(UNIX, "mac", "/../..").encode("utf-8"))
    poser(depannage / "Ouvrir Cryothèque (Linux).sh", lanceur(UNIX, "linux", "/../..").encode("utf-8"))
    poser(depannage / "Ouvrir Cryothèque (Windows).bat",
          lanceur(WINDOWS, remonte="..\\..").replace("\n", "\r\n").encode("utf-8"))


NOMS_SYSTEME = {"Darwin": "mac", "Windows": "windows", "Linux": "linux"}


def _fichiers(paquet, base):
    for f in sorted(paquet.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc", ".pyo") \
                and f.name != ".DS_Store":
            yield f, f.relative_to(base).as_posix()


def edition():
    """Ce qui permet à une installation de savoir si GitHub publie plus récent qu'elle."""
    import subprocess
    from datetime import datetime, timezone
    from programme import __version__
    try:
        date, commit = subprocess.run(["git", "-C", str(RACINE), "show", "-s", "--format=%ct %h", "HEAD"],
                                      capture_output=True, check=True, text=True).stdout.split()
    except (OSError, ValueError, subprocess.CalledProcessError):
        date, commit = 0, ""
    return dict(version=__version__, commit=commit,
                date=datetime.fromtimestamp(int(date), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))


def construire_pyz(cible, compiles=True):
    """Archive exécutable : programme, générateur, interface, openpyxl et et_xmlfile.

    Chaque module y est aussi déjà compilé : l'ouverture est trois fois plus rapide avec le Python des paquets.
    Un autre Python ignore ces .pyc et lit les sources, toujours présentes.
    """
    import et_xmlfile
    import openpyxl
    cible.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("__main__.py", PRINCIPAL)
        for dossier in ("programme", "modeles/generateur", "interface"):
            for f, nom in _fichiers(RACINE / dossier, RACINE):
                z.write(f, nom)
        z.writestr("programme/edition.json", json.dumps(edition()))
        z.write(RACINE / "modeles" / "__init__.py", "modeles/__init__.py")
        for mod in (openpyxl, et_xmlfile):
            base = Path(mod.__file__).parent
            for f, nom in _fichiers(base, base.parent):
                if f.suffix == ".py" or f.suffix in (".typed", ".txt"):
                    z.write(f, nom)
        for nom in [n for n in z.namelist() if n.endswith(".py") and n != "__main__.py"] if compiles else ():
            source = z.read(nom)
            code = compile(source, nom, "exec", dont_inherit=True)
            # En-tête d'un .pyc que Python ne compare pas à sa source : ils sont écrits ensemble, ici.
            z.writestr(nom + "c", importlib.util.MAGIC_NUMBER + (1).to_bytes(4, "little")
                       + importlib.util.source_hash(source) + marshal.dumps(code))
    cible.chmod(cible.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return cible


def licences(cible):
    cible.mkdir(parents=True, exist_ok=True)
    shutil.copy(RACINE / "interface" / "lib" / "LICENSE-three.txt", cible / "three.js.txt")
    for paquet in ("openpyxl", "et_xmlfile"):
        dist = importlib.metadata.distribution(paquet)
        textes = [f for f in (dist.files or []) if re.search(r"LICEN[CS]E|COPYING", f.name, re.I)]
        corps = "\n\n".join(Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace") for f in textes)
        (cible / f"{paquet}.txt").write_text(f"{paquet} {dist.version}\n\n{corps or dist.metadata.get('License', '')}",
                                             encoding="utf-8")


def guide_pdf(source, cible, titre):
    """Petit rendu Markdown → PDF (titres, paragraphes, listes, code) avec le générateur maison."""
    from programme import pdf
    doc = pdf.Document(titre)
    y = None
    marge, largeur = pdf.MARGE, pdf.LARGEUR - 2 * pdf.MARGE

    def nouvelle_page():
        doc.page()
        doc.rect(0, 0, pdf.LARGEUR, 46, fond="#1f5f99", trait=None)
        doc.texte(marge, 28, titre, 15, gras=True, couleur="#ffffff")
        return 66

    # Créer la première page avant de traiter les titres et les lignes vides.
    # Sans cela, un guide qui commence par un titre Markdown appelle doc.texte
    # avec une coordonnée définie mais sans page PDF ouverte.
    y = nouvelle_page()

    def ecrire(texte, taille=9, gras=False, retrait=0, couleur="#1c2430", interligne=1.35, marque=""):
        nonlocal y
        for i, ligne in enumerate(pdf.couper(texte, taille, largeur - retrait - (8 if gras else 0), 999)):
            if y is None or y > pdf.HAUTEUR - 30:
                y = nouvelle_page()
            if i == 0 and marque:
                doc.texte(marge + 2, y, marque, taille)
            doc.texte(marge + retrait, y, ligne, taille, gras=gras, couleur=couleur)
            y += taille * interligne

    code = False
    for brut in source.read_text(encoding="utf-8").splitlines():
        ligne = brut.rstrip()
        if ligne.startswith("```"):
            code = not code
            continue
        if code:
            ecrire(ligne or " ", 8, retrait=10, couleur="#444444")
            continue
        texte = re.sub(r"\*\*(.+?)\*\*|`(.+?)`|\[(.+?)\]\(.+?\)", lambda m: next(g for g in m.groups() if g), ligne)
        if not texte.strip():
            y = (y or 66) + 4
        elif texte.startswith("# "):
            continue  # le titre est dans le bandeau
        elif texte.startswith("## "):
            y = (y or 66) + 6
            if y > pdf.HAUTEUR - 70:
                y = None
            ecrire(texte[3:], 11.5, gras=True, couleur="#1f5f99")
        elif texte.startswith("### "):
            ecrire(texte[4:], 10, gras=True)
        elif re.match(r"^\s*([-*]|\d+\.)\s", texte):
            puce = re.match(r"^\s*([-*]|\d+\.)\s+", texte)
            ecrire(texte[puce.end():], retrait=14, marque="•" if puce.group(1) in "-*" else puce.group(1))
        else:
            ecrire(texte)
    cible.write_bytes(doc.octets())


def construire_executable(pyz, cible):
    """Exécutable autonome pour ce système (PyInstaller requis : pip install pyinstaller)."""
    try:
        import PyInstaller.__main__ as pyinstaller
    except ImportError:
        sys.exit("PyInstaller manque : .venv/bin/python -m pip install pyinstaller, puis relancer.")
    systeme = NOMS_SYSTEME.get(platform.system(), platform.system().lower())
    sep = ";" if systeme == "windows" else ":"
    with tempfile.TemporaryDirectory() as tmp:
        entree = Path(tmp) / "cryotheque_main.py"
        entree.write_text(PRINCIPAL, encoding="utf-8")
        pyinstaller.run([
            str(entree), "--onefile", "--name", "Cryotheque", "--console", "--noconfirm", "--clean",
            "--distpath", str(cible / systeme), "--workpath", str(Path(tmp) / "travail"),
            "--specpath", tmp, "--paths", str(RACINE),
            "--add-data", f"{RACINE / 'interface'}{sep}interface",
            "--hidden-import", "programme.cli", "--collect-submodules", "programme",
            "--collect-submodules", "modeles",
        ])
    return cible / systeme


SOUS_DOSSIER = {"fr": "Cryothèque (logiciel)", "en": "Cryothèque (software)"}


PLATEFORMES_PYTHON = {
    # archive téléchargée (python.org pour Windows, python-build-standalone ailleurs) → dossier
    "embed-amd64.zip": "windows-amd64",
    "embed-arm64.zip": "windows-arm64",
    "aarch64-apple-darwin-install_only_stripped.tar.gz": "mac-aarch64",
    "x86_64-apple-darwin-install_only_stripped.tar.gz": "mac-x86_64",
    "x86_64-unknown-linux-gnu-install_only_stripped.tar.gz": "linux-x86_64",
    "aarch64-unknown-linux-gnu-install_only_stripped.tar.gz": "linux-aarch64",
}


INUTILES_PYTHON = ("python/share/", "python/include/", "python/lib/tcl", "python/lib/tk", "python/lib/itcl",
                   "python/lib/thread", "python/bin/idle", "python/bin/pydoc")
INUTILES_STDLIB = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data")


def _utile(nom):
    """Écarte du Python portable ce dont Cryothèque n'a pas besoin (et terminfo, dont les liens
    en boucle cassent la décompression sur un disque insensible à la casse)."""
    if nom.startswith(INUTILES_PYTHON):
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


def embarquer_pythons(archives, logiciel):
    """Range un Python portable par système dans logiciel/python/, sans rien installer sur les postes."""
    import tarfile
    faits = []
    for archive in sorted(Path(archives).iterdir()):
        dossier = next((d for suffixe, d in PLATEFORMES_PYTHON.items() if archive.name.endswith(suffixe)), None)
        if not dossier:
            continue
        cible = logiciel / "python" / dossier
        cible.mkdir(parents=True)
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as z:
                z.extractall(cible)
            # Le fichier ._pth fixe sys.path du Python portable : on y ajoute le programme.
            pth = next(cible.glob("python3*._pth"))
            lignes = pth.read_text(encoding="utf-8").splitlines()
            pth.write_text("\n".join(["..\\..\\cryotheque.pyz", *lignes]) + "\n", encoding="utf-8")
        else:
            with tarfile.open(archive) as t:
                t.extractall(cible.parent / f".{dossier}", members=[m for m in t.getmembers() if _utile(m.name)],
                             filter="data")
            # L'archive contient un dossier « python/ » : son contenu devient logiciel/python/<système>/.
            cible.rmdir()
            shutil.move(str(cible.parent / f".{dossier}" / "python"), str(cible))
            (cible.parent / f".{dossier}").rmdir()
            _sans_liens(cible)
        faits.append(dossier)
    return faits


def construire(inventaire, vers, executable=False, pythons=None):
    """La page d'entrée et un dossier par pièce à la racine ; tout le reste dans le sous-dossier du logiciel."""
    from programme import excel, fichiers, lecture, pdf
    from programme.application import consulter
    racine = Path(vers)
    if racine.exists() and any(racine.iterdir()):
        sys.exit(f"« {racine} » n'est pas vide : choisissez un dossier neuf.")
    source = lecture.dossier_inventaire(inventaire)
    lot = lecture.lire(source)
    langue = lot.inv.langue
    vers = racine / SOUS_DOSSIER[langue]
    vers.mkdir(parents=True)
    logiciel = {lot.chemins[role].name for role in ("details", "configuration")}
    for nom, octets in fichiers.portables(lot).items():
        cible = (vers if nom in logiciel else racine) / nom
        cible.parent.mkdir(exist_ok=True)
        cible.write_bytes(octets)
    if (source / "historique").is_dir():
        shutil.copytree(source / "historique", vers / "historique",
                        ignore=shutil.ignore_patterns("temporaire", "transaction.json"))
    excel.convertir_ancien(vers)
    _lot, r = consulter(vers)
    pyz = construire_pyz(vers / "logiciel" / "cryotheque.pyz")
    licences(vers / "logiciel" / "LICENCES")
    lanceurs(vers, langue)
    guide_pdf(RACINE / "docs" / "GUIDE.md", vers / "LISEZ-MOI.pdf", "Cryothèque — mode d'emploi")
    guide_pdf(RACINE / "docs" / "GUIDE-en.md", vers / "READ-ME.pdf", "Cryothèque — user guide")
    shutil.copy(RACINE / "docs" / "LIRE_MOI_IA.md", vers / "LIRE_MOI_IA.md")
    pdf.ecrire(vers, r.apres)
    if pythons:
        embarquer_pythons(pythons, vers / "logiciel")
    if executable:
        construire_executable(pyz, vers / "logiciel")
    return vers


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--inventaire", default=str(RACINE / "modeles" / "vide-fr"),
                   help="inventaire à livrer (par défaut : modèle vide)")
    p.add_argument("--vers", default=str(RACINE / "dist" / "Cryothèque"))
    p.add_argument("--executable", action="store_true", help="ajoute l'exécutable autonome de ce système")
    p.add_argument("--pythons", metavar="DOSSIER",
                   help="archives de Python portables à embarquer (python.org embed + python-build-standalone)")
    p.add_argument("--pyz-seul", metavar="FICHIER", help="ne construit que cryotheque.pyz")
    a = p.parse_args()
    if a.pyz_seul:
        print(construire_pyz(Path(a.pyz_seul)))
        return
    print(f"Construit : {construire(a.inventaire, a.vers, a.executable, a.pythons)}")


if __name__ == "__main__":
    main()
