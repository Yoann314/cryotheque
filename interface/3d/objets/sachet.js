/* Sac ou sachet plastique à fermeture zip, posé à plat.
 *
 * Rien n'est dessiné dedans : c'est un aperçu, le contenu se lit dans le tableau à droite.
 * Le sac est une surface bombée (deux faces), transparente et brillante, avec ses soudures,
 * sa fermeture zip et un pavé blanc où l'on écrit au feutre.
 */
import * as THREE from "../../lib/three.module.min.js";
import { BOITE } from "../dimensions.js";
import { rectangleArrondi, toile } from "../outils.js";

const POLICE = "ui-rounded, 'SF Pro Rounded', 'Avenir Next', system-ui, sans-serif";
const FEUTRE = "'Marker Felt', 'Chalkboard SE', 'Comic Sans MS', " + POLICE;

/**
 * Une face du sac dans le plan XY (x de 0 à l, y de 0 à p, le haut en y = p), bombée vers +z.
 * Bords soudés à plat, zip à `zip` du haut, petits plis pour l'aspect « vrai plastique ».
 */
function faceSac(l, p, epaisseur, { soudure = 0.3, zip = 1.1, segments = [44, 56] } = {}) {
  const geo = new THREE.PlaneGeometry(l, p, segments[0], segments[1]);
  geo.translate(l / 2, p / 2, 0);
  const pos = geo.attributes.position;
  const haut = p - zip;
  const cloche = (t) => (t <= 0 || t >= 1 ? 0 : Math.pow(Math.sin(Math.PI * t), 0.55));
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i);
    const fx = cloche((x - soudure) / (l - 2 * soudure));
    const fy = cloche((y - soudure) / (haut - soudure));
    const f = fx * fy;
    // Plis : grandes ondulations, froissures plus serrées et deux plis francs en biais.
    const echelle = Math.min(1, epaisseur / 0.5);
    const plis = 0.16 * Math.sin(x * 1.3 + y * 0.7) * Math.sin(y * 1.1 - x * 0.35)
               + 0.07 * Math.sin(x * 3.7 - y * 2.9) * Math.cos(x * 1.9 + y * 2.3)
               - 0.12 * Math.exp(-Math.pow((x * 0.8 - y * 0.55 + 1.2) * 2.2, 2))
               - 0.09 * Math.exp(-Math.pow((x * 0.5 + y * 0.7 - 7.5) * 2.6, 2));
    let z = epaisseur * f + plis * echelle * Math.sqrt(f);
    // Au-dessus du zip : bande soudée, à peine ondulée.
    if (y > haut) z = 0.015 * Math.sin(x * 3.1);
    pos.setZ(i, z);
  }
  geo.computeVertexNormals();
  return geo;
}

function textureMarquage(b, l, p, zip) {
  const W = 512, H = Math.round(W * p / l);
  const titre = b.contenu || "", sous = b.adresse || "";
  return toile(`sachet|${titre}|${sous}|${W}x${H}`, W, H, (g) => {
    g.clearRect(0, 0, W, H);
    // Soudures givrées sur les bords et bande soudée au-dessus du zip.
    const s = Math.max(6, W * 0.035), z0 = H * (zip / p);
    g.fillStyle = "rgba(255,255,255,0.55)";
    g.fillRect(0, 0, s, H); g.fillRect(W - s, 0, s, H); g.fillRect(0, H - s, W, s);
    g.fillRect(0, 0, W, z0 * 0.62);
    g.fillStyle = "rgba(255,255,255,0.8)";
    for (const x0 of [s * 0.35, W - s * 0.65]) g.fillRect(x0, 0, s * 0.3, H);
    g.fillRect(0, H - s * 0.65, W, s * 0.3);
    // Reflets en biais, comme la lumière sur un film plastique.
    for (const [x0, largeur, force] of [[-0.05, 0.18, 0.4], [0.28, 0.07, 0.3], [0.45, 0.12, 0.22]]) {
      g.save(); g.translate(W * x0, 0); g.transform(1, 0, 0.42, 1, 0, 0);
      const d = g.createLinearGradient(0, 0, W * largeur, 0);
      d.addColorStop(0, "rgba(255,255,255,0)"); d.addColorStop(0.5, `rgba(255,255,255,${force})`);
      d.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = d; g.fillRect(0, 0, W * largeur, H); g.restore();
    }
    // Pavé blanc « à écrire au feutre », en bas à gauche, comme sur un vrai sachet zip.
    const x = W * 0.09, y = H * 0.4, lp = W * 0.8, hp = H * 0.4;
    rectangleArrondi(g, x, y, lp, hp, 14);
    g.fillStyle = "rgba(255,255,255,0.93)"; g.fill();
    g.strokeStyle = "rgba(148,163,184,0.55)"; g.lineWidth = 1.2;
    for (let j = 1; j < 4; j++) {
      g.beginPath(); g.moveTo(x + 14, y + hp * j / 4); g.lineTo(x + lp - 14, y + hp * j / 4); g.stroke();
    }
    g.fillStyle = "#1e3a8a"; g.textAlign = "left"; g.textBaseline = "middle";
    let taille = Math.round(hp * 0.36);
    g.font = `700 ${taille}px ${FEUTRE}`;
    while (g.measureText(titre).width > lp - 34 && taille > 14) { taille -= 1; g.font = `700 ${taille}px ${FEUTRE}`; }
    g.save(); g.translate(x + 18, y + hp * 0.4); g.rotate(-0.03);
    g.fillText(titre, 0, 0, lp - 34); g.restore();
    if (sous) {
      g.fillStyle = "#475569"; g.font = `700 ${Math.round(hp * 0.14)}px ${POLICE}`;
      g.fillText(sous, x + 18, y + hp * 0.78, lp - 34);
    }
    // Petit pictogramme imprimé près du zip.
    g.fillStyle = "rgba(71,85,105,0.55)"; g.font = `800 ${Math.round(H * 0.028)}px ${POLICE}`;
    g.textAlign = "right";
    g.fillText("ZIP ▸ ◂", W * 0.93, H * (zip / p) + H * 0.045);
  });
}

