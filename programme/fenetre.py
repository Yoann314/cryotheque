"""Ouvrir Cryothèque comme une application : fenêtre sans barre d'adresse et messages sans terminal."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

MAC = ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium", "Vivaldi")
WINDOWS = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
           r"BraveSoftware\Brave-Browser\Application\brave.exe")
LINUX = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")


def commande(adresse, systeme=sys.platform):
    """Commande qui ouvre `adresse` dans sa propre fenêtre, ou None si aucun navigateur du poste ne le permet."""
    option = f"--app={adresse}"
    if systeme == "darwin":
        for nom in MAC:
            if any((dossier / f"{nom}.app").exists() for dossier in (Path("/Applications"), Path.home() / "Applications")):
                return ["/usr/bin/open", "-na", nom, "--args", option]
    elif systeme == "win32":
        for base in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            for fin in WINDOWS:
                chemin = Path(os.environ.get(base) or "?") / fin
                if chemin.exists():
                    return [str(chemin), option]
    else:
        for nom in LINUX:
            chemin = shutil.which(nom)
            if chemin:
                return [chemin, option]
    return None


def ouvrir(adresse):
    """Vrai si la fenêtre a été demandée ; faux : à l'appelant d'ouvrir le navigateur habituel."""
    c = commande(adresse)
    if not c:
        return False
    try:
        p = subprocess.Popen(c, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # `open` rend la main aussitôt : son échec se voit. Ailleurs, le navigateur peut rester attaché.
        return sys.platform != "darwin" or p.wait(timeout=15) == 0
    except (OSError, subprocess.SubprocessError):
        return False


def prevenir(message):
    """Affiche une erreur à l'écran quand il n'y a pas de terminal pour la lire."""
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "Cryothèque", 0x10)
        elif sys.platform == "darwin":
            # Le texte passe en argument : il n'est jamais interprété comme du code.
            subprocess.run(["/usr/bin/osascript", "-e", "on run a", "-e",
                            'display dialog (item 1 of a) with title "Cryothèque" buttons {"OK"} default button 1 with icon caution',
                            "-e", "end run", message], capture_output=True, timeout=600)
        else:
            for c in (["zenity", "--error", "--no-markup", "--title=Cryothèque", f"--text={message}"],
                      ["kdialog", "--title", "Cryothèque", "--error", message], ["xmessage", message]):
                if shutil.which(c[0]):
                    subprocess.run(c, capture_output=True, timeout=600)
                    break
    except (OSError, subprocess.SubprocessError):
        pass
