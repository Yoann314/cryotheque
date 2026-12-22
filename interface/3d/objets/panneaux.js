/* Signalétique de laboratoire : étiquette de porte (porte-étiquette aluminium), panneaux de danger
 * (risque biologique, azote liquide et anoxie, basse température), consignes d'EPI, détecteur
 * d'oxygène et thermo-hygromètre mural. Les pictogrammes suivent les formes normalisées (triangle
 * jaune ISO 7010, losange SGH, rond bleu d'obligation), dessinés ici sans reproduire de marque.
 *
 * Échelle : celle des appareils, 1 unité = 13 cm (UNITE_CM). Cotes en centimètres.
 */
import * as THREE from "../../lib/three.module.min.js";
import { UNITE_CM } from "../dimensions.js";
import { matiere, piece, rectangleArrondi, toile } from "../outils.js";

const CM = 1 / UNITE_CM;
const POLICE = "system-ui, -apple-system, 'Helvetica Neue', sans-serif";
const JAUNE = "#f6c400", BLEU = "#1d5fae", ROUGE = "#d4202a";

// --- Pictogrammes (canvas 2D), centrés en (x, y), de taille s ------------------------------------------

function triangle(g, x, y, s) {
  const h = s * 0.87;
  const trace = (k) => { g.beginPath(); g.moveTo(x, y - h * 0.62 * k); g.lineTo(x + s / 2 * k, y + h * 0.38 * k); g.lineTo(x - s / 2 * k, y + h * 0.38 * k); g.closePath(); };
  g.lineJoin = "round";
  trace(1); g.fillStyle = "#111"; g.fill();
  trace(0.86); g.fillStyle = JAUNE; g.fill();
}

/** Symbole de risque biologique : trois croissants autour d'un anneau. */
function symboleBio(g, x, y, s, fond = JAUNE) {
  g.save(); g.translate(x, y);
  for (let k = 0; k < 3; k++) {
    const a = -Math.PI / 2 + k * Math.PI * 2 / 3;
    g.beginPath(); g.arc(Math.cos(a) * s * 0.2, Math.sin(a) * s * 0.2, s * 0.25, 0, Math.PI * 2); g.fillStyle = "#111"; g.fill();
  }
  for (let k = 0; k < 3; k++) {
    const a = -Math.PI / 2 + k * Math.PI * 2 / 3;
    g.beginPath(); g.arc(Math.cos(a) * s * 0.27, Math.sin(a) * s * 0.27, s * 0.18, 0, Math.PI * 2); g.fillStyle = fond; g.fill();
  }
  g.beginPath(); g.arc(0, 0, s * 0.17, 0, Math.PI * 2); g.lineWidth = s * 0.06; g.strokeStyle = "#111"; g.stroke();
  g.beginPath(); g.arc(0, 0, s * 0.07, 0, Math.PI * 2); g.fillStyle = fond; g.fill();
  g.lineWidth = s * 0.035; g.strokeStyle = fond;
  for (let k = 0; k < 3; k++) {
    const a = Math.PI / 2 + k * Math.PI * 2 / 3;
    g.beginPath(); g.moveTo(Math.cos(a) * s * 0.06, Math.sin(a) * s * 0.06); g.lineTo(Math.cos(a) * s * 0.2, Math.sin(a) * s * 0.2); g.stroke();
  }
  g.restore();
}

/** Flocon : basse température. */
function flocon(g, x, y, s, couleur = "#111") {
  g.save(); g.translate(x, y); g.strokeStyle = couleur; g.lineWidth = s * 0.07; g.lineCap = "round";
  for (let k = 0; k < 6; k++) {
    g.rotate(Math.PI / 3);
    g.beginPath(); g.moveTo(0, 0); g.lineTo(0, -s * 0.42);
    g.moveTo(0, -s * 0.26); g.lineTo(-s * 0.1, -s * 0.36); g.moveTo(0, -s * 0.26); g.lineTo(s * 0.1, -s * 0.36); g.stroke();
  }
  g.restore();
}

