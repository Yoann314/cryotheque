/* Collecteur DASRI : modèle 3D (corbeille de la vue 3D, galerie) et dessin vectoriel de secours.
 *
 * construireDasri() rend un bac jaune à pédale, couvercle rouge à charnière arrière, poignées
 * moulées, nervures, marquage « DASRI » avec le pictogramme de risque biologique.
 * ouvrir(t) entrouvre le couvercle et enfonce la pédale (t de 0 à 1).
 */
import * as THREE from "../../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { dire } from "../outils.js";

const L = 2.0, P = 1.66, H = 2.24, BAS = -1.12;      // corps, bas du corps en y = BAS
const RETRAIT = 0.88;                                 // largeur du fond / largeur du haut

function contourArrondi(l, p, r) {
  const s = new THREE.Shape(), x = -l / 2, y = -p / 2;
  s.moveTo(x + r, y); s.lineTo(x + l - r, y); s.quadraticCurveTo(x + l, y, x + l, y + r);
  s.lineTo(x + l, y + p - r); s.quadraticCurveTo(x + l, y + p, x + l - r, y + p);
  s.lineTo(x + r, y + p); s.quadraticCurveTo(x, y + p, x, y + p - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
  return s;
}

/** Pavé arrondi extrudé verticalement, de y0 à y0 + h, rétréci vers le bas (évasé vers le haut). */
function cuveEvasee(l, p, r, h, y0, retrait = 1, biseau = 0.04) {
  const g = new THREE.ExtrudeGeometry(contourArrondi(l, p, r), {
    depth: h - 2 * biseau, bevelEnabled: true, bevelThickness: biseau, bevelSize: biseau,
    bevelSegments: 3, curveSegments: 10, steps: 6 });
  g.rotateX(-Math.PI / 2);
  g.translate(0, y0 + biseau, 0);
  if (retrait !== 1) {
    const pos = g.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const k = retrait + (1 - retrait) * Math.min(1, Math.max(0, (pos.getY(i) - y0) / h));
      pos.setX(i, pos.getX(i) * k); pos.setZ(i, pos.getZ(i) * k);
    }
  }
  g.computeVertexNormals();
  return g;
}

function textureMarquage() {
  const c = document.createElement("canvas"); c.width = 512; c.height = 600;
  const g = c.getContext("2d"), encre = "#1b1f27";
  g.fillStyle = g.strokeStyle = encre;
  // Limite de remplissage.
  g.lineWidth = 9; g.setLineDash([30, 18]); g.beginPath(); g.moveTo(10, 16); g.lineTo(502, 16); g.stroke(); g.setLineDash([]);
  g.font = "800 26px Arial, Helvetica, sans-serif"; g.textAlign = "center";
  g.fillText(dire("LIMITE DE REMPLISSAGE"), 256, 58, 470);
  // Pictogramme de risque biologique.
  g.save(); g.translate(256, 250); g.scale(7.2, 7.2);
  g.lineWidth = 2.4; g.beginPath(); g.arc(0, 0, 9.4, 0, 2 * Math.PI); g.stroke();
  const croissant = new Path2D("M-1.6 -21A11.1 11.1 0 1 0 1.6 -21L1.6 -19.7A7.6 7.6 0 1 1-1.6 -19.7Z");
  for (let i = 0; i < 3; i++) { g.fill(croissant); g.rotate(2 * Math.PI / 3); }
  g.globalCompositeOperation = "destination-out"; g.beginPath(); g.arc(0, 0, 2.2, 0, 2 * Math.PI); g.fill();
  g.restore();
  g.font = "900 118px Arial Black, Arial, Helvetica, sans-serif"; g.fillText("DASRI", 256, 520, 480);
  g.font = "700 25px Arial, Helvetica, sans-serif";
  g.fillText(dire("Déchets d'activités de soins"), 256, 556, 490);
  g.fillText(dire("à risques infectieux"), 256, 586, 490);
  const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
  return map;
}

