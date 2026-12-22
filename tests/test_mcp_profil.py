import unittest
from unittest.mock import patch

from programme import mcp


def appel(nom, profil=None, arguments=None):
    session = {"mode": "legacy", "initialise": True, **(profil or {})}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": nom, "arguments": arguments or {}}}
    return mcp.traiter(message, "dossier-fictif", "test", session)["result"]


class ProfilMcpTest(unittest.TestCase):
    def test_ecriture_et_photo_interdites_par_defaut(self):
        for nom in ("cryo_action", "cryo_ranger", "cryo_photo"):
            with self.subTest(nom=nom), patch.object(mcp, "_appeler") as outil:
                self.assertTrue(appel(nom)["isError"])
                outil.assert_not_called()

    def test_photo_limitee_aux_identifiants_explicitement_autorises(self):
        self.assertTrue(appel("cryo_photo", {"photos": ["B1"]}, {"boite": "B2"})["isError"])
        with patch.object(mcp, "_appeler", return_value={"image": "YWJj", "mime_type": "image/png", "boite": "B1"}):
            self.assertFalse(appel("cryo_photo", {"photos": ["B1"]}, {"boite": "B1"})["isError"])

    def test_champs_masques_et_ecriture_explicitement_activee(self):
        with patch.object(mcp, "_appeler", return_value={"lignes": [{"nom": "A", "remarques": "secret"}]}):
            resultat = appel("cryo_action", {"ecriture": True, "masques": ["remarques"]})
        self.assertFalse(resultat["isError"])
        self.assertNotIn("secret", str(resultat))
        self.assertIn("A", str(resultat))
