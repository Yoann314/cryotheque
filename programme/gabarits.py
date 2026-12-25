"""Bibliothèque d'échange de modèles Cryothèque, sans données d'inventaire."""

import json
import math
import re
from copy import deepcopy

from modeles.generateur import catalogue

from . import fournisseurs, metier, structure
from .erreurs import Erreur
from .lecture import normaliser

FORMAT = "CryothequeTemplates"
VERSION = 1
TAILLE_MAX = 1_000_000
ENTREES_MAX = 60
TYPES_TUBES = {x[0] for x in catalogue.TYPES_TUBES}
GENRES_BOITE = {"grille", "compartiments", "libre"}


def _erreur(champ, detail):
    raise Erreur("FICHIERS_INVALIDES", f"Gabarit invalide ({champ}) : {detail}.")


def _texte(v, champ, maximum=120, requis=True):
    if not isinstance(v, str):
        _erreur(champ, "un texte est attendu")
    v = v.strip()
    if requis and not v:
        _erreur(champ, "ce champ est obligatoire")
    if len(v) > maximum:
        _erreur(champ, f"{maximum} caractères maximum")
    return v


def _compte(v, champ, requis=False, maximum=40):
    if v in (None, "") and not requis:
        return None
    if isinstance(v, bool):
        _erreur(champ, "un entier est attendu")
    if isinstance(v, bool):
        _erreur(champ, "un entier est attendu")
    try:
        n = int(v)
    except (TypeError, ValueError):
        _erreur(champ, "un entier est attendu")
    if str(n) != str(v).strip() and not isinstance(v, int):
        _erreur(champ, "un entier est attendu")
    if not 1 <= n <= maximum:
        _erreur(champ, f"la valeur doit être comprise entre 1 et {maximum}")
    return n


def _dimension(v, champ):
    if v in (None, ""):
        return None
    if isinstance(v, bool):
        _erreur(champ, "une dimension positive est attendue")
    try:
        n = float(v)
    except (TypeError, ValueError):
        _erreur(champ, "une dimension positive est attendue")
    if not math.isfinite(n) or not 0 < n <= 10_000:
        _erreur(champ, "la dimension doit être positive et inférieure à 10 000 cm")
    return n


def _rack(d):
    if not isinstance(d, dict):
        _erreur("rack", "un objet est attendu")
    return dict(
        id=_texte(d.get("id"), "ID rack"),
        nom=_texte(d.get("nom"), "nom du rack"),
        tiroirs=_compte(d.get("tiroirs"), "tiroirs", True),
        places=_compte(d.get("places"), "places", True),
        largeur=_dimension(d.get("largeur"), "largeur"),
        hauteur=_dimension(d.get("hauteur"), "hauteur"),
        profondeur=_dimension(d.get("profondeur"), "profondeur"),
        hauteur_boite_max=_dimension(d.get("hauteur_boite_max"), "hauteur maximale de boîte"),
        genre=structure.genre_rack(d.get("genre")),
        remarques=_texte(d.get("remarques", ""), "remarques", 500, False),
    )


def _boite(d):
    if not isinstance(d, dict):
        _erreur("boîte", "un objet est attendu")
    noms = d.get("noms")
    if not isinstance(noms, (list, tuple)) or len(noms) != 2:
        _erreur("noms de boîte", "deux libellés, français et anglais, sont attendus")
    noms = tuple(_texte(x, "nom de boîte") for x in noms)
    genre = _texte(d.get("genre"), "genre de boîte")
    if genre not in GENRES_BOITE:
        _erreur("genre de boîte", "choisissez grille, compartiments ou libre")
    lignes = _compte(d.get("lignes"), "lignes")
    colonnes = _compte(d.get("colonnes"), "colonnes")
    capacite = _compte(d.get("capacite"), "capacité", maximum=1600)
    if genre == "grille":
        if lignes is None or colonnes is None:
            _erreur("grille", "le nombre de lignes et de colonnes est requis")
        if capacite not in (None, lignes * colonnes):
            _erreur("grille", "la capacité doit être égale au nombre de cases")
        capacite = lignes * colonnes
    elif genre == "compartiments" and capacite is None:
        _erreur("compartiments", "la capacité est requise")
    types = d.get("types") or []
    if not isinstance(types, list) or len(types) > len(TYPES_TUBES):
        _erreur("types de tubes", "la liste est invalide")
    types = list(dict.fromkeys(_texte(x, "type de tube") for x in types))
    inconnus = set(types) - TYPES_TUBES
    if inconnus:
        _erreur("types de tubes", f"type inconnu : {sorted(inconnus)[0]}")
    return dict(
        id=_texte(d.get("id"), "ID boîte"), noms=noms, genre=genre,
        lignes=lignes, colonnes=colonnes, capacite=capacite, types=types,
        hauteur=_dimension(d.get("hauteur"), "hauteur de boîte"),
    )


