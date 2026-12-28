/* Congélateur ou réfrigérateur vertical, dessiné d'un seul bloc (caisson et porte).
 *
 * Repères (ceux de construireAppareil) : l'ouverture utile va de x = 0 à W, de y = 0 à H,
 * de z = 0 (face avant) à z = -D. L'isolation (ep) entoure l'ouverture ; le socle technique
 * (d.socle) est sous le caisson. La porte pivote autour d'une charnière à droite.
 *
 * Style : coque blanche satinée aux grands arrondis, écran sombre en haut de porte avec la
 * température en très gras, poignée verticale graphite avec un liseré de couleur qui dit la
 * température (indigo −80, bleu −20, vert +4), socle graphite à fentes, roulettes.
 */
import * as THREE from "../../lib/three.module.min.js";
import { matiere, pave, piece, profiles, rectangleArrondi, temperatureAffichee, toile } from "../outils.js";
import { facePorte } from "./decor-porte.js";

const POLICE = "ui-rounded, 'SF Pro Rounded', 'Avenir Next', system-ui, sans-serif";
const dire = (texte) => (typeof globalThis.traduire === "function" ? globalThis.traduire(texte) : texte);

/** Température lue dans la fiche de l'appareil, en nombre (NaN si absente). */
export function temperatureAppareil(d) {
  return Number.parseFloat(String(d.a?.temperature || "").replace("−", "-").replace(",", "."));
}

/** Couleur d'accent selon la température : indigo (ultra-froid), bleu (congélation), vert (froid positif). */
export function accentFroid(d) {
  const t = temperatureAppareil(d);
  if (!Number.isFinite(t)) return "#475569";
  return t <= -50 ? "#4f46e5" : t < 0 ? "#0284c7" : "#059669";
}

function trace(f, x, y, l, h, r) {
  r = Math.min(r, l / 2, h / 2);
  f.moveTo(x + r, y); f.lineTo(x + l - r, y); f.quadraticCurveTo(x + l, y, x + l, y + r);
  f.lineTo(x + l, y + h - r); f.quadraticCurveTo(x + l, y + h, x + l - r, y + h);
  f.lineTo(x + r, y + h); f.quadraticCurveTo(x, y + h, x, y + h - r);
  f.lineTo(x, y + r); f.quadraticCurveTo(x, y, x + r, y);
}

/** Anneau arrondi extrudé vers l'arrière (de z = 0 à z = -profondeur). */
export function anneau(ext, trou, profondeur, mat, biseau = 0.02) {
  const forme = new THREE.Shape(); trace(forme, ...ext);
  const vide = new THREE.Path(); trace(vide, ...trou); forme.holes.push(vide);
  const b = Math.min(biseau, profondeur / 3);
  const geo = new THREE.ExtrudeGeometry(forme, { depth: profondeur - 2 * b, bevelEnabled: b > 0, bevelThickness: b,
    bevelSize: b, bevelSegments: 3, curveSegments: 12 });
  geo.translate(0, 0, -profondeur + b);
  const m = new THREE.Mesh(geo, mat);
  m.castShadow = true; m.receiveShadow = true;
  return m;
}

export function laque(couleur) {
  if (couleur) return new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.22, metalness: 0.02,
    clearcoat: 1, clearcoatRoughness: 0.08 });
  return new THREE.MeshPhysicalMaterial({ color: "#f3f5f7", roughness: 0.34, metalness: 0.02,
    clearcoat: 0.55, clearcoatRoughness: 0.28 });
}

/** Réfrigérateur (ou combiné) : allure d'électroménager, laque blanche brillante. */
export const allureFrigo = (d) => Boolean(d.frigo || d.allureFrigo);
export const teinteFrigo = (d) => (allureFrigo(d) ? "#f6f7f5" : null);

