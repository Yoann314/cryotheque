"""La visite présente les modèles, le tableau et les plateaux."""

import unittest
from pathlib import Path


class Visite(unittest.TestCase):
    def test_etapes_et_traductions_locales(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        visite = (interface / "visite.js").read_text(encoding="utf-8")
        traductions = (interface / "langues-complement.js").read_text(encoding="utf-8")
        for titre in ("Le tableau des tubes", "Les modèles de tubes", "Les plateaux"):
            self.assertIn(f'titre: "{titre}"', visite)
            self.assertIn(f'"{titre}": [', traductions)
