/* Portoirs et boîtes de paillasse, aux cotes des modèles courants du commerce :
 *  - portoir à grille 80 places (5 × 16) pour microtubes, sans couvercle ;
 *  - portoir flottant en mousse (4 × 5) pour microtubes ;
 *  - portoir PCR 96 puits (format SBS) avec barrettes de 8 tubes 0,2 mL, et plaque PCR 96 puits à jupe ;
 * Aucune marque n'est reproduite.
 *
 * Échelle : 1 unité = 20 mm, comme les tubes. Cotes en millimètres.
 */
import * as THREE from "../../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { toile } from "../outils.js";
import { construireTube } from "./tubes.js";

const MM = 0.05;
const POLICE = "system-ui, -apple-system, 'Helvetica Neue', sans-serif";
const LETTRES = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

const pp = (couleur, rugosite = 0.45, extra = {}) => new THREE.MeshStandardMaterial({ color: couleur, roughness: rugosite, ...extra });
const clair = (couleur = "#eef5f7", opacite = 0.45) => new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.18,
  clearcoat: 0.5, transparent: true, opacity: opacite, side: THREE.DoubleSide, depthWrite: false });

/** Rectangle aux coins arrondis dans un chemin Three.js. */
function rect(chemin, x, y, l, h, r) {
  chemin.moveTo(x + r, y); chemin.lineTo(x + l - r, y); chemin.quadraticCurveTo(x + l, y, x + l, y + r);
  chemin.lineTo(x + l, y + h - r); chemin.quadraticCurveTo(x + l, y + h, x + l - r, y + h);
  chemin.lineTo(x + r, y + h); chemin.quadraticCurveTo(x, y + h, x, y + h - r);
  chemin.lineTo(x, y + r); chemin.quadraticCurveTo(x, y, x + r, y);
  return chemin;
}

/**
 * Plaque percée d'une grille de trous ronds, posée à plat entre y0 et y0 + ep (mm).
 * Les trous sont centrés sur la plaque ; centres(i, j) renvoie leur position (x, z) en mm.
 */
export function plaqueTrouee(L, P, ep, nx, nz, pas, rTrou, { y0 = 0, rCoin = 4, biseau = 0.8, segments = 14 } = {}) {
  const s = rect(new THREE.Shape(), -L / 2, -P / 2, L, P, rCoin);
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
    const t = new THREE.Path();
    t.absarc((i - (nx - 1) / 2) * pas, (j - (nz - 1) / 2) * pas, rTrou, 0, Math.PI * 2, true);
    s.holes.push(t);
  }
  const g = new THREE.ExtrudeGeometry(s, { depth: ep - 2 * biseau, bevelEnabled: biseau > 0, bevelThickness: biseau,
    bevelSize: biseau, bevelSegments: 1, curveSegments: segments });
  g.rotateX(-Math.PI / 2);
  g.translate(0, y0 + biseau, 0);
  g.scale(MM, MM, MM);
  g.computeVertexNormals();
  return g;
}

/**
 * Étagère perforée d'incubateur (L × P × ep, en unités de la scène, centrée en x et z, épaisseur
 * centrée sur y = 0) : tôle inox percée de petits trous serrés, la même au repos et une fois tirée.
 */
const formesPerforees = new Map();
export function plateauPerfore(L, P, ep) {
  const cle = [L, P, ep].map((v) => v.toFixed(3)).join("|");
  if (!formesPerforees.has(cle)) {
    const pas = 0.24, rayon = 0.045;   // ≈ 3 cm entre trous, ≈ 1,2 cm de diamètre
    const nx = Math.max(1, Math.floor((L - 0.24) / pas)), nz = Math.max(1, Math.floor((P - 0.24) / pas));
    formesPerforees.set(cle, plaqueTrouee(L / MM, P / MM, ep / MM, nx, nz, pas / MM, rayon / MM,
      { y0: -ep / MM / 2, rCoin: 1, biseau: 0, segments: 8 }));
  }
  return new THREE.Mesh(formesPerforees.get(cle), new THREE.MeshStandardMaterial({ color: "#b8c5cb", metalness: 0.72, roughness: 0.34 }));
}
const centre = (i, n, pas) => (i - (n - 1) / 2) * pas;

