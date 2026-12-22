/* Consommables de culture cellulaire, aux cotes des modèles courants des grandes marques (format SBS,
 * col incliné, bouchon ventilé à membrane…), sans aucune marque ni logo :
 *  - plaques de culture 6, 12, 24, 48 et 96 puits en polystyrène cristal, puits à rebord surélevé,
 *    coin A1 chanfreiné, repères moulés, couvercle à anneaux anti-condensation ;
 *  - plaque 384 puits (parois noires ou blanches, fond clair) et plaque deep-well 96 puits carrés en
 *    polypropylène, avec ou sans natte de fermeture ;
 *  - boîtes de Pétri 35, 60, 90, 100 et 150 mm, avec gélose, colonies et piles de boîtes ;
 *  - flasques T25, T75 et T175 à col incliné, bouchon ventilé ou plein, zone d'écriture dépolie ;
 *  - flasques multicouches : flasque à 10 couches et pile de chambres à deux ports.
 *
 * Échelle : 1 unité = 20 mm, comme les tubes. Cotes en millimètres.
 */
import * as THREE from "../../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { toile } from "../outils.js";

const MM = 0.05;
const POLICE = "system-ui, -apple-system, 'Helvetica Neue', sans-serif";
const FEUTRE = "'Marker Felt', 'Chalkboard SE', 'Comic Sans MS', " + POLICE;
const LETTRES = "ABCDEFGHIJKLMNOP";
const ROUGE_PHENOL = "#d8325c";

/** Polystyrène cristal des consommables de culture. */
const cristal = (opacite = 0.3, teinte = "#f2f8fa") => new THREE.MeshPhysicalMaterial({ color: teinte, roughness: 0.05,
  clearcoat: 1, clearcoatRoughness: 0.05, transparent: true, opacity: opacite, side: THREE.DoubleSide, depthWrite: false });
const opaque = (couleur, rugosite = 0.45, extra = {}) => new THREE.MeshStandardMaterial({ color: couleur, roughness: rugosite, ...extra });
const milieu = (couleur = ROUGE_PHENOL, opacite = 0.72) => new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.08,
  clearcoat: 0.6, transparent: true, opacity: opacite, depthWrite: false });
/** Petit générateur pseudo-aléatoire, pour que l'aperçu soit toujours le même. */
const hasard = (graine) => () => ((graine = (graine * 16807) % 2147483647) - 1) / 2147483646;

// --- Géométries ----------------------------------------------------------------------------------------

/** Contour SBS : coins arrondis, coin A1 (arrière gauche) chanfreiné. Coordonnées de forme : y = −z. */
function contour(chemin, L, P, r, c = 0) {
  const x0 = -L / 2, x1 = L / 2, y0 = -P / 2, y1 = P / 2;
  chemin.moveTo(x0 + r, y0); chemin.lineTo(x1 - r, y0); chemin.quadraticCurveTo(x1, y0, x1, y0 + r);
  chemin.lineTo(x1, y1 - r); chemin.quadraticCurveTo(x1, y1, x1 - r, y1);
  if (c > 0) { chemin.lineTo(x0 + c, y1); chemin.lineTo(x0, y1 - c); }
  else { chemin.lineTo(x0 + r, y1); chemin.quadraticCurveTo(x0, y1, x0, y1 - r); }
  chemin.lineTo(x0, y0 + r); chemin.quadraticCurveTo(x0, y0, x0 + r, y0);
  return chemin;
}
/** Rectangle arrondi centré en (cx, cy) : trou de puits carré. */
function carre(chemin, cx, cy, c, r) {
  const x0 = cx - c / 2, y0 = cy - c / 2;
  chemin.moveTo(x0 + r, y0); chemin.lineTo(x0 + c - r, y0); chemin.quadraticCurveTo(x0 + c, y0, x0 + c, y0 + r);
  chemin.lineTo(x0 + c, y0 + c - r); chemin.quadraticCurveTo(x0 + c, y0 + c, x0 + c - r, y0 + c);
  chemin.lineTo(x0 + r, y0 + c); chemin.quadraticCurveTo(x0, y0 + c, x0, y0 + c - r);
  chemin.lineTo(x0, y0 + r); chemin.quadraticCurveTo(x0, y0, x0 + r, y0);
  return chemin;
}
/** Extrusion verticale d'une forme, de y0 à y0 + ep (mm), mise à l'échelle. */
function extruder(forme, ep, y0 = 0, courbes = 10) {
  const g = new THREE.ExtrudeGeometry(forme, { depth: ep, bevelEnabled: false, curveSegments: courbes });
  g.rotateX(-Math.PI / 2); g.translate(0, y0, 0); g.scale(MM, MM, MM); g.computeVertexNormals();
  return g;
}
/** Cadre SBS : contour extérieur L × P moins le contour intérieur (paroi e). */
function cadre(L, P, e, r, c, h, y0) {
  const s = contour(new THREE.Shape(), L, P, r, c);
  s.holes.push(contour(new THREE.Path(), L - 2 * e, P - 2 * e, Math.max(0.5, r - e), Math.max(0, c - e * 0.6)));
  return extruder(s, h, y0);
}
const tour = (points, segments = 32) => new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), segments);
const centre = (i, n, pas) => (i - (n - 1) / 2) * pas;

