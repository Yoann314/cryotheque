/* Meubles et équipements de la salle, inspirés des modèles courants des grandes marques, sans logo :
 *  - étagère sur pieds en fil chromé (poteaux rainurés, plateaux grillagés) et étagère murale sur
 *    crémaillères ;
 *  - paillasse : plan de travail sur piétement en C, rehausse technique (prises) et étagère à réactifs,
 *    sans tiroirs ;
 *  - placard à rideaux : deux rideaux de lamelles souples qui s'escamotent le long des flancs, à
 *    l'intérieur du placard ;
 *  - armoire de sécurité ventilée (liquides inflammables, ou acides et bases) ;
 *  - incubateur à CO₂ : porte extérieure à écran, porte intérieure vitrée, cuve inox, étagères
 *    perforées, bac d'eau ; superposable sur un support à roulettes ;
 *  - rack « étagère » à boîtes empilées, sans tiroirs, à accès latéral.
 *
 * Échelle : celle des appareils, 1 unité = 13 cm (UNITE_CM) ; cotes des meubles en centimètres.
 * Les petits objets (flacons, flasques…) sont dessinés à 1 unité = 20 mm et réduits d'autant (S).
 */
import * as THREE from "../../lib/three.module.min.js";
import { BOITE, LARGEUR_RACK, PAS_PLACE, UNITE_CM } from "../dimensions.js";
import { direTerme, etiquette, matiere, piece, rectangleArrondi, toileTraduite as toile } from "../outils.js";
import { anneau, texturePerforee } from "./congelateur.js";
import { construireBoite, hauteurBoiteFermee } from "./boite.js";
import { inox } from "./rack.js";
import { bidon, bouteilleVerre, cartonKit, flaconAmbre, flaconCarre, erlenmeyer } from "./flacons.js";
import { flasque, pilePetri, plaqueCulture } from "./culture.js";
import { losangeSGH } from "./panneaux.js";

const CM = 1 / UNITE_CM, S = 2 / UNITE_CM;
const POLICE = "system-ui, -apple-system, 'Helvetica Neue', sans-serif";
const chrome = () => matiere("#dfe4e8", { metalness: 0.95, roughness: 0.18 });
const acierInox = () => matiere("#d5dbdf", { metalness: 0.85, roughness: 0.27 });
const laqueBlanche = () => new THREE.MeshPhysicalMaterial({ color: "#f3f4f2", roughness: 0.3, clearcoat: 0.6, clearcoatRoughness: 0.25 });
/** Pièce en centimètres : l × h × p, centrée en (x, y, z). */
const bloc = (parent, mat, l, h, p, x, y, z, r = 0.3) => piece(parent, mat, l * CM, h * CM, p * CM, x * CM, y * CM, z * CM, r * CM);

/** Tiges cylindriques (fil, tubes) en une seule instance : segments [[x1,y1,z1],[x2,y2,z2]] en cm. */
function tiges(parent, mat, segments, rayon, cotes = 8) {
  const lot = new THREE.InstancedMesh(new THREE.CylinderGeometry(1, 1, 1, cotes), mat, segments.length);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), haut = new THREE.Vector3(0, 1, 0);
  segments.forEach(([a, b], i) => {
    const va = new THREE.Vector3(...a).multiplyScalar(CM), vb = new THREE.Vector3(...b).multiplyScalar(CM);
    const dir = vb.clone().sub(va), l = dir.length();
    q.setFromUnitVectors(haut, dir.normalize());
    m4.compose(va.add(vb).multiplyScalar(0.5), q, new THREE.Vector3(rayon * CM, l, rayon * CM));
    lot.setMatrixAt(i, m4);
  });
  lot.castShadow = true;
  parent.add(lot);
  return lot;
}

/** Pose un objet (réduit à l'échelle ech) centré en (x, z), le dessous à y (unités de scène). */
function poser(parent, o, x, y, z, rotY = 0, ech = S) {
  o.scale.multiplyScalar(ech); o.rotation.y = rotY; o.updateMatrixWorld(true);
  const b = new THREE.Box3().setFromObject(o);
  o.position.set(x - (b.min.x + b.max.x) / 2, y - b.min.y, z - (b.min.z + b.max.z) / 2);
  parent.add(o);
  return o;
}
/** Range des objets de gauche à droite sur une tablette (cm), tant qu'il reste de la place. */
function ranger(parent, fabriques, x0, x1, y, z, ecart = 1.5) {
  let x = x0;
  for (const f of fabriques) {
    const [o, ech = S, rot = 0] = f();
    o.scale.multiplyScalar(ech); o.rotation.y = rot; o.updateMatrixWorld(true);
    const b = new THREE.Box3().setFromObject(o), l = (b.max.x - b.min.x) / CM;
    if (x + l > x1) break;
    o.scale.multiplyScalar(1 / ech);
    poser(parent, o, (x + l / 2) * CM, y * CM, z * CM, rot, ech);
    x += l + ecart;
  }
}

// --- Petits rangements ----------------------------------------------------------------------------------

/** Classeur à levier, dos large avec étiquette et trou de préhension (cm). */
export function classeur(couleur = "#2563eb", texte = "Protocoles") {
  const g = new THREE.Group(), l = 7.5, h = 31.5, p = 28.5;
  bloc(g, matiere(couleur, { roughness: 0.55 }), l, h, p, 0, h / 2, 0, 0.4);
  const tex = toile(`classeur|${texte}|${couleur}`, 80, 320, (c) => {
    c.fillStyle = "#fbfaf6"; rectangleArrondi(c, 10, 30, 60, 170, 6); c.fill();
    c.save(); c.translate(40, 115); c.rotate(-Math.PI / 2); c.fillStyle = "#1f2937";
    c.font = `700 26px ${POLICE}`; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(texte, 0, 0, 160); c.restore();
    c.fillStyle = "#1f2937"; c.beginPath(); c.arc(40, 262, 16, 0, Math.PI * 2); c.fill();
  });
  const dos = new THREE.Mesh(new THREE.PlaneGeometry(l * 0.9 * CM, h * 0.95 * CM), new THREE.MeshStandardMaterial({ map: tex, transparent: true, roughness: 0.6 }));
  dos.position.set(0, h / 2 * CM, (p / 2 + 0.05) * CM); g.add(dos);
  return g;
}
/** Carton d'expédition kraft, adhésif sur le dessus et étiquette en façade (cm). */
function carton(l = 30, h = 22, p = 25, texte = "Consommables") {
  const g = new THREE.Group();
  bloc(g, matiere("#b98a57", { roughness: 0.9 }), l, h, p, 0, h / 2, 0, 0.3);
  bloc(g, matiere("#cfa874", { roughness: 0.5 }), 5, 0.1, p + 0.2, 0, h + 0.05, 0, 0);
  const tex = etiquette([direTerme(texte), direTerme("Lot 24-118")], { largeur: 240, hauteur: 110, taille: 34 });
  const e = new THREE.Mesh(new THREE.PlaneGeometry(l * 0.5 * CM, l * 0.23 * CM), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.7 }));
  e.position.set(0, h * 0.55 * CM, (p / 2 + 0.05) * CM); g.add(e);
  return g;
}
const fab = {
  kitARN: () => [cartonKit({ titre: "Kit d'extraction d'ARN", sous: "Colonnes de silice", couleur: "#1f6f8b", reactions: "50 extractions" }), S, -Math.PI / 2],
  kitElisa: () => [cartonKit({ l: 150, h: 55, p: 110, titre: "Kit ELISA IL-6", sous: "Plaque 96 puits", couleur: "#2e8a4f" }), S],
  pbs: () => [bouteilleVerre(500, { remplissage: 0.75, texte: "PBS 10×" })],
  tris: () => [bouteilleVerre(1000, { remplissage: 0.4, texte: "Tris 1 M" })],
  eau: () => [bouteilleVerre(250, { remplissage: 0.6, texte: "H₂O" })],
  dmem: () => [flaconCarre({ format: "trapu", etiquette: { titre: "DMEM", teinte: "#dc2626", lignes: ["4,5 g/L glucose"], details: ["500 mL"] } })],
  erlen: () => [erlenmeyer(500, { remplissage: 0.3 })],
  ambre: () => [flaconAmbre({ titre: "DTT", sous: "1 M" })],
  ethanol: () => [bidon(5, { titre: "Éthanol absolu", teinte: "#dc2626", lignes: ["99,9 % · 5 L"], details: ["DANGER"], pictos: ["flamme"] })],
  iso: () => [bidon(2.5, { titre: "Isopropanol", teinte: "#dc2626", lignes: ["2,5 L"], details: ["DANGER"], pictos: ["flamme", "exclamation"] })],
  hcl: () => [bidon(2.5, { titre: "Acide chlorhydrique 37 %", teinte: "#7c3aed", lignes: ["2,5 L"], details: ["DANGER"], pictos: ["corrosion"] })],
  soude: () => [bidon(2.5, { titre: "Soude 10 M", teinte: "#0f766e", lignes: ["2,5 L"], details: ["DANGER"], pictos: ["corrosion"] })],
  classeur: (c, t) => () => [classeur(c, t), 1],
  carton: (l, h, p, t) => () => [carton(l, h, p, t), 1],
};

