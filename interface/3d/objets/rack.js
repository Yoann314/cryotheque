/* Rack et tiroirs, avec leurs boîtes fermées. */
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import * as THREE from "../../lib/three.module.min.js";
import { BOITE, LARGEUR_RACK, PAS_PLACE, PAS_TIROIR } from "../dimensions.js";
import { ETIQUETTE_ETAGE, etiquetteTiroir } from "./etiquette-etage.js";
import { construireBoite, hauteurBoiteFermee } from "./boite.js";
import { cliquable, css, echelleTexte, etiquette, matiere, pave, profiles, toile } from "../outils.js";
import { construireBac } from "./bac-frigo.js";
import { construireObjetPose } from "./objet-pose.js";
import { plateauPerfore } from "./portoirs.js";

/** Tubes présents de chaque boîte, indexés une fois par état (et non filtrés boîte par boîte). */
let indexTubes = { source: null, parBoite: new Map() };
function tubesDeBoite(id) {
  const tous = (typeof etat !== "undefined" && etat?.tubes) || {};
  if (indexTubes.source !== tous) {
    const parBoite = new Map();
    for (const t of Object.values(tous)) {
      if (t.statut !== "present") continue;
      if (!parBoite.has(t.boite)) parBoite.set(t.boite, []);
      parBoite.get(t.boite).push({ ...t, couleur_vue: t.couleur_vue || etat.bouchons?.[t.bouchon] });
    }
    indexTubes = { source: tous, parBoite };
  }
  return indexTubes.parBoite.get(id) || [];
}

/** Contour de couleur d'accent autour d'un volume, montré au survol (rack ou tiroir que le clic va sortir). */
export function contourSurvol(volume) {
  const couleur = new THREE.Color(css("--accent"));
  const groupe = new THREE.Group();
  // Un voile coloré sur tout le volume, et ses arêtes : bien visible même de loin.
  const voile = new THREE.Mesh(volume.geometry, new THREE.MeshBasicMaterial({ color: couleur, transparent: true,
    opacity: 0.16, depthWrite: false }));
  const lignes = new THREE.LineSegments(new THREE.EdgesGeometry(volume.geometry),
    new THREE.LineBasicMaterial({ color: couleur, transparent: true, opacity: 0.9, depthTest: false }));
  for (const o of [voile, lignes]) { o.raycast = () => {}; o.renderOrder = 5; }
  groupe.add(voile, lignes);
  groupe.position.copy(volume.position);
  groupe.scale.setScalar(1.015);
  groupe.visible = false;
  return groupe;
}

// Une seule matière et un seul maillage par élément mobile. Les chants arrondis
// accrochent la lumière de la pièce, même en mode sans ombres.
let acier;
export function inox() {
  if (acier) return acier;
  const n = 256, pixels = new Uint8Array(n * n * 4);
  let seed = 193;
  const bruit = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let y = 0; y < n; y++) {
    const ligne = 238 + 14 * bruit();
    for (let x = 0; x < n; x++) {
      const v = ligne - 12 * bruit();
      pixels.set([v, v, v, 255], (y * n + x) * 4);
    }
  }
  const grain = new THREE.DataTexture(pixels, n, n);
  grain.wrapS = grain.wrapT = THREE.RepeatWrapping;
  grain.generateMipmaps = true;
  grain.magFilter = THREE.LinearFilter;
  grain.minFilter = THREE.LinearMipmapLinearFilter;
  grain.needsUpdate = true;
  acier = matiere("#fcfaf4", { metalness: 0.79, roughness: 0.315, vertexColors: true });
  acier.map = grain;
  return acier;
}

function tolerie() {
  const pos = [], norm = [], teinte = [], uv = [], indices = [];
  function ajouter(geo, x, y, z, valeur, axe) {
    const {position: p, normal: n} = geo.attributes;
    const debut = pos.length / 3;
    for (let i = 0; i < p.count; i++) {
      const a = p.getX(i), b = p.getY(i), c = p.getZ(i);
      pos.push(x+a, y+b, z+c);
      norm.push(n.getX(i), n.getY(i), n.getZ(i));
      const v = typeof valeur === "function" ? valeur(a,b,c) : valeur;
      teinte.push(v, v, v);
      uv.push((axe === "x" ? c : a) * 0.36, (axe === "y" ? c : b) * 1.8);
    }
    const idx = geo.index;
    for (let i = 0; i < (idx ? idx.count : p.count); i++) indices.push(debut + (idx ? idx.getX(i) : i));
    geo.dispose();
  }
  function tole(l, h, p, x, y, z, v = 1, rayon = 0) {
    const geo = rayon ? new RoundedBoxGeometry(l,h,p,1,rayon) : new THREE.BoxGeometry(l,h,p);
    ajouter(geo, x,y,z,v, l < h && l < p ? "x" : h < p ? "y" : "z");
  }
  function finir() {
    const geo = new THREE.BufferGeometry();
    for (const [nom, valeurs, taille] of [["position",pos,3],["normal",norm,3],["color",teinte,3],["uv",uv,2]])
      geo.setAttribute(nom, new THREE.Float32BufferAttribute(valeurs, taille));
    geo.setIndex(indices);
    return geo;
  }
  return { ajouter, tole, finir };
}

// La géométrie seule dépend des cotes. Partage entre les racks identiques de la salle.
const formes = new Map();
function forme(cle, creer) {
  if (!formes.has(cle)) {
    if (formes.size >= 32) formes.delete(formes.keys().next().value);
    formes.set(cle, creer());
  }
  return formes.get(cle);
}

