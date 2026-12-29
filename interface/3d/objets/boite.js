/* Boîtes : boîte fermée dans son tiroir, boîte ouverte (parois, croisillons, couvercle et son plan, tubes). */
import * as THREE from "../../lib/three.module.min.js";
import { BOITE } from "../dimensions.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { anisotropieMax, autresCaches, cliquable, creerToile, echelleTexte, matiere, pave, piece, pilule, profiles, rectangleArrondi, toile } from "../outils.js";
import { construireFalcon, construireFalconDebout, construireLame, construireTube, FALCON_DEBOUT } from "./tubes.js";
import { construireSachetFerme, fabriquerSachet } from "./sachet.js";
import { fabriquerPlaqueOuverte, formatPlaque } from "./plaque-ouverte.js";
import { fabriquerFalconContenant } from "./falcon-contenant.js";

/** Étiquette avant aux coins arrondis, écriture très grasse, barre de la couleur de la boîte. */
export function textureEtiquetteAvant(titre, sous, teinte, lp, hp, points, fine) {
  return toile(`etiquette-avant|${titre}|${sous}|${teinte}|${hp}|${fine || ""}`, lp, hp, (g) => {
    const r = Math.min(34, hp * 0.3);
    rectangleArrondi(g, 3, 3, lp - 6, hp - 6, r);
    g.fillStyle = "#fbfcfd"; g.fill();
    g.lineWidth = 4; g.strokeStyle = "rgba(15,23,42,.12)"; g.stroke();
    g.fillStyle = teinte; g.fillRect(30, hp * 0.18, 10, hp * 0.64);
    g.textAlign = "left"; g.textBaseline = "middle";
    g.fillStyle = "#0f172a";
    const e = echelleTexte();
    let taille = Math.round(hp * Math.min(0.66, (sous ? 0.48 : 0.6) * e));
    g.font = `900 ${taille}px ${POLICE}`;
    while (g.measureText(titre).width > lp - 100 && taille > 26) {
      taille -= 2; g.font = `900 ${taille}px ${POLICE}`;
    }
    g.fillText(titre, 66, sous ? hp * (0.4 - (e - 1) * 0.1) : hp * 0.52, lp - 100);
    if (sous) {
      g.fillStyle = "#64748b";
      g.font = `700 ${Math.round(hp * 0.24 * e)}px ${POLICE}`;
      g.fillText(sous, 68, hp * (0.76 + (e - 1) * 0.1), lp - 100);
    }
  }, points, fine);
}

/* Étiquette collée sur le dessus. Le nom s'écrit le plus gros possible, sur trois lignes au plus : la carte
 * épouse son texte pour laisser voir les tubes autour. */
const DESSUS = 480;   // points de dessin par largeur de boîte
let mesureur = null;
/** Coupe un nom en `n` lignes au plus, après une espace, un tiret, un souligné… `partout` : au milieu d'un mot. */
function couperNom(g, nom, place, n, partout = false) {
  const lignes = [""];
  for (const m of partout ? [...nom] : nom.split(/(?<=[\s_\-\/·,;+])/)) {
    if (g.measureText((lignes.at(-1) + m).trimEnd()).width <= place) lignes[lignes.length - 1] += m;
    else if (lignes.length === n || g.measureText(m.trimEnd()).width > place) return null;
    else lignes.push(m);
  }
  return lignes.map((l) => l.trim()).filter(Boolean);
}
function miseEnPageDessus(titre, sous, large, haut) {
  const g = mesureur ||= document.createElement("canvas").getContext("2d"), e = echelleTexte();
  const police = (t) => { g.font = `900 ${t}px ${POLICE}`; };
  const place = large - 58, bas = sous ? Math.round(27 * e) : 0, marge = 26;
  let choix = null;
  const essayer = (minimum, partout) => {
    for (const [n, plafond] of [[1, 66], [2, 58], [3, 48]]) {
      for (let t = Math.floor(Math.min(plafond * e, (haut - marge - bas) / (n * 1.12))); t >= minimum; t -= 2) {
        police(t);
        const lignes = couperNom(g, titre, place, n, partout);
        if (!lignes) continue;
        // Une ligne de plus doit vraiment grossir l'écriture.
        if (!choix || t > choix.taille * 1.15) choix = { lignes, taille: t };
        break;
      }
    }
  };
  essayer(30, false);
  if (!choix) essayer(22, false);
  if (choix?.lignes.length > 1) {     // lignes de longueurs proches : « Mouse / liver 5 » plutôt que « Mouse liver / 5 »
    police(choix.taille);
    for (let l = place, n = choix.lignes.length, lignes; (lignes = couperNom(g, titre, l, n)); l -= 6) choix.lignes = lignes;
  }
  if (!choix) essayer(22, true);      // un seul mot interminable : il se coupe où il peut
  if (!choix) {
    police(22);
    const partout = !couperNom(g, titre.slice(0, 40), place, 3);
    let s = titre;
    while (s.length > 3 && !couperNom(g, s, place, 3, partout)) s = s.slice(0, -2) + "…";
    choix = { lignes: couperNom(g, s, place, 3, partout) || [s], taille: 22 };
  }
  police(choix.taille);
  const nom = Math.max(...choix.lignes.map((l) => g.measureText(l).width));
  g.font = `700 ${Math.round(21 * e)}px ${POLICE}`;
  const l = Math.round(Math.min(large, Math.max(large * 0.55, 58 + Math.max(nom, sous ? g.measureText(sous).width : 0))));
  return { ...choix, l, h: Math.round(choix.lignes.length * choix.taille * 1.12 + marge + bas), bas };
}

/** Carte à plat au nom de la boîte. `large` et `haut` : la place offerte ; `unite` : largeur d'une boîte. */
export function etiquetteDessus(titre, sous, teinte, { large, haut, unite = BOITE.l, matiere: Matiere = THREE.MeshStandardMaterial, reglages = { roughness: 0.5, alphaTest: 0.5 } }) {
  const k = unite / DESSUS, p = miseEnPageDessus(titre, sous, Math.round(large / k), Math.round(haut / k)), e = echelleTexte();
  const map = toile(`etiquette-dessus|${titre}|${sous}|${teinte}|${p.taille}|${p.lignes.length}`, p.l, p.h, (g) => {
    rectangleArrondi(g, 2, 2, p.l - 4, p.h - 4, 16);
    g.fillStyle = "#fbfcfd"; g.fill();
    g.lineWidth = 2.5; g.strokeStyle = "rgba(15,23,42,.16)"; g.stroke();
    g.fillStyle = teinte; g.fillRect(16, 15, 7, p.h - 30);
    g.textAlign = "left"; g.textBaseline = "middle"; g.fillStyle = "#0f172a"; g.font = `900 ${p.taille}px ${POLICE}`;
    p.lignes.forEach((l, i) => g.fillText(l, 36, 13 + p.taille * 1.12 * (i + 0.5) + 1, p.l - 54));
    if (sous) { g.fillStyle = "#64748b"; g.font = `700 ${Math.round(21 * e)}px ${POLICE}`; g.fillText(sous, 37, p.h - 11 - p.bas / 2, p.l - 54); }
  }, 36_000, 1.75);
  const carte = new THREE.Mesh(new THREE.PlaneGeometry(p.l * k, p.h * k), new Matiere({ map, ...reglages }));
  carte.name = "Étiquette du dessus";
  carte.rotation.x = -Math.PI / 2;
  return carte;
}

// L × P × H fermée, en mm. Les anciennes grilles Falcon 5×5 conservent leurs positions.
export function dimensionsFermees(b) {
  if (b.plaque) {
    const f = formatPlaque(b);
    return f.rayon ? [128.4,86.1,f.H + 2.6] : [127.8,85.5,f.H];
  }
  if (b.falcon) return [145, 145, 127];
  const n = b.capacite || b.positions?.length || 100;
  return n <= 25 ? [135, 90, 32] : n <= 50 ? [211, 85, 35] : [220, 170, 33];
}

export function hauteurBoiteFermee(b) {
  if (b?.horizontal && !b.plaque) return moule(true).h;
  if (!b?.plaque && !b?.falcon && !b?.lames) return BOITE.h;
  const [L, , H] = dimensionsFermees(b);
  return BOITE.l * H / L;
}
/*
 * Cryoboîte en vraies cotes (mm), d'après la photo d'une boîte et les fiches des fabricants :
 *   boîte 81 places   140 × 140 × 52, à peine plus haute qu'un cryotube de 2 mL (48 × 12,5) ;
 *   Falcon couchés    140 × 140 × 40, à peine plus haute qu'un bouchon de 50 mL (33) ; tube 115 × 30.
 * Socle plein au contour lisse, cloisons en relief où les tubes s'enfoncent, capot moulé et dépoli.
 * Les géométries sont partagées par toutes les boîtes, les tubes dessinés en lots.
 */
const { l: largeur, p: profondeur, h: hauteur } = BOITE;
const MM = largeur / 140;
const DEMI_SOCLE = 68.3 * MM, FACE = 137 * MM, DEMI_GRILLE = FACE * 235 / 512;
const EPAISSEUR = 2 * MM;   // fond du socle, et dessus du capot

/** Contour carré à coins arrondis, dans le sens attendu par `loft`. Chaque point porte un ton. */
function contourCarre(demi, rayon) {
  const points = [];
  for (let cote = 0; cote < 4; cote++) {
    const a = cote * Math.PI / 2, ca = Math.cos(a), sa = Math.sin(a);
    const poser = (x, z, ton = 1) => points.push([x * ca - z * sa, x * sa + z * ca, ton]);
    for (let k = 0; k <= 6; k++) {
      const t = -Math.PI / 2 + k * Math.PI / 12;
      poser(demi - rayon + rayon * Math.cos(t), -demi + rayon + rayon * Math.sin(t));
    }
  }
  return points;
}

