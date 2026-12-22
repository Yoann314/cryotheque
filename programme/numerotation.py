"""Conventions de numérotation spatiale des inventaires.

Les anciennes versions numérotaient plusieurs niveaux du haut vers le bas.
Cette migration conserve l'identité et le contenu de chaque objet, mais réattribue
les coordonnées pour que les numéros croissent du bas vers le haut.
"""

import json

from . import metier
from .erreurs import Erreur
from .lecture import cle_valeur, normaliser, texte

VERSION_NIVEAUX = "bas_haut_v1"


def convention_lot(lot):
    return convention_parametres(lot.parametres)


def convention_parametres(parametres):
    valeurs = [texte(l.get("valeur")) for l in parametres
               if texte(l.get("cle")) == "convention_niveaux"]
    if len(valeurs) > 1:
        raise Erreur("FICHIERS_INVALIDES", "Plusieurs conventions de numérotation dans la configuration.")
    convention = valeurs[0] if valeurs else ""
    if convention and convention != VERSION_NIVEAUX:
        raise Erreur("FICHIERS_INVALIDES", f"Convention de numérotation inconnue : « {convention} ».")
    return convention


def convertir_source(lot):
    """Normalise en mémoire une archive ou une sauvegarde déjà rapprochée."""
    if not convention_lot(lot):
        convertir_ancienne_numerotation(lot.inv, lot.mouvements, lot.corbeille)


def _correspondance(ordinaux):
    """Inverse le sens des numéros en gardant les espaces laissés par des suppressions."""
    valeurs = set(ordinaux)
    if not valeurs:
        return {}
    maximum = max(valeurs)
    return {ancien: maximum + 1 - ancien for ancien in valeurs}


def _adresses_a_convertir(inv, mouvements, corbeille):
    """Repère les références actives avant de renuméroter les objets en mémoire."""
    references = []
    ids = {normaliser(x.id) for x in inv.boites + inv.tubes}
    def ajouter(ligne, cle, donnees=None):
        adresse, sep, pos = texte(ligne.get(cle)).partition(":")
        if not adresse or normaliser(adresse) in ids:
            return
        try:
            app, place = metier.lire_adresse(inv, adresse)
        except Erreur:
            return  # Un nom libre ou une destination déjà inexistante.
        if not app.hierarchie_libre:
            references.append((ligne, cle, app, place, sep + pos, donnees))

    for ligne in mouvements:
        if cle_valeur("etat_mouvement", ligne.get("etat"), "attente") != "attente":
            continue
        if cle_valeur("action_mouvement", ligne.get("action"), "") != "ranger":
            ajouter(ligne, "objet")
        ajouter(ligne, "destination")
    for ligne in corbeille:
        if normaliser(ligne.get("type_objet")) not in ("boite", "box"):
            continue
        try:
            donnees = json.loads(ligne["donnees"])
            if not isinstance(donnees.get("boite"), dict):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise Erreur("FICHIERS_INVALIDES", "Boîte illisible dans la corbeille, migration annulée.") from e
        ajouter(ligne, "origine", donnees)
    for emprunt in inv.emprunts:
        if not emprunt.get("rendu_le"):
            ajouter(emprunt, "adresse_origine")
    return references


