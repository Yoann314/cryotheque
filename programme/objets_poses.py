"""Catalogue local et placement des objets sur les plateaux."""

import json
import re
from copy import copy, deepcopy
from dataclasses import asdict, replace
from functools import lru_cache

from modeles.generateur.modele import ObjetPose

from modeles.generateur.supports import supports, surface

from . import ressources
from .erreurs import Erreur

@lru_cache(maxsize=1)
def _catalogue_fourni():
    objets = json.loads(ressources.lire("interface/3d/catalogue.json"))["objets"]
    return {o["id"]: o for o in objets if o["statut"] == "fait"}


def catalogue(inv):
    return {**_catalogue_fourni(), **inv.catalogue_objets}


# Objet sans modèle à lui : une forme simple aux dimensions et à la couleur choisies (3d/objets/generique.js).
GENERIQUE = "objet-generique"
FORMES_GENERIQUES = ("boite", "bac", "pot", "bouteille", "instrument")


def enregistrer_type(inv, p):
    from .metier import nouvel_id
    cat = catalogue(inv)
    modele = cat.get(p.get("modele"))
    nom = str(p.get("nom") or "").strip()
    if not modele or not nom or len(nom) > 120:
        raise Erreur("USAGE", "Choisissez une forme et un nom d'objet.")
    famille = str(p.get("famille") or modele["famille"]).strip()
    if famille not in {o["famille"] for o in cat.values()}:
        raise Erreur("USAGE", "Cette famille d'objets n'existe pas.")
    options = dict(modele.get("options") or {})
    if (modele.get("modele") or modele["id"]) == GENERIQUE:
        forme, couleur = str(p.get("forme") or FORMES_GENERIQUES[0]), str(p.get("couleur") or "#5b8fb9")
        if forme not in FORMES_GENERIQUES or not re.fullmatch(r"#[0-9a-fA-F]{6}", couleur):
            raise Erreur("USAGE", "La forme ou la couleur de l'objet est invalide.")
        options = dict(forme=forme, couleur=couleur)
    if any(o["nom"].casefold() == nom.casefold() for o in cat.values()):
        raise Erreur("USAGE", "Un objet porte déjà ce nom.")
    try:
        d = {c: int(p[c]) for c in ("largeur", "profondeur", "hauteur")}
    except (ValueError, KeyError, TypeError):
        raise Erreur("USAGE", "Les dimensions sont invalides.")
    if any(not 1 <= v <= 40 for v in d.values()):
        raise Erreur("USAGE", "Les dimensions doivent être comprises entre 1 et 40 cases.")
    ident = nouvel_id("CO", cat)
    # Forme générique : le modèle 3D prend les proportions de l'emprise choisie.
    if options.get("forme"):
        options.update(d)
    inv.catalogue_objets[ident] = dict(id=ident, nom=nom, famille=famille, statut="fait",
                                      modele=modele.get("modele") or modele["id"],
                                      peutContenir=[], encombrement=dict(d, unite="cases"),
                                      **(dict(options=options) if options else {}))
    return ident


def dimensions(objet):
    return objet.largeur, objet.profondeur, objet.hauteur


def compatible(contenant, objet, cat):
    regle = cat.get(contenant, {}).get("peutContenir", [])
    return objet in cat and (objet in regle or cat[objet].get("famille") in regle
                              or cat[objet].get("modele") in regle)


def _contenant(inv, appareil):
    allure = next((a.allure for a in inv.appareils if a.id == appareil), "")
    return {"paillasse": "paillasse", "placard": "placard", "armoire": "armoire-produits",
            "incubateur": "incubateur", "frigo": "frigo-4", "combine": "combine"}.get(allure, "etagere")


def plateau(inv, appareil, numero):
    s = surface(inv, appareil, numero)
    if not s:
        raise Erreur("ADRESSE_INVALIDE", "Ce plateau n'existe pas.")
    return s.colonnes, s.rangees, _contenant(inv, appareil)


def exiger_compatible(inv, s, type_, cat=None):
    if not compatible(_contenant(inv, s.appareil), type_, cat or catalogue(inv)):
        raise Erreur("USAGE", "Cet objet ne peut pas être placé sur ce plateau.")


def niveau(o):
    """Niveau d'empilement d'un objet : 0 posé sur le plateau, 1 posé sur ce qui est dessous, etc."""
    try:
        return max(0, int((o.champs or {}).get("niveau", 0)))
    except (TypeError, ValueError):
        return 0


