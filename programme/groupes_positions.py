"""Groupes nommés de positions dans une boîte (distincts des lots d'aliquots)."""

import re

from . import metier
from .erreurs import Erreur
from .lecture import normaliser

COULEUR_DEFAUT = "#4F46E5"
_COULEUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _positions(inv, boite):
    ordre = metier.positions_boite(inv, boite)
    return {
        normaliser(metier.texte_position(inv, boite.gabarit, ligne, colonne, boite)):
            metier.texte_position(inv, boite.gabarit, ligne, colonne, boite)
        for ligne, colonne in ordre
    }, ordre


def valider(inv, boite):
    """Valide et canonicalise les groupes importés depuis le classeur."""
    groupes = boite.groupes_positions
    if not isinstance(groupes, list) or len(groupes) > 100:
        raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : liste de groupes de positions invalide.")
    positions, ordre = _positions(inv, boite)
    ordre_texte = {metier.texte_position(inv, boite.gabarit, l, c, boite): i for i, (l, c) in enumerate(ordre)}
    ids, deja = set(), set()
    canoniques = []
    for groupe in groupes:
        if not isinstance(groupe, dict):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : groupe de positions invalide.")
        ident = str(groupe.get("id") or "").strip()
        titre = str(groupe.get("titre") or "").strip()
        couleur = str(groupe.get("couleur") or "").strip()
        membres = groupe.get("positions")
        if not ident or len(ident) > 24 or ident in ids:
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : identifiant de groupe absent ou dupliqué.")
        if not titre or len(titre) > 80:
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : titre de groupe vide ou trop long.")
        if not _COULEUR.fullmatch(couleur):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : couleur de groupe invalide.")
        if not isinstance(membres, list) or not membres:
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : un groupe doit contenir au moins une position.")
        normalises = [normaliser(x) for x in membres if isinstance(x, str)]
        if len(normalises) != len(membres) or len(set(normalises)) != len(normalises):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : position absente ou répétée dans un groupe.")
        if any(x not in positions for x in normalises):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : un groupe vise une position inexistante.")
        if deja.intersection(normalises):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {boite.id} : une position appartient à plusieurs groupes.")
        deja.update(normalises)
        ids.add(ident)
        membres_tries = sorted((positions[x] for x in normalises), key=ordre_texte.__getitem__)
        canoniques.append(dict(id=ident, titre=titre, couleur=couleur.upper(), positions=membres_tries))
    boite.groupes_positions = canoniques
    return canoniques


def _cases(inv, boite, regles):
    """{nom de position: case}, telles que ces règles les nomment."""
    return {normaliser(metier.texte_position(inv, boite.gabarit, *case, regles=regles)): case
            for case in metier.positions_boite(inv, boite)}


def _forme(inv, boite):
    """Ce qui décide du nom des positions : le format de la boîte et ses règles."""
    g = inv.g_boite(boite.gabarit)
    return g["genre"], g["lignes"], g["colonnes"], g["capacite"], metier.regles_position(inv, boite)


def reperes(inv):
    """Les cases de chaque groupe, avant une opération qui peut renommer les positions."""
    return {b.id: (_forme(inv, b), {g["id"]: list(g["positions"]) for g in b.groupes_positions},
                   _cases(inv, b, metier.regles_position(inv, b)))
            for b in inv.boites if b.groupes_positions}


def _renommer(inv, boite, cases, seulement=None):
    """Donne aux positions des groupes leur nom actuel ; ce qui n'existe plus dans la boîte s'en va."""
    groupes = []
    for g in boite.groupes_positions:
        if seulement is None or seulement.get(g["id"]) == g["positions"]:
            noms = [metier.texte_position(inv, boite.gabarit, *cases[p], boite)
                    for p in map(normaliser, g["positions"]) if p in cases]
            g = dict(g, positions=[n for n in noms if n])
        if g["positions"]:
            groupes.append(g)
    boite.groupes_positions = groupes


def suivre(inv, avant):
    """Les groupes restent sur leurs cases, comme les tubes, quand la notation, l'ordre ou l'appareil change."""
    for b in inv.boites:
        if b.groupes_positions:
            forme, positions, cases = avant.get(b.id) or (None, None, None)
            if forme and forme != _forme(inv, b):
                _renommer(inv, b, cases, positions)
            if forme != _forme(inv, b) or positions != {g["id"]: g["positions"] for g in b.groupes_positions}:
                relire(inv, b)


