/* Lumière et fond communs à la vue 3D et à l'atelier : un appareil a le même aspect partout. */
import * as THREE from "../lib/three.module.min.js";
import { RoomEnvironment } from "../lib/RoomEnvironment.js";

/** Moteur de rendu réglé comme les autres ; lève une erreur si WebGL est indisponible. */
export function creerRendu(options) {
  const rendu = new THREE.WebGLRenderer({ antialias: true, ...options });
  rendu.outputColorSpace = THREE.SRGBColorSpace;
  rendu.toneMapping = THREE.ACESFilmicToneMapping;
  rendu.toneMappingExposure = 0.95;
  rendu.shadowMap.enabled = true;
  rendu.shadowMap.type = THREE.PCFSoftShadowMap;
  // Relire le journal de chaque matière bloque la page une dizaine de millisecondes ; utile seulement pour mettre au point.
  rendu.debug.checkShaderErrors = false;
  return rendu;
}

/** Reflets d'une pièce claire, calculés une fois par moteur. */
export function creerEnvironnement(rendu) {
  const generateur = new THREE.PMREMGenerator(rendu);
  try { return generateur.fromScene(new RoomEnvironment(), 0.04).texture; }
  finally { generateur.dispose(); }
}

/** Éclaire une scène de rayon `etendue` ; rend la lumière qui porte les ombres. */
export function eclairer(scene, environnement, etendue = 12) {
  scene.environment = environnement;
  scene.environmentIntensity = 0.63;
  scene.background = fondDegrade();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa4b0, 0.35));
  const retour = new THREE.DirectionalLight(0xb9dfff, 1.15);
  retour.position.set(4, 3, -5);
  scene.add(retour);
  // Lumière de plafond : presque à la verticale, elle donne une ombre courte et douce au pied
  // des appareils, comme sous les néons d'un labo, au lieu d'une longue ombre oblique.
  const soleil = new THREE.DirectionalLight(0xfff6ea, 1.95);
  soleil.castShadow = true;
  soleil.shadow.mapSize.set(2048, 2048);
  soleil.shadow.bias = -0.0006;
  soleil.shadow.normalBias = 0.03;
  soleil.shadow.radius = 4;
  soleil.shadow.intensity = 0.55;
  porterOmbre(soleil, etendue);
  scene.add(soleil, soleil.target);
  return soleil;
}

/** Place la lumière et sa zone d'ombre pour une scène de rayon `etendue`. */
export function porterOmbre(soleil, etendue) {
  soleil.position.set(-etendue * 0.22, etendue * 1.6, etendue * 0.42);
  const o = soleil.shadow.camera;
  o.left = o.bottom = -etendue; o.right = o.top = etendue; o.near = 0.5; o.far = etendue * 4;
  o.updateProjectionMatrix();
}

/** Fond doux, clair en haut et plus chaud vers le sol, adapté au thème sombre et à la palette choisie. */
let fond = null, cleFond = null;
export function fondDegrade() {
  const theme = document.documentElement?.dataset?.theme;
  const sombre = theme ? theme === "sombre" : matchMedia("(prefers-color-scheme: dark)").matches;
  const arrets = window.CryoPalettes?.fond3d?.() ||
    (sombre ? ["#384f62", "#101c29"] : ["#fafcfb", "#e0eaef", "#bfcfd6"]);
  const cle = `${sombre}|${arrets.join()}`;
  if (fond && cleFond === cle) return fond;
  const c = document.createElement("canvas");
  c.width = 512; c.height = 512;
  const g = c.getContext("2d");
  const d = g.createRadialGradient(204, 166, 35, 244, 214, 419);
  arrets.forEach((couleur, i) => d.addColorStop(arrets.length === 3 && i === 1 ? 0.65 : i / (arrets.length - 1), couleur));
  g.fillStyle = d; g.fillRect(0, 0, 512, 512);
  fond?.dispose();
  fond = new THREE.CanvasTexture(c);
  fond.colorSpace = THREE.SRGBColorSpace;
  cleFond = cle;
  return fond;
}