/** Façade de réfrigérateur : poignée-barre chromée, afficheur discret, nom en chrome. */
function porteFrigo(battant, d, L, h, p) {
  const chrome = new THREE.MeshPhysicalMaterial({ color: "#f2f5f7", roughness: 0.08, metalness: 1, clearcoat: 1 });
  // Poignée : barre ronde verticale le long du bord libre (à gauche), sur deux plots.
  const lb = THREE.MathUtils.clamp(h * 0.36, 0.9, 2.4), yb = h - Math.min(0.6, h * 0.12) - lb / 2, xb = 0.34, zb = p + 0.2;
  const barre = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, lb, 24), chrome);
  barre.position.set(xb, yb, zb); barre.castShadow = true; battant.add(barre);
  for (const s of [-1, 1]) {
    const bout = new THREE.Mesh(new THREE.SphereGeometry(0.055, 20, 12), chrome);
    bout.position.set(xb, yb + s * lb / 2, zb); battant.add(bout);
    const plot = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.06, 0.2, 20), chrome);
    plot.rotation.x = Math.PI / 2; plot.position.set(xb, yb + s * (lb / 2 - 0.12), p + 0.1); battant.add(plot);
  }
  const { pieces } = d.facePorte;
  // Écran tactile du même dessin que celui des congélateurs (plus petit, version compacte), dans un
  // cadre chromé ; le nom de l'appareil est écrit sur la porte juste au-dessus, comme sur le −80.
  const la = THREE.MathUtils.clamp(L * 0.36, 0.8, 1.35), ha = la * 0.5;
  const xa = L / 2, ya = h - Math.min(0.75, h * 0.16) - ha / 2; // B3 : écran et nom centrés sur la porte.
  piece(pieces.ecran.groupe, chrome, la + 0.1, ha + 0.1, 0.03, xa, ya, p + 0.01, 0.05);
  piece(pieces.ecran.groupe, matiere("#222b33", { roughness: 0.42, metalness: 0.35 }), la + 0.05, ha + 0.05, 0.04, xa, ya, p + 0.012, 0.035);
  const ecran = new THREE.Mesh(new THREE.PlaneGeometry(la, ha), new THREE.MeshBasicMaterial({
    map: textureEcran(d, accentFroid(d), la, ha, { compact: true }), toneMapped: false }));
  ecran.position.set(xa, ya, p + 0.034); pieces.ecran.groupe.add(ecran);
  const ln = Math.min(L * 0.62, la + 0.7), hn = Math.min(0.56, ln * 0.2);
  const nom = new THREE.Mesh(new THREE.PlaneGeometry(ln, hn), new THREE.MeshBasicMaterial({ map: textureNom(d, ln, hn), transparent: true }));
  nom.position.set(xa, ya + ha / 2 + 0.1 + hn / 2, p + 0.003); pieces.nom.groupe.add(nom);
  pieces.nom.cadre = { x: xa, y: nom.position.y, l: ln, h: hn };
  pieces.ecran.cadre = { x: xa, y: ya, l: la + 0.1, h: ha + 0.1 };
  // Filet chromé en bas de porte.
  piece(battant, chrome, L * 0.84, 0.04, 0.02, L / 2, 0.14, p + 0.005, 0.01);
  // Pas de poignée pivotante : groupe vide pour l'animation d'ouverture.
  d.poignee = new THREE.Group(); battant.add(d.poignee);
  return ecran;
}

