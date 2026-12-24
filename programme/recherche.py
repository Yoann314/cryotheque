"""Recherche tolérante par texte, tags, type et date dans les boîtes et les tubes."""

import difflib
import fnmatch
import re
from datetime import date, timedelta

from modeles.generateur.modele import CHAMP_MICROTUBES, microtubes

from . import metier
from .erreurs import Erreur
from .lecture import normaliser


def _mot_present(mot, texte, mots):
    if mot in texte:
        return True
    # Fautes de frappe : seulement pour les mots sans chiffre (ELS468 ≠ ELS469).
    if len(mot) < 4 or any(c.isdigit() for c in mot):
        return False
    return bool(difflib.get_close_matches(mot, mots, n=1, cutoff=0.8))


def _correspond(requete, champs):
    texte = normaliser(" ".join(str(c) for c in champs if c))
    mots = texte.replace("-", " ").replace("/", " ").split()
    return all(any(_mot_present(terme, texte, mots) for terme in alternatives) for alternatives in requete)


def _rang(phrase, nom, *reperes):
    """Place d'une réponse : le nom ou le repère exact, puis le nom qui commence ainsi, puis celui qui contient ces mots."""
    nom = normaliser(nom)
    if phrase in (nom, *map(normaliser, reperes)):
        return 0
    if nom.startswith(phrase):
        return 1
    if phrase in nom:
        return 2
    return 3 if all(mot in nom for mot in phrase.split()) else 4


def _date_correspond(valeur, expression):
    """Compare une date ISO avec une année, un mois ou un jour demandé."""
    valeur = str(valeur or "")[:10]
    try:
        jour = date.fromisoformat(valeur)
    except ValueError:
        return False
    match = re.fullmatch(r"(<=|>=|<|>|=)?(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", expression)
    if not match:
        return False
    operateur, annee, mois, jour_texte = match.groups()
    try:
        debut = date(int(annee), int(mois or 1), int(jour_texte or 1))
        if jour_texte:
            fin = debut + timedelta(days=1)
        elif mois:
            fin = date(debut.year + (debut.month == 12), debut.month % 12 + 1, 1)
        else:
            fin = date(debut.year + 1, 1, 1)
    except ValueError:
        return False
    if operateur == "<":
        return jour < debut
    if operateur == "<=":
        return jour < fin
    if operateur == ">":
        return jour >= fin
    if operateur == ">=":
        return jour >= debut
    return debut <= jour < fin


def _clauses_glossaire(inv, mots):
    """Un terme du glossaire devient une clause OU ; les clauses de la requête restent en ET."""
    equivalents = {}
    for groupe in getattr(inv, "glossaire", []):
        if not groupe.get("actif", True):
            continue
        termes = []
        for terme in str(groupe.get("termes") or "").replace(";", "=").replace(",", "=").split("="):
            terme = normaliser(terme)
            if terme and terme not in termes:
                termes.append(terme)
        for terme in termes:
            equivalents[terme] = termes
    clauses, i = [], 0
    while i < len(mots):
        trouve = None
        for fin in range(len(mots), i, -1):
            candidat = " ".join(mots[i:fin])
            if candidat in equivalents:
                trouve = (fin, equivalents[candidat])
                break
        if trouve:
            fin, termes = trouve
            clauses.append(termes)
            i = fin
        else:
            clauses.append(equivalents.get(mots[i], [mots[i]]))
            i += 1
    return clauses