/** Instances d'une même géométrie aux centres d'une grille (mm), avec une hauteur y (mm). */
function grille(geo, mat, nx, nz, pas, y = 0, garder = () => true) {
  const pos = [];
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) if (garder(i, j)) pos.push([centre(i, nx, pas), centre(j, nz, pas)]);
  const lot = new THREE.InstancedMesh(geo, mat, Math.max(1, pos.length));
  const m4 = new THREE.Matrix4();
  pos.forEach(([x, z], k) => lot.setMatrixAt(k, m4.makeTranslation(x * MM, y * MM, z * MM)));
  lot.count = pos.length;
  return lot;
}

/** Repères moulés : lettres des rangées à gauche, numéros des colonnes à l'arrière. */
function reperes(L, P, nx, nz, pas, y, couleur = "rgba(55,65,81,0.6)") {
  const k = 6, W = Math.round(L * k), Hh = Math.round(P * k);
  const tex = toile(`culture-reperes|${L}|${P}|${nx}|${nz}|${pas}|${couleur}`, W, Hh, (c) => {
    c.fillStyle = couleur; c.textAlign = "center"; c.textBaseline = "middle";
    c.font = `700 ${Math.round(Math.min(pas * 0.4, 5) * k)}px ${POLICE}`;
    const mx = (L - (nx - 1) * pas) / 2, mz = (P - (nz - 1) * pas) / 2;
    for (let j = 0; j < nz; j++) c.fillText(LETTRES[j], mx * 0.45 * k, (mz + j * pas) * k);
    for (let i = 0; i < nx; i++) c.fillText(String(i + 1), (mx + i * pas) * k, mz * 0.42 * k);
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(L * MM, P * MM), new THREE.MeshBasicMaterial({ map: tex, transparent: true,
    depthWrite: false, toneMapped: false }));
  m.rotation.x = -Math.PI / 2; m.position.y = (y + 0.08) * MM;
  return m;
}

/** Écriture au feutre (zone dépolie ou couvercle). */
function textureFeutre(texte, l, h, { fond = "rgba(255,255,255,0)", encre = "#1e3a8a" } = {}) {
  const k = 8, W = Math.round(l * k), Hh = Math.round(h * k);
  return toile(`feutre|${texte}|${l}|${h}|${fond}|${encre}`, W, Hh, (c) => {
    c.clearRect(0, 0, W, Hh);
    c.fillStyle = fond; c.fillRect(0, 0, W, Hh);
    const lignes = texte.split("\n");
    c.fillStyle = encre; c.textAlign = "left"; c.textBaseline = "middle";
    const t = Math.min(Hh / (lignes.length + 0.6), W / 7);
    c.font = `700 ${t}px ${FEUTRE}`;
    lignes.forEach((ligne, i) => c.fillText(ligne, W * 0.07, Hh * (i + 0.8) / (lignes.length + 0.6), W * 0.88));
  });
}
function planHorizontal(l, p, texture, x, y, z, rotZ = 0) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(l * MM, p * MM), new THREE.MeshBasicMaterial({ map: texture, transparent: true,
    depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.rotation.z = rotZ; m.position.set(x * MM, y * MM, z * MM);
  return m;
}

// --- Plaques de culture ----------------------------------------------------------------------------------

const SBS = { L: 127.8, P: 85.5 };
/** Formats des plaques de culture (cotes communes aux grandes marques). */
export const PLAQUES = {
  6: { nx: 3, nz: 2, pas: 39.1, d: 34.8, H: 17.5, milieu: 0.22 },
  12: { nx: 4, nz: 3, pas: 26, d: 22.1, H: 17.5, milieu: 0.25 },
  24: { nx: 6, nz: 4, pas: 19.3, d: 15.6, H: 17.5, milieu: 0.28 },
  48: { nx: 8, nz: 6, pas: 13.1, d: 11, H: 17.5, milieu: 0.3 },
  96: { nx: 12, nz: 8, pas: 9, d: 6.9, H: 14.2, milieu: 0.45 },
};

/** Couvercle de plaque : plateau plat, jupe, anneaux anti-condensation au-dessus de chaque puits. */
function couvercle(L, P, H, f) {
  const g = new THREE.Group(), mat = cristal(0.24);
  const hj = 7.5, e = 0.9;
  g.add(new THREE.Mesh(cadre(L + 0.6, P + 0.6, e, 4.5, 5, hj, H + 2.6 - hj), mat));
  g.add(new THREE.Mesh(extruder(contour(new THREE.Shape(), L + 0.6, P + 0.6, 4.5, 5), 1, H + 1.6), mat));
  if (f) {
    const r = f.d / 2 + 0.6;
    const anneauGeo = new THREE.TorusGeometry(r * MM, 0.35 * MM, 6, f.nx > 8 ? 18 : 40);
    anneauGeo.rotateX(Math.PI / 2);
    g.add(grille(anneauGeo, mat, f.nx, f.nz, f.pas, H + 1.55));
  }
  return g;
}

/**
 * Plaque de culture 6 à 96 puits, format SBS, en polystyrène cristal traité culture.
 * remplis : fraction des puits garnis de milieu (colonne par colonne) ; couvercle : posé, soulevé (mm)
 * ou absent.
 */
export function plaqueCulture(puits = 96, { remplis = 1, teinte = ROUGE_PHENOL, couvercle: avecCouvercle = true, souleve = 0 } = {}) {
  const f = PLAQUES[puits], { L, P } = SBS, { nx, nz, pas, d, H } = f, r = d / 2;
  const g = new THREE.Group(), mat = cristal(0.3);
  // Bride basse au format SBS, puis corps un peu plus étroit sur lequel s'emboîte le couvercle.
  g.add(new THREE.Mesh(cadre(L, P, 1.2, 4, 5, 2.6, 0), mat));
  const rebord = contour(new THREE.Shape(), L, P, 4, 5);
  rebord.holes.push(contour(new THREE.Path(), L - 4.6, P - 4.6, 2.5, 3.6));
  g.add(new THREE.Mesh(extruder(rebord, 0.7, 2.6), mat));
  g.add(new THREE.Mesh(cadre(L - 2.6, P - 2.6, 1, 3, 4.2, H - 3.3, 3.3), mat));
  // Plateau supérieur percé d'un trou par puits.
  const plateau = contour(new THREE.Shape(), L - 2.6, P - 2.6, 3, 4.2);
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
    const t = new THREE.Path(); t.absarc(centre(i, nx, pas), -centre(j, nz, pas), r + 0.7, 0, Math.PI * 2, true); plateau.holes.push(t);
  }
  g.add(new THREE.Mesh(extruder(plateau, 1, H - 1, puits > 24 ? 6 : 12), mat));
  // Puits : fond plat, paroi, rebord surélevé de 0,6 mm contre la contamination croisée.
  const yb = puits >= 96 ? 2.8 : 2.2;
  const puitsGeo = tour([[0, yb - 0.5], [r + 0.4, yb - 0.5], [r + 0.7, yb + 0.2], [r + 0.7, H + 0.6], [r, H + 0.6], [r, yb], [0, yb]],
    puits >= 48 ? 20 : 40);
  g.add(grille(puitsGeo, mat, nx, nz, pas));
  // Milieu de culture, avec un ménisque discret.
  const hm = (H - yb) * f.milieu;
  if (remplis > 0) {
    const pleins = Math.round(nx * remplis);
    const geo = tour([[0, yb], [r - 0.05, yb], [r - 0.05, yb + hm + 0.4], [r * 0.85, yb + hm], [0, yb + hm]], puits >= 48 ? 18 : 36);
    g.add(grille(geo, milieu(teinte), nx, nz, pas, 0, (i) => i < pleins));
    // Tapis cellulaire au fond : voile mat très léger.
    const tapis = new THREE.CircleGeometry((r - 0.1) * MM, 24); tapis.rotateX(-Math.PI / 2);
    g.add(grille(tapis, new THREE.MeshBasicMaterial({ color: "#d8c3b4", transparent: true, opacity: 0.35, depthWrite: false }),
      nx, nz, pas, yb + 0.05, (i) => i < pleins));
  }
  g.add(reperes(L - 2.6, P - 2.6, nx, nz, pas, H));
  if (avecCouvercle) {
    const c = couvercle(L, P, H, f);
    c.position.y = souleve * MM;
    c.name = "couvercle";
    g.add(c);
  }
  return g;
}

/** Plaque 384 puits carrés (parois noires ou blanches, fond clair), ou cristal. */
export function plaque384({ parois = "noir", remplis = 0.5, couvercle: avecCouvercle = false } = {}) {
  const { L, P } = SBS, H = 14.4, pas = 4.5, c = 3.7, nx = 24, nz = 16;
  const g = new THREE.Group();
  const corps = parois === "cristal" ? cristal(0.35) : opaque(parois === "noir" ? "#1d2125" : "#f4f5f3", parois === "noir" ? 0.55 : 0.4);
  g.add(new THREE.Mesh(cadre(L, P, 1.2, 4, 5, 3, 0), corps));
  const bloc = contour(new THREE.Shape(), L - 2.6, P - 2.6, 3, 4.2);
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) bloc.holes.push(carre(new THREE.Path(), centre(i, nx, pas), -centre(j, nz, pas), c, 0.5));
  g.add(new THREE.Mesh(extruder(bloc, H - 2, 2, 3), corps));
  // Fond clair des puits (film optique), vu à travers les puits.
  const fond = new THREE.Mesh(new THREE.BoxGeometry((L - 4) * MM, 0.4 * MM, (P - 4) * MM), opaque(parois === "noir" ? "#8a949c" : "#e6eaed", 0.3));
  fond.position.y = 2.2 * MM; g.add(fond);
  if (remplis > 0) {
    const geo = new THREE.BoxGeometry((c - 0.15) * MM, 5 * MM, (c - 0.15) * MM);
    g.add(grille(geo, milieu(ROUGE_PHENOL, 0.75), nx, nz, pas, 4.9, (i) => i < Math.round(nx * remplis)));
  }
  g.add(reperes(L - 2.6, P - 2.6, nx, nz, pas, H, parois === "noir" ? "rgba(255,255,255,0.75)" : "rgba(55,65,81,0.7)"));
  if (avecCouvercle) g.add(couvercle(L, P, H, null));
  return g;
}

