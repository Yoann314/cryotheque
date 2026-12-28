"""Configuration de l'inventaire : appareils, étages, racks, tiroirs, gabarits, tags, types.

Règles métier pures (aucun accès aux fichiers). Règle de sécurité du cahier (§ 6.6) :
aucune opération ne fait disparaître un objet contenu ; retirer un contenant non vide
est refusé avec l'explication de ce qu'il faut déplacer d'abord.
"""

from modeles.generateur import schema
from modeles.generateur import supports
from modeles.generateur.modele import (Appareil, Contenant, Etage, Rack, Tiroir, COUCHES_MAX_TIROIR, HAUTEUR_MAX_TIROIR,
                                       LARGEUR_MAX_TIROIR, ecrire_facade, fiche_tiroir, lire_facade, rangees_tiroirs)
from copy import copy
from datetime import date
import re
import math

from . import metier as metier_module
from . import objets_poses
from . import temperature as temperatures
from .erreurs import Erreur
from .lecture import cle_champ, normaliser
from .metier import adresse, couleur_palette, nouvel_id, resoudre_tags, tag_connu

TYPES = ("vertical", "tiroirs", "paillasse", "azote", "personnalise")
GENRES_RACK = ("tiroirs", "etagere", "falcon", "etagere_falcon", "pile")
DISPOSITIONS = ("racks", "ouverte", "vide")
# Formes 3D possibles (« » : choisie d'après le type et la température).
ALLURES = ("", "frigo", "congelateur", "etagere", "etagere_murale", "paillasse", "placard", "armoire",
           "incubateur", "coffre", "combine")
LIMITE = 40  # garde-fou sur chaque compte (étages, racks, tiroirs, places)


def _allure(v):
    allure = str(v or "").strip()
    if allure not in ALLURES:
        raise Erreur("USAGE", f"Forme 3D inconnue : « {allure} ».")
    return allure


def _compte(v, nom, minimum=1, maximum=LIMITE):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise Erreur("USAGE", f"{nom} : un nombre entier est attendu (reçu « {v} »).")
    if not minimum <= n <= maximum:
        raise Erreur("USAGE", f"{nom} : entre {minimum} et {maximum} (reçu {n}).")
    return n


def _gabarit_rack(inv, ident):
    g = inv.g_rack(ident) if ident else None
    if not g:
        raise Erreur("USAGE", f"Gabarit de rack « {ident} » inconnu.")
    return g


def _gabarit_boite(inv, ident):
    if ident in inv.gabarits_boites:
        return ident
    for g in inv.gabarits_boites.values():
        if normaliser(ident) in (normaliser(x) for x in g["tous_noms"]):
            return g["id"]
    try:
        inv.g_boite(ident)
        return ident
    except KeyError:
        raise Erreur("USAGE", f"Type de boîte « {ident} » inconnu.")


def genre_rack(v):
    genre = str(v or "tiroirs").strip()
    if genre not in GENRES_RACK:
        raise Erreur("USAGE", f"Type de rack inconnu : « {genre} ».")
    return genre


def racks_poses(etage):
    """[(position, gabarit)] des racks présents sur un étage décrit ; sans liste « poses », il est plein."""
    if etage.get("poses") is None:
        return [(p, etage["gabarit"]) for p in range(1, etage["racks"] + 1)]
    return [(p["position"], p["gabarit"]) for p in etage["poses"]]


def gabarits_etage(etage):
    """Gabarits de racks cités par un étage décrit (le sien et ceux de ses racks)."""
    if etage.get("disposition") != "racks":
        return []
    return list(dict.fromkeys([etage["gabarit"], *(g for _, g in racks_poses(etage))]))


def _nom_piece(v, quoi):
    """Nom libre d'un étage ou d'un rack dans une description ; vide : son nom de départ."""
    nom = str(v or "").strip()
    if len(nom) > 40:
        raise Erreur("USAGE", "Le nom d'un étage fait 40 caractères au plus." if quoi == "étage" else "Le nom d'un rack fait 40 caractères au plus.")
    return nom


def _lire_poses(inv, poses, racks, gabarit, i):
    """Racks présents sur un étage. Chacun peut donner son format (genre, tiroirs, places par tiroir) et,
    dans un appareil que l'on modifie, la place où il se trouvait (depuis = [étage, position]). Son nom est
    facultatif : absent, celui d'avant reste."""
    if not isinstance(poses, list):
        raise Erreur("USAGE", f"Étage {i} : liste des racks posés illisible.")
    res = {}
    for p in poses:
        p = p if isinstance(p, dict) else dict(position=p)
        position = _compte(p.get("position"), f"Position d'un rack de l'étage {i}", maximum=racks)
        if position in res:
            raise Erreur("USAGE", f"Étage {i} : deux racks sont décrits en position {position}.")
        if p.get("tiroirs") or p.get("places_tiroir"):
            ident = _gabarit_rack_sur_mesure(inv, p.get("tiroirs"), p.get("places_tiroir"),
                                             p.get("gabarit") or gabarit, i, p.get("genre"))["id"]
        else:
            ident = _gabarit_rack(inv, p["gabarit"])["id"] if p.get("gabarit") else gabarit
        res[position] = dict(position=position, gabarit=ident)
        if "nom" in p:
            res[position]["nom"] = _nom_piece(p["nom"], "rack")
        if p.get("depuis"):
            ancienne = p["depuis"]
            if not isinstance(ancienne, (list, tuple)) or len(ancienne) != 2:
                raise Erreur("USAGE", f"Étage {i} : ancienne place du rack {position} illisible.")
            res[position]["depuis"] = tuple(_compte(x, f"Ancienne place du rack {position}") for x in ancienne)
    return [res[k] for k in sorted(res)]


def _forme_tiroir(t, numero, largeur, couches, places, etagere=False, connue=0):
    """Ce que la description dit d'un tiroir de façade ; une clé absente laisse ce qui existait.

    Renvoie (champs à changer, couches). Une étagère n'a pas de couches : on y empile ce que l'on veut."""
    forme = {}
    if "etagere" in t:
        etagere = metier_module._booleen(t["etagere"] or False, "étagère")
        bac = metier_module._booleen(t.get("bac") or False, "tiroir libre")
        forme["disposition"] = "bac" if etagere and bac else "ouverte" if etagere else ""
    if etagere:
        couches = 1
        if places % largeur:
            raise Erreur("USAGE", f"Étagère {numero} : son nombre de boîtes est sa largeur multipliée par sa profondeur.")
    if "nom" in t:
        forme["nom"] = str(t["nom"] or "").strip()
        if len(forme["nom"]) > 40:
            raise Erreur("USAGE", "Le nom d'un tiroir fait 40 caractères au plus.")
    if t.get("hauteur") not in (None, ""):
        hauteur = _borne(t["hauteur"], 1, HAUTEUR_MAX_TIROIR, f"Hauteur du tiroir {numero}")
        forme["hauteur_utile"] = 0 if hauteur <= (2 if etagere else couches) and not (etagere and hauteur == 1) \
            else supports.hauteur_en_cm(hauteur)
    elif connue and connue < supports.hauteur_en_cm(couches):
        forme["hauteur_utile"] = 0
    return forme, couches