/** Sac complet, posé à plat : x de 0 à l, z de -p à 0 (le zip au fond), bombé vers le haut. */
function sac(b, l, p, epaisseur, { transparent = true } = {}) {
  const zip = Math.min(1.1, p * 0.12), soudure = Math.min(0.3, l * 0.04);
  const forme = faceSac(l, p, epaisseur, { soudure, zip });
  const plastique = transparent
    ? new THREE.MeshPhysicalMaterial({ color: "#f4f9fc", roughness: 0.12, metalness: 0, clearcoat: 1,
        clearcoatRoughness: 0.06, sheen: 0.6, sheenColor: "#ffffff", envMapIntensity: 1.8,
        transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false })
    : new THREE.MeshStandardMaterial({ color: "#e9eff3", roughness: 0.32, side: THREE.DoubleSide });
  const marquage = new THREE.MeshStandardMaterial({ map: textureMarquage(b, l, p, zip), transparent: true,
    roughness: 0.5, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2,
    // Dans un tiroir, la scène rend l'objet opaque : on découpe le marquage au lieu de le mélanger.
    alphaTest: transparent ? 0 : 0.5 });
  const g = new THREE.Group();
  const dessus = new THREE.Mesh(forme, plastique);
  const dessous = new THREE.Mesh(forme, plastique);
  dessous.scale.z = -1;
  const ecrit = new THREE.Mesh(forme, marquage);
  ecrit.position.z = 0.004;
  ecrit.renderOrder = 3;
  dessus.renderOrder = dessous.renderOrder = 2;
  g.add(dessus, dessous, ecrit);
  // Fermeture zip : deux rails, l'un de la couleur de la boîte.
  const couleur = b.couleur || "#2563eb";
  // Rails à l'échelle du sac : fins sur le petit sachet du tiroir.
  const k = Math.min(1, p / 11.5);
  for (const [dy, teinte, rayon] of [[0, couleur, 0.085 * k], [0.22 * k, couleur, 0.07 * k], [0.11 * k, "#f8fafc", 0.05 * k]]) {
    const rail = new THREE.Mesh(new THREE.CylinderGeometry(rayon, rayon, l - 2 * soudure, 10),
      new THREE.MeshStandardMaterial({ color: teinte, roughness: 0.35, transparent: transparent, opacity: transparent ? 0.85 : 1 }));
    rail.rotation.z = Math.PI / 2;
    rail.position.set(l / 2, p - zip + dy, 0.03 * k);
    g.add(rail);
  }
  // Soudures : un liseré plus mat tout autour.
  const contour = new THREE.Shape();
  contour.moveTo(0, 0); contour.lineTo(l, 0); contour.lineTo(l, p); contour.lineTo(0, p); contour.closePath();
  const bord = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(contour.getPoints()),
    new THREE.LineBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.7 }));
  bord.raycast = () => {};
  g.add(bord);
  // À plat : le haut du sac part vers le fond.
  g.rotation.x = -Math.PI / 2;
  g.position.y = epaisseur + 0.02;
  for (const o of [dessus, dessous]) o.castShadow = true;
  return { g, plastique, marquage };
}

/** Sachet ouvert (vue d'une boîte) : même interface que fabriquerBoiteOuverte, sans positions. */
export function fabriquerSachet(b) {
  const L = 9, P = 11.5, hauteur = 0.7;
  const groupe = new THREE.Group();
  groupe.position.set(-L / 2, 0, P / 2);
  const { g } = sac(b, L, P, 0.62);
  g.position.z = 0;
  groupe.add(g);
  const plan = { cellule: 1, colonnes: 1, lignes: 1, libre: true, sachet: true, positions: [] };
  // Pas de couvercle : un groupe vide garde l'animation d'ouverture sans effet.
  const charniere = new THREE.Group();
  groupe.add(charniere);
  return { plan, groupe, charniere, couvercle: null, positions: [], L, P, hauteur, texturePlan: null, reperes: null };
}

/** Sachet fermé dans un tiroir : à plat, givré, avec son marquage. */
export function construireSachetFerme(b) {
  const l = BOITE.l * 0.92, p = BOITE.p * 0.95;
  const { g, plastique, marquage } = sac(b, l, p, 0.05, { transparent: false });
  // Le tiroir anime et colore l'objet principal : un volume invisible qui porte les matières.
  // Le tiroir place l'objet comme une boîte (par son centre) : le sac est posé au fond.
  const corps = new THREE.BoxGeometry(BOITE.l, 0.14, BOITE.p);
  corps.translate(0, -BOITE.h / 2 + 0.07, 0);
  corps.clearGroups();
  corps.addGroup(0, corps.index.count, 0);
  const m = new THREE.Mesh(corps, [new THREE.MeshBasicMaterial({ visible: false }), plastique, marquage]);
  g.position.set(-l / 2, -BOITE.h / 2 + 0.05 + 0.02, p / 2);
  m.add(g);
  m.userData.couleur = b.couleur || "#e9eff3";
  return m;
}
