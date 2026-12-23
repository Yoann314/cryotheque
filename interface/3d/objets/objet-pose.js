/* Objets posés sur un plateau. Les formes sont réutilisées du catalogue 3D. */
import * as THREE from "../../lib/three.module.min.js";
import { PAS_PLACE, UNITE_CM } from "../dimensions.js";
import { autresCaches, cliquable, sansCibles } from "../outils.js";
import { definitionObjet, fabriquerObjet } from "../vitrine.js";
import { GRILLES_PORTOIRS, tubesDuPortoir } from "./portoirs.js";

const formes = new Map();
autresCaches.add(formes);
// Petits objets dessinés à 1 unité = 20 mm : leur vraie taille dans la salle (1 unité = 13 cm).
const ECHELLE_REELLE = 2 / UNITE_CM;
// Modèles des meubles (classeur…) : déjà dessinés à l'échelle de la salle.
const A_L_ECHELLE_SALLE = new Set(["classeur"]);

export function construireObjetPose(o, definition = {}) {
  const groupe = new THREE.Group();
  const { modele, options } = definition?.modele ? { modele: definition.modele, options: definition.options || {} }
    : definitionObjet(o.type);
  // Ce que l'on a saisi dans la fiche (niveau et couleur du liquide, contenu) se voit sur l'objet.
  const ch = o.champs || {}, reglages = { ...options };
  if (ch.remplissage !== undefined && ch.remplissage !== "") reglages.remplissage = Math.max(0, Math.min(1, Number(ch.remplissage) / 100));
  if (ch.couleur) reglages.couleur = ch.couleur;
  if (ch.bouchon) reglages.bouchon = ch.bouchon;
  // Portoir de l'inventaire : vide une fois posé, il ne montre que les tubes rangés dans sa fiche.
  if (modele === "portoir-ouvert") Object.assign(reglages, { nx:ch.nx, nz:ch.nz });
  if (GRILLES_PORTOIRS[modele]) reglages.tubes = tubesDuPortoir(ch).map(({ texte, couleur }) => ({ texte, couleur }));
  const texte = ch.contenu && ["schott", "erlenmeyer"].includes(modele) ? `${o.nom || ""}\n${ch.contenu}`.trim() : o.nom || "";
  const cle = JSON.stringify([modele, reglages, texte]);
  if (!formes.has(cle)) formes.set(cle, sansCibles(() => fabriquerObjet(modele, reglages, texte)));
  const objet = formes.get(cle).clone(true);
  objet.updateMatrixWorld(true);
  const boite = new THREE.Box3().setFromObject(objet), taille = boite.getSize(new THREE.Vector3());
  const centre = boite.getCenter(new THREE.Vector3());
  // À sa vraie taille : une bouteille de 2 L est bien plus grande qu'un flacon de 100 mL. Réduit
  // seulement s'il dépasse son emprise au sol.
  // Un classeur garde sa vraie taille même posé avant l'agrandissement de son emprise.
  const facteur = A_L_ECHELLE_SALLE.has(modele) ? 1 : Math.min(ECHELLE_REELLE, o.largeur * PAS_PLACE * 0.92 / Math.max(taille.x, 0.01),
    o.profondeur * PAS_PLACE * 0.92 / Math.max(taille.z, 0.01));
  const contenu = new THREE.Group();
  contenu.add(objet);
  contenu.scale.setScalar(facteur);
  contenu.position.set(-centre.x * facteur, -boite.min.y * facteur + 0.035, -centre.z * facteur);
  groupe.add(contenu);
  groupe.userData.hauteurReelle = taille.y * facteur + 0.035;
  // Volume cliquable à la hauteur réelle de l'objet : on attrape une grande bouteille par le haut.
  const haut = Math.max(o.hauteur * PAS_PLACE * 0.5, taille.y * facteur + 0.05);
  const cible = new THREE.Mesh(new THREE.BoxGeometry(o.largeur * PAS_PLACE * 0.9,
    haut, o.profondeur * PAS_PLACE * 0.9), new THREE.MeshBasicMaterial({ visible: false }));
  cible.position.y = haut / 2;
  groupe.add(cliquable(cible, { type: "objet_pose", id: o.id, texte: o.nom }));
  return groupe;
}