/** Tend des parois entre des niveaux [échelle, y, opacité] ; `bouchons` ferme le premier et le dernier. */
function loft(contour, niveaux, { bas = false, haut = false } = {}) {
  const sommets = [], teintes = [];
  const point = ([x, z, ton], [e, y, alpha = 1]) => { sommets.push(x * e, y, z * e); teintes.push(ton, ton, ton, alpha); };
  const centre = ([, y, alpha = 1]) => { sommets.push(0, y, 0); teintes.push(1, 1, 1, alpha); };
  contour.forEach((p, i) => {
    const q = contour[(i + 1) % contour.length];
    for (let k = 1; k < niveaux.length; k++) {
      const a = niveaux[k - 1], b = niveaux[k];
      point(p, a); point(p, b); point(q, b); point(p, a); point(q, b); point(q, a);
    }
    const fin = niveaux.at(-1);
    if (bas) { centre(niveaux[0]); point(p, niveaux[0]); point(q, niveaux[0]); }
    if (haut) { centre(fin); point(q, fin); point(p, fin); }
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(sommets, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(teintes, 4));
  g.computeVertexNormals();
  g.addGroup(0, sommets.length / 3, 0);
  return g;
}

/**
 * Paroi moulée d'une boîte de L × P quelconques, dans le style de la boîte à grille fermée : faces lisses et
 * angles ronds. `niveaux` : [débord par rapport à (hx, hz), y, opacité], de bas en haut puis vers l'intérieur.
 */
function paroiMoulee(hx, hz, rayon, niveaux, fermer = {}) {
  const contour = (debord) => {
    const points = [], r = Math.max(0.01, rayon + debord);
    for (let cote = 0; cote < 4; cote++) {
      const long = (cote % 2 ? hz : hx) + debord, loin = (cote % 2 ? hx : hz) + debord;
      const a = cote * Math.PI / 2, ca = Math.cos(a), sa = Math.sin(a);
      const poser = (x, z, ton = 1) => points.push([x * ca - z * sa, x * sa + z * ca, ton]);
      for (let k = 0; k <= 6; k++) {
        const t = -Math.PI / 2 + k * Math.PI / 12;
        poser(long - r + r * Math.cos(t), -loin + r + r * Math.sin(t));
      }
    }
    return points;
  };
  const anneaux = niveaux.map(([debord]) => contour(debord)), n = anneaux[0].length, sommets = [], teintes = [];
  const point = (k, i) => { const [x, z, ton] = anneaux[k][i % n]; sommets.push(x, niveaux[k][1], z); teintes.push(ton, ton, ton, niveaux[k][2] ?? 1); };
  const centre = (k) => { sommets.push(0, niveaux[k][1], 0); teintes.push(1, 1, 1, niveaux[k][2] ?? 1); };
  const fin = niveaux.length - 1;
  for (let i = 0; i < n; i++) {
    for (let k = 1; k <= fin; k++) { point(k - 1, i); point(k, i); point(k, i + 1); point(k - 1, i); point(k, i + 1); point(k - 1, i + 1); }
    if (fermer.bas) { centre(0); point(0, i); point(0, i + 1); }
    if (fermer.haut) { centre(fin); point(fin, i + 1); point(fin, i); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(sommets, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(teintes, 4));
  g.computeVertexNormals();
  g.addGroup(0, sommets.length / 3, 0);
  return g;
}
/** Polypropylène dépoli des capots : sa densité est portée par les sommets de la pièce. */
const depoli = (opacite = 0.88) => new THREE.MeshStandardMaterial({ color: "#dcdef2", roughness: 0.75, transparent: true, opacity: opacite,
  depthWrite: false, vertexColors: true });

/** Pièces d'une boîte fermée, une fois par hauteur : cryoboîte ou, plus basse, boîte à Falcon couchés. */
const moules = new Map();
function moule(couches = false) {
  if (moules.has(couches)) return moules.get(couches);
  const h = couches ? 40 * MM : hauteur, bas = -h / 2, haut = h / 2, fond = bas + EPAISSEUR, bordSocle = haut - EPAISSEUR * 1.4;
  // Le capot descend sur un peu plus de la moitié de la boîte.
  const jonction = bas + h * 0.4;
  const m = { h, fond, haut: haut - EPAISSEUR * 1.1 };
  m.socle = loft(contourCarre(DEMI_SOCLE, 0.055), [[0.97, bas], [0.985, bas + h * 0.025], [1, bordSocle - 0.005],
    [0.994, bordSocle], [0.965, bordSocle], [0.957, bordSocle - 0.005], [0.95, fond]], { bas: true, haut: true });
  m.capot = loft(contourCarre(largeur / 2, 0.03), [[1.002, jonction, 0.95], [1.002, jonction + 0.006, 0.9], [0.998, jonction + 0.008, 0.6],
    [0.99, haut - 0.01, 0.58], [0.988, haut - 0.006, 0.95], [0.98, haut, 0.95], [0.968, haut, 0.6], [0.9, haut, 0.52]], { haut: true });
  // Mode économie : deux pavés arrondis.
  m.socleSimple = new RoundedBoxGeometry(largeur - 0.032, h * 0.965, profondeur - 0.032, 2, 0.024);
  m.socleSimple.translate(0, -h * 0.0175, 0);
  m.socleSimple.clearGroups(); m.socleSimple.addGroup(0, m.socleSimple.attributes.position.count, 0);
  m.capotSimple = new RoundedBoxGeometry(largeur, h * 0.6, profondeur, 2, 0.019);
  m.capotSimple.translate(0, h * 0.2, 0);
  moules.set(couches, m);
  return m;
}
const faceCapot = new THREE.PlaneGeometry(largeur - 0.036, profondeur - 0.036);
const planCapot = new THREE.PlaneGeometry(FACE, FACE);

/** Cloisons d'un format : des lames croisées fusionnées, une géométrie par format. Elles tiennent les
 * tubes sur les deux tiers de leur hauteur ; seul le bouchon et le haut du corps dépassent. */
const HAUTEUR_CLOISONS = 31 * MM;
const cloisonsConnues = new Map();
function cloisons(nl, nc) {
  const cle = `${nl}x${nc}`;
  if (cloisonsConnues.has(cle)) return cloisonsConnues.get(cle);
  const positions = [], normales = [], h = HAUTEUR_CLOISONS, e = Math.min(1.1 * MM, DEMI_GRILLE * 0.16 / Math.max(nl, nc));
  const lame = (l, p, x, z) => {
    const b = new THREE.BoxGeometry(l, h, p).toNonIndexed();
    b.translate(x, moule().fond + h / 2, z);
    positions.push(...b.attributes.position.array); normales.push(...b.attributes.normal.array);
  };
  for (let i = 0; i <= nc; i++) lame(e, 2 * DEMI_GRILLE, -DEMI_GRILLE + 2 * DEMI_GRILLE * i / nc, 0);
  for (let i = 0; i <= nl; i++) lame(2 * DEMI_GRILLE, e, 0, -DEMI_GRILLE + 2 * DEMI_GRILLE * i / nl);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(normales, 3));
  cloisonsConnues.set(cle, g);
  return g;
}

// Formes de tubes allégées, de rayon et de hauteur 1 : le corps, le bouchon et la pastille de son dessus.
const tour = (points, n = 14) => new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), n);
const FORMES_TUBES = {
  vis: { corps: tour([[0, 0], [0.55, 0], [0.8, 0.09], [0.82, 0.8]]),
    bouchon: tour([[0.84, 0.76], [0.98, 0.77], [1, 0.8], [1, 0.95], [0.93, 0.985], [0.7, 0.985], [0.68, 0.97], [0, 0.97]], 18),
    pastille: tour([[0.66, 0.975], [0, 0.976]], 18) },
  pression: { corps: tour([[0, 0], [0.3, 0.02], [0.78, 0.4], [0.82, 0.88]]),
    bouchon: tour([[0.84, 0.88], [1, 0.885], [1, 0.95], [0.95, 0.965], [0.72, 0.965], [0.68, 0.945], [0, 0.945]], 18) },
};
const matCorps = new THREE.MeshStandardMaterial({ color: "#dbe7ec", roughness: 0.4 });
const matBouchon = new THREE.MeshStandardMaterial({ roughness: 0.42 });
const matPastille = new THREE.MeshStandardMaterial({ color: "#f6f8f9", roughness: 0.6 });

/** Tubes debout dans leur case, bouchon juste sous le capot : trois appels de dessin par forme de tube. */
function tubesATravers(b, tubes) {
  if (b.horizontal) return falconsATravers(b, tubes);
  const g = new THREE.Group();
  const nl = b.lignes || 9, nc = b.colonnes || 9;
  const presents = tubes.filter((t) => t.ligne >= 1 && t.colonne >= 1 && t.ligne <= nl && t.colonne <= nc);
  const dx = 2 * DEMI_GRILLE / nc, dz = 2 * DEMI_GRILLE / nl;
  // Cryotube de 2 mL : 12,5 mm au bouchon, 48 mm de haut. Il s'affine si les cases sont plus petites.
  const fond = moule().fond, r = Math.min(Math.min(dx, dz) * 0.45, 6.25 * MM);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
  for (const [genre, forme] of Object.entries(FORMES_TUBES)) {
    const lot = presents.filter((t) => (/pression/i.test(t.type_tube || "") ? "pression" : "vis") === genre);
    if (!lot.length) continue;
    // Un microtube à pression (1,5 ou 2 mL) est plus court : 41 mm.
    const h = (genre === "pression" ? 41 : 48) * MM;
    for (const [piece, geo] of Object.entries(forme)) {
      const m = new THREE.InstancedMesh(geo, { corps: matCorps, bouchon: matBouchon, pastille: matPastille }[piece], lot.length);
      lot.forEach((t, i) => {
        m4.compose(new THREE.Vector3(-DEMI_GRILLE + dx * (t.colonne - 0.5), fond, -DEMI_GRILLE + dz * (t.ligne - 0.5)), q, new THREE.Vector3(r, h, r));
        m.setMatrixAt(i, m4);
        if (piece === "bouchon") m.setColorAt(i, c.set(t.couleur_vue || "#9aa9c8"));
      });
      m.raycast = () => {}; m.userData.inerte = true; g.add(m);
    }
  }
  return g;
}

/** Falcon couchés, à leur vraie taille et tête-bêche : le bouchon de l'un longe le corps de l'autre. */
const berceau = new THREE.BoxGeometry(4 * MM, 11 * MM, 2 * DEMI_GRILLE);
function falconsATravers(b, tubes) {
  const g = new THREE.Group(), n = Math.max(b.capacite || 4, tubes.length), pas = 2 * DEMI_GRILLE / n, { fond } = moule(true);
  const mat = new THREE.MeshStandardMaterial({ color: couleurBoite(b, b), roughness: 0.5 });
  for (const x of [-24, 24]) {
    const m = new THREE.Mesh(berceau, mat);
    m.position.set(x * MM, fond + 5.5 * MM, 0); g.add(m);
  }
  tubes.forEach((t, i) => {
    const petit = /15\s*ml/i.test(t.type_tube || ""), falcon = construireFalcon(t, petit);
    const e = new THREE.Box3().setFromObject(falcon), taille = e.getSize(new THREE.Vector3()), centre = e.getCenter(new THREE.Vector3());
    const k = Math.min((petit ? 120 : 115) * MM / taille.x, pas * 1.06 / taille.z), pose = new THREE.Group();
    pose.scale.setScalar(k);
    // Demi-tour autour de l'axe du tube puis de la verticale : l'étiquette reste lisible du dessus.
    if (i % 2) pose.rotation.y = Math.PI;
    falcon.position.sub(centre);
    pose.add(falcon);
    pose.position.set(0, fond + taille.y * k / 2 + 0.5 * MM, -DEMI_GRILLE + pas * (i + 0.5));
    g.add(pose);
  });
  g.traverse((o) => { o.raycast = () => {}; delete o.userData.cible; o.userData.inerte = true; });
  return g;
}

/** Repères du capot. Une seule texture par format. `traits` : quadrillage dessiné (mode économie). */
function quadrillage(b, traits = true) {
  // Sans grille (compartiments, boîte non ordonnée) : le capot reste nu.
  const nue = b.genre !== "grille", nl = nue ? 1 : b.lignes || 9, nc = nue ? 1 : b.colonnes || 9, reperes = !b.horizontal && !nue;
  return toile(`croisillons|${nl}|${nc}|${traits}|${reperes}`, 512, 512, (g) => {
    // Capot moulé (sans traits) : lettres au bord, chacune en face de sa rangée de tubes.
    const m = traits ? 30 : 21, cote = 512 - 2 * m, bord = traits ? 496 : 499;
    const dx = cote / nc, dy = cote / nl;
    g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `800 ${Math.min(traits ? 23 : 21, dx * 0.75, dy * 0.9)}px ${POLICE}`;
    for (let i = 0; i <= nc; i++) {
      g.fillStyle = "rgba(255,255,255,.19)";
      if (traits) g.fillRect(29 + dx * i, 30, 2, 452);
      g.fillStyle = "#fff";
      if (reperes && i < nc) g.fillText(i + 1, m + dx * (i + 0.5), bord);
    }
    for (let i = 0; i <= nl; i++) {
      g.fillStyle = "rgba(255,255,255,.19)";
      if (traits) g.fillRect(30, 29 + dy * i, 452, 2);
      g.fillStyle = "#fff";
      if (reperes && i < nl) g.fillText(i < 26 ? String.fromCharCode(65 + i) : i + 1, bord, m + dy * (i + 0.5));
    }
    if (!traits) return;
    rectangleArrondi(g, 2, 2, 508, 508, 14);
    g.strokeStyle = "rgba(255,255,255,.7)"; g.lineWidth = 4; g.stroke();
  });
}

/** Ancienne boîte compartimentée pour tubes de 15 et 50 mL : lue comme une boîte à Falcon, 4 cases par rangée. */
function enFalcon(b, tubes) {
  if (b.genre !== "compartiments" || !b.falcon) return [b, tubes];
  const place = (n) => ({ ligne: Math.ceil(n / 4), colonne: (n - 1) % 4 + 1 });
  const positions = b.positions.map((p, i) => ({ ...p, ...place(i + 1) }));
  return [{ ...b, genre: "grille", mixte: true, colonnes: 4, lignes: Math.ceil(b.positions.length / 4), positions },
    tubes.map((t) => ({ ...t, ...place(t.colonne || 1) }))];
}

/** Une plaque fermée coûte cher à former et se répète : on la forme une fois, chaque boîte en reçoit une copie avec ses matières à elle. */
const plaquesFermees = new Map();
autresCaches.add(plaquesFermees);
function plaqueFermee(b) {
  const cle = `${b.plaque}|${b.positions?.length || b.capacite}`;
  if (!plaquesFermees.has(cle)) plaquesFermees.set(cle, formatPlaque(b).modele());
  const copie = plaquesFermees.get(cle).clone(true), propres = new Map();
  const propre = (m) => propres.get(m) || propres.set(m, m.clone()).get(m);
  copie.traverse((o) => { if (o.material) o.material = Array.isArray(o.material) ? o.material.map(propre) : propre(o.material); });
  return copie;
}

export function construireBoite(b, tubes = [], { aTravers = false } = {}) {
  [b, tubes] = enFalcon(b, tubes);
  if (b.plaque) {
    // Même modèle à puits que la vue ouverte, avec une seule cible de sélection pour tout le rack.
    const [L,P,H] = dimensionsFermees(b);
    const m = new THREE.Mesh(new THREE.BoxGeometry(L,H,P),new THREE.MeshBasicMaterial({visible:false}));
    m.scale.setScalar(BOITE.l / L);
    const plaque = plaqueFermee(b);
    plaque.scale.setScalar(20); // culture.js utilise une unité pour 20 mm
    plaque.position.y = -H/2;
    const avant = new THREE.Mesh(new THREE.PlaneGeometry(64,9),new THREE.MeshBasicMaterial({
      map:textureEtiquetteAvant(b.contenu || "", "", b.couleur || "#388492", 640,90), alphaTest:0.5 }));
    avant.scale.setScalar(1.2);
    avant.position.set(0,0,P/2+0.35);
    m.add(plaque,avant);
    if (b.contenu) {
      const dessus = etiquetteDessus(b.contenu, "", b.couleur || "#388492", { large: L * 0.78, haut: P * 0.42, unite: L });
      dessus.position.y = H / 2 + 0.6;
      m.add(dessus);
    }
    return m;
  }
  if (b.sachet) return construireSachetFerme(b);
  if (b.lames || b.falcon) return boiteMoulee(b, tubes);
  const couleur = b.couleur || (b.horizontal ? couleurBoite(b, b) : "#2459c4");
  // Hors mode économie : socle lisse, grille en relief et tubes devinés sous un capot dépoli.
  const detaille = aTravers || !globalThis.Vue3D?.economie?.();
  const paroi = new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.42, vertexColors: detaille });
  // Polypropylène dépoli : la grille et les tubes se devinent, sans l'effet d'une vitre. Le capot
  // moulé porte sa densité dans ses sommets (lèvre et arrondis plus opaques que les faces).
  const verre = new THREE.MeshStandardMaterial({ color: detaille ? "#dcdef2" : "#e3e6f6", roughness: detaille ? 0.75 : 0.5,
    transparent: true, opacity: detaille ? 0.88 : 0.5, depthWrite: false, vertexColors: detaille });
  const reperes = new THREE.MeshBasicMaterial({ map: quadrillage(b, !detaille), transparent: true, depthWrite: false });
  // La recherche et les déplacements rétablissent ces opacités après l'estompage.
  verre.userData.opacite = verre.opacity;
  reperes.userData.opacite = 0.95;
  reperes.opacity = reperes.userData.opacite;
  const infos = [b.empruntee && `↗ ${b.emprunteur}`, b.remplissage, b.risque && `⚠ ${b.risque}`].filter(Boolean).join(" · ");
  const lp = Math.min(860, Math.max(260, 110 + (b.contenu || "").length * (infos ? 47 : 56), 110 + infos.length * 22));
  const avant = new THREE.MeshStandardMaterial({ map: textureEtiquetteAvant(b.contenu || "", infos, couleur, lp, 144, 50_000, 1.3),
    roughness: 0.5, alphaTest: 0.5 });
  const mats = [paroi, verre, reperes, avant];
  const formes = moule(Boolean(b.horizontal)), hauteur = formes.h;
  const m = new THREE.Mesh(detaille ? formes.socle : formes.socleSimple, mats);
  m.castShadow = m.receiveShadow = true;
  if (detaille) {
    if (!b.horizontal && b.genre === "grille") {
      const grille = new THREE.Mesh(cloisons(b.lignes || 9, b.colonnes || 9), new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.55 }));
      grille.raycast = () => {};
      m.add(grille);
    }
    m.add(tubesATravers(b, tubes));
  }
  const vitre = new THREE.Mesh(detaille ? formes.capot : formes.capotSimple, verre);
  const plan = new THREE.Mesh(detaille ? planCapot : faceCapot, reperes);
  plan.rotation.x = -Math.PI / 2;
  plan.position.y = hauteur / 2 + 0.001;
  plan.renderOrder = 1;
  m.add(vitre, plan);
  if (b.contenu || infos) {
    const etiquetteAvant = new THREE.Mesh(new THREE.PlaneGeometry(lp * 0.00086, 0.124), avant);
    etiquetteAvant.scale.setScalar(Math.min(1.05, hauteur * 0.385 / 0.124));
    etiquetteAvant.position.set(0, -hauteur * 0.29, profondeur / 2 - 0.006);
    const dessus = etiquetteDessus(b.contenu || "", infos, couleur, { large: largeur * 0.82, haut: profondeur * 0.42 });
    dessus.position.y = hauteur / 2 + 0.003;
    mats.push(dessus.material);
    m.add(etiquetteAvant, dessus);
  }
  if (b.precieuse) {
    const cadre = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(BOITE.l + 0.02, hauteur + 0.04, BOITE.p + 0.02)),
                                         new THREE.LineBasicMaterial({ color: "#dc2626" }));
    cadre.position.y = 0.015;
    cadre.raycast = () => {};
    m.add(cadre);
  }
  m.userData.couleur = couleur;
  return m;
}