def niveaux_max(inv, appareil, numero):
    """Nombre de niveaux empilables sur un plateau, d'après sa hauteur utile."""
    s = surface(inv, appareil, numero)
    return s.niveaux if s else 1


def cellules(o):
    return {(c, r) for c in range(o.colonne, o.colonne + o.largeur)
            for r in range(o.rangee, o.rangee + o.profondeur)}


def places_boites_occupees(inv):
    """Cases des plateaux occupées par des objets, à leur niveau, exprimées en clés de boîte."""
    if not inv.objets_poses:
        return {}
    surfaces = {(s.appareil, s.numero): s for s in supports(inv) if s.genre != "rack"}
    places = {}
    for o in inv.objets_poses:
        s = surfaces.get((o.appareil, o.plateau))
        if s:
            for c, r in cellules(o):
                places[(o.appareil, s.cle(niveau(o), s.place(c, r)))] = o
    return places


def plateaux(inv):
    """Ce que l'interface sait de chaque surface : sa grille et ce qui y est posé, niveau par niveau."""
    from . import piles
    cat = catalogue(inv)
    carreaux = {(e.appareil, e.numero): e.taille_carreau_cm for e in inv.etages}
    acceptes, resultat = {}, {}
    boites = {}
    for b in inv.boites:
        boites.setdefault(b.appareil, []).append(b)
    vue = copy(inv)
    for s in supports(inv):
        if s.genre == "rack":
            continue
        contenant = _contenant(inv, s.appareil)
        if contenant not in acceptes:
            acceptes[contenant] = [i for i in cat if compatible(contenant, i, cat)
                                   and (cat[i].get("modele") or i) not in {"falcon-15", "falcon-50"}]
        vue.boites = boites.get(s.appareil, [])
        poses = piles.elements(vue, s)
        resultat[f"{s.appareil}:{s.numero}"] = dict(
            colonnes=s.colonnes, rangees=s.rangees, places=s.places, contenant=contenant,
            taille_carreau_cm=carreaux.get((s.appareil, s.numero)) or None, compatibles=acceptes[contenant],
            occupees=[list(c) for c in sorted({c for e in poses if e.niveau == 0 for c in e.cases})],
            boites=[[*next(iter(e.cases)), e.niveau, e.objet.id] for e in poses if hasattr(e.objet, "contenu")],
            niveaux=s.niveaux)
    return resultat


def noms_par_adresse(inv, a):
    """Ce qui est posé sur chaque case des étagères d'un appareil : {adresse: « Flacon + Kit »}."""
    noms = {}
    for o in sorted((o for o in inv.objets_poses if o.appareil == a.id), key=niveau):
        s = surface(inv, a.id, o.plateau)
        for c, r in cellules(o) if s else ():
            noms.setdefault(f"{a.nom}-{o.plateau}-{s.place(c, r)}", []).append(o.nom)
    return {adresse: " + ".join(liste) for adresse, liste in noms.items()}


def verifier(inv, o, cat=None):
    from . import piles
    s = surface(inv, o.appareil, o.plateau)
    if not s:
        raise Erreur("ADRESSE_INVALIDE", "Ce plateau n'existe pas.")
    exiger_compatible(inv, s, o.type, cat)
    if any(type(n) is not int or n < 1 for n in (o.colonne, o.rangee, o.largeur, o.profondeur, o.hauteur, o.quantite)):
        raise Erreur("USAGE", "Les dimensions, la position et la quantité doivent être positives.")
    if o.colonne + o.largeur - 1 > s.colonnes or o.rangee + o.profondeur - 1 > s.rangees:
        raise Erreur("PLACE_OCCUPEE", "L'objet dépasse du plateau.")
    # Empilement : chaque niveau a ses propres cases ; au-dessus du plateau, l'objet repose sur au moins
    # un objet (ou une boîte) du niveau inférieur.
    k, ici = niveau(o), cellules(o)
    if k >= s.niveaux:
        raise Erreur("PLACE_OCCUPEE", "L'étage n'est pas assez haut pour empiler un objet de plus.")
    voisins = piles.elements(inv, s, (o.id,))
    if any(e.niveau == k and e.cases & ici for e in voisins):
        raise Erreur("PLACE_OCCUPEE", "Une ou plusieurs cases sont déjà occupées.")
    if k and not any(e.niveau == k - 1 and e.cases & ici for e in voisins):
        raise Erreur("PLACE_OCCUPEE", "L'objet doit reposer sur ce qui est posé en dessous.")


