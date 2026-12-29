"""Règles métier, sans accès aux fichiers : adresses, places, opérations, différences."""

import base64
import binascii
import fnmatch
import hashlib
import json
import re
from copy import deepcopy
from dataclasses import replace
from datetime import date
from functools import lru_cache
from types import SimpleNamespace
from urllib.parse import urlsplit

from modeles.generateur import catalogue, schema
from modeles.generateur.ecriture import mise_en_page
from modeles.generateur.modele import (CHAMP_MICROTUBES, Boite, Tag, Tube, fiches_microtubes, microtubes,
                                       rangees_tiroirs)
from modeles.generateur.supports import GENRE_PILE, Reperes, support_de

from .erreurs import Erreur
from .horloge import aujourdhui
from .lecture import normaliser
from . import objets_poses, piles

NIVEAUX = ("etage", "rack", "tiroir", "place")


def cle_place(b):
    return b.cle


def positionner_boite(b, app, cle):
    """Affecte une clé de place, variable pour l'arbre libre, fixe sinon."""
    cle = tuple(cle)
    if app.hierarchie_libre:
        b.chemin = cle
        b.etage = b.rack = b.tiroir = None
        b.place = cle[-1]
    else:
        b.chemin = ()
        b.etage, b.rack, b.tiroir, b.place = cle


def places_existantes(inv, appareil=None):
    """{ID d'appareil: [(étage, rack, tiroir, place)]} dans l'ordre du plan.

    Au-dessus du sol d'une étagère, seules existent les places qui portent une boîte."""
    res = {}
    for app in inv.appareils:
        if appareil is not None and app.id != appareil:
            continue
        _groupes, blocs = mise_en_page(inv, app)
        res[app.id] = [case.cle for bloc in blocs for _lib, rangee in bloc["lignes"]
                       for cases in rangee for case in cases if case.existe]
    return res


def nom_appareil(inv, ident):
    return next((a.nom for a in inv.appareils if a.id == ident), ident)


def adresse(inv, b):
    morceaux = [nom_appareil(inv, b.appareil)] + [str(n) for n in cle_place(b) if n not in (None, "")]
    return "-".join(morceaux)


def trouver_appareil(inv, nom):
    app = next((a for a in inv.appareils if normaliser(a.nom) == normaliser(nom) or a.id == nom), None)
    if not app:
        raise Erreur("INTROUVABLE", f"Appareil « {nom} » inconnu. Appareils : "
                     + ", ".join(a.nom for a in inv.appareils))
    return app


def lire_adresse(inv, txt):
    """« FIFI-2-3-1-4 » → (appareil, clé de place). Lève ADRESSE_INVALIDE."""
    n = normaliser(txt)
    candidats = sorted((a for a in inv.appareils if n.startswith(normaliser(a.nom) + "-")),
                       key=lambda a: -len(a.nom))
    if not candidats:
        raise Erreur("ADRESSE_INVALIDE", f"Adresse « {txt} » : appareil inconnu.")
    app = candidats[0]
    reste = n[len(normaliser(app.nom)) + 1:].split("-")
    if not all(re.fullmatch(r"\d+", x) for x in reste):
        raise Erreur("ADRESSE_INVALIDE", f"Adresse « {txt} » : les niveaux doivent être des nombres.")
    v = [int(x) for x in reste]
    if app.hierarchie_libre and len(v) >= 2:
        cle = tuple(v)
    elif len(v) == 4 and app.type in ("vertical", "azote", "personnalise"):
        cle = tuple(v)
    elif len(v) == 2 and app.type == "tiroirs":
        cle = (None, None, v[0], v[1])
    elif len(v) == 2:
        cle = (v[0], None, None, v[1])
    else:
        raise Erreur("ADRESSE_INVALIDE", f"Adresse « {txt} » : nombre de niveaux incorrect pour {app.nom}.")
    if cle not in places_existantes(inv, app.id)[app.id] and not _empilable(inv, app, cle):
        raise Erreur("ADRESSE_INVALIDE", f"La place « {txt} » n'existe pas dans {app.nom}.")
    return app, cle


def _empilable(inv, app, cle):
    """Une place au-dessus de ce qui est déjà posé sur une étagère."""
    lu = support_de(inv, app.id, cle)
    if not lu:
        return False
    s, niveau, place = lu
    return 0 < niveau < s.niveaux and niveau <= piles.sommet(inv, s, {s.case(place)})


def au_sommet(inv, app, cle, sauf=(), libere=False):
    """Place au-dessus de tout ce qui occupe cette case ; la case elle-même dans un vrai tiroir.

    libere : une boîte de cette même pile s'en va, ce qui rend une couche."""
    lu = support_de(inv, app.id, cle)
    if not lu:
        return cle
    s, _niveau, place = lu
    niveau = piles.sommet(inv, s, {s.case(place)}, sauf)
    if niveau - bool(libere) >= s.niveaux:
        raise Erreur("PLACE_OCCUPEE", "L'étage n'est pas assez haut pour empiler un objet de plus.")
    return s.cle(niveau, place)


def occupant(inv, appareil, cle):
    return next((b for b in inv.boites if b.appareil == appareil and cle_place(b) == cle), None)


def emprunt_actif(inv, objet):
    ident = normaliser(objet)
    return next((e for e in inv.emprunts if normaliser(e.get("objet")) == ident and not e.get("rendu_le")), None)


def places_libres(inv, appareil=None):
    """[(appareil, clé)] dans l'ordre du plan."""
    existantes = places_existantes(inv)
    prises = {(b.appareil,) + cle_place(b) for b in inv.boites}
    prises_objets = objets_poses.places_boites_occupees(inv)
    apps = [trouver_appareil(inv, appareil)] if appareil else inv.appareils
    supports = Reperes(inv)

    def portee(a, c):
        """Dans une pile libre, seule la première couche vide est une vraie place : rien ne flotte."""
        lu = supports(a.id, c)
        return not lu or not lu[1] or (a.id,) + lu[0].cle(lu[1] - 1, lu[2]) in prises

    return [(a, c) for a in apps for c in existantes[a.id]
            if (a.id,) + c not in prises and (a.id, c) not in prises_objets and portee(a, c)]


def verifier_place_objet(inv, appareil, cle):
    objet = objets_poses.places_boites_occupees(inv).get((appareil, cle))
    if objet:
        raise Erreur("PLACE_OCCUPEE", f"Cette place est occupée par {objet.id} « {objet.nom} ».")


# Hauteur de boîte admise dans un tiroir de rack quand le gabarit du rack ne la précise pas :
# une boîte 3 pouces (7,6 cm) y entre, une boîte à Falcon debout (12 cm) non.
HAUTEUR_BOITE_RACK = 8.0
# Tiroirs hauts prévus pour les boîtes à Falcon debout.
HAUTEUR_BOITE_FALCON = 13.0
RACKS_HAUTS = ("falcon", "etagere_falcon")   # genres de racks dont les niveaux reçoivent une boîte à Falcon debout


def _nombre(valeur):
    try:
        return float(str(valeur).replace(",", "."))
    except (TypeError, ValueError):
        return None


def hauteur_max_place(inv, app, cle):
    """Hauteur de boîte (cm) qu'accepte une place, ou None si rien ne la limite.

    Une clayette ou une étagère ouverte (ni rack ni tiroir dans la clé) ne limite pas la hauteur,
    pas plus qu'un bac de réfrigérateur ni une hiérarchie libre. Un tiroir de rack, de congélateur
    à tiroirs ou un portoir de cuve n'accepte que des boîtes de sa hauteur."""
    if app.hierarchie_libre or len(cle) != 4:
        return None
    etage, rack, tiroir, _place = cle
    if rack is None and tiroir is None:
        return None
    if rack is None:
        t = next((t for t in inv.tiroirs if t.parent == app.id and t.numero == tiroir), None)
        if t and t.etagere:
            return None
        if t and t.hauteur_utile:   # tiroir plus haut que ses couches : de quoi ranger des boîtes à Falcon
            couches = next((c for r in rangees_tiroirs(app, inv.tiroirs_de(app.id)) for x, _l, c in r if x is t), 1)
            return max(HAUTEUR_BOITE_RACK, t.hauteur_utile / couches)
    if rack is not None:
        r = next((x for x in inv.racks if x.appareil == app.id and x.etage == etage and x.position == rack), None)
        if r is not None:
            if getattr(app, "allure", "") in ("frigo", "combine") and sum(
                    1 for t in inv.tiroirs if t.parent == r.id) <= 1:
                return None
            try:
                g = inv.g_rack(r.gabarit)
            except KeyError:
                g = {}
            if g.get("genre") == GENRE_PILE:
                return None
            maximum = _nombre(g.get("hauteur_boite_max"))
            if maximum:
                return maximum
            if g.get("genre") in RACKS_HAUTS:
                return HAUTEUR_BOITE_FALCON
    return HAUTEUR_BOITE_RACK


def compatible_rack(g, maximum, azote):
    """Cases standard de 14 cm. Les portoirs ouverts et sachets se posent sur une tablette."""
    if maximum is None:
        return True
    if g["id"] == "GB09":
        return azote
    if g["id"] in {"GB12", "GB16", "GB17", "GBF50"}:
        return False
    types = set(g.get("types") or [])
    if g["genre"] == "grille":
        if types and types <= {"TT04", "TT05"} and maximum < HAUTEUR_BOITE_FALCON:
            return False
        if types == {"TT08"} and (g.get("capacite") or 0) > 25:
            return False
    return (_nombre(g.get("hauteur")) or 0) <= maximum + 1e-9


def verifier_hauteur_boite(inv, app, cle, gabarit):
    """Refuse une boîte trop haute pour la place (ex. boîte à Falcon debout dans un rack)."""
    maximum = hauteur_max_place(inv, app, cle)
    if maximum is None:
        return
    try:
        g = inv.g_boite(gabarit)
    except KeyError:
        return
    if compatible_rack(g, maximum, app.type == "azote"):
        return
    hauteur = _nombre(g.get("hauteur"))
    if hauteur and hauteur > maximum + 1e-9:
        nom = g.get("nom") or (g.get("noms") or [gabarit])[0 if inv.langue == "fr" else -1]
        raise Erreur("USAGE", f"Boîte trop haute pour cette place : « {nom} » mesure {hauteur:g} cm, "
                     f"un tiroir de rack n'en accepte que {maximum:g}. Rangez-la sur une clayette ou une étagère.")
    raise Erreur("USAGE", "Ce format est incompatible avec cet emplacement de rack.")


def adresse_de(inv, appareil, cle):
    return "-".join([nom_appareil(inv, appareil)] + [str(n) for n in cle if n is not None])


def trouver_boite(inv, ref):
    """Boîte désignée par son ID ou son adresse."""
    b = next((b for b in inv.boites if normaliser(b.id) == normaliser(ref)), None)
    if b:
        return b
    try:
        app, cle = lire_adresse(inv, ref)
    except Erreur:
        raise Erreur("INTROUVABLE", f"Aucune boîte « {ref} » (ni ID, ni adresse).")
    b = occupant(inv, app.id, cle)
    if not b:
        raise Erreur("INTROUVABLE", f"La place {adresse_de(inv, app.id, cle)} est libre.")
    return b


def trouver_boites(inv, refs):
    """Comme trouver_boite, avec les motifs du type « FIFI-2-3-* »."""
    res = []
    for ref in refs:
        if "*" in ref:
            motif = normaliser(ref)
            trouvees = [b for b in inv.boites if fnmatch.fnmatchcase(normaliser(adresse(inv, b)), motif)]
            if not trouvees:
                raise Erreur("INTROUVABLE", f"Aucune boîte ne correspond à « {ref} ».")
        else:
            trouvees = [trouver_boite(inv, ref)]
        res += [b for b in trouvees if b not in res]
    return res


