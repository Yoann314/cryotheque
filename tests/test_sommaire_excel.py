"""Pages « Sommaire » et « Trouver » de Cryothèque.xlsx, et plans qui s'adaptent au remplissage."""

import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos
from modeles.generateur.ecriture import construire_classeur_plans, ecrire_inventaire
from programme import api, application, metier

RACINE = Path(__file__).resolve().parents[1]


def cible(cellule):
    onglet, _, ref = cellule.hyperlink.location.rpartition("!")
    return onglet.strip("'").replace("''", "'"), ref


class Pages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self.tmp.name) / "labo"
        shutil.copytree(RACINE / "demo" / "labo-fictif", self.dossier)

    def tearDown(self):
        self.tmp.cleanup()

    def appliquer(self, geste):
        application.executer(self.dossier, geste, appliquer=True, auteur="Test", origine="test")

    def test_chaque_lien_mene_a_la_bonne_boite(self):
        self.appliquer(lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Boîte témoin").id)
        wb = load_workbook(self.dossier / "Cryothèque.xlsx")
        inv = application.consulter(self.dossier)[1].apres
        ws = wb["Trouver"]
        self.assertEqual(ws.max_row - 3, len(inv.boites) + len(inv.objets_poses))
        self.assertIn("Boîte témoin", [ws.cell(n, 1).value for n in range(4, ws.max_row + 1)])
        for n in range(4, 4 + len(inv.boites)):
            onglet, ref = cible(ws.cell(n, 1))
            self.assertEqual(wb[onglet][ref].value, ws.cell(n, 1).value)
            if ws.cell(n, 8).hyperlink:
                onglet, ref = cible(ws.cell(n, 8))
                self.assertTrue(onglet.startswith("Tubes "))
                haut = wb[onglet][ref].row - 2
                self.assertIn(ws.cell(n, 2).value, "".join(str(wb[onglet].cell(h, 1).value or "") for h in (haut, haut + 1)))
        for ligne in wb["Sommaire"].iter_rows():
            for c in ligne:
                if c.hyperlink:
                    self.assertIn(cible(c)[0], wb.sheetnames)

    def test_le_sommaire_suit_un_changement_de_tubes_seul(self):
        inv = application.consulter(self.dossier)[1].apres
        boite = next(b for b in inv.boites if b.detaillee and 0 < sum(t.boite == b.id for t in inv.tubes) < 60)
        avant = sum(t.boite == boite.id and t.statut in ("present", "sorti") for t in inv.tubes)
        self.appliquer(lambda c: [t.id for t in metier.ajouter_tubes(c.inv, boite.id, ["Tube témoin"], tags=boite.tags)])
        self.assertFalse(application.consulter(self.dossier)[1].conflits)
        wb = load_workbook(self.dossier / "Cryothèque.xlsx")
        ligne = next(n for n in range(4, 200) if wb["Trouver"].cell(n, 2).value == inv.adresse_boite(boite))
        self.assertTrue(wb["Trouver"].cell(ligne, 8).value.startswith(f"{avant + 1} / "))
        self.assertTrue(wb["Trouver"].protection.sheet)
        self.assertFalse(wb["Trouver"].protection.autoFilter)   # False : filtrer reste permis

    def test_un_rapprochement_ne_signale_pas_les_liens_du_logiciel(self):
        self.appliquer(lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Renommée").id)
        etat = api.etat(self.dossier)
        self.assertFalse([x for x in etat.get("a_verifier", []) if "Sommaire" in str(x)])
        self.assertFalse(application.consulter(self.dossier)[1].conflits)


class ColonnesDesTubes(unittest.TestCase):
    def test_une_colonne_repliee_revient_quand_on_la_remplit(self):
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp) / "labo"
            dossier.mkdir()
            inv = demos.labo_fictif()[0]
            ecrire_inventaire(inv, dossier)

            def cachee(titre):
                ws = load_workbook(dossier / "Détails.xlsx")["Tubes"]
                c = next(c for c in ws[1] if c.value == titre)
                return bool(ws.column_dimensions[c.column_letter].hidden)

            self.assertTrue(cachee("Génotype"))
            self.assertFalse(cachee("Nom"))
            tube = next(t for t in inv.tubes if t.statut == "present")
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, tube.id, champs={"genotype": "KO"}) and tube.id,
                                 appliquer=True, auteur="Test", origine="test")
            self.assertFalse(cachee("Génotype"))
            self.assertTrue(cachee("ID animal"))