/** Bouteille de gaz avec un nuage : risque d'anoxie. */
function anoxie(g, x, y, s) {
  g.fillStyle = "#111";
  rectangleArrondi(g, x - s * 0.3, y - s * 0.12, s * 0.18, s * 0.42, s * 0.08); g.fill();
  g.fillRect(x - s * 0.24, y - s * 0.2, s * 0.06, s * 0.09);
  g.font = `800 ${s * 0.26}px ${POLICE}`; g.textAlign = "center"; g.textBaseline = "middle";
  g.fillText("O₂", x + s * 0.16, y - s * 0.02);
  g.lineWidth = s * 0.05; g.strokeStyle = "#111";
  g.beginPath(); g.moveTo(x - s * 0.02, y + s * 0.18); g.lineTo(x + s * 0.34, y - s * 0.2); g.stroke();
}

/** Losange SGH rouge et pictogramme noir : flamme, corrosion, exclamation. */
export function losangeSGH(g, x, y, s, symbole) {
  g.save(); g.translate(x, y); g.rotate(Math.PI / 4);
  const c = s * 0.68;
  g.fillStyle = ROUGE; g.fillRect(-c / 2, -c / 2, c, c);
  g.fillStyle = "#fff"; g.fillRect(-c / 2 + s * 0.06, -c / 2 + s * 0.06, c - s * 0.12, c - s * 0.12);
  g.restore();
  g.fillStyle = "#111";
  if (symbole === "flamme") {
    g.beginPath();
    g.moveTo(x - s * 0.16, y + s * 0.16);
    g.bezierCurveTo(x - s * 0.24, y - s * 0.02, x - s * 0.06, y - s * 0.08, x - s * 0.02, y - s * 0.28);
    g.bezierCurveTo(x + s * 0.08, y - s * 0.1, x + s * 0.24, y - s * 0.04, x + s * 0.16, y + s * 0.16);
    g.closePath(); g.fill();
    g.fillStyle = "#fff"; g.beginPath();
    g.moveTo(x - s * 0.06, y + s * 0.15); g.bezierCurveTo(x - s * 0.1, y + s * 0.04, x, y + s * 0.02, x + s * 0.01, y - s * 0.07);
    g.bezierCurveTo(x + s * 0.06, y + s * 0.04, x + s * 0.11, y + s * 0.08, x + s * 0.06, y + s * 0.15); g.closePath(); g.fill();
    g.fillStyle = "#111"; g.fillRect(x - s * 0.2, y + s * 0.18, s * 0.4, s * 0.04);
  } else if (symbole === "corrosion") {
    for (const dx of [-0.13, 0.13]) {
      g.save(); g.translate(x + dx * s, y - s * 0.16); g.rotate(dx < 0 ? 0.5 : -0.5);
      g.fillRect(-s * 0.04, -s * 0.09, s * 0.08, s * 0.16); g.restore();
      g.beginPath(); g.arc(x + dx * s * 0.6, y + s * 0.0, s * 0.025, 0, Math.PI * 2); g.fill();
    }
    g.fillRect(x - s * 0.24, y + s * 0.1, s * 0.2, s * 0.05);
    rectangleArrondi(g, x + s * 0.02, y + s * 0.06, s * 0.22, s * 0.1, s * 0.03); g.fill();
  } else {
    g.fillRect(x - s * 0.035, y - s * 0.24, s * 0.07, s * 0.3);
    g.beginPath(); g.arc(x, y + s * 0.15, s * 0.045, 0, Math.PI * 2); g.fill();
  }
}

