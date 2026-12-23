"""La page de tournée, telle qu'elle est publiée : rien d'un inventaire, rien d'inconnu, rien d'oublié."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from outils.site_demo import construire


class PageTournee(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._dossier = tempfile.TemporaryDirectory()
        cls.site = construire.construire(Path(cls._dossier.name) / "site")
        cls.page = cls.site / "tournee"

    @classmethod
    def tearDownClass(cls):
        cls._dossier.cleanup()

    def test_aucun_inventaire_dans_la_page_publique(self):
        self.assertTrue((self.site / "inventaire.zip").is_file())
        self.assertFalse(list(self.page.rglob("inventaire.zip")) + list(self.page.rglob("*.xlsx")))

    def test_la_page_ne_parle_qu_a_son_site_et_au_moteur(self):
        texte = (self.page / "index.html").read_text(encoding="utf-8")
        regle = re.search(r'Content-Security-Policy" content="([^"]+)"', texte)[1]
        self.assertEqual(re.findall(r"https?://[^\s;]+", regle), ["https://cdn.jsdelivr.net/pyodide/"] * 2)
        self.assertLess(texte.index("Content-Security-Policy"), texte.index("<script"))

    def test_le_telephone_garde_tous_les_fichiers(self):
        service = (self.page / "service.js").read_text(encoding="utf-8")
        self.assertNotIn("__", re.sub(r"[A-Za-z0-9]__[A-Za-z0-9]", "", service))
        gardes = set(json.loads(re.search(r"\[(?:\"[^\"]*\"(?:, )?)+\]", service)[0]))
        presents = {f.relative_to(self.page).as_posix() for f in self.page.rglob("*") if f.is_file()} - {"service.js"}
        self.assertEqual(gardes, presents)
        self.assertIn("tournee-moteur.js", gardes)

    def test_le_moteur_est_verifie_par_empreinte(self):
        service = (self.page / "service.js").read_text(encoding="utf-8")
        version = re.search(r'PYODIDE = "([^"]+)"', (self.page / "demo-moteur.js").read_text(encoding="utf-8"))[1]
        for nom, empreinte in construire.EMPREINTES.items():
            self.assertIn(json.dumps([version + nom, empreinte]), service)
            self.assertRegex(empreinte, r"^sha384-[A-Za-z0-9+/]{64}$")


if __name__ == "__main__":
    unittest.main()