def supprimer_gabarit_boite(inv, ident):
    if ident not in inv.gabarits_boites or ident in {g[0] for g in catalogue.GABARITS_BOITES} or ident.startswith("LOCAL-"):
        raise Erreur("USAGE", "Seul un gabarit d’équipe peut être supprimé.")
    if any(a.gabarit_boite == ident for a in inv.appareils):
        raise Erreur("USAGE", "Choisissez d’abord un autre format par défaut pour cet appareil.")
    g = inv.gabarits_boites.pop(ident)
    fournisseurs.oublier(inv, "boite", ident)
    boites = [b for b in inv.boites if b.gabarit == ident]
    if boites:
        # Le classeur doit garder les dimensions et restrictions des boîtes en service.
        local = metier.nouvel_id("LOCAL-", list(inv.gabarits_boites))
        noms = [f"Format conservé {local}", f"Retained format {local}"]
        inv.gabarits_boites[local] = dict(g, id=local, noms=noms, tous_noms=noms)
        for b in boites:
            b.gabarit = local
    return ident


def enregistrer_gabarit_boite(inv, donnees):
    """Crée ou modifie un modèle de boîte non utilisé par les boîtes existantes."""
    donnees = donnees if isinstance(donnees, dict) else {}
    ident = str(donnees.get("id") or "").strip()
    actuel = inv.gabarits_boites.get(ident) if ident else None
    if ident and not actuel:
        raise Erreur("INTROUVABLE", f"Le gabarit de boîte « {ident} » n'existe pas.")
    if actuel and any(b.gabarit == ident for b in inv.boites):
        raise Erreur("USAGE", "Ce gabarit est utilisé. Créez-en une copie pour le modifier sans changer les boîtes existantes.")
    noms = donnees.get("noms")
    if not noms:
        nom_fr = _texte(donnees.get("nom_fr") or donnees.get("nom") or "", "nom français")
        nom_en = _texte(donnees.get("nom_en") or nom_fr, "nom anglais")
        noms = (nom_fr, nom_en)
    candidat = _boite(dict(
        id=ident or "GB-NOUVEAU", noms=list(noms),
        genre=donnees.get("genre"), lignes=donnees.get("lignes"),
        colonnes=donnees.get("colonnes"), capacite=donnees.get("capacite"),
        types=donnees.get("types") or [], hauteur=donnees.get("hauteur"),
    ))
    if candidat["genre"] == "grille" and (candidat["lignes"] > 26 or candidat["colonnes"] > 26):
        _erreur("grille", "les dimensions personnalisées sont limitées à 26 × 26")
    if candidat["genre"] == "compartiments" and candidat["capacite"] > 60:
        _erreur("compartiments", "la capacité maximale est de 60")
    for autre_id, g in inv.gabarits_boites.items():
        if autre_id == ident:
            continue
        if {normaliser(x) for x in candidat["noms"]} & {normaliser(x) for x in g.get("noms", ())}:
            raise Erreur("USAGE", f"Un gabarit de boîte porte déjà le nom « {candidat['noms'][0]} ».")
    if not ident:
        ident = metier.nouvel_id("GB", list(inv.gabarits_boites) + [g[0] for g in catalogue.GABARITS_BOITES])
    resultat = dict(candidat, id=ident, tous_noms=list(candidat["noms"]))
    inv.gabarits_boites[ident] = resultat
    return resultat


