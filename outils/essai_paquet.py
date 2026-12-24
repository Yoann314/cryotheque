"""Ouvre un téléchargement comme le ferait un utilisateur et vérifie que la page répond.

    python outils/essai_paquet.py Cryotheque-Windows.zip DOSSIER-NEUF

N'utilise que la bibliothèque standard : le programme doit marcher avec le Python du paquet.
"""
import os
import subprocess
import sys
import time
import platform
import urllib.request
import zipfile
from pathlib import Path


def extraire(archive, vers):
    with zipfile.ZipFile(archive) as z:
        for membre in z.infolist():
            chemin = Path(z.extract(membre, vers))
            if membre.external_attr >> 16 and not membre.is_dir():
                chemin.chmod((membre.external_attr >> 16) & 0o777)
    return next((Path(vers) / "Cryotheque").glob("Cryoth*(software)"))


def commande(logiciel):
    if sys.platform == "win32":
        return ["cscript", "//Nologo", str(logiciel / "Cryothèque (Windows).vbs")]
    if sys.platform == "darwin":
        return [str(logiciel / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque")]
    return ["sh", str(logiciel / "logiciel" / "depannage" / "Ouvrir Cryothèque (Linux).sh"), "--fenetre"]


def python_portable(logiciel):
    base = logiciel / "logiciel" / "python"
    if sys.platform == "win32":
        arch = "arm64" if platform.machine().lower() == "arm64" else "amd64"
        return base / f"windows-{arch}" / "python.exe"
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    systeme = "mac" if sys.platform == "darwin" else "linux"
    return base / f"{systeme}-{arch}" / "bin" / "python3.14"


def fenetre_du_mac(fin):
    """Le repère disparaît quand la page s'affiche dans la fenêtre de Cryothèque, sans navigateur."""
    repere, journal = Path.home() / ".cryotheque" / "fenetre-en-essai", Path(os.environ.get("TMPDIR", "/tmp")) / "cryotheque.log"
    while repere.exists() and time.monotonic() < fin:
        time.sleep(0.5)
    texte = journal.read_text(encoding="utf-8", errors="replace")
    affichee = not repere.exists() and "Fenêtre affichée" in texte
    print("La page s'affiche dans sa fenêtre." if affichee else f"La page ne s'est pas affichée dans sa fenêtre :\n{texte}")
    return 0 if affichee else 1


def main(archive, vers):
    logiciel = extraire(archive, vers)
    subprocess.run([str(python_portable(logiciel)), "-I", str(Path(__file__).with_name("essai_mise_a_jour.py")),
                    str(logiciel)], check=True)
    subprocess.Popen(commande(logiciel))
    fin = time.monotonic() + 90
    while time.monotonic() < fin:
        try:
            page = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5).read().decode("utf-8")
            if "Cryoth" in page:
                print("La page répond.")
                return fenetre_du_mac(fin) if sys.platform == "darwin" else 0
        except OSError:
            pass
        time.sleep(1)
    print("Aucune réponse en 90 secondes.")
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1], sys.argv[2]))
