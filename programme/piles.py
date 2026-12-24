"""Boîtes et objets empilés librement : ce qui repose sur quoi, et la gravité.

Rien ne flotte jamais : quand un élément part, ce qui était dessus descend d'un cran et prend sa place.
"""

from dataclasses import dataclass

from modeles.generateur import supports
from modeles.generateur.modele import Boite

from .erreurs import Erreur


@dataclass
class Element:
    """Une boîte ou un objet posé sur un support."""
    objet: object
    niveau: int
    cases: frozenset     # {(colonne, rangée)}


def elements(inv, s, sauf=()):
    """Ce que porte un support, du bas vers le haut."""
    from . import objets_poses
    res = []
    for b in inv.boites:
        if b.appareil == s.appareil and b.id not in sauf and not b.chemin and (lu := s.lire(b.cle)):
            res.append(Element(b, lu[0], frozenset([s.case(lu[1])])))
    if s.genre != "rack":
        for o in inv.objets_poses:
            if (o.appareil, o.plateau) == (s.appareil, s.numero) and o.id not in sauf:
                res.append(Element(o, objets_poses.niveau(o), frozenset(objets_poses.cellules(o))))
    return sorted(res, key=lambda e: (e.niveau, e.objet.id))


def poser(s, element, niveau):
    """Change le niveau d'un élément déjà sur ce support."""
    o = element.objet
    if isinstance(o, Boite):
        colonne, rangee = next(iter(element.cases))
        o.etage, o.rack, o.tiroir, o.place = s.cle(niveau, s.place(colonne, rangee))
    else:
        o.champs = {k: v for k, v in (o.champs or {}).items() if k != "niveau"}
        if niveau:
            o.champs["niveau"] = niveau
    element.niveau = niveau


def sommet(inv, s, cases, sauf=()):
    """Premier niveau libre au-dessus de ces cases."""
    return max((e.niveau + 1 for e in elements(inv, s, sauf) if e.cases & set(cases)), default=0)


def tasser(inv, s):
    """Fait descendre tout ce qui ne repose sur rien. Renvoie les objets qui ont bougé."""
    hauteurs, bouges = {}, []
    for e in elements(inv, s):
        niveau = max(hauteurs.get(c, 0) for c in e.cases)
        if niveau < e.niveau:
            poser(s, e, niveau)
            bouges.append(e.objet)
        for c in e.cases:
            hauteurs[c] = max(e.niveau, niveau) + 1
    return bouges


def tout_tasser(inv):
    from . import objets_poses
    reperes = supports.Reperes(inv)
    a_voir = {lu[0] for b in inv.boites if (lu := reperes(b.appareil, b.cle)) and lu[1]}
    a_voir |= {s for o in inv.objets_poses if objets_poses.niveau(o) and (s := supports.surface(inv, o.appareil, o.plateau))}
    for s in a_voir:
        tasser(inv, s)


def dessus(inv, s, ident):
    """Ce qui repose sur un élément, en cascade, du bas vers le haut (sans lui)."""
    tous = elements(inv, s)
    pile = [e for e in tous if e.objet.id == ident]
    for porteur in pile:
        pile += [e for e in tous if e not in pile and e.niveau == porteur.niveau + 1 and e.cases & porteur.cases]
    return pile[1:]


def trouver(inv, ident):
    """(support, élément) d'une boîte ou d'un objet posé ; support None si la boîte est dans un vrai tiroir."""
    b = next((b for b in inv.boites if b.id == ident), None)
    if b:
        lu = supports.support_de(inv, b.appareil, b.cle)
        return (lu[0], Element(b, lu[1], frozenset([lu[0].case(lu[2])]))) if lu else (None, None)
    from . import objets_poses
    o = next((o for o in inv.objets_poses if o.id == ident), None)
    s = supports.surface(inv, o.appareil, o.plateau) if o else None
    return (s, Element(o, objets_poses.niveau(o), frozenset(objets_poses.cellules(o)))) if s else (None, None)


def emporter(inv, depart, element, arrivee, colonne, rangee, niveau, avec_dessus):
    """Déplace un élément (dont le coin passe en colonne, rangée, niveau), avec ou sans ce qu'il porte.

    Tout est vérifié avant le premier changement : une pile ne part jamais à moitié."""
    from . import objets_poses
    pile = [element] + (dessus(inv, depart, element.objet.id) if avec_dessus else [])
    ids = {e.objet.id for e in pile}
    c0, r0 = min(c for c, _ in element.cases), min(r for _, r in element.cases)
    dc, dr, dk = colonne - c0, rangee - r0, niveau - element.niveau
    prises = {}
    for e in elements(inv, arrivee, ids):
        for case in e.cases:
            prises[(e.niveau, case)] = e.objet
    prevu = []
    for e in pile:
        cases = {(c + dc, r + dr) for c, r in e.cases}
        k = e.niveau + dk
        if any(not (1 <= c <= arrivee.colonnes and 1 <= r <= arrivee.rangees
                    and arrivee.place(c, r) <= arrivee.places) for c, r in cases):
            raise Erreur("PLACE_OCCUPEE", "La pile dépasse du bord : posez-la plus loin du bord ou allégez-la.")
        if k >= arrivee.niveaux:
            raise Erreur("PLACE_OCCUPEE", "L'étage n'est pas assez haut pour empiler un objet de plus.")
        genant = next((prises[(k, c)] for c in cases if (k, c) in prises), None)
        if genant:
            nom = genant.contenu if isinstance(genant, Boite) else genant.nom
            raise Erreur("PLACE_OCCUPEE", f"Cette place est occupée par {genant.id} « {nom} ».")
        if not isinstance(e.objet, Boite):
            if arrivee.genre == "rack":
                raise Erreur("USAGE", "Seules des boîtes s'empilent à la place d'un rack.")
            objets_poses.exiger_compatible(inv, arrivee, e.objet.type)
        prevu.append((e, k, dc, dr))
    app = inv.appareil(arrivee.appareil)
    for e, k, dc, dr in prevu:
        o = e.objet
        if isinstance(o, Boite):
            c, r = next(iter(e.cases))
            from . import metier
            o.appareil = app.id
            metier.positionner_boite(o, app, arrivee.cle(k, arrivee.place(c + dc, r + dr)))
        else:
            o.appareil, o.plateau, o.colonne, o.rangee = app.id, arrivee.numero, o.colonne + dc, o.rangee + dr
            e.cases = frozenset(objets_poses.cellules(o))
            poser(arrivee, e, k)
