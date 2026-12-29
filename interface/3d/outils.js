/* Outils de construction partagés par tous les objets 3D : matières, pavés, étiquettes,
 * textures dessinées, objets cliquables. */
import * as THREE from "../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../lib/RoundedBoxGeometry.js";
import { CONTOUR } from "./styles/actuel.js";

/** Texte peint sur un objet : traduit dans l'application, laissé en français dans la galerie. */
export const dire = (texte) => (typeof globalThis.traduire === "function" ? globalThis.traduire(texte) : texte);
export const direTerme = (texte) => (typeof globalThis.termeFourni === "function" ? globalThis.termeFourni(texte) : String(texte ?? ""));
/** « Taille du texte » choisie dans les réglages : les étiquettes 3D la suivent (1 hors de l'application). */
export const echelleTexte = () => Number(globalThis.document?.documentElement?.style?.getPropertyValue("--echelle-texte")) || 1;
const langue = () => globalThis.document?.documentElement.lang || "fr";

export const matieres = new Map();

export function matiere(couleur, options = {}) {
  const cle = couleur + JSON.stringify(options);
  if (!matieres.has(cle)) matieres.set(cle, new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.6, metalness: 0.02, ...options }));
  return matieres.get(cle);
}

export const traits = new Map();

export function trait(opacite) {
  if (!traits.has(opacite)) traits.set(opacite, new THREE.LineBasicMaterial({ color: CONTOUR, transparent: opacite < 1, opacity: opacite }));
  return traits.get(opacite);
}

/** Chaque enregistrement reconstruit la salle, avec des centaines de blocs aux mêmes mesures : leur forme se partage. */
const paves = new Map();
function formePave(l, h, p, r) {
  const cle = `${l}|${h}|${p}|${r}`;
  if (!paves.has(cle)) {
    if (paves.size > 3000) paves.clear();
    paves.set(cle, r > 0.004 ? new RoundedBoxGeometry(l, h, p, r < 0.04 ? 1 : 2, r) : new THREE.BoxGeometry(l, h, p));
  }
  return paves.get(cle);
}

/** Pavé aux angles arrondis, qui porte et reçoit les ombres, avec un fin contour dessiné. */
export function pave(l, h, p, mat, { rayon = 0, contour = 0, ombre = true } = {}) {
  const r = Math.min(rayon, l / 2.01, h / 2.01, p / 2.01);
  const geo = formePave(l, h, p, r);
  const m = new THREE.Mesh(geo, mat);
  m.castShadow = ombre;
  m.receiveShadow = true;
  if (contour && !r && contour >= 0.45) {
    const lignes = new THREE.LineSegments(new THREE.EdgesGeometry(geo), trait(contour * 0.32));
    lignes.raycast = () => {};
    m.add(lignes);
  }
  return m;
}

/* Mémoire des textures dessinées. Un ordinateur les garde deux fois plus fines que leur dessin. Un téléphone
 * ferme la page dès qu'elle dépasse quelques centaines de Mo : chaque image y est bornée, et celles que la
 * scène ne montre plus sont libérées aussitôt (voir alleger). */
export const memoireComptee = () => globalThis.memoireComptee?.() === true;
const POINTS_TELEPHONE = 100_000;   // par image
const budget = () => (memoireComptee() ? 16e6 : 160e6);   // octets gardés en cache
let octets = 0;

/** Toile 2D de largeur × hauteur (en points de dessin). `points` : taille maximale sur téléphone ; `fine` : finesse sur ordinateur.
 * Un très grand inventaire dessine ses dernières étiquettes moins finement plutôt que de saturer la mémoire. */
export function creerToile(largeur, hauteur, points = POINTS_TELEPHONE, fine = 2) {
  const plein = octets > budget() * 2;
  const finesse = memoireComptee() ? Math.min(1.25, Math.sqrt(points / (plein ? 3 : 1) / (largeur * hauteur))) : plein ? Math.min(1.2, fine) : fine;
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(largeur * finesse)); c.height = Math.max(1, Math.round(hauteur * finesse));
  const g = c.getContext("2d");
  g.scale(finesse, finesse);
  return { c, g };
}

