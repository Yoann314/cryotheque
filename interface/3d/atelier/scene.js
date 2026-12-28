/* L'atelier en 3D : un appareil monté en pièces que l'on saisit, une caméra qui le cadre, et le mouvement.
 *
 * À chaque changement l'appareil est reconstruit en entier (quelques millisecondes). Ce qui existait déjà
 * repart de l'endroit où on le voyait et glisse jusqu'à sa nouvelle place ; ce qui arrive entre par
 * l'avant (ou par le dessus), ce qui part se referme sur place.
 *
 * Repère commun à tous les appareils : x = 0 au milieu, y = 0 au sol, z = 0 au bord avant de l'intérieur. */
import * as THREE from "../../lib/three.module.min.js";
import { ECART_ETAGE, ECART_RACK, LARGEUR_RACK, PLATEAU, UNITE_CM } from "../dimensions.js";
import { creerEnvironnement, creerRendu, eclairer, porterOmbre } from "../lumiere.js";
import { construireAppareil } from "../objets/appareil.js";
import { garnir } from "../objets/garniture.js";
import { decrireAppareil } from "../objets/plan-appareil.js";
import { contact, matieres, sansCibles, scenesVues, traits } from "../outils.js";
import { cotes, enCm, etirer, famille, hauteurMini, numerosFacade, parDessus, planLocal, reglerHauteur } from "./modele.js";

const V = THREE.Vector3, { clamp, lerp } = THREE.MathUtils;
const adoucir = (t) => 1 - (1 - t) ** 3;
const poser = (t) => 1 + 2.1 * (t - 1) ** 3 + 1.1 * (t - 1) ** 2;      // dépasse à peine, puis se cale
const vers = (dt, vitesse) => 1 - Math.exp(-dt * vitesse);
export const mouvementReduit = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Angle de départ de chaque sorte d'appareil : [lacet, tangage]. */
const ANGLES = { coffre: [0.32, 0.82], azote: [0.3, 0.95], meuble: [-0.3, 0.13] };
export const angleDe = (m) => ANGLES[famille(m)] || [-0.34, 0.13];

// --- Théâtre : un seul moteur de rendu, plusieurs appareils ------------------------------------------------

/** Le moteur dessine chaque vue dans son rectangle de la toile. Lève une erreur si WebGL est indisponible. */
export class Theatre {
  constructor(toile) {
    this.toile = toile;
    this.rendu = creerRendu({ canvas: toile, alpha: true, preserveDrawingBuffer: true });
    this.rendu.setClearColor(0x000000, 0);
    this.rendu.setScissorTest(true);
    this.environnement = creerEnvironnement(this.rendu);
    this.economie = false;
    this.l = this.h = 1;
  }
  ajuster(l, h, economie) {
    this.economie = economie;
    this.rendu.shadowMap.enabled = !economie;
    const ratio = Math.min(economie ? 1 : 2, window.devicePixelRatio || 1);
    if (l === this.l && h === this.h && this.rendu.getPixelRatio() === ratio) return false;
    [this.l, this.h] = [l, h];
    this.rendu.setPixelRatio(ratio);
    this.rendu.setSize(l, h, false);
    return true;
  }
  effacer({ x, y, l, h } = { x: 0, y: 0, l: this.l, h: this.h }) {
    this.rendu.setScissor(x, this.h - y - h, l, h);
    this.rendu.clear();
  }
  /** `dessus` : par-dessus ce qui est déjà dessiné là, sans l'effacer ; `dans` : rectangle où l'image se coupe. */
  dessiner(vue, { x, y, l, h }, dessus = false, dans = { x, y, l, h }) {
    if (l < 2 || h < 2) return;
    this.rendu.setViewport(x, this.h - y - h, l, h);
    this.rendu.setScissor(dans.x, this.h - dans.y - dans.h, dans.l, dans.h);
    this.rendu.autoClearColor = !dessus;
    this.rendu.render(vue.scene, vue.camera);
    this.rendu.autoClearColor = true;
  }
  fermer() { this.ajuster(2, 2, true); this.effacer(); }
}

