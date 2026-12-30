/* Vue 3D de Cryothèque, avec Three.js (fourni dans interface/lib, aucun accès à Internet).
 *
 * Quatre niveaux, du plus large au plus précis :
 *   salle     tous les appareils, porte fermée ;
 *   appareil  porte ouverte, étages et racks ;
 *   rack      un rack tiré vers soi, tiroirs que l'on fait coulisser ;
 *   boîte     la boîte ouverte, ses positions et ses tubes ; un tube choisi se soulève.
 *
 * Le niveau découle de l'état de l'interface (ui.appareil, ui.boite, ui.tube) et du rack
 * tiré, que seule la 3D connaît. Echap remonte d'un niveau.
 *
 * Repère : x vers la droite, y vers le haut, z vers soi. La façade d'un appareil est en
 * z = 0, son intérieur va vers les z négatifs ; la place 1 d'un tiroir est à l'avant.
 * Une unité vaut à peu près la largeur d'une boîte (13 cm).
 */
import * as THREE from "./lib/three.module.min.js";
import { RoundedBoxGeometry } from "./lib/RoundedBoxGeometry.js";
import { BOITE, PAS_PLACE, PAS_TIROIR, LARGEUR_RACK, ECART_RACK, PLATEAU, ECART_ETAGE, MARGE, ECART_APPAREIL } from "./3d/dimensions.js";
import { matiere, pave, oublierEtiquettes, etiquette, toile, panneau, cliquable, vider, alleger, scenesVues, css, contact, profiles, piece, regrouper, COUCHE_REGROUPEE,
  definirCibles, definirAnisotropie, echelleTexte, pilule, sansCibles } from "./3d/outils.js";
import { GRILLES_PORTOIRS, trouPortoir, teintePortoir, tubePortoir, tubesDuPortoir } from "./3d/objets/portoirs.js";
import { definitionObjet, fabriquerObjet } from "./3d/vitrine.js";
import { creerEnvironnement, creerRendu, eclairer } from "./3d/lumiere.js";
import { accorder, creerFeuilles, entre, etape, etendre, habiller, mesurer, placer, voir } from "./3d/passage.js";
import { construireEmplacementAjout } from "./3d/objets/salle.js";
import { construireAppareil } from "./3d/objets/appareil.js";
import { lireDecor, poserPhoto, texturePhoto } from "./3d/objets/decor-porte.js";
import { animerEffetFroid, lancerEffetFroid } from "./3d/froid.js";
import { decrireAppareil } from "./3d/objets/plan-appareil.js";
import { fabriquerFalconContenant } from "./3d/objets/falcon-contenant.js";
import { construireTube, construireLame, construireFalcon, construireFalconDebout } from "./3d/objets/tubes.js";
import { construireBoite, disposer, texturePlanBoite, fabriquerBoiteOuverte } from "./3d/objets/boite.js";
import { fabriquerPlaqueOuverte } from "./3d/objets/plaque-ouverte.js";
import { construireDasri, dessinDasri } from "./3d/objets/dasri.js";
import { construireDecor, placerDecor } from "./3d/objets/decor.js";
import { construireObjetPose } from "./3d/objets/objet-pose.js";

// --- Dimensions -------------------------------------------------------------------

const DUREE = 0.38;        // durée des animations (s)
const DUREE_PORTE = 0.5;
const DUREE_RACK = 0.45;
const DUREE_TIROIR = 0.38;
const ECLAT_COUCHE = 0.42;  // écart ajouté entre deux couches de boîtes quand un tiroir de frigo est sorti
const DUREE_CAMERA = 0.6;
const lisser = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const mouvementReduit = () => window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;

// --- État propre à la 3D ------------------------------------------------------------

let renderer, camera, conteneur, canvas, infobulle, barre, bulle;
let corbeille3d, bandeRevele;
const preferenceEconomie = localStorage.getItem("cryotheque-3d-economie");
const machineModeste = (() => {
  const memoire = Number(navigator.deviceMemory);
  const coeurs = Number(navigator.hardwareConcurrency);
  return (memoire > 0 && memoire <= 4) || (coeurs > 0 && coeurs <= 4) || navigator.connection?.saveData === true;
})();
const enTelephone = () => window.enTelephone?.() === true;   // voir mode-telephone.js
let modeEconomie = preferenceEconomie === "oui" || (preferenceEconomie !== "non" && (machineModeste || enTelephone()));
document.documentElement.classList.toggle("economie", modeEconomie);
let sceneSalle, sceneBoite, sceneCourante;
let boitePortee = null, idBoitePortee = null;   // copie 3D de la boîte que l'on porte, dans la scène même
const copiesEnAttente = new Set();   // copies d'objets lâchés, en attente du serveur
let objetOriginal = null;             // objets posés d'origine (la pile), cachés pendant qu'on porte leur copie
let piecePortee = null, pieceVisee = null;   // rack, tiroir, étage ou appareil que l'on porte, et celui qu'il remplacerait
const piecesCachees = new Set();      // leurs groupes 3D, cachés jusqu'au redessin
let tubeSurligne = null;                         // Y09 : tube de la ligne choisie dans le mini-tableur
let idBoiteEnVol = null;                         // boîte restaurée, cachée à sa place tant qu'elle vole

/**
 * Où doit se trouver la boîte portée : juste au-dessus de la place ou de la boîte visée (elle s'y
 * cale), sinon flottant devant le pointeur à peu près à la profondeur d'où on l'a prise.
 * Recalculé à chaque image : la cible suit le rack ou le tiroir qui coulisse, et la caméra qui bouge.
 */
function butBoitePortee() {
  const u = boitePortee.userData;
  const sur = u.sur;
  if (u.vise) return u.vise;         // pièce entière : juste devant celle qu'elle remplacerait
  if (sur?.isObject3D && sur.userData.cible?.type === "plateau_case") {
    // Sur une étagère : il flotte au-dessus de son emprise (plusieurs cases pour un gros objet).
    const { largeur = 1, profondeur = 1 } = u.objet || {};
    const but = sur.localToWorld(new THREE.Vector3((largeur - 1) / 2 * PAS_PLACE, (profondeur - 1) / 2 * PAS_PLACE, 0));
    but.y += 0.18 + (u.pied ?? (u.objet ? 0 : u.hauteur / 2));
    return but;
  }
  if (sur?.isObject3D && ["place", "boite"].includes(sur.userData.cible?.type)) {
    const bb = new THREE.Box3().setFromObject(sur);
    if (!bb.isEmpty()) {
      const but = bb.getCenter(new THREE.Vector3());
      but.y = (sur.userData.cible.type === "boite" ? bb.max.y : bb.min.y) + u.hauteur * 0.62;
      return but;
    }
  }
  if (!u.xy) return boitePortee.position.clone();
  const r = canvas.getBoundingClientRect();
  const v = new THREE.Vector2(((u.xy[0] - r.left) / r.width) * 2 - 1, -((u.xy[1] - r.top) / r.height) * 2 + 1);
  const rayon = new THREE.Raycaster();
  rayon.setFromCamera(v, camera);
  return rayon.ray.at(Math.max(0.6, camera.position.distanceTo(orbite.cible) * 0.78), new THREE.Vector3());
}
let cibles = [];                      // objets cliquables de la scène en construction
let ciblesSalle = [], ciblesBoite = [];
// Les objets de interface/3d/ déclarent leurs parties cliquables dans la liste courante.
definirCibles(() => cibles);
definirAnisotropie(() => renderer?.capabilities.getMaxAnisotropy?.());
let appareils3d = new Map();          // id → description de l'appareil construit
let etatConstruit = null;             // objet `etat` utilisé pour la dernière construction
let boiteConstruite = null;           // signature de la boîte construite
let rackSorti = null;                 // clé du rack tiré
const tiroirsSortis = new Set();      // clés des tiroirs ouverts
let tiroirActuel = null;              // tiroir cadré en gros plan
let survol = null;
let objetPosePorte = null;
let port = null;                      // ce que l'on porte, ou vient de lâcher : {id, avecDessus}
let portees = new Set();              // boîtes et objets qui voyagent avec lui
let objetExterne = null;
let curseur = null;                   // position choisie au clavier dans la boîte
let vueDessus = false;
let vueCouvercle = false;             // caméra face au plan du couvercle
let derniereVue = null;               // signature du cadrage, pour ne recadrer qu'au changement
let porte3d = null;                   // tube porté dans la boîte ouverte : {entree, x, z, cible}
let demarrerTransit = () => {};      // remplacée par brancher() : porte un objet pris sur l'étagère
let enVol = null;                     // objet en route vers l'étagère (« Déplacer »)
let transitPorte = null;              // objet de l'étagère que l'on porte
let annulerPort = () => false;        // remplacée par brancher() : lâche l'objet porté sans rien faire
let horloge = performance.now();
let enMouvement = false;

// --- Piles : soulever ce qui est dessus -----------------------------------------------------------
// Un clic sur une boîte ou un objet qui en porte d'autres le fait léviter avec tous ceux du dessus, les uns
// au-dessus des autres ; ce qui est en dessous ne bouge pas. On choisit ensuite lequel ouvrir ou bouger.

let porteDeLevee = false;             // ce que l'on porte a été pris dans une pile soulevée
let levee = null;                     // {rack, base, ids} : la pile soulevée
const butsLevee = new Map();          // id → {y, z, rang} : où flotte chaque élément, dans le repère de son étagère
const ESPACE_LEVEE = 0.34;

/** Le corps 3D d'une boîte ou d'un objet posé sur une étagère, avec son appareil. */
function corpsDe(id) {
  for (const d of appareils3d.values()) for (const e of d.etages) for (const r of e.racks)
    if (r.ouvert) { const x = r.tiroirs[0].elements?.get(id); if (x) return { d, e, r, t: r.tiroirs[0], x }; }
  return null;
}

function calculerLevee(ici, ids) {
  const { d, r, t, x: base } = ici, sorti = rackSorti === r.cle, devant = -(r.zBase || 0) / d.k + 0.34;
  let y = base.y + (base.niveau ? 0.5 : 0.3);
  const niveaux = new Map();   // deux boîtes côte à côte sur un carton restent côte à côte
  for (const id of ids) { const x = t.elements.get(id); niveaux.set(x.niveau, [...(niveaux.get(x.niveau) || []), id]); }
  let rang = 0;
  for (const groupe of niveaux.values()) {
    for (const id of groupe) {
      const x = t.elements.get(id);
      butsLevee.set(id, { y, z: sorti ? x.z : Math.max(x.z, devant + base.profondeur / 2 + (x.z - base.z)), rang });
    }
    y += Math.max(...groupe.map((id) => t.elements.get(id).hauteur)) + ESPACE_LEVEE;
    rang++;
  }
  levee.haut = y;
}

/** Soulève `id` et tout ce qui repose dessus. Faux si rien ne repose dessus : le clic l'ouvre. */
function lever(id) {
  const ici = corpsDe(id);
  if (!ici || ui.deplacement || aPoser) return false;
  // Pile déjà soulevée : celui que l'on choisit s'ouvre.
  if (levee?.ids.includes(id)) return false;
  const dessus = Piles.dessus(etat, id).map((x) => x.id).filter((x) => ici.t.elements.has(x));
  baisser(true);
  if (!dessus.length) return false;
  const ids = [id, ...dessus];
  // Quelque chose devant : l'étagère sort d'abord, sinon la pile traverserait ses voisines.
  const { element } = Piles.trouver(etat, id);
  const gene = ici.r.reglette && rackSorti !== ici.r.cle && Piles.elements(etat, `${ici.d.id}:${ici.r.plateau}`)
    .some((x) => x.rangee < element.rangee && x.colonne < element.colonne + element.largeur && element.colonne < x.colonne + x.largeur);
  if (gene) tirerRack(ici.r.cle);
  levee = { rack: ici.r.cle, base: id, ids, tiree: gene };
  calculerLevee(ici, ids);
  const monter = () => {
    if (levee?.base !== id) return;
    ids.forEach((x) => viser(`levee:${x}`, 1, 0.7 + 0.07 * butsLevee.get(x).rang));
  };
  if (gene && !mouvementReduit()) setTimeout(monter, DUREE_RACK * 700); else monter();
  survol = null; bulle.hidden = true;
  appliquerNiveau(); mettreEnEvidence(); boutons(); reveiller();
  return true;
}

/** Repose la pile soulevée. */
function baisser(sansVue = false) {
  if (!levee) return false;
  for (const id of levee.ids) viser(`levee:${id}`, 0, 0.5);
  levee = null;
  if (!sansVue) { appliquerNiveau(); mettreEnEvidence(); boutons(); reveiller(); }
  return true;
}

/** Clic hors de la pile soulevée : elle redescend, l'étagère qu'elle avait fait sortir rentre, la vue revient.
 *  Une boîte ouverte la cache : elle attend, et on la retrouve soulevée. */
function reposerLevee() {
  if (!levee || ["boite", "objet"].includes(niveau())) return false;
  const { tiree, rack } = levee;
  baisser(tiree && rackSorti === rack);
  if (tiree && rackSorti === rack) rentrerRack();
  return true;
}

/** Après un changement de l'inventaire : la pile soulevée n'est gardée que si elle est restée la même. */
function verifierLevee() {
  if (!levee) return;
  const ici = corpsDe(levee.base), dessus = ici ? Piles.dessus(etat, levee.base).map((x) => x.id) : [];
  const ids = [levee.base, ...dessus];
  if (!ici || !dessus.length || ids.join() !== levee.ids.join()) return void baisser(true);
  calculerLevee(ici, ids);
}

/** Place les éléments soulevés d'une étagère ; vrai tant qu'ils flottent. */
function appliquerLevee(t, temps) {
  let flotte = false;
  const calme = modeEconomie || mouvementReduit() || performance.now() - dernierGeste > REPOS_FUMEE;
  for (const [id, x] of t.elements || []) {
    const v = valeurs.get(`levee:${id}`)?.v || 0, but = butsLevee.get(id);
    let { y, z } = x, penche = 0;
    if (v > 0 && but) {
      z += (but.z - x.z) * Math.min(1, v * 1.8);
      y += (but.y - x.y) * Math.max(0, (v - 0.32) / 0.68);
      if (!calme) { y += 0.03 * v * Math.sin(temps * 0.0017 + but.rang * 0.9); penche = 0.012 * v * Math.sin(temps * 0.0013 + but.rang * 1.7); flotte = true; }
    }
    x.objet.position.z = z;
    x.objet.position.y = y + x.pied + 0.07 * (valeurs.get(`survol:${id}`)?.v || 0);
    x.objet.rotation.z = penche;
  }
  return flotte;
}

/** Cadre la pile soulevée, avec ce qui l'entoure. */
function cadrerLevee() {
  const { d, e, r, t } = corpsDe(levee.base), base = t.elements.get(levee.base), k = d.k;
  const b = new THREE.Box3();
  for (const id of levee.ids) {
    const x = t.elements.get(id), but = butsLevee.get(id);
    b.expandByPoint(new THREE.Vector3(x.x - 0.6, but.y - 0.1, but.z - x.profondeur / 2)).expandByPoint(new THREE.Vector3(x.x + 0.6, but.y + x.hauteur + 0.1, but.z + x.profondeur / 2));
  }
  const manque = Math.max(0, 3.4 - (b.max.x - b.min.x)) / 2;
  b.min.x -= manque; b.max.x += manque; b.min.y = Math.min(b.min.y, base.y - 0.2);
  const course = rackSorti === r.cle ? -(r.zBase || 0) / k + r.profondeur + 0.15 : 0;
  b.applyMatrix4(new THREE.Matrix4().makeScale(k, k, k).setPosition(d.x + r.groupe.position.x, e.y + (r.y || 0) * k + d.rehausse, (d.z || 0) + (r.zBase || 0) + k * course));
  cadrer(b, -0.3, 0.24, 1.2);
}

/** Ce que l'on porte tient-il au-dessus de cette case d'étagère ? */
const tientIci = (c) => c?.type === "plateau_case"
  && Boolean(Piles.essayer(etat, c, objetExterne ? { type: objetExterne } : port || {}));

// --- Échanges : chaque pièce rejoint sa nouvelle place ---------------------------------------------
// Racks, tiroirs, étages, canisters, boîtes et appareils ne sautent pas d'un endroit à l'autre : on relève
// leurs positions avant le redessin, puis chacun va de l'ancienne à la nouvelle. Deux pièces échangées
// sortent, se croisent l'une devant l'autre et rentrent. Vaut aussi pour « Annuler » et les collègues.

const glissements = new Map();        // clé → {objet, ecart, bosse, t0, arrivee, pose}
const DUREE_GLISSE = 700;
let echangeDemande = null;            // {source, cible, main} : la pièce que l'on vient de lâcher
let lachesALaMain = new Set();        // boîtes et objets lâchés à la main : déjà à leur place, ils ne glissent pas

/** Tout ce qui se déplace dans la salle : clé → {objet, parent, id, contenu, genre, taille}. */
function pieces3d() {
  const m = new Map();
  for (const d of appareils3d.values()) {
    m.set(`a:${d.id}`, { objet: d.groupe, ombre: d.ombre, genre: "appareil", taille: d.profondeur + d.ep, id: d.id });
    for (const e of d.etages) for (const r of e.racks) {
      if (!r.groupe) continue;
      const rack = `r:${r.cle}`, contenuRack = [];
      m.set(rack, { objet: r.groupe, parent: `a:${d.id}`, id: r.id, contenu: contenuRack, genre: d.azote || d.coffre ? "canne" : "rack",
        taille: d.azote || d.coffre ? r.hauteur || 1 : (r.profondeur || 1) * (d.k || 1) });
      for (const t of r.tiroirs) {
        const interne = !r.fixe && !r.pile && !r.ouvert, contenu = [], parent = interne ? `t:${t.cle}` : rack;
        if (interne) m.set(parent, { objet: t.groupe, parent: rack, contenu, genre: "rack", taille: r.profondeur || 1 });
        const poser = (cle, objet) => { contenu.push(cle); contenuRack.push(cle); m.set(cle, { objet, parent, genre: "boite", taille: 0.5, id: cle }); };
        for (const { b, mesh } of t.boites) if (b) poser(`b:${b.id}`, mesh);
        for (const [id, x] of t.elements || []) if (!m.has(`b:${id}`)) poser(`o:${id}`, x.objet);
      }
    }
  }
  for (const p of m.values()) { p.objet.updateWorldMatrix(true, false); p.lieu = new THREE.Vector3().setFromMatrixPosition(p.objet.matrixWorld); }
  return m;
}

const clesPieces = (m, piece) => { const g = new Set(groupesDe(piece)); return [...m].filter(([, p]) => g.has(p.objet)).map(([cle]) => cle); };

/** Positions avant le redessin ; null quand rien ne doit glisser. */
function releverPlaces() {
  const demande = echangeDemande, laches = lachesALaMain;
  echangeDemande = null; lachesALaMain = new Set();
  // Même en mode économie (toujours le cas au téléphone) : 0,7 s d'image, et l'on voit ce qui a bougé.
  if (mouvementReduit() || document.hidden || ["boite", "objet"].includes(niveau())) return null;
  const places = pieces3d(), depuis = new Map();
  if (demande) {
    demande.anciennes = [clesPieces(places, demande.source), clesPieces(places, demande.cible)];
    if (demande.main) for (const cle of demande.anciennes[0]) places.get(cle).lieu.add(demande.main);
  }
  for (const [cle, p] of places) for (const c of p.contenu || []) if (cle.startsWith("t:") || !depuis.has(c)) depuis.set(c, cle);
  return { places, depuis, demande, laches };
}

/** Après le redessin : d'où vient chaque pièce, et le trajet qui l'amène à sa place. */
function glisserDepuis(avant) {
  const encours = new Map(glissements);
  glissements.clear();
  if (!avant) return;
  appliquerValeurs();
  const { places, depuis, demande, laches } = avant, apres = pieces3d(), origines = new Map();
  const memes = [...places].filter(([c]) => c.startsWith("a:")).map(([c]) => c).sort().join() ===
    [...apres].filter(([c]) => c.startsWith("a:")).map(([c]) => c).sort().join();
  if (!memes) return;   // autre pièce de la maison, appareil ajouté ou retiré : tout le décor change
  if (demande) [demande.cible, demande.source].forEach((piece, i) => clesPieces(apres, piece).forEach((cle, k) => {
    if (demande.anciennes[i][k]) origines.set(cle, demande.anciennes[i][k]); }));
  const parId = new Map([...places].filter(([, p]) => p.id && p.contenu).map(([cle, p]) => [p.id, cle]));
  /** Clé qu'avait cette pièce avant : son identifiant, l'échange demandé, ou l'ancien contenant de tout ce qu'elle porte. */
  const origine = (cle, p) => {
    if (!p.contenu) return places.has(cle) ? cle : null;
    if (p.id) return parId.get(p.id) || null;
    if (origines.has(cle)) return origines.get(cle);
    const lieux = new Set(p.contenu.map((c) => depuis.get(c)));
    const [seul] = lieux;
    return lieux.size === 1 && seul && places.get(seul).contenu.length === p.contenu.length && seul[0] === cle[0] ? seul : null;
  };
  const deplaces = new Map(), t0 = performance.now(), mobiles = [];
  for (const [cle, p] of apres) {
    const parent = deplaces.get(p.parent), de = laches.has(cle) ? null : origine(cle, p);
    const total = de ? places.get(de).lieu.clone().sub(p.lieu) : parent?.clone();
    if (!total) continue;
    deplaces.set(cle, total);
    const ecart = parent ? total.clone().sub(parent) : total.clone();
    if (ecart.length() > 0.06) mobiles.push({ cle, p, ecart });
  }
  if (mobiles.length > 80) return;
  let rang = 0;
  for (const { cle, p, ecart } of mobiles) {
    const ancien = encours.get(cle);
    // Le serveur vient de confirmer ce que l'on montrait déjà : le trajet continue.
    if (ancien && ancien.arrivee.distanceTo(p.lieu) < 0.05) { glissements.set(cle, { ...ancien, objet: p.objet, pose: null }); continue; }
    const loin = Math.hypot(ecart.x, ecart.y) > 0.3 || p.genre === "canne", second = loin && rang++ % 2;
    const bosse = !loin ? new THREE.Vector3()
      : p.genre === "canne" ? new THREE.Vector3(0, p.taille + (second ? 1.5 : 0.7), second ? 0.5 : 0)
      : p.genre === "boite" ? new THREE.Vector3(0, 0.45, second ? 1.3 : 0.6)
      : p.genre === "appareil" ? new THREE.Vector3(0, 0, second ? 0 : p.taille + 0.6)
      : new THREE.Vector3(0, 0, (p.taille + 0.2) * (second ? 2 : 1));
    const ombre = p.ombre || null;   // l'ombre au sol suit l'appareil
    if (ombre) Object.assign(ombre.userData, { x: ombre.position.x, z: ombre.position.z });
    glissements.set(cle, { objet: p.objet, ombre, ecart, bosse, t0, arrivee: p.lieu, pose: null });
  }
}

/** Boîte ouverte : où est chaque tube avant qu'elle soit refaite ; celui que l'on vient de lâcher part de la main. */
let tubeLache = null;
function releverTubes() {
  const lache = tubeLache;
  tubeLache = null;
  if (!boite3d || mouvementReduit() || document.hidden) return null;
  const lieux = new Map();
  for (const p of boite3d.positions) if (p.tube && p.corps) { p.corps.updateWorldMatrix(true, false); lieux.set(p.tube.id, new THREE.Vector3().setFromMatrixPosition(p.corps.matrixWorld)); }
  if (lache && lieux.has(lache.id)) lieux.set(lache.id, lache.lieu);
  return lieux;
}

/** Tubes déplacés, échangés ou ramenés par « Annuler » : chacun se lève, passe au-dessus des autres et descend dans son trou. */
function glisserTubes(avant) {
  if (!avant) return;
  const mobiles = [];
  for (const p of boite3d.positions) if (p.tube && p.corps && avant.has(p.tube.id)) {
    p.corps.updateWorldMatrix(true, false);
    const arrivee = new THREE.Vector3().setFromMatrixPosition(p.corps.matrixWorld), ecart = avant.get(p.tube.id).clone().sub(arrivee);
    if (Math.hypot(ecart.x, ecart.z) > 0.06) mobiles.push({ p, arrivee, ecart });
  }
  if (mobiles.length > 100) return;
  const t0 = performance.now();
  mobiles.forEach(({ p, arrivee, ecart }, i) => glissements.set(`tube:${p.tube.id}`, { objet: p.corps, ombre: null, ecart, arrivee, t0, pose: null,
    bosse: new THREE.Vector3(0, (p.corps.userData.hauteur || 1) + 0.5 + (i % 2) * 0.7, 0) }));
}

/** Écarts du moment, ajoutés par-dessus les positions de repos ; vrai tant que quelque chose glisse. */
function appliquerGlissements() {
  const adoucir = (x) => { const k = Math.min(1, Math.max(0, x)); return k * k * (3 - 2 * k); };
  for (const [cle, g] of glissements) {
    const k = Math.min(1, (performance.now() - g.t0) / DUREE_GLISSE);
    if (k >= 1 || !g.objet.parent) {
      if (g.ombre) g.ombre.position.x = g.ombre.userData.x, g.ombre.position.z = g.ombre.userData.z;
      glissements.delete(cle); continue;
    }
    const franc = g.bosse.lengthSq() > 0;
    const reste = 1 - (franc ? adoucir((k - 0.18) / 0.64) : adoucir(k)), sortie = franc ? adoucir(k / 0.34) * adoucir((1 - k) / 0.34) : 0;
    g.pose = g.ecart.clone().multiplyScalar(reste).addScaledVector(g.bosse, sortie)
      .divide(g.objet.parent.getWorldScale(new THREE.Vector3()));
    g.objet.position.add(g.pose);
    if (g.ombre) g.ombre.position.x = g.ombre.userData.x + g.pose.x, g.ombre.position.z = g.ombre.userData.z + g.pose.z;
  }
  return glissements.size > 0;
}

function retirerGlissements() {
  for (const g of glissements.values()) if (g.pose) { g.objet.position.sub(g.pose); g.pose = null; }
}

/** Valeurs animées : clé → {v, but}. Survivent aux reconstructions de la scène. */
const valeurs = new Map();
function animee(cle, depart = 0) {
  if (!valeurs.has(cle)) valeurs.set(cle, { v: depart, de: depart, but: depart, t: 1, duree: DUREE });
  return valeurs.get(cle);
}
const DUREE_FALCON = 1.7;
function viser(cle, but, duree = DUREE) {
  const a = animee(cle);
  if (a.but !== but) {
    const reduit = mouvementReduit();
    Object.assign(a, { de: reduit ? but : a.v, v: reduit ? but : a.v,
      but, t: reduit ? 1 : 0, duree: reduit ? 0.001 : duree });
    reveiller();
  }
}

function viserPorte(d, but) {
  const cle = `porte:${d.id}`;
  const incubateur = d.allure === "incubateur";   // sa buée sort par la porte vitrée
  if (!modeEconomie && !incubateur && animee(cle).but !== but && but === 1) lancerEffetFroid(d.buee);
  if (!but && incubateur) viser(`vitre:${d.id}`, 0, DUREE_PORTE);
  viser(cle, but, DUREE_PORTE);
}

/** Caméra en orbite autour d'une cible, avec ses buts (transitions douces). */
const orbite = {
  cible: new THREE.Vector3(), lacet: -0.35, tangage: 0.35, distance: 12,
  but: { cible: new THREE.Vector3(), lacet: -0.35, tangage: 0.35, distance: 12 },
  de: null, t: 1,
};
/** Lance un trajet de caméra adouci vers orbite.but. */
let dejaCadre = false;
function voyager() {
  if (mouvementReduit()) {
    Object.assign(orbite, { lacet: orbite.but.lacet, tangage: orbite.but.tangage,
      distance: orbite.but.distance, de: null, t: 1 });
    orbite.cible.copy(orbite.but.cible);
    return reveiller();
  }
  if (!dejaCadre) {
    // Premier affichage : la caméra se pose directement, sans trajet.
    dejaCadre = true;
    Object.assign(orbite, { lacet: orbite.but.lacet, tangage: orbite.but.tangage, distance: orbite.but.distance, t: 1 });
    orbite.cible.copy(orbite.but.cible);
    return reveiller();
  }
  orbite.de = { cible: orbite.cible.clone(), lacet: orbite.lacet, tangage: orbite.tangage, distance: orbite.distance };
  orbite.t = 0;
  reveiller();
}
/** La main reprend la caméra : le trajet en cours s'arrête là. */
function arreterVoyage() {
  orbite.t = 1;
  Object.assign(orbite.but, { lacet: orbite.lacet, tangage: orbite.tangage, distance: orbite.distance });
  orbite.but.cible.copy(orbite.cible);
}
/** Le trajet s'achève d'un coup : un objet pris sur l'étagère se pose dans une vue déjà cadrée. */
function terminerVoyage() {
  if (orbite.t >= 1) return;
  Object.assign(orbite, { lacet: orbite.but.lacet, tangage: orbite.but.tangage, distance: orbite.but.distance, t: 1 });
  orbite.cible.copy(orbite.but.cible);
  reveiller();
}

// --- Outils de construction --------------------------------------------------------------

let environnement = null;
// --- Construction de la salle ----------------------------------------------------------------

let emplacementAjout = null;
// Décor du labo (meubles, sans mur) : construit une fois, gardé entre deux reconstructions.
let decor = null;
// Seuls les vrais appareils, ceux qu'on ouvre, sont dans la salle : plus de meubles de décor.
let decorVisible = false;
const OUVERTURE_PORTE = Math.PI * 0.56;   // un peu plus que l'équerre
const OUVERTURE_TIREE = Math.PI * 0.74;   // la porte s'écarte encore dès qu'un étage ou un tiroir sort