/** Rond bleu d'obligation : gants, lunettes, blouse. */
function obligation(g, x, y, s, symbole) {
  g.beginPath(); g.arc(x, y, s * 0.46, 0, Math.PI * 2); g.fillStyle = BLEU; g.fill();
  g.fillStyle = g.strokeStyle = "#fff"; g.lineWidth = s * 0.05;
  if (symbole === "lunettes") {
    for (const dx of [-0.15, 0.15]) { rectangleArrondi(g, x + dx * s - s * 0.12, y - s * 0.08, s * 0.24, s * 0.17, s * 0.07); g.fill(); }
    g.fillRect(x - s * 0.04, y - s * 0.04, s * 0.08, s * 0.04);
    g.fillRect(x - s * 0.34, y - s * 0.06, s * 0.08, s * 0.04); g.fillRect(x + s * 0.26, y - s * 0.06, s * 0.08, s * 0.04);
  } else if (symbole === "gants") {
    rectangleArrondi(g, x - s * 0.13, y - s * 0.05, s * 0.24, s * 0.3, s * 0.06); g.fill();
    for (let k = 0; k < 4; k++) { rectangleArrondi(g, x - s * 0.13 + k * s * 0.062, y - s * 0.27, s * 0.05, s * 0.25, s * 0.025); g.fill(); }
    g.save(); g.translate(x + s * 0.15, y - s * 0.02); g.rotate(-0.6);
    rectangleArrondi(g, -s * 0.03, -s * 0.13, s * 0.06, s * 0.18, s * 0.03); g.fill(); g.restore();
  } else {
    g.beginPath(); g.moveTo(x - s * 0.1, y - s * 0.28); g.lineTo(x + s * 0.1, y - s * 0.28); g.lineTo(x + s * 0.26, y - s * 0.16);
    g.lineTo(x + s * 0.2, y + s * 0.3); g.lineTo(x - s * 0.2, y + s * 0.3); g.lineTo(x - s * 0.26, y - s * 0.16); g.closePath(); g.fill();
    g.strokeStyle = BLEU; g.lineWidth = s * 0.03; g.beginPath(); g.moveTo(x, y - s * 0.24); g.lineTo(x, y + s * 0.28); g.stroke();
  }
}

/** Dessine un pictogramme par son nom. */
export function picto(g, nom, x, y, s) {
  if (nom === "bio") { triangle(g, x, y, s); symboleBio(g, x, y + s * 0.08, s * 0.5); }
  else if (nom === "froid") { triangle(g, x, y, s); flocon(g, x, y + s * 0.08, s * 0.46); }
  else if (nom === "anoxie") { triangle(g, x, y, s); anoxie(g, x, y + s * 0.1, s * 0.62); }
  else if (["flamme", "corrosion", "exclamation"].includes(nom)) losangeSGH(g, x, y, s, nom);
  else obligation(g, x, y, s, nom);
}

// --- Plaques ----------------------------------------------------------------------------------------

/** Plaque plane texturée (l × h en cm), posée contre un mur à z = 0. */
function plaque(l, h, cle, dessin, { ep = 0.2, cadre = null } = {}) {
  const k = 12, W = Math.round(l * k), H = Math.round(h * k);
  const g = new THREE.Group();
  const tex = toile(`panneau|${cle}|${l}|${h}`, W, H, (c) => { c.clearRect(0, 0, W, H); c.save(); c.scale(k, k); dessin(c, l, h); c.restore(); });
  if (cadre) piece(g, cadre, (l + 1) * CM, (h + 1) * CM, ep * 1.6 * CM, 0, 0, ep * 0.8 * CM, 0.004);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(l * CM, h * CM), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.4,
    transparent: true, alphaTest: 0.3 }));
  m.position.z = (cadre ? ep * 1.6 + 0.02 : ep) * CM;
  g.add(m);
  return g;
}

/** Panneau de danger : pictogramme en haut, texte en dessous, sur fond blanc. */
export function panneauDanger(nom, titre, lignes = [], { l = 20, h = 28 } = {}) {
  return plaque(l, h, `danger|${nom}|${titre}|${lignes.join("/")}`, (g, L, H) => {
    rectangleArrondi(g, 0.2, 0.2, L - 0.4, H - 0.4, 1); g.fillStyle = "#fff"; g.fill();
    g.lineWidth = 0.25; g.strokeStyle = "#cfd4d8"; g.stroke();
    picto(g, nom, L / 2, L * 0.42, L * 0.7);
    g.fillStyle = nom === "anoxie" || nom === "froid" || nom === "bio" ? "#111" : BLEU;
    g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `800 ${L * 0.085}px ${POLICE}`; g.fillText(titre, L / 2, L * 0.86, L * 0.9);
    g.font = `500 ${L * 0.058}px ${POLICE}`; g.fillStyle = "#374151";
    lignes.forEach((t, i) => g.fillText(t, L / 2, L * 0.86 + (i + 1) * L * 0.075, L * 0.9));
  }, { cadre: matiere("#f4f5f4", { roughness: 0.5 }) });
}

