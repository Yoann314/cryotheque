"""Ce que la personne attend à l'écran passe avant ce qui s'enregistre, qui passe avant la page d'entrée et le PDF.

Python ne calcule qu'une chose à la fois : deux travaux menés ensemble vont chacun deux fois moins vite. Les plus
longs demandent donc, ligne après ligne, si un plus pressé est en cours, et lui laissent la place.
"""
import gc
import threading
import time
from contextlib import contextmanager

from modeles.generateur import ecrivain

ARRIERE, ECRITURE, ECRAN = 0, 1, 2
PATIENCE = 5            # s ; jamais plus à la fois : un travail bloqué n'en bloque pas un autre
_en_cours = [0, 0, 0]
_verrou = threading.Lock()
_fil = threading.local()


@contextmanager
def niveau(n):
    """Ce que fait ce fil d'exécution pendant le bloc est de ce niveau, ou du niveau plus pressé qu'il sert déjà.

    Un travail d'arrière-plan fait sur-le-champ, au milieu d'un geste, presse autant que ce geste : il s'attendrait
    lui-même (c'est le cas dans la démonstration et en tournée, où un seul fil fait tout).
    """
    avant = getattr(_fil, "niveau", None)
    n = n if avant is None else max(n, avant)
    _fil.niveau = n
    with _verrou:
        _en_cours[n] += 1
    try:
        yield
    finally:
        _fil.niveau = avant
        with _verrou:
            _en_cours[n] -= 1


_sans = [0]


@contextmanager
def sans_ramassage():
    """Une écriture crée des centaines de milliers de cellules, toutes gardées jusqu'au bout : les passages du
    ramasse-miettes n'y trouvent rien et coûtent 15 à 20 % du temps."""
    with _verrou:
        _sans[0] += 1
        gc.disable()
    try:
        yield
    finally:
        with _verrou:
            _sans[0] -= 1
            if not _sans[0]:
                gc.enable()


def ceder():
    """À appeler souvent dans un long travail, et jamais en tenant un verrou qu'un plus pressé attendrait."""
    n = getattr(_fil, "niveau", None)
    if n is None or not any(_en_cours[n + 1:]):
        return
    fin = time.monotonic() + PATIENCE
    while any(_en_cours[n + 1:]) and time.monotonic() < fin:
        time.sleep(0.005)


ecrivain.ceder = ceder