/** Plaque deep-well 96 puits carrés de 2 mL, polypropylène naturel ; natte silicone en option. */
export function deepWell({ remplis = 0.75, liquide = "#e9c46a", natte = false } = {}) {
  const { L, P } = SBS, H = 44, pas = 9, c = 8.2, nx = 12, nz = 8;
  const g = new THREE.Group();
  const pp = new THREE.MeshPhysicalMaterial({ color: "#eef0ea", roughness: 0.38, transmission: 0, transparent: true, opacity: 0.9, clearcoat: 0.2 });
  g.add(new THREE.Mesh(cadre(L, P, 1.2, 4, 5, 6, 0), pp));
  const bloc = contour(new THREE.Shape(), L - 2.4, P - 2.4, 3, 4.2);
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) bloc.holes.push(carre(new THREE.Path(), centre(i, nx, pas), -centre(j, nz, pas), c, 1));
  g.add(new THREE.Mesh(extruder(bloc, H - 4, 4, 4), pp));
  const fond = new THREE.Mesh(new THREE.BoxGeometry((L - 3) * MM, 1.5 * MM, (P - 3) * MM), pp);
  fond.position.y = 4.5 * MM; g.add(fond);
  // Liquide dans les puits (fond en V simplifié par une pyramide).
  if (remplis > 0) {
    const geo = new THREE.BoxGeometry((c - 0.2) * MM, 24 * MM, (c - 0.2) * MM);
    g.add(grille(geo, milieu(liquide, 0.85), nx, nz, pas, 17, (i) => i < Math.round(nx * remplis)));
  }
  g.add(reperes(L - 2.4, P - 2.4, nx, nz, pas, H));
  if (natte) {
    const sil = opaque("#9aa3a8", 0.75);
    const tapis = new THREE.Mesh(extruder(contour(new THREE.Shape(), L - 3, P - 3, 3, 4), 1.6, H), sil); g.add(tapis);
    const bouchon = new THREE.CylinderGeometry(3.4 * MM, 3.4 * MM, 1 * MM, 18);
    g.add(grille(bouchon, sil, nx, nz, pas, H + 2.1));
  }
  return g;
}