# --- Tags -------------------------------------------------------------------------

def tag_connu(inv, nom):
    """Tag de ce nom ou synonyme, casse et accents tolérés."""
    n = normaliser(nom)
    for t in inv.tags:
        if normaliser(t.nom) == n:
            return t
    for t in inv.tags:
        if n in (normaliser(s) for s in t.synonymes.split(",") if s.strip()):
            return t
    return None


def nouvel_id(prefixe, pris):
    return next(nouveaux_ids(prefixe, pris))


def nouveaux_ids(prefixe, pris):
    """La suite des numéros libres : relire tous les tubes à chaque tube ajouté coûterait des secondes."""
    n = max((int(m.group(1)) for i in pris if (m := re.fullmatch(prefixe + r"(\d+)", str(i)))), default=0)
    while True:
        n += 1
        yield f"{prefixe}{n}"


def occupants(inv, boites=None):
    """{boîte: {(ligne, colonne): tube}} des tubes présents ou sortis, en une seule lecture de l'inventaire."""
    res = {}
    for t in inv.tubes:
        if t.statut in STATUTS_PRESENTS and (boites is None or t.boite in boites):
            res.setdefault(t.boite, {}).setdefault((t.ligne, t.colonne), t)
    return res


def couleurs_bouchons(inv, b, demande, noms_tubes, serie=None):
    """Couleur du bouchon de chaque nouveau tube : « auto » suit la palette, « @precedent » reprend la dernière.

    Avec « auto », les aliquots d'un même échantillon (même nom, dans cette boîte ou
    dans `serie`, rempli au passage quand la série déborde sur une autre boîte) gardent la même couleur."""
    demande = str(demande or "").strip()
    if demande == "auto":
        bouchons = (inv.palettes or catalogue.PALETTES)["Bouchons"]
        noms = [c[0 if inv.langue == "fr" else 1] for c in bouchons]
        siens = [t for t in inv.tubes if t.boite == b.id]
        connues, couleurs = serie if serie is not None else {}, []
        connues.update({normaliser(t.nom): t.bouchon for t in siens if t.bouchon})
        for i, nom in enumerate(noms_tubes):
            couleurs.append(connues.setdefault(normaliser(nom), noms[(len(siens) + i) % len(noms)]))
        return couleurs
    if demande == "@precedent":
        demande = next((t.bouchon for t in reversed(inv.tubes) if t.boite == b.id and t.bouchon), "")
        if not demande:
            raise Erreur("USAGE", "Aucun tube précédent de cette boîte n'a de couleur de bouchon à reprendre.")
    return [demande] * len(noms_tubes)


def couleur_palette(inv, famille=None, ordinal=0):
    """Code couleur par défaut dans la palette visuelle ou de bouchons du classeur."""
    palettes = inv.palettes or catalogue.PALETTES
    nom = famille or next((n for n in palettes if n != "Bouchons"), None)
    couleurs = palettes.get(nom or "", [])
    if not couleurs:
        return catalogue.COULEURS_TAGS[ordinal % len(catalogue.COULEURS_TAGS)]
    return couleurs[ordinal % len(couleurs)][2]


def appliquer_palette(inv, nom):
    """Applique une palette à toutes les couleurs stockées, avec ordre déterministe."""
    palettes = inv.palettes or catalogue.PALETTES
    palette = next((v for k, v in palettes.items() if normaliser(k) == normaliser(nom)), None)
    if not palette:
        raise Erreur("USAGE", f"Palette visuelle inconnue : « {nom} ».")
    couleurs = [c[2] for c in palette]
    bouchons = palettes.get("Bouchons") or catalogue.PALETTES["Bouchons"]
    if not couleurs or not bouchons:
        raise Erreur("USAGE", "La palette et le jeu de bouchons doivent contenir au moins une couleur.")

    def appliquer(objets, affecter):
        for i, objet in enumerate(objets):
            affecter(objet, couleurs[i % len(couleurs)])
        return len(objets)

    boites = sorted(inv.boites, key=lambda b: (normaliser(adresse(inv, b)), b.id))
    racks = sorted(inv.racks, key=lambda r: (normaliser(inv.adresse_rack(r)), r.id))
    tags = sorted(inv.tags, key=lambda t: (normaliser(t.nom), t.id or ""))
    groupes = [(b, g) for b in boites for g in sorted(b.groupes_positions, key=lambda x: x.get("id", ""))]
    def cle_tube(t):
        boite = next((b for b in inv.boites if b.id == t.boite), None)
        adresse_tube = inv.adresse_tube(t) if boite else f"{t.boite}-{t.ligne or 0}-{t.colonne or 0}"
        return normaliser(adresse_tube), t.id

    tubes = sorted(inv.tubes, key=cle_tube)

    nb_boites = appliquer(boites, lambda b, c: setattr(b, "couleur", c))
    nb_racks = appliquer(racks, lambda r, c: setattr(r, "couleur", c))
    nb_tags = appliquer(tags, lambda t, c: setattr(t, "couleur", c))
    nb_groupes = appliquer(groupes, lambda item, c: item[1].__setitem__("couleur", c))

    def distance(a, b):
        rgb_a = tuple(int(a[1+i:3+i], 16) for i in (0, 2, 4))
        rgb_b = tuple(int(b[1+i:3+i], 16) for i in (0, 2, 4))
        return sum((x-y) ** 2 for x, y in zip(rgb_a, rgb_b))

    for i, tube in enumerate(tubes):
        cible = couleurs[i % len(couleurs)]
        proche = min(bouchons, key=lambda x: distance(cible, x[2]))
        tube.bouchon = proche[0 if inv.langue == "fr" else 1]
    return dict(boites=nb_boites, racks=nb_racks, tags=nb_tags,
                groupes=nb_groupes, tubes=len(tubes))


def resoudre_tags(inv, noms, categorie="Autre"):
    """Noms saisis → noms officiels ; crée les tags inconnus. Renvoie (noms, créés)."""
    res, crees = [], []
    # Un nom nouveau avec une virgule se relirait en deux tags dans Excel : autant les séparer tout de suite.
    for nom in [m.strip() for n in noms for m in ([n] if tag_connu(inv, n) else re.split("[,;]", n))]:
        if not nom:
            continue
        t = tag_connu(inv, nom)
        if not t:
            couleur = couleur_palette(inv, ordinal=len(inv.tags))
            if inv.langue == "en" and categorie == "Autre":
                categorie = "Other"
            t = Tag(nouvel_id("TG", [x.id for x in inv.tags]), nom, categorie, couleur)
            inv.tags.append(t)
            crees.append(t.nom)
        if t.nom not in res:
            res.append(t.nom)
    return res, crees


# --- Opérations --------------------------------------------------------------------

def ranger(inv, contenu, ou, tags=(), ids_pris=(), risque="aucun", etat="occupee", remarques="",
           gabarit=None, empiler=False):
    """empiler : au-dessus de ce qui est déjà posé à cette adresse (étagère ou pile libre)."""
    contenu = contenu.strip()
    if not contenu:
        raise Erreur("USAGE", "Le contenu de la boîte ne peut pas être vide.")
    if normaliser(ou).startswith("premiere-libre"):
        _, _, filtre = ou.partition(":")
        libres = places_libres(inv, filtre or None)
        if gabarit:
            # Une boîte haute ne prend que les places où elle entre.
            def entre(place):
                try:
                    verifier_hauteur_boite(inv, place[0], place[1], str(gabarit).strip())
                    return True
                except Erreur:
                    return False
            libres = [x for x in libres if entre(x)]
        if not libres:
            raise Erreur("PLACE_OCCUPEE", "Aucune place libre.")
        app, cle = libres[0]
    else:
        app, cle = lire_adresse(inv, ou)
        if empiler:
            cle = au_sommet(inv, app, cle)
        verifier_place_objet(inv, app.id, cle)
        deja = occupant(inv, app.id, cle)
        if deja:
            raise Erreur("PLACE_OCCUPEE",
                         f"{adresse_de(inv, app.id, cle)} est occupée par {deja.id} « {deja.contenu} ».")
    gabarit = str(gabarit or ("GB01" if app.gabarit_boite in {"GB07", "GB08", "GB09", "GBF50"} else app.gabarit_boite)).strip()
    if gabarit == "GBF50":
        raise Erreur("USAGE", "Placez le Falcon dans une boîte.")
    if gabarit not in inv.gabarits_boites:
        raise Erreur("USAGE", f"Gabarit de boîte inconnu : « {gabarit} ».")
    verifier_hauteur_boite(inv, app, cle, gabarit)
    noms, _ = resoudre_tags(inv, tags)
    coordonnees = (None, None, None, cle[-1]) if app.hierarchie_libre else cle
    b = Boite(nouvel_id("BX", list(ids_pris) + [x.id for x in inv.boites]), app.id, *coordonnees, contenu,
              tags=noms, gabarit=gabarit, date_entree=aujourdhui(), etat=etat,
              risque=risque, remarques=str(remarques or "").strip(), chemin=tuple(cle) if app.hierarchie_libre else (),
              couleur=couleur_palette(inv, ordinal=len(inv.boites)))
    inv.boites.append(b)
    return b


def deplacer(inv, ref, vers, echanger=False, retour_emprunt=None, empiler=False, avec_dessus=False):
    """Déplace une boîte. empiler : au-dessus de ce qui est posé à l'adresse d'arrivée.

    avec_dessus : ce qui est posé sur la boîte part avec elle ; sinon, il descend à sa place. Vers un tiroir ou
    un rack, la boîte part toujours seule."""
    b = trouver_boite(inv, ref)
    emprunt = emprunt_actif(inv, b.id)
    if emprunt and emprunt.get("id") != retour_emprunt:
        raise Erreur("USAGE", "Cette boîte est empruntée. Enregistrez son retour avant de la déplacer.")
    app, cle = lire_adresse(inv, vers)
    depart, element = piles.trouver(inv, b.id)
    arrivee = support_de(inv, app.id, cle)
    portes = piles.dessus(inv, depart, b.id) if avec_dessus and depart and arrivee else []
    if empiler:
        s, _niveau, place = arrivee or (None, 0, 0)
        meme = bool(s and s == depart and s.case(place) in element.cases)
        if meme and (portes or not piles.dessus(inv, depart, b.id)):
            raise Erreur("USAGE", "La boîte est déjà à cette place.")
        cle = au_sommet(inv, app, cle, () if meme else {b.id, *(e.objet.id for e in portes)}, libere=meme)
    if portes:
        s, niveau, place = support_de(inv, app.id, cle)
        piles.emporter(inv, depart, element, s, *s.case(place), niveau, True)
        return b
    verifier_place_objet(inv, app.id, cle)
    autre = occupant(inv, app.id, cle)
    if autre is b:
        raise Erreur("USAGE", "La boîte est déjà à cette place.")
    if autre and not echanger:
        raise Erreur("PLACE_OCCUPEE", f"{adresse_de(inv, app.id, cle)} est occupée par {autre.id} "
                     f"« {autre.contenu} ». Ajoutez --echanger pour échanger les deux boîtes.")
    if retour_emprunt is None:  # un retour d'emprunt remet la boîte là où elle était
        verifier_hauteur_boite(inv, app, cle, b.gabarit)
    if autre:
        ancien_app = next(a for a in inv.appareils if a.id == b.appareil)
        verifier_place_objet(inv, b.appareil, cle_place(b))
        verifier_hauteur_boite(inv, ancien_app, cle_place(b), autre.gabarit)
        autre.appareil = b.appareil
        positionner_boite(autre, ancien_app, cle_place(b))
    b.appareil = app.id
    positionner_boite(b, app, cle)
    return b