function construireSalle() {
  // Les curseurs de l'aperçu changent uniquement le caisson. Le contenu
  // garde son maillage et ses textures pendant tout le geste.
  decor?.removeFromParent();
  // La copie d'un objet que l'on vient de lâcher attend la réponse du serveur ; la reconstruction
  // pose le vrai objet à sa place : la copie s'en va, sans libérer les matières qu'elle partage.
  for (const copie of copiesEnAttente) copie.removeFromParent();
  copiesEnAttente.clear();
  piecesCachees.clear();
  vider(sceneSalle);
  cibles = ciblesSalle = [];
  appareils3d = new Map();

  // Seuls les appareils de la salle choisie sont posés dans la pièce 3D.
  // Sur téléphone, un seul est construit : celui qu'on regarde.
  const liste = etat.appareils.filter((a) => (enTelephone() ? a.id === ui.appareil : window.dansSalleCourante?.(a) ?? true)).map(decrireAppareil);
  // Les étagères murales prennent leur place dans la rangée, comme les autres appareils, mais elles
  // sont plaquées au mur : leur dos s'aligne sur le dos de l'appareil le plus profond, sans rien devant.
  const posees = liste.filter((d) => d.allure !== "etagere_murale");
  const fond = posees.length ? Math.max(...posees.map((d) => d.profondeur + d.ep)) : 0;
  let x = 0;
  for (const d of liste) {
    d.x=x+d.ep;
    d.z = d.allure === "etagere_murale" ? -Math.max(0, fond - d.profondeur - d.ep) : 0;
    x += d.coqueL + ECART_APPAREIL;   // même espace partout : une porte s'ouvre vers l'avant, pas sur le voisin
  }
  // Au bout de la rangée, un emplacement vide marqué « + » pour ajouter un appareil.
  const LARGEUR_AJOUT = 4.8;
  const xAjout = liste.length ? liste.at(-1).x + liste.at(-1).largeur + liste.at(-1).ep
    + (liste.at(-1).coffre ? 3.2 : 0) + ECART_APPAREIL : 0;
  const total = xAjout + LARGEUR_AJOUT;
  eclairer(sceneSalle, environnement, Math.max(8, total * 0.75, ...liste.map((d) => Math.max(d.hauteur,d.profondeur) + 2)));
  for (const d of liste) {
    d.x -= total / 2;
    d.sobre = true;
    d.groupe = construireAppareil(d);
    collerPhoto(d);
    d.groupe.position.set(d.x,d.rehausse,d.z || 0);
    sceneSalle.add(d.groupe);
    if (!d.paillasse) d.ombre = contact(sceneSalle,d.x+d.largeur/2,-0.357,(d.z || 0)-(d.profondeur+d.ep)/2,d.coqueL,d.profondeur+d.ep+0.55);
    appareils3d.set(d.id, d);
  }
  emplacementAjout = enTelephone() ? null : construireEmplacementAjout(LARGEUR_AJOUT);
  emplacementAjout?.position.set(xAjout - total / 2, -0.35, 0);
  if (emplacementAjout) sceneSalle.add(emplacementAjout);
  if (decorVisible) {
    decor ||= construireDecor();
    placerDecor(decor, { x0: liste.length ? liste[0].x - liste[0].ep : xAjout - total / 2,
      x1: xAjout + LARGEUR_AJOUT - total / 2, sol: -0.36 });
    sceneSalle.add(decor);
  }

  // Grès clair le jour, gris très foncé en thème sombre.
  const nuit = window.CryoPalettes?.modeActif() === "sombre";
  const sol = toile(nuit ? "gres-nuit" : "gres", 256, 256, g => {
    g.fillStyle = nuit ? "#1b1d20" : "#b5c3cc"; g.fillRect(0,0,256,256);
    let seed = 59;
    const hasard = () => (seed = seed * 16807 % 2147483647)/2147483647;
    for (let i=0;i<18000;i++) {
      g.fillStyle = i%2 ? (nuit ? "#ffffff08" : "#ffffff20") : (nuit ? "#00000020" : "#23374610");
      g.fillRect(hasard()*256,hasard()*256,1,1);
    }
    g.strokeStyle = nuit ? "#0f1012" : "#798e9b"; g.strokeRect(0,0,256,256);
    g.strokeStyle = nuit ? "#2b2e32" : "#dae4ea"; g.strokeRect(1,1,254,254);
  });
  sol.wrapS = sol.wrapT = THREE.RepeatWrapping;
  const taille = Math.max(600,total*12);
  sol.repeat.set(taille/4,taille/4);
  const dalle = new THREE.Mesh(new THREE.PlaneGeometry(taille,taille),
    // La nuit, mat : un sol brillant renvoyait une grande tache de lumière.
    new THREE.MeshStandardMaterial(nuit ? {map:sol,roughness:1,envMapIntensity:0.35} : {map:sol,roughness:0.48}));
  dalle.rotation.x = -Math.PI/2;
  dalle.position.y = -0.36;
  dalle.receiveShadow = true;
  sceneSalle.add(dalle);
  alleger();
  etatConstruit = etat;
  preparerMatieres();
}

/** Compile d'avance, sans bloquer la page, les matières des appareils encore fermés : la première
 *  ouverture d'une porte n'attend plus la carte graphique. */
let preparation = 0;
function preparerMatieres() {
  clearTimeout(preparation);
  preparation = setTimeout(() => {
    if (sceneCourante === sceneSalle) renderer.compile(sceneSalle, camera);
  }, 300);
}

let boite3d = null;   // {b, plan, groupe, couvercle, positions: [{texte, groupe, tube, x, z}]}

// --- La boîte sort de l'appareil et vient s'ouvrir devant nous ; refermée, elle y retourne ---------
// Un seul film, joué à l'endroit puis à l'envers : la vraie boîte du tiroir se soulève et s'approche, se fond
// dans la boîte ouverte, puis le couvercle bascule. La fiche glisse au même pas, contre le bord de la vue.
// Aux deux bouts, l'image est exactement celle de la salle, ou celle de la boîte ouverte.
const DUREE_OUVRIR = 700, DUREE_RANGER = 600;
const COUCHE_TRAJET = 2;   // la boîte en vol se redessine seule par-dessus le voile
let trajetBoite = null;   // {sens: 1 ouvre, -1 range, id, p: 0 dans l'appareil … 1 ouverte, porteur, autre: caméra de l'autre scène, salle et boite: tailles de la vue}
let feuilles = null, derniereTaille = null, oeilTrajet = null;

// Aucun trajet possible (objet posé, boîte voisine, place derrière nous) : la dernière image s'efface sur la nouvelle.
const DUREE_FONDU = 200;
let fonduVue = null;   // {l, h: taille de l'image gardée, actif, depuis}
let feuilleFondu = null, vueMontree = null;

function garderVue() {
  renderer.render(sceneCourante, camera);
  (feuilleFondu ||= creerFeuilles()).copier(renderer);
  fonduVue = { ...derniereTaille, actif: false, depuis: null };
}
function oublierVue() {
  fonduVue = null;
  feuilleFondu?.liberer();
}
/** Pose l'ancienne image sur celle du moment (`toute` : sa taille) ; vrai tant qu'elle s'efface. */
function fondreVue(toute) {
  const f = fonduVue;
  if (!f?.actif) return false;
  const passe = f.depuis === null ? 0 : (performance.now() - f.depuis) / DUREE_FONDU;
  if (passe >= 1) { oublierVue(); return false; }
  feuilleFondu.effacer(renderer, 1 - etape(passe, 0, 1), toute.l / f.l, toute.h / f.h);
  f.depuis ??= performance.now();
  return true;
}

const boiteRangee = (id) => trouverPlace(id)?.t.boites.find((x) => x.b?.id === id)?.mesh || null;
const tailleVue = () => ({ l: canvas.parentElement?.clientWidth || 0, h: canvas.parentElement?.clientHeight || 0 });

/** Vrai si la boîte rangée est devant cette caméra ; un peu hors champ, elle entre par le bord de l'image. */
function boiteDevant(mesh, cam) {
  if (!mesh || !cam) return false;
  mesh.updateWorldMatrix(true, false);
  const p = new THREE.Vector3().setFromMatrixPosition(mesh.matrixWorld).project(cam);
  return Math.abs(p.x) < 3 && Math.abs(p.y) < 3 && p.z > -1 && p.z < 1;
}

/** Par où la boîte quitte sa place : par le haut d'un tiroir ou d'un étage sorti, par le côté d'une étagère, sinon devant. */
function degager(id, mesh, repos) {
  const { r, t } = trouverPlace(id), monde = new THREE.Vector3(), k = repos.getMaxScaleOnAxis();
  if (r.lateral) return monde.set(-1, 0, 0).transformDirection(mesh.parent.matrixWorld).multiplyScalar(BOITE.l * k);
  if (!r.pile && (animee(`tiroir:${t.cle}`).v > 0.5 || (r.ouvert && animee(`rack:${r.cle}`).v > 0.5)))
    return monde.set(0, trajetBoite.fermee.cotes.y * k * 1.3, 0);
  return monde.set(0, 0, 1).transformDirection(repos).multiplyScalar(BOITE.p * k * 1.05);
}

function lancerTrajet(sens, cam, reprise = null) {
  const { b, porteur, charniere, positions } = boite3d, angle = charniere.rotation.x, autre = cam.clone(), ici = tailleVue();
  charniere.rotation.x = 0;
  const ouverte = mesurer(porteur, new Set(positions.map((p) => p.groupe)));
  charniere.rotation.x = angle;
  const la = (sens > 0 ? reprise?.salle : reprise?.boite) || derniereTaille || ici;
  const t = trajetBoite = { sens, id: b.id, p: reprise ? reprise.p : sens > 0 ? 0 : 1, temps: null, mesh: null, porteur, charniere, ouverte, autre,
    salle: sens > 0 ? la : ici, boite: sens > 0 ? ici : la, l: Math.max(la.l, ici.l), h: Math.max(la.h, ici.h),
    rayon: getComputedStyle(conteneur).borderTopLeftRadius,
    sols: sceneBoite.children.filter((x) => x.isMesh).map((x) => [x.material, x.material.opacity]) };
  if (!autre.view?.enabled) autre.aspect = la.l / la.h;
  etendre(autre, la, t.l, t.h);
  autre.matrixWorldInverse.copy(autre.matrixWorld).invert();
  t.pres = autre.near;
  // L'image garde la plus grande des deux tailles ; un bord mobile la découpe, et la fiche glisse contre lui.
  const principal = t.principal = conteneur.closest("main"), fiche = document.getElementById("fiche"), dl = t.salle.l - t.boite.l, dh = t.salle.h - t.boite.h;
  principal?.classList.add("trajet-boite");
  Object.assign(canvas.style, { width: `${t.l}px`, height: `${t.h}px` });
  if (fiche && (dl > 1 || dh > 1) && fiche.hidden === sens < 0) {
    t.glissants = [fiche, document.getElementById("poignee-fiche")];
    fiche.style.animation = "none";
    if (sens < 0) {      // déjà refermée pour la page : son image finit de sortir
      const m = principal.getBoundingClientRect(), c = conteneur.getBoundingClientRect(), jeu = parseFloat(getComputedStyle(principal).gap) || 0;
      const l = dl > 1 ? dl - jeu : c.width, h = dh > 1 ? dh - jeu : c.height;
      fiche.classList.add("sort");
      Object.assign(fiche.style, { left: `${c.right - m.left - l}px`, top: `${c.bottom - m.top - h}px`, width: `${l}px`, height: `${h}px` });
    }
  }
  suivreBord(t);
  // La page peut être cachée ou quitter la 3D en plein vol : rien ne doit rester décalé.
  t.garde = setInterval(() => { if (!canvas.isConnected || document.hidden) { finirTrajet(); if (canvas.isConnected) reveiller(); } }, 150);
}

/** Avancée vers nous, de 0 à 1 : la boîte, le bord de la vue et la fiche la suivent ensemble. */
const approche = (t) => etape(t.p, 0.08, 0.74);

function suivreBord(t) {
  const v = approche(t), l = THREE.MathUtils.lerp(t.salle.l, t.boite.l, v), h = THREE.MathUtils.lerp(t.salle.h, t.boite.h, v);
  const ici = t.sens > 0 ? t.boite : t.salle;
  canvas.style.clipPath = `inset(0 ${t.l - l}px ${t.h - h}px 0 round ${t.rayon})`;
  for (const e of t.glissants || []) e.style.translate = `${l - t.boite.l}px ${h - t.boite.h}px`;
  for (const e of [etagere, corbeille3d]) e.style.translate = `${l - ici.l}px ${h - ici.h}px`;
  const outils = barre.querySelector(".outils");
  if (outils) outils.style.translate = `${l - ici.l}px 0`;
}

function finirTrajet() {
  const t = trajetBoite;
  if (!t) return;
  trajetBoite = null;
  clearInterval(t.garde);
  for (const [m, opacite] of t.sols) m.opacity = opacite;
  t.porteur.matrixAutoUpdate = true;
  if (t.mesh) { t.mesh.matrixWorldAutoUpdate = true; t.mesh.traverse((o) => o.layers.disable(COUCHE_TRAJET)); }
  feuilles?.liberer();
  t.principal?.classList.remove("trajet-boite");      // la toile a pu quitter la page entre-temps
  Object.assign(canvas.style, { width: "", height: "", clipPath: "" });
  for (const e of [...(t.glissants || []), etagere, corbeille3d, barre.querySelector(".outils")]) if (e) e.style.translate = "";
  if (t.glissants && t.sens < 0) {
    const [fiche] = t.glissants;
    fiche.classList.remove("sort");
    Object.assign(fiche.style, { left: "", top: "", width: "", height: "", animation: "" });
  }
  if (fonduVue && !fonduVue.actif) oublierVue();
  if (t.sens < 0) viderBoite();
  else if (boite3d?.b.id === t.id) {
    valeurs.set(`couvercle:${t.id}`, { v: 1, de: 1, but: 1, t: 1, duree: DUREE });
    t.charniere.rotation.x = -1.9;
  }
}

/** Avance le trajet ; vrai tant qu'il dure. Une image qui se fait attendre le ralentit, sans le faire sauter. */
function avancerTrajet() {
  const t = trajetBoite;
  if (!t) return false;
  const temps = performance.now(), ecart = t.temps === null ? 0 : temps - t.temps;
  if (t.temps !== null) t.temps = temps;
  t.p = THREE.MathUtils.clamp(t.p + t.sens * (ecart > 400 ? ecart : Math.min(ecart, 50)) / (t.sens > 0 ? DUREE_OUVRIR : DUREE_RANGER), 0, 1);
  const ici = tailleVue(), prevue = t.sens > 0 ? t.boite : t.salle;
  if (t.p === (t.sens > 0 ? 1 : 0) || !boiteRangee(t.id) || Math.abs(ici.l - prevue.l) > 1 || Math.abs(ici.h - prevue.h) > 1) finirTrajet();
  return true;
}

/** La salle a pu être reconstruite en vol : la boîte à suivre est celle qui s'y trouve maintenant. */
function suivreBoite(t, mesh) {
  if (t.mesh === mesh) return;
  if (t.mesh) t.mesh.matrixWorldAutoUpdate = true;
  t.mesh = mesh;
  t.fermee = mesurer(mesh, new Set([mesh.userData.fleche]));
  mesh.matrixWorldAutoUpdate = false;
  mesh.traverse((o) => o.layers.enable(COUCHE_TRAJET));
  sceneSalle.traverse((o) => { if (o.isLight) o.layers.enable(COUCHE_TRAJET); });
}

/** Dessine l'image du trajet ; `camera` est celle de la scène d'arrivée. Faux si la place ne se voit pas : pas de trajet. */
function rendreTrajet() {
  const t = trajetBoite, mesh = boiteRangee(t.id), ouvre = t.sens > 0, { l, h } = t;
  let cachee = !mesh;
  for (let o = mesh; o; o = o.parent) cachee ||= !o.visible;
  camera.updateMatrixWorld();
  if (cachee || (t.sens < 0 && t.temps === null && !boiteDevant(mesh, camera))) {
    if (fonduVue) fonduVue.actif = true;
    finirTrajet();
    return false;
  }
  suivreBoite(t, mesh);
  feuilles ||= creerFeuilles();
  const salle = ouvre ? t.autre : camera, loupe = ouvre ? camera : t.autre;
  const vueAvant = camera.view?.enabled ? { ...camera.view } : null;
  etendre(camera, ouvre ? t.boite : t.salle, l, h);
  const v = approche(t), leve = etape(t.p, 0, 0.26), fondu = etape(t.p, 0.5, 0.72), voile = etape(v, 0.06, 0.5);
  t.charniere.rotation.x = -1.9 * etape(t.p, 0.68, 1);

  // Au repos dans l'appareil, dégagée de sa place, puis telle qu'on la verra ouverte.
  mesh.updateMatrix();
  mesh.parent.updateWorldMatrix(true, false);
  const repos = mesh.parent.matrixWorld.clone().multiply(mesh.matrix), k = repos.getMaxScaleOnAxis();
  const { fermee, ouverte } = t, l0 = fermee.cotes.x * k, l1 = ouverte.cotes.x;
  const depart = fermee.centre.clone().applyMatrix4(repos).addScaledVector(degager(t.id, mesh, repos), leve);
  const vue = entre(voir(depart, new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(repos)), l0, salle, l, h),
    voir(ouverte.centre, new THREE.Quaternion(), l1, loupe, l, h), v);
  const haut = THREE.MathUtils.lerp(fermee.cotes.y / fermee.cotes.x, ouverte.cotes.y / ouverte.cotes.x, v);
  const profond = THREE.MathUtils.lerp(fermee.cotes.z / fermee.cotes.x, ouverte.cotes.z / ouverte.cotes.x, v);
  // Tout près de nous, elle ne doit pas être coupée par le plan avant de la caméra.
  salle.near = Math.min(ouvre ? t.pres : salle.near, 0.4 * salle.projectionMatrix.elements[0] * l0 * l / 2 / vue.taille);
  salle.updateProjectionMatrix();
  // La salle effacée, sa perspective rejoint celle de la boîte ouverte : les deux modèles se fondent sans se décaler.
  const oeil = accorder(oeilTrajet ||= new THREE.PerspectiveCamera(), salle, loupe, etape(v, 0.5, 0.76));
  oeil.layers.set(COUCHE_TRAJET);
  const poser = (cam) => {
    mesh.matrixWorld.copy(habiller(placer(vue, l0, cam, l, h), fermee, k, haut, profond));
    mesh.matrixWorldNeedsUpdate = true;
  };
  t.porteur.matrixAutoUpdate = false;
  t.porteur.matrix.copy(habiller(placer(vue, l1, loupe, l, h), ouverte, 1, haut, profond));
  t.porteur.matrixWorldNeedsUpdate = true;
  for (const [matiere, opacite] of t.sols) matiere.opacity = opacite * Math.max(0, v * 5 - 4);

  const fond = sceneBoite.background, premiere = t.temps === null;
  // Une scène sur le fond de la vue ouverte.
  const surFond = (scene, oeil) => {
    const sien = scene.background;
    feuilles.voiler(renderer, fond);
    renderer.clearDepth();
    scene.background = null;
    renderer.autoClear = false;
    renderer.shadowMap.needsUpdate = true;
    try { renderer.render(scene, oeil); } finally { scene.background = sien; renderer.autoClear = true; }
  };
  const dessinerSeule = () => { poser(oeil); surFond(sceneSalle, oeil); };
  const dessinerSalle = () => { poser(salle); renderer.shadowMap.needsUpdate = true; renderer.render(sceneSalle, salle); };
  feuilles.etendreFond(l / t.boite.l, h / t.boite.h);
  // Tout est préparé avant la première image : la carte graphique ne s'arrête pas en plein vol.
  if (premiere) { dessinerSalle(); dessinerSeule(); feuilles.copier(renderer); surFond(sceneBoite, loupe); feuilles.effacer(renderer, 0); }
  // Dans l'appareil ; puis la boîte seule, que rien ne cache plus, ni voisine ni porte ; puis la boîte ouverte.
  if (voile && fondu < 1) dessinerSeule();
  if (voile && voile < 1) feuilles.copier(renderer);
  if (voile < 1) dessinerSalle();
  if (voile && voile < 1) feuilles.effacer(renderer, voile);
  if (fondu) {
    if (fondu < 1) feuilles.copier(renderer);
    surFond(sceneBoite, loupe);
    if (fondu < 1) feuilles.effacer(renderer, 1 - fondu);
  }
  if (vueAvant) camera.setViewOffset(vueAvant.fullWidth, vueAvant.fullHeight, vueAvant.offsetX, vueAvant.offsetY, vueAvant.width, vueAvant.height);
  else camera.clearViewOffset();
  suivreBord(t);
  if (premiere) t.temps = performance.now();
  return true;
}

/** La boîte ou l'objet refermé rend sa mémoire tout de suite, sans attendre l'ouverture suivante. */
function viderBoite() {
  vider(sceneBoite);
  ciblesBoite = [];
  alleger();
}

/** Tubes au repos et cases ordinaires d'une boîte ou d'un portoir : dessinés d'un bloc (voir `regrouper`). */
function grouperTubes(o) {
  if (!o.positions?.length) return null;
  const exemplaires = [];
  for (const p of o.positions) {
    if (p.corps) {
      p.corps.position.set(0, p.hauteurBase || 0, 0);
      const bouchon = p.corps.userData.bouchon || p.corps.children[1];
      exemplaires.push({ racine: p.corps, repos: () => p.corps.visible && !originaux.has(p.corps) && p.corps.position.x === 0
        && !glissements.has(`tube:${p.tube?.id}`) && p.corps.position.z === 0 && Math.abs(p.corps.position.y - (p.hauteurBase || 0)) < 1e-4
        && !(bouchon?.material?.emissive && bouchon.material.emissive.getHex()) });
    }
    if (p.trou?.visible) {
      const ordinaire = p.trou.material;
      exemplaires.push({ racine: p.trou, repos: () => p.trou.visible && p.trou.material === ordinaire });
    }
  }
  return regrouper(o.groupe, exemplaires);
}

function construireBoiteOuverte(b) {
  if (boite3d?.texturePlan) boite3d.texturePlan.dispose();
  vider(sceneBoite);
  cibles = ciblesBoite = [];
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const parent = etat.tubes[ui.falcon];
  const o = fabriquerBoiteOuverte(b, tubes);
  const place = parent && o.positions.find((p) => p.tube?.id === parent.id);
  if (place) {
    // Conserver le repère de la case et les cibles de toutes les autres positions.
    place.corps.visible = false;
    const micros = CryoTableauBoite.microtubes(parent).map((m, i) =>
      ({ ...m, position: String(i + 1), type_tube: "Microtube 0,5 mL" }));
    const ouvert = fabriquerFalconContenant({ parent, contenu: parent.nom, couleur: couleurTube(parent) }, micros);
    place.groupe.add(ouvert.groupe);
    ouvert.groupe.scale.setScalar(1 / 3);
    const depart = place.corps.userData.hauteur + 0.8;
    const levee = depart + 0.75;
    o.placerEtiquettes = ouvert.placerEtiquettes;
    o.axeFalcon = place.x - o.L / 2;
    o.sommet = levee + ouvert.hauteur / 3;
    o.animerFalcon = (v) => {
      const lever = Math.min(1, v * 5);
      ouvert.groupe.position.y = depart + (levee - depart) * lever;
      if (o.plan.horizontal) {
        ouvert.groupe.rotation.z = -(1 - lever) * Math.PI / 2;
        ouvert.groupe.position.x = -1.66 * (1 - lever);
        ouvert.groupe.position.y += (1 - lever) * 0.51;
      }
      ouvert.animer(Math.max(0, (v - 0.2) / 0.8));
    };
  }
  eclairer(sceneBoite, environnement, Math.max(o.L, o.P) * 0.9 + 3);
  const porteur = new THREE.Group();   // ce que déplace l'arrivée depuis l'appareil
  porteur.add(o.groupe);
  sceneBoite.add(porteur);
  const socle = new THREE.Mesh(new THREE.PlaneGeometry(200,200),new THREE.ShadowMaterial({opacity:0.16,depthWrite:false}));
  socle.rotation.x=-Math.PI/2;
  socle.position.set(0, -0.12, 0);
  socle.receiveShadow = true;
  sceneBoite.add(socle);
  contact(sceneBoite,0,-0.117,0,o.L+0.3,o.P+0.3);
  alleger();
  boite3d = { b, parent: ui.falcon, porteur, ...o, regrouper: grouperTubes(o) };
  boiteConstruite = signatureBoite(b);
}

/**
 * Objet posé ouvert seul (bouteille, plaque, carton…) : le même modèle que dans la vue générale,
 * à part de son plateau, sur un sol d'ombre, en grand. Reconstruit quand sa fiche change.
 */
let objet3d = null;   // {id, signature, groupe}
// Le puits choisi n'en fait pas partie : il s'allume (eclairerPuits) sans refaire la plaque.
function signatureObjet(o) { return JSON.stringify([o.id, o.type, o.nom, o.champs, o.largeur, o.profondeur, o.hauteur]); }

/** Plaque posée : la plaque de la vue générale, ses puits remplis selon la fiche, chacun cliquable. */
function plaqueObjet(o, n) {
  const definition = etat.catalogue_objets?.[o.type] || {};
  const parCote = n === 384 ? [16, 24] : { 6: [2, 3], 12: [3, 4], 24: [4, 6], 48: [6, 8], 96: [8, 12] }[n] || [8, 12];
  const puits = o.champs?.puits || {};
  const positions = [], contenus = [];
  // Un même contenu, une même teinte (comme les tubes d'un portoir) : les séries se voient d'un coup d'œil.
  const couleurs = new Map(tubesDuPortoir(o.champs || {}).map((t) => [t.texte, t.couleur]));
  for (let l = 0; l < parCote[0]; l++) for (let c = 0; c < parCote[1]; c++) {
    const texte = `${String.fromCharCode(65 + l)}${c + 1}`;
    positions.push({ texte, ligne: l + 1, colonne: c + 1 });
    if (String(puits[texte] || "").trim()) contenus.push({ id: `puits:${texte}`, position: texte, nom: puits[texte],
      couleur_vue: couleurs.get(texte) || "#d8325c" });
  }
  const p = fabriquerPlaqueOuverte({ positions, plaque: definition.modele === "deep-well" ? "deep" : "oui", contenu: o.nom }, contenus);
  p.charniere.rotation.x = -1.9;
  for (const m of ciblesBoite) {
    const c = m.userData.cible;
    if (c?.type === "tube" || c?.type === "position") {
      const texte = c.texte.split(" — ")[0];
      m.userData.cible = { type: "puits", texte, plein: c.type === "tube", texteInfo: c.texteInfo || c.texte };
    } else if (c?.type === "couvercle") m.userData.cible = null;
  }
  ciblesBoite = cibles = ciblesBoite.filter((m) => m.userData.cible);
  p.pas = p.plan.cellule;
  // Le milieu choisi reste dans son puits ; porté, il passe au-dessus de la plaque.
  p.leve = 0; p.porte = p.hauteur + 0.1;
  return p;
}

/** Portoir posé ouvert seul : rangé comme une boîte. Chaque trou est une position cliquable, ses tubes
 * sont ceux de la fiche, la ligne et la colonne visées s'allument (eclairerPuits). */
function portoirObjet(o, modele) {
  const grille = { ...GRILLES_PORTOIRS[modele] };
  if (modele === "portoir-ouvert") Object.assign(grille, { nx:o.champs?.nx || 16, nz:o.champs?.nz || 5 });
  const MM = 0.05;
  const groupe = new THREE.Group();
  // Le portoir vide ; chaque tube de la fiche est posé à part dans son trou, pour le saisir et le déplacer.
  const modeleVu = sansCibles(() => fabriquerObjet(modele, { tubes: [], nx:grille.nx, nz:grille.nz }));
  modeleVu.traverse((x) => { if (x.isMesh) { x.castShadow = true; x.receiveShadow = true; } });
  groupe.add(modeleVu);
  const H = grille.H * MM, pas = grille.pas * MM, L = grille.nx * pas, P = grille.nz * pas;
  const puits = o.champs?.puits || {};
  const couleurs = new Map(tubesDuPortoir(o.champs || {}).map((t) => [t.texte, t.couleur]));
  const surface = new THREE.PlaneGeometry(pas, pas);
  const invisible = new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide });
  const ouverture = new THREE.CircleGeometry(grille.rTrou * MM * 1.15, 28);
  const positions = [];
  for (let j = 0; j < grille.nz; j++) for (let i = 0; i < grille.nx; i++) {
    const texte = `${String.fromCharCode(65 + j)}${i + 1}`;
    const p = trouPortoir(grille, texte);
    const trou = new THREE.Mesh(ouverture, new THREE.MeshBasicMaterial({ color: "#536775", depthWrite: false }));
    trou.rotation.x = -Math.PI / 2; trou.position.set(p.x, H + 0.012, p.z);
    trou.visible = false; trou.raycast = () => {}; trou.renderOrder = 2;
    groupe.add(trou);
    const zone = new THREE.Mesh(surface, invisible);
    zone.rotation.x = -Math.PI / 2; zone.position.set(p.x, H + 0.02, p.z);
    groupe.add(zone);
    const nom = String(puits[texte] || "").trim();
    const cible = { type: "puits", texte, plein: Boolean(nom), texteInfo: nom ? `${texte} — ${nom}` : `${texte} ${traduire("libre")}` };
    cliquable(zone, cible);
    const entree = { texte, trou, ligne: j, colonne: i, x: p.x, z: p.z };
    if (nom) {
      // Le tube se saisit par n'importe quelle partie (bouchon, corps) : il porte la cible de son trou.
      const g = new THREE.Group(), corps = new THREE.Group();
      g.position.set(p.x, 0, p.z);
      g.add(corps);
      groupe.add(g);
      corps.userData.hauteur = 0.9;
      const tube = sansCibles(() => tubePortoir(modele, { texte, couleur: couleurs.get(texte) || "#2563eb" }));
      corps.add(tube);
      corps.traverse((x) => { if (x.isMesh) { x.castShadow = true; cliquable(x, cible); } });
      entree.corps = corps;
    }
    positions.push(entree);
  }
  // Repères A, B… à gauche, 1, 2… devant, et bandes qui s'allument sur la ligne et la colonne visées.
  const reperes = { lignes: [], colonnes: [] }, bandes = { lignes: [], colonnes: [] };
  const taille = THREE.MathUtils.clamp(pas, 0.2, 0.38);
  const lumiere = () => new THREE.MeshBasicMaterial({ color: "#ffd24d", transparent: true, opacity: 0,
    depthWrite: false, toneMapped: false, blending: THREE.AdditiveBlending });
  const bandeDe = (l, p, x, z, decalage) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(l, p), lumiere());
    m.rotation.x = -Math.PI / 2; m.position.set(x, H + 0.03 + decalage, z);
    m.renderOrder = 3; m.visible = false; m.raycast = () => {};
    groupe.add(m);
    return m;
  };
  for (let j = 0; j < grille.nz; j++) {
    const z = trouPortoir(grille, `${String.fromCharCode(65 + j)}1`).z;
    const s = pilule(String.fromCharCode(65 + j), { taille });
    s.position.set(-L / 2 - 0.4, H + 0.15, z); s.userData.taille = s.scale.clone();
    groupe.add(s); reperes.lignes[j] = s;
    bandes.lignes[j] = bandeDe(L, pas * 0.92, 0, z, 0);
  }
  for (let i = 0; i < grille.nx; i++) {
    const x = trouPortoir(grille, `A${i + 1}`).x;
    const s = pilule(String(i + 1), { taille });
    s.position.set(x, H + 0.15, P / 2 + 0.45); s.userData.taille = s.scale.clone();
    groupe.add(s); reperes.colonnes[i] = s;
    bandes.colonnes[i] = bandeDe(pas * 0.92, P, x, 0, 0.002);
  }
  // leve : le tube choisi sort à moitié ; porte : le tube porté passe au-dessus des autres.
  return { groupe, positions, reperes, bandes, hauteur: H, pas, leve: 0.9, porte: 2.0 };
}

/** Plaque posée ouverte seule : le puits visé allume sa ligne et sa colonne, le puits choisi reste marqué. */
function eclairerPuits(p) {
  const visee = survol?.userData.cible;
  // Pendant un port, c'est le trou libre où le tube se cale qui s'allume.
  const texte = porte3d?.objet ? porte3d.cible : visee?.type === "puits" ? visee.texte : null;
  // Puits cochés dans le tableau (sélection multiple) : marqués aussi, leurs tubes sortent à moitié.
  const coches = new Set(window.CryoTableauBoite?.selection(objet3d?.id) || []);
  const coche = (x) => coches.has(`puits:${x.texte}`);
  for (const x of p.positions) if (x.corps) viser(`puits:${objet3d?.id}:${x.texte}`, x.texte === ui.puitsChoisi || coche(x) ? 1 : 0, 0.22);
  const caseVisee = texte ? p.positions.find((x) => x.texte === texte) : null;
  const allumer = (s, oui) => {
    if (!s) return;
    s.material.color.set(oui ? "#ffd24d" : "#ffffff");
    s.scale.copy(s.userData.taille).multiplyScalar(oui ? 1.3 : 1);
  };
  p.reperes?.lignes.forEach((s, j) => allumer(s, caseVisee?.ligne === j));
  p.reperes?.colonnes.forEach((s, i) => allumer(s, caseVisee?.colonne === i));
  // Pas de bande sur toute la ligne : seuls les cercles des puits de la ligne et de la colonne s'allument.
  for (const m of [...(p.bandes?.lignes || []), ...(p.bandes?.colonnes || [])]) if (m) m.visible = false;
  for (const x of p.positions) {
    const choisi = x.texte === ui.puitsChoisi || coche(x), sous = x === caseVisee;
    const croix = caseVisee && (x.ligne === caseVisee.ligne || x.colonne === caseVisee.colonne);
    x.trou.visible = Boolean(choisi || sous || croix);
    x.trou.material = matiere(choisi ? css("--accent") : sous ? css("--surbrillance") : "#ffd24d");
  }
}

