import assert from "node:assert/strict";
import { Box3, Vector3 } from "../interface/lib/three.module.min.js";
import { construireBoite, hauteurBoiteFermee } from "../interface/3d/objets/boite.js";
import { placeMicro } from "../interface/3d/objets/tubes.js";

globalThis.document = { createElement: () => ({ getContext: () => new Proxy({
  measureText: () => ({ width: 20 })
}, { get: (obj, cle) => obj[cle] || (() => {}) }) }) };

for (const capacite of [6,12,24,48,96,384,"deep"]) {
  const b = { plaque:capacite === "deep" ? "deep" : "oui", capacite:capacite === "deep" ? 96 : capacite };
  const plaque = construireBoite(b);
  const taille = new Box3().setFromObject(plaque).getSize(new Vector3());
  assert(taille.z < taille.x * 0.72);
  assert(Math.abs(taille.y - hauteurBoiteFermee(b)) < 0.02);
  let puits = false;
  plaque.traverse(o => {
    const trous = o.geometry?.parameters?.shapes?.holes;
    if (trous?.length === b.capacite || (o.isInstancedMesh && o.count === b.capacite)) puits = true;
  });
  assert(puits, "Puits manquants sur la plaque " + capacite);
}
for (const [petit, nombre] of [[false,7],[true,3]]) {
  const couche = Array.from({length:nombre}, (_, i) => placeMicro(i,petit));
  assert.equal(new Set(couche.map(p => p.y)).size,1);
  assert.equal(new Set(couche.map(p => p.x + "," + p.z)).size,nombre);
  assert(placeMicro(nombre,petit).y > couche[0].y);
}
