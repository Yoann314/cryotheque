"""Relit les classeurs produits et vérifie le contrat du format (J1).

    .venv/bin/python -m unittest discover -s tests
"""

import csv
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire

DOSSIER = Path(tempfile.mkdtemp(prefix="cryo-tests-"))
JEUX = {
    "vide-fr": demos.inventaire_vide("fr"),
    "vide-en": demos.inventaire_vide("en"),
    "fifi": demos.exemple_fifi(),
    "labo": demos.labo_fictif(),
}
for nom, (inv, details) in JEUX.items():
    ecrire_inventaire(inv, DOSSIER / nom, **details)


def classeurs(nom):
    langue = JEUX[nom][0].langue
    noms = ("Cryothèque.xlsx" if langue == "fr" else "Cryotheque.xlsx", "Détails.xlsx" if langue == "fr" else "Details.xlsx", "Configuration.xlsx")
    return [load_workbook(DOSSIER / nom / n) for n in noms]


def tableau(ws):
    lignes = list(ws.iter_rows(values_only=True))
    entetes = lignes[0]
    return [dict(zip(entetes, l)) for l in lignes[1:] if any(v is not None for v in l)]


class Format(unittest.TestCase):

    def test_onglets_et_technique(self):
        for nom, (inv, _) in JEUX.items():
            L = inv.langue
            plans, det, conf = classeurs(nom)
            for wb, classeur in ((plans, "plans"), (det, "details"), (conf, "configuration")):
                tech = {k: v for k, v in wb[schema.onglet("technique", L)].iter_rows(min_row=2, values_only=True)}
                self.assertEqual(tech["format"], "Cryothèque")
                self.assertEqual(tech["classeur"], classeur)
                self.assertEqual(tech["inventaire_id"], inv.id)
                self.assertEqual(tech["version_schema"], schema.VERSION_SCHEMA)
                accueil = ["sommaire", "trouver"] if classeur == "plans" else []
                self.assertEqual(wb.sheetnames[:len(accueil) + 1], [schema.onglet(c, L) for c in accueil + ["lisez_moi"]])
            for cle in ("boites", "racks", "legende"):
                self.assertIn(schema.onglet(cle, L), plans.sheetnames)
            for cle in ("tubes", "mouvements", "a_verifier", "emprunts", "corbeille", "journal"):
                self.assertIn(schema.onglet(cle, L), det.sheetnames)
            for cle in ("inventaire", "appareils", "structure", "gabarits_racks", "gabarits_boites",
                        "types_echantillons", "tags", "categories_tags", "glossaire", "palettes"):
                self.assertIn(schema.onglet(cle, L), conf.sheetnames)

    def test_en_tetes_ligne_1_et_sans_formule(self):
        for nom, (inv, _) in JEUX.items():
            L = inv.langue
            plans, det, conf = classeurs(nom)
            ws = plans[schema.onglet("boites", L)]
            self.assertEqual([c.value for c in ws[1]], [c.libelle(L) for c in schema.COLS_BOITES])
            self.assertEqual(ws.freeze_panes, "A2")
            for wb in (plans, det, conf):
                for feuille in wb.worksheets:
                    for ligne in feuille.iter_rows():
                        for c in ligne:
                            self.assertFalse(isinstance(c.value, str) and c.value.startswith("="),
                                             f"formule dans {feuille.title}!{c.coordinate}")

    def test_fusions_seulement_dans_les_plans(self):
        for nom, (inv, _) in JEUX.items():
            for wb in classeurs(nom):
                for ws in wb.worksheets:
                    if ws.merged_cells.ranges and ws.title not in schema.ONGLETS["sommaire"] + schema.ONGLETS["trouver"]:
                        self.assertTrue(ws.title.startswith((schema.onglet("plan", inv.langue) + " ", "Tubes ")),
                                        f"fusion hors plan : {ws.title}")

    def test_ids_uniques(self):
        for nom in ("fifi", "labo"):
            inv, _ = JEUX[nom]
            ids = [o.id for o in inv.appareils + inv.etages + inv.racks + inv.tiroirs + inv.boites
                   + inv.tubes + inv.tags]
            self.assertEqual(len(ids), len(set(ids)))

    def test_une_boite_par_place_un_tube_par_position(self):
        for nom in ("fifi", "labo"):
            inv, _ = JEUX[nom]
            places = [(b.appareil, b.etage, b.rack, b.tiroir, b.place) for b in inv.boites]
            self.assertEqual(len(places), len(set(places)))
            pos = [(t.boite, t.ligne, t.colonne) for t in inv.tubes if t.statut in ("present", "sorti")]
            self.assertEqual(len(pos), len(set(pos)))