// --- Étagères -------------------------------------------------------------------------------------------

/** Pièces d'une tablette, à part du reste du meuble : l'atelier les fait glisser d'un bloc. */
function niveauSepare(g, k) {
  const n = new THREE.Group();
  n.userData.niveau = k;
  g.add(n);
  return n;
}

/** Étagère sur pieds en fil chromé : poteaux rainurés, plateaux grillagés à treillis, vérins.
 *  separes : chaque plateau dans son propre groupe, au lieu d'un seul lot de tiges. */
export function etagereFil({ l = 91, p = 46, h = 183, niveaux = 5, garnie = true, ys: hauteurs = null, separes = false } = {}) {
  // ys : hauteurs des plateaux (cm, depuis le sol), fournies par un appareil réel ; sinon réparties.
  if (hauteurs?.length) { niveaux = hauteurs.length; h = Math.max(h, Math.max(...hauteurs) + 4); }
  const g = new THREE.Group(), mat = chrome();
  const xs = [1.3, l - 1.3], zs = [-1.3, -p + 1.3];
  const poteaux = [], rainures = [];
  for (const x of xs) for (const z of zs) {
    poteaux.push([[x, 1.5, z], [x, h, z]]);
    for (let y = 4; y < h - 1; y += 2.54) rainures.push([x, y, z]);
    const verin = new THREE.Mesh(new THREE.CylinderGeometry(1.4 * CM, 1.6 * CM, 1.5 * CM, 16), matiere("#30363b", { roughness: 0.6 }));
    verin.position.set(x * CM, 0.75 * CM, z * CM); g.add(verin);
  }
  tiges(g, mat, poteaux, 1.27, 20);
  const bague = new THREE.TorusGeometry(1.29 * CM, 0.12 * CM, 4, 20); bague.rotateX(Math.PI / 2);
  const lot = new THREE.InstancedMesh(bague, matiere("#9aa3a9", { metalness: 0.9, roughness: 0.35 }), rainures.length);
  rainures.forEach(([x, y, z], i) => lot.setMatrixAt(i, new THREE.Matrix4().makeTranslation(x * CM, y * CM, z * CM)));
  g.add(lot);
  const ys = hauteurs?.length ? hauteurs : Array.from({ length: niveaux }, (_, k) => 15 + k * (h - 19) / Math.max(1, niveaux - 1));
  for (const [i, lot] of (separes ? ys.map((y) => [y]) : [ys]).entries()) {
    const parent = separes ? niveauSepare(g, i) : g, fils = [], manchons = [];
    for (const y of lot) {
      const yb = y - 2.5;
      for (const yy of [y, yb]) fils.push([[0, yy, 0], [l, yy, 0]], [[0, yy, -p], [l, yy, -p]], [[0, yy, 0], [0, yy, -p]], [[l, yy, 0], [l, yy, -p]]);
      // Treillis en zigzag sur les quatre côtés.
      for (let x = 0, k = 0; x < l; x += 5, k++) for (const z of [0, -p]) fils.push([[x, k % 2 ? y : yb, z], [Math.min(l, x + 5), k % 2 ? yb : y, z]]);
      for (let z = 0, k = 0; z > -p; z -= 5, k++) for (const x of [0, l]) fils.push([[x, k % 2 ? y : yb, z], [x, k % 2 ? yb : y, Math.max(-p, z - 5)]]);
      for (let x = 2.5; x < l; x += 2.5) fils.push([[x, y + 0.25, 0], [x, y + 0.25, -p]]);
      for (const z of [-p * 0.25, -p * 0.5, -p * 0.75]) fils.push([[0, y - 0.3, z], [l, y - 0.3, z]]);
      // Manchons coniques aux poteaux sous chaque plateau.
      for (const x of xs) for (const z of zs) manchons.push([[x, y - 4, z], [x, y + 0.3, z]]);
    }
    tiges(parent, mat, fils, 0.22, 5);
    tiges(parent, matiere("#c8ced3", { metalness: 0.9, roughness: 0.25 }), manchons, 1.75, 16);
  }
  if (garnie) {
    const pz = -p / 2;
    ranger(g, [fab.carton(34, 24, 30, "Cônes 1000 µL"), fab.carton(30, 22, 30, "Gants nitrile M")], 4, l - 4, ys[0] + 0.5, pz);
    ranger(g, [fab.kitARN, fab.kitElisa, fab.kitARN], 4, l - 4, ys[1] + 0.5, pz);
    ranger(g, [fab.pbs, fab.tris, fab.pbs, fab.eau, fab.erlen, fab.eau], 4, l - 4, ys[2] + 0.5, pz);
    ranger(g, [fab.classeur("#2563eb", "Protocoles"), fab.classeur("#dc2626", "Sécurité"), fab.classeur("#16a34a", "Commandes"),
      fab.classeur("#f59e0b", "Maintenance"), fab.carton(30, 18, 30, "Pipettes 10 mL")], 4, l - 4, ys[3] + 0.5, pz);
    ranger(g, [fab.carton(40, 28, 36, "Flasques T75")], 4, l - 4, ys[4] + 0.5, pz);
  }
  return g;
}

