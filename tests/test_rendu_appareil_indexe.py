"""Le plan retrouve les boîtes sans parcourir l'inventaire pour chaque case."""

import unittest
from unittest import mock

from modeles.generateur import demos
from programme import api, metier


class RenduAppareil(unittest.TestCase):
    def test_places_et_adresses_sans_recherche_par_case(self):
        inv, _ = demos.labo_fictif()
        appareil = inv.appareils[0]
        with mock.patch.object(metier, "occupant", side_effect=AssertionError("Recherche répétée")):
            rendu = api.rendu_appareil(inv, appareil)
        attendues = {metier.adresse(inv, b): b.id for b in inv.boites if b.appareil == appareil.id}
        cases = [case for bloc in rendu["blocs"] for ligne in bloc["lignes"]
                 for groupe in ligne["groupes"] for case in groupe if case]
        self.assertEqual(len(cases), rendu["places"])
        self.assertTrue(any(c["boite"] for c in cases))
        for case in cases:
            self.assertEqual(case["boite"], attendues.get(case["adresse"]))
