"""Les comptes utilisés par les plans respectent les statuts des tubes."""

import unittest
from unittest import mock

from openpyxl import Workbook
from modeles.generateur import demos
from modeles.generateur.ecriture import feuille_plan
from modeles.generateur.modele import compter_tubes


class ComptesTubesPlans(unittest.TestCase):
    def test_comptes_identiques_aux_remplissages(self):
        inv, _ = demos.labo_fictif()
        comptes = compter_tubes(inv)
        for boite in inv.boites:
            self.assertEqual(inv.remplissage(boite, comptes[boite.id]), inv.remplissage(boite))

    def test_plan_ne_recompte_pas_les_tubes_pour_chaque_boite(self):
        inv, _ = demos.labo_fictif()
        with mock.patch.object(inv, "remplissage", wraps=inv.remplissage) as remplissage:
            feuille_plan(Workbook(), inv, inv.appareils[0])
        self.assertTrue(remplissage.call_count)
        self.assertTrue(all(len(c.args) == 2 for c in remplissage.call_args_list))