/** Étagère murale : crémaillères, consoles et tablettes mélaminées, sur un pan de mur. */
export function etagereMurale({ l = 120, p = 30, niveaux = 3, garnie = true, ys: hauteurs = null, mur = true } = {}) {
  const g = new THREE.Group();
  // ys : hauteurs des tablettes (cm, depuis le sol) d'un appareil réel ; mur : pan de mur de la galerie.
  const ys = hauteurs?.length ? hauteurs : Array.from({ length: niveaux }, (_, k) => 85 + k * 38);
  const bas = Math.min(...ys) - 12, haut = Math.max(...ys) + 17;
  if (mur) {
    // Pan de mur derrière l'étagère : celui de la galerie, ou ajusté aux tablettes d'un appareil réel.
    const bas = hauteurs?.length ? Math.min(...ys) - 25 : 60, haut = hauteurs?.length ? Math.max(...ys) + 30 : 190;
    bloc(g, matiere("#e9eae6", { roughness: 0.92 }), l + 40, haut - bas, 2, l / 2, (haut + bas) / 2, -1, 0);
  }
  const rail = matiere("#3c4248", { metalness: 0.5, roughness: 0.4 }), fente = matiere("#14181b", { roughness: 0.8 });
  const xr = [l * 0.17, l * 0.83];
  for (const x of xr) {
    bloc(g, rail, 2.5, haut - bas, 1.5, x, (haut + bas) / 2, 0.75, 0.15);
    for (let y = bas + 3; y < haut - 2; y += 5) bloc(g, fente, 0.5, 2.5, 0.2, x, y, 1.55, 0);
  }
  const tablette = matiere("#f5f5f2", { roughness: 0.55 }), chant = matiere("#d9dbd8", { roughness: 0.4 });
  for (const [k, y] of ys.entries()) {
    const n = niveauSepare(g, k);
    for (const x of xr) {
      bloc(n, rail, 1, 4, p - 2, x, y - 3, 1.5 + (p - 2) / 2, 0.15);
      tiges(n, rail, [[[x, y - 14, 1.5], [x, y - 5, p - 6]]], 0.5);
    }
    bloc(n, tablette, l, 2.2, p, l / 2, y - 0.1, 1.5 + p / 2, 0.2);
    bloc(n, chant, l, 2.2, 0.15, l / 2, y - 0.1, 1.5 + p + 0.05, 0.05);
  }
  if (garnie) {
    const z = 1.5 + p / 2;
    ranger(g, [fab.classeur("#1d4ed8", "Cahiers 2024"), fab.classeur("#1d4ed8", "Cahiers 2025"), fab.classeur("#0f766e", "Fiches FDS"),
      fab.classeur("#9333ea", "Plannings"), fab.classeur("#64748b", "Archives"), fab.kitElisa], 6, l - 6, ys[0] + 1.1, z);
    ranger(g, [fab.dmem, fab.dmem, fab.pbs, fab.ambre, fab.ambre, fab.tris], 6, l - 6, ys[1] + 1.1, z);
    ranger(g, [fab.carton(30, 20, 26, "Parafilm"), fab.carton(36, 20, 26, "Lames"), fab.kitARN], 6, l - 6, ys[2] + 1.1, z);
  }
  return g;
}

// --- Paillasse -----------------------------------------------------------------------------------------

/** Paillasse sur piétement en C (sans tiroirs), rehausse technique à prises et étagère à réactifs. */
export function paillasse({ l = 180, p = 75, h = 90, rehausse = true, garnie = true, etageres = null, profondeurs = null,
  planCouleur = null, inox = false } = {}) {
  // etageres : hauteurs (cm, depuis le sol) des tablettes à réactifs d'un appareil réel.
  const tablettes = etageres || [h + 42, h + 68];
  // inox : paillasse tout métal (plan en inox brossé à rebord, piétement acier), pour les vrais appareils.
  const g = new THREE.Group(), cadre = inox
    ? matiere("#b9c1c7", { roughness: 0.3, metalness: 0.85 })
    : matiere("#eef0f1", { roughness: 0.45, metalness: 0.15 });
  // planCouleur : plan en résine teintée (bleu-vert des paillasses de labo), légèrement moucheté.
  const plan = inox
    ? new THREE.MeshPhysicalMaterial({ color: "#ffffff", metalness: 0.92, roughness: 0.26, clearcoat: 0.15,
        map: toile("plan-inox-brosse", 512, 64, (c) => {
          c.fillStyle = "#cfd6db"; c.fillRect(0, 0, 512, 64);
          for (let i = 0; i < 260; i++) {
            const y = (i * 37) % 64, a = 0.05 + ((i * 13) % 7) / 70;
            c.fillStyle = i % 2 ? `rgba(255,255,255,${a})` : `rgba(60,70,78,${a})`;
            c.fillRect(0, y, 512, 0.6);
          }
        }) })
    : planCouleur
    ? new THREE.MeshPhysicalMaterial({ color: "#ffffff", roughness: 0.38, clearcoat: 0.55, clearcoatRoughness: 0.2,
        map: toile(`plan-resine|${planCouleur}`, 256, 256, (c) => {
          c.fillStyle = planCouleur; c.fillRect(0, 0, 256, 256);
          for (let i = 0; i < 900; i++) {
            const clair = (i * 7919) % 3 === 0;
            c.fillStyle = clair ? "rgba(255,255,255,0.10)" : "rgba(0,0,0,0.10)";
            c.fillRect((i * 97) % 256, (i * 57 + (i >> 3) * 13) % 256, 1.6, 1.6);
          }
        }) })
    : new THREE.MeshPhysicalMaterial({ color: "#dfe3e4", roughness: 0.32, clearcoat: 0.4 });
  bloc(g, plan, l, 3, p, l / 2, h - 1.5, -p / 2, 0.6);
  if (inox) {
    // Rebord relevé sur les côtés et à l'avant, comme un plan inox de laboratoire.
    bloc(g, plan, l, 1.6, 1.2, l / 2, h + 0.8, -0.6, 0.3);
    for (const x of [0.6, l - 0.6]) bloc(g, plan, 1.2, 1.6, p, x, h + 0.8, -p / 2, 0.3);
  }
  bloc(g, matiere("#9aa1a6", { roughness: 0.6 }), l - 2, 0.4, 0.5, l / 2, h - 3.1, -1.2, 0);   // goutte d'eau sous le chant
  const xs = l > 130 ? [5, l / 2, l - 5] : [5, l - 5];
  for (const x of xs) {
    bloc(g, cadre, 6, h - 6, 6, x, (h - 6) / 2 + 1, -p + 9, 0.5);            // montant arrière
    bloc(g, cadre, 5, 5, p - 10, x, h - 5.5, -p / 2 + 1, 0.5);               // bras porteur
    bloc(g, cadre, 6, 4, p - 6, x, 3, -p / 2, 0.5);                           // patin
    for (const z of [-4, -p + 4]) {
      const verin = new THREE.Mesh(new THREE.CylinderGeometry(2 * CM, 2.4 * CM, 1.2 * CM, 16), matiere("#30363b", { roughness: 0.6 }));
      verin.position.set(x * CM, 0.6 * CM, z * CM); g.add(verin);
    }
  }
  for (const y of [h - 10, 18]) bloc(g, cadre, l - 10, 5, 3, l / 2, y, -p + 9, 0.4);   // lisses arrière
  if (rehausse) {
    // Goulotte technique : prises 230 V (blanches) et circuit secouru (rouges).
    const goulotte = matiere("#c9ced2", { roughness: 0.4, metalness: 0.3 });
    bloc(g, goulotte, l, 22, 12, l / 2, h + 11, -p + 6, 0.6);
    for (let k = 0; k < Math.floor(l / 45); k++) {
      const x = 22 + k * 45, secouru = k % 3 === 2;
      bloc(g, matiere(secouru ? "#d4202a" : "#f7f7f5", { roughness: 0.35 }), 16, 8, 1, x, h + 11, -p + 12.4, 0.4);
      for (const dx of [-3.8, 3.8]) {
        const prise = new THREE.Mesh(new THREE.CylinderGeometry(2.6 * CM, 2.6 * CM, 0.6 * CM, 24), matiere(secouru ? "#b9151e" : "#e6e7e4", { roughness: 0.5 }));
        prise.rotation.x = Math.PI / 2; prise.position.set((x + dx) * CM, (h + 11) * CM, (-p + 13) * CM); g.add(prise);
      }
    }
    // Étagère à réactifs sur deux montants tubulaires.
    const montants = [];
    if (tablettes.length) for (const x of [6, l - 6]) montants.push([[x, h + 22, -p + 6], [x, Math.max(...tablettes) + 2, -p + 6]]);
    tiges(g, chrome(), montants, 1.6, 16);
    // Profondeur de chaque tablette : 26 cm, ou davantage si ses cases l'exigent (rien dans le vide).
    tablettes.forEach((y, i) => {
      const pe = Math.min(p - 4, Math.max(26, profondeurs?.[i] || 0)), n = niveauSepare(g, i + 1);
      bloc(n, matiere("#f5f5f2", { roughness: 0.5 }), l - 4, 2, pe, l / 2, y, -p + pe / 2, 0.3);
      tiges(n, chrome(), [[[2, y + 5, -p + pe - 0.5], [l - 2, y + 5, -p + pe - 0.5]]], 0.4);   // barre anti-chute
    });
    if (garnie) {
      ranger(g, [fab.pbs, fab.tris, fab.eau, fab.ambre, fab.ambre, fab.pbs, fab.eau, fab.tris, fab.dmem], 6, l - 6, tablettes[0] + 1, -p + 13);
      ranger(g, [fab.kitARN, fab.kitElisa, fab.classeur("#2563eb", "Protocoles"), fab.classeur("#16a34a", "Cahier"), fab.erlen], 6, l - 6, tablettes.at(-1) + 1, -p + 13);
    }
  }
  if (garnie) {
    poser(g, plaqueCulture(24, { remplis: 0.5 }), 40 * CM, h * CM, -30 * CM, 0.2);
    poser(g, pilePetri(4, 90, { contenu: "lb" }), 70 * CM, h * CM, -25 * CM);
    poser(g, bouteilleVerre(1000, { remplissage: 0.5, texte: "Milieu LB" }), 95 * CM, h * CM, -40 * CM);
    poser(g, flasque("T75", { texte: "HeLa P9" }), (l - 40) * CM, h * CM, -28 * CM, -0.4);
  }
  return g;
}