def taguer(inv, refs, tags, retirer=False):
    boites = trouver_boites(inv, refs)
    if retirer:
        cibles = {normaliser(t.nom if (t := tag_connu(inv, x)) else x) for x in tags}
        for b in boites:
            b.tags = [t for t in b.tags if normaliser(t) not in cibles]
    else:
        noms, _ = resoudre_tags(inv, tags)
        for b in boites:
            b.tags = b.tags + [n for n in noms if n not in b.tags]
    return boites


def porteur_du_code(inv, code):
    """Le tube, sinon la boîte, qui porte ce code-barres."""
    voulu = str(code or "").strip().casefold()
    return next((x for x in (*inv.tubes, *inv.boites) if x.code and x.code.casefold() == voulu), None) if voulu else None


def code_externe(inv, code, pour):
    """Un code-barres collé par le fabricant ou le laboratoire : il désigne un seul objet."""
    code = " ".join(str(code).split())
    if len(code) > 80 or not code.isprintable():
        raise Erreur("USAGE", "Un code-barres compte 80 caractères au plus, sans caractère invisible.")
    autre = porteur_du_code(inv, code)
    if autre and autre.id != pour:
        raise Erreur("USAGE", f"Le code « {code} » est déjà celui de « {getattr(autre, 'nom', None) or autre.contenu} » ({autre.id}).")
    return code


def modifier(inv, ref, contenu=None, etat=None, remarques=None, risque=None, tags=None, couleur=None,
             heriter_tags=None, notation_positions=None, ordre_remplissage=None, sauter_i=None, stock_min=None, code=None,
             garder_jusqu_au=None):
    b = trouver_boite(inv, ref)
    if garder_jusqu_au is not None:
        from . import garde
        b.garder_jusqu_au = garde.lire_date(garder_jusqu_au)
    if code is not None:
        b.code = code_externe(inv, code, b.id)
    if stock_min is not None:
        try:
            seuil = int(str(stock_min).strip() or 0)
        except ValueError:
            seuil = -1
        if not 0 <= seuil <= 9999:
            raise Erreur("USAGE", "L'alerte de stock est un nombre de tubes, de 1 à 9999 (0 ou vide pour la retirer).")
        b.stock_min = seuil or None
    if tags is not None:
        b.tags, _ = resoudre_tags(inv, tags)
    if contenu is not None:
        if not contenu.strip():
            raise Erreur("USAGE", "Le contenu ne peut pas être vide (utilisez « retirer »).")
        b.contenu = contenu.strip()
    if etat is not None:
        b.etat = etat
    if remarques is not None:
        b.remarques = str(remarques).strip()
    if risque is not None:
        b.risque = risque.strip() or "aucun"
    if couleur is not None:
        couleur = couleur.strip()
        if couleur and not re.fullmatch(r"#[0-9a-fA-F]{6}", couleur):
            raise Erreur("USAGE", "La couleur de boîte doit être au format hexadécimal #RRGGBB.")
        b.couleur = couleur.upper()
    if heriter_tags is not None:
        b.heriter_tags = _booleen(heriter_tags, "hériter les tags")
    if notation_positions is not None:
        b.notation_positions = _regle_position(notation_positions, "notation_positions", facultative=True)
    if ordre_remplissage is not None:
        b.ordre_remplissage = _regle_position(ordre_remplissage, "ordre_remplissage", facultative=True)
    if sauter_i is not None:
        b.sauter_i = _regle_sauter_i(sauter_i, facultatif=True)
    return b


