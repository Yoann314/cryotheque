/* Vitrine des objets à poser : une fabrique par taille d'objet (bouteille 100 mL… 2 L, kit, carton…),
 * commune à la fenêtre « Ajouter un objet » et aux objets posés dans la vue 3D.
 *
 * Les images fixes sont produites une fois par un moteur partagé, puis gardées en cache. Une seule
 * carte s'anime à la fois (celle que survole la souris) : l'objet s'avance, flotte et penche comme en
 * apesanteur, son bouchon se dévisse et monte, son couvercle se soulève. Rien ne tourne au repos.
 */
import * as THREE from "../lib/three.module.min.js";
import { RoomEnvironment } from "../lib/RoomEnvironment.js";
import { appliquerCadre, cadrerVignette, mesurerCadre, sansCibles, scenesVues } from "./outils.js";
import { bidon, bouteilleVerre, cartonKit, erlenmeyer, flaconAmbre, flaconCarre, flaconSertir,
  DMEM, ETHANOL, PBS, SVF } from "./objets/flacons.js";
import { boitePetri, deepWell, flasque, plaque384, plaqueCulture } from "./objets/culture.js";
import { portoirGrille, portoirPCR } from "./objets/portoirs.js";
import { classeur } from "./objets/meubles.js";
import { objetGenerique } from "./objets/generique.js";

const ISOPROPANOL = { titre: "Isopropanol", teinte: "#dc2626", lignes: ["2-propanol · 2,5 L"],
  details: ["DANGER", "Liquide et vapeurs très inflammables."], pictos: ["exclamation", "flamme"] };

/** Fabrique d'un objet d'après son modèle et ses options ; « nom » s'écrit sur l'étiquette quand il y en a une. */
export function fabriquerObjet(modele, options = {}, nom = "") {
  const o = options || {};
  switch (modele) {
    // Remplissage (0–1) et couleur du liquide : ceux saisis dans la fiche de l'objet, sinon un niveau type.
    // Couleur du bouchon : celle choisie dans la fiche de l'objet, sinon celle du modèle.
    case "schott": return bouteilleVerre(o.volume || 500, { remplissage: o.remplissage ?? 0.55, couleur: o.couleur || "#7fb3d5",
      texte: nom, appuye: true, ...(o.bouchon ? { bouchon: o.bouchon } : {}) });
    case "erlenmeyer": return erlenmeyer(o.volume || 500, { remplissage: o.remplissage ?? 0.4, couleur: o.couleur || "#7fb3d5",
      texte: nom, appuye: true, ...(o.bouchon ? { bouchon: o.bouchon } : {}) });
    case "flacon-milieu": return flaconCarre({ format: o.format || "trapu", etiquette: nom ? { ...DMEM, titre: nom, abrege: nom.slice(0, 6) } : DMEM,
      ...(o.couleur ? { liquideCouleur: o.couleur } : {}), ...(o.remplissage !== undefined ? { remplissage: o.remplissage } : {}),
      ...(o.bouchon ? { bouchon: o.bouchon } : {}) });
    case "flacon-svf": return flaconCarre({ format: o.format || "trapu", liquideCouleur: o.couleur || "#8a3512", opacite: 0.92,
      etiquette: nom ? { ...SVF, titre: nom, abrege: nom.slice(0, 6) } : SVF,
      ...(o.remplissage !== undefined ? { remplissage: o.remplissage } : {}), ...(o.bouchon ? { bouchon: o.bouchon } : {}) });
    case "vial":
      if (o.genre === "ambre") return flaconAmbre({ titre: nom || "DNase I", sous: "1 U/µL" });
      if (o.genre === "lyophilisat") return flaconSertir({ diametre: 24, hauteur: 46, col: 20, couleur: "#2f6fd0",
        contenu: "lyophilisat", titre: nom || "Collagénase", sous: "lyophilisée" });
      return flaconSertir({ diametre: 12, hauteur: 32, col: 11, couleur: "#d3342f", teinte: "#f6efe0", titre: nom || "Trypsine", sous: "2 mL" });
    case "bidon": return Number(o.volume) === 2.5 ? bidon(2.5, nom ? { ...ISOPROPANOL, titre: nom } : ISOPROPANOL)
      : bidon(5, nom ? { ...ETHANOL, titre: nom } : ETHANOL);
    case "boite-kit":
      if (o.taille === "petit") return cartonKit({ l: 70, h: 45, p: 45, titre: nom || "Anticorps anti-GFP", sous: "Lapin, polyclonal",
        couleur: "#d0731f", reactions: "100 µg", conserver: "−20 °C" });
      if (o.taille === "moyen") return cartonKit({ l: 150, h: 55, p: 110, titre: nom || "Kit ELISA IL-6", sous: "Plaque 96 puits",
        couleur: "#2e8a4f", reactions: "1 × 96 puits", conserver: "2–8 °C" });
      return cartonKit({ titre: nom || "Kit d'extraction d'ARN", sous: "Colonnes de silice", couleur: "#1f6f8b",
        reactions: "50 extractions", conserver: "15–25 °C" });
    case "carton": {
      const [l, h, p] = { petit: [200, 140, 120], moyen: [250, 200, 250], grand: [380, 300, 380] }[o.taille] || [260, 180, 130];
      return cartonKit({ l, h, p, titre: nom || "Carton", sous: "Laboratoire", couleur: "#aa7841" });
    }
    case "petri": return boitePetri(o.diametre || 90, { contenu: "lb", colonies: 6, texte: nom });
    case "flasques": return flasque(o.format || "T75", { texte: nom });
    case "flasque-multicouche": return flasque("T175", { couches: 10, texte: nom });
    case "plaques": return plaqueCulture(o.puits || 96);
    case "plaque-384": return plaque384();
    case "deep-well": return deepWell();
    case "portoir-ouvert": return portoirGrille({ tubes: o.tubes || null, nx:o.nx, nz:o.nz });
    case "portoir-pcr": return portoirPCR({ tubes: o.tubes || null });
    case "classeur": return classeur("#2563eb", nom || "Lames");
    case "objet-generique": return objetGenerique(o, nom);
    default: return cartonKit({ titre: nom || "Objet", couleur: "#aa7841" });
  }
}