/** Repères imprimés ou moulés autour d'une grille : lettres des rangées à gauche, numéros devant. */
function reperes(L, P, nx, nz, pas, y, couleur = "rgba(255,255,255,0.92)") {
  const k = 6, W = Math.round(L * k), Hh = Math.round(P * k);
  const tex = toile(`reperes|${L}|${P}|${nx}|${nz}|${pas}|${couleur}`, W, Hh, (c) => {
    c.fillStyle = couleur; c.textAlign = "center"; c.textBaseline = "middle";
    c.font = `800 ${Math.round(Math.min(pas * 0.42, 7) * k)}px ${POLICE}`;
    const marge = (L - (nx - 1) * pas) / 2, margeZ = (P - (nz - 1) * pas) / 2;
    for (let j = 0; j < nz; j++) c.fillText(LETTRES[j], (marge * 0.5) * k, (margeZ + j * pas) * k);
    for (let i = 0; i < nx; i++) c.fillText(String(i + 1), (marge + i * pas) * k, (P - margeZ * 0.45) * k);
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(L * MM, P * MM), new THREE.MeshBasicMaterial({ map: tex, transparent: true,
    depthWrite: false, toneMapped: false }));
  m.rotation.x = -Math.PI / 2;
  m.position.y = (y + 0.15) * MM;
  return m;
}

const COULEURS = ["#2563eb", "#f59e0b", "#16a34a", "#dc2626", "#f4f4f1", "#7c3aed", "#ec4899"];

/** Microtube 1,5 mL à bouchon à pression, pour un trou de portoir (lèvre posée à hauteur y en mm). */
function microtube(position, couleur, y, rotation = 0) {
  const t = construireTube({ id: position, nom: position, position, statut: "present", couleur_vue: couleur,
    type_tube: "Microtube 1,5 mL à pression" }, 0.96, false);
  t.position.y = y * MM - t.userData.hauteur * 0.95;
  t.rotation.y = rotation;
  return t;
}

/**
 * Grilles des portoirs de l'inventaire (cotes en mm) : un portoir posé sur une paillasse est rangé
 * comme une boîte. nx colonnes (1, 2…), nz rangées (A, B…), trous au pas « pas », dessus à H mm.
 */
export const GRILLES_PORTOIRS = {
  "portoir-ouvert": { nx: 16, nz: 5, pas: 14.5, H: 42, rTrou: 5.9 },
  "portoir-pcr": { nx: 12, nz: 8, pas: 9, H: 26, rTrou: 3.15 },
};
/** Coordonnées (x, z) en unités de scène du trou « B7 » d'une grille, ou null. */
export function trouPortoir(grille, texte) {
  const m = /^([A-Z])(\d+)$/.exec(String(texte || ""));
  if (!m) return null;
  const j = m[1].charCodeAt(0) - 65, i = Number(m[2]) - 1;
  if (j < 0 || j >= grille.nz || i < 0 || i >= grille.nx) return null;
  return { x: centre(i, grille.nx, grille.pas) * MM, z: centre(j, grille.nz, grille.pas) * MM, ligne: j, colonne: i };
}
/** Tubes d'un portoir de l'inventaire d'après sa fiche (champs.puits) : un même contenu, une même couleur. */
const TEINTES = ["#2563eb", "#f59e0b", "#16a34a", "#dc2626", "#7c3aed", "#ec4899", "#0891b2", "#65a30d"];
export function teintePortoir(nom) {
  let h = 0;
  for (const c of String(nom)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return TEINTES[h % TEINTES.length];
}
export function tubesDuPortoir(champs = {}) {
  return Object.entries(champs.puits || {}).filter(([, v]) => String(v || "").trim())
    .map(([texte, nom]) => ({ texte, nom, couleur: champs.puits_details?.[texte]?.couleur || teintePortoir(nom) }));
}
/** Tubes réels d'un portoir de l'inventaire : [{ texte: "B7", couleur }] posés dans leurs trous. */
function poserTubes(g, grille, tubes, fabriquer) {
  for (const t of tubes) {
    const p = trouPortoir(grille, t.texte);
    if (p) g.add(fabriquer(t).translateX(p.x).translateZ(p.z));
  }
}
/** Un tube de l'inventaire seul, à la hauteur où il repose dans un trou du portoir (x = z = 0) :
 * la vue d'un portoir ouvert le pose elle-même dans son trou, pour pouvoir le saisir et le déplacer. */
export function tubePortoir(modele, t) {
  if (modele === "portoir-pcr") {
    const tube = tubePCR({ couleur: t.couleur, liquide: t.couleur, volume: 0.3 });
    tube.position.y = (GRILLES_PORTOIRS["portoir-pcr"].H - 19.4) * MM;
    return tube;
  }
  return microtube(t.texte, t.couleur, GRILLES_PORTOIRS["portoir-ouvert"].H);
}

// --- Portoir à grille 80 places ------------------------------------------------------------------

/** Portoir 80 places (5 × 16, pas de 14,5 mm) en polypropylène : plateau percé, grille intermédiaire, flancs.
 * tubes : ceux de l'inventaire (le portoir est alors vide ailleurs) ; sinon, garni pour la vitrine. */
export function portoirGrille({ couleur = "#2f80ed", remplir = true, tubes = null, nx = 16, nz = 5 } = {}) {
  const pas = 14.5, L = nx * pas + 14, P = nz * pas + 16, H = 42;
  const g = new THREE.Group();
  const mat = pp(couleur, 0.4);
  g.add(new THREE.Mesh(plaqueTrouee(L, P, 3.2, nx, nz, pas, 5.9, { y0: H - 3.2, rCoin: 5 }), mat));
  g.add(new THREE.Mesh(plaqueTrouee(L - 6, P - 6, 2, nx, nz, pas, 3.4, { y0: 14, rCoin: 4, biseau: 0.5 }), mat));
  // Flancs pleins aux deux bouts, jupes longues sous le plateau, pieds.
  for (const s of [-1, 1]) {
    const flanc = new THREE.Mesh(new RoundedBoxGeometry(2.6 * MM, H * MM, P * MM, 1, 0.8 * MM), mat);
    flanc.position.set(s * (L / 2 - 1.3) * MM, H / 2 * MM, 0); g.add(flanc);
    const jupe = new THREE.Mesh(new RoundedBoxGeometry(L * MM, 9 * MM, 1.8 * MM, 1, 0.6 * MM), mat);
    jupe.position.set(0, (H - 7) * MM, s * (P / 2 - 0.9) * MM); g.add(jupe);
    const longeron = new THREE.Mesh(new RoundedBoxGeometry((L - 6) * MM, 4 * MM, 1.8 * MM, 1, 0.5 * MM), mat);
    longeron.position.set(0, 2 * MM, s * (P / 2 - 3) * MM); g.add(longeron);
  }
  g.add(reperes(L, P, nx, nz, pas, H));
  if (tubes) poserTubes(g, { ...GRILLES_PORTOIRS["portoir-ouvert"], nx, nz }, tubes, (t) => microtube(t.texte, t.couleur, H));
  else if (remplir) {
    // Portoir garni en partie, en quinconce : les couvercles ne se chevauchent pas.
    let n = 0;
    for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      if ((i + j) % 2 || (i * 7 + j * 3) % 5 === 0) continue;
      g.add(microtube(`${LETTRES[j]}${i + 1}`, COULEURS[n++ % COULEURS.length], H)
        .translateX(centre(i, nx, pas) * MM).translateZ(centre(j, nz, pas) * MM));
    }
  }
  return g;
}

// --- Portoir flottant -------------------------------------------------------------------------------

/** Portoir flottant en mousse (4 × 5 trous pour microtubes 1,5 mL), qu'on pose sur le bain-marie. */
export function portoirFlottant({ couleur = "#f59e0b", remplir = true } = {}) {
  const nx = 5, nz = 4, pas = 20, L = nx * pas + 12, P = nz * pas + 12, E = 22, flotte = 18;
  const g = new THREE.Group();
  const mousse = pp(couleur, 0.95);
  g.add(new THREE.Mesh(plaqueTrouee(L, P, E, nx, nz, pas, 5.6, { y0: flotte, rCoin: 10, biseau: 2.5 }), mousse));
  // Pastille de repère imprimée sur le dessus.
  g.add(reperes(L, P, nx, nz, pas, flotte + E, "rgba(30,41,59,0.7)"));
  if (remplir) {
    let n = 0;
    for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      if ((i + j) % 2) continue;
      g.add(microtube(`${LETTRES[j]}${i + 1}`, COULEURS[n++ % COULEURS.length], flotte + E)
        .translateX(centre(i, nx, pas) * MM).translateZ(centre(j, nz, pas) * MM));
    }
  }
  // Surface de l'eau du bain-marie, sous le portoir.
  const eau = new THREE.Mesh(new THREE.PlaneGeometry((L + 50) * MM, (P + 50) * MM), new THREE.MeshPhysicalMaterial({
    color: "#7cc4e6", roughness: 0.05, transparent: true, opacity: 0.35, depthWrite: false }));
  eau.rotation.x = -Math.PI / 2; eau.position.y = (flotte + 6) * MM;
  g.add(eau);
  return g;
}