def ajouter(inv, p):
    cat = catalogue(inv)
    type_ = p.get("type")
    if type_ not in cat:
        raise Erreur("USAGE", "Type d'objet inconnu.")
    modele = cat[type_].get("modele") or type_
    if modele in {"falcon-15", "falcon-50"}:
        raise Erreur("USAGE", "Placez le Falcon dans une boîte.")
    d = cat[type_]["encombrement"]
    try:
        o = ObjetPose(id=_ident(inv), type=type_, appareil=str(p["appareil"]), plateau=int(p["plateau"]),
                      colonne=int(p["colonne"]), rangee=int(p["rangee"]),
                      largeur=int(d["largeur"]), profondeur=int(d["profondeur"]), hauteur=int(d["hauteur"]),
                      nom=str(p.get("nom") or "").strip(), quantite=1,
                      champs=dict(p.get("champs") or {}))
        if p.get("niveau") not in (None, "", 0, "0"):
            o.champs["niveau"] = int(p["niveau"])
        saisie_quantite = p.get("quantite", 1)
        quantite = int(saisie_quantite)
        if isinstance(saisie_quantite, bool) or str(quantite) != str(saisie_quantite).strip():
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise Erreur("USAGE", "La position de l'objet est invalide.")
    if not o.nom:
        # Sans nom saisi, l'objet prend celui de son modèle (« Erlenmeyer 500 mL »…).
        o.nom = str(cat[type_].get("nom") or type_).strip()
    if quantite < 1:
        raise Erreur("USAGE", "La quantité doit être positive.")
    from . import metier
    # Préparer toutes les unités avant de publier la moindre place ou étiquette.
    travail = copy(inv)
    travail.objets_poses = list(inv.objets_poses)
    travail.tags = list(inv.tags)
    o.tags, _ = metier.resoudre_tags(travail, str(p.get("tags") or "").split(",") if isinstance(p.get("tags"), str) else p.get("tags") or [])
    if modele == "portoir-ouvert":
        positions_objet(inv, type_, o.champs)
    if p.get("empiler"):
        _monter(travail, o)
    verifier(travail, o, cat)
    travail.objets_poses.append(o)
    colonnes, rangees, _ = plateau(travail, o.appareil, o.plateau)
    if quantite > colonnes * rangees:
        raise Erreur("PLACE_OCCUPEE", "La quantité demandée ne tient pas sur ce plateau.")
    nouveaux = [o]
    for r in range(1, rangees + 1):
        for c in range(1, colonnes + 1):
            if len(nouveaux) == quantite:
                break
            copie = replace(o, id=_ident(travail), colonne=c, rangee=r, quantite=1,
                            tags=list(o.tags), champs=deepcopy(o.champs))
            try:
                verifier(travail, copie, cat)
            except Erreur as e:
                if e.code != "PLACE_OCCUPEE":
                    raise
                continue
            travail.objets_poses.append(copie)
            nouveaux.append(copie)
        if len(nouveaux) == quantite:
            break
    if len(nouveaux) != quantite:
        raise Erreur("PLACE_OCCUPEE", "La quantité demandée ne tient pas sur ce plateau.")
    inv.objets_poses.extend(nouveaux)
    inv.tags = travail.tags
    return o.id


def modifier(inv, p):
    from . import metier
    o = next((o for o in inv.objets_poses if o.id == p.get("id")), None)
    if not o:
        raise Erreur("INTROUVABLE", "Objet introuvable.")
    nom = str(p.get("nom") or "").strip()
    try:
        quantite = int(p.get("quantite", o.quantite))
        champs = dict(p.get("champs") or {})
    except (ValueError, TypeError):
        raise Erreur("USAGE", "Les informations de l'objet sont invalides.")
    if not nom or quantite < 1:
        raise Erreur("USAGE", "Le nom et une quantité positive sont requis.")
    if quantite > o.quantite:
        raise Erreur("USAGE", "Ajoutez les objets individuellement pour augmenter leur nombre.")
    valides = positions_objet(inv, o.type, champs)
    if valides and "puits" in champs:
        if not isinstance(champs["puits"], dict) or not set(champs["puits"]).issubset(set(valides)):
            raise Erreur("USAGE", "Une position de puits est invalide. Déplacez les contenus hors grille avant de réduire le format.")
    tags, _ = metier.resoudre_tags(inv, str(p.get("tags") or "").split(",") if isinstance(p.get("tags"), str) else p.get("tags") or [])
    if "niveau" in (o.champs or {}):
        champs["niveau"] = o.champs["niveau"]   # le niveau ne change qu'en déplaçant l'objet
    else:
        champs.pop("niveau", None)
    o.nom, o.quantite, o.tags, o.champs = nom, quantite, tags, champs
    return o.id


