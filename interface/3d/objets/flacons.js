/* Bouteilles et flacons de laboratoire, aux cotes des modèles courants du commerce
 * (bouteilles en verre à bouchon bleu GL 45, flacons carrés en PETG de milieu et de sérum,
 * flacons à sertir, Erlenmeyer, bidons en HDPE, cartons de kit). Aucune marque n'est reproduite :
 * les étiquettes sont génériques.
 *
 * Échelle : 1 unité = 20 mm, comme les tubes (cryotube 2 mL : Ø 13 mm, h 2,3).
 * Toutes les cotes ci-dessous sont en millimètres.
 */
import * as THREE from "../../lib/three.module.min.js";
import { rectangleArrondi, toileTraduite as toile } from "../outils.js";

const MM = 0.05;
const POLICE = "system-ui, -apple-system, 'Helvetica Neue', sans-serif";
const FEUTRE = "'Marker Felt', 'Chalkboard SE', 'Comic Sans MS', " + POLICE;

// --- Matières -------------------------------------------------------------------------------

// Verre clair : très transparent, reflets francs de l'environnement.
const verre = () => new THREE.MeshPhysicalMaterial({ color: "#f4fbfb", roughness: 0.02, clearcoat: 1,
  clearcoatRoughness: 0.02, transparent: true, opacity: 0.08, side: THREE.DoubleSide, depthWrite: false, envMapIntensity: 1.8 });
// Verre « appuyé » pour la vitrine et les objets posés : un peu teinté et plus opaque, pour rester
// lisible sur un fond blanc (la galerie garde le verre clair d'origine).
const verreAppuye = () => new THREE.MeshPhysicalMaterial({ color: "#cfe6e3", roughness: 0.05, clearcoat: 1,
  clearcoatRoughness: 0.03, transparent: true, opacity: 0.3, side: THREE.DoubleSide, depthWrite: false, envMapIntensity: 2,
  sheen: 0.4, sheenColor: new THREE.Color("#5f8f8a") });
const verreAmbre = () => new THREE.MeshPhysicalMaterial({ color: "#9a5a14", roughness: 0.06, clearcoat: 1,
  transparent: true, opacity: 0.62, side: THREE.DoubleSide, depthWrite: false });
const plastiqueClair = (teinte = "#edf5f7", opacite = 0.3) => new THREE.MeshPhysicalMaterial({ color: teinte,
  roughness: 0.14, clearcoat: 0.6, transparent: true, opacity: opacite, side: THREE.DoubleSide, depthWrite: false });
const liquide = (couleur, opacite = 0.7, rugosite = 0.08) => new THREE.MeshPhysicalMaterial({ color: couleur,
  roughness: rugosite, transparent: true, opacity: opacite, depthWrite: false, side: THREE.DoubleSide,
  envMapIntensity: 0.3 });  // peu de reflets : la couleur du liquide reste franche
const pp = (couleur, rugosite = 0.42) => new THREE.MeshStandardMaterial({ color: couleur, roughness: rugosite });
const alu = () => new THREE.MeshStandardMaterial({ color: "#d4d8dc", metalness: 0.9, roughness: 0.28 });

// --- Géométries -----------------------------------------------------------------------------

/** Pièce tournée : points [rayon, hauteur] en mm. */
function tour(points, segments = 64) {
  return new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), segments);
}

/**
 * Pièce à section en super-ellipse (flacons carrés, bidons) : profil [[y, demi-largeur,
 * demi-profondeur, exposant]] en mm. Exposant 2 : rond ; 6 à 10 : carré aux angles arrondis.
 */
function loft(profil, { n = 72, bas = true, haut = false, dx = 0 } = {}) {
  const pos = [], idx = [];
  // Valeurs facultatives : décalage vers l'avant (+z) du niveau, pour un col excentré, et inclinaison
  // du niveau vers l'avant (radians), pour un col penché : l'avant du niveau descend, l'arrière monte.
  for (const [y, a, b, e, dz = 0, incl = 0] of profil) for (let i = 0; i <= n; i++) {
    const t = i / n * Math.PI * 2, c = Math.cos(t), s = Math.sin(t);
    const zl = -Math.sign(s) * Math.abs(s) ** (2 / e) * b;
    pos.push((Math.sign(c) * Math.abs(c) ** (2 / e) * a + dx) * MM, (y - zl * Math.sin(incl)) * MM, (dz + zl * Math.cos(incl)) * MM);
  }
  for (let k = 0; k < profil.length - 1; k++) for (let i = 0; i < n; i++) {
    const a = k * (n + 1) + i, b = a + n + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const fermer = (k, sens) => {
    const c = pos.length / 3;
    pos.push(dx * MM, profil[k][0] * MM, 0);
    for (let i = 0; i < n; i++) sens ? idx.push(c, k * (n + 1) + i + 1, k * (n + 1) + i) : idx.push(c, k * (n + 1) + i, k * (n + 1) + i + 1);
  };
  if (bas) fermer(0, true);
  if (haut) fermer(profil.length - 1, false);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

/** Bouchon à vis strié : jupe, dessus plat légèrement bombé, stries de préhension. */
function bouchonVis(rayon, hauteur, couleur, { stries = 0, rugosite = 0.42 } = {}) {
  const g = new THREE.Group();
  const mat = pp(couleur, rugosite);
  g.add(new THREE.Mesh(tour([[0, 0], [rayon * 0.95, 0], [rayon, hauteur * 0.05], [rayon, hauteur * 0.9],
    [rayon * 0.97, hauteur], [0, hauteur * 1.01]], 64), mat));
  const n = stries || Math.round(rayon * 2.2);
  const strie = new THREE.InstancedMesh(new THREE.BoxGeometry(1.1 * MM, hauteur * 0.72 * MM, 1.1 * MM), mat, n);
  const m = new THREE.Matrix4();
  for (let i = 0; i < n; i++) {
    const a = i / n * Math.PI * 2;
    m.makeRotationY(-a).setPosition(Math.cos(a) * rayon * MM, hauteur * 0.47 * MM, Math.sin(a) * rayon * MM);
    strie.setMatrixAt(i, m);
  }
  g.add(strie);
  g.name = "bouchon";
  return g;
}

/** Bande d'étiquette enroulée sur un cylindre, face à l'avant (+z). */
function bandeCylindre(rayon, hauteur, y, angle, texture, opaque = true) {
  const geo = new THREE.CylinderGeometry(rayon * MM, rayon * MM, hauteur * MM, 48, 1, true, -angle / 2, angle);
  const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.75,
    transparent: !opaque, depthWrite: opaque, side: opaque ? THREE.FrontSide : THREE.DoubleSide }));
  m.position.y = (y + hauteur / 2) * MM;
  return m;
}

