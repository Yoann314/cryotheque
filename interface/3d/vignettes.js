/* Vignettes des objets du catalogue : un moteur partagé, une image par résultat. */
import * as THREE from "../lib/three.module.min.js";
import { RoomEnvironment } from "../lib/RoomEnvironment.js";
import { RoundedBoxGeometry } from "../lib/RoundedBoxGeometry.js";
import { construireDasri } from "./objets/dasri.js";
import { alleger, cadrerVignette, memoireComptee, sansCibles, teintesTheme, vider } from "./outils.js";

import { lireDecor, poserPhoto, texturePhoto } from "./objets/decor-porte.js";

let donnees, moteur, environnement;
const modules = new Map(), images = new Map();
let file = Promise.resolve(), repos;

function attendre() {
  return new Promise((resoudre) => {
    if (window.requestIdleCallback) window.requestIdleCallback(resoudre, { timeout: 100 });
    else requestAnimationFrame(resoudre);
  });
}

async function charger() {
  donnees ??= Promise.all(["catalogue.json", "exemples.json"].map((nom) =>
    fetch(new URL(nom, import.meta.url)).then((r) => {
      if (!r.ok) throw new Error(`Impossible de charger ${nom}`);
      return r.json();
    })));
  return donnees;
}

function initialiser() {
  if (moteur) return;
  const nouveau = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  try {
    nouveau.setPixelRatio(1);
    nouveau.setClearColor(0x000000, 0);
    nouveau.toneMapping = THREE.ACESFilmicToneMapping;
    nouveau.outputColorSpace = THREE.SRGBColorSpace;
    const generateur = new THREE.PMREMGenerator(nouveau);
    try { environnement = generateur.fromScene(new RoomEnvironment(), 0.04).texture; }
    finally { generateur.dispose(); }
    moteur = nouveau;
  } catch (erreur) {
    nouveau.dispose();
    throw erreur;
  }
}

/** Sur téléphone, ce moteur ne sert qu'aux images de l'accueil : sa mémoire graphique est rendue dès qu'elles sont prêtes. */
function rendreMemoire() {
  clearTimeout(repos);
  if (memoireComptee()) repos = setTimeout(() => {
    if (!moteur) return;
    moteur.dispose();
    moteur.forceContextLoss();
    moteur = environnement = null;
  }, 1500);
}

async function profil(options, palette) {
  const { construireTube, construireFalcon, construireLame } = await import("./objets/tubes.js");
  const tube = options.lame ? construireLame(options, 3) : options.falcon ? construireFalcon({ ...options, profil: true }) : construireTube({ ...options, profil: true }, 1, false);
  if (options.lame) tube.rotation.y = -Math.PI / 2;
  else tube.rotation.z = options.falcon ? Math.PI : Math.PI / 2;
  initialiser();
  moteur.setSize(480, 160, false);
  const scene = new THREE.Scene();
  scene.environment = environnement;
  const lumiere = new THREE.DirectionalLight("#fff", 2);
  lumiere.position.set(-2, 5, 6);
  scene.add(tube, lumiere, new THREE.HemisphereLight("#ffffff", palette.at(-1) || "#8090a0", 1));
  const boite = new THREE.Box3().setFromObject(tube);
  tube.position.sub(boite.getCenter(new THREE.Vector3()));
  const taille = boite.getSize(new THREE.Vector3());
  const r = Math.max(taille.x / 3, taille.y) * 0.53;
  const camera = new THREE.OrthographicCamera(-3*r, 3*r, r, -r, 0.1, 20);
  camera.position.z = 6;
  try {
    moteur.render(scene, camera);
    return moteur.domElement.toDataURL("image/png");
  } finally { vider(scene); }
}

/**
 * L'objet 3D d'un aperçu du catalogue (boîte de tubes, sachet…), neuf à chaque appel : la vitrine
 * l'anime au survol comme ses propres modèles. Rend null si l'aperçu n'est pas un objet 3D.
 */