/** Déplace le contenu d'un puits (ou le tube d'un trou de portoir) vers un puits libre, détails compris. */
async function deplacerPuits(de, vers) {
  const o = etat.objets_poses?.[ui.objetPose];
  const puits = { ...(o?.champs?.puits || {}) }, details = structuredClone(o?.champs?.puits_details || {});
  if (!o || de === vers || !String(puits[de] || "").trim()) return;
  if (String(puits[vers] || "").trim()) return message(traduire("Position occupée"), true);
  puits[vers] = puits[de]; delete puits[de];
  if (details[de]) { details[vers] = details[de]; delete details[de]; }
  ui.puitsChoisi = vers;
  return agir("modifier_objet_pose", { id: o.id, nom: o.nom, tags: o.tags, quantite: o.quantite,
    champs: { ...(o.champs || {}), puits, puits_details: details } });
}

function construireObjetSeul(o, champs = null) {
  vider(sceneBoite);
  cibles = ciblesBoite = [];
  const vu = champs ? { ...o, champs: { ...(o.champs || {}), ...champs } } : o;
  const n = etat.catalogue_objets?.[o.type]?.options?.puits;
  const modelePortoir = definitionObjet(o.type, etat.catalogue_objets).modele;
  if (n || GRILLES_PORTOIRS[modelePortoir]) {
    const groupe = new THREE.Group();
    const plaque = n ? plaqueObjet(vu, n) : portoirObjet(vu, modelePortoir);
    if (!n) ciblesBoite = cibles;
    groupe.add(plaque.groupe);
    eclairerPuits(plaque);
    eclairer(sceneBoite, environnement, 10);
    sceneBoite.add(groupe);
    const socle = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ opacity: 0.16, depthWrite: false }));
    socle.rotation.x = -Math.PI / 2;
    socle.receiveShadow = true;
    sceneBoite.add(socle);
    const emprise = new THREE.Box3().setFromObject(plaque.groupe).getSize(new THREE.Vector3());
    contact(sceneBoite, 0, 0.003, 0, emprise.x * 0.95, emprise.z * 0.95);
    objet3d = { id: o.id, signature: signatureObjet(o), groupe, plaque, regrouper: grouperTubes(plaque) };
    return;
  }
  const modele = construireObjetPose(vu, etat.catalogue_objets?.[o.type]);
  // La boîte de clic « objet_pose » sert à le saisir sur son plateau : ici on l'enlève.
  for (const x of [...modele.children]) if (x.userData.cible) modele.remove(x);
  cibles = ciblesBoite = [];
  modele.traverse((x) => { if (x.isMesh) { x.castShadow = true; x.receiveShadow = true; } });
  const boite = new THREE.Box3().setFromObject(modele), taille = boite.getSize(new THREE.Vector3());
  // Toujours bien visible : un petit flacon est agrandi, un gros carton garde sa taille.
  const echelle = Math.min(4, Math.max(1, 5 / Math.max(taille.x, taille.y, taille.z, 0.01)));
  const groupe = new THREE.Group();
  modele.scale.setScalar(echelle);
  groupe.add(modele);
  eclairer(sceneBoite, environnement, Math.max(taille.x, taille.y, taille.z) * echelle + 4);
  sceneBoite.add(groupe);
  const socle = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ opacity: 0.16, depthWrite: false }));
  socle.rotation.x = -Math.PI / 2;
  socle.receiveShadow = true;
  sceneBoite.add(socle);
  contact(sceneBoite, 0, 0.003, 0, taille.x * echelle + 0.4, taille.z * echelle + 0.4);
  objet3d = { id: o.id, signature: signatureObjet(o), groupe };
}

function signatureBoite(b) {
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id)
      .map((t) => [t.id,t.position,t.statut,t.nom,t.bouchon,t.couleur_vue,t.type_tube,t.congele,t.champs?.personnel_microtubes,t.champs?.personnel_dessus].join(":")).join("|");
  return [ui.falcon,modeEconomie,b.id,b.contenu,b.adresse,b.couleur,b.remplissage,b.gabarit,b.horizontal,b.lames,b.capacite,b.colonnes,tubes].join("#");
}

// --- Niveau courant, cadrage ------------------------------------------------------------------

function rackDe(cle) {
  for (const d of appareils3d.values()) for (const e of d.etages) for (const r of e.racks) if (r.cle === cle) return { d, e, r };
  return null;
}

function tiroirDe(cle) {
  for (const d of appareils3d.values()) for (const e of d.etages) for (const r of e.racks)
    for (const t of r.tiroirs) if (t.cle === cle) return { d, e, r, t };
  return null;
}

const ECLAT_PILE = 0.22;   // jour entre deux boîtes d'une pile libre sortie de l'appareil
const hauteurPile = (r) => Math.max(1.2, (r.tiroirs[0].sommet || 0) + ECLAT_PILE * Math.max(1, ...r.tiroirs[0].places.map((p) => (p.place.boite ? p.couche + 2 : 1))) + 0.3);

/** Course d'un tiroir ouvert : il sort entièrement du rack, rien au-dessus ne cache ses boîtes. */
function sortieTiroir(r, d) {
  if (r.ouvert) return 0;
  const profondeur = r.profondeur || PAS_PLACE;
  // Le bac doit sortir entièrement avant d'écarter les couches vers le haut :
  // sinon les couches arrière traversent encore le tiroir de la rangée supérieure.
  // Un bac de frigo part de plus loin (les balconnets de la porte prennent la place devant) ; à plusieurs
  // couches, il dépasse aussi la façade du voisin, devant laquelle ses couches se déploient.
  if (!r.fixe) return profondeur + 0.15;
  return retraitTiroir(r, d) + profondeur + 0.25 + ((r.tiroirs || []).some((t) => (t.couches || 1) > 1) ? (d.porteP || 0) / d.k : 0);
}
const retraitTiroir = (r, d) => -(r.zBase || 0) / d.k;

/** N'écarter les niveaux que lorsque l'arrière du bac est sorti de l'appareil. */
function ecartCouches(ouverture, r, couches, d) {
  if (couches <= 1) return 0;
  const seuil = r.fixe ? Math.min(0.99, (retraitTiroir(r, d) + r.profondeur) / sortieTiroir(r, d)) : 0;
  return ECLAT_COUCHE * Math.max(0, (ouverture - seuil) / (1 - seuil));
}

function niveau() {
  if (ui.boite && etat.boites[ui.boite] && !ui.deplacement) return "boite";
  // Objet posé ouvert (bouteille, plaque, carton…) : montré seul, en grand, à part de son plateau.
  if (ui.objetPose && etat.objets_poses?.[ui.objetPose] && !ui.deplacement) return "objet";
  if (tiroirActuel && tiroirDe(tiroirActuel)?.d.id === ui.appareil) return "tiroir";
  if (!ui.appareil) return "salle";
  if (rackSorti && rackDe(rackSorti)?.d.id === ui.appareil) return "rack";
  return "appareil";
}

function boiteMonde(objet) {
  return new THREE.Box3().setFromObject(objet);
}

// Le cadrage se refait si la toile change de taille juste après, ou si la fenêtre change de taille sans qu'on ait bougé la vue.
let dernierCadrage = null;
const tailleFenetre = () => `${window.innerWidth}×${window.innerHeight}`;
const vueInchangee = () => {
  const { but, centre } = dernierCadrage;
  return but.distance === orbite.but.distance && but.lacet === orbite.but.lacet && but.tangage === orbite.but.tangage
    && centre.equals(orbite.but.cible);
};
function cadrer(boite, lacet, tangage, marge = 1.15) {
  if (camera.view?.enabled) camera.clearViewOffset();
  // Une boîte vide ou infinie enverrait la caméra à l'infini : on ne verrait que le fond.
  if (boite.isEmpty() || ![boite.min.x, boite.min.y, boite.min.z, boite.max.x, boite.max.y, boite.max.z].every(Number.isFinite))
    boite = new THREE.Box3(new THREE.Vector3(-3, 0, -3), new THREE.Vector3(3, 3, 3));
  const centre = boite.getCenter(new THREE.Vector3());
  // Distance juste suffisante pour que les huit coins tiennent dans l'image, vus sous cet angle.
  const ct = Math.cos(tangage);
  const vers = new THREE.Vector3(ct * Math.sin(lacet), Math.sin(tangage), ct * Math.cos(lacet));  // centre → caméra
  const droite = new THREE.Vector3(0, 1, 0).cross(vers).normalize();
  const haut = vers.clone().cross(droite).normalize();
  const tv = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2);
  const { l, h } = tailleVue(), w = l || 800, hh = h || 500;
  dernierCadrage = { args: [boite.clone(), lacet, tangage, marge], w, h: hh, quand: performance.now(), fenetre: tailleFenetre() };
  const th = tv * (w / hh);
  let distance = 1.2;
  for (const x of [boite.min.x, boite.max.x]) for (const y of [boite.min.y, boite.max.y]) for (const z of [boite.min.z, boite.max.z]) {
    const c = new THREE.Vector3(x, y, z).sub(centre);
    const avant = c.dot(vers);
    distance = Math.max(distance, Math.abs(c.dot(droite)) * marge / th + avant, Math.abs(c.dot(haut)) * marge / tv + avant);
  }
  Object.assign(orbite.but, { lacet, tangage, distance });
  orbite.but.cible.copy(centre);
  Object.assign(dernierCadrage, { but: { lacet, tangage, distance }, centre });
  voyager();
}

/** La photo se colle dès qu'elle est lue. Tout juste choisie, elle n'est pas encore écrite : on la redemande un peu plus tard. */
function collerPhoto(d, essais = 6) {
  const place = d.a?.photo_disponible && d.facePorte && lireDecor(d.a.decor_porte, true).photo;
  if (place) texturePhoto(d.a).then((texture) => {
    if (appareils3d.get(d.id) !== d) return;      // la salle a été refaite entre-temps
    const image = poserPhoto(d, texture, place);
    if (image) cliquable(image, { type: "porte_appareil", id: d.id, texte: `Ouvrir ou fermer ${d.nom}` });
    reveiller();
  }).catch(() => { if (essais) setTimeout(() => { if (appareils3d.get(d.id) === d) collerPhoto(d, essais - 1); }, 2000); });
}

/** Un rack ou un tiroir est encore dehors : la porte attend qu'il soit rentré. */
function piecesDehors(d) {
  return d.etages.some((e) => e.racks.some((r) => animee(`rack:${r.cle}`).v > 0.03 || r.tiroirs.some((t) => animee(`tiroir:${t.cle}`).v > 0.03)));
}
let attenteFermeture = 0;
function fermerUneFoisRange() {
  clearTimeout(attenteFermeture);
  attenteFermeture = setTimeout(() => {
    let reste = false;
    for (const d of appareils3d.values()) {
      if (ui.appareil === d.id || (niveau() === "boite" && etat.boites[ui.boite]?.appareil === d.id) || !animee(`porte:${d.id}`).but) continue;
      if (piecesDehors(d)) reste = true; else viserPorte(d, 0);
    }
    if (reste) { reveiller(); fermerUneFoisRange(); }
  }, 60);
}

function appliquerNiveau(force = false) {
  if (levee && rackDe(levee.rack)?.d.id !== ui.appareil) baisser(true);
  const n = niveau();
  const tiroirSelectionne = n === "tiroir" ? tiroirDe(tiroirActuel) : null;
  sceneCourante = n === "boite" || n === "objet" ? sceneBoite : sceneSalle;
  for (const d of appareils3d.values()) {
    const porteOuverte = ui.appareil === d.id || (n === "boite" && etat.boites[ui.boite]?.appareil === d.id);
    // On quitte l'appareil : ce qui est sorti rentre d'abord, la porte se ferme ensuite.
    const attendre = !porteOuverte && animee(`porte:${d.id}`).but && piecesDehors(d);
    if (attendre) fermerUneFoisRange(); else viserPorte(d, porteOuverte ? 1 : 0);
    for (const e of d.etages) for (const r of e.racks) {
      const sortirRack = !r.fixe && (r.cle === rackSorti || (!r.ouvert && tiroirSelectionne?.r.cle === r.cle));
      const sortirCeRack = sortirRack && ui.appareil === d.id;
      // Relancer le froid au début de la sortie du rack.
      // Rack d'un congélateur : la neige tombe sous ce rack, pas devant toute la porte.
      if (!modeEconomie && (d.azote || d.buee?.genre === "neige") && sortirCeRack && animee(`rack:${r.cle}`).but !== 1)
        lancerEffetFroid(d.buee, r.groupe ? { objet: r.groupe, largeur: (r.largeur || LARGEUR_RACK) * (d.k || 1),
          profondeur: d.profondeur * 0.92 } : null);
      viser(`rack:${r.cle}`, sortirCeRack ? 1 : 0, DUREE_RACK);
      for (const t of r.tiroirs) viser(`tiroir:${t.cle}`,
        porteOuverte && tiroirsSortis.has(t.cle) && (r.fixe || r.cle === rackSorti) ? 1 : 0, DUREE_TIROIR);
    }
  }
  const signature = [n,levee?.base||"",boite3d?.sommet,boite3d?.falconContenant ? boite3d.hauteur : "",ui.appareil,rackSorti,tiroirActuel||"",n==="boite"?ui.boite:"",n==="objet"?ui.objetPose:"",vueDessus,vueCouvercle,
    ...Array.from(appareils3d.values(),d=>[d.largeur,d.hauteur,d.profondeur].join("/"))].join("|");
  if (!force && signature === derniereVue) return;
  derniereVue = signature;

  if (levee && (n === "appareil" || n === "rack")) cadrerLevee();
  else if (n === "salle") {
    const tout = new THREE.Box3();
    for (const d of appareils3d.values()) tout.union(boiteMonde(d.groupe));
    if (emplacementAjout) tout.union(boiteMonde(emplacementAjout));
    // Une longue rangée se regarde plus de face : de biais, ses derniers appareils deviendraient minuscules.
    const longueur = tout.isEmpty() ? 0 : tout.max.x - tout.min.x;
    cadrer(tout, -0.32 * Math.min(1, (34 / Math.max(34, longueur)) ** 2), 0.3, longueur > 34 ? 1.04 : 1.12);
  } else if (n === "appareil") {
    const d = appareils3d.get(ui.appareil);
    const b=new THREE.Box3(new THREE.Vector3(d.x-d.ep-0.1,-0.4,(d.z || 0)-d.profondeur-d.ep),
      new THREE.Vector3(d.x+d.largeur+d.ep+(d.coffre ? 3.3 : d.porte && !d.azote ? 0.1 - Math.cos(OUVERTURE_PORTE) * d.coqueL : d.animerPorte ? d.largeur * 0.6 : 0.1),
        d.rehausse+d.hauteur+(d.azote ? d.largeur + 0.3 : d.coffre ? d.profondeur + 0.3 : d.ep + 0.08),(d.z || 0)+0.6));
    cadrer(b,-0.20,d.azote || d.coffre ? 0.95 : d.paillasse && !d.animerPorte ? 0.45 : 0.12,1.15);
  } else if (n === "rack") {
    const { d, e, r } = rackDe(rackSorti);
    if (d.azote || d.coffre) {
      r.groupe.updateWorldMatrix(true, true);
      const b = boiteMonde(r.groupe);
      b.translate(new THREE.Vector3(0, d.hauteur + 0.3 - r.groupe.position.y,
        (d.coffre ? d.k * (r.profondeur + 0.4) : r.profondeur + 0.3) - r.groupe.position.z));
      if (r.lateral) cadrer(b, -1.22, 0.42, 1.1);
      else cadrer(b, -0.35, 0.65, 1.15);
      return;
    }
    const x = d.x + r.groupe.position.x;
    const avance = r.profondeur + 0.4;
    // Étage ouvert sorti : on le regarde un peu de dessus, avec tout ce qui y est posé.
    const largeurVue = r.ouvert ? r.largeur : LARGEUR_RACK, hauteurVue = r.ouvert ? Math.max(1.2, (r.deTiroir ? r.hauteur : e.hauteur) || 1.2)
      : r.pile ? hauteurPile(r) : r.hauteur;
    const b = new THREE.Box3(new THREE.Vector3(-0.2,-0.1,r.ouvert ? 0 : 0.2),new THREE.Vector3(largeurVue+0.2,hauteurVue+0.3,avance+0.6))
      .applyMatrix4(new THREE.Matrix4().makeScale(d.k,d.k,d.k).setPosition(x,e.y+(r.y||0)*d.k+d.rehausse,d.z || 0));
    // Étagère à boîtes : on se place à sa gauche, le côté par où les boîtes entrent et sortent.
    if (r.lateral) cadrer(b, -1.22, 0.42, 1.05);
    else if (r.bac) cadrer(b, -0.3, 0.95, 1.0);      // tiroir : penché au-dessus, la façade cacherait les boîtes
    else cadrer(b, -0.4, 0.42, 0.95);
  } else if (n === "tiroir") {
    const { d, e, r, t } = tiroirDe(tiroirActuel);
    const profondeur = Math.max(PAS_PLACE, ...t.places.map((p) => p.z + PAS_PLACE));
    const rackAvance = !r.ouvert && !r.fixe ? (d.azote ? -(r.z || 0) + r.profondeur + 0.3 : r.profondeur + 0.4) : 0;
    const tiroirAvance = sortieTiroir(r, d) - (r.fixe ? retraitTiroir(r, d) : 0);
    const largeur=r.largeur||LARGEUR_RACK;
    const nombreCouches = r.fixe ? (t.couches || 1) : 1;
    const largeurEclatee = largeur + (nombreCouches - 1) * (largeur + 0.25);
    const hauteurTiroir = r.fixe ? Math.max(r.hauteur || 0,
      (t.couches || 1) * (BOITE.h + 0.07) + Math.max(0, (t.couches || 1) - 1) * ECLAT_COUCHE + 0.15) : Math.max(0.7, (r.pasTiroir || 0) + 0.1);
    const centre = new THREE.Vector3(largeur-largeurEclatee/2,t.y+hauteurTiroir/2,(r.z || 0)+rackAvance+tiroirAvance-profondeur/2)
      .multiplyScalar(d.k).add(new THREE.Vector3(d.x+r.groupe.position.x,(d.azote || d.coffre ? d.hauteur + 0.3 : e.y)+d.rehausse,d.z || 0));
    const demi = new THREE.Vector3(largeurEclatee/2+0.15,hauteurTiroir/2+0.1,profondeur/2+0.2).multiplyScalar(d.k);
    // Vue plongeante : on lit le dessus des boîtes, comme penché au-dessus du tiroir.
    cadrer(new THREE.Box3(centre.clone().sub(demi), centre.clone().add(demi)), -0.3, 0.95, 1.0);
  } else if (n === "objet") {
    // L'objet seul, de trois quarts et un peu de dessus, assez loin pour respirer.
    // Plaque ou portoir : vue plongeante, pour que les parois des puits ne cachent pas le voisin de derrière.
    // Un portoir se regarde bien droit, ses rangées à l'horizontale ; une plaque, à peine de biais.
    if (objet3d?.plaque) cadrer(new THREE.Box3().setFromObject(objet3d.groupe),
      GRILLES_PORTOIRS[definitionObjet(etat.objets_poses[objet3d.id]?.type, etat.catalogue_objets).modele] ? 0 : 0.1, 1.05, 1.15);
    else if (objet3d) cadrer(new THREE.Box3().setFromObject(objet3d.groupe), 0.42, 0.5, 1.05);
  } else if (boite3d.sommet) {
    const { L, P, sommet } = boite3d;
    cadrer(new THREE.Box3(new THREE.Vector3(-L / 2 - 0.4, 0, -P / 2),
      new THREE.Vector3(L / 2 + 0.4, sommet + 1.2, P / 2))
      .expandByPoint(new THREE.Vector3(boite3d.axeFalcon - 3.1, 0, 0))
      .expandByPoint(new THREE.Vector3(boite3d.axeFalcon + 3.1, 0, 0)), 0.09, 0.27, 1.04);
  } else if (boite3d.falconContenant) {
    // Le Falcon au centre et la nuée de tubes autour, étiquettes comprises.
    // Du pied du Falcon jusqu'au bouchon tout en haut ; assez large pour les étiquettes.
    cadrer(new THREE.Box3(new THREE.Vector3(-5.5, 0, -2), new THREE.Vector3(5.5, boite3d.hauteur + 2.4, 2)), 0.2, 0.12, 1.0);
  } else {
    const { L, P, hauteur } = boite3d;
    if (vueCouvercle) {
      // Face au plan du couvercle ouvert (incliné de 1,9 rad : sa face intérieure regarde
      // vers l'avant et un peu vers le haut).
      const { charniere, couvercle } = boite3d;
      const avant = charniere.rotation.x;
      charniere.rotation.x = -1.9;
      boite3d.groupe.updateMatrixWorld(true);
      const b = new THREE.Box3().setFromObject(couvercle);
      charniere.rotation.x = avant;
      boite3d.groupe.updateMatrixWorld(true);
      // Caméra un peu au-dessus de l'axe du couvercle, pour voir ses dernières lignes par-dessus
      // les bouchons de la première rangée de tubes.
      cadrer(b, 0, 0.8, 0.98);
    } else if (vueDessus) {
      const b = new THREE.Box3(new THREE.Vector3(-L / 2 - 0.8, 0, -P / 2 - 0.6), new THREE.Vector3(L / 2 + 0.8, hauteur + 1.5, P / 2 + 0.8));
      cadrer(b, 0, 1.45, 0.95);
    } else {
      // Toute la boîte ouverte : le fond, les repères et le couvercle relevé avec son plan.
      // On mesure la boîte telle qu'elle sera, couvercle ouvert et tubes reposés.
      const { charniere, groupe, positions } = boite3d;
      const avant = charniere.rotation.x;
      const leves = positions.filter((p) => p.corps).map((p) => [p, p.corps.position.y]);
      charniere.rotation.x = -1.9;
      for (const [p] of leves) p.corps.position.y = p.hauteurBase || 0;
      groupe.updateMatrixWorld(true);
      const b = new THREE.Box3().setFromObject(groupe);
      charniere.rotation.x = avant;
      for (const [p, y] of leves) p.corps.position.y = y;
      groupe.updateMatrixWorld(true);
      // Les lames se lisent sur leur face : on regarde la boîte un peu de côté. Une plaque se regarde de haut :
      // de biais, les parois d'un puits cachaient celui de derrière.
      cadrer(b,boite3d.plan.lames?-0.56:boite3d.plan.plaque?0.1:0.22,boite3d.plan.horizontal?0.89:boite3d.plan.plaque?1.05:0.61,1.06);
    }
  }
}

// --- États visuels : filtres, recherche, sélection, survol -----------------------------------

function mettreEnEvidence() {
  const n = niveau();
  const trouves = ui.revele ? new Set([ui.revele.boite]) : trouvees();
  const accent = new THREE.Color(css("--accent"));
  const orange = new THREE.Color(css("--surbrillance"));
  const deplacerBoite = ["boite", "duplication_boites"].includes(ui.deplacement?.type);
  const copies = ui.duplicationBoites?.destinations || [];   // places retenues pour des copies
  for (const o of ciblesSalle) {
    const cible = o.userData.cible;
    if (cible?.type === "objet_pose" && o.parent) translucide(o.parent, enAttente("objet_pose", cible.id));
  }
  const tiroirSelectionne = n === "tiroir" ? tiroirDe(tiroirActuel) : null;
  for (const d of appareils3d.values()) {
    const ici = ui.appareil === d.id;
    for (const e of d.etages) for (const v of e.vides || []) if (v.groupe) {
      // Le « + » d'une place de rack vide : seulement dans l'appareil ouvert, plus net au survol.
      v.groupe.visible = ici;
      v.face.material.opacity = survol?.userData.cible === v.face.userData.cible ? 1 : 0.7;
    }
    for (const e of d.etages) for (const r of e.racks) {
      const devant = r.cle === rackSorti || r.cle === tiroirSelectionne?.r.cle;
      if (r.groupe) r.groupe.visible = !piecesCachees.has(r.groupe);
      const rackOuvert = r.ouvert || r.fixe || r.pile || (ici && devant);
      if (r.coqueFermee) r.coqueFermee.visible = !rackOuvert;
      const vise = survol?.userData.cible;
      const rackVise = vise?.type === "rack" && vise.cle === r.cle && r.cle !== rackSorti;
      viser(`survolRack:${r.cle}`, rackVise ? 1 : 0, 0.22);
      if (r.contour) r.contour.visible = rackVise;
      if (r.gravureCorbeille) r.gravureCorbeille.material.opacity = vise?.type === "rack_corbeille" && vise.cle === r.cle ? 1 : 0.5;
      for (const t of r.tiroirs) {
        // Paillasses et étagères (sans porte) : ce qui est posé dessus se voit dès la vue d'ensemble.
        const tiroirVisible = rackOuvert && (ici || r.ouvert || !d.porte);
        if (t.groupe) t.groupe.visible = rackOuvert && !piecesCachees.has(t.groupe);
        const tiroirVise = vise?.type === "tiroir" && vise.cle === t.cle && t.cle !== tiroirActuel;
        viser(`survolTiroir:${t.cle}`, tiroirVise ? 1 : 0, 0.2);
        if (t.contour) t.contour.visible = tiroirVise;
        for (const { mesh, b, libre } of t.boites) {
          if (libre) {
            // Places libres visibles quand on peut y ranger quelque chose.
            const visible = ici && (r.ouvert || ((r.azote || r.lateral) && devant) || ((n === "tiroir" || trajetBoite) && t.cle === tiroirActuel));
            const choisie = ui.nouvelle === libre.adresse || copies.includes(libre.adresse);
            mesh.material.opacity = visible ? (choisie ? 1 : deplacerBoite ? 0.9 : 0.55) : 0;
            mesh.material.color.set(choisie ? css("--accent") : "#ffffff");
            const cible = mesh.userData.cible;
            // Plateaux : les cases sont invisibles au repos ; seule la case survolée se dessine.
            if (cible?.type === "plateau_case" && visible && !choisie && !deplacerBoite)
              mesh.material.opacity = survol?.userData.cible === cible ? 0.6 : 0;
            // Quadrillage invisible : pendant un dépôt, seule l'emprise de l'objet sous le pointeur
            // s'éclaire (verte si elle est libre, rouge sinon) ; les autres cases restent à peine visibles.
            const typeDepot = objetPosePorte ? etat.objets_poses[objetPosePorte]?.type : objetExterne;
            if (cible?.type === "plateau_case" && (portees.size || objetExterne)) {
              const vise = survol?.userData.cible;
              const e = etat.catalogue_objets?.[typeDepot]?.encombrement || { largeur: 1, profondeur: 1 };
              const dedans = vise?.type === "plateau_case" && vise.appareil === cible.appareil && vise.plateau === cible.plateau
                && cible.colonne >= vise.colonne && cible.colonne < vise.colonne + e.largeur
                && cible.rangee >= vise.rangee && cible.rangee < vise.rangee + e.profondeur;
              mesh.material.color.set(dedans ? (tientIci(vise) ? "#22c55e" : "#ef4444") : "#ffffff");
              mesh.material.opacity = portees.has(cible.porteur) ? 0 : dedans ? 0.85 : 0.08;
            }
            mesh.visible = visible;
            continue;
          }
          mesh.visible = tiroirVisible && b.id !== idBoitePortee && !portees.has(b.id) && b.id !== idBoiteEnVol;
          if (!tiroirVisible) continue;
          const enDepot = enAttente("boite", b.id);
          translucide(mesh, enDepot);
          if (enDepot) { viser(`survol:${b.id}`, 0, 0.18); continue; }
          const garde = correspond(b) && (!trouves || trouves.has(b.id));
          const mats = Array.isArray(mesh.material) ? new Set(mesh.material) : [mesh.material];
          const estompe = !garde;
          for (const m of mats) {
            const opacite = m.userData.opacite ?? 1;
            m.transparent = estompe || opacite < 1;
            m.opacity = estompe ? 0.18 * opacite : opacite;
            m.emissive?.set(0x000000);
            m.depthWrite = !m.transparent;
          }
          if (garde && trouves?.has(b.id)) for (const m of mats) m.emissive?.copy(orange).multiplyScalar(0.45);
          if ((ui.boite === b.id && trajetBoite?.id !== b.id) || ui.deplacement?.id === b.id) for (const m of mats) m.emissive?.copy(accent).multiplyScalar(0.5);
          // Boîte montrée depuis la recherche : une flèche la désigne au-dessus de ses voisines.
          const montree = ui.revele?.boite === b.id;
          if (montree && !mesh.userData.fleche && !r.azote && !r.lateral && mesh.geometry) {
            mesh.geometry.computeBoundingBox();
            const { min, max } = mesh.geometry.boundingBox, taille = (max.x - min.x) * 0.2;
            const fleche = new THREE.Mesh(new THREE.ConeGeometry(taille, taille * 1.9, 28),
              new THREE.MeshStandardMaterial({ color: css("--surbrillance"), emissive: css("--surbrillance"), emissiveIntensity: 0.35, roughness: 0.4 }));
            fleche.rotation.x = Math.PI;
            fleche.position.set((min.x + max.x) / 2, max.y + taille * 1.5, (min.z + max.z) / 2);
            fleche.raycast = () => {};
            mesh.userData.fleche = fleche;
            mesh.add(fleche);
          }
          if (mesh.userData.fleche) mesh.userData.fleche.visible = montree;
          const sous = survol?.userData.cible?.id === b.id;
          if (sous) for (const m of mats) m.emissive?.addScalar(0.08);
          viser(`survol:${b.id}`, (sous && !estompe) || ui.revele?.boite === b.id ? 1 : 0, 0.18);
        }
      }
    }
  }
  if (n === "objet" && objet3d?.plaque) eclairerPuits(objet3d.plaque);
  if (n === "boite" && boite3d) {
    const trouvesTubes = new Set(ui.recherche?.tubes.map((t) => t.id));
    // Case visée (souris, tube porté ou clavier) : on allume sa ligne et sa colonne.
    const visee = survol?.userData.cible;
    const texteVise = porte3d?.cible || (visee?.type === "position" ? visee.texte
      : visee?.type === "tube" ? boite3d.positions.find((p) => p.tube?.id === visee.id)?.texte : null) || curseur;
    const caseVisee = boite3d.positions.find((p) => p.texte === texteVise);
    const croix = (p) => caseVisee && !boite3d.plan.libre && (p.ligne === caseVisee.ligne || p.colonne === caseVisee.colonne);
    const allumer = (s, oui) => {
      if (!s) return;
      s.material.color.set(oui ? "#ffd24d" : "#ffffff");
      s.scale.copy(s.userData.taille).multiplyScalar(oui ? 1.3 : 1);
    };
    boite3d.reperes?.lignes.forEach((s, j) => allumer(s, caseVisee?.ligne === j));
    boite3d.reperes?.colonnes.forEach((s, i) => allumer(s, caseVisee?.colonne === i));
    // Toute la ligne et toute la colonne de la case visée s'éclairent, pas seulement les repères.
    // Plaque : pas de bande, seuls les anneaux des puits de la ligne et de la colonne s'allument (croix).
    const bande = (m, oui) => { if (!m) return; oui &&= !boite3d.plan.plaque; m.visible = oui; m.material.opacity = oui ? 0.26 : 0; };
    boite3d.bandes?.lignes.forEach((m, j) => bande(m, Boolean(caseVisee) && caseVisee.ligne === j));
    boite3d.bandes?.colonnes.forEach((m, i) => bande(m, Boolean(caseVisee) && caseVisee.colonne === i));
    for (const p of boite3d.positions) {
      const choisi = p.tube && ui.tube === p.tube.id;
      const libreChoisie = !p.tube && (ui.position === p.texte || porte3d?.cible === p.texte);
      const sous = curseur === p.texte;
      const normal = boite3d.plan.teinteLibre || "#536775";
      p.trou.material = matiere(libreChoisie ? css("--accent") : sous ? css("--surbrillance") : croix(p) ? "#b9a35a" : normal);
      // Plaque : le puits reste tel quel au repos, sa pastille ne s'allume que visé ou choisi.
      if (boite3d.plan.plaque) p.trou.visible = Boolean(libreChoisie || sous || choisi || croix(p));
      // Case libre choisie : un tube fantôme s'y pose déjà, en attendant son nom.
      const rayon = p.trou.geometry?.parameters?.radius;
      // Pendant un glisser, le tube porté se montre lui-même : pas de second tube sous lui.
      const attendu = !p.tube && !porte3d && ui.position === p.texte;
      if (attendu && rayon && !p.fantome && !boite3d.plan.plaque) {
        const fantome = new THREE.Group();
        // Le fantôme dépasse du haut de la case (croisillons d'une boîte en carton compris).
        const hautCase = Math.max(0, ...p.groupe.children.map((o) => o.position.y));
        const hauteurFantome = Math.max(rayon * 5, hautCase + rayon * 1.2);
        const corps = new THREE.Mesh(new THREE.CylinderGeometry(rayon * 0.82, rayon * 0.7, hauteurFantome, 24),
          new THREE.MeshPhysicalMaterial({ color: css("--accent"), transparent: true, opacity: 0.5, roughness: 0.15, depthWrite: false }));
        corps.position.y = hauteurFantome / 2;
        const bouchon = new THREE.Mesh(new THREE.CylinderGeometry(rayon * 0.95, rayon * 0.95, rayon * 1.1, 24),
          new THREE.MeshStandardMaterial({ color: css("--accent"), emissive: css("--accent"), emissiveIntensity: 0.45, roughness: 0.4 }));
        bouchon.position.y = hauteurFantome + rayon * 0.5;
        if (boite3d.plan.falcon) {
          const modele = construireFalconDebout({ nom: "", couleur_vue: css("--accent") }, boite3d.plan.falcon === "15");
          modele.userData.contenu.visible = false;
          fantome.add(modele);
        } else fantome.add(corps, bouchon);
        fantome.traverse((o) => { o.raycast = () => {}; });
        fantome.position.copy(p.trou.position);
        p.trou.parent.add(fantome);
        p.fantome = fantome;
      }
      if (p.fantome) p.fantome.visible = attendu;
      if (p.corps) {
        const enDepot = enAttente("tube",p.tube.id);
        translucide(p.corps,enDepot);
        if (enDepot) { viser(`tube:${p.tube.id}`, 0, 0.2); continue; }
        const bouchon = p.corps.userData.bouchon || p.corps.children[1];
        if (bouchon?.material?.emissive) {
          bouchon.material.emissive.set(0x000000);
          if (trouvesTubes.has(p.tube.id)) bouchon.material.emissive.copy(orange).multiplyScalar(0.5);
          if (tubeSurligne === p.tube.id) bouchon.material.emissive.copy(accent).multiplyScalar(0.6);
          if (sous || survol?.userData.cible?.id === p.tube.id) bouchon.material.emissive.addScalar(0.18);
          else if (croix(p)) bouchon.material.emissive.addScalar(0.07);
        }
        // Le tube d'en face se soulève un peu : on voit avec qui se fait l'échange.
        if (porte3d) viser(`tube:${p.tube.id}`, porte3d.echange === p.tube.id ? 0.45 : 0, 0.2);
        else viser(`tube:${p.tube.id}`, choisi ? 1 : survol?.userData.cible?.id === p.tube.id ? 0.12 : 0, choisi ? 0.7 : 0.2);
      }
    }
  }
}

