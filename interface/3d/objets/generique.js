/* Objet générique : une forme simple, aux dimensions et à la couleur choisies, pour les objets que le
 * catalogue ne connaît pas. Largeur, profondeur et hauteur sont en cases, comme l'emprise de l'objet. */
import * as THREE from "../../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { toile } from "../outils.js";

export const FORMES_GENERIQUES = [["boite", "Boîte"], ["bac", "Bac ouvert"], ["pot", "Pot"], ["bouteille", "Bouteille"], ["instrument", "Instrument"]];

// Une case de plateau dans l'échelle des petits objets (1 unité = 20 mm) : 13 cm, moins un jeu.
const CASE = 5.9;
const HAUT = 4.6;

const plastique = (couleur, options = {}) => new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.45, clearcoat: 0.25, clearcoatRoughness: 0.5, ...options });
const nuance = (couleur, k) => `#${new THREE.Color(couleur).multiplyScalar(k).getHexString()}`;

function ajouter(groupe, geometrie, materiau, x = 0, y = 0, z = 0, nom = "") {
  const m = new THREE.Mesh(geometrie, materiau);
  m.position.set(x, y, z); m.name = nom;
  groupe.add(m);
  return m;
}

/** Étiquette blanche au nom de l'objet, qui réduit ses lettres pour qu'il tienne. */
function etiquetteNom(nom, l, h) {
  const L = 512, H = Math.max(64, Math.round(512 * h / l));
  const texture = toile(`generique|${nom}|${H}`, L, H, (g) => {
    g.fillStyle = "#fbfcfd"; g.fillRect(0, 0, L, H);
    g.fillStyle = "#20303c"; g.textAlign = "center"; g.textBaseline = "middle";
    let corps = Math.min(H * 0.6, 112);
    do { g.font = `700 ${corps}px system-ui, sans-serif`; corps -= 3; } while (corps > 16 && g.measureText(nom).width > L * 0.9);
    g.fillText(nom, L / 2, H / 2, L * 0.92);
  });
  return new THREE.MeshStandardMaterial({ map: texture, roughness: 0.7 });
}

/** Étiquette enroulée sur un flanc rond de rayon r. */
function etiquetteRonde(groupe, nom, r, y, h) {
  const angle = 1.5;
  const m = ajouter(groupe, new THREE.CylinderGeometry(r, r, h, 32, 1, true, -angle / 2, angle), etiquetteNom(nom, r * angle, h), 0, y, 0);
  return m;
}

