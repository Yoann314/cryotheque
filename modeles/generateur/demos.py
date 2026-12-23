"""Inventaires produits par le générateur : modèle vide, exemple FIFI, labo fictif.

Toutes les données sont fictives (aucune donnée réelle de l'équipe), à
l'exception du nom de l'appareil FIFI, repris pour l'exemple du cahier.
"""

import random
import uuid
from datetime import date, datetime, timedelta

from . import catalogue
from .modele import (Appareil, Boite, Etage, Inventaire, Rack, Tag, Tiroir, Tube,
                     gabarit_boite, gabarit_rack)

JOUR = date(2026, 12, 10)


class Fabrique:
    """Attribue des ID stables et uniques par préfixe."""

    def __init__(self, inv):
        self.inv = inv
        self.compteurs = {}
        self.pris = set()

    def id(self, prefixe, impose=None):
        if impose:
            assert impose not in self.pris, impose
            self.pris.add(impose)
            return impose
        n = self.compteurs.get(prefixe, 0)
        while True:
            n += 1
            cand = f"{prefixe}{n}"
            if cand not in self.pris:
                break
        self.compteurs[prefixe] = n
        self.pris.add(cand)
        return cand

    def tag(self, nom, categorie, description=""):
        couleur = catalogue.COULEURS_TAGS[len(self.inv.tags) % len(catalogue.COULEURS_TAGS)]
        t = Tag(self.id("TG"), nom, categorie, couleur, description=description)
        self.inv.tags.append(t)
        return t

    def appareil_vertical(self, nom, temperature, etages, gabarit="GR04", gabarit_boite="GB01", **kw):
        """etages : liste de dicts {capacite, disposition, racks: {position: gabarit ou None}, tags}."""
        app = Appareil(self.id("AP"), nom, "vertical", temperature, gabarit_rack=gabarit,
                       gabarit_boite=gabarit_boite, **kw)
        self.inv.appareils.append(app)
        for numero, spec in enumerate(etages, start=1):
            disp = spec.get("disposition", "racks")
            cap = spec.get("capacite", 4)
            e = Etage(self.id("ET"), app.id, numero, cap, disp, tags=spec.get("tags", []))
            self.inv.etages.append(e)
            if disp != "racks":
                continue
            racks = spec.get("racks", {p: gabarit for p in range(1, cap + 1)})
            for pos, gab in racks.items():
                if gab is None:
                    continue
                self.rack(app, numero, pos, gab, tags=spec.get("tags_racks", {}).get(pos, []),
                          ident=spec.get("ids_racks", {}).get(pos))
        return app

    def rack(self, app, etage, position, gab, tags=(), ident=None, places_tiroirs=None):
        g = gabarit_rack(gab)
        r = Rack(self.id("RK", ident), f"Rack {position}", app.id, etage, position, gab, tags=list(tags))
        self.inv.racks.append(r)
        for t in range(1, g["tiroirs"] + 1):
            places = (places_tiroirs or {}).get(t, g["places"])
            self.inv.tiroirs.append(Tiroir(self.id("TI"), r.id, app.id, t, places))
        return r

    def appareil_tiroirs(self, nom, temperature, places_par_tiroir, gabarit_boite="GB01", **kw):
        app = Appareil(self.id("AP"), nom, "tiroirs", temperature, gabarit_boite=gabarit_boite, **kw)
        self.inv.appareils.append(app)
        for t, places in enumerate(places_par_tiroir, start=1):
            self.inv.tiroirs.append(Tiroir(self.id("TI"), app.id, app.id, t, places))
        return app

    def appareil_paillasse(self, nom, temperature, places_par_etagere, gabarit_boite="GB01", **kw):
        app = Appareil(self.id("AP"), nom, "paillasse", temperature, gabarit_boite=gabarit_boite, **kw)
        self.inv.appareils.append(app)
        for e, places in enumerate(places_par_etagere, start=1):
            self.inv.etages.append(Etage(self.id("ET"), app.id, e, places, "ouverte"))
        return app

    def boite(self, app, adresse, contenu, ident=None, **kw):
        """adresse = (étage, rack, tiroir, place) avec None pour les niveaux absents."""
        et, rk, ti, pl = adresse
        kw.setdefault("gabarit", app.gabarit_boite)
        kw.setdefault("date_entree", JOUR - timedelta(days=30))
        b = Boite(self.id("BX", ident), app.id, et, rk, ti, pl, contenu, **kw)
        self.inv.boites.append(b)
        return b

    def tube(self, boite, ligne, colonne, nom, type_echantillon, ident=None, **kw):
        boite.detaillee = True
        kw.setdefault("date_ajout", JOUR - timedelta(days=20))
        tu = Tube(self.id("TU", ident), boite.id, ligne, colonne, nom, type_echantillon, **kw)
        self.inv.tubes.append(tu)
        return tu