// Géométrie en millimètres, mise à l'échelle uniformément dans la case de la vue d'ensemble.
function boiteMoulee(b, tubes) {
  const [L, P, H] = dimensionsFermees(b);
  const couleur = couleurBoite(b, b);
  const teinte = "#" + new THREE.Color(couleur).multiplyScalar(0.58).getHexString();
  const plastique = new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.33 });
  const base = new THREE.MeshStandardMaterial({ color: teinte, roughness: 0.42 });
  const h = b.lames ? H * 0.62 : 92;
  const geo = new RoundedBoxGeometry(L - 4, h, P - 6, 3, 1.8);
  geo.translate(0, (h - H) / 2, 0);
  const corps = new THREE.Mesh(geo, plastique);
  corps.userData.couleur = couleur;
  corps.userData.dimensionsMm = [L, P, H];
  corps.scale.setScalar(BOITE.l / L);
  corps.castShadow = corps.receiveShadow = true;
  const pieces = new THREE.Group();
  pieces.position.y = -H / 2;
  corps.add(pieces);
  if (b.lames) {
    piece(pieces, base, L-3, 1.1, P-5, 0, h, 0, 0.45);
    piece(pieces, plastique, L, H-h-1.5, P-4, 0, (H+h-0.3)/2, 0, 1.6);
    // Cadre moulé sur le couvercle, deux charnières et étrier métallique à l'avant.
    for (const z of [-1, 1]) {
      piece(pieces, plastique, L-14, 0.9, 1.2, 0, H-0.45, z*(P/2-8), 0.4);
      piece(pieces, plastique, 1.2, 0.9, P-16, z*(L/2-7), H-0.45, 0, 0.4);
      piece(pieces, base, 24, 4, 4, z*L*0.31, h, 2-P/2, 1.8);
    }
    const acier = new THREE.MeshStandardMaterial({ color: 0xd3dae0, metalness: 0.72, roughness: 0.23 });
    for (const x of [-7,7]) piece(pieces, acier, 2, 12, 2, x, h-2, P/2-1, 0.8);
    for (const y of [h-8,h+4]) piece(pieces, acier, 17, 2, 2, 0, y, P/2-1, 0.85);
    piece(pieces, acier, 11, 6, 2.8, 0, h-4, P/2-1.5, 0.6);
  } else {
    // Socle en retrait, collerette du panier et languette.
    piece(pieces, plastique, 144, 43, 144, 0, 70.5, 0, 2);
    piece(pieces, base, 143, 1.4, 143, 0, 49, 0, 0.6);
    piece(pieces, plastique, 26, 19, 3, 0, 37, 71, 1.45);
    const n = b.colonnes || (b.falcon === "15" ? 6 : 4), lignes = b.lignes || n;
    const grille = toile(`panier|${couleur}|${n}|${lignes}`, 512, 512, (g) => {
      g.fillStyle = couleur; g.fillRect(0,0,512,512);
      for (let j=0; j<lignes; j++) for (let i=0; i<n; i++) {
        const w = 512/n, d = 512/lignes;
        g.fillStyle = teinte; g.fillRect(i*w+4,j*d+4,w-8,d-8);
        g.fillStyle = "#0006"; g.fillRect(i*w+6,j*d+6,w-12,d-12);
        g.fillStyle = "white"; g.font = "bold 11px sans-serif";
        g.fillText(String(j*n+i+1), i*w+4, j*d+14);
      }
    });
    const insert = new THREE.Mesh(new THREE.PlaneGeometry(139,139), new THREE.MeshStandardMaterial({map:grille}));
    insert.rotation.x = -Math.PI/2; insert.position.y = h+0.15; pieces.add(insert);
    // Deux lots instanciés pour ne dessiner que les tubes réellement présents.
    const rayon = Math.min(b.falcon === "15" ? 10 : 16, 67 / Math.max(n,lignes));
    for (const bouchon of [false,true]) if (tubes.length) {
      const lot = new THREE.InstancedMesh(new THREE.CylinderGeometry(rayon*(bouchon?1:0.83),rayon*(bouchon?1:0.83),
        bouchon?14:15,32), new THREE.MeshStandardMaterial({roughness:0.34}), tubes.length);
      tubes.forEach((t,i) => {
        lot.setMatrixAt(i,new THREE.Matrix4().makeTranslation(140*((t.colonne-0.5)/n-0.5),
          bouchon?114:99.5,140*((t.ligne-0.5)/lignes-0.5)));
        lot.setColorAt(i,new THREE.Color(bouchon ? t.couleur_vue || "#2459c4" : "#c2dae4"));
      });
      pieces.add(lot);
    }
    // Même capot dépoli que les boîtes à grille.
    const verre = new THREE.MeshStandardMaterial({color:0xe3e6f6,roughness:0.55,transparent:true,
      opacity:0.4,depthWrite:false});
    verre.userData.opacite = verre.opacity;
    const vitre = piece(pieces, verre, L, 48, P, 0, H-24, 0, 2);
    vitre.renderOrder = 2;
    const aretes = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(L,48,P)),
      new THREE.LineBasicMaterial({color:0xe9f5ff,transparent:true,opacity:0.7}));
    aretes.position.copy(vitre.position); pieces.add(aretes);
  }
  const infos = [b.empruntee && `↗ ${b.emprunteur}`,b.remplissage,b.risque && `⚠ ${b.risque}`].filter(Boolean).join(" · ");
  const barre = b.precieuse ? "#dc2626" : teinte;
  if (!b.lames) {
    const etiquette = new THREE.Mesh(new THREE.PlaneGeometry(L*0.56,L*0.56*150/520),
      new THREE.MeshStandardMaterial({map:textureEtiquetteAvant(b.contenu || "",infos,barre,520,150),alphaTest:0.5}));
    etiquette.position.set(0,66,P/2-0.35);
    pieces.add(etiquette);
  }
  if (b.contenu || infos) {
    const dessus = etiquetteDessus(b.contenu || "", infos, barre, { large: L * 0.82, haut: Math.min(L * 0.42, P * 0.62), unite: L });
    dessus.position.y = b.lames ? H - 0.84 : H + 0.5;
    pieces.add(dessus);
  }
  // Les six faces utilisent le même plastique. Les autres matériaux suivent la sélection de la boîte.
  const mats = Array(6).fill(plastique);
  pieces.traverse((o) => { if (o.isMesh && !mats.includes(o.material)) mats.push(o.material); });
  corps.material = mats;
  return corps;
}