/** Modèles que la vitrine sait dessiner seule, à toutes leurs tailles. */
export const MODELES_VITRINE = new Set(["schott", "erlenmeyer", "flacon-milieu", "flacon-svf", "vial", "bidon",
  "boite-kit", "carton", "petri", "flasques", "flasque-multicouche", "plaques", "plaque-384", "deep-well",
  "portoir-ouvert", "portoir-pcr", "classeur", "objet-generique"]);

/** Modèle et options d'une entrée du catalogue (une taille précise, ou l'objet lui-même). */
let catalogueConnu = {};
export function definitionObjet(id, catalogue = null) {
  // Le catalogue de l'inventaire est retenu au premier appel : les images se font ensuite sans lui.
  if (catalogue && Object.keys(catalogue).length) catalogueConnu = catalogue;
  catalogue = catalogueConnu;
  const c = catalogue[id] || {};
  const base = c.modele || id;
  // Ancienne entrée générique « schott » : la bouteille de 500 mL.
  return { modele: catalogue[base]?.modele || base, options: c.options || {} };
}

// --- Moteur partagé ------------------------------------------------------------------------------

let moteur = null, environnement = null;
const images = new Map();

function initialiser() {
  if (moteur) return moteur;
  moteur = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  moteur.setClearColor(0x000000, 0);
  moteur.toneMapping = THREE.ACESFilmicToneMapping;
  moteur.toneMappingExposure = 1.05;
  moteur.outputColorSpace = THREE.SRGBColorSpace;
  const generateur = new THREE.PMREMGenerator(moteur);
  environnement = generateur.fromScene(new RoomEnvironment(), 0.04).texture;
  generateur.dispose();
  return moteur;
}