function chassis(r) {
  const { largeur: w, hauteur: h, profondeur: p } = r;
  const pas = r.pasTiroir || PAS_TIROIR;
  return forme("cadre:"+[w,h,p,pas], () => {
    const { ajouter, tole, finir } = tolerie();
    const bord = 0.205, rail = pas * 0.19;
    // Deux tôles continues, sans poignée au-dessus du rack.
    tole(w,0.016,p,w/2,h-0.008,-p/2,1,0.006);
    tole(w,0.014,p,w/2,0.007,-p/2,0.85,0.005);
    for (const sens of [-1,1]) {
      const x = w/2 + sens*(w/2-0.007);
      for (const z of [-bord/2,-p+bord/2]) {
        tole(0.014,h-0.03,bord,x,h/2+0.001,z,1,0.003);
        for (let i=0; i<=Math.round(h/pas); i++) {
          const y = Math.max(0.04,Math.min(h-0.04,i*pas+0.017));
          // Points de soudure en creux sur les montants.
          const rivet = new THREE.SphereGeometry(0.009,10,6);
          rivet.scale(0.25,1,1);
          ajouter(rivet,x+sens*0.007,y,z+(z > -p/2 ? -1 : 1)*0.064,0.36,"x");
        }
      }
      // Retours de tôle pliés vers l'intérieur aux quatre coins.
      for (const z of [-0.006,-p+0.006])
        tole(0.028,h-0.03,0.012,w/2+sens*(w/2-0.028),h/2+0.001,z,0.72,0.002);
      for (let i=0; i<=Math.round(h/pas); i++) {
        const y = i*pas;
        const hauteur = i===0 ? rail*0.66 : y>=h-0.001 ? rail*0.74 : rail;
        const centre = i===0 ? 0.014+hauteur/2 : y>=h-0.001 ? h-0.016-hauteur/2 : y+0.006;
        tole(0.013,hauteur,p-2*bord,x,centre,-p/2,1,0.002);
        if (y < h-0.001) {
          tole(0.029,0.009,p-0.044,x-sens*0.021,y+0.019,-p/2,0.43);
          tole(0.007,0.046,p-0.044,x-sens*0.011,y+0.044,-p/2,0.57);
        }
      }
    }
    // Dos intérieur, légèrement assombri au contact des parois.
    tole(w-0.04,h-0.03,0.009,w/2,h/2+0.001,-p+0.017,0.53);
    return finir();
  });
}

/**
 * Étagère à boîtes : même inox que le rack à tiroirs, mais un caisson sans tiroir. Façade, dos et côté
 * droit sont pleins ; seul le côté gauche est ouvert, par où chaque boîte entre et sort.
 */
function chassisEtagere(r) {
  const { largeur: w, hauteur: h, profondeur: p } = r;
  const pas = r.pasTiroir || PAS_TIROIR;
  return forme("etagere:"+[w,h,p,pas], () => {
    const { ajouter, tole, finir } = tolerie();
    tole(w,0.016,p,w/2,h-0.008,-p/2,1,0.006);
    tole(w,0.014,p,w/2,0.007,-p/2,0.85,0.005);
    tole(w,h-0.03,0.016,w/2,h/2,-0.008,0.97,0.006);          // façade
    tole(w,h-0.03,0.014,w/2,h/2,-p+0.007,0.6,0.005);         // dos
    tole(0.014,h-0.03,p-0.03,w-0.007,h/2,-p/2,0.92,0.004);   // côté droit
    const niveaux = Math.round(h/pas);
    // Chaque niveau se devine sur la façade et le côté droit : un pli embouti et ses rivets.
    for (let i=1; i<niveaux; i++) {
      tole(w-0.12,0.012,0.005,w/2,i*pas+0.02,0.001,0.62,0.002);
      tole(0.005,0.012,p-0.16,w+0.001,i*pas+0.02,-p/2,0.62,0.002);
    }
    for (const y of [0.06,h-0.06]) for (const x of [0.06,w-0.06]) {
      const rivet = new THREE.SphereGeometry(0.012,10,6);
      rivet.scale(1,1,0.3);
      ajouter(rivet,x,y,0.001,0.5,"z");
    }
    // Retour plié des deux montants, autour de l'ouverture de gauche.
    for (const z of [-0.035,-p+0.035]) tole(0.014,h-0.03,0.07,0.007,h/2,z,1,0.004);
    // Poignée en façade : une barre portée par deux pattes.
    const y = h*0.5+pas*0.18, barre = new THREE.CylinderGeometry(0.017,0.017,w*0.5,14);
    barre.rotateZ(Math.PI/2);
    ajouter(barre,w/2,y,0.07,1.12,"y");
    for (const sens of [-1,1]) tole(0.022,0.022,0.075,w/2+sens*w*0.225,y,0.034,0.8,0.004);
    return finir();
  });
}

/** Tablette fixe d'une étagère à boîtes : une tôle et, à gauche, un rebord bas que la boîte franchit. */
function tablette(w,p) {
  return forme("tablette:"+[w,p], () => {
    const { tole, finir } = tolerie();
    const l = w-0.034;
    tole(l,0.012,p-0.02,w/2,0.022,-p/2,0.9,0.004);
    tole(0.012,0.034,p-0.16,0.014,0.026,-p/2,1.04,0.004);
    tole(0.01,0.05,p-0.16,w-0.02,0.045,-p/2,0.7,0.003);
    tole(l,0.05,0.01,w/2,0.045,-p+0.022,0.7,0.003);
    return finir();
  });
}