def chercher(inv, texte="", tags=(), mode="et", sauf=(), inclure_anciens=False):
    """Renvoie (boîtes, tubes) : listes de dicts avec adresse, ID, libellé et tags."""
    if mode not in ("et", "ou"):
        raise Erreur("USAGE", "Le mode de recherche des tags doit valoir « et » ou « ou ».")
    tags = list(tags)
    tags_exclus = list(sauf)
    mots = []
    motif = None
    types_demandes, dates_demandees = [], []
    for mot in texte.split():
        if mot[:2] in ("-@", "-#") and len(mot) > 2:
            tags_exclus.append(mot[2:])
        elif mot[0] in "@#" and len(mot) > 1:
            tags.append(mot[1:])
        elif mot.lower().startswith("type:") and mot[5:]:
            types_demandes.append(normaliser(mot[5:]))
        elif mot.lower().startswith("date:") and re.fullmatch(r"(?:<=|>=|<|>|=)?\d{4}(?:-\d{2}(?:-\d{2})?)?", mot[5:]):
            dates_demandees.append(mot[5:])
        elif "*" in mot:
            motif = normaliser(mot)
        else:
            mots.append(normaliser(mot))
    voulus = [normaliser(t.nom if (t := metier.tag_connu(inv, x)) else x) for x in tags]
    exclus = [normaliser(t.nom if (t := metier.tag_connu(inv, x)) else x) for x in tags_exclus]
    clauses = _clauses_glossaire(inv, mots)

    def tags_ok(portes):
        portes = {normaliser(p) for p in portes}
        if any(tag in portes for tag in exclus):
            return False
        if not voulus:
            return True
        tous = [v in portes for v in voulus]
        return all(tous) if mode == "et" else any(tous)

    photo = metier.photo(inv)
    boites, tubes = [], []
    for b in inv.boites:
        adr = metier.adresse(inv, b)
        herites = inv.tags_herites_boite(b)
        if motif and not fnmatch.fnmatchcase(normaliser(adr), motif):
            continue
        if tags_ok(b.tags + herites) and _correspond(clauses, [b.id, adr, b.contenu, b.remarques, b.risque,
                                                                   inv.format_cherchable(b)] + b.tags + herites):
            boites.append(dict(id=b.id, adresse=adr, contenu=b.contenu, risque=b.risque,
                               tags=b.tags, tags_herites=herites))
    ids = {b.id for b in inv.boites}
    chaines = {b.id: inv.chaine_boite(b) + [(b, b.contenu)] for b in inv.boites}
    visibles = {t.id: t for t in inv.tubes if t.boite in ids and
                (inclure_anciens or t.statut in ("present", "sorti"))}
    par_parent = {}
    for t in inv.tubes:
        parent = normaliser(t.issu_de)
        if parent:
            par_parent.setdefault(parent, []).append(t)
    correspondances, trouves = set(), {}
    for t in inv.tubes:
        if t.boite not in ids:
            continue
        adr = photo["tubes"][t.id]["adresse"]
        herites = inv._herites(chaines[t.boite], t.tags, t.heriter_tags)
        if motif and not fnmatch.fnmatchcase(normaliser(adr.split(":")[0]), motif):
            continue
        petits = microtubes(t)
        champs = [t.id, adr, t.nom, t.type_echantillon, t.notes, t.provenance, t.risque, t.cycles,
                  t.issu_de, t.groupe] + [v for k, v in t.champs.items() if k != CHAMP_MICROTUBES]
        for m in petits:
            champs += [m.nom, *m.tags, *m.champs.values()]
        if any(terme not in normaliser(t.type_echantillon) for terme in types_demandes):
            continue
        if any(not _date_correspond(t.date_congelation, expression) for expression in dates_demandees):
            continue
        if tags_ok(t.tags + herites + [x for m in petits for x in m.tags]) and _correspond(clauses, champs + t.tags + herites):
            correspondances.add(normaliser(t.id))
            if t.id in visibles:
                trouves[t.id] = (t, adr, herites, False)

    # Une recherche correspondant à un parent s'étend à toute sa descendance.
    # Les tubes historiques peuvent donc servir de point de départ sans s'afficher eux-mêmes.
    if mots and not motif:
        a_visiter, visites, descendants = list(correspondances), set(), set()
        while a_visiter:
            ident = a_visiter.pop()
            if ident in visites:
                continue
            visites.add(ident)
            for enfant in par_parent.get(ident, []):
                cle = normaliser(enfant.id)
                if cle in visites:
                    continue
                a_visiter.append(cle)
                type_ok = all(terme in normaliser(enfant.type_echantillon) for terme in types_demandes)
                date_ok = all(_date_correspond(enfant.date_congelation, expression)
                              for expression in dates_demandees)
                if (enfant.id in visibles and type_ok and date_ok
                        and tags_ok(enfant.tags + inv.tags_herites_tube(enfant))):
                    descendants.add(enfant.id)
        for ident in descendants:
            if ident in trouves:
                continue
            t = visibles[ident]
            trouves[ident] = (t, photo["tubes"][ident]["adresse"], inv.tags_herites_tube(t), True)

    for t, adr, herites, genealogie in trouves.values():
        # Le petit tube cherché, quand c'est lui et non le Falcon qui porte ce nom.
        petits = [dict(id=m.id, nom=m.nom, statut=m.statut) for m in microtubes(t)
                  if clauses and not _correspond(clauses, [t.nom]) and _correspond(clauses, [m.nom, *m.tags, *m.champs.values()])]
        tubes.append(dict(({"microtubes": petits} if petits else {}),id=t.id, adresse=adr, nom=t.nom, type=t.type_echantillon,
                          statut=t.statut, risque=t.risque, tags=t.tags, tags_herites=herites,
                          issu_de=t.issu_de, genealogie=genealogie))
    if types_demandes or dates_demandees:
        boites_tubes_correspondants = {t.boite for t, _, _, _ in trouves.values()}
        boites = [b for b in boites if b["id"] in boites_tubes_correspondants]
    if mots:
        phrase = " ".join(mots)
        boites.sort(key=lambda b: _rang(phrase, b["contenu"], b["id"], b["adresse"]))
        tubes.sort(key=lambda t: min(_rang(phrase, t["nom"], t["id"], t["adresse"]),
                                     *(_rang(phrase, m["nom"]) for m in t.get("microtubes", ())), 4))
    return boites, tubes


def chercher_objets(inv, texte="", mode="et", sauf=()):
    """Recherche les objets posés par nom, type, appareil et tags."""
    from . import objets_poses
    mots, tags, exclus = [], [], list(sauf)
    for mot in texte.split():
        if mot.startswith(("-@", "-#")):
            exclus.append(mot[2:])
        elif mot.startswith(("@", "#")):
            tags.append(mot[1:])
        elif mot.lower().startswith(("type:", "date:")):
            return []  # Ces filtres concernent les tubes.
        else:
            mots.append([normaliser(mot)])
    cat = objets_poses.catalogue(inv)
    resultats = []
    for o in inv.objets_poses:
        appareil = metier.nom_appareil(inv, o.appareil)
        possedes = {normaliser(t) for t in o.tags}
        demandes = [normaliser(t) in possedes for t in tags]
        if any(normaliser(t) in possedes for t in exclus) or (demandes and not
                (all(demandes) if mode == "et" else any(demandes))):
            continue
        if _correspond(mots, [o.id, o.nom, appareil, cat.get(o.type, {}).get("nom"), *o.tags, *o.champs.values()]):
            resultats.append(dict(id=o.id, nom=o.nom, appareil=o.appareil,
                                  adresse=f"{appareil} · {o.plateau} · {o.colonne}, {o.rangee}"))
    if mots:
        resultats.sort(key=lambda o: _rang(" ".join(m for m, in mots), o["nom"], o["id"]))
    return resultats