// --- PCR 96 ------------------------------------------------------------------------------------------

const SBS = { L: 127.8, P: 85.5, pas: 9 };

/** Géométrie d'un tube PCR 0,2 mL (Ø 6 mm, 21 mm), bord haut à y = 0. */
function formeTubePCR() {
  return new THREE.LatheGeometry([[0, -20.6], [0.7, -20.4], [1.4, -19.4], [2.55, -9], [2.85, -6.5], [2.95, -0.8], [3.35, -0.4],
    [3.35, 0], [2.6, 0], [2.6, -1.5]].map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), 20);
}
/** Bouchon plat d'une barrette : piston dans le tube et disque du dessus. */
function formeBouchonPCR(bombe = false) {
  return new THREE.LatheGeometry([[0, -1.6], [2.45, -1.6], [2.55, 0], [3.25, 0.1], [3.3, 0.9], [3.1, 1.2],
    ...(bombe ? [[2.2, 1.9], [0, 2.3]] : [[0, 1.2]])].map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), 20);
}

/** Barrette de 8 tubes PCR et sa barrette de bouchons, le long de z (rangées A à H), bord haut à y = 0. */
export function barrettePCR({ couleurBouchons = "#eef3f4", tubes = "#eef5f7" } = {}) {
  const g = new THREE.Group();
  const matTube = clair(tubes, 0.55), matBouchon = new THREE.MeshPhysicalMaterial({ color: couleurBouchons, roughness: 0.25,
    clearcoat: 0.6, transparent: true, opacity: 0.88 });
  const ft = formeTubePCR(), fb = formeBouchonPCR();
  for (let j = 0; j < 8; j++) {
    const z = centre(j, 8, SBS.pas) * MM;
    const t = new THREE.Mesh(ft, matTube); t.position.z = z; g.add(t);
    const b = new THREE.Mesh(fb, matBouchon); b.position.z = z; g.add(b);
  }
  // Ponts entre les tubes et bande souple qui relie les bouchons.
  const pont = new THREE.Mesh(new THREE.BoxGeometry(1.2 * MM, 0.6 * MM, 7 * SBS.pas * MM), matTube);
  pont.position.set(3.2 * MM, -0.3 * MM, 0); g.add(pont);
  const bande = new THREE.Mesh(new THREE.BoxGeometry(1.4 * MM, 0.5 * MM, 7 * SBS.pas * MM), matBouchon);
  bande.position.set(-3.6 * MM, 0.35 * MM, 0); g.add(bande);
  return g;
}

