"""Recréation du PDF dérivé hors du chemin d'écriture du serveur."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time
from threading import Lock
from uuid import uuid4

from . import fichiers, pdf, stockage

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf-cryotheque")
_verrou = Lock()
_etats = {}
CALME = 4               # s
_revisions = {}         # PDF → (repère du fichier, révision écrite dedans)


def statut(dossier, revision=None):
    with _verrou:
        etat = dict(_etats.get(str(stockage.absolu(dossier)), {"en_cours": False}))
    if revision is not None:
        for nom in ("Plans (consultation).pdf", "Plans (view only).pdf"):
            chemin = Path(dossier) / nom
            try:
                marque = fichiers.repere(chemin)
            except FileNotFoundError:
                continue
            except OSError:
                etat["a_actualiser"] = True
                break
            if _revisions.get(str(chemin), (None, None))[0] != marque:
                try:
                    with chemin.open("rb") as f:
                        repere = re.search(rb"%Cryotheque-Revision: ([0-9]+)\n", f.read(128))
                except OSError:
                    etat["a_actualiser"] = True
                    break
                _revisions[str(chemin)] = (marque, int(repere[1]) if repere else None)
            etat["a_actualiser"] = _revisions[str(chemin)][1] != revision
            break
    return etat


def demander(dossier, inv):
    cle, jeton = str(stockage.absolu(dossier)), uuid4().hex
    with _verrou:
        _etats[cle] = dict(en_cours=True, jeton=jeton)
    def produire():
        try:
            time.sleep(CALME)       # d'autres enregistrements suivent souvent : un seul PDF suffit, le dernier
            with _verrou:
                if _etats[cle]["jeton"] != jeton:
                    return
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
