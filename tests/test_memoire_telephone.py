"""Un téléphone ferme la page qui prend trop de mémoire : les images de la 3D y restent bornées."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

INTERFACE = Path(__file__).resolve().parents[1] / "interface"


class MemoireTelephone(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_images_bornees_et_liberees(self):
        code = r'''
import assert from "node:assert/strict";
let telephone = true;
globalThis.memoireComptee = () => telephone;
globalThis.document = { documentElement: { dataset: {} }, createElement: () => ({ width: 0, height: 0,
  getContext: () => new Proxy({}, { get: (_, n) => n === "measureText" ? () => ({ width: 10 }) : () => {}, set: () => true }) }) };
const o = await import("./3d/outils.js");
const points = ({ c }) => c.width * c.height;
assert.ok(points(o.creerToile(2000, 1500)) <= 101_000);
// Une étiquette ne se dessine qu'à son premier affichage, une seule fois ; les autres ne pèsent rien.
let dessins = 0;
for (let i = 0; i < 400; i++) o.toile("t" + i, 600, 400, () => { dessins++; });
assert.equal(dessins, 0, "une étiquette jamais montrée n'est pas dessinée");
for (let i = 0; i < 400; i++) assert.ok(o.toile("t" + i, 600, 400, () => {}).image.width > 0);
for (let i = 0; i < 400; i++) assert.ok(o.toile("t" + i, 600, 400, () => {}).image.width > 0);
assert.equal(dessins, 400);
const scene = { traverse: (f) => f({ material: { map: o.toile("vue", 600, 400, () => {}) } }) };
o.scenesVues.add(scene);
const cachee = o.toile("cachee", 600, 400, () => {}), visible = o.toile("vue", 600, 400, () => {});
assert.ok(cachee.image.width > 0 && visible.image.width > 0);
const jamais = o.toile("jamais", 600, 400, () => { throw new Error("dessinée pour être libérée"); });
o.alleger();
assert.equal(cachee.image.width, 0, "une image que rien ne montre est rendue");
assert.ok(visible.image.width > 0, "une image montrée reste");
assert.notEqual(o.toile("jamais", 600, 400, () => {}), jamais, "une étiquette sans image sort aussi de la réserve");
const erreurs = console.error; let signalee = 0; console.error = () => { signalee++; };
assert.ok(o.toile("ratée", 60, 40, () => { throw new Error("dessin"); }).image.width > 0, "un dessin manqué n'arrête pas la vue");
console.error = erreurs; assert.equal(signalee, 1);
telephone = false;
assert.equal(points(o.creerToile(100, 50)), 100 * 50 * 4, "un ordinateur garde sa finesse");
'''
        r = subprocess.run([shutil.which("node"), "--input-type=module"], input=code, text=True, encoding="utf-8",
                           capture_output=True, cwd=INTERFACE)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_les_reglages_du_telephone_ne_dependent_pas_de_l_inventaire(self):
        """preferences.js réécrit les clés « cryotheque- » : lues avant lui, elles ne seraient jamais retrouvées."""
        cles = re.findall(r'CLE\w* = "([^"]+)"', (INTERFACE / "mode-telephone.js").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cles), 3)
        self.assertFalse([c for c in cles if c.startswith("cryotheque-")])

    def test_une_boite_s_ouvre_a_plat_et_le_bouton_se_voit(self):
        mode = (INTERFACE / "mode-telephone.js").read_text(encoding="utf-8")
        self.assertIn('localStorage.getItem(CLE_BOITE) !== "3d"', mode)
        self.assertEqual(mode.count("choixVue())"), 2, "liste et plan de boîte")
        self.assertIn("ModeTelephone.choixVue()", (INTERFACE / "vue3d.js").read_text(encoding="utf-8"))

    def test_la_visite_du_telephone_est_courte(self):
        etapes = re.findall(r"telephone: (true|\"seul\")", (INTERFACE / "visite.js").read_text(encoding="utf-8"))
        self.assertEqual(len(etapes), 5)
        styles = (INTERFACE / "style.css").read_text(encoding="utf-8")
        for regle in re.findall(r"([^{}]*)\{[^{}]*display:\s*none", styles):
            self.assertNotRegex(regle, r"#visite-guidee(?![\w-])")