/** Étiquette plane collée sur une face. */
function plaque(l, h, texture, x, y, z, rotY = 0) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(l * MM, h * MM),
    new THREE.MeshStandardMaterial({ map: texture, roughness: 0.7, transparent: true }));
  m.position.set(x * MM, y * MM, z * MM);
  m.rotation.y = rotY;
  return m;
}

/** Plusieurs objets côte à côte, posés au sol, de gauche à droite. */
function rangee(objets, ecart = 0.5) {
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

// --- Étiquettes ------------------------------------------------------------------------------

/**
 * Étiquette de laboratoire dans le style de la façade des boîtes : carte blanche aux coins arrondis,
 * fin contour, barre verticale de couleur à gauche, titre très gras, lignes grises. La mise en page
 * suit les proportions de l'étiquette (portrait ou paysage) ; pictogrammes de danger à droite.
 */
function etiquetteLabo(cle, lp, hp, { titre, lignes = [], details = [], teinte = "#2563eb", pictos = [] }) {
  return toile(`labo|${cle}|${titre}|${lignes.join("·")}|${details.join("·")}|${teinte}|${pictos.join(",")}|${lp}x${hp}`, lp, hp, (g) => {
    const r = Math.min(30, hp * 0.08, lp * 0.08);
    rectangleArrondi(g, 3, 3, lp - 6, hp - 6, r);
    g.fillStyle = "#fbfcfd"; g.fill();
    g.lineWidth = 4; g.strokeStyle = "rgba(15,23,42,.14)"; g.stroke();
    const paysage = lp > hp * 1.15;
    const zonePictos = pictos.length ? (paysage ? lp * 0.32 : 0) : 0;
    const x0 = lp * 0.12, largeur = lp - x0 - lp * 0.06 - zonePictos;
    const nb = lignes.length + details.length;
    // Taille du titre : la plus grande qui tient, plus petite si beaucoup de lignes.
    let taille = Math.round(Math.min(hp * (paysage ? 0.2 : 0.15), lp * 0.2));
    g.font = `900 ${taille}px ${POLICE}`;
    while (g.measureText(titre).width > largeur && taille > 14) { taille -= 2; g.font = `900 ${taille}px ${POLICE}`; }
    const tl = Math.round(Math.min(taille * 0.5, hp * 0.075)), td = Math.round(tl * 0.82);
    const hauteurTexte = taille * 1.15 + lignes.length * tl * 1.35 + (details.length ? td * 0.6 : 0) + details.length * td * 1.4;
    let y = Math.max(hp * 0.12, (hp - hauteurTexte) / 2 - (pictos.length && !paysage ? hp * 0.14 : 0));
    g.fillStyle = teinte; g.fillRect(lp * 0.055, y, Math.max(6, lp * 0.022), Math.min(hauteurTexte, hp - 2 * y));
    g.textAlign = "left"; g.textBaseline = "top";
    g.fillStyle = "#0f172a"; g.fillText(titre, x0, y, largeur);
    y += taille * 1.15;
    g.fillStyle = "#475569"; g.font = `700 ${tl}px ${POLICE}`;
    for (const l of lignes) { g.fillText(l, x0, y, largeur); y += tl * 1.35; }
    if (details.length) {
      y += td * 0.6; g.fillStyle = "#64748b"; g.font = `600 ${td}px ${POLICE}`;
      for (const l of details) { g.fillText(l, x0, y, largeur); y += td * 1.4; }
    }
    // Pictogrammes de danger, en grappe de losanges.
    if (pictos.length) {
      const s = paysage ? Math.min(zonePictos * 0.3, hp * 0.2) : Math.min(lp * 0.13, hp * 0.09);
      const cx = paysage ? lp - zonePictos / 2 - lp * 0.03 : lp / 2, cy = paysage ? hp * 0.45 : hp - s * 2.4;
      const places = [[0, -1], [-1, 0], [1, 0], [0, 1]];
      pictos.slice(0, 4).forEach((p, i) => losange(g, cx + places[i][0] * s * 1.02, cy + places[i][1] * s * 1.02, s, p));
    }
  });
}

/** Pictogramme SGH : losange blanc à bord rouge et symbole noir (flamme, exclamation, santé). */
function losange(g, cx, cy, s, symbole) {
  g.save(); g.translate(cx, cy);
  g.beginPath(); g.moveTo(0, -s); g.lineTo(s, 0); g.lineTo(0, s); g.lineTo(-s, 0); g.closePath();
  g.fillStyle = "#ffffff"; g.fill(); g.lineWidth = s * 0.13; g.strokeStyle = "#d3202a"; g.stroke();
  g.fillStyle = "#111111"; g.strokeStyle = "#111111";
  const k = s / 50;
  if (symbole === "flamme") {
    g.beginPath(); g.moveTo(0, -24 * k);
    g.bezierCurveTo(16 * k, -4 * k, 18 * k, 12 * k, 6 * k, 20 * k); g.bezierCurveTo(10 * k, 6 * k, 2 * k, 0, 0, -4 * k);
    g.bezierCurveTo(-2 * k, 10 * k, -12 * k, 10 * k, -8 * k, 20 * k); g.bezierCurveTo(-20 * k, 8 * k, -14 * k, -8 * k, 0, -24 * k); g.fill();
    g.fillRect(-18 * k, 22 * k, 36 * k, 5 * k);
  } else if (symbole === "exclamation") {
    g.beginPath(); g.moveTo(-5 * k, -24 * k); g.lineTo(5 * k, -24 * k); g.lineTo(3 * k, 8 * k); g.lineTo(-3 * k, 8 * k); g.closePath(); g.fill();
    g.beginPath(); g.arc(0, 17 * k, 4.5 * k, 0, Math.PI * 2); g.fill();
  } else if (symbole === "sante") {
    g.beginPath(); g.arc(-4 * k, -18 * k, 6 * k, 0, Math.PI * 2); g.fill();
    g.beginPath(); g.moveTo(-14 * k, 26 * k); g.lineTo(-12 * k, -6 * k); g.quadraticCurveTo(-4 * k, -12 * k, 4 * k, -6 * k);
    g.lineTo(6 * k, 26 * k); g.closePath(); g.fill();
    // Étoile blanche sur la poitrine.
    g.fillStyle = "#ffffff"; g.beginPath();
    for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8, rr = (i % 2 ? 3 : 9) * k; g.lineTo(-4 * k + Math.cos(a) * rr, 6 * k + Math.sin(a) * rr); }
    g.fill();
  } else if (symbole === "corrosif") {
    g.fillRect(-18 * k, 14 * k, 36 * k, 6 * k);
    g.fillRect(-16 * k, -14 * k, 10 * k, 6 * k); g.fillRect(6 * k, -14 * k, 10 * k, 6 * k);
  }
  g.restore();
}