/** Une étiquette ne se dessine que lorsqu'elle apparaît à l'écran : un grand laboratoire en a des milliers, presque
 *  toutes derrière une porte fermée. Le moteur de rendu lit `source.data` au moment d'envoyer l'image à la carte graphique. */
function textureDifferee(largeur, hauteur, points, fine, dessin) {
  const tex = new THREE.CanvasTexture(null);
  let image = null;
  Object.defineProperty(tex.source, "data", { set: (v) => { image = v; }, get: () => {
    if (image) return image;
    const { c, g } = creerToile(largeur, hauteur, points, fine);
    image = c;
    octets += tex.userData.octets = c.width * c.height * 4;
    // Un dessin manqué laisse une étiquette incomplète, jamais une vue arrêtée.
    try { dessin(g); } catch (e) { console.error(e); }
    return c;
  } });
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}
const poids = (tex) => tex.userData.octets || 0;

/** Texture d'étiquette : quelques lignes de texte centrées sur un fond. */
export const etiquettes = new Map();

export function etiquette(lignes, { fond = "#ffffff", encre = "#111827", largeur = 256, hauteur = 128, taille = 34, rayon = 0 } = {}) {
  const cle = [lignes.join("\n"), fond, encre, largeur, hauteur, taille, rayon].join("|");
  if (etiquettes.has(cle)) return etiquettes.get(cle);
  const tex = textureDifferee(largeur, hauteur, undefined, undefined, (g) => {
    if (fond) {
      g.fillStyle = fond;
      if (rayon) { rectangleArrondi(g, 0, 0, largeur, hauteur, rayon); g.fill(); } else g.fillRect(0, 0, largeur, hauteur);
    }
    g.fillStyle = encre; g.textAlign = "center"; g.textBaseline = "middle";
    const n = lignes.length;
    lignes.forEach((texte, i) => {
      let t = i === 0 ? taille : taille * 0.7;
      g.font = `${i === 0 ? 700 : 500} ${t}px system-ui, sans-serif`;
      let s = String(texte);
      while (s.length > 2 && g.measureText(s).width > largeur * 0.92) {
        if (t > taille * 0.55) { t -= 2; g.font = `${i === 0 ? 700 : 500} ${t}px system-ui, sans-serif`; }
        else s = s.slice(0, -2) + "…";
      }
      g.fillText(s, largeur / 2, hauteur * ((i + 0.5) / n) + (n > 1 ? (i === 0 ? 4 : -4) : 0));
    });
  });
  etiquettes.set(cle, tex);
  return tex;
}

/** Texture dessinée à la main (en points), gardée dans le même cache. */
export function toile(cle, largeur, hauteur, dessin, points, fine) {
  const reglage = () => `${langue()}|${echelleTexte()}`, voulu = reglage();
  const c0 = `toile|${voulu}|${cle}|${largeur}x${hauteur}`;
  if (etiquettes.has(c0)) return etiquettes.get(c0);
  const tex = textureDifferee(largeur, hauteur, points, fine, (g) => {
    if (reglage() !== voulu) etiquettes.delete(c0);   // la langue a changé entre-temps : ne pas la resservir sous l'ancienne
    dessin(g);
  });
  etiquettes.set(c0, tex);
  return tex;
}

/** Toile dont les mots du vocabulaire fourni (étiquettes de flacons, de kits, de classeurs) suivent la langue. */
export function toileTraduite(cle, largeur, hauteur, dessin) {
  return toile(cle, largeur, hauteur, (g) => {
    const ecrire = g.fillText.bind(g), mesurer = g.measureText.bind(g);
    g.fillText = (t, ...reste) => ecrire(direTerme(t), ...reste);
    g.measureText = (t) => mesurer(direTerme(t));
    dessin(g);
  });
}

/** Coupe un texte en lignes qui tiennent dans `largeur` (police déjà choisie). */
export function couperLignes(g, texte, largeur, maximum) {
  const mots = String(texte || "").split(/\s+/).filter(Boolean);
  const lignes = [];
  let ligne = "";
  for (const mot of mots) {
    const essai = ligne ? `${ligne} ${mot}` : mot;
    if (g.measureText(essai).width <= largeur || !ligne) ligne = essai;
    else { lignes.push(ligne); ligne = mot; }
  }
  if (ligne) lignes.push(ligne);
  if (lignes.length > maximum) {
    const reste = lignes.slice(maximum - 1).join(" ");
    lignes.length = maximum - 1;
    lignes.push(reste);
  }
  return lignes;
}

