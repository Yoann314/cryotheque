"""Surfaces où l'on empile librement : étagère, étagère d'un congélateur à tiroirs, pile libre d'un étage à racks.

Une place y a un numéro qui dit aussi la couche : sur une étagère de 12 cases, la case 3 est la place 3,
ce qui est posé dessus la place 15, puis 27… Une case libre est toujours au sol : rien ne flotte.
"""

from dataclasses import dataclass

from .modele import HAUTEUR_BOITE_CM, rangees_tiroirs

NIVEAUX_MAX = 8
GENRE_PILE = "pile"   # « rack » sans métal : des boîtes posées à même l'étage, les unes sur les autres


@dataclass(frozen=True)
class Support:
    genre: str          # « etage », « tiroir » (étagère d'un congélateur à tiroirs) ou « rack » (pile libre)
    appareil: str
    numero: int         # étage, ou numéro du tiroir
    colonnes: int
    rangees: int
    places: int         # cases au sol
    niveaux: int
    position: int = 0   # position du rack

    def cle(self, niveau, place):
        if self.genre == "rack":
            return (self.numero, self.position, niveau + 1, place)
        place += niveau * self.places
        return (self.numero, None, None, place) if self.genre == "etage" else (None, None, self.numero, place)

    def lire(self, cle):
        """(niveau, case) d'une clé de place de ce support, ou None."""
        if len(cle) != 4:
            return None
        if self.genre == "rack":
            return (cle[2] - 1, cle[3]) if cle[:2] == (self.numero, self.position) else None
        if (cle[0], cle[1], cle[2]) != ((self.numero, None, None) if self.genre == "etage" else (None, None, self.numero)):
            return None
        niveau, reste = divmod(cle[3] - 1, self.places)
        return niveau, reste + 1

    def case(self, place):
        return (place - 1) % self.colonnes + 1, (place - 1) // self.colonnes + 1

    def place(self, colonne, rangee):
        return (rangee - 1) * self.colonnes + colonne


def hauteur_libre(app, etage):
    """Hauteur au-dessus d'une étagère (cm) : celle qui est réglée, sinon celle du dessin 3D."""
    return etage.hauteur_utile or (35 if app.type == "paillasse" else 21 if app.allure in ("frigo", "combine") else 25)


def niveaux_pour(hauteur):
    return max(1, min(NIVEAUX_MAX, max(round(hauteur / 13), int(hauteur / 5.25 + 1e-6))))


def etagere(app, e):
    """Support d'un étage ouvert, ou None."""
    if e is None or e.disposition != "ouverte" or not e.capacite or app.hierarchie_libre:
        return None
    colonnes = e.colonnes_plateau or e.capacite
    # Sans réglage, trois niveaux au moins : ce que le logiciel a toujours permis.
    niveaux = niveaux_pour(e.hauteur_utile) if e.hauteur_utile else max(3, niveaux_pour(hauteur_libre(app, e)))
    return Support("etage", app.id, e.numero, colonnes, max(1, -(-e.capacite // colonnes)), e.capacite, niveaux)


def etagere_tiroir(app, t, largeur):
    """Support d'une étagère de congélateur à tiroirs, ou None si c'est un vrai tiroir."""
    if t is None or not t.etagere or app.type != "tiroirs":
        return None
    colonnes = max(1, min(largeur, t.places))
    niveaux = max(1, min(NIVEAUX_MAX, t.hauteur_boites(2)))
    return Support("tiroir", app.id, t.numero, colonnes, max(1, -(-t.places // colonnes)), t.places, niveaux)


def pile(inv, r):
    """Support d'une pile libre posée à la place d'un rack, ou None."""
    try:
        if inv.g_rack(r.gabarit).get("genre") != GENRE_PILE:
            return None
    except KeyError:
        return None
    tiroirs = inv.tiroirs_de(r.id)
    if not tiroirs:
        return None
    places = max(t.places for t in tiroirs)
    return Support("rack", r.appareil, r.etage, 1, places, places, len(tiroirs), r.position)


def supports(inv, appareil=None):
    """Tous les supports de l'inventaire, ou d'un appareil."""
    res = []
    for app in inv.appareils:
        if app.hierarchie_libre or (appareil is not None and app.id != appareil):
            continue
        if app.type == "tiroirs":
            tiroirs = inv.tiroirs_de(app.id)
            if any(t.etagere for t in tiroirs):
                res += [s for r in rangees_tiroirs(app, tiroirs) for t, l, _c in r if (s := etagere_tiroir(app, t, l))]
            continue
        res += [s for e in inv.etages if e.appareil == app.id and (s := etagere(app, e))]
        res += [s for r in inv.racks if r.appareil == app.id and (s := pile(inv, r))]
    return res


def support_de(inv, appareil, cle):
    """(support, niveau, case) qui porte cette place, ou None : tiroir, rack ordinaire, hiérarchie libre."""
    if len(cle) != 4 or None in (appareil, cle[3]):
        return None
    app = next((a for a in inv.appareils if a.id == appareil), None)
    if app is None or app.hierarchie_libre:
        return None
    etage, rack, tiroir, _place = cle
    if rack is not None:
        r = next((r for r in inv.racks if (r.appareil, r.etage, r.position) == (appareil, etage, rack)), None)
        s = pile(inv, r) if r else None
    elif tiroir is not None:
        s = surface(inv, appareil, tiroir)
    else:
        s = surface(inv, appareil, etage)
    lu = s.lire(cle) if s else None
    return (s, *lu) if lu else None


class Reperes:
    """support_de() pour beaucoup de places : les supports ne sont cherchés qu'une fois."""

    def __init__(self, inv, appareil=None):
        self.par = {}
        for s in supports(inv, appareil):
            self.par[(s.appareil, *s.cle(0, 1)[:2 if s.genre == "rack" else 3])] = s

    def __call__(self, appareil, cle):
        if not self.par or len(cle) != 4 or cle[3] is None:
            return None
        s = self.par.get((appareil, *cle[:3])) or self.par.get((appareil, *cle[:2]))
        lu = s.lire(cle) if s else None
        return (s, *lu) if lu else None


def surface(inv, appareil, numero):
    """Étagère qui reçoit boîtes et objets (étage ouvert, ou étagère d'un congélateur à tiroirs), ou None."""
    app = next((a for a in inv.appareils if a.id == appareil), None)
    if app is None:
        return None
    if app.type != "tiroirs":
        return etagere(app, next((e for e in inv.etages if e.appareil == appareil and e.numero == numero), None))
    tiroirs = inv.tiroirs_de(appareil)
    if not any(t.numero == numero and t.etagere for t in tiroirs):
        return None
    return next((etagere_tiroir(app, t, l) for r in rangees_tiroirs(app, tiroirs) for t, l, _c in r
                 if t.numero == numero), None)


def hauteur_en_cm(boites):
    return round(boites * HAUTEUR_BOITE_CM, 1)
