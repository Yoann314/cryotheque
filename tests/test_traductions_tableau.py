"""Les commandes du tableau sont traduites dans les six langues."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest


class TraductionsTableau(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_commandes_du_tableau(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        fichiers = {nom: (interface / nom).read_text(encoding="utf-8")
                    for nom in ("langues.js", "langues-v2.js", "langues-complement.js")}
        script = """
          const vm = require('node:vm'), assert = require('node:assert/strict');
          const fichiers = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
          const document = { documentElement: {}, querySelectorAll: () => [], getElementById: () => null };
          const contexte = vm.createContext({document, navigator: {language: 'fr'}, window: {},
            localStorage: {getItem: () => null}});
          for (const nom of ['langues.js', 'langues-v2.js', 'langues-complement.js'])
            vm.runInContext(fichiers[nom], contexte);
          const cles = ['Aucun', 'Cellule sélectionnée', 'Tubes sélectionnés', 'Tout désélectionner',
            'Toutes les salles', 'Ajouter un appareil', 'Appliquer la ligne', 'Motif de refus ligne',
            'Colonnes', 'Trier par', 'Première place libre', 'Nouveau tube…', 'Ajouter le tube',
            'Couleur du bouchon', 'Sans couleur', 'Ouvrir la fiche du tube', 'Afficher la colonne',
            'Monter', 'Descendre', 'Glisser pour déplacer', 'à moi', 'Supprimer cette colonne personnelle',
            'Nouvelle colonne', 'Tout afficher', 'Nom seul', 'Ordre par défaut', 'Vue partagée',
            'Choisir une vue', 'Nom de la vue', 'Partager', 'Supprimer la vue partagée'];
          for (const langue of ['en', 'de', 'es', 'zh', 'ko']) {
            vm.runInContext('langueCryo = ' + JSON.stringify(langue), contexte);
            for (const cle of cles) {
              const texte = vm.runInContext('traduire(' + JSON.stringify(cle) + ')', contexte);
              assert.ok(texte && texte !== cle, langue + ': ' + cle);
              const entree = vm.runInContext('TEXTES[' + JSON.stringify(langue) + '][' + JSON.stringify(cle) + ']', contexte);
              assert.equal(texte, entree, langue + ': ' + cle);
            }
          }
        """
        resultat = subprocess.run([shutil.which("node"), "-e", script],
                                  input=json.dumps(fichiers), text=True, capture_output=True)
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
