"""Déplacer ou échanger un rack, un tiroir, un étage ou un canister avec tout ce qu'il contient ; ranger les appareils.

Chaque pièce garde son identité, ses tags, son nom et ses boîtes : seules les adresses changent. Une arrivée déjà
occupée est toujours un échange, jamais un écrasement.
"""
import re

from modeles.generateur.modele import ecrire_facade, rangees_tiroirs

from . import metier, structure
from .erreurs import Erreur
from .lecture import normaliser


def _famille(app):
    """Ce qui passe d'un appareil à l'autre : cannes d'azote, bacs de réfrigérateur ou racks."""
    return "azote" if app.type == "azote" else "frigo" if app.allure in ("frigo", "combine") else app.type


def _verifier(inv, boites):
    """Refuse l'échange si une boîte ne tient pas en hauteur à sa nouvelle place."""
    for b in boites:
        metier.verifier_hauteur_boite(inv, inv.appareil(b.appareil), metier.cle_place(b), b.gabarit)


def _coordonnees(inv, ref, niveaux, exemple):
    """« M80-2-3 » → (appareil, 2, 3)."""
    n = normaliser(ref)
    for app in sorted(inv.appareils, key=lambda a: -len(a.nom)):
        m = re.fullmatch(re.escape(normaliser(app.nom)) + r"((?:-\d+)+)", n)
        nombres = [int(x) for x in m[1].split("-")[1:]] if m else []
        if len(nombres) in niveaux:
            return (app, *nombres)
    raise Erreur("INTROUVABLE", f"Emplacement « {ref} » inconnu ({exemple}).")


# --- Racks ------------------------------------------------------------------------------------

def deplacer_rack(inv, ref, vers):
    """Pose un rack et son contenu à la place `vers` (ID d'un rack ou APPAREIL-étage-position), en échangeant s'il y en a un."""
    rack = structure.trouver_rack(inv, ref)
    autre = next((r for r in inv.racks if r.id == vers), None)
    app, etage, position = ((inv.appareil(autre.appareil), autre.etage, autre.position) if autre
                            else _coordonnees(inv, vers, (2,), "APPAREIL-étage-position"))
    source = inv.appareil(rack.appareil)
    ici = (source.id, rack.etage, rack.position)
    if ici == (app.id, etage, position):
        raise Erreur("USAGE", "Ce rack est déjà à cette place.")
    e = next((e for e in inv.etages if (e.appareil, e.numero) == (app.id, etage)), None)
    if not e or e.disposition != "racks" or not 1 <= position <= max(
            [e.capacite or 1] + [r.position for r in inv.racks if (r.appareil, r.etage) == (app.id, etage)]):
        raise Erreur("INTROUVABLE", f"Emplacement « {vers} » inconnu (APPAREIL-étage-position).")
    autre = next((r for r in inv.racks if (r.appareil, r.etage, r.position) == (app.id, etage, position)), None)
    if _famille(app) != _famille(source):
        raise Erreur("USAGE", f"Ce qui va dans {source.nom} ne se range pas dans {app.nom} : ce sont deux sortes d'appareils.")
    if _famille(app) == "frigo" and (not autre or autre.gabarit != rack.gabarit):
        raise Erreur("USAGE", "Ces deux tiroirs n'ont pas la même taille.")
    contenus = [(r, [b for b in inv.boites if (b.appareil, b.etage, b.rack) == (r.appareil, r.etage, r.position)])
                for r in (rack, autre) if r]
    for (r, boites), (a, n, p) in zip(contenus, ((app, etage, position), (source, *ici[1:]))):
        defaut = structure.nom_rack(inv, inv.appareil(r.appareil), inv.g_rack(r.gabarit), r.position)
        if normaliser(r.nom) == normaliser(defaut):     # « Rack 2 » posé en 3 s'appelle « Rack 3 »
            r.nom = structure.nom_rack(inv, a, inv.g_rack(r.gabarit), p)
        r.appareil, r.etage, r.position = a.id, n, p
        for t in inv.tiroirs:
            if t.parent == r.id:
                t.appareil = a.id
        for b in boites:
            b.appareil, b.etage, b.rack = a.id, n, p
    if app is not source:
        _verifier(inv, [b for _r, boites in contenus for b in boites])
    return rack


