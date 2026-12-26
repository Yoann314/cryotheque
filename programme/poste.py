"""Ce qui est gardé sur cet ordinateur pour ouvrir vite un inventaire posé sur un serveur.

- Le logiciel : à travers le réseau, Python le relirait module par module à chaque ouverture. L'archive s'en charge
  elle-même en démarrant (PRINCIPAL, dans outils/construire.py), et le lanceur du Mac prend ensuite cette copie.
- Le dernier état montré : la page s'affiche aussitôt avec lui. Le vrai se lit pendant ce temps et le remplace ; rien ne
  s'enregistre avant qu'il soit arrivé.

Rien de tout cela n'est fait pour un inventaire posé sur cet ordinateur : il s'ouvre déjà vite.
"""
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from . import __version__, copies, lecture, ressources
from .erreurs import Erreur

GARDE = 60 * 24 * 3600      # s ; un inventaire qu'on n'ouvre plus ne laisse rien ici
FORMAT = 1
# Ce qui dépend du moment n'a pas de sens la fois suivante.
AU_MOMENT = dict(annulation=dict(annuler=False, retablir=False, annuler_description="", retablir_description=""),
                 verrou=None, excel_ouvert=[], pdf_etat=dict(en_cours=False))


def loin(chemin):
    """Vrai si ce chemin n'est pas sur le disque de l'ordinateur."""
    try:
        return sys.platform != "emscripten" and os.stat(chemin).st_dev != os.stat(Path.home()).st_dev
    except (OSError, RuntimeError):
        return False


def _fichier(dossier):
    cle = hashlib.sha256(str(lecture.dossier_logiciel(dossier)).encode()).hexdigest()[:16]
    return copies.dossier_personnel() / "vues" / f"{cle}.json.gz"


def _programme():
    from . import mise_a_jour
    archive = ressources.archive()
    return f"{__version__} {(mise_a_jour.edition(archive) or {}).get('commit', '') if archive else ''}"


def derniere_vue(dossier):
    """dict(inventaire, signature, etat) laissé par la dernière ouverture avec ce même programme, ou None."""
    if not loin(dossier):
        return None
    try:
        vue = json.loads(gzip.decompress(_fichier(dossier).read_bytes()))
        if vue["format"] != FORMAT or vue["programme"] != _programme() or not isinstance(vue["etat"]["boites"], dict):
            return None
        lecture.chemins(dossier)["details"].stat()      # l'inventaire est bien là : sinon, autant le dire tout de suite
        return dict(vue, etat=dict(vue["etat"], **AU_MOMENT))
    except (OSError, EOFError, ValueError, KeyError, TypeError, Erreur):
        return None


def garder_vue(dossier, inventaire, etat, signature, connue=None):
    """Garde ce que la page montre, si cela a changé depuis `connue`."""
    if not loin(dossier):
        return False
    signature = hashlib.sha256(repr(signature).encode()).hexdigest()
    if connue and connue.get("signature") == signature:
        return False
    fichier = _fichier(dossier)
    provisoire = fichier.with_name(f"{fichier.name}.{os.getpid()}.tmp")
    try:
        fichier.parent.mkdir(mode=0o700, exist_ok=True)
        vue = dict(format=FORMAT, programme=_programme(), inventaire=inventaire, signature=signature, etat=etat)
        provisoire.write_bytes(gzip.compress(json.dumps(vue, ensure_ascii=False, default=str).encode(), 3))
        provisoire.replace(fichier)
        for vieux in fichier.parent.glob("*.gz"):
            if time.time() - vieux.stat().st_mtime > GARDE:
                vieux.unlink()
        return True
    except OSError:         # disque plein : la prochaine ouverture attendra le serveur, comme la première
        return False
    finally:
        provisoire.unlink(missing_ok=True)
