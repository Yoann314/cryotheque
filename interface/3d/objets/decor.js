/* Décor de la salle 3D : ce qui entoure les appareils sans contenir d'échantillons inventoriés.
 * Paillasse garnie (plaques, flasques, boîtes de Petri), incubateurs à CO₂ superposés, armoire de
 * sécurité, placard à rideaux, étagère en fil chromé. Pas de mur derrière les appareils.
 *
 * Rien n'est cliquable : le décor ne gêne ni le survol ni les clics des appareils. Il est construit
 * une fois, puis seulement replacé quand la rangée d'appareils change de largeur.
 * Échelle des appareils : 1 unité = 13 cm.
 */
import * as THREE from "../../lib/three.module.min.js";
import { UNITE_CM } from "../dimensions.js";
import { armoireSecurite, etagereFil, incubateursSuperposes, paillasse, placardRideaux } from "./meubles.js";

const CM = 1 / UNITE_CM;
const ECART = 40 * CM;       // entre deux meubles

/** Construit le décor. Les meubles sont rangés en deux ailes, de part et d'autre de la rangée. */
export function construireDecor() {
  const g = new THREE.Group();
  g.name = "decor";
  // Aile gauche, de droite à gauche : armoire de sécurité, paillasse de culture, étagère.
  const gauche = new THREE.Group();
  let x = 0;
  for (const [objet, largeur] of [[armoireSecurite({ type: "inflammables" }), 119.5], [paillasse({ l: 180 }), 180],
    [etagereFil({ l: 91 }), 91]]) {
    x -= largeur * CM;
    objet.position.x = x;
    gauche.add(objet);
    x -= ECART;
  }
  gauche.userData.largeur = -x;
  // Aile droite, de gauche à droite : incubateurs superposés, placard à rideaux.
  const droite = new THREE.Group();
  x = 0;
  for (const [objet, largeur] of [[incubateursSuperposes(), 64], [placardRideaux({ ouverture: 0.35 }), 120]]) {
    objet.position.x = x;
    droite.add(objet);
    x += largeur * CM + ECART;
  }
  droite.userData.largeur = x;

  g.add(gauche, droite);
  g.userData = { gauche, droite };
  // Les meubles reçoivent et projettent des ombres comme les appareils, sans être des cibles.
  g.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  return g;
}

/** Replace le décor autour d'une rangée qui va de x0 à x1, au sol sol. */
export function placerDecor(decor, { x0, x1, sol }) {
  const { gauche, droite } = decor.userData;
  gauche.position.set(x0 - ECART, sol, 0);
  droite.position.set(x1 + ECART, sol, 0);
}