function bac(w,p,pas) {
  return forme("bac:"+[w,p,pas], () => {
    const { ajouter, tole, finir } = tolerie();
    const l=w-0.094, haut=pas-0.034, milieu=(haut+0.024)/2;
    tole(l,0.011,p-0.068,w/2,0.0295,-p/2,0.66,0.004);
    tole(l,haut-0.035,0.009,w/2,milieu+0.0055,-p+0.034,0.62,0.003);
    for (const x of [0.05,w-0.05]) {
      tole(0.006,0.049,p-0.072,x,0.0595,-p/2,0.7,0.002);
      tole(0.011,haut-0.04,0.031,x,milieu+0.008,-0.047,0.55,0.003);
    }
    // Façade emboutie et ombre portée de la prise, indépendante de l'éclairage.
    tole(l,haut-0.024,0.012,w/2,milieu,-0.029,0.62,0.004);
    const face = new THREE.PlaneGeometry(l-0.01,haut-0.035,24,24);
    ajouter(face,w/2,milieu,-0.0229,(a,b) => {
      const u = a/(l-0.01)+0.5, v = b/(haut-0.035)+0.5;
      const ombre = Math.exp(-5*(1-v)) * 0.76 + Math.exp(-30*v)*0.36 + Math.exp(-27*Math.min(u,1-u))*0.23;
      return Math.max(0.13, (0.95 - ombre)*(0.94+0.055*Math.cos(7*u+v)));
    },"z");
    tole(l-0.008,0.016,0.024,w/2,0.034,-0.020,0.88,0.007);
    // Profil réel de la poignée en U, deux plis à 90° et ourlet rabattu.
    const z = 0.067, y = haut-0.093;
    const s = new THREE.Shape();
    s.moveTo(-0.032,haut-0.012);
    s.lineTo(-0.032,haut); s.lineTo(z-0.016,haut);
    s.quadraticCurveTo(z,haut,z,haut-0.016);
    s.lineTo(z,y+0.009); s.quadraticCurveTo(z,y,z-0.009,y);
    s.lineTo(z-0.019,y); s.lineTo(z-0.019,y+0.012);
    s.lineTo(z-0.012,y+0.012); s.lineTo(z-0.012,haut-0.018);
    s.quadraticCurveTo(z-0.012,haut-0.012,z-0.018,haut-0.012);
    s.closePath();
    const prise = new THREE.ExtrudeGeometry(s,{depth:l-0.021,curveSegments:5,
      bevelEnabled:true,bevelSegments:2,bevelSize:0.0015,bevelThickness:0.002});
    prise.rotateY(-Math.PI/2);
    ajouter(prise,w/2+(l-0.021)/2,0,0,(a,b,c)=>c>0.054 ? 1.13 : 0.77,"z");
    return finir();
  });
}

/** Écriture à même le métal, haute de `corps` : trop longue pour `largeur`, elle se resserre. */
function marquage(lignes, largeur, corps, y, z) {
  const e = echelleTexte(), hauteur = corps * 1.85 * e, finesse = 420 / largeur;
  const map = etiquette(lignes, { fond:null, encre:"#374046", largeur:420, hauteur:Math.round(hauteur * finesse), taille:Math.round(corps * e * finesse) });
  const texte = new THREE.Mesh(new THREE.PlaneGeometry(largeur,hauteur),
    new THREE.MeshBasicMaterial({map, transparent:true, depthWrite:false, toneMapped:false}));
  texte.position.set(0,y,z);
  texte.userData.texte = lignes[0];
  return texte;
}

/** Dans la salle, l'écriture elle-même se change d'un clic : une zone juste de sa taille, devant elle. */
function zoneNom(ecrit, maximum, hauteur, z, cible) {
  const zone = new THREE.Mesh(new THREE.PlaneGeometry(Math.max(0.34, Math.min(maximum, 0.14 + String(ecrit.userData.texte).length * 0.085)), hauteur),
    new THREE.MeshBasicMaterial({ visible: false }));
  zone.position.set(ecrit.position.x, ecrit.position.y, z);
  zone.userData.ecrit = ecrit;
  return cliquable(zone, cible);
}

/** Aluminium satiné pour les clayettes, inox brossé pour l'incubateur, chrome pour l'étagère à fils. */
const REGLETTES = {
  incubateur: { color: "#c3ccd1", metalness: 0.75, roughness: 0.34 },
  etagere: { color: "#cfd6da", metalness: 0.85, roughness: 0.24 },
  defaut: { color: "#e3e9ec", metalness: 0.55, roughness: 0.3 },
};
/** Réglette : du dessous de la tablette à un petit rebord au-dessus. Rien ne pend sous l'étage. */
const REGLETTE = { bas: -0.065, haut: 0.16, ep: 0.07, etiquette: 1.2 };

/**
 * Réglette de façade d'un étage qui se tire : elle court sur toute la largeur, dans la matière de
 * l'appareil. L'étiquette de l'étage est posée dessus, à gauche, et une prise de main y est creusée.
 * Elle fait partie de l'étage : elle sort avec lui et ne croise donc jamais un étage voisin. Au survol
 * (vue3d.js), le filet de lumière au fond de la prise s'allume.
 */
function construireReglette(L, allure, cible) {
  const reglette = new THREE.Group();
  const { bas, haut, ep } = REGLETTE, h = haut - bas, cy = (haut + bas) / 2;
  const prise = Math.min(0.9, L * 0.28), hp = h * 0.46;
  // Prise au milieu, ou décalée vers la droite quand l'étiquette prend déjà la place.
  const cx = Math.max(0, Math.min(ETIQUETTE_ETAGE.l * REGLETTE.etiquette + 0.2 + prise / 2 - L / 2, L / 2 - prise / 2 - 0.1));
  const contour = (trace, x, l, H, r) => {
    const a = x - l / 2, b = x + l / 2, d = -H / 2, u = H / 2;
    trace.moveTo(a + r, d); trace.lineTo(b - r, d); trace.quadraticCurveTo(b, d, b, d + r);
    trace.lineTo(b, u - r); trace.quadraticCurveTo(b, u, b - r, u); trace.lineTo(a + r, u);
    trace.quadraticCurveTo(a, u, a, u - r); trace.lineTo(a, d + r); trace.quadraticCurveTo(a, d, a + r, d);
    return trace;
  };
  const forme = contour(new THREE.Shape(), 0, L, h, 0.035);
  forme.holes.push(contour(new THREE.Path(), cx, prise, hp, hp / 2 - 0.001));
  const corps = new THREE.Mesh(new THREE.ExtrudeGeometry(forme, { depth: ep - 0.02, bevelEnabled: true,
    bevelThickness: 0.01, bevelSize: 0.01, bevelOffset: -0.01, bevelSegments: 3, curveSegments: 10 }),
    new THREE.MeshStandardMaterial(REGLETTES[allure] || REGLETTES.defaut));
  corps.position.set(0, cy, -ep + 0.01);
  corps.castShadow = corps.receiveShadow = true;
  const fond = new THREE.Mesh(new THREE.PlaneGeometry(prise + 0.04, hp + 0.04), matiere("#22313b", { roughness: 0.7 }));
  fond.position.set(cx, cy, -ep + 0.012);
  const eclairage = new THREE.MeshStandardMaterial({ color: "#7fe3ff", emissive: "#5fd4f0", emissiveIntensity: 0.35,
    metalness: 0, roughness: 0.4, toneMapped: false });
  const filet = new THREE.Mesh(new THREE.PlaneGeometry(prise - hp, 0.016), eclairage);
  filet.position.set(cx, cy - hp / 2 + 0.02, -ep + 0.016);
  // Zone de clic plus haute que la prise, sans recouvrir l'étiquette.
  const zone = new THREE.Mesh(new THREE.BoxGeometry(prise + 0.2, h + 0.14, 0.12), new THREE.MeshBasicMaterial({ visible: false }));
  zone.position.set(cx, cy, 0);
  reglette.add(corps, fond, filet, zone);
  for (const o of reglette.children) cliquable(o, cible);
  reglette.userData.gauche = -L / 2 + 0.05;
  reglette.userData.milieu = cy;
  reglette.userData.echelle = REGLETTE.etiquette;
  return { reglette, eclairage };
}