def apercu_changement_format_boite(inv, ref, gabarit):
    """Prépare un changement de format sans toucher aux coordonnées des tubes."""
    b = trouver_boite(inv, ref)
    nouveau = inv.g_boite(str(gabarit or "").strip())
    ancien = inv.g_boite(b.gabarit)
    if nouveau["id"] == "GBF50":
        raise Erreur("USAGE", "Placez le Falcon dans une boîte.")
    if nouveau["id"] == ancien["id"]:
        raise Erreur("USAGE", "Cette boîte utilise déjà ce format.")
    verifier_hauteur_boite(inv, inv.appareil(b.appareil), cle_place(b), nouveau["id"])
    # Une boîte qui n'a jamais reçu de tube n'a pas de coordonnées à conserver : elle change librement de genre.
    if nouveau["genre"] != ancien["genre"] and any(t.boite == b.id for t in inv.tubes):
        raise Erreur("USAGE", "Choisissez un format du même genre pour conserver les coordonnées des tubes.")

    tubes = sorted((t for t in inv.tubes if t.boite == b.id),
                   key=lambda t: (t.ligne or 0, t.colonne or 0, normaliser(t.nom), t.id))
    hors_format = []
    changements = []
    actifs = [t for t in tubes if t.statut in STATUTS_PRESENTS]
    if nouveau["genre"] == "libre" and nouveau.get("capacite") is not None and len(actifs) > nouveau["capacite"]:
        excedent = len(actifs) - nouveau["capacite"]
        exemples = ", ".join(t.nom for t in actifs[-min(excedent, 8):])
        suite = f" et {excedent - 8} autre(s)" if excedent > 8 else ""
        raise Erreur("FORMAT_INCOMPATIBLE", f"Le format {nouveau['noms'][0]} accepte {nouveau['capacite']} tube(s), "
                     f"mais la boîte en contient {len(actifs)} : {exemples}{suite}.")
    types_acceptes = nouveau.get("types") or ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"]
    incompatibles = []
    for tube in actifs:
        try:
            ident_type = ident_type_tube(inv, tube.type_tube) if tube.type_tube else ""
        except Erreur:
            ident_type = ""
        if ident_type not in types_acceptes:
            incompatibles.append(tube)
    if incompatibles:
        noms = ", ".join(f"{t.nom} ({nom_type_tube(inv, t.type_tube)})" for t in incompatibles[:8])
        suite = f" et {len(incompatibles) - 8} autre(s)" if len(incompatibles) > 8 else ""
        raise Erreur("FORMAT_INCOMPATIBLE", f"Le format {nouveau['noms'][0]} n'accepte pas : {noms}{suite}.")
    for t in tubes:
        avant = texte_position(inv, ancien["id"], t.ligne, t.colonne, b) or "—"
        if nouveau["genre"] == "grille":
            valide = (isinstance(t.ligne, int) and isinstance(t.colonne, int)
                      and 1 <= t.ligne <= (nouveau.get("lignes") or 0)
                      and 1 <= t.colonne <= (nouveau.get("colonnes") or 0))
        elif nouveau["genre"] == "compartiments":
            valide = (t.ligne is None and isinstance(t.colonne, int)
                      and 1 <= t.colonne <= (nouveau.get("capacite") or 0))
        else:
            valide = True
        position_apres = texte_position(inv, nouveau["id"], t.ligne, t.colonne, b) if valide else ""
        if not valide:
            hors_format.append(dict(id=t.id, nom=t.nom, position=avant))
        changements.append(dict(id=t.id, nom=t.nom, statut=t.statut, avant=avant,
                                apres=position_apres or "hors format"))
    if hors_format:
        exemple = ", ".join(f"{t['nom']} ({t['position']})" for t in hors_format[:8])
        suite = f" et {len(hors_format) - 8} autre(s)" if len(hors_format) > 8 else ""
        raise Erreur("FORMAT_INCOMPATIBLE", f"Le format {nouveau['noms'][0]} est trop petit : "
                     f"{exemple}{suite} seraient hors grille. Déplacez ces tubes ou choisissez un format plus grand.")

    if b.groupes_positions:
        from . import groupes_positions
        apres = replace(b, gabarit=nouveau["id"])
        cases, gardees = groupes_positions.reperes(inv)[b.id][2], set(positions_boite(inv, apres))
        for groupe in b.groupes_positions:
            perdues = [p for p in groupe["positions"] if cases.get(normaliser(p)) not in gardees]
            if perdues:
                raise Erreur("FORMAT_INCOMPATIBLE", f"Le format {nouveau['noms'][0]} n'a pas toutes les positions du groupe "
                             f"« {groupe['titre']} » ({', '.join(perdues[:8])}). Modifiez ce groupe ou choisissez un autre format.")

    signature = json.dumps(
        dict(boite=b.id, ancien={k: ancien.get(k) for k in ("id", "genre", "lignes", "colonnes", "capacite", "types", "noms")},
             nouveau={k: nouveau.get(k) for k in ("id", "genre", "lignes", "colonnes", "capacite", "types", "noms")},
             regles=(b.notation_positions, b.ordre_remplissage, b.sauter_i),
             tubes=[(t.id, t.ligne, t.colonne, t.statut, t.type_tube) for t in tubes]),
        ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    empreinte = hashlib.sha256(signature.encode("utf-8")).hexdigest()
    langue = 0 if inv.langue == "fr" else 1
    return dict(boite=b.id, nom=b.contenu, ancien=ancien["noms"][langue], nouveau=nouveau["noms"][langue],
                capacite_avant=ancien.get("capacite"), capacite_apres=nouveau.get("capacite"),
                tubes=changements, empreinte=empreinte)


def changer_format_boite(inv, ref, gabarit, empreinte):
    """Change le gabarit après aperçu ; toute coordonnée doit rester valide."""
    apercu = apercu_changement_format_boite(inv, ref, gabarit)
    if empreinte and empreinte != apercu["empreinte"]:
        raise Erreur("SOURCE_MODIFIEE", "Les tubes de cette boîte ont changé depuis l'aperçu. Préparez-le de nouveau.")
    b = trouver_boite(inv, ref)
    b.gabarit = str(gabarit).strip()
    return b


def _a_la_suite(inv, source, disponibles):
    """Places libres dans l'ordre du plan, en commençant juste après la boîte source.

    « Placer à la suite » doit mettre les copies à côté de l'original, pas à la première
    place libre de l'appareil (qui peut être à un autre étage). On revient au début du plan
    seulement quand il n'y a plus de place après la source.
    """
    ordre = list(places_existantes(inv).get(source.appareil, ()))
    try:
        rang_source = ordre.index(cle_place(source))
    except ValueError:
        return disponibles
    rang = {cle: i for i, cle in enumerate(ordre)}
    apres = [(a, c) for a, c in disponibles if rang.get(c, -1) > rang_source]
    avant = [(a, c) for a, c in disponibles if rang.get(c, -1) <= rang_source]
    return apres + avant


def apercu_duplication_boites(inv, ref, nombre, nom, destinations=None, noms=None):
    """Planifie des boîtes vides, soit aux places choisies, soit à la suite sur l'appareil source.

    Les copies s'appellent comme dans `noms` (un par copie) ou, à défaut, d'après le motif `nom`.
    """
    b = trouver_boite(inv, ref)
    if isinstance(nombre, bool) or not str(nombre).isdigit() or not 1 <= int(nombre) <= 100:
        raise Erreur("USAGE", "Choisissez de 1 à 100 boîtes à créer.")
    nombre = int(nombre)
    if noms is None:
        motif = str(nom or "").strip()
        noms = [motif.replace("{n}", str(i)) if "{n}" in motif else motif and f"{motif} {i}"
                for i in range(1, nombre + 1)]
        trop_long = len(motif) > 160
    else:
        if not isinstance(noms, (list, tuple)) or len(noms) != nombre:
            raise Erreur("USAGE", "Donnez un nom à chaque copie.")
        noms = [str(x or "").strip() for x in noms]
        trop_long = any(len(x) > 160 for x in noms)
    if trop_long or not all(noms):
        raise Erreur("USAGE", "Le nom des nouvelles boîtes est requis (160 caractères maximum).")
    if destinations is None:
        app = inv.appareil(b.appareil)
        g = inv.g_boite(b.gabarit)
        disponibles = _a_la_suite(inv, b, [p for p in places_libres(inv, app.id)
                                         if compatible_rack(g, hauteur_max_place(inv, *p), app.type == "azote")])
        if len(disponibles) < nombre:
            raise Erreur("PLACE_OCCUPEE", f"Il ne reste que {len(disponibles)} place(s) libre(s) dans {app.nom}.")
        cibles = [(appareil, cle, adresse_de(inv, appareil.id, cle))
                  for appareil, cle in disponibles[:nombre]]
    else:
        if not isinstance(destinations, (list, tuple)) or len(destinations) != nombre:
            raise Erreur("USAGE", f"Sélectionnez exactement {nombre} place(s) libre(s).")
        existantes = places_existantes(inv)
        par_adresse = {}
        for appareil in inv.appareils:
            for cle in existantes.get(appareil.id, ()):
                adresse_cible = adresse_de(inv, appareil.id, cle)
                par_adresse[normaliser(adresse_cible)] = (appareil, cle, adresse_cible)
        cibles = []
        vues = set()
        for adresse_saisie in destinations:
            cle_adresse = normaliser(adresse_saisie)
            cible = par_adresse.get(cle_adresse)
            if not cible:
                raise Erreur("ADRESSE_INVALIDE", f"La place « {adresse_saisie} » n'existe pas dans l'inventaire.")
            appareil, cle, adresse_cible = cible
            if cle_adresse in vues:
                raise Erreur("USAGE", f"La place {adresse_cible} a été choisie plusieurs fois.")
            vues.add(cle_adresse)
            verifier_place_objet(inv, appareil.id, cle)
            verifier_hauteur_boite(inv, appareil, cle, b.gabarit)
            deja = occupant(inv, appareil.id, cle)
            if deja:
                raise Erreur("PLACE_OCCUPEE", f"Conflit : {adresse_cible} est occupée par {deja.id} « {deja.contenu} ».")
            cibles.append(cible)
    boites = []
    for contenu, (appareil, cle, adresse_cible) in zip(noms, cibles):
        boites.append(dict(contenu=contenu, appareil=appareil.id, cle=list(cle), adresse=adresse_cible))
    signature = json.dumps(
        dict(source=b.id, contenu=b.contenu, gabarit=inv.g_boite(b.gabarit), detaillee=b.detaillee,
             tags=b.tags, couleur=b.couleur, risque=b.risque,
             remarques=b.remarques, heriter_tags=b.heriter_tags,
             notation=b.notation_positions, ordre=b.ordre_remplissage, sauter_i=b.sauter_i,
             boites=[(x["contenu"], x["appareil"], x["cle"]) for x in boites]),
        ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    empreinte = hashlib.sha256(signature.encode("utf-8")).hexdigest()
    langue = 0 if inv.langue == "fr" else 1
    return dict(source=b.id, modele=b.contenu, gabarit=inv.g_boite(b.gabarit)["noms"][langue],
                nombre=nombre, boites=boites, empreinte=empreinte)


def dupliquer_boites(inv, ref, nombre, nom, ids_pris, empreinte, destinations=None, noms=None):
    apercu = apercu_duplication_boites(inv, ref, nombre, nom, destinations, noms)
    if empreinte and empreinte != apercu["empreinte"]:
        raise Erreur("SOURCE_MODIFIEE", "La boîte ou ses places libres ont changé depuis l'aperçu. Préparez-le de nouveau.")
    source = trouver_boite(inv, ref)
    creees = []
    for element in apercu["boites"]:
        boite = ranger(inv, element["contenu"], element["adresse"], source.tags, ids_pris,
                       risque=source.risque, etat="occupee", remarques=source.remarques,
                       gabarit=source.gabarit)
        boite.couleur = source.couleur
        boite.heriter_tags = source.heriter_tags
        boite.notation_positions = source.notation_positions
        boite.ordre_remplissage = source.ordre_remplissage
        boite.sauter_i = source.sauter_i
        boite.detaillee = source.detaillee
        creees.append(boite)
    return creees


def _booleen(valeur, libelle):
    if isinstance(valeur, bool):
        return valeur
    cle = normaliser(valeur)
    if cle in ("oui", "yes", "true", "1"):
        return True
    if cle in ("non", "no", "false", "0"):
        return False
    raise Erreur("USAGE", f"Valeur invalide pour {libelle} : « {valeur} ».")


def _regle_position(valeur, liste, facultative=False):
    cle = normaliser(valeur).replace(" ", "_")
    if facultative and not cle:
        return ""
    alias = {"alphanumérique": "alphanumerique", "alphanumeric": "alphanumerique",
             "numérique": "numerique", "numeric": "numerique", "par_ligne": "ligne",
             "by_row": "ligne", "par_colonne": "colonne", "by_column": "colonne",
             "en_serpentin": "serpentin", "serpentine": "serpentin"}
    cle = alias.get(cle, cle)
    permis = {"notation_positions": {"alphanumerique", "numerique"},
              "ordre_remplissage": {"ligne", "colonne", "serpentin"}}[liste]
    if cle not in permis:
        raise Erreur("USAGE", f"Valeur invalide pour {liste} : « {valeur} ».")
    return cle


def _regle_sauter_i(valeur, facultatif=False):
    if facultatif and (valeur is None or not str(valeur).strip()):
        return None
    return _booleen(valeur, "sauter la lettre I")


def modifier_regles_positions(inv, portee, cible="", notation=None, ordre=None, sauter_i=None):
    """Change la notation et l'ordre, avec héritage inventaire → appareil → boîte."""
    if portee == "inventaire":
        objet = inv
        facultatif = False
    elif portee == "appareil":
        objet = next((a for a in inv.appareils if a.id == cible or normaliser(a.nom) == normaliser(cible)), None)
        facultatif = True
    elif portee == "boite":
        objet = trouver_boite(inv, cible)
        facultatif = True
    elif portee == "toutes_boites":
        objet = list(inv.boites)
        facultatif = True
    else:
        raise Erreur("USAGE", "Portée inconnue pour les réglages de positions.")
    if objet is None:
        raise Erreur("INTROUVABLE", f"Appareil « {cible} » inconnu.")
    objets = objet if isinstance(objet, list) else [objet]
    resultat = {}
    for cle, valeur in (("notation_positions", notation), ("ordre_remplissage", ordre)):
        if valeur is None:
            continue
        valeur = _regle_position(valeur, cle, facultatif)
        for element in objets:
            setattr(element, cle, valeur)
        resultat[cle] = valeur
    if sauter_i is not None:
        valeur = _regle_sauter_i(sauter_i, facultatif)
        for element in objets:
            setattr(element, "sauter_i", valeur)
        resultat["sauter_i"] = valeur
    return dict(portee=portee, cible=cible, elements=len(objets), reglages=resultat)


def retirer(inv, ref):
    """Retire la boîte du plan ; ses tubes passent « dans la corbeille ». Rien n'est supprimé."""
    b = trouver_boite(inv, ref)
    if emprunt_actif(inv, b.id):
        raise Erreur("USAGE", "Cette boîte est empruntée. Enregistrez son retour avant de la retirer.")
    tubes = [t for t in inv.tubes if t.boite == b.id and t.statut != "corbeille"]
    donnees = dict(boite=photo_boite(inv, b), tubes={t.id: t.statut for t in tubes})
    donnees["origine"] = adresse(inv, b)
    for t in tubes:
        t.statut = "corbeille"
    inv.boites.remove(b)
    return b, donnees


def restaurer(inv, donnees, vers=None):
    """Remet une boîte à son adresse d'origine, ou à la première place libre si elle a changé."""
    p = donnees["boite"]
    if any(b.id == p["id"] for b in inv.boites):
        raise Erreur("USAGE", f"La boîte {p['id']} est déjà présente.")
    b = boite_depuis_photo(p)
    adresse_origine = donnees["origine"]
    try:
        app, cle = lire_adresse(inv, vers or adresse_origine)
    except Erreur:
        if vers:
            raise
        app = next((a for a in inv.appareils if a.id == p.get("appareil")), None)
        if not app:
            raise
        cle = None
    deja = (occupant(inv, app.id, cle) or objets_poses.places_boites_occupees(inv).get((app.id, cle))) if cle is not None else None
    if deja and vers:
        raise Erreur("PLACE_OCCUPEE", f"{adresse_de(inv, app.id, cle)} est occupée par {deja.id}.")
    if cle is None or deja:
        libres = places_libres(inv, app.id)
        if not libres:
            raise Erreur("PLACE_OCCUPEE", f"L'adresse d'origine {adresse_origine} n'est plus disponible et {app.nom} n'a pas d'autre place libre.")
        app, cle = libres[0]
    b.appareil = app.id
    positionner_boite(b, app, cle)
    inv.boites.append(b)
    for t in inv.tubes:
        if t.id in donnees.get("tubes", {}):
            t.statut = donnees["tubes"][t.id]
    return b


# --- Tubes ---------------------------------------------------------------------------

STATUTS_PRESENTS = ("present", "sorti")  # ces tubes occupent leur position


def ident_type_tube(inv, nom):
    """Code ou nom de type (FR/EN) → identifiant de catalogue."""
    cle = normaliser(nom)
    for ident, noms, *_ in catalogue.TYPES_TUBES:
        if cle == normaliser(ident) or cle in {normaliser(n) for n in noms}:
            return ident
    raise Erreur("USAGE", f"Type de tube inconnu : « {nom} ».")


def nom_type_tube(inv, ident):
    i = 0 if inv.langue == "fr" else 1
    return next((noms[i] for code, noms, *_ in catalogue.TYPES_TUBES if code == ident), ident)


def types_acceptes_boite(inv, b):
    return inv.g_boite(b.gabarit).get("types") or ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"]


def lettres_lignes(inv):
    return [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if not (inv.sauter_i and c == "I")]


def regles_position(inv, boite=None):
    """Valeurs effectives d'une boîte, avec héritage appareil puis inventaire."""
    appareil = inv.appareil(boite.appareil) if boite is not None else None
    notation = (getattr(boite, "notation_positions", "") if boite is not None else "") or \
        (getattr(appareil, "notation_positions", "") if appareil else "") or inv.notation_positions
    ordre = (getattr(boite, "ordre_remplissage", "") if boite is not None else "") or \
        (getattr(appareil, "ordre_remplissage", "") if appareil else "") or inv.ordre_remplissage
    sauter_i = (getattr(boite, "sauter_i", None) if boite is not None else None)
    if sauter_i is None and appareil is not None:
        sauter_i = getattr(appareil, "sauter_i", None)
    if sauter_i is None:
        sauter_i = inv.sauter_i
    return notation, ordre, bool(sauter_i)


def _positions_grille(lignes, colonnes, ordre):
    if ordre == "colonne":
        return [(l, c) for c in range(1, colonnes + 1) for l in range(1, lignes + 1)]
    if ordre == "serpentin":
        return [(l, c) for l in range(1, lignes + 1)
                for c in (range(1, colonnes + 1) if l % 2 else range(colonnes, 0, -1))]
    return [(l, c) for l in range(1, lignes + 1) for c in range(1, colonnes + 1)]


def texte_position(inv, gabarit, ligne, colonne, boite=None, regles=None):
    """regles : celles de la boîte, déjà cherchées (voir regles_position)."""
    g = inv.g_boite(gabarit)
    return _texte_position(g["genre"], g["lignes"] or 0, g["colonnes"] or 0,
                           regles or regles_position(inv, boite), ligne, colonne)


@lru_cache(maxsize=50000)
def _texte_position(genre, lignes, colonnes, regles, ligne, colonne):
    notation, ordre, sauter_i = regles
    if genre == "grille" and isinstance(ligne, int) and isinstance(colonne, int):
        if not (1 <= ligne <= lignes and 1 <= colonne <= colonnes):
            return ""
        if notation == "numerique":
            if ordre == "colonne":
                return str((colonne - 1) * lignes + ligne)
            if ordre == "serpentin" and ligne % 2 == 0:
                return str((ligne - 1) * colonnes + colonnes - colonne + 1)
            return str((ligne - 1) * colonnes + colonne)
        lettres = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if not (sauter_i and c == "I")]
        n, libelle = ligne, ""
        while n:
            n, reste = divmod(n - 1, len(lettres))
            libelle = lettres[reste] + libelle
        return f"{libelle}{colonne}"
    if genre == "compartiments" and colonne:
        return f"#{colonne}"
    return ""


def positions_boite(inv, b):
    """Toutes les positions (ligne, colonne) d'une boîte, dans l'ordre de remplissage."""
    g = inv.g_boite(b.gabarit)
    if g["genre"] == "grille":
        return _positions_grille(g["lignes"] or 0, g["colonnes"] or 0, regles_position(inv, b)[1])
    if g["genre"] == "compartiments":
        return [(None, c) for c in range(1, (g["capacite"] or 0) + 1)]
    return []


def lire_position(inv, b, txt):
    """« B7 » ou « #3 » → (ligne, colonne), vérifiée pour cette boîte."""
    voulu = str(txt).strip().upper()
    for ligne, colonne in positions_boite(inv, b):
        if texte_position(inv, b.gabarit, ligne, colonne, b) in (voulu, f"#{voulu}"):
            return ligne, colonne
    raise Erreur("ADRESSE_INVALIDE", f"La position « {txt} » n'existe pas dans la boîte {adresse(inv, b)}.")


def tube_en(inv, boite, position, sauf=None):
    return next((t for t in inv.tubes if t.boite == boite and (t.ligne, t.colonne) == position
                 and t.statut in STATUTS_PRESENTS and t is not sauf), None)


def positions_libres(inv, b):
    pris = occupants(inv, {b.id}).get(b.id, {})
    return [p for p in positions_boite(inv, b) if p not in pris]


def trouver_tube(inv, ref):
    voulu = normaliser(ref)
    t = next((t for t in inv.tubes if t.id == ref), None) or next((t for t in inv.tubes if normaliser(t.id) == voulu), None)
    if not t:
        raise Erreur("INTROUVABLE", f"Aucun tube « {ref} ».")
    return t


def _exiger_position_libre(inv, b, position, sauf=None):
    autre = tube_en(inv, b.id, position, sauf)
    if autre:
        raise Erreur("PLACE_OCCUPEE", f"La position {texte_position(inv, b.gabarit, *position, b)} est occupée "
                     f"par {autre.id} « {autre.nom} ».")


def ajouter_tubes(inv, ref_boite, noms, position=None, type_echantillon="", tags=(), notes="", type_tube=None,
                  bouchon=None, exiger_tag=False):
    """Range un ou plusieurs tubes, à partir de la position donnée (sinon la première libre).

    exiger_tag (Y06, fiche de création) : un nom et au moins un tag, propre au tube ou hérité de
    sa boîte (propriétaire ou projet). C'est la seule règle obligatoire de la fiche."""
    b = trouver_boite(inv, ref_boite)
    noms = [n.strip() for n in noms if n.strip()]
    if not noms:
        raise Erreur("USAGE", "Donnez au moins un nom de tube.")
    toutes = positions_boite(inv, b)
    if toutes:
        depart = lire_position(inv, b, position) if position else None
        if depart:
            _exiger_position_libre(inv, b, depart)
        suite = toutes[toutes.index(depart):] if depart else toutes
        pris = occupants(inv, {b.id}).get(b.id, {})
        libres = [p for p in suite if p not in pris]
        if len(libres) < len(noms):
            raise Erreur("PLACE_OCCUPEE", f"{len(noms)} tube(s) à ranger mais {len(libres)} position(s) "
                         "libre(s) à partir de là.")
    else:
        gabarit = inv.g_boite(b.gabarit)
        if gabarit.get("capacite") is not None:
            presents = sum(1 for t in inv.tubes if t.boite == b.id and t.statut in STATUTS_PRESENTS)
            if presents + len(noms) > gabarit["capacite"]:
                raise Erreur("PLACE_OCCUPEE", f"Cette boîte accepte au plus {gabarit['capacite']} tubes ; "
                             f"{presents} y sont déjà rangés.")
        libres = [(None, None)] * len(noms)
    acceptes = types_acceptes_boite(inv, b)
    ident = ident_type_tube(inv, type_tube) if type_tube else (acceptes[0] if acceptes else "TT01")
    if ident not in acceptes:
        raise Erreur("USAGE", f"Le type « {nom_type_tube(inv, ident)} » n'est pas accepté par "
                     f"le gabarit « {inv.g_boite(b.gabarit)['noms'][0]} ».")
    nom_type = nom_type_tube(inv, ident)
    noms_tags, _ = resoudre_tags(inv, tags)
    if exiger_tag and not noms_tags and not (b.tags or (b.heriter_tags and inv.tags_herites_boite(b))):
        raise Erreur("USAGE", "Ajoutez au moins un tag (propriétaire ou projet) : il permet de retrouver le tube.")
    couleurs_tubes, idents = couleurs_bouchons(inv, b, bouchon, noms), nouveaux_ids("TU", (x.id for x in inv.tubes))
    crees = []
    for nom, (ligne, colonne), couleur in zip(noms, libres, couleurs_tubes):
        t = Tube(next(idents), b.id, ligne, colonne, nom, type_echantillon,
                 type_tube=nom_type,
                 tags=list(noms_tags), notes=notes, bouchon=couleur, date_ajout=aujourdhui())
        inv.tubes.append(t)
        crees.append(t)
    b.detaillee = True
    return crees


def coller_tubes(inv, ref_boite, sources, position=None):
    """Copier-coller : range des copies des tubes donnés dans une boîte (la même ou une autre),
    à partir de la position donnée (sinon la première libre). Chaque copie garde le nom, le type,
    les tags, le bouchon, les notes et les variables de son original ; elle naît présente, aujourd'hui."""
    b = trouver_boite(inv, ref_boite)
    originaux = [trouver_tube(inv, ref) for ref in sources]
    if not originaux:
        raise Erreur("USAGE", "Aucun tube à coller.")
    toutes = positions_boite(inv, b)
    if toutes:
        depart = lire_position(inv, b, position) if position else None
        if depart:
            _exiger_position_libre(inv, b, depart)
        suite = toutes[toutes.index(depart):] if depart else toutes
        pris = occupants(inv, {b.id}).get(b.id, {})
        libres = [p for p in suite if p not in pris]
        if len(libres) < len(originaux):
            raise Erreur("PLACE_OCCUPEE", f"{len(originaux)} tube(s) à coller mais {len(libres)} position(s) "
                         "libre(s) à partir de là.")
    else:
        libres = [(None, None)] * len(originaux)
    acceptes, idents = types_acceptes_boite(inv, b), nouveaux_ids("TU", (x.id for x in inv.tubes))
    crees = []
    for source, (ligne, colonne) in zip(originaux, libres):
        type_tube = source.type_tube
        if ident_type_tube(inv, type_tube) not in acceptes:
            type_tube = nom_type_tube(inv, acceptes[0] if acceptes else "TT01")
        t = Tube(next(idents), b.id, ligne, colonne, source.nom,
                 source.type_echantillon, type_tube=type_tube, tags=list(source.tags),
                 heriter_tags=source.heriter_tags, bouchon=source.bouchon, groupe=source.groupe,
                 notes=source.notes, precieux=source.precieux, risque=source.risque, quantite=source.quantite,
                 issu_de=source.issu_de, date_ajout=aujourdhui(),
                 champs={k: deepcopy(v) for k, v in source.champs.items() if k != "date_congelation"},
                 variables_modele=list(source.variables_modele))
        inv.tubes.append(t)
        crees.append(t)
    b.detaillee = True
    return crees


def modifier_tube(inv, ref, nom=None, notes=None, tags=None, statut=None, type_echantillon=None, champs=None,
                  bouchon=None, congele=None, quantite=None, precieux=None, risque=None, cycles=None, issu_de=None,
                  type_tube=None, lien_b414=None, lien_cle=None, heriter_tags=None, code=None, garder_jusqu_au=None):
    t = trouver_tube(inv, ref)
    if garder_jusqu_au is not None:
        from . import garde
        t.garder_jusqu_au = garde.lire_date(garder_jusqu_au)
    if code is not None:
        t.code = code_externe(inv, code, t.id)
    if type_echantillon is not None:
        t.type_echantillon = type_echantillon.strip()
    if type_tube is not None:
        if normaliser(type_tube) != normaliser(t.type_tube):
            ident = ident_type_tube(inv, type_tube)
            b = trouver_boite(inv, t.boite)
            if ident not in types_acceptes_boite(inv, b):
                raise Erreur("USAGE", f"Le type « {nom_type_tube(inv, ident)} » n'est pas accepté par "
                             f"le gabarit « {inv.g_boite(b.gabarit)['noms'][0]} ».")
            t.type_tube = nom_type_tube(inv, ident)
    if heriter_tags is not None:
        t.heriter_tags = _booleen(heriter_tags, "hériter les tags")
    if champs is not None:
        # « Date de congélation » se propose aussi comme variable : c'est la même date, elle n'a qu'une colonne.
        champs = {_cle_variable(inv, t, k): v for k, v in champs.items()}
        saisie = champs.pop("date_congelation", None)
        if saisie is not None and congele is None:
            congele = str(saisie)
        _ecrire_champs(inv, t.champs, champs)
    if bouchon is not None:
        t.bouchon = bouchon.strip()
    if congele is not None:
        c = congele.strip()
        try:
            t.date_congelation = date.fromisoformat(c) if c else None
        except ValueError:
            raise Erreur("USAGE", f"Date de congélation invalide : « {c} » (attendu AAAA-MM-JJ).")
        if t.date_congelation:
            t.champs["date_congelation"] = t.date_congelation.isoformat()
        else:
            t.champs.pop("date_congelation", None)
    if quantite is not None:
        t.quantite = quantite.strip()
    if precieux is not None:
        t.precieux = bool(precieux)
    if risque is not None:
        t.risque = risque.strip() or "aucun"
    if issu_de is not None:
        parent_ref = str(issu_de).strip()
        if not parent_ref:
            t.issu_de = ""
        elif parent_ref != t.issu_de:
            parent = trouver_tube(inv, parent_ref)
            if parent.id == t.id:
                raise Erreur("USAGE", "Un tube ne peut pas être son propre parent.")
            vus = {t.id}
            courant = parent
            while courant:
                if courant.id in vus:
                    raise Erreur("USAGE", "Ce lien créerait une boucle dans la généalogie.")
                vus.add(courant.id)
                courant = next((x for x in inv.tubes if normaliser(x.id) == normaliser(courant.issu_de)), None)
            t.issu_de = parent.id
    if cycles is not None:
        try:
            valeur_cycles = int(str(cycles).strip())
        except (TypeError, ValueError):
            raise Erreur("USAGE", f"Nombre de cycles invalide : « {cycles} ».")
        if valeur_cycles < 0:
            raise Erreur("USAGE", "Le nombre de cycles ne peut pas être négatif.")
        t.cycles = valeur_cycles
    if nom is not None:
        if not nom.strip():
            raise Erreur("USAGE", "Le nom du tube ne peut pas être vide.")
        t.nom = nom.strip()
    if notes is not None:
        t.notes = notes.strip()
    if lien_b414 is not None:
        t.lien_b414 = _lien_http("B414", lien_b414)
    if lien_cle is not None:
        t.lien_cle = _lien_http("CLÉ / Labguru", lien_cle)
    if tags is not None:
        t.tags, _ = resoudre_tags(inv, tags)
    if statut is not None and statut != t.statut:
        if statut not in ("present", "sorti", "epuise", "jete", "perdu", "corbeille"):
            raise Erreur("USAGE", f"Statut inconnu : {statut}.")
        if emprunt_actif(inv, t.id) and statut not in ("present", "sorti"):
            raise Erreur("USAGE", "Ce tube est emprunté. Enregistrez son retour avant de changer son statut.")
        if statut in STATUTS_PRESENTS and t.colonne:
            b = trouver_boite(inv, t.boite)
            _exiger_position_libre(inv, b, (t.ligne, t.colonne), sauf=t)
        if statut == "sorti" and t.statut != "sorti":
            t.cycles = (t.cycles or 0) + 1
        if statut == "present" and t.statut == "sorti":
            emprunt = emprunt_actif(inv, t.id)
            if emprunt:
                emprunt["rendu_le"] = aujourdhui()
        t.statut = statut
    return t


def _cle_variable(inv, tube, nom):
    """Clé d'une variable donnée par sa clé ou par le nom affiché. Une variable sans colonne se perdrait à la relecture, et
    « id » remplacerait l'identifiant du tube : toute autre est refusée."""
    if nom in tube.champs or re.fullmatch(r"personnel_[a-z0-9_]{1,69}", str(nom)):
        return nom
    from . import variables
    connues = variables.bibliotheque(inv)
    if nom in connues or any(c["cle"] == nom for ty in inv.types for c in ty["champs"]):
        return nom
    voulu = variables.normaliser(nom)
    for cle, v in connues.items():
        if voulu and voulu in (variables.normaliser(cle), variables.normaliser(v["libelle"])):
            return cle
    raise Erreur("INTROUVABLE", f"Variable inconnue : « {str(nom)[:60]} ». Créez-la d'abord dans les variables de l'inventaire.")


def _ecrire_champs(inv, porteur, champs):
    """Variables d'un tube : une valeur vide efface la variable."""
    for k, v in champs.items():
        v = str(v if v is not None else "").strip()
        if v:
            if inv.bibliotheque_variables.get(k, {}).get("genre") == "nombre" and not re.fullmatch(
                    r"[+-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)", v):
                raise Erreur("USAGE", f"{k} attend un nombre entier ou décimal.")
            porteur[k] = v
        else:
            porteur.pop(k, None)


def modifier_microtubes(inv, ref, modifications=(), ajouts=()):
    """Petits tubes rangés dans un Falcon : les sortir, les remettre, les corriger, en ajouter ou en retirer.

    modifications : [{microtube: ID ou nom, statut, nom, bouchon, tags, champs, retirer}] ; ajouts : [{nom, bouchon, tags, champs, id}].
    """
    t = trouver_tube(inv, ref)
    fiches = fiches_microtubes(t)
    if ajouts and not fiches and ident_type_tube(inv, t.type_tube) not in ("TT04", "TT05"):
        raise Erreur("USAGE", f"« {t.nom} » n'est pas un Falcon : de petits tubes ne s'y rangent pas.")
    if fiches is None:
        raise Erreur("USAGE", f"La liste des petits tubes de « {t.nom} » est illisible.")

    def ecrire(fiche, m):
        if "nom" in m:
            fiche["nom"] = str(m["nom"] or "").strip()
            if not fiche["nom"]:
                raise Erreur("USAGE", "Le nom du tube ne peut pas être vide.")
        if "bouchon" in m:
            fiche["bouchon"] = str(m["bouchon"] or "").strip()
        if "statut" in m:
            if m["statut"] not in ("present", "sorti"):
                raise Erreur("USAGE", f"Statut inconnu : {m['statut']}.")
            fiche.pop("statut", None)
            if m["statut"] == "sorti":
                fiche["statut"] = "sorti"
        if "tags" in m:
            fiche["tags"], _ = resoudre_tags(inv, m["tags"] if isinstance(m["tags"], list) else str(m["tags"] or "").split(","))
        if isinstance(m.get("champs"), dict):
            fiche["champs"] = dict(fiche["champs"]) if isinstance(fiche.get("champs"), dict) else {}
            _ecrire_champs(inv, fiche["champs"], m["champs"])
        return fiche

    for m in modifications:
        cherche = str(m.get("microtube") or "")
        trouves = [f for f in fiches if f["id"] == cherche] or \
                  [f for f in fiches if cherche and normaliser(f.get("nom")) == normaliser(cherche)]
        if len(trouves) != 1:
            raise Erreur("INTROUVABLE", f"Plusieurs petits tubes portent le nom « {cherche} » dans « {t.nom} »." if trouves
                         else f"Aucun petit tube ne porte le nom « {cherche} » dans « {t.nom} ».")
        if m.get("retirer") is True:
            fiches.remove(trouves[0])
        else:
            ecrire(trouves[0], m)
    pris = {f["id"] for f in fiches}
    for m in ajouts:
        ident = str(m.get("id") or "")
        while not ident or ident in pris:       # tiré du tube et du rang : refait, le geste donne le même
            ident = "m" + hashlib.sha256(f"{t.id}:{len(pris)}:{ident}".encode()).hexdigest()[:8]
        pris.add(ident)
        fiches.append(ecrire(dict(id=ident, bouchon="", champs={}), {**m, "nom": m.get("nom")}))
    if len(fiches) > MAX_MICROTUBES:
        raise Erreur("USAGE", f"Un Falcon contient {MAX_MICROTUBES} petits tubes au plus.")
    if fiches:
        t.champs[CHAMP_MICROTUBES] = json.dumps(fiches, ensure_ascii=False)
    else:
        t.champs.pop(CHAMP_MICROTUBES, None)
    return t


def _lien_http(service, valeur):
    lien = str(valeur or "").strip()
    if not lien:
        return ""
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in lien):
        raise Erreur("USAGE", f"Lien {service} invalide : espaces et caractères de contrôle interdits.")
    try:
        url = urlsplit(lien)
        hote = url.hostname
        _port = url.port  # force la validation du port (plage et syntaxe)
        identifiants = url.username is not None or url.password is not None
    except (ValueError, UnicodeError):
        hote, identifiants = "", False
        url = None
    if not url or url.scheme.lower() not in ("http", "https") or not hote or identifiants:
        raise Erreur("USAGE", f"Lien {service} invalide : indiquez une URL HTTP ou HTTPS sans identifiants.")
    return lien