def gabarit_sur_mesure(inv, format_):
    """Renvoie l'ID d'un gabarit de boîte aux dimensions demandées, en le créant au besoin.

    `format_` : {"genre": "grille", "lignes": l, "colonnes": c} ou
    {"genre": "compartiments" | "libre", "capacite": n}. Un gabarit existant aux mêmes
    dimensions et sans restriction de type de tube est réutilisé.
    """
    if not isinstance(format_, dict):
        _erreur("format personnalisé", "un objet est attendu")
    genre = format_.get("genre") or "grille"
    if genre not in GENRES_BOITE:
        _erreur("genre de boîte", "choisissez grille, compartiments ou libre")
    if genre == "grille":
        lignes = _compte(format_.get("lignes"), "lignes", True, 26)
        colonnes = _compte(format_.get("colonnes"), "colonnes", True, 26)
        capacite = lignes * colonnes
        noms = (f"Grille {lignes}×{colonnes} sur mesure", f"Custom {lignes}×{colonnes} grid")
    else:
        lignes = colonnes = None
        capacite = _compte(format_.get("capacite"), "capacité", True, 60 if genre == "compartiments" else 1600)
        noms = ((f"{capacite} compartiments sur mesure", f"Custom {capacite} compartments")
                if genre == "compartiments" else
                (f"Boîte libre de {capacite} tubes", f"Free box of {capacite} tubes"))
    for ident, g in inv.gabarits_boites.items():
        if (ident not in catalogue.GABARITS_OBJETS and g.get("genre") == genre
                and not g.get("types") and g.get("capacite") == capacite
                and (genre != "grille" or (g.get("lignes"), g.get("colonnes")) == (lignes, colonnes))):
            return ident
    pris = {normaliser(x) for g in inv.gabarits_boites.values() for x in g.get("noms", ())}
    base, suffixe = noms, 2
    while {normaliser(x) for x in noms} & pris:
        noms = (f"{base[0]} {suffixe}", f"{base[1]} {suffixe}")
        suffixe += 1
    return enregistrer_gabarit_boite(inv, dict(noms=list(noms), genre=genre, lignes=lignes,
                                               colonnes=colonnes, capacite=capacite))["id"]


def gabarit_parametrage_boite(inv, gabarit, lignes=None, colonnes=None, types=None):
    """Réutilise ou crée le gabarit qui correspond aux réglages de la fiche de boîte."""
    try:
        base = inv.g_boite(str(gabarit or "").strip())
    except KeyError:
        _erreur("format de boîte", "gabarit inconnu")
    if base["genre"] != "grille":
        return base["id"]
    lignes = _compte(base["lignes"] if lignes in (None, "") else lignes, "lignes", True, 26)
    colonnes = _compte(base["colonnes"] if colonnes in (None, "") else colonnes, "colonnes", True, 26)
    if types is None:
        types = base.get("types") or []
    if not lignes or not colonnes:
        _erreur("grille", "le nombre de lignes et de colonnes doit être supérieur à zéro")
    if not isinstance(types, (list, tuple)):
        _erreur("types de tubes", "la liste est invalide")
    types = list(dict.fromkeys(_texte(x, "type de tube") for x in types))
    inconnus = set(types) - TYPES_TUBES
    if inconnus:
        _erreur("types de tubes", f"type inconnu : {sorted(inconnus)[0]}")
    ordre = {ident: i for i, (ident, *_autres) in enumerate(catalogue.TYPES_TUBES)}
    types.sort(key=lambda ident: ordre[ident])
    standard = ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"]
    restrictions = [] if types == standard else types
    if (base["lignes"] == lignes and base["colonnes"] == colonnes
            and set(base.get("types") or standard) == set(restrictions or standard)):
        return base["id"]
    for ident, candidat in inv.gabarits_boites.items():
        if ident in catalogue.GABARITS_OBJETS and ident != base["id"]:
            continue
        if (candidat.get("genre") == "grille" and candidat.get("lignes") == lignes
                and candidat.get("colonnes") == colonnes and list(candidat.get("types") or []) == restrictions):
            return ident
    suffixe = f" · {' '.join(restrictions)}" if restrictions else ""
    noms = [f"Grille {lignes}×{colonnes} sur mesure{suffixe}",
            f"Custom {lignes}×{colonnes} grid{suffixe}"]
    return enregistrer_gabarit_boite(inv, dict(noms=noms, genre="grille", lignes=lignes,
                                               colonnes=colonnes, capacite=lignes * colonnes,
                                               types=restrictions))["id"]


