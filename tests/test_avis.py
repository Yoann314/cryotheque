"""Écrire à l'auteur : par mail sans compte quand la clé publique est posée, sinon par GitHub."""

import json
import re
import unittest
from unittest import mock

from programme import avis


class Avis(unittest.TestCase):
    def test_par_mail_sans_compte(self):
        with mock.patch.object(avis, "CLE", "cle-publique"), \
                mock.patch.object(avis.urllib.request, "urlopen", side_effect=AssertionError("GitHub interrogé pour rien")):
            self.assertEqual(avis.etat()["courrier"], dict(adresse=avis.COURRIER, cle="cle-publique"))
            # La page ne peut joindre que ce programme et le relais de mail.
            self.assertEqual(avis.connexions(), "'self' " + "/".join(avis.COURRIER.split("/")[:3]))

    def test_sans_cle_par_github(self):
        with mock.patch.object(avis, "CLE", ""), mock.patch.object(avis, "_prive", return_value=False):
            self.assertIsNone(avis.etat()["courrier"])
            self.assertEqual(avis.connexions(), "'self'")

    def test_la_cle_n_est_pas_une_adresse(self):
        """Le dépôt est public : l'adresse mail de l'auteur ne doit jamais s'y trouver."""
        self.assertRegex(avis.CLE, r"^([0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12})?$")
        self.assertIsNone(re.search(r"[\w.]+@[\w.]+", json.dumps(avis.etat() if avis.CLE else {})))


if __name__ == "__main__":
    unittest.main()