# --- Étages et canisters ----------------------------------------------------------------------

def _etage(inv, ref):
    e = next((e for e in inv.etages if e.id == ref), None)
    if not e:
        app, numero = _coordonnees(inv, ref, (1,), "APPAREIL-étage")
        e = next((e for e in inv.etages if (e.appareil, e.numero) == (app.id, numero)), None)
    if not e:
        raise Erreur("INTROUVABLE", f"Emplacement « {ref} » inconnu (APPAREIL-étage).")
    return e


def echanger_etages(inv, ref, avec):
    """Échange deux étages d'un appareil, ou deux canisters (même de deux cuves), avec tout ce qu'ils portent."""
    a, b = _etage(inv, ref), _etage(inv, avec)
    if a is b:
        raise Erreur("USAGE", "Choisissez deux emplacements différents.")
    app_a, app_b = inv.appareil(a.appareil), inv.appareil(b.appareil)
    if app_a is not app_b and not app_a.type == app_b.type == "azote":
        raise Erreur("USAGE", "Deux étages s'échangent dans le même appareil ; seuls les canisters passent d'une cuve à l'autre.")
    if app_a.allure == "paillasse" and 1 in (a.numero, b.numero):
        raise Erreur("USAGE", "Le plan de travail d'une paillasse ne se déplace pas.")
    ici, la = (a.appareil, a.numero), (b.appareil, b.numero)
    vers = {ici: la, la: ici}
    for genre, champ in (("racks", "etage"), ("boites", "etage"), ("objets_poses", "plateau")):
        for o in getattr(inv, genre):
            cible = vers.get((o.appareil, getattr(o, champ)))
            if cible:
                o.appareil = cible[0]
                setattr(o, champ, cible[1])
    hotes = {r.id: r.appareil for r in inv.racks}
    for t in inv.tiroirs:
        t.appareil = hotes.get(t.parent, t.appareil)
    (a.appareil, a.numero), (b.appareil, b.numero) = la, ici
    return a


# --- Tiroirs ----------------------------------------------------------------------------------

def _tiroir(inv, ref):
    t = next((t for t in inv.tiroirs if t.id == ref), None)
    if t:
        return t
    app, *nombres = _coordonnees(inv, ref, (1, 3), "APPAREIL-tiroir ou APPAREIL-étage-rack-tiroir")
    parent = app.id
    if len(nombres) == 3:
        rack = next((r for r in inv.racks if (r.appareil, r.etage, r.position) == (app.id, *nombres[:2])), None)
        parent = rack.id if rack else None
    t = next((t for t in inv.tiroirs if (t.parent, t.numero) == (parent, nombres[-1])), None)
    if not t:
        raise Erreur("INTROUVABLE", f"Tiroir « {ref} » introuvable.")
    return t


def _facade(inv, app):
    """La façade telle que dessinée : [[[tiroir, largeur, couches]]], de haut en bas."""
    return [[list(x) for x in r] for r in rangees_tiroirs(app, inv.tiroirs_de(app.id))]


def _contenu_tiroir(inv, t):
    """Boîtes d'un tiroir et objets posés sur une étagère de façade."""
    rack = next((r for r in inv.racks if r.id == t.parent), None)
    if rack:
        return [b for b in inv.boites if (b.appareil, b.etage, b.rack, b.tiroir) == (rack.appareil, rack.etage, rack.position, t.numero)], []
    return ([b for b in inv.boites if (b.appareil, b.tiroir) == (t.appareil, t.numero)],
            [o for o in inv.objets_poses if (o.appareil, o.plateau) == (t.appareil, t.numero)])


def _ranger_dans(inv, t, parent, appareil, numero, contenu):
    """Le tiroir et son contenu prennent la place `numero` de `parent`."""
    t.parent, t.appareil, t.numero = parent, appareil, numero
    rack = next((r for r in inv.racks if r.id == parent), None)
    boites, objets = contenu
    for b in boites:
        b.appareil, b.tiroir = appareil, numero
        b.etage, b.rack = (rack.etage, rack.position) if rack else (None, None)
    for o in objets:
        o.appareil, o.plateau = appareil, numero