def convertir_ancienne_numerotation(inv, mouvements=(), corbeille=()):
    """Remappe les étages et tiroirs historiques vers une numérotation bas-vers-haut.

    Les canisters et les cannes d'azote sont des emplacements autour de la cuve,
    pas des étages superposés : leur adresse reste stable. Les niveaux de tiroir
    dans chaque canne, eux, sont renumérotés du bas vers le haut.
    Les places restent ordonnées de l'avant vers le fond.
    """
    references = _adresses_a_convertir(inv, mouvements, corbeille)
    changements = []
    numeros_etages = {}
    appareils = {a.id: a for a in inv.appareils}

    par_appareil = {}
    for e in inv.etages:
        app = appareils.get(e.appareil)
        if app and app.type != "azote":
            par_appareil.setdefault(e.appareil, []).append(e)

    for app_id, etages in par_appareil.items():
        correspondance = _correspondance(e.numero for e in etages)
        numeros_etages[app_id] = correspondance
        for etage in etages:
            ancien = etage.numero
            etage.numero = correspondance[ancien]
            if ancien != etage.numero:
                changements.append((etage.id, "etage", ancien, etage.numero))
        for rack in inv.racks:
            if rack.appareil == app_id and rack.etage in correspondance:
                ancien = rack.etage
                rack.etage = correspondance[ancien]
                if ancien != rack.etage:
                    changements.append((rack.id, "etage", ancien, rack.etage))
        for boite in inv.boites:
            if boite.appareil == app_id and boite.etage in correspondance:
                ancien = boite.etage
                boite.etage = correspondance[ancien]
                if ancien != boite.etage:
                    changements.append((boite.id, "etage", ancien, boite.etage))

    tiroirs_par_parent = {}
    for tiroir in inv.tiroirs:
        tiroirs_par_parent.setdefault(tiroir.parent, []).append(tiroir)
    numeros_tiroirs = {}
    for parent, tiroirs in tiroirs_par_parent.items():
        correspondance = _correspondance(t.numero for t in tiroirs)
        numeros_tiroirs[parent] = correspondance
        for tiroir in tiroirs:
            ancien = tiroir.numero
            tiroir.numero = correspondance[ancien]
            if ancien != tiroir.numero:
                changements.append((tiroir.id, "tiroir", ancien, tiroir.numero))

    racks = {(r.appareil, r.etage, r.position): r for r in inv.racks}
    for boite in inv.boites:
        app = appareils.get(boite.appareil)
        if not app or boite.tiroir is None:
            continue
        if app.type == "tiroirs":
            parent = app.id
        else:
            rack = racks.get((app.id, boite.etage, boite.rack))
            parent = rack.id if rack else None
        correspondance = numeros_tiroirs.get(parent, {})
        if boite.tiroir in correspondance:
            ancien = boite.tiroir
            boite.tiroir = correspondance[ancien]
            if ancien != boite.tiroir:
                changements.append((boite.id, "tiroir", ancien, boite.tiroir))

    # La façade est décrite du haut vers le bas ; seuls les numéros changent,
    # afin de conserver chaque tiroir à sa place physique.
    from modeles.generateur.modele import ecrire_facade, lire_facade

    for app in inv.appareils:
        if app.type != "tiroirs" or not app.facade_tiroirs:
            continue
        try:
            rangees = lire_facade(app.facade_tiroirs)
        except (TypeError, ValueError) as e:
            raise Erreur("FICHIERS_INVALIDES", f"Façade des tiroirs de {app.nom} illisible : migration annulée.") from e
        correspondance = numeros_tiroirs.get(app.id, {})
        rangees = [[(correspondance.get(n, n), largeur, couches)
                    for n, largeur, couches in rangee] for rangee in rangees]
        app.facade_tiroirs = ecrire_facade(rangees)

    for ligne, cle, app, (etage, rack, tiroir, place), suffixe, donnees in references:
        etage = numeros_etages.get(app.id, {}).get(etage, etage)
        parent = app.id if app.type == "tiroirs" else getattr(racks.get((app.id, etage, rack)), "id", None)
        tiroir = numeros_tiroirs.get(parent, {}).get(tiroir, tiroir)
        adresse = metier.adresse_de(inv, app.id, (etage, rack, tiroir, place)) + suffixe
        ligne[cle] = adresse
        if donnees is not None:
            donnees["origine"] = adresse
            donnees["boite"].update(etage=etage, tiroir=tiroir, adresse=adresse)
            ligne["donnees"] = json.dumps(donnees, ensure_ascii=False)

    return changements