/** Portoir PCR 96 puits au format SBS : bloc percé 8 × 12, repères A–H et 1–12, couvercle posé à côté. */
export function portoirPCR({ couleur = "#0ea5e9", barrettes = [], tubes = null } = {}) {
  const { L, P, pas } = SBS, H = 26;
  const g = new THREE.Group();
  const mat = pp(couleur, 0.42);
  g.add(new THREE.Mesh(plaqueTrouee(L, P, 3, 12, 8, pas, 3.15, { y0: H - 3, rCoin: 4 }), mat));
  g.add(new THREE.Mesh(plaqueTrouee(L - 4, P - 4, 2, 12, 8, pas, 1.8, { y0: 4, rCoin: 3, biseau: 0.5 }), mat));
  // Jupe tout autour, coin chanfreiné (repère A1).
  for (const [l, p, x, z] of [[L, 1.8, 0, P / 2 - 0.9], [L, 1.8, 0, -P / 2 + 0.9], [1.8, P, L / 2 - 0.9, 0], [1.8, P, -L / 2 + 0.9, 0]]) {
    const m = new THREE.Mesh(new RoundedBoxGeometry(l * MM, H * MM, p * MM, 1, 0.6 * MM), mat);
    m.position.set(x * MM, H / 2 * MM, z * MM); g.add(m);
  }
  g.add(reperes(L, P, 12, 8, pas, H));
  for (const { colonne, ...options } of barrettes) {
    const b = barrettePCR(options);
    b.position.set(centre(colonne, 12, pas) * MM, (H + 0.2) * MM, 0);
    g.add(b);
  }
  // Tubes PCR de l'inventaire : la collerette repose sur le bloc, le bouchon de la couleur choisie.
  if (tubes) poserTubes(g, GRILLES_PORTOIRS["portoir-pcr"], tubes, (t) => {
    const tube = tubePCR({ couleur: t.couleur, liquide: t.couleur, volume: 0.3 });
    tube.position.y = (H - 19.4) * MM;
    return tube;
  });
  return g;
}