// --- Placard à rideaux ---------------------------------------------------------------------------------

/**
 * Placard à rideaux : deux rideaux de lamelles verticales qui glissent dans des rails haut et bas et
 * s'escamotent à l'intérieur, le long des flancs. ouverture : 0 (fermé) à 1 (grand ouvert).
 */
export function placardRideaux({ l = 120, h = 198, p = 47, ouverture = 0, garni = true } = {}) {
  const g = new THREE.Group(), caisse = matiere("#e4e6e8", { roughness: 0.5 }), sombre = matiere("#5a6168", { roughness: 0.5, metalness: 0.3 });
  const e = 1.9, socle = 8;
  bloc(g, caisse, e, h - socle, p, e / 2, socle + (h - socle) / 2, -p / 2, 0.2);
  bloc(g, caisse, e, h - socle, p, l - e / 2, socle + (h - socle) / 2, -p / 2, 0.2);
  bloc(g, caisse, l, 2.5, p, l / 2, h - 1.25, -p / 2, 0.3);
  bloc(g, caisse, l - 2 * e, 1.9, p - 1, l / 2, socle + 0.95, -p / 2 - 0.5, 0.1);
  bloc(g, caisse, l - 2 * e, h - socle, 1, l / 2, socle + (h - socle) / 2, -p + 0.5, 0);
  bloc(g, sombre, l - 4, socle - 0.5, p - 6, l / 2, socle / 2, -p / 2 - 2, 0.2);
  // Étagères intérieures, en retrait pour laisser passer les rideaux escamotés.
  const yt = [socle + 40, socle + 78, socle + 116, socle + 152];
  const recul = 5.5;
  for (const y of yt) bloc(g, caisse, l - 2 * e - 2 * recul, 1.9, p - 6, l / 2, y, -p / 2 - 2, 0.1);
  // Rails haut et bas (en façade puis le long des flancs).
  const z0 = -1.6, r = 4, yb = socle + 2.4, yh = h - 4.2, ht = yh - yb, pas = 2.3;
  for (const y of [yb - 0.6, yh + 0.6]) {
    bloc(g, sombre, l - 2 * e, 1.2, 2.4, l / 2, y, z0, 0.1);
    for (const x of [e + r + 0.5, l - e - r - 0.5]) bloc(g, sombre, 2.4, 1.2, p - 8, x, y, -p / 2 - 2, 0.1);
  }
  // Rideaux : la lamelle de tête (profil aluminium à prise et serrure) est au milieu quand c'est fermé.
  const S0 = l / 2 - e - r - 0.6, n = Math.ceil(S0 / pas) + 1, arc = Math.PI * r / 2;
  const lame = new THREE.BoxGeometry(pas * 0.94 * CM, ht * CM, 0.8 * CM);
  for (const sens of [1, -1]) {
    const lot = new THREE.InstancedMesh(lame, matiere("#dfe3e6", { roughness: 0.38, metalness: 0.25 }), n);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), un = new THREE.Vector3(1, 1, 1), axe = new THREE.Vector3(0, 1, 0);
    const placer = (t) => {
      let x, z, a;
      if (t <= S0) { x = t; z = z0; a = 0; }
      else if (t <= S0 + arc) { const f = (t - S0) / r; x = S0 + r * Math.sin(f); z = z0 - r + r * Math.cos(f); a = f; }
      else { x = S0 + r; z = z0 - r - (t - S0 - arc); a = Math.PI / 2; }
      return [l / 2 + sens * (x + pas / 2), z, sens * a];
    };
    for (let j = 0; j < n; j++) {
      const [x, z, a] = placer(j * pas + ouverture * S0);
      q.setFromAxisAngle(axe, a);
      m4.compose(new THREE.Vector3(x * CM, (yb + ht / 2) * CM, z * CM), q, un);
      lot.setMatrixAt(j, m4);
    }
    g.add(lot);
    // Profil de tête : prise aluminium sur toute la hauteur, serrure sur le rideau droit.
    const [xt, zt] = placer(ouverture * S0);
    const tete = new THREE.Group(); tete.position.set(xt * CM, 0, zt * CM); tete.rotation.y = placer(ouverture * S0)[2]; g.add(tete);
    bloc(tete, matiere("#bfc6cc", { metalness: 0.85, roughness: 0.25 }), pas, ht, 2.4, -sens * 0.2, yb + ht / 2, 0.6, 0.4);
    bloc(tete, matiere("#8b949b", { metalness: 0.8, roughness: 0.3 }), 0.8, ht * 0.4, 1, -sens * pas * 0.45, yb + ht * 0.55, 1.6, 0.3);
    if (sens > 0) {
      const serrure = new THREE.Mesh(new THREE.CylinderGeometry(0.9 * CM, 0.9 * CM, 1 * CM, 20), matiere("#e8ecef", { metalness: 1, roughness: 0.15 }));
      serrure.rotation.x = Math.PI / 2; serrure.position.set(0, (yb + ht * 0.55) * CM, 1.9 * CM); tete.add(serrure);
    }
  }
  if (garni) {
    const zc = -p / 2 - 3, x0 = e + recul + 2, x1 = l - e - recul - 2;
    ranger(g, [fab.carton(36, 26, 34, "Cônes 200 µL"), fab.carton(30, 26, 34, "Tubes 15 mL"), fab.carton(30, 22, 34, "Gants")], x0, x1, socle + 1.9, zc);
    ranger(g, [fab.kitARN, fab.kitElisa, fab.kitARN, fab.kitElisa], x0, x1, yt[0] + 1, zc);
    ranger(g, [fab.pbs, fab.pbs, fab.tris, fab.eau, fab.erlen, fab.erlen, fab.eau], x0, x1, yt[1] + 1, zc);
    ranger(g, [fab.classeur("#2563eb", "Protocoles"), fab.classeur("#2563eb", "Protocoles 2"), fab.classeur("#dc2626", "Sécurité"),
      fab.classeur("#16a34a", "Commandes"), fab.classeur("#f59e0b", "Maintenance"), fab.classeur("#64748b", "Archives"),
      fab.carton(30, 20, 30, "Parafilm")], x0, x1, yt[2] + 1, zc);
    ranger(g, [fab.carton(40, 30, 36, "Flasques T175"), fab.carton(36, 30, 36, "Plaques 96")], x0, x1, yt[3] + 1, zc);
  }
  return g;
}

