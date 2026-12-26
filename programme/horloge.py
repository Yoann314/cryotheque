"""La date d'un geste : refait le lendemain d'une panne, il garde celle du jour où la personne l'a fait."""
import threading
from contextlib import contextmanager
from datetime import date

_fil = threading.local()


def aujourdhui():
    return getattr(_fil, "jour", None) or date.today()


@contextmanager
def le(jour):
    avant, _fil.jour = getattr(_fil, "jour", None), jour
    try:
        yield
    finally:
        _fil.jour = avant
