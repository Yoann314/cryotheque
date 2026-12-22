"""Tri déterministe des tubes d'une boîte et plan de déplacement réalisable."""

import hashlib
import json
import re
from datetime import date, datetime

from . import metier
from .erreurs import Erreur
from .lecture import normaliser

CRITERES = ("nom", "souche", "plasmide", "date", "tag")


def empreinte(inv):
    brut = json.dumps(metier.photo(inv), ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(brut).hexdigest()


def _naturel(texte):
    return tuple((1, int(x)) if x.isdigit() else (0, x) for x in re.split(r"(\d+)", normaliser(texte)) if x)


def _champ(inv, tube, noms):
    types = {x["nom"]: x for x in inv.types}
    ty = types.get(tube.type_echantillon, {})
    libelles = {c["cle"]: normaliser(c["libelle"]) for c in ty.get("champs", [])}
    aliases = {normaliser(x) for x in noms}
    for cle, valeur in tube.champs.items():
        if normaliser(cle) in aliases or libelles.get(cle, "") in aliases:
            return str(valeur or "").strip()
    return ""


def _date(valeur):
    if isinstance(valeur, (date, datetime)):
        return valeur.isoformat()
    brut = str(valeur or "").strip()
    for forme in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return date.fromisoformat(brut).isoformat() if forme == "%Y-%m-%d" else (
                datetime.strptime(brut, forme).date().isoformat())
        except ValueError:
            pass
    return ""


def _cle_tri(inv, boite, tube, critere, garder_groupes):
    nom = _naturel(tube.nom)
    if critere == "souche":
        valeur = _champ(inv, tube, ("souche", "strain"))
        primaire = (not bool(valeur), _naturel(valeur))
        secondaire = nom
    elif critere == "plasmide":
        valeur = _champ(inv, tube, ("plasmide", "plasmid", "construction"))
        primaire = (not bool(valeur), _naturel(valeur))
        secondaire = nom
    elif critere == "date":
        valeur = _date(tube.date_congelation) or _date(
            _champ(inv, tube, ("date de prélèvement", "date de sacrifice", "date")))
        primaire = (not bool(valeur), valeur)
        secondaire = nom
    elif critere == "tag":
        tags = sorted(set(tube.tags + inv.tags_herites_tube(tube)), key=normaliser)
        primaire = (not bool(tags), tuple(_naturel(x) for x in tags))
        secondaire = nom
    else:
        # Le tri naturel garde ensemble les noms partageant un préfixe et remet 2 avant 10.
        primaire, secondaire = nom, ()
    groupe = _naturel(tube.groupe) if tube.groupe else ()
    return (not bool(tube.groupe), groupe, primaire, secondaire, tube.id) if garder_groupes else (
        primaire, secondaire, tube.id)


def _mouvements(inv, boite, tubes, destinations):
    tous = metier.positions_boite(inv, boite)
    courants = {t.id: (t.ligne, t.colonne) for t in tubes}
    cibles = {ident: pos for ident, pos in destinations.items() if courants[ident] != pos}
    occupation = {pos: ident for ident, pos in courants.items()}
    if not cibles:
        return []
    tampons = [p for p in tous if p not in occupation and p not in set(destinations.values())]
    tampon = tampons[0] if tampons else None
    mouvements = []

    def afficher(pos):
        return metier.texte_position(inv, boite.gabarit, *pos, boite) if pos != "EXTERNE" else "portoir tampon / glace"

    def deplacer(ident, vers):
        depart = courants[ident]
        mouvements.append(dict(tube=ident, nom=next(t.nom for t in tubes if t.id == ident),
                               de=afficher(depart), vers=afficher(vers),
                               temporaire=vers == "EXTERNE" or vers == tampon))
        occupation.pop(depart, None)
        if vers != "EXTERNE":
            occupation[vers] = ident
        courants[ident] = vers

    restants = set(cibles)
    while True:
        libres = [ident for ident in restants if cibles[ident] not in occupation]
        if not libres:
            break
        ident = min(libres, key=lambda x: cibles[x])
        deplacer(ident, cibles[ident])
        restants.remove(ident)
    while restants:
        depart_cycle = min(restants)
        pos_vide = courants[depart_cycle]
        zone = tampon if tampon is not None and tampon not in occupation else "EXTERNE"
        deplacer(depart_cycle, zone)
        while pos_vide != cibles[depart_cycle]:
            precedent = next((ident for ident in restants if ident != depart_cycle
                              and cibles[ident] == pos_vide), None)
            if precedent is None:
                # La chaîne arrive à la destination du tube tenu en tampon.
                deplacer(depart_cycle, cibles[depart_cycle])
                break
            ancien = courants[precedent]
            deplacer(precedent, pos_vide)
            restants.discard(precedent)
            pos_vide = ancien
        restants.discard(depart_cycle)
        if courants[depart_cycle] == zone:
            deplacer(depart_cycle, cibles[depart_cycle])
    return mouvements


def calculer(inv, boite_ref, critere="nom", compacter=False, garder_groupes=False):
    if critere not in CRITERES:
        raise Erreur("USAGE", f"Critère de tri inconnu : {critere}.")
    boite = metier.trouver_boite(inv, boite_ref)
    if metier.emprunt_actif(inv, boite.id):
        raise Erreur("USAGE", "Une boîte empruntée ne peut pas être triée.")
    if any(t.boite == boite.id and t.statut == "sorti" for t in inv.tubes):
        raise Erreur("USAGE", "Remettez ou enregistrez le retour des tubes sortis avant de trier la boîte.")
    if any(metier.emprunt_actif(inv, t.id) for t in inv.tubes if t.boite == boite.id):
        raise Erreur("USAGE", "Enregistrez le retour des tubes empruntés avant de trier la boîte.")
    positions = metier.positions_boite(inv, boite)
    if not positions:
        raise Erreur("USAGE", "Cette boîte n'a pas de positions détaillées à trier.")
    tubes = [t for t in inv.tubes if t.boite == boite.id and t.statut == "present"
             and (t.ligne, t.colonne) in positions]
    tries = sorted(tubes, key=lambda t: _cle_tri(inv, boite, t, critere, garder_groupes))
    destinations = positions[:len(tries)] if compacter else sorted((t.ligne, t.colonne) for t in tubes)
    affectations = {t.id: destinations[i] for i, t in enumerate(tries)}
    mouvements = _mouvements(inv, boite, tubes, affectations)
    changements = []
    for t in tubes:
        avant = metier.texte_position(inv, boite.gabarit, t.ligne, t.colonne, boite)
        apres = metier.texte_position(inv, boite.gabarit, *affectations[t.id], boite)
        changements.append(dict(tube=t.id, nom=t.nom, avant=avant, apres=apres,
                                change=avant != apres))
    return dict(boite=boite.id, contenu=boite.contenu, adresse=metier.adresse(inv, boite),
                critere=critere, compacter=bool(compacter), garder_groupes=bool(garder_groupes),
                changements=changements, mouvements=mouvements,
                modifications=[dict(tube=ident, position=metier.texte_position(
                    inv, boite.gabarit, *pos, boite)) for ident, pos in affectations.items()],
                empreinte=empreinte(inv))