// --- Boucle d'animation ------------------------------------------------------------------------

// Après une reconstruction, on continue de dessiner un court instant : les nouvelles matières se
// compilent en arrière-plan et un objet tout juste reconstruit (déplacé, empilé) pouvait rester
// invisible jusqu'au prochain mouvement de souris.
let dessinerJusqua = 0;
function prolongerRendu(ms = 900) {
  dessinerJusqua = Math.max(dessinerJusqua, performance.now() + ms);
  dernierGeste = performance.now();   // ouvrir un appareil compte comme un geste (voir REPOS_FUMEE)
  reveiller();
}

/* Les ombres (toute la scène dessinée une seconde fois, vue du plafond) ne sont refaites que si un objet a
 * pu bouger. Tourner, déplacer ou zoomer ne change que la caméra : reveillerCamera() les garde. */
let ombresAFaire = true;
function reveiller() {
  ombresAFaire = true;
  reveillerCamera();
}

function reveillerCamera() {
  seuleFumee = false;
  if (enMouvement || !renderer) return;
  enMouvement = true;
  horloge = performance.now();
  requestAnimationFrame(image);
}

// Mode économie : 30 images/s au plus (au lieu de 60 à 120 selon l'écran), et une définition réduite
// tant que l'image bouge ; dès qu'elle s'arrête, une dernière image nette est rendue. Au repos, rien
// n'est rendu dans les deux modes ; un onglet caché ne reçoit plus d'images.
const INTERVALLE_ECONOMIE = 1000 / 30;

/* Une cuve d'azote ouverte fume sans fin. Quand rien d'autre ne bouge, 30 images par seconde suffisent à cette
 * fumée ; et si personne ne touche à la page, elle se calme puis s'arrête, le processeur aussi. */
const REPOS_FUMEE = 20000;
let seuleFumee = false, dernierGeste = 0;
function noterGeste() {
  const now = performance.now(), dormait = now - dernierGeste > REPOS_FUMEE;
  dernierGeste = now;
  if (dormait) reveillerCamera();
}
for (const genre of ["pointermove", "pointerdown", "wheel", "keydown"])
  addEventListener(genre, noterGeste, { passive: true, capture: true });
let derniereImage = 0, minuterieNettete = 0, imageNette = false;
let cadence = 16, leger = false;      // ms par image en mouvement, en moyenne : au-delà de 24, ce poste dessine ses mouvements moins finement

function reglerDefinition(t, actif) {
  const ecran = window.devicePixelRatio || 1;
  const ecart = t - derniereImage;
  if (actif && !modeEconomie && ecart > 4 && ecart < 150) leger ||= (cadence += (Math.min(ecart, 60) - cadence) * 0.05) > 24;      // un seul à-coup ne compte pas
  const bouge = (modeEconomie || leger) && !imageNette && (actif || ecart < 120);
  derniereImage = t;
  imageNette = false;
  if (bouge) {
    clearTimeout(minuterieNettete);
    minuterieNettete = setTimeout(() => { imageNette = true; reveillerCamera(); }, 160);
  }
  const ratio = !modeEconomie ? Math.min(bouge ? 1 : 2, ecran) : bouge ? Math.min(1, ecran * 0.5) : Math.min(enTelephone() ? 2 : 1.5, ecran);
  if (renderer.getPixelRatio() !== ratio) renderer.setPixelRatio(ratio);
}

function image(t) {
  if ((modeEconomie || seuleFumee) && t - horloge < INTERVALLE_ECONOMIE - 2 && canvas.isConnected) {
    requestAnimationFrame(image);
    return;
  }
  const dt = Math.min(0.1, (t - horloge) / 1000);
  horloge = t;
  let actif = false;
  for (const a of valeurs.values()) {
    if (a.t < 1) {
      a.t = Math.min(1, a.t + dt / a.duree);
      a.v = a.de + (a.but - a.de) * lisser(a.t);
      actif = ombresAFaire = true;
    }
  }
  const o = orbite, b = o.but;
  if (o.t < 1 && o.de) {
    o.t = Math.min(1, o.t + dt / DUREE_CAMERA);
    const k = lisser(o.t);
    for (const cle of ["lacet", "tangage", "distance"]) o[cle] = o.de[cle] + (b[cle] - o.de[cle]) * k;
    o.cible.lerpVectors(o.de.cible, b.cible, k);
    actif = true;
  }

  if (boite3d?.animerFalcon && ui.falcon) {
    const ouverture = animee(`falcon:${boite3d.b.id}`);
    if (ouverture.but === 0 && ouverture.t === 1) {
      ui.falcon = ui.tube = null;
      dessiner();
    }
  }
  const autres = actif || boitePortee || porte3d || restauration;
  if (appliquerValeurs(t)) actif = true;
  if (avancerTrajet()) actif = ombresAFaire = true;
  if (performance.now() < dessinerJusqua) actif = ombresAFaire = true;
  seuleFumee = actif && !autres && !ombresAFaire;
  if (boitePortee || porte3d || restauration) ombresAFaire = true;
  reglerDefinition(t, actif);
  if (rendre()) actif = true;
  if (actif && canvas.isConnected) requestAnimationFrame(image);
  else enMouvement = false;
}

function appliquerBuee(d, temps) {
  if (d.buee && (modeEconomie || (!trajetBoite && ["boite", "objet"].includes(niveau())))) {
    d.buee.nuage.visible = false;
    return false;
  }
  return animerEffetFroid(d.buee, animee(`${d.allure === "incubateur" ? "vitre" : "porte"}:${d.id}`).v, temps, mouvementReduit(),
    performance.now() - dernierGeste - REPOS_FUMEE);
}

function appliquerValeurs(temps=performance.now()) {
  let buéeAnimee = false;
  retirerGlissements();
  for (const d of appareils3d.values()) {
    if (d.porte) {
      let tire = 0;
      if (!d.azote && !d.coffre) for (const e of d.etages) for (const r of e.racks)
        for (const cle of [`rack:${r.cle}`, ...r.tiroirs.map((t) => `tiroir:${t.cle}`)]) tire = Math.max(tire, animee(cle).v);
      const angle = animee(`porte:${d.id}`).v * (OUVERTURE_PORTE + (OUVERTURE_TIREE - OUVERTURE_PORTE) * Math.min(1, tire * 3));
      if (d.azote || d.coffre) d.porte.rotation.x = -Math.PI * 0.58 * animee(`porte:${d.id}`).v;
      else d.porte.rotation.y = angle;
      if (d.portes) for (const porte of d.portes) porte.rotation.y = angle;
      // L'anse carrée se soulève au début de l'ouverture, puis reste levée.
      if (d.poignee) d.poignee.rotation.x = 0.5 * Math.min(1, animee(`porte:${d.id}`).v * 4);
    }
    // Meubles fermés (placard à rideaux, armoire, incubateur) : leurs portes suivent la même animation.
    d.animerPorte?.(animee(`porte:${d.id}`).v, animee(`vitre:${d.id}`).v);
    // Portes ou rideaux fermés : les étiquettes des étages ne passent pas au travers.
    if (d.animerPorte) for (const e of d.etages) if (e.etiquetteFixe) e.etiquetteFixe.visible = animee(`porte:${d.id}`).v > 0.35;
    if (appliquerBuee(d, temps)) buéeAnimee = true;
    for (const e of d.etages) if (e.canister)
      e.canister.visible = animee(`porte:${d.id}`).v > 0.01;
    for (const e of d.etages) for (const r of e.racks) {
      const sortie = animee(`rack:${r.cle}`).v;
      // Ne pas envoyer les tiroirs occultés au GPU, même pour les ombres.
      r.groupe.visible = !d.porte || animee(`porte:${d.id}`).v > 0.01 || sortie > 0;
      if (!r.groupe.visible) continue;
      if (r.gravureCorbeille) r.gravureCorbeille.visible = sortie > 0.5;
      // Survolé, le rack (puis le tiroir) avance d'un rien : on voit ce qu'un clic va sortir.
      if (d.azote || d.coffre) {
        // Soulever la canne hors du col avant de la déplacer vers l'avant.
        const leve = Math.min(1, sortie * 2), avance = Math.max(0, sortie * 2 - 1);
        r.groupe.position.y = e.y + leve * (d.hauteur + 0.3 - e.y);
        r.groupe.position.z = d.coffre ? avance * d.k * (r.profondeur + 0.4)
          : (r.z || 0) + avance * (-(r.z || 0) + r.profondeur + 0.3);
      } else {
        // Étage ou rack, il sort de toute sa profondeur, depuis sa place contre le fond.
        const base = r.zBase ?? (r.z || 0);
        const course = -base / d.k + r.profondeur + (r.ouvert ? 0.15 : 0.4);
        r.groupe.position.z = base + d.k * (sortie * course + (r.ouvert ? 0.12 : 0.3) * animee(`survolRack:${r.cle}`).v);
        if (r.plateauSortie) {
          r.plateauSortie.visible = sortie > 0.02 || Boolean(r.deTiroir);
          if (e.plateauFixe && !r.deTiroir) e.plateauFixe.visible = sortie <= 0.02;
        }
        // Au survol, la prise de main de la réglette s'éclaire : on comprend que l'étage se tire.
        if (r.regletteLumiere) r.regletteLumiere.emissiveIntensity = 0.35 + 2 * animee(`survolRack:${r.cle}`).v;
      }
      for (const t of r.tiroirs) {
        const ouvert = animee(`tiroir:${t.cle}`).v;
        t.groupe.position.z = ouvert * sortieTiroir(r, d) + 0.22 * animee(`survolTiroir:${t.cle}`).v;
        // Tiroir de frigo sorti : les couches s'écartent en éventail pour que chaque boîte reste cliquable.
        const eclat = r.pile ? ECLAT_PILE * sortie : ecartCouches(ouvert, r, t.couches || 1, d);
        // Vers la gauche : à droite, il y a la porte ouverte et ses balconnets.
        const ecartement = r.fixe ? -(r.largeur + 0.25) * eclat / ECLAT_COUCHE : 0;
        for (const p of t.plateaux || []) {
          p.position.y = p.userData.y + eclat * p.userData.couche;
          p.position.x = ecartement * p.userData.couche;
        }
        for (const { mesh, b, couche } of t.boites) {
          mesh.position.y = mesh.userData.y + eclat * (couche || 0) + (b && !r.lateral ? 0.07 * animee(`survol:${b.id}`).v : 0);
          // Étagère : la boîte visée glisse vers la gauche, la boîte cliquée sort tout entière par là.
          mesh.position.x = mesh.userData.x + ecartement * (couche || 0)
            - (b && r.lateral ? Math.max(0.16 * animee(`survol:${b.id}`).v, (r.largeur + 0.25) * animee(`cote:${b.id}`).v) : 0);
          // Pile libre sortie : ses étiquettes se tournent vers nous, et ses boîtes flottent un peu.
          if (r.pile && b) {
            mesh.rotation.y = -Math.PI / 2 * sortie;
            if (sortie > 0.5 && !modeEconomie && !mouvementReduit() && performance.now() - dernierGeste < REPOS_FUMEE) {
              mesh.position.y += 0.018 * sortie * Math.sin(temps * 0.0017 + couche * 0.9);
              buéeAnimee = true;
            }
          }
        }
        if (r.ouvert && appliquerLevee(t, temps)) buéeAnimee = true;
      }
    }
  }
  // Falcon de microtubes : le bouchon se dévisse et les tubes s'envolent (pas de couvercle à charnière).
  if (boite3d?.animerFalcon) boite3d.animerFalcon(animee(`falcon:${boite3d.b.id}`).v);
  if (boite3d?.animer) boite3d.animer(animee(`falcon:${boite3d.b.id}`).v);
  else if (boite3d) boite3d.charniere.rotation.x = -1.9 * animee(`couvercle:${boite3d.b.id}`).v;
  if (boite3d) {
    for (const p of boite3d.positions) if (p.corps) {
      const leve = animee(`tube:${p.tube.id}`).v;
      const porte = porte3d?.entree === p;
      // Le tube porté flotte au-dessus des autres et suit le pointeur.
      p.corps.position.set(porte ? porte3d.x : 0,
        (p.hauteurBase || 0) + (porte ? p.corps.userData.hauteur * 0.6 + 0.9 : leve * (p.corps.userData.hauteur + 0.8)),
        porte ? porte3d.z : 0);
    }
    boite3d.regrouper?.();
  }
  if (porte3d?.entree.transit) porte3d.entree.corps.position.set(porte3d.x, (porte3d.entree.corps.userData.hauteur || 1) * 0.6 + 0.9, porte3d.z);
  // Plaque ou portoir ouvert seul : le tube choisi sort à moitié de son trou, le tube porté suit le pointeur.
  if (objet3d?.plaque) {
    const pl = objet3d.plaque;
    for (const p of pl.positions) if (p.corps) {
      const porte = porte3d?.objet && porte3d.entree === p;
      p.corps.position.set(porte ? porte3d.x : 0,
        porte ? pl.porte : animee(`puits:${objet3d.id}:${p.texte}`).v * pl.leve, porte ? porte3d.z : 0);
    }
    objet3d.regrouper?.();
  }
  if (boitePortee) {
    // La boîte rejoint sa cible en douceur, légèrement penchée dans le sens du mouvement.
    const but = butBoitePortee();
    const avant = boitePortee.position.clone();
    boitePortee.position.lerp(but, mouvementReduit() ? 1 : 0.32);
    const vitesse = boitePortee.position.clone().sub(avant);
    const penche = new THREE.Quaternion().setFromEuler(new THREE.Euler(
      THREE.MathUtils.clamp(vitesse.z * 1.4, -0.25, 0.25), 0, THREE.MathUtils.clamp(-vitesse.x * 1.4, -0.25, 0.25)));
    boitePortee.quaternion.copy(boitePortee.userData.orientation).premultiply(penche);
    if (boitePortee.position.distanceTo(but) > 0.004 || vitesse.lengthSq() > 1e-6) buéeAnimee = true;
  }
  if (appliquerGlissements()) buéeAnimee = ombresAFaire = true;
  return buéeAnimee;
}

function rendre() {
  const { l: w, h } = tailleVue();
  let bouge = false;
  if (!w || !h) return bouge;
  // Le panneau de droite qui s'ouvre rétrécit la toile juste après le cadrage : on le refait à la bonne taille
  // (sinon un portoir ou une plaque ouverts sortaient à moitié de l'image).
  if (dernierCadrage && (dernierCadrage.w !== w || dernierCadrage.h !== h)
    && (performance.now() - dernierCadrage.quand < 1500 || (dernierCadrage.fenetre !== tailleFenetre() && vueInchangee())))
    cadrer(...dernierCadrage.args);
  const toute = trajetBoite || { l: w, h }, pixels = renderer.getPixelRatio();
  if (canvas.width !== Math.floor(toute.l * pixels) || canvas.height !== Math.floor(toute.h * pixels)) renderer.setSize(toute.l, toute.h, false);
  const vue = camera.view;
  if (vue?.enabled && (vue.width !== w || vue.height !== h)) {
    const zoom = vue.fullWidth / vue.width;
    camera.setViewOffset(w * zoom, h * zoom, vue.offsetX * w / vue.width, vue.offsetY * h / vue.height, w, h);
  }
  camera.aspect = w / h;
  // Plan proche suivant la distance : avec 0,05 fixe pour une vue à 40 m, la profondeur manquait
  // de précision et les surfaces voisines (sol, ombres, façades) se disputaient les pixels.
  camera.near = THREE.MathUtils.clamp(orbite.distance * 0.05, 0.025, 1.2);
  camera.far = Math.max(400, orbite.distance * 20);
  camera.updateProjectionMatrix();
  const o = orbite;
  const ct = Math.cos(o.tangage);
  camera.position.set(o.cible.x + o.distance * ct * Math.sin(o.lacet), o.cible.y + o.distance * Math.sin(o.tangage),
                      o.cible.z + o.distance * ct * Math.cos(o.lacet));
  camera.lookAt(o.cible);
  if (sceneCourante === sceneSalle) {
    const pixel = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * o.distance / h;
    const panneaux = [];
    for (const d of appareils3d.values()) if (d.titreSalle) {
      const titre = d.titreSalle, hauteur = THREE.MathUtils.clamp(26 * echelleTexte() * pixel, 0.62, 2.8);
      titre.scale.set(hauteur * titre.userData.aspect, hauteur, 1);
      titre.visible = !enTelephone() && (!ui.appareil || ui.appareil === d.id);    // sur téléphone, il est dans la barre
      if (titre.visible) panneaux.push(titre);
    }
    const titreAjout = emplacementAjout?.userData.titre;
    if (titreAjout) {
      const hauteur = THREE.MathUtils.clamp(24 * pixel, 0.6, 2.6);
      titreAjout.scale.set(hauteur * titreAjout.userData.aspect, hauteur, 1);
      titreAjout.visible = !ui.appareil;
      if (titreAjout.visible) panneaux.push(titreAjout);
    }
    bouge = ecarterPanneaux(panneaux, w, h);
  }
  if (boite3d?.placerEtiquettes) {
    camera.updateMatrixWorld();
    boite3d.placerEtiquettes(camera, w, h);
  }
  if (ombresAFaire) renderer.shadowMap.needsUpdate = true;
  ombresAFaire = false;
  if (trajetBoite) { if (!rendreTrajet()) return rendre(); }
  else {
    derniereTaille = { l: w, h };
    renderer.render(sceneCourante, camera);
  }
  // Les programmes graphiques resservent d'une boîte à l'autre : les jeter obligeait à les recompiler à chaque ouverture.
  for (const p of renderer.info.programs) if (!p.garde) { p.garde = true; p.usedTimes++; }
  return fondreVue(toute) || bouge;
}

/** Noms des appareils : ils rétrécissent un peu quand ils se toucheraient, puis celui de derrière passe
 * au-dessus de l'autre. Renvoie vrai tant qu'un panneau n'a pas fini de monter ou de descendre. */
const BARRE_HAUT = 66;   // pixels, marge comprise
function ecarterPanneaux(panneaux, w, h) {
  camera.updateMatrixWorld();
  const angle = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const vus = panneaux.map((titre) => {
    titre.updateWorldMatrix(true, false);
    const p = new THREE.Vector3().setFromMatrixPosition(titre.matrixWorld).applyMatrix4(camera.matrixWorldInverse);
    const loin = -p.z, pixels = h / (angle * loin), l = titre.scale.x * pixels;
    return { titre, loin, l, h: titre.scale.y * pixels, x: p.x * pixels + (0.5 - titre.center.x) * l, y: p.y * pixels };
  }).filter((v) => v.loin > 0).sort((a, b) => a.loin - b.loin);
  const serre = (a, b) => Math.max(Math.abs(a.x - b.x) / ((a.l + b.l) / 2 + 6), Math.abs(a.y - b.y) / ((a.h + b.h) / 2 + 4));
  let taille = 1;
  vus.forEach((a, i) => { for (const b of vus.slice(i + 1)) taille = Math.min(taille, serre(a, b)); });
  taille = Math.max(0.8, taille);
  let bouge = false;
  // Appareil ouvert : la barre du haut porte déjà son nom ; le panneau n'y passe pas derrière, à moitié caché.
  if (ui.appareil) for (const v of vus) if (v.y + v.h / 2 > h / 2 - BARRE_HAUT) v.titre.visible = false;
  vus.forEach((v, i) => {
    v.l *= taille; v.h *= taille;
    const depart = v.y;
    for (let k = 0; k < i; k++) for (const devant of vus.slice(0, i)) if (serre(v, devant) < 0.99) v.y = devant.y + (v.h + devant.h) / 2 + 4;
    v.titre.scale.multiplyScalar(taille);
    const but = (v.y - depart) / v.h, leve = v.titre.userData.leve ?? but, fini = Math.abs(but - leve) < 0.02 || mouvementReduit();
    v.titre.userData.leve = fini ? but : leve + (but - leve) * 0.2;
    v.titre.center.y = 0.5 - v.titre.userData.leve;
    bouge ||= !fini;
  });
  return bouge;
}

// --- Souris, doigts, clavier -------------------------------------------------------------------

const pointeur = new THREE.Vector2();
const lanceur = new THREE.Raycaster();
lanceur.layers.enable(COUCHE_REGROUPEE);

/** Appareil touché ailleurs que sur sa porte (socle, côté, dessus) : le rayon vient d'être tracé. */
function corpsVise() {
  let choix = null, pres = Infinity;
  const point = new THREE.Vector3();
  for (const d of appareils3d.values()) {
    const z = d.z || 0;
    d.volume ||= new THREE.Box3(new THREE.Vector3(d.x - d.ep, -0.36, z - d.profondeur - d.ep),
      new THREE.Vector3(d.x + d.largeur + d.ep, d.rehausse + d.hauteur + d.ep, z + d.ep));
    if (!lanceur.ray.intersectBox(d.volume, point)) continue;
    const loin = point.distanceTo(lanceur.ray.origin);
    if (loin < pres) { pres = loin; choix = d.id; }
  }
  return choix;
}
const porteDe = (id) => (id ? ciblesSalle.find((o) => o.userData.cible?.type === "porte_appareil" && o.userData.cible.id === id) || null : null);
function viseEn(x, y, ignorer = null, brut = false) {
  const r = canvas.getBoundingClientRect();
  pointeur.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
  lanceur.setFromCamera(pointeur, camera);
  const n = niveau();
  const touches = lanceur.intersectObjects(n === "boite" || n === "objet" ? ciblesBoite : ciblesSalle, false);
  const retenues = [];
  // Cases « poser dessus » : seulement pendant qu'on porte un objet (sinon elles volaient le clic
  // destiné à l'objet), et jamais sur l'objet porté lui-même ni sur ce qu'il porte.
  const enPort = (Boolean(ignorer) && ["boite", "objet_pose"].includes(ignorer.type)) || Boolean(objetExterne) || aPoser?.type === "objet_pose";
  for (const t of touches) {
    const c = t.object.userData.cible;
    if (!t.object.visible || !c) continue;
    // Étiquette d'un rack ou d'un tiroir : dans l'appareil ouvert, et pour un tiroir, son rack sorti.
    if (["renommer_rack", "renommer_case"].includes(c.type) && (ignorer || aPoser || ui.deplacement || c.id !== ui.appareil
      || (c.type === "renommer_case" && c.cleRack !== rackSorti))) continue;
    if (c.type === "rack_ajout" && (enPort || ui.deplacement || aPoser)) continue;
    if (c.type === "plateau_case" && c.niveau && (!enPort || portees.has(c.porteur))) continue;
    if (ignorer && ["boite", "objet_pose"].includes(c.type) && portees.has(c.id)) continue;
    // Pendant un glisser, l'objet porté ne doit pas se cacher à lui-même ce qu'il survole.
    if (ignorer && c.type === ignorer.type && (c.cle ?? c.id) === (ignorer.cle ?? ignorer.id)) continue;
    // Volumes invisibles d'un rack ou d'un tiroir : seulement tant qu'il est fermé, et jamais pendant un port.
    if (c.volume) {
      if (n === "salle" || ui.deplacement || aPoser) continue;
      if (c.type === "rack" && (c.cle === rackSorti || c.cle === tiroirDe(tiroirActuel)?.r.cle)) continue;
      if (c.type === "tiroir" && (c.cle === tiroirActuel || (c.rack !== rackSorti && !c.fixe))) continue;
    }
    let o = t.object, visible = true;
    while (o) { if (!o.visible) visible = false; o = o.parent; }
    if (!visible) continue;
    if (n !== "salle" && c.seulementSalle) continue;
    // Une porte ouverte ne doit pas capter les clics destinés à l'intérieur.
    if (c.type === "appareil" && n !== "salle" && c.id === ui.appareil) continue;
    // Dans un appareil ouvert, on ne touche pas le contenu des autres.
    if (n !== "salle" && n !== "boite" && c.rack && rackDe(c.rack)?.d.id !== ui.appareil) continue;
    // Ailleurs dans l'appareil ouvert, tout reste cliquable : un clic sur un autre rack le tire.
    retenues.push(t);
  }
  // Tiroir libre sorti : son fond cache l'étage du dessous ; entre deux cases, la boîte portée va à la plus proche.
  const sorti = rackSorti && n !== "boite" && n !== "objet" ? rackDe(rackSorti)?.r : null;
  const [fond] = sorti?.fondBac ? lanceur.intersectObject(sorti.fondBac, false) : [];
  if (fond) {
    while (retenues.length && retenues.at(-1).distance > fond.distance + 0.1) retenues.pop();
    if (enPort && !retenues.some((t) => !["rack", "tiroir", "renommer_tiroir"].includes(t.object.userData.cible.type))) {
      const w = new THREE.Vector3(), loin = (o) => o.getWorldPosition(w).distanceTo(fond.point);
      const libres = sorti.tiroirs[0].boites.filter((x) => x.libre && x.mesh.visible && !x.mesh.userData.cible.niveau).map((x) => x.mesh);
      if (libres.length) return libres.reduce((a, b) => (loin(b) < loin(a) ? b : a));
    }
  }
  if (!retenues.length) return n === "salle" ? porteDe(corpsVise()) : null;
  // Et la main passe à travers ses parois, sinon elles cacheraient les piles rangées contre elles.
  if (sorti?.bac && ["rack", "tiroir", "renommer_tiroir"].includes(retenues[0].object.userData.cible.type)) {
    const dedans = retenues.findIndex(({ object: { userData: { cible: c } } }) => c.type === "boite" || c.type === "objet_pose" || (c.type === "plateau_case" && enPort));
    if (dedans > 0) retenues.splice(0, dedans);
  }
  const [premiere] = retenues;
  let objet = premiere.object;
  // Le dessus d'une boîte ou d'un objet posé est une case où empiler : elle passe avant ce qui la porte.
  const dessous = enPort && ["objet_pose", "boite"].includes(premiere.object.userData.cible.type) ? premiere.object.userData.cible : null;
  const ici = dessous && Piles.trouver(etat, dessous.id);
  const colonnePile = dessous && !ici && rackDe(dessous.rack)?.r.pile ? dessous : null;
  if (ici || colonnePile) {
    // Pendant un port, viser un élément (même par son flanc, même au milieu d'une pile) vise la case
    // libre au sommet de sa colonne, celle qui est la plus proche du point touché.
    let meilleure = null, ecart = Infinity;
    const point = premiere.point, w = new THREE.Vector3(), z = premiere.object.userData.z ?? premiere.object.parent?.userData.z;
    for (const o of ciblesSalle) {
      const x = o.userData.cible;
      if (ici ? x?.type !== "plateau_case" || `${x.appareil}:${x.plateau}` !== ici.cle || portees.has(x.porteur)
          || x.colonne < ici.element.colonne || x.colonne >= ici.element.colonne + ici.element.largeur
          || x.rangee < ici.element.rangee || x.rangee >= ici.element.rangee + ici.element.profondeur
        : x?.type !== "place" || x.rack !== colonnePile.rack || o.userData.z !== z) continue;
      o.getWorldPosition(w);
      const d = Math.hypot(w.x - point.x, w.z - point.z);
      if (d < ecart) { ecart = d; meilleure = o; }
    }
    if (meilleure) objet = meilleure;
  }
  if (n === "tiroir" && objet.userData.cible.type !== "tiroir") {
    const cibleTiroir = retenues.find((t) => ["place", "boite"].includes(t.object.userData.cible.type)
      && t.object.userData.cible.tiroir === tiroirActuel);
    if (cibleTiroir) objet = cibleTiroir.object;
  }
  // Pendant un port, on vise ce qui est vraiment sous le pointeur (place, boîte) ; sinon, le niveau suivant.
  return ignorer || brut ? objet : promouvoir(objet);
}

