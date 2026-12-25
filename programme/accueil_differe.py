"""Page d'entrée Cryothèque.xlsx : refaite après chaque écriture, sans jamais la retarder ni la bloquer.

Elle ne contient rien qu'on ne sache recalculer. Ouverte dans Excel, elle attend sa fermeture ; perdue ou en retard,
elle est refaite à l'ouverture du logiciel.
"""

import sys
import threading
import time
import uuid

from modeles.generateur import accueil
from modeles.generateur.ecriture import NOMS_FICHIERS
from modeles.generateur.schema import ONGLETS

from . import classeur_rapide, priorite, stockage

NOUVEL_ESSAI = 20       # s, quand la page est ouverte dans Excel
CALME = 3               # s sans autre enregistrement avant de la refaire : dix gestes de suite n'en font qu'une
_demandes = {}          # page → (dossier, inv, registre, cases, grilles) à écrire
_verrou = threading.Lock()
_reveil = threading.Event()
_presse = threading.Event()     # le logiciel se ferme : plus rien à attendre
_fil = None


def _ecrire(page, inv, registre, cases, grilles):
    with priorite.niveau(priorite.ARRIERE):
        _ecrire_page(page, inv, registre, cases, grilles)


def _ecrire_page(page, inv, registre, cases, grilles):
    stockage.exiger_excel_ferme({"accueil": page})
    octets = accueil.construire(inv, registre, cases, grilles)
    temporaire = page.with_name(f".{uuid.uuid4().hex}.tmp")
    try:
        temporaire.write_bytes(octets)
        stockage.exiger_excel_ferme({"accueil": page})
        stockage.remplacer(temporaire, page)
    finally:
        temporaire.unlink(missing_ok=True)


def _travailler():
    while True:
        _reveil.wait(NOUVEL_ESSAI if _demandes else None)
        while _reveil.is_set() and not _presse.is_set():
            _reveil.clear()
            _presse.wait(CALME)
        _reveil.clear()
        with _verrou:
            demandes = dict(_demandes)
        for page, demande in demandes.items():
            try:
                _ecrire(page, *demande)
            except Exception as e:
                print(f"Page d'entrée en attente : {e}", flush=True)
                continue
            with _verrou:
                if _demandes.get(page) is demande:
                    del _demandes[page]


def demander(dossier, racine, inv, registre, cases, grilles, en_arriere):
    """Écrit la page, tout de suite ou en arrière-plan. Renvoie les avertissements éventuels."""
    global _fil
    page = stockage.absolu(racine) / NOMS_FICHIERS[inv.langue][0]
    if en_arriere and sys.platform != "emscripten":
        with _verrou:
            _demandes[page] = (inv, registre, cases, grilles)
            if _fil is None or not _fil.is_alive():
                _fil = threading.Thread(target=_travailler, name="page-d-entree", daemon=True)
                _fil.start()
        _reveil.set()
        return []
    try:
        _ecrire(page, inv, registre, cases, grilles)
    except Exception as e:      # tout le reste est déjà enregistré
        return [f"La page d'entrée « {page.name} » n'a pas pu être refaite : elle le sera à la prochaine ouverture. {getattr(e, 'message', e)}"]
    return []


def en_attente():
    with _verrou:
        return bool(_demandes)


def vider(delai=30):
    """À la fermeture : écrit la page en attente, sans quoi la prochaine ouverture devrait la refaire."""
    if en_attente():
        _presse.set()
        _reveil.set()
        fin = time.monotonic() + delai
        while en_attente() and time.monotonic() < fin:
            time.sleep(0.1)
        _presse.clear()


def verifier(dossier):
    """À l'ouverture : refait la page d'entrée si elle manque ou si elle date d'une version précédente."""
    from . import lecture
    from .rapprochement import rapprocher
    lot = lecture.lire(dossier)
    if lot.ancien:
        return False
    page = lot.racine / NOMS_FICHIERS[lot.inv.langue][0]
    try:
        lignes = classeur_rapide.lignes_d_un_onglet(page.read_bytes(), ONGLETS["technique"]) or []
        if {str(l[0]): l[1] for l in lignes if len(l) > 1}.get("revision") == lot.revision:
            return False
    except Exception:       # absente ou illisible : on la refait
        pass
    lot.inv = rapprocher(lot).apres
    demander(dossier, lot.racine, lot.inv, lot.registre, lot.cases, lot.grilles, True)
    return True
