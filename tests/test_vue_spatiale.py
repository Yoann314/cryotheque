import hashlib
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from openpyxl import load_workbook

from programme import lecture, metier, vue_spatiale
from programme.erreurs import Erreur
from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_plans
from tests.test_socle import Base


class VueSpatiale(Base):
    def test_index_et_export_independant(self):
        def fichiers_source():
            return {p.relative_to(self.d): p.read_bytes() for p in self.d.rglob("*") if p.is_file()}
        avant = fichiers_source()
        inv = self.etat().apres
        index = vue_spatiale.indexer(inv)
        self.assertEqual(len(index["appareils"]), len(inv.appareils))
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        destination = Path(temporaire.name) / "plans de contrôle"
        manifeste = vue_spatiale.exporter(self.d, destination)
        self.assertEqual(len(manifeste["fichiers"]), len(inv.appareils))
        for fichier in manifeste["fichiers"]:
            chemin = destination / fichier["chemin"]
            self.assertEqual(hashlib.sha256(chemin.read_bytes()).hexdigest(), fichier["sha256"])
            wb = load_workbook(chemin)
            self.assertIn("Navigation", wb.sheetnames)
            self.assertFalse(wb._external_links)
            wb.close()
        self.assertEqual(avant, fichiers_source())
        with self.assertRaises(FileExistsError):
            vue_spatiale.exporter(self.d, destination)

    def test_noms_windows_et_collisions(self):
        pris = set()
        self.assertEqual(vue_spatiale.nom_sur("CON", pris), "_CON")
        self.assertEqual(vue_spatiale.nom_sur("F/01", pris), "F-01")
        self.assertEqual(vue_spatiale.nom_sur("f:01", pris), "f-01 (2)")
        self.assertLessEqual(len(vue_spatiale.nom_sur("é" * 200, pris)), 100)

    def test_homonymes_dans_deux_salles(self):
        inv = self.etat().apres
        boite = inv.boites[0]
        appareil = deepcopy(inv.appareil(boite.appareil))
        appareil.id, appareil.piece = "APP-TEST", "Autre salle"
        autre = deepcopy(boite)
        autre.id, autre.appareil = "BX-TEST", appareil.id
        inv.appareils.append(appareil)
        inv.boites.append(autre)
        index = vue_spatiale.indexer(inv)
        self.assertEqual(index["boites"][(appareil.id, *metier.cle_place(autre))], autre.id)
        autre.appareil = boite.appareil
        with self.assertRaises(Erreur):
            vue_spatiale.indexer(inv)

    def test_export_des_homonymes_dans_leurs_salles(self):
        inv, _ = demos.labo_fictif()
        premier, second = inv.appareils[:2]
        premier.nom = second.nom = "F01"
        premier.piece, second.piece = "Salle A", "Salle B"
        with tempfile.TemporaryDirectory() as dossier:
            sortie = Path(dossier) / "plans"
            resultat = SimpleNamespace(apres=inv, conflits=[])
            with patch("programme.application.consulter", return_value=(SimpleNamespace(revision=0), resultat)):
                manifeste = vue_spatiale.exporter(self.d, sortie)
            fichiers = [f for f in manifeste["fichiers"] if f["nom"] == "F01"]
            self.assertEqual(len(fichiers), 2)
            self.assertNotEqual(fichiers[0]["chemin"], fichiers[1]["chemin"])
            for fichier in fichiers:
                wb = load_workbook(sortie / fichier["chemin"])
                self.assertFalse(wb._external_links)
                wb.close()

    def test_facade_et_racks_sans_double_saisie(self):
        from programme.excel_spatial import facades_racks

        inv, _ = demos.labo_fictif()
        app = next(a for a in inv.appareils if a.type == "vertical")
        inv = vue_spatiale.pour_appareil(inv, app.id)
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "controle.xlsx"
            ecrire_plans(inv, chemin)
            facades = facades_racks(chemin, inv)
            vue_spatiale.navigation(chemin, inv, facades)
            wb = load_workbook(chemin)
            facade = wb[facades[app.id]]
            liens = [c.hyperlink.location for ligne in facade.iter_rows(min_row=4) for c in ligne if c.hyperlink]
            self.assertEqual(len(liens), len(inv.racks))
            cases = [c for _, c in lecture.lire_tableau(lecture.feuille(wb, "cases"), schema.COLS_CASES)]
            self.assertEqual(len({(c["onglet"], c["cellule"]) for c in cases}), len(cases))
            for boite in inv.boites:
                c = next(c for c in cases if c["boite"] == boite.id)
                self.assertEqual(wb[c["onglet"]][c["cellule"]].value, boite.contenu)
                self.assertEqual(c["rack"], boite.rack)
            wb.close()

    def test_facade_mixte_conserve_les_places_ouvertes(self):
        from modeles.generateur.modele import Etage
        from programme.excel_spatial import facades_racks

        inv, _ = demos.labo_fictif()
        app = next(a for a in inv.appareils if a.type == "vertical")
        inv = vue_spatiale.pour_appareil(inv, app.id)
        numero = max(e.numero for e in inv.etages) + 1
        inv.etages.append(Etage("ET-TEST", app.id, numero, 3, "ouverte"))
        boite = deepcopy(inv.boites[0])
        boite.id, boite.etage, boite.rack, boite.tiroir, boite.place = "BX-TEST", numero, None, None, 1
        inv.boites.append(boite)
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "controle.xlsx"
            ecrire_plans(inv, chemin)
            facades = facades_racks(chemin, inv)
            wb = load_workbook(chemin)
            cases = [c for _, c in lecture.lire_tableau(lecture.feuille(wb, "cases"), schema.COLS_CASES)]
            entree = next(c for c in cases if c["boite"] == boite.id)
            self.assertIsNone(entree["rack"])
            self.assertEqual(wb[entree["onglet"]][entree["cellule"]].value, boite.contenu)
            self.assertTrue(any(c.hyperlink for ligne in wb[facades[app.id]].iter_rows(min_row=4)
                                for c in ligne if c.value and str(c.value).startswith(str(numero))))
            wb.close()

    def test_rack_et_tiroir_de_la_geometrie_cinq_etages(self):
        from programme.excel_spatial import facades_racks

        inv, _ = demos.geometrie_spatiale()
        app = next(a for a in inv.appareils if a.nom == "FRIGO-SPATIAL")
        inv = vue_spatiale.pour_appareil(inv, app.id)
        inv.appareils[0].libelles_niveaux = ("Étage", "Rack", "Niveau du rack", "Boîte")
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "controle.xlsx"
            ecrire_plans(inv, chemin)
            facades_racks(chemin, inv)
            wb = load_workbook(chemin)
            cases = [c for _, c in lecture.lire_tableau(lecture.feuille(wb, "cases"), schema.COLS_CASES)]
            c, = [c for c in cases if (c["etage"], c["rack"], c["tiroir"], c["place"]) == (2, 4, 3, 2)]
            self.assertFalse(wb[c["onglet"]][c["cellule"]].protection.locked)
            plan = wb[c["onglet"]]
            self.assertIn("Niveau du rack 3", plan.cell(plan[c["cellule"]].row, 2).value)
            self.assertEqual(wb[c["onglet"]]["C4"].value, "Boîte 1")
            grilles = list(lecture.lire_tableau(lecture.feuille(wb, "tubes_grilles"), schema.COLS_TUBES_GRILLES))
            self.assertEqual(len({g["boite"] for _, g in grilles}), 2)
            wb.close()

    def test_navigation_par_rack_et_retour_des_grilles(self):
        inv, _ = demos.geometrie_spatiale()
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "controle.xlsx"
            ecrire_plans(inv, chemin)
            vue_spatiale.navigation(chemin, inv)
            wb = load_workbook(chemin)
            self.addCleanup(wb.close)
            nav = wb["Navigation"]
            racks = [ligne for ligne in nav.iter_rows(min_row=2) if ligne[2].value == "Rack"]
            self.assertTrue(racks)
            for ligne in racks:
                self.assertTrue(ligne[2].hyperlink.location)
            grilles = [ligne[3].hyperlink for ligne in racks if ligne[3].hyperlink]
            self.assertTrue(grilles)
            for ligne in racks:
                if not ligne[3].hyperlink:
                    continue
                feuille, cellule = ligne[2].hyperlink.location.rsplit("!", 1)
                plan = wb[feuille.strip("'").replace("''", "'")]
                titre = plan[cellule]
                self.assertIsNone(titre.hyperlink)
                liens = [c.hyperlink.location for c in plan[titre.row] if c.hyperlink]
                self.assertIn(ligne[3].hyperlink.location, liens)
            for feuille in wb.worksheets:
                if feuille.title.startswith("Tubes "):
                    self.assertIn("Navigation", feuille["A3"].hyperlink.location)
            for ligne in list(nav.iter_rows(min_row=2, max_row=nav.max_row - 1)):
                self.assertEqual(ligne[4].hyperlink.location, f"'Navigation'!A{ligne[0].row + 1}")
            liens_suivants = [c for ws in wb.worksheets if ws.title.startswith("Tubes ")
                             for ligne in ws for c in ligne if c.value == "Suivant / Next"]
            self.assertTrue(liens_suivants)
            for cellule in liens_suivants:
                self.assertTrue(cellule.hyperlink.location.endswith(tuple(
                    f"!A{r}" for r in range(4, cellule.parent.max_row + 1))))
            cuve = next(a for a in inv.appareils if a.type == "azote")
            cases = [c for _, c in lecture.lire_tableau(lecture.feuille(wb, "cases"), schema.COLS_CASES)
                     if c["appareil"] == cuve.id and c["boite"]]
            premiere = cases[0]
            plan = wb[premiere["onglet"]]
            ligne = plan[premiere["cellule"]].row
            self.assertTrue(any(c.hyperlink and c.value.startswith("Tubes ·") for c in plan[ligne]))
            self.assertTrue(plan.print_area)
            self.assertFalse(wb._external_links)