/** Pièce que désigne une cible : ce qu'on prend en main ou, si `genre` est donné, la pièce de ce genre sous le pointeur. */
function pieceDe(c, genre = null) {
  if (!c) return null;
  // Saisir une boîte ou un objet, c'est lui que l'on bouge ; jamais l'étagère, le tiroir ou le canister qui le porte.
  if (!genre && ["boite", "objet_pose", "tube"].includes(c.type)) return null;
  // Saisir un rack ou un tiroir par son étiquette, c'est saisir la pièce.
  if (c.type === "renommer_rack") c = c.cleTiroir ? { type: "tiroir", cle: c.cleTiroir, rack: c.cle } : { type: "rack", cle: c.cle, rack: c.cle };
  if (c.type === "renommer_case") c = { type: "tiroir", cle: c.cle, rack: c.cleRack };
  const app = (id) => etat.appareils.find((a) => a.id === id);
  const tiroirOuEtage = (id, n) => (app(id)?.genre === "tiroirs" ? { piece: "tiroir", appareil: id, tiroir: n } : { piece: "etage", appareil: id, etage: n });
  if (c.type === "renommer_etage" && (!genre || genre === "etage")) return { piece: "etage", appareil: c.id, etage: c.numero };
  if (c.type === "renommer_tiroir") return { piece: "tiroir", appareil: c.id, tiroir: c.numero };
  if (c.type === "plateau_case") return genre ? tiroirOuEtage(c.appareil, c.plateau) : null;
  if (c.type === "rack_ajout") return genre === "rack" ? { piece: "rack", appareil: c.appareil, etage: c.etage, position: c.position }
    : genre ? { piece: "etage", appareil: c.appareil, etage: c.etage } : null;
  if (!genre && ["appareil", "porte_appareil"].includes(c.type)) return { piece: "appareil", appareil: c.id };
  const cle = c.rack || (c.type === "rack" ? c.cle : null) || (c.tiroir && tiroirDe(c.tiroir)?.r.cle);
  const trouve = cle && rackDe(cle);
  if (!trouve || trouve.d.a.description?.hierarchie_libre) return null;
  const { d, e, r } = trouve;
  const etage = { piece: "etage", appareil: d.id, etage: e.numero };
  if (d.fixe) return { piece: "tiroir", appareil: d.id, tiroir: r.numero ?? r.tiroirs[0].numero ?? tiroirDe(c.tiroir || c.cle)?.r.tiroirs.findIndex((t) => t.cle === (c.tiroir || c.cle)) + 1 };
  const rack = r.id ? { piece: "rack", id: r.id, appareil: d.id, etage: e.numero, position: Number(r.cle.split(":").at(-1)) + 1 } : null;
  const cleTiroir = c.type === "tiroir" ? c.cle : c.tiroir;
  const tiroir = rack && !r.fixe && !r.pile && cleTiroir ? { piece: "tiroir", appareil: d.id, etage: e.numero, rack: rack.position,
    tiroir: Number(cleTiroir.split(":").at(-1)) + 1 } : null;
  if (genre) return { etage, rack, tiroir }[genre] || null;
  // Un canister d'une seule canne se prend en entier ; plusieurs cannes : chacune se déplace seule.
  if (d.azote && e.racks.length === 1 && !e.vides?.length) return etage;
  return c.type === "tiroir" ? tiroir || rack : c.type === "rack" ? rack : null;
}

/** Groupes 3D d'une pièce. */
function groupesDe(p) {
  const d = appareils3d.get(p.appareil);
  if (!d) return [];
  if (p.piece === "appareil") return [d.groupe];
  const e = d.etages.find((x) => x.numero === (d.fixe ? 1 : p.etage));
  if (p.piece === "tiroir" && d.fixe) {
    const r = e.racks.find((x) => (x.numero ?? x.tiroirs[0].numero) === p.tiroir);
    return r ? [r.groupe] : e.racks.flatMap((x) => x.tiroirs).slice(p.tiroir - 1, p.tiroir).map((t) => t.groupe);
  }
  if (p.piece === "etage") return [...e.racks, ...(e.vides || [])].map((r) => r.groupe).filter(Boolean);
  const cle = `${p.appareil}:${p.etage}:${(p.piece === "rack" ? p.position : p.rack) - 1}`;
  const r = e?.racks.find((x) => x.cle === cle);
  if (p.piece === "tiroir") return r?.tiroirs.filter((t) => t.cle === `${cle}:${p.tiroir - 1}`).map((t) => t.groupe) || [];
  if (r) return [r.groupe];
  const vide = e?.vides?.find((v) => v.position === p.position);
  return vide ? [vide.groupe] : [];
}

const boiteDe = (groupes) => groupes.reduce((b, g) => b.union(new THREE.Box3().setFromObject(g)), new THREE.Box3());

// Objets stables qui représentent un rack ou un tiroir entier, pour le survol et le clic.
const mandataires = new Map();
function mandataire(cle, cible) {
  if (!mandataires.has(cle)) mandataires.set(cle, { userData: {} });
  const o = mandataires.get(cle);
  o.userData.cible = cible;
  return o;
}

/** Un déplacement en cours : le clic désigne une place. Pour une nouvelle boîte, on ouvre d'abord rack et tiroir comme d'habitude. */
const deplacementDirect = () => Boolean(ui.deplacement);

/**
 * Ce que vise vraiment un clic, selon le niveau : vu de l'appareil, un rack fermé est une façade
 * que l'on prend en entier ; rack sorti, on choisit un tiroir ; tiroir ouvert, ses boîtes.
 */
function promouvoir(objet) {
  const c = objet?.userData.cible;
  const n = niveau();
  if (!c?.rack || n === "salle" || n === "boite" || n === "objet" || deplacementDirect()) return objet;
  const trouve = rackDe(c.rack);
  if (!trouve || trouve.r.ouvert) return objet;
  const { r } = trouve;
  const rackEnCours = r.cle === rackSorti || r.cle === tiroirDe(tiroirActuel)?.r.cle;
  const cleTiroir = c.type === "tiroir" ? c.cle : c.tiroir;
  const versTiroir = () => {
    const t = tiroirDe(cleTiroir)?.t;
    return t ? mandataire(`tiroir:${t.cle}`, { type: "tiroir", cle: t.cle, rack: r.cle, fixe: r.fixe,
      texte: `${t.nom || t.libelle} — ${traduire("ouvrir le tiroir")}` }) : objet;
  };
  if (!r.fixe && !rackEnCours) {
    return mandataire(`rack:${r.cle}`, { type: "rack", cle: r.cle, rack: r.cle, texte: `${r.nom} — ${traduire("sortir le rack")}` });
  }
  if (r.azote && c.type === "rack")
    return mandataire(`rentrer:${r.cle}`, { ...c, texte:`${r.nom} — rentrer dans la cuve` });
  if (r.lateral && c.type === "rack")
    return mandataire(`rentrer:${r.cle}`, { ...c, texte:`${r.nom} — ${traduire("rentrer le rack")}` });
  if (r.azote || r.lateral || c.type === "rack") return objet;
  if (n === "tiroir" && cleTiroir === tiroirActuel) return objet;
  return cleTiroir ? versTiroir() : objet;
}

/** Vrai si le pointeur ne touche rien de l'appareil ouvert (ni de la boîte ouverte) : le fond, le sol. */
function dansLeVide(x, y) {
  const r = canvas.getBoundingClientRect();
  pointeur.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
  lanceur.setFromCamera(pointeur, camera);
  const n = niveau();
  const groupe = n === "boite" ? boite3d?.groupe : n === "objet" ? objet3d?.groupe : appareils3d.get(ui.appareil)?.groupe;
  if (!groupe) return false;
  return !lanceur.intersectObject(groupe, true).some((t) => t.object.visible && t.object.isMesh);
}

/** Clic dans le vide : la boîte ou l'objet ouvert retourne à sa place, sans toucher au rack ni au tiroir.
 *  Rien d'ouvert : tout se referme et l'on revient à la vue d'ensemble de l'appareil, puis à la salle. */
function refermer() {
  const n = niveau();
  if (n === "salle") return;
  if (n === "boite" && ui.falcon) return fermerFalcon();
  if (n === "boite" || n === "objet") return remonter();
  if (n === "appareil") return aller(null);
  ui.revele = null;
  tiroirsSortis.clear();
  rackSorti = null;
  tiroirActuel = null;
  survol = null;
  vueDessus = vueCouvercle = false;
  infobulle.textContent = "";
  bulle.hidden = true;
  appliquerNiveau();
  mettreEnEvidence();
  boutons();
  reveiller();
}

/** Repères 3D qui servent à modifier l'appareil : sans effet sur téléphone. */
const GESTES_ORDINATEUR = ["editer_appareil", "renommer_etage", "renommer_tiroir", "renommer_rack", "renommer_case", "ajout_appareil", "rack_corbeille", "rack_ajout", "plateau_case"];

/** On tape le nom là où il est écrit : un champ de la même apparence prend la place de l'étiquette. */
function ecrireSurPlace(objet, { titre, valeur, sauver, defaut }) {
  conteneur.querySelector(".nom-sur-place")?.blur();
  const ecrit = objet.userData.ecrit || objet;      // ce qui porte le texte, quand la zone cliquée est à part
  objet.updateWorldMatrix(true, false);
  camera.updateMatrixWorld();
  objet.geometry.computeBoundingBox();
  const { min, max } = objet.geometry.boundingBox, cadre = canvas.getBoundingClientRect(), dehors = conteneur.getBoundingClientRect();
  const coins = [[min.x, min.y], [max.x, min.y], [min.x, max.y], [max.x, max.y]].map(([x, y]) => {
    const p = new THREE.Vector3(x, y, 0).applyMatrix4(objet.matrixWorld).project(camera);
    return [(p.x + 1) / 2 * cadre.width, (1 - p.y) / 2 * cadre.height];
  });
  const xs = coins.map((p) => p[0]), ys = coins.map((p) => p[1]);
  const x = (Math.min(...xs) + Math.max(...xs)) / 2, y = (Math.min(...ys) + Math.max(...ys)) / 2;
  const haut = Math.max(26, Math.hypot(coins[2][0] - coins[0][0], coins[2][1] - coins[0][1])), large = Math.max(...xs) - Math.min(...xs);
  const c = objet.userData.cible, genre = c.papier || (["renommer_etage", "renommer_tiroir"].includes(c.type) ? "plaque" : "inox");
  const champ = h("input", { class: `nom-sur-place ${genre}`, value: valeur, maxlength: 40, autocomplete: "off", spellcheck: "false", "aria-label": texteBrut(titre),
    placeholder: texteBrut(defaut ? termeFourni(defaut) : traduire("Nom")) });
  const ajuster = () => {
    const l = Math.min(cadre.width - 8, Math.max(large, 90, (champ.value.length || champ.placeholder.length) * haut * 0.4 + haut));
    champ.style.width = `${l}px`;
    champ.style.left = `${cadre.left - dehors.left + Math.max(4, Math.min(cadre.width - l - 4, x - l / 2))}px`;
  };
  Object.assign(champ.style, { top: `${cadre.top - dehors.top + y - haut / 2}px`, height: `${haut}px`, fontSize: `${haut * 0.56}px` });
  let fini = false;
  const finir = async (garder) => {
    if (fini) return;
    fini = true;
    const nom = champ.value.trim();
    canvas.removeEventListener("wheel", quitter);
    champ.remove(); ecrit.visible = true; reveiller();
    if (garder && nom !== valeur.trim()) try { await sauver(nom); } catch (e) { message(e.message, true); }
  };
  const quitter = () => finir(true);
  champ.addEventListener("input", ajuster);
  champ.addEventListener("blur", quitter);
  champ.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") finir(true); if (e.key === "Escape") finir(false); });
  for (const geste of ["pointerdown", "pointerup", "click"]) champ.addEventListener(geste, (e) => e.stopPropagation());
  canvas.addEventListener("wheel", quitter, { passive: true });
  ajuster();
  conteneur.append(champ);
  ecrit.visible = false; infobulle.textContent = ""; bulle.hidden = true;
  reveiller();
  champ.focus({ preventScroll: true }); champ.select();
}

function cliquer(objet) {
  const c = objet?.userData.cible;
  if (!c) return;
  const n = niveau();
  if (enTelephone() && GESTES_ORDINATEUR.includes(c.type)) return;
  // Pile soulevée : cliquer ailleurs que sur elle la repose, et rien d'autre.
  if (levee && !levee.ids.includes(c.id) && reposerLevee()) return;
  if (c.type === "editer_appareil") {
    const app = etat.appareils.find((a) => a.id === c.id);
    if (app) editerAppareil(app);
    return;
  }
  const ecrire = (demande) => ecrireSurPlace(objet, demande);
  if (c.type === "renommer_etage") return renommerEtage(c.id, c.numero, ecrire);
  if (c.type === "renommer_tiroir") return renommerTiroir(c.id, c.numero, ecrire);
  if (c.type === "renommer_rack") return renommerRack(c.id, c.rackId, null, ecrire);
  if (c.type === "renommer_case") return renommerRack(c.id, c.rackId, c.numero, ecrire);
  if (c.type === "vitre_incubateur" && ui.appareil === c.id) {
    const cle = `vitre:${c.id}`;
    const but = 1 - animee(cle).but;
    if (but && !modeEconomie) lancerEffetFroid(appareils3d.get(c.id)?.buee);
    viser(cle, but, DUREE_PORTE);
    return;
  }
  if (c.type === "porte_appareil") return ui.appareil === c.id ? aller(null) : aller(c.id);
  if (c.type === "appareil") return aller(c.id);
  if (c.type === "ajout_appareil") return window.ouvrirNouvelAppareil?.();
  if (n === "salle") {
    const r = c.rack && rackDe(c.rack);
    return r && aller(r.d.id);
  }
  if (c.type === "rack") {
    // Replier d’abord le tiroir éventuel, puis le portoir.
    if (c.cle === rackSorti) return tiroirActuel ? rentrerTiroir() : rentrerRack();
    return tirerRack(c.cle);
  }
  if (c.type === "rack_corbeille") return void supprimerRackSorti(c.cle);
  if (c.type === "rack_ajout") return void ajouterPiece(etat.appareils.find((a) => a.id === c.appareil), c);
  if (c.type === "tiroir") return tirerTiroir(c.cle);
  if (aPoser && destinationTransit(aPoser,c))
    return void poserTransit(aPoser, c);
  if (c.type === "plateau_case" && ui.deplacement && c.place) return cliquerPlace(c.place);
  if (c.type === "plateau_case") return window.ouvrirAjoutObjet(c);
  // Dans une pile, le premier clic soulève ce qui est dessus ; le suivant ouvre.
  if (["objet_pose", "boite"].includes(c.type) && lever(c.id)) return;
  if (c.type === "objet_pose") return window.ouvrirObjetPose(c.id);
  if (c.type === "boite" || c.type === "place") {
    const r = rackDe(c.rack)?.r;
    // Chaque clic rapproche d'un niveau : le rack se tire, puis le tiroir sort, puis la boîte s'ouvre.
    // (Pendant un déplacement lancé par le bouton « Déplacer », la place choisie compte tout de suite.)
    if (!deplacementDirect() && r?.lateral && c.type === "boite" && !mouvementReduit()) {
      // Étagère : la boîte sort d'abord par le côté gauche, puis s'ouvre.
      const cote = `cote:${c.id}`;
      if (animee(cote).but) return;
      viser(cote, 1, 0.42);
      const suite = ui.appareil;
      setTimeout(() => {
        viser(cote, 0, 0.3);
        if (ui.appareil === suite && rackSorti === c.rack && niveau() === "rack") cliquerPlace(c.place);
      }, 430);
      return;
    }
    if (!deplacementDirect() && r && !r.ouvert && !r.azote && !r.lateral) {
      if (!r.fixe && c.rack !== rackSorti && tiroirDe(c.tiroir)?.r.cle !== rackSorti) return tirerRack(c.rack);
      // Rack d'une seule boîte de profondeur : une fois le rack sorti, chaque boîte se voit et se
      // saisit déjà ; le clic l'ouvre directement, sans sortir son tiroir.
      const uneProfondeur = !r.fixe && r.tiroirs.every((t) => t.places.every((p) => !p.z && !p.couche));
      if (c.tiroir && c.tiroir !== tiroirActuel && !uneProfondeur) return tirerTiroir(c.tiroir);
    }
    return cliquerPlace(c.place);
  }
  // Puits d'une plaque posée, ouverte seule : on le choisit, la fiche saute à sa ligne.
  if (c.type === "puits") {
    // Un tube (ou un puits rempli) choisi, puis un trou libre : il y est déplacé. Re-cliquer le lâche.
    const choisi = ui.puitsChoisi && objet3d?.plaque?.positions.find((p) => p.texte === ui.puitsChoisi);
    if (choisi?.corps && !c.plein && c.texte !== ui.puitsChoisi) return deplacerPuits(ui.puitsChoisi, c.texte);
    ui.puitsChoisi = ui.puitsChoisi === c.texte && c.plein ? null : c.texte;
    ui.ongletObjet = "puits";
    dessiner();
    if (!ui.puitsChoisi) return;
    setTimeout(() => (document.querySelector(`.tableau-boite [data-cible="${CSS.escape(`puits:${c.texte}|nom`)}"]`)
      || document.querySelector(".tableau-boite-nouveau-nom"))?.focus(), 80);
    return;
  }
  if (c.type === "couvercle" && boite3d?.falconContenant) {
    // Clic sur le bouchon ou le Falcon : ouvert, les tubes y rentrent un à un et le bouchon redescend
    // se revisser ; fermé, il se dévisse et les tubes ressortent. Même durée dans les deux sens.
    const a = animee(`falcon:${boite3d.b.id}`);
    viser(`falcon:${boite3d.b.id}`, a.but > 0.5 ? 0 : 1, DUREE_FALCON);
    return;
  }
  if (c.type === "couvercle") return basculerCouvercle();
  if (c.type === "tube" && c.bouchonFalcon && ui.tube === c.id && CryoTableauBoite.microtubes(etat.tubes[c.id]).length) {
    ui.falcon = c.id;
    return dessiner();
  }
  if (c.type === "tube" || c.type === "microtube") return choisirTube(c.id);
  if (c.type === "ajout" || (c.type === "position" && c.libre && !c.tube)) return ajouterIci(boite3d.b);
  if (c.type === "position") return choisirPosition(c.texte);
}

function tirerRack(cle) {
  baisser(true);
  // Le rack précédent rentre avec ses tiroirs : un seul rack et un seul tiroir sortis à la fois.
  tiroirsSortis.clear();
  tiroirActuel = null;
  rackSorti = cle;
  appliquerNiveau();
  mettreEnEvidence();
  boutons();
  reveiller();
}

function tirerTiroir(cle) {
  if (tiroirActuel === cle) return rentrerTiroir();
  const cible = tiroirDe(cle);
  if (!cible || cible.r.azote || cible.r.lateral) return;
  baisser(true);
  if (rackSorti && rackSorti !== cible.r.cle) for (const t of rackDe(rackSorti)?.r.tiroirs || []) tiroirsSortis.delete(t.cle);
  rackSorti = !cible.r.ouvert && !cible.r.fixe ? cible.r.cle : null;
  // Un seul tiroir ouvert à la fois : le précédent rentre.
  if (tiroirActuel) tiroirsSortis.delete(tiroirActuel);
  tiroirActuel = cle;
  tiroirsSortis.add(cle);
  appliquerNiveau();
  mettreEnEvidence();
  boutons();
  reveiller();
}

function rentrerTiroir() {
  if (tiroirActuel) tiroirsSortis.delete(tiroirActuel);
  tiroirActuel = null;
  appliquerNiveau();
  mettreEnEvidence();
  boutons();
  reveiller();
}

function rentrerRack() {
  baisser(true);
  if (rackSorti) for (const t of rackDe(rackSorti)?.r.tiroirs || []) tiroirsSortis.delete(t.cle);
  rackSorti = null;
  tiroirActuel = null;
  appliquerNiveau();
  mettreEnEvidence();
  boutons();
  reveiller();
}

function fermerFalcon() {
  if (boite3d?.animerFalcon) viser(`falcon:${boite3d.b.id}`, 0, 1.45);
}

function choisirTube(id) {
  if (ui.falcon === id) return fermerFalcon();
  if (ui.falcon && !etat.tubes[id]) {     // un petit tube en suspension : il s'allume dans la fiche, prêt à être pris
    PetitsTubes.choisir(etat.tubes[ui.falcon], id);
    document.querySelector(".petits-tubes")?.scrollIntoView({ block: "nearest" });
    return;
  }
  ui.tube = ui.tube === id ? null : id;
  ui.position = null;
  curseur = etat.tubes[id]?.position || curseur;
  dessiner();
}

function choisirPosition(texte) {
  const p = boite3d.positions.find((x) => x.texte === texte);
  if (p?.tube) return choisirTube(p.tube.id);
  if (typeof cliquerPosition === "function") return cliquerPosition(boite3d.b, texte, null);
}

/** Remonte d'un niveau : tube → boîte → tiroir → rack → appareil → salle. */
function remonter() {
  const n = niveau();
  if (["appareil", "rack"].includes(n) && baisser()) return;
  if (n === "objet") { fermerFiche(); return dessiner(); }
  if (n === "boite") {
    if (ui.tube) { ui.tube = null; return dessiner(); }
    const b = etat.boites[ui.boite];
    const place = trouverPlace(b.id);
    fermerFiche();
    if (place) {
      // Une étagère tirée le reste : sa pile soulevée, ou ses boîtes, se retrouvent comme on les a laissées.
      if (!place.r.ouvert || rackSorti !== place.r.cle) rackSorti = place.rack;
      if (place.t.cle !== tiroirActuel) tiroirActuel = null;
    }
    return dessiner();
  }
  if (n === "tiroir") return rentrerTiroir();
  if (n === "rack") return rentrerRack();
  if (n === "appareil") return aller(null);
}

/** Mène l'œil jusqu'à une boîte : la porte s'ouvre, puis le rack sort, puis son tiroir. */
function reveler(id) {
  const encore = () => ui.revele?.boite === id && ui.en3d;
  const place = trouverPlace(id);
  if (!place) return;
  const { r, t } = place, pause = mouvementReduit() ? 0 : 1;
  const uneProfondeur = !r.fixe && r.tiroirs.every((x) => x.places.every((p) => !p.z && !p.couche));
  setTimeout(() => {
    if (!encore()) return;
    if (place.rack && rackSorti !== place.rack) tirerRack(place.rack);
    // Sous d'autres boîtes : on soulève ce qui la cache.
    if (r.ouvert) lever(id);
    if (r.ouvert || r.azote || r.lateral || uneProfondeur) return;
    setTimeout(() => { if (encore() && tiroirActuel !== t.cle) tirerTiroir(t.cle); }, place.rack ? 800 * pause : 0);
  }, 900 * pause);
}

function trouverPlace(id) {
  for (const d of appareils3d.values()) for (const e of d.etages) for (const r of e.racks)
    for (const t of r.tiroirs) for (const p of t.places) if (p.place.boite === id) return { d, r, t, rack: r.ouvert || r.fixe ? null : r.cle };
  return null;
}

function deplacerCurseur(dx, dy) {
  if (!boite3d) return;
  const plan = boite3d.plan;
  const liste = plan.positions;
  if (!liste.length) return;
  let actuel = liste.find((p) => p.texte === curseur) || liste[0];
  if (curseur) {
    const col = Math.max(0, Math.min(plan.colonnes - 1, actuel.colonne + dx));
    const lig = Math.max(0, Math.min(plan.lignes - 1, actuel.ligne + dy));
    actuel = liste.find((p) => p.colonne === col && p.ligne === lig) || actuel;
  }
  curseur = actuel.texte;
  const p = boite3d.positions.find((x) => x.texte === curseur);
  infobulle.textContent = p.tube ? `${p.texte} — ${p.tube.nom}` : traduire(`${p.texte} libre`);
  mettreEnEvidence();
  reveiller();
}

function clavier(e) {
  if (!canvas?.isConnected || $("dialogue").open) return;
  if (e.target.matches?.("input, textarea, select") || e.target.closest?.(".palette-bouchon")) return;
  const n = niveau();
  if (e.key === "Escape") {
    if (annulerPort()) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    if (n === "salle" || ui.nouvelle || ui.corbeille || ui.deplacement) return;
    e.preventDefault(); e.stopImmediatePropagation();
    return remonter();
  }
  if (n !== "boite") return;
  const fleches = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  if (fleches[e.key] && !e.altKey && !e.metaKey && !e.ctrlKey) {
    e.preventDefault();
    return deplacerCurseur(...fleches[e.key]);
  }
  if (e.key === "Enter" && curseur && e.target === canvas) {
    e.preventDefault();
    return choisirPosition(curseur);
  }
}

/**
 * Souris et doigts dans la 3D.
 * - Clic : ouvrir ce que l'on vise (appareil, rack, tiroir, boîte) ou prendre un tube.
 * - Glisser dans le vide ou sur un meuble : tourner la vue ; clic droit ou Maj : la déplacer.
 * - Dans une boîte ouverte, glisser un tube le porte : il suit le pointeur et se cale sur le trou
 *   libre visé ; on le lâche pour l'y ranger.
 * - Une boîte se prend par un appui long (sinon on ne pourrait plus tourner la vue, les boîtes
 *   remplissant l'écran), puis se lâche sur une place libre ou une autre boîte (échange).
 * - Pendant un port, la corbeille apparaît en bas ; Echap annule.
 */