/** Couleurs de la palette choisie, pour les objets 3D ; hors de l'application (galerie), les teintes d'origine. */
export function teintesTheme() {
  const P = globalThis.CryoPalettes, p = P?.actuelle?.();
  const actif = p && P.couleurs(p), jour = p?.modes.clair, nuit = p?.modes.sombre;
  return {
    enseigne: actif?.["--accent"] || "#18394b", encreEnseigne: actif?.["--accent-encre"] || "#ffffff",
    vif: jour?.["--accent"] || "#15394b", tube: jour?.["--accent"] || "#f28c28", encre: jour?.["--encre"] || "#15394b",
    nuit: nuit?.["--carte"] || "#132434", glace: nuit?.["--accent"] || "#8be9ff", encreGlace: nuit?.["--accent-encre"] || "#0d2230",
  };
}

let regle = null;
/** Texte flottant toujours tourné vers la caméra. */
export function panneau(texte, { taille = 0.32, encre = "#1f2937", fond = null, gras = true, rayon = 0 } = {}) {
  const corps = gras ? 38 : 32;
  regle ||= document.createElement("canvas").getContext("2d");
  regle.font = `700 ${corps}px system-ui, sans-serif`;
  const largeur = Math.max(96, Math.ceil((regle.measureText(texte).width + 14) / 0.92));   // au plus près du texte
  const tex = etiquette([texte], { fond, encre, largeur, hauteur: 64, taille: corps, rayon });
  const s = new THREE.Sprite(new THREE.SpriteMaterial({map:tex,transparent:true,depthWrite:false,toneMapped:false}));
  const e = echelleTexte();
  s.scale.set(taille * e * largeur / 64, taille * e, 1);
  s.renderOrder = 2;
  return s;
}

/** Tracé d'un rectangle aux coins arrondis (canvas 2D). */
export function rectangleArrondi(g, x, y, l, h, r) {
  g.beginPath();
  g.moveTo(x + r, y);
  g.arcTo(x + l, y, x + l, y + h, r); g.arcTo(x + l, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + l, y, r);
  g.closePath();
}

/** Repère en forme de pilule, toujours tourné vers la caméra (A, B… 1, 2…). */
export function pilule(texte, { taille = 0.3, encre = "#ffffff", fond = "#111827" } = {}) {
  const h = 64, l = Math.max(h * 1.45, 40 + String(texte).length * 30);
  const tex = toile(`pilule|${texte}|${encre}|${fond}`, l, h, (g) => {
    rectangleArrondi(g, 2, 2, l - 4, h - 4, (h - 4) / 2);
    g.fillStyle = fond; g.fill();
    g.fillStyle = encre; g.font = "800 38px ui-rounded, 'SF Pro Rounded', system-ui, sans-serif";
    g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(String(texte), l / 2, h / 2 + 2, l - 16);
  });
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false, toneMapped: false }));
  s.scale.set(taille * l / h, taille, 1);
  s.renderOrder = 2;
  return s;
}

/** Liste des objets cliquables de la scène en construction : fournie par la vue qui construit. */
let cibles = () => [];
export function definirCibles(fournisseur) { cibles = fournisseur; }
export function ajouterCible(objet) { cibles().push(objet); }

/** Construit un aperçu sans ajouter ses cibles à la scène interactive. */
export function sansCibles(construire) {
  const precedent = cibles;
  cibles = () => [];
  try { return construire(); } finally { cibles = precedent; }
}

export function cliquable(objet, cible) {
  objet.userData.cible = cible;
  ajouterCible(objet);
  return objet;
}

/** Netteté maximale des textures en biais : donnée par le moteur de rendu quand il existe. */
let anisotropie = () => 8;
export function definirAnisotropie(fournisseur) { anisotropie = fournisseur; }
export function anisotropieMax() { return anisotropie() || 8; }