/** Pictogramme de corbeille, en traits, sur une toile de 96 × 96. */
function dessinerCorbeille(g) {
  g.scale(4, 4);
  g.strokeStyle = "#1f2f38"; g.lineWidth = 1.8; g.lineCap = g.lineJoin = "round";
  g.stroke(new Path2D("M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"));
}

/** Place de rack vide : un cadre en pointillés et un « + », que l'on clique pour y ajouter un rack. */
export function placeRackLibre(d, e, v) {
  const groupe = new THREE.Group();
  const w = v.largeur || LARGEUR_RACK, h = Math.max(PAS_TIROIR, (e.hauteur || PAS_TIROIR) - 0.06);
  const texte = typeof traduire === "function" ? traduire("Ajouter un rack") : "Ajouter un rack";
  const L = 200, H = Math.round(L * h / w);
  const map = toile(`rack-libre|${texte}|${H}`, L, H, (g) => {
    g.beginPath(); g.roundRect(7, 7, L - 14, H - 14, 16);
    g.fillStyle = "rgba(43,143,196,.13)"; g.fill();
    g.strokeStyle = "#2b8fc4"; g.lineWidth = 3; g.setLineDash([12, 9]); g.stroke(); g.setLineDash([]);
    const r = Math.min(26, H * 0.2), y = H / 2 - (H > 110 ? 14 : 0);
    g.beginPath(); g.arc(L / 2, y, r, 0, Math.PI * 2); g.fillStyle = "#2b8fc4"; g.fill();
    g.strokeStyle = "#fff"; g.lineWidth = 5; g.lineCap = "round";
    g.beginPath(); g.moveTo(L / 2 - r / 2, y); g.lineTo(L / 2 + r / 2, y); g.moveTo(L / 2, y - r / 2); g.lineTo(L / 2, y + r / 2); g.stroke();
    if (H <= 110) return;
    g.fillStyle = "#1d6d98"; g.textAlign = "center"; g.font = "600 19px system-ui, sans-serif";
    g.fillText(texte, L / 2, y + r + 27, L - 30);
  });
  const face = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
    new THREE.MeshBasicMaterial({ map, transparent: true, opacity: 0.8, depthWrite: false, toneMapped: false }));
  face.position.set(w / 2, h / 2 + 0.02, -0.06);
  groupe.add(cliquable(face, { type: "rack_ajout", appareil: d.id, etage: e.numero, position: v.position,
    texte: `${texte} — ${typeof traduire === "function" ? traduire("Étage") : "Étage"} ${e.numero}` }));
  v.face = face;
  return groupe;
}

