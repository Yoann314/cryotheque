"""Disposition « plans à part » et protection de Cryothèque.xlsx.

L'équipe ne voit que Cryothèque.xlsx ; Détails.xlsx, Configuration.xlsx, l'historique et le
programme sont dans un sous-dossier. Dans Cryothèque.xlsx, seules les cases de contenu sont
modifiables et les onglets techniques sont masqués.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.workbook.protection import WorkbookProtection

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, lecture, metier, stockage
from programme.excel import proteger_plans_existants


class PlansAPart(unittest.TestCase):
    def setUp(self):
        self.racine = Path(tempfile.mkdtemp(prefix="cryo-plans-a-part-"))
        self.logiciel = self.racine / "Cryothèque (logiciel)"
        inv, details = demos.exemple_fifi()
        ecrire_inventaire(inv, self.logiciel, **details)
        shutil.move(str(self.logiciel / "Cryothèque.xlsx"), str(self.racine / "Cryothèque.xlsx"))

    def tearDown(self):
        shutil.rmtree(self.racine, ignore_errors=True)

    def appliquer(self, op):
        apercu = application.executer(self.logiciel, op, appliquer=False, auteur="test")
        return application.executer(self.logiciel, op, appliquer=True, auteur="test", apercu=apercu["apercu"])

    def test_classeurs_trouves_depuis_les_deux_dossiers(self):
        self.assertEqual(lecture.chemins(self.logiciel)["plans"], self.racine / "Cryothèque.xlsx")
        self.assertEqual(lecture.dossier_inventaire(self.racine), self.logiciel)
        self.assertEqual(lecture.dossier_inventaire(self.logiciel), self.logiciel)

    def test_ecriture_dans_le_plan_du_dossier_parent(self):
        inv = application.consulter(self.logiciel)[1].apres
        appareil, cle = metier.places_libres(inv)[0]
        libre = metier.adresse_de(inv, appareil.id, cle)
        self.appliquer(lambda c: metier.ranger(c.inv, "Boîte du test", libre, [], c.ids_pris()).id)
        self.assertFalse((self.logiciel / "Cryothèque.xlsx").exists())
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        textes = {c.value for ws in wb.worksheets if ws.title.startswith("Plan") for l in ws.iter_rows() for c in l}
        self.assertIn("Boîte du test", textes)
        sauvegardes = list((self.logiciel / "historique" / "sauvegardes").glob("*/Cryothèque.xlsx"))
        self.assertEqual(len(sauvegardes), 1)
        self.assertIsNone(stockage.reparer(self.logiciel))

    def test_saisie_excel_relue_depuis_le_plan_du_parent(self):
        lot, r = application.consulter(self.logiciel)
        case = next(c for c in lot.cases if not c.get("boite"))
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        wb[case["onglet"]][case["cellule"]] = "Écrit par l'équipe"
        wb.save(self.racine / "Cryothèque.xlsx")
        r = application.consulter(self.logiciel)[1]
        self.assertIn("Écrit par l'équipe", {b.contenu for b in r.apres.boites})

    def test_plans_proteges_et_onglets_techniques_masques(self):
        lot, _r = application.consulter(self.logiciel)
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        self.assertFalse(wb.security and wb.security.lockStructure)  # onglets réordonnables
        visibles = [ws.title for ws in wb.worksheets if ws.sheet_state == "visible"]
        self.assertTrue(all(t.startswith(("Plan ", "Tubes ")) or t in ("Sommaire", "Trouver", "Légende") for t in visibles), visibles)
        self.assertEqual(wb["Boîtes"].sheet_state, "hidden")
        self.assertEqual(wb.active.title, "Sommaire")
        cellules = {(c["onglet"], c[cle]) for c in lot.cases for cle in ("cellule", "cellule_tags") if c.get(cle)}
        cellules |= {(t["onglet"], t["cellule"]) for _, t in lecture.lire_tableau(
            wb["_Titres"], lecture.schema.COLS_TITRES)}  # titres d'étage et de rack, renommables
        for ws in wb.worksheets:
            if not ws.title.startswith("Plan "):
                continue
            self.assertTrue(ws.protection.sheet)
            self.assertTrue(ws.protection.insertRows)
            self.assertTrue(ws.protection.deleteRows)
            for ligne in ws.iter_rows():
                for c in ligne:
                    if c.coordinate in {x for o, x in cellules if o == ws.title}:
                        self.assertFalse(c.protection.locked, c.coordinate)
                    elif c.value is not None:
                        self.assertTrue(c.protection.locked, c.coordinate)

    def test_titres_d_etage_et_de_rack_modifiables_dans_le_plan(self):
        lot, _r = application.consulter(self.logiciel)
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        titres = [dict(t) for _, t in lecture.lire_tableau(wb["_Titres"], lecture.schema.COLS_TITRES)]
        etage = next(t for t in titres if t["genre"] == "etage")
        rack = next(t for t in titres if t["genre"] == "rack")
        self.assertFalse(wb[etage["onglet"]][etage["cellule"]].protection.locked)
        self.assertFalse(wb[rack["onglet"]][rack["cellule"]].protection.locked)
        wb[etage["onglet"]][etage["cellule"]] = f"Étage {etage['etage']} — Anticorps"
        wb[rack["onglet"]][rack["cellule"]] = "Rack de Florent"
        wb.save(self.racine / "Cryothèque.xlsx")
        inv = application.consulter(self.logiciel)[1].apres
        self.assertEqual(inv.etage(etage["appareil"], int(etage["etage"])).nom, "Anticorps")
        self.assertEqual(next(r for r in inv.racks if r.id == rack["rack"]).nom, "Rack de Florent")
        # Une écriture du logiciel reporte les noms partout (Configuration, onglet Racks, plan).
        self.appliquer(lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Renommée").id)
        inv = application.consulter(self.logiciel)[1].apres
        self.assertEqual(inv.etage(etage["appareil"], int(etage["etage"])).nom, "Anticorps")
        self.assertEqual(next(r for r in inv.racks if r.id == rack["rack"]).nom, "Rack de Florent")
        textes = {c.value for ws in load_workbook(self.racine / "Cryothèque.xlsx").worksheets
                  for l in ws.iter_rows() for c in l if isinstance(c.value, str)}
        self.assertTrue(any("Anticorps" in t for t in textes))

    def test_onglet_de_plan_renomme_retrouve_et_rebaptise(self):
        lot, _r = application.consulter(self.logiciel)
        case = next(c for c in lot.cases if not c.get("boite"))
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        ws = wb[case["onglet"]]
        ws[case["cellule"]] = "Saisie après renommage"
        ws.title = "Mon congélateur"
        wb.save(self.racine / "Cryothèque.xlsx")
        _lot, r = application.consulter(self.logiciel)
        self.assertIn("Saisie après renommage", {b.contenu for b in r.apres.boites})
        self.appliquer(lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Renommée").id)
        noms = load_workbook(self.racine / "Cryothèque.xlsx").sheetnames
        self.assertIn(case["onglet"], noms)
        self.assertNotIn("Mon congélateur", noms)

    def test_mise_a_niveau_d_un_classeur_verrouille_sans_titres(self):
        from programme.excel import mettre_a_niveau_plans
        chemin = self.racine / "Cryothèque.xlsx"
        wb = load_workbook(chemin)
        attendus = [dict(t) for _, t in lecture.lire_tableau(wb["_Titres"], lecture.schema.COLS_TITRES)]
        del wb["_Titres"]
        wb.security = WorkbookProtection(lockStructure=True)
        for t in attendus:
            wb[t["onglet"]][t["cellule"]].protection = wb[t["onglet"]]["A1"].protection.copy(locked=True)
        wb.save(chemin)
        avant = metier.photo(application.consulter(self.logiciel)[1].apres)
        self.assertTrue(mettre_a_niveau_plans(self.logiciel))
        self.assertFalse(mettre_a_niveau_plans(self.logiciel))
        wb = load_workbook(chemin)
        self.assertFalse(wb.security and wb.security.lockStructure)
        refaits = [dict(t) for _, t in lecture.lire_tableau(wb["_Titres"], lecture.schema.COLS_TITRES)]
        self.assertEqual([(t["onglet"], t["cellule"]) for t in refaits], [(t["onglet"], t["cellule"]) for t in attendus])
        self.assertTrue(all(not wb[t["onglet"]][t["cellule"]].protection.locked for t in refaits))
        self.assertEqual(metier.photo(application.consulter(self.logiciel)[1].apres), avant)

    def test_protection_conservee_apres_une_ecriture(self):
        self.appliquer(lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Renommée").id)
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        self.assertFalse(wb.security and wb.security.lockStructure)
        self.assertEqual(wb["Boîtes"].sheet_state, "hidden")
        self.assertTrue(all(ws.protection.sheet for ws in wb.worksheets if ws.title.startswith("Plan ")))

    def test_protection_d_un_ancien_classeur_sans_changer_les_valeurs(self):
        chemin = self.racine / "Cryothèque.xlsx"
        wb = load_workbook(chemin)
        for ws in wb.worksheets:
            ws.protection.sheet = False
            if ws.sheet_state == "hidden" and ws.title in ("Boîtes", "Racks", "LISEZ-MOI"):
                ws.sheet_state = "visible"
        wb.security = None
        wb.save(chemin)
        avant = application.consulter(self.logiciel)[1].apres
        proteger_plans_existants(chemin)
        apres = application.consulter(self.logiciel)[1]
        self.assertEqual(metier.photo(avant), metier.photo(apres.apres))
        self.assertFalse(apres.conflits)
        self.assertEqual(load_workbook(chemin)["Boîtes"].sheet_state, "hidden")


if __name__ == "__main__":
    unittest.main()


class AncienNom(unittest.TestCase):
    """Un inventaire créé avant le renommage (Plans.xlsx) reste lisible et inscriptible."""

    def test_plans_xlsx_toujours_lu(self):
        import shutil, tempfile
        from pathlib import Path
        from programme import application, lecture
        racine = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp) / "ancien"
            shutil.copytree(racine / "demo" / "exemple-FIFI", dossier)
            (dossier / "Cryothèque.xlsx").rename(dossier / "Plans.xlsx")
            self.assertEqual(lecture.chemins(dossier)["plans"].name, "Plans.xlsx")
            _lot, r = application.consulter(dossier)
            self.assertTrue(r.apres.boites)


class OrdreDesOnglets(unittest.TestCase):
    """L'équipe peut réordonner les onglets : la lecture se fait par nom, l'écriture garde l'ordre."""

    def test_ordre_conserve_apres_ecriture(self):
        from programme import api
        racine = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp) / "labo"
            shutil.copytree(racine / "demo" / "labo-fictif", dossier)
            ordres = {}
            for nom in ("Cryothèque.xlsx", "Détails.xlsx", "Configuration.xlsx"):
                wb = load_workbook(dossier / nom)
                wb.security = None
                wb._sheets.reverse()
                wb.active = 0
                wb.save(dossier / nom)
                ordres[nom] = load_workbook(dossier / nom).sheetnames
            _lot, r = application.consulter(dossier)
            a = r.apres.appareils[0]
            res = api.agir(dossier, dict(action="modifier_appareil", appliquer=True,
                                         parametres=dict(appareil=a.id, temperature="-70 °C")), "Test")
            self.assertTrue(res["applique"])
            for nom, ordre in ordres.items():
                self.assertFalse((load_workbook(dossier / nom).security or WorkbookProtection()).lockStructure)
                apres = [n for n in load_workbook(dossier / nom).sheetnames if not n.startswith("media_")]
                self.assertEqual([n for n in apres if n in ordre], [n for n in ordre if not n.startswith("media_")], nom)
                ajoutes = set(apres) - set(ordre)
                if nom == "Cryothèque.xlsx":
                    self.assertTrue(all(n.startswith("Tubes ") or n in ("Sommaire", "Trouver") for n in ajoutes), ajoutes)
                else:
                    # Un inventaire d'avant les objets posés reçoit leur onglet ; la démo actuelle l'a déjà.
                    self.assertEqual(ajoutes, {"Objets posés"} - set(ordre) if nom == "Détails.xlsx" else set(), nom)