// --- Boîtes de Pétri ------------------------------------------------------------------------------------

/** Diamètre et hauteur (mm) des boîtes de Pétri courantes. */
export const PETRI = { 35: [35, 10], 60: [60, 15], 90: [90, 14.2], 100: [100, 20], 150: [150, 20] };
const GELOSES = { lb: ["#e2c46f", 0.72], sang: ["#b3121c", 0.95], mac: ["#c4467d", 0.82], sabouraud: ["#ead9a2", 0.8], milieu: [ROUGE_PHENOL, 0.55] };

/**
 * Boîte de Pétri : fond à anneau d'empilement, couvercle à taquets d'aération. contenu : clé de GELOSES
 * ou null ; colonies : nombre de colonies sur la gélose ; ouvert : couvercle retourné à côté.
 */
export function boitePetri(diametre = 90, { contenu = null, colonies = 0, ouvert = false, texte = "" } = {}) {
  const [D, h] = PETRI[diametre], R = D / 2, seg = diametre > 60 ? 72 : 48;
  const g = new THREE.Group(), mat = cristal(0.3);
  // Fond : anneau d'appui, plancher, paroi droite.
  g.add(new THREE.Mesh(tour([[0, 0.9], [R - 2.2, 0.9], [R - 2.2, 0], [R - 1.4, 0], [R - 0.6, 0.6], [R - 0.6, h - 1.4],
    [R - 1.2, h - 1.4], [R - 1.2, 1.5], [0, 1.5]], seg), mat));
  if (contenu) {
    const [couleur, op] = GELOSES[contenu];
    const hg = contenu === "milieu" ? h * 0.18 : h * 0.42;
    const gelose = new THREE.Mesh(tour([[0, 1.5], [R - 1.25, 1.5], [R - 1.25, 1.5 + hg + 0.5], [R - 2.2, 1.5 + hg], [0, 1.5 + hg]], seg),
      op >= 0.9 ? new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.25, clearcoat: 0.8, side: THREE.DoubleSide }) : milieu(couleur, op));
    gelose.renderOrder = -1;
    g.add(gelose);
    if (colonies > 0) {
      const aleat = hasard(diametre * 31 + colonies), geo = new THREE.SphereGeometry(MM, 10, 6);
      const col = new THREE.MeshPhysicalMaterial({ color: contenu === "sang" ? "#e8e2cf" : "#f6efd9", roughness: 0.3, clearcoat: 0.8 });
      const lot = new THREE.InstancedMesh(geo, col, colonies), m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
      for (let k = 0; k < colonies; k++) {
        const a = aleat() * Math.PI * 2, rr = Math.sqrt(aleat()) * (R - 5), t = 0.6 + aleat() * 1.6;
        m4.compose(new THREE.Vector3(Math.cos(a) * rr * MM, (1.5 + hg) * MM, Math.sin(a) * rr * MM), q, new THREE.Vector3(t, t * 0.35, t));
        lot.setMatrixAt(k, m4);
      }
      g.add(lot);
    }
  }
  // Couvercle : un peu plus large que le fond, anneau d'empilement sur le dessus, trois taquets dessous.
  const Rl = R + 0.4, hl = Math.min(h * 0.6, 9);
  const couv = new THREE.Group();
  couv.add(new THREE.Mesh(tour([[Rl - 0.6, h - hl], [Rl, h - hl], [Rl, h], [R - 1.6, h], [R - 1.6, h + 0.4], [R - 2.4, h + 0.4],
    [R - 2.4, h], [0, h], [0, h - 0.6], [Rl - 0.6, h - 0.6], [Rl - 0.6, h - hl]], seg), cristal(0.26)));
  for (let k = 0; k < 3; k++) {
    const a = k * Math.PI * 2 / 3 + 0.4;
    const taquet = new THREE.Mesh(new THREE.BoxGeometry(2.5 * MM, 0.9 * MM, 1 * MM), cristal(0.4));
    taquet.position.set(Math.cos(a) * (R - 1.2) * MM, (h - 1.05) * MM, Math.sin(a) * (R - 1.2) * MM); taquet.rotation.y = -a;
    couv.add(taquet);
  }
  if (texte) couv.add(planHorizontal(D * 0.62, D * 0.3, textureFeutre(texte, D * 0.62, D * 0.3), 0, h + 0.45, D * 0.18));
  if (ouvert) { couv.rotation.x = Math.PI; couv.position.set((D + 6) * MM, (h + 0.4) * MM, 0); }
  couv.name = "couvercle";
  g.add(couv);
  return g;
}

