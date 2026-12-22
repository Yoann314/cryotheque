"""Modifier un appareil depuis Configuration, champ par champ (enregistrement automatique).

Le formulaire envoie toujours les réglages de positions, vides quand on suit l'inventaire :
la modification d'un simple champ (la pièce) ne doit pas échouer à cause d'eux.
"""

import unittest

from modeles.generateur import demos
from programme import structure


class ReglagesAppareil(unittest.TestCase):
    def test_piece_avec_reglages_vides(self):
        inv, _ = demos.exemple_fifi()
        app = inv.appareils[0]
        structure.modifier_appareil(inv, app.id, piece="Salle 214", notation_positions="",
                                    ordre_remplissage="", sauter_i="")
        self.assertEqual(app.piece, "Salle 214")
        self.assertEqual(app.notation_positions, "")
        self.assertIsNone(app.sauter_i)

    def test_reglages_propres_a_l_appareil(self):
        inv, _ = demos.exemple_fifi()
        app = inv.appareils[0]
        structure.modifier_appareil(inv, app.id, notation_positions="numerique",
                                    ordre_remplissage="colonne", sauter_i="oui")
        self.assertEqual((app.notation_positions, app.ordre_remplissage, app.sauter_i),
                         ("numerique", "colonne", True))


if __name__ == "__main__":
    unittest.main()
