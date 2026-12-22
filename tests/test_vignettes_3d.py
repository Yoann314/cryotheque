"""Contrat du moteur de vignettes, sans navigateur ni carte graphique."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
class Vignettes3D(unittest.TestCase):
    def test_cache_file_repli_et_changement_de_palette(self):
        source = (Path(__file__).resolve().parents[1] / "interface/3d/vignettes.js").read_text()
        source = source.replace('import * as THREE from "../lib/three.module.min.js";', '')
        source = source.replace('import { RoomEnvironment } from "../lib/RoomEnvironment.js";', '')
        source = source.replace('import { cadrerVignette, sansCibles, vider } from "./outils.js";', '')
        source = source.replace('import(`./${chemin}`)', 'Promise.resolve(apercusTest)')
        source = source.replace('export async function vignette3d', 'async function vignette3d')
        source = source.replace('export function placerVignette3d', 'function placerVignette3d')
        simulation = r'''
import assert from "node:assert/strict";
let constructions = 0, rendus = 0, liberes = 0, erreurWebGL = false, erreurRendu = false;
const fonctions = {}, zones = [];
let palette = ["#ffffff", "#999999"];
class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.className = "";
    this.classList = { remove: () => {} }; }
  setAttribute() {}
  replaceChildren(...enfants) { this.children = enfants; }
}
const document = { documentElement: { dataset: {} }, createElement: (tag) => new Element(tag),
  querySelectorAll: () => zones, getElementById: () => null };
const window = { devicePixelRatio: 2, CryoPalettes: { fond3d: () => palette },
  requestIdleCallback: (f) => setTimeout(f, 0), addEventListener: (n, f) => { fonctions[n] = f; } };
const fetch = async (url) => ({ ok: true, json: async () => url.includes("catalogue")
  ? { objets: [{ id: "exemple" }] } : { tubes: {} } });
const apercusTest = { apercus: { exemple: () => ({ isObject3D: true }) } };
const cadrerVignette = () => {};
const sansCibles = (f) => f();
const vider = () => { liberes++; };
class Vector3 { set() {} }
class Scene { add() {} }
class Box3 { setFromObject() { return this; } getCenter() { return {x: 0, y: 0, z: 0}; }
  getSize() { return {length: () => 2}; } }
class Lumiere { constructor() { this.position = new Vector3(); } }
class Camera { constructor() { this.position = new Vector3(); } lookAt() {} }
class WebGLRenderer {
  constructor() { if (erreurWebGL) throw Error("WebGL indisponible"); constructions++;
    this.domElement = {toDataURL: () => "data:image/png;base64,QQ=="}; }
  setPixelRatio() {} setClearColor() {} setSize() {} render() { if (erreurRendu) throw Error("rendu impossible"); rendus++; }
}
class PMREMGenerator { fromScene() { return {texture: {}}; } dispose() {} }
class RoomEnvironment {}
const THREE = { WebGLRenderer, PMREMGenerator, Scene, HemisphereLight: Lumiere,
  DirectionalLight: Lumiere, Box3, Vector3, PerspectiveCamera: Camera };
'''
        verification = r'''
erreurWebGL = true;
const pictogramme = new Element("svg");
const repliSansWebGL = placerVignette3d("exemple", pictogramme);
await new Promise((f) => setTimeout(f, 20));
assert.equal(repliSansWebGL.children[0], pictogramme);
erreurWebGL = false;
const [a, b] = await Promise.all([vignette3d("exemple"), vignette3d("exemple")]);
assert.notEqual(a, b);
assert.equal(a.src, b.src);
assert.equal(constructions, 1);
assert.equal(rendus, 1);
assert.equal(liberes, 1);
palette = ["#000000"];
await vignette3d("exemple");
assert.equal(constructions, 1);
assert.equal(rendus, 2);
const repli = new Element("svg");
const zone = placerVignette3d("inconnu", repli);
await new Promise((f) => setTimeout(f, 20));
assert.equal(zone.children[0], repli);
erreurRendu = true;
const sansWebGL = placerVignette3d("exemple", repli, { taille: 120 });
await new Promise((f) => setTimeout(f, 20));
assert.equal(sansWebGL.children[0], repli);
assert.equal(liberes, 3);
erreurRendu = false;
const autre = placerVignette3d("exemple", repli);
zones.push(autre);
await new Promise((f) => setTimeout(f, 20));
palette = ["#123456"];
fonctions["cryo-palette"]();
await new Promise((f) => setTimeout(f, 20));
assert.equal(rendus, 3);
'''
        resultat = subprocess.run([shutil.which("node"), "--input-type=module"],
                                  input=simulation + source + verification, text=True, capture_output=True)
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
