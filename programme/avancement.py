"""Où en est la mise à jour des classeurs : temps passé, temps restant.

Le temps restant se tire des mises à jour précédentes de cet inventaire, étape par étape : le même geste prend une
seconde sur un disque et dix sur le serveur de l'équipe. Rien n'est deviné au-delà : une étape plus longue que
d'habitude ne fait pas reculer la barre, elle attend.
"""
import json
import threading
import time
from pathlib import Path

ETAPES = ("lecture", "calcul", "copies", "pose", "fin")
PARTS = dict(lecture=.05, calcul=.15, copies=.45, pose=.25, fin=.10)      # tant que rien n'a été mesuré
SUPPOSEE = 15           # s, au plus, pour une première mise à jour ici
POIDS = .4              # d'une nouvelle mesure face aux précédentes
FICHIER = "rythme.json"
_courant = None         # l'avancement de la mise à jour en route


class Avancement:
    def __init__(self, cle, total=3.0):
        self.cle, self.verrou = cle, threading.Lock()
        self.durees = _lire().get(cle) or {e: total * p for e, p in PARTS.items()}
        self.mesure = bool(_lire().get(cle))
        self.debut = self.etape = None
        self.faits, self.total, self.passees = 0, 0, {}

    def supposer(self, total):
        """Première mise à jour ici : une idée tirée de la vitesse à laquelle un geste vient d'être noté."""
        if not self.mesure and self.debut is None:
            self.durees = {e: min(total, SUPPOSEE) * p for e, p in PARTS.items()}

    def duree(self):
        return sum(self.durees.values())

    def commencer(self):
        global _courant
        with self.verrou:
            self.debut, self.passees, self.etape = time.monotonic(), {}, None
        self.passer("lecture")
        _courant = self

    def passer(self, etape, total=0):
        maintenant = time.monotonic()
        with self.verrou:
            if self.etape:
                self.passees[self.etape] = self.passees.get(self.etape, 0) + maintenant - self.depuis
            self.etape, self.depuis, self.faits, self.total = etape, maintenant, 0, total

    def avancer(self):
        with self.verrou:
            self.faits += 1

    def finir(self, reussi):
        """Durée de la mise à jour ; elle ne sert d'exemple aux suivantes que si elle est allée au bout."""
        global _courant
        self.passer(None)
        with self.verrou:
            duree, self.debut = time.monotonic() - self.debut, None
            if reussi:
                if self.mesure:
                    self.durees = {e: (1 - POIDS) * self.durees.get(e, 0) + POIDS * self.passees.get(e, 0) for e in ETAPES}
                else:
                    self.durees, self.mesure = {e: self.passees.get(e, 0) for e in ETAPES}, True
        if _courant is self:
            _courant = None
        if reussi:
            _ecrire(self.cle, self.durees)
        return duree

    def reste(self):
        """(écoulé, restant) en secondes ; (0, durée habituelle) si rien n'est en route."""
        with self.verrou:
            if self.debut is None:
                return 0.0, self.duree()
            maintenant = time.monotonic()
            rang = ETAPES.index(self.etape) if self.etape else 0
            habituel, passe = self.durees.get(self.etape, 0), maintenant - self.depuis
            ici = max(0.0, habituel - passe)
            if self.total:      # des fichiers comptés disent mieux où l'on en est que l'horloge
                ici = min(ici, habituel * (1 - self.faits / self.total)) if passe < habituel else habituel * (1 - self.faits / self.total) / 2
            return maintenant - self.debut, ici + sum(self.durees.get(e, 0) for e in ETAPES[rang + 1:])


def passer(etape, total=0):
    if _courant:
        _courant.passer(etape, total)


def compter(geste):
    """Le même geste, qui dit quand il est fini."""
    suivi = _courant
    if suivi is None:
        return geste

    def fait(*args):
        resultat = geste(*args)
        suivi.avancer()
        return resultat
    return fait


def _chemin():
    from .copies import dossier_personnel
    return dossier_personnel() / FICHIER


def _lire():
    try:
        lues = json.loads(_chemin().read_text(encoding="utf-8"))
        return {c: {e: max(0.0, float(d.get(e, 0))) for e in ETAPES} for c, d in lues.items()}
    except Exception:       # absent, abîmé, ou pas de dossier personnel : on mesurera de nouveau
        return {}


def _ecrire(cle, durees):
    avant = _lire()
    connues = avant.get(cle)
    if connues and abs(sum(connues.values()) - sum(durees.values())) < .15 * sum(connues.values()):
        return
    try:
        gardees = dict(list({**{c: d for c, d in avant.items() if c != cle}, cle: durees}.items())[-20:])
        Path(_chemin()).write_text(json.dumps({c: {e: round(s, 3) for e, s in d.items()} for c, d in gardees.items()},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:       # une estimation moins bonne la prochaine fois, rien de plus
        pass