export function construireRack(d,e,r) {
  const groupe = new THREE.Group();
  const prof = r.profondeur;
  const mobile = !r.ouvert && !r.fixe && !r.pile;
  if (r.pile) {
    // Place libre : rien que ses boîtes, sur un tapis qui montre où les poser.
    const w = r.largeur || LARGEUR_RACK;
    const tapis = pave(w - 0.06, 0.014, prof - 0.06, matiere("#8fc4da", { roughness: 0.6, transparent: true, opacity: 0.55 }), { rayon: 0.006 });
    tapis.position.set(w / 2, 0.012, -prof / 2);
    tapis.castShadow = false;
    r.volume = new THREE.Mesh(new THREE.BoxGeometry(w, 1, prof), new THREE.MeshBasicMaterial({ visible: false }));
    const cible = { type: "rack", cle: r.cle, rack: r.cle, texte: `${r.nom || "Pile"} — sortir la pile` };
    groupe.add(cliquable(tapis, cible), cliquable(r.volume, { ...cible, volume: true }));
  }
  if (mobile) {
    const w = r.largeur || LARGEUR_RACK, h = r.hauteur;
    const etagere = Boolean(r.lateral);
    const cadre = new THREE.Mesh((etagere ? chassisEtagere : chassis)({...r,largeur:w}), inox());
    cadre.name = "Châssis inox";
    cadre.receiveShadow = true;
    const cible = {type:"rack", cle:r.cle, rack:r.cle, texte:r.nom+" — tirer le rack"};
    groupe.add(cliquable(cadre,cible));
    const volume = new THREE.Mesh(new THREE.BoxGeometry(w,h,prof),new THREE.MeshBasicMaterial({visible:false}));
    volume.position.set(w/2,h/2,-prof/2);
    groupe.add(cliquable(volume,{...cible,volume:true}));
    r.contour = contourSurvol(volume);
    groupe.add(r.contour);
    // Petite corbeille gravée sur le dessus, à l'avant : visible seulement quand le rack est sorti.
    if (r.id) {
      const cote = Math.min(0.42, w * 0.4);
      const gravure = new THREE.Mesh(new THREE.PlaneGeometry(cote, cote), new THREE.MeshBasicMaterial({
        map: toile("rack-corbeille", 96, 96, dessinerCorbeille), transparent: true, opacity: 0.5, depthWrite: false, toneMapped: false }));
      gravure.rotation.x = -Math.PI / 2;
      gravure.position.set(w / 2, h + 0.004, -cote * 0.8);
      gravure.visible = false;
      r.gravureCorbeille = gravure;
      groupe.add(cliquable(gravure, { type: "rack_corbeille", cle: r.cle, rack: r.cle,
        texte: `${r.nom} — ${typeof traduire === "function" ? traduire("supprimer le rack") : "supprimer le rack"}` }));
    }
    // Vue d'ensemble de l'appareil : mêmes tiroirs, dessinés en un seul appel.
    // La galerie et la vue extraite montrent directement les éléments mobiles.
    const lot = new THREE.InstancedMesh(etagere ? tablette(w,prof) : bac(w,prof,r.pasTiroir || PAS_TIROIR),inox(),r.tiroirs.length);
    r.tiroirs.forEach((t,i)=>lot.setMatrixAt(i,new THREE.Matrix4().makeTranslation(0,t.y,0)));
    lot.receiveShadow = true;
    r.coqueFermee = new THREE.Group();
    r.coqueFermee.visible = false;
    r.coqueFermee.add(cliquable(lot,cible));
    groupe.add(r.coqueFermee);
    if (r.nom || r.tags?.length) {
      const id = marquage([r.nom,r.tags?.join(" · ")].filter(Boolean),w*0.86,etagere ? 0.11 : 0.15,
        Math.max(...r.tiroirs.map(t=>t.y))+(etagere ? (r.pasTiroir || PAS_TIROIR)-0.17 : (r.pasTiroir || PAS_TIROIR)-0.283),etagere ? 0.004 : -0.021);
      id.position.x=w/2;
      r.coqueFermee.add(cliquable(id,cible));
      if (d.sobre && r.id) r.coqueFermee.add(zoneNom(id,w*0.86,0.26,etagere ? 0.03 : 0.085,
        {type:"renommer_rack",id:d.id,rackId:r.id,cle:r.cle,texte:"Renommer ce rack"}));
    }
  }
  if (r.ouvert && !d.coffre && !d.azote && (!d.paillasse || ["incubateur", "etagere"].includes(d.allure))) {
    // Étage ouvert (clayette, tablette) : un clic sur son bord avant le fait sortir vers soi, avec un
    // plateau de verre qui porte tout ce qui est posé dessus.
    const w = r.largeur || LARGEUR_RACK;
    const cible = { type: "rack", cle: r.cle, rack: r.cle, texte: `${r.nom || "Étage"} — sortir l'étage` };
    const bord = new THREE.Mesh(new THREE.BoxGeometry(w, 0.16, 0.22), new THREE.MeshBasicMaterial({ visible: false }));
    // La réglette occupe tout le bord avant de la tablette : entre les parois, ou entre les poteaux.
    const k = d.k || 1, recul = (d.recul || 0) / k;
    const L = r.deTiroir ? w : d.largeur / k - (d.allure === "etagere" ? 0.36 : 0.08);
    const zAvant = d.allure === "etagere" ? 0.06 : recul + 0.02;
    // Dans un congélateur à tiroirs, l'étiquette est sur la réglette : le bord invisible reste derrière elle.
    bord.position.set(w / 2, 0.02, r.deTiroir ? zAvant - 0.12 : -0.06);
    groupe.add(cliquable(bord, cible));
    r.contour = contourSurvol(bord);
    groupe.add(r.contour);
    const { reglette, eclairage } = construireReglette(L, d.allure, cible);
    reglette.position.set(w / 2, 0, zAvant);
    groupe.add(reglette);
    r.reglette = reglette;
    r.regletteLumiere = eclairage;
    if (r.deTiroir) {
      const plaque = etiquetteTiroir(d, r), s = Math.min(REGLETTE.etiquette, (w - 0.2) / ETIQUETTE_ETAGE.l);
      plaque.scale.setScalar(s);
      plaque.position.set(-w / 2 + 0.05 + ETIQUETTE_ETAGE.l * s / 2, reglette.userData.milieu, 0.004);
      reglette.add(plaque);
    }
    // Plateau sorti opaque : clayette en verre dépoli laqué pour un frigo, tôle inox pour une étagère.
    const verre = d.frigo || d.fixe || d.allure === "frigo" || d.allure === "combine";
    const zPlateau = zAvant - REGLETTE.ep + 0.01;   // il s'arrête au dos de la réglette
    // Incubateur : la même tôle perforée qu'au repos (et non une plaque pleine).
    const plateau = d.allure === "incubateur" ? plateauPerfore(L - 0.02, prof + zPlateau, 0.05)
      : pave(L - 0.02, verre ? 0.035 : 0.05, prof + zPlateau, verre
      ? new THREE.MeshPhysicalMaterial({ color: "#e2edf0", roughness: 0.3, metalness: 0.05, clearcoat: 0.6, clearcoatRoughness: 0.2 })
      : new THREE.MeshStandardMaterial({ color: "#c9d1d6", metalness: 0.85, roughness: 0.3 }), { rayon: 0.015 });
    plateau.position.set(w / 2, -0.03, (zPlateau - prof) / 2);
    plateau.raycast = () => {};
    plateau.visible = Boolean(r.deTiroir);   // étagère d'un congélateur à tiroirs : son seul plateau, sorti ou non
    r.plateauSortie = plateau;
    groupe.add(plateau);
    if (r.bac) {
      // Tiroir libre : la cuve et la façade d'un tiroir ; dedans, les places d'une étagère.
      const mots = typeof traduire === "function" ? traduire : (x) => x;
      const n = r.tiroirs[0].places.filter((p) => p.place.boite).length;
      const cuve = construireBac(w, r.hauteur - 0.05, prof, r.numero, r.nom,
        d.sobre ? { type: "renommer_tiroir", id: d.id, numero: r.numero, texte: "Renommer ce tiroir" } : null, `${mots("Tiroir")} ${r.numero}`, true);
      for (const o of cuve.cliquables) cliquable(o, { ...cible, texte: `${r.nom || `${mots("Tiroir")} ${r.numero}`} — ${n} ${mots(n > 1 ? "boîtes" : "boîte")}` });
      groupe.add(cuve.groupe);
      r.fondBac = cuve.fond;
      reglette.removeFromParent(); bord.removeFromParent(); r.contour.removeFromParent(); plateau.removeFromParent();
    }
  }
  // Façade à tiroirs : chaque bac repose sur une tablette fixe, comme dans un vrai congélateur.
  if (r.fixe) profiles(groupe, r.tiroirs.filter((t) => t.y > 0.01).map((t) => [r.largeur / 2, t.y - 0.016, -prof / 2, r.largeur, 0.02, prof]),
    matiere("#dfe8ed", { roughness: 0.35, metalness: 0.15 }));
  for (const t of r.tiroirs) {
    t.groupe = construireTiroir(d,r,t,prof);
    t.groupe.position.y=t.y;
    groupe.add(t.groupe);
  }
  if (r.pile) {
    // On attrape la pile par ce qu'elle contient vraiment, pas par le vide au-dessus.
    const h = Math.max(BOITE.h + 0.07, r.tiroirs[0].sommet || 0) + 0.03;
    r.volume.scale.y = h;
    r.volume.position.set((r.largeur || LARGEUR_RACK) / 2, h / 2, -prof / 2);
    r.contour = contourSurvol(new THREE.Mesh(new THREE.BoxGeometry(r.largeur || LARGEUR_RACK, h, prof)));
    r.contour.position.copy(r.volume.position);
    groupe.add(r.contour);
    // Vide, elle ne se verrait pas : le tracé d'une première couche de boîtes dit que la place est là.
    if (!r.tiroirs[0].sommet) {
      const trace = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry((r.largeur || LARGEUR_RACK) - 0.08, BOITE.h, prof - 0.08)),
        new THREE.LineBasicMaterial({ color: "#4f9cc4", transparent: true, opacity: 0.65 }));
      trace.position.set((r.largeur || LARGEUR_RACK) / 2, BOITE.h / 2 + 0.02, -prof / 2);
      groupe.add(trace);
    }
  }
  return groupe;
}