function brancher() {
  // Une case cochée ou décochée dans le tableau d'une plaque ou d'un portoir ouvert : la 3D suit.
  window.addEventListener("cryo-selection-tableau", (e) => {
    if (niveau() === "objet" && objet3d?.plaque && e.detail?.id === objet3d.id) { mettreEnEvidence(); reveiller(); }
  });
  const doigts = new Map();
  let depart = null, glisse = false, objetDepart = null, porte = false, attente = null;
  let minuteurSurvol = null, cibleSurvol = "", minuteurSortie = null;
  const surEtagere = (x,y) => {
    const r = etagere.getBoundingClientRect();
    return r.width > 0 && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;     // cachée sur téléphone
  };
  const dansCorbeille = (x, y) => {
    if (enTelephone() || !corbeille3d.classList.contains("depot")) return false;
    const r = corbeille3d.getBoundingClientRect();
    return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  };
  const placerBulle = (x, y, texte) => {
    const r = canvas.getBoundingClientRect();
    bulle.textContent = texte;
    bulle.hidden = !texte;
    if (!texte) return;
    if (!enTelephone()) { bulle.style.transform = `translate(${x - r.left + 14}px, ${y - r.top + 16}px)`; return; }
    // Au doigt : centrée au-dessus de lui, qui la cacherait, et toujours entière à l'écran.
    const l = bulle.offsetWidth, haut = y - r.top - 74;
    bulle.style.transform = `translate(${Math.max(6, Math.min(r.width - l - 6, x - r.left - l / 2))}px, ${haut > 6 ? haut : y - r.top + 44}px)`;
  };
  /** S'arrêter 0,7 s sur un appareil (même son onglet), un rack ou un tiroir pendant un port l'ouvre. */
  const ouvrirApres = (cle, action) => {
    if (cle === cibleSurvol) return;
    clearTimeout(minuteurSurvol); cibleSurvol = cle;
    if (action) minuteurSurvol = setTimeout(() => { cibleSurvol = ""; action(); }, 500);
  };
  const ongletSous = (x, y) => {
    const id = document.elementFromPoint(x, y)?.closest?.("#appareils [data-appareil]")?.dataset.appareil;
    return id && id !== ui.appareil ? id : null;
  };
  /** Appareil de la rangée sous le pointeur, quel que soit ce qui le cache. */
  const appareilSous = (x, y) => {
    const u = boitePortee.userData, point = new THREE.Vector3(), r = canvas.getBoundingClientRect();
    pointeur.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    lanceur.setFromCamera(pointeur, camera);
    if (!lanceur.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 0, 1), -u.base.z), point)) return null;
    u.vise = new THREE.Vector3(point.x, u.base.y + u.hauteur * 0.06, u.base.z + u.profondeur * 0.35);
    const ecart = (d) => Math.max(d.x - d.ep - point.x, point.x - d.x - d.largeur - d.ep, 0);
    const proche = [...appareils3d.values()].sort((a, b) => ecart(a) - ecart(b))[0];
    return proche && proche.id !== piecePortee.appareil ? { piece: "appareil", appareil: proche.id } : null;
  };
  /** Rack, tiroir, étage, canister ou appareil porté : il se présente devant celui avec qui il s'échangerait. */
  const suivrePiece = (x, y) => {
    const u = boitePortee.userData, dedans = dansCorbeille(x, y), genre = piecePortee.piece;
    boitePortee.visible = !dedans;
    corbeille3d.classList.toggle("active", dedans);
    u.xy = [x, y];
    const sur = dedans || genre === "appareil" ? null : viseEn(x, y, objetDepart.userData.cible), c = sur?.userData.cible;
    let cible = genre === "appareil" ? appareilSous(x, y) : pieceDe(c, genre);
    const effet = Pieces.essayer(piecePortee, cible);
    if (!effet) cible = null;
    const cle = cible && JSON.stringify(cible);
    if (genre !== "appareil" && cle !== u.cle) {
      u.cle = cle;
      u.vise = null;
      if (cible) {
        const b = boiteDe(groupesDe(cible)), centre = b.getCenter(new THREE.Vector3());
        u.vise = appareils3d.get(cible.appareil)?.azote ? centre.setY(b.max.y + u.hauteur * 0.62)
          : centre.set(centre.x, centre.y + 0.12, b.max.z + u.profondeur / 2 + 0.3);
      }
    }
    pieceVisee = cible;
    // Un tiroir se vise dans un rack sorti : le rack survolé sort, l'appareil survolé s'ouvre.
    const onglet = genre !== "appareil" && !dedans && (ongletSous(x, y)
      || (niveau() === "salle" ? (c?.type === "appareil" ? c.id : c?.rack && rackDe(c.rack)?.d.id) : null));
    const rack = genre === "tiroir" && c?.rack && rackDe(c.rack);
    if (onglet) ouvrirApres(`appareil:${onglet}`, () => aller(onglet));
    else if (rack && rack.d.id === ui.appareil && !rack.r.ouvert && !rack.r.fixe && rack.r.cle !== rackSorti)
      ouvrirApres(`rack:${rack.r.cle}`, () => tirerRack(rack.r.cle));
    else ouvrirApres("", null);
    survol = !cible ? null : c?.type === "rack_ajout" ? sur
      : c?.rack && genre === "rack" ? mandataire(`port:rack:${c.rack}`, { type: "rack", cle: c.rack })
      : genre === "tiroir" && (c?.tiroir || c?.type === "tiroir") ? mandataire(`port:tiroir:${c.tiroir || c.cle}`, { type: "tiroir", cle: c.tiroir || c.cle }) : null;
    mettreEnEvidence();
    placerBulle(x, y, dedans ? traduire("Mettre à la corbeille") : effet?.texte || "");
    reveiller();
  };
  const prendrePiece = (x, y) => {
    const groupes = groupesDe(piecePortee), b = boiteDe(groupes), taille = b.getSize(new THREE.Vector3());
    boitePortee = new THREE.Group();
    b.getCenter(boitePortee.position);
    for (const g of groupes) {
      g.updateWorldMatrix(true, true);
      const copie = g.clone(true);
      g.matrixWorld.decompose(copie.position, copie.quaternion, copie.scale);
      copie.position.sub(boitePortee.position);
      boitePortee.add(copie);
      piecesCachees.add(g);
      g.visible = false;
    }
    boitePortee.traverse((o) => { o.raycast = () => {}; if (o.userData.enseigne) o.visible = false; });
    boitePortee.userData = { orientation: new THREE.Quaternion(), hauteur: taille.y || 0.5, profondeur: taille.z || 0.5,
      base: boitePortee.position.clone(), piece: true, sur: null, xy: [x, y] };
    sceneSalle.add(boitePortee);
    // La vue recule jusqu'à l'appareil : on voit toutes les places où le poser.
    if (piecePortee.piece !== "appareil" && !(piecePortee.piece === "tiroir" && piecePortee.rack)) { rackSorti = null; tiroirsSortis.clear(); }
    if (tiroirActuel) { tiroirsSortis.delete(tiroirActuel); tiroirActuel = null; }
    appliquerNiveau(); boutons();
    corbeille3d.classList.toggle("depot", objetDepart.userData.cible.type === "rack" && objetRetirable(objetDepart));
    canvas.style.cursor = "grabbing";
    canvas.classList.add("porte");
    suivrePiece(x, y);
  };
  const relacherPiece = (objet, x, y) => {
    const source = piecePortee, cible = pieceVisee, dedans = dansCorbeille(x, y) && objetRetirable(objet);
    const copie = cible ? boitePortee : null, groupes = [...piecesCachees];
    if (copie) { copiesEnAttente.add(copie); boitePortee = null; }   // elle tient la place jusqu'au redessin
    poser();
    if (dedans) return void deposerDansCorbeille(objet);
    if (!cible) return;
    for (const g of groupes) { piecesCachees.add(g); g.visible = false; }
    echangeDemande = { source, cible, main: copie.position.clone().sub(copie.userData.base) };
    Promise.resolve(Pieces.deposer(source, cible)).then(ModeTelephone.senti).finally(() => {
      copiesEnAttente.delete(copie);
      copie.removeFromParent();
      echangeDemande = null;
      for (const g of groupes) if (piecesCachees.delete(g)) g.visible = true;   // refusé : elle revient à sa place
      mettreEnEvidence();
      prolongerRendu();
    });
  };
  /** Où se poserait ce que l'on porte. Le doigt cache la place : juste à côté d'une place libre, c'est elle qu'il vise. */
  const poseEn = (x, y, c) => {
    const sur = viseEn(x, y, c), type = sur?.userData.cible.type;
    if (!enTelephone() || !["boite", "objet_pose"].includes(c.type) || ["rack", "tiroir"].includes(type) || texteDepot(objetDepart, sur)) return sur;
    for (const [dx, dy] of [[0, 10], [0, 20], [0, -10], [12, 0], [-12, 0], [0, 32]]) {
      const pres = viseEn(x + dx, y + dy, c);
      if (["place", "plateau_case"].includes(pres?.userData.cible.type) && texteDepot(objetDepart, pres)) return pres;
    }
    return sur;
  };
  /** Suit le pointeur pendant le port : bulle, corbeille et tube porté au-dessus de la boîte. */
  const suivre = (x, y) => {
    if (piecePortee) return suivrePiece(x, y);
    const c = objetDepart.userData.cible;
    const dedans = dansCorbeille(x, y);
    etagere.classList.toggle("active", surEtagere(x,y));
    corbeille3d.classList.toggle("active", dedans);
    let sur = dedans ? null : poseEn(x, y, c);
    if (boitePortee) {
      boitePortee.userData.xy = [x, y];
      boitePortee.userData.sur = sur;
      boitePortee.visible = !dedans;
    }
    if (c.type === "boite" || (transitPorte && !porte3d)) {
      const cible = sur?.userData.cible;
      const rack = cible?.rack && rackDe(cible.rack)?.r;
      let action = null, cle = "", vise = null;
      // Depuis la vue d'ensemble, s'arrêter sur un appareil l'ouvre.
      const appareil = ongletSous(x, y)
        || (niveau() === "salle" && (cible?.type === "appareil" ? cible.id : cible?.rack && rackDe(cible.rack)?.d.id));
      if (appareil) {
        cle = `appareil:${appareil}`; action = () => aller(appareil);
      } else if (rack && !rack.ouvert && !rack.fixe && rack.cle !== rackSorti) {
        cle = `rack:${rack.cle}`; action = () => tirerRack(rack.cle);
        vise = { type: "rack", cle: rack.cle };
      } else {
        const tiroir = cible?.type === "tiroir" ? cible.cle : cible?.tiroir;
        if (tiroir && tiroir !== tiroirActuel && tiroirDe(tiroir)?.r && !rack?.azote && !rack?.lateral) {
          cle = `tiroir:${tiroir}`; action = () => tirerTiroir(tiroir);
          vise = { type: "tiroir", cle: tiroir };
        }
      }
      // Le rack ou le tiroir que l'on survole s'éclaire et avance : il va s'ouvrir.
      const nouveauSurvol = vise ? mandataire(`port:${cle}`, vise) : cible?.type === "plateau_case" ? sur : null;
      if (nouveauSurvol !== survol) { survol = nouveauSurvol; mettreEnEvidence(); }
      ouvrirApres(cle, action);
      // Bords de l'image : on recule d'un niveau pour voir les autres racks. Jamais tant qu'un
      // rack ou un tiroir est sous le pointeur (en vue tiroir, les autres sont justement en haut).
      const rect = canvas.getBoundingClientRect();
      const bord = x < rect.left + rect.width * 0.08 || x > rect.right - rect.width * 0.08
        || y < rect.top + rect.height * 0.06;
      if (bord && !action && !dedans && (rackSorti || tiroirActuel || porteDeLevee)) {
        if (!minuteurSortie) minuteurSortie = setTimeout(() => {
          minuteurSortie = null; tiroirsSortis.clear(); tiroirActuel = null; rackSorti = null;
          appliquerNiveau(); mettreEnEvidence(); boutons(); reveiller();
        }, 900);
      } else { clearTimeout(minuteurSortie); minuteurSortie = null; }
    }
    if (porte3d?.objet) {
      // Plaque ou portoir ouvert seul : le tube (ou le contenu du puits) se cale sur le trou libre le plus proche.
      const pl = objet3d?.plaque;
      const point = new THREE.Vector3();
      let libre = null;
      if (pl && lanceur.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -pl.groupe.localToWorld(
        new THREE.Vector3(0, pl.hauteur, 0)).y), point)) {
        pl.groupe.worldToLocal(point);
        let meilleur = pl.pas * 0.8;
        for (const p of pl.positions) {
          if (p.corps && p !== porte3d.entree) continue;
          const d = Math.hypot(p.x - point.x, p.z - point.z);
          if (d < meilleur) { meilleur = d; libre = p; }
        }
        porte3d.x = (libre ? libre.x : point.x) - porte3d.entree.x;
        porte3d.z = (libre ? libre.z : point.z) - porte3d.entree.z;
      }
      porte3d.cible = libre && libre !== porte3d.entree ? libre.texte : null;
      mettreEnEvidence();
      placerBulle(x, y, porte3d.cible ? `${traduire("Déposer en")} ${porte3d.cible}` : "");
      reveiller();
      return;
    }
    if (porte3d && !dedans) {
      // Le tube se cale sur le trou libre le plus proche du pointeur, même entre deux trous.
      // Le pointeur vise le dessus du quadrillage (haut des cloisons), pas le fond de la boîte.
      const sol = boite3d.groupe.localToWorld(new THREE.Vector3(0, boite3d.hauteur * 0.72, 0));
      const point = new THREE.Vector3();
      let libre = null;
      if (lanceur.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -sol.y), point)) {
        boite3d.groupe.worldToLocal(point);
        const portee = Math.max(boite3d.plan.pasX || boite3d.plan.cellule || 1, boite3d.plan.pasZ || boite3d.plan.cellule || 1) * 0.8;
        let meilleur = portee;
        if (!boite3d.plan.libre) for (const p of boite3d.positions) {
          // Une case prise de la même boîte se vise aussi : les deux tubes échangent leurs places.
          if (p.tube && (porte3d.entree.transit || !p.corps)) continue;
          const d = Math.hypot(p.x - point.x, p.z - point.z);
          if (d < meilleur) { meilleur = d; libre = p; }
        }
        porte3d.x = (libre ? libre.x : point.x) - porte3d.entree.x;
        porte3d.z = (libre ? libre.z : point.z) - porte3d.entree.z;
      }
      const chezLui = libre && libre.texte === porte3d.entree.texte;
      if (chezLui) libre = null;
      porte3d.cible = libre?.texte || null;
      porte3d.echange = libre?.tube?.id || null;
      // Au-dessus de la boîte, la cible est le trou choisi ; ailleurs, ce que vise le pointeur (une autre boîte…).
      // La cible « position » est portée par la pastille du trou, pas par le trou lui-même.
      const cibleDe = (genre) => { let vu = null; libre.groupe.traverse((o) => { if (!vu && o.userData.cible?.type === genre) vu = o; }); return vu; };
      if (libre) sur = libre.tube ? cibleDe("tube") : libre.groupe.children.find((o) => o.userData.cible?.type === "position") || libre.trou;
      else if (chezLui || ["position", "tube"].includes(sur?.userData.cible.type)) sur = null;
      porte3d.sur = sur;
      mettreEnEvidence();
    }
    if (objetDepart?.userData.cible.type === "objet_pose") {
      survol = sur;
      mettreEnEvidence();
    }
    const texte = dedans ? traduire("Mettre à la corbeille") : sur ? texteDepot(objetDepart, sur) : "";
    placerBulle(x, y, texte);
    reveiller();
  };
  const prendre = (x, y) => {
    clearTimeout(attente); attente = null;
    porte = true; glisse = true;
    arreterVoyage();
    const c = objetDepart.userData.cible;
    piecePortee = pieceDe(c);
    if (piecePortee) return prendrePiece(x, y);
    const surEtage = ["objet_pose", "boite"].includes(c.type) ? corpsDe(c.id) : null;
    // Au repos, la pile part ensemble : l'élément et ce qui repose dessus. Pris dans une pile soulevée, il part
    // seul, et ce qui était au-dessus descend à sa place.
    port = { id: c.id, avecDessus: Boolean(surEtage) && !levee };
    portees = new Set(["objet_pose", "boite"].includes(c.type) ? [c.id, ...(port.avecDessus ? Piles.dessus(etat, c.id).map((x) => x.id) : [])] : []);
    if (surEtage) {
      if (c.type === "objet_pose") objetPosePorte = c.id;
      // Une vraie copie de l'objet suit le pointeur, l'original se cache.
      const original = surEtage.x.objet;
      if (original) {
        const racines = [...portees].map((id) => surEtage.t.elements.get(id)?.objet).filter(Boolean);
        original.updateWorldMatrix(true, true);
        boitePortee = new THREE.Group();
        original.matrixWorld.decompose(boitePortee.position, boitePortee.quaternion, new THREE.Vector3());
        const inverse = new THREE.Matrix4().compose(boitePortee.position, boitePortee.quaternion, new THREE.Vector3(1, 1, 1)).invert();
        for (const racine of racines) {
          racine.updateWorldMatrix(true, true);
          const copie = racine.clone(true);
          new THREE.Matrix4().multiplyMatrices(inverse, racine.matrixWorld).decompose(copie.position, copie.quaternion, copie.scale);
          boitePortee.add(copie);
          racine.visible = false;
        }
        // Pas d'ombre portée pour la copie : ses matières sont partagées avec les objets posés.
        boitePortee.traverse((o) => { o.raycast = () => {}; });
        const taille = new THREE.Box3().setFromObject(original).getSize(new THREE.Vector3());
        boitePortee.userData = { orientation: boitePortee.quaternion.clone(), hauteur: taille.y || 0.5, sur: null, xy: null,
          pied: c.type === "boite" ? taille.y / 2 : 0, objet: etat.objets_poses[c.id] || null };
        sceneSalle.add(boitePortee);
        objetOriginal = racines;
      }
      // La vue ne bouge pas tant que l'on porte : elle se recadre une fois la boîte lâchée.
      if (baisser(true)) { porteDeLevee = true; boutons(); }
    }
    corbeille3d.classList.toggle("depot",objetRetirable(objetDepart));
    if (c.type === "boite") {
      const original = !surEtage && trouverPlace(c.id)?.t.boites.find((x) => x.b?.id === c.id)?.mesh;
      if (original) {
        // Une vraie copie de la boîte, à sa place, à sa taille et dans sa lumière : on la soulève.
        original.updateWorldMatrix(true, false);
        boitePortee = original.clone(true);
        original.matrixWorld.decompose(boitePortee.position, boitePortee.quaternion, boitePortee.scale);
        boitePortee.visible = true;
        // Pas d'ombre portée pour la copie : une ombre sur des matières partagées rendait ensuite
        // invisible l'objet reconstruit à sa nouvelle place.
        boitePortee.traverse((o) => { o.raycast = () => {}; });
        const taille = new THREE.Box3().setFromObject(original).getSize(new THREE.Vector3());
        boitePortee.userData = { orientation: boitePortee.quaternion.clone(), hauteur: taille.y || 0.5, sur: null, xy: null };
        sceneSalle.add(boitePortee);
        idBoitePortee = c.id;
        original.visible = false;
      }
    }
    if (c.type === "tube" && boite3d) {
      const entree = boite3d.positions.find((p) => p.tube?.id === c.id);
      if (entree?.corps) porte3d = { entree, x: 0, z: 0, cible: null };
    }
    if (c.type === "puits" && objet3d?.plaque) {
      const entree = objet3d.plaque.positions.find((p) => p.texte === c.texte);
      if (entree?.corps) porte3d = { entree, x: 0, z: 0, cible: null, objet: true };
    }
    canvas.style.cursor = "grabbing";
    canvas.classList.add("porte");
    suivre(x, y);
  };
  /** Prend un objet sur l'étagère : le vrai modèle 3D apparaît aussitôt sous le pointeur. */
  const prendreTransit = (source, x, y) => {
    const item = elementTransit(source);
    if (!item) return;
    transitPorte = source;
    dessinerEtagere();   // l'objet porté quitte la tablette
    etagere.classList.add("en-port");
    etagere.querySelector("details").open = false;
    // Une boîte ou un objet se range dans l'appareil : on quitte d'abord ce qui est ouvert.
    const n = niveau();
    if (n === "objet" || (n === "boite" && source.type !== "tube")) { fermerFiche(); dessiner(); }
    else terminerVoyage();
    objetDepart = { userData: { cible: { type: source.type, id: source.id } } };
    port = { id: source.id, avecDessus: false };
    portees = new Set(source.type === "tube" ? [] : [source.id]);
    porte = glisse = true;
    if (source.type === "objet_pose") objetPosePorte = source.id;
    if (source.type === "tube" && niveau() === "boite" && boite3d) {
      const corps = sansCibles(() => boite3d.plan.horizontal ? construireFalcon(item) : objetTransit(source, item));
      corps.traverse((o) => { o.raycast = () => {}; });
      boite3d.groupe.add(corps);
      porte3d = { entree: { x: 0, z: 0, corps, tube: item, transit: true }, x: 0, z: 0, cible: null };
    } else {
      const modele = sansCibles(() => objetTransit(source, item));
      const original = source.type === "boite" ? trouverPlace(source.id)?.t.boites.find((b) => b.b?.id === source.id)?.mesh
        : source.type === "objet_pose" ? ciblesSalle.find((o) => o.userData.cible?.type === "objet_pose" && o.userData.cible.id === source.id)?.parent : null;
      const orientation = new THREE.Quaternion();
      let echelle = appareils3d.get(ui.appareil)?.k || 1;
      if (original) {
        original.updateWorldMatrix(true, false);
        original.getWorldQuaternion(orientation);
        echelle = original.getWorldScale(new THREE.Vector3()).x / (source.type === "boite" ? modele.scale.x : 1);
      }
      // Un tube tenu hors de sa boîte est montré un peu plus grand que nature, pour rester lisible.
      if (source.type === "tube") echelle *= 0.5 / new THREE.Box3().setFromObject(modele).getSize(new THREE.Vector3()).y;
      boitePortee = new THREE.Group();
      boitePortee.add(modele);
      boitePortee.scale.setScalar(echelle);
      boitePortee.traverse((o) => { o.raycast = () => {}; });
      const taille = new THREE.Box3().setFromObject(boitePortee).getSize(new THREE.Vector3());
      boitePortee.userData = { orientation, hauteur: taille.y || 0.5, sur: null, xy: [x, y],
        objet: source.type === "objet_pose" ? item : null };
      sceneSalle.add(boitePortee);
      boitePortee.position.copy(butBoitePortee());
    }
    corbeille3d.classList.toggle("depot", objetRetirable(objetDepart));
    document.body.classList.add("porte-transit");
    suivre(x, y);
  };
  demarrerTransit = (source, e, element) => {
    if (e.button !== 0 || porte) return;
    const depuis = [e.clientX, e.clientY], id = e.pointerId;
    let parti = false;
    const bouger = (ev) => {
      if (ev.pointerId !== id) return;
      if (!parti) {
        if (Math.hypot(ev.clientX - depuis[0], ev.clientY - depuis[1]) < 5) return;
        parti = true;
        element.classList.add("emporte");
        prendreTransit(source, ev.clientX, ev.clientY);
      } else if (porte) suivre(ev.clientX, ev.clientY);
    };
    const finir = (ev) => {
      if (ev.pointerId !== id) return;
      for (const [type, f] of [["pointermove", bouger], ["pointerup", finir], ["pointercancel", finir]]) window.removeEventListener(type, f);
      if (parti && porte) { if (ev.type === "pointerup") relacher(ev.clientX, ev.clientY); else poser(); }
      objetDepart = null; glisse = false;
      // Le clic qui suit le lâcher ne doit rien déclencher sur l'étagère.
      if (!parti) return;
      const avaler = (c) => { c.stopPropagation(); c.preventDefault(); };
      window.addEventListener("click", avaler, { capture: true });
      setTimeout(() => { window.removeEventListener("click", avaler, { capture: true }); element.classList.remove("emporte"); }, 60);
    };
    for (const [type, f] of [["pointermove", bouger], ["pointerup", finir], ["pointercancel", finir]]) window.addEventListener(type, f);
  };
  const poser = () => {
    const c = objetDepart?.userData.cible;
    if (c?.type === "boite") viser(`survol:${c.id}`, 0, 0.2);
    clearTimeout(minuteurSurvol); clearTimeout(minuteurSortie);
    minuteurSurvol = minuteurSortie = null; cibleSurvol = "";
    survol = null;
    if (boitePortee) { boitePortee.parent?.remove(boitePortee); boitePortee = null; }
    idBoitePortee = null;
    piecePortee = pieceVisee = null;
    for (const g of piecesCachees) g.visible = true;
    piecesCachees.clear();
    if (objetOriginal) { for (const o of objetOriginal) o.visible = true; objetOriginal = null; }
    if (porte3d) {
      // Le clavier ne garde pas la main sur la case du tube lâché : elle le laissait en l'air.
      curseur = null;
      if (porte3d.entree.transit) porte3d.entree.corps.removeFromParent();
    }
    porte3d = null;
    objetPosePorte = null;
    portees = new Set();
    porte = false;
    if (porteDeLevee) { porteDeLevee = false; appliquerNiveau(); }
    if (transitPorte) {
      transitPorte = null;
      etagere.classList.remove("en-port");
      document.body.classList.remove("porte-transit");
      afficherTransit();
    }
    etagere.classList.remove("active");
    corbeille3d.classList.remove("active","depot");
    bulle.hidden = true;
    canvas.style.cursor = "";
    canvas.classList.remove("porte");
    mettreEnEvidence();
    reveiller();
  };
  /** Lâche un objet venu de l'étagère : à destination, à la corbeille, ou retour sur l'étagère. */
  const relacherTransit = (objet, x, y) => {
    const source = transitPorte, c = objet.userData.cible;
    const dedans = dansCorbeille(x, y), retour = !dedans && surEtagere(x, y);
    const sur = dedans || retour ? null : porte3d ? porte3d.sur : viseEn(x, y, c), d = sur?.userData.cible;
    // Boîte sans positions numérotées : le tube y entre, sans choisir de case.
    const vrac = c.type === "tube" && d?.type === "position" && d.libre && boite3d && etat.tubes[c.id].boite !== boite3d.b.id;
    const possible = vrac || (sur && texteDepot(objet, sur)
      && (c.type !== "objet_pose" || tientIci(d)));
    // La copie portée tient la place jusqu'à la réponse du serveur, et l'étagère se libère aussitôt.
    const copie = possible && c.type === "objet_pose" ? boitePortee : null;
    if (copie) { copiesEnAttente.add(copie); boitePortee = null; }
    source.depose = Boolean(possible);
    poser();
    if (retour) return;
    if (!dedans && !possible) {
      message(traduire(d ? "Position occupée" : "Ouvre la destination et choisis un emplacement compatible."), true);
      return;
    }
    const cle = `${source.type}:${source.id}`;
    const fini = dedans ? deposerDansCorbeille(objet) : vrac ? deposerTube(c.id, boite3d.b.id) : deposer3d(objet, sur);
    Promise.resolve(fini).then((res) => { if (res?.applique) enTransit.delete(cle); }).finally(() => {
      source.depose = false;
      if (copie) { copiesEnAttente.delete(copie); copie.removeFromParent(); }
      actualiserDepot();
      prolongerRendu();
    });
  };
  const relacher = (x, y) => {
    const objet = objetDepart, c = objet.userData.cible;
    if (transitPorte) return relacherTransit(objet, x, y);
    if (piecePortee) return relacherPiece(objet, x, y);
    if (surEtagere(x,y) && ["boite","tube","objet_pose"].includes(c.type)) {
      poser(); mettreDeCote(c.type, c.id); return;
    }
    if (porte3d?.objet) {
      const de = porte3d.entree.texte, vers = porte3d.cible;
      poser();
      if (vers) void deplacerPuits(de, vers).then(ModeTelephone.senti);
      return;
    }
    const dedans = dansCorbeille(x, y);
    // Pour un tube porté, on garde le trou sur lequel il s'est calé pendant le mouvement.
    const sur = dedans ? null : porte3d ? porte3d.sur : poseEn(x, y, c);
    // Un objet posé lâché sur une place valable y reste tout de suite : la copie portée tient sa
    // place jusqu'au redessin, au lieu de revenir à l'ancienne puis de sauter à la nouvelle.
    const d = sur?.userData?.cible;
    const garder = boitePortee && objetOriginal && tientIci(d);
    const copie = garder ? boitePortee : null, original = garder ? objetOriginal : null;
    if (garder) { copiesEnAttente.add(boitePortee); boitePortee = null; objetOriginal = null; }
    if (c.type === "tube" && porte3d?.entree.corps && d) tubeLache = { id: c.id, lieu: porte3d.entree.corps.getWorldPosition(new THREE.Vector3()) };
    poser();
    if (dedans) void deposerDansCorbeille(objet);
    else if (d && ["boite", "objet_pose"].includes(c.type) && !texteDepot(objet, sur))
      message("Pas de place libre à cet endroit : rien n'a bougé.", true);
    else if (sur) {
      const fini = deposer3d(objet, sur);
      void Promise.resolve(fini).then(ModeTelephone.senti);
      if (copie) Promise.resolve(fini).finally(() => {
        copiesEnAttente.delete(copie);
        copie.parent?.remove(copie);
        for (const o of original) if (o.parent) o.visible = true;   // échec : l'objet réapparaît à sa place
        prolongerRendu();
      });
    }
  };
  annulerPort = () => {
    if (!porte) return false;
    poser();
    doigts.clear();
    depart = null; objetDepart = null; glisse = false;
    return true;
  };
  const seGlisse = (c) => ["tube", "boite", "rack", "objet_pose", "renommer_etage", "renommer_tiroir", "renommer_rack", "renommer_case"].includes(c?.type)
    || (c?.type === "puits" && c.plein);
  const PETITS = ["tube", "boite", "objet_pose"];
  /** Ce que la main prendrait ici : dans un rack sorti, la boîte elle-même. */
  const prisEn = (x, y) => {
    const brut = niveau() === "rack" ? viseEn(x, y, null, true) : null, c = brut?.userData.cible;
    return c?.type === "boite" && c.rack === rackSorti ? brut : viseEn(x, y);
  };
  let surPlace = null;        // où l'appui long a pris l'objet, tant que la main n'a pas bougé
  canvas.addEventListener("pointerdown", (e) => {
    try { canvas.setPointerCapture(e.pointerId); } catch { /* pointeur déjà relâché : rien à capturer */ }
    doigts.set(e.pointerId, [e.clientX, e.clientY]);
    clearTimeout(attente); attente = null;
    if (doigts.size === 1) {
      depart = [e.clientX, e.clientY]; glisse = false; porte = false;
      objetDepart = e.button === 0 ? prisEn(e.clientX, e.clientY) : null;
      // Un doigt est plus large qu'un tube ou qu'une boîte : il prend celui qu'il frôle avant le tiroir qui le porte.
      if (enTelephone() && !PETITS.includes(objetDepart?.userData.cible.type)) for (const [dx, dy] of [[0, -9], [9, 0], [-9, 0], [0, 9], [12, -12], [-12, -12], [12, 12], [-12, 12]]) {
        const voisin = prisEn(e.clientX + dx, e.clientY + dy);
        if (PETITS.includes(voisin?.userData.cible.type)) { objetDepart = voisin; break; }
      }
      // Dans la boîte ouverte, saisir le trou d'un tube (ou son pourtour) saisit le tube lui-même.
      const visee = objetDepart?.userData.cible;
      if (visee?.type === "position" && boite3d) {
        const entree = boite3d.positions.find((p) => p.texte === visee.texte);
        if (entree?.tube && entree.corps) objetDepart = entree.corps;
      }
      const c = objetDepart?.userData.cible;
      // Appui long : une boîte ou un tiroir dans l'appareil ouvert, un appareil entier dans la salle.
      // Sur téléphone, il prend tout ce qui se déplace ; un simple glissement tourne la vue, sans rien bouger par mégarde.
      const long = niveau() === "salle" ? pieceDe(c)?.piece === "appareil" : c?.type === "boite" || (c?.type === "tiroir" && pieceDe(c))
        || (enTelephone() && seGlisse(c));
      surPlace = null;
      if (long && !ui.deplacement && !aPoser) {
        attente = setTimeout(() => {
          if (!depart || glisse || !objetDepart) return;
          surPlace = depart;
          if (enTelephone()) navigator.vibrate?.(20);
          prendre(depart[0], depart[1]);
        }, 380);
      }
    } else {
      // Deux doigts : on zoome, on ne porte plus rien.
      if (porte) poser();
      glisse = true;
    }
  });
  canvas.addEventListener("pointermove", (e) => {
    const p = [e.clientX, e.clientY];
    const avant = doigts.get(e.pointerId);
    if (!avant) {
      const r = canvas.getBoundingClientRect();
      bulle.style.transform = `translate(${e.clientX - r.left + 14}px, ${e.clientY - r.top + 16}px)`;
      const o = viseEn(e.clientX, e.clientY);
      if (o !== survol) {
        survol = o;
        canvas.style.cursor = o ? "pointer" : "grab";
        const cible = o?.userData.cible;
        infobulle.textContent = cible?.bouchonFalcon && cible.id === ui.tube && CryoTableauBoite.microtubes(etat.tubes[cible.id]).length
          ? traduire("Ouvrir le Falcon") : cible?.texteInfo || (["tube", "boite", "objet"].includes(cible?.type) ? cible.texte : traduire(cible?.texte || "")) || "";
        bulle.textContent = infobulle.textContent;
        bulle.hidden = !o;
        mettreEnEvidence();
        reveiller();
      }
      return;
    }
    if (doigts.size === 2) {
      const autre = [...doigts].find(([id]) => id !== e.pointerId)[1];
      const ancienne = Math.hypot(avant[0] - autre[0], avant[1] - autre[1]);
      const nouvelle = Math.hypot(p[0] - autre[0], p[1] - autre[1]);
      doigts.set(e.pointerId, p);
      // Deux doigts : pincer zoome vers le milieu des doigts, glisser ensemble déplace la vue.
      const milieu = [(p[0] + autre[0]) / 2, (p[1] + autre[1]) / 2];
      if (ancienne > 0 && nouvelle > 0) zoomer(ancienne / nouvelle,
        milieu[0] - (p[0] - avant[0]) / 2, milieu[1] - (p[1] - avant[1]) / 2);
      deplacerVue((p[0] - avant[0]) / 2, (p[1] - avant[1]) / 2);
      return;
    }
    const jeu = enTelephone() ? 10 : 6;     // un doigt posé n'est jamais tout à fait immobile
    if (porte) {
      if (surPlace && Math.hypot(p[0] - surPlace[0], p[1] - surPlace[1]) < jeu) return;
      surPlace = null;
      doigts.set(e.pointerId, p);
      suivre(e.clientX, e.clientY);
      return;
    }
    if (!glisse && Math.hypot(p[0] - depart[0], p[1] - depart[1]) < jeu) return;
    // Dans une boîte ouverte, glisser un tube le porte ; partout ailleurs, glisser tourne la vue.
    if (!glisse && !enTelephone() && seGlisse(objetDepart?.userData.cible)
        && e.buttons === 1 && !e.shiftKey) {
      doigts.set(e.pointerId, p);
      prendre(e.clientX, e.clientY);
      return;
    }
    clearTimeout(attente); attente = null;
    if (!glisse) arreterVoyage();
    glisse = true;
    const dx = p[0] - avant[0], dy = p[1] - avant[1];
    if (e.shiftKey || e.buttons === 2 || e.buttons === 4) {
      // Clic droit, molette enfoncée ou Maj : déplacer la vue dans le plan de l'écran.
      deplacerVue(dx, dy);
    } else {
      // Tour complet autour de la cible ; on peut regarder presque à la verticale.
      orbite.but.lacet = orbite.lacet = orbite.lacet - dx * 0.007;
      orbite.but.tangage = orbite.tangage = Math.max(-0.05, Math.min(1.55, orbite.tangage + dy * 0.005));
    }
    doigts.set(e.pointerId, p);
    reveillerCamera();
  });
  const fin = (e) => {
    if (!doigts.delete(e.pointerId)) return;
    clearTimeout(attente); attente = null;
    if (!doigts.size) {
      if (porte) {
        if (e.type === "pointerup" && !surPlace) relacher(e.clientX, e.clientY);
        else poser();       // pris puis relâché sans bouger : il reprend sa place
      } else if (e.type === "pointerup" && !glisse && e.button === 0
          // Le clic qui vient de refermer le menu ou le panneau des filtres ne fait rien d'autre.
          && performance.now() - (ui.clicFermeture || 0) > 600) {
        const cible = viseEn(e.clientX, e.clientY, null, Boolean(aPoser));
        const o = aPoser && cible && !destinationTransit(aPoser, cible.userData.cible) ? promouvoir(cible) : cible;
        if (o) cliquer(o);
        else if (!reposerLevee() && dansLeVide(e.clientX, e.clientY)) refermer();
      }
      depart = null; objetDepart = null; glisse = false;
    }
  };
  canvas.addEventListener("pointerup", fin);
  canvas.addEventListener("pointercancel", fin);
  canvas.addEventListener("pointerleave", () => { bulle.hidden = true; if (survol) { survol = null; infobulle.textContent = ""; mettreEnEvidence(); reveiller(); } });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    // Pavé tactile : glisser à deux doigts déplace la vue, pincer (ctrlKey) zoome vers le pointeur.
    // Souris : la molette zoome vers le pointeur.
    const pave = !e.ctrlKey && e.deltaMode === 0 && (Math.abs(e.deltaX) > 0.5 || (Math.abs(e.deltaY) < 40 && !Number.isInteger(e.deltaY)));
    if (pave) deplacerVue(-e.deltaX, -e.deltaY);
    else zoomer(Math.exp(e.deltaY * (e.ctrlKey ? 0.01 : 0.0012)), e.clientX, e.clientY);
  }, { passive: false });
  canvas.addEventListener("focus", () => { if (niveau() === "boite" && !curseur) deplacerCurseur(0, 0); });
  window.addEventListener("keydown", clavier, true);
  new ResizeObserver(() => reveiller()).observe(canvas);
}

/** [libellé, geste] pour renommer le rack, l'étagère ou le tiroir désigné par `lieu` ; null s'il n'a pas de nom à lui. */
function renommage(app, lieu) {
  if (!lieu || app.description?.hierarchie_libre) return null;
  const { r, e, t } = lieu;
  if (app.genre === "tiroirs") return [r.ouvert && !r.bac ? "Renommer cette étagère" : "Renommer ce tiroir", () => renommerTiroir(app.id, r.numero ?? r.tiroirs[0].numero)];
  if (r.ouvert) return ["Renommer cet étage", () => renommerEtage(app.id, e.numero)];
  if (!r.id) return null;
  return t && !r.fixe ? ["Renommer ce tiroir", () => renommerRack(app.id, r.id, t.numero)]
    : [r.fixe ? "Renommer ce tiroir" : app.genre === "azote" ? "Renommer ce portoir" : "Renommer ce rack", () => renommerRack(app.id, r.id)];
}

