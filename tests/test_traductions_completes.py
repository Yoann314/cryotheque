"""Chaque message du serveur et chaque texte fixe de la page existe dans les six langues."""

import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
FICHIERS = ("langues.js", "langues-v2.js", "langues-complement.js")
# Outils en ligne de commande, jamais affichés dans l'interface.
HORS_INTERFACE = {"cli.py", "mcp.py", "migration.py", "initialisation.py"}
CLE = r'("(?:[^"\\]|\\.)*")\s*:'


def forme(texte):
    return re.sub(r"\{[^}]*\}", "{}", texte).strip()


def messages_serveur():
    for fichier in sorted((RACINE / "programme").glob("*.py")):
        if fichier.name in HORS_INTERFACE:
            continue
        for n in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if not (isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "Erreur"):
                continue
            for a in n.args:
                if isinstance(a, ast.JoinedStr):
                    texte = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in a.values)
                elif isinstance(a, ast.Constant) and isinstance(a.value, str):
                    texte = a.value
                else:
                    continue
                if " " in texte.strip() and re.search(r"[a-zà-ÿ]{3}", texte.replace("{}", "")):
                    yield f"{fichier.name}:{n.lineno}", texte


class TraductionsCompletes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources = [(RACINE / "interface" / f).read_text(encoding="utf-8") for f in FICHIERS]
        cls.cles = {forme(json.loads(c)) for s in sources for c in re.findall(CLE, s)}
        complement = sources[2]
        table = complement[complement.index("  const phrases = {"):]
        cls.phrases = [(json.loads(c), json.loads(v)) for c, v in
                       re.findall(r'^    ' + CLE + r' (\[.*\]),$', table[:table.index("\n  };")], re.M)]

    def test_messages_du_serveur(self):
        manquants = [f"{ou} {t}" for ou, t in messages_serveur() if forme(t) not in self.cles]
        self.assertEqual([], manquants)

    def test_textes_de_la_page(self):
        page = (RACINE / "interface" / "index.html").read_text(encoding="utf-8")
        textes = set(re.findall(r'data-i18n(?:-title|-placeholder|-aria-label)?="([^"]+)"', page))
        self.assertTrue(textes)
        self.assertEqual([], sorted(t for t in textes if forme(t.replace("&amp;", "&")) not in self.cles))

    def test_chaque_phrase_a_cinq_langues_et_ses_variables(self):
        self.assertGreater(len(self.phrases), 900)
        for source, valeurs in self.phrases:
            self.assertEqual(5, len(valeurs), source)
            for valeur in filter(None, valeurs):
                self.assertEqual(len(re.findall(r"\{#?\}", source)), len(re.findall(r"\{\d?\}", valeur)), source)

    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_mots_des_boutons_dans_la_bonne_table(self):
        """« Bouchons » n'était traduit que dans le vocabulaire des échantillons : le bouton restait en français."""
        script = """
const fs = require('fs'), vm = require('vm');
const c = {navigator: {language: 'en'}, localStorage: {getItem: () => 'en'}, window: {},
  document: {documentElement: {}, querySelectorAll: () => [], getElementById: () => null}};
vm.createContext(c);
for (const f of ['interface/langues.js', 'interface/langues-v2.js', 'interface/langues-complement.js']) vm.runInContext(fs.readFileSync(f, 'utf8'), c);
c.mots = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify(vm.runInContext(`mots.filter((m) => ["en", "de", "es", "zh", "ko"].some((l) => { langueCryo = l;
  return TEXTES[l][m] === undefined && TEXTES[l][TEXTES.en[m]] === undefined && traduire(m) === m; }))`, c)));
"""
        mots = set()
        for f in (RACINE / "interface").glob("*.js"):
            if not f.name.startswith("langues"):
                source = f.read_text(encoding="utf-8")
                mots |= {json.loads(m) for m in re.findall(r'traduire\(\s*' + CLE.rstrip(":") + r'\s*[),]', source)}
                for paire in re.findall(r'traduire\([^()]{0,80}\?\s*' + CLE.rstrip(":") + r'\s*:\s*' + CLE.rstrip(":"), source):
                    mots |= {json.loads(m) for m in paire}
        mots = sorted(m for m in mots - {"Place"} if re.search(r"[^\W\d_]{3}", m))   # « Place 3 » se dit aussi en anglais
        self.assertGreater(len(mots), 400)
        r = subprocess.run([shutil.which("node"), "-e", script], cwd=RACINE, text=True, encoding="utf-8", capture_output=True, input=json.dumps(mots))
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual([], json.loads(r.stdout))

    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_phrases_variables_vraiment_traduites(self):
        """Chaque phrase à trous, remplie, sort traduite ; un signe en tête (＋, ✓) ne l'empêche pas."""
        script = """
const fs = require('fs'), vm = require('vm');
const c = {navigator: {language: 'en'}, localStorage: {getItem: () => 'en'}, window: {},
  document: {documentElement: {}, querySelectorAll: () => [], getElementById: () => null}};
vm.createContext(c);
for (const f of ['interface/langues.js', 'interface/langues-v2.js', 'interface/langues-complement.js']) vm.runInContext(fs.readFileSync(f, 'utf8'), c);
const {cles, signes} = JSON.parse(fs.readFileSync(0, 'utf8')), restes = [];
for (const k of cles) {
  const plein = k.replace(/\\{#?\\}/g, '12');
  c.x = plein;
  if (vm.runInContext('traduirePhrase(x)', c) === undefined) restes.push(k);
}
for (const [signe, k] of signes) { c.x = signe + ' ' + k; const r = vm.runInContext('traduire(x)', c); if (r === c.x || !r.startsWith(signe)) restes.push(c.x); }
console.log(JSON.stringify(restes));
"""
        source = (RACINE / "interface/langues-complement.js").read_text(encoding="utf-8")
        cles = [json.loads(k) for k in re.findall(r'^    ' + CLE + r' \[', source, re.M)]
        cles = [k for k in cles if re.search(r"\{#?\}", k)]
        source_termes = source.split("window.CryoTermes = {", 1)[1].split("\n  };", 1)[0]
        cles = [k for k in cles if json.dumps(k, ensure_ascii=False) + ":" not in source_termes]
        self.assertGreater(len(cles), 400)
        r = subprocess.run([shutil.which("node"), "-e", script], cwd=RACINE, text=True, encoding="utf-8", capture_output=True,
                           input=json.dumps(dict(cles=cles, signes=[["✓", "Tout est là"], ["＋", "Suivre une boîte"]])))
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual([], json.loads(r.stdout))


if __name__ == "__main__":
    unittest.main()