def _appareil(d):
    if not isinstance(d, dict):
        _erreur("appareil", "un objet est attendu")
    type_ = _texte(d.get("type"), "type d'appareil")
    if type_ not in structure.TYPES:
        _erreur("type d'appareil", "type non pris en charge")
    res = dict(
        nom=_texte(d.get("nom"), "nom du modèle d'appareil"), type=type_,
        temperature=_texte(d.get("temperature", ""), "température", 40, False),
        piece="", tags=[],
        gabarit_boite=_texte(d.get("gabarit_boite"), "gabarit de boîte"),
    )
    libre = False
    if type_ == "personnalise":
        libre = d.get("hierarchie_libre", False)
        if not isinstance(libre, bool):
            _erreur("hiérarchie libre", "un booléen est attendu")
        res["hierarchie_libre"] = libre
        libelles = d.get("libelles_niveaux")
        attendus = 1 <= len(libelles) <= 32 if isinstance(libelles, (list, tuple)) and libre else \
            isinstance(libelles, (list, tuple)) and len(libelles) == 4
        if not attendus:
            _erreur("libellés personnalisés", "de 1 à 32 niveaux libres ou quatre niveaux classiques sont attendus")
        res["libelles_niveaux"] = [
            _texte(x, f"libellé de niveau {i}", 40) for i, x in enumerate(libelles, 1)]
        if any("›" in x for x in res["libelles_niveaux"]):
            _erreur("libellés personnalisés", "le séparateur › est réservé")
        if libre:
            noeuds = d.get("contenants")
            if not isinstance(noeuds, list) or not 1 <= len(noeuds) <= 10000:
                _erreur("contenants", "de 1 à 10 000 contenants sont attendus")
            chemins = {}
            for i, noeud in enumerate(noeuds, 1):
                if not isinstance(noeud, dict):
                    _erreur(f"contenant {i}", "un objet est attendu")
                chemin_brut = noeud.get("chemin")
                if not isinstance(chemin_brut, (list, tuple)) or not 1 <= len(chemin_brut) <= 32:
                    _erreur(f"contenant {i}", "un chemin de 1 à 32 numéros est attendu")
                chemin = tuple(_compte(n, f"chemin du contenant {i}") for n in chemin_brut)
                if chemin in chemins:
                    _erreur(f"contenant {i}", "chemin dupliqué")
                chemins[chemin] = noeud.get("capacite", 0)
            for chemin, capacite_brute in list(chemins.items()):
                if len(chemin) > 1 and chemin[:-1] not in chemins:
                    _erreur("contenants", f"parent absent du chemin {' › '.join(map(str, chemin))}")
                parent = any(len(p) == len(chemin) + 1 and p[:-1] == chemin for p in chemins)
                if parent:
                    if capacite_brute not in (None, 0, "", "0"):
                        _erreur("contenants", "un contenant parent ne peut avoir une capacité de places")
                    capacite = 0
                else:
                    capacite = _compte(capacite_brute, "capacité terminale", requis=True)
                chemins[chemin] = capacite
            profondeur = max(map(len, chemins))
            if len(res["libelles_niveaux"]) < profondeur:
                _erreur("libellés personnalisés", "un nom est requis pour chaque niveau de contenant")
            res["contenants"] = [dict(chemin=list(chemin), capacite=capacite, tags=[], remarques="")
                                 for chemin, capacite in chemins.items()]
    dimensions = d.get("dimensions", [None, None, None])
    if not isinstance(dimensions, list) or len(dimensions) != 3:
        _erreur("dimensions", "trois valeurs (largeur, hauteur, profondeur) sont attendues")
    res["dimensions"] = [_dimension(v, f"dimension {i}") for i, v in enumerate(dimensions, 1)]
    if type_ == "tiroirs":
        tiroirs = d.get("tiroirs")
        if not isinstance(tiroirs, list) or not tiroirs or len(tiroirs) > 40:
            _erreur("tiroirs", "de 1 à 40 tiroirs sont attendus")
        res["tiroirs"] = [_compte(v, "places par tiroir", True) for v in tiroirs]
        if d.get("rangees"):    # forme de chaque tiroir ; lire_description en vérifie les valeurs
            if not isinstance(d["rangees"], list) or len(d["rangees"]) > 40 or any(
                    not isinstance(r, list) or any(not isinstance(t, dict) for t in r) for r in d["rangees"]):
                _erreur("tiroirs", "la façade est une liste de rangées")
            res["rangees_tiroirs"] = [[{k: t[k] for k in ("numero", "places", "largeur", "couches", "hauteur", "etagere", "nom")
                                        if k in t} for t in r] for r in d["rangees"]]
    elif not libre:
        etages = d.get("etages")
        if not isinstance(etages, list) or not etages or len(etages) > 40:
            _erreur("étages", "de 1 à 40 étages sont attendus")
        res["etages"] = []
        for i, e in enumerate(etages, 1):
            if not isinstance(e, dict):
                _erreur(f"étage {i}", "un objet est attendu")
            disposition = _texte(e.get("disposition"), f"disposition de l'étage {i}")
            if disposition == "racks":
                res["etages"].append(dict(disposition=disposition,
                    racks=_compte(e.get("racks"), f"racks de l'étage {i}", True),
                    gabarit=_texte(e.get("gabarit"), f"gabarit de rack de l'étage {i}")))
                if e.get("poses") is not None:
                    if not isinstance(e["poses"], list) or len(e["poses"]) > 40 \
                            or any(not isinstance(p, dict) for p in e["poses"]):
                        _erreur(f"racks posés de l'étage {i}", "une liste est attendue")
                    res["etages"][-1]["poses"] = [
                        dict(position=_compte(p.get("position"), f"position d'un rack de l'étage {i}", True),
                             gabarit=_texte(p.get("gabarit") or e.get("gabarit"), f"gabarit de rack de l'étage {i}"))
                        for p in e["poses"]]
            elif disposition == "ouverte":
                res["etages"].append(dict(disposition=disposition,
                    places=_compte(e.get("places"), f"places de l'étage {i}", True),
                    **{k: e[k] for k in ("colonnes_plateau", "rangees_plateau", "hauteur_utile") if e.get(k)}))
            elif disposition == "vide":
                res["etages"].append(dict(disposition=disposition))
            else:
                _erreur(f"étage {i}", "disposition inconnue")
    return res