export function vider(scene) {
  const liberees = new Set();
  const communs = new Set([...matieres.values(),...traits.values()]);
  scene.traverse((o) => {
    if (o.geometry && !liberees.has(o.geometry)) {
      liberees.add(o.geometry);
      o.geometry.dispose();
    }
    if (o.isInstancedMesh) o.dispose();
    for (const mat of Array.isArray(o.material)?o.material:[o.material]) {
      if(mat && !communs.has(mat) && !liberees.has(mat)){
        mat.dispose();liberees.add(mat);
      }
    }
    // Chaque lumière qui projette des ombres garde une texture de 2048 × 2048 sur la carte
    // graphique : sans cette libération, chaque reconstruction (à chaque action, à chaque retour
    // sur la fenêtre) en ajoutait une, jusqu'à ce que le navigateur coupe la 3D (écran vide).
    if (o.isLight) o.dispose?.();
  });
  scene.clear();
}

/** Scènes affichées par l'application, et autres caches à vider avec les étiquettes. */
export const scenesVues = new Set(), autresCaches = new Set();

/** Quand le cache dépasse son budget, libère les textures qu'aucune scène affichée ne montre plus.
 *  Si ce qui est à l'écran dépasse déjà le budget, recommencer à chaque enregistrement ne libérerait rien et ferait
 *  refaire tous les objets : on attend d'avoir accumulé un quart de plus (sauf sur téléphone, où chaque Mo compte). */
let restant = 0;
export function alleger() {
  if (octets < Math.max(budget(), memoireComptee() ? 0 : restant * 1.25)) return;
  const vues = new Set();
  for (const scene of scenesVues) scene.traverse((o) => {
    for (const m of Array.isArray(o.material) ? o.material : [o.material])
      for (const v of m ? Object.values(m) : []) if (v?.isTexture) vues.add(v);
  });
  for (const [cle, t] of etiquettes) if (!vues.has(t)) {
    t.dispose();
    etiquettes.delete(cle);
    if (memoireComptee() && poids(t)) t.image.width = t.image.height = 0;   // Safari garde sinon la toile longtemps après
  }
  for (const cache of autresCaches) cache.clear();
  octets = 0;
  for (const t of etiquettes.values()) octets += poids(t);
  restant = octets;
}

/** La carte graphique a tout perdu : les textures seront redessinées. */
export function oublierEtiquettes() {
  for (const t of etiquettes.values()) t.dispose();
  etiquettes.clear();
  octets = 0;
}

/** Température telle que l'utilisateur veut la lire (°C ou °F, préférence de preferences.js).
 * Les données restent en °C ; sans le formateur, le texte est rendu tel quel. */
export function temperatureAffichee(texte) {
  const brut = String(texte ?? "");
  const afficher = globalThis.CryoTemperature?.afficher;
  if (typeof afficher !== "function") return brut;
  // langueCryo : langue choisie dans l'interface (langues.js, script classique chargé avant).
  const langue = typeof langueCryo === "string" ? langueCryo : (globalThis.document?.documentElement.lang || "fr").slice(0, 2);
  try { return afficher(brut, langue); } catch { return brut; }
}

export function css(nom) {
  return getComputedStyle(document.documentElement).getPropertyValue(nom).trim() || "#888888";
}

// Ombre diffuse précalculée, y compris sans carte d'ombres en mode économie.
export function contact(parent, x, y, z, largeur, profondeur) {
  // Ombre d'occlusion : un rectangle arrondi flouté, sombre sous l'appareil et qui s'efface
  // sans bord visible (l'ancien dégradé en carrés emboîtés laissait un cadre net au sol).
  const map = toile("contact-doux", 256, 256, g => {
    g.filter = "blur(22px)";
    g.fillStyle = "rgba(14,32,50,0.42)";
    g.beginPath();
    g.roundRect(58, 58, 140, 140, 30);
    g.fill();
    g.filter = "blur(8px)";
    g.fillStyle = "rgba(14,32,50,0.22)";
    g.beginPath();
    g.roundRect(70, 70, 116, 116, 14);
    g.fill();
  });
  const ombre = new THREE.Mesh(new THREE.PlaneGeometry(largeur * 1.8, profondeur * 1.8),
    new THREE.MeshBasicMaterial({map, transparent:true, depthWrite:false,
      polygonOffset:true, polygonOffsetFactor:-2, polygonOffsetUnits:-4}));
  ombre.rotation.x = -Math.PI/2;
  ombre.renderOrder = -1;
  ombre.position.set(x,y,z);
  parent.add(ombre);
  return ombre;
}