/** Étiquette collée sur la face avant d'une section en super-ellipse (épouse le galbe). */
function etiquetteFace(l, h, texture, a, b, e, y) {
  const geo = new THREE.PlaneGeometry(l * MM, h * MM, 32, 1);
  const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const u = Math.min(0.999, Math.abs(p.getX(i) / MM) / a);
    p.setZ(i, (b * Math.pow(1 - u ** e, 1 / e) + 0.35) * MM);
  }
  geo.computeVertexNormals();
  const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.62, transparent: true }));
  m.position.y = y * MM;
  return m;
}

/** Bande imprimée sur une pièce tournée : portion d'angle `angle` centrée sur `centre` (0 = avant). */
function bandeTour(points, angle, centre, texture) {
  const geo = new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r * MM, y * MM)), 48, centre - angle / 2, angle);
  return new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.45, transparent: true,
    depthWrite: false, side: THREE.DoubleSide }));
}

/** Bouchon à vis de laboratoire : bague lisse en bas, corps à nervures profondes, dessus plat. */
function bouchonLabo(rayon, hauteur, couleur, { stries = 0, rugosite = 0.36, dessus = null } = {}) {
  const g = new THREE.Group();
  const mat = pp(couleur, rugosite);
  const bague = Math.min(7, hauteur * 0.24);
  g.add(new THREE.Mesh(tour([[0, 0], [rayon + 0.6, 0], [rayon + 1.4, 0.8], [rayon + 1.4, bague], [rayon, bague + 0.8],
    [rayon, hauteur - 1.6], [rayon - 1.2, hauteur], [0, hauteur]], 72), mat));
  const n = stries || Math.round(rayon * 1.6);
  const nervure = new THREE.InstancedMesh(new THREE.BoxGeometry(1.8 * MM, (hauteur - bague - 3) * MM, 1.6 * MM), mat, n);
  const m = new THREE.Matrix4();
  for (let i = 0; i < n; i++) {
    const a = i / n * Math.PI * 2;
    m.makeRotationY(-a).setPosition(Math.cos(a) * (rayon + 0.3) * MM, (bague + 1 + (hauteur - bague - 3) / 2) * MM, Math.sin(a) * (rayon + 0.3) * MM);
    nervure.setMatrixAt(i, m);
  }
  g.add(nervure);
  if (dessus) {
    const disque = new THREE.Mesh(new THREE.CircleGeometry((rayon - 1.6) * MM, 48),
      new THREE.MeshStandardMaterial({ map: dessus, roughness: 0.5, transparent: true }));
    disque.rotation.x = -Math.PI / 2; disque.position.y = (hauteur + 0.05) * MM;
    g.add(disque);
  }
  g.name = "bouchon";
  return g;
}

/** Dessus imprimé d'un bouchon de flacon de milieu : anneau de couleur et nom. */
function dessusBouchon(titre, teinte) {
  return toile(`dessus-bouchon|${titre}|${teinte}`, 160, 160, (c) => {
    c.fillStyle = "#ffffff"; c.beginPath(); c.arc(80, 80, 78, 0, Math.PI * 2); c.fill();
    c.strokeStyle = teinte; c.lineWidth = 16; c.beginPath(); c.arc(80, 80, 60, 0, Math.PI * 2); c.stroke();
    c.fillStyle = teinte; c.font = `800 30px ${POLICE}`; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(titre, 80, 80, 90);
  });
}

// --- Bouteille en verre à bouchon bleu (GL 45) -------------------------------------------------

// Diamètre et hauteur hors bouchon des bouteilles en verre borosilicaté à col GL 45.
const BOUTEILLES = { 100: [56, 100], 250: [70, 143], 500: [86, 181], 1000: [101, 230], 2000: [136, 265] };

/** Bouteille de laboratoire en verre clair, graduations et zone d'écriture émaillées blanches, bouchon bleu. */
export function bouteilleVerre(volume = 500, { remplissage = 0, couleur = "#8fcbe6", texte = "", appuye = false,
  bouchon = "#1f4fbf" } = {}) {
  const [D, H] = BOUTEILLES[volume] || BOUTEILLES[500];
  // Comme sur la photo : flanc droit, épaule en S (part verticale du corps, arrive verticale sur le col),
  // court col, gros bourrelet de verre juste sous le bouchon, filetage caché dans le bouchon.
  const R = D / 2, rc = 22.5, rN = 24, yN = H - 26, hEp = (R - rN) * 1.25 + 8, ys = yN - hEp;
  const g = new THREE.Group();
  const pts = [[0, 2.2], [R - 9, 0], [R - 2.4, 1.8], [R - 0.4, 5], [R, 9], [R, ys]];
  const epaule = new THREE.CubicBezierCurve(new THREE.Vector2(R, ys), new THREE.Vector2(R, ys + hEp * 0.55),
    new THREE.Vector2(rN, yN - hEp * 0.45), new THREE.Vector2(rN, yN));
  for (const q of epaule.getPoints(18).slice(1)) pts.push([q.x, q.y]);
  pts.push([rN, yN + 3], [rN + 2.4, yN + 4.4], [rN + 3.4, yN + 6.5], [rN + 3.4, yN + 9.5], [rN + 2.4, yN + 11.6], [rc + 0.6, yN + 13],
    [rc, H - 11], [rc, H - 1.2], [rc - 1.4, H], [rc - 4, H], [rc - 4, H - 8]);
  g.add(new THREE.Mesh(tour(pts, 80), appuye ? verreAppuye() : verre()));
  // Marquage émaillé : contenance et zone d'écriture devant, échelle graduée sur la droite.
  const yb0 = 9, yb1 = ys - 2, angle = 2.5;
  const W = 512, Hc = Math.round(W * (yb1 - yb0) / (R * angle));
  const yVol = (v) => 5 + (ys - 5) * (v / volume) * 0.96;
  const marquage = toile(`verre-marquage|${volume}|${texte}`, W, Hc, (c) => {
    const yc = (v) => Hc * (1 - (yVol(v) - yb0) / (yb1 - yb0));
    c.fillStyle = "rgba(255,255,255,0.9)"; c.textBaseline = "middle";
    // Échelle à droite : un trait tous les dixièmes, de 1/10 à 9/10 de la contenance.
    for (let k = 1; k <= 9; k++) {
      const y = yc(volume * k / 10);
      if (y < 8 || y > Hc - 4) continue;
      c.fillRect(W * 0.6, y - 1.2, W * 0.13, 2.4);
      c.font = `600 ${Math.round(W * 0.034)}px ${POLICE}`; c.textAlign = "left";
      c.fillText(String(Math.round(volume * k / 10)), W * 0.745, y);
    }
    c.save(); c.translate(W * 0.565, yc(volume * 0.45)); c.rotate(-Math.PI / 2);
    c.font = `600 ${Math.round(W * 0.026)}px ${POLICE}`; c.textAlign = "center"; c.fillText("VOL. APPROX.", 0, 0); c.restore();
    // Contenance et zone d'écriture, devant à gauche.
    c.textAlign = "center"; c.font = `600 ${Math.round(W * 0.05)}px ${POLICE}`;
    const yTexte = Math.min(Hc * 0.62, yc(volume * 0.42));
    c.fillText(volume >= 1000 ? `${volume / 1000} L` : `${volume} mL`, W * 0.36, yTexte);
    const hz = Math.min(Hc * 0.2, W * 0.15);
    c.beginPath(); c.roundRect(W * 0.24, yTexte + W * 0.05, W * 0.24, hz, 8); c.fill();
    if (texte) {
      c.fillStyle = "#1d3fa0"; c.font = `${Math.round(W * 0.036)}px ${FEUTRE}`;
      const ts = texte.split("\n");
      ts.forEach((t, i) => c.fillText(t, W * 0.36, yTexte + W * 0.05 + hz * ((i + 1) / (ts.length + 1)), W * 0.22));
    }
  });
  g.add(bandeTour([[R + 0.35, yb0], [R + 0.35, yb1]], angle, 0.2, marquage));
  if (remplissage > 0) {
    const yl = Math.min(ys + hEp * 0.3, yVol(volume * remplissage));
    g.add(new THREE.Mesh(tour([[0, 2.4], [R - 7, 1.8], [R - 2.2, 4], [R - 2.2, yl], [0, yl]], 64), liquide(couleur, appuye ? 0.55 : 0.2)));
  }
  const b = bouchonLabo(28, 26, bouchon, { stries: 46 });
  b.position.y = (H - 12) * MM;
  g.add(b);
  return g;
}

