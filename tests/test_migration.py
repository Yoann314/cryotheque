"""J8 : reprise d'un ancien classeur de plans (données fictives reproduisant les trois mises en page)."""

import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from programme import application, migration
from programme.erreurs import Erreur


def ancien_classeur(chemin):
    wb = Workbook()
    # 1. Une case = une boîte (comme « ALASKA new »).
    ws = wb.active
    ws.title = "ZAZA new"
    ws["A1"] = "ZAZA"
    ws.merge_cells("A1:B2")
    for k, col in enumerate(("C", "F")):
        ws[f"{col}1"] = f"Rack métalique {k + 1}"
        ws.merge_cells(f"{col}1:{chr(ord(col) + 2)}1")
        for p in range(3):
            ws.cell(2, ord(col) - 64 + p, f"Boite {p + 1}")
    ws["A3"] = "ETAGE 1"
    ws.merge_cells("A3:A4")
    ws["B3"], ws["B4"] = "Etage 1 Rack", "Etage 2 Rack"
    ws["C3"], ws["D3"], ws["F4"] = "Sérums Alice Durand", "rien", "Plasmides (AB)"
    ws["E3"] = "X"
    # 2. Une case = un tiroir, racks en colonnes (comme « Fifi_2025 »), ancien : moins prioritaire.
    ws = wb.create_sheet("ZAZA 2024")
    ws["E1"] = "Congélateur -80°C - ZAZA"
    ws["E2"], ws["G2"] = "Colonne 1", "Colonne 2"
    ws["C2"] = "Neuro"
    ws["A3"] = "ETAGE 1 (BD/CE)"
    ws.merge_cells("A3:A5")
    ws["C3"], ws["C4"] = "Rack 1", "Rack 2"
    ws["E3"] = "ancienne version"
    ws["G3"] = "ARN cohorte 1/ ARN cohorte 2 / Lysats*2"
    ws["G5"] = "Alice"
    # 3. Racks en colonnes, une ligne par tiroir (comme « ALASKA 02_2025 »).
    ws = wb.create_sheet("ZAZA 02_2025")
    ws["A1"] = "Etage 2      Stocks Virus     Bruno   Racks 1à2"
    ws.merge_cells("A1:A3")
    ws["B1"], ws["C1"] = "Rack 1", "Rack 2 - Axe Cortex"
    ws["B2"] = "AAV2/6 GFP         Anticorps 1 mg/ml"
    ws["C3"] = "Cerveaux Alice D"
    ws["D3"] = "Chloé"
    wb.save(chemin)