// --- Montage : l'appareil construit et ses pièces ------------------------------------------------------------

const catalogue = () => (typeof etat !== "undefined" && etat?.catalogue_objets) || {};

/** Parois avant d'un coffre : on voit au travers. */
function devoiler(groupe) {
  const clones = new Map();
  groupe.traverse((o) => {
    if (!o.isMesh || !o.userData.facade) return;
    if (!clones.has(o.material)) {
      const clair = o.material.clone();
      Object.assign(clair, { transparent: true, opacity: 0.14, depthWrite: false });
      clones.set(o.material, clair);
    }
    o.material = clones.get(o.material);
    o.castShadow = false;
    o.renderOrder = 3;
  });
}

/** Bas et haut de chaque niveau dans la fiche `d`, du bas vers le haut. */
function bornes(m, d) {
  const k = d.k;
  if (famille(m) === "facade") return numerosFacade(m).map((numeros) => {
    const e = d.etages[0], racks = numeros.map((q) => e.racks.find((r) => r.cle.endsWith(`:T${q}`))).filter(Boolean);
    const y0 = e.y + ((racks[0].y || 0) + racks[0].tiroirs[0].y) * k;
    return { racks, y0, y1: y0 + racks[0].hauteur * k };
  });
  // Un étage va jusqu'au dessous du suivant ; le dernier s'arrête sous le plafond.
  return d.etages.map((e, i) => ({ y0: e.y, y1: d.etages[i + 1] ? d.etages[i + 1].y - PLATEAU * k : e.y + e.hauteur * k }));
}
/** Milieu de chaque niveau, au-dessus du sol, sans rien construire. */
export function milieux(m, contenu = null) {
  const d = decrireAppareil(planLocal(m, contenu));
  return bornes(m, d).map(({ y0, y1 }) => (y0 + y1) / 2 + 0.36 + d.rehausse);
}

// Cotes saisies au clavier, en centimètres

const RANGS = { largeur: 0, hauteur: 1, profondeur: 2 };
/** Largeur, hauteur et profondeur que demande le contenu, en cm. */
function naturelles(m) {
  const d = decrireAppareil(planLocal({ ...m, dimensions: [null, null, null] }));
  return { d, cm: [d.largeur, d.hauteur, d.profondeur].map((v) => Math.round(v * UNITE_CM)) };
}
/** Oublie une cote saisie devenue plus petite que le contenu : on ne rapetisse pas les boîtes. */
export function desserrer(m) {
  if (!m.voulu?.some(Boolean)) return;
  const { cm } = naturelles(m);
  m.voulu.forEach((v, i) => { if (v && v < cm[i]) { m.voulu[i] = null; if (m.dimensions[i] === v) m.dimensions[i] = null; } });
}
/** Donne à l'appareil la cote voulue : autant de places qu'il en tient, puis la mesure exacte.
 *  En hauteur, les clayettes s'écartent ou se resserrent ; sans clayette, on compte les étages. */
export function reglerCote(m, axe, voulu) {
  const i = RANGS[axe];
  if (axe === "hauteur" && m.niveaux.some((n) => n.genre === "tablette")) {
    const mobiles = m.niveaux.filter((n) => n.genre === "tablette");
    for (let tour = 0; tour < 4; tour++) {
      const { d, cm } = naturelles(m), ecart = voulu - cm[1], limites = bornes(m, d);
      if (Math.abs(ecart) < 1) break;
      for (const n of mobiles) {
        const j = m.niveaux.indexOf(n), { y0, y1 } = limites[j];
        const libre = enCm((y1 - y0) / d.k - (limites[j + 1] ? ECART_ETAGE : 0));
        reglerHauteur(m, n.id, Math.round(clamp(libre + ecart / mobiles.length, enCm(hauteurMini(m, j, 0)), 120)));
      }
    }
    return true;
  }
  const { min, max } = cotes(m)[axe], avant = structuredClone(m);
  let choix = null;
  for (let n = min; n <= max; n++) {
    const essai = structuredClone(avant);
    etirer(essai, axe, n);
    if (choix && naturelles(essai).cm[i] > voulu) break;
    choix = essai;
  }
  Object.assign(m, choix);
  if (axe !== "hauteur" && voulu >= naturelles(m).cm[i]) {
    m.voulu ||= [null, null, null];
    m.voulu[i] = m.dimensions[i] = voulu;
  }
  return true;
}

