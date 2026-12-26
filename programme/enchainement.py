"""Enchaîner les gestes sans attendre le serveur : ce qui est en train de s'enregistrer compte déjà.

Enregistrer prend quelques secondes sur un dossier partagé. Pendant ce temps, la personne continue : l'aperçu du
geste suivant se calcule sur l'inventaire tel qu'il sera, à partir de la dernière lecture et des gestes en route.
L'écriture, elle, reste unique et dans l'ordre ; chacune relit l'inventaire et revérifie tout avant d'écrire.
"""
import threading

from . import lecture_rapide

PATIENCE = 600      # s ; au-delà, l'écriture précédente est bloquée et la suivante essaie quand même


class _Geste:
    def __init__(self, demande, operation):
        self.demande, self.operation = demande, operation
        self.revision = None        # celle que son enregistrement a donnée, une fois écrit


class Enchainement:
    def __init__(self, dossier):
        self.dossier = dossier
        self._file, self._signal = [], threading.Condition()

    def occupe(self):
        with self._signal:
            return bool(self._file)

    def enregistrer(self, demande, fabriquer, ecrire):
        """Écrit ce geste après les précédents. fabriquer() rend son opération, refaite telle quelle pour les aperçus."""
        try:
            operation = fabriquer()
        except Exception:       # la vraie écriture dira pourquoi
            operation = None
        geste = _Geste(demande, operation)
        with self._signal:
            self._file.append(geste)
            self._signal.wait_for(lambda: self._file[0] is geste, PATIENCE)
        try:
            resultat = ecrire(lambda revision: setattr(geste, "revision", revision))
            return resultat
        finally:
            with self._signal:
                self._file.remove(geste)
                self._signal.notify_all()

    def attendre(self):
        """Laisse finir les gestes déjà partis : annuler, par exemple, vise le dernier d'entre eux."""
        with self._signal:
            avant = list(self._file)
            self._signal.wait_for(lambda: not any(g in self._file for g in avant), PATIENCE)

    def prevoir(self, calculer):
        """Aperçu d'un geste pendant que d'autres s'écrivent : calculer((lot, rapprochement), opérations en route).
        None s'il vaut mieux attendre : rien n'est en route, ou la suite n'est pas prévisible."""
        with self._signal:
            en_route = list(self._file)
        if not en_route:
            return None
        lu = lecture_rapide.dernier_rapproche(self.dossier)
        if lu is None:
            return None
        avant = [g for g in en_route if g.revision is None or lu[0].revision < g.revision]
        if any(g.operation is None for g in avant):
            return None
        try:
            return calculer(lu, [g.operation for g in avant])
        except Exception:       # y compris un refus : il peut venir d'un geste en route qui n'aboutira pas
            return None