/**
 * Rend la scène en largeur × hauteur et la copie dans `ctx`. Le tampon du moteur ne fait que grandir :
 * le redimensionner à chaque image, quand deux cartes de tailles différentes s'animent ensemble,
 * coûtait près de 100 ms par image et la seconde bouteille ne s'ouvrait pas avant la fin de la première.
 */
function rendreDans(ctx, scene, camera, largeur, hauteur) {
  const r = initialiser(), tampon = r.domElement;
  if (r.getPixelRatio() !== 1) r.setPixelRatio(1);
  if (tampon.width < largeur || tampon.height < hauteur)
    r.setSize(Math.max(tampon.width, largeur), Math.max(tampon.height, hauteur), false);
  r.setViewport(0, 0, largeur, hauteur);
  r.render(scene, camera);
  ctx.clearRect(0, 0, largeur, hauteur);
  ctx.drawImage(tampon, 0, tampon.height - hauteur, largeur, hauteur, 0, 0, largeur, hauteur);
}

/** Scène d'une carte : lumière douce de studio, l'objet centré, la caméra cadrée sur lui. */
function mettreEnScene(id, objetFourni = null) {
  const scene = new THREE.Scene();
  scene.environment = environnement;
  scene.add(new THREE.HemisphereLight("#e8f6ff", "#1b2635", 0.55));
  const cle = new THREE.DirectionalLight("#ffffff", 1.6); cle.position.set(3, 6, 5); scene.add(cle);
  const contre = new THREE.DirectionalLight("#7fd8ff", 0.9); contre.position.set(-5, 3, -4); scene.add(contre);
  const { modele, options } = definitionObjet(id);
  const objet = objetFourni || sansCibles(() => fabriquerObjet(modele, options));
  const boite = new THREE.Box3().setFromObject(objet);
  const taille = boite.getSize(new THREE.Vector3()), centre = boite.getCenter(new THREE.Vector3());
  const pivot = new THREE.Group();
  objet.position.sub(centre);
  pivot.add(objet);
  scene.add(pivot);
  const rayon = Math.max(taille.x, taille.y, taille.z) * 0.62;
  const camera = new THREE.PerspectiveCamera(30, 1, rayon * 0.05, rayon * 40);
  const distance = rayon / Math.tan(THREE.MathUtils.degToRad(15)) * 1.08;
  camera.position.set(distance * 0.42, distance * 0.3, distance * 0.86);
  camera.lookAt(0, 0, 0);
  // Bouchons et couvercles : ils se dévissent et se soulèvent au survol.
  const mobiles = [];
  objet.traverse((o) => {
    if (o.name === "bouchon" || o.name === "couvercle")
      mobiles.push({ o, depart: o.position.clone(), axe: new THREE.Vector3(0, 1, 0).applyQuaternion(o.quaternion), ry: o.rotation.y, h: new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3()).y,
        bouchon: o.name === "bouchon" });
  });
  // Les objets à plat (plaques, Pétri, cartons) se présentent un peu plus de dessus.
  pivot.rotation.set(taille.y < Math.max(taille.x, taille.z) * 0.45 ? 0.35 : 0, -0.5, 0);
  return { scene, camera, pivot, mobiles, rayon, repos: pivot.rotation.clone(), oeil: camera.position.clone() };
}

/** Image fixe (data URL) d'une taille d'objet, produite une fois. */
export function imageObjet(id, pixels = 320) {
  const cle = `${id}|${pixels}`;
  if (images.has(cle)) return images.get(cle);
  const promesse = new Promise((resoudre, rejeter) => {
    const faire = () => {
      try {
        const r = initialiser();
        r.setPixelRatio(1);
        r.setSize(pixels, pixels, false);
        const { scene, camera, pivot } = mettreEnScene(id);
        cadrerVignette(camera, pivot);
        r.render(scene, camera);
        resoudre(r.domElement.toDataURL("image/png"));
      } catch (e) { rejeter(e); }
    };
    (window.requestIdleCallback || ((f) => setTimeout(f, 16)))(faire, { timeout: 120 });
  });
  images.set(cle, promesse);
  return promesse;
}

