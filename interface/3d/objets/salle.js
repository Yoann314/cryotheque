/* Emplacements libres de la salle : place au sol pour un nouvel appareil ou une cuve. */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, panneau, teintesTheme } from "../outils.js";

/** Rectangle aux coins arrondis, à plat sur le sol (plan XZ). */
function formeArrondie(l, p, r) {
  const f = new THREE.Shape();
  f.moveTo(-l / 2 + r, -p / 2); f.lineTo(l / 2 - r, -p / 2); f.quadraticCurveTo(l / 2, -p / 2, l / 2, -p / 2 + r);
  f.lineTo(l / 2, p / 2 - r); f.quadraticCurveTo(l / 2, p / 2, l / 2 - r, p / 2);
  f.lineTo(-l / 2 + r, p / 2); f.quadraticCurveTo(-l / 2, p / 2, -l / 2, p / 2 - r);
  f.lineTo(-l / 2, -p / 2 + r); f.quadraticCurveTo(-l / 2, -p / 2, -l / 2 + r, -p / 2);
  return f;
}

/**
 * Emplacement libre au bout de la rangée : une simple empreinte au sol (dalle claire, contour en
 * pointillés, « + » au centre) et la même pastille de nom que les appareils. Pas de volume coloré :
 * il ne doit pas voler la vedette aux appareils. Un clic n'importe où dessus ouvre « Nouvel appareil ».
 */
export function construireEmplacementAjout(largeur) {
  const g = new THREE.Group();
  const prof = 3.1, hauteur = 4.2, theme = teintesTheme(), encre = theme.vif;
  const cible = { type: "ajout_appareil", seulementSalle: true, texte: traduire("Ajouter un appareil") };
  // Zone cliquable invisible : toute la hauteur d'un appareil.
  const volume = new THREE.Mesh(new THREE.BoxGeometry(largeur, hauteur, prof), new THREE.MeshBasicMaterial({ visible: false }));
  volume.position.set(largeur / 2, hauteur / 2, -prof / 2);
  g.add(cliquable(volume, cible));
  // Dalle : un peu plus claire que le sol, à peine surélevée.
  const forme = formeArrondie(largeur, prof, 0.28);
  const dalle = new THREE.Mesh(new THREE.ShapeGeometry(forme, 12),
    new THREE.MeshStandardMaterial({ color: "#eef3f6", roughness: 0.85, transparent: true, opacity: 0.9 }));
  dalle.rotation.x = -Math.PI / 2; dalle.position.set(largeur / 2, 0.012, -prof / 2); dalle.receiveShadow = true;
  g.add(cliquable(dalle, cible));
  // Contour en pointillés, couleur de l'encre des étiquettes.
  const points = forme.getPoints(16).map((p) => new THREE.Vector3(p.x, 0, p.y));
  const contour = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(points),
    new THREE.LineDashedMaterial({ color: encre, dashSize: 0.22, gapSize: 0.14, transparent: true, opacity: 0.55 }));
  contour.computeLineDistances();
  contour.position.set(largeur / 2, 0.02, -prof / 2);
  g.add(contour);
  // « + » dessiné au sol, dans un cercle.
  const plus = new THREE.Group();
  const anneau = new THREE.Mesh(new THREE.RingGeometry(0.42, 0.48, 48),
    new THREE.MeshBasicMaterial({ color: encre, transparent: true, opacity: 0.5 }));
  plus.add(anneau);
  for (const [l, h] of [[0.5, 0.06], [0.06, 0.5]]) {
    const barre = new THREE.Mesh(new THREE.PlaneGeometry(l, h), new THREE.MeshBasicMaterial({ color: encre, transparent: true, opacity: 0.55 }));
    plus.add(barre);
  }
  plus.rotation.x = -Math.PI / 2; plus.position.set(largeur / 2, 0.025, -prof / 2);
  g.add(plus);
  // Pastille au-dessus, comme le nom des appareils (taille constante à l'écran : vue3d.js).
  const titre = panneau(`+  ${traduire("Ajouter un appareil")}`, { taille: 0.68, fond: theme.enseigne, encre: theme.encreEnseigne, rayon: 16 });
  // Ancrée par son bord gauche au-dessus de la dalle : elle s'étend vers la droite, dans le vide,
  // et ne chevauche jamais l'étiquette de l'appareil voisin (à gauche).
  titre.center.set(0, 0.5);
  titre.position.set(0.15, 3.2, -prof / 2);
  titre.userData.aspect = titre.scale.x / titre.scale.y;
  g.userData.titre = titre;
  g.add(cliquable(titre, cible));
  return g;
}
