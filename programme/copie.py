"""Copie indépendante d'un inventaire entier : trois fois plus rapide que deepcopy, qui reste le recours."""
import pickle
from copy import copy, deepcopy


def copier(objet):
    try:
        return pickle.loads(pickle.dumps(objet, pickle.HIGHEST_PROTOCOL))
    except Exception:       # une valeur que pickle ne connaît pas
        return deepcopy(objet)


class Garde:
    """Un lot de lecture et son rapprochement gardés en mémoire, dont on tire autant de copies qu'il faut."""

    def __init__(self, lot, r=None):
        # Le contenu brut des classeurs et la photo ne se modifient jamais : ils sont partagés, pas recopiés.
        self.octets, self.photo, nu, r = lot.octets, r and r.photo, copy(lot), copy(r)
        nu.octets = {}
        if r:
            r.photo = r.avant = None    # l'état d'avant ne sert qu'à trancher un conflit, jamais ici
        try:
            self.forme, self.tenu = pickle.dumps((nu, r), pickle.HIGHEST_PROTOCOL), None
        except Exception:
            self.forme, self.tenu = None, deepcopy((nu, r))

    def tirer(self):
        """(lot, rapprochement), libres d'être modifiés."""
        lot, r = deepcopy(self.tenu) if self.forme is None else pickle.loads(self.forme)
        lot.octets = dict(self.octets)
        if r:
            r.photo = self.photo
        return lot, r