// --- Armoire de sécurité --------------------------------------------------------------------------------

export function textureArmoire(type, l, h) {
  const k = 10, W = Math.round(l * k), H = Math.round(h * k);
  return toile(`armoire|${type}|${l}|${h}`, W, H, (c) => {
    c.clearRect(0, 0, W, H); c.save(); c.scale(k, k);
    c.fillStyle = "#fff"; rectangleArrondi(c, 0, 0, l, h, 1); c.fill();
    losangeSGH(c, l / 2, h * 0.32, h * 0.5, type === "corrosifs" ? "corrosion" : "flamme");
    c.fillStyle = "#111"; c.textAlign = "center"; c.textBaseline = "middle";
    c.font = `800 ${h * 0.11}px ${POLICE}`; c.fillText(type === "corrosifs" ? "ACIDES ET BASES" : "LIQUIDES INFLAMMABLES", l / 2, h * 0.7, l * 0.92);
    c.font = `500 ${h * 0.075}px ${POLICE}`; c.fillStyle = "#374151";
    c.fillText(type === "corrosifs" ? "Armoire ventilée · stockage séparé" : "Armoire de sécurité · EN 14470-1 · type 90", l / 2, h * 0.86, l * 0.92);
    c.restore();
  });
}

/** Armoire de sécurité ventilée à deux portes : inflammables (portes jaunes) ou acides et bases. */
export function armoireSecurite({ type = "inflammables", ouverte = 0, garnie = true } = {}) {
  const l = 119.5, h = 195, p = 61.5, socle = 7, e = 4.5;
  const g = new THREE.Group();
  const corps = matiere("#c9cdce", { roughness: 0.5, metalness: 0.1 });
  const teintePorte = type === "corrosifs" ? "#dfe2e3" : "#e9a800";
  const interieur = matiere(type === "corrosifs" ? "#f1f2ef" : "#d6d9da", { roughness: 0.55 });
  bloc(g, corps, e, h - socle, p, e / 2, socle + (h - socle) / 2, -p / 2, 0.4);
  bloc(g, corps, e, h - socle, p, l - e / 2, socle + (h - socle) / 2, -p / 2, 0.4);
  bloc(g, corps, l, e, p, l / 2, h - e / 2, -p / 2, 0.6);
  bloc(g, corps, l, e, p, l / 2, socle + e / 2, -p / 2, 0.3);
  bloc(g, corps, l, h - socle, e, l / 2, socle + (h - socle) / 2, -p + e / 2, 0.3);
  bloc(g, matiere("#3a4046", { roughness: 0.6 }), l - 2, socle, p - 2, l / 2, socle / 2, -p / 2, 0.3);
  for (const x of [l * 0.3, l * 0.7]) bloc(g, matiere("#1c2024", { roughness: 0.8 }), 20, socle * 0.6, 0.5, x, socle * 0.4, -0.7, 0.2);
  // Ventilation sur le toit : deux manchons Ø 75 mm, l'un raccordé à une gaine.
  for (const [x, gaine] of [[l * 0.3, true], [l * 0.7, false]]) {
    const manchon = new THREE.Mesh(new THREE.CylinderGeometry(3.75 * CM, 3.75 * CM, 6 * CM, 24), matiere("#9aa1a6", { metalness: 0.6, roughness: 0.35 }));
    manchon.position.set(x * CM, (h + 3) * CM, -p * 0.6 * CM); g.add(manchon);
    if (gaine) {
      const tuyau = new THREE.Mesh(new THREE.CylinderGeometry(4 * CM, 4 * CM, 30 * CM, 24, 12), matiere("#cfd3d5", { metalness: 0.7, roughness: 0.4 }));
      tuyau.position.set(x * CM, (h + 21) * CM, -p * 0.6 * CM); g.add(tuyau);
    }
  }
  // Intérieur : parois claires, bac de rétention au fond, étagères-bacs à rebords.
  const xi0 = e, xi1 = l - e, li = xi1 - xi0;
  bloc(g, interieur, li - 0.4, 0.3, p - e - 3, l / 2, socle + e + 0.2, -p / 2 - 1, 0);
  const bac = matiere(type === "corrosifs" ? "#f5f6f3" : "#bcc2c5", { roughness: 0.45, metalness: type === "corrosifs" ? 0 : 0.4 });
  const niveaux = [socle + e, socle + e + 52, socle + e + 98, socle + e + 142];
  niveaux.forEach((y, i) => {
    const rebord = i === 0 ? 10 : 3.5;
    bloc(g, bac, li - 1, 0.8, p - e - 6, l / 2, y + 0.6, -p / 2 - 1.5, 0.1);
    bloc(g, bac, li - 1, rebord, 0.6, l / 2, y + rebord / 2, -4.2, 0.1);
    bloc(g, bac, li - 1, rebord, 0.6, l / 2, y + rebord / 2, -p + e + 1.2, 0.1);
    for (const x of [xi0 + 0.8, xi1 - 0.8]) bloc(g, bac, 0.6, rebord, p - e - 6, x, y + rebord / 2, -p / 2 - 1.5, 0.1);
  });
  if (garnie) {
    const z = -p / 2 - 2;
    const lots = type === "corrosifs"
      ? [[fab.hcl, fab.hcl, fab.soude, fab.soude, fab.hcl], [fab.pbs, fab.tris, fab.ambre, fab.ambre, fab.tris], [fab.soude, fab.hcl, fab.ambre, fab.ambre]]
      : [[fab.ethanol, fab.ethanol, fab.ethanol, fab.iso], [fab.iso, fab.iso, fab.ethanol, fab.ambre], [fab.ambre, fab.ambre, fab.tris, fab.pbs, fab.iso]];
    lots.forEach((lot, i) => ranger(g, lot, xi0 + 4, xi1 - 4, niveaux[i] + 1.1, z, 3));
  }
  // Portes : battants à fermeture automatique, joint intumescent, poignée encastrée et serrure.
  const lp = l / 2 - 0.4, hp = h - socle - 1, porte = matiere(teintePorte, { roughness: 0.4, metalness: 0.15 });
  for (const sens of [-1, 1]) {
    const pivot = new THREE.Group();
    pivot.position.set((sens < 0 ? 0.2 : l - 0.2) * CM, 0, 0.3 * CM);
    pivot.rotation.y = sens < 0 ? -ouverte : ouverte;
    g.add(pivot);
    const xc = -sens * lp / 2;
    bloc(pivot, porte, lp, hp, 3, xc, socle + 0.5 + hp / 2, 1.5, 0.8);
    bloc(pivot, matiere("#2b2f33", { roughness: 0.7 }), lp - 6, 1.2, 0.3, xc, socle + 0.5 + hp - 4, 3.1, 0.2);
    const etq = new THREE.Mesh(new THREE.PlaneGeometry(34 * CM, 26 * CM), new THREE.MeshStandardMaterial({ map: textureArmoire(type, 34, 26),
      transparent: true, roughness: 0.5 }));
    etq.position.set(xc * CM, (socle + hp * 0.62) * CM, 3.05 * CM); pivot.add(etq);
    // Poignée encastrée verticale près du centre de l'armoire.
    const xpg = -sens * (lp - 5);
    bloc(pivot, matiere("#2b2f33", { roughness: 0.5 }), 3.5, 22, 1, xpg, socle + hp * 0.48, 2.9, 0.6);
    bloc(pivot, matiere("#bfc5c9", { metalness: 0.8, roughness: 0.3 }), 1.6, 18, 1.2, xpg, socle + hp * 0.48, 3.3, 0.5);
    if (sens > 0) {
      const serrure = new THREE.Mesh(new THREE.CylinderGeometry(1.1 * CM, 1.1 * CM, 1 * CM, 20), matiere("#e8ecef", { metalness: 1, roughness: 0.15 }));
      serrure.rotation.x = Math.PI / 2; serrure.position.set(xpg * CM, (socle + hp * 0.48 + 15) * CM, 3.3 * CM); pivot.add(serrure);
    }
  }
  return g;
}