def lire(contenu):
    """Décode et valide un petit fichier JSON de bibliothèque de gabarits."""
    if not isinstance(contenu, bytes) or not contenu or len(contenu) > TAILLE_MAX:
        raise Erreur("FICHIERS_INVALIDES", "Le fichier de gabarits est vide ou dépasse 1 Mo.")

    def objet_sans_doublon(paires):
        resultat = {}
        for cle, valeur in paires:
            if cle in resultat:
                raise ValueError("clé JSON dupliquée")
            resultat[cle] = valeur
        return resultat

    def constante_interdite(_):
        raise ValueError("constante JSON non standard")

    try:
        donnees = json.loads(contenu.decode("utf-8-sig"), object_pairs_hook=objet_sans_doublon,
                             parse_constant=constante_interdite)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Erreur("FICHIERS_INVALIDES", "Le fichier de gabarits doit être un JSON UTF-8 valide.")
    if (not isinstance(donnees, dict) or donnees.get("format") != FORMAT
            or isinstance(donnees.get("version"), bool) or donnees.get("version") != VERSION):
        raise Erreur("FICHIERS_INVALIDES", "Format de bibliothèque inconnu (CryothequeTemplates, version 1 attendu).")
    elements = donnees.get("modeles")
    if not isinstance(elements, list) or not elements or len(elements) > ENTREES_MAX:
        raise Erreur("FICHIERS_INVALIDES", f"La bibliothèque doit contenir de 1 à {ENTREES_MAX} modèles.")
    res, vus = [], set()
    for i, e in enumerate(elements, 1):
        if not isinstance(e, dict):
            _erreur(f"modèle {i}", "un objet est attendu")
        type_ = e.get("type")
        if type_ not in ("appareil", "rack", "boite"):
            _erreur(f"modèle {i}", "type attendu : appareil, rack ou boite")
        ident = _texte(e.get("id"), f"ID du modèle {i}")
        cle = (type_, ident)
        if cle in vus:
            _erreur(f"modèle {i}", "ID dupliqué dans le fichier")
        vus.add(cle)
        nom = _texte(e.get("nom"), f"nom du modèle {i}")
        if not isinstance(e.get("dependance"), bool):
            _erreur(f"modèle {i}", "le marqueur de dépendance doit être booléen")
        donnees_modele = ( _appareil(e.get("donnees")) if type_ == "appareil" else
                           _rack(e.get("donnees")) if type_ == "rack" else
                           _boite(e.get("donnees")) )
        res.append(dict(type=type_, id=ident, nom=nom,
                        dependance=e["dependance"], donnees=donnees_modele))
    references = {(e["type"], e["id"]) for e in res}
    for e in res:
        if e["type"] != "appareil":
            continue
        d = e["donnees"]
        if ("boite", d["gabarit_boite"]) not in references:
            _erreur(e["nom"], f"gabarit de boîte « {d['gabarit_boite']} » absent de la bibliothèque")
        for etage in d.get("etages", []):
            for ident in structure.gabarits_etage(etage):
                if ("rack", ident) not in references:
                    _erreur(e["nom"], f"gabarit de rack « {ident} » absent de la bibliothèque")
    appareils = [e for e in res if e["type"] == "appareil"]
    if len(appareils) > 10 or sum(sum(etage.get("racks", 0) for etage in e["donnees"].get("etages", []))
                                  for e in appareils) > 200:
        _erreur("bibliothèque", "elle contient trop de modèles d'appareils ou de racks")
    return dict(format=FORMAT, version=VERSION, modeles=res)