def positions_puits(n):
    lignes, colonnes = {6: (2, 3), 12: (3, 4), 24: (4, 6), 48: (6, 8),
                        96: (8, 12), 384: (16, 24)}.get(n, (0, 0))
    return [f"{chr(65 + r)}{c}" for r in range(lignes) for c in range(1, colonnes + 1)]


# Portoirs de paillasse rangés comme une boîte : (rangées, colonnes), comme leur modèle 3D.
GRILLES_PORTOIRS = {"portoir-ouvert": (5, 16), "portoir-pcr": (8, 12)}


def positions_objet(inv, type_, champs=None):
    """Positions (A1, A2…) d'un objet posé qui en a : puits d'une plaque ou trous d'un portoir."""
    cat = catalogue(inv)
    definition = cat.get(type_, {})
    n = (definition.get("options") or {}).get("puits")
    if n:
        return positions_puits(n)
    lignes, colonnes = GRILLES_PORTOIRS.get(definition.get("modele") or type_, (0, 0))
    if (definition.get("modele") or type_) == "portoir-ouvert" and champs:
        lignes, colonnes = champs.get("nz", lignes), champs.get("nx", colonnes)
        if any(type(x) is not int or not 1 <= x <= 26 for x in (lignes, colonnes)):
            raise Erreur("USAGE", "Le portoir accepte de 1 à 26 lignes et colonnes.")
    return [f"{chr(65 + r)}{c}" for r in range(lignes) for c in range(1, colonnes + 1)]


def _ident(inv):
    from .metier import nouvel_id
    return nouvel_id("OP", [o.id for o in inv.objets_poses] + list(getattr(inv, "ids_reserves", None) or []))


def _monter(inv, o, sauf=()):
    """Pose l'objet au-dessus de tout ce qui occupe déjà ses cases."""
    from . import piles
    s = surface(inv, o.appareil, o.plateau)
    k = piles.sommet(inv, s, cellules(o), {o.id, *sauf}) if s else 0
    o.champs = {**{c: v for c, v in (o.champs or {}).items() if c != "niveau"}, **({"niveau": k} if k else {})}
    return k


def empiles(inv, o):
    """L'objet et tous les objets qui reposent dessus, en cascade (les boîtes restent à part)."""
    from . import piles
    s = surface(inv, o.appareil, o.plateau)
    return [o] + ([e.objet for e in piles.dessus(inv, s, o.id) if isinstance(e.objet, ObjetPose)] if s else [])


def retirer(inv, ident, avec_dessus=True):
    """Retire de son plateau un objet, et les objets qu'il porte ou non ; l'appelant les garde dans la corbeille.

    Une boîte posée dessus ne part jamais avec lui : elle descend à sa place."""
    o = next((o for o in inv.objets_poses if o.id == ident), None)
    if not o:
        raise Erreur("INTROUVABLE", "Objet introuvable.")
    pile = empiles(inv, o) if avec_dessus else [o]
    ids = {a.id for a in pile}
    inv.objets_poses = [a for a in inv.objets_poses if a.id not in ids]
    return pile


def restaurer(inv, ident, donnees):
    """Repose un objet de la corbeille à sa place, sinon à la première place libre du même plateau."""
    try:
        donnees = json.loads(str(donnees or "{}"))
        o = ObjetPose(**donnees["objet_pose"])
        type_ = donnees.get("type")
        if type_ is not None and (not isinstance(type_, dict) or type_["id"] != o.type):
            raise ValueError("type d'objet invalide")
    except (KeyError, TypeError, ValueError) as e:
        raise Erreur("FICHIERS_INVALIDES", f"Les données de « {ident} » dans la corbeille sont illisibles.") from e
    if any(a.id == o.id for a in inv.objets_poses):
        raise Erreur("USAGE", "Cet objet est déjà sur un plateau.")
    if type_ and inv.catalogue_objets.get(o.type) != type_:
        # Son type a été supprimé : on le recrée (sous un nouvel identifiant si le sien a resservi).
        from .metier import nouvel_id
        connu = next((i for i, t in inv.catalogue_objets.items() if {**t, "id": o.type} == type_), None)
        o.type = connu or (o.type if o.type not in inv.catalogue_objets else nouvel_id("CO", catalogue(inv)))
        inv.catalogue_objets.setdefault(o.type, dict(type_, id=o.type))
    cat = catalogue(inv)
    if o.type not in cat:
        raise Erreur("USAGE", "Le type de cet objet n'existe plus.")
    colonnes, rangees, _ = plateau(inv, o.appareil, o.plateau)
    au_sol = {k: v for k, v in (o.champs or {}).items() if k != "niveau"}
    essais = [o] + [replace(o, colonne=c, rangee=r, champs=dict(au_sol))
                    for r in range(1, rangees + 1) for c in range(1, colonnes + 1)]
    for essai in essais:
        try:
            verifier(inv, essai, cat)
        except Erreur as e:
            if e.code != "PLACE_OCCUPEE":
                raise
            continue
        inv.objets_poses.append(essai)
        return essai
    raise Erreur("PLACE_OCCUPEE", "Le plateau d'origine est plein : libérez une place avant de restaurer cet objet.")


