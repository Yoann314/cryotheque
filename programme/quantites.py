"""Quantités restantes, consommations et création d'aliquots liés à leur parent."""

import re
from copy import deepcopy
from decimal import Decimal, InvalidOperation

from .erreurs import Erreur


_MESURE = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*(.*?)\s*$")


def _lire(valeur, unite_defaut="", champ="quantité"):
    m = _MESURE.fullmatch(str(valeur or ""))
    if not m:
        raise Erreur("USAGE", f"{champ.capitalize()} illisible : « {valeur} » (ex. 0,5 mL).")
    try:
        nombre = Decimal(m.group(1).replace(",", "."))
    except InvalidOperation:
        raise Erreur("USAGE", f"{champ.capitalize()} illisible : « {valeur} ».")
    if not nombre.is_finite() or nombre < 0:
        raise Erreur("USAGE", f"{champ.capitalize()} doit être un nombre positif ou nul.")
    unite = m.group(2).strip() or unite_defaut
    return nombre, unite


def _meme_unite(a, b):
    normaliser = lambda x: x.casefold().replace("µ", "u").replace("μ", "u").replace(" ", "")
    return normaliser(a) == normaliser(b)


_FAMILLES = ({"l": Decimal(1), "ml": Decimal("1e-3"), "ul": Decimal("1e-6"), "nl": Decimal("1e-9")},
             {"g": Decimal(1), "mg": Decimal("1e-3"), "ug": Decimal("1e-6"), "ng": Decimal("1e-9")})


def _convertir(nombre, de, vers):
    """`nombre` exprimé dans l'unité `vers` ; 200 µL valent 0,2 mL. Refuse deux unités sans rapport."""
    if _meme_unite(de, vers):
        return nombre
    a, b = (x.casefold().replace("µ", "u").replace("μ", "u").replace(" ", "") for x in (de, vers))
    for famille in _FAMILLES:
        if a in famille and b in famille:
            return nombre * famille[a] / famille[b]
    raise Erreur("USAGE", f"Unité incompatible : « {de} » au lieu de « {vers} ».")


def _formater(nombre, unite):
    s = format(nombre.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return f"{s} {unite}".strip()


def consommer(inv, ref, quantite, epuiser=False):
    """Retire la quantité utilisée ; `epuiser` : le tube est fini, sa place se libère."""
    from . import metier

    tube = metier.trouver_tube(inv, ref)
    if tube.statut not in ("present", "sorti") or metier.emprunt_actif(inv, tube.id):
        raise Erreur("USAGE", "Seul un tube présent ou sorti, non emprunté, peut être consommé.")
    disponible, unite = _lire(tube.quantite, champ="quantité restante")
    utilise, unite_utilisee = _lire(quantite, unite, "quantité consommée")
    if utilise <= 0:
        raise Erreur("USAGE", "La quantité consommée doit être supérieure à zéro.")
    utilise = _convertir(utilise, unite_utilisee, unite)
    if utilise > disponible:
        raise Erreur("USAGE", f"Quantité insuffisante : {tube.quantite} disponible.")
    tube.quantite = _formater(disponible - utilise, unite)
    if epuiser:
        metier.modifier_tube(inv, tube.id, statut="epuise")
    return tube.quantite


def creer_aliquots(inv, ref, nombre, quantite="", nom="", vers="", type_tube="", epuiser=False):
    """Répartit un tube en `nombre` tubes, dans sa boîte ou dans la boîte `vers`.

    Sans quantité connue dans le tube d'origine, rien n'est décompté."""
    from . import metier

    source = metier.trouver_tube(inv, ref)
    if source.statut not in ("present", "sorti") or metier.emprunt_actif(inv, source.id):
        raise Erreur("USAGE", "Seul un tube présent ou sorti, non emprunté, peut être aliquoté.")
    try:
        n = int(str(nombre).strip())
    except (TypeError, ValueError):
        raise Erreur("USAGE", f"Nombre d'aliquots invalide : « {nombre} ».")
    if n < 1 or n > 384:
        raise Erreur("USAGE", "Le nombre d'aliquots doit être compris entre 1 et 384.")

    connue = bool(str(source.quantite or "").strip())
    disponible, unite = _lire(source.quantite, champ="quantité restante") if connue else (None, "")
    par_aliquot, unite_aliquot, total = None, "", None
    if connue or str(quantite or "").strip():
        par_aliquot, unite_aliquot = _lire(quantite, unite, "quantité par aliquot")
        if par_aliquot <= 0:
            raise Erreur("USAGE", "La quantité par aliquot doit être supérieure à zéro.")
    if connue:
        total = _convertir(par_aliquot * n, unite_aliquot, unite)
        if total > disponible:
            raise Erreur("USAGE", f"Quantité insuffisante : {source.quantite} disponible pour {n} aliquot(s).")

    boite = metier.trouver_boite(inv, str(vers or "").strip() or source.boite)
    acceptes = metier.types_acceptes_boite(inv, boite)
    if not type_tube and boite.id != source.boite:
        # Le modèle du tube d'origine s'il entre dans la boîte choisie, sinon le modèle habituel de celle-ci.
        type_tube = next((metier.nom_type_tube(inv, x) for x in acceptes
                          if metier.nom_type_tube(inv, x) == source.type_tube), "")
    prefixe = str(nom or "").strip() or f"{source.nom} — aliquot {{n}}"
    noms = [prefixe.replace("{n}", str(i)) for i in range(1, n + 1)]
    enfants = metier.ajouter_tubes(inv, boite.id, noms, type_echantillon=source.type_echantillon,
                                   type_tube=type_tube or None)
    for enfant in enfants:
        if not type_tube and boite.id == source.boite:
            enfant.type_tube = source.type_tube
        enfant.tags = list(source.tags)
        enfant.date_congelation = source.date_congelation
        enfant.provenance = source.provenance
        enfant.bouchon = source.bouchon
        enfant.groupe = source.groupe
        enfant.notes = source.notes
        enfant.lien = source.lien
        enfant.precieux = source.precieux
        enfant.risque = source.risque
        enfant.cycles = 0
        enfant.quantite = _formater(par_aliquot, unite_aliquot) if par_aliquot is not None else ""
        enfant.issu_de = source.id
        # Les microtubes rangés dans un Falcon restent dans ce Falcon.
        enfant.champs = {k: deepcopy(v) for k, v in source.champs.items() if k != "personnel_microtubes"}
    if source.statut == "present":
        source.cycles = (source.cycles or 0) + 1
    if connue:
        source.quantite = _formater(disponible - total, unite)
    if epuiser:
        metier.modifier_tube(inv, source.id, statut="epuise")
    return enfants