/**
 * Étiquette de porte dans un porte-étiquette aluminium : nom de la salle, niveau de confinement,
 * responsable et numéros utiles, bandeau de pictogrammes en bas.
 */
export function etiquettePorte({ salle = "Salle de culture cellulaire", code = "L2 · NSB2", lignes = ["Responsable : équipe culture",
  "Urgence sécurité : poste 15 15"], pictos = ["bio", "froid", "gants", "lunettes", "blouse"] } = {}) {
  const l = 30, h = 21;
  const g = plaque(l, h, `porte|${salle}|${code}|${lignes.join("/")}|${pictos.join()}`, (c, L, H) => {
    c.fillStyle = "#fbfbfa"; c.fillRect(0, 0, L, H);
    c.fillStyle = "#1f3b5c"; c.fillRect(0, 0, L, H * 0.27);
    c.fillStyle = "#fff"; c.textBaseline = "middle"; c.textAlign = "left";
    c.font = `800 ${H * 0.085}px ${POLICE}`; c.fillText(salle, L * 0.05, H * 0.1, L * 0.62);
    c.font = `600 ${H * 0.06}px ${POLICE}`; c.fillStyle = "#cfe0f2"; c.fillText("Laboratoire de recherche", L * 0.05, H * 0.2);
    c.textAlign = "right"; c.fillStyle = "#fff"; c.font = `900 ${H * 0.1}px ${POLICE}`; c.fillText(code, L * 0.95, H * 0.135);
    c.textAlign = "left"; c.fillStyle = "#1f2937"; c.font = `500 ${H * 0.058}px ${POLICE}`;
    lignes.forEach((t, i) => c.fillText(t, L * 0.05, H * (0.37 + i * 0.09), L * 0.9));
    c.fillStyle = "#6b7280"; c.font = `500 ${H * 0.045}px ${POLICE}`;
    c.fillText("Accès réservé au personnel autorisé · port des EPI obligatoire", L * 0.05, H * 0.6, L * 0.9);
    const n = pictos.length, s = Math.min(H * 0.25, L * 0.9 / n);
    pictos.forEach((p, i) => picto(c, p, L * 0.05 + s * (i + 0.5) * 1.05, H * 0.8, s * 0.92));
  }, { cadre: matiere("#b9c0c6", { metalness: 0.8, roughness: 0.3 }), ep: 0.3 });
  // Glissières aluminium haut et bas du porte-étiquette.
  for (const s of [-1, 1]) piece(g, matiere("#cfd5da", { metalness: 0.85, roughness: 0.25 }), (l + 1.2) * CM, 0.9 * CM, 0.9 * CM, 0, s * (h / 2 + 0.2) * CM, 0.5 * CM, 0.004);
  return g;
}

