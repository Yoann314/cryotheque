import assert from "node:assert/strict";
import { Box3, BoxGeometry, Group, Mesh, PerspectiveCamera, Vector3 } from "../interface/lib/three.module.min.js";
import { cadrerVignette } from "../interface/3d/outils.js";
import { animerEffetFroid, creerEffetFroid } from "../interface/3d/froid.js";
import { GRILLES_PORTOIRS, trouPortoir } from "../interface/3d/objets/portoirs.js";

import { ficheTiroirs } from "../interface/3d/objets/electromenager.js";
import { decrireAppareil } from "../interface/3d/objets/plan-appareil.js";

const congelateur = ficheTiroirs();
assert.deepEqual(congelateur.rangees_tiroirs.map(r => r.length), [2, 2, 2, 2, 2]);
const tiroirs = decrireAppareil(congelateur).etages.flatMap(e => e.racks);
assert.equal(tiroirs.length, 10);
for (const rack of tiroirs)
  assert.deepEqual(rack.tiroirs[0].places.map(p => p.couche), [0, 0, 0, 1, 1, 1, 2, 2, 2]);

const objet = new Group(), camera = new PerspectiveCamera(30, 1, 0.1, 100);
const corps = new Mesh(new BoxGeometry(4, 1, 2)), couvercle = new Mesh(new BoxGeometry(4, 0.2, 2));
objet.add(corps, couvercle);
camera.position.set(3, 5, 9);
camera.lookAt(0, 0, 0);
for (const hauteur of [0.6, 2, 4, 0.6]) {
  couvercle.position.y = hauteur;
  objet.rotation.y = hauteur;
  cadrerVignette(camera, objet, 220, 150);
  const cadre = new Box3();
  for (const piece of objet.children) {
    const points = piece.geometry.attributes.position;
    for (let i = 0; i < points.count; i++)
      cadre.expandByPoint(new Vector3().fromBufferAttribute(points, i).applyMatrix4(piece.matrixWorld).project(camera));
  }
  const taille = cadre.getSize(new Vector3()), centre = cadre.getCenter(new Vector3());
  assert(Math.hypot(centre.x, centre.y) < 1e-6);
  assert(Math.abs(Math.max(taille.x, taille.y) - 1.86) < 1e-6);
}

const grille = { ...GRILLES_PORTOIRS["portoir-ouvert"], nx:3, nz:26 };
assert(trouPortoir(grille, "Z3"));
assert(!trouPortoir(grille, "Z4"));

globalThis.document = { createElement: () => ({ getContext: () => ({
  createRadialGradient: () => ({ addColorStop() {} }), fillRect() {}
}) }) };
const effet = creerEffetFroid(new Group(), "azote", { x:0, y:4, z:0, rayon:2, sol:-4 });
assert(animerEffetFroid(effet, 1, 12000, false));
const positions = effet.couches[0].points.geometry.attributes.position.array;
const avant = positions.slice();
assert(animerEffetFroid(effet, 1, 12200, false));
assert.notDeepEqual(avant, positions);
assert(!animerEffetFroid(effet, 0, 12500, false));
assert(!effet.nuage.visible);