/**
 * Objet que l'on tourne à la souris ou au doigt dans le canevas d'une fiche. Une image n'est calculée
 * que lorsqu'il bouge ou change. `mobile` à false (mode économie) : le même objet, immobile.
 * Renvoie { montrer(objet), image(), arreter() }.
 */
export function manipulerObjet(toile, { mobile = true } = {}) {
  initialiser();
  const ctx = toile.getContext("2d");
  let s = null, demande = 0, prise = null, tangage = 0, lacet = 0, elan = 0;
  const dessiner = () => {
    demande = 0;
    if (!s || !toile.isConnected) return;
    if (!prise && Math.abs(elan) > 0.0005) { lacet += elan; elan *= 0.93; demander(); }
    const ratio = Math.min(window.devicePixelRatio || 1, mobile ? 2 : 1);
    const l = Math.round(toile.clientWidth * ratio), h = Math.round(toile.clientHeight * ratio);
    if (!l || !h) return;
    if (toile.width !== l || toile.height !== h) { toile.width = l; toile.height = h; }
    s.pivot.rotation.set(s.repos.x + tangage, s.repos.y + lacet, 0, "XYZ");
    s.camera.aspect = l / h; s.camera.updateProjectionMatrix();
    rendreDans(ctx, s.scene, s.camera, l, h);
  };
  const demander = () => { demande ||= requestAnimationFrame(dessiner); };
  const taille = new ResizeObserver(demander);
  taille.observe(toile);
  if (mobile) {
    toile.style.touchAction = "none";
    toile.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      prise = { id: e.pointerId, x: e.clientX, y: e.clientY }; elan = 0;
      toile.setPointerCapture(e.pointerId); toile.classList.add("prise");
    });
    toile.addEventListener("pointermove", (e) => {
      if (prise?.id !== e.pointerId) return;
      elan = (e.clientX - prise.x) * 0.011;
      lacet += elan; tangage = Math.max(-0.7, Math.min(1.1, tangage + (e.clientY - prise.y) * 0.009));
      prise.x = e.clientX; prise.y = e.clientY;
      demander();
    });
    const lacher = (e) => {
      if (prise?.id !== e.pointerId) return;
      prise = null; toile.classList.remove("prise");
      if (reduit()) elan = 0;
      demander();
    };
    toile.addEventListener("pointerup", lacher);
    toile.addEventListener("pointercancel", lacher);
  }
  return {
    /** Remplace l'objet montré en gardant l'angle choisi. */
    montrer(objet) {
      if (s) scenesVues.delete(s.scene);
      s = mettreEnScene("", objet);
      scenesVues.add(s.scene);
      // Cadré sur la sphère qui l'entoure : il garde sa taille à l'écran pendant qu'on le tourne.
      const rayon = new THREE.Box3().setFromObject(objet).getSize(new THREE.Vector3()).length() / 2;
      s.camera.position.setLength(rayon * 1.02 / Math.sin(THREE.MathUtils.degToRad(15)));
      s.camera.near = rayon * 0.05; s.camera.far = rayon * 40;
      demander();
    },
    image() { cancelAnimationFrame(demande); dessiner(); return toile.width ? toile.toDataURL("image/png") : ""; },
    arreter() { cancelAnimationFrame(demande); taille.disconnect(); if (s) scenesVues.delete(s.scene); s = null; },
  };
}

const reduit = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const lisse = (x) => x * x * (3 - 2 * x);

/**
 * Anime l'objet dans le canevas d'une carte tant que la souris est dessus. Renvoie { ouvrir, refermer } :
 * refermer(fini) rejoue l'ouverture à l'envers depuis l'état du moment (le bouchon redescend et se
 * revisse, l'objet reprend sa place), puis appelle fini ; ouvrir() repart de là si la souris revient.
 */
