"""La visite fait essayer deux gestes, présente les modèles et le tableau, et finit par le formulaire de contact."""

import unittest
from pathlib import Path


class Visite(unittest.TestCase):
    def test_etapes_et_traductions_locales(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        visite = (interface / "visite.js").read_text(encoding="utf-8")
        traductions = (interface / "langues-complement.js").read_text(encoding="utf-8")
        for titre in ("Le tableau des tubes", "Les modèles de tubes", "Un bug, une idée ? Écrivez-moi"):
            self.assertIn(f'titre: "{titre}"', visite)
            self.assertIn(f'"{titre}": [', traductions)
        self.assertEqual(visite.count("essai: ()"), 2)
        self.assertIn('dialog[open]', visite, "Entrée sert à la fenêtre ouverte, pas à la visite")
        self.assertLess(visite.index("Le menu ☰"), visite.index("Un bug, une idée ? Écrivez-moi"), "le formulaire vient en dernier")

    def test_le_formulaire_est_partout_ou_il_faut(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        for nom, attendu in (("index.html", 'id="avis-bouton"'), ("mise-a-jour.js", "CryoAvis.rappel()"), ("app.js", 'CryoAvis.ouvrir({ sorte: "probleme"')):
            self.assertIn(attendu, (interface / nom).read_text(encoding="utf-8"))