/** Caisson : coque d'un seul bloc, intérieur clair éclairé, socle graphite à fentes, roulettes. */
export function construireCaisson(groupe, d) {
  const { largeur: W, hauteur: H, profondeur: D, ep, socle } = d;
  const coque = laque(teinteFrigo(d)), frigo = allureFrigo(d);
  const graphite = matiere("#1f2933", { roughness: 0.5, metalness: 0.2 });
  const fente = matiere("#0b1117", { roughness: 0.8 });
  const interieur = matiere("#e4ebef", { roughness: 0.42, metalness: 0.12 });
  const joint = matiere("#2b3742", { roughness: 0.7 });
  // Caisson empilé sur un autre (combiné) : ni socle, ni roulettes.
  const roues = d.empile ? 0 : frigo ? 0.12 : 0.13;      // roulettes, ou pieds réglables d'un frigo
  const bas = d.empile ? -ep : -ep - socle + roues, haut = H + ep;
  const R = THREE.MathUtils.clamp(ep * 0.9, 0.18, 0.42);

  // Coque : un seul anneau arrondi qui englobe l'ouverture et le socle technique.
  groupe.add(anneau([-ep, bas, W + 2 * ep, haut - bas, R], [-0.04, -0.04, W + 0.08, H + 0.08, 0.11], D + ep, coque, 0.04));
  // Dos fermé, parois intérieures claires et fond.
  piece(groupe, coque, W + 0.2, H + 0.2, ep * 0.6, W / 2, H / 2, -D - ep * 0.5, 0.05);
  piece(groupe, interieur, W, H, 0.02, W / 2, H / 2, -D + 0.01, 0);
  for (const x of [0.006, W - 0.006]) piece(groupe, interieur, 0.012, H - 0.024, D - 0.04, x, H / 2, -D / 2, 0);
  for (const y of [0.006, H - 0.006]) piece(groupe, interieur, W, 0.012, D - 0.04, W / 2, y, -D / 2, 0);
  // Joint sombre autour de l'ouverture et rampe lumineuse sous le plafond.
  groupe.add(anneau([-0.07, -0.07, W + 0.14, H + 0.14, 0.12], [0.01, 0.01, W - 0.02, H - 0.02, 0.06], 0.035, joint, 0.01).translateZ(0.032));
  // `sobre` (dans l'application) : ni rampe ni filet, que l'on prendrait pour des traits égarés.
  if (!d.sobre) piece(groupe, matiere("#eefbff", { emissive: 0xbfefff, emissiveIntensity: 0.9 }), W * 0.86, 0.025, 0.03, W / 2, H - 0.03, -0.12, 0.01);

  // Socle technique (comme le TSX) : panneau avant séparé de la porte par un joint, champ de
  // perforations à droite où les trous grossissent vers le centre et rapetissent vers les bords.
  const hs = d.empile ? 0 : socle - roues, ys = -ep - hs / 2 - 0.02;
  const ls = W + 2 * ep - 0.04;
  if (!d.empile && !d.sobre) piece(groupe, joint, ls - 2 * R * 0.5, 0.035, 0.02, W / 2, -ep - 0.02, 0.005, 0.01);
  if (hs > 0.15 && frigo) {
    // Plinthe de réfrigérateur : bandeau sombre en retrait, fentes horizontales.
    piece(groupe, graphite, ls - 0.3, hs - 0.04, 0.05, W / 2, ys, -0.08, 0.03);
    for (let i = 0; i < 3; i++) piece(groupe, fente, ls * 0.5, 0.03, 0.02, W / 2, ys + (i - 1) * (hs - 0.04) * 0.25, -0.045, 0.01);
  } else if (hs > 0.15) {
    piece(groupe, coque, ls, hs - 0.06, 0.05, W / 2, ys - 0.01, 0.02, Math.min(0.06, hs * 0.2));
    const lperf = ls * 0.46, hperf = (hs - 0.06) * 0.84;
    const perfore = new THREE.Mesh(new THREE.PlaneGeometry(lperf, hperf),
      new THREE.MeshStandardMaterial({ map: texturePerforee(lperf, hperf), transparent: true, roughness: 0.75 }));
    perfore.position.set(W / 2 + ls / 2 - lperf / 2 - 0.12, ys - 0.01, 0.047); groupe.add(perfore);
  }
  // Étiquettes réglementaires sur le flanc gauche.
  const etiquettesFlanc = new THREE.Mesh(new THREE.PlaneGeometry(Math.min(1.1, D * 0.3), Math.min(1.1, D * 0.3) * 1.3),
    new THREE.MeshBasicMaterial({ map: textureEtiquettesFlanc(), transparent: true }));
  etiquettesFlanc.rotation.y = -Math.PI / 2;
  etiquettesFlanc.position.set(-ep - 0.004, H * 0.78, -Math.min(1.1, D * 0.3) / 2 - 0.25); groupe.add(etiquettesFlanc);
  // Roulettes et pieds de calage.
  const noir = matiere("#11181f", { roughness: 0.85 }), chape = matiere("#9aa6ae", { metalness: 0.8, roughness: 0.3 });
  for (const x of d.empile || !frigo ? [] : [-ep + 0.3, W + ep - 0.3]) for (const z of [-0.3, -D - ep + 0.3]) {
    const pied = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.05, 0.12, 20), matiere("#c9d1d6", { metalness: 0.9, roughness: 0.2 }));
    pied.position.set(x, bas - 0.06, z); groupe.add(pied);
  }
  for (const x of d.empile || frigo ? [] : [-ep + 0.3, W + ep - 0.3]) for (const z of [-0.3, -D - ep + 0.3]) {
    const roue = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 20), noir);
    roue.rotation.x = Math.PI / 2; roue.position.set(x, bas - 0.07, z); groupe.add(roue);
    piece(groupe, chape, 0.09, 0.05, 0.08, x, bas - 0.02, z, 0.015);
  }
  // Passage de sonde sur le flanc gauche.
  const port = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.05, 32), graphite);
  port.rotation.z = Math.PI / 2; port.position.set(-ep - 0.01, H * 0.66, -D * 0.4); groupe.add(port);
  const bouchon = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.07, 24), matiere("#d7dee3", { roughness: 0.5 }));
  bouchon.rotation.z = Math.PI / 2; bouchon.position.set(-ep - 0.03, H * 0.66, -D * 0.4); groupe.add(bouchon);
}