// --- Flacons de milieu et de sérum (PETG carré), deux formats -----------------------------------

/**
 * Deux formats courants de flacon carré de 500 mL :
 *  « trapu »  : 76 × 76 mm, épaules biseautées, col large Ø 42, bouchon Ø 53 imprimé ;
 *  « elance » : 66 × 66 mm, plus haut, épaules arrondies, col Ø 38, bouchon haut Ø 46.
 * L'étiquette garde le même contenu et s'adapte au format.
 */
const FORMATS = {
  // Col excentré vers l'avant : face avant presque droite jusqu'au col, longue pente à l'arrière.
  trapu: { a: 38, e: 10, dz: 14, profil: [[0, 34, 34, 7], [3, 37.5, 37.5, 9], [7, 38, 38, 10], [112, 38, 38, 10], [116, 36.5, 36.5, 9, 0.8],
    [126, 31, 31, 6, 6.5], [134, 25.5, 25.5, 4, 11], [139, 22, 22, 2.4, 13.2], [141, 21, 21, 2, 14], [157, 21, 21, 2, 14],
    [157.5, 19, 19, 2, 14], [149, 19, 19, 2, 14]],
    corps: [7, 112], col: 141, bouchon: [26.5, 26], etiquette: [70, 74, 52] },
  elance: { a: 33, e: 10, profil: [[0, 29.5, 29.5, 7], [3, 32.5, 32.5, 9], [7, 33, 33, 10], [150, 33, 33, 10], [158, 31.5, 31.5, 8],
    [168, 25, 25, 4.5], [175, 20, 20, 2.6], [178, 19, 19, 2], [182, 19, 19, 2], [183.5, 20.6, 20.6, 2], [185.5, 19, 19, 2],
    [198, 19, 19, 2], [198.5, 17, 17, 2], [190, 17, 17, 2]],
    corps: [7, 150], col: 187, bouchon: [23, 30], etiquette: [58, 96, 72] },
  // « incline » : 74 × 74 mm, presque cubique, épaule en pente vers l'avant et col penché vers soi.
  incline: formatIncline(),
};

/** Profil du flacon à col penché : corps carré, épaule qui s'incline peu à peu, col le long de l'axe penché. */
function formatIncline() {
  // Plus profond que large (74 × 94 mm) : la face avant reste en place, l'arrière est tiré vers le fond.
  const I = 0.5, a = 37, p = 47, zc = a - p, y0 = 136, z0 = 13, rc = 21.5;
  const axe = (d) => [y0 + d * Math.cos(I), z0 + d * Math.sin(I)];
  const col = (d, r) => { const [y, z] = axe(d); return [y, r, r, 2, z, I]; };
  return { a, p, zc, e: 10, incl: I, profil: [[0, a - 3, p - 3, 7, zc], [3, a - 0.5, p - 0.5, 9, zc], [7, a, p, 10, zc],
    [102, a, p, 10, zc], [109, a - 1, p - 2, 9, zc + 2.5, 0.14], [118, a - 5, p - 9, 6, zc + 8, 0.3],
    [126, a - 10, p - 18, 3.6, zc + 15, 0.42], [132, 23.5, 25.5, 2.5, 11, 0.48],
    col(0, rc), col(15, rc), col(15.4, rc - 2.4), col(8, rc - 2.4)],
    corps: [7, 102], col: axe(1), bouchon: [26.5, 24], etiquette: [68, 62, 50] };
}

export function flaconCarre({ format = "trapu", liquideCouleur = "#d9301c", opacite = 0.9, remplissage = 0.88,
  rugosite = 0.08, bouchon = "#f4f4f1", etiquette: options = null } = {}) {
  const f = FORMATS[format] || FORMATS.trapu;
  const g = new THREE.Group();
  g.add(new THREE.Mesh(loft(f.profil), plastiqueClair("#f4f9fa", 0.14)));
  const [y0, y1] = f.corps, a = f.a - 1.8;
  const yl = y0 + (y1 - y0) * remplissage;
  const pl = (f.p || f.a) - 1.8, zc = f.zc || 0;
  g.add(new THREE.Mesh(loft([[2.4, a - 3, pl - 3, 7, zc], [y0, a, pl, f.e, zc], [yl, a, pl, f.e, zc]], { haut: true }),
    liquide(liquideCouleur, opacite, rugosite)));
  // Graduations moulées sur le flanc droit, tous les 50 mL.
  const echelle = toile(`petg-graduations|${format}`, 64, 256, (c) => {
    c.fillStyle = "rgba(255,255,255,0.7)"; c.font = `600 12px ${POLICE}`; c.textBaseline = "middle";
    for (let v = 100; v <= 500; v += 50) {
      const y = 256 * (1 - ((v - 50) / 450) * 0.92) - 6;
      c.fillRect(6, y - 0.7, v % 100 ? 12 : 20, 1.4);
      if (v % 100 === 0) c.fillText(String(v), 30, y);
    }
  });
  g.add(plaque(26, (y1 - y0) * 0.8, echelle, f.a + 0.3, y0 + (y1 - y0) * 0.5, zc, Math.PI / 2));
  if (options) {
    const [l, h, y] = f.etiquette;
    const tex = etiquetteLabo(`flacon-${format}`, Math.round(l * 5), Math.round(h * 5), options);
    g.add(etiquetteFace(l, h, tex, f.a, f.a, f.e, y));
  }
  const [rb, hb] = f.bouchon;
  const b = bouchonLabo(rb, hb, bouchon, { stries: 52, rugosite: 0.45,
    dessus: options ? dessusBouchon(options.abrege || options.titre, options.teinte || "#2563eb") : null });
  if (f.incl) {
    // Col penché : le bouchon suit l'axe du col.
    b.position.set(0, f.col[0] * MM, f.col[1] * MM);
    b.rotation.x = f.incl;
  } else b.position.set(0, (f.col + 1) * MM, (f.dz || 0) * MM);
  g.add(b);
  return g;
}