function tiroirInox(groupe,d,r,t,prof,pas) {
  const w=r.largeur || LARGEUR_RACK;
  const etagere = Boolean(r.lateral);
  const plateau = new THREE.Mesh(etagere ? tablette(w,prof) : bac(w,prof,pas),inox());
  plateau.name = (etagere ? "Tablette inox " : "Tiroir inox ")+t.libelle;
  plateau.receiveShadow = true;
  // Une étagère n'a pas de tiroir : sa tablette fait partie du rack.
  const cible = etagere ? {type:"rack",cle:r.cle,rack:r.cle,texte:r.nom}
    : {type:"tiroir",cle:t.cle,rack:r.cle,fixe:false,texte:`${t.nom || t.libelle} — faire coulisser le tiroir`};
  groupe.add(cliquable(plateau,cible));
  if (t.libelle && !etagere) {
    // Nommé, le tiroir porte son nom en entier ; sinon son numéro, discret, dans l'angle.
    const marque=t.nom ? marquage([`${t.libelle} · ${t.nom}`],w*0.86,Math.min(0.098,0.108/echelleTexte()),pas-0.085,0.07) : marquage([t.libelle],0.265,0.066,pas-0.083,0.07);
    marque.position.x=t.nom ? w/2 : w-0.202;
    groupe.add(cliquable(marque,cible));
    if (d.sobre && r.id && t.numero) groupe.add(zoneNom(marque,w*0.86,0.16,0.085,
      {type:"renommer_case",id:d.id,rackId:r.id,numero:t.numero,cle:t.cle,cleRack:r.cle,texte:"Renommer ce tiroir"}));
  }
}