// --- Incubateur à CO₂ ------------------------------------------------------------------------------------

export function textureIncubateur(l, h) {
  const k = 16, W = Math.round(l * k), H = Math.round(h * k);
  return toile(`incubateur|${l}|${h}`, W, H, (c) => {
    c.fillStyle = "#11171c"; c.fillRect(0, 0, W, H);
    c.save(); c.scale(k, k);
    const col = (x, val, unite, nom) => {
      c.fillStyle = "#f4f7f9"; c.textAlign = "left"; c.textBaseline = "alphabetic";
      c.font = `700 ${h * 0.42}px ${POLICE}`; c.fillText(val, x, h * 0.58);
      c.font = `600 ${h * 0.17}px ${POLICE}`; c.fillStyle = "#8fd6b3"; c.fillText(unite, x + c.measureText(val).width + 0.4, h * 0.58);
      c.fillStyle = "#94a3b8"; c.font = `600 ${h * 0.14}px ${POLICE}`; c.fillText(nom, x, h * 0.84);
    };
    col(l * 0.05, "37,0", "°C", "TEMPÉRATURE");
    col(l * 0.38, "5,0", "% CO₂", "CO₂");
    col(l * 0.68, "93", "% HR", "HUMIDITÉ");
    c.fillStyle = "#22c55e"; c.beginPath(); c.arc(l * 0.95, h * 0.2, h * 0.06, 0, Math.PI * 2); c.fill();
    c.restore();
  });
}

/**
 * Incubateur à CO₂ : caisson laqué blanc, porte pleine à écran tactile (charnière à droite), porte
 * intérieure vitrée, cuve inox, trois étagères perforées, bac d'eau. ouverte / vitre : angles des portes.
 */