def deplacer(inv, p):
    o = next((o for o in inv.objets_poses if o.id == p.get("id")), None)
    if not o:
        raise Erreur("INTROUVABLE", "Objet introuvable.")
    try:
        appareil, plateau_, colonne, rangee = str(p["appareil"]), int(p["plateau"]), int(p["colonne"]), int(p["rangee"])
    except (KeyError, TypeError, ValueError):
        raise Erreur("USAGE", "La position de destination est invalide.")
    from . import piles
    try:
        k = int(p.get("niveau") or 0)
    except (TypeError, ValueError):
        raise Erreur("USAGE", "Le niveau de destination est invalide.")
    # Ce qui repose sur l'objet part avec lui, décalé d'autant, sauf si l'on demande de le prendre seul :
    # ce qu'il portait descend alors à sa place.
    avec_dessus = p.get("avec_dessus") is not False
    depart, element = piles.trouver(inv, o.id)
    arrivee = surface(inv, appareil, plateau_)
    if not depart or not arrivee:
        raise Erreur("ADRESSE_INVALIDE", "Ce plateau n'existe pas.")
    portes = {e.objet.id for e in piles.dessus(inv, depart, o.id)} if avec_dessus else set()
    essai = replace(o, appareil=appareil, plateau=plateau_, colonne=colonne, rangee=rangee,
                    champs={**(o.champs or {}), "niveau": k})
    travail = copy(inv)
    travail.objets_poses = [a for a in inv.objets_poses if a.id not in portes]
    travail.boites = [b for b in inv.boites if b.id not in portes]
    if p.get("empiler"):
        k = _monter(travail, essai)
    verifier(travail, essai)
    piles.emporter(inv, depart, element, arrivee, colonne, rangee, k, avec_dessus)
    return o.id


def photo(inv):
    return {o.id: asdict(o) for o in inv.objets_poses}


def rapprocher(inv, reference, avertissements, conflits):
    """Conserve une ligne publiée effacée dans Excel et vérifie les saisies avant écriture."""
    ref = reference.get("objets_poses", {}) if reference else {}
    if not isinstance(ref, dict):
        raise Erreur("FICHIERS_INVALIDES", "Référence des objets posés invalide.")
    presents = {o.id for o in inv.objets_poses}
    for ident, donnees in ref.items():
        if ident not in presents:
            inv.objets_poses.append(ObjetPose(**donnees))
            avertissements.append(f"L'objet posé {ident} a été effacé dans Excel : sa ligne sera conservée.")
    cat = catalogue(inv)
    for o in inv.objets_poses:
        try:
            if not o.nom.strip():
                raise Erreur("USAGE", "Le nom est obligatoire.")
            if not o.largeur or not o.profondeur or not o.hauteur:
                d = cat.get(o.type, {}).get("encombrement", {})
                o.largeur, o.profondeur, o.hauteur = (d.get(c, 0) for c in ("largeur", "profondeur", "hauteur"))
            if not o.colonne and not o.rangee:
                colonnes, rangees, _ = plateau(inv, o.appareil, o.plateau)
                trouve = False
                for r in range(1, rangees + 1):
                    for c in range(1, colonnes + 1):
                        try:
                            verifier(inv, replace(o, colonne=c, rangee=r), cat)
                            o.colonne, o.rangee, trouve = c, r, True
                            break
                        except Erreur:
                            continue
                    if trouve:
                        break
                if not trouve:
                    raise Erreur("PLACE_OCCUPEE", "Aucune place libre pour cet objet.")
                avertissements.append(f"{o.nom} : première place libre attribuée sur le plateau.")
            verifier(inv, o, cat)
        except Erreur as e:
            conflits.append(dict(type=e.code, objet=o.id, adresse=f"{o.appareil} · {o.plateau}",
                                message=str(e), choix=[]))