def deplacer_tube(inv, ref, ref_boite, position=None, retour_emprunt=None):
    """Déplace un tube vers une position (la première libre si non précisée)."""
    t = trouver_tube(inv, ref)
    emprunt = emprunt_actif(inv, t.id)
    if emprunt and emprunt.get("id") != retour_emprunt:
        raise Erreur("USAGE", "Ce tube est emprunté. Enregistrez son retour avant de le déplacer.")
    if t.statut not in STATUTS_PRESENTS:
        raise Erreur("USAGE", "Ce tube n'est plus dans une boîte.")
    b = trouver_boite(inv, ref_boite)
    # Changer de position dans la même boîte ne change pas la compatibilité : le tube y est déjà.
    if t.type_tube and b.id != t.boite:
        try:
            ident = ident_type_tube(inv, t.type_tube)
        except Erreur:
            ident = None  # conserve les anciens types personnalisés lus depuis Excel
        if ident and ident not in types_acceptes_boite(inv, b):
            raise Erreur("USAGE", f"Le type « {t.type_tube} » n'est pas accepté par "
                         f"le gabarit « {inv.g_boite(b.gabarit)['noms'][0]} ».")
    if positions_boite(inv, b):
        if position:
            cible = lire_position(inv, b, position)
            _exiger_position_libre(inv, b, cible, sauf=t)
        else:
            libres = positions_libres(inv, b)
            if not libres:
                raise Erreur("PLACE_OCCUPEE", "Cette boîte est pleine.")
            cible = libres[0]
    else:
        cible = (None, None)
    t.boite, (t.ligne, t.colonne) = b.id, cible
    b.detaillee = True
    return t