def _id_inventaire(nom):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"cryotheque:{nom}"))


# --- Modèle vide ---------------------------------------------------------------

def inventaire_vide(langue="fr"):
    nom = "Mon inventaire" if langue == "fr" else "My inventory"
    return Inventaire(id=_id_inventaire(f"vide-{langue}"), nom=nom, langue=langue, date=JOUR), {}


# --- Exemple FIFI (cas de test commun Claude / Codex) -------------------------------

def exemple_fifi():
    """FIFI, -80 vertical : 3 étages × 4 racks 4×5.

    Dimensions provisoires (d'après l'onglet NEURO de l'ancien fichier), à confirmer
    par l'équipe. Contient le cas de l'architecture : boîte BX17 « RB1 » (tag direct
    LEC2) en FIFI-2-3-1-4, rack 3 tagué Neuro, rack 4 tagué Équipe B, tube TU42 en B7.
    """
    inv = Inventaire(id=_id_inventaire("exemple-fifi"), nom="Exemple FIFI", labo="Exemple",
                     date=JOUR, auteur="Claude")
    f = Fabrique(inv)
    f.tag("Alice", "Personne", "Personne fictive")
    f.tag("Bruno", "Personne", "Personne fictive")
    f.tag("LEC2", "Projet", "Projet de l'exemple")
    f.tag("Neuro", "Équipe", "Zone de l'équipe Neuro")
    f.tag("Équipe B", "Équipe", "Équipe fictive")

    etage2 = dict(capacite=4, tags_racks={3: ["Neuro"], 4: ["Équipe B"]})
    fifi = f.appareil_vertical("FIFI", "-80 °C", [dict(capacite=4), etage2, dict(capacite=4)],
                               gabarit="GR04", remarques="Dimensions provisoires, à confirmer par l'équipe.")

    rb1 = f.boite(fifi, (2, 3, 1, 4), "RB1", ident="BX17", tags=["LEC2"])
    for col, (ident, nom) in enumerate([("TU40", "LEC2-S1"), ("TU41", "LEC2-S2"), ("TU42", "LEC2-S3"),
                                        ("TU43", "LEC2-S4")], start=5):
        f.tube(rb1, 2, col, nom, "Tissu animal", ident=ident, date_congelation=JOUR - timedelta(days=60),
               champs=dict(espece="Souris", organe="Hippocampe", conditionnement="Sec", cohorte="LEC2"))
    f.boite(fifi, (1, 1, 1, 1), "Sérums cohorte A", tags=["Alice"], gabarit="GB02")
    f.boite(fifi, (1, 1, 1, 2), "Sérums cohorte B", tags=["Alice"], gabarit="GB02")
    f.boite(fifi, (1, 2, 3, 1), "Anticorps primaires", tags=["Bruno"], etat="precieuse")
    f.boite(fifi, (2, 3, 1, 5), "RB2", tags=["LEC2"])
    f.boite(fifi, (2, 4, 2, 1), "Lysats WB 2026")
    f.boite(fifi, (3, 2, 4, 3), "AAV-GFP lots 1-3", tags=["Bruno"], risque="ogm")
    f.boite(fifi, (3, 4, 1, 1), "RB3 / RB4", tags=["Alice"], etat="a_verifier",
            remarques="Ancienne habitude : deux boîtes notées dans la même case.")

    a_verifier = [dict(
        gravite="attention", fichier="Cryothèque.xlsx", onglet="Boîtes", objet=f.inv.boites[-1].id,
        probleme="Plusieurs boîtes notées dans une seule case (« / »).", valeur="RB3 / RB4",
        proposition="Découper en deux boîtes : RB3 et RB4.", detecte_le=JOUR, resolu="non")]
    return inv, dict(a_verifier=a_verifier, journal=_journal_creation(inv))


# --- Labo fictif complet ---------------------------------------------------------------

CONTENUS = [
    "Cerveaux {p}", "Sérums {p}", "ARN {p}", "ADNc {p}", "Lysats {p}", "Culots {p}",
    "Plasmides {p}", "Amorces {p}", "Anticorps {p}", "Plasma {p}", "Foies {p}", "Rates {p}",
]


