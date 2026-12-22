/* Contenu d'exemple de l'aperçu d'un nouvel appareil : boîtes de cônes, bouteilles, boîtes de tubes.
 * Il donne l'échelle pendant que l'on compose l'intérieur ; rien n'est enregistré. */
import * as THREE from "../../lib/three.module.min.js";
import { PAS_PLACE, UNITE_CM } from "../dimensions.js";
import { matiere, pave } from "../outils.js";
import { construireBoite, hauteurBoiteFermee } from "./boite.js";
import { construireObjetPose } from "./objet-pose.js";

const CM = 1 / UNITE_CM;

/** Boîte de 96 cônes de pipette : socle coloré, cônes visibles, couvercle transparent (12 × 8,5 × 9 cm). */
export function boiteCones(couleur = "#2f7fd1") {
  const g = new THREE.Group(), l = 12 * CM, p = 8.5 * CM, socle = 5 * CM, haut = 9 * CM;
  const base = pave(l, socle, p, matiere(couleur, { roughness: 0.45 }), { rayon: 0.03 });
  base.position.y = socle / 2;
  const plaque = pave(l * 0.94, 0.02, p * 0.92, matiere("#f4f7f9", { roughness: 0.4 }));
  plaque.position.y = socle + 0.01;
  const cones = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.026, 0.02, 2.4 * CM, 8), matiere("#ffd75e", { roughness: 0.35 }), 96);
  const m = new THREE.Matrix4();
  for (let i = 0; i < 96; i++) cones.setMatrixAt(i, m.makeTranslation(((i % 12) - 5.5) * 0.9 * CM, socle + 1.2 * CM, (Math.floor(i / 12) - 3.5) * 0.9 * CM));
  const couvercle = pave(l * 0.98, haut - socle, p * 0.98, matiere("#dcebf3", { roughness: 0.15, transparent: true, opacity: 0.32, depthWrite: false }), { rayon: 0.04, ombre: false });
  couvercle.position.y = (haut + socle) / 2;
  g.add(base, plaque, cones, couvercle);
  g.userData.hauteurReelle = haut;
  return g;
}

/** Boîte de rangement 9 × 9, du même modèle que dans l'inventaire. */
const cryoboite = (couleur) => {
  const b = { id: "", contenu: "", remplissage: "", couleur, genre: "grille", lignes: 9, colonnes: 9, capacite: 81 };
  return { objet: construireBoite(b, []), h: hauteurBoiteFermee(b) };
};
const COULEURS = ["#2f7fd1", "#e0702f", "#2a9d6f"];
// Un ou deux objets par étage, pas plus : ils donnent l'échelle sans charger la vue.
const SUITE = [["cones", "schott-500"], ["boite"], ["milieu-trapu", "cones"], ["boite", "erlen-250"]];

/** Pose quelques exemples dans l'appareil décrit par `d`. `rang(r)` donne le numéro d'exemple d'un rack ou
 *  d'une clayette : ils suivent alors leur étage quand on en ajoute ou qu'on en déplace. */
export function garnir(d, catalogue = {}, rang = null) {
  let suivant = 0;
  const numero = (r) => (rang ? rang(r) : suivant++);
  for (const e of d.etages) {
    const ouvert = e.racks.find((r) => r.ouvert), rangees = new Set();
    if (ouvert) {
      const n = numero(ouvert);
      const devant = ouvert.tiroirs[0].places.filter((p) => p.z < PAS_PLACE * 0.5).sort((a, b) => a.x - b.x);
      const objets = SUITE[n % SUITE.length].slice(0, Math.max(1, devant.length - 1));
      objets.forEach((quoi, i) => {
        const p = devant[Math.floor((i + 0.5) * devant.length / objets.length)];
        if (!p) return;
        let objet = null, y = 0.01;
        if (catalogue[quoi]) {
          objet = construireObjetPose({ type: quoi, nom: "", largeur: 1, profondeur: 1, hauteur: 1, champs: {} }, catalogue[quoi]);
          if (objet.userData.hauteurReelle > (e.hauteur || 2) - 0.05) objet = null;   // trop haut pour cet étage
        }
        if (!objet && quoi !== "cones") { const b = cryoboite(COULEURS[n % 3]); objet = b.objet; y = b.h / 2 + 0.01; }
        objet ||= boiteCones(COULEURS[(n + i) % 3]);
        objet.position.set(p.x + PAS_PLACE / 2, y, -(p.z + PAS_PLACE / 2));
        ouvert.groupe.add(objet);
      });
      continue;
    }
    // Tiroirs : une seule boîte par rangée, tantôt à gauche, tantôt à droite.
    const tiroirs = e.racks.filter((r) => r.fixe).flatMap((r) => r.tiroirs.map((t) => ({ r, t })));
    for (const { r, t } of tiroirs) {
      const cle = Math.round(t.y * 100);
      if (rangees.has(cle)) continue;
      rangees.add(cle);
      const n = numero(r), voisins = tiroirs.filter((x) => Math.round(x.t.y * 100) === cle), choisi = voisins[n % voisins.length].t;
      const p = choisi.places.find((x) => !x.couche && x.z < PAS_PLACE * 0.5) || choisi.places[0];
      if (!p) continue;
      const { objet, h } = cryoboite(COULEURS[n % 3]);
      objet.position.set(p.x + PAS_PLACE / 2, h / 2 + 0.035, -(p.z + PAS_PLACE / 2));
      choisi.groupe.add(objet);
    }
  }
}