export function incubateurCO2({ ouverte = 0, vitre = 0, garni = true } = {}) {
  const l = 64, h = 90, p = 73, g = new THREE.Group(), coque = laqueBlanche(), cuve = acierInox();
  const li = 47, hi = 61, pi = 53, x0 = (l - li) / 2, y0 = 13;
  // Chaque panneau s'arrête au bord du suivant pour éviter les faces superposées.
  for (const x of [1.5, l - 1.5]) bloc(g, coque, 3, h - 6, p, x, h / 2, -p / 2, 0.5);
  for (const y of [1.5, h - 1.5]) bloc(g, coque, l, 3, p, l / 2, y, -p / 2, 0.6);
  bloc(g, coque, l - 6, h - 6, 2, l / 2, h / 2, -p + 1, 0.3);
  bloc(g, coque, l - 6, y0 - 3, 6, l / 2, (y0 + 3) / 2, -3, 0.3);
  bloc(g, coque, l - 6, h - 3 - y0 - hi, 6, l / 2, (h - 3 + y0 + hi) / 2, -3, 0.3);
  for (const x of [(x0 + 3) / 2, l - (x0 + 3) / 2]) bloc(g, coque, x0 - 3, hi, 6, x, y0 + hi / 2, -3, 0.3);
  // Joint chauffant gris autour de l'ouverture.
  const joint = anneau([(x0 - 1.5) * CM, (y0 - 1.5) * CM, (li + 3) * CM, (hi + 3) * CM, 2 * CM], [x0 * CM, y0 * CM, li * CM, hi * CM, 1 * CM],
    1.2 * CM, matiere("#9ea6ac", { roughness: 0.7 }), 0.003);
  joint.position.z = 0.2 * CM; g.add(joint);
  // Cuve inox : parois, rails d'étagères, couvercle du ventilateur, bac d'eau.
  bloc(g, cuve, li, hi, 0.4, l / 2, y0 + hi / 2, -6 - pi - 0.2, 0);
  for (const x of [x0 + 0.2, x0 + li - 0.2]) bloc(g, cuve, 0.4, hi - 0.8, pi, x, y0 + hi / 2, -6 - pi / 2, 0);
  for (const y of [y0 + 0.2, y0 + hi - 0.2]) bloc(g, cuve, li, 0.4, pi, l / 2, y, -6 - pi / 2, 0);
  const ventil = new THREE.Mesh(new THREE.CircleGeometry(9 * CM, 40), new THREE.MeshStandardMaterial({ map: texturePerforee(18, 18),
    transparent: true, roughness: 0.4, metalness: 0.6 }));
  ventil.position.set(l / 2 * CM, (y0 + hi - 12) * CM, (-6 - pi + 0.3) * CM); g.add(ventil);
  bloc(g, cuve, li - 6, 4, pi - 8, l / 2, y0 + 2.4, -6 - pi / 2, 0.4);
  const eau = new THREE.Mesh(new THREE.BoxGeometry((li - 7) * CM, 0.2 * CM, (pi - 9) * CM), new THREE.MeshPhysicalMaterial({ color: "#9fd3ea",
    transparent: true, opacity: 0.6, roughness: 0.05, clearcoat: 1 }));
  eau.position.set(l / 2 * CM, (y0 + 3.6) * CM, (-6 - pi / 2) * CM); g.add(eau);
  const etages = [y0 + 18, y0 + 34, y0 + 50];
  for (const y of etages) {
    bloc(g, cuve, li - 1, 0.6, pi - 3, l / 2, y, -6 - pi / 2, 0.1);
    const trous = new THREE.Mesh(new THREE.PlaneGeometry((li - 3) * CM, (pi - 5) * CM), new THREE.MeshStandardMaterial({ map: texturePerforee(li - 3, pi - 5),
      transparent: true, roughness: 0.5 }));
    trous.rotation.x = -Math.PI / 2; trous.position.set(l / 2 * CM, (y + 0.32) * CM, (-6 - pi / 2) * CM); g.add(trous);
    for (const x of [x0 + 0.8, x0 + li - 0.8]) bloc(g, cuve, 1, 1, pi - 2, x, y - 0.8, -6 - pi / 2, 0.1);
  }
  if (garni) {
    const zc = -6 - pi / 2;
    poser(g, flasque("T75", { texte: "HeLa P9" }), (x0 + 13) * CM, (etages[0] + 0.6) * CM, zc * CM, -Math.PI / 2);
    poser(g, flasque("T75", { texte: "HEK P14" }), (x0 + 13) * CM, (etages[0] + 0.6 + 4.2) * CM, zc * CM, -Math.PI / 2);
    poser(g, flasque("T25", { texte: "MEF P3" }), (x0 + 34) * CM, (etages[0] + 0.6) * CM, (zc + 6) * CM, -Math.PI / 2);
    poser(g, plaqueCulture(6, { remplis: 1 }), (x0 + 12) * CM, (etages[1] + 0.6) * CM, (zc + 8) * CM, 0);
    poser(g, plaqueCulture(96, { remplis: 0.6 }), (x0 + 12) * CM, (etages[1] + 0.6 + 2.3) * CM, (zc + 8) * CM, 0);
    poser(g, plaqueCulture(24, { remplis: 1 }), (x0 + 35) * CM, (etages[1] + 0.6) * CM, (zc - 10) * CM, 0);
    poser(g, pilePetri(5, 100, { contenu: "milieu" }), (x0 + 14) * CM, (etages[2] + 0.6) * CM, zc * CM);
    poser(g, flasque("T175", { texte: "Amplif." }), (x0 + 30) * CM, (etages[2] + 0.6) * CM, (zc - 6) * CM, -Math.PI / 2);
  }
  // Porte intérieure vitrée : cadre inox, verre, loqueteau à gauche ; charnière à droite de l'ouverture.
  const pv = new THREE.Group(); pv.position.set((x0 + li + 0.5) * CM, 0, 1.2 * CM); pv.rotation.y = vitre; g.add(pv);
  const verre = new THREE.Mesh(new THREE.BoxGeometry((li + 1) * CM, (hi + 1) * CM, 0.5 * CM), new THREE.MeshPhysicalMaterial({ color: "#e3f1f4",
    roughness: 0.04, transparent: true, opacity: 0.22, clearcoat: 1, depthWrite: false }));
  verre.position.set(-(li + 1) / 2 * CM, (y0 + hi / 2) * CM, 0.3 * CM); pv.add(verre);
  for (const [lw, hw, x, y] of [[li + 1, 1.4, -(li + 1) / 2, y0 - 0.2], [li + 1, 1.4, -(li + 1) / 2, y0 + hi + 0.2],
    [1.4, hi - 1, -li - 0.8, y0 + hi / 2], [1.4, hi - 1, -0.2, y0 + hi / 2]]) bloc(pv, cuve, lw, hw, 0.9, x, y, 0.3, 0.2);
  bloc(pv, matiere("#41484e", { roughness: 0.5 }), 2.2, 9, 2.2, -li + 1.5, y0 + hi / 2, 1.4, 0.5);
  // Porte pleine : bandeau graphite à écran tactile en haut, prise verticale sur le bord gauche.
  const po = new THREE.Group(); po.position.set(l * CM, 0, 4.4 * CM); po.rotation.y = ouverte; g.add(po);
  bloc(po, coque, l - 0.6, h - 1.5, 6, -l / 2, h / 2, 3.2, 1.6);
  bloc(po, matiere("#2a3036", { roughness: 0.35, metalness: 0.2 }), l - 8, 11, 0.6, -l / 2, h - 10, 6.3, 0.8);
  const ecran = new THREE.Mesh(new THREE.PlaneGeometry(30 * CM, 7.5 * CM), new THREE.MeshBasicMaterial({ map: textureIncubateur(30, 7.5), toneMapped: false }));
  ecran.position.set(-l / 2 * CM, (h - 10) * CM, 6.65 * CM); po.add(ecran);
  bloc(po, matiere("#bfc6cc", { metalness: 0.85, roughness: 0.25 }), 1.6, 34, 2.4, -l + 2.2, h * 0.52, 6.4, 0.6);
  // Joint de porte (côté intérieur) et petits pieds.
  const jp = anneau([(-l + 4) * CM, 6 * CM, (l - 8) * CM, (h - 16) * CM, 2 * CM], [(-l + 6) * CM, 8 * CM, (l - 12) * CM, (h - 20) * CM, 1.5 * CM],
    0.8 * CM, matiere("#b7bec3", { roughness: 0.7 }), 0.003);
  jp.position.z = 0.2 * CM; po.add(jp);
  for (const x of [5, l - 5]) for (const z of [-5, -p + 5]) {
    const pied = new THREE.Mesh(new THREE.CylinderGeometry(2 * CM, 2.2 * CM, 1.5 * CM, 16), matiere("#30363b", { roughness: 0.6 }));
    pied.position.set(x * CM, -0.75 * CM, z * CM); g.add(pied);
  }
  g.position.y = 1.5 * CM;
  const r = new THREE.Group(); r.add(g);
  r.userData = { hauteur: (h + 1.5) * CM };
  return r;
}