export function texturePerforee(l, h) {
  const W = 768, Hc = Math.round(W * h / l), n = 14, pas = W / n;
  return toile(`perfore-tsx|${Hc}`, W, Hc, (g) => {
    g.clearRect(0, 0, W, Hc);
    const lignes = Math.max(4, Math.round(Hc / pas));
    const py = Hc / lignes;
    for (let j = 0; j < lignes; j++) for (let i = 0; i < n; i++) {
      const u = (i + 0.5) / n, v = (j + 0.5) / lignes;
      // Gros au cœur du champ, petits sur les bords : un dégradé de ronds.
      const f = Math.pow(Math.sin(Math.PI * u), 0.7) * Math.pow(Math.sin(Math.PI * v), 0.5);
      const r = Math.min(pas, py) * (0.13 + 0.27 * f);
      const x = (i + 0.5) * pas, y = (j + 0.5) * py;
      const trou = g.createRadialGradient(x - r * 0.25, y - r * 0.25, r * 0.1, x, y, r);
      trou.addColorStop(0, "#04070a"); trou.addColorStop(1, "#1c252d");
      g.fillStyle = trou; g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
    }
  });
}

function textureEtiquettesFlanc() {
  return toile("etiquettes-flanc", 300, 390, (g) => {
    g.clearRect(0, 0, 300, 390);
    // Grande étiquette blanche à lignes, puis une petite jaune d'avertissement.
    rectangleArrondi(g, 0, 0, 300, 250, 8); g.fillStyle = "#fbfcfd"; g.fill();
    g.fillStyle = "#94a3b8";
    for (let i = 0; i < 9; i++) g.fillRect(18, 22 + i * 24, i % 3 === 2 ? 150 : 250, 6);
    rectangleArrondi(g, 0, 270, 140, 120, 8); g.fillStyle = "#facc15"; g.fill();
    g.fillStyle = "#1f2933"; g.beginPath(); g.moveTo(70, 290); g.lineTo(115, 370); g.lineTo(25, 370); g.closePath(); g.fill();
    g.fillStyle = "#facc15"; g.font = "900 54px Arial"; g.textAlign = "center"; g.fillText("!", 70, 364);
    rectangleArrondi(g, 160, 270, 140, 60, 8); g.fillStyle = "#fbfcfd"; g.fill();
    g.fillStyle = "#1f2933"; for (let x = 172; x < 290; x += 5) g.fillRect(x, 282, (x * 7) % 3 + 1, 36);
  });
}

/**
 * Écran tactile épuré, commun à tous les appareils : une ligne d'état, la température en très gros
 * et sa consigne, une ou deux tuiles à droite (boîtes, CO₂, humidité…), la courbe des dernières
 * heures. Ni onglets, ni icônes, ni état de porte. Options : { tuiles: [[titre, valeur, part|null]] },
 * { compact: true } pour les petits afficheurs (frigos) : état, température et une tuile seulement.
 */