def relire(inv, boite):
    """Valide ; si les positions portent les noms d'une autre notation (écrits avant la version 0.6), les traduit."""
    try:
        return valider(inv, boite)
    except Erreur:
        groupes = boite.groupes_positions
        if not isinstance(groupes, list) or not all(
                isinstance(g, dict) and isinstance(g.get("positions"), list)
                and all(isinstance(p, str) for p in g["positions"]) for g in groupes):
            raise
        noms = {normaliser(p) for g in groupes for p in g["positions"]}
        if noms <= set(_positions(inv, boite)[0]):
            raise                       # autre chose ne va pas
        _notation, ordre, _sauter = metier.regles_position(inv, boite)
        essais = [_cases(inv, boite, (notation, ordre, sauter))
                  for notation in ("alphanumerique", "numerique") for sauter in (False, True)]
        _renommer(inv, boite, max(essais, key=lambda cases: len(noms & set(cases))))
        return valider(inv, boite)


def creer(inv, boite_ref, positions_demandees, titre, couleur=COULEUR_DEFAUT):
    boite = metier.trouver_boite(inv, str(boite_ref or ""))
    valider(inv, boite)
    positions, ordre = _positions(inv, boite)
    if not isinstance(positions_demandees, list) or not positions_demandees:
        raise Erreur("USAGE", "Sélectionnez au moins une position pour créer un groupe.")
    cles = [normaliser(x) for x in positions_demandees if isinstance(x, str)]
    if len(cles) != len(positions_demandees) or len(set(cles)) != len(cles):
        raise Erreur("USAGE", "La sélection contient une position absente ou répétée.")
    if any(c not in positions for c in cles):
        raise Erreur("ADRESSE_INVALIDE", "La sélection contient une position qui n'existe pas dans cette boîte.")
    deja = {normaliser(p) for g in boite.groupes_positions for p in g["positions"]}
    if deja.intersection(cles):
        raise Erreur("USAGE", "Une position sélectionnée appartient déjà à un groupe.")
    titre = str(titre or "").strip()
    couleur = str(couleur or COULEUR_DEFAUT).strip()
    if not titre or len(titre) > 80:
        raise Erreur("USAGE", "Le titre du groupe doit contenir de 1 à 80 caractères.")
    if not _COULEUR.fullmatch(couleur):
        raise Erreur("USAGE", "La couleur du groupe doit être au format hexadécimal #RRGGBB.")
    existants = {g["id"] for g in boite.groupes_positions}
    numero = 1
    while f"GP{numero:04d}" in existants:
        numero += 1
    groupe = dict(id=f"GP{numero:04d}", titre=titre, couleur=couleur.upper(),
                  positions=sorted((positions[c] for c in cles),
                                   key=lambda p: ordre.index(metier.lire_position(inv, boite, p))))
    boite.groupes_positions.append(groupe)
    return groupe["id"]


def ajouter_positions(inv, boite_ref, groupe_ref, positions_demandees):
    boite = metier.trouver_boite(inv, str(boite_ref or ""))
    valider(inv, boite)
    groupe = next((g for g in boite.groupes_positions if g["id"] == str(groupe_ref)), None)
    if not groupe:
        raise Erreur("INTROUVABLE", f"Groupe de positions « {groupe_ref} » introuvable dans {boite.id}.")
    positions, ordre = _positions(inv, boite)
    if not isinstance(positions_demandees, list) or not positions_demandees:
        raise Erreur("USAGE", "Sélectionnez au moins une position pour l'ajouter au groupe.")
    cles = [normaliser(x) for x in positions_demandees if isinstance(x, str)]
    if len(cles) != len(positions_demandees) or len(set(cles)) != len(cles):
        raise Erreur("USAGE", "La sélection contient une position absente ou répétée.")
    if any(c not in positions for c in cles):
        raise Erreur("ADRESSE_INVALIDE", "La sélection contient une position qui n'existe pas dans cette boîte.")
    deja = {normaliser(p): g for g in boite.groupes_positions for p in g["positions"]}
    if any(c in deja and deja[c]["id"] != groupe["id"] for c in cles):
        raise Erreur("USAGE", "Une position sélectionnée appartient déjà à un autre groupe.")
    membres = {normaliser(p) for p in groupe["positions"]}
    membres.update(cles)
    groupe["positions"] = sorted((positions[c] for c in membres), key=lambda p: ordre.index(
        metier.lire_position(inv, boite, p)))
    return groupe["id"]


