"""Le cache de lecture reste isolé des mutations et des saisies Excel."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from openpyxl import load_workbook
from tests import aides
from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, lecture


class CacheLots(unittest.TestCase):
    def test_isolation_et_invalidation_excel(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            with mock.patch.object(lecture, "lire", wraps=lecture.lire) as lire:
                premier = application.lire(dossier)
                nom = premier.lignes_boites[0][1]["contenu"]
                premier.lignes_boites[0][1]["contenu"] = "Mutation locale"
                second = application.lire(dossier)
                self.assertEqual(second.lignes_boites[0][1]["contenu"], nom)
                self.assertEqual(lire.call_count, 1)
                chemin = aides.plans(dossier)
                wb = load_workbook(chemin)
                ws = lecture.feuille(wb, "boites")
                colonnes = lecture.entetes(ws, schema.COLS_BOITES)
                ws.cell(2, colonnes["contenu"]).value = "Saisie Excel"
                wb.save(chemin)
                troisieme = application.lire(dossier)
                self.assertEqual(troisieme.lignes_boites[0][1]["contenu"], "Saisie Excel")
                self.assertEqual(lire.call_count, 2)