/** Plaque PCR 96 puits à jupe (127,8 × 85,5 × 16 mm) : pont percé, puits coniques à rebord, jupe à coin coupé. */
export function plaquePCR({ couleur = "#f3f4f1", film = false } = {}) {
  const { L, P, pas } = SBS, H = 16, yPont = 10;
  const g = new THREE.Group();
  const mat = new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.3, clearcoat: 0.3, transparent: true, opacity: 0.94 });
  // Jupe : contour avec coin chanfreiné en H1.
  const s = new THREE.Shape();
  s.moveTo(-L / 2, -P / 2); s.lineTo(L / 2 - 6, -P / 2); s.lineTo(L / 2, -P / 2 + 6); s.lineTo(L / 2, P / 2); s.lineTo(-L / 2, P / 2); s.closePath();
  const t = new THREE.Path();
  t.moveTo(-L / 2 + 1.4, -P / 2 + 1.4); t.lineTo(-L / 2 + 1.4, P / 2 - 1.4); t.lineTo(L / 2 - 1.4, P / 2 - 1.4);
  t.lineTo(L / 2 - 1.4, -P / 2 + 6.6); t.lineTo(L / 2 - 6.6, -P / 2 + 1.4); t.closePath();
  s.holes.push(t);
  const jupe = new THREE.ExtrudeGeometry(s, { depth: 6, bevelEnabled: false });
  jupe.rotateX(-Math.PI / 2); jupe.scale(MM, MM, MM);
  g.add(new THREE.Mesh(jupe, mat));
  g.add(new THREE.Mesh(plaqueTrouee(L - 3, P - 3, 1.2, 12, 8, pas, 2.9, { y0: yPont, rCoin: 2, biseau: 0 }), mat));
  // Paroi verticale entre la jupe et le pont.
  const paroi = new THREE.Mesh(new THREE.BoxGeometry((L - 8) * MM, (yPont - 6) * MM, (P - 8) * MM), mat);
  paroi.position.y = (6 + (yPont - 6) / 2) * MM; g.add(paroi);
  // 96 puits : rebord surélevé et cône sous le pont.
  const puits = new THREE.LatheGeometry([[0, 1.2], [0.7, 1.4], [1.5, 2.6], [2.55, 8.5], [2.8, yPont], [2.9, H - 0.4], [3.25, H - 0.2],
    [3.25, H], [2.6, H], [2.6, H - 1.5]].map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), 18);
  const lot = new THREE.InstancedMesh(puits, mat, 96);
  const m4 = new THREE.Matrix4();
  for (let i = 0; i < 12; i++) for (let j = 0; j < 8; j++) lot.setMatrixAt(i * 8 + j, m4.makeTranslation(centre(i, 12, pas) * MM, 0, centre(j, 8, pas) * MM));
  g.add(lot);
  g.add(reperes(L - 3, P - 3, 12, 8, pas, yPont + 1.2, "rgba(30,41,59,0.75)"));
  if (film) {
    const f = new THREE.Mesh(new THREE.PlaneGeometry((L - 6) * MM, (P - 6) * MM), new THREE.MeshPhysicalMaterial({ color: "#cfd8dc",
      metalness: 0.7, roughness: 0.35, transparent: true, opacity: 0.85 }));
    f.rotation.x = -Math.PI / 2; f.position.y = (H + 0.1) * MM; g.add(f);
  }
  return g;
}