/** Collecteur DASRI en 3D. Retourne { groupe, ouvrir(t) }. */
export function construireDasri() {
  const plastique = (color, rugosite = 0.42) => new THREE.MeshStandardMaterial({ color, roughness: rugosite, metalness: 0 });
  const jaune = plastique("#ffb700", 0.36), jauneFonce = plastique("#e8920a", 0.45);
  const rouge = plastique("#d92a17", 0.34), rougeFonce = plastique("#9c1d14", 0.5);
  const noir = plastique("#20262e", 0.6), gris = plastique("#7b8791", 0.5);
  const groupe = new THREE.Group();
  const ajouter = (geo, mat, x = 0, y = 0, z = 0, parent = groupe) => {
    const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; parent.add(m); return m;
  };

  // Socle noir et pédale.
  ajouter(cuveEvasee(L * RETRAIT + 0.06, P * RETRAIT + 0.06, 0.16, 0.22, BAS - 0.2, 1, 0.05), noir);
  const pedale = new THREE.Group(); pedale.position.set(0, BAS - 0.08, P * RETRAIT / 2 + 0.02); groupe.add(pedale);
  ajouter(new RoundedBoxGeometry(0.82, 0.1, 0.42, 2, 0.04), noir, 0, 0, 0.2, pedale);
  for (const z of [0.08, 0.2, 0.32]) ajouter(new RoundedBoxGeometry(0.66, 0.025, 0.04, 1, 0.01), gris, 0, 0.06, z, pedale);

  // Corps évasé, nervures verticales sur les côtés, poignées moulées.
  ajouter(cuveEvasee(L, P, 0.2, H, BAS, RETRAIT), jaune);
  for (const cote of [-1, 1]) {
    for (const dz of [-0.42, 0, 0.42]) {
      const n = ajouter(new RoundedBoxGeometry(0.06, H * 0.62, 0.07, 2, 0.025), jauneFonce);
      const y = BAS + H * 0.42, k = RETRAIT + (1 - RETRAIT) * 0.42;
      n.position.set(cote * (L / 2 * k + 0.012), y, dz * k);
      n.rotation.z = cote * Math.atan((1 - RETRAIT) * L / 2 / H);
    }
    const prise = ajouter(new RoundedBoxGeometry(0.08, 0.13, 0.62, 3, 0.05), noir);
    prise.position.set(cote * (L / 2 * 0.985 + 0.01), BAS + H * 0.86, 0);
  }

  // Collerette du haut, puis bord d'ouverture sombre.
  const haut = BAS + H;
  ajouter(cuveEvasee(L + 0.12, P + 0.12, 0.24, 0.17, haut - 0.12, 1, 0.05), jauneFonce);
  ajouter(cuveEvasee(L - 0.16, P - 0.16, 0.14, 0.03, haut + 0.04, 1, 0.01), noir);

  // Couvercle rouge, articulé à l'arrière.
  const charniere = new THREE.Group(); charniere.position.set(0, haut + 0.05, -(P + 0.12) / 2); groupe.add(charniere);
  const couvercle = new THREE.Group(); couvercle.position.set(0, 0, (P + 0.12) / 2); charniere.add(couvercle);
  ajouter(cuveEvasee(L + 0.18, P + 0.18, 0.26, 0.14, 0, 1, 0.05), rougeFonce, 0, 0, 0, couvercle);
  ajouter(cuveEvasee(L + 0.08, P + 0.08, 0.22, 0.12, 0.1, 0.97, 0.05), rouge, 0, 0, 0, couvercle);
  // Dessus légèrement bombé avec une zone de dépôt en creux.
  const dome = ajouter(new THREE.SphereGeometry(1, 40, 16, 0, Math.PI * 2, 0, Math.PI / 2), rouge, 0, 0.2, 0, couvercle);
  dome.scale.set((L + 0.0) / 2 * 0.96, 0.1, (P + 0.0) / 2 * 0.96);
  ajouter(new RoundedBoxGeometry(1.2, 0.04, 0.62, 2, 0.02), rougeFonce, 0, 0.29, 0.12, couvercle);
  // Prise avant du couvercle.
  ajouter(new RoundedBoxGeometry(0.7, 0.09, 0.14, 2, 0.04), rouge, 0, 0.08, (P + 0.18) / 2 + 0.03, couvercle);
  // Charnières.
  for (const x of [-0.6, 0.6]) {
    const c = ajouter(new THREE.CylinderGeometry(0.07, 0.07, 0.3, 16), rougeFonce, x, 0.05, -0.02, charniere);
    c.rotation.z = Math.PI / 2;
  }

  // Marquage sur la face avant, incliné comme elle.
  // Le biseau de 0,04 déborde de la face : on se pose dessus.
  const k = RETRAIT + (1 - RETRAIT) * 0.45, avant = P / 2 + 0.04, pente = Math.atan((1 - RETRAIT) * avant / H);
  const marquage = new THREE.Mesh(new THREE.PlaneGeometry(1.36, 1.6),
    new THREE.MeshStandardMaterial({ map: textureMarquage(), transparent: true, roughness: 0.6, polygonOffset: true, polygonOffsetFactor: -2 }));
  marquage.position.set(0, BAS + H * 0.45, avant * k + 0.008);
  marquage.rotation.x = pente;
  groupe.add(marquage);

  const ouvrir = (t) => {
    charniere.rotation.x = -1.2 * t;
    pedale.rotation.x = 0.2 * t;
    pedale.position.y = BAS - 0.08 - 0.07 * t;
  };
  return { groupe, ouvrir };
}