// --- Flacons à sertir et petit flacon d'enzyme -----------------------------------------------------

/** Flacon à sertir en verre : capsule aluminium et opercule « flip-off » de couleur. */
export function flaconSertir({ diametre = 24, hauteur = 46, col = 20, couleur = "#2f6fd0", contenu = "liquide",
  teinte = "#f3e7c8", titre = "", sous = "" } = {}) {
  const g = new THREE.Group();
  const R = diametre / 2, rn = col / 2 - 2, rl = col / 2, ys = hauteur - 13;
  const pts = [[0, 0.8], [R - 1.5, 0], [R, 1.4], [R, ys], [R * 0.86, ys + 3], [rn + 1, ys + 5.5], [rn, ys + 7], [rn, hauteur - 4],
    [rl, hauteur - 3.4], [rl, hauteur], [rn - 1.2, hauteur]];
  g.add(new THREE.Mesh(tour(pts, 56), verre()));
  if (contenu === "lyophilisat") {
    g.add(new THREE.Mesh(tour([[0, 1.2], [R - 1.6, 1.2], [R - 1.3, hauteur * 0.2], [R * 0.4, hauteur * 0.24], [0, hauteur * 0.23]], 40),
      pp("#f6f2ea", 0.95)));
  } else {
    g.add(new THREE.Mesh(tour([[0, 1.2], [R - 1.6, 1.2], [R - 1.3, hauteur * 0.45], [0, hauteur * 0.45]], 40), liquide(teinte, 0.55)));
  }
  // Bouchon caoutchouc gris (visible sous la capsule), capsule sertie, opercule.
  g.add(new THREE.Mesh(tour([[rn - 1, hauteur - 6], [rn - 0.3, hauteur - 6], [rn - 0.3, hauteur], [rl - 0.5, hauteur + 0.6], [0, hauteur + 0.6]], 40), pp("#6b7075", 0.8)));
  g.add(new THREE.Mesh(tour([[rn + 0.3, hauteur - 5], [rl + 0.5, hauteur - 4.6], [rl + 0.6, hauteur + 0.4], [rl, hauteur + 1.1], [rl * 0.55, hauteur + 1.1]], 48), alu()));
  const op = new THREE.Mesh(tour([[0, hauteur + 1.1], [rl - 0.4, hauteur + 1.1], [rl - 0.2, hauteur + 2.6], [rl - 0.8, hauteur + 3.4], [0, hauteur + 3.5]], 48), pp(couleur, 0.35));
  g.add(op);
  if (titre) {
    const tex = toile(`sertir|${titre}|${sous}|${couleur}`, 256, 96, (c) => {
      c.fillStyle = "#fbfbf8"; c.fillRect(0, 0, 256, 96);
      c.fillStyle = couleur; c.fillRect(0, 0, 256, 16);
      // L'étiquette fait les deux tiers du tour : le texte reste dans le tiers central, face à l'avant.
      c.fillStyle = "#14202b"; c.font = `800 22px ${POLICE}`; c.textBaseline = "middle"; c.textAlign = "center";
      c.fillText(titre, 128, 42, 104);
      c.font = `500 13px ${POLICE}`; c.fillStyle = "#3b4a56"; c.fillText(sous, 128, 70, 104);
    });
    g.add(bandeCylindre(R + 0.2, ys * 0.62, ys * 0.18, 4.2, tex));
  }
  return g;
}

/** Petit flacon d'enzyme en verre ambré à bouchon à vis noir (4 mL, 15 × 45 mm). */
export function flaconAmbre({ titre = "Enzyme", sous = "" } = {}) {
  const g = new THREE.Group();
  const R = 7.5, H = 45;
  g.add(new THREE.Mesh(tour([[0, 0.8], [R - 1.2, 0], [R, 1.2], [R, H - 9], [R * 0.85, H - 7], [6, H - 6], [6, H], [4.6, H]], 48), verreAmbre()));
  g.add(new THREE.Mesh(tour([[0, 1], [R - 1.3, 1], [R - 1, 12], [0, 12]], 32), liquide("#f4e7c3", 0.6)));
  const tex = toile(`ambre|${titre}|${sous}`, 256, 128, (c) => {
    c.fillStyle = "#fbfbf8"; c.fillRect(0, 0, 256, 128);
    c.fillStyle = "#b42f2f"; c.fillRect(0, 0, 256, 18);
    c.fillStyle = "#14202b"; c.font = `800 26px ${POLICE}`; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(titre, 128, 54, 100);
    c.font = `500 15px ${POLICE}`; c.fillStyle = "#3b4a56"; c.fillText(sous, 128, 86, 100);
    c.fillText("−20 °C", 128, 110, 100);
  });
  g.add(bandeCylindre(R + 0.2, 22, 8, 4.4, tex));
  const b = bouchonVis(8, 11, "#1d1f22", { stries: 32, rugosite: 0.3 });
  b.position.y = (H - 6) * MM;
  g.add(b);
  return g;
}

// --- Erlenmeyer à col GL 45 ------------------------------------------------------------------------

// Diamètre du fond et hauteur hors bouchon des Erlenmeyer en verre à col fileté GL 45.
const ERLENS = { 250: [85, 148], 500: [105, 182], 1000: [131, 232] };