// --- Construction de la boîte ouverte ---------------------------------------------------------

/** Positions d'une boîte en coordonnées de grille : [{texte, x, z, tube}]. */
export function disposer(b, tubes) {
  [b, tubes] = enFalcon(b, tubes);
  const parTexte = new Map(tubes.map((t) => [t.position, t]));
  if (b.lames && b.positions.length) {
    // Boîte à lames : des rangées de 50 fentes au plus, chaque lame debout sur sa tranche. Une boîte de
    // 100 lames est ainsi faite de deux rangées de 50 côte à côte, comme deux boîtes de 50 accolées.
    const lignes = Math.ceil(b.positions.length / 50), colonnes = Math.ceil(b.positions.length / lignes);
    const [l, p] = dimensionsFermees(b);
    const pasX = ((3.3 * lignes + 0.3) * l / p - 0.3) / colonnes;
    return { cellule: 1, pasX, pasZ: 3.3, colonnes, lignes, lames: true,
             positions: b.positions.map((p, i) => ({ texte: p.texte, colonne: i % colonnes, ligne: Math.floor(i / colonnes),
               tube: parTexte.get(p.texte) })) };
  }
  if (b.positions.length && b.genre === "grille" && b.falcon) {
    // Falcon debout : une case un peu plus large que le tube (17 mm dans 24 mm, 30 mm dans 35 mm).
    return { cellule: b.falcon === "15" ? (b.colonnes === 6 ? 0.65 : 0.82) : 1.0, colonnes: b.colonnes, falcon: b.falcon, mixte: b.mixte,
             lignes: Math.max(...b.positions.map((p) => p.ligne)),
             positions: b.positions.map((p) => ({ texte: p.texte, colonne: p.colonne - 1, ligne: p.ligne - 1, tube: parTexte.get(p.texte) })) };
  }
  if (b.positions.length && b.genre === "grille") {
    return { cellule: 1, colonnes: b.colonnes,
             lignes: Math.max(...b.positions.map((p) => p.ligne)),
             positions: b.positions.map((p) => ({ texte: p.texte, colonne: p.colonne - 1, ligne: p.ligne - 1, tube: parTexte.get(p.texte) })) };
  }
  if (b.positions.length) {
    // Compartiments numérotés : quatre par rangée, plus larges.
    const n = b.positions.length, colonnes = Math.min(4, n);
    return { cellule: 1.8, colonnes, lignes: Math.ceil(n / colonnes), compartiments: true,
             positions: b.positions.map((p, i) => ({ texte: p.texte, colonne: i % colonnes, ligne: Math.floor(i / colonnes), tube: parTexte.get(p.texte) })) };
  }
  if (b.horizontal) {
    // Falcon couchés de gauche à droite, les uns derrière les autres : on lit leur étiquette.
    const positions = Array.from({ length: Math.max(b.capacite || 4, tubes.length) }, (_, i) => ({
      texte: String(i + 1), colonne: 0, ligne: i, tube: tubes[i] || null,
    }));
    return { cellule: 1, pasX: 4.3, pasZ: 1.05, colonnes: 1, lignes: positions.length,
      libre: true, horizontal: true, positions };
  }
  // Non ordonnée : les tubes se rangent les uns après les autres.
  const n = Math.max(1, tubes.length), colonnes = Math.max(3, Math.ceil(Math.sqrt(n)));
  return { cellule: 1, colonnes, lignes: Math.max(3, Math.ceil(n / colonnes)), libre: true,
           positions: tubes.map((t, i) => ({ texte: t.position || t.nom, colonne: i % colonnes, ligne: Math.floor(i / colonnes), tube: t })) };
}

