import shutil
import subprocess
import unittest
from pathlib import Path


class Codes(unittest.TestCase):
    def test_scan_verifie_inventaire_et_code_historique(self):
        source = (Path(__file__).resolve().parents[1] / "interface/app.js").read_text(encoding="utf-8")
        self.assertIn("code.inventaire !== document.querySelector", source)
        self.assertIn('confirmer("Ancien code sans inventaire"', source)

    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_codes_identifies(self):
        racine = Path(__file__).resolve().parents[1]
        resultat = subprocess.run([shutil.which("node")], input=(racine / "tests/test_codes.cjs").read_bytes(),
                                  cwd=racine, capture_output=True)
        self.assertEqual(resultat.returncode, 0, resultat.stderr.decode())
