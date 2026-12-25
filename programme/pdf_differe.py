"""Recréation du PDF dérivé hors du chemin d'écriture du serveur."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time
from threading import Lock
from uuid import uuid4

from . import fichiers, pdf, priorite, stockage

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf-cryotheque")
_verrou = Lock()
_etats = {}
CALME = 4               # s
PATIENCE = 60           # s ; laissées au poste qui vient d'enregistrer pour écrire le PDF lui-même
NOMS = ("Plans (consultation).pdf", "Plans (view only).pdf")
_rattrapes = {}         # inventaire → dernière révision pour laquelle ce poste a refait le PDF d'un autre
_revisions = {}         # PDF → (repère du fichier, révision écrite dedans)


def _revision_ecrite(chemin):
    """La révision de l'inventaire dessinée dans ce PDF ; None s'il n'est pas de Cryothèque."""
    marque = fichiers.repere(chemin)
    if _revisions.get(str(chemin), (None, None))[0] != marque:
        with chemin.open("rb") as f:
            repere = re.search(rb"%Cryotheque-Revision: ([0-9]+)\n", f.read(128))
        _revisions[str(chemin)] = (marque, int(repere[1]) if repere else None)
    return _revisions[str(chemin)][1]


def statut(dossier, revision=None):
    with _verrou:
        etat = dict(_etats.get(str(stockage.absolu(dossier)), {"en_cours": False}))
    if revision is not None:
        ecrites = []
        for nom in NOMS:                # un seul des deux, sauf si la langue du labo vient de changer
            try:
                ecrites.append(_revision_ecrite(Path(dossier) / nom))
            except FileNotFoundError:
                continue
            except OSError:
                ecrites.append(None)
        if ecrites:
            etat["a_actualiser"] = revision not in ecrites
    return etat


def rattraper(dossier, revision, lire):
    """Un poste fermé juste après un enregistrement laisse le PDF d'avant : le premier qui s'en aperçoit le refait.
    `lire` rend l'inventaire ; il n'est appelé que dans ce cas, en arrière-plan."""
    etat, cle = statut(dossier, revision), str(stockage.absolu(dossier))
    if etat["en_cours"] or not etat.get("a_actualiser") or _rattrapes.get(cle) == revision:
        return etat
    try:
        recent = time.time() - (Path(dossier) / "historique" / "journal.csv").stat().st_mtime < PATIENCE
    except OSError:
        recent = False
    if recent:
        return etat
    _rattrapes[cle] = revision
    try:
        demander(dossier, lire, rattrapage=True)
    except RuntimeError:            # la démo, dans le navigateur, ne travaille pas en arrière-plan
        return etat
    return statut(dossier, revision)


def _retirer_autre_langue(cible):
    """Le labo a changé de langue : l'ancien PDF, à l'autre nom, ne serait plus jamais mis à jour."""
    for nom in NOMS:
        autre = cible.with_name(nom)
        try:
            if autre != cible and _revision_ecrite(autre) is not None:
                autre.unlink()
        except OSError:
            pass


def demander(dossier, inv, rattrapage=False):
    cle, jeton = str(stockage.absolu(dossier)), uuid4().hex
    with _verrou:
        _etats[cle] = dict(en_cours=True, jeton=jeton)
    def produire():
        try:
            time.sleep(CALME)       # d'autres enregistrements suivent souvent : un seul PDF suffit, le dernier
            with _verrou:
                if _etats[cle]["jeton"] != jeton:
                    return
            with priorite.niveau(priorite.ARRIERE):
                dessine = inv() if rattrapage else inv
                contenu = pdf.consultation(dessine)
            with _verrou:
                if _etats[cle]["jeton"] != jeton:
                    return
                cible = Path(cle) / pdf.nom_fichier(dessine)
                temporaire = cible.with_name(cible.name + "." + jeton + ".tmp")
                temporaire.write_bytes(contenu)
                temporaire.replace(cible)
                _retirer_autre_langue(cible)
                _etats[cle] = dict(en_cours=False, jeton=jeton)
        except Exception as e:
            with _verrou:
                if _etats[cle]["jeton"] == jeton:
                    # Refaire le PDF d'un autre poste est un service : un dossier en lecture seule n'est pas une panne.
                    _etats[cle] = dict(en_cours=False, jeton=jeton, **({} if rattrapage else {"erreur": str(e)}))
    _pool.submit(produire)
