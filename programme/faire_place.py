"""Faire de la place : les boîtes vides à retirer, et les boîtes peu remplies à réunir.

Deux boîtes ne se réunissent que si elles vont vraiment ensemble : même appareil, mêmes propriétaires, même risque,
même fin de garde, tubes acceptés par la boîte d'arrivée, et un point commun (projet, nom ou type d'échantillon).
Le calcul ne change rien ; `regrouper` enregistre ce qui a été fait devant l'appareil.
"""

import re
from collections import Counter, defaultdict

from . import groupes_positions, metier
from .erreurs import Erreur
from .lecture import normaliser

SEUIL = 50                # % de remplissage au-delà duquel une boîte n'est plus « peu remplie »
PLAQUES = {"GB06", "GB19", "GB20", "GB21", "GB22", "GB23", "GB24", "GB25"}       # un puits ne se déplace pas
COULEURS = ("#4F46E5", "#0E9F6E", "#D97706", "#DB2777", "#0891B2", "#7C3AED", "#65A30D", "#DC2626")


def _racine(nom):
    """« Foie souris 12 » et « Foie souris 3 » vont ensemble."""
    return re.sub(r"[\s\d_./#()-]+$", "", normaliser(nom))


class _Boites:
    """Ce qu'il faut savoir de chaque boîte pour les comparer, lu une seule fois."""

    def __init__(self, inv):
        self.inv = inv
        self.personnes = {t.nom for t in inv.tags if normaliser(t.categorie) in ("personne", "person")}
        self.prets = {normaliser(e.get("objet")) for e in inv.emprunts if not e.get("rendu_le")}
        self.tubes = defaultdict(list)
        for t in inv.tubes:
            if t.statut in metier.STATUTS_PRESENTS:
                self.tubes[t.boite].append(t)
        self._types = {}

    def pretee(self, x):
        return normaliser(x.id) in self.prets

    def fiche(self, b):
        inv, tubes = self.inv, self.tubes[b.id]
        tags = {*b.tags, *inv.tags_herites_boite(b)}
        types = Counter(t.type_echantillon for t in tubes if t.type_echantillon)
        return dict(b=b, tubes=tubes, n=len(tubes), positions=metier.positions_boite(inv, b), nom=_racine(b.contenu),
                    gens=frozenset(tags & self.personnes), projets=set(b.tags) - self.personnes,
                    type=types.most_common(1)[0][0] if types else "",
                    formes={self.forme(t.type_tube) for t in tubes if t.type_tube} - {None})

    def forme(self, nom):
        if nom not in self._types:
            try:
                self._types[nom] = metier.ident_type_tube(self.inv, nom)
            except Erreur:
                self._types[nom] = None         # ancien type personnalisé : aucune règle ne le refuse
        return self._types[nom]

    def se_vide(self, f):
        """La boîte peut être vidée : rien n'y est sorti ni prêté, et personne n'attend d'alerte de stock dessus."""
        return self.accueille(f) and f["n"] and not any(t.statut == "sorti" or self.pretee(t) for t in f["tubes"])

    def accueille(self, f):
        b = f["b"]
        return bool(f["positions"]) and b.detaillee and b.gabarit not in PLAQUES and not b.stock_min and not self.pretee(b)


def _communs(source, dest):
    """Pourquoi les réunir ; vide = rien ne les rapproche."""
    raisons = {}
    projets = source["projets"] & dest["projets"]
    if projets:
        raisons["projets"] = sorted(projets, key=normaliser)
    if source["nom"] and source["nom"] == dest["nom"]:
        raisons["nom"] = True
    if source["type"] and source["type"] == dest["type"]:
        raisons["type"] = source["type"]
    return raisons


def _note(raisons, source, dest):
    return 4 * ("nom" in raisons) + 3 * bool(source["projets"] and source["projets"] == dest["projets"]) + 2 * ("projets" in raisons) + ("type" in raisons)


def places_pour(inv, b, nombre, prises):
    """Où ranger `nombre` tubes : sur une nouvelle ligne si possible, sinon à la suite, sinon dans les trous."""
    toutes = metier.positions_boite(inv, b)
    reservees = {metier.lire_position(inv, b, p) for g in b.groupes_positions for p in g["positions"]}
    libre = [p not in prises and p not in reservees for p in toutes]
    suite = max((i for i, ok in enumerate(libre) if not ok), default=-1) + 1
    par_ligne = len(toutes) > 1 and toutes[0][0] == toutes[1][0]
    rang = (lambda p: p[0]) if par_ligne else (lambda p: p[1])
    ligne = next((i for i in range(suite, len(toutes)) if i == 0 or rang(toutes[i]) != rang(toutes[i - 1])), len(toutes))
    for debut in (ligne, suite):
        if len(toutes) - debut >= nombre:
            return toutes[debut:debut + nombre]
    trous = [p for p, ok in zip(toutes, libre) if ok]
    if len(trous) < nombre:         # les places d'un groupe nommé ne servent qu'en dernier
        trous += [p for p in toutes if p not in prises and p not in trous]
    return trous[:nombre] if len(trous) >= nombre else []


