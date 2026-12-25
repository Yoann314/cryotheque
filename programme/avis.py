"""Écrire à l'auteur. La page envoie le message elle-même ; ce programme dit seulement par où, et quelle version est en marche.

Par mail, sans compte : Web3Forms transmet le message à l'adresse liée à CLE. Cette clé est faite pour être publique ; elle
ne permet que d'écrire, et l'adresse n'apparaît nulle part. Sans clé, le message part du compte GitHub de la personne."""
import json
import platform
import sys
import time
import urllib.request

from . import __version__, mise_a_jour

DEPOT = "Yoann314/cryotheque"
PRIVE = f"https://api.github.com/repos/{DEPOT}/private-vulnerability-reporting"
COURRIER = "https://api.web3forms.com/submit"
CLE = "42a6238e-0c4d-4e80-a550-dcd06d42ca73"               # donnée par https://web3forms.com, envoyée à l'adresse qui recevra les messages
MEMOIRE = 10 * 60      # s : GitHub limite les questions anonymes
_vu = dict(quand=None, prive=False)


def connexions():
    """Ce que la page peut joindre en plus de ce programme."""
    return "'self' https://api.web3forms.com" if CLE else "'self'"


def _prive():
    if sys.platform == "emscripten" or CLE:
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
    return dict(courrier=dict(adresse=COURRIER, cle=CLE) if CLE else None, prive=_prive(), depot=f"https://github.com/{DEPOT}", systeme=systeme.strip(),
                version=" · ".join(x for x in (version["version"], version["date"][:10]) if x))