def modifier_tubes(inv, modifications):
    """Applique les modifications de la vue tableur : [{tube, champ: valeur…, position?}].

    Les changements de position sont faits ensemble : deux tubes peuvent échanger leurs places.
    """
    simples = ("nom", "notes", "statut", "bouchon", "congele", "quantite", "cycles", "issu_de", "type_tube",
               "lien_b414", "lien_cle", "code", "garder_jusqu_au")
    deplaces = []
    for m in modifications:
        t = trouver_tube(inv, str(m.get("tube") or ""))
        attendu = m.get("attendu")
        if attendu is not None:
            b = trouver_boite(inv, t.boite)
            actuelles = dict(nom=t.nom, boite=t.boite, statut=t.statut, bouchon=t.bouchon or "",
                             position=texte_position(inv, b.gabarit, t.ligne, t.colonne, b))
            if (not isinstance(attendu, dict)
                    or any(actuelles.get(k) != v for k, v in attendu.items() if k != "champs")
                    or not isinstance(attendu.get("champs", {}), dict)
                    or any(t.champs.get(k, "") != v for k, v in attendu.get("champs", {}).items())):
                actuel = {k: actuelles.get(k) for k in attendu if k != "champs"} if isinstance(attendu, dict) else {}
                if isinstance(attendu, dict) and isinstance(attendu.get("champs"), dict):
                    actuel["champs"] = {k: t.champs.get(k, "") for k in attendu["champs"]}
                raise Erreur("SOURCE_MODIFIEE", f"Le tube {t.id} a changé depuis son affichage.",
                             [dict(tube=t.id, actuel=actuel)])
        k = {c: str(m[c]) for c in simples if c in m}
        modifier_tube(inv, t.id, k.get("nom"), k.get("notes"),
                      None if "tags" not in m else [x for x in str(m["tags"]).split(",")],
                      k.get("statut"), None if "type" not in m else str(m["type"]),
                      m.get("champs") if isinstance(m.get("champs"), dict) else None,
                      k.get("bouchon"), k.get("congele"), k.get("quantite"), cycles=k.get("cycles"),
                      issu_de=k.get("issu_de"), type_tube=k.get("type_tube"),
                      lien_b414=k.get("lien_b414"), lien_cle=k.get("lien_cle"), code=k.get("code"),
                      garder_jusqu_au=k.get("garder_jusqu_au"))
        if m.get("position") and str(m["position"]).strip().upper() != texte_position(
                inv, trouver_boite(inv, t.boite).gabarit, t.ligne, t.colonne, trouver_boite(inv, t.boite)):
            if t.statut not in STATUTS_PRESENTS:
                raise Erreur("USAGE", f"{t.id} n'est plus dans sa boîte : sa position ne change pas.")
            b = trouver_boite(inv, t.boite)
            deplaces.append((t, b, lire_position(inv, b, m["position"])))
    cibles = [(b.id, p) for _t, b, p in deplaces]
    if len(set(cibles)) != len(cibles):
        raise Erreur("PLACE_OCCUPEE", "Deux tubes sont envoyés à la même position.")
    bouges = {t.id for t, _b, _p in deplaces}
    for t, b, p in deplaces:
        autre = tube_en(inv, b.id, p)
        if autre and autre.id not in bouges:
            raise Erreur("PLACE_OCCUPEE", f"{texte_position(inv, b.gabarit, *p, b)} est occupée par {autre.id} "
                         f"« {autre.nom} » dans {adresse(inv, b)}.")
    for t, _b, p in deplaces:
        t.ligne, t.colonne = p
    return [m.get("tube") for m in modifications]


# --- Photographie et différences -----------------------------------------------------