def modifier(inv, boite_ref, groupe_ref, titre=None, couleur=None):
    boite = metier.trouver_boite(inv, str(boite_ref or ""))
    valider(inv, boite)
    groupe = next((g for g in boite.groupes_positions if g["id"] == str(groupe_ref)), None)
    if not groupe:
        raise Erreur("INTROUVABLE", f"Groupe de positions « {groupe_ref} » introuvable dans {boite.id}.")
    if titre is not None:
        titre = str(titre).strip()
        if not titre or len(titre) > 80:
            raise Erreur("USAGE", "Le titre du groupe doit contenir de 1 à 80 caractères.")
        groupe["titre"] = titre
    if couleur is not None:
        couleur = str(couleur).strip()
        if not _COULEUR.fullmatch(couleur):
            raise Erreur("USAGE", "La couleur du groupe doit être au format hexadécimal #RRGGBB.")
        groupe["couleur"] = couleur.upper()
    return groupe["id"]


def supprimer(inv, boite_ref, groupe_ref):
    boite = metier.trouver_boite(inv, str(boite_ref or ""))
    valider(inv, boite)
    avant = len(boite.groupes_positions)
    boite.groupes_positions = [g for g in boite.groupes_positions if g["id"] != str(groupe_ref)]
    if len(boite.groupes_positions) == avant:
        raise Erreur("INTROUVABLE", f"Groupe de positions « {groupe_ref} » introuvable dans {boite.id}.")
    return str(groupe_ref)


def retirer_une_position(inv, boite_ref, groupe_ref, position):
    boite = metier.trouver_boite(inv, str(boite_ref or ""))
    valider(inv, boite)
    groupe = next((g for g in boite.groupes_positions if g["id"] == str(groupe_ref)), None)
    if not groupe:
        raise Erreur("INTROUVABLE", f"Groupe de positions « {groupe_ref} » introuvable dans {boite.id}.")
    positions, _ordre = _positions(inv, boite)
    cle = normaliser(position)
    if cle not in positions or positions[cle] not in groupe["positions"]:
        raise Erreur("INTROUVABLE", f"La position « {position} » n'appartient pas à ce groupe.")
    retirer_position(inv, boite, positions[cle])
    return str(groupe_ref)


def retirer_position(inv, boite, position):
    cible = normaliser(position)
    for groupe in list(boite.groupes_positions):
        groupe["positions"] = [p for p in groupe["positions"] if normaliser(p) != cible]
        if not groupe["positions"]:
            boite.groupes_positions.remove(groupe)


def affecter_tube(inv, tube_ref, groupe_ref=""):
    tube = metier.trouver_tube(inv, str(tube_ref or ""))
    boite = metier.trouver_boite(inv, tube.boite)
    valider(inv, boite)
    position = metier.texte_position(inv, boite.gabarit, tube.ligne, tube.colonne, boite)
    if not position:
        raise Erreur("ADRESSE_INVALIDE", f"Le tube {tube.id} n'a pas de position de boîte à grouper.")
    cible = next((g for g in boite.groupes_positions if g["id"] == str(groupe_ref)), None) if groupe_ref else None
    if groupe_ref and not cible:
        raise Erreur("INTROUVABLE", f"Groupe de positions « {groupe_ref} » introuvable dans {boite.id}.")
    if cible and position in cible["positions"]:
        return tube.id
    retirer_position(inv, boite, position)
    if cible:
        cible["positions"].append(position)
        ordre = {metier.texte_position(inv, boite.gabarit, l, c, boite): i
                 for i, (l, c) in enumerate(metier.positions_boite(inv, boite))}
        cible["positions"].sort(key=ordre.__getitem__)
    valider(inv, boite)
    return tube.id
