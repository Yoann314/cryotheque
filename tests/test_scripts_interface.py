"""Essais de l'interface qui tournent dans Node.js, sans navigateur."""
import shutil
import subprocess
import unittest
from pathlib import Path

from programme import serveur

RACINE = Path(__file__).resolve().parents[1]


class ScriptsInterface(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_scripts(self):
        for nom in ("chargement", "interface_facade", "preferences_scope", "saisies", "temperature"):
            with self.subTest(nom):
                # Le script passe par l'entrée standard : le Python isolé de Windows ne transmet pas toujours les chemins accentués.
                r = subprocess.run([shutil.which("node")], input=(RACINE / f"tests/test_{nom}.cjs").read_bytes(), cwd=RACINE, capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr.decode())

    def test_la_garde_du_chargement_passe_en_premier(self):
        page = serveur.lire_interface("index.html").decode()
        scripts = [ligne.split('src="')[1].split('"')[0] for ligne in page.splitlines() if "<script" in ligne]
        self.assertEqual(scripts[0], "chargement.js")
        self.assertLess(page.index("chargement.js"), page.index("style.css"))
        self.assertEqual([], [s for s in scripts if f"/{s}" not in serveur.FICHIERS])
