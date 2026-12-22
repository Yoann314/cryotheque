import unittest

from outils.mesurer_recette import mesurer, resume, scenario


class MesurerRecette(unittest.TestCase):
    def test_scenario_et_centiles(self):
        inv = scenario(2, 3, 4)
        self.assertEqual((len(inv.appareils), len(inv.boites), len(inv.tubes)), (2, 6, 24))
        self.assertEqual(resume([1, 2, 3]), dict(mediane_s=2, p95_s=3))
        with self.assertRaises(ValueError):
            scenario(1, 201, 1)

    def test_mesure_sur_petit_inventaire(self):
        resultat = mesurer(1, 2, 2, repetitions=2)
        self.assertEqual(resultat["tubes"], 4)
        self.assertEqual(set(resultat["mesures"]),
                         {"lecture_froide", "lecture_cache", "recherche", "recherche_service", "ecriture"})