/** Construit l'appareil du modèle et relie chaque pièce du modèle à ses objets 3D. */
export function monter(m, contenu = null) {
  const d = decrireAppareil(planLocal(m, contenu));
  d.piecesSeparees = d.sobre = true;
  const groupe = sansCibles(() => construireAppareil(d)), f = famille(m), k = d.k;
  groupe.traverse((o) => { if (o.userData.enseigne) o.visible = false; });
  groupe.position.set(-d.largeur / 2, 0.36 + d.rehausse, 0);
  const marques = new Map(), pieces = new Map(), places = [];
  for (const o of groupe.children) if (o.userData.etage) marques.set(o.userData.etage, [...(marques.get(o.userData.etage) || []), o]);
  const boite = (x0, x1, y0, y1, z0, z1) => new THREE.Box3(new V(x0, y0, z0), new V(x1, y1, z1)).translate(groupe.position);
  const ajouter = (id, infos) => pieces.set(id, { id, dec: new V(), depart: new V(), ...infos,
    monde: infos.ancre.add(groupe.position), objets: infos.objets.filter(Boolean).map((o) => {
      const taille = new THREE.Box3().setFromObject(o).getSize(new V());
      return { o, base: o.position.clone(), echelle: o.scale.clone(), large: o.userData.etage && taille.x > d.largeur * 0.6 };
    }) });
  const limites = f === "azote" ? [] : bornes(m, d), rangs = new Map();
  m.niveaux.forEach((n, i) => {
    if (f === "facade") {
      const { racks, y0, y1 } = limites[i];
      for (const r of racks) rangs.set(r, n.id);
      ajouter(n.id, { niveau: n, y0, y1, objets: racks.map((r) => r.groupe), ancre: new V(d.largeur / 2, y0, 0),
        boite: boite(0, d.largeur, y0, y1, -d.profondeur, 0.03) });
      return;
    }
    const e = d.etages[i], y0 = e.y;
    for (const r of e.racks) rangs.set(r, n.id);
    if (f === "azote") {
      const R = e.rayonCanister, haut = Math.max(1, ...e.racks.map((r) => r.hauteur || 1));
      ajouter(n.id, { niveau: n, y0, y1: y0 + haut, rayon: R, objets: [e.canister, ...(n.places === 1 ? e.racks.map((r) => r.groupe) : [])],
        ancre: new V(e.centreX, y0, e.centreZ), boite: boite(e.centreX - R, e.centreX + R, y0, y0 + haut, e.centreZ - R, e.centreZ + R) });
      if (n.places > 1) for (const q of n.racks) {
        const r = e.racks.find((x) => x.cle === `${d.id}:${e.numero}:${q.position - 1}`);
        if (r) ajouter(q.id, { niveau: n, rack: q, y0, y1: y0 + r.hauteur, objets: [r.groupe], ancre: r.groupe.position.clone(),
          boite: boite(r.x, r.x + r.largeur, y0, y0 + r.hauteur, r.z - r.profondeur, r.z) });
      }
      return;
    }
    const { y1 } = limites[i], recul = e.recul || 0;
    const solidaires = n.racks ? (e.vides || []).map((v) => v.groupe) : e.racks.map((r) => r.groupe);
    ajouter(n.id, { niveau: n, y0, y1, hauteur: (y1 - y0) / k - (limites[i + 1] ? ECART_ETAGE : 0),
      mini: hauteurMini(m, i, Math.max(0, ...e.racks.map((r) => r.hauteur || 0))), objets: [...(marques.get(e.numero) || []), ...solidaires],
      ancre: new V(d.largeur / 2, y0, 0),
      boite: n.racks ? boite(-0.1, d.largeur + 0.1, y0 - (PLATEAU + 0.2) * k, y0 + 0.03, -d.profondeur, 0.16)
        : boite(0, d.largeur, y0 - (PLATEAU + 0.07) * k, y1, -d.profondeur, 0.08 - recul) });
    if (!n.racks) return;
    const vides = new Map((e.vides || []).map((v) => [v.position, v])), z = -(e.recul ?? d.recul ?? 0);
    const longueur = n.places * (LARGEUR_RACK + ECART_RACK) - ECART_RACK, gauche = (d.largeur - longueur * k) / 2;
    for (let p = 1; p <= n.places; p++) {
      const x = gauche + (p - 1) * (LARGEUR_RACK + ECART_RACK) * k, q = n.racks.find((r) => r.position === p);
      const r = q && e.racks.find((o) => o.cle === `${d.id}:${e.numero}:${p - 1}`);
      const volume = boite(x, x + LARGEUR_RACK * k, y0, y0 + (r?.hauteur || e.hauteur) * k, z - (r?.profondeur || d.profondeur) * k, z + 0.02);
      places.push({ niveau: n.id, position: p, rack: q?.id || null, boite: volume, objet: vides.get(p)?.groupe || null });
      if (r) ajouter(q.id, { niveau: n, rack: q, y0, y1: y0 + r.hauteur * k, objets: [r.groupe], ancre: new V(x + LARGEUR_RACK * k / 2, y0, z), boite: volume });
    }
  });
  if (!contenu) garnir(d, catalogue(), (r) => Number((rangs.get(r) || "n0").slice(1)));
  if (f === "coffre") devoiler(groupe);   // la cuve d'azote reste en inox plein : on y regarde par le col
  // Tout ce qui n'est pas une pièce forme la coque, qui s'étire d'un bloc.
  const prises = new Set([...pieces.values()].flatMap((p) => p.objets.map((x) => x.o))), coque = new THREE.Group();
  for (const o of [...groupe.children]) if (!prises.has(o)) coque.add(o);
  groupe.add(coque);
  const bas = 0.36 + d.rehausse;
  return { m, d, groupe, coque, pieces, places, bas,
    dedans: { l: d.largeur, h: d.hauteur, p: d.profondeur },
    dehors: new THREE.Box3(new V(-d.largeur / 2 - d.ep, 0, -d.profondeur - d.ep * (d.coffre ? 2 : 1)),
      new V(-d.largeur / 2 - d.ep + d.coqueL, bas + d.hauteur + d.ep, d.azote ? d.ep : 0)),
    cm: { largeur: Math.round(d.largeur * UNITE_CM), hauteur: Math.round(d.hauteur * UNITE_CM), profondeur: Math.round(d.profondeur * UNITE_CM) } };
}