def _nom_unique(nom, existants):
    base = nom.strip() or "Modèle importé"
    if normaliser(base) not in existants:
        return base
    suffixe = " (importé)"
    n = base[:max(1, 120 - len(suffixe))] + suffixe
    i = 2
    while normaliser(n) in existants:
        suffixe = f" (importé {i})"
        n = base[:max(1, 120 - len(suffixe))] + suffixe
        i += 1
    return n


def _signature_rack(g):
    return tuple(g.get(k) for k in ("tiroirs", "places", "largeur", "hauteur", "profondeur", "hauteur_boite_max")) + (
        g.get("genre") or "tiroirs",)


def _importer_rack(inv, entree):
    d = entree["donnees"]
    actuel = inv.gabarits_racks.get(entree["id"])
    if actuel and _signature_rack(actuel) == _signature_rack(d):
        return actuel["id"], "reutilise", actuel["nom"]
    meme_nom = next((g for g in inv.gabarits_racks.values()
                     if normaliser(g.get("nom")) == normaliser(d["nom"])), None)
    if meme_nom and _signature_rack(meme_nom) == _signature_rack(d):
        return meme_nom["id"], "reutilise", meme_nom["nom"]
    nom = _nom_unique(d["nom"], {normaliser(g.get("nom")) for g in inv.gabarits_racks.values()})
    ident = metier.nouvel_id("GR", list(inv.gabarits_racks) + [g[0] for g in catalogue.GABARITS_RACKS])
    nouveau = dict(d, id=ident, nom=nom)
    inv.gabarits_racks[ident] = nouveau
    return ident, "cree", nom