export async function objetApercu(id, options = {}) {
  const [catalogue, exemples] = await charger();
  const objet = catalogue.objets.find((o) => o.id === id);
  if (!objet) return null;
  const chemin = objet.module || "apercus.js";
  if (!modules.has(chemin)) modules.set(chemin, import(`./${chemin}`));
  const fabrique = (await modules.get(chemin)).apercus?.[id];
  if (!fabrique) return null;
  const donneesExemple = options.contenu === false ? { ...exemples, tubes: {} } : exemples;
  const apercu = sansCibles(() => fabrique(donneesExemple, options));
  return apercu?.isObject3D ? apercu : null;
}

/** La porte vue bien de face, en morceaux : { fond, ratio, nom, ecran }. Le nom et l'écran sont des images à part, avec leur place d'origine. */
async function photographierFacade(id) {
  const [{ construireAppareil }, { decrireAppareil }] = await Promise.all([import("./objets/appareil.js"), import("./objets/plan-appareil.js")]);
  const d = Object.assign(decrireAppareil({ ...etat.appareils.find((a) => a.id === id), decor_porte: "" }), { sobre: true });
  for (const e of d.etages) e.racks = e.vides = [];
  const objet = sansCibles(() => construireAppareil(d)), f = d.facePorte;
  if (!f) { vider(objet); return null; }
  initialiser();
  const scene = new THREE.Scene(), soleil = new THREE.DirectionalLight("#ffffff", 1.4);
  scene.environment = environnement;
  soleil.position.set(4, 8, 10);
  scene.add(new THREE.HemisphereLight("#ffffff", "#8090a0", 0.9), soleil, objet);
  scene.updateMatrixWorld(true);
  const echelle = 900 / f.h;
  const prendre = (x, y, l, h, nettete = 1) => {
    moteur.setSize(Math.max(20, Math.round(l * echelle * nettete)), Math.max(20, Math.round(h * echelle * nettete)), false);
    const centre = f.groupe.localToWorld(new THREE.Vector3(x, y, f.z)), camera = new THREE.OrthographicCamera(-l / 2, l / 2, h / 2, -h / 2, 0.1, 60);
    camera.position.set(centre.x, centre.y, centre.z + 20);
    moteur.render(scene, camera);
    return moteur.domElement.toDataURL("image/png");
  };
  const seul = (garde) => objet.traverse((o) => { if (o.isMesh || o.isSprite || o.isLine) o.visible = garde(o); });
  const dans = (o, groupe) => { for (let p = o; p; p = p.parent) if (p === groupe) return true; return false; };
  const { nom, ecran } = f.pieces, res = { ratio: f.l / f.h };
  try {
    nom.groupe.visible = ecran.groupe.visible = false;
    res.fond = prendre(f.x + f.l / 2, f.y + f.h / 2, f.l, f.h);
    nom.groupe.visible = ecran.groupe.visible = true;
    for (const [sorte, { groupe, cadre }] of Object.entries(f.pieces)) {
      seul((o) => dans(o, groupe));
      res[sorte] = { src: prendre(cadre.x, cadre.y, cadre.l, cadre.h, 2), rapport: cadre.h / cadre.l,
        x: 100 * (cadre.x - f.x) / f.l, y: 100 * (1 - (cadre.y - f.y) / f.h), l: 100 * cadre.l / f.l };
    }
    return res;
  } finally { vider(scene); alleger(); }
}
export function facadeAppareil(id) {
  const resultat = file.then(attendre).then(() => photographierFacade(id));
  file = resultat.catch(() => {}).then(rendreMemoire);
  return resultat;
}

