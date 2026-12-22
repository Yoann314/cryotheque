"""P15 : la mise à niveau du plan doit être protégée et récupérable."""

import tempfile
import unittest
import os
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook
from openpyxl.workbook.protection import WorkbookProtection

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import lecture, stockage
from programme.erreurs import Erreur
from programme.excel import mettre_a_niveau_plans


class MiseANiveauPlans(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp(prefix="cryo-upgrade-"))
        inv, details = demos.exemple_fifi()
        ecrire_inventaire(inv, self.dossier, **details)
        self.chemins = lecture.chemins(self.dossier)
        self.plans = self.chemins["plans"]

    def rendre_ancien(self):
        wb = load_workbook(self.plans)
        if "_Titres" in wb.sheetnames:
            del wb["_Titres"]
        wb.security = WorkbookProtection(lockStructure=True)
        wb.save(self.plans)

    def instantane(self):
        return {role: path.read_bytes() for role, path in self.chemins.items()}

    def test_refuse_si_excel_est_ouvert_sans_modifier_les_originaux(self):
        self.rendre_ancien()
        avant = self.instantane()
        marque = self.plans.with_name(f"~${self.plans.name}")
        marque.write_text("test", encoding="utf-8")
        with self.assertRaises(Erreur) as erreur:
            mettre_a_niveau_plans(self.dossier)
        self.assertEqual(erreur.exception.code, "EXCEL_OUVERT")
        self.assertEqual(avant, self.instantane())
        sauvegardes = [d for d in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if d.is_dir() and not d.name.startswith(".")]
        self.assertEqual(sauvegardes, [])

    def test_sauvegarde_les_trois_classeurs_et_journalise_la_migration(self):
        self.rendre_ancien()
        avant = self.instantane()
        self.assertTrue(mettre_a_niveau_plans(self.dossier))
        sauvegardes = [d for d in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if d.is_dir() and not d.name.startswith(".")]
        self.assertEqual(len(sauvegardes), 1)
        sauvegarde = sauvegardes[0]
        for role, chemin in self.chemins.items():
            self.assertEqual((sauvegarde / chemin.name).read_bytes(), avant[role])
        evenements = stockage.lire_journal(self.dossier)
        self.assertEqual(evenements[-1]["champ"], "mise à niveau du plan")

    def test_transaction_interrompue_se_repare_depuis_le_manifeste(self):
        self.rendre_ancien()
        remplacement_reel = os.replace
        def interruption(source, destination):
            if Path(destination) == self.plans:
                raise OSError("coupure simulée")
            return remplacement_reel(source, destination)

        with mock.patch("os.replace", side_effect=interruption):
            with self.assertRaises(OSError):
                mettre_a_niveau_plans(self.dossier)
        self.assertTrue(stockage._manifeste(self.dossier).exists())
        self.assertTrue(stockage.reparer(self.dossier))
        self.assertIn("_Titres", load_workbook(self.plans, read_only=True).sheetnames)
        self.assertFalse(stockage._manifeste(self.dossier).exists())


if __name__ == "__main__":
    unittest.main()