def _signature_boite(g):
    return tuple(g.get(k) for k in ("genre", "lignes", "colonnes", "capacite", "hauteur")) + (
        tuple(sorted(g.get("types", []))),)


def _importer_boite(inv, entree):
    d = entree["donnees"]
    actuel = inv.gabarits_boites.get(entree["id"])
    if actuel and _signature_boite(actuel) == _signature_boite(d):
        return actuel["id"], "reutilise", actuel["noms"][0]
    noms_source = {normaliser(n) for n in d["noms"]}
    identique = next((g for g in inv.gabarits_boites.values()
                     if any(normaliser(n) in noms_source for n in g.get("noms", ()))
                     and _signature_boite(g) == _signature_boite(d)), None)
    if identique:
        return identique["id"], "reutilise", identique["noms"][0]
    noms_existants = {normaliser(n) for g in inv.gabarits_boites.values() for n in g.get("noms", ())}
    nom_fr = _nom_unique(d["noms"][0], noms_existants)
    nom_en = d["noms"][1]
    if normaliser(nom_en) in noms_existants or normaliser(nom_en) == normaliser(d["noms"][0]):
        nom_en = nom_fr
    ident = metier.nouvel_id("GB", list(inv.gabarits_boites) + [g[0] for g in catalogue.GABARITS_BOITES])
    inv.gabarits_boites[ident] = dict(d, id=ident, noms=(nom_fr, nom_en),
                                        tous_noms=[nom_fr, nom_en])
    return ident, "cree", nom_fr


def _appareil_nom_unique(inv, nom):
    existants = {normaliser(a.nom) for a in inv.appareils}
    return _nom_unique(nom, existants)


def appliquer(inv, bibliotheque):
    """Ajoute les gabarits en dépendance puis les appareils vides, sans importer de données labo."""
    modeles = bibliotheque["modeles"]
    ids_rack, ids_boite = {}, {}
    rapport = []
    for type_ in ("rack", "boite"):
        for e in modeles:
            if e["type"] != type_:
                continue
            ident, action, nom = _importer_rack(inv, e) if type_ == "rack" else _importer_boite(inv, e)
            (ids_rack if type_ == "rack" else ids_boite)[e["id"]] = ident
            rapport.append(dict(type=type_, id_source=e["id"], nom=nom, action=action,
                                nom_source=e["nom"] if normaliser(e["nom"]) != normaliser(nom) else "",
                                dependance=e["dependance"]))
    appareils = []
    for e in modeles:
        if e["type"] != "appareil":
            continue
        d = deepcopy(e["donnees"])
        d["nom"] = _appareil_nom_unique(inv, d["nom"])
        nom_source = e["donnees"]["nom"] if d["nom"] != e["donnees"]["nom"] else ""
        ancien_boite = d["gabarit_boite"]
        if ancien_boite in ids_boite:
            d["gabarit_boite"] = ids_boite[ancien_boite]
        for etage in d.get("etages", []):
            if etage.get("gabarit") in ids_rack:
                etage["gabarit"] = ids_rack[etage["gabarit"]]
            for pose in etage.get("poses") or []:
                pose["gabarit"] = ids_rack.get(pose["gabarit"], pose["gabarit"])
        d["tags"] = []
        d["piece"] = ""
        propre = structure.lire_description(inv, d)
        app = structure.construire(inv, propre)
        appareils.append(app.id)
        rapport.append(dict(type="appareil", id_source=e["id"], id=app.id, nom=app.nom,
                            nom_source=nom_source, action="cree", dependance=e["dependance"]))
    return dict(format=FORMAT, version=VERSION, modeles=rapport,
                crees=sum(x["action"] == "cree" for x in rapport),
                reutilises=sum(x["action"] == "reutilise" for x in rapport), appareils=appareils)


