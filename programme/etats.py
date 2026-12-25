"""Ce que les pages ont déjà reçu : après un geste, on n'envoie que ce qui a changé.

Un grand inventaire pèse des dizaines de Mo. La page dit quel état elle montre (`connu`) ; si le programme
s'en souvient, il répond par l'écart. Sinon il renvoie tout, comme la première fois.
"""
import json
import secrets
from collections import OrderedDict
from threading import Lock

GRANDS = ("tubes", "boites")            # comparés fiche par fiche
DU_POSTE = ("revision", "annulation", "verrou", "excel_ouvert", "pdf_etat")     # propres au moment : toujours envoyés


def _texte(valeur):
    return json.dumps(valeur, ensure_ascii=False, default=str)


def _ecart(avant, apres):
    """Fiches changées et retirées ; None si l'ordre des fiches a changé, ce qu'un écart ne sait pas dire."""
    if avant is apres:
        return dict(change={}, retire=[])
    change = {k: v for k, v in apres.items() if (a := avant.get(k)) is not v and a != v}
    retire = [k for k in avant if k not in apres]
    ordre = [k for k in avant if k in apres]
    ordre += [k for k in change if k not in avant]
    return dict(change=change, retire=retire) if ordre == list(apres) else None


class Etats:
    def __init__(self, garder=6):
        self._etats, self._garder, self._verrou = OrderedDict(), garder, Lock()

    def preparer(self, etat, connu=None):
        """L'état à envoyer : entier, ou l'écart avec celui que la page montre déjà."""
        if not all(isinstance(etat.get(k), dict) for k in GRANDS):
            return etat
        with self._verrou:
            grands = {k: etat[k] for k in GRANDS}
            petits = {k: _texte(v) for k, v in etat.items() if k not in GRANDS and k not in DU_POSTE}
            dernier = next(reversed(self._etats.values()), None)
            if dernier:      # les fiches inchangées ne sont gardées qu'une fois en mémoire
                for nom, fiches in grands.items():
                    anciennes = dernier[0][nom]
                    if anciennes is not fiches:
                        for k, v in fiches.items():
                            if (a := anciennes.get(k)) is not None and a is not v and a == v:
                                fiches[k] = a
                if not isinstance(connu, str) and dernier[1] == petits and all(
                        dernier[0][k] is v or list(dernier[0][k].items()) == list(v.items()) for k, v in grands.items()):
                    ident = next(reversed(self._etats))
                    return dict(etat, etat_id=ident)
            base = self._etats.get(connu) if isinstance(connu, str) else None
            ecarts = {k: _ecart(base[0][k], grands[k]) for k in GRANDS} if base else {}
            entier = not base or None in ecarts.values() or set(base[1]) != set(petits)
            change = {} if entier else {k: etat[k] for k, t in petits.items() if t != base[1][k]}
            if entier or change or any(e["change"] or e["retire"] for e in ecarts.values()):
                ident = secrets.token_hex(8)
                self._etats[ident] = (grands, petits)
            else:
                ident = connu                   # le même inventaire : la page garde le sien
            if base:
                self._etats.move_to_end(connu)
            self._etats.move_to_end(ident)
            while len(self._etats) > self._garder:
                self._etats.popitem(last=False)
        if entier:
            return dict(etat, etat_id=ident)
        return dict(etat_id=ident, depuis=connu, change=change, **ecarts, **{k: etat[k] for k in DU_POSTE if k in etat})