export function textureEcran(d, accent, l, h, { tuiles = null, compact = false } = {}) {
  const W = 1024, Hc = Math.round(W * h / l);
  // Chiffres et unité séparés : la préférence °C / °F de l'utilisateur s'applique à l'écran.
  const affichee = temperatureAffichee(d.a?.temperature || "—");
  const unite = /°\s*F\b/.test(affichee) ? "°F" : "°C";
  const nombre = affichee.replace(/^-/, "−").replace(/\s*°?\s*[CF]?$/, "");
  const temp = /^\d/.test(nombre) && Number.parseFloat(nombre.replace(",", ".")) > 0 && Number.parseFloat(nombre.replace(",", ".")) < 15
    ? `+${nombre}` : nombre;
  const capacite = Number(d.a?.places), boites = Number(d.a?.boites) || 0;
  const alerte = d.a?.panne ? dire("Panne en cours") : d.a?.alerte_entretien
    ? dire(d.a.alerte_entretien === "en_retard" ? "Entretien en retard" : "Entretien à prévoir") : "";
  const listeTuiles = (tuiles || [[dire("Boîtes"), capacite > 0 ? `${boites} / ${capacite}` : String(boites),
    capacite > 0 ? Math.min(1, boites / capacite) : null]]).slice(0, compact ? 1 : 2);
  return toile(JSON.stringify(["ecran-epure", temp, unite, listeTuiles, alerte, accent, compact, Hc]), W, Hc, (g) => {
    const fond = g.createLinearGradient(0, 0, W, Hc);
    fond.addColorStop(0, "#0b1b2b"); fond.addColorStop(1, "#06101a");
    g.fillStyle = fond; g.fillRect(0, 0, W, Hc);
    const u = Hc / 100;                                   // unité : 1 % de la hauteur
    const v = compact ? 1.45 : 1;                         // petits afficheurs : tout un peu plus gros
    // Ligne d'état : pastille et texte, sans bandeau ni icônes.
    const ok = !alerte, etat = ok ? "#34d399" : "#fbbf24";
    g.fillStyle = etat; g.beginPath(); g.arc(6 * u, 9 * u * v, 2.2 * u * v, 0, Math.PI * 2); g.fill();
    g.font = `700 ${6 * u * v}px ${POLICE}`; g.textBaseline = "middle"; g.textAlign = "left"; g.fillStyle = "#cfe3f1";
    g.fillText(ok ? dire("Fonctionnement normal") : alerte, 6 * u + 5 * u * v, 9.2 * u * v, W * 0.55);
    // Température : chiffres très gras, lueur d'accent.
    const yT = compact ? 62 * u : 46 * u;
    let taille = compact ? 52 * u : 40 * u;
    // Chiffres et unité tiennent à gauche de la tuile : sur un écran étroit, ils rapetissent ensemble.
    const large = (t) => { g.font = `900 ${t}px ${POLICE}`; const n = g.measureText(temp).width; g.font = `800 ${t * 0.35}px ${POLICE}`; return n + g.measureText(unite).width; };
    taille *= Math.min(1, (W * 0.6 - 8 * u) / large(taille));
    g.fillStyle = "#ffffff"; g.shadowColor = accent; g.shadowBlur = 5 * u;
    g.font = `900 ${taille}px ${POLICE}`;
    g.fillText(temp, 6 * u, yT, W * 0.56);
    const lt = Math.min(W * 0.56, g.measureText(temp).width);
    g.shadowBlur = 0; g.font = `800 ${taille * 0.35}px ${POLICE}`; g.fillStyle = "#cfe3f1";
    g.fillText(unite, 8 * u + lt, yT - taille * 0.27);
    if (!compact) {
      g.font = `600 ${6 * u}px ${POLICE}`; g.fillStyle = "#7d9bb0";
      g.fillText(`${dire("Consigne")} ${temp} ${unite}`, 7 * u, 69 * u);
    }
    // Tuiles à droite, centrées verticalement dans la zone au-dessus de la courbe.
    const x = W * 0.62, lt2 = W * 0.34, ht = (compact ? 40 : 22) * u, ecart = 4 * u;
    const zoneHaut = compact ? 22 * u : 18 * u, zoneBas = compact ? 92 * u : 66 * u;
    let y = zoneHaut + (zoneBas - zoneHaut - (listeTuiles.length * ht + (listeTuiles.length - 1) * ecart)) / 2;
    for (const [titre, valeur, part] of listeTuiles) {
      rectangleArrondi(g, x, y, lt2, ht, 3 * u); g.fillStyle = "#11293d"; g.fill();
      g.fillStyle = "#7d9bb0"; g.font = `600 ${5 * u * v}px ${POLICE}`; g.fillText(titre, x + 3 * u, y + ht * 0.28);
      g.fillStyle = "#ffffff"; g.font = `800 ${8 * u * v}px ${POLICE}`; g.fillText(valeur, x + 3 * u, y + ht * 0.62, lt2 - 6 * u);
      if (part !== null && part !== undefined) {
        const yb = y + ht - 4 * u;
        rectangleArrondi(g, x + 3 * u, yb, lt2 - 6 * u, 1.6 * u, 0.8 * u); g.fillStyle = "#1f4057"; g.fill();
        rectangleArrondi(g, x + 3 * u, yb, Math.max(1.6 * u, (lt2 - 6 * u) * part), 1.6 * u, 0.8 * u); g.fillStyle = accent; g.fill();
      }
      y += ht + ecart;
    }
    if (!compact) {
      // Courbe des dernières 24 h, presque plate, en bas de l'écran.
      const x0 = 6 * u, y0 = 76 * u, lc = W * 0.88, hc = 16 * u;
      g.strokeStyle = "#16324a"; g.lineWidth = 0.4 * u;
      for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(x0, y0 + hc * i / 4); g.lineTo(x0 + lc, y0 + hc * i / 4); g.stroke(); }
      g.strokeStyle = accent; g.lineWidth = 0.9 * u; g.beginPath();
      for (let i = 0; i <= 80; i++) {
        const yc = y0 + hc * 0.5 + Math.sin(i * 0.7) * hc * 0.06 + Math.sin(i * 0.23) * hc * 0.1 + (i > 55 && i < 59 ? -hc * 0.3 : 0);
        i ? g.lineTo(x0 + lc * i / 80, yc) : g.moveTo(x0, yc);
      }
      g.stroke();
    }
    // Trame de pixels très légère : on sent la dalle numérique.
    g.fillStyle = "rgba(255,255,255,0.025)";
    for (let yy = 0; yy < Hc; yy += 3) g.fillRect(0, yy, W, 1);
  });
}