def exporter(inv, type_, ident):
    """Construit un modèle isolé : appareils vides et sans tags/pièce/données de maintenance."""
    elements = []
    dependances = set()
    nom_modele = ""
    id_selection = {"appareil": "APPAREIL-1", "rack": "RACK-1", "boite": "BOITE-1"}.get(type_)
    if type_ == "appareil":
        app = next((a for a in inv.appareils if a.id == ident), None)
        if not app:
            raise Erreur("INTROUVABLE", f"Appareil « {ident} » inconnu.")
        description = structure.decrire(inv, app)
        description.update(nom="Modèle d'appareil", tags=[], piece="")
        for etage in description.get("etages") or []:
            etage.pop("nom", None)
        for contenant in description.get("contenants", []):
            contenant["tags"] = []
            contenant["remarques"] = ""
        nom_modele = description["nom"]
        dependances.add(("boite", description["gabarit_boite"]))
        dependances.update(("rack", g) for e in description.get("etages", []) for g in structure.gabarits_etage(e))
    elif type_ == "rack":
        g = inv.gabarits_racks.get(ident)
        if not g:
            raise Erreur("INTROUVABLE", f"Gabarit de rack « {ident} » inconnu.")
        nom_modele = g["nom"]
        donnees = deepcopy(g)
        donnees["id"] = id_selection
        donnees["remarques"] = ""
        elements.append(dict(type="rack", id=id_selection, nom=nom_modele, dependance=False, donnees=donnees))
    elif type_ == "boite":
        g = inv.gabarits_boites.get(ident)
        if not g:
            raise Erreur("INTROUVABLE", f"Gabarit de boîte « {ident} » inconnu.")
        nom_modele = g["noms"][0]
        elements.append(dict(type="boite", id=id_selection, nom=nom_modele, dependance=False,
                             donnees=dict(id=id_selection, noms=list(g["noms"]), genre=g["genre"],
                                          lignes=g.get("lignes"), colonnes=g.get("colonnes"),
                                          capacite=g.get("capacite"), types=list(g.get("types", [])),
                                          hauteur=g.get("hauteur"))))
    else:
        raise Erreur("USAGE", "Type de modèle inconnu (appareil, rack, boite).")

    id_portable = {}
    for type_dep, id_dep in sorted(dependances):
        prefixe = "RACK" if type_dep == "rack" else "BOITE"
        ident_portable = f"{prefixe}-{1 + sum(1 for t, _ in id_portable if t == type_dep)}"
        id_portable[(type_dep, id_dep)] = ident_portable
        if type_dep == "rack":
            g = inv.g_rack(id_dep)
            donnees = dict(g)
            donnees["remarques"] = ""
            nom = donnees["nom"]
        else:
            g = inv.g_boite(id_dep)
            donnees = dict(id=g["id"], noms=list(g["noms"]), genre=g["genre"], lignes=g.get("lignes"),
                           colonnes=g.get("colonnes"), capacite=g.get("capacite"), types=list(g.get("types", [])),
                           hauteur=g.get("hauteur"))
            nom = g["noms"][0]
        donnees["id"] = ident_portable
        elements.append(dict(type=type_dep, id=ident_portable, nom=nom, dependance=True, donnees=donnees))
    if type_ == "appareil":
        description["gabarit_boite"] = id_portable[("boite", description["gabarit_boite"])]
        for etage in description.get("etages", []):
            if etage.get("gabarit"):
                etage["gabarit"] = id_portable[("rack", etage["gabarit"])]
            for pose in etage.get("poses") or []:
                pose["gabarit"] = id_portable[("rack", pose["gabarit"])]
        elements.insert(0, dict(type="appareil", id=id_selection, nom=nom_modele,
                                dependance=False, donnees=description))
    bundle = dict(format=FORMAT, version=VERSION, modeles=elements)
    # Valider également ce que notre propre export produit.
    lire(json.dumps(bundle, ensure_ascii=False).encode("utf-8"))
    slug = re.sub(r"[^a-z0-9]+", "-", normaliser(elements[0]["nom"])).strip("-") or "modele"
    return dict(nom=f"gabarit-{slug}.json", bibliotheque=bundle)
