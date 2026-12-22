"""Rouvrir l'assistant d'un appareil : les boîtes sans place peuvent être rangées automatiquement."""

import copy
import unittest

from modeles.generateur import demos
from programme import metier, structure
from programme.erreurs import Erreur


class RangementAutomatique(unittest.TestCase):
    def setUp(self):
        self.inv, _details = demos.exemple_fifi()
        # Un appareil à étages qui contient des boîtes.
        self.app = next(a for a in self.inv.appareils if a.type != "tiroirs" and not a.hierarchie_libre
                        and any(b.appareil == a.id for b in self.inv.boites))
        self.boites = [b for b in self.inv.boites if b.appareil == self.app.id]

    def description_en_tiroirs(self, tiroirs):
        d = structure.decrire(self.inv, self.app)
        d.update(type="tiroirs", etages=[], tiroirs=tiroirs, colonnes_tiroirs=1)
        return d

    def test_refus_sans_l_option(self):
        inv = copy.deepcopy(self.inv)
        with self.assertRaises(Erreur) as e:
            structure.redefinir_appareil(inv, self.app.id, self.description_en_tiroirs([len(self.boites)]))
        self.assertIn("ranger", str(e.exception))

    def test_boites_rangees_dans_les_places_libres(self):
        n = len(self.boites)
        structure.redefinir_appareil(self.inv, self.app.id, self.description_en_tiroirs([n, 2]), ranger=True)
        apres = [b for b in self.inv.boites if b.appareil == self.app.id]
        self.assertEqual({b.id for b in apres}, {b.id for b in self.boites})
        existantes = set(metier.places_existantes(self.inv)[self.app.id])
        places = [metier.cle_place(b) for b in apres]
        self.assertTrue(all(p in existantes for p in places))
        self.assertEqual(len(set(places)), n)  # une boîte par place

    def test_pas_assez_de_places(self):
        inv = copy.deepcopy(self.inv)
        with self.assertRaises(Erreur) as e:
            structure.redefinir_appareil(inv, self.app.id, self.description_en_tiroirs([1]), ranger=True)
        self.assertIn("place(s) libre(s)", str(e.exception))


if __name__ == "__main__":
    unittest.main()
