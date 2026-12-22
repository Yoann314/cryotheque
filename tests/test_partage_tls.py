import unittest
from unittest import mock

from programme import serveur
from programme.erreurs import Erreur


class PartageTLS(unittest.TestCase):
    def test_refus_sans_certificat_avant_lecture_ou_migration(self):
        with mock.patch("programme.lecture.lire") as lire:
            with self.assertRaises(Erreur):
                serveur.partager("inexistant")
            with self.assertRaises(Erreur):
                serveur.creer("inexistant", "", partager=True)
            lire.assert_not_called()

    def test_certificat_invalide_refuse_avant_migration(self):
        with mock.patch("programme.excel.mettre_a_niveau_numerotation") as migrer:
            with self.assertRaises(Erreur):
                serveur.partager("inexistant", certificat="absent.pem", cle_privee="absente.pem")
            migrer.assert_not_called()