const POLICE = "ui-rounded, 'SF Pro Rounded', 'Avenir Next', system-ui, sans-serif";

/** Couleur du boîtier : celle choisie, sinon celle du format. */
export function couleurBoite(b, plan = {}) {
  return b.couleur || (plan.falcon === "15" ? "#4a9bef" : plan.falcon ? "#2459c4"
    : plan.horizontal ? "#4a9bef" : plan.lames ? "#33509b" : "#5b86c9");
}

export function texturePlanBoite(b, tubes, plan) {
  const aspect = plan
    ? (plan.colonnes * (plan.pasX || plan.cellule)) / (plan.lignes * (plan.pasZ || plan.cellule))
    : 1.4;
  // Dessin en 1200 points de large, rendu deux fois plus fin pour rester net de près.
  // Hauteur au rapport réel du couvercle : un couvercle long (boîte à lames) n'écrase plus le texte.
  const W = 1200, H = Math.max(plan?.lames ? 420 : 850, Math.min(1600, Math.round(W / aspect)));
  const { c, g } = creerToile(W, H, 800_000);
  // Même style que l'étiquette avant : cartes blanches arrondies, écriture très grasse.
  const accent = "#" + new THREE.Color(couleurBoite(b, plan)).multiplyScalar(0.58).getHexString();
  g.fillStyle = "#e9eef2"; g.fillRect(0, 0, W, H);
  rectangleArrondi(g, 24, 20, W - 48, 100, 30);
  g.fillStyle = "#fbfcfd"; g.fill();
  g.lineWidth = 3; g.strokeStyle = "rgba(15,23,42,.1)"; g.stroke();
  g.fillStyle = accent; g.fillRect(52, 44, 10, 52);
  g.fillStyle = "#0f172a"; g.textAlign = "left"; g.textBaseline = "middle";
  g.font = `900 50px ${POLICE}`;
  g.fillText(b.contenu || traduire("Nouvelle boîte"), 86, 71, 700);
  g.fillStyle = "#64748b"; g.font = `700 28px ${POLICE}`;
  const detail = `${b.adresse} · ${tubes.length}${b.capacite ? ` / ${b.capacite}` : ""}`;
  g.textAlign="right";g.fillText(detail,W-56,71,360);g.textAlign="left";
  const x0 = 24, y0 = 138, largeur = W - 48, hauteur = H - y0 - 24;
  const parPosition = new Map(tubes.map((t) => [t.position, t]));
  // Un nom trop long pour sa case laisse la place au texte écrit sur le dessus du tube, s'il y en a un.
  const nomCourt = (tube, place) => String((g.measureText(tube.nom || "").width > place && tube.champs?.personnel_dessus) || tube.nom || "").trim();
  const dessinerCase = (x, y, w, h, repere, tube) => {
    if (b.genre === "grille") {
      const rayon = Math.min(w, h) * 0.45, cx = x + w / 2, cy = y + h / 2;
      g.beginPath(); g.arc(cx, cy, rayon, 0, Math.PI * 2);
      g.fillStyle = tube ? "#fff" : "#dfe6eb"; g.fill();
      g.lineWidth = rayon * 0.07;
      g.strokeStyle = tube?.couleur_vue || etat.bouchons?.[tube?.bouchon] || "#bdcbd5"; g.stroke();
      g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#52677b";
      g.font = `700 ${rayon * 0.31}px ${POLICE}`;
      g.fillText(repere, cx, cy - (tube ? rayon * 0.45 : 0), rayon * 1.2);
      if (tube) {
        g.fillStyle = "#0f172a"; g.font = `800 ${rayon * 0.39}px ${POLICE}`;
        g.fillText(nomCourt(tube, rayon * 1.72), cx, cy + rayon * 0.13, rayon * 1.72);
      }
      return;
    }
    const ecart = Math.max(3, Math.min(7, w * 0.03)), r = Math.min(22, h / 5, w / 5);
    rectangleArrondi(g, x + ecart, y + ecart, w - 2 * ecart, h - 2 * ecart, r);
    g.fillStyle = tube ? "#fbfcfd" : "#dfe6eb"; g.fill();
    if (tube) { g.lineWidth = 2; g.strokeStyle = "rgba(15,23,42,.12)"; g.stroke(); }
    const marge = Math.max(6, Math.min(14, w * 0.06));
    // Repère de la case dans une petite pilule sombre, comme dans la boîte.
    const tailleRepere = Math.max(11, Math.min(18, h * 0.16));
    g.font = `800 ${tailleRepere}px ${POLICE}`;
    const lr = Math.min(w - 2 * marge, g.measureText(repere || "").width + tailleRepere * 1.1), hr = tailleRepere * 1.45;
    if (repere) {
      rectangleArrondi(g, x + marge, y + marge, lr, hr, hr / 2);
      g.fillStyle = tube ? "#111827" : "#94a3b8"; g.fill();
      g.fillStyle = "#ffffff"; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(repere, x + marge + lr / 2, y + marge + hr / 2 + 1, lr - 4);
    }
    if (!tube) return;
    const couleur = tube.couleur_vue || etat.bouchons?.[tube.bouchon] || "";
    if (couleur) {
      g.beginPath(); g.fillStyle = couleur;
      g.arc(x + w - marge - hr / 2, y + marge + hr / 2, hr * 0.38, 0, Math.PI * 2); g.fill();
      g.strokeStyle = "rgba(15,23,42,.35)"; g.lineWidth = 1.5; g.stroke();
    }
    // Nom du tube aussi grand que la case le permet, condensé plutôt que tronqué.
    let taille = Math.max(12, Math.min(40, h * 0.34));
    g.font = `900 ${taille}px ${POLICE}`;
    const nom = nomCourt(tube, w - marge * 2);
    while (taille > 14 && g.measureText(nom).width > (w - marge * 2) * 1.08) {
      taille -= 1; g.font = `900 ${taille}px ${POLICE}`;
    }
    g.fillStyle = "#0f172a"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(nom, x + w / 2, y + marge + hr + (h - marge - hr) / 2 - ecart / 2, Math.max(8, w - marge * 2));
  };

  if (plan?.lames) {
    // Boîte à lames : une bande par fente, dans l'ordre des lames, numérotée 1, 2, 3…
    // Le nom s'écrit en long, comme sur la partie dépolie de la lame.
    // Boîte de 100 lames : deux rangées de 50 l'une derrière l'autre, comme deux boîtes de 50 accolées.
    const n = plan.colonnes, cw = largeur / n, hRangee = hauteur / plan.lignes, y0Plan = y0;
    plan.positions.forEach((p, i) => {
      const x = x0 + p.colonne * cw, tube = p.tube;
      const y0 = y0Plan + p.ligne * hRangee, hauteur = hRangee - (plan.lignes > 1 ? 6 : 0);
      g.fillStyle = tube ? "#ffffff" : i % 5 === 4 ? "#d9e6ea" : "#e6eef1";
      g.fillRect(x + 1, y0, cw - 2, hauteur);
      g.fillStyle = "#334155"; g.textAlign = "center"; g.textBaseline = "top";
      g.font = `700 ${Math.min(22, cw * 0.62)}px system-ui, sans-serif`;
      g.fillText(String(i + 1), x + cw / 2, y0 + 6, cw - 2);
      if (!tube) return;
      const couleur = tube.couleur_vue || etat.bouchons?.[tube.bouchon] || "";
      if (couleur) { g.fillStyle = couleur; g.fillRect(x + 3, y0 + hauteur - 14, cw - 6, 10); }
      g.save(); g.translate(x + cw / 2, y0 + 36 + (hauteur - 60) / 2); g.rotate(-Math.PI / 2);
      let taille = Math.min(30, cw * 0.7);
      g.font = `700 ${taille}px system-ui, sans-serif`;
      const nom = nomCourt(tube, hauteur - 70);
      while (taille > 11 && g.measureText(nom).width > hauteur - 70) {
        taille -= 1; g.font = `700 ${taille}px system-ui, sans-serif`;
      }
      g.fillStyle = "#000000"; g.textBaseline = "middle";
      g.fillText(nom, 0, 0, hauteur - 70);
      g.restore();
    });
  } else if (b.genre === "grille" && b.positions.length) {
    const colonnes = Math.max(1, b.colonnes || 1);
    const lignes = Math.max(1, b.lignes || 1);
    const cw = largeur / colonnes, ch = hauteur / lignes;
    for (const p of b.positions) dessinerCase(x0 + (p.colonne - 1) * cw, y0 + (p.ligne - 1) * ch,
      cw, ch, p.texte, parPosition.get(p.texte));
  } else {
    const nombre = b.capacite || tubes.length;
    if (nombre) {
      const colonnes = b.horizontal ? 1 : Math.min(4, Math.max(2, Math.ceil(Math.sqrt(nombre))));
      const lignes = Math.max(1, Math.ceil(nombre / colonnes));
      const cw = largeur / colonnes, ch = hauteur / lignes;
      const positions = b.positions.length ? b.positions : [];
      for (let i = 0; i < nombre; i++) {
        const tube = positions.length ? parPosition.get(positions[i]?.texte) : tubes[i];
        const repere = positions[i]?.texte || String(i + 1);
        dessinerCase(x0 + (i % colonnes) * cw, y0 + Math.floor(i / colonnes) * ch, cw, ch, repere, tube);
      }
    } else if (tubes.length) {
      const colonnes = Math.min(4, Math.max(2, Math.ceil(Math.sqrt(tubes.length))));
      const lignes = Math.ceil(tubes.length / colonnes), cw = largeur / colonnes, ch = hauteur / lignes;
      tubes.forEach((tube, i) => dessinerCase(x0 + (i % colonnes) * cw,
        y0 + Math.floor(i / colonnes) * ch, cw, ch, String(i + 1), tube));
    } else {
      g.fillStyle = "#64748b"; g.font = "500 28px system-ui, sans-serif";
      g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(traduire("Aucun tube rangé"), W / 2, y0 + hauteur / 2);
    }
  }
  const texture = new THREE.CanvasTexture(c);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = anisotropieMax();
  return texture;
}

