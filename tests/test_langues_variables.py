"""Les variables et modèles fournis ont des libellés dans les six langues."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from modeles.generateur import catalogue
from programme import variables


def vocabulaire():
    """La table CryoTermes de l'interface : terme français → [en, de, es, zh, ko]."""
    texte = (Path(__file__).resolve().parents[1] / "interface/langues-complement.js").read_text(encoding="utf-8")
    bloc = texte.split("window.CryoTermes = {", 1)[1].split("\n  };", 1)[0]
    return {json.loads(cle): json.loads(f"[{valeurs}]")
            for cle, valeurs in re.findall(r'^    ("(?:[^"\\]|\\.)*"): \[(.*)\],?$', bloc, re.M)}


class LanguesVariables(unittest.TestCase):
    def test_vocabulaire_d_usine_traduit(self):
        """Ce que l'application fournit (formats, tubes, types, champs, choix, palettes) se lit dans les cinq langues."""
        table = vocabulaire()
        for terme, valeurs in table.items():
            self.assertEqual(len(valeurs), 5, terme)
            for valeur in valeurs:
                self.assertTrue(valeur.strip(), terme)
                self.assertEqual(terme.count("{"), valeur.count("{"), terme)
        attendus = {t[1][0] for t in catalogue.TYPES_TUBES} | {g[1][0] for g in catalogue.GABARITS_BOITES}
        attendus |= {r[1][0] for r in catalogue.RACKS_SPECIAUX}
        attendus |= {c[0][0] for c in catalogue.CATEGORIES_TAGS} | {c[4][0] for c in catalogue.CATEGORIES_TAGS}
        attendus |= {nom for couleurs in catalogue.PALETTES.values() for nom, *_ in couleurs}
        for nom, champs in catalogue.TYPES_ECHANTILLONS:
            attendus.add(nom[0])
            for _, libelle, _, _, choix in champs:
                attendus.add(libelle[0])
                attendus |= {c.strip() for c in (choix or "").split(",")}
        motifs = [re.compile("^" + "(.+)".join(map(re.escape, re.split(r"\{\*?\}", t))) + "$") for t in table if "{" in t]
        # Les sigles et les noms propres s'écrivent pareil partout (PFA, RNAlater, TA…).
        manquants = sorted(t for t in attendus if re.search(r"[a-zà-ÿ]{3}", t) and t not in table and t != "RNAlater"
                           and not any(m.match(t) for m in motifs))
        self.assertFalse(manquants, manquants)

    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_libelles_fournis_traduits(self):
        libelles = {lib[0] for _, champs in catalogue.TYPES_ECHANTILLONS for _, lib, *_ in champs}
        for modele in variables.modeles_depart(True):
            libelles.add(modele["nom"])
            libelles.update(c[1] for c in modele["definitions"])
        script = """
const fs = require('fs'), vm = require('vm');
const c = {navigator: {language: 'en'}, localStorage: {getItem: () => null},
  window: {}, document: {documentElement: {}, querySelectorAll: () => [], getElementById: () => null}};
vm.createContext(c);
for (const f of ['interface/langues.js', 'interface/langues-v2.js', 'interface/langues-complement.js'])
  vm.runInContext(fs.readFileSync(f, 'utf8'), c);
const libelles = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const langue of ['en', 'de', 'es', 'zh', 'ko']) {
  const manquants = vm.runInContext(`JSON.stringify(${JSON.stringify(libelles)}.filter(x =>
    !TEXTES['${langue}'][x] && !(TEXTES.en[x] && TEXTES['${langue}'][TEXTES.en[x]])))`, c);
  if (manquants !== '[]') throw Error(langue + ': ' + manquants);
}
"""
        resultat = subprocess.run([shutil.which("node"), "-e", script],
                                  input=json.dumps(sorted(libelles)), text=True, capture_output=True,
                                  cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