def labo_fictif():
    rnd = random.Random(2026)
    inv = Inventaire(id=_id_inventaire("labo-fictif"), nom="Labo de démonstration",
                     labo="Institut fictif de biologie", date=JOUR, auteur="Claude")
    f = Fabrique(inv)
    personnes = [f.tag(n, "Personne", "Personne fictive") for n in
                 ("Alice Martin", "Bruno Petit", "Chloé Roux", "David Laine")]
    personnes[0].synonymes = "Alice, A. Martin"
    projets = [f.tag(n, "Projet") for n in ("Cortex", "Mémoire", "Vaccin-X")]
    f.tag("Équipe Neuro", "Équipe")
    f.tag("Équipe Immuno", "Équipe")
    f.tag("À trier", "Autre", "Boîtes à identifier")

    aurore = f.appareil_vertical(
        "AURORE", "-80 °C", [
            dict(capacite=4, tags_racks={1: ["Équipe Neuro"], 2: ["Équipe Neuro"],
                                         3: ["Équipe Immuno"], 4: ["Équipe Immuno"]}),
            dict(capacite=4, tags=["Équipe Neuro"]),
            dict(capacite=3, racks={1: "GR04", 2: "GR03", 3: None}),
        ], gabarit="GR04", piece="Salle 204", dimensions=(60, 140, 70))
    # Exception : le tiroir 4 du rack 1 de l'étage 3 est plus court (3 places).
    r31 = inv.rack_a(aurore.id, 3, 1)
    inv.tiroir(r31.id, 4).places = 3
    boreal = f.appareil_tiroirs("BORÉAL", "-20 °C", [6, 6, 6, 6, 4], piece="Salle 204")
    paillasse = f.appareil_paillasse("Paillasse B2", "ambiante", [8, 8], piece="Salle 210")

    places = []
    for rk in inv.racks:
        for ti in inv.tiroirs_de(rk.id):
            for p in range(1, ti.places + 1):
                places.append((aurore, (rk.etage, rk.position, ti.numero, p)))
    rnd.shuffle(places)
    for k, (app, adr) in enumerate(places[:46]):
        p = rnd.choice(personnes)
        proj = rnd.choice(projets)
        contenu = rnd.choice(CONTENUS).format(p=f"{proj.nom} {rnd.randint(1, 12)}")
        tags = [p.nom] + ([proj.nom] if rnd.random() < 0.6 else [])
        etat = "precieuse" if rnd.random() < 0.06 else "occupee"
        risque = "ogm" if "Plasmides" in contenu and rnd.random() < 0.5 else "aucun"
        f.boite(app, adr, contenu, tags=tags, etat=etat, risque=risque,
                date_entree=JOUR - timedelta(days=rnd.randint(5, 700)))
    for t in range(1, 5):
        for p in range(1, rnd.randint(2, 6)):
            f.boite(boreal, (None, None, t, p), f"Réactifs {t}.{p}", tags=[rnd.choice(personnes).nom])
    for e, contenus in ((1, ["Tampons PBS", "Milieux de culture", "Kits ELISA"]), (2, ["Colorants", "Lames"])):
        for p, c in enumerate(contenus, start=1):
            f.boite(paillasse, (e, None, None, p), c, tags=["Équipe Immuno"] if e == 1 else [])
    f.boite(aurore, (2, 3, 4, 5), "Inconnu — étiquette effacée", tags=["À trier"], etat="a_verifier")

    # Quelques boîtes détaillées avec des tubes de types variés.
    types = [
        ("Tissu animal", "TT01", lambda i: dict(espece="Souris", lignee="C57BL/6J", sexe=rnd.choice("MF"),
                                                organe=rnd.choice(["Hippocampe", "Cortex", "Cervelet"]),
                                                conditionnement=rnd.choice(["Sec", "RNAlater"]))),
        ("ADN / ARN / ADNc", "TT02", lambda i: dict(concentration=round(rnd.uniform(50, 900), 1),
                                                    ratio_260_280=round(rnd.uniform(1.8, 2.1), 2),
                                                    volume=50)),
        ("Plasmide / souche bactérienne", "TT01", lambda i: dict(souche="DH5α", construction=f"pCMV-GFP-{i}",
                                                                 resistance="Ampicilline")),
        ("Anticorps", "TT02", lambda i: dict(cible=rnd.choice(["GFAP", "NeuN", "Iba1", "CD3"]),
                                             hote=rnd.choice(["Lapin", "Souris", "Chèvre"]), dilution="1/500")),
    ]
    detaillees = [b for b in inv.boites if b.appareil == aurore.id and b.gabarit == "GB01"][:6]
    bouchons = [c[0] for c in catalogue.PALETTES["Bouchons"]]
    for k, b in enumerate(detaillees):
        type_e, type_t, champs = types[k % len(types)]
        n = rnd.randint(6, 30)
        g = gabarit_boite(b.gabarit)
        for i in range(n):
            ligne, col = divmod(i, g["colonnes"])
            f.tube(b, ligne + 1, col + 1, f"{b.contenu.split()[0][:4].upper()}-{i + 1:02d}", type_e,
                   type_tube=type_t, bouchon=rnd.choice(bouchons),
                   date_congelation=b.date_entree, champs=champs(i + 1),
                   cycles=rnd.randint(0, 3), notes="#test" if i == 0 else "")
    # Un tube précieux, un tube sorti (emprunt), un tube à la corbeille.
    tubes = inv.tubes
    tubes[0].precieux = True
    tubes[1].statut = "sorti"
    tubes[2].statut = "corbeille"

    details = dict(
        emprunts=[dict(objet=tubes[1].id, nom=tubes[1].nom, emprunteur="Bruno Petit",
                       sorti_le=JOUR - timedelta(days=2), retour_prevu=JOUR + timedelta(days=5),
                       id="EM1")],
        corbeille=[dict(objet=tubes[2].id, type_objet="tube", nom=tubes[2].nom,
                        origine=inv.adresse_tube(tubes[2]), retire_le=JOUR - timedelta(days=1),
                        retire_par="Alice Martin", motif="Tube fendu", operation="OP-DEMO-2")],
        mouvements=[dict(numero=1, date=JOUR, demandeur="Chloé Roux", action="sortir",
                         objet=inv.adresse_tube(tubes[3]), commentaire="Pour la PCR de demain",
                         etat="en attente", id="MV1")],
        a_verifier=[dict(gravite="info", fichier="Cryothèque.xlsx", onglet="Boîtes",
                         objet=inv.boites[-1].id, probleme="Boîte sans contenu identifié.",
                         valeur=inv.boites[-1].contenu, proposition="Identifier la boîte ou la retirer.",
                         detecte_le=JOUR, resolu="non")],
        journal=_journal_creation(inv),
    )
    return inv, details