/** Détecteur d'oxygène mural : boîtier, afficheur 20,9 % O₂, voyants, flash et sirène. */
export function detecteurO2() {
  const g = new THREE.Group(), l = 14, h = 20, p = 6;
  piece(g, matiere("#eceeef", { roughness: 0.45 }), l * CM, h * CM, p * CM, 0, 0, p / 2 * CM, 0.06);
  const ecran = plaque(9, 4.5, "o2", (c, L, H) => {
    c.fillStyle = "#0f1a14"; c.fillRect(0, 0, L, H);
    c.fillStyle = "#7dffb0"; c.textAlign = "center"; c.textBaseline = "middle";
    c.font = `800 ${H * 0.55}px ${POLICE}`; c.fillText("20,9", L * 0.42, H * 0.52);
    c.font = `700 ${H * 0.24}px ${POLICE}`; c.fillText("% O₂", L * 0.82, H * 0.56);
  });
  ecran.position.set(0, 3 * CM, (p + 0.01) * CM); g.add(ecran);
  for (const [x, c] of [[-3, "#22c55e"], [0, "#f59e0b"], [3, "#ef4444"]]) {
    const v = new THREE.Mesh(new THREE.CircleGeometry(0.55 * CM, 20), new THREE.MeshBasicMaterial({ color: c, toneMapped: false }));
    v.position.set(x * CM, -2.5 * CM, (p + 0.25) * CM); g.add(v);
  }
  const flash = new THREE.Mesh(new THREE.CylinderGeometry(2.2 * CM, 2.6 * CM, 3 * CM, 24),
    new THREE.MeshPhysicalMaterial({ color: "#ff3b30", transparent: true, opacity: 0.8, roughness: 0.2, clearcoat: 1 }));
  flash.position.set(0, (h / 2 + 1.5) * CM, p / 2 * CM); g.add(flash);
  const texte = plaque(11, 2.4, "o2-titre", (c, L, H) => {
    c.fillStyle = "#1f2937"; c.textAlign = "center"; c.textBaseline = "middle"; c.font = `800 ${H * 0.5}px ${POLICE}`;
    c.fillText("DÉTECTEUR O₂", L / 2, H / 2);
  });
  texte.position.set(0, -6.5 * CM, (p + 0.01) * CM); g.add(texte);
  return g;
}

/** Thermo-hygromètre mural à affichage numérique. */
export function thermometre({ temperature = "21,4", humidite = "45" } = {}) {
  const g = new THREE.Group(), l = 11, h = 11, p = 2.4;
  piece(g, matiere("#f7f7f5", { roughness: 0.4 }), l * CM, h * CM, p * CM, 0, 0, p / 2 * CM, 0.08);
  const ecran = plaque(9, 8.4, `thermo|${temperature}|${humidite}`, (c, L, H) => {
    c.fillStyle = "#cfd8cf"; rectangleArrondi(c, 0, 0, L, H, 0.6); c.fill();
    c.fillStyle = "#1b231b"; c.textBaseline = "middle"; c.textAlign = "right";
    c.font = `700 ${H * 0.34}px ${POLICE}`; c.fillText(`${temperature}°`, L * 0.86, H * 0.32);
    c.font = `600 ${H * 0.22}px ${POLICE}`; c.fillText(`${humidite} %`, L * 0.86, H * 0.72);
    c.textAlign = "left"; c.font = `600 ${H * 0.1}px ${POLICE}`; c.fillText("TEMP", L * 0.06, H * 0.2); c.fillText("HR", L * 0.06, H * 0.62);
    c.fillRect(L * 0.04, H * 0.5, L * 0.92, H * 0.012);
  });
  ecran.position.z = (p + 0.01) * CM; g.add(ecran);
  return g;
}

// --- Aperçu : une porte de salle et sa signalétique -----------------------------------------------------

/** Pan de mur avec la signalétique d'une salle : étiquette de porte, panneaux, détecteur, thermomètre. */
export function murSignaletique() {
  const g = new THREE.Group();
  piece(g, matiere("#e9eae6", { roughness: 0.9 }), 190 * CM, 120 * CM, 4 * CM, 0, 60 * CM, -2 * CM, 0);
  const pose = (o, x, y) => { o.position.set(x * CM, y * CM, 0); g.add(o); return o; };
  pose(etiquettePorte(), -60, 72);
  pose(panneauDanger("bio", "RISQUE BIOLOGIQUE", ["Niveau de confinement 2"]), -14, 78);
  pose(panneauDanger("anoxie", "AZOTE LIQUIDE", ["Risque d'anoxie", "Ne pas entrer seul"]), 14, 78);
  pose(panneauDanger("froid", "BASSE TEMPÉRATURE", ["Brûlures par le froid"]), 42, 78);
  pose(detecteurO2(), 72, 72);
  pose(thermometre(), -60, 32);
  return g;
}

export const apercus = {
  "panneaux": () => murSignaletique(),
};
