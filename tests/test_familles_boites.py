"""Le choix d'une boîte couvre les formats fournis et conserve la saisie."""

import re
import unittest
from pathlib import Path

from modeles.generateur.catalogue import GABARITS_BOITES, couleur_libre

APP = (Path(__file__).resolve().parents[1] / "interface" / "app.js").read_text(encoding="utf-8")


class FamillesBoitesTest(unittest.TestCase):
    def test_tous_les_gabarits_sont_dans_une_seule_famille(self):
        familles = APP.split("const FAMILLES_BOITES = [", 1)[1].split("\n];", 1)[0]
        # GB01…GB25, plus les formats hors suite numérotée (GBL100, GBF50).
        identifiants = re.findall(r'"(GB[A-Z]?\d+)"', familles)
        # Un format retiré des choix reste au catalogue : les boîtes déjà rangées continuent de s'ouvrir.
        retires = re.findall(r'"(GB\w+)"', APP.split("const FORMATS_RETIRES = [", 1)[1].split("]", 1)[0])
        self.assertEqual(retires, ["GB07", "GB18"])
        self.assertCountEqual(identifiants + retires, [g[0] for g in GABARITS_BOITES])
        self.assertEqual(len(identifiants), len(set(identifiants)))

    def test_couleur_libre_hors_palette(self):
        self.assertTrue(couleur_libre("#12aBcF"))
        for code in ("", None, "bleu", "#12345", "#12345g", "123456#"):
            self.assertFalse(couleur_libre(code), code)

    def test_saisie_conservee_depuis_le_catalogue_des_objets(self):
        # Le nom et les tags saisis suivent, ainsi que la famille de la vitrine pour y revenir.
        self.assertIn('cliquerPlace(c.place, g, { nom: v.nom, tags: v.tags, vitrine: { c, famille } })', APP)
        self.assertIn('attente?.contenu || valeurs?.nom', APP)
        self.assertIn('attente?.tags || valeurs?.tags', APP)
        self.assertIn('nouvelleValeurs: null', APP)