class Coherence(unittest.TestCase):

    def test_plan_et_onglet_boites_concordent(self):
        """Chaque boîte apparaît une fois dans le plan, à la cellule indiquée par _Cases."""
        for nom in ("fifi", "labo"):
            inv, _ = JEUX[nom]
            plans = classeurs(nom)[0]
            cases = tableau(plans[schema.onglet("cases", "fr")])
            boites = {l["ID"]: l for l in tableau(plans[schema.onglet("boites", "fr")])}
            vues = {}
            for c in cases:
                valeur = plans[c["Onglet"]][c["Cellule"]].value
                if c["Boîte (ID)"]:
                    self.assertEqual(valeur, boites[c["Boîte (ID)"]]["Contenu"])
                    vues[c["Boîte (ID)"]] = c
                else:
                    self.assertIsNone(valeur, f"{c['Onglet']}!{c['Cellule']} devrait être libre")
            self.assertEqual(set(vues), set(boites), "boîtes absentes du plan")
            for bid, c in vues.items():
                b = boites[bid]
                for k_case, k_boite in (("Étage", "Étage"), ("Rack", "Rack"), ("Tiroir", "Tiroir"), ("Place", "Place")):
                    self.assertEqual(c[k_case], b[k_boite])

    def test_tubes_relies_a_une_boite_detaillee(self):
        for nom in ("fifi", "labo"):
            plans, det, _ = classeurs(nom)
            boites = {l["ID"]: l for l in tableau(plans["Boîtes"])}
            for t in tableau(det["Tubes"]):
                self.assertIn(t["ID boîte"], boites)
                self.assertEqual(boites[t["ID boîte"]]["Niveau"], "détaillée")
                self.assertTrue(t["Adresse"].startswith(boites[t["ID boîte"]]["Adresse"]))

    def test_cas_commun_bx17(self):
        """Cas de l'architecture : BX17 en FIFI-2-3-1-4, tags LEC2 + Neuro hérité, TU42 en B7."""
        plans, det, _ = classeurs("fifi")
        b = next(l for l in tableau(plans["Boîtes"]) if l["ID"] == "BX17")
        self.assertEqual(b["Adresse"], "FIFI-2-3-1-4")
        self.assertEqual(b["Contenu"], "RB1")
        self.assertEqual(b["Tags"], "LEC2")
        self.assertEqual(b["Tags hérités"], "Neuro")
        t = next(l for l in tableau(det["Tubes"]) if l["ID"] == "TU42")
        self.assertEqual((t["Position"], t["Ligne"], t["Colonne"]), ("B7", 2, 7))
        self.assertEqual(t["Adresse"], "FIFI-2-3-1-4:B7")
        self.assertEqual(t["Tags hérités"], "Neuro, LEC2")
        racks = {(l["Étage"], l["Position"]): l for l in tableau(plans["Racks"])}
        self.assertEqual(racks[(2, 3)]["Tags"], "Neuro")
        self.assertEqual(racks[(2, 4)]["Tags"], "Équipe B")
        self.assertIsNone(racks[(2, 4)]["Tags hérités"])

    def test_exceptions_de_structure(self):
        """Labo fictif : étage 3 à 3 racks dont un absent, tiroir plus court, rack 4×4."""
        plans = classeurs("labo")[0]
        cases = tableau(plans["_Cases"])
        aurore = [c for c in cases if c["Onglet"] == "Plan AURORE"]
        e3 = [c for c in aurore if c["Étage"] == 3]
        self.assertEqual({c["Rack"] for c in e3}, {1, 2})
        self.assertFalse([c for c in e3 if c["Rack"] == 1 and c["Tiroir"] == 4 and c["Place"] > 3])
        self.assertEqual(max(c["Place"] for c in e3 if c["Rack"] == 2), 4)
        boreal = [c for c in cases if c["Onglet"] == "Plan BORÉAL"]
        self.assertEqual(len(boreal), 6 * 4 + 4)

    def test_journal_csv(self):
        inv, details = JEUX["labo"]
        with open(DOSSIER / "labo" / "historique" / "journal.csv", encoding="utf-8-sig") as f:
            lignes = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual(len(lignes), len(inv.boites) + len(inv.tubes))
        cles = {(l["operation"], l["effet"]) for l in lignes}
        self.assertEqual(len(cles), len(lignes))


if __name__ == "__main__":
    unittest.main()