export function textureReflet() {
  return toile("reflet-ecran", 256, 160, (g) => {
    const r = g.createLinearGradient(0, 0, 256, 160);
    r.addColorStop(0, "rgba(255,255,255,0.16)"); r.addColorStop(0.38, "rgba(255,255,255,0.05)");
    r.addColorStop(0.4, "rgba(255,255,255,0)"); r.addColorStop(1, "rgba(255,255,255,0.03)");
    g.fillStyle = r; g.fillRect(0, 0, 256, 160);
  });
}

export function textureNom(d, l, h, sousTitre = null) {
  const W = 1024, Hc = Math.round(W * h / l), t = temperatureAppareil(d);
  const sous = dire(sousTitre ?? (!Number.isFinite(t) ? "" : t <= -50 ? "ULTRA-BASSE TEMPÉRATURE" : t < 0 ? "CONGÉLATEUR" : "RÉFRIGÉRATEUR"));
  return toile(JSON.stringify(["nom-porte", d.nom, sous, Hc]), W, Hc, (g) => {
    g.clearRect(0, 0, W, Hc);
    g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#1f2933";
    let taille = Hc * 0.58;
    g.font = `900 ${taille}px ${POLICE}`;
    while (g.measureText(d.nom || "").width > W * 0.96 && taille > 20) { taille -= 2; g.font = `900 ${taille}px ${POLICE}`; }
    g.fillText(d.nom || "", W / 2, Hc * 0.36, W * 0.98);
    if (sous) {
      g.font = `800 ${Hc * 0.17}px ${POLICE}`; g.fillStyle = "#7b8a97";
      g.fillText(sous.split("").join(" "), W / 2, Hc * 0.84, W * 0.98);
    }
  });
}