/** Pile de boîtes de Pétri identiques, les anneaux d'empilement emboîtés. */
export function pilePetri(n = 6, diametre = 90, options = {}) {
  const g = new THREE.Group(), h = PETRI[diametre][1];
  for (let k = 0; k < n; k++) {
    const b = boitePetri(diametre, { ...options, texte: k === n - 1 ? options.texte || "" : "" });
    b.position.y = k * h * MM;
    b.rotation.y = k * 0.7;
    g.add(b);
  }
  return g;
}

// --- Flasques -------------------------------------------------------------------------------------------

/**
 * Corps en sections super-elliptiques le long de x : [x, demi-largeur (z), demi-hauteur, centre y, exposant].
 * Le dos (premier niveau) est fermé ; l'avant s'ouvre sur le col.
 */
function loftX(sections, n = 64) {
  const pos = [], idx = [];
  for (const [x, a, b, yc, e] of sections) for (let i = 0; i <= n; i++) {
    const t = i / n * Math.PI * 2, c = Math.cos(t), s = Math.sin(t);
    pos.push(x * MM, (yc + Math.sign(s) * Math.abs(s) ** (2 / e) * b) * MM, Math.sign(c) * Math.abs(c) ** (2 / e) * a * MM);
  }
  for (let k = 0; k < sections.length - 1; k++) for (let i = 0; i < n; i++) {
    const a = k * (n + 1) + i, b = a + n + 1;
    idx.push(a, a + 1, b, b, a + 1, b + 1);
  }
  const ci = pos.length / 3;
  pos.push(sections[0][0] * MM, sections[0][3] * MM, 0);
  for (let i = 0; i < n; i++) idx.push(ci, i + 1, i);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}

