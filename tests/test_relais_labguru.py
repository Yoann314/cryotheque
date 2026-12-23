"""Le relais d'essai Labguru : le jeton ne sort jamais, l'écriture reste dans l'expérience choisie."""
import io
import json
import unittest
import urllib.error
from unittest import mock

from outils.relais_labguru import Relais

from .faux_labguru import JETON, FauxLabguru

PASSAGE = "mot-de-passage-d-essai"


class RelaisLabguru(unittest.TestCase):
    def setUp(self):
        self.faux = FauxLabguru()
        self.relais = Relais("https://exemple.invalid", JETON, PASSAGE, experience="7")
        essai = self

        class Ouvreur:
            def open(self, demande, timeout):
                statut, objet = essai.faux.repondre(demande.get_method(), demande.full_url, demande.data)
                octets = json.dumps(dict(objet, echo=demande.full_url) if isinstance(objet, dict) else objet).encode()
                if statut >= 400:
                    raise urllib.error.HTTPError(demande.full_url, statut, "refus", {}, io.BytesIO(octets))
                reponse = mock.MagicMock(status=statut)
                reponse.__enter__.return_value = reponse
                reponse.read.return_value = octets
                return reponse
        patch = mock.patch("urllib.request.build_opener", lambda *a: Ouvreur())
        patch.start()
        self.addCleanup(patch.stop)

    def lire(self, chemin, passage=PASSAGE):
        return self.relais.repondre("GET", f"/api/v1/{chemin}?token={passage}")

    def ecrire(self, chemin, **item):
        return self.relais.repondre("POST", f"/api/v1/{chemin}", json.dumps(dict(token=PASSAGE, item=item)).encode())

    def test_lecture_sans_que_le_jeton_ressorte(self):
        for chemin in ("experiments", "experiments/7", "boxes/3", "experiments/99999"):
            statut, octets = self.lire(chemin)
            self.assertEqual(statut, 404 if chemin.endswith("99999") else 200)
            self.assertNotIn(JETON.encode(), octets)
        self.assertEqual(self.faux.demandes[0][2]["token"], JETON)

    def test_mauvais_mot_ou_adresse_imprevue_n_atteint_pas_labguru(self):
        self.assertEqual(self.lire("experiments", "autre")[0], 401)
        self.assertEqual(self.lire("experiments", "é")[0], 401)
        self.assertEqual(self.lire("users/current")[0], 422)
        self.assertEqual(self.lire("experiments/../users")[0], 422)
        self.assertEqual(self.faux.demandes, [])

    def test_ecriture_dans_la_seule_experience_choisie(self):
        section = dict(name="Essai", container_type="Projects::Experiment")
        self.assertEqual(self.ecrire("sections", **section, container_id=8)[0], 422)
        self.assertEqual(self.ecrire("elements", container_type="ExperimentProcedure", container_id=1008, data="x")[0], 422)
        self.assertEqual(self.faux.demandes, [])
        statut, octets = self.ecrire("sections", **section, container_id=7)
        self.assertEqual(statut, 201)
        self.assertEqual(self.ecrire("elements", container_type="ExperimentProcedure",
                                     container_id=json.loads(octets)["id"], data="x")[0], 201)
        self.lire("experiments/7")
        self.assertEqual(self.ecrire("elements", container_type="ExperimentProcedure", container_id=1007, data="x")[0], 201)

    def test_lecture_seule_par_defaut(self):
        self.relais.experience = None
        self.assertEqual(self.ecrire("sections", name="x", container_type="Projects::Experiment", container_id=7)[0], 422)


if __name__ == "__main__":
    unittest.main()