// Icône vectorielle locale, sans police d'icônes ni texture WebGL.
export function dessinDasri(ouvert=false){
  // Projection de trois quarts. La charnière et la pédale changent ensemble
  // quand un objet éligible survole la zone de dépôt.
  return `<svg xmlns="http://www.w3.org/2000/svg" width="104" height="128" viewBox="0 0 104 128" role="img" aria-label="${dire("Collecteur DASRI")}">
  <defs>
    <linearGradient id="bac" x2="1" y2=".06">
      <stop stop-color="#eaa71b"/><stop offset=".09" stop-color="#ffe478"/><stop offset=".3" stop-color="#ffdc56"/>
      <stop offset=".85" stop-color="#ffcc25"/><stop offset="1" stop-color="#e6a315"/>
    </linearGradient>
    <linearGradient id="cote" x2=".8" y2=".4"><stop stop-color="#efa821"/><stop offset="1" stop-color="#cb7e10"/></linearGradient>
    <linearGradient id="lid" x2="0" y2="1"><stop stop-color="#ff7760"/><stop offset="1" stop-color="#ed3924"/></linearGradient>
    <linearGradient id="face" x2="0" y2="1"><stop stop-color="#ffd535"/><stop offset="1" stop-color="#ffa51a"/></linearGradient>
    <linearGradient id="pied" x2="0" y2="1"><stop stop-color="#57616a"/><stop offset="1" stop-color="#252c33"/></linearGradient>
  </defs>
  <ellipse cx="52" cy="116" rx="39" ry="7" fill="#192d3b" opacity=".14"/>
  <g stroke-linejoin="round" stroke-linecap="round">
    <path d="M25 106 86 103 85 111 70 118 25 117Z" fill="#2c343b" stroke="#181e26" stroke-width="1.6"/>
    <path d="M65 36 94 27 88 103Q88 108 83 110L68 116 61 111Z" fill="url(#cote)" stroke="#885218" stroke-width="1.7"/>
    <path d="M14 36 74 40 70 110Q70 116 63 116L27 114Q21 114 20 109Z" fill="url(#bac)" stroke="#986218" stroke-width="1.7"/>
    <path d="m18 44 54 3 19-9" fill="none" stroke="#bb7915" stroke-width="3"/>
    <path d="M22 49 26 104M71 48 68 105" fill="none" stroke="#fff4b4" stroke-width="1.8" opacity=".78"/>
    <path d="M83 47 80 99M88 43 85 96" fill="none" stroke="#a46318" stroke-width="2.4" opacity=".66"/>
    <path d="M82 46 79 98M87 44 84 96" fill="none" stroke="#ffce56" stroke-width="1.6"/>
    <path d="M12 32 30 23 95 26 95 35 75 45 12 41Z" fill="url(#face)" stroke="#935222" stroke-width="1.8"/>
    <path d="M17 33 32 26 90 28 73 38Z" fill="#562b20"/>
    <path d="M26 26 26 21 41 21 41 26M73 27 74 22 89 22 89 28" fill="#7a3025" stroke="#5d2f25" stroke-width="1.6"/>
    ${ouvert?`<path d="M29 25 19 8Q18 4 24 4L82 6Q87 6 88 10L94 28Z" fill="url(#lid)" stroke="#8a261b" stroke-width="2"/>
    <path d="M34 22 28 9 81 11 86 24Z" fill="#bc291c" stroke="#ec6254" stroke-width="2"/>
    <path d="M31 114 58 115 56 122 24 121Z" fill="url(#pied)" stroke="#20252c" stroke-width="2"/>`:
    `<path d="M8 32 74 35 97 25 97 35Q97 37 94 38L76 46 11 42Q8 42 8 39Z" fill="#be2d21" stroke="#7d291d" stroke-width="1.9"/>
    <path d="M9 31 26 22Q29 20 34 20L92 23Q97 23 97 27L76 38 9 34Z" fill="url(#lid)" stroke="#942a1c" stroke-width="1.9"/>
    <path d="M21 31 32 25 85 27 73 33Z" fill="#f3513a" stroke="#ff9d83" stroke-width="1.4"/>
    <path d="M74 39 74 44M14 37 69 40" stroke="#ff765a" stroke-width="1.5"/>
    <path d="M34 38 51 39 50 45 35 44Z" fill="#922920"/>
    <path d="M32 107 56 108 61 116 57 121 24 120 23 116Z" fill="url(#pied)" stroke="#20252c" stroke-width="2"/>
    <path d="M31 111 55 112M28 115 57 116" stroke="#8e999c" stroke-width="1.8"/>`}
    <path d="M22 52 69 54" stroke="#64451c" stroke-width="1.7" stroke-dasharray="4 3"/>
    <g transform="translate(46 75) rotate(2) scale(.93)" fill="#161c22">
      <circle r="9.4" stroke="#161c22" stroke-width="2.4" fill="none"/>
      <path id="croissant" d="M-1.6 -21A11.1 11.1 0 1 0 1.6 -21L1.6 -19.7A7.6 7.6 0 1 1-1.6 -19.7Z"/>
      <use href="#croissant" transform="rotate(120)"/><use href="#croissant" transform="rotate(240)"/>
      <circle r="2.2" fill="#ffda50"/>
    </g>
    <text x="45" y="103" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="12.4" text-anchor="middle" fill="#1c252b" letter-spacing=".6">DASRI</text>
  </g></svg>`;
}