/** Formats des flasques (mm) : corps L × W × H, rayon du col, longueur du col, bouchon [rayon, hauteur], volume utile. */
export const FLASQUES = {
  T25: { L: 92, W: 58, H: 26, rn: 10.5, col: 15, bouchon: [13.5, 14.5], mL: 7 },
  T75: { L: 150, W: 88, H: 38, rn: 14, col: 19, bouchon: [17.5, 17], mL: 25 },
  T175: { L: 212, W: 128, H: 50, rn: 15.5, col: 21, bouchon: [19.5, 19], mL: 60 },
};

/** Bouchon de flasque : jupe striée, membrane hydrophobe blanche sur le dessus si ventilé. */
function bouchonFlasque(rb, hb, { ventile = true, couleur = "#1f5fbf" } = {}) {
  const g = new THREE.Group(), mat = opaque(couleur, 0.38);
  g.add(new THREE.Mesh(tour([[rb - 1.2, 0], [rb, 0.6], [rb, hb - 1], [rb - 0.8, hb], [0, hb]], 48), mat));
  const strie = new THREE.BoxGeometry(0.9 * MM, (hb - 3) * MM, 0.7 * MM), n = Math.round(rb * 3.2);
  const lot = new THREE.InstancedMesh(strie, mat, n), m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
  for (let k = 0; k < n; k++) {
    const a = k / n * Math.PI * 2;
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), -a);
    m4.compose(new THREE.Vector3(Math.cos(a) * (rb + 0.2) * MM, (hb / 2) * MM, Math.sin(a) * (rb + 0.2) * MM), q, new THREE.Vector3(1, 1, 1));
    lot.setMatrixAt(k, m4);
  }
  g.add(lot);
  if (ventile) {
    const membrane = new THREE.Mesh(new THREE.CylinderGeometry(rb * 0.62 * MM, rb * 0.62 * MM, 0.3 * MM, 40), opaque("#f7f6f0", 0.95));
    membrane.position.y = (hb + 0.1) * MM; g.add(membrane);
    const bague = new THREE.Mesh(new THREE.TorusGeometry(rb * 0.66 * MM, 0.45 * MM, 8, 40), mat);
    bague.rotation.x = Math.PI / 2; bague.position.y = (hb + 0.1) * MM; g.add(bague);
  }
  return g;
}

/** Graduations moulées le long du flanc avant de la flasque (mL). */
function textureGraduations(L, H, max) {
  const k = 8, W = Math.round(L * k), Hh = Math.round(H * k);
  return toile(`grad-flasque|${L}|${H}|${max}`, W, Hh, (c) => {
    c.clearRect(0, 0, W, Hh); c.strokeStyle = c.fillStyle = "rgba(60,70,80,0.55)"; c.lineWidth = 1.6;
    c.font = `600 ${Hh * 0.16}px ${POLICE}`; c.textAlign = "center";
    const pas = max <= 10 ? 1 : 5;
    for (let v = pas; v <= max; v += pas) {
      const x = W * 0.08 + (W * 0.84) * v / max, long = v % (pas * 5) === 0;
      c.beginPath(); c.moveTo(x, Hh * 0.62); c.lineTo(x, Hh * (long ? 0.32 : 0.45)); c.stroke();
      if (long) c.fillText(String(v), x, Hh * 0.25);
    }
    c.fillText("mL", W * 0.04, Hh * 0.55);
  });
}