// --- Tube PCR 0,2 mL ---------------------------------------------------------------------------------

/**
 * Tube PCR 0,2 mL à paroi fine, en polypropylène translucide, coté en mm (Ø 6 mm, 21,5 mm de haut) :
 * pointe conique fine, épaulement, corps droit, collerette, bouchon plat (ou bombé) relié par une
 * languette souple. ouvert : angle du bouchon autour de sa charnière (0 = fermé).
 */
export function tubePCR({ ouvert = 0, bombe = false, couleur = "#eef4f6", liquide = "", volume = 0.35 } = {}) {
  const g = new THREE.Group(), m = new THREE.Group();
  m.scale.setScalar(MM);
  g.add(m);
  const pp = new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.22, clearcoat: 0.7, clearcoatRoughness: 0.2,
    transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false });
  const ppPlein = new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.3, clearcoat: 0.5, transparent: true, opacity: 0.82 });
  const V = (r, y) => new THREE.Vector2(r, y);
  // Corps : profil extérieur puis paroi intérieure (0,25 mm) en un seul tour.
  const ext = [[0, 0], [0.45, 0.06], [0.8, 0.3], [1.05, 0.75], [1.6, 3], [2.25, 8.5], [2.55, 11.4], [2.72, 12.4], [2.8, 13.4],
    [2.9, 19.4], [3.05, 19.6], [3.3, 19.75], [3.34, 20.6], [3.2, 20.8], [2.62, 20.8]];
  const int = [[2.55, 20.6], [2.55, 13.4], [2.47, 12.4], [2.3, 11.4], [2.0, 8.5], [1.35, 3], [0.82, 0.8], [0.5, 0.42], [0, 0.32]];
  m.add(new THREE.Mesh(new THREE.LatheGeometry([...ext, ...int].map(([r, y]) => V(r, y)), 48), pp));
  // Anneau d'arrêt sous la collerette, un peu plus opaque.
  const anneau = new THREE.Mesh(new THREE.TorusGeometry(2.93, 0.14, 8, 48), ppPlein);
  anneau.rotation.x = Math.PI / 2; anneau.position.y = 19.4; m.add(anneau);
  // Liquide au fond (réaction de PCR, quelques dizaines de µL).
  if (liquide) {
    const yl = 3 + volume * 9, rl = (y) => (y < 3 ? 0.5 + (1.35 - 0.5) * y / 3 : 1.35 + (2.0 - 1.35) * (y - 3) / 5.5) - 0.02;
    const pts = [V(0, 0.34), V(0.5, 0.44)];
    for (let y = 1; y <= yl; y += 0.8) pts.push(V(rl(y), y));
    pts.push(V(rl(yl), yl), V(0, yl));
    const goutte = new THREE.Mesh(new THREE.LatheGeometry(pts, 32), new THREE.MeshPhysicalMaterial({ color: liquide, roughness: 0.1,
      envMapIntensity: 0.3 }));
    goutte.renderOrder = -1;
    m.add(goutte);
  }
  // Bouchon : piston qui entre dans le tube, disque, zone d'écriture dépolie, ergot d'ouverture.
  const bouchon = new THREE.Group();
  const prof = [[0, -2.1], [2.35, -2.1], [2.5, -1.7], [2.58, -0.2], [2.7, 0], [3.25, 0], [3.4, 0.15], [3.4, 0.85], [3.25, 1.0]];
  const dessus = bombe ? [[2.9, 1.05], [2.4, 1.6], [1.4, 2.0], [0, 2.1]] : [[2.95, 1.0], [2.85, 0.85], [0, 0.85]];
  bouchon.add(new THREE.Mesh(new THREE.LatheGeometry([...prof, ...dessus].map(([r, y]) => V(r, y)), 48), ppPlein));
  if (!bombe) {
    const ecriture = new THREE.Mesh(new THREE.CircleGeometry(2.55, 40), new THREE.MeshStandardMaterial({ color: "#f8fafb", roughness: 0.85,
      transparent: true, opacity: 0.7 }));
    ecriture.rotation.x = -Math.PI / 2; ecriture.position.y = 0.87; bouchon.add(ecriture);
  }
  const ergot = new THREE.Mesh(new RoundedBoxGeometry(1.6, 0.5, 2.2, 2, 0.2), ppPlein);
  ergot.position.set(-3.9, 0.5, 0); bouchon.add(ergot);
  // Charnière : le bouchon pivote autour d'un axe parallèle à z, côté +x, juste au-dessus de la collerette.
  const pivot = new THREE.Group();
  pivot.position.set(4.3, 21.2, 0);
  bouchon.position.set(-4.3, 0.4 - 0.4, 0);
  pivot.add(bouchon);
  pivot.rotation.z = -ouvert;
  m.add(pivot);
  // Languette souple : du bord de la collerette au bord du bouchon, en arc.
  m.updateMatrixWorld(true);
  const debut = new THREE.Vector3(3.3, 20.3, 0);
  const fin = bouchon.localToWorld(new THREE.Vector3(3.3, 0.5, 0));
  m.worldToLocal(fin);
  const sortie = debut.clone().add(new THREE.Vector3(1.4, 0.4, 0));
  const entree = fin.clone().add(bouchon.localToWorld(new THREE.Vector3(4.7, 0.5, 0)).sub(bouchon.localToWorld(new THREE.Vector3(3.3, 0.5, 0))));
  const courbe = new THREE.CubicBezierCurve3(debut, sortie, entree, fin);
  const languette = new THREE.Mesh(new THREE.TubeGeometry(courbe, 24, 0.32, 8, false), ppPlein);
  languette.scale.set(1, 1, 1);
  m.add(languette);
  const large = new THREE.Mesh(new THREE.TubeGeometry(courbe, 24, 0.22, 6, false), ppPlein);
  for (const dz of [-0.9, 0.9]) { const l = large.clone(); l.position.z = dz; m.add(l); }
  return g;
}