CHAMPS_BOITE = ("appareil", "etage", "rack", "tiroir", "place", "contenu", "tags", "couleur", "gabarit",
                "detaillee", "date_entree", "etat", "risque", "remarques", "chemin", "groupes_positions",
                "heriter_tags", "notation_positions", "ordre_remplissage", "sauter_i", "photo_sha256",
                "verifiee_le", "verifiee_par", "constat", "stock_min", "code", "garder_jusqu_au")

TAILLE_MAX_PHOTO = 1_500_000


def valider_photo(photo):
    """Valide une photo JPEG, PNG ou WebP fournie comme data URI."""
    if photo in (None, ""):
        return ""
    if not isinstance(photo, str) or len(photo) > TAILLE_MAX_PHOTO * 4 // 3 + 128:
        raise Erreur("USAGE", "La photo doit faire 1,5 Mo ou moins.")
    correspondance = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/]*={0,2})", photo)
    if not correspondance:
        raise Erreur("USAGE", "Choisissez une image JPEG, PNG ou WebP valide.")
    mime, contenu = correspondance.groups()
    try:
        brut = base64.b64decode(contenu, validate=True)
    except (binascii.Error, ValueError):
        raise Erreur("USAGE", "Le fichier image ne peut pas être lu.")
    signatures = {
        "jpeg": brut.startswith(b"\xff\xd8\xff"),
        "png": brut.startswith(b"\x89PNG\r\n\x1a\n"),
        "webp": len(brut) >= 12 and brut[:4] == b"RIFF" and brut[8:12] == b"WEBP",
    }
    if len(brut) > TAILLE_MAX_PHOTO:
        raise Erreur("USAGE", "La photo doit faire 1,5 Mo ou moins.")
    if not brut or not signatures[mime]:
        raise Erreur("USAGE", "Le contenu du fichier ne correspond pas à son format image.")
    return photo


def empreinte_photo(photo):
    return hashlib.sha256(photo.encode("ascii")).hexdigest() if photo else ""


def modifier_photo_boite(inv, ref, photo):
    b = trouver_boite(inv, ref)
    if photo is None:
        raise Erreur("USAGE", "Fournissez une image ou une valeur vide pour retirer la photo.")
    b.photo = valider_photo(photo)
    b.photo_sha256 = empreinte_photo(b.photo)
    return b


def photo_boite(inv, b):
    d = {k: getattr(b, k) for k in CHAMPS_BOITE}
    d["photo_sha256"] = b.photo_sha256 or empreinte_photo(b.photo)
    d["tags"] = list(b.tags)
    d["chemin"] = tuple(b.chemin)
    d["groupes_positions"] = [{**g, "positions": list(g.get("positions", []))} for g in b.groupes_positions]
    for k in ("date_entree", "verifiee_le", "garder_jusqu_au"):
        d[k] = getattr(b, k).isoformat() if isinstance(getattr(b, k), date) else getattr(b, k)
    d["id"] = b.id
    d["adresse"] = adresse(inv, b)
    return d


def boite_depuis_photo(p):
    d = {k: p.get(k) for k in CHAMPS_BOITE}
    d["photo"] = ""
    if d.get("heriter_tags") is None:
        d["heriter_tags"] = True
    d["notation_positions"] = d.get("notation_positions") or ""
    d["ordre_remplissage"] = d.get("ordre_remplissage") or ""
    d["tags"] = list(d["tags"] or [])
    d["couleur"] = d.get("couleur") or ""
    d["chemin"] = tuple(d["chemin"] or ())
    d["groupes_positions"] = [{**g, "positions": list(g.get("positions", []))}
                               for g in d["groupes_positions"] or []]
    for k in ("date_entree", "verifiee_le", "garder_jusqu_au"):
        if d[k]:
            try:
                d[k] = date.fromisoformat(d[k])
            except ValueError:
                pass
    for k in ("verifiee_par", "constat", "code"):
        d[k] = d[k] or ""
    return Boite(p["id"], **d)


MAX_MICROTUBES = 200
CHAMPS_TUBE = ("adresse", "statut", "nom", "notes", "tags", "heriter_tags", "type", "bouchon", "congele", "quantite",
               "type_tube", "cycles", "precieux", "risque", "issu_de", "provenance", "lien", "lien_b414",
               "lien_cle", "champs", "microtubes", "variables_modele", "code", "garder_jusqu_au")


def photo(inv):
    """État comparable de l'inventaire (boîtes, tubes, tags, configuration)."""
    with inv.fige():
        return _photo(inv)


def _photo(inv):
    boites = {b.id: photo_boite(inv, b) for b in inv.boites}
    regles = {b.id: regles_position(inv, b) for b in inv.boites}
    tubes = {}
    for t in inv.tubes:
        b = boites.get(t.boite)
        pos = texte_position(inv, b["gabarit"], t.ligne, t.colonne, regles=regles[t.boite]) if b else ""
        adr = (b["adresse"] + (f":{pos}" if pos else "")) if b else ""
        congele = t.date_congelation.isoformat() if isinstance(t.date_congelation, date) else (t.date_congelation or "")
        tubes[t.id] = dict(adresse=adr, statut=t.statut, nom=t.nom, boite=t.boite, position=pos,
                           notes=t.notes, tags=list(t.tags), heriter_tags=t.heriter_tags,
                           type=t.type_echantillon, type_tube=t.type_tube,
                           bouchon=t.bouchon,
                           congele=congele, quantite=t.quantite, cycles=t.cycles or 0,
                           precieux=bool(t.precieux), risque=t.risque,
                           issu_de=t.issu_de, provenance=t.provenance, lien=t.lien,
                           lien_b414=t.lien_b414, lien_cle=t.lien_cle,
                           champs=", ".join(f"{k}={v}" for k, v in sorted(t.champs.items()) if k != CHAMP_MICROTUBES),
                           microtubes=t.champs.get(CHAMP_MICROTUBES) or "",
                           variables_modele=list(t.variables_modele), code=t.code,
                           garder_jusqu_au=t.garder_jusqu_au.isoformat() if isinstance(t.garder_jusqu_au, date) else t.garder_jusqu_au or "")
    emprunts = {e["id"]: {k: e.get(k) for k in ("objet", "nom", "emprunteur", "sorti_le", "retour_prevu",
                                                     "rendu_le", "remarques", "adresse_origine",
                                                     "boite_origine", "position_origine")}
                for e in inv.emprunts}
    entretiens = {e["id"]: {k: v.isoformat() if isinstance(v, date) else v or "" for k, v in e.items() if k not in ("id", "nom")}
                  for e in inv.entretiens}
    from . import objets_poses
    return dict(boites=boites, tubes=tubes, objets_poses=objets_poses.photo(inv), emprunts=emprunts, entretiens=entretiens,
                tags=[t.nom for t in inv.tags], config=photo_config(inv))


def _reglages_champ(c):
    """Tout ce qui se règle sur une variable, hors son nom : un seul de ces changements doit suffire à enregistrer."""
    details = [c.get("unite"), c.get("choix"), "obligatoire" if c.get("obligatoire") else "",
               f"défaut {c['defaut']}" if c.get("defaut") else "", c.get("aide")]
    return f"{c['libelle']} : " + ", ".join(str(x) for x in [c.get("genre"), *details] if x)


def photo_config(inv):
    """Configuration comparable : {section: {objet: {champ: valeur}}}."""
    res = dict(inventaire=dict(nom=inv.nom, notation_positions=inv.notation_positions,
                              ordre_remplissage=inv.ordre_remplissage, sauter_i=inv.sauter_i,
                              vues_colonnes_boites=deepcopy(inv.vues_colonnes_boites),
                              bibliotheque_variables=deepcopy(inv.bibliotheque_variables),
                              variables_fusionnees=list(inv.variables_fusionnees),
                              modeles_tubes=deepcopy(inv.modeles_tubes), liens_fournisseurs=dict(inv.liens_fournisseurs),
                              catalogue_objets=deepcopy(inv.catalogue_objets)),
               appareils={}, structure={}, tags={}, types={}, gabarits={}, categories={}, glossaire={}, palettes={})
    for a in inv.appareils:
        res["appareils"][a.id] = dict(nom=a.nom, type=a.type, temperature=a.temperature, piece=a.piece,
                                      libelles_niveaux=list(a.libelles_niveaux),
                                      hierarchie_libre=a.hierarchie_libre,
                                      tags=list(a.tags), heriter_tags=a.heriter_tags,
                                      notation_positions=a.notation_positions,
                                      ordre_remplissage=a.ordre_remplissage, sauter_i=a.sauter_i,
                                      gabarit_boite=a.gabarit_boite,
                                      **({"colonnes_tiroirs": a.colonnes_tiroirs} if a.colonnes_tiroirs > 1 else {}),
                                      **({"facade_tiroirs": a.facade_tiroirs} if a.facade_tiroirs else {}),
                                      marque=a.marque, modele=a.modele, numero_serie=a.numero_serie,
                                      numero_inventaire=a.numero_inventaire,
                                      photo_sha256=a.photo_sha256 or empreinte_photo(a.photo),
                                      date_achat=a.date_achat.isoformat() if isinstance(a.date_achat, date) else "",
                                      contrat_maintenance=a.contrat_maintenance,
                                      dernier_degivrage=a.dernier_degivrage.isoformat()
                                      if isinstance(a.dernier_degivrage, date) else "",
                                      prochaine_maintenance=a.prochaine_maintenance.isoformat()
                                      if isinstance(a.prochaine_maintenance, date) else "",
                                      contact_alarme=a.contact_alarme, emplacement_cle=a.emplacement_cle,
                                      consigne_panne=a.consigne_panne,
                                      **({"allure": a.allure} if a.allure else {}), ordre=a.ordre,
                                      rythmes_entretien=a.rythmes_entretien, decor_porte=a.decor_porte,
                                      dimensions=" × ".join("" if v is None else f"{v:g}" for v in a.dimensions)
                                      if any(v is not None for v in a.dimensions) else "")
    for e in inv.etages:
        res["structure"][e.id] = dict(objet="étage", appareil=e.appareil, numero=e.numero, capacite=e.capacite,
                                      disposition=e.disposition, tags=list(e.tags), heriter_tags=e.heriter_tags,
                                      nom=e.nom, remarques=e.remarques, colonnes_plateau=e.colonnes_plateau,
                                      rangees_plateau=e.rangees_plateau, hauteur_utile=e.hauteur_utile,
                                      **({"taille_carreau_cm": e.taille_carreau_cm} if e.taille_carreau_cm else {}))
    for r in inv.racks:
        res["structure"][r.id] = dict(objet="rack", appareil=r.appareil, etage=r.etage, position=r.position,
                                      nom=r.nom, gabarit=r.gabarit, tags=list(r.tags),
                                      heriter_tags=r.heriter_tags, couleur=r.couleur, remarques=r.remarques)
    for t in inv.tiroirs:
        res["structure"][t.id] = dict(objet="tiroir", parent=t.parent, numero=t.numero, places=t.places,
                                      tags=list(t.tags), heriter_tags=t.heriter_tags, nom=t.nom, remarques=t.remarques,
                                      disposition=t.disposition, hauteur_utile=t.hauteur_utile)
    for c in inv.contenants:
        res["structure"][c.id] = dict(objet="contenant", appareil=c.appareil, parent=c.parent,
                                      numero=c.numero, capacite=c.capacite, tags=list(c.tags),
                                      heriter_tags=c.heriter_tags,
                                      remarques=c.remarques)
    for t in inv.tags:
        res["tags"][t.id or t.nom] = dict(nom=t.nom, categorie=t.categorie, couleur=t.couleur,
                                          synonymes=t.synonymes, description=t.description, etat=t.etat)
    for ty in inv.types:
        res["types"][ty["nom"]] = dict(champs=", ".join(
            f"{c['libelle']}{'' if c['visible'] else ' (masqué)'}" for c in ty["champs"]),
            reglages=" ; ".join(_reglages_champ(c) for c in ty["champs"]),
            seuil_cycles=ty.get("seuil_cycles"), garde_mois=ty.get("garde_mois"))
    for g in inv.gabarits_racks.values():
        res["gabarits"][g["id"]] = dict(nom=g["nom"], tiroirs=g["tiroirs"], places=g["places"],
                                         largeur=g.get("largeur"), hauteur=g.get("hauteur"),
                                         profondeur=g.get("profondeur"),
                                         hauteur_boite_max=g.get("hauteur_boite_max"))
        # Absent des anciens inventaires : n'y figure que s'il diffère du rack à tiroirs d'origine.
        if g.get("genre", "tiroirs") != "tiroirs":
            res["gabarits"][g["id"]]["genre"] = g["genre"]
    for g in inv.gabarits_boites.values():
        res["gabarits"][g["id"]] = dict(nom=" / ".join(g.get("noms", ())), genre=g.get("genre"),
                                         lignes=g.get("lignes"), colonnes=g.get("colonnes"),
                                         capacite=g.get("capacite"), types=list(g.get("types", [])),
                                         hauteur=g.get("hauteur"))
    for c in inv.categories:
        res["categories"][c["nom"]] = dict(icone=c["icone"], un_seul=c["un_seul"], obligatoire=c["obligatoire"],
                                           description=c.get("description") or "")
    for g in inv.glossaire:
        res["glossaire"][g["id"]] = dict(groupe=g["groupe"], termes=g["termes"],
                                           actif=bool(g["actif"]), fourni=bool(g["fourni"]))
    for nom, couleurs in (inv.palettes or catalogue.PALETTES).items():
        res["palettes"][nom] = dict(nom=nom, couleurs=[dict(fr=c[0], en=c[1], code=c[2]) for c in couleurs])
    return res