def _place_apres(p, avant, apres):
    """Où va la place p d'un tiroir ou d'une étagère dont la forme change ; None si elle n'existe plus."""
    if not avant["etagere"] and not apres["etagere"]:
        return p if p <= apres["places"] else None      # l'adresse d'une boîte ne bouge pas dans un tiroir
    sol_avant, sol_apres = (f["places"] if f["etagere"] else -(-f["places"] // f["couches"]) for f in (avant, apres))
    couche, reste = divmod(p - 1, sol_avant)
    rangee, colonne = divmod(reste, avant["largeur"])
    q = rangee * apres["largeur"] + colonne + 1
    if colonne >= apres["largeur"] or q > sol_apres or couche >= (apres["hauteur"] if apres["etagere"] else apres["couches"]):
        return None
    q += couche * sol_apres
    return q if apres["etagere"] or q <= apres["places"] else None


def _refuser_si_objets(inv, app, numero, quoi):
    poses = [o.nom for o in inv.objets_poses if o.appareil == app.id and o.plateau == numero]
    if poses:
        raise Erreur("NON_VIDE", f"{quoi} porte encore {len(poses)} objet(s) : {', '.join(poses[:5])}"
                     + ("…" if len(poses) > 5 else "") + ". Déplacez-les d'abord.")


def _mesure(v, nom):
    """Longueur en cm, positive ; None si elle n'est pas donnée."""
    if v in (None, "", 0):
        return None
    try:
        n = float(v)
    except (ValueError, TypeError):
        n = 0
    if not math.isfinite(n) or n <= 0:
        raise Erreur("USAGE", f"{nom} invalide.")
    return n


def lire_description(inv, d, pour=None):
    """Valide la description envoyée par l'assistant et la met au propre.

    d = {nom, type, temperature, piece, gabarit_boite, tags, dimensions: [l, h, p],
         etages: [{disposition, nom, racks, gabarit, places, poses}]   (vertical, paillasse)
         tiroirs: [places, …]}                               (congélateur à tiroirs)
    `pour` : ID de l'appareil décrit (son propre nom n'est pas un doublon).

    Un étage de racks peut donner la forme de ses bacs : colonnes_plateau × rangees_plateau boîtes par
    couche. Dans un appareil que l'on modifie, `depuis` dit quel ancien étage devient celui-ci (0 : neuf).
    """
    nom = str(d.get("nom") or "").strip()
    if not nom:
        raise Erreur("USAGE", "Donnez un nom à l'appareil.")
    if any(c in nom for c in ":*,"):
        raise Erreur("USAGE", "Le nom d'un appareil ne peut contenir ni « : », ni « * », ni « , ».")
    if nom[-1].isdigit() and "-" in nom:
        raise Erreur("USAGE", "Un nom qui finit par « -chiffre » se confondrait avec une adresse.")
    if any(normaliser(a.nom) == normaliser(nom) and a.id != pour for a in inv.appareils):
        raise Erreur("USAGE", f"Un appareil s'appelle déjà « {nom} ».")
    type_ = d.get("type") or "vertical"
    if type_ not in TYPES:
        raise Erreur("USAGE", f"Type d'appareil inconnu : {type_}.")
    libelles = d.get("libelles_niveaux") or []
    if isinstance(libelles, str):
        libelles = libelles.split(" › ")
    hierarchie_libre = type_ == "personnalise" and bool(d.get("hierarchie_libre"))
    contenants = []
    if type_ == "personnalise":
        if not libelles and not hierarchie_libre:
            libelles = (["Shelf", "Rack", "Drawer", "Box position"] if inv.langue == "en"
                        else ["Étage", "Rack", "Tiroir", "Place"])
        libelles = [str(x).strip() for x in libelles]
        if hierarchie_libre:
            bruts = d.get("contenants") or []
            if not isinstance(bruts, list) or not 1 <= len(bruts) <= 10000:
                raise Erreur("USAGE", "Une hiérarchie libre demande de 1 à 10 000 contenants.")
            par_chemin = {}
            for i, n in enumerate(bruts, start=1):
                if not isinstance(n, dict):
                    raise Erreur("USAGE", f"Contenant {i} : objet de description attendu.")
                chemin = n.get("chemin") or []
                if not isinstance(chemin, (list, tuple)) or not 1 <= len(chemin) <= 32:
                    raise Erreur("USAGE", f"Contenant {i} : chemin de 1 à 32 niveaux attendu.")
                chemin = tuple(_compte(x, f"Niveau {j} du contenant {i}") for j, x in enumerate(chemin, 1))
                if chemin in par_chemin:
                    raise Erreur("USAGE", f"Le chemin {' › '.join(map(str, chemin))} est présent deux fois.")
                par_chemin[chemin] = n
            for chemin, n in par_chemin.items():
                if len(chemin) > 1 and chemin[:-1] not in par_chemin:
                    raise Erreur("USAGE", f"Le parent du contenant {' › '.join(map(str, chemin))} est absent.")
            for chemin, n in par_chemin.items():
                a_enfants = any(len(p) == len(chemin) + 1 and p[:-1] == chemin for p in par_chemin)
                capacite = n.get("capacite") or 0
                if a_enfants and capacite:
                    raise Erreur("USAGE", f"Le contenant {' › '.join(map(str, chemin))} ne peut pas avoir à la fois des sous-contenants et des places.")
                if not a_enfants:
                    capacite = _compte(capacite, f"Capacité du contenant {' › '.join(map(str, chemin))}")
                contenants.append(dict(chemin=chemin, capacite=capacite, tags=list(n.get("tags") or []),
                                       heriter_tags=(metier_module._booleen(n.get("heriter_tags", True),
                                                                          "hériter les tags")),
                                       remarques=str(n.get("remarques") or "").strip()))
            profondeur = max(map(len, par_chemin))
            if not libelles:
                libelles = [f"{'Level' if inv.langue == 'en' else 'Niveau'} {i}" for i in range(1, profondeur + 1)]
            if len(libelles) < profondeur:
                raise Erreur("USAGE", f"Donnez un libellé pour chacun des {profondeur} niveaux de contenants.")
        elif len(libelles) != 4:
            raise Erreur("USAGE", "Un appareil personnalisé classique demande quatre libellés de niveau.")
        if len(libelles) > 32 or any(not x or len(x) > 40 or "›" in x for x in libelles):
            raise Erreur("USAGE", "Les libellés doivent faire de 1 à 40 caractères, sans « › », avec au plus 32 niveaux.")
    else:
        libelles = []
    res = dict(nom=nom, type=type_, temperature=temperatures.vers_celsius(d.get("temperature") or ""),
               piece=str(d.get("piece") or "").strip(), tags=list(d.get("tags") or []),
               libelles_niveaux=libelles, hierarchie_libre=hierarchie_libre, contenants=contenants,
               notation_positions=metier_module._regle_position(d.get("notation_positions") or "",
                                                                  "notation_positions", facultative=True),
               ordre_remplissage=metier_module._regle_position(d.get("ordre_remplissage") or "",
                                                                 "ordre_remplissage", facultative=True),
               sauter_i=metier_module._regle_sauter_i(d.get("sauter_i"), facultatif=True),
               heriter_tags=metier_module._booleen(d.get("heriter_tags", True), "hériter les tags"),
               allure=_allure(d.get("allure")),
               gabarit_boite=_gabarit_boite(inv, d.get("gabarit_boite") or "GB01"))
    dims = list(d.get("dimensions") or [])[:3]
    dims += [None] * (3 - len(dims))
    res["dimensions"] = [float(v) if v not in (None, "") and float(v) > 0 else None for v in dims]
    if hierarchie_libre:
        return res
    if type_ == "tiroirs" and d.get("rangees_tiroirs"):
        # La façade arrive du haut vers le bas ; les numéros sont attribués
        # du bas vers le haut, sans changer l'ordre physique des rangées.
        source = d["rangees_tiroirs"]
        nombres = set()
        for r in source:
            for t in r or []:
                if t.get("numero") in (None, ""):
                    continue
                numero = _compte(t["numero"], "Numéro du tiroir")
                if numero in nombres:
                    raise Erreur("USAGE", f"Tiroir {numero} présent plusieurs fois dans la façade.")
                nombres.add(numero)
        rangees, places_par_numero, prochain, formes = [[] for _ in source], {}, 1, {}
        connus = {t.numero: t for t in inv.tiroirs if pour and t.parent == pour}
        for i in reversed(range(len(source))):
            for t in source[i] or []:
                indique = t.get("numero")
                if indique in (None, ""):
                    while prochain in nombres:
                        prochain += 1
                    numero = prochain
                    nombres.add(numero)
                    prochain += 1
                else:
                    numero = int(indique)
                places = _compte(t.get("places"), f"Boîtes du tiroir {numero}")
                largeur = _borne(t.get("largeur"), 1, LARGEUR_MAX_TIROIR, f"Largeur du tiroir {numero}")
                couches = _borne(t.get("couches"), 1, COUCHES_MAX_TIROIR, f"Couches du tiroir {numero}")
                ancien = connus.get(numero)
                formes[numero], couches = _forme_tiroir(t, numero, largeur, couches, places, bool(ancien and ancien.etagere),
                                                        ancien.hauteur_utile if ancien else 0)
                rangees[i].append((numero, largeur, couches))
                places_par_numero[numero] = places
        rangees = [r for r in rangees if r]
        numeros = sorted(places_par_numero)
        if not numeros:
            raise Erreur("USAGE", "Un frigo à tiroirs a au moins un tiroir.")
        # Un tiroir retiré laisse un trou : les autres gardent leur numéro, donc leur adresse.
        res["tiroirs"] = [places_par_numero[n] for n in numeros]
        res["numeros_tiroirs"] = numeros
        res["facade_tiroirs"] = ecrire_facade(rangees)
        res["colonnes_tiroirs"] = max(len(r) for r in rangees)
        res["formes_tiroirs"] = formes
        return res
    if type_ == "tiroirs":
        tiroirs = d.get("tiroirs") or []
        if not tiroirs:
            raise Erreur("USAGE", "Un congélateur à tiroirs a au moins un tiroir.")
        res["tiroirs"] = [_compte(p, f"Places du tiroir {i}") for i, p in enumerate(tiroirs, start=1)]
        _compte(len(tiroirs), "Nombre de tiroirs")
        if d.get("numeros_tiroirs"):
            numeros = [_compte(n, "Numéro du tiroir") for n in d["numeros_tiroirs"]]
            if len(set(numeros)) != len(tiroirs) or len(numeros) != len(tiroirs):
                raise Erreur("USAGE", "Chaque tiroir a son propre numéro : la liste des numéros est incomplète.")
            res["numeros_tiroirs"] = numeros
        colonnes = d.get("colonnes_tiroirs") or 1
        res["colonnes_tiroirs"] = min(_compte(colonnes, "Tiroirs par rangée"), len(tiroirs))
        if d.get("facade_tiroirs"):
            try:
                lire_facade(d["facade_tiroirs"])
            except ValueError:
                raise Erreur("USAGE", f"Façade des tiroirs illisible : « {d['facade_tiroirs']} ».")
            res["facade_tiroirs"] = str(d["facade_tiroirs"]).strip()
        return res
    etages = d.get("etages") or []
    _compte(len(etages), "Nombre d'étages")
    res["etages"] = []
    for i, e in enumerate(etages, start=1):
        disp = e.get("disposition") or ("ouverte" if type_ == "paillasse" else "racks")
        if disp not in DISPOSITIONS or (type_ == "paillasse" and disp == "racks") or \
                (type_ == "azote" and disp != "racks"):
            raise Erreur("USAGE", f"Étage {i} : disposition « {disp} » impossible ici.")
        # Ancien étage que celui-ci prolonge : le même numéro, sauf si l'atelier dit lequel (0 : aucun).
        origine = i if e.get("depuis") is None else _compte(e["depuis"], f"Ancien numéro de l'étage {i}", minimum=0)
        if disp == "racks":
            if e.get("tiroirs") or e.get("places_tiroir"):
                g = _gabarit_rack_sur_mesure(inv, e.get("tiroirs"), e.get("places_tiroir"), e.get("gabarit"), i, e.get("genre"))
            else:
                g = _gabarit_rack(inv, e.get("gabarit") or "GR04")
            racks = _compte(e.get("racks"), f"Racks de l'étage {i}")
            if type_ == "azote":
                # Conserver les anciens canisters multiples sans en créer de nouveaux.
                existants = [r.position for r in inv.racks if r.appareil == pour and r.etage == origine]
                racks = max([1, len(existants), *(existants if e.get("depuis") else [])])
            res["etages"].append(dict(disposition=disp, racks=racks,
                                      gabarit=g["id"]))
            if e.get("poses") is not None and (type_ != "azote" or e.get("depuis") is not None):
                res["etages"][-1]["poses"] = _lire_poses(inv, e["poses"], racks, g["id"], i)
            if e.get("colonnes_plateau"):
                res["etages"][-1].update(
                    colonnes_plateau=_compte(e["colonnes_plateau"], f"Boîtes en largeur des tiroirs {i}"),
                    rangees_plateau=_compte(e.get("rangees_plateau") or 1, f"Boîtes en profondeur des tiroirs {i}"))
            hauteur = _mesure(e.get("hauteur_utile"), f"Étage {i} : hauteur utile")
            if hauteur:
                res["etages"][-1]["hauteur_utile"] = hauteur
        elif disp == "ouverte":
            grille_definie = bool(e.get("colonnes_plateau") or e.get("rangees_plateau"))
            ancienne_grille = next((et for et in inv.etages if et.appareil == pour and et.numero == origine
                                    and et.colonnes_plateau and et.rangees_plateau), None)
            plateau = dict(disposition=disp, places=_compte(e.get("places"), f"Places de l'étage {i}",
                                                            maximum=LIMITE * LIMITE if grille_definie or ancienne_grille else LIMITE))
            if grille_definie:
                colonnes = _compte(e.get("colonnes_plateau"), f"Colonnes du plateau {i}")
                rangees = _compte(e.get("rangees_plateau"), f"Rangées du plateau {i}")
                if colonnes * rangees != plateau["places"]:
                    raise Erreur("USAGE", f"Plateau {i} : le nombre de cases ne correspond pas à la grille.")
                plateau.update(colonnes_plateau=colonnes, rangees_plateau=rangees)
            for cle, libelle in (("hauteur_utile", "hauteur utile"), ("taille_carreau_cm", "taille de carreau")):
                mesure = _mesure(e.get(cle), f"Plateau {i} : {libelle}")
                if mesure:
                    plateau[cle] = mesure
            res["etages"].append(plateau)
        else:
            res["etages"].append(dict(disposition=disp))
        if "nom" in e:
            res["etages"][-1]["nom"] = _nom_piece(e["nom"], "étage")
        if e.get("depuis") is not None:
            res["etages"][-1]["depuis"] = origine
    return res


def _gabarit_rack_sur_mesure(inv, tiroirs, places, prefere, i, genre=None):
    """Rack de `tiroirs` tiroirs × `places` boîtes : gabarit existant identique, sinon un nouveau.

    Le gabarit préféré est gardé s'il correspond ; un nouveau reprend sa largeur et sa profondeur
    (la hauteur dépend du nombre de tiroirs : elle n'est pas inventée). Sans `genre`, celui du préféré."""
    base = _gabarit_rack(inv, prefere or "GR04") if (prefere or "GR04") in inv.gabarits_racks else None
    tiroirs = _compte(tiroirs or (base or {}).get("tiroirs") or 1, f"Tiroirs par rack (étage {i})")
    places = _compte(places or (base or {}).get("places") or 1, f"Boîtes par tiroir (étage {i})")
    candidats = ([base] if base else []) + list(inv.gabarits_racks.values())
    genre = genre_rack(genre) if genre else (base or {}).get("genre") or "tiroirs"
    for g in candidats:
        if g["tiroirs"] == tiroirs and g["places"] == places and (g.get("genre") or "tiroirs") == genre:
            return g
    if genre == "pile":
        base_nom = f"{'Free stack' if inv.langue == 'en' else 'Pile libre'} {tiroirs} × {places}"
    else:
        base_nom = (f"Rack {tiroirs} drawers × {places} boxes" if inv.langue == "en"
                    else f"Rack {tiroirs} tiroirs × {places} boîtes")
    nom, n = base_nom, 2
    while any(normaliser(g["nom"]) == normaliser(nom) for g in inv.gabarits_racks.values()):
        nom, n = f"{base_nom} ({n})", n + 1
    return ajouter_gabarit_rack(inv, nom, tiroirs, places, largeur=(base or {}).get("largeur"),
                                profondeur=(base or {}).get("profondeur"), genre=genre)


def bilan(inv, d):
    """Capacité et cohérence des dimensions (§ 6.4.6). Ne modifie rien."""
    avert, compatibles = [], []
    racks = places = emplacements = 0
    if d["type"] == "tiroirs":
        places = sum(d["tiroirs"])
    if d.get("hierarchie_libre"):
        chemins = {tuple(c["chemin"]) for c in d.get("contenants", [])}
        places = sum(c["capacite"] for c in d.get("contenants", [])
                     if tuple(c["chemin"]) not in {p[:-1] for p in chemins if len(p) > 1})
    for e in d.get("etages", []):
        if e["disposition"] == "racks":
            poses = racks_poses(e)
            racks += len(poses)
            emplacements += e["racks"]
            places += sum(inv.g_rack(g)["tiroirs"] * inv.g_rack(g)["places"] for _, g in poses)
        elif e["disposition"] == "ouverte":
            places += e["places"]
    l, h, p = d["dimensions"]
    if not d.get("hierarchie_libre") and d["type"] in ("vertical", "azote", "personnalise") and any(v for v in (l, h, p)):
        hauteur_totale = 0
        for i, e in enumerate(d["etages"], start=1):
            if e["disposition"] != "racks":
                hauteur_totale += 15 if e["disposition"] == "ouverte" else 0
                continue
            g = inv.g_rack(e["gabarit"])
            if p and g.get("profondeur") and g["profondeur"] > p:
                avert.append(f"Étage {i} : un rack {g['nom']} de {g['profondeur']:g} cm ne tient pas dans "
                             f"{p:g} cm de profondeur.")
            if l and g.get("largeur") and e["racks"] * g["largeur"] > l:
                avert.append(f"Étage {i} : {e['racks']} racks de {g['largeur']:g} cm font "
                             f"{e['racks'] * g['largeur']:g} cm, plus que les {l:g} cm de largeur.")
            hauteur_totale += max(inv.g_rack(x).get("hauteur") or 0 for x in gabarits_etage(e))
        if h and hauteur_totale > h:
            avert.append(f"Les étages empilés font {hauteur_totale:g} cm, plus que les {h:g} cm de hauteur.")
        if p:
            compatibles = [g["nom"] for g in inv.gabarits_racks.values()
                           if g.get("profondeur") and g["profondeur"] <= p]
    return dict(racks=racks, emplacements=emplacements, places=places, avertissements=avert, compatibles=compatibles)


def _noms_poses(etage):
    """{position: nom} des racks dont la description donne le nom."""
    return {p["position"]: p["nom"] for p in etage.get("poses") or [] if "nom" in p}


def _ids(inv, prefixe, objets):
    return nouvel_id(prefixe, [o.id for o in objets] + list(inv.archives) + list(inv.ids_reserves))


def nom_rack(inv, app, g, position):
    """Nom de départ d'un rack : « Rack 2 », « Canne 2 » dans l'azote, « Pile 2 » pour des boîtes sans rack."""
    if app.type == "azote":
        return f"{'Canne' if inv.langue == 'fr' else 'Cane'} {position}"
    if app.type == "personnalise" and len(app.libelles_niveaux) == 4:
        return f"{app.libelles_niveaux[1]} {position}"
    return f"{'Rack' if g.get('genre') != 'pile' else 'Stack' if inv.langue == 'en' else 'Pile'} {position}"


def _ajouter_rack(inv, app, etage, position, gabarit, nom=None):
    g = _gabarit_rack(inv, gabarit)
    r = Rack(_ids(inv, "RK", inv.racks), nom or nom_rack(inv, app, g, position), app.id, etage, position, g["id"],
             couleur=couleur_palette(inv, ordinal=len(inv.racks)))
    inv.racks.append(r)
    for t in range(1, (g["tiroirs"] or 1) + 1):
        inv.tiroirs.append(Tiroir(_ids(inv, "TI", inv.tiroirs), r.id, app.id, t, g["places"] or 1))
    return r


def _tiroirs_numerotes(d):
    """[(numéro, places)] des tiroirs d'une façade décrite."""
    return zip(d.get("numeros_tiroirs") or range(1, len(d["tiroirs"]) + 1), d["tiroirs"])


def construire(inv, d):
    """Ajoute à l'inventaire l'appareil décrit (description déjà validée)."""
    noms, _ = resoudre_tags(inv, d.get("tags") or [])
    premier_gab = next((e["gabarit"] for e in d.get("etages", []) if e["disposition"] == "racks"), "GR04")
    app = Appareil(_ids(inv, "AP", inv.appareils), d["nom"], d["type"], d["temperature"],
                   libelles_niveaux=tuple(d.get("libelles_niveaux") or ()), piece=d["piece"],
                   hierarchie_libre=d.get("hierarchie_libre", False),
                   notation_positions=d.get("notation_positions", ""),
                   ordre_remplissage=d.get("ordre_remplissage", ""), sauter_i=d.get("sauter_i"),
                   heriter_tags=d.get("heriter_tags", True),
                   gabarit_rack=premier_gab, gabarit_boite=d["gabarit_boite"], dimensions=tuple(d["dimensions"]),
                   colonnes_tiroirs=d.get("colonnes_tiroirs") or 1,
                   facade_tiroirs=d.get("facade_tiroirs") or "", tags=noms, allure=d.get("allure") or "")
    inv.appareils.append(app)
    if app.hierarchie_libre:
        inv.contenants.extend(_construire_contenants(inv, app, d["contenants"]))
        return app
    if d["type"] == "tiroirs":
        for n, places in _tiroirs_numerotes(d):
            inv.tiroirs.append(Tiroir(_ids(inv, "TI", inv.tiroirs), app.id, app.id, n, places,
                                      **d.get("formes_tiroirs", {}).get(n, {})))
        return app
    for n, e in enumerate(d["etages"], start=1):
        cap = e.get("racks") or e.get("places") or 0
        inv.etages.append(Etage(_ids(inv, "ET", inv.etages), app.id, n, cap, e["disposition"], nom=e.get("nom", ""),
                                colonnes_plateau=e.get("colonnes_plateau", 0), rangees_plateau=e.get("rangees_plateau", 0),
                                hauteur_utile=e.get("hauteur_utile", 0),
                                taille_carreau_cm=e.get("taille_carreau_cm", 10.0 if e["disposition"] == "ouverte" else 0)))
        if e["disposition"] == "racks":
            noms = _noms_poses(e)
            for pos, gabarit in racks_poses(e):
                _ajouter_rack(inv, app, n, pos, gabarit, noms.get(pos))
    return app


def _construire_contenants(inv, app, noeuds, existants=None):
    """Crée des nœuds parentés, en gardant les ID des chemins déjà présents."""
    existants = existants or {}
    ids_par_chemin = {}
    resultats = []
    for n in sorted(noeuds, key=lambda x: (len(x["chemin"]), tuple(x["chemin"]))):
        chemin = tuple(n["chemin"])
        parent = ids_par_chemin.get(chemin[:-1], app.id) if len(chemin) > 1 else app.id
        ancien = existants.get(chemin)
        tags, _ = resoudre_tags(inv, n.get("tags") or [])
        ident = ancien.id if ancien else _ids(inv, "CT", inv.contenants + resultats)
        resultats.append(Contenant(ident, app.id, parent, chemin[-1], n["capacite"], tags,
                                  heriter_tags=n.get("heriter_tags", True), remarques=n.get("remarques", "")))
        ids_par_chemin[chemin] = ident
    return resultats


def modifier_hierarchie_appareil(inv, ref, description):
    """Recompose un appareil libre sans invalider la place d'une boîte existante."""
    app = trouver_appareil(inv, ref)
    if not app.hierarchie_libre:
        raise Erreur("USAGE", "Seule une hiérarchie libre peut être modifiée par cet éditeur.")
    d = lire_description(inv, description, pour=app.id)
    if not d["hierarchie_libre"]:
        raise Erreur("USAGE", "Choisissez une hiérarchie libre pour modifier cet appareil.")

    par_id = {c.id: c for c in inv.contenants if c.appareil == app.id}
    chemins_existants = {}
    for c in par_id.values():
        morceaux, courant, vus = [], c, set()
        while courant and courant.id not in vus:
            vus.add(courant.id)
            morceaux.append(courant.numero)
            courant = par_id.get(courant.parent)
        chemins_existants[tuple(reversed(morceaux))] = c
    nouveaux = {tuple(c["chemin"]): c for c in d["contenants"]}
    parents = {p[:-1] for p in nouveaux if len(p) > 1}
    feuilles = {p for p in nouveaux if p not in parents}
    for b in (b for b in inv.boites if b.appareil == app.id):
        chemin = tuple(b.chemin or ())
        if len(chemin) < 2:
            raise Erreur("FICHIERS_INVALIDES", f"La boîte {b.id} n'a pas de chemin hiérarchique valide.")
        prefixe = chemin[:-1]
        noeud = nouveaux.get(prefixe)
        if prefixe not in feuilles or not noeud or not 1 <= chemin[-1] <= noeud["capacite"]:
            raise Erreur("NON_VIDE", f"La nouvelle hiérarchie ne contient plus l'adresse de {b.id} « {b.contenu} » ({adresse(inv, b)}). "
                         "Déplacez cette boîte ou gardez sa feuille et sa capacité avant de modifier la structure.")

    chemins_retires = set(chemins_existants) - set(nouveaux)
    proteges = [chemins_existants[p] for p in chemins_retires
                if chemins_existants[p].tags or chemins_existants[p].remarques.strip()]
    if proteges:
        details = []
        for c in sorted(proteges, key=lambda x: (x.numero, x.id)):
            morceaux, courant, vus = [], c, set()
            while courant and courant.id not in vus:
                vus.add(courant.id)
                morceaux.append(str(courant.numero))
                courant = par_id.get(courant.parent)
            details.append(" › ".join(reversed(morceaux)))
        raise Erreur("NON_VIDE", "Cette modification retirerait des tags ou remarques portés par les contenants "
                     + ", ".join(details) + ". Gardez ces chemins ou déplacez d'abord leurs informations.")

    nouveaux_contenants = _construire_contenants(inv, app, d["contenants"], chemins_existants)
    noms, _ = resoudre_tags(inv, d.get("tags") or [])
    app.nom, app.temperature, app.piece = d["nom"], d["temperature"], d["piece"]
    app.tags, app.libelles_niveaux = noms, tuple(d["libelles_niveaux"])
    app.dimensions, app.gabarit_boite = tuple(d["dimensions"]), d["gabarit_boite"]
    app.allure = d.get("allure", app.allure)
    inv.contenants[:] = [c for c in inv.contenants if c.appareil != app.id] + nouveaux_contenants
    return app


def _suivre_pieces(d, etages, racks):
    """Pièces déplacées dans l'atelier : ({étage: ancien étage}, {(étage, position): ancienne place}).

    None si la description ne suit rien : les numéros désignent alors les mêmes étages et les mêmes racks."""
    if not any("depuis" in e for e in d.get("etages", [])):
        return None
    de_etages = {n: e.get("depuis") or 0 for n, e in enumerate(d["etages"], start=1)}
    de_racks = {(n, p["position"]): p["depuis"] for n, e in enumerate(d["etages"], start=1)
                for p in e.get("poses") or [] if p.get("depuis")}
    for source, connus, quoi in ((de_etages, etages, "étage"), (de_racks, racks, "rack")):
        cites = [x for x in source.values() if x]
        if len(cites) != len(set(cites)) or not set(cites) <= set(connus):
            raise Erreur("USAGE", f"Description illisible : un {quoi} est cité deux fois, ou n'existe plus. "
                         "Rouvrez l'appareil et recommencez.")
    return de_etages, de_racks


def _places_plateau(avant, apres):
    """Ancienne place → nouvelle, d'une clayette dont la grille a pu changer : même colonne, même rangée."""
    ca, cb = avant.colonnes_plateau or avant.capacite, apres.colonnes_plateau or apres.capacite
    res = {}
    for p in range(1, avant.capacite + 1):
        colonne, rangee = (p - 1) % ca, (p - 1) // ca
        nouvelle = rangee * cb + colonne + 1
        if colonne < cb and nouvelle <= apres.capacite:
            res[(avant.numero, None, None, p)] = (apres.numero, None, None, nouvelle)
    return res


def _fiches(inv, app):
    """Forme de chaque tiroir d'une façade : {numéro: fiche}."""
    if app.type != "tiroirs":
        return {}
    return {t.numero: fiche_tiroir(t, l, c) for r in rangees_tiroirs(app, inv.tiroirs_de(app.id)) for t, l, c in r}


def redefinir_appareil(inv, ref, description, ranger=False, perdues=None):
    """Rouvre l'assistant sur un appareil existant : type, structure, dimensions.

    Les objets gardés (même numéro d'étage, même position de rack, même numéro de tiroir, ou ceux que
    la description suit avec `depuis`) conservent leur ID, leur nom, leurs tags et leurs remarques ; un
    étage ou un rack déplacé emporte ses boîtes et ses objets. Une boîte qui n'aurait plus de place est
    refusée, sauf avec ranger=True : elle va alors dans la première place libre du même appareil (ordre
    du plan). S'il n'y a pas assez de places, rien ne change.

    perdues : liste qui reçoit les boîtes sans place au lieu d'un refus (aperçu, jamais enregistré).
    """
    apercu = perdues is not None
    app = trouver_appareil(inv, ref)
    if app.hierarchie_libre:
        return modifier_hierarchie_appareil(inv, ref, description)
    d = lire_description(inv, description, pour=app.id)
    boites = [b for b in inv.boites if b.appareil == app.id]
    anciens_etages = {e.numero: e for e in inv.etages if e.appareil == app.id}
    anciens_racks = {(r.etage, r.position): r for r in inv.racks if r.appareil == app.id}
    anciens_tiroirs = {(t.parent, t.numero): t for t in inv.tiroirs if t.appareil == app.id}
    suivi = _suivre_pieces(d, anciens_etages, anciens_racks)
    anciennes_fiches, etageres = _fiches(inv, app), {}
    if d["hierarchie_libre"] and boites:
        raise Erreur("NON_VIDE", f"{app.nom} contient {len(boites)} boîte(s) : videz-le avant de passer "
                     "à une hiérarchie libre.")

    # On retire l'ancienne structure ; les nouveaux ID évitent aussi ceux des objets retirés.
    reserves = ([e.id for e in anciens_etages.values()] + [r.id for r in anciens_racks.values()]
                + [t.id for t in anciens_tiroirs.values()])
    inv.etages[:] = [e for e in inv.etages if e.appareil != app.id]
    inv.racks[:] = [r for r in inv.racks if r.appareil != app.id]
    inv.tiroirs[:] = [t for t in inv.tiroirs if t.appareil != app.id]

    def nouvel(prefixe, objets):
        return nouvel_id(prefixe, [o.id for o in objets] + reserves + list(inv.archives) + list(inv.ids_reserves))

    def tiroir(parent, numero, places, forme=None):
        ancien = anciens_tiroirs.get((parent, numero))
        t = Tiroir(ancien.id if ancien else nouvel("TI", inv.tiroirs), parent, app.id, numero, places)
        for cle in ("tags", "heriter_tags", "remarques", "nom", "disposition", "hauteur_utile") if ancien else ():
            setattr(t, cle, getattr(ancien, cle))
        for cle, valeur in (forme or {}).items():
            setattr(t, cle, valeur)
        inv.tiroirs.append(t)

    noms, _ = resoudre_tags(inv, d.get("tags") or [])
    app.nom, app.type, app.temperature, app.piece = d["nom"], d["type"], d["temperature"], d["piece"]
    app.tags, app.libelles_niveaux = noms, tuple(d.get("libelles_niveaux") or ())
    app.notation_positions, app.ordre_remplissage = d["notation_positions"], d["ordre_remplissage"]
    app.sauter_i, app.heriter_tags = d["sauter_i"], d["heriter_tags"]
    app.gabarit_boite, app.dimensions = d["gabarit_boite"], tuple(d["dimensions"])
    app.colonnes_tiroirs = d.get("colonnes_tiroirs") or 1
    app.facade_tiroirs = d.get("facade_tiroirs") or ""
    app.allure = d.get("allure", app.allure)
    app.gabarit_rack = next((e["gabarit"] for e in d.get("etages", []) if e["disposition"] == "racks"),
                            app.gabarit_rack)
    if d["hierarchie_libre"]:
        app.hierarchie_libre = True
        inv.contenants.extend(_construire_contenants(inv, app, d["contenants"]))
        return app
    if d["type"] == "tiroirs":
        for n, places in _tiroirs_numerotes(d):
            tiroir(app.id, n, places, d.get("formes_tiroirs", {}).get(n))
    else:
        deplacees = {}   # ancienne place → nouvelle, pour les pièces que l'atelier a suivies
        for n, e in enumerate(d["etages"], start=1):
            ancien = anciens_etages.get(suivi[0][n] if suivi else n)
            et = Etage(ancien.id if ancien else nouvel("ET", inv.etages), app.id, n,
                       e.get("racks") or e.get("places") or 0, e["disposition"],
                       taille_carreau_cm=10 if e["disposition"] == "ouverte" else 0)
            for cote in ("colonnes_plateau", "rangees_plateau", "hauteur_utile", "taille_carreau_cm"):
                if cote in e:
                    setattr(et, cote, e[cote])
                elif ancien and ancien.disposition == et.disposition:
                    setattr(et, cote, getattr(ancien, cote))
            if et.disposition == "ouverte" and et.colonnes_plateau and et.rangees_plateau \
                    and et.colonnes_plateau * et.rangees_plateau != et.capacite:
                raise Erreur("USAGE", f"Plateau {n} : le nombre de cases ne correspond pas à la grille existante.")
            if ancien:
                et.tags, et.heriter_tags, et.remarques, et.nom = (ancien.tags, ancien.heriter_tags,
                                                                  ancien.remarques, ancien.nom)
            et.nom = e.get("nom", et.nom)
            inv.etages.append(et)
            if ancien and et.disposition == ancien.disposition == "ouverte":
                deplacees.update(_places_plateau(ancien, et))
                etageres[ancien.numero] = ancien, et
            if e["disposition"] != "racks":
                continue
            noms_racks = _noms_poses(e)
            for pos, gabarit in racks_poses(e):
                g = _gabarit_rack(inv, gabarit)
                origine = suivi[1].get((n, pos)) if suivi else (n, pos)
                vieux = anciens_racks.get(origine)
                if vieux:
                    deplacees.update({(*origine, t, p): (n, pos, t, p) for t in range(1, (g["tiroirs"] or 1) + 1)
                                      for p in range(1, (g["places"] or 1) + 1)})
                    r = Rack(vieux.id, vieux.nom, app.id, n, pos, g["id"], tags=vieux.tags,
                             heriter_tags=vieux.heriter_tags, couleur=vieux.couleur, remarques=vieux.remarques)
                else:
                    r = Rack(nouvel("RK", inv.racks), nom_rack(inv, app, g, pos), app.id, n, pos, g["id"],
                             couleur=couleur_palette(inv, ordinal=len(inv.racks)))
                if pos in noms_racks:
                    r.nom = noms_racks[pos] or nom_rack(inv, app, g, pos)
                inv.racks.append(r)
                for t in range(1, (g["tiroirs"] or 1) + 1):
                    tiroir(r.id, t, g["places"] or 1)

    # Places au sol seulement : ce qui est empilé suit son étagère, couche par couche.
    vide = copy(inv)
    vide.boites = []
    au_sol = metier_module.places_existantes(vide, app.id)[app.id]
    existantes, fiches = set(au_sol), _fiches(inv, app)

    def suite(b):
        """Nouvelle place d'une boîte, ou None si elle n'en a plus."""
        cle = b.cle
        if b.tiroir in anciennes_fiches and b.tiroir in fiches:
            p = _place_apres(b.place, anciennes_fiches[b.tiroir], fiches[b.tiroir])
            return p and (None, None, b.tiroir, p)
        if b.etage in etageres and b.rack is None:
            avant, apres = etageres[b.etage]
            couche, p = divmod(b.place - 1, avant.capacite)
            base = (avant.numero, None, None, p + 1)
            nouvelle = deplacees.get(base) if suivi else base if p < apres.capacite else None
            return nouvelle and couche < supports.etagere(app, apres).niveaux and (
                apres.numero, None, None, couche * apres.capacite + nouvelle[3]) or None
        cle = deplacees.get(cle) if suivi else cle
        return cle if cle in existantes else None

    sans_place = []
    for b in boites:
        cle = suite(b)
        if cle:
            metier_module.positionner_boite(b, app, cle)
        else:
            sans_place.append(b)
    if apercu:
        perdues.extend(sans_place)
        return app
    perdues = sans_place
    poses = [o for o in inv.objets_poses if o.appareil == app.id]
    if suivi:
        nouveaux = {ancien: n for n, ancien in suivi[0].items() if ancien}
        for o in poses:
            if o.plateau not in nouveaux:
                raise Erreur("NON_VIDE", f"« {o.nom} » est posé sur l'étage {o.plateau}, que vous retirez : "
                             "déplacez d'abord les objets de cet étage.")
            o.plateau = nouveaux[o.plateau]
    elif app.type == "tiroirs":
        for o in poses:
            if not supports.surface(inv, app.id, o.plateau):
                raise Erreur("NON_VIDE", f"« {o.nom} » est posé sur l'étagère {o.plateau}, que vous retirez : "
                             "déplacez d'abord les objets de cette étagère.")
    if perdues and ranger:
        prises = {b.cle for b in boites if b not in perdues} | {
            cle for a, cle in objets_poses.places_boites_occupees(inv) if a == app.id}
        libres = [c for c in au_sol if c not in prises]
        if len(libres) < len(perdues):
            raise Erreur("NON_VIDE", f"{len(perdues)} boîte(s) sont à ranger mais cette structure n'a que "
                         f"{len(libres)} place(s) libre(s). Ajoutez des places, ou déplacez des boîtes "
                         "dans un autre appareil d'abord.")
        for b, cle in zip(perdues, libres):
            metier_module.positionner_boite(b, app, cle)
        perdues = []
    if perdues:
        liste = ", ".join(f"{adresse(inv, b)} « {b.contenu} »" for b in perdues[:5])
        suite = "…" if len(perdues) > 5 else ""
        raise Erreur("NON_VIDE", f"Avec cette structure, {len(perdues)} boîte(s) n'auraient plus de place : "
                     f"{liste}{suite}. Déplacez-les d'abord, gardez assez d'étages, de racks et de places, "
                     "ou laissez le logiciel les ranger dans les places libres de l'appareil.")
    return app


def modifier_etage(inv, ref, etage, nom=None, tags=None, remarques=None):
    """Nom libre, tags et remarques d'un étage (le numéro reste l'adresse)."""
    app = trouver_appareil(inv, ref)
    e = inv.etage(app.id, int(etage))
    if not e:
        raise Erreur("INTROUVABLE", f"{app.nom} n'a pas d'étage {etage}.")
    if nom is not None:
        nom = str(nom).strip()
        if len(nom) > 40:
            raise Erreur("USAGE", "Le nom d'un étage fait 40 caractères au plus.")
        e.nom = nom
    if tags is not None:
        e.tags, _ = resoudre_tags(inv, tags)
    if remarques is not None:
        e.remarques = str(remarques).strip()
    return e


def decrire(inv, app):
    """Description (format de l'assistant) d'un appareil existant."""
    d = dict(nom=app.nom, type=app.type, temperature=app.temperature, piece=app.piece,
             gabarit_boite=app.gabarit_boite, tags=list(app.tags), dimensions=list(app.dimensions),
             libelles_niveaux=list(app.libelles_niveaux), hierarchie_libre=app.hierarchie_libre,
             notation_positions=app.notation_positions, ordre_remplissage=app.ordre_remplissage,
             sauter_i=app.sauter_i, heriter_tags=app.heriter_tags, allure=app.allure)
    if app.hierarchie_libre:
        par_id = {c.id: c for c in inv.contenants if c.appareil == app.id}
        def chemin(c):
            valeurs, courant, vus = [], c, set()
            while courant and courant.id not in vus:
                vus.add(courant.id)
                valeurs.append(courant.numero)
                courant = par_id.get(courant.parent)
            return tuple(reversed(valeurs))
        d["contenants"] = [dict(chemin=list(chemin(c)), capacite=c.capacite, tags=list(c.tags),
                                heriter_tags=c.heriter_tags,
                                remarques=c.remarques)
                           for c in sorted(par_id.values(), key=lambda c: (len(chemin(c)), chemin(c)))]
        d["etages"] = []
        return d
    if app.type == "tiroirs":
        tiroirs = inv.tiroirs_de(app.id)
        d["tiroirs"] = [t.places for t in tiroirs]
        if [t.numero for t in tiroirs] != list(range(1, len(tiroirs) + 1)):
            d["numeros_tiroirs"] = [t.numero for t in tiroirs]
        d["colonnes_tiroirs"] = app.colonnes_tiroirs
        if app.facade_tiroirs:
            d["facade_tiroirs"] = app.facade_tiroirs
        d["rangees"] = [[fiche_tiroir(t, l, c) for t, l, c in r]
                        for r in rangees_tiroirs(app, inv.tiroirs_de(app.id))]
        return d
    d["etages"] = []
    for e in sorted((e for e in inv.etages if e.appareil == app.id), key=lambda e: e.numero):
        if e.disposition == "racks":
            racks = sorted((r for r in inv.racks if r.appareil == app.id and r.etage == e.numero),
                           key=lambda r: r.position)
            gab = racks[0].gabarit if racks else app.gabarit_rack
            total = max([e.capacite, 1, *(r.position for r in racks)])
            d["etages"].append(dict(disposition="racks", racks=total, gabarit=gab))
            if len(racks) < total or any(r.gabarit != gab for r in racks):
                d["etages"][-1]["poses"] = [dict(position=r.position, gabarit=r.gabarit) for r in racks]
            if e.colonnes_plateau:
                d["etages"][-1].update(colonnes_plateau=e.colonnes_plateau, rangees_plateau=e.rangees_plateau or 1)
            if e.hauteur_utile:
                d["etages"][-1]["hauteur_utile"] = e.hauteur_utile
        elif e.disposition == "ouverte":
            d["etages"].append(dict(disposition="ouverte", places=e.capacite or 1))
            if e.colonnes_plateau and e.rangees_plateau:
                d["etages"][-1].update(colonnes_plateau=e.colonnes_plateau, rangees_plateau=e.rangees_plateau)
            if e.hauteur_utile:
                d["etages"][-1]["hauteur_utile"] = e.hauteur_utile
            if e.taille_carreau_cm:
                d["etages"][-1]["taille_carreau_cm"] = e.taille_carreau_cm
        else:
            d["etages"].append(dict(disposition="vide"))
        if e.nom:
            d["etages"][-1]["nom"] = e.nom
    return d


def trouver_appareil(inv, ref):
    n = normaliser(ref)
    app = next((a for a in inv.appareils if a.id == ref or normaliser(a.nom) == n), None)
    if not app:
        raise Erreur("INTROUVABLE", f"Appareil « {ref} » inconnu.")
    return app


def creer_appareil(inv, description):
    return construire(inv, lire_description(inv, description))


def dupliquer_appareil(inv, ref, nom):
    """« Un deuxième appareil identique » (§ 6.4.9), vide, sous un autre nom."""
    d = decrire(inv, trouver_appareil(inv, ref))
    d["nom"] = nom
    for e in d.get("etages") or []:
        e.pop("nom", None)          # les noms des étages parlent de ce que l'original contient
    if d.get("rangees"):
        d["rangees_tiroirs"] = [[{**t, "nom": ""} for t in r] for r in d.pop("rangees")]
    return creer_appareil(inv, d)


def modifier_appareil(inv, ref, nom=None, temperature=None, piece=None, tags=None, dimensions=None,
                     marque=None, modele=None, numero_serie=None, numero_inventaire=None, date_achat=None,
                     contrat_maintenance=None, dernier_degivrage=None, prochaine_maintenance=None,
                     contact_alarme=None, emplacement_cle=None, consigne_panne=None, libelles_niveaux=None,
                     notation_positions=None, ordre_remplissage=None, sauter_i=None, heriter_tags=None,
                     colonnes_tiroirs=None, allure=None):
    app = trouver_appareil(inv, ref)
    if allure is not None:
        app.allure = _allure(allure)
    if colonnes_tiroirs not in (None, ""):
        if app.type != "tiroirs":
            raise Erreur("USAGE", "Les tiroirs par rangée ne concernent que les appareils à tiroirs.")
        colonnes = min(_compte(colonnes_tiroirs, "Tiroirs par rangée"), max(1, len(inv.tiroirs_de(app.id))))
        if colonnes != app.colonnes_tiroirs:
            # Revenir à une grille régulière efface la façade dessinée.
            app.colonnes_tiroirs, app.facade_tiroirs = colonnes, ""
    if nom is not None and nom.strip() != app.nom:
        d = decrire(inv, app)
        d["nom"] = nom
        app.nom = lire_description(inv, d, pour=app.id)["nom"]
    if temperature is not None:
        app.temperature = temperatures.vers_celsius(temperature)
    if piece is not None:
        app.piece = piece.strip()
    if tags is not None:
        app.tags, _ = resoudre_tags(inv, tags)
    if any(v is not None for v in (notation_positions, ordre_remplissage, sauter_i)):
        metier_module.modifier_regles_positions(inv, "appareil", app.id,
                                                notation_positions, ordre_remplissage, sauter_i)
    if heriter_tags is not None:
        app.heriter_tags = metier_module._booleen(heriter_tags, "hériter les tags")
    if dimensions is not None:
        d = decrire(inv, app)
        d["dimensions"] = dimensions
        app.dimensions = tuple(lire_description(inv, d, pour=app.id)["dimensions"])
    if libelles_niveaux is not None:
        if app.type != "personnalise":
            raise Erreur("USAGE", "Les libellés de niveaux ne s'appliquent qu'aux appareils personnalisés.")
        d = decrire(inv, app)
        d["libelles_niveaux"] = libelles_niveaux
        app.libelles_niveaux = tuple(lire_description(inv, d, pour=app.id)["libelles_niveaux"])
    for cle, valeur in (("marque", marque), ("modele", modele), ("numero_serie", numero_serie),
                        ("numero_inventaire", numero_inventaire), ("contrat_maintenance", contrat_maintenance),
                        ("contact_alarme", contact_alarme), ("emplacement_cle", emplacement_cle),
                        ("consigne_panne", consigne_panne)):
        if valeur is not None:
            setattr(app, cle, str(valeur).strip())
    for cle, valeur in (("date_achat", date_achat), ("dernier_degivrage", dernier_degivrage),
                        ("prochaine_maintenance", prochaine_maintenance)):
        if valeur is None:
            continue
        texte_date = str(valeur).strip()
        try:
            setattr(app, cle, date.fromisoformat(texte_date) if texte_date else None)
        except ValueError:
            raise Erreur("USAGE", f"Date invalide pour {cle} : « {texte_date} » (attendu AAAA-MM-JJ).")
    return app


def _contenu(inv, app_id, filtre):
    return [b for b in inv.boites if b.appareil == app_id and filtre(b)]


def _refuser_si_occupe(inv, boites, quoi):
    if boites:
        liste = ", ".join(f"{adresse(inv, b)} « {b.contenu} »" for b in boites[:5])
        suite = "…" if len(boites) > 5 else ""
        raise Erreur("NON_VIDE", f"{quoi} contient encore {len(boites)} boîte(s) : {liste}{suite}. "
                     "Videz-le d'abord en déplaçant ces boîtes ailleurs, puis recommencez.")


def archiver_appareil(inv, ref):
    """Un appareil n'est jamais supprimé ; vide, il peut être archivé (masqué)."""
    app = trouver_appareil(inv, ref)
    _refuser_si_occupe(inv, _contenu(inv, app.id, lambda b: True), app.nom)
    inv.appareils.remove(app)
    inv.archives.append(app.id)
    return app


def ajouter_etage(inv, ref, disposition="racks", racks=None, gabarit=None, places=None):
    """Ajoute un étage en bas de l'appareil."""
    app = trouver_appareil(inv, ref)
    if app.type == "tiroirs":
        raise Erreur("USAGE", f"{app.nom} n'a pas d'étages : ajoutez un tiroir.")
    numero = 1 + max((e.numero for e in inv.etages if e.appareil == app.id), default=0)
    d = lire_description(inv, dict(nom=app.nom, type=app.type, gabarit_boite=app.gabarit_boite, etages=[
        dict(disposition=disposition, racks=racks or 4, gabarit=gabarit or app.gabarit_rack, places=places or 8)]),
        pour=app.id)["etages"][0]
    e = Etage(_ids(inv, "ET", inv.etages), app.id, numero, d.get("racks") or d.get("places") or 0, d["disposition"])
    inv.etages.append(e)
    if d["disposition"] == "racks":
        for pos in range(1, d["racks"] + 1):
            _ajouter_rack(inv, app, numero, pos, d["gabarit"])
    return e


def retirer_etage(inv, ref, numero=None):
    """Retire un étage vide (le dernier si `numero` n'est pas donné).

    Les étages du dessous remontent d'un cran, avec leurs racks et leurs boîtes : l'adresse
    reste le rang de l'étage en partant du haut, comme dans l'appareil.
    """
    app = trouver_appareil(inv, ref)
    etages = sorted((e for e in inv.etages if e.appareil == app.id), key=lambda e: e.numero)
    if len(etages) <= 1:
        raise Erreur("USAGE", "Un appareil garde au moins un étage.")
    if numero in (None, ""):
        e = etages[-1]
    else:
        e = next((x for x in etages if x.numero == int(numero)), None)
        if not e:
            raise Erreur("INTROUVABLE", f"{app.nom} n'a pas d'étage {numero}.")
    _refuser_si_occupe(inv, _contenu(inv, app.id, lambda b: b.etage == e.numero),
                       f"L'étage {e.numero}" + (f" « {e.nom} »" if e.nom else ""))
    for r in [r for r in inv.racks if r.appareil == app.id and r.etage == e.numero]:
        inv.tiroirs[:] = [t for t in inv.tiroirs if t.parent != r.id]
        inv.racks.remove(r)
    inv.etages.remove(e)
    for x in etages:
        if x.numero > e.numero:
            x.numero -= 1
    for r in inv.racks:
        if r.appareil == app.id and r.etage > e.numero:
            r.etage -= 1
    for b in inv.boites:
        if b.appareil == app.id and b.etage is not None and b.etage > e.numero:
            b.etage -= 1
    return e


def trouver_rack(inv, ref):
    r = next((r for r in inv.racks if r.id == ref or normaliser(inv.adresse_rack(r)) == normaliser(ref)), None)
    if not r:
        raise Erreur("INTROUVABLE", f"Rack « {ref} » inconnu (ID ou adresse APPAREIL-étage-position).")
    return r


def ajouter_rack(inv, ref, etage, position=None, gabarit=None):
    """Ajoute un rack dans une position libre d'un étage à racks (la première si non précisée)."""
    app = trouver_appareil(inv, ref)
    e = next((e for e in inv.etages if e.appareil == app.id and e.numero == int(etage)), None)
    if not e or e.disposition != "racks":
        raise Erreur("USAGE", f"{app.nom} n'a pas d'étage {etage} à racks.")
    prises = {r.position for r in inv.racks if r.appareil == app.id and r.etage == e.numero}
    if position is None:
        libres = [p for p in range(1, e.capacite + 2) if p not in prises]
        position = libres[0]
    position = _compte(position, "Position du rack")
    if position in prises:
        raise Erreur("PLACE_OCCUPEE", f"Il y a déjà un rack en position {position} de l'étage {e.numero}.")
    if position > 40:
        raise Erreur("USAGE", "Un étage porte 40 racks au plus.")
    e.capacite = max(e.capacite, position)
    if not gabarit:
        # Sans modèle précisé : celui du rack voisin le plus proche du même étage.
        voisins = [r for r in inv.racks if r.appareil == app.id and r.etage == e.numero]
        gabarit = min(voisins, key=lambda r: abs(r.position - position)).gabarit if voisins else app.gabarit_rack
    return _ajouter_rack(inv, app, e.numero, position, gabarit)


def garnir_racks(inv, ref, gabarit=None, etage=None):
    """Pose un rack dans chaque place libre d'un étage, ou de tout l'appareil."""
    app = trouver_appareil(inv, ref)
    poses = []
    for e in sorted((e for e in inv.etages if e.appareil == app.id and e.disposition == "racks"
                     and etage in (None, "", e.numero, str(e.numero))), key=lambda e: e.numero):
        prises = {r.position for r in inv.racks if r.appareil == app.id and r.etage == e.numero}
        poses += [ajouter_rack(inv, app.id, e.numero, p, gabarit)
                  for p in range(1, e.capacite + 1) if p not in prises]
    if not poses:
        raise Erreur("USAGE", "Il n'y a plus de place libre pour un rack ici.")
    return poses


def modifier_rack(inv, ref, nom=None, tags=None, couleur=None, heriter_tags=None):
    r = trouver_rack(inv, ref)
    if nom is not None and nom.strip():
        r.nom = nom.strip()
    if tags is not None:
        r.tags, _ = resoudre_tags(inv, tags)
    if couleur is not None:
        r.couleur = couleur.strip()
    if heriter_tags is not None:
        r.heriter_tags = metier_module._booleen(heriter_tags, "hériter les tags")
    return r


def retirer_rack(inv, ref):
    r = trouver_rack(inv, ref)
    _refuser_si_occupe(inv, _contenu(inv, r.appareil, lambda b: (b.etage, b.rack) == (r.etage, r.position)), r.nom)
    inv.tiroirs[:] = [t for t in inv.tiroirs if t.parent != r.id]
    inv.racks.remove(r)
    return r


def remodeler_tiroirs(inv, ref, rangees):
    """Nouvelle façade d'un frigo à tiroirs : [[{numero?, places, largeur, couches}]], de haut en bas.

    Un tiroir garde son identité et ses boîtes ; les numéros sont recalculés du bas vers le haut.
    Un tiroir absent de la nouvelle façade est retiré s'il est vide. Réduire des places refuse les places occupées.
    """
    app = trouver_appareil(inv, ref)
    if app.type != "tiroirs":
        raise Erreur("USAGE", "Seul un frigo à tiroirs se dessine tiroir par tiroir.")
    existants = {t.numero: t for t in inv.tiroirs_de(app.id)}
    fiches, places_boites = _fiches(inv, app), {}
    vus, ordre, nouvelle_facade = set(), [], []
    for r in rangees or []:
        rangee = []
        for t in r or []:
            numero = t.get("numero")
            numero = int(numero) if numero not in (None, "") else None
            if numero is not None and (numero not in existants or numero in vus):
                raise Erreur("USAGE", f"Tiroir {numero} inconnu ou en double.")
            if numero is not None:
                vus.add(numero)
            objet = existants.get(numero) if numero is not None else None
            places = _compte(t.get("places"), f"Boîtes du tiroir {numero or 'nouveau'}")
            largeur = _borne(t.get("largeur"), 1, LARGEUR_MAX_TIROIR,
                             f"Largeur du tiroir {numero or 'nouveau'}")
            couches = _borne(t.get("couches"), 1, COUCHES_MAX_TIROIR,
                             f"Couches du tiroir {numero or 'nouveau'}")
            forme, couches = _forme_tiroir(t, numero or "nouveau", largeur, couches, places,
                                           bool(objet and objet.etagere), objet.hauteur_utile if objet else 0)
            if objet:
                apres = fiche_tiroir(_reforme(copy(objet), places, forme), largeur, couches)
                ceux = _contenu(inv, app.id, lambda b, n=numero: b.tiroir == n)
                places_boites.update({b.id: _place_apres(b.place, fiches[numero], apres) for b in ceux})
                _refuser_si_occupe(inv, [b for b in ceux if places_boites[b.id] is None], f"Le fond du tiroir {numero}")
                if not apres["etagere"]:
                    _refuser_si_objets(inv, app, numero, f"L'étagère {numero}")
            ordre.append((numero, objet, places, largeur, couches, forme))
            rangee.append(None)
        if rangee:
            nouvelle_facade.append(rangee)
    if not ordre:
        raise Erreur("USAGE", "Un frigo à tiroirs garde au moins un tiroir.")
    for numero, t in existants.items():
        if numero not in vus:
            _refuser_si_occupe(inv, _contenu(inv, app.id, lambda b, n=numero: b.tiroir == n), f"Le tiroir {numero}")
            _refuser_si_objets(inv, app, numero, f"L'étagère {numero}")
            inv.tiroirs.remove(t)

    restant = len(ordre)
    numeros_anciens = {}
    reconstruits, index = [], 0
    for r in nouvelle_facade:
        rangee = []
        restant -= len(r)
        for numero in range(restant + 1, restant + len(r) + 1):
            ancien, objet, places, largeur, couches, forme = ordre[index]
            index += 1
            if objet:
                if ancien != numero:
                    numeros_anciens[ancien] = numero
                objet.numero = numero
                _reforme(objet, places, forme)
            else:
                objet = Tiroir(_ids(inv, "TI", inv.tiroirs), app.id, app.id, numero, places, **forme)
                inv.tiroirs.append(objet)
            rangee.append((numero, largeur, couches))
        reconstruits.append(rangee)
    for boite in inv.boites:
        if boite.id in places_boites:
            boite.tiroir = numeros_anciens.get(boite.tiroir, boite.tiroir)
            boite.place = places_boites[boite.id]
    for o in inv.objets_poses:
        if o.appareil == app.id:
            o.plateau = numeros_anciens.get(o.plateau, o.plateau)
    app.facade_tiroirs = ecrire_facade(reconstruits)
    app.colonnes_tiroirs = max(len(r) for r in reconstruits)
    return app


def _reforme(t, places, forme):
    t.places = places
    for cle, valeur in forme.items():
        setattr(t, cle, valeur)
    return t


def modifier_tiroir(inv, ref, tiroir, nom=None, tags=None, remarques=None, heriter_tags=None):
    """Nom libre, tags et remarques d'un tiroir ou d'une étagère de congélateur (le numéro reste l'adresse)."""
    parent, *_ = _parent_tiroirs(inv, ref)
    t = inv.tiroir(parent, _compte(tiroir, "Numéro du tiroir"))
    if not t:
        raise Erreur("INTROUVABLE", f"Tiroir {tiroir} inconnu.")
    if nom is not None:
        nom = str(nom).strip()
        if len(nom) > 40:
            raise Erreur("USAGE", "Le nom d'un tiroir fait 40 caractères au plus.")
        t.nom = nom
    if tags is not None:
        t.tags, _ = resoudre_tags(inv, tags)
    if remarques is not None:
        t.remarques = str(remarques).strip()
    if heriter_tags is not None:
        t.heriter_tags = metier_module._booleen(heriter_tags, "hériter les tags")
    return t


def _borne(v, mini, maxi, nom):
    n = _compte(v or mini, nom)
    if n > maxi:
        raise Erreur("USAGE", f"{nom} : {maxi} au plus.")
    return n


def _parent_tiroirs(inv, ref):
    """Rack (ID ou adresse) ou congélateur à tiroirs (nom ou ID) → (ID parent, appareil, filtre de boîtes)."""
    app = next((a for a in inv.appareils if a.type == "tiroirs" and (a.id == ref or normaliser(a.nom) == normaliser(ref))), None)
    if app:
        return app.id, app, lambda b, n: b.tiroir == n
    r = trouver_rack(inv, ref)
    return r.id, inv.appareil(r.appareil), lambda b, n: (b.etage, b.rack, b.tiroir) == (r.etage, r.position, n)


def ajouter_tiroir(inv, ref, places=None):
    parent, app, _ = _parent_tiroirs(inv, ref)
    tiroirs = inv.tiroirs_de(parent)
    n = 1 + max((t.numero for t in tiroirs), default=0)
    places = _compte(places or (tiroirs[-1].places if tiroirs else 5), "Places du tiroir")
    t = Tiroir(_ids(inv, "TI", inv.tiroirs), parent, app.id, n, places)
    inv.tiroirs.append(t)
    return t


def retirer_tiroir(inv, ref, numero=None):
    """Retire un tiroir vide (celui du bas, numéro le plus bas, par défaut).

    Dans un rack, les tiroirs du dessous remontent d'un cran avec leurs boîtes. Dans un
    congélateur à tiroirs, les autres tiroirs gardent leur numéro (ils sont fixes).
    """
    parent, app, filtre = _parent_tiroirs(inv, ref)
    tiroirs = inv.tiroirs_de(parent)
    if len(tiroirs) <= 1:
        raise Erreur("USAGE", "Un rack garde au moins un tiroir." if parent != app.id
                     else "Un frigo à tiroirs garde au moins un tiroir.")
    if numero in (None, ""):
        t = tiroirs[0]
    else:
        t = next((x for x in tiroirs if x.numero == int(numero)), None)
        if not t:
            raise Erreur("INTROUVABLE", f"Tiroir {numero} inconnu.")
    _refuser_si_occupe(inv, _contenu(inv, app.id, lambda b: filtre(b, t.numero)), f"Le tiroir {t.numero}")
    if parent == app.id and app.type == "tiroirs":
        if t is not tiroirs[-1] or app.facade_tiroirs:
            rangees = [[dict(numero=x.numero, places=x.places, largeur=l, couches=c) for x, l, c in r
                        if x.numero != t.numero] for r in rangees_tiroirs(app, tiroirs)]
            remodeler_tiroirs(inv, app.id, [r for r in rangees if r])
            return t
        inv.tiroirs.remove(t)
        return t
    inv.tiroirs.remove(t)
    for x in tiroirs:
        if x.numero > t.numero:
            x.numero -= 1
    r = next((r for r in inv.racks if r.id == parent), None)
    for b in inv.boites:
        if r and b.appareil == app.id and (b.etage, b.rack) == (r.etage, r.position) \
                and b.tiroir is not None and b.tiroir > t.numero:
            b.tiroir -= 1
    return t


def changer_places(inv, ref, tiroir, places):
    """Ajoute ou retire des places au fond d'un tiroir (retirer : seulement des places vides)."""
    parent, app, filtre = _parent_tiroirs(inv, ref)
    t = inv.tiroir(parent, int(tiroir))
    if not t:
        raise Erreur("INTROUVABLE", f"Tiroir {tiroir} inconnu.")
    places = _compte(places, "Places du tiroir")
    if t.etagere:       # sa largeur ne change pas : ce sont des rangées en plus ou en moins
        remodeler_tiroirs(inv, app.id, [[dict(f, places=places if f["numero"] == t.numero else f["places"]) for f in r]
                                        for r in decrire(inv, app)["rangees"]])
        return t
    if places < t.places:
        _refuser_si_occupe(inv, _contenu(inv, app.id, lambda b: filtre(b, t.numero) and b.place > places),
                           f"Le fond du tiroir {t.numero}")
    t.places = places
    return t


# --- Gabarits --------------------------------------------------------------------------

def ajouter_gabarit_rack(inv, nom, tiroirs, places, largeur=None, hauteur=None, profondeur=None, genre=None):
    genre = genre_rack(genre)
    nom = str(nom or "").strip() or f"{tiroirs} × {places}"
    if any(normaliser(g["nom"]) == normaliser(nom) for g in inv.gabarits_racks.values()):
        raise Erreur("USAGE", f"Un gabarit s'appelle déjà « {nom} ».")
    ident = nouvel_id("GR", list(inv.gabarits_racks))
    inv.gabarits_racks[ident] = dict(
        id=ident, nom=nom, tiroirs=_compte(tiroirs, "Tiroirs"), places=_compte(places, "Places par tiroir"),
        largeur=largeur or None, hauteur=hauteur or None, profondeur=profondeur or None,
        hauteur_boite_max=metier_module.HAUTEUR_BOITE_FALCON if genre in metier_module.RACKS_HAUTS else None,
        genre=genre, remarques="")
    return inv.gabarits_racks[ident]


# --- Tags -------------------------------------------------------------------------------

def _porteurs(inv):
    return inv.appareils + inv.etages + inv.racks + inv.tiroirs + inv.contenants + inv.boites + inv.tubes


def trouver_tag(inv, nom):
    t = tag_connu(inv, nom)
    if not t:
        raise Erreur("INTROUVABLE", f"Tag « {nom} » inconnu.")
    return t


def _remplacer_tag(inv, ancien, nouveau):
    for o in _porteurs(inv):
        if ancien in o.tags:
            o.tags = [nouveau if x == ancien else x for x in o.tags]
            o.tags = list(dict.fromkeys(o.tags))


def ajouter_tag(inv, nom, categorie=None, couleur=None, synonymes=None, description=None):
    """Prépare un tag avant de le poser : une personne qui arrive, un projet qui commence."""
    nom = str(nom or "").strip()
    if not nom or "," in nom or ";" in nom:
        raise Erreur("USAGE", "Donnez un nom au tag, sans virgule ni point-virgule.")
    connu = tag_connu(inv, nom)
    if connu:
        raise Erreur("USAGE", f"« {connu.nom} » existe déjà.")
    resoudre_tags(inv, [nom])
    return modifier_tag(inv, nom, categorie=categorie, couleur=couleur, synonymes=synonymes, description=description)


def modifier_tag(inv, nom, nouveau_nom=None, categorie=None, couleur=None, synonymes=None,
                 description=None, etat=None):
    """Renommer (répercuté sur tous les objets), changer de catégorie, de couleur, archiver."""
    t = trouver_tag(inv, nom)
    if nouveau_nom is not None and nouveau_nom.strip() and nouveau_nom.strip() != t.nom:
        nouveau = nouveau_nom.strip()
        if "," in nouveau or ";" in nouveau:
            raise Erreur("USAGE", "Donnez un nom au tag, sans virgule ni point-virgule.")
        autre = tag_connu(inv, nouveau)
        if autre and autre is not t:
            raise Erreur("USAGE", f"« {nouveau} » existe déjà : utilisez « Fusionner ».")
        _remplacer_tag(inv, t.nom, nouveau)
        t.nom = nouveau
    if categorie is not None and categorie.strip():
        t.categorie = categorie.strip()
    if couleur is not None and couleur.strip():
        t.couleur = couleur.strip().upper()
    if synonymes is not None:
        t.synonymes = synonymes.strip()
    if description is not None:
        t.description = description.strip()
    if etat is not None:
        if etat not in ("actif", "archive"):
            raise Erreur("USAGE", f"État de tag inconnu : {etat}.")
        t.etat = etat
    return t


def fusionner_tags(inv, garder, absorber):
    """« Alice M » + « Alice Martin » : le second disparaît, son nom devient un synonyme."""
    a, b = trouver_tag(inv, garder), trouver_tag(inv, absorber)
    if a is b:
        raise Erreur("USAGE", "Choisissez deux tags différents.")
    _remplacer_tag(inv, b.nom, a.nom)
    syn = [s.strip() for s in (a.synonymes + "," + b.nom + "," + b.synonymes).split(",") if s.strip()]
    a.synonymes = ", ".join(dict.fromkeys(syn))
    inv.tags.remove(b)
    return a, b


def reattribuer_proprietaire(inv, ancien, nouveau):
    """Remplace partout un propriétaire par un autre et archive l'ancien tag."""
    source, cible = trouver_tag(inv, ancien), trouver_tag(inv, nouveau)
    if source is cible:
        raise Erreur("USAGE", "Choisissez deux propriétaires différents.")
    personnes = {"personne", "person"}
    if normaliser(source.categorie) not in personnes or normaliser(cible.categorie) not in personnes:
        raise Erreur("USAGE", "La réattribution ne concerne que deux tags de catégorie Personne.")
    comptes = dict(boites=0, tubes=0, structure=0)
    for objet in _porteurs(inv):
        if source.nom not in objet.tags:
            continue
        objet.tags = list(dict.fromkeys(cible.nom if x == source.nom else x for x in objet.tags))
        if objet in inv.boites:
            comptes["boites"] += 1
        elif objet in inv.tubes:
            comptes["tubes"] += 1
        else:
            comptes["structure"] += 1
    synonymes = [x.strip() for x in (cible.synonymes + "," + source.nom + "," + source.synonymes).split(",") if x.strip()]
    cible.synonymes = ", ".join(dict.fromkeys(synonymes))
    source.etat = "archive"
    return dict(ancien=source.nom, nouveau=cible.nom, **comptes)


def sans_tag(inv, categorie):
    """Boîtes sans tag de cette catégorie, même hérité (§ 9.6, boîtes orphelines)."""
    noms = {t.nom for t in inv.tags if normaliser(t.categorie) == normaliser(categorie)}
    return [b for b in inv.boites if not noms & set(b.tags + inv.tags_herites_boite(b))]


def ajouter_categorie(inv, nom, icone="", un_seul=False, obligatoire=False, description=""):
    nom = str(nom or "").strip()
    if not nom:
        raise Erreur("USAGE", "Donnez un nom à la catégorie.")
    if any(normaliser(c["nom"]) == normaliser(nom) for c in inv.categories):
        raise Erreur("USAGE", f"La catégorie « {nom} » existe déjà.")
    c = dict(nom=nom, nom_lu=None, icone=icone or "🏷", un_seul=bool(un_seul), obligatoire=bool(obligatoire),
             description=description)
    inv.categories.append(c)
    return c


# --- Types d'échantillons et champs ------------------------------------------------------

GENRES = ("texte", "texte_long", "nombre", "date", "liste", "multi", "case", "lien", "reference", "tag")


def trouver_type(inv, nom):
    ty = next((t for t in inv.types if normaliser(t["nom"]) == normaliser(nom)), None)
    if not ty:
        raise Erreur("INTROUVABLE", f"Type d'échantillon « {nom} » inconnu.")
    return ty


def ajouter_type(inv, nom):
    nom = str(nom or "").strip()
    if not nom:
        raise Erreur("USAGE", "Donnez un nom au type.")
    if any(normaliser(t["nom"]) == normaliser(nom) for t in inv.types):
        raise Erreur("USAGE", f"Le type « {nom} » existe déjà.")
    ty = dict(nom=nom, champs=[])
    inv.types.append(ty)
    return ty


def modifier_seuil_cycles(inv, type_, seuil):
    ty = trouver_type(inv, type_)
    texte_seuil = str(seuil if seuil is not None else "").strip()
    if not texte_seuil:
        ty.pop("seuil_cycles", None)
        return ty
    try:
        valeur = int(texte_seuil)
    except ValueError:
        raise Erreur("USAGE", "Le seuil de cycles doit être un nombre entier positif ou nul.")
    if valeur < 0:
        raise Erreur("USAGE", "Le seuil de cycles doit être un nombre entier positif ou nul.")
    ty["seuil_cycles"] = valeur
    return ty


def _termes_glossaire(valeur):
    termes, vus = [], set()
    for terme in re.split(r"[=,;]", str(valeur or "")):
        terme = terme.strip()
        cle = normaliser(terme)
        if terme and cle not in vus:
            vus.add(cle)
            termes.append(terme)
    if len(termes) < 2:
        raise Erreur("USAGE", "Un groupe de glossaire doit contenir au moins deux termes séparés par « = ».")
    if any(len(x) > 120 for x in termes) or sum(map(len, termes)) > 600:
        raise Erreur("USAGE", "Un groupe de glossaire est trop long.")
    return " = ".join(termes)


def _verifier_glossaire(inv, actuel, groupe, termes):
    cle_groupe = normaliser(groupe)
    if not cle_groupe or len(groupe) > 100:
        raise Erreur("USAGE", "Donnez un nom de groupe (100 caractères maximum).")
    for g in inv.glossaire:
        if g is actuel:
            continue
        if normaliser(g["groupe"]) == cle_groupe:
            raise Erreur("USAGE", f"Le groupe « {groupe} » existe déjà.")
    termes_voulus = {normaliser(x) for x in termes.split(" = ")}
    for g in inv.glossaire:
        if g is actuel:
            continue
        termes_existants = {normaliser(x) for x in re.split(r"[=,;]", g["termes"]) if x.strip()}
        communs = termes_voulus & termes_existants
        if communs:
            raise Erreur("USAGE", f"Le terme « {sorted(communs)[0]} » appartient déjà au groupe « {g['groupe']} ».")


def ajouter_glossaire(inv, termes, groupe=None):
    termes = _termes_glossaire(termes)
    noms = [x.strip() for x in termes.split(" = ")]
    libelle = str(groupe or noms[0]).strip()
    _verifier_glossaire(inv, None, libelle, termes)
    item = dict(id=nouvel_id("GL", [g["id"] for g in inv.glossaire]), groupe=libelle,
                termes=termes, actif=True, fourni=False)
    inv.glossaire.append(item)
    return item


def modifier_glossaire(inv, ident, groupe=None, termes=None, actif=None):
    item = next((g for g in inv.glossaire if g["id"] == ident or normaliser(g["groupe"]) == normaliser(ident)), None)
    if not item:
        raise Erreur("INTROUVABLE", f"Groupe de glossaire « {ident} » inconnu.")
    if item["fourni"] and (groupe is not None or termes is not None):
        raise Erreur("USAGE", "Un groupe fourni ne peut pas être renommé ; vous pouvez seulement l'activer ou le désactiver.")
    nouveau_groupe = str(groupe if groupe is not None else item["groupe"]).strip()
    nouveaux_termes = _termes_glossaire(termes if termes is not None else item["termes"])
    _verifier_glossaire(inv, item, nouveau_groupe, nouveaux_termes)
    nouvel_actif = item["actif"]
    if actif is not None:
        if isinstance(actif, bool):
            nouvel_actif = actif
        elif isinstance(actif, int) and actif in (0, 1):
            nouvel_actif = bool(actif)
        elif isinstance(actif, str) and normaliser(actif) in {"oui", "yes", "true", "1", "non", "no", "false", "0"}:
            nouvel_actif = normaliser(actif) in {"oui", "yes", "true", "1"}
        else:
            raise Erreur("USAGE", "L'état actif du glossaire doit être oui ou non.")
    item.update(groupe=nouveau_groupe, termes=nouveaux_termes, actif=nouvel_actif)
    return item


def retirer_glossaire(inv, ident):
    item = next((g for g in inv.glossaire if g["id"] == ident or normaliser(g["groupe"]) == normaliser(ident)), None)
    if not item:
        raise Erreur("INTROUVABLE", f"Groupe de glossaire « {ident} » inconnu.")
    if item["fourni"]:
        raise Erreur("USAGE", "Un groupe fourni se désactive ; il ne peut pas être supprimé.")
    inv.glossaire.remove(item)
    return item["id"]


def ajouter_champ(inv, type_, libelle, genre="texte", unite="", choix="", obligatoire=False, aide="", defaut=""):
    ty = trouver_type(inv, type_)
    libelle = str(libelle or "").strip()
    if not libelle:
        raise Erreur("USAGE", "Donnez un libellé au champ.")
    if genre not in GENRES:
        raise Erreur("USAGE", f"Genre de champ inconnu : {genre}.")
    if any(normaliser(c["libelle"]) == normaliser(libelle) for c in ty["champs"]):
        raise Erreur("USAGE", f"« {ty['nom']} » a déjà un champ « {libelle} ».")
    # Même clé que le champ homonyme d'un autre type : ils partagent la colonne (T10).
    cle = next((c["cle"] for t in inv.types for c in t["champs"] if normaliser(c["libelle"]) == normaliser(libelle)),
               None) or cle_champ(libelle)
    if cle in {col.cle for col in schema.COLS_TUBES_COMMUNES + schema.SUIVI} | {"id"}:
        cle = f"champ_{cle}"  # « Nom », « Notes »… existent déjà parmi les colonnes communes
    c = dict(cle=cle, cle_lue=None, libelle=libelle, libelle_lu=None, genre=genre, unite=str(unite or "").strip(),
             choix=str(choix or "").strip(), obligatoire=bool(obligatoire), defaut=str(defaut or ""),
             aide=str(aide or ""), visible=True, ordre=len(ty["champs"]) + 1)
    ty["champs"].append(c)
    return c


def modifier_champ(inv, type_, cle, libelle=None, visible=None, choix=None, aide=None, unite=None):
    """« Supprimer » un champ le masque seulement : les valeurs restent (§ 8.3)."""
    ty = trouver_type(inv, type_)
    c = next((c for c in ty["champs"] if c["cle"] == cle or normaliser(c["libelle"]) == normaliser(cle)), None)
    if not c:
        raise Erreur("INTROUVABLE", f"« {ty['nom']} » n'a pas de champ « {cle} ».")
    if libelle is not None and libelle.strip():
        c["libelle"] = libelle.strip()
    if visible is not None:
        c["visible"] = bool(visible)
    if choix is not None:
        c["choix"] = choix.strip()
    if aide is not None:
        c["aide"] = aide.strip()
    if unite is not None:
        c["unite"] = unite.strip()
    return c