/** Les pièces `ids` sans leur appareil : un groupe dont l'origine est l'ancre `monde` de la première. */
export function extraire(m, ids, contenu = null) {
  const montage = monter(m, contenu), groupe = new THREE.Group(), { monde } = montage.pieces.get(ids[0]);
  for (const id of ids) for (const { o } of montage.pieces.get(id)?.objets || []) {
    o.position.add(montage.groupe.position).sub(monde);
    groupe.add(o);
  }
  demonter(montage.groupe, groupe);
  return { groupe, monde, taille: new THREE.Box3().setFromObject(groupe).getSize(new V()) };
}

/** Libère un appareil, sauf ce que `garde` montre encore. */
export function demonter(groupe, garde = null) {
  const tenus = new Set([...matieres.values(), ...traits.values()]);
  garde?.traverse((o) => { if (o.geometry) tenus.add(o.geometry); for (const x of [o.material].flat()) if (x) tenus.add(x); });
  groupe.traverse((o) => {
    if (o.isInstancedMesh) o.dispose();
    for (const x of [o.geometry, o.material].flat()) if (x && !tenus.has(x)) { tenus.add(x); x.dispose(); }
  });
  groupe.removeFromParent();
}

// --- Vue : un appareil, sa lumière et sa caméra ----------------------------------------------------------------