/** Ce que ferait le dépôt de `objet` sur `sur`, ou "" s'il n'est pas possible. */
function texteDepot(objet, sur) {
  const c = objet?.userData?.cible, d = sur?.userData?.cible;
  if (!c || !d) return "";
  if (["objet_pose", "boite"].includes(c.type) && d.type === "plateau_case")
    return !tientIci(d) ? c.type === "objet_pose" ? traduire("Position occupée") : "" : traduire(d.niveau ? "Poser dessus" : "Place disponible");
  if (c.type === "tube") {
    // Boîte sans positions (Falcon couchés) : l'ordre des tubes n'est pas enregistré.
    if (d.type === "position" && d.libre) return "";
    if (d.type === "position" && !d.tube) return `${traduire("Déposer en")} ${d.texte}`;
    if (d.type === "tube" && d.id !== c.id && echangeables(c.id, d.id)) return `${traduire("Échanger avec")} ${etat.tubes[d.id].nom}`;
    if ((d.type === "position" && d.tube) || (d.type === "tube" && d.id !== c.id)) return traduire("Position occupée");
    if (d.type === "boite" && d.place?.boite && d.place.boite !== etat.tubes[c.id]?.boite)
      return `${traduire("Déposer dans")} ${etat.boites[d.place.boite]?.contenu || ""}`;
  }
  if (c.type === "boite" && d.place && d.place.boite !== c.id)
    return d.place.boite ? traduire("Échanger les deux boîtes") : `${traduire("Déposer en")} ${d.place.adresse}`;
  return "";
}

const echangeables = (a, b) => {
  const [x, y] = [etat.tubes[a], etat.tubes[b]];
  return Boolean(x && y && x.boite === y.boite && x.position && y.position);
};

/** Glisser-déposer en 3D : un tube vers une position libre (ou une autre boîte), une boîte vers une place. */
async function deposer3d(objet, sur) {
  const c = objet?.userData?.cible, d = sur?.userData?.cible;
  if (!c || !d || sur === objet || !texteDepot(objet, sur)) return;
  if (c.type !== "tube") lachesALaMain = new Set([c.id, ...(port.avecDessus ? Piles.dessus(etat, c.id).map((x) => x.id) : [])].flatMap((id) => [`b:${id}`, `o:${id}`]));
  if (["objet_pose", "boite"].includes(c.type) && d.type === "plateau_case") {
    if (!tientIci(d)) return message(traduire("Position occupée"), true);
    valeurs.delete(`levee:${c.id}`);
    return c.type === "boite" ? empilerBoite(c.id, d, port.avecDessus) : poserObjet(c.id, d, port.avecDessus);
  }
  if (c.type === "tube") {
    if (d.type === "position" && !d.tube && boite3d) return deposerTube(c.id, boite3d.b.id, d.texte);
    if (d.type === "tube" && echangeables(c.id, d.id)) return echangerTubes(c.id, d.id);
    if (d.type === "position" || d.type === "tube") return message(traduire("Cette position est occupée."), true);
    if (d.type === "boite") return deposerTube(c.id, d.place.boite);
  }
  if (c.type === "boite" && d.place) return deposerBoite(c.id, d.place);
}

function objetRetirable(objet) {
  const c = objet?.userData?.cible;
  if (!c || ui.nouvelle || ui.corbeille || ui.deplacement) return false;
  if (c.type === "boite") return Boolean(etat.boites[c.id]);
  if (c.type === "tube") return Boolean(etat.tubes[c.id] && etat.tubes[c.id].statut !== "corbeille");
  if (c.type === "objet_pose") return Boolean(etat.objets_poses[c.id]);
  if (c.type === "rack") return Boolean(rackDe(c.cle)?.r.id);
  return false;
}

/** Rack à la corbeille (dialogue partagé avec la vue 2D) ; « le vider d'abord » le sort devant l'appareil. */
function supprimerRackSorti(cle) {
  const trouve = rackDe(cle);
  if (trouve?.r.id) return supprimerRack(trouve.d.id, trouve.r.id, () => { if (rackSorti !== cle) tirerRack(cle); });
}

async function deposerDansCorbeille(objet) {
  const c = objet?.userData?.cible;
  if (!objetRetirable(objet)) return;
  if (c.type === "rack") return supprimerRackSorti(c.cle);
  if (c.type === "boite") {
    const b = etat.boites[c.id];
    if (!await confirmerCorbeille("Mettre la boîte à la corbeille ?", [`${b.adresse} — ${b.contenu}`], "Mettre à la corbeille")) return;
    const resultat = await agir("retirer", { boite: b.id });
    if (resultat?.applique && ui.tube && etat.tubes[ui.tube]?.boite === b.id) {
      ui.tube = null;
      dessiner();
    }
    return resultat;
  }
  if (c.type === "objet_pose") {
    const pile = window.pileObjet?.(c.id) || [c.id];
    if (!await confirmerCorbeille(pile.length > 1 ? "Mettre les objets à la corbeille ?" : "Mettre l'objet à la corbeille ?",
      pile.map((id) => etat.objets_poses[id]?.nom || id), "Mettre à la corbeille")) return;
    return agir("retirer_objet_pose", { id: c.id });
  }
  const t = etat.tubes[c.id];
  if (!await confirmerCorbeille("Mettre le tube à la corbeille ?", [`${t.adresse} — ${t.nom}`], "Mettre à la corbeille")) return;
  const resultat = await agir("modifier_tube", { tube: t.id, statut: "corbeille" });
  if (resultat?.applique && ui.tube === t.id) {
    ui.tube = null;
    dessiner();
  }
  return resultat;
}

function basculerCouvercle() {
  vueCouvercle = !vueCouvercle;
  vueDessus = false;
  appliquerNiveau();
  boutons();
}

const TEXTE_ECONOMIE = "Mode économie : image allégée pendant les mouvements et nette à l'arrêt, 30 images/s au plus, sans ombres, fumée ni flous. S'active seul quand la batterie est faible.";

function basculerEconomie() {
  localStorage.setItem("cryotheque-3d-economie", modeEconomie ? "non" : "oui");
  changerEconomie(!modeEconomie);
}

function changerEconomie(oui, enSilence = false) {
  modeEconomie = oui;
  appliquerEconomie();
  if (!enSilence) message(traduire(modeEconomie ? "Mode économie activé" : "Mode économie désactivé"));
  if (!etatConstruit) return;
  boutons();
  reveiller();
  // Les boîtes fermées montrent ou non leurs tubes sous le capot : on reconstruit la scène une fois
  // le rendu passé au nouveau réglage d'ombres. Les matériaux compilés à la première image après
  // ce changement gardent un état d'éclairage périmé (boîtes « fantômes ») : on reconstruit donc
  // après deux images rendues avec le nouveau réglage.
  const reconstruire = () => { etatConstruit = null; dessiner(); };
  reconstruire();
  requestAnimationFrame(() => requestAnimationFrame(reconstruire));
}

/** Sans choix de l'utilisateur, le mode économie suit la batterie : dès 25 % sans secteur, jusqu'au rebranchement. */
async function suivreBatterie() {
  const batterie = await navigator.getBattery?.().catch(() => null);
  if (!batterie) return;
  const regler = (enSilence) => {
    if (localStorage.getItem("cryotheque-3d-economie")) return;
    const oui = machineModeste || enTelephone() || (!batterie.charging && batterie.level <= (modeEconomie ? 0.3 : 0.25));
    if (oui !== modeEconomie) changerEconomie(oui, enSilence === true);
  };
  batterie.addEventListener("levelchange", regler);
  batterie.addEventListener("chargingchange", regler);
  regler(true);      // à l'ouverture, le bouton suffit à le montrer
}

function appliquerEconomie() {
  // Toute l'interface s'allège (flous, transitions) : voir html.economie dans style.css.
  document.documentElement.classList.toggle("economie", modeEconomie);
  if (!renderer) return;
  if (renderer.shadowMap.enabled !== !modeEconomie) {
    renderer.shadowMap.enabled = !modeEconomie;
    // Les matériaux déjà compilés gardent sinon l'ancien réglage d'ombres (rendu « fantôme »).
    for (const s of [sceneSalle, sceneBoite]) s?.traverse((o) => {
      for (const m of [o.material].flat()) if (m) m.needsUpdate = true;
    });
  }
}

/** Imprime le plan A4 de la boîte (feuille fournie par Y22) sans quitter la vue 3D. */
async function imprimerBoite3d() {
  const id = ui.boite;
  if (!id) return;
  const plan = await fetch(`/api/plan-boite-a4?id=${encodeURIComponent(id)}`).then((r) => r.text());
  const cadre = document.createElement("iframe");
  cadre.className = "impression-plan-boite";
  cadre.title = traduire("Imprimer le plan de la boîte");
  cadre.style.cssText = "position:fixed;width:0;height:0;border:0;right:0;bottom:0";
  cadre.srcdoc = plan;
  cadre.addEventListener("load", () => {
    try { cadre.contentWindow.focus(); cadre.contentWindow.print(); }
    catch { window.CryoTableauBoite?.ouvrirPlanA4(id); }
    setTimeout(() => cadre.remove(), 60000);
  }, { once: true });
  document.body.append(cadre);
}

/** Classeur Excel de la boîte et de ses tubes. */
function exporterBoite3d() {
  if (ui.boite) exporter("xlsx", { boite: ui.boite });
}


/** Zoom ; avec une position d'écran, on zoome vers ce qui est sous le pointeur (comme une carte). */
function zoomer(k, x = null, y = null) {
  arreterVoyage();
  // Dans l’hélice, agrandir le cadre sans traverser les tubes ni changer la profondeur visée.
  if (boite3d?.placerEtiquettes) {
    const r = canvas.getBoundingClientRect();
    const vue = camera.view?.enabled ? camera.view : null;
    const ancien = vue ? vue.fullWidth / vue.width : 1;
    const zoom = THREE.MathUtils.clamp(ancien / k, 0.25, 32);
    const rapport = zoom / ancien;
    const px = x === null ? r.width / 2 : x - r.left;
    const py = y === null ? r.height / 2 : y - r.top;
    camera.setViewOffset(r.width * zoom, r.height * zoom,
      ((vue?.offsetX || 0) + px) * rapport - px, ((vue?.offsetY || 0) + py) * rapport - py, r.width, r.height);
    reveillerCamera();
    return;
  }
  const avant = orbite.distance;
  const apres = Math.max(0.5, Math.min(90, avant * k));
  if (x !== null && renderer) {
    const r = renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    const lancer = new THREE.Raycaster();
    lancer.setFromCamera(ndc, camera);
    // Point visé à la profondeur de la cible : la cible glisse vers lui d'autant qu'on se rapproche.
    const vise = lancer.ray.at(camera.position.distanceTo(orbite.cible), new THREE.Vector3());
    orbite.cible.lerp(vise, 1 - apres / avant);
    orbite.but.cible.copy(orbite.cible);
  }
  orbite.but.distance = orbite.distance = apres;
  reveillerCamera();
}

/** Déplace la vue dans le plan de l'écran (glisser à droite, molette cliquée, deux doigts, flèches). */
function deplacerVue(dx, dy) {
  arreterVoyage();
  if (boite3d?.placerEtiquettes) {
    const r = canvas.getBoundingClientRect();
    const vue = camera.view?.enabled ? camera.view : null;
    camera.setViewOffset(vue?.fullWidth || r.width, vue?.fullHeight || r.height,
      (vue?.offsetX || 0) - dx, (vue?.offsetY || 0) - dy, r.width, r.height);
    reveillerCamera();
    return;
  }
  const pas = orbite.distance * 0.0016;
  const droite = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
  const haut = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
  orbite.but.cible.addScaledVector(droite, -dx * pas).addScaledVector(haut, dy * pas);
  orbite.cible.copy(orbite.but.cible);
  reveillerCamera();
}

// --- Interface autour de la scène ------------------------------------------------------------------

/* Le DASRI est dessiné avec l'étagère (rendreEtagere) : même meuble, même lumière. Son couvercle s'ouvre
 * au survol et quand on y apporte quelque chose. Aucun rendu continu. */
const collecteur = { ouvert: 0, but: 0, frame: 0 };
function installerCollecteur(bouton) {
  let debut, depart;
  const animer = (t) => {
    const p = Math.min(1, Math.max(0, (t - debut) / 230));
    collecteur.ouvert = depart + (collecteur.but - depart) * p * p * (3 - 2 * p);
    dessinerEtagere();
    collecteur.frame = p < 1 ? requestAnimationFrame(animer) : 0;
  };
  const actualiser = () => {
    const but = Number(bouton.classList.contains("active") || bouton.matches(":hover,:focus-visible"));
    if (but === collecteur.but) return dessinerEtagere();   // seule la lumière a pu changer
    collecteur.but = but; depart = collecteur.ouvert; debut = performance.now();
    cancelAnimationFrame(collecteur.frame);
    if (modeEconomie || matchMedia("(prefers-reduced-motion: reduce)").matches) { collecteur.ouvert = but; dessinerEtagere(); }
    else collecteur.frame = requestAnimationFrame(animer);
  };
  for (const e of ["pointerenter", "pointerleave", "focus", "blur"]) bouton.addEventListener(e, actualiser);
  const veille = new MutationObserver(actualiser);
  for (const e of [bouton, etagere]) veille.observe(e, { attributes: true, attributeFilter: ["class"] });
}

function visuelDasri(ouvert=false){
  const image=document.createElement("img");
  image.alt="";image.draggable=false;
  image.className=ouvert?"bac-ouvert":"bac-ferme";
  image.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(dessinDasri(ouvert));
  return image;
}

function pictogramme(nom) {
  const trace={
    recentrer:"M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
    plus:"M12 5v14M5 12h14",moins:"M5 12h14",
    economie:"M5 19 16 8M7 17C0 7 15 5 20 4c0 11-2 17-13 13Z",
    aide:"M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0M9 9a3 3 0 1 1 5 2.2Q12 12 12 14m0 3v.2",
    haut:"M3 8h18v13H3zM12 5V2m-3 2 3 2 3-2M7 12h10M7 16h10",
    cube:"m12 2 9 5v10l-9 5-9-5V7Zm-9 5 9 5 9-5m-9 5v10",
    reglage:"M3 6h7m4 0h7M3 18h3m4 0h11M10 4h4v4h-4zM6 16h4v4H6z",
    menu:"M4 6h16M4 12h16M4 18h16",
    imprimer:"M7 9V3h10v6M7 17H4v-7a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v7h-3M7 14h10v7H7z",
    exporter:"M12 3v12m-5-5 5 5 5-5M4 17v3h16v-3",
    corbeille:"M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
    retour:"M20 12H4m7-7-7 7 7 7"
  }[nom];
  const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),p=document.createElementNS(ns,"path");
  for(const [k,v] of Object.entries({viewBox:"0 0 24 24",width:19,height:19,fill:"none",stroke:"currentColor",
    "stroke-width":"1.8","stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":true}))svg.setAttribute(k,v);
  p.setAttribute("d",trace); svg.append(p);return svg;
}

// Le contenu reste à son adresse tant que le serveur n'a pas validé le déplacement.
const enTransit = new Map();
let etagere, aPoser;
const enAttente = (type,id) => enTransit.has(type + ":" + id);
// Plusieurs objets partagent leur plastique. Isoler les matériaux du seul exemplaire en attente.
const originaux = new WeakMap();
function translucide(racine, actif) {
  const precedent = originaux.get(racine);
  if (actif === !!precedent) return;
  if (!actif) {
    for (const [o, mat, ombre] of precedent.pieces) { o.material = mat; o.castShadow = ombre; }
    for (const m of precedent.copies.values()) m.dispose();
    originaux.delete(racine);
    return;
  }
  const pieces = [], copies = new Map();
  function attenuer(m) {
    if (!copies.has(m)) {
      const copie = m.clone();
      copie.transparent = true;
      copie.opacity = 0.21 * (m.userData.opacite ?? m.opacity);
      copie.depthWrite = false;
      copies.set(m, copie);
    }
    return copies.get(m);
  }
  racine.traverse(o => {
    if (!o.material || o.material.visible === false) return;
    pieces.push([o, o.material, o.castShadow]);
    o.castShadow = false;
    o.material = Array.isArray(o.material) ? o.material.map(attenuer) : attenuer(o.material);
  });
  originaux.set(racine, {pieces,copies});
}

function objetTransit(c, item) {
  if (c.type === "boite") return construireBoite(item, Object.values(etat.tubes).filter(t => t.boite === c.id && t.statut !== "corbeille"));
  if (c.type === "objet_pose") return construireObjetPose(item, etat.catalogue_objets[item.type]);
  if (etat.boites[item.boite]?.lames) {
    const lame = construireLame(item, 3);
    lame.rotation.y = -Math.PI / 2;
    return lame;
  }
  return CryoTableauBoite.estFalcon(item)
    ? construireFalconDebout(item, /15\s*ml/i.test(item.type_tube)) : construireTube(item, 1, false);
}

const elementTransit = (c) => (c.type === "tube" ? etat.tubes : c.type === "boite" ? etat.boites : etat.objets_poses)?.[c.id];

/* Images des objets de l'étagère. Le moteur de vignettes est préparé pendant un temps mort (preparerTransit) :
 * sans cela, le premier dépôt attendait une à deux secondes qu'il démarre et compile ses matières. */
let vignettes = null;
const imagesTransit = new Map();
let transitPret = false;
function preparerTransit() {
  if (transitPret || window.memoireComptee?.()) return;   // le téléphone n'a pas d'étagère
  transitPret = true;
  (window.requestIdleCallback || ((f) => setTimeout(f, 400)))(() => import("./3d/vignettes.js").then((module) => {
    const tube = sansCibles(() => construireTube({ nom: "", type_tube: "Cryotube 2 mL", couleur_vue: "#2563eb" }, 1, false));
    module.rendreTransit(tube, modeEconomie);
    vignettes = module;
    afficherTransit();
  }).catch(() => {}), { timeout: 2500 });
}
let etagereToile, etagereVue = null, etagereImage = null;
/** L'objet 3D d'une chose en attente, gardé tant qu'elle ne change pas. */
function modeleTransit(c, item) {
  const tubes = c.type === "boite" ? Object.values(etat.tubes).filter((t) => t.boite === c.id).map((t) => [t.position, t.couleur_vue, t.statut]) : 0;
  const signature = JSON.stringify([modeEconomie, item, tubes]), cle = `${c.type}:${c.id}`;
  const connu = imagesTransit.get(cle);
  if (connu?.signature === signature) return connu;
  if (!vignettes) return null;
  try {
    const objet = sansCibles(() => objetTransit(c, item));
    const modele = { signature, objet, mesure: vignettes.mesurerEtagere(objet) };
    libererTransit(connu);
    imagesTransit.set(cle, modele);
    return modele;
  } catch { return null; }
}
/** Petite image pour la liste « +n » de ce qui ne tient pas sur la tablette. */
function imageTransit(c, item) {
  const modele = modeleTransit(c, item);
  if (!modele) return null;
  try { return modele.src ||= vignettes.rendreTransit(sansCibles(() => objetTransit(c, item)), modeEconomie).src; }
  catch { return null; }
}
function libererTransit(modele) {
  if (!modele) return;
  const scene = new THREE.Scene();
  scene.add(modele.objet);
  vider(scene);
}
function oublierTransit(cle) {
  enTransit.delete(cle);
  libererTransit(imagesTransit.get(cle));
  imagesTransit.delete(cle);
}
/** Tablette et objets rendus ensemble ; les boutons (étiquette, prise, ×) se posent sur leur objet. */
function dessinerEtagere() {
  if (!etagereVue || !vignettes) return;
  const { toile, total, poses, texte } = etagereVue;
  const presents = poses.filter((p) => p.modele && p.c !== transitPorte && p.c !== enVol);
  try {
    // Inchangée depuis le dernier dessin : on garde l'image (cette fonction suit chaque navigation).
    const depot = etagere.classList.contains("active") ? "etagere" : corbeille3d.classList.contains("active") ? "dasri"
      : corbeille3d.classList.contains("depot") ? "attente" : "";
    const cle = [total, modeEconomie, window.devicePixelRatio, collecteur.ouvert, depot, texte, JSON.stringify(window.CryoPalettes?.fond3d?.()), ...presents.flatMap((p) => [p.modele, p.x])];
    const pareille = etagereImage?.cle.length === cle.length && cle.every((v, i) => v === etagereImage.cle[i]);
    const vue = pareille ? etagereImage.vue
      : vignettes.rendreEtagere(toile, total, presents.map((p) => ({ ...p.modele, x: p.x })), modeEconomie, { ouvert: collecteur.ouvert, depot, texte });
    etagereImage = { cle, vue };
    // Une seule fois : réécrire la classe réveillerait l'observateur du DASRI, qui redessine, sans fin.
    if (!etagere.classList.contains("dessinee")) etagere.classList.add("dessinee");
    corbeille3d.querySelectorAll("img").forEach((i) => i.remove());   // le dessin de secours a fini son office
    toile.style.cssText = `width:${vue.largeur}px;height:${vue.hauteur}px`;
    presents.forEach((p, i) => {
      const r = vue.places[i], l = Math.max(84, r.l), haut = vue.hauteur - r.y;
      p.zone.style.cssText = `left:${Math.round(r.x + r.l / 2 - l / 2)}px;width:${Math.round(l)}px;height:${Math.round(haut)}px`;
    });
  } catch { /* sans WebGL : les étiquettes restent utilisables */ }
}

/** Dessine l'étagère. Elle s'élargit avec ce qu'elle porte ; le surplus va dans le petit menu « +n »,
 * d'où il se glisse de la même façon. */
function afficherTransit() {
  if (transitPorte) return;   // on porte un de ses objets : elle se redessine au lâcher
  const plateau = etagere.querySelector(".plateau-transit");
  const toile = etagereToile ||= h("canvas", { class:"etagere-toile", "aria-hidden":"true" });
  const suite = etagere.querySelector("details");
  const liste = suite.querySelector(".transit-liste");
  const enPlace = [], surplus = [], poses = [];
  const largeurMax = Math.max(150, Math.min(modeEconomie ? 420 : 640, (etagere.parentElement?.clientWidth || 700) * 0.52));
  let largeur = 28;
  for (const [cle, c] of enTransit) {
    const item = elementTransit(c);
    if (!item || item.statut === "corbeille") { oublierTransit(cle); if (aPoser === c) aPoser = null; continue; }
    if (c.depose) continue;
    const nom = item.contenu || item.nom || c.id;
    const modele = modeleTransit(c, item);
    // Une boîte s'étale, un tube reste mince : chacun reçoit la place qu'il occupe vraiment.
    const place = Math.max(88, modele ? modele.mesure.l * 74 + 18 : 0);
    const visible = !surplus.length && largeur + place <= largeurMax;
    if (visible) largeur += place;
    const image = visible ? null : imageTransit(c, item);
    const vue = image ? h("img", { alt:"", draggable:"false", src:image }) : null;
    const zone = h("div", {});
    if (visible) poses.push({ c, zone, modele, place });
    const bouton = h("button", { type:"button", class:"transit-objet", title:texteBrut(nom + " · " + (item.adresse || c.id)),
      onclick:() => message(traduire("Glissez-le jusqu'à sa nouvelle place.")) }, vue, h("span", {class:"etiquette-etagere"}, texteBrut(nom)));
    bouton.addEventListener("pointerdown", (e) => demarrerTransit(c, e, zone));
    zone.append(bouton, h("button", { type:"button", class:"transit-retirer", title:"Retirer de l’étagère", "aria-label":texteBrut(`${traduire("Retirer de l’étagère")} : ${nom}`), onclick:() => {
      oublierTransit(cle); if (aPoser === c) aPoser = null; actualiserDepot();
    } }, "×"));
    (visible ? enPlace : surplus).push(zone);
  }
  if (!enPlace.length) enPlace.push(h("button", {type:"button", class:"transit-vide", onclick:() => {
    if (ui.tube) mettreDeCote("tube",ui.tube);
    else if (ui.objetPose) mettreDeCote("objet_pose",ui.objetPose);
    else if (ui.boite) mettreDeCote("boite",ui.boite);
    else message("Glisse une boîte, un tube ou un objet sur le plateau.");
  } }, h("span", {}, "Déposer ici")));   // le même texte est peint sur la tablette (rendreEtagere)
  // Les places se partagent la tablette ; chacune connaît son centre, d'où l'on regarde l'objet.
  const total = Math.max(182, Math.round(largeur)), jeu = (total - largeur) / (poses.length || 1);
  let x = 14;
  for (const pose of poses) { pose.x = x + (pose.place + jeu) / 2; x += pose.place + jeu; }
  etagereVue = { toile, total, poses, texte: poses.length || surplus.length ? "" : traduire("Déposer ici") };
  dessinerEtagere();
  plateau.style.width = `${total}px`;
  plateau.replaceChildren(toile, ...enPlace);
  liste.replaceChildren(...surplus);
  suite.hidden = !surplus.length;
  if (suite.hidden) suite.open = false;
  suite.querySelector("summary").textContent = "+" + surplus.length;
  etagere.querySelector("small").hidden = true;
}

/** `envol` : seulement avec le bouton « Déplacer ». Déposé à la main, l'objet est déjà arrivé : il se pose sans animation. */
/** « Étage 2 · Rack 3 » ; un étage ouvert ne porte que son nom, une fois. */
const nomDuRack = (rack) => [...new Set([rack.d.a?.genre === "tiroirs" ? "" : rack.d.a?.etages?.find((e) => e.numero === rack.e.numero)?.nom || termeFourni(`${rack.d.a?.genre === "azote" ? "Canister" : "Étage"} ${rack.e.numero}`), termeFourni(rack.r.nom)])].filter(Boolean).join(" · ");

function mettreDeCote(type, id, envol = false) {
  const cle = type + ":" + id;
  const c = enTransit.get(cle) || { type, id };
  const nouveau = !enTransit.has(cle), depart = envol && nouveau && departEnvol(type, id);
  enTransit.set(cle, c);
  // Rien n'est « armé » : l'objet attend sur l'étagère qu'on le glisse vers sa destination.
  if ((type === "objet_pose" && ui.objetPose === id) || (type === "boite" && ui.boite === id)) {
    ui.tube = null;
    remonter();
  }
  infobulle.textContent = ""; bulle.hidden = true;   // l'objet n'est plus sous le pointeur
  if (depart) enVol = c;
  actualiserDepot();
  if (depart) envolerVersEtagere(c, depart);
  else if (nouveau) annoncerPose(c);
}
/** Sur l'étagère, on glisse ; une boîte peut aussi choisir sa place dans une liste. */
const annoncerPose = (c) => message(traduire("Posé sur l'étagère : glissez-le jusqu'à sa nouvelle place."), false,
  c.type === "boite" && etat.boites[c.id] ? ["Choisir dans une liste", () => deplacerParListe(etat.boites[c.id])] : null);
/** D'où part l'objet : là où on le voit dans la scène, sinon le bord de sa fiche. */
function departEnvol(type, id) {
  if (mouvementReduit() || modeEconomie) return null;
  const cadre = renderer.domElement.getBoundingClientRect();
  if (cadre.width < 60) return null;
  if (type === "tube") {
    const ligne = document.querySelector(`[data-tube="${CSS.escape(id)}"]`)?.getBoundingClientRect();
    if (ligne?.height) return { x: ligne.left + 60, y: ligne.top + ligne.height / 2, taille: 90 };
  }
  return { x: cadre.left + cadre.width / 2, y: cadre.top + cadre.height * 0.46, taille: Math.min(340, cadre.height * 0.5) };
}
/** L'objet s'élève, décrit un arc et se pose sur la tablette, qui le reçoit avec un petit rebond. */
function envolerVersEtagere(c, depart) {
  const item = elementTransit(c), src = item && imageTransit(c, item);
  const pose = etagereVue?.poses.find((p) => p.c === c);
  const fin = () => { if (enVol !== c) return; enVol = null; dessinerEtagere(); annoncerPose(c); };
  if (!src) return fin();
  const but = (pose?.zone || etagere).getBoundingClientRect(), arrivee = Math.max(70, Math.min(but.width, 150));
  const image = h("img", { class: "envol-etagere", alt: "", src, style: `width:${depart.taille}px` });
  document.body.append(image);
  const echelle = arrivee / depart.taille;
  const x = but.left + but.width / 2, y = but.top + but.height * 0.45;
  const etape = (px, py, s, r, opacity = 1) => ({ transform: `translate(${px}px,${py}px) translate(-50%,-50%) scale(${s}) rotate(${r}deg)`, opacity });
  pose?.zone.classList.add("en-vol");
  const vol = image.animate([
    { ...etape(depart.x, depart.y, 0.9, 0, 0), offset: 0 },
    { ...etape(depart.x, depart.y - 26, 1, -3), offset: 0.22, easing: "cubic-bezier(.5,0,.3,1)" },
    { ...etape((depart.x + x) / 2, Math.min(depart.y, y) - 40, (1 + echelle) / 2, 4), offset: 0.6, easing: "cubic-bezier(.4,0,.6,1)" },
    { ...etape(x, y, echelle, 0), offset: 1 },
  ], { duration: 950, fill: "both" });
  const clore = () => {
    image.remove();
    pose?.zone.classList.remove("en-vol");
    etagere.animate([{ transform: "none" }, { transform: "translateY(5px)" }, { transform: "translateY(-2px)" }, { transform: "none" }], { duration: 320, easing: "ease-out" });
    fin();
  };
  vol.finished.then(clore, clore);
}
function actualiserDepot() {
  afficherTransit();
  mettreEnEvidence();
  reveiller();
}
function destinationTransit(source,c) {
  if (source.type === "boite") return c.place && !c.niveau;
  if (source.type === "objet_pose") return c.type === "plateau_case";
  return c.type === "position" && !c.tube && boite3d && !ui.objetPose;
}
async function poserTransit(c, d) {
  let res;
  if (c.type === "tube") res = await deposerTube(c.id, boite3d.b.id, d.libre ? null : d.texte);
  else if (c.type === "boite") res = await deposerBoite(c.id, d.place);
  else res = await deposer3d({userData:{cible:c}}, {userData:{cible:d}});
  if (res?.applique) {
    enTransit.delete(c.type + ":" + c.id);
    if (aPoser === c) aPoser = null;
    actualiserDepot();
  }
}

/** Téléphone : revenir, savoir où l'on est, passer à la liste, recentrer. */
function boutonsTelephone() {
  const n = niveau(), app = etat.appareils.find((a) => a.id === ui.appareil);
  const rack = rackSorti && rackDe(rackSorti), tiroir = tiroirActuel && tiroirDe(tiroirActuel);
  const titre = n === "boite" ? [] : n === "objet" ? [texteBrut(etat.objets_poses[ui.objetPose].nom)]    // la boîte a son nom dans le panneau
    : n === "tiroir" && tiroir ? [traduire("Tiroir"), " ", terme(tiroir.t.libelle), tiroir.t.nom ? texteBrut(` · ${tiroir.t.nom}`) : null]
      : [texteBrut(n === "rack" && rack ? nomDuRack(rack) : app?.nom || "")];
  barre.replaceChildren(
    h("div", { class: "chemin" }, h("button", { onclick: remonter }, iconeInterface("‹"), traduire("Retour")), titre.length ? h("strong", {}, ...titre) : null),
    h("div", { class: "outils" },
      n === "objet" ? null : ModeTelephone.choixVue(),
      h("button", { onclick: () => { derniereVue = null; appliquerNiveau(true); }, title: "Recentrer la vue", "aria-label": "Recentrer la vue" },
        pictogramme("recentrer"))));
  bandeRevele.hidden = true;
}

