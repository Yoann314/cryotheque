"""Recréation du PDF dérivé hors du chemin d'écriture du serveur."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

from . import pdf

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf-cryotheque")
_verrou = Lock()
_etats = {}


def statut(dossier, revision=None):
    with _verrou:
        etat = dict(_etats.get(str(Path(dossier).resolve()), {"en_cours": False}))
    if revision is not None:
        for nom in ("Plans (consultation).pdf", "Plans (view only).pdf"):
            chemin = Path(dossier) / nom
            if chemin.exists():
                try:
                    with chemin.open("rb") as f:
                        entete = f.read(128)
                    repere = re.search(rb"%Cryotheque-Revision: ([0-9]+)\n", entete)
                    etat["a_actualiser"] = not repere or int(repere[1]) != revision
                except OSError:
                    etat["a_actualiser"] = True
                break
    return etat


def demander(dossier, inv):
    cle, jeton = str(Path(dossier).resolve()), uuid4().hex
    with _verrou:
        _etats[cle] = dict(en_cours=True, jeton=jeton)
    def produire():
        try:
            contenu = pdf.consultation(inv)
            with _verrou:
                if _etats[cle]["jeton"] != jeton:
                    return
                cible = Path(cle) / pdf.nom_fichier(inv)
                temporaire = cible.with_name(cible.name + "." + jeton + ".tmp")
                temporaire.write_bytes(contenu)
                temporaire.replace(cible)
                _etats[cle] = dict(en_cours=False, jeton=jeton)
        except Exception as e:
            with _verrou:
                if _etats[cle]["jeton"] == jeton:
                    _etats[cle] = dict(en_cours=False, jeton=jeton, erreur=str(e))
    _pool.submit(produire)