/** La même étiquette que sur la boîte fermée, pour le dessus du couvercle d'une boîte ouverte de L × P. */
function etiquetteCouvercle(b, teinte, L, P) {
  const carte = etiquetteDessus(b.contenu, b.plaque ? "" : b.remplissage || "", teinte, { large: L * (b.plaque ? 0.78 : 0.82),
    haut: b.plaque ? P * 0.42 : Math.min(L * 0.42, P * 0.62), unite: L,
    matiere: THREE.MeshBasicMaterial, reglages: { transparent: true, toneMapped: false } });
  carte.renderOrder = 5;
  carte.raycast = () => {};
  return carte;
}

/**
 * Boîte ouverte, centrée sur l'origine : parois, croisillons, repères, couvercle à charnière
 * avec son plan, positions et tubes. Les parties cliquables sont déclarées par cliquable().
 */
export function fabriquerBoiteOuverte(b, tubes) {
  if (b.sachet) return fabriquerSachet(b);
  // Plaque de culture : une vraie plaque à puits, pas une boîte à tubes.
  if (b.plaque && b.positions.length) {
    const p = fabriquerPlaqueOuverte(b, tubes);
    if (p.couvercle && b.contenu) {
      const carte = etiquetteCouvercle(b, b.couleur || "#388492", p.L, p.P);
      p.groupe.updateMatrixWorld(true);
      carte.position.set(0, new THREE.Box3().setFromObject(p.couvercle).max.y - p.charniere.position.y + 0.012, -p.charniere.position.z);
      p.charniere.add(carte);
    }
    return p;
  }
  // Falcon de 50 mL rempli de microtubes de 0,5 mL : il s'ouvre et les tubes flottent autour.
  if (b.falcon_contenant) return fabriquerFalconContenant(b, tubes);
  const plan = disposer(b, tubes);
  const c = plan.cellule, pasX = plan.pasX || c, pasZ = plan.pasZ || c;
  const L = plan.colonnes * pasX, P = plan.lignes * pasZ;
  // Boîte à Falcon : parois aux trois quarts du tube, bouchons qui dépassent sous le couvercle.
  // b.hauteur : boîte haute (3 pouces) ; sinon hauteur selon le genre.
  const hauteur = b.hauteur || (plan.falcon ? FALCON_DEBOUT.paroi : plan.lames ? 0.72 : plan.horizontal ? 0.69 : plan.compartiments ? 3.2 : 2.2);
  const couleur = couleurBoite(b, plan);
  // Dessus des cloisons : dans une boîte à grille il reste un peu sous le bord, comme boîte fermée.
  const hautGrille = hauteur * (plan.falcon ? 0.97 : 0.84);
  const groupe = new THREE.Group();
  // Centrer la boîte sur l'origine.
  groupe.position.set(-L / 2, 0, P / 2);

  // L'extérieur est celui de la boîte fermée du même genre : socle lisse et capot dépoli des boîtes à grille et
  // à Falcon couchés ; socle en retrait, collerette et languette des boîtes à Falcon debout.
  const collerette = Boolean(plan.falcon), moulee = !plan.lames;
  const clair = "#" + new THREE.Color(couleur).lerp(new THREE.Color("#ffffff"), 0.3).getHexString();
  const paroi = matiere(couleur, { roughness: 0.36 });
  const bord = matiere("#e4edf0",{roughness:0.32});
  const acier = matiere("#b8c5cc",{metalness:0.82,roughness:0.26});
  const graphite = matiere("#254356",{roughness:0.41});
  const teinte = "#"+new THREE.Color(couleur).multiplyScalar(0.58).getHexString();
  // Boîte moulée : le fond se loge dans le cadre, qui descend jusqu'en bas.
  const fondBoite = pave(L, 0.12, P, paroi);
  fondBoite.position.set(L / 2, -0.06, -P / 2);
  groupe.add(fondBoite);
  // Boîte sans positions : cliquer au fond prépare l'ajout d'un tube.
  if (plan.libre && !plan.horizontal) cliquable(fondBoite, { type: "ajout", texte: traduire("+ Ajouter un tube") });
  if (collerette) {
    // Mêmes pièces que `boiteMoulee`, en millimètres ramenés à cette boîte (panier de 140 mm, haut de 92).
    const s = L / 140, k = hauteur / 92, plastique = matiere(couleur, { roughness: 0.33 }), base = matiere(teinte, { roughness: 0.42 });
    const paroiLisse = (niveaux, mat, fermer) => {
      const m = new THREE.Mesh(paroiMoulee(L / 2, P / 2, 0.05, niveaux, fermer), mat);
      m.position.set(L / 2, 0, -P / 2); m.castShadow = m.receiveShadow = true; groupe.add(m);
    };
    paroiLisse([[0.03, -0.12], [0.06, -0.08], [0.06, 49 * k]], plastique, { bas: true });
    paroiLisse([[0.05, 48.3 * k], [0.095, 48.3 * k], [0.095, 49.7 * k], [0.05, 49.7 * k]], base);
    paroiLisse([[0.05, 49.7 * k], [0.11, 49.7 * k], [0.13, 51 * k], [0.13, hauteur - 0.03], [0.1, hauteur], [0.02, hauteur], [0, hauteur - 0.02], [0, 0]], plastique);
    piece(groupe, plastique, 26 * s, 19 * k, 0.1, L / 2, 37 * k, 0.09, 0.04);
  } else if (moulee) {
    const socle = new THREE.Mesh(paroiMoulee(L / 2, P / 2, 0.06, [[0.09, -0.12], [0.12, -0.07], [0.15, hauteur - 0.02], [0.135, hauteur],
      [0.02, hauteur], [0, hauteur - 0.02], [0, 0]], { bas: true }),
      new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.42, vertexColors: true }));
    socle.position.set(L / 2, 0, -P / 2);
    socle.castShadow = socle.receiveShadow = true;
    groupe.add(socle);
  } else {
    // Boîtier moulé d'un seul bloc : un cadre aux angles arrondis, sans joints ni lèvre rapportée.
    const e = 0.15, r = 0.2;
    const cadre = new THREE.Shape();
    rectangleTrace(cadre, -e, -e, L + 2 * e, P + 2 * e, r);
    const creux = new THREE.Path();
    rectangleTrace(creux, 0, 0, L, P, 0.05);
    cadre.holes.push(creux);
    const forme = new THREE.ExtrudeGeometry(cadre, { depth: hauteur + 0.12 - 0.04, bevelEnabled: true, bevelThickness: 0.02,
      bevelSize: 0.02, bevelSegments: 3, curveSegments: 10 });
    forme.rotateX(-Math.PI / 2);
    const bloc = new THREE.Mesh(forme, paroi);
    bloc.position.y = -0.12 + 0.02;
    bloc.castShadow = bloc.receiveShadow = true;
    groupe.add(bloc);
  }
  // Axes de la charnière.
  if (!moulee) for(const x of [0.19*L,0.81*L]){
    const axe=new THREE.Mesh(new THREE.CylinderGeometry(0.086,0.086,Math.min(0.67,L*0.32),20),acier);
    axe.rotation.z=Math.PI/2;
    axe.position.set(x,hauteur,-P-0.155);
    groupe.add(axe);
  }
  {
    // Étiquette avant aux coins arrondis, écriture très grasse.
    // Boîte basse : étiquette plus haute et plus courte, pour garder une écriture lisible.
    const basse = hauteur < 1, l = collerette ? L * 0.58 : Math.min(L * 0.8, 3.8, basse ? hauteur * 3.2 : 9);
    const h = collerette ? l * 150 / 520 : Math.min(hauteur * (basse ? 0.7 : 0.58), l / 3);
    const lp = 720, hp = Math.round(lp * h / l);
    const titre = b.contenu || traduire("Nouvelle boîte"), sous = b.adresse || "";
    const tex = textureEtiquetteAvant(titre, sous, teinte, lp, hp, 300_000);   // vue de près
    const plaque = new THREE.Mesh(new THREE.PlaneGeometry(l, h),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false }));
    plaque.position.set(L / 2, hauteur * (collerette ? 0.74 : 0.5), 0.176);   // Falcon debout : sur la collerette
    groupe.add(plaque);
  }
  const traitsNoirs = [], EP_NOIR = 0.075;
  if (plan.horizontal) {
    // Pas de grille : deux longerons de la couleur du socle, creusés au rayon des corps cylindriques.
    const support=new THREE.Shape();
    support.moveTo(0,0);support.lineTo(0,0.46);
    for(let i=0;i<plan.lignes;i++){
      const z=pasZ*(i+0.5);
      support.lineTo(z-0.432,0.46);
      support.absarc(z,0.46,0.432,Math.PI,2*Math.PI,false);
    }
    support.lineTo(P,0.46);support.lineTo(P,0);support.closePath();
    const rail=new THREE.ExtrudeGeometry(support,{depth:0.145,bevelThickness:0.012,bevelSize:0.008,bevelSegments:2,curveSegments:12});
    rail.rotateY(Math.PI/2);
    for(const x of [1.01,2.74]){
      const appui=new THREE.Mesh(rail,matiere(clair,{roughness:0.5}));appui.position.x=x;appui.receiveShadow=true;groupe.add(appui);
    }
  } else if (plan.lames) {
    const liege = toile("liege-lames", 512, 192, (g) => {
      g.fillStyle = "#c98c55"; g.fillRect(0,0,512,192);
      for (let i=0; i<17000; i++) {
        g.fillStyle = i%2 ? "#75381455" : "#ffdfad88";
        g.fillRect(Math.random()*512, Math.random()*192, 1+Math.random()*2, 1.5);
      }
    });
    const tapis = new THREE.Mesh(new THREE.PlaneGeometry(L,P), new THREE.MeshStandardMaterial({map:liege}));
    tapis.rotation.x = -Math.PI/2; tapis.position.set(L/2,0.008,-P/2); groupe.add(tapis);
    // Peigne de fentes : une nervure de chaque côté de chaque lame.
    const nervure = paroi;
    const dents=[];
    // Chaque rangée a son propre peigne (avant et arrière) ; une cloison graphite sépare deux rangées.
    for (let j = 0; j < plan.lignes; j++) {
      const avant = -(plan.lignes - 1 - j) * pasZ;
      for (const z of [avant - 0.3, avant - pasZ + 0.3]) {
        for (let i = 0; i <= plan.colonnes; i++) dents.push([i*pasX,0.195,z,0.088,0.39,0.47]);
        piece(groupe,graphite,L,0.055,0.48,L/2,0.026,z);
      }
    }
    profiles(groupe,dents,nervure);
    for (let j = 1; j < plan.lignes; j++) piece(groupe, graphite, L, hauteur, 0.06, L / 2, hauteur / 2, -j * pasZ);
    // Numéros des fentes sur le rebord avant de chaque rangée, écrits en travers pour tenir dans la
    // largeur d'une fente, en blanc sur noir (la position A1… reste dans l'info-bulle).
    const parFente = 48, profondeur = 0.16, hp = Math.round(parFente * profondeur / pasX);
    for (let j = 0; j < plan.lignes; j++) {
      const textes = plan.positions.filter((p) => p.ligne === j).map((p, i) => String(j * plan.colonnes + i + 1));
      const texture = toile(`fentes-dessus|${textes.join(",")}|${hp}`, plan.colonnes * parFente, hp, (g) => {
        g.fillStyle = "#0b0f14"; g.fillRect(0, 0, plan.colonnes * parFente, hp);
        g.textAlign = "center"; g.textBaseline = "middle";
        textes.forEach((texte, i) => {
          // Un repère sur cinq en couleur, pour compter d'un coup d'œil.
          g.fillStyle = Number(texte) % 5 === 0 ? "#ffd24d" : "#f8fafc";
          g.font = `800 ${Math.round(Math.min(hp * 0.72, parFente * 0.5))}px ${POLICE}`;
          g.fillText(texte, (i + 0.5) * parFente, hp / 2 + 1, parFente - 4);
        });
      });
      const bande = new THREE.Mesh(new THREE.PlaneGeometry(L, profondeur), new THREE.MeshBasicMaterial({ map: texture, toneMapped: false }));
      bande.rotation.x = -Math.PI / 2;
      // Rangée de devant : sur le rebord ; rangée de derrière : sur la cloison qui les sépare.
      const avant = -(plan.lignes - 1 - j) * pasZ;
      bande.position.set(L / 2, hauteur + (j === plan.lignes - 1 ? 0.006 : 0.012), j === plan.lignes - 1 ? 0.075 : avant);
      groupe.add(bande);
    }
  } else if (!plan.libre) {
    // Croisillon de la couleur du socle en plus clair ; dans une boîte à Falcon il monte jusqu'au bord.
    const cloisons=[], haut=hautGrille;
    for(let i=1;i<plan.colonnes;i++) cloisons.push([i*c,haut/2,-P/2,0.037,haut,P]);
    for(let j=1;j<plan.lignes;j++) cloisons.push([L/2,haut/2,-j*c,L,haut,0.037]);
    profiles(groupe,cloisons,matiere("#"+new THREE.Color(couleur).lerp(new THREE.Color("#ffffff"),0.22).getHexString(),{roughness:0.4}));
    // Dessus du quadrillage en noir : la grille se lit d'un coup d'œil, la profondeur garde la couleur.
    for (let i = 1; i < plan.colonnes; i++) traitsNoirs.push([i * c, haut + 0.02, -P / 2, EP_NOIR, 0.04, P]);
    for (let j = 1; j < plan.lignes; j++) traitsNoirs.push([L / 2, haut + 0.02, -j * c, L, 0.04, EP_NOIR]);
  }
  if (!plan.falcon && !plan.horizontal) {
    // Pourtour intérieur, à la hauteur de la grille qu'il ferme (au ras du bord pour les lames).
    const ep = EP_NOIR, y = plan.lames ? hauteur + 0.004 : hautGrille + 0.034;
    traitsNoirs.push([L / 2, y, -ep / 2, L, 0.012, ep], [L / 2, y, -P + ep / 2, L, 0.012, ep],
                     [ep / 2, y, -P / 2, ep, 0.012, P], [L - ep / 2, y, -P / 2, ep, 0.012, P]);
    profiles(groupe, traitsNoirs, matiere("#0b0f14", { roughness: 0.55 }));
  } else if (traitsNoirs.length) profiles(groupe, traitsNoirs, matiere(clair, { roughness: 0.5 }));   // le quadrillage du panier, ton sur ton
  // La première ligne (A) est au fond, du côté de la charnière : vue de face ou de dessus,
  // A1 est en haut à gauche, comme sur le plan du couvercle et dans la vue 2D.
  const profondeurLigne = (ligne) => -(plan.lignes - ligne - 0.5) * pasZ;
  // Repères : lettres à gauche, numéros devant (comme sur une vraie boîte).
  // Assez gros pour se lire de loin ; la ligne et la colonne survolées s'allument.
  const reperes = { lignes: [], colonnes: [] };
  if (b.genre === "grille" && !plan.lames) {
    const lettres = [...new Set(b.positions.map((p) => p.texte.replace(/\d+$/, "")))];
    // Petites pilules sombres ; la ligne et la colonne survolées s'allument.
    const tailleL = Math.min(0.33, pasZ * 0.62), tailleC = Math.min(0.33, pasX * 0.62);
    lettres.forEach((l, j) => {
      const s = pilule(l, { taille: tailleL });
      s.position.set(-0.5,hauteur+0.16,profondeurLigne(j));
      s.userData.taille = s.scale.clone();
      groupe.add(s);
      reperes.lignes[j] = s;
    });
    for (let i = 0; i < plan.colonnes; i++) {
      const s = pilule(String(i + 1), { taille: tailleC });
      s.position.set((i+0.5)*c,hauteur+0.2,0.3);
      s.userData.taille = s.scale.clone();
      groupe.add(s);
      reperes.colonnes[i] = s;
    }
  }
  const formesTubes = new Map();
  // Emplacements libres : ton sur ton dans les boîtes moulées.
  plan.teinteLibre = plan.horizontal ? clair : plan.falcon ? teinte : "#536775";
  const fente=plan.horizontal?new THREE.PlaneGeometry(pasX-0.3,pasZ-0.22):
    plan.lames?new THREE.PlaneGeometry(pasX*0.96,pasZ-0.3):new THREE.CircleGeometry(0.36*c,32);
  // Une seule géométrie et une seule matière pour les cibles au sommet des cases.
  const surfaceCase = new THREE.PlaneGeometry(pasX, pasZ);
  const cibleInvisible = new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide });
  const bagues=[];
  const positions = plan.positions.map((p) => {
    const x = (p.colonne + 0.5) * pasX, z = profondeurLigne(p.ligne);
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    groupe.add(g);
    // Emplacement libre que l'on peut choisir : un trou rond, un berceau (Falcon) ou une fente (lame).
    const trou = new THREE.Mesh(fente,matiere(plan.teinteLibre));
    if(!plan.horizontal&&!plan.lames&&!plan.falcon)bagues.push([x,z]);
    trou.receiveShadow = true;
    trou.rotation.x = -Math.PI / 2;
    trou.position.y = 0.01;
    g.add(trou);
    const entree = { texte: p.texte, groupe: g, tube: p.tube, trou, x, z, ligne: p.ligne, colonne: p.colonne };
    if (p.tube) {
      entree.corps = plan.horizontal ? construireFalcon(p.tube)
        : plan.falcon || window.CryoTableauBoite?.estFalcon(p.tube)
          ? construireFalconDebout(p.tube, plan.falcon && !plan.mixte ? plan.falcon === "15" : undefined)
        : plan.lames ? construireLame(p.tube, pasZ - 0.3)
          : construireTube(p.tube, c, plan.compartiments, formesTubes);
      g.add(entree.corps);
      entree.corps.traverse((o) => {
        if (o.isMesh && !o.userData.inerte) cliquable(o, { type: "tube", id: p.tube.id,
          bouchonFalcon: entree.corps.userData.piecesBouchon?.includes(o), texte: `${p.texte} — ${p.tube.nom}` });
      });
    }
    if (!plan.libre || plan.horizontal) {
      const cibleCase = new THREE.Mesh(surfaceCase, cibleInvisible);
      cibleCase.rotation.x = -Math.PI / 2;
      cibleCase.position.y = plan.horizontal ? 0.46 : plan.lames ? 0.39 : hautGrille;
      g.add(cibleCase);
      // Case occupée : la cible désigne le tube, pour qu'on puisse le saisir et le glisser par le haut.
      if (p.tube) cliquable(cibleCase, { type: "tube", id: p.tube.id, texte: `${p.texte} — ${p.tube.nom}` });
      else cliquable(cibleCase, { type: "position", texte: p.texte, libre: plan.libre,
        texteInfo: plan.libre ? traduire("+ Ajouter un tube") : `${p.texte} libre` });
    }
    return entree;
  });
  if(bagues.length){
    const profil=[[0.34,0.008],[0.358,0.075],[0.37,0.092],[0.405,0.092],[0.425,0.065],[0.425,0.006]].reverse();
    const bague=new THREE.LatheGeometry(profil.map(([x,y])=>new THREE.Vector2(x*c,y)),28);
    const entretoises=new THREE.InstancedMesh(bague,bord,bagues.length);
    bagues.forEach(([x,z],i)=>entretoises.setMatrixAt(i,new THREE.Matrix4().makeTranslation(x,0,z)));
    entretoises.receiveShadow=true;groupe.add(entretoises);
  }
  // Couvercle à charnière sur le bord arrière, avec l'étiquette de la boîte.
  const charniere = new THREE.Group();
  charniere.position.set(0, hauteur, -P - 0.15);
  // Plan sans éclairage ni correction de tons : noir sur blanc, lisible sous tous les angles.
  const planCouvercle = new THREE.MeshBasicMaterial({ map: texturePlanBoite(b, tubes, plan), toneMapped: false });
  let couvercle;
  if (plan.lames) {
    // Capuchon opaque aux angles arrondis, qui coiffe les lames. Le plan est imprimé dessous.
    let sommet = hauteur;
    for (const p of positions) if (p.corps) sommet = Math.max(sommet, new THREE.Box3().setFromObject(p.corps).max.y);
    const capot = Math.max(0.3, sommet - hauteur + 0.1), e = 0.1, m = 0.18;
    const contour = (f, retrait = 0) => rectangleTrace(f, -m + retrait, -(P + 0.3 + m - 0.15) + retrait,
      L + 2 * m - 2 * retrait, P + 0.3 + 2 * m - 0.3 - 2 * retrait, 0.22 - retrait);
    const forme = (creuse) => {
      const s = new THREE.Shape(); contour(s);
      if (creuse) { const trou = new THREE.Path(); contour(trou, 0.07); s.holes.push(trou); }
      return s;
    };
    const extrusion = (s, profondeur) => {
      const geo = new THREE.ExtrudeGeometry(s, { depth: profondeur, bevelEnabled: true, bevelThickness: 0.015,
        bevelSize: 0.015, bevelSegments: 3, curveSegments: 10 });
      geo.rotateX(-Math.PI / 2);
      return geo;
    };
    // Jupe tout autour, puis le dessus plein : une seule teinte, comme une pièce moulée.
    const jupe = new THREE.Mesh(extrusion(forme(true), capot - e), paroi);
    jupe.position.y = 0.015;
    couvercle = new THREE.Mesh(extrusion(forme(false), e - 0.03), paroi);
    couvercle.position.y = capot - e + 0.015;
    for (const o of [jupe, couvercle]) { o.castShadow = o.receiveShadow = true; }
    jupe.raycast = () => {};
    charniere.add(jupe);
    const dessous = new THREE.Mesh(new THREE.PlaneGeometry(L + 0.2, P + 0.2), planCouvercle);
    dessous.rotation.x = Math.PI / 2;
    dessous.position.set(L / 2, capot - e - 0.004, (P + 0.3) / 2);
    dessous.raycast = () => {};
    charniere.add(dessous);
  } else {
    // Couvercle haut en plastique transparent, qui coiffe les bouchons. Le plan est imprimé
    // sous le dessus : invisible boîte fermée (on voit les tubes), lisible couvercle relevé.
    const verre = new THREE.MeshPhysicalMaterial({ color: "#f1f7fb", roughness: 0.06, metalness: 0,
      clearcoat: 1, transparent: true, opacity: 0.2, depthWrite: false, side: THREE.DoubleSide });
    // Hauteur du capot : juste au-dessus des tubes les plus hauts (bouchons compris).
    let sommet = hauteur;
    for (const p of positions) if (p.corps) sommet = Math.max(sommet, new THREE.Box3().setFromObject(p.corps).max.y);
    const capot = plan.falcon ? FALCON_DEBOUT.capot : Math.max(0.3, sommet - hauteur + 0.12), e = 0.035;
    couvercle = new THREE.Mesh(new THREE.BoxGeometry(L + 0.34, e, P + 0.34),
      [verre, verre, verre, planCouvercle, verre, verre]);
    couvercle.position.set(L / 2, capot - e / 2, (P + 0.3) / 2);
    couvercle.renderOrder = 4;
    // Un seul bloc dépoli aux angles ronds, comme le capot des boîtes fermées.
    couvercle.geometry = new THREE.BoxGeometry(L + 0.22, e, P + 0.22);
    const jupe = new THREE.Mesh(paroiMoulee(L / 2, P / 2, 0.06, [[0.18, 0, 0.95], [0.18, 0.035, 0.9], [0.17, 0.045, 0.5], [0.16, capot - 0.06, 0.45],
      [0.145, capot - 0.02, 0.9], [0.11, capot, 0.9], [0.06, capot, 0.4]]), Object.assign(depoli(collerette ? 0.62 : 0.8), { side: THREE.DoubleSide }));
    jupe.position.set(L / 2, 0, (P + 0.3) / 2);
    jupe.renderOrder = 4;
    jupe.raycast = () => {};
    charniere.add(jupe);
    if (collerette) {
      // Les arêtes claires du capot de la boîte à Falcon fermée.
      const aretes = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(L + 0.34, capot, P + 0.34)),
        new THREE.LineBasicMaterial({ color: "#e9f5ff", transparent: true, opacity: 0.7 }));
      aretes.position.set(L / 2, capot / 2, (P + 0.3) / 2);
      aretes.raycast = () => {};
      charniere.add(aretes);
    }
  }
  // Bandes lumineuses au sommet de la grille : la ligne et la colonne visées s'allument en entier.
  // Invisibles au repos ; elles ne prennent jamais le clic (hors des cibles de la boîte).
  const bandes = { lignes: [], colonnes: [] };
  if (!plan.libre && !plan.lames) {
    const yBande = (plan.horizontal ? 0.46 : hautGrille) + 0.03;
    const lumiere = () => new THREE.MeshBasicMaterial({ color: "#ffd24d", transparent: true, opacity: 0,
      depthWrite: false, toneMapped: false, blending: THREE.AdditiveBlending });
    for (let j = 0; j < plan.lignes; j++) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(L, pasZ * 0.92), lumiere());
      m.rotation.x = -Math.PI / 2; m.position.set(L / 2, yBande, profondeurLigne(j));
      m.renderOrder = 3; m.visible = false; m.raycast = () => {};
      groupe.add(m); bandes.lignes[j] = m;
    }
    for (let i = 0; i < plan.colonnes; i++) {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(pasX * 0.92, P), lumiere());
      m.rotation.x = -Math.PI / 2; m.position.set((i + 0.5) * pasX, yBande + 0.002, -P / 2);
      m.renderOrder = 3; m.visible = false; m.raycast = () => {};
      groupe.add(m); bandes.colonnes[i] = m;
    }
  }
  const texturePlan = planCouvercle.map;
  cliquable(couvercle, { type: "couvercle", texte: traduire("Lire le couvercle") });
  if (b.contenu) {
    couvercle.geometry.computeBoundingBox();
    const { min, max } = couvercle.geometry.boundingBox;
    const carte = etiquetteCouvercle(b, teinte, L, P);
    carte.position.set((min.x + max.x) / 2, max.y + 0.012, (min.z + max.z) / 2);
    couvercle.add(carte);
  }
  charniere.add(couvercle);
  groupe.add(charniere);

  return { plan, groupe, charniere, couvercle, positions, L, P, hauteur, texturePlan, reperes, bandes };
}

/** Rectangle aux coins arrondis dans une forme Three.js (Shape ou Path). */
function rectangleTrace(f, x, y, l, h, r) {
  f.moveTo(x + r, y);
  f.lineTo(x + l - r, y); f.quadraticCurveTo(x + l, y, x + l, y + r);
  f.lineTo(x + l, y + h - r); f.quadraticCurveTo(x + l, y + h, x + l - r, y + h);
  f.lineTo(x + r, y + h); f.quadraticCurveTo(x, y + h, x, y + h - r);
  f.lineTo(x, y + r); f.quadraticCurveTo(x, y, x + r, y);
}