// --- Aperçus de la galerie ---------------------------------------------------------------------------

function rangee(objets, ecart = 0.6) {
  const g = new THREE.Group();
  let x = 0;
  for (const o of objets) {
    const b = new THREE.Box3().setFromObject(o);
    o.position.x += x - b.min.x;
    g.add(o);
    x += b.max.x - b.min.x + ecart;
  }
  return g;
}

export const apercus = {
  "tube-pcr": () => {
    const ouvert = tubePCR({ ouvert: 2.3 }); ouvert.rotation.y = -0.5;
    return rangee([tubePCR({ liquide: "#f472b6" }), ouvert, tubePCR({ bombe: true, liquide: "#60a5fa", volume: 0.2 }),
      tubePCR({ couleur: "#a7f3d0" }), tubePCR({ couleur: "#fde68a", bombe: true })], 0.12);
  },
  "portoir-ouvert": (_, options = {}) => options.miniature
    ? portoirGrille({ nx:options.format?.colonnes, nz:options.format?.lignes, remplir:!options.format })
    : rangee([portoirGrille(), portoirFlottant()], 1),
  // La galerie montre le portoir et ses plaques ; une vignette (ajout d'une boîte) ne montre que le
  // portoir 8 × 12, l'objet qu'on ajoute vraiment.
  "portoir-pcr": (_, options = {}) => options.miniature
    ? portoirPCR({ barrettes: options.contenu === false ? [] : [{ colonne: 0 }, { colonne: 1 }, { colonne: 2, couleurBouchons: "#86efac" }] })
    : rangee([
      portoirPCR({ barrettes: [{ colonne: 0 }, { colonne: 1 }, { colonne: 2, couleurBouchons: "#86efac" }, { colonne: 5, couleurBouchons: "#fca5a5" }] }),
      plaquePCR(),
      plaquePCR({ film: true }),
    ], 0.8),
};