class Remplissage(unittest.TestCase):
    def test_un_appareil_presque_vide_tient_sur_un_ecran(self):
        inv = demos.geometrie_spatiale()
        inv = inv[0] if isinstance(inv, tuple) else inv
        hauteur = {}
        for nom, gardees in (("plein", None), ("seul", 1)):
            if gardees:
                inv.boites = inv.boites[:gardees]
                ids = {b.id for b in inv.boites}
                inv.tubes = [t for t in inv.tubes if t.boite in ids]
            ws = construire_classeur_plans(inv)["Plan FRIGO-SPATIAL"]
            hauteur[nom] = sum(ws.row_dimensions[n].height or 15 for n in range(5, ws.max_row + 1))
        self.assertLess(hauteur["seul"], 650)

    def test_un_niveau_falcon_prend_deux_tiroirs_et_se_relit(self):
        inv = demos.labo_fictif()[0]
        app = inv.appareils[0]
        etage = next(e for e in inv.etages if e.appareil == app.id and
                     len([r for r in inv.racks if r.appareil == app.id and r.etage == e.numero]) > 1)
        rack = next(r for r in inv.racks if r.appareil == app.id and r.etage == etage.numero)
        rack.gabarit = "GRG25"
        en_trop = [t for t in inv.tiroirs if t.parent == rack.id and t.numero > 2]
        inv.tiroirs = [t for t in inv.tiroirs if t not in en_trop]
        jetees = {b.id for b in inv.boites if b.appareil == app.id and b.etage == rack.etage and b.rack == rack.position}
        inv.boites = [b for b in inv.boites if b.id not in jetees]
        inv.tubes = [t for t in inv.tubes if t.boite not in jetees]
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp) / "labo"
            dossier.mkdir()
            ecrire_inventaire(inv, dossier)
            chemin = dossier / "Cryothèque.xlsx"
            wb = load_workbook(chemin)
            lot, _r = application.consulter(dossier)
            cases = [c for c in lot.cases if c["appareil"] == app.id and str(c["etage"]) == str(rack.etage)
                     and str(c["rack"]) == str(rack.position)]
            self.assertEqual({int(c["tiroir"]) for c in cases}, {1, 2})
            ws = wb[cases[0]["onglet"]]
            for c in cases:
                self.assertEqual(ws[c["cellule_tags"]].row - ws[c["cellule"]].row, 3)
                self.assertTrue(any(c["cellule"] == str(z).split(":")[0] for z in ws.merged_cells.ranges))
            ws[cases[0]["cellule"]] = "Falcon saisi dans Excel"
            wb.save(chemin)
            boites = application.consulter(dossier)[1].apres.boites
            b = next(b for b in boites if b.contenu == "Falcon saisi dans Excel")
            self.assertEqual((b.etage, b.rack, b.tiroir), (rack.etage, rack.position, int(cases[0]["tiroir"])))


class InventaireAnglais(unittest.TestCase):
    def test_les_choix_proposes_sont_en_anglais(self):
        from modeles.generateur import demos
        from programme import variables
        inv, _ = demos.inventaire_vide("en")
        b = variables.bibliotheque(inv)
        self.assertEqual(b["espece"]["libelle"], "Species")
        self.assertEqual(b["espece"]["choix"], "Mouse, Rat, Human, Other")
        self.assertIn("Ampicillin", b["resistance"]["choix"])
        inv, _ = demos.inventaire_vide("fr")
        self.assertEqual(variables.bibliotheque(inv)["espece"]["choix"], "Souris, Rat, Humain, Autre")


if __name__ == "__main__":
    unittest.main()