def _texte(v):
    if isinstance(v, list):
        if all(isinstance(x, str) for x in v):
            return ", ".join(v)
        return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if isinstance(v, bool):
        return "oui" if v else "non"
    return "" if v is None else str(v)


def _differences_microtubes(avant, apres):
    """Ce qui a changé dans un Falcon, tube par tube, en clair : (champ, avant, après)."""
    if avant == apres:
        return
    a, b = ({m.id: m for m in microtubes(SimpleNamespace(champs={CHAMP_MICROTUBES: x}))} for x in (avant, apres))
    for i in [*a, *(i for i in b if i not in a)]:
        x, y = a.get(i), b.get(i)
        if x is None or y is None:
            yield ("petit tube ajouté", None, y.nom) if y else ("petit tube retiré", x.nom, None)
            continue
        for k in ("nom", "statut", "bouchon", "tags", "champs"):
            if getattr(x, k) != getattr(y, k):
                yield (k if k == "nom" else f"{k} · {y.nom}", getattr(x, k), getattr(y, k))


def differences(avant, apres):
    """Liste des effets (objet, adresse, champ, avant, apres) entre deux photos."""
    effets = []

    def effet(objet, adr, champ, a, b):
        effets.append(dict(objet=objet, adresse=adr, champ=champ, avant=_texte(a), apres=_texte(b)))

    for nom in apres["tags"]:
        if nom not in avant["tags"]:
            effet(nom, "", "tag créé", None, nom)
    a, b = avant["boites"], apres["boites"]
    for i, x in b.items():
        if i not in a:
            effet(i, x["adresse"], "création", None, x["contenu"])
            if x["tags"]:
                effet(i, x["adresse"], "tags", None, x["tags"])
            continue
        y = a[i]
        if y == x:
            continue
        if y["adresse"] != x["adresse"]:
            effet(i, x["adresse"], "adresse", y["adresse"], x["adresse"])
        for k in ("contenu", "tags", "couleur", "gabarit", "groupes_positions", "detaillee", "date_entree", "etat", "risque", "remarques",
                  "heriter_tags", "notation_positions", "ordre_remplissage", "sauter_i", "verifiee_le", "constat", "stock_min", "code",
                  "garder_jusqu_au"):
            if _texte(y.get(k)) != _texte(x.get(k)):
                effet(i, x["adresse"], k, y.get(k), x.get(k))
        # Le contrôle nomme déjà son auteur ; il ne se note à part que si quelqu'un d'autre a revu la boîte le même jour.
        if _texte(y.get("verifiee_par")) != _texte(x.get("verifiee_par")) and all(
                _texte(y.get(k)) == _texte(x.get(k)) for k in ("verifiee_le", "constat")):
            effet(i, x["adresse"], "verifiee_par", y.get("verifiee_par"), x.get("verifiee_par"))
        if y.get("photo_sha256") != x.get("photo_sha256"):
            effet(i, x["adresse"], "Photo du couvercle", "présente" if y.get("photo_sha256") else "absente",
                  "présente" if x.get("photo_sha256") else "absente")
    for i, y in a.items():
        if i not in b:
            effet(i, y["adresse"], "retrait", y["contenu"], None)
    for i, x in apres.get("emprunts", {}).items():
        y = avant.get("emprunts", {}).get(i)
        if y is None:
            effet(i, x.get("objet"), "emprunt créé", None, x.get("emprunteur"))
            continue
        for k, valeur in x.items():
            if _texte(y.get(k)) != _texte(valeur):
                effet(i, x.get("objet"), f"emprunt : {k}", y.get(k), valeur)
    for i, y in avant.get("emprunts", {}).items():
        if i not in apres.get("emprunts", {}):
            effet(i, y.get("objet"), "emprunt retiré", y.get("emprunteur"), None)
    carnet, carnet_avant = apres.get("entretiens", {}), avant.get("entretiens", {})
    genres = {k: v[0] for k, v in schema.LISTES["entretien"].items()}
    for i, x in carnet.items():
        y = carnet_avant.get(i)
        if y is None:
            effet(i, x["appareil"], "entretien noté", None, genres.get(x["genre"], x["genre"]))
            continue
        for k, valeur in x.items():
            if _texte(y.get(k)) != _texte(valeur):
                effet(i, x["appareil"], f"entretien : {k}", genres.get(y.get(k), y.get(k)) if k == "genre" else y.get(k),
                      genres.get(valeur, valeur) if k == "genre" else valeur)
    for i, y in carnet_avant.items():
        if i not in carnet:
            effet(i, y["appareil"], "entretien retiré", genres.get(y["genre"], y["genre"]), None)
    for i, x in apres["tubes"].items():
        y = avant["tubes"].get(i)
        if not y:
            effet(i, x["adresse"], "nouveau tube", None, x["nom"])
            continue
        if y == x:
            continue
        for k in CHAMPS_TUBE:
            if k == "microtubes":
                for effet_ in _differences_microtubes(y.get(k), x.get(k)):
                    effet(i, x["adresse"] or y["adresse"], *effet_)
            elif y.get(k) != x.get(k) and not (k == "adresse" and not x[k]):
                effet(i, x["adresse"] or y["adresse"], k, y.get(k), x.get(k))
    for i, y in avant["tubes"].items():
        if i not in apres["tubes"]:
            effet(i, y["adresse"], "retrait tube", y["nom"], None)
    for i, x in apres.get("objets_poses", {}).items():
        y = avant.get("objets_poses", {}).get(i)
        if not y:
            effet(i, f"{x['appareil']} · {x['plateau']}", "objet posé créé", None, x["nom"])
        else:
            for k, v in x.items():
                if y.get(k) != v:
                    effet(i, f"{x['appareil']} · {x['plateau']}", f"objet posé : {k}", y.get(k), v)
    for i, y in avant.get("objets_poses", {}).items():
        if i not in apres.get("objets_poses", {}):
            effet(i, "", "objet posé retiré", y["nom"], None)
    ca, cb = avant.get("config"), apres.get("config")
    if ca and cb:
        for section, objets in cb.items():
            anciens = ca.get(section, {})
            if section == "inventaire":
                for champ, valeur in objets.items():
                    if _texte(anciens.get(champ)) != _texte(valeur):
                        effet(section, "", f"{section} : {champ}", anciens.get(champ), valeur)
                continue
            for i, x in objets.items():
                y = anciens.get(i)
                if y is None:
                    if section != "tags":  # déjà signalé par « tag créé »
                        effet(i, "", f"{section} : création", None, x.get("nom") or i)
                    continue
                for k, v in x.items():
                    if _texte(y.get(k)) != _texte(v):
                        if section == "appareils" and k == "photo_sha256":
                            effet(i, "", "Photo de l'appareil",
                                  "présente" if y.get(k) else "absente", "présente" if v else "absente")
                        else:
                            effet(i, "", f"{section} : {k}", y.get(k), v)
            for i, y in anciens.items():
                if i not in objets:
                    effet(i, "", f"{section} : retrait", y.get("nom") or i, None)
    return effets


def _palettes_a_jour(avant, apres):
    """Les palettes d'une ancienne référence, avec les teintes d'usine d'aujourd'hui : une palette fournie
    apparue depuis, ou une teinte de bouchon d'usine rafraîchie, n'est pas une saisie faite dans Excel."""
    usine = {nom: dict(nom=nom, couleurs=[dict(fr=c[0], en=c[1], code=c[2]) for c in couleurs])
             for nom, couleurs in catalogue.PALETTES.items()}
    res = dict(avant)
    for nom, palette in usine.items():
        if nom not in res and apres.get(nom) == palette:
            res[nom] = palette
    actuels = {c[0]: c[2] for c in catalogue.PALETTES["Bouchons"]}
    if isinstance(res.get("Bouchons"), dict):
        res["Bouchons"] = {**res["Bouchons"], "couleurs": [
            {**c, "code": actuels[c["fr"]]} if c.get("fr") in catalogue.ANCIENS_BOUCHONS
            and str(c.get("code")).upper() == catalogue.ANCIENS_BOUCHONS[c["fr"]] else c
            for c in res["Bouchons"].get("couleurs") or []]}
    return res


# Champs suivis depuis la version 0.5 : absents d'une référence plus ancienne, ils ne disent rien d'une saisie dans Excel.
CHAMPS_APPARUS = {"appareils": {"ordre", "rythmes_entretien", "decor_porte"}, "types": {"reglages", "garde_mois"}, "categories": {"description"}, "structure": {"nom", "remarques", "colonnes_plateau", "rangees_plateau",
                                                         "disposition", "hauteur_utile"}}


def differences_configuration(avant, apres):
    """Compare deux snapshots de configuration avec le même format d'effet/journal."""
    vide = dict(boites={}, tubes={}, emprunts={}, tags=[], config={})
    # Une référence écrite par une version antérieure ne connaît pas encore tous les réglages (nom du labo,
    # liens des fournisseurs…) : ce n'est pas une saisie faite dans Excel.
    if isinstance(avant, dict) and isinstance(apres, dict) and avant.get("inventaire") and apres.get("inventaire"):
        apres = {**apres, "inventaire": {k: v for k, v in apres["inventaire"].items() if k in avant["inventaire"]}}
    if isinstance(avant, dict) and avant.get("palettes") and isinstance(apres, dict):
        avant = {**avant, "palettes": _palettes_a_jour(avant["palettes"], apres.get("palettes") or {})}
    for section, champs in CHAMPS_APPARUS.items():
        connus = (avant or {}).get(section) or {}
        if isinstance(apres, dict) and section in apres:
            apres = {**apres, section: {i: {k: v for k, v in x.items() if k not in champs or i not in connus or k in connus[i]}
                                        for i, x in apres[section].items()}}
    ancien = {**vide, "config": avant}
    nouveau = {**vide, "config": apres}
    return differences(ancien, nouveau)