/** Porte : rend { pivot, ecran }. Le pivot tourne autour de y (0 fermé, π grand ouvert). */
export function construirePorte(groupe, d) {
  const { largeur: W, ep, coqueL: L, coqueH: h, porteP: p } = d;
  const accent = accentFroid(d);
  const coque = laque(teinteFrigo(d));
  const graphite = matiere("#222b33", { roughness: 0.42, metalness: 0.35 });
  const brosse = matiere("#aeb8bf", { metalness: 0.9, roughness: 0.32 });
  const pivot = new THREE.Group(), battant = new THREE.Group();
  pivot.position.set(W + ep, -ep, 0.186);
  battant.position.x = -L; pivot.add(battant); groupe.add(pivot);

  // Battant d'un bloc aux grands arrondis.
  const vantail = pave(L, h, p, coque, { rayon: Math.min(p * 0.45, 0.2) });
  vantail.position.set(L / 2, h / 2, p / 2); battant.add(vantail);
  // Envers : joint sombre et contre-porte claire.
  battant.add(anneau([ep * 0.4, ep * 0.4, L - ep * 0.8, h - ep * 0.8, 0.14],
    [ep * 0.75, ep * 0.75, L - ep * 1.5, h - ep * 1.5, 0.1], 0.04, matiere("#2b3742", { roughness: 0.7 }), 0.01).translateZ(0.008));
  piece(battant, matiere("#e4ebef", { roughness: 0.45 }), L - ep * 1.6, h - ep * 1.6, 0.06, L / 2, h / 2, -0.02, 0.05);

  facePorte(d, battant, 0, 0, L, h, p);
  if (allureFrigo(d)) {
    const ecran = porteFrigo(battant, d, L, h, p);
    charnieres(groupe, battant, d, W, ep, L, h, p, brosse, graphite);
    return { pivot, ecran };
  }
  const { pieces } = d.facePorte;
  // Écran tactile dans un cadre sombre à liseré d'accent, nom de l'appareil au-dessus.
  const le = THREE.MathUtils.clamp(L * 0.44, 1.1, 2.5), he = le * 0.64;
  const xe = L / 2, ye = h * 0.62, z = p; // B3 : écran centré sur la porte.
  piece(pieces.ecran.groupe, matiere(accent, { roughness: 0.3, metalness: 0.3 }), le + 0.3, he + 0.3, 0.05, xe, ye, z + 0.005, 0.16);
  piece(pieces.ecran.groupe, graphite, le + 0.24, he + 0.24, 0.07, xe, ye, z + 0.015, 0.13);
  const ecran = new THREE.Mesh(new THREE.PlaneGeometry(le, he),
    new THREE.MeshBasicMaterial({ map: textureEcran(d, accent, le, he), toneMapped: false }));
  ecran.position.set(xe, ye, z + 0.052); pieces.ecran.groupe.add(ecran);
  const reflet = new THREE.Mesh(new THREE.PlaneGeometry(le + 0.16, he + 0.16),
    new THREE.MeshBasicMaterial({ map: textureReflet(), transparent: true, depthWrite: false }));
  reflet.position.set(xe, ye, z + 0.056); reflet.userData.inerte = true; reflet.raycast = () => {}; pieces.ecran.groupe.add(reflet);
  const ln = Math.min(L * 0.8, le + 0.8), hn = Math.min(0.72, ln * 0.2);
  const nom = new THREE.Mesh(new THREE.PlaneGeometry(ln, hn),
    new THREE.MeshBasicMaterial({ map: textureNom(d, ln, hn), transparent: true }));
  nom.position.set(xe, ye + he / 2 + 0.15 + hn / 2 + 0.06, z + 0.003); pieces.nom.groupe.add(nom);
  // Bouton de veille rond, anneau lumineux, sous le cadre à gauche.
  const bouton = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.03, 28), graphite);
  bouton.rotation.x = Math.PI / 2; bouton.position.set(xe - le / 2, ye - he / 2 - 0.3, z + 0.015); pieces.ecran.groupe.add(bouton);
  const anneauLed = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.012, 8, 32),
    new THREE.MeshBasicMaterial({ color: accent, toneMapped: false }));
  anneauLed.position.set(xe - le / 2, ye - he / 2 - 0.3, z + 0.032); pieces.ecran.groupe.add(anneauLed);
  // Lecteur de badge discret à droite sous l'écran.
  piece(pieces.ecran.groupe, graphite, 0.32, 0.2, 0.025, xe + le / 2 - 0.16, ye - he / 2 - 0.3, z + 0.012, 0.05);

  pieces.nom.cadre = { x: xe, y: nom.position.y, l: ln, h: hn };
  pieces.ecran.cadre = { x: xe, y: ye - 0.13, l: le + 0.3, h: he + 0.56 };

  // Poignée du TSX : une anse carrée gris clair, aux angles arrondis, qui pivote autour d'un moyeu
  // fixé sur l'angle avant gauche de la porte. Porte fermée, elle est rabattue le long du flanc ;
  // à l'ouverture elle se soulève (d.poignee.rotation.x, animée par la vue 3D).
  const yp = Math.min(h * 0.6, ye), cote = THREE.MathUtils.clamp(h * 0.2, 0.9, 1.4), epA = 0.14, bande = cote * 0.17;
  // Couleurs relevées sur le TSX : anse en aluminium satiné (faces claires, chants un peu plus sombres
  // et brossés), moyeu en plastique gris perle, cuvette de serrure graphite, barillet chromé.
  const aluFace = new THREE.MeshPhysicalMaterial({ color: "#cfd5da", roughness: 0.26, metalness: 0.7,
    clearcoat: 0.5, clearcoatRoughness: 0.2 });
  const aluChant = new THREE.MeshPhysicalMaterial({ color: "#9ea7ae", roughness: 0.38, metalness: 0.8 });
  const perle = new THREE.MeshPhysicalMaterial({ color: "#e1e4e6", roughness: 0.42, metalness: 0.05,
    clearcoat: 0.3, clearcoatRoughness: 0.4 });
  const cuvette = matiere("#4a535a", { roughness: 0.55, metalness: 0.15 });
  const ombre = matiere("#2b3136", { roughness: 0.7 });
  const chrome = matiere("#e9edf0", { roughness: 0.12, metalness: 1 });
  const poignee = new THREE.Group();
  poignee.position.set(-0.11, yp, p - 0.06); battant.add(poignee);
  const carre = new THREE.Shape(); trace(carre, -cote * 0.92, -cote / 2, cote, cote, cote * 0.2);
  const jour = new THREE.Path(); trace(jour, -cote * 0.92 + bande, -cote / 2 + bande, cote - 2 * bande, cote - 2 * bande, cote * 0.1);
  carre.holes.push(jour);
  // ExtrudeGeometry : groupe 0 = les deux faces, groupe 1 = les chants (extérieur et jour).
  const anse = new THREE.Mesh(new THREE.ExtrudeGeometry(carre, { depth: epA - 0.04, bevelEnabled: true,
    bevelThickness: 0.02, bevelSize: 0.02, bevelSegments: 5, curveSegments: 16 }), [aluFace, aluChant]);
  // Quart de tour : le carré se couche le long du flanc, vers l'arrière ; son épaisseur part vers la gauche.
  anse.rotation.y = -Math.PI / 2; anse.position.x = epA / 2 - 0.02; anse.castShadow = true;
  poignee.add(anse);
  // Moyeu gris perle à l'avant du carré, avec un joint sombre côté porte.
  const hm = cote * 0.46, pm = cote * 0.34;
  const moyeu = pave(0.28, hm, pm, perle, { rayon: 0.08 });
  moyeu.position.set(0.02, 0, 0); moyeu.castShadow = true; poignee.add(moyeu);
  piece(poignee, ombre, 0.3, hm * 0.9, 0.025, 0.02, 0, -pm / 2 + 0.005, 0.01);
  // Cuvette de serrure graphite, bague chromée, barillet et fente.
  const zf = pm / 2;
  piece(poignee, cuvette, 0.2, hm * 0.5, 0.02, 0.02, -cote * 0.04, zf + 0.002, 0.05);
  const bague = new THREE.Mesh(new THREE.TorusGeometry(0.06, 0.013, 12, 32), chrome);
  bague.position.set(0.02, -cote * 0.06, zf + 0.018); poignee.add(bague);
  const cle = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.052, 0.025, 28), brosse);
  cle.rotation.x = Math.PI / 2; cle.position.set(0.02, -cote * 0.06, zf + 0.016); poignee.add(cle);
  piece(poignee, ombre, 0.012, 0.06, 0.006, 0.02, -cote * 0.06, zf + 0.03, 0.003);
  // Petite vis chromée au-dessus, comme sur le moyeu du TSX.
  const vis = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.01, 16), chrome);
  vis.rotation.x = Math.PI / 2; vis.position.set(0.02, hm * 0.32, zf + 0.004); poignee.add(vis);
  // Platine fixe sur l'angle de la porte, gris perle, cernée d'un liseré sombre.
  piece(battant, ombre, 0.22, hm * 1.04, 0.19, 0.02, yp, p - 0.045, 0.05);
  piece(battant, perle, 0.2, hm, 0.2, 0.02, yp, p - 0.04, 0.05);
  d.poignee = poignee;
  charnieres(groupe, battant, d, W, ep, L, h, p, brosse, graphite);
  return { pivot, ecran };
}

function charnieres(groupe, battant, d, W, ep, L, h, p, brosse, graphite) {
  // Charnières : boîtiers métal brossé qui comblent le jour entre caisson et porte, axe visible.
  const lh = THREE.MathUtils.clamp(h * 0.08, 0.32, 0.55);
  for (const u of h > 5 ? [0.08, 0.5, 0.92] : [0.08, 0.92]) {
    const y = h * u;
    piece(groupe, brosse, 0.18, lh, 0.24, W + ep - 0.06, -ep + y, 0.07, 0.03);
    piece(battant, brosse, 0.18, lh, p * 0.5, L - 0.06, y, p * 0.3, 0.03);
    const axe = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, lh * 1.08, 20), brosse);
    axe.position.set(L + 0.02, y, 0.0); battant.add(axe);
    for (const s of [-1, 1]) {
      const bague = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.03, 20), graphite);
      bague.position.set(L + 0.02, y + s * lh * 0.55, 0); battant.add(bague);
    }
  }
}