export let textureBueeMemoire = null;

export function textureBuee() {
  if (textureBueeMemoire) return textureBueeMemoire;
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  const rayon = g.createRadialGradient(32, 32, 2, 32, 32, 31);
  rayon.addColorStop(0, "rgba(255,255,255,0.62)");
  rayon.addColorStop(0.48, "rgba(255,255,255,0.24)");
  rayon.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = rayon;
  g.fillRect(0, 0, 64, 64);
  textureBueeMemoire = new THREE.CanvasTexture(c);
  textureBueeMemoire.colorSpace = THREE.SRGBColorSpace;
  return textureBueeMemoire;
}

// Pièces répétées dans un seul appel de dessin. Les pièces décoratives
// n'interceptent pas les clics des tiroirs et des emplacements.
export function profiles(parent, pieces, mat) {
  if (!pieces.length) return;
  const lot = new THREE.InstancedMesh(new THREE.BoxGeometry(), mat, pieces.length);
  const m = new THREE.Matrix4();
  pieces.forEach(([x,y,z,l,h,p],i)=>lot.setMatrixAt(i,m.makeScale(l,h,p).setPosition(x,y,z)));
  lot.receiveShadow=true;
  lot.raycast=()=>{};
  lot.userData.inerte=true;
  parent.add(lot);
  return lot;
}

/** Couche des pièces dessinées par un lot : la caméra ne les voit pas, la souris les trouve (voir `regrouper`). */
export const COUCHE_REGROUPEE = 1;

/** Deux formes construites chacune pour son tube, mais semblables point par point, donnent la même clé. */
const empreintes = new WeakMap();
function empreinteForme(g) {
  let cle = empreintes.get(g);
  if (cle) return cle;
  const p = g.attributes.position, pas = Math.max(1, Math.floor(p.count / 120));
  let somme = 0;
  for (let i = 0; i < p.count; i += pas)
    somme = (somme * 31 + Math.round(p.getX(i) * 7919) * 3 + Math.round(p.getY(i) * 7919) * 5 + Math.round(p.getZ(i) * 7919) * 7) % 4503599627370449;
  cle = [g.type, p.count, g.index?.count, Object.keys(g.attributes), somme].join(":");
  empreintes.set(g, cle);
  return cle;
}
const REGLAGES_MATIERE = ["type", "roughness", "metalness", "opacity", "transparent", "depthWrite", "depthTest", "side", "vertexColors", "toneMapped",
  "alphaTest", "emissiveIntensity", "envMapIntensity", "flatShading", "clearcoat", "clearcoatRoughness", "transmission", "thickness", "ior",
  "attenuationDistance", "sheen", "iridescence", "specularIntensity", "polygonOffset"];
const TEXTURES_MATIERE = ["map", "normalMap", "bumpMap", "roughnessMap", "metalnessMap", "alphaMap", "aoMap", "emissiveMap", "lightMap"];

/** Tubes et cases d'une boîte ouverte : les pièces de même forme se dessinent en un seul appel tant que rien ne
 *  les distingue. `exemplaires` : [{racine, repos()}] ; repos() dit si l'exemplaire est à sa place, sans éclat
 *  ni transparence. Sinon il se dessine lui-même, comme avant. Renvoie la fonction à appeler avant chaque image. */
