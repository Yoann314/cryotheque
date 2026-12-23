"""Un inventaire d'avant (tout dans Cryothèque.xlsx) passe à un Excel par appareil, sans rien perdre."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

from programme import application, excel, fichiers, historique, lecture, metier, sauvegarde, stockage
from programme.erreurs import Erreur
from tests import aides


class Conversion(unittest.TestCase):
    nom = "FIFI"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.racine = Path(self.tmp.name) / "Cryothèque"
        self.d = aides.ancien(self.racine / "Cryothèque (logiciel)", self.nom)
        shutil.move(self.d / "Cryothèque.xlsx", self.racine / "Cryothèque.xlsx")

    def photo(self, dossier=None):
        lot, r = application.consulter(dossier or self.d)
        self.assertEqual((r.conflits, lot.ecarts), ([], {}))
        return metier.photo(r.apres)

    def trois(self):
        return {role: c.read_bytes() for role, c in lecture.chemins(self.d).items()}

    def test_meme_inventaire_et_retour_possible(self):
        avant, octets = self.photo(), self.trois()
        lot = lecture.lire(self.d)
        self.assertTrue(lot.ancien)
        self.assertEqual(self.trois(), octets)     # lire ne convertit rien
        self.assertTrue(excel.convertir_ancien(self.d))
        self.assertEqual(self.photo(), avant)
        apres = lecture.lire(self.d)
        self.assertEqual((apres.ancien, apres.inv.id), (False, lot.inv.id))
        self.assertEqual({f"{fichiers.piece_de(a, 'fr')}/{a.nom}.xlsx" for a in lot.inv.appareils},
                         {p.relative_to(self.racine).as_posix() for p in self.racine.glob("*/*.xlsx") if p.parent != self.d})
        self.assertIn("Chercher", load_workbook(self.racine / "Cryothèque.xlsx").sheetnames)
        # Les trois classeurs d'origine sont gardés à l'octet près, et la restauration les relit.
        dates = stockage._sauvegardes_datees(self.d / "historique")
        self.assertEqual(len(dates), 1)
        gardes = {p.name: p.read_bytes() for p in Path(dates[0]).glob("*.xlsx")}
        self.assertEqual(gardes, {lot.chemins[r].name: o for r, o in octets.items()})
        application.executer(self.d, lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Changée").id, appliquer=True, auteur="T")
        premiere = historique.lister(self.d)[-1]["id"]
        from programme import api
        api.agir(self.d, dict(action="restaurer_historique", appliquer=True, parametres=dict(sauvegarde=premiere, tout=True)), "T")
        self.assertEqual(self.photo()["boites"], avant["boites"])
        self.assertFalse(excel.convertir_ancien(self.d))

    def test_la_premiere_ecriture_convertit(self):
        application.executer(self.d, lambda c: metier.modifier(c.inv, c.inv.boites[0].id, "Changée").id, appliquer=True, auteur="T")
        self.assertFalse(lecture.lire(self.d).ancien)
        self.assertIn("Changée", {b["contenu"] for b in self.photo()["boites"].values()})

    def test_saisies_en_attente_et_onglets_deplaces(self):
        """Rien de ce que l'équipe avait tapé avant la mise à jour n'est oublié, onglets renommés compris."""
        lot = lecture.lire(self.d)
        libre = next(c for c in lot.cases if not c["boite"])
        chemin = lot.chemins["plans"]
        wb = load_workbook(chemin)
        wb.security = None
        wb[libre["onglet"]][libre["cellule"]] = "Tapée avant la mise à jour"
        wb[libre["onglet"]].title = "Mon congélateur"
        wb._sheets.reverse()
        wb.active = 0
        wb.save(chemin)
        avant = metier.photo(application.consulter(self.d)[1].apres)
        excel.convertir_ancien(self.d)
        self.assertEqual(self.photo(), avant)
        self.assertIn("Tapée avant la mise à jour", {b["contenu"] for b in avant["boites"].values()})

    def test_refusee_tant_qu_un_classeur_est_ouvert(self):
        octets = self.trois()
        marque = self.racine / "~$Cryothèque.xlsx"
        marque.write_text("x")
        with self.assertRaises(Erreur) as refus:
            excel.convertir_ancien(self.d)
        self.assertEqual(refus.exception.code, "EXCEL_OUVERT")
        self.assertEqual(self.trois(), octets)
        self.assertEqual(len(list(self.racine.glob("*/*.xlsx"))), 2)      # Détails et Configuration
        self.assertEqual(stockage._sauvegardes_datees(self.d / "historique"), [])
        marque.unlink()
        self.assertTrue(excel.convertir_ancien(self.d))

    def test_a_l_ouverture_la_page_repond_avant_la_conversion(self):
        """Les demandes attendent la fin de la conversion ; un classeur ouvert dans Excel la reporte sans rien bloquer."""
        from threading import Lock
        from programme import serveur
        marque, verrou = self.racine / "~$Cryothèque.xlsx", Lock()
        marque.write_text("x")
        with mock.patch.object(serveur, "REPRISE_CONVERSION", 0.05), mock.patch("builtins.print"):
            serveur.preparer_classeurs(self.d, verrou)
            with verrou:
                self.assertTrue(lecture.lire(self.d).ancien)
                marque.unlink()
            for _ in range(200):
                __import__("time").sleep(0.02)
                with verrou:
                    if not lecture.lire(self.d).ancien:
                        break
        self.photo()
        self.assertFalse(lecture.lire(self.d).ancien)

    def test_coupure_au_milieu(self):
        """Une panne pendant la conversion se termine toute seule à l'ouverture suivante, à chaque étape possible."""
        avant = self.photo()
        reel, etape = os.replace, 0
        while True:
            essai = Path(self.tmp.name) / f"essai-{etape}"
            shutil.copytree(self.racine, essai)
            d, comptes = essai / self.d.name, [0]

            def coupure(source, destination):
                comptes[0] += 1
                if comptes[0] == etape + 1:
                    raise OSError("coupure simulée")
                return reel(source, destination)
            with mock.patch("os.replace", side_effect=coupure):
                try:
                    excel.convertir_ancien(d)
                    fini = comptes[0] <= etape
                except (OSError, Erreur):
                    fini = False
            stockage.reparer(d)
            self.assertEqual(self.photo(d), avant, etape)
            if fini:
                break
            etape += 1
        self.assertGreater(etape, 3)

    def test_ancien_nom_plans(self):
        (self.racine / "Cryothèque.xlsx").rename(self.d / "Plans.xlsx")
        avant = self.photo()
        excel.convertir_ancien(self.d)
        self.assertEqual(self.photo(), avant)
        self.assertFalse((self.d / "Plans.xlsx").exists())


class ConversionLabo(Conversion):
    nom = "labo"

    def test_sauvegarde_complete_d_un_ancien_inventaire(self):
        avant, archive = self.photo(), Path(self.tmp.name) / "avant.zip"
        sauvegarde.creer(self.d, archive)
        copie = sauvegarde.restaurer(archive, Path(self.tmp.name) / "copie")
        self.assertEqual(self.photo(copie), avant)
        excel.convertir_ancien(copie)
        self.assertEqual(self.photo(copie), avant)


if __name__ == "__main__":
    unittest.main()