/** Erlenmeyer en verre clair à col fileté GL 45, échelle et zone d'écriture émaillées, bouchon bleu. */
export function erlenmeyer(volume = 1000, { remplissage = 0, couleur = "#8fcbe6", texte = "", appuye = false,
  bouchon = "#1f4fbf" } = {}) {
  const [D, H] = ERLENS[volume] || ERLENS[1000];
  const R = D / 2, rc = 22.5, yE = H - 38, rE = rc + 9;
  const g = new THREE.Group();
  const pts = [[0, 2], [R - 10, 0], [R - 2.8, 2.6], [R, 9], [rE, yE], [rc + 4, yE + 7], [rc + 1.2, yE + 11], [rc + 0.6, H - 24],
    [rc + 2.6, H - 22.5], [rc + 2.6, H - 19], [rc + 0.6, H - 17.5], [rc, H - 17], [rc, H - 1.2], [rc - 1.4, H], [rc - 4, H], [rc - 4, H - 8]];
  g.add(new THREE.Mesh(tour(pts, 80), appuye ? verreAppuye() : verre()));
  const rCone = (y) => R + (rE - R) * (y - 9) / (yE - 9);
  const yVol = (v) => 6 + (yE - 6) * Math.pow(v / volume, 1.3) * 0.98;
  // Marquage sur le cône : échelle en équerre à gauche, « approx. », contenance et zone d'écriture.
  const yb0 = 12, yb1 = yE - 4, angle = 2.3, rMoy = rCone((yb0 + yb1) / 2);
  const pente = Math.hypot(yb1 - yb0, rCone(yb0) - rCone(yb1));
  const W = 512, Hc = Math.round(W * pente / (rMoy * angle));
  const marquage = toile(`erlen-marquage|${volume}|${texte}`, W, Hc, (c) => {
    const yc = (v) => Hc * (1 - (yVol(v) - yb0) / (yb1 - yb0));
    c.fillStyle = "rgba(255,255,255,0.92)"; c.textBaseline = "alphabetic";
    const xBarre = W * 0.4, haut = yc(volume), bas = yc(volume * 0.4);
    c.fillRect(xBarre - 1.5, haut, 3, bas - haut);
    c.font = `600 ${Math.round(W * 0.038)}px ${POLICE}`; c.textAlign = "left";
    for (let k = 4; k <= 10; k++) {
      const y = yc(volume * k / 10), grand = k % 2 === 0;
      c.fillRect(xBarre - (grand ? W * 0.12 : W * 0.06), y - 1.2, grand ? W * 0.12 : W * 0.06, 2.4);
      if (grand) c.fillText(String(volume * k / 10), xBarre - W * 0.115, y - 5);
    }
    c.save(); c.translate(xBarre + W * 0.03, (haut + bas) / 2); c.rotate(-Math.PI / 2);
    c.font = `600 ${Math.round(W * 0.03)}px ${POLICE}`; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText("approx.", 0, 0); c.restore();
    c.font = `700 ${Math.round(W * 0.06)}px ${POLICE}`; c.textAlign = "left";
    c.fillText(volume >= 1000 ? `${volume}` : `${volume}`, xBarre + W * 0.07, haut + W * 0.06);
    c.fillText("mL", xBarre + W * 0.07, haut + W * 0.13);
    const yz = haut + W * 0.18, hz = Math.min(W * 0.12, bas - yz - 6);
    c.beginPath(); c.roundRect(xBarre + W * 0.07, yz, W * 0.2, hz, 4); c.fill();
    if (texte) {
      c.fillStyle = "#1d3fa0"; c.font = `${Math.round(W * 0.032)}px ${FEUTRE}`; c.textAlign = "center"; c.textBaseline = "middle";
      c.fillText(texte, xBarre + W * 0.17, yz + hz / 2, W * 0.19);
    }
  });
  const ptsBande = [];
  for (let i = 0; i <= 8; i++) { const y = yb0 + (yb1 - yb0) * i / 8; ptsBande.push([rCone(y) + 0.35, y]); }
  g.add(bandeTour(ptsBande, angle, -0.15, marquage));
  if (remplissage > 0) {
    const yl = yVol(volume * remplissage);
    g.add(new THREE.Mesh(tour([[0, 2.6], [R - 10, 2], [R - 3.2, 4.4], [R - 2.4, 9], [rCone(yl) - 2.2, yl], [0, yl]], 64), liquide(couleur, appuye ? 0.55 : 0.2)));
  }
  const b = bouchonLabo(26.5, 30, bouchon, { stries: 44 });
  b.position.y = (H - 15) * MM;
  g.add(b);
  return g;
}

// --- Bidon en plastique (HDPE) --------------------------------------------------------------------

// Largeur, profondeur et hauteur d'épaule des bidons à poignée intégrée (HDPE blanc, col DIN 45).
const BIDONS = { 2.5: [150, 100, 196], 5: [190, 128, 244] };

/**
 * Bidon en HDPE blanc mat, comme les bidons de solvant : corps aux arêtes bien arrondies et au fond
 * en retrait, épaules adoucies, poignée creuse moulée dans le prolongement du flanc droit, col sur une
 * embase à gauche avec bouchon nervuré et bague d'inviolabilité, grande étiquette de danger.
 */