/** Deux incubateurs superposés sur un support à roulettes. */
export function incubateursSuperposes({ ouvertHaut = 0, ouvertBas = 0 } = {}) {
  const g = new THREE.Group(), l = 64, p = 73, hs = 22, acier = matiere("#3a4046", { roughness: 0.45, metalness: 0.4 });
  for (const x of [2, l - 2]) for (const z of [-2, -p + 2]) {
    bloc(g, acier, 4, hs - 6, 4, x, 6 + (hs - 6) / 2, z, 0.3);
    const roue = new THREE.Mesh(new THREE.CylinderGeometry(2.5 * CM, 2.5 * CM, 2 * CM, 20), matiere("#15191c", { roughness: 0.8 }));
    roue.rotation.z = Math.PI / 2; roue.position.set(x * CM, 2.5 * CM, z * CM); g.add(roue);
    bloc(g, acier, 3, 2, 4, x, 5.5, z, 0.2);
  }
  for (const y of [hs - 2, 10]) { bloc(g, acier, l, 4, 4, l / 2, y, -2, 0.3); bloc(g, acier, l, 4, 4, l / 2, y, -p + 2, 0.3); }
  bloc(g, acier, l, 1.5, p, l / 2, hs - 0.75, -p / 2, 0.3);
  const bas = incubateurCO2({ ouverte: ouvertBas }), haut = incubateurCO2({ ouverte: ouvertHaut, vitre: 0 });
  bas.position.y = hs * CM; haut.position.y = (hs + 1) * CM + bas.userData.hauteur;
  g.add(bas, haut);
  return g;
}

// --- Rack « étagère » à boîtes empilées -------------------------------------------------------------------

function boitesGrille() {
  return Object.values(globalThis.etat?.boites || {}).filter((b) => b.genre === "grille" && !b.falcon && !b.sachet && !b.lames);
}

/**
 * Rack inox sans tiroirs : façade pleine à poignée repliée et marquage, dos plein, fond à rebords
 * latéraux, boîtes posées les unes sur les autres et retirées par les côtés. colonnes × places
 * (profondeur) × niveaux (boîtes empilées).
 */
export function rackEtagere({ nom = "Rack 3", colonnes = 1, places = 4, niveaux = 6, vides = [], sortie = null } = {}) {
  const g = new THREE.Group(), grain = inox().map;
  const mat = new THREE.MeshStandardMaterial({ color: "#e9ecee", metalness: 0.78, roughness: 0.32, map: grain });
  const w = colonnes * LARGEUR_RACK, d = places * PAS_PLACE, hb = BOITE.h + 0.012, H = niveaux * hb + 0.05, ep = 0.016;
  const t = (l, h, p, x, y, z) => piece(g, mat, l, h, p, x, y, z, 0.005);
  t(w, ep, d, w / 2, ep / 2, -d / 2);                     // fond
  t(w, ep, d, w / 2, H + ep / 2, -d / 2);                 // dessus
  t(w + 0.02, H + ep, ep, w / 2, (H + ep) / 2, ep / 2);    // façade
  t(w + 0.02, H + ep, ep, w / 2, (H + ep) / 2, -d - ep / 2); // dos
  for (const x of [0, w]) t(0.012, 0.06, d, x, 0.03, -d / 2);              // rebords bas
  for (let c = 1; c < colonnes; c++) t(0.01, H, d, c * LARGEUR_RACK, H / 2, -d / 2);   // séparations
  // Barres de retenue sur les côtés ouverts, à mi-hauteur.
  for (const x of [0.006, w - 0.006]) piece(g, mat, 0.014, 0.022, d, x, H * 0.55, -d / 2, 0.006);
  // Poignée repliée au-dessus de la façade.
  const pg = Math.min(0.6, w * 0.6);
  t(pg, 0.03, 0.03, w / 2, H + 0.17, 0.015);
  for (const s of [-1, 1]) t(0.03, 0.17, 0.03, w / 2 + s * pg / 2, H + 0.085, 0.015);
  const map = etiquette([nom, `${colonnes * places * niveaux} boîtes`], { fond: null, encre: "#374046", largeur: 420, hauteur: 120, taille: 54 });
  const marque = new THREE.Mesh(new THREE.PlaneGeometry(w * 0.8, w * 0.23), new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, toneMapped: false }));
  marque.position.set(w / 2, H - 0.25, ep + 0.002); g.add(marque);
  // Boîtes empilées.
  const modeles = boitesGrille();
  let n = 0;
  for (let c = 0; c < colonnes; c++) for (let k = 0; k < places; k++) for (let i = 0; i < niveaux; i++) {
    if (vides.some(([vc, vk, vi]) => vc === c && vk === k && i >= vi)) continue;
    const b = modeles.length ? construireBoite({ ...modeles[n % modeles.length], id: `${nom}-${c}-${k}-${i}` }) : null;
    n++;
    if (!b) continue;
    let x = c * LARGEUR_RACK + LARGEUR_RACK / 2;
    if (sortie && sortie[0] === c && sortie[1] === k && sortie[2] === i) x += (c === colonnes - 1 ? 1 : -1) * 0.55;
    b.position.set(x, ep + i * hb + hauteurBoiteFermee(modeles[(n - 1) % modeles.length]) / 2, -(k + 0.5) * PAS_PLACE);
    g.add(b);
  }
  return g;
}

// --- Aperçus -----------------------------------------------------------------------------------------

function rangee(objets, ecart = 1) {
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
  "classeur": () => classeur("#2563eb", "Protocoles"),
  "etagere": (ex, options = {}) => options.miniature ? (options.mural ? etagereMurale() : etagereFil())
    : rangee([etagereFil(), etagereMurale()], 2),
  "paillasse": (ex, options = {}) => options.miniature ? paillasse() : rangee([paillasse(), paillasse({ l: 120, rehausse: false })], 2),
  "placard": (ex, options = {}) => options.miniature ? placardRideaux()
    : rangee([placardRideaux(), placardRideaux({ ouverture: 0.5 }), placardRideaux({ ouverture: 1 })], 2),
  "armoire-produits": (ex, options = {}) => options.miniature ? armoireSecurite()
    : rangee([armoireSecurite({ ouverte: 1.9 }), armoireSecurite(), armoireSecurite({ type: "corrosifs", ouverte: 1.9 })], 2.5),
  "incubateur": (ex, options = {}) => options.miniature ? incubateurCO2()
    : rangee([incubateursSuperposes({ ouvertHaut: 1.9 }), incubateurCO2({ ouverte: 1.9, vitre: 1.6 })], 3),
  "rack-etagere": () => rangee([
    rackEtagere(),
    rackEtagere({ nom: "Rack 4", colonnes: 2, places: 3, niveaux: 5, vides: [[0, 0, 3], [1, 0, 4], [1, 2, 2]], sortie: [1, 1, 4] }),
  ], 1.2),
};