export function construireTiroir(d, r, t, prof) {
  const groupe = new THREE.Group();
  // Dans l'atelier, un étage déplacé garde ce qui est posé dessus : `plateaux` donne son ancien numéro.
  const numeroEtage = r.ouvert ? r.plateau ?? Number(r.cle.split(":")[1]) : null;
  const numeroPlateau = d.a?.plateaux && r.ouvert ? d.a.plateaux[numeroEtage] : numeroEtage;
  const poses = r.ouvert && typeof etat !== "undefined" ? Object.values(etat?.objets_poses || {})
    .filter((o) => o.appareil === d.id && o.plateau === numeroPlateau) : [];
  // Empilement : chaque case retient le haut de ce qui y est posé (boîte ou objet) ; ce qui vient dessus
  // repose sur la plus haute de ses cases. Rien ne flotte, quelle que soit la hauteur des boîtes.
  const niveauDe = (o) => Number(o.champs?.niveau) || 0, empilable = r.ouvert || r.pile;
  const caseDe = (p) => [p.colonne ?? Math.round((p.x - (r.decalage || 0)) / PAS_PLACE) + 1, p.rangee ?? Math.round(p.z / PAS_PLACE) + 1];
  const dessus = new Map();   // "colonne,rangee" → { y, niveau, porteur }
  const bases = new Map();    // place → y du dessous de sa boîte
  t.elements = new Map();     // id → { objet, x, y, z, hauteur, niveau } : ce que la vue peut soulever (vue3d.js)
  const monter = (cases, hauteur, niveau, porteur) => {
    const y = Math.max(0, ...cases.map((k) => dessus.get(k)?.y || 0));
    for (const k of cases) dessus.set(k, { y: y + hauteur, niveau, porteur });
    return y;
  };
  if (empilable) {
    const piles = [...t.places.map((p) => ({ p, b: p.place.boite && etat.boites[p.place.boite], niveau: p.couche || 0 })).filter((x) => x.b),
      ...poses.map((o) => ({ o, niveau: niveauDe(o) }))].sort((a, b) => a.niveau - b.niveau);
    for (const { p, b, o, niveau } of piles) {
      if (b) { bases.set(p, monter([caseDe(p).join()], hauteurBoiteFermee(b) + (niveau ? 0.012 : 0.035), niveau, b.id)); continue; }
      const objet = construireObjetPose(o, etat.catalogue_objets?.[o.type]), hauteur = objet.userData.hauteurReelle || PAS_PLACE * o.hauteur * 0.5;
      const cases = [];
      for (let c = o.colonne; c < o.colonne + o.largeur; c++)
        for (let g = o.rangee; g < o.rangee + o.profondeur; g++) cases.push(`${c},${g}`);
      const y = monter(cases, hauteur, niveau, o.id);
      objet.position.set((r.decalage || 0) + (o.colonne - 1 + o.largeur / 2) * PAS_PLACE, y, -(o.rangee - 1 + o.profondeur / 2) * PAS_PLACE);
      objet.userData.niveau = niveau;
      groupe.add(objet);
      t.elements.set(o.id, { objet, x: objet.position.x, y, z: objet.position.z, hauteur, niveau, profondeur: o.profondeur * PAS_PLACE, pied: 0 });
    }
    t.sommet = Math.max(0, ...[...dessus.values()].map((x) => x.y));
  }
  const plateauObjets = r.ouvert && typeof etat !== "undefined" ? etat.plateaux_objets?.[`${d.id}:${numeroPlateau}`] : null;
  // Le portoir d'azote a ses propres glissières et chaque place se vise directement.
  if (!r.ouvert && !r.azote && !r.pile) {
    const pas = r.pasTiroir || PAS_TIROIR;
    if (!r.fixe) {
      tiroirInox(groupe,d,r,t,prof,pas);
    } else {
      const hFacade = (t.hauteurRangee || pas) - 0.05;
      const n = t.places.filter((p) => p.place.boite).length;
      const mots = typeof traduire === "function" ? traduire : (x) => x;
      // Le décompte se lit au survol ; le numéro ne sert que s'il y a plusieurs tiroirs à distinguer.
      const numero = t.numero ?? String(t.libelle).replace(/^T/, "");
      const seul = !d.fixe && (d.etages || []).some((e) => e.racks.length === 1 && e.racks[0] === r);
      t.texte = `${t.nom ? `${t.nom} (${mots("Tiroir").toLowerCase()} ${numero})` : `${mots("Tiroir")} ${numero}`} — ${n} / ${t.places.length} ${mots(t.places.length > 1 ? "boîtes" : "boîte")}`;
      const bac = construireBac(r.largeur, hFacade, prof, seul ? null : numero, t.nom, !d.sobre ? null
        : d.fixe ? { type: "renommer_tiroir", id: d.id, numero: t.numero ?? Number(numero), texte: "Renommer ce tiroir" }
        : r.id && { type: "renommer_rack", id: d.id, rackId: r.id, cle: r.cle, cleTiroir: t.cle, texte: "Renommer ce tiroir" },
        `${mots("Tiroir")} ${seul ? "" : numero}`.trim());
      groupe.add(bac.groupe);
      for (const o of bac.cliquables) cliquable(o, {type:"tiroir",cle:t.cle,rack:r.cle,fixe:true,texte:t.texte});
      // Plateaux entre les couches : de petits bacs bleutés à rebord, bien différents des tiroirs
      // métalliques des racks. À l'ouverture du tiroir, ils s'écartent pour atteindre chaque boîte.
      t.plateaux = [];
      const bleu = matiere("#7cc4d6", { roughness: 0.35, transparent: true, opacity: 0.8 });
      for (let c = 1; c < (t.couches || 1); c++) {
        const plateau = new THREE.Group();
        const fond = pave(r.largeur - 0.1, 0.025, prof - 0.06, bleu, { rayon: 0.01 });
        fond.position.set(r.largeur / 2, 0, -prof / 2);
        const levre = pave(r.largeur - 0.1, 0.07, 0.025, bleu, { rayon: 0.01 });
        levre.position.set(r.largeur / 2, 0.03, -0.04);
        plateau.add(fond, levre);
        for (const o of [fond, levre]) o.userData.inerte = true;
        plateau.position.y = c * (BOITE.h + 0.07) + 0.012;
        plateau.userData.y = plateau.position.y;
        plateau.userData.couche = c;
        groupe.add(plateau);
        t.plateaux.push(plateau);
      }
    }
    if (!r.lateral) {
    const texte = r.fixe ? t.texte : `${t.nom || t.libelle} — faire coulisser le tiroir`;
    // Volume invisible du tiroir : rack sorti, tout le tiroir se prend d'un clic.
    const volume = new THREE.Mesh(new THREE.BoxGeometry(r.largeur-0.04,pas*0.92,prof),new THREE.MeshBasicMaterial({visible:false}));
    volume.position.set(r.largeur/2,pas*0.46,-prof/2);
    groupe.add(cliquable(volume, { type: "tiroir", cle: t.cle, rack: r.cle, fixe: r.fixe, volume: true, texte }));
    t.contour = contourSurvol(volume);
    groupe.add(t.contour);
    }
  }
  t.boites = [];
  for (const p of t.places) {
    const b = p.place.boite && etat.boites[p.place.boite];
    const x=p.x+PAS_PLACE/2;
    const z = -(p.z + PAS_PLACE / 2);
    if (b) {
      // Hors mode économie, les tubes se voient à travers le capot transparent (toutes les boîtes à
      // grille et à Falcon) ; en mode économie, aucune boîte n'en dessine.
      const aTravers = !globalThis.Vue3D?.economie?.();
      const tubes = aTravers ? tubesDeBoite(b.id) : [];
      const m = construireBoite(b, tubes, { aTravers });
      // Tiroir à plusieurs couches : la boîte repose sur le plateau de sa couche ; pile : sur la boîte du dessous.
      const moitie = hauteurBoiteFermee(b) / 2, base = bases.get(p);
      m.position.set(x, base === undefined ? moitie + 0.035 + (p.couche || 0) * (BOITE.h + 0.07) : base + moitie + (p.couche ? 0.012 : 0.035), z);
      m.userData.y = m.position.y;
      m.userData.x = m.position.x;
      m.userData.z = m.position.z;
      if (r.ouvert) t.elements.set(b.id, { objet: m, x, y: base, z, hauteur: moitie * 2, niveau: p.couche || 0, profondeur: BOITE.p, pied: moitie + (p.couche ? 0.012 : 0.035) });
      if (r.lateral && !r.pile) m.rotation.y = -Math.PI / 2;   // l'étiquette regarde le côté gauche, par où la boîte sort
      const cible = { type: "boite", id: b.id, rack: r.cle, tiroir: t.cle, place: p.place,
                      texte: `${b.contenu} — ${b.adresse}${b.remarques ? ` · 📝 ${String(b.remarques).slice(0, 80)}` : ""}` };
      groupe.add(cliquable(m, cible));
      if (m.userData.dimensionsMm) {
        // La partie haute du couvercle dépasse du corps et doit répondre au même clic.
        const [l, p, h] = m.userData.dimensionsMm;
        cible.texte += ` · ${l} × ${p} × ${h} mm`;
        m.add(cliquable(new THREE.Mesh(new THREE.BoxGeometry(l,h,p),
          new THREE.MeshBasicMaterial({ visible: false })), cible));
      }
      t.boites.push({ mesh: m, b, couche: p.couche || 0 });
    } else {
      const sous = r.pile ? dessus.get(caseDe(p).join()) : null;
      // Pile libre : la seule place offerte est le dessus de chaque colonne.
      if (r.pile && (p.couche || 0) !== (sous ? sous.niveau + 1 : 0)) continue;
      // Le « + » est posé à plat, là où se posera la boîte.
      const libre = new THREE.Mesh(new THREE.PlaneGeometry(BOITE.l, BOITE.p),
        new THREE.MeshBasicMaterial({ map: etiquette(["+"], { fond: "#ffffff", encre: r.azote || r.lateral ? "#5b6b7c" : "#94a3b8", largeur: 64, hauteur: 64,
          taille: r.azote || r.lateral ? 54 : 40 }), transparent: true, opacity: 0.0, depthWrite: false }));
      libre.rotation.x = -Math.PI / 2;
      libre.position.set(x, r.pile ? (sous?.y || 0) + 0.04 : 0.04 + (p.couche || 0) * (BOITE.h + 0.07), z);
      libre.renderOrder = 1;   // par-dessus le plateau translucide qui le porte
      libre.userData.libre = true;
      const [colonne, rangee] = caseDe(p);
      const occupee = poses.some((o) => !niveauDe(o) && colonne >= o.colonne && colonne < o.colonne + o.largeur &&
        rangee >= o.rangee && rangee < o.rangee + o.profondeur);
      const cible = r.ouvert
        ? { type: "plateau_case", appareil: d.id, plateau: numeroPlateau, colonne, rangee,
            place: p.place, texte: `Ajouter ici · ${p.place.adresse}` }
        : { type: "place", place: p.place, rack: r.cle, tiroir: t.cle, texte: `Place libre ${p.place.adresse}` };
      if (!occupee) groupe.add(cliquable(libre, cible));
      // Canne et étagère se regardent de côté : tout le volume de la place se clique, pas seulement son fond.
      if (r.azote || r.lateral) {
        const volume = cliquable(new THREE.Mesh(new THREE.BoxGeometry(BOITE.l * 0.98, BOITE.p * 0.98, BOITE.h * 0.9), new THREE.MeshBasicMaterial({ visible: false })), cible);
        volume.position.z = BOITE.h * 0.45;
        libre.add(volume);
      }
      libre.userData.y = libre.position.y;
      libre.userData.x = libre.position.x;
      libre.userData.z = libre.position.z;
      t.boites.push({ mesh: libre, libre: p.place, couche: p.couche || 0 });
    }
  }
  // Sur le dessus de chaque boîte ou objet, une case invisible permet d'empiler, tant que l'étage
  // est assez haut. Elle ne se montre qu'au survol, comme les cases du plateau.
  const niveauxMax = plateauObjets?.niveaux || 1;
  const auSol = new Map(t.places.filter((p) => !p.couche).map((p) => [caseDe(p).join(), p.place]));
  if (r.ouvert) for (const [cle, { y, niveau, porteur }] of dessus) {
    if (niveau + 1 >= niveauxMax) continue;
    const [colonne, rangee] = cle.split(",").map(Number);
    const pile = new THREE.Mesh(new THREE.PlaneGeometry(BOITE.l, BOITE.p),
      new THREE.MeshBasicMaterial({ map: etiquette(["+"], { fond: "#ffffff", encre: "#94a3b8", largeur: 64, hauteur: 64, taille: 40 }),
        transparent: true, opacity: 0, depthWrite: false }));
    pile.rotation.x = -Math.PI / 2;
    pile.position.set((r.decalage || 0) + (colonne - 0.5) * PAS_PLACE, y + 0.012, -(rangee - 0.5) * PAS_PLACE);
    pile.userData.y = pile.position.y; pile.userData.x = pile.position.x; pile.userData.z = pile.position.z; pile.userData.libre = true;
    groupe.add(cliquable(pile, { type: "plateau_case", appareil: d.id, plateau: numeroPlateau, colonne, rangee,
      niveau: niveau + 1, porteur, sol: auSol.get(cle), texte: `Poser dessus · niveau ${niveau + 2}` }));
    t.boites.push({ mesh: pile, libre: true, couche: 0 });
  }
  return groupe;
}
