"""Le verrou ne nécessite pas de charger tous les classeurs avant l'écriture."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, lecture_rapide, metier


class LectureVerrou(unittest.TestCase):
    def test_ecriture_lit_le_lot_complet_une_seule_fois_avant_publication(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            with mock.patch.object(lecture_rapide, "lire_lot", wraps=lecture_rapide.lire_lot) as lecture:
                application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Témoin"),
                                     appliquer=True, auteur="test")
            self.assertEqual(lecture.call_count, 1)