async function produire(id, options, palette) {
  if (id === "profil") return profil(options, palette);
  if (id === "un-appareil") {
    // Un appareil de l'inventaire ouvert, tel que la salle 3D le montre, porte fermée.
    const [{ construireAppareil }, { decrireAppareil }] = await Promise.all([import("./objets/appareil.js"), import("./objets/plan-appareil.js")]);
    const d = Object.assign(decrireAppareil(etat.appareils.find((a) => a.id === options.appareil)), { sobre: true });
    // Derrière une porte fermée, rien ne se voit : ses centaines d'étiquettes ne sont pas dessinées.
    if (!d.paillasse) for (const e of d.etages) e.racks = e.vides = [];
    const objet = sansCibles(() => construireAppareil(d)), enseignes = [];
    objet.traverse((o) => { if (o.userData.enseigne) enseignes.push(o); });
    enseignes.forEach((o) => o.removeFromParent());    // son nom est écrit à côté
    const place = d.a.photo_disponible && lireDecor(d.a.decor_porte, true).photo;
    if (place) await texturePhoto(d.a).then((t) => poserPhoto(d, t, place)).catch(() => {});
    return rendreObjet(objet, options, palette);
  }
  const [catalogue, exemples] = await charger();
  const objet = catalogue.objets.find((o) => o.id === id);
  if (!objet) throw new Error(`Objet inconnu : ${id}`);
  const chemin = objet.module || "apercus.js";
  if (!modules.has(chemin)) modules.set(chemin, import(`./${chemin}`));
  const fabrique = (await modules.get(chemin)).apercus?.[id];
  if (!fabrique) throw new Error(`Aperçu indisponible : ${id}`);
  const donneesExemple = options.contenu === false ? { ...exemples, tubes: {} } : exemples;
  const apercu = sansCibles(() => fabrique(donneesExemple, options));
  if (typeof apercu === "string") return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(apercu)}`;
  if (!apercu?.isObject3D) throw new Error(`Aperçu indisponible : ${id}`);
  return rendreObjet(apercu, options, palette);
}

/**
 * Objet en attente sur l'étagère de la vue 3D : { src, l, h }, image rognée au ras de l'objet pour
 * qu'il repose vraiment sur la tablette, sans marge vide sous lui.
 */
export function rendreTransit(objet, economie = false) {
  rendreObjet(objet, { transit: true, taille: economie ? 80 : 160, brut: true });
  const source = moteur.domElement, n = source.width;
  const c = document.createElement("canvas"); c.width = c.height = n;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(source, 0, 0);
  const { data } = g.getImageData(0, 0, n, n);
  let x0 = n, y0 = n, x1 = -1, y1 = -1;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (data[(y * n + x) * 4 + 3] > 24) {
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y;
  }
  if (x1 < 0) throw new Error("Objet vide");
  const l = x1 - x0 + 1, h = y1 - y0 + 1, rogne = document.createElement("canvas");
  rogne.width = l; rogne.height = h;
  rogne.getContext("2d").drawImage(c, x0, y0, l, h, 0, 0, l, h);
  return { src: rogne.toDataURL("image/png"), l, h };
}

/* --- Étagère d'attente : une vraie tablette et tous ses objets, dans une seule scène et sous une
 * seule caméra. Chaque objet est donc vu sous l'angle de la place qu'il occupe. */
export const ETAGERE = { px: 74, profondeur: 1.3, epaisseur: 0.36, haut: 1, large: 1.3, hauteur: 176, dasri: 100, elevation: 0.4, distance: 13 };
let ombreContact;

/** Emprise d'un objet ramené à l'échelle de l'étagère (1 unité = 74 px au bord de la tablette). */
export function mesurerEtagere(objet) {
  const boite = new THREE.Box3().setFromObject(objet), t = boite.getSize(new THREE.Vector3());
  const k = Math.min(ETAGERE.haut / t.y, ETAGERE.large / t.x, 1.05 / t.z);
  return { boite, k, l: t.x * k, h: t.y * k, p: t.z * k };
}

function textureContact() {
  if (ombreContact) return ombreContact;
  const c = document.createElement("canvas"); c.width = c.height = 64;
  const g = c.getContext("2d"), d = g.createRadialGradient(32, 32, 8, 32, 32, 32);
  d.addColorStop(0, "rgba(8,24,36,.75)"); d.addColorStop(0.6, "rgba(8,24,36,.4)"); d.addColorStop(1, "rgba(8,24,36,0)");
  g.fillStyle = d; g.fillRect(0, 0, 64, 64);
  return ombreContact = new THREE.CanvasTexture(c);
}

let collecteur;
/** Le DASRI de l'étagère, construit une fois, à l'échelle de la tablette. */
function dasriEtagere() {
  if (collecteur) return collecteur;
  const { groupe, ouvrir } = construireDasri();
  ouvrir(0);
  groupe.rotation.y = -0.2;
  const boite = new THREE.Box3().setFromObject(groupe), k = 1.16 / (boite.max.y - boite.min.y);
  return collecteur = { groupe, ouvrir, boite, k };
}

/**
 * Dessine dans `toile` un seul meuble : la tablette (`large` pixels) et, à sa droite, le DASRI
 * (ETAGERE.dasri pixels), sous la même lumière et la même perspective.
 * objets : [{ objet, mesure, x }], x = centre de la place en pixels depuis le bord gauche.
 * etat : { ouvert: 0 à 1 (couvercle du DASRI), depot: "etagere" | "dasri" | "attente" | "",
 *          texte : inscription peinte à plat sur la tablette vide }.
 * Rend { largeur, hauteur, bandeau, places: [{ x, y, l, h }] } : le rectangle de chaque objet à l'écran.
 */
export function rendreEtagere(toile, large, objets, economie = false, { ouvert = 0, depot = "", texte = "" } = {}) {
  initialiser();
  const E = ETAGERE, H = E.hauteur, marge = 4, largeur = large + E.dasri;
  const dpr = economie ? 1 : Math.min(2, window.devicePixelRatio || 1);
  moteur.setSize(Math.round(largeur * dpr), Math.round(H * dpr), false);
  const scene = new THREE.Scene(), jetables = [], prets = [];
  scene.environment = environnement;
  scene.add(new THREE.HemisphereLight("#ffffff", "#8090a0", 0.9));
  const soleil = new THREE.DirectionalLight("#ffffff", 1.6);
  soleil.position.set(-3, 8, 6);
  scene.add(soleil);
  const L = (largeur - 2 * marge) / E.px, versX = (px) => (px - largeur / 2) / E.px;
  const creer = (geometrie, matiere) => { jetables.push(geometrie, matiere); const m = new THREE.Mesh(geometrie, matiere); scene.add(m); return m; };
  const theme = teintesTheme();
  // Plan laqué blanc aux bords arrondis, bandeau de la couleur du thème qui porte les étiquettes.
  const plan = creer(new RoundedBoxGeometry(L, 0.07, E.profondeur, 3, 0.03), new THREE.MeshStandardMaterial({ color: "#f2f6f7", roughness: 0.38 }));
  plan.position.y = -0.035;
  const corps = creer(new RoundedBoxGeometry(L - 0.03, E.epaisseur - 0.05, E.profondeur - 0.03, 3, 0.05),
    new THREE.MeshStandardMaterial({ color: theme.vif, roughness: 0.5, metalness: 0.1 }));
  corps.position.y = -0.05 - (E.epaisseur - 0.05) / 2;
  // Rainure entre la tablette et le DASRI.
  const coupure = versX(large);
  const rainure = creer(new THREE.BoxGeometry(0.022, 0.004, E.profondeur - 0.06), new THREE.MeshBasicMaterial({ color: "#b3c3ca" }));
  rainure.position.set(coupure, 0.001, 0);
  const segments = [["etagere", -L / 2, coupure, theme.glace],
    ["dasri", coupure, L / 2, depot === "dasri" ? "#ff4d22" : "#ffb638"]];
  for (const [nom, x0, x1, couleur] of segments) {
    if (depot !== nom && !(nom === "dasri" && depot === "attente")) continue;
    // Prêt à recevoir : le plan s'éclaire sous l'objet que l'on apporte.
    const halo = creer(new THREE.PlaneGeometry(x1 - x0 - 0.06, E.profondeur - 0.06),
      new THREE.MeshBasicMaterial({ color: couleur, transparent: true, opacity: depot === nom ? 0.5 : 0.22, depthWrite: false, toneMapped: false }));
    halo.rotation.x = -Math.PI / 2;
    halo.position.set((x0 + x1) / 2, 0.0015, 0);
  }
  if (texte) {
    // Peint à plat sur la laque : lettres étirées en profondeur, que la perspective ramène à leur hauteur.
    const larg = (coupure + L / 2) * 0.86, prof = 0.62, c = document.createElement("canvas");
    c.width = 1024; c.height = Math.round(1024 * prof * Math.sin(E.elevation) / larg);
    const t = c.getContext("2d");
    let corps_ = c.height * 0.9;
    const police = () => { t.font = `650 ${corps_}px system-ui, sans-serif`; };
    police();
    corps_ *= Math.min(1, c.width * 0.98 / t.measureText(texte).width);
    police();
    t.textAlign = "center"; t.textBaseline = "middle"; t.fillStyle = theme.encre;
    t.fillText(texte, c.width / 2, c.height * 0.53);
    const carte = new THREE.CanvasTexture(c);
    carte.colorSpace = THREE.SRGBColorSpace;
    carte.anisotropy = 8;
    jetables.push(carte);
    const inscription = creer(new THREE.PlaneGeometry(larg, prof),
      new THREE.MeshBasicMaterial({ map: carte, transparent: true, opacity: 0.82, depthWrite: false, toneMapped: false }));
    inscription.rotation.x = -Math.PI / 2;
    inscription.position.set((coupure - L / 2) / 2, 0.004, 0.08);
  }
  const camera = new THREE.PerspectiveCamera(20, largeur / H, 1, 60);
  camera.position.set(0, E.distance * Math.sin(E.elevation), E.distance * Math.cos(E.elevation));
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  // Cadrage exact : le bord avant de la tablette remplit la largeur, son arête basse touche le bas.
  const versCamera = (x, y, z) => { const p = new THREE.Vector3(x, y, z).applyMatrix4(camera.matrixWorldInverse); return [p.x / -p.z, p.y / -p.z]; };
  const [u1, v0] = versCamera(L / 2, -E.epaisseur, E.profondeur / 2), F = (largeur - 2 * marge) / (2 * u1);
  const bas = 3;
  const ecran = (x, y, z) => { const [u, v] = versCamera(x, y, z); return [largeur / 2 + F * u, H - bas - F * (v - v0)]; };
  const P = camera.projectionMatrix.elements;
  P[0] = 2 * F / largeur; P[5] = 2 * F / H;
  P[9] = -(2 * (bas - F * v0) / H - 1);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  const ombrer = (x, l, p) => {
    const ombre = creer(new THREE.PlaneGeometry(l * 1.22 + 0.1, p * 1.22 + 0.1),
      new THREE.MeshBasicMaterial({ map: textureContact(), transparent: true, opacity: 0.8, depthWrite: false, toneMapped: false }));
    ombre.rotation.x = -Math.PI / 2;
    ombre.position.set(x + 0.03, 0.003, -0.02);
  };
  const dasri = dasriEtagere(), xDasri = versX(large + E.dasri / 2 - marge / 2), support = new THREE.Group();
  dasri.ouvrir(ouvert);
  support.add(dasri.groupe);
  support.scale.setScalar(dasri.k);
  support.position.set(xDasri, 0.002 - dasri.boite.min.y * dasri.k, -0.04);
  scene.add(support);
  prets.push([support, dasri.groupe]);
  ombrer(xDasri, (dasri.boite.max.x - dasri.boite.min.x) * dasri.k * 0.9, (dasri.boite.max.z - dasri.boite.min.z) * dasri.k * 0.85);
  const places = objets.map(({ objet, mesure: m, x }) => {
    const cx = versX(x), porteur = new THREE.Group();
    const c = m.boite.getCenter(new THREE.Vector3());
    // Posé : le point le plus bas de l'objet touche le dessus de la tablette.
    porteur.add(objet);
    porteur.scale.setScalar(m.k);
    porteur.position.set(cx - c.x * m.k, 0.002 - m.boite.min.y * m.k, -c.z * m.k);
    scene.add(porteur);
    prets.push([porteur, objet]);
    ombrer(cx, m.l, m.p);
    const coins = [];
    for (const i of [-0.5, 0.5]) for (const y of [0, m.h]) for (const k of [-0.5, 0.5]) coins.push(ecran(cx + i * m.l, y, k * m.p));
    const xs = coins.map((q) => q[0]), ys = coins.map((q) => q[1]);
    const gauche = Math.min(...xs), haut = Math.min(...ys);
    return { x: gauche, y: haut, l: Math.max(...xs) - gauche, h: Math.max(...ys) - haut };
  });
  try {
    moteur.render(scene, camera);
    toile.width = moteur.domElement.width; toile.height = moteur.domElement.height;
    toile.getContext("2d").drawImage(moteur.domElement, 0, 0);
  } finally {
    for (const [porteur, objet] of prets) porteur.remove(objet);   // gardés pour le prochain dessin
    scene.clear();
    for (const j of jetables) j.dispose();
  }
  return { largeur, hauteur: H, bandeau: H - bas - ecran(0, 0, E.profondeur / 2)[1], places };
}

export function rendreObjet(apercu, options = {}, palette = []) {
  initialiser();
  const taille = Math.max(1, Math.min(512, Number(options.taille) || 96));
  const pixels = Math.max(options.transit ? 160 : 320, Math.round(taille * Math.min(window.devicePixelRatio || 1, 2)));
  moteur.setSize(pixels, pixels, false);
  const scene = new THREE.Scene();
  scene.environment = environnement;
  scene.add(new THREE.HemisphereLight("#ffffff", palette.at(-1) || "#8090a0", 0.9));
  const soleil = new THREE.DirectionalLight("#ffffff", 1.6);
  soleil.position.set(4, 8, 6);
  scene.add(soleil, apercu);
  const boite = new THREE.Box3().setFromObject(apercu);
  const centre = boite.getCenter(new THREE.Vector3());
  const rayon = Math.max(0.001, boite.getSize(new THREE.Vector3()).length() / 2);
  const distance = rayon * 1.02 / Math.sin(16 * Math.PI / 180);
  const camera = new THREE.PerspectiveCamera(32, 1, distance / 100, distance * 10);
  camera.position.set(centre.x + distance * Math.sin(0.6) * Math.cos(0.45),
    centre.y + distance * Math.sin(0.45), centre.z + distance * Math.cos(0.6) * Math.cos(0.45));
  camera.lookAt(centre);
  cadrerVignette(camera, apercu);
  try {
    moteur.render(scene, camera);
    return options.brut ? "" : moteur.domElement.toDataURL("image/png");
  } finally {
    vider(scene);
    alleger();
  }
}

/** Rejette si WebGL ou l'aperçu manque : l'appelant conserve alors son pictogramme. */
export async function vignette3d(id, options = {}) {
  const palette = window.CryoPalettes?.fond3d?.() || [];
  const cle = JSON.stringify([id, options, palette, document.documentElement.dataset.theme, window.devicePixelRatio]);
  if (!images.has(cle)) {
    const resultat = file.then(attendre).then(() => produire(id, options, palette));
    file = resultat.catch(() => {}).then(rendreMemoire);
    images.set(cle, resultat);
    resultat.catch(() => images.delete(cle));
  }
  const image = document.createElement("img");
  image.alt = "";
  image.width = image.height = Number(options.taille) || 96;
  image.src = await images.get(cle);
  return image;
}

// Les fenêtres gardent leur pictogramme en repli si WebGL est indisponible.
export function placerVignette3d(id, repli, options = {}) {
  const zone = document.createElement("span");
  zone.className = "vignette-3d chargement";
  zone.setAttribute("aria-hidden", "true");
  let sequence = 0;
  zone.actualiserVignette = async () => {
    const courant = ++sequence;
    try {
      const image = await vignette3d(id, options);
      if (courant !== sequence) return;
      zone.classList.remove("chargement");
      zone.replaceChildren(image);
    } catch {
      if (courant !== sequence) return;
      zone.classList.remove("chargement");
      zone.replaceChildren(repli);
    }
  };
  zone.actualiserVignette();
  return zone;
}

function actualiserVignettes() {
  document.querySelectorAll(".vignette-3d").forEach((zone) => zone.actualiserVignette?.());
}
window.addEventListener("cryo-palette", actualiserVignettes);
document.getElementById("theme-affichage")?.addEventListener("change", actualiserVignettes);
