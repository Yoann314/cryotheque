"""Plan d'urgence : où mettre les boîtes d'un appareil en panne, et qui prévenir.

Les boîtes précieuses passent en premier. Les appareils à la même température (à dix degrés près) servent
d'office ; un appareil plus froid ou plus chaud ne sert que si on le choisit (accepter).
Le plan ne change rien : transfert_urgence enregistre les boîtes une fois déplacées, par petits groupes si on veut.
"""

import re

from modeles.generateur import schema

from . import metier
from .erreurs import Erreur

ECART_ADMIS = 10          # −80 et −86 °C se dépannent l'un l'autre
FROID_AZOTE = -190.0
_NOMBRE = re.compile(r"[+\-−–]\s*\d+(?:[.,]\d+)?|(?<![A-Za-z\d.,])\d+(?:[.,]\d+)?")      # le 2 de « LN2 » n'est pas une température


def degres(appareil):
    """Température d'un appareil en °C, lue dans le texte saisi ; None si on ne la connaît pas."""
    texte = str(appareil.temperature or "")
    trouve = _NOMBRE.search(texte)
    if trouve:
        return float(re.sub(r"[−–]", "-", trouve.group()).replace(" ", "").replace(",", "."))
    if appareil.type == "azote" or re.search(r"azote|nitrogen|\bLN2\b", texte, re.IGNORECASE):
        return FROID_AZOTE
    if re.search(r"ambiant|room temp", texte, re.IGNORECASE):
        return 20.0
    return None


def _ecart(source, autre):
    if source is None or autre is None:
        return "inconnue"
    if abs(autre - source) <= ECART_ADMIS:
        return "meme"
    return "plus_froid" if autre < source else "plus_chaud"


def _naturel(adresse):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", adresse)]


def _convient(inv, app, cle, gabarit):
    try:
        metier.verifier_hauteur_boite(inv, app, cle, gabarit)
    except Erreur:
        return False
    return True


def _a_prevenir(inv, boites, prioritaires):
    """[(personne, boîtes, prioritaires)] : à qui sont les boîtes de l'appareil."""
    personnes = {t.nom for t in inv.tags if metier.normaliser(t.categorie) in ("personne", "person")}
    comptes = {}
    for b in boites:
        for nom in personnes & {*b.tags, *inv.tags_herites_boite(b)}:
            c = comptes.setdefault(nom, dict(nom=nom, boites=0, prioritaires=0))
            c["boites"] += 1
            c["prioritaires"] += b.id in prioritaires
    return sorted(comptes.values(), key=lambda c: (-c["prioritaires"], -c["boites"], metier.normaliser(c["nom"])))


def plan(inv, ref, accepter=()):
    source = metier.trouver_appareil(inv, str(ref or ""))
    accepter = {metier.trouver_appareil(inv, str(x)).id for x in accepter or ()} - {source.id}
    froid = degres(source)
    libres = {}
    for app, cle in metier.places_libres(inv):
        if app.id != source.id:
            libres.setdefault(app.id, []).append(cle)
    rang = {"meme": 0, "plus_froid": 1, "plus_chaud": 2, "inconnue": 3}
    candidats = []
    for app in inv.appareils:
        if app.id == source.id or not libres.get(app.id):
            continue
        ecart = _ecart(froid, degres(app))
        candidats.append(dict(id=app.id, nom=app.nom, piece=app.piece, temperature=app.temperature, ecart=ecart,
                              places=len(libres[app.id]), retenu=ecart == "meme" or app.id in accepter))
    candidats.sort(key=lambda c: (rang[c["ecart"]], metier.normaliser(c["nom"])))
    apps = {a.id: a for a in inv.appareils}
    places = [(apps[c["id"]], cle) for c in candidats if c["retenu"]
              for cle in sorted(libres[c["id"]], key=lambda cle: [n or 0 for n in cle])]

    presents = [t for t in inv.tubes if t.statut in metier.STATUTS_PRESENTS]
    precieux = {t.boite for t in presents if t.precieux} | {b.id for b in inv.boites if b.etat == "precieuse"}
    risques, tubes = {}, {}
    for t in presents:
        tubes[t.boite] = tubes.get(t.boite, 0) + 1
        if t.risque:
            risques.setdefault(t.boite, []).append(t.risque)
    ici = [b for b in inv.boites if b.appareil == source.id]
    ordre = sorted((b for b in ici if not metier.emprunt_actif(inv, b.id)),
                   key=lambda b: (b.id not in precieux, _naturel(metier.adresse(inv, b))))
    # Chaque format de boîte garde sa propre liste de places où il entre : la hauteur ne se vérifie qu'une fois.
    par_gabarit, prises, transferts, sans_place = {}, set(), [], []
    for b in ordre:
        fiche = dict(boite=b.id, contenu=b.contenu, origine=metier.adresse(inv, b), prioritaire=b.id in precieux,
                     tubes=tubes.get(b.id, 0),
                     risque=", ".join(dict.fromkeys(schema.valeur("risque", x, inv.langue) for x in [b.risque, *risques.get(b.id, [])] if x and x != "aucun")))
        restantes = par_gabarit.get(b.gabarit)
        if restantes is None:
            restantes = par_gabarit[b.gabarit] = iter([(a, c) for a, c in places if _convient(inv, a, c, b.gabarit)])
        place = next(((a, c) for a, c in restantes if (a.id, c) not in prises), None)
        if place is None:
            sans_place.append(dict(fiche, id=b.id))
            continue
        prises.add((place[0].id, place[1]))
        transferts.append(dict(fiche, destination=metier.adresse_de(inv, place[0].id, place[1]), appareil=place[0].nom))
    return dict(appareil=source.id, nom=source.nom, temperature=source.temperature, temperature_connue=froid is not None,
                contact=source.contact_alarme, cle=source.emplacement_cle, consigne=source.consigne_panne,
                boites=len(ici), empruntees=len(ici) - len(ordre), transferts=transferts, sans_place=sans_place,
                candidats=candidats, appareils=[c["nom"] for c in candidats if c["retenu"]],
                prevenir=_a_prevenir(inv, ici, precieux))