def geometrie_spatiale():
    """Deux appareils fictifs pour éprouver les plans spatiaux Excel.

    Le frigo a 500 places et un rack mixte de 20 boîtes (deux détaillées).
    La cuve expose six canisters de huit boîtes 9×9, soit 48 grilles.
    """
    inv, details = inventaire_vide("fr")
    f = Fabrique(inv)
    frigo = f.appareil_vertical(
        "FRIGO-SPATIAL", "-80 °C", [dict(capacite=5) for _ in range(5)],
        gabarit="GR04", gabarit_boite="GB01")
    for tiroir in range(1, 5):
        for place in range(1, 6):
            b = f.boite(frigo, (1, 1, tiroir, place), f"Boîte mixte {tiroir}-{place}")
            if (tiroir, place) in ((1, 1), (1, 2)):
                f.tube(b, 1, 1, f"Tube mixte {place}", "Anticorps")

    cuve = f.appareil_vertical(
        "CUVE-SPATIALE", "-196 °C",
        [dict(capacite=1, racks={1: "GR08"}) for _ in range(6)],
        gabarit="GR08", gabarit_boite="GB01")
    cuve.type = "azote"
    for canister in range(1, 7):
        rack = inv.rack_a(cuve.id, canister, 1)
        inv.tiroir(rack.id, 1).places = 8
        for boite in range(1, 9):
            b = f.boite(cuve, (canister, 1, 1, boite),
                        f"Boîte canister {canister}-{boite}")
            b.detaillee = True

    return inv, details


def _journal_creation(inv):
    """Événements de création du jeu (un par boîte et par tube)."""
    t0 = datetime.combine(JOUR, datetime.min.time()).replace(hour=9)
    res = []
    for k, b in enumerate(inv.boites, start=1):
        res.append(dict(date=t0, auteur=inv.auteur, origine="démo", operation="OP-DEMO-1", effet=k,
                        objet=b.id, adresse=inv.adresse_boite(b), champ="création", apres=b.contenu))
    n = len(res)
    for k, tu in enumerate(inv.tubes, start=n + 1):
        res.append(dict(date=t0, auteur=inv.auteur, origine="démo", operation="OP-DEMO-1", effet=k,
                        objet=tu.id, adresse=inv.adresse_tube(tu), champ="création", apres=tu.nom))
    return res