function boutons() {
  canvas.setAttribute("aria-label", traduire("Vue 3D de l'inventaire. Au clavier : Echap remonte d'un niveau ; dans une boîte, les flèches choisissent une position. La vue 2D offre toutes les actions."));
  if (enTelephone()) return boutonsTelephone();
  etagere.setAttribute("aria-label", traduire("Étagère de déplacement"));
  etagere.querySelector("summary").setAttribute("title", traduire("Autres objets"));
  afficherTransit();
  const n = niveau();
  corbeille3d.title=traduire("Corbeille");
  corbeille3d.setAttribute("aria-label",traduire("Corbeille"));
  const chemin = [h("button", { onclick: () => aller(null), "aria-current": String(n === "salle") }, "Salle")];
  const app = ui.appareil && etat.appareils.find((a) => a.id === ui.appareil);
  if (app) chemin.push(h("button", { "aria-current": String(n === "appareil"), onclick: () => {
    if (n === "boite" || n === "objet") fermerFiche();
    tiroirsSortis.clear();
    rackSorti = null; tiroirActuel = null; dessiner();
  } }, texteBrut(app.nom)));
  if (app && n === "appareil") chemin.push(h("button", { class: "modifier-direct", title: texteBrut(`${traduire("Modifier")} ${app.nom}`), "aria-label": texteBrut(`${traduire("Modifier")} ${app.nom}`),
    onclick: () => editerAppareil(app) }, "✎", " Modifier ", texteBrut(app.nom)));
  const rack = (rackSorti && rackDe(rackSorti)) || (n === "tiroir" && tiroirDe(tiroirActuel));
  if (rack && app && nomDuRack(rack) && (n === "rack" || n === "tiroir" || n === "boite")) chemin.push(h("button", { "aria-current": String(n === "rack"), onclick: () => {
    if (n === "boite") fermerFiche();
    // Revenir au rack referme le tiroir qui était sorti.
    tiroirsSortis.clear();
    if (rack.r.cle !== rackSorti && !rack.r.fixe) rackSorti = rack.r.cle;
    tiroirActuel = null;
    dessiner();
  } }, texteBrut(nomDuRack(rack))));
  const tiroir = tiroirActuel && tiroirDe(tiroirActuel);
  if (n === "tiroir" && tiroir) chemin.push(h("button", { "aria-current": "true" },
    "Tiroir ", terme(tiroir.t.libelle), tiroir.t.nom ? texteBrut(` · ${tiroir.t.nom}`) : null));
  // Le nom de ce que l'on regarde se change sur place : rack, étagère tirée ou tiroir.
  const renommer = app && ["rack", "tiroir"].includes(n) && renommage(app, n === "tiroir" ? tiroir : rack);
  if (renommer && chemin.at(-1).getAttribute("aria-current") === "true")
    chemin.push(h("button", { "aria-current": "true", title: renommer[0], onclick: renommer[1] }, ...chemin.pop().childNodes, " ✎"));
  if (n === "boite") chemin.push(h("button", { "aria-current": "true" }, texteBrut(etat.boites[ui.boite].contenu)));
  if (n === "objet") chemin.push(h("button", { "aria-current": "true" }, texteBrut(etat.objets_poses[ui.objetPose].nom)));
  // Un seul menu ☰, rangé par rubriques, qui ne répète jamais un bouton visible dans la barre.
  // Les commandes que la barre masque quand la scène est étroite (« moyen » < 960 px,
  // « etroit » < 540 px) n'apparaissent dans le menu qu'à ces largeurs.
  const rentrer = rackDe(rackSorti)?.r.bac ? "Rentrer le tiroir" : rackDe(rackSorti)?.r.ouvert ? "Rentrer l'étage" : app?.genre === "azote" ? "Rentrer le portoir" : "Rentrer le rack";
  const vueDessusAction = () => { vueDessus = !vueDessus; vueCouvercle = false; appliquerNiveau(); boutons(); };
  const boite = n === "boite" && etat.boites[ui.boite];
  const rubriques = [
    [traduire("Cette boîte"), boite ? [
      [traduire("Exporter la boîte (CSV)"), () => window.exporter?.("csv", { boite: boite.id })],
      [traduire("Vue de dessus"), vueDessusAction, "moyen"],
      [traduire("Lire le couvercle"), basculerCouvercle, "moyen"],
    ] : []],
    [traduire("Rangement"), [
      ...(n === "rack" ? [[traduire(rentrer), rentrerRack, "moyen"]] : []),
      ...(n === "tiroir" ? [[traduire("Rentrer le tiroir"), rentrerTiroir, "moyen"]] : []),
    ]],
    [traduire("Appareil"), [
      ...(app ? [[traduire("Modifier cet appareil"), () => editerAppareil(app)],
        ...(appareils3d.get(app.id)?.facePorte ? [[traduire("Façade : photo, nom, écran…"), () => reglerFacade(app)]] : []),
        [traduire("Supprimer cet appareil"), () => supprimerAppareil(app)]] : []),
      [traduire("Appareils et frigos"), () => ouvrirConfiguration("appareils")],
    ]],
    [traduire("Imprimer"), app ? [
      [traduire("Affiche pour la porte (panne)"), () => imprimerConsigne(app)],
    ] : []],
    [traduire("Affichage"), [
      [traduire("Zoomer"), () => zoomer(0.8), "etroit"],
      [traduire("Dézoomer"), () => zoomer(1.25), "etroit"],
      [modeEconomie ? traduire("Quitter le mode économie") : traduire("Mode économie"), basculerEconomie, "etroit"],
    ]],
  ].filter(([, entrees]) => entrees.length);
  barre.replaceChildren(
    h("div", { class: "chemin", role: "navigation", "aria-label": "Où suis-je" }, chemin.flatMap((b, i) => (i ? [h("span", {}, "›"), b] : [b]))),
    h("div", { class: "outils" },
      n !== "salle" ? h("button", { onclick: remonter, title: "Echap" }, iconeInterface("‹"), traduire("Retour")) : null,
      n === "rack" ? h("button", { class: "option-large3d", onclick: rentrerRack }, traduire(rentrer)) : null,
      app && ["appareil", "rack"].includes(n) && etagesARacks(app).length ? h("button", { class: "ajouter-rack3d", title: aTiroirs(app) ? "Ajouter un tiroir" : "Ajouter un rack",
        onclick: () => ajouterPiece(app) }, "＋ ", h("span", {}, aTiroirs(app) ? "Tiroir" : app.genre === "azote" ? "Portoir" : "Rack")) : null,
      n === "appareil" && app ? h("button", { onclick: () => supprimerAppareil(app), title: "Supprimer cet appareil",
        "aria-label": "Supprimer cet appareil" }, pictogramme("corbeille")) : null,
      n === "rack" && rackDe(rackSorti)?.r.id ? h("button", { onclick: () => supprimerRackSorti(rackSorti), title: "Supprimer ce rack",
        "aria-label": "Supprimer ce rack" }, pictogramme("corbeille")) : null,
      n === "tiroir" ? h("button", { class: "option-large3d", onclick: rentrerTiroir }, traduire("Rentrer le tiroir")) : null,
      n === "boite" ? h("button", { class: "option-large3d", "aria-pressed": String(vueDessus), onclick: vueDessusAction }, traduire("Vue de dessus")) : null,
      n === "boite" ? h("button", { class: "option-large3d", "aria-pressed": String(vueCouvercle), title: "Cliquer sur le couvercle fait de même",
        onclick: basculerCouvercle }, traduire("Lire le couvercle")) : null,
      n === "boite" ? h("button", { onclick: imprimerBoite3d, title: "Imprimer le plan de la boîte (A4)",
        "aria-label": "Imprimer le plan de la boîte" }, pictogramme("imprimer")) : null,
      n === "boite" ? h("button", { onclick: exporterBoite3d, title: "Exporter la boîte et ses tubes (Excel)",
        "aria-label": "Exporter la boîte" }, pictogramme("exporter")) : null,
      n !== "salle" ? h("span", { class: "separateur", "aria-hidden": "true" }) : null,
      h("button", { onclick: () => { derniereVue = null; appliquerNiveau(true); }, title: "Recentrer la vue", "aria-label": "Recentrer la vue" }, pictogramme("recentrer")),
      h("button", { class: "icone-secondaire3d", onclick: () => zoomer(0.8), "aria-label": "Zoomer", title: "Zoomer" }, pictogramme("plus")),
      h("button", { class: "icone-secondaire3d", onclick: () => zoomer(1.25), "aria-label": "Dézoomer", title: "Dézoomer" }, pictogramme("moins")),
      h("button", { class: "icone-secondaire3d", "aria-pressed": String(modeEconomie), title: traduire(TEXTE_ECONOMIE),
        "aria-label": "Mode économie", onclick: basculerEconomie }, pictogramme("economie")),
      h("button", { "data-action": "visite", "aria-label": "Visite guidée", title: "Visite guidée",
        onclick: () => window.demarrerVisite?.() }, pictogramme("aide")),
      h("details", { class: "menu-outils3d" },
        h("summary", { title: traduire("Plus d'options"), "aria-label": traduire("Plus d'options") }, pictogramme("menu")),
        h("div", { class: "menu-outils3d-contenu", role: "menu" }, rubriques.map(([titre, entrees]) =>
          h("div", { class: "menu-outils3d-rubrique" + (entrees.every(([, , l]) => l) ? ` seulement-${entrees.every(([, , l]) => l === "etroit") ? "etroit" : "moyen"}` : "") },
            h("div", { class: "menu-outils3d-titre", role: "presentation" }, titre),
            entrees.map(([libelle, action, largeur]) => h("button", { role: "menuitem",
              class: largeur ? `seulement-${largeur}` : null,
              onclick: (e) => { e.currentTarget.closest("details").open = false; action(); } }, libelle))))))));
  const montree = ui.revele && etat.boites[ui.revele.boite];
  bandeRevele.hidden = !montree || n === "boite";
  if (montree) bandeRevele.replaceChildren(
    h("div", {}, h("strong", {}, texteBrut(etat.tubes[ui.revele.tube]?.nom || montree.contenu)),
      h("span", { class: "adresse" }, texteBrut(etat.tubes[ui.revele.tube]?.adresse || montree.adresse))),
    h("button", { type: "button", onclick: () => revenirAuxResultats() }, "← Résultats"),
    h("button", { type: "button", class: "principal", onclick: () => ouvrirBoite(montree.id, ui.revele?.tube) }, "Ouvrir la boîte"));
}

// --- Point d'entrée ------------------------------------------------------------------------------

function creer() {
  canvas = h("canvas", { class: "scene", tabindex: "0",
    "aria-label": "Vue 3D de l'inventaire. Au clavier : Echap remonte d'un niveau ; dans une boîte, les flèches choisissent une position. La vue 2D offre toutes les actions." });
  barre = h("div", { class: "barre3d" });
  infobulle = h("div", { class: "infobulle", role: "status" });
  bandeRevele = h("div", { class: "revele3d", role: "status", hidden: true });
  bulle = h("div", { class: "bulle3d", hidden: true, "aria-hidden": "true" });
  corbeille3d = h("button",{class:"corbeille3d",type:"button","aria-label":"Corbeille",
    onclick:()=>document.getElementById("corbeille")?.click()},visuelDasri(),visuelDasri(true));
  etagere = h("div", {class:"transit3d", "aria-label":"Étagère de déplacement", role:"group"},
    h("small", {hidden:true}), h("div", {class:"plateau-transit"}),
    h("details", {hidden:true}, h("summary", { title:"Autres objets" }), h("div", {class:"transit-liste"})));
  const cadre = h("div", { class: "cadre3d" }, canvas, bulle, etagere, corbeille3d, bandeRevele);
  conteneur = h("div", { class: "bloc vue3d" }, barre, cadre, infobulle);
  try {
    renderer = creerRendu({ canvas, powerPreference: modeEconomie ? "low-power" : "default" });
  } catch {
    renderer = null;
    conteneur.replaceChildren(h("p", {}, "La 3D n'est pas disponible dans ce navigateur (WebGL désactivé). Utilisez la vue 2D : elle offre les mêmes actions."));
    return;
  }
  installerCollecteur(corbeille3d);
  new ResizeObserver(() => { if (etagere.isConnected && etat) afficherTransit(); }).observe(cadre);
  renderer.shadowMap.enabled = !modeEconomie;
  renderer.shadowMap.autoUpdate = false;   // voir ombresAFaire
  environnement = creerEnvironnement(renderer);
  camera = new THREE.PerspectiveCamera(38, 1.6, 0.05, 400);
  sceneSalle = new THREE.Scene();
  sceneBoite = new THREE.Scene();
  sceneCourante = sceneSalle;
  scenesVues.add(sceneSalle).add(sceneBoite);
  // Si le navigateur retire la 3D (mémoire graphique, mise en veille, pilote), on le dit au lieu
  // de laisser un écran vide, et on reconstruit tout dès qu'il la rend.
  const coupure = h("div", { class: "coupure3d", role: "status", hidden: true },
    "La 3D a été interrompue par le navigateur. Elle se relance…");
  cadre.append(coupure);
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    coupure.hidden = false;
  });
  canvas.addEventListener("webglcontextrestored", () => {
    coupure.hidden = true;
    oublierEtiquettes();
    environnement = creerEnvironnement(renderer);
    etatConstruit = null;
    boite3d = null;
    boiteConstruite = null;
    objet3d = null;
    derniereVue = null;
    if (canvas.isConnected) afficher();
  });
  brancher();
}

/** Affiche la 3D selon l'état de l'interface ; renvoie l'élément à placer dans la page. */
function afficher() {
  if (!conteneur) creer();
  if (!renderer) return conteneur;
  preparerTransit();
  // La salle telle qu'on la voyait au moment du clic : c'est de là que la boîte part.
  const suivre = !mouvementReduit() && !modeEconomie && !document.hidden && canvas.isConnected && !ui.deplacement;
  const montree = { boite: `${ui.boite} ${ui.falcon || ""}`, objet: ui.objetPose }[niveau()] || "salle", changee = montree !== vueMontree;
  const rackAvant = rackSorti, memeBoite = ui.boite && boite3d?.b.id === ui.boite;
  if (changee && suivre && derniereTaille && !trajetBoite) garderVue();
  else if (changee) oublierVue();
  vueMontree = montree;
  if (enTelephone() && ui.appareil && !appareils3d.has(ui.appareil)) etatConstruit = null;
  const neuf = etatConstruit !== etat;
  // La salle est invisible dans la boîte. La reconstruire au retour, une seule fois.
  if (neuf && (!etatConstruit || niveau() !== "boite" || !boite3d || boite3d.b.id !== ui.boite)) {
    const avant = etatConstruit && releverPlaces();
    construireSalle();
    verifierLevee();
    glisserDepuis(avant);
    prolongerRendu();
    if (rackSorti && !rackDe(rackSorti)) rackSorti = null;
  }
  if (ui.appareil && !appareils3d.has(ui.appareil)) ui.appareil = null;
  if (!ui.appareil && !ui.boite) { tiroirsSortis.clear(); tiroirActuel = null; }      // rouvert, l'appareil est rangé
  if (rackSorti && rackDe(rackSorti)?.d.id !== ui.appareil) { rackSorti = null; tiroirsSortis.clear(); }
  if (tiroirActuel) {
    const selection = tiroirDe(tiroirActuel);
    if (!selection || selection.d.id !== ui.appareil ||
        (!selection.r.ouvert && !selection.r.fixe && selection.r.cle !== rackSorti)) tiroirActuel = null;
  }

  // Une boîte choisie ailleurs (recherche, 2D) : on tire son rack, pour y revenir avec Echap.
  if (ui.boite && etat.boites[ui.boite]) {
    const place = trouverPlace(ui.boite);
    if (place?.rack && place.d.id === ui.appareil) rackSorti = place.rack;
  }
  const n = niveau();
  let partir = null, reprise = null;
  if (trajetBoite && (n === "boite" ? trajetBoite.sens < 0 || ui.boite !== trajetBoite.id : trajetBoite.sens > 0 || n === "objet")) {
    if (n !== "boite" || ui.boite === trajetBoite.id) reprise = trajetBoite;   // demi-tour en plein vol : on repart d'où elle est
    finirTrajet();
  }
  const volet = document.getElementById("fiche");
  if (volet?.hidden && !trajetBoite) volet.style.animation = "";
  if (n === "boite") {
    const b = etat.boites[ui.boite];
    if (suivre && !boite3d && sceneCourante === sceneSalle && boiteDevant(boiteRangee(b.id), camera)) partir = camera.clone();
    const parent = etat.tubes[ui.falcon];
    if (!parent || parent.id !== ui.tube || parent.boite !== b.id ||
        !CryoTableauBoite.estFalcon(parent) || !CryoTableauBoite.microtubes(parent).length) ui.falcon = null;
    if (!boite3d || boite3d.b.id !== b.id || boiteConstruite !== signatureBoite(b)) {
      const nouvelle = !boite3d || boite3d.b.id !== b.id;
      const changement = nouvelle || boite3d.parent !== ui.falcon;
      finirTrajet();
      const tubesAvant = changement ? null : releverTubes();
      construireBoiteOuverte(b);
      reprendreTubePorte();
      glisserTubes(tubesAvant);
      prolongerRendu();
      if (changement) {
        if (nouvelle) valeurs.set(`couvercle:${b.id}`, { v: 0, but: 0 });
        // Un Falcon de microtubes s'ouvre de lui-même : bouchon dévissé, tubes en suspension.
        if (boite3d.falconContenant || boite3d.animerFalcon) {
          valeurs.set(`falcon:${b.id}`, { v: 0, de: 0, but: 0, t: 1, duree: DUREE });
          viser(`falcon:${b.id}`, 1, DUREE_FALCON);
        }
        curseur = null;
        vueCouvercle = false;
        derniereVue = null;
      }
    }
    if (partir && boite3d.charniere && !boite3d.falconContenant && !boite3d.animerFalcon) lancerTrajet(1, partir, reprise);
    else { partir = null; if (!trajetBoite) viser(`couvercle:${b.id}`, 1); }
    if (ui.tube) curseur = etat.tubes[ui.tube]?.position || curseur;
  } else if (boite3d) {
    if (suivre && n !== "objet" && sceneCourante === sceneBoite && boite3d.charniere && !boite3d.falconContenant && !boite3d.animerFalcon
      && !enTransit.has(`boite:${boite3d.b.id}`) && etat.boites[boite3d.b.id]?.appareil === (ui.appareil || etat.boites[boite3d.b.id]?.appareil)
      && boiteRangee(boite3d.b.id)) { partir = camera; lancerTrajet(-1, camera, reprise); }
    ui.falcon = null;
    boite3d.texturePlan?.dispose();
    boite3d = null;
    boiteConstruite = null;
    infobulle.textContent = ""; bulle.hidden = true;      // la case survolée n'est plus là
    if (partir) ciblesBoite = [];      // la mémoire est rendue une fois la boîte rangée
    else viderBoite();
  }
  if (n === "objet") {
    const o = etat.objets_poses[ui.objetPose];
    if (!objet3d || objet3d.id !== o.id || objet3d.signature !== signatureObjet(o)) {
      const nouveau = objet3d?.id !== o.id;
      construireObjetSeul(o);
      prolongerRendu();
      if (nouveau) derniereVue = null;
    }
  } else if (objet3d) {
    objet3d = null;
    if (n !== "boite") viderBoite();
  }

  appliquerNiveau();
  if (partir) terminerVoyage();
  if (changee && fonduVue) {
    fonduVue.actif = !partir || rackAvant !== rackSorti;
    // Fondu : la caméra est déjà arrivée, à un pas près. La faire voyager d'une scène à l'autre n'a pas de sens.
    if (!partir && !memeBoite) { terminerVoyage(); orbite.distance *= sceneCourante === sceneBoite ? 1.1 : 0.92; voyager(); }
  }
  mettreEnEvidence();
  boutons();
  appliquerValeurs();
  // Boîte refaite, couvercle à sa place : le tube suivant se prend tout de suite, sans attendre une image.
  if (n === "boite") sceneBoite.updateMatrixWorld(true);
  reveiller();
  return conteneur;
}

/** Boîte refaite pendant que l'on porte un tube (le précédent vient de s'enregistrer) : la main garde le sien. */
function reprendreTubePorte() {
  if (!porte3d || porte3d.objet) return;
  if (porte3d.entree.transit) { boite3d.groupe.add(porte3d.entree.corps); return; }
  const entree = boite3d.positions.find((p) => p.tube?.id === porte3d.entree.tube.id);
  if (entree?.corps) porte3d.entree = entree;
  else annulerPort();
}

/** Y09 : met en évidence en 3D le tube de la ligne choisie dans le mini-tableur (null : aucun). */
function surlignerTube(id) {
  if (tubeSurligne === id) return;
  tubeSurligne = id || null;
  if (niveau() === "boite") { mettreEnEvidence(); reveiller(); }
}

/** Plus de tube en attente : son fantôme quitte la case. */
function oublierPosition() {
  if (niveau() === "boite") { mettreEnEvidence(); reveiller(); }
}

/** Force la reconstruction de la salle (changement d'unité de température, de palette…). */
function invalider() { etatConstruit = boiteConstruite = objet3d = null; }

// --- Restauration depuis la corbeille : animation (point 15) ------------------------------------
// L'objet sort du collecteur DASRI, l'appareil s'ouvre, le rack sort, le tiroir s'ouvre, l'objet
// est posé à sa place, puis tout se referme. Un clic (ou Echap) saute l'animation ; avec
// « mouvement réduit » elle n'est pas jouée. L'inventaire est déjà restauré quand elle commence :
// elle ne fait que montrer où l'objet est revenu.

let restauration = null;

function pauseRestauration(ms) {
  return new Promise((fin) => {
    if (!restauration || restauration.saute) return fin();
    const id = setTimeout(fin, ms);
    restauration.attentes.push(() => { clearTimeout(id); fin(); });
  });
}

/** Point de la scène sous un point de l'écran (dx, dy en pixels depuis le haut du collecteur). */
function pointCollecteur(dx = 0, dy = 0, profondeur = null) {
  rendre();  // caméra à jour
  const r = canvas.getBoundingClientRect(), c = corbeille3d.getBoundingClientRect();
  const v = new THREE.Vector2(((c.left + c.width / 2 + dx - r.left) / r.width) * 2 - 1,
    -((c.top + c.height * 0.25 + dy - r.top) / r.height) * 2 + 1);
  const rayon = new THREE.Raycaster();
  rayon.setFromCamera(v, camera);
  return rayon.ray.at(profondeur ?? camera.position.distanceTo(orbite.cible) * 0.5, new THREE.Vector3());
}

/** Déplace `objet` de sa position vers but() (recalculé à chaque image : le tiroir peut encore glisser). */
function trajetRestauration(objet, but, duree, arc = 0, echelles = null, tourner = true) {
  const depart = objet.position.clone(), e0 = objet.scale.x;
  return new Promise((fin) => {
    const t0 = performance.now();
    function pas(t) {
      if (!restauration || restauration.saute || !objet.parent) return fin();
      const k = Math.min(1, (t - t0) / duree), l = lisser(k);
      objet.position.lerpVectors(depart, but(), l);
      objet.position.y += Math.sin(Math.PI * l) * arc;
      if (echelles) objet.scale.setScalar(e0 + (echelles() - e0) * l);
      if (tourner) objet.rotation.y += 0.04 * (1 - l);
      reveiller();
      if (k < 1) requestAnimationFrame(pas); else fin();
    }
    requestAnimationFrame(pas);
  });
}

function maillageBoite(id) {
  for (const d of appareils3d.values()) for (const e of d.etages) for (const r of e.racks)
    for (const t of r.tiroirs) for (const x of t.boites || []) if (x?.b?.id === id && x.mesh) return x.mesh;
  let trouve = null;  // repli : la cible cliquable porte l'identifiant de la boîte
  sceneSalle.traverse((o) => { if (!trouve && o.userData.cible?.type === "boite" && o.userData.cible.id === id) trouve = o; });
  return trouve;
}

function sauterRestauration() {
  const r = restauration;
  if (!r || r.saute) return;
  r.saute = true;
  r.attentes.splice(0).forEach((f) => f());
}

function finirRestauration(r) {
  if (restauration !== r) return;
  restauration = null;
  r.volant.removeFromParent();
  idBoiteEnVol = null;
  r.passer.remove();
  canvas.removeEventListener("pointerdown", sauterRestauration);
  document.removeEventListener("keydown", r.clavier, true);
  // Fin : tout est refermé, on revient à la salle.
  tiroirsSortis.clear(); rackSorti = null; tiroirActuel = null;
  aller(null);
  reveiller();
}

async function animerRestauration(type, id) {
  if (!renderer || !canvas?.isConnected || mouvementReduit() || !ui.en3d) return false;
  sauterRestauration();
  const idBoite = type === "tube" ? etat.tubes[id]?.boite : id;
  if (!idBoite || !etat.boites[idBoite]) return false;
  // Départ : la salle, tout fermé.
  ui.boite = null; ui.tube = null;
  tiroirsSortis.clear(); rackSorti = null; tiroirActuel = null;
  aller(null);
  const place = trouverPlace(idBoite);
  const reelle = maillageBoite(idBoite);
  if (!place || !reelle) return false;
  reelle.updateWorldMatrix(true, false);
  const echelleFinale = reelle.getWorldScale(new THREE.Vector3()).x;
  let volant;
  if (type === "tube") {
    const t = etat.tubes[id];
    volant = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.07, 0.62, 18), matiere(t?.couleur || css("--accent")));
  } else {
    volant = reelle.clone(true);
    volant.traverse((o) => { o.userData = {}; });
  }
  reelle.getWorldQuaternion(volant.quaternion);
  sceneSalle.add(volant);
  const passer = h("button", { class: "passer-restauration", type: "button", onclick: sauterRestauration },
    traduire("Passer l'animation"));
  canvas.parentElement.append(passer);
  const r = restauration = { saute: false, attentes: [], volant, reelle: type === "tube" ? null : reelle, passer,
    clavier: (e) => { if (e.key === "Escape") { e.stopPropagation(); sauterRestauration(); } } };
  volant.visible = true;  // la vraie boîte peut être cachée (appareil fermé) : pas sa copie
  if (r.reelle) { idBoiteEnVol = idBoite; mettreEnEvidence(); }
  canvas.addEventListener("pointerdown", sauterRestauration);
  document.addEventListener("keydown", r.clavier, true);
  try {
    await pauseRestauration(DUREE_CAMERA * 1000);
    // 1. L'objet sort du collecteur.
    // Elle monte au-dessus du bouton du collecteur (qui recouvre la scène) et grossit pour se voir de loin.
    const sortie = pointCollecteur();
    const haut = pointCollecteur(-90, -170);
    const taille = new THREE.Box3().setFromObject(reelle).getSize(new THREE.Vector3()).length() || 1;
    const visible = Math.max(echelleFinale, echelleFinale * camera.position.distanceTo(haut) * 0.09 / taille);
    volant.position.copy(sortie);
    volant.scale.setScalar(visible * 0.15);
    await trajetRestauration(volant, () => haut, 900, 0, () => visible);
    await pauseRestauration(350);
    volant.visible = false;  // elle attend « dans la main » pendant que l'appareil s'ouvre
    // 2. L'appareil s'ouvre.
    aller(place.d.id);
    await pauseRestauration(Math.max(DUREE_PORTE, DUREE_CAMERA) * 1000 + 200);
    // 3. Le rack sort.
    if (place.rack) { tirerRack(place.rack); await pauseRestauration(Math.max(DUREE_RACK, DUREE_CAMERA) * 1000 + 150); }
    // 4. Le tiroir s'ouvre.
    tirerTiroir(place.t.cle);
    await pauseRestauration(Math.max(DUREE_TIROIR, DUREE_CAMERA) * 1000 + 150);
    // 5. L'objet est posé à sa place.
    const cible = () => {
      const p = reelle.getWorldPosition(new THREE.Vector3());
      if (type === "tube") p.y += 0.45 * echelleFinale;
      return p;
    };
    // Elle repart du collecteur, dans le sens de sa place, et se pose.
    const reprise = pointCollecteur(-90, -170, camera.position.distanceTo(cible()) * 0.9);
    volant.position.copy(reprise);
    reelle.getWorldQuaternion(volant.quaternion);
    volant.scale.setScalar(echelleFinale * 1.15);
    volant.visible = true;
    await trajetRestauration(volant, cible, 1100, 0.6 * echelleFinale + 0.15, () => echelleFinale, false);
    if (r.reelle) { idBoiteEnVol = null; mettreEnEvidence(); }
    volant.visible = type === "tube" ? volant.visible : false;
    await pauseRestauration(650);
    // 6. Tout se referme.
    rentrerTiroir();
    await pauseRestauration(DUREE_TIROIR * 1000 + 100);
    if (place.rack) { rentrerRack(); await pauseRestauration(DUREE_RACK * 1000 + 100); }
  } finally {
    finirRestauration(r);
  }
  return true;
}

// Le dialogue d'ajout utilise les mêmes cibles que le déplacement dans la vue.
function apercuDepotObjet(x, y, type = null) {
  const r = canvas.getBoundingClientRect();
  const cible = type && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom ? viseEn(x, y, null, true) : null;
  const place = cible?.userData.cible?.type === "plateau_case" ? cible : null;
  if (objetExterne !== type || survol !== place) {
    objetExterne = type; survol = place; mettreEnEvidence(); reveiller();
  }
  if (cible?.userData.cible?.type === "objet_pose") {
    const o = etat.objets_poses[cible.userData.cible.id];
    if (o) return { appareil: o.appareil, plateau: o.plateau, colonne: o.colonne, rangee: o.rangee };
  }
  return place?.userData.cible || null;
}
/** Position à l'écran d'une case de plateau (pour l'envol d'un objet choisi dans la vitrine). */
function ecranCase(c) {
  const r = canvas?.getBoundingClientRect();
  if (!r?.width || !ui.en3d) return null;
  const meme = (x) => x?.type === "plateau_case" && x.appareil === c.appareil && x.plateau === c.plateau
    && x.colonne === c.colonne && x.rangee === c.rangee && (x.niveau || 0) === (c.niveau || 0);
  const cible = ciblesSalle.find((o) => meme(o.userData.cible));
  if (!cible) return { x: r.left + r.width / 2, y: r.top + r.height / 2, taille: 60 };
  cible.updateWorldMatrix(true, false);
  const centre = new THREE.Vector3().setFromMatrixPosition(cible.matrixWorld);
  const bord = centre.clone().add(new THREE.Vector3(PAS_PLACE, 0, 0).multiplyScalar(cible.matrixWorld.getMaxScaleOnAxis()));
  centre.project(camera); bord.project(camera);
  const px = (v) => ({ x: r.left + (v.x + 1) / 2 * r.width, y: r.top + (1 - v.y) / 2 * r.height });
  const a = px(centre), b = px(bord);
  return { ...a, taille: Math.max(24, Math.hypot(b.x - a.x, b.y - a.y) * 1.6) };
}
/**
 * Aperçu immédiat d'un objet posé que l'on modifie dans sa fiche (couleur du bouchon, du liquide,
 * remplissage) : l'objet change dans la vue 3D à chaque geste, sans rien enregistrer.
 */
function apercuObjetPose(id, champs = {}) {
  const o = etat?.objets_poses?.[id];
  if (!o || !sceneSalle) return;
  // Objet ouvert seul : on le refait avec les valeurs en cours de saisie.
  if (niveau() === "objet" && objet3d?.id === id) {
    construireObjetSeul(o, champs);
    objet3d.signature = null;
    prolongerRendu(400);
    return;
  }
  let racine = null;
  sceneSalle.traverse((x) => {
    if (!racine && x.userData.cible?.type === "objet_pose" && x.userData.cible.id === id) racine = x.parent;
  });
  const ancien = racine?.children.find((x) => !x.userData.cible && x.isGroup);
  if (!ancien) return;
  const neuf = construireObjetPose({ ...o, champs: { ...(o.champs || {}), ...champs } }, etat.catalogue_objets?.[o.type]);
  const contenu = neuf.children.find((x) => !x.userData.cible && x.isGroup);
  if (!contenu) return;
  // Les formes sont partagées entre objets identiques : on remplace sans rien libérer.
  racine.remove(ancien);
  racine.add(contenu);
  prolongerRendu(400);
}
window.Vue3D = { reveler, economie: () => modeEconomie, teintePortoir, enAttente, mettreDeCote: (type, id) => mettreDeCote(type, id, true),
                 reposer: (type, id) => { if (enTransit.has(`${type}:${id}`)) { oublierTransit(`${type}:${id}`); actualiserDepot(); } }, afficher, fermerFalcon, visuelDasri, invalider, animerRestauration,
                 sauterRestauration, surlignerTube, oublierPosition, apercuDepotObjet, ecranCase, apercuObjetPose };
// Le module se charge après app.js : redessiner si la 3D était demandée. La batterie d'abord : passer en
// mode économie après coup ferait construire la scène trois fois.
Promise.race([suivreBatterie(), new Promise((r) => setTimeout(r, 60))]).then(() => { if (etat && ui.en3d) dessiner(); });