def _dans_l_ordre(f):
    rang = {p: i for i, p in enumerate(f["positions"])}
    return sorted(f["tubes"], key=lambda t: (rang.get((t.ligne, t.colonne), len(rang)), t.id))


def calculer(inv, appareil="", personne="", seuil=SEUIL, souple=False):
    """souple : propose aussi des boîtes sans point commun (toujours du même propriétaire)."""
    try:
        seuil = int(str(seuil if seuil not in (None, "") else SEUIL).strip())
    except ValueError:
        seuil = 0
    if not 1 <= seuil <= 100:
        raise Erreur("USAGE", "Le remplissage maximal est un pourcentage, de 1 à 100.")
    voulu = metier.trouver_appareil(inv, str(appareil)).id if appareil else ""
    tag = metier.tag_connu(inv, personne) if personne else None
    if personne and not tag:
        raise Erreur("INTROUVABLE", f"Propriétaire « {personne} » introuvable.")
    lues, vides, familles = _Boites(inv), [], defaultdict(list)
    for b in inv.boites:
        if voulu and b.appareil != voulu:
            continue
        f = lues.fiche(b)
        if tag and tag.nom not in f["gens"]:
            continue
        if not f["n"]:
            if b.detaillee and not b.stock_min and not lues.pretee(b):
                vides.append(dict(boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), appareil=b.appareil))
        elif lues.accueille(f):
            familles[b.appareil, f["gens"], b.risque, b.etat, b.garder_jusqu_au].append(f)
    regroupements = []
    for famille in familles.values():
        regroupements += _reunir(inv, lues, famille, seuil, souple is True)
    ordre = {a.id: i for i, a in enumerate(inv.appareils)}
    regroupements.sort(key=lambda r: (ordre[r["appareil"]], "nom" not in r["raisons"], not r["raisons"], len(r["tubes"]), normaliser(r["adresse"])))
    vides.sort(key=lambda v: (ordre[v["appareil"]], normaliser(v["adresse"])))
    libres = Counter(a.id for a, _cle in metier.places_libres(inv))
    boites = Counter(b.appareil for b in inv.boites)
    gains = Counter(x["appareil"] for x in [*regroupements, *vides])
    return dict(seuil=seuil, vides=vides, regroupements=regroupements,
                appareils=[dict(id=a.id, nom=a.nom, boites=boites[a.id], libres=libres[a.id], gain=gains[a.id])
                           for a in inv.appareils if boites[a.id] and voulu in ("", a.id)])


def _reunir(inv, lues, famille, seuil, souple):
    """Les moins remplies d'abord, chacune vers la boîte la plus proche et la plus pleine qui peut la recevoir."""
    famille.sort(key=lambda f: (f["n"], normaliser(f["b"].contenu), f["b"].id))
    prises = {f["b"].id: {(t.ligne, t.colonne) for t in f["tubes"]} for f in famille}
    parties, arrivees, res = set(), set(), []
    for f in famille:
        b = f["b"]
        if b.id in arrivees or 100 * f["n"] > seuil * len(f["positions"]) or not lues.se_vide(f):
            continue
        choix = []
        for d in famille:
            autre = d["b"]
            if autre is b or autre.id in parties or len(d["positions"]) - len(prises[autre.id]) < f["n"]:
                continue
            if not f["formes"] <= set(metier.types_acceptes_boite(inv, autre)):
                continue
            raisons = _communs(f, d)
            if raisons.keys() - {"type"} or souple:       # le même type d'échantillon ne suffit pas
                choix.append((_note(raisons, f, d), len(prises[autre.id]), d, raisons))
        if not choix:
            continue
        _note_, _n, d, raisons = max(choix, key=lambda x: (x[0], x[1], x[2]["b"].id))
        dest, tubes = d["b"], _dans_l_ordre(f)
        places = places_pour(inv, dest, len(tubes), prises[dest.id])
        dire = lambda boite, p: metier.texte_position(inv, boite.gabarit, *p, boite)      # noqa: E731
        res.append(dict(de=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), appareil=b.appareil,
                        vers=dest.id, vers_nom=dest.contenu, vers_adresse=metier.adresse(inv, dest),
                        avant=len(prises[dest.id]), apres=len(prises[dest.id]) + len(tubes), capacite=len(d["positions"]),
                        raisons=raisons, risque="" if b.risque == "aucun" else b.risque,
                        tubes=[dict(tube=t.id, nom=t.nom, de=dire(b, (t.ligne, t.colonne)) if t.colonne else "", vers=dire(dest, p))
                               for t, p in zip(tubes, places)]))
        prises[dest.id] |= set(places)
        parties.add(b.id)
        arrivees.add(dest.id)
    return res


def _couleur(b):
    prises = {g["couleur"].upper() for g in b.groupes_positions}
    return next((c for c in COULEURS if c not in prises), COULEURS[len(b.groupes_positions) % len(COULEURS)])