export function objetGenerique({ forme = "boite", couleur = "#5b8fb9", largeur = 1, profondeur = 1, hauteur = 1 } = {}, nom = "") {
  const g = new THREE.Group();
  const L = largeur * CASE, P = profondeur * CASE, H = hauteur * HAUT;
  const corps = plastique(couleur), sombre = plastique(nuance(couleur, 0.62));
  const arrondi = Math.min(L, P, H) * 0.07;
  const titre = nom || "";
  if (forme === "bac") {
    const e = Math.min(L, P) * 0.045, dehors = new THREE.Shape(), l = L / 2, p = P / 2, r = Math.min(L, P) * 0.1;
    const contour = (s, a, b, c) => { s.moveTo(-a + c, -b); s.lineTo(a - c, -b); s.quadraticCurveTo(a, -b, a, -b + c); s.lineTo(a, b - c);
      s.quadraticCurveTo(a, b, a - c, b); s.lineTo(-a + c, b); s.quadraticCurveTo(-a, b, -a, b - c); s.lineTo(-a, -b + c); s.quadraticCurveTo(-a, -b, -a + c, -b); return s; };
    contour(dehors, l * 0.95, p * 0.95, r);
    const fond = new THREE.ExtrudeGeometry(dehors.clone(), { depth: e, bevelEnabled: false, curveSegments: 8 });
    dehors.holes.push(contour(new THREE.Path(), l * 0.95 - e, p * 0.95 - e, r * 0.8));
    const murs = new THREE.ExtrudeGeometry(dehors, { depth: H - e, bevelEnabled: false, curveSegments: 8 });
    const bord = contour(new THREE.Shape(), l, p, r); bord.holes.push(contour(new THREE.Path(), l * 0.95 - e, p * 0.95 - e, r * 0.8));
    const levre = new THREE.ExtrudeGeometry(bord, { depth: e, bevelEnabled: false, curveSegments: 8 });
    for (const x of [fond, murs, levre]) x.rotateX(-Math.PI / 2);
    ajouter(g, fond, sombre); ajouter(g, murs, corps); ajouter(g, levre, corps, 0, H - e, 0);
    if (titre) ajouter(g, new THREE.PlaneGeometry(L * 0.6, H * 0.4), etiquetteNom(titre, L * 0.6, H * 0.4), 0, H * 0.48, p * 0.95 + 0.02);
  } else if (forme === "pot") {
    const r = Math.min(L, P) / 2, hc = Math.min(H * 0.24, 1.5);
    ajouter(g, new THREE.LatheGeometry([[0, 0], [r * 0.86, 0], [r * 0.93, r * 0.07], [r * 0.93, H - hc]].map(([x, y]) => new THREE.Vector2(x, y)), 48),
      plastique("#f3f6f8"));
    const c = new THREE.LatheGeometry([[r * 0.93, 0], [r, 0.02], [r, hc * 0.88], [r * 0.95, hc], [0, hc]].map(([x, y]) => new THREE.Vector2(x, y)), 48);
    ajouter(g, c, corps, 0, H - hc, 0, "bouchon");
    if (titre) etiquetteRonde(g, titre, r * 0.945, (H - hc) * 0.52, (H - hc) * 0.5);
  } else if (forme === "bouteille") {
    const r = Math.min(L, P) / 2 * 0.92, ep = H * 0.62, col = r * 0.38, hc = H * 0.13;
    ajouter(g, new THREE.LatheGeometry([[0, 0], [r * 0.92, 0], [r, r * 0.09], [r, ep], [r * 0.93, ep + H * 0.07], [col, H - hc * 1.5], [col, H - hc * 0.3]]
      .map(([x, y]) => new THREE.Vector2(x, y)), 48), plastique("#eef3f6", { transparent: true, opacity: 0.86 }));
    ajouter(g, new THREE.LatheGeometry([[col * 1.05, 0], [col * 1.3, 0.02], [col * 1.3, hc * 0.9], [col * 1.18, hc], [0, hc]].map(([x, y]) => new THREE.Vector2(x, y)), 36),
      corps, 0, H - hc, 0, "bouchon");
    if (titre) etiquetteRonde(g, titre, r * 1.01, ep * 0.5, ep * 0.55);
  } else if (forme === "instrument") {
    const socle = new RoundedBoxGeometry(L, H * 0.9, P, 4, arrondi);
    ajouter(g, socle, plastique("#eef1f3"), 0, H * 0.45 + H * 0.05, 0);
    for (const x of [-1, 1]) for (const z of [-1, 1])
      ajouter(g, new THREE.CylinderGeometry(arrondi * 0.9, arrondi * 0.9, H * 0.06, 16), sombre, x * L * 0.4, H * 0.03, z * P * 0.4);
    ajouter(g, new RoundedBoxGeometry(L * 0.94, H * 0.34, 0.12, 3, 0.05), corps, 0, H * 0.72, P / 2);
    ajouter(g, new THREE.PlaneGeometry(L * 0.34, H * 0.2), new THREE.MeshStandardMaterial({ color: "#0d2a33", emissive: "#2fd0b5", emissiveIntensity: 0.35, roughness: 0.2 }), -L * 0.24, H * 0.72, P / 2 + 0.07);
    for (const x of [0.12, 0.24, 0.36]) {
      const b = ajouter(g, new THREE.CylinderGeometry(H * 0.035, H * 0.035, 0.1, 20), plastique("#ffffff"), x * L, H * 0.72, P / 2 + 0.09);
      b.rotation.x = Math.PI / 2;
    }
    if (titre) ajouter(g, new THREE.PlaneGeometry(L * 0.7, H * 0.2), etiquetteNom(titre, L * 0.7, H * 0.2), 0, H * 0.32, P / 2 + 0.02);
  } else {
    // Boîte à couvercle emboîtant : le couvercle déborde d'un rien et se soulève au survol.
    const hc = Math.min(H * 0.28, 1.6);
    ajouter(g, new RoundedBoxGeometry(L * 0.96, H - hc * 0.5, P * 0.96, 4, arrondi), corps, 0, (H - hc * 0.5) / 2, 0);
    ajouter(g, new RoundedBoxGeometry(L, hc, P, 4, Math.min(arrondi, hc * 0.35)), sombre, 0, H - hc / 2, 0, "couvercle");
    if (titre) { const h = (H - hc) * 0.6; ajouter(g, new THREE.PlaneGeometry(L * 0.66, h), etiquetteNom(titre, L * 0.66, h), 0, (H - hc) * 0.5, P * 0.48 + 0.02); }
  }
  return g;
}

export const apercus = {
  "objet-generique": () => {
    const g = new THREE.Group();
    ["#5b8fb9", "#2f9e8f", "#d08a2e", "#a4508b", "#4a67c0"].forEach((couleur, i) => {
      const o = objetGenerique({ forme: FORMES_GENERIQUES[i][0], couleur }, FORMES_GENERIQUES[i][1]);
      o.position.x = (i - 2) * CASE * 1.3;
      g.add(o);
    });
    return g;
  },
};