/**
 * Flasque de culture à col incliné, posée à plat. format : T25, T75 ou T175 ; ventile : bouchon à
 * membrane (sinon bouchon plein) ; couches : flasque multicouche (une couche de culture par étage).
 */
export function flasque(format = "T75", { ventile = true, remplie = true, texte = "", couches = 1, couleurBouchon = "#1f5fbf" } = {}) {
  const f = { ...FLASQUES[format] };
  if (couches > 1) f.H = 8 + couches * 5.6;
  const { L, W, H, rn, col } = f;
  const g = new THREE.Group(), mat = cristal(0.28);
  const yN = Math.max(H / 2, H - rn - 1.5);
  g.add(new THREE.Mesh(loftX([[0, W / 2, H / 2, H / 2, 10], [L * 0.7, W / 2, H / 2, H / 2, 10],
    [L * 0.84, W * 0.36, H * 0.46, H * 0.53, 6], [L * 0.94, rn * 1.3, Math.min(H / 2, rn * 1.2), (H * 0.53 + yN) / 2, 3.2],
    [L, rn, rn, yN, 2]]), mat));
  // Milieu de culture étalé sur la surface de culture, et zone d'écriture dépolie sur le dessus.
  const etages = Math.max(1, couches);
  for (let k = 0; k < etages; k++) {
    const y0 = couches > 1 ? 4 + k * 5.6 : 0.8;
    if (couches > 1) {
      const plancher = new THREE.Mesh(new RoundedBoxGeometry(L * 0.7 * MM, 0.5 * MM, (W - 3) * MM, 2, 1.5 * MM), cristal(0.18));
      plancher.position.set(L * 0.36 * MM, (y0 - 0.3) * MM, 0); g.add(plancher);
    }
    if (remplie) {
      const nappe = new THREE.Mesh(new RoundedBoxGeometry(L * 0.72 * MM, (couches > 1 ? 1.6 : 3) * MM, (W - 3) * MM, 2, 1.2 * MM),
        milieu(ROUGE_PHENOL, 0.72));
      nappe.position.set(L * 0.37 * MM, (y0 + (couches > 1 ? 0.8 : 1.5)) * MM, 0); g.add(nappe);
    }
  }
  const lz = L * 0.42, pz = W * 0.56;
  g.add(planHorizontal(lz, pz, textureFeutre(texte, lz, pz, { fond: "rgba(244,246,247,0.78)" }), L * 0.3, H + 0.05, 0, -Math.PI / 2 * 0));
  const grad = new THREE.Mesh(new THREE.PlaneGeometry(L * 0.62 * MM, H * 0.5 * MM), new THREE.MeshBasicMaterial({
    map: textureGraduations(L * 0.62, H * 0.5, f.mL), transparent: true, depthWrite: false }));
  grad.position.set(L * 0.36 * MM, H * 0.5 * MM, (W / 2 + 0.05) * MM); g.add(grad);
  // Col incliné vers le haut (≈ 35°), filet et bouchon.
  const angle = 0.62, cou = new THREE.Group();
  cou.position.set((L - 3) * MM, yN * MM, 0); cou.rotation.z = angle - Math.PI / 2; g.add(cou);
  cou.add(new THREE.Mesh(tour([[rn, 0], [rn, col], [rn - 1.2, col], [rn - 1.2, 2]], 40), mat));
  for (let k = 0; k < 3; k++) {
    const filet = new THREE.Mesh(new THREE.TorusGeometry((rn + 0.3) * MM, 0.35 * MM, 6, 40), mat);
    filet.rotation.x = Math.PI / 2; filet.position.y = (col - 8 + k * 2.4) * MM; cou.add(filet);
  }
  const [rb, hb] = f.bouchon;
  const b = bouchonFlasque(rb, hb, { ventile, couleur: couleurBouchon });
  b.position.y = (col - hb + 4) * MM; b.name = "bouchon"; cou.add(b);
  return g;
}

