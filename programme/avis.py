"""Écrire à l'auteur. Le message part du compte GitHub de la personne, dans son navigateur : ce programme dit
seulement si le dépôt accepte les messages privés, et quelle version est en marche."""
import json
import platform
import sys
import time
import urllib.request

from . import __version__, mise_a_jour

DEPOT = "Yoann314/cryotheque"
PRIVE = f"https://api.github.com/repos/{DEPOT}/private-vulnerability-reporting"
MEMOIRE = 10 * 60      # s : GitHub limite les questions anonymes
_vu = dict(quand=None, prive=False)


def _prive():
    if sys.platform == "emscripten":
        return False
    if _vu["quand"] is None or time.monotonic() - _vu["quand"] > MEMOIRE:
        demande = urllib.request.Request(PRIVE, headers={"User-Agent": "Cryotheque"})
        try:
            with urllib.request.urlopen(demande, timeout=5, context=mise_a_jour._contexte()) as reponse:
                _vu.update(quand=time.monotonic(), prive=json.loads(reponse.read(10_000)).get("enabled") is True)
        except (OSError, ValueError, AttributeError):      # hors ligne : on redemandera
            return False
    return _vu["prive"]


def etat(version=None):
    systeme = {"darwin": f"macOS {platform.mac_ver()[0]}", "emscripten": "démo"}.get(
        sys.platform, f"{platform.system()} {platform.release()}")
    version = version or dict(version=__version__, date="")
    return dict(prive=_prive(), depot=f"https://github.com/{DEPOT}", systeme=systeme.strip(),
                version=" · ".join(x for x in (version["version"], version["date"][:10]) if x))