class Migration(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=Path(tempfile.gettempdir())))
        self.source = self.tmp / "ancien.xlsx"
        ancien_classeur(self.source)

    def test_lecture_et_choix(self):
        avant = self.source.read_bytes()
        inv, details, rapport = migration.importer(self.source)
        self.assertEqual(self.source.read_bytes(), avant)  # l'original n'est pas touché
        boites = {inv.adresse_boite(b): b for b in inv.boites}
        # Une case = une boîte : place exacte, état normal, tags extraits.
        b = boites["ZAZA-2-1-3-1"]
        self.assertEqual((b.contenu, b.etat), ("Sérums Alice Durand", "occupee"))
        self.assertIn("Alice Durand", b.tags)
        self.assertNotIn("ZAZA-2-1-3-2", boites)  # « rien »
        self.assertNotIn("ZAZA-2-1-3-3", boites)  # « X » : à vérifier
        self.assertTrue(any("« X »" in a["probleme"] for a in details["a_verifier"]))
        self.assertEqual(boites["ZAZA-2-2-2-1"].tags, ["AB"])  # « Plasmides (AB) » : initiales
        # La version « new » l'emporte sur 2024 pour le tiroir 1 du rack 1.
        self.assertTrue(any(a["valeur"] == "ancienne version" for a in details["a_verifier"]))
        # Case « tiroir » découpée : « / » et « ×2 », places supposées, à vérifier.
        decoupees = [inv.adresse_boite(b) + " " + b.contenu for b in inv.boites if b.etat == "a_verifier"]
        for attendu in ("ZAZA-2-2-3-1 ARN cohorte 1", "ZAZA-2-2-3-2 ARN cohorte 2", "ZAZA-2-2-3-3 Lysats",
                        "ZAZA-1-1-3-1 AAV2/6 GFP", "ZAZA-1-1-3-2 Anticorps 1 mg/ml",
                        "ZAZA-1-2-2-1 Cerveaux Alice D"):
            self.assertIn(attendu, decoupees)
        # 3 places par tiroir : la 4e boîte n'est pas inventée, elle est signalée.
        self.assertTrue(any(a["probleme"].startswith("Pas de place pour « Lysats »") for a in details["a_verifier"]))
        # Tags : initiales d'étage, équipe de bloc, propriétaire noté sous un rack ou à droite, projet de rack.
        tags = {t.nom: t for t in inv.tags}
        self.assertEqual(tags["Alice Durand"].categorie, "Personne")
        self.assertIn("Alice D", tags["Alice Durand"].synonymes)  # « Alice D » = « Alice Durand »
        self.assertIn("Neuro", boites["ZAZA-2-2-3-1"].tags)
        etage1 = inv.etage(inv.appareils[0].id, 2)
        self.assertEqual(etage1.tags, ["BD", "CE"])
        etage2 = inv.etage(inv.appareils[0].id, 1)
        self.assertEqual(etage2.tags, [])
        r1, r2 = inv.rack_a(inv.appareils[0].id, 1, 1), inv.rack_a(inv.appareils[0].id, 1, 2)
        self.assertEqual(r1.tags, ["Stocks Virus", "Bruno"])
        self.assertEqual(r2.tags, ["Axe Cortex", "Stocks Virus", "Bruno"])
        self.assertEqual(tags["Axe Cortex"].categorie, "Projet")
        self.assertIn("Chloé", inv.tiroir(r2.id, 2).tags)
        self.assertIn("Alice Durand", inv.rack_a(inv.appareils[0].id, 2, 2).tags)
        self.assertEqual(rapport["boites"], len(inv.boites))

    def test_analyse_geometrie_signale_sans_modifier(self):
        wb = Workbook()
        ws = wb.active
        ws.title = "Cuve fictive"
        ws["B1"], ws["B2"], ws["B3"] = "C6", "Boîte 2", "Boîte 2"
        autre = wb.create_sheet("ALASKA 2025")
        autre["A1"], autre["A2"] = "Congélateur -80°C - ALASKA", "ETAGE 1 (Alice)"
        dernier = wb.create_sheet("ALASKA new")
        dernier["A1"], dernier["A2"] = "Congélateur -80°C - ALASKA", "ETAGE 1 (Bruno)"
        wb.save(self.source)
        avant = self.source.read_bytes()
        rapport = migration.analyser_geometrie(self.source)
        self.assertEqual(self.source.read_bytes(), avant)
        observations = rapport["observations"]
        self.assertEqual(sum(o["type"] == "CANNE_ABSENTE" for o in observations), 2)
        self.assertTrue(any(o["type"] == "POSITION_DOUBLE" and "C6" in o["detail"] for o in observations))
        self.assertEqual(sum(o["type"] == "ETAGE_DIFFERENT" for o in observations), 2)

    def test_inventaire_ouvrable_et_dossier_neuf(self):
        dossier = self.tmp / "nouveau"
        migration.ecrire(self.source, dossier)
        lot, r = application.consulter(dossier)
        self.assertTrue(r.apres.boites)
        self.assertIn("bas_haut_v1", {str(l.get("valeur")) for l in lot.parametres
                                      if l.get("cle") == "convention_niveaux"})
        self.assertIn("ZAZA-2-1-3-1", {r.apres.adresse_boite(b) for b in r.apres.boites})
        self.assertTrue((dossier / "historique" / "rapport-import.txt").exists())
        with self.assertRaises(Erreur):
            migration.ecrire(self.source, dossier)  # jamais par-dessus un inventaire

    def test_decoupage(self):
        self.assertEqual([m for m, _ in migration.decouper("A/ B (x/y) / AAV2/6 / 1 mg/ml")],
                         ["A", "B (x/y)", "AAV2/6", "1 mg/ml"])
        self.assertEqual([m for m, _ in migration.decouper("Rien / LV*3")], [None, "LV", "LV", "LV"])
        self.assertEqual(migration.decouper("VIRUS\nStock 1\nStock 2"),
                         [("Stock 1", "Rubrique : VIRUS"), ("Stock 2", "Rubrique : VIRUS")])
        self.assertFalse(migration.plusieurs_boites("Alicot AAV2/6 (cfos/HMD3/CRE)"))
        self.assertTrue(migration.plusieurs_boites("RB3/RB4"))


if __name__ == "__main__":
    unittest.main()