/** Recul et décalage qui font tenir les points dans le cadre libre [haut, droite, bas, gauche] sous cet angle. */
function cadrage(points, { lacet, tangage, zoom }, fov, l, h, [haut, droite, bas, gauche]) {
  const avant = new V(Math.sin(lacet) * Math.cos(tangage), Math.sin(tangage), Math.cos(lacet) * Math.cos(tangage));
  const cote = new V(Math.cos(lacet), 0, -Math.sin(lacet)), dessus = new V().crossVectors(avant, cote);
  const boite = new THREE.Box3().setFromPoints(points), centre = boite.getCenter(new V());
  const q = points.map((p) => p.clone().sub(centre)).map((p) => [p.dot(cote), p.dot(dessus), p.dot(avant)]);
  const f = h / 2 / Math.tan(THREE.MathUtils.degToRad(fov) / 2), lu = Math.max(60, l - gauche - droite), hu = Math.max(60, h - haut - bas);
  const etendue = (dist) => {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const [u, v, w] of q) { const s = f / (dist - w), x = u * s, y = v * s;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    return [x0, x1, y0, y1];
  };
  let pres = Math.max(...q.map((p) => p[2])) + 0.5, loin = 600;
  for (let i = 0; i < 26; i++) {
    const milieu = (pres + loin) / 2, [x0, x1, y0, y1] = etendue(milieu);
    if (x1 - x0 <= lu && y1 - y0 <= hu) loin = milieu; else pres = milieu;
  }
  // S'approcher grossit l'appareil autour du milieu du cadre libre, qui ne bouge pas.
  const [x0, x1, y0, y1] = etendue(loin);
  return { x: centre.x, y: centre.y, z: centre.z, dist: loin * zoom,
    ox: (x0 + x1) / 2 / zoom - (gauche + lu / 2 - l / 2), oy: (h / 2 - haut - hu / 2) - (y0 + y1) / 2 / zoom };
}
const CHAMPS = ["x", "y", "z", "dist", "ox", "oy", "lacet", "tangage"];

