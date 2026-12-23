"""Page d'entrée calculée, colonnes repliées, plans qui s'adaptent au remplissage."""

import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos
from modeles.generateur.ecriture import construire_classeur_appareil, ecrire_inventaire
from programme import application, metier
from tests import aides


class PageDEntree(unittest.TestCase):
    def test_elle_suit_un_changement_de_tubes_seul(self):
        with tempfile.TemporaryDirectory() as tmp:
            dossier = Path(tmp)
            ecrire_inventaire(demos.labo_fictif()[0], dossier)
            inv = application.consulter(dossier)[1].apres
            boite = next(b for b in inv.boites if b.detaillee and 0 < sum(t.boite == b.id for t in inv.tubes) < 60)
            application.executer(dossier, lambda c: [t.id for t in metier.ajouter_tubes(c.inv, boite.id, ["Tube témoin"], tags=boite.tags)],
                                 appliquer=True, auteur="Test", origine="test")
            self.assertFalse(application.consulter(dossier)[1].conflits)
            wb = load_workbook(dossier / "Cryothèque.xlsx")
            ws = wb["Tous les tubes"]
            self.assertIn("Tube témoin", [ws.cell(n, 1).value for n in range(5, ws.max_row + 1)])
            ws = wb["Toutes les boîtes"]
            ligne = next(n for n in range(5, ws.max_row + 1) if ws.cell(n, 5).value == inv.adresse_boite(boite))
            avant = sum(t.boite == boite.id and t.statut in ("present", "sorti") for t in inv.tubes)
            self.assertTrue(ws.cell(ligne, 6).value.startswith(f"{avant + 1} / "))
            self.assertFalse(ws.protection.autoFilter)      # False : filtrer reste permis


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
            app = next(a for a in inv.appareils if a.nom == "FRIGO-SPATIAL")
            ws = construire_classeur_appareil(inv, app.id)[0]["Plan"]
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
            chemin = aides.plans(dossier, app.id)
            wb = load_workbook(chemin)
            lot, _r = application.consulter(dossier)
            cases = [c for c in lot.cases if c["appareil"] == app.id and str(c["etage"]) == str(rack.etage)
                     and str(c["rack"]) == str(rack.position)]
            self.assertEqual({int(c["tiroir"]) for c in cases}, {1, 2})
            ws = wb[cases[0]["feuille"]]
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