export function bidon(litres = 5, { titre = "Éthanol absolu", lignes = [], details = [], pictos = [], teinte = "#dc2626" } = {}) {
  const [L, P, H] = BIDONS[litres] || BIDONS[5];
  const a = L / 2, b = P / 2;
  const g = new THREE.Group();
  const hdpe = new THREE.MeshPhysicalMaterial({ color: "#f7f7f4", roughness: 0.6, sheen: 0.5, sheenRoughness: 0.6,
    sheenColor: new THREE.Color("#ffffff"), clearcoat: 0.06, side: THREE.DoubleSide });
  const hdpeOmbre = new THREE.MeshPhysicalMaterial({ color: "#e4e4df", roughness: 0.7, side: THREE.DoubleSide });
  // Corps : fond en retrait (pied), flancs légèrement bombés, épaules qui montent vers le dessus.
  g.add(new THREE.Mesh(loft([[0, a - 12, b - 12, 4], [3, a - 6, b - 6, 4.2], [7, a - 1.5, b - 1.5, 4.5], [12, a, b, 4.6],
    [H * 0.5, a + 1.2, b + 1.2, 4.6], [H * 0.82, a, b, 4.6], [H * 0.9, a - 3, b - 3, 4.3], [H * 0.96, a - 9, b - 8, 3.8],
    [H, a - 18, b - 15, 3.2]], { haut: true, n: 96 }), hdpe));
  // Ligne de joint du moule, tout autour, et ombre du pied.
  g.add(new THREE.Mesh(loft([[0.2, a - 11.5, b - 11.5, 4], [2.6, a - 6.2, b - 6.2, 4.2]], { bas: false, n: 96 }), hdpeOmbre));
  // Poignée moulée d'une pièce avec le corps : une anse pleine à section ovale (Ø 18 × 26 mm) qui sort
  // du dessus par deux jambes évasées. On passe les doigts entre l'anse et l'épaule.
  const yh = H + Math.min(34, L * 0.19), x1 = a * 0.04, x2 = a - 28, ry = 9, sz = 1.45;
  const chemin = new THREE.CurvePath();
  const v = (x, y) => new THREE.Vector3(x * MM, y * MM, 0);
  chemin.add(new THREE.LineCurve3(v(x1, H - 14), v(x1, yh - 16)));
  chemin.add(new THREE.QuadraticBezierCurve3(v(x1, yh - 16), v(x1, yh), v(x1 + 16, yh)));
  chemin.add(new THREE.LineCurve3(v(x1 + 16, yh), v(x2 - 16, yh)));
  chemin.add(new THREE.QuadraticBezierCurve3(v(x2 - 16, yh), v(x2, yh), v(x2, yh - 16)));
  chemin.add(new THREE.LineCurve3(v(x2, yh - 16), v(x2, H - 14)));
  const anse = new THREE.Mesh(new THREE.TubeGeometry(chemin, 90, ry * MM, 20, false), hdpe);
  anse.scale.z = sz;
  g.add(anse);
  // Raccords évasés entre les jambes et l'épaule, comme sortis du moule.
  const evase = tour([[ry + 9, -6], [ry + 7.5, 0], [ry + 4, 4], [ry + 1.2, 8], [ry, 11], [0, 11]], 40);
  for (const x of [x1, x2]) {
    const r = new THREE.Mesh(evase, hdpe);
    r.scale.z = sz;
    r.position.set(x * MM, (H - 3) * MM, 0);
    g.add(r);
  }
  // Fines nervures de préhension sous l'anse.
  for (let k = -2; k <= 2; k++) {
    const n = new THREE.Mesh(new THREE.TorusGeometry(ry * MM, 0.7 * MM, 6, 20, Math.PI), hdpe);
    n.rotation.set(0, Math.PI / 2, Math.PI);
    n.scale.set(1, 1, sz);
    n.position.set(((x1 + x2) / 2 + k * 7) * MM, yh * MM, 0);
    g.add(n);
  }
  // Col sur embase, côté gauche, légèrement vers l'avant ; bouchon blanc nervuré et bague d'inviolabilité.
  const xc = -a * 0.46, zc = b * 0.05;
  const col = new THREE.Mesh(tour([[0, 0], [34, 0], [33, 5], [29, 9], [24, 10.5], [23.5, 13], [23.5, 30], [20, 30], [20, 14]], 64), hdpe);
  col.position.set(xc * MM, (H - 6) * MM, zc * MM); g.add(col);
  const bague = new THREE.Mesh(tour([[24, 0], [27, 0], [27.6, 1], [27.6, 4.5], [26, 5.5], [24, 5.5]], 64), pp("#f1f1ec", 0.5));
  bague.position.set(xc * MM, (H + 7) * MM, zc * MM); g.add(bague);
  const bo = bouchonLabo(27, 24, "#fafaf7", { stries: 54, rugosite: 0.5 });
  bo.position.set(xc * MM, (H + 13) * MM, zc * MM); g.add(bo);
  // Étiquette collée sur la face avant, qui épouse le galbe.
  const [le, he] = [L * 0.8, H * 0.52];
  const tex = etiquetteLabo(`bidon-${litres}`, Math.round(le * 3.2), Math.round(he * 3.2), { titre, lignes, details, teinte, pictos });
  g.add(etiquetteFace(le, he, tex, a + 1.2, b + 1.2, 4.6, H * 0.47));
  return g;
}

// --- Cartons de kit et boîte d'anticorps --------------------------------------------------------

/** Carton imprimé : pavé à six faces texturées (avant, dessus, côtés). */
export function cartonKit({ l = 180, h = 62, p = 120, titre = "Kit", sous = "", couleur = "#1f6f8b", reactions = "",
  conserver = "−20 °C" } = {}) {
  const cle = `${titre}|${sous}|${couleur}`;
  const face = (nom, L, Hh, dessin) => new THREE.MeshStandardMaterial({ roughness: 0.82, map: toile(`kit-${nom}|${cle}`, L, Hh, dessin) });
  const bandeau = (c, L, Hh, haut) => { c.fillStyle = "#f7f6f2"; c.fillRect(0, 0, L, Hh); c.fillStyle = couleur; c.fillRect(0, 0, L, haut); };
  const avant = face("avant", 360, Math.round(360 * h / l), (c) => {
    const L = 360, Hh = Math.round(360 * h / l);
    bandeau(c, L, Hh, Hh * 0.26);
    c.fillStyle = "#ffffff"; c.font = `700 ${Hh * 0.13}px ${POLICE}`; c.textBaseline = "middle";
    c.fillText("Biologie moléculaire", 14, Hh * 0.13);
    c.fillStyle = "#14202b"; c.font = `800 ${Hh * 0.2}px ${POLICE}`; c.fillText(titre, 14, Hh * 0.47, L - 28);
    c.font = `500 ${Hh * 0.12}px ${POLICE}`; c.fillStyle = "#3b4a56"; c.fillText(sous, 14, Hh * 0.68, L - 28);
    c.fillStyle = couleur; c.font = `700 ${Hh * 0.12}px ${POLICE}`; c.fillText(reactions, 14, Hh * 0.86, L * 0.5);
    c.textAlign = "right"; c.fillStyle = "#14202b"; c.fillText(conserver, L - 14, Hh * 0.86);
  });
  const dessus = face("dessus", 360, Math.round(360 * p / l), (c) => {
    const L = 360, Hh = Math.round(360 * p / l);
    bandeau(c, L, Hh, Hh * 0.12);
    c.fillStyle = "#14202b"; c.font = `800 ${Hh * 0.13}px ${POLICE}`; c.textBaseline = "middle";
    c.fillText(titre, 16, Hh * 0.3, L - 32);
    c.font = `500 ${Hh * 0.07}px ${POLICE}`; c.fillStyle = "#3b4a56"; c.fillText(sous, 16, Hh * 0.43, L - 32);
    // Thermomètre de conservation et lot.
    c.strokeStyle = couleur; c.lineWidth = 3; c.strokeRect(16, Hh * 0.56, 120, Hh * 0.3);
    c.fillStyle = couleur; c.font = `700 ${Hh * 0.09}px ${POLICE}`; c.fillText(conserver, 30, Hh * 0.71);
    c.fillStyle = "#3b4a56"; c.font = `500 ${Hh * 0.06}px ${POLICE}`;
    c.fillText("Lot 24A118 · Exp. 2027-11", 160, Hh * 0.64); c.fillText("Réf. K-0450", 160, Hh * 0.76);
    c.fillStyle = "#14202b";
    for (let i = 0, x = 160; x < L - 20; i++) { const w = 1 + ((i * 7) % 3); c.fillRect(x, Hh * 0.82, w, Hh * 0.1); x += w + 1 + ((i * 5) % 2); }
  });
  const cote = face("cote", 200, Math.round(200 * h / p), (c) => {
    const L = 200, Hh = Math.round(200 * h / p);
    bandeau(c, L, Hh, Hh * 0.26);
    c.fillStyle = "#14202b"; c.font = `700 ${Hh * 0.16}px ${POLICE}`; c.textBaseline = "middle"; c.fillText(titre, 10, Hh * 0.6, L - 20);
  });
  const dos = new THREE.MeshStandardMaterial({ color: "#f1f0ec", roughness: 0.85 });
  const m = new THREE.Mesh(new THREE.BoxGeometry(l * MM, h * MM, p * MM), [cote, cote, dessus, dos, avant, dos]);
  m.position.y = h / 2 * MM;
  const g = new THREE.Group();
  g.add(m);
  // Rabat du couvercle : fine ligne de découpe sur le dessus de la face avant.
  const rabat = new THREE.Mesh(new THREE.BoxGeometry(l * MM * 1.001, 0.6 * MM, p * MM * 1.001), new THREE.MeshStandardMaterial({ color: "#d8d6cf" }));
  rabat.position.y = (h - 8) * MM;
  g.add(rabat);
  return g;
}