export class Vue {
  constructor(theatre, { ombres = false } = {}) {
    this.theatre = theatre;
    this.scene = new THREE.Scene();
    scenesVues.add(this.scene);                   // ses textures restent en mémoire tant qu'elle est affichée
    this.soleil = eclairer(this.scene, theatre.environnement);
    this.scene.background = null;                 // le dégradé est celui de la page, derrière la toile
    this.soleil.castShadow = ombres;
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 600);
    this.ombre = contact(this.scene, 0, 0.004, 0, 1, 1);
    if (ombres) {
      this.sol = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ opacity: 0.16, depthWrite: false }));
      this.sol.rotation.x = -Math.PI / 2;
      this.sol.receiveShadow = true;
      this.scene.add(this.sol);
    }
    this.montage = null;
    this.t = 1; this.duree = 0.34;
    this.etire = { l: 1, h: 1, p: 1 };             // taille de départ de la coque, par rapport à la nouvelle
    this.partants = [];
    this.tenu = null;
    this.ouverture = 0; this.ouvertureVoulue = 0;
    this.ecart = 0.45;                             // au-delà de l'angle droit, porte grande ouverte ; 0 : vers nous, sans rien couvrir à côté
    this.angle = { lacet: 0, tangage: 0, zoom: 1 };
    this.cam = null;                               // caméra montrée ; `but` : celle qu'elle rejoint
    this.but = null;
    this.fige = false;                             // pendant un geste, la caméra ne bouge pas
    this.cadre = { l: 1, h: 1, marges: [0, 0, 0, 0] };
    this.sale = true;
  }

  /** Montre le modèle ; les pièces connues glissent vers leur nouvelle place. */
  montrer(m, contenu = null, { anime = true } = {}) {
    const avant = this.montage, neuf = monter(m, contenu);
    const vite = !anime || mouvementReduit();
    if (avant) {
      const e = this.avancement();
      const vues = { l: avant.dedans.l * lerp(this.etire.l, 1, e), h: avant.dehors.max.y * lerp(this.etire.h, 1, e), p: avant.dedans.p * lerp(this.etire.p, 1, e) };
      for (const [id, p] of neuf.pieces) {
        const a = avant.pieces.get(id);
        if (a) p.depart.copy(a.monde).add(a.dec).sub(p.monde);
        else p.depart.copy(this.arrivee(neuf, p));
      }
      this.etire = { l: vues.l / neuf.dedans.l, h: vues.h / neuf.dehors.max.y, p: vues.p / neuf.dedans.p };
      this.congedier(avant, neuf, vite);
      demonter(avant.groupe, neuf.groupe);
    } else this.etire = { l: 1, h: 1, p: 1 };
    this.montage = neuf;
    this.scene.add(neuf.groupe);
    this.surMontage?.();
    this.t = avant && !vite ? 0 : 1;
    this.eclairage();
    this.placer();
    this.ouvrir();
    this.recadrer();
    this.sale = true;
  }
  /** D'où arrive une pièce neuve : de l'avant, ou du dessus pour un coffre et une cuve. */
  arrivee(montage, p) {
    return parDessus(montage.m) ? new V(0, p.y1 - p.y0 + 1.2, 0) : new V(0, 0.12, montage.dedans.p * 0.55 + 1.6);
  }
  /** Les pièces retirées se referment sur place ; celle que l'on tient garde son double (voir prendre). */
  congedier(avant, neuf, vite) {
    if (vite) return;
    for (const [id, p] of avant.pieces) {
      if (neuf.pieces.has(id) || this.tenu?.ids.includes(id)) continue;
      const g = new THREE.Group();
      g.position.copy(avant.groupe.position);
      for (const x of p.objets) g.add(x.o);
      this.refermer(g, p.boite.getCenter(new V()).add(p.dec));
    }
  }
  refermer(g, centre) {
    this.scene.add(g);
    this.partants.push({ g, centre, origine: g.position.clone(), t: 0 });
  }
  avancement() { return this.t >= 1 ? 1 : adoucir(this.t); }

  /** Lumière et ombre de contact à la taille de l'appareil. */
  eclairage() {
    const b = this.montage.dehors, taille = b.getSize(new V()), centre = b.getCenter(new V());
    porterOmbre(this.soleil, Math.max(6, taille.x, taille.y));
    this.soleil.target.position.copy(centre);
    this.soleil.position.add(centre);
  }

  /** Place chaque objet selon l'avancement du mouvement en cours. */
  placer() {
    const { groupe, coque, pieces, dedans, dehors, d } = this.montage, e = this.avancement(), f = this.t >= 1 ? 1 : poser(this.t);
    const l = lerp(this.etire.l, 1, e), h = lerp(this.etire.h, 1, e), p = lerp(this.etire.p, 1, e), milieu = dedans.l / 2;
    coque.scale.set(l, h, p);
    coque.position.set(milieu * (1 - l), -groupe.position.y * (1 - h), 0);
    const principal = this.tenu && pieces.get(this.tenu.ids[0]);
    if (this.tenu) {
      const { seule, ou, taille } = this.tenu;
      seule.visible = !principal;
      seule.position.copy(ou);
      seule.scale.setScalar(taille);
    }
    for (const piece of pieces.values()) {
      if (principal && this.tenu.ids.includes(piece.id)) piece.dec.copy(this.tenu.ou).sub(principal.monde);
      else piece.dec.copy(piece.depart).multiplyScalar(1 - f);
      for (const { o, base, echelle, large } of piece.objets) {
        o.position.copy(base);
        if (large) { o.position.x = milieu + (base.x - milieu) * l; o.position.z = base.z * p; o.scale.set(echelle.x * l, echelle.y, echelle.z * p); }
        o.position.add(piece.dec);
      }
    }
    const pied = dehors.getSize(new V());
    this.ombre.scale.set(pied.x * l, (pied.z + 0.55) * p, 1);
    this.ombre.position.set((dehors.min.x + dehors.max.x) / 2, 0.004, (dehors.min.z + dehors.max.z) / 2 * p);
    this.ombre.visible = !["etagere", "etagere_murale", "paillasse"].includes(d.allure) || !d.paillasse;
  }

  /** Ouvre la porte ou le couvercle ; une porte s'écarte assez pour ne jamais cacher l'intérieur. */
  ouvrir() {
    const { d } = this.montage, v = this.ouverture, lacet = this.cam?.lacet ?? this.angle.lacet;
    const angle = Math.min(Math.PI, Math.PI / 2 + this.ecart + Math.max(0, d.paillasse ? Math.abs(lacet) : lacet));
    if (d.azote || d.coffre) d.porte.rotation.x = -Math.PI * (this.ecart < 0.45 && d.azote ? 0.42 : 0.58) * v;   // au salon, le couvercle reste sur sa charnière
    else if (d.animerPorte) { const x = v * (d.allure === "placard" ? 1 : angle / 1.75); d.animerPorte(x, x); }
    else for (const porte of d.portes || (d.porte ? [d.porte] : [])) porte.rotation.y = angle * v;
  }

  // Caméra

  /** Taille de la vue et marges occupées par l'interface : [haut, droite, bas, gauche]. */
  cadrer(l, h, marges, { aussitot = false } = {}) {
    this.cadre = { l, h, marges };
    this.recadrer(aussitot);
  }
  recadrer(aussitot = false) {
    if (!this.montage || this.fige) return;
    const { min, max } = this.montage.dehors, { l, h, marges } = this.cadre, { lacet, tangage } = this.angle;
    const coins = [min.x, max.x].flatMap((x) => [min.y, max.y].flatMap((y) => [min.z, max.z].map((z) => new V(x, y, z))));
    this.but = { ...cadrage(coins, this.angle, this.camera.fov, l, h, marges), lacet, tangage };
    if (aussitot || !this.cam || mouvementReduit()) this.cam = { ...this.but };
    this.sale = true;
  }
  reglerCamera() {
    const { x, y, z, dist, ox, oy, lacet, tangage } = this.cam, { l, h } = this.cadre, c = this.camera, ct = Math.cos(tangage);
    c.aspect = l / h;
    c.near = Math.max(0.05, dist * 0.03); c.far = dist * 4 + 60;
    c.setViewOffset(l, h, ox, oy, l, h);
    c.position.set(x + dist * ct * Math.sin(lacet), y + dist * Math.sin(tangage), z + dist * ct * Math.cos(lacet));
    c.lookAt(x, y, z);
    c.updateMatrixWorld();
  }

  /** Avance d'une image. Rend vrai tant que quelque chose bouge. */
  avancer(dt) {
    let bouge = false;
    if (this.t < 1) { this.t = Math.min(1, this.t + dt / this.duree); bouge = true; }
    if (this.tenu) {
      const pas = mouvementReduit() ? 1 : vers(dt, 26);
      this.tenu.ou.lerp(this.tenu.cible, pas);
      this.tenu.taille += (1 - this.tenu.taille) * pas * 0.6;
      if (this.tenu.ou.distanceTo(this.tenu.cible) > 0.002 || this.tenu.taille < 0.998) bouge = true;
    }
    if (this.partants.length) {
      this.partants = this.partants.filter((x) => {
        x.t += dt / 0.18;
        if (x.t >= 1) { demonter(x.g, this.montage.groupe); return false; }
        const s = 1 - adoucir(x.t);
        x.g.scale.setScalar(Math.max(0.001, s));
        x.g.position.copy(x.origine).sub(x.centre).multiplyScalar(s).add(x.centre);
        return true;
      });
      bouge = true;
    }
    const ecart = this.ouvertureVoulue - this.ouverture;
    if (Math.abs(ecart) > 0.001) { this.ouverture += mouvementReduit() ? ecart : ecart * vers(dt, 6.5); bouge = true; }
    else this.ouverture = this.ouvertureVoulue;
    if (this.cam && this.but) {
      const pas = vers(dt, 9);
      for (const c of CHAMPS) {
        const e = this.but[c] - this.cam[c], seuil = c === "ox" || c === "oy" ? 0.2 : 0.0008;
        if (Math.abs(e) > seuil) { this.cam[c] += e * pas; bouge = true; } else this.cam[c] = this.but[c];
      }
    }
    if (bouge || this.sale) { this.placer(); this.ouvrir(); if (this.cam) this.reglerCamera(); }
    const dessiner = bouge || this.sale;
    this.sale = bouge;
    return dessiner;
  }

  // Saisir

  /** Prend en main les pièces `ids`, l'ancre de la première en `ou`. `seule` est leur double, montré tant
   *  qu'elles sont hors de l'appareil ; `taille` : elles grandissent en sortant de la réserve. */
  prendre(ids, seule, ou, taille = 1) {
    this.tenu = { ids, seule, taille, ou: ou.clone(), cible: ou.clone() };
    this.scene.add(seule);
    this.sale = true;
  }
  viser(cible) { this.tenu.cible.copy(cible); this.sale = true; }
  /** Relâche. Dans l'appareil, montrer() conduira les pièces à leur place ; dehors, elles se referment. */
  lacher() {
    const { ids, seule } = this.tenu;
    this.tenu = null;
    if (this.montage.pieces.has(ids[0]) || mouvementReduit()) demonter(seule, this.montage.groupe);
    else this.refermer(seule, new THREE.Box3().setFromObject(seule).getCenter(new V()));
    this.sale = true;
  }

  // Viser et projeter (pixels de la vue)

  rayon(x, y) {
    const r = new THREE.Raycaster();
    r.setFromCamera(new THREE.Vector2(x / this.cadre.l * 2 - 1, 1 - y / this.cadre.h * 2), this.camera);
    return r.ray;
  }
  /** Pièce ou place libre sous le pointeur : { piece } ou { place }, et le point touché. */
  sous(x, y) {
    const ray = this.rayon(x, y), p = new V();
    let mieux = null;
    const essayer = (boite, quoi, avantage = 0) => {
      if (!ray.intersectBox(boite, p)) return;
      const dist = ray.origin.distanceTo(p) - avantage;
      if (!mieux || dist < mieux.dist) mieux = { ...quoi, point: p.clone(), dist };
    };
    for (const piece of this.montage.pieces.values()) if (piece.niveau.genre !== "cloison") essayer(piece.boite, { piece }, piece.rack ? 0.1 : 0);
    for (const place of this.montage.places) if (!place.rack) essayer(place.boite, { place }, 0.1);
    return mieux;
  }
  /** Point du plan passant par `origine` : de face, ou à plat pour un appareil vu d'en haut. */
  surPlan(x, y, origine) {
    const normale = parDessus(this.montage.m) ? new V(0, 1, 0) : new V(0, 0, 1);
    return this.rayon(x, y).intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(normale, origine), new V());
  }
  ecran(v) {
    const p = v.clone().project(this.camera);
    return [(p.x + 1) / 2 * this.cadre.l, (1 - p.y) / 2 * this.cadre.h];
  }
  /** Contour, à l'écran, de la face d'un volume tournée vers nous : l'avant, ou le dessus. */
  face(boite, rayon = 0) {
    const { min, max } = boite;
    if (parDessus(this.montage.m)) {
      if (!rayon) return [[min.x, min.z], [max.x, min.z], [max.x, max.z], [min.x, max.z]].map(([x, z]) => this.ecran(new V(x, max.y, z)));
      const c = boite.getCenter(new V());
      return Array.from({ length: 40 }, (_, i) => this.ecran(new V(c.x + rayon * Math.cos(i * Math.PI / 20), max.y, c.z + rayon * Math.sin(i * Math.PI / 20))));
    }
    return [[min.x, max.y], [max.x, max.y], [max.x, min.y], [min.x, min.y]].map(([x, y]) => this.ecran(new V(x, y, max.z)));
  }

  fermer() {
    if (this.montage) demonter(this.montage.groupe);
    if (this.tenu) demonter(this.tenu.seule);
    for (const x of this.partants) demonter(x.g);
    this.scene.traverse((o) => { if (o.isLight) o.dispose?.(); if (o.geometry) { o.geometry.dispose(); o.material.dispose(); } });
    this.scene.clear();
    scenesVues.delete(this.scene);
    this.montage = null;
  }
}
