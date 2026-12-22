"""Ouvre un téléchargement comme le ferait un utilisateur et vérifie que la page répond.

    python outils/essai_paquet.py Cryotheque-Windows.zip DOSSIER-NEUF

N'utilise que la bibliothèque standard : le programme doit marcher avec le Python du paquet.
"""
import subprocess
import sys
import time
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
        return [str(logiciel / "Cryothèque.app" / "Contents" / "MacOS" / "Cryotheque")]
    return ["sh", str(logiciel / "logiciel" / "depannage" / "Ouvrir Cryothèque (Linux).sh"), "--fenetre"]


def main(archive, vers):
    subprocess.Popen(commande(extraire(archive, vers)))
    fin = time.monotonic() + 90
    while time.monotonic() < fin:
        try:
            page = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5).read().decode("utf-8")
            if "Cryoth" in page:
                print("La page répond.")
                return 0
        except OSError:
            pass
        time.sleep(1)
    print("Aucune réponse en 90 secondes.")
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1], sys.argv[2]))
