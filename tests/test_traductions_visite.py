"""Vérifie les traductions de chaque étape de la visite guidée."""
from pathlib import Path
import json
import shutil
import subprocess
import unittest


class TraductionsVisite(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_toutes_les_etapes_dans_les_cinq_langues(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        donnees = {nom: (interface / nom).read_text(encoding="utf-8")
                   for nom in ("visite.js", "langues-complement.js")}
        script = """
          const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
          const d = JSON.parse(fs.readFileSync(0, 'utf8'));
          const langues = Object.fromEntries(['en','de','es','zh','ko'].map(l => [l, {}]));
          vm.runInNewContext(d['langues-complement.js'], { TEXTES: langues, window: {}, appliquerLangue() {} });
          const textes = [...d['visite.js'].matchAll(/(?:titre|texte): "([^"]+)"/g)].map(m => m[1]);
          assert.ok(textes.length >= 20);
          for (const texte of [...textes, 'Passer la visite', "C'est parti →", 'Commencer']) {
            for (const [langue, traductions] of Object.entries(langues)) {
              assert.ok(traductions[texte], langue + ': ' + texte);
            }
          }
        """
        resultat = subprocess.run([shutil.which("node"), "-e", script],
                                 input=json.dumps(donnees), text=True, capture_output=True)
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