export function regrouper(parent, exemplaires) {
  const lots = new Map();
  parent.updateMatrixWorld(true);
  const versParent = parent.matrixWorld.clone().invert(), nulle = new THREE.Matrix4().makeScale(0, 0, 0);
  exemplaires.forEach((ex, n) => ex.racine.traverse((o) => {
    const m = o.material;
    // Une écriture propre à chaque tube, une matière à part ou une forme unique : rien à partager.
    if (!o.isMesh || o.isInstancedMesh || Array.isArray(m) || !m.isMeshStandardMaterial || m.map || !m.visible || !o.visible) return;
    const cle = [empreinteForme(o.geometry), ...REGLAGES_MATIERE.map((c) => m[c]), ...TEXTURES_MATIERE.map((c) => m[c]?.uuid),
      m.emissive.getHex(), o.castShadow, o.receiveShadow, o.renderOrder].join("|");
    if (!lots.has(cle)) lots.set(cle, []);
    lots.get(cle).push({ o, n, place: versParent.clone().multiply(o.matrixWorld) });
  }));
  const parExemplaire = exemplaires.map(() => []), dessines = [];
  for (const pieces of lots.values()) {
    if (pieces.length < 4) continue;
    const { o } = pieces[0], matiereLot = o.material.clone();
    matiereLot.color.set("#ffffff");
    const lot = new THREE.InstancedMesh(o.geometry, matiereLot, pieces.length);
    lot.castShadow = o.castShadow; lot.receiveShadow = o.receiveShadow; lot.renderOrder = o.renderOrder;
    lot.frustumCulled = false;
    lot.raycast = () => {};
    lot.userData.inerte = true;
    pieces.forEach((p, i) => {
      lot.setMatrixAt(i, p.place);
      lot.setColorAt(i, p.o.material.color);
      p.o.layers.set(COUCHE_REGROUPEE);
      parExemplaire[p.n].push({ ...p, lot, i });
    });
    parent.add(lot);
    dessines.push(lot);
  }
  const seuls = exemplaires.map(() => false);
  return () => exemplaires.forEach((ex, n) => {
    const seul = !ex.repos();
    if (seul === seuls[n]) return;
    seuls[n] = seul;
    for (const { o, lot, i, place } of parExemplaire[n]) {
      o.layers.set(seul ? 0 : COUCHE_REGROUPEE);
      lot.setMatrixAt(i, seul ? nulle : place);
      lot.instanceMatrix.needsUpdate = true;
    }
  });
}

export function piece(parent,mat,l,h,p,x,y,z,rayon=0.018) {
  const objet=pave(l,h,p,mat,{rayon,ombre:false});
  objet.position.set(x,y,z);
  parent.add(objet);
  return objet;
}

/** Contours projetés de l'objet à l'écran (de −1 à 1), ajoutés à `cadre` : de quoi cadrer plusieurs poses. */
export function mesurerCadre(camera, objet, largeur = 1, hauteur = 1, cadre = new THREE.Box3()) {
  camera.aspect = largeur / hauteur;
  camera.clearViewOffset();
  camera.zoom = 1;
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
  objet.updateMatrixWorld(true);
  const projection = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
  const boite = new THREE.Box3(), matrice = new THREE.Matrix4();
  objet.traverseVisible(o => {
    if (!o.isMesh) return;
    // Un lot instancié a sa propre enveloppe : celle de sa géométrie ne décrit qu'un exemplaire.
    const source = o.isInstancedMesh ? o : o.geometry;
    if (!source.boundingBox) source.computeBoundingBox();
    cadre.union(boite.copy(source.boundingBox).applyMatrix4(matrice.multiplyMatrices(projection, o.matrixWorld)));
  });
  return cadre;
}

/** Cadre la caméra sur des contours déjà mesurés. */
export function appliquerCadre(camera, cadre, largeur = 1, hauteur = 1) {
  if (cadre.isEmpty()) return;
  const centre = cadre.getCenter(new THREE.Vector3()), taille = cadre.getSize(new THREE.Vector3());
  camera.zoom = 1.86 / Math.max(taille.x, taille.y);
  camera.setViewOffset(largeur, hauteur, centre.x * largeur * camera.zoom / 2,
    -centre.y * hauteur * camera.zoom / 2, largeur, hauteur);
}

/** Ajuste la vignette aux contours projetés, couvercle et bouchon compris. */
export function cadrerVignette(camera, objet, largeur = 1, hauteur = 1) {
  appliquerCadre(camera, mesurerCadre(camera, objet, largeur, hauteur), largeur, hauteur);
}