def echanger_tiroirs(inv, ref, avec):
    """Échange deux tiroirs (ou étagères de façade) avec leur nom, leurs tags et ce qu'ils contiennent."""
    a, b = _tiroir(inv, ref), _tiroir(inv, avec)
    if a is b:
        raise Erreur("USAGE", "Choisissez deux tiroirs différents.")
    app_a, app_b = inv.appareil(a.appareil), inv.appareil(b.appareil)
    facades = [t.parent == app.id for t, app in ((a, app_a), (b, app_b))]
    if facades[0] != facades[1] or _famille(app_a) != _famille(app_b):
        raise Erreur("USAGE", "Un tiroir s'échange avec un tiroir de la même sorte.")
    if not facades[0]:
        if a.places != b.places:
            raise Erreur("USAGE", "Ces deux tiroirs n'ont pas la même taille.")
        contenus = [_contenu_tiroir(inv, t) for t in (a, b)]
        ici, la = [(t.parent, t.appareil, t.numero) for t in (a, b)]
        _ranger_dans(inv, a, *la, contenus[0])
        _ranger_dans(inv, b, *ici, contenus[1])
        _verifier(inv, [x for boites, _o in contenus for x in boites])
        return a
    dessins = {app.id: _facade(inv, app) for app in (app_a, app_b)}
    fa, fb = dessins[app_a.id], dessins[app_b.id]
    (ia, ja), (ib, jb) = [next((i, j) for i, r in enumerate(f) for j, x in enumerate(r) if x[0] is t) for f, t in ((fa, a), (fb, b))]
    contenus = {t.id: _contenu_tiroir(inv, t) for f in dessins.values() for r in f for t, _l, _c in r}
    if fa[ia][ja][1] == fb[ib][jb][1] or (fa is fb and ia == ib):
        # Même largeur, ou voisins d'une même rangée : ils changent de place un pour un.
        numeros = {ident: [[x[0].numero for x in r] for r in f] for ident, f in dessins.items()}
        fa[ia][ja], fb[ib][jb] = fb[ib][jb], fa[ia][ja]
    elif fa is fb:
        # Largeurs différentes : ce sont les deux rangées entières qui changent de place, et tout ce qui est
        # entre elles se renumérote du bas vers le haut.
        haut, bas = sorted((ia, ib))
        libres = sorted(x[0].numero for r in fa[haut:bas + 1] for x in r)
        numeros = {app_a.id: [[x[0].numero for x in r] for r in fa]}
        fa[ia], fa[ib] = fa[ib], fa[ia]
        for i in range(bas, haut - 1, -1):
            numeros[app_a.id][i], libres = libres[:len(fa[i])], libres[len(fa[i]):]
    else:
        raise Erreur("USAGE", "Ces deux tiroirs n'ont pas la même taille.")
    for app in {app_a.id: app_a, app_b.id: app_b}.values():
        rangees = []
        for r, ns in zip(dessins[app.id], numeros[app.id]):
            for (t, _l, _c), n in zip(r, ns):
                _ranger_dans(inv, t, app.id, app.id, n, contenus[t.id])
            rangees.append([(n, l, c) for (_t, l, c), n in zip(r, ns)])
        app.facade_tiroirs = ecrire_facade(rangees)
        app.colonnes_tiroirs = max(len(r) for r in rangees)
    _verifier(inv, [x for boites, _o in contenus.values() for x in boites])
    return a


# --- Ordre des appareils ----------------------------------------------------------------------

def ordonner_appareils(inv, ordre):
    """Range les appareils donnés dans cet ordre ; les autres (autres salles) ne bougent pas."""
    voulus = [structure.trouver_appareil(inv, x) for x in ordre or []]
    if len(voulus) < 2 or len({a.id for a in voulus}) != len(voulus):
        raise Erreur("USAGE", "Donnez au moins deux appareils, chacun une seule fois.")
    ids = {a.id for a in voulus}
    suite = iter(voulus)
    inv.appareils[:] = [next(suite) if a.id in ids else a for a in inv.appareils]
    for i, a in enumerate(inv.appareils, start=1):
        a.ordre = i
    return voulus[0]