export function animerObjet(toile, id, objetFourni = null) {
  initialiser();
  const ctx = toile.getContext("2d");
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const largeur = Math.round(toile.clientWidth * ratio) || 320, hauteur = Math.round(toile.clientHeight * ratio) || 320;
  toile.width = largeur; toile.height = hauteur;
  // objetFourni : un objet déjà construit (aperçu du catalogue), pour les modèles que la vitrine
  // ne fabrique pas elle-même (boîtes de tubes, sachets, types de l'équipe…).
  const s = mettreEnScene(id, objetFourni);
  const debut = performance.now();
  const DUREE = 1.1;                        // temps pour s'ouvrir en entier (et pour se refermer)
  let image = 0, ouvert = 0, sens = 1, avant = debut, fini = null;
  const phase = (id.length * 1.7) % 6.28;   // chaque objet flotte à son rythme
  /** Place l'objet et ses pièces mobiles : `temps` règle le flottement, `ouvert` (0 à DUREE) l'ouverture. */
  const poser = (temps, ouvert) => {
    const e = lisse(Math.min(1, ouvert / 0.55)), calme = reduit() ? 0 : 1;
    const v = s.pivot, R = s.rayon;
    // L'objet s'avance vers nous et flotte, légèrement de biais, comme dans le vide.
    v.position.set(0, (0.03 * e + 0.035 * Math.sin(temps * 1.7 + phase) * e * calme) * R, 0.2 * e * R);
    v.rotation.set(s.repos.x - 0.1 * e + 0.05 * Math.sin(temps * 1.25 + phase) * e * calme,
      s.repos.y + 0.55 * e * Math.sin(temps * 0.8) * calme + 0.25 * e,
      0.14 * e * Math.sin(temps * 0.95 + 1 + phase) * calme);
    // Le bouchon se dévisse (deux tours) et monte le long de l'axe de son col, même incliné ;
    // le couvercle se soulève.
    const u = lisse(Math.max(0, Math.min(1, (ouvert - 0.2) / 0.9)));
    for (const m of s.mobiles) {
      const flotte = 0.08 * Math.sin(temps * 2.1 + phase) * u * calme;
      m.o.position.copy(m.depart).addScaledVector(m.axe, ((m.bouchon ? 2.2 : 1.4) * u + flotte) * m.h);
      if (m.bouchon) m.o.rotation.y = m.ry - u * Math.PI * 4;
    }
  };
  // Un seul cadrage pour toute l'animation : l'enveloppe de toutes ses poses. Recadrer à chaque image
  // sur l'objet qui tourne faisait varier le zoom et le centre sans arrêt : la bouteille tremblait.
  poser(0, 0);
  const repos = mesurerCadre(s.camera, s.pivot, largeur, hauteur), large = repos.clone();
  for (let t = 0.1; t < 9; t += 0.2) { poser(t, Math.min(t, DUREE)); mesurerCadre(s.camera, s.pivot, largeur, hauteur, large); }
  const cadre = new THREE.Box3();
  const pas = (t) => {
    image = 0;
    if (!toile.isConnected || window.Vue3D?.economie()) { fini?.(); return; }
    ouvert = Math.max(0, Math.min(DUREE, ouvert + sens * Math.max(0, t - avant) / 1000));
    avant = t;
    poser(Math.max(0, (t - debut) / 1000), ouvert);
    const e = lisse(Math.min(1, ouvert / 0.7));
    cadre.min.lerpVectors(repos.min, large.min, e); cadre.max.lerpVectors(repos.max, large.max, e);
    s.camera.aspect = largeur / hauteur;
    appliquerCadre(s.camera, cadre, largeur, hauteur);
    rendreDans(ctx, s.scene, s.camera, largeur, hauteur);
    // Refermé jusqu'au bout : l'objet est exactement dans la pose de l'image fixe, qui prend le relais.
    if (sens < 0 && !ouvert) fini?.();
    else image = requestAnimationFrame(pas);
  };
  const aller = (direction, apres) => {
    sens = direction; fini = apres;
    if (!image) { avant = performance.now(); image = requestAnimationFrame(pas); }
  };
  aller(1, null);
  return { ouvrir: () => aller(1, null), refermer: (apres) => aller(-1, apres) };
}
