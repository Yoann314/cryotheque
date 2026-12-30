"""Essais de l'interface qui tournent dans Node.js, sans navigateur."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from programme import serveur

RACINE = Path(__file__).resolve().parents[1]


class ScriptsInterface(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_scripts(self):
        for nom in ("accueil_demo", "chargement", "interface_facade", "mode_telephone", "preferences_scope", "saisies", "temperature"):
            with self.subTest(nom):
                # Le script passe par l'entrée standard : le Python isolé de Windows ne transmet pas toujours les chemins accentués.
                r = subprocess.run([shutil.which("node")], input=(RACINE / f"tests/test_{nom}.cjs").read_bytes(), cwd=RACINE, capture_output=True)
                self.assertEqual(r.returncode, 0, r.stderr.decode())

    def test_un_texte_deja_ecrit_ne_se_colle_pas_a_un_autre(self):
        """texteBrut et terme rendent un objet : mis dans une phrase, il s'y écrit « [object Object] »."""
        fautes = [f"{f.name}:{i}" for f in sorted((RACINE / "interface").glob("*.js"))
                  for i, ligne in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
                  if re.search(r"\$\{(texteBrut|terme)\(|[\"'`] ?\+ ?(texteBrut|terme)\(", ligne)]
        self.assertEqual([], fautes)

    def test_la_garde_du_chargement_passe_en_premier(self):
        page = serveur.lire_interface("index.html").decode()
        scripts = [ligne.split('src="')[1].split('"')[0] for ligne in page.splitlines() if "<script" in ligne]
        self.assertEqual(scripts[0], "chargement.js")
        self.assertLess(page.index("chargement.js"), page.index("style.css"))
        self.assertEqual([], [s for s in scripts if f"/{s}" not in serveur.FICHIERS])
