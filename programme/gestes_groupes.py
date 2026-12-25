"""Le même geste sur plusieurs boîtes et tubes à la fois, en un seul enregistrement (donc une seule annulation)."""

from . import metier
from .erreurs import Erreur
from .lecture import normaliser

VALEURS = ("statut", "type", "type_tube", "bouchon", "congele", "quantite", "precieux", "risque", "notes", "champs", "garder_jusqu_au")


def _textes(valeur):
    liste = valeur.split(",") if isinstance(valeur, str) else valeur or []
    if not isinstance(liste, (list, tuple)):
        raise Erreur("USAGE", "Les tags doivent être une liste de textes.")
    return [str(x).strip() for x in liste if str(x).strip()]


def appliquer(c, objets, ajouter_tags=None, retirer_tags=None, valeurs=None, corbeille=False):
    """objets : identifiants de boîtes et de tubes ; valeurs ne concerne que les tubes, sauf la fin de garde."""
    inv = c.inv
    if not isinstance(objets, list) or not objets:
        raise Erreur("USAGE", "Choisissez au moins une boîte ou un tube.")
    boites, tubes = {b.id: b for b in inv.boites}, {t.id: t for t in inv.tubes}
    ids = list(dict.fromkeys(str(x).strip().upper() for x in objets))
    inconnus = [x for x in ids if x not in boites and x not in tubes]
    if inconnus:
        raise Erreur("INTROUVABLE", f"« {inconnus[0]} » n'existe plus dans l'inventaire.")
    ajouts, retraits = _textes(ajouter_tags), _textes(retirer_tags)
    valeurs = {k: v for k, v in (valeurs or {}).items() if k in VALEURS and v is not None}
    if corbeille:
        # D'abord les boîtes : elles emportent leurs tubes.
        for x in ids:
            if x in boites:
                c.retirer(x)
        for x in ids:
            if x in tubes and tubes[x].statut != "corbeille":
                metier.modifier_tube(inv, x, statut="corbeille")
        return ids
    if not (ajouts or retraits or valeurs):
        raise Erreur("USAGE", "Indiquez au moins un changement.")
    noms = metier.resoudre_tags(inv, ajouts)[0] if ajouts else []
    partis = {normaliser(t.nom if (t := metier.tag_connu(inv, x)) else x) for x in retraits}
    for x in ids:
        o = boites.get(x) or tubes[x]
        if noms or partis:
            o.tags = [t for t in o.tags if normaliser(t) not in partis] + [n for n in noms if n not in o.tags]
        if valeurs and x in tubes:
            v = dict(valeurs)
            metier.modifier_tube(inv, x, type_echantillon=v.pop("type", None), **v)
        elif "garder_jusqu_au" in valeurs:
            metier.modifier(inv, x, garder_jusqu_au=valeurs["garder_jusqu_au"])
    return ids