// --- Aperçus de la galerie -----------------------------------------------------------------------

export const DMEM = { titre: "DMEM", abrege: "DMEM", teinte: "#dc2626", lignes: ["4,5 g/L glucose", "L-glutamine · pyruvate"],
  details: ["500 mL · Lot 2411B07", "Conserver à 2–8 °C"] };
export const PBS = { titre: "PBS 1×", abrege: "PBS", teinte: "#2563eb", lignes: ["sans Ca²⁺ ni Mg²⁺", "pH 7,4"],
  details: ["500 mL · Lot 2409A12", "Conserver à 15–30 °C"] };
export const SVF = { titre: "SVF", abrege: "SVF", teinte: "#b45309", lignes: ["Sérum de veau fœtal", "filtré stérile"],
  details: ["500 mL · Lot S24-0871", "Conserver à −20 °C"] };
export const ETHANOL = { titre: "Éthanol absolu", teinte: "#dc2626", lignes: ["99,9 % · dénaturé · 5 L"],
  details: ["DANGER", "Liquide et vapeurs très inflammables.", "Provoque une sévère irritation des yeux.",
    "Tenir à l'écart de la chaleur et des flammes.", "Stocker en armoire ventilée.", "Lot E2410-33 · Exp. 10/2028"],
  pictos: ["exclamation", "flamme", "sante"] };

export const apercus = {
  "carton": () => cartonKit({ titre: "Carton", sous: "Laboratoire", couleur: "#aa7841" }),
  // Les deux formats de flacon, avec le même contenu : l'étiquette s'adapte au format choisi.
  "flacon-milieu": () => rangee([
    flaconCarre({ format: "trapu", etiquette: DMEM }),
    flaconCarre({ format: "elance", etiquette: DMEM }),
    flaconCarre({ format: "trapu", liquideCouleur: "#eef6f8", opacite: 0.2, bouchon: "#f4f4f1", etiquette: PBS }),
    flaconCarre({ format: "elance", liquideCouleur: "#eef6f8", opacite: 0.2, etiquette: PBS }),
    flaconCarre({ format: "incline", liquideCouleur: "#e8401f", etiquette: DMEM }),
    flaconCarre({ format: "incline", liquideCouleur: "#eef6f8", opacite: 0.2, etiquette: PBS }),
  ], 0.7),
  "schott": () => rangee([100, 250, 500, 1000, 2000].map((v, i) =>
    bouteilleVerre(v, { remplissage: [0, 0.5, 0.75, 0.3, 0][i], texte: ["", "Tris 1 M\npH 8", "PBS 10×", "Eau MilliQ", ""][i] })), 0.6),
  "flacon-svf": () => rangee([
    flaconCarre({ format: "trapu", liquideCouleur: "#8a3512", opacite: 0.92, etiquette: SVF }),
    flaconCarre({ format: "elance", liquideCouleur: "#8a3512", opacite: 0.92, etiquette: SVF }),
    flaconCarre({ format: "elance", liquideCouleur: "#e3b48a", opacite: 0.95, rugosite: 0.85, remplissage: 0.84, etiquette: SVF }),
    flaconCarre({ format: "incline", liquideCouleur: "#8a3512", opacite: 0.92, etiquette: SVF }),
  ], 0.7),
  "vial": () => rangee([
    flaconSertir({ diametre: 12, hauteur: 32, col: 11, couleur: "#d3342f", teinte: "#f6efe0", titre: "Trypsine", sous: "2 mL" }),
    flaconSertir({ diametre: 24, hauteur: 46, col: 20, couleur: "#2f6fd0", contenu: "lyophilisat", titre: "Collagénase", sous: "lyophilisée · 100 mg" }),
    flaconSertir({ diametre: 22, hauteur: 40, col: 20, couleur: "#2e9a55", teinte: "#e8f4f6", titre: "Héparine", sous: "5 mL" }),
    flaconAmbre({ titre: "DNase I", sous: "1 U/µL" }),
  ].map((o) => { o.rotation.y = 0.55; return o; }), 0.35),  // étiquettes tournées vers la caméra de la galerie
  "erlenmeyer": () => rangee([erlenmeyer(250, { remplissage: 0.5, texte: "LB" }), erlenmeyer(500, { remplissage: 0.3 }),
    erlenmeyer(1000, { remplissage: 0.45, texte: "Milieu" })], 0.6),
  "bidon": () => rangee([
    bidon(2.5, { titre: "Isopropanol", teinte: "#dc2626", lignes: ["2-propanol · 2,5 L"],
      details: ["DANGER", "Liquide et vapeurs très inflammables.", "Peut provoquer somnolence.", "Lot I2408-12"], pictos: ["exclamation", "flamme"] }),
    bidon(5, ETHANOL),
  ], 0.8),
  "boite-kit": () => rangee([
    cartonKit({ titre: "Kit d'extraction d'ARN", sous: "Colonnes de silice · cellules et tissus", couleur: "#1f6f8b", reactions: "50 extractions", conserver: "15–25 °C" }),
    cartonKit({ l: 150, h: 55, p: 110, titre: "Kit ELISA IL-6 souris", sous: "Plaque 96 puits prête à l'emploi", couleur: "#2e8a4f", reactions: "1 × 96 puits", conserver: "2–8 °C" }),
    cartonKit({ l: 70, h: 45, p: 45, titre: "Anticorps anti-GFP", sous: "Lapin, polyclonal", couleur: "#d0731f", reactions: "100 µg", conserver: "−20 °C" }),
  ], 0.6),
};