/** Pile de chambres de culture à deux ports (multicouche « en étagère »), 1 à 10 étages. */
export function pileChambres(etages = 5, { remplie = true } = {}) {
  const L = 330, P = 200, h = 14, g = new THREE.Group(), mat = cristal(0.26);
  for (let k = 0; k < etages; k++) {
    const y = k * h;
    const chambre = new THREE.Mesh(new RoundedBoxGeometry(L * MM, (h - 1.5) * MM, P * MM, 3, 5 * MM), mat);
    chambre.position.y = (y + h / 2) * MM; g.add(chambre);
    const jonc = new THREE.Mesh(new RoundedBoxGeometry((L - 4) * MM, 1.5 * MM, (P - 4) * MM, 2, 1 * MM), cristal(0.5, "#dbe4e8"));
    jonc.position.y = (y + h - 0.4) * MM; g.add(jonc);
    if (remplie) {
      const nappe = new THREE.Mesh(new RoundedBoxGeometry((L - 12) * MM, 2 * MM, (P - 12) * MM, 2, 1 * MM), milieu(ROUGE_PHENOL, 0.55));
      nappe.position.y = (y + 2) * MM; g.add(nappe);
    }
  }
  // Deux ports à l'angle arrière gauche, bouchons ventilés, et petite colonne de liaison.
  const H = etages * h;
  for (const [x, z] of [[-L / 2 + 22, -P / 2 + 22], [-L / 2 + 56, -P / 2 + 22]]) {
    const port = new THREE.Mesh(tour([[11, 0], [11, 12], [9.8, 12], [9.8, 0]], 40), mat);
    port.position.set(x * MM, H * MM, z * MM); g.add(port);
    const b = bouchonFlasque(13.5, 14, { ventile: true });
    b.position.set(x * MM, (H + 3) * MM, z * MM); g.add(b);
  }
  const colonne = new THREE.Mesh(new THREE.CylinderGeometry(6 * MM, 6 * MM, H * MM, 24), cristal(0.4));
  colonne.position.set((-L / 2 + 22) * MM, H / 2 * MM, (-P / 2 + 22) * MM); g.add(colonne);
  return g;
}

// --- Aperçus de la galerie -------------------------------------------------------------------------------

function rangee(objets, ecart = 0.6) {
  const g = new THREE.Group();
  let x = 0;
  for (const o of objets) {
    const b = new THREE.Box3().setFromObject(o);
    o.position.x += x - b.min.x;
    o.position.y -= b.min.y;
    g.add(o);
    x += b.max.x - b.min.x + ecart;
  }
  return g;
}
/** Deux rangées : la seconde derrière la première. */
function deuxRangs(devant, derriere, ecartZ = 1) {
  const g = new THREE.Group(), a = rangee(devant), b = rangee(derriere);
  const ba = new THREE.Box3().setFromObject(a), bb = new THREE.Box3().setFromObject(b);
  b.position.z = ba.min.z - bb.max.z - ecartZ;
  b.position.x = (ba.max.x - ba.min.x - (bb.max.x - bb.min.x)) / 2;
  g.add(a, b);
  return g;
}

export const apercus = {
  // Devant : 6 puits couvercle soulevé, 12 sans couvercle, 24 couvert ; derrière : 48 et 96.
  ...Object.fromEntries([6,12,24,48,96].map(n => [`plaque-${n}`, () => plaqueCulture(n, { couvercle:false, remplis:0.45 })])),
  "plaques": () => deuxRangs(
    [plaqueCulture(6, { souleve: 14 }), plaqueCulture(12, { couvercle: false }), plaqueCulture(24, { remplis: 0.5 })],
    [plaqueCulture(48, { couvercle: false, remplis: 0.75 }), plaqueCulture(96, { couvercle: false, remplis: 0.5 })]),
  "plaque-384": (_, options = {}) => options.miniature ? plaque384() : rangee([plaque384(), plaque384({ parois: "blanc", remplis: 0.75 }), plaque384({ parois: "cristal", remplis: 0.25, couvercle: true })]),
  "deep-well": (_, options = {}) => options.miniature ? deepWell() : rangee([deepWell(), deepWell({ natte: true, remplis: 1, liquide: "#9ad1e8" })]),
  "petri": () => rangee([
    boitePetri(35, { contenu: "milieu" }),
    boitePetri(60, { contenu: "sabouraud", colonies: 6 }),
    boitePetri(90, { contenu: "lb", colonies: 40, ouvert: true }),
    boitePetri(100, { contenu: "sang", colonies: 25 }),
    boitePetri(150, { contenu: "mac", colonies: 60, texte: "E. coli\n16/12" }),
    pilePetri(6, 90, { contenu: "lb", texte: "LB Amp\n16/12" }),
  ], 0.5),
  "flasques": () => rangee([
    flasque("T25", { texte: "HEK293T\nP12 · 16/12" }),
    flasque("T75", { texte: "HeLa\nP8 · 15/12" }),
    flasque("T175", { texte: "MEF\nP3 · 14/12" }),
    flasque("T75", { ventile: false, remplie: false }),
  ], 0.7),
  "flasque-multicouche": () => rangee([flasque("T175", { couches: 10, texte: "10 couches\nCHO" }), pileChambres(2), pileChambres(5)], 1),
};
