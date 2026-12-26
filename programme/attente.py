"""Ce que les gestes déjà notés, mais pas encore dans les classeurs, changent pour le reste du programme.

Tant qu'il y en a (voir gestes.py), l'inventaire est celui qu'ils laissent : tout ce qui lit passe par ici, sans rien
demander au serveur. Le fil qui met les classeurs à jour, lui, a besoin des vrais fichiers : il lit « sur le disque ».
"""
import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

_fil = threading.local()
_tenus = {}             # inventaire → Suite


@lru_cache(maxsize=32)
def cle(dossier):
    return str(Path(dossier).resolve())


class Suite:
    """L'inventaire tel que le laissent les gestes notés."""

    def __init__(self, lu, instantane=None, vider=None, lignes=None, marques=()):
        self.lu = lu                            # (lot, rapprochement) partagés : ne rien y modifier
        self.instantane = instantane            # le même état, pour Annuler
        self.vider = vider                      # met les classeurs à jour, et attend qu'ils le soient
        self.lignes = lignes or list            # ce que ces gestes laisseront au journal
        self.marques = marques                  # classeurs ouverts dans Excel, au dernier coup d'œil
        self.memoire, self._donnees, self._garde = {}, None, None
        self._verrou = threading.Lock()

    def tirer(self):
        """(lot, rapprochement), libres d'être modifiés."""
        from .copie import Garde
        with self._verrou:
            if self._garde is None:
                self._garde = Garde(*self.lu)
        return self._garde.tirer()

    def donnees(self):
        """L'état pour la page, calculé une fois."""
        from . import api
        with self._verrou:
            if self._donnees is None:
                self._donnees = api._photographie(*self.lu)
            return self._donnees


@contextmanager
def sur_disque():
    avant, _fil.disque = getattr(_fil, "disque", False), True
    try:
        yield
    finally:
        _fil.disque = avant


def de(dossier):
    """La suite des gestes en attente de cet inventaire, ou None : il n'y en a pas, ou ce fil lit le disque."""
    if not _tenus or getattr(_fil, "disque", False):
        return None
    return _tenus.get(cle(str(dossier)))


def poser(dossier, suite):
    if suite is None:
        _tenus.pop(cle(str(dossier)), None)
    else:
        _tenus[cle(str(dossier))] = suite


def vider(dossier):
    """Avant une écriture directe ou une sauvegarde : ce qui attend va d'abord dans les classeurs."""
    suite = de(dossier)
    if suite:
        suite.vider()


def lignes(dossier):
    """Lignes du journal qu'il faut ajouter à celles des fichiers."""
    suite = de(dossier)
    return suite.lignes() if suite else []