def regrouper(c, regroupements, vides=None):
    """[{de, vers, tubes: [{tube, vers}]}] : verse chaque boîte dans une autre, puis met la boîte vidée à la corbeille,
    avec les boîtes déjà vides de la liste `vides`.

    Sans la liste des tubes, les places sont choisies ici. Chaque lot versé forme un groupe au nom de son ancienne
    boîte : on le retrouve d'un coup d'œil."""
    inv = c.inv
    regroupements, vides = regroupements or [], vides or []
    if not isinstance(regroupements, list) or not isinstance(vides, list) or not (regroupements or vides) \
            or not all(isinstance(r, dict) for r in regroupements):
        raise Erreur("USAGE", "Choisissez au moins une boîte à regrouper.")
    faits, occupees = [], {t.boite for t in inv.tubes if t.statut in metier.STATUTS_PRESENTS}
    for ref in vides:
        b = metier.trouver_boite(inv, str(ref or ""))
        if b.id in occupees:
            raise Erreur("SOURCE_MODIFIEE", f"« {b.contenu} » n'est plus vide. Recalculez la proposition.")
        faits.append(c.retirer(b.id).id)
    # Les places demandées sont réservées : un lot placé « où il y a de la place » ne prend pas celle d'un suivant.
    promises = defaultdict(set)
    for r in regroupements:
        dest = metier.trouver_boite(inv, str(r.get("vers") or ""))
        promises[dest.id] |= {metier.lire_position(inv, dest, x["vers"]) for x in r.get("tubes") or []
                              if isinstance(x, dict) and x.get("vers")}
    for r in regroupements:
        source, dest = (metier.trouver_boite(inv, str(r.get(k) or "")) for k in ("de", "vers"))
        lues = _Boites(inv)
        f = lues.fiche(source)
        if source is dest:
            raise Erreur("USAGE", "Choisissez deux boîtes différentes.")
        if not f["n"]:
            raise Erreur("USAGE", f"« {source.contenu} » ne contient aucun tube à déplacer.")
        if source.gabarit in PLAQUES or dest.gabarit in PLAQUES:
            raise Erreur("USAGE", "Le contenu d'une plaque ne se déplace pas dans une autre boîte.")
        if any(t.statut == "sorti" or lues.pretee(t) for t in f["tubes"]):
            raise Erreur("USAGE", f"Des tubes de « {source.contenu} » sont sortis ou prêtés : remettez-les avant de regrouper.")
        _verser(inv, source, dest, _places_voulues(inv, f, dest, r.get("tubes"), promises[dest.id]))
        c.retirer(source.id)
        faits.append(dest.id)
    return faits


def _places_voulues(inv, f, dest, demandees, promises=frozenset()):
    """[(tube, position)] dans la boîte d'arrivée ; tous les tubes présents partent, jamais une partie."""
    tubes = _dans_l_ordre(f)
    if demandees:
        voulues = {str(x.get("tube") or "").upper(): x.get("vers") for x in demandees if isinstance(x, dict)}
        if voulues.keys() != {t.id for t in tubes}:
            raise Erreur("SOURCE_MODIFIEE", f"Le contenu de « {f['b'].contenu} » a changé depuis la proposition. Recalculez-la.")
        return [(t, voulues[t.id]) for t in tubes]
    if not metier.positions_boite(inv, dest):
        return [(t, None) for t in tubes]
    places = places_pour(inv, dest, len(tubes), set(metier.occupants(inv, {dest.id}).get(dest.id, {})) | promises)
    if not places:
        raise Erreur("PLACE_OCCUPEE", f"« {dest.contenu} » n'a pas assez de places libres.")
    return [(t, metier.texte_position(inv, dest.gabarit, *p, dest)) for t, p in zip(tubes, places)]


def _verser(inv, source, dest, places):
    groupes = {p: g["titre"] for g in source.groupes_positions for p in g["positions"]}
    lots = defaultdict(list)
    for t, vers in places:
        titre = groupes.get(metier.texte_position(inv, source.gabarit, t.ligne, t.colonne, source)) if t.colonne else None
        avant = inv.tags_herites_tube(t)
        metier.deplacer_tube(inv, t.id, dest.id, vers)
        # Le tube perdait les tags de son ancienne boîte : il les garde en propre, une recherche le trouve toujours.
        connus = {*t.tags, *inv.tags_herites_tube(t)}
        t.tags = t.tags + [x for x in dict.fromkeys(avant) if x not in connus]
        if t.colonne:
            lots[f"{source.contenu} · {titre}" if titre else source.contenu].append(
                metier.texte_position(inv, dest.gabarit, t.ligne, t.colonne, dest))
    # Les tubes déjà épuisés ou jetés gardent leur état : ils suivent les autres au lieu de partir à la corbeille.
    for t in inv.tubes:
        if t.boite == source.id and t.statut != "corbeille":
            t.boite, t.ligne, t.colonne = dest.id, None, None
    pris = {p for g in dest.groupes_positions for p in g["positions"]}
    for titre, positions in lots.items():
        positions = [p for p in positions if p not in pris]
        if positions and len(dest.groupes_positions) < 100:
            groupes_positions.creer(inv, dest.id, positions, titre[:80], _couleur(dest))
