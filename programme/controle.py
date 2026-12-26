"""Contrôle de l'inventaire : on ouvre une boîte devant le congélateur et on compare avec ce qui est écrit.

Un tube introuvable est noté perdu (il libère sa place), un tube de plus entre dans l'inventaire, un tube noté
sorti mais retrouvé reprend sa place. La boîte garde la date, l'auteur et le constat du dernier contrôle.
"""

from datetime import date

from . import emprunts, metier
from .erreurs import Erreur
from .horloge import aujourdhui

MOIS_PAR_DEFAUT = 12


def _liste(valeur, quoi):
    if valeur in (None, ""):
        return []
    if not isinstance(valeur, list):
        raise Erreur("USAGE", f"« {quoi} » doit être une liste.")
    return valeur


def _tube_de(inv, boite, ref):
    t = metier.trouver_tube(inv, str(ref))
    if t.boite != boite.id:
        raise Erreur("USAGE", f"Le tube « {t.nom} » n'est pas dans cette boîte.")
    return t


def _ranger_trouve(inv, boite, trouve):
    """Un tube de plus dans la boîte : connu ailleurs (perdu, sorti, autre boîte), ou jamais noté."""
    trouve = trouve if isinstance(trouve, dict) else dict(nom=str(trouve))
    position = str(trouve.get("position") or "").strip() or None
    if not trouve.get("tube"):
        return metier.ajouter_tubes(inv, boite.id, [str(trouve.get("nom") or "")], position)[0].id
    t = metier.trouver_tube(inv, str(trouve["tube"]))
    pret = metier.emprunt_actif(inv, t.id)
    if pret:
        pret["rendu_le"] = aujourdhui()
    if t.statut not in metier.STATUTS_PRESENTS:
        t.boite, t.ligne, t.colonne = boite.id, None, None
    metier.modifier_tube(inv, t.id, statut="present")
    metier.deplacer_tube(inv, t.id, boite.id, position)
    return t.id


def controler(inv, ref, auteur, manquants=None, retrouves=None, trouves=None, introuvable=False):
    """Enregistre ce qu'on a vu dans une boîte. Sans écart, « tout est là »."""
    boite = metier.trouver_boite(inv, ref)
    manquants = _liste(manquants, "manquants")
    retrouves = _liste(retrouves, "retrouves")
    trouves = _liste(trouves, "trouves")
    if introuvable and (manquants or retrouves or trouves):
        raise Erreur("USAGE", "Une boîte introuvable n'a pas de tubes à décrire.")
    for x in manquants:
        t = _tube_de(inv, boite, x)
        if t.statut not in metier.STATUTS_PRESENTS:
            raise Erreur("USAGE", f"Le tube « {t.nom} » n'est déjà plus dans cette boîte.")
        if metier.emprunt_actif(inv, t.id):
            raise Erreur("USAGE", f"Le tube « {t.nom} » est prêté : son absence est normale.")
        metier.modifier_tube(inv, t.id, statut="perdu")
    for x in retrouves:
        t = _tube_de(inv, boite, x)
        pret = metier.emprunt_actif(inv, t.id)
        if pret:
            emprunts.rendre(inv, pret["id"])
        elif t.statut != "present":
            metier.modifier_tube(inv, t.id, statut="present")
    for x in trouves:
        _ranger_trouve(inv, boite, x)
    boite.verifiee_le, boite.verifiee_par = aujourdhui(), str(auteur or "").strip()
    boite.constat = "introuvable" if introuvable else "ecarts" if manquants or retrouves or trouves else "conforme"
    return dict(boite=boite.id, constat=boite.constat, manquants=len(manquants), retrouves=len(retrouves), trouves=len(trouves))


def _limite(mois):
    """Le jour avant lequel un contrôle est trop ancien."""
    n = max(1, min(120, int(mois or MOIS_PAR_DEFAUT)))
    jour = aujourdhui()
    total = jour.year * 12 + jour.month - 1 - n
    return date(total // 12, total % 12 + 1, min(jour.day, 28))


def _ordre(b):
    """L'ordre où l'on rencontre les boîtes devant l'appareil : étage, rack, tiroir, place."""
    return tuple(b.chemin) if b.chemin else tuple(-1 if x is None else x for x in (b.etage, b.rack, b.tiroir, b.place))


def bilan(inv, mois=MOIS_PAR_DEFAUT, appareil=None):
    """Où en est le contrôle : par appareil, ce qui reste à voir, dans l'ordre des emplacements."""
    limite = _limite(mois)
    appareils = []
    for a in inv.appareils:
        if appareil and metier.normaliser(str(appareil)) not in (metier.normaliser(a.id), metier.normaliser(a.nom)):
            continue
        boites = sorted((b for b in inv.boites if b.appareil == a.id), key=_ordre)
        if not boites:
            continue
        lignes = [dict(boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b),
                       verifiee_le=b.verifiee_le.isoformat() if isinstance(b.verifiee_le, date) else "",
                       verifiee_par=b.verifiee_par, constat=b.constat,
                       a_controler=not isinstance(b.verifiee_le, date) or b.verifiee_le < limite) for b in boites]
        appareils.append(dict(appareil=a.id, nom=a.nom, boites=len(lignes),
                              a_controler=sum(x["a_controler"] for x in lignes),
                              introuvables=sum(x["constat"] == "introuvable" for x in lignes), detail=lignes))
    return dict(depuis=limite.isoformat(), boites=sum(a["boites"] for a in appareils),
                a_controler=sum(a["a_controler"] for a in appareils),
                introuvables=sum(a["introuvables"] for a in appareils), appareils=appareils)
