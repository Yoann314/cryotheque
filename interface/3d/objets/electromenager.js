/* Appareils de froid modulables, dans le style du congélateur −80 °C vertical (congelateur.js) :
 * même coque satinée aux grands arrondis, même écran tactile à liseré d'accent, même poignée, mêmes
 * charnières brossées, même socle perforé à roulettes.
 *
 *  - congélateur −20 °C à tiroirs, réfrigérateur +4 °C et combiné : construits par le moteur des
 *    appareils (construireAppareil) à partir d'une fiche d'appareil ; leur taille suit donc le nombre
 *    de tiroirs, de clayettes et de boîtes que l'utilisateur y range ;
 *  - réfrigérateur : habillerFrigo ajoute la contre-porte (balconnets), les profils des clayettes
 *    en verre et l'éclairage, pour tout appareil à température positive ;
 *  - congélateur −80 °C coffre : construireCoffre, dont la caisse se dimensionne d'après ses paniers.
 * Aucune marque ni logo n'est reproduit.
 */
import * as THREE from "../../lib/three.module.min.js";
import { BOITE, PLATEAU, UNITE_CM } from "../dimensions.js";
import { matiere, pave, piece } from "../outils.js";
import { accentFroid, laque, texturePerforee, textureEcran, textureNom, textureReflet } from "./congelateur.js";
import { construireAppareil } from "./appareil.js";
import { decrireAppareil } from "./plan-appareil.js";
import { construireBoite, hauteurBoiteFermee } from "./boite.js";

const brosse = () => matiere("#aeb8bf", { metalness: 0.9, roughness: 0.32 });
const graphite = () => matiere("#222b33", { roughness: 0.42, metalness: 0.35 });
const clair = (opacite = 0.34) => new THREE.MeshPhysicalMaterial({ color: "#eaf6fa", roughness: 0.15, transparent: true,
  opacity: opacite, clearcoat: 0.6, side: THREE.DoubleSide, depthWrite: false });

// --- Réfrigérateur : contre-porte et clayettes ----------------------------------------------------

/**
 * Habillage d'un réfrigérateur : profils brossés au bord des clayettes en verre, rampes LED sur les
 * flancs, balconnets transparents sur la contre-porte. Le nombre de balconnets suit la hauteur.
 * groupe : repère de l'appareil ; battant : repère de la porte (x de 0 à coqueL, y depuis −ep).
 */
export function habillerFrigo(groupe, battant, d) {
  const { largeur: W, hauteur: H, ep, coqueL: L, k } = d;
  // Un étage qui se tire porte sa propre réglette de façade (rack.js).
  for (const e of d.etages) if (!e.racks.some((r) => r.reglette))
    piece(groupe, brosse(), W - 0.02, 0.07, 0.05, W / 2, e.y - PLATEAU * k / 2, -0.035, 0.015).userData.etage = e.numero;
  const led = matiere("#eefbff", { emissive: 0xd8f6ff, emissiveIntensity: 0.9 });
  if (!d.sobre) for (const x of [0.03, W - 0.03]) piece(groupe, led, 0.025, H * 0.62, 0.04, x, H * 0.55, -Math.min(0.5, d.profondeur * 0.25), 0.01);
  // Balconnets : de quoi poser des flacons debout ; le plus bas, plus haut, pour les bouteilles.
  const n = THREE.MathUtils.clamp(Math.round(H / 2.3), 2, 6);
  const lb = W - 0.34, pb = Math.max(0.35, (d.recul || 0.6) - 0.14);
  for (let i = 0; i < n; i++) {
    const hb = i === 0 ? 0.62 : 0.42;
    const g = new THREE.Group();
    piece(g, clair(0.45), lb, 0.03, pb, 0, 0.015, -pb / 2, 0.01);
    piece(g, clair(0.4), lb, hb - 0.03, 0.03, 0, (hb + 0.03) / 2, -pb + 0.015, 0.012);
    for (const s of [-1, 1]) piece(g, clair(0.32), 0.03, hb - 0.03, pb - 0.03, s * (lb / 2 - 0.015), (hb + 0.03) / 2, -(pb - 0.03) / 2, 0.01);
    piece(g, brosse(), lb + 0.02, 0.05, 0.05, 0, hb, -pb + 0.02, 0.015);
    g.position.set(L / 2, ep + 0.25 + (H - 1.05) * i / (n - 1), -0.07);
    battant.add(g);
  }
}

// --- Fiches d'appareil (même forme que /api/etat) ----------------------------------------------------

/** Identifiants des boîtes en grille connues (galerie : exemples ; logiciel : état courant). */
function boitesConnues() {
  const b = Object.values(globalThis.etat?.boites || {});
  return b.filter((x) => x.genre === "grille" && !x.falcon && !x.sachet && !x.lames).map((x) => x.id);
}

/** Construit une fiche d'appareil : blocs (étages, tiroirs ou clayettes) et places, remplies en partie. */
export function ficheAppareil({ id, nom, type, genre, temperature, blocs, dimensions = [] }) {
  const ids = boitesConnues();
  let n = 0, places = 0, boites = 0;
  for (const b of blocs) for (const l of b.lignes) l.groupes = l.groupes.map((g) => g.map((p) => {
    places++;
    if (!p.remplie || !ids.length) return { adresse: p.adresse };
    boites++;
    return { adresse: p.adresse, boite: ids[n++ % ids.length] };
  }));
  return { id, nom, type, genre, temperature, tags: [], blocs, places, boites, racks: [], rangees_tiroirs: null,
    description: { dimensions }, gabarit_boite: "GB01", colonnes_tiroirs: 1 };
}
const rempli = (i, part) => ((i * 7) % 10) / 10 < part;

/**
 * Congélateur à tiroirs intégrés : tiroirs rangées × colonnes, places boîtes par tiroir (rangées sur
 * deux couches dès 4 boîtes). Le caisson se dimensionne d'après les tiroirs.
 */
export function ficheTiroirs({ id = "AP-T20", nom = "Congélateur −20", tiroirs = 5, colonnes = 2, places = 9, remplissage = 0.6,
  temperature = "-20 °C", dimensions = [] } = {}) {
  let i = 0;
  const lignes = Array.from({ length: tiroirs }, (_, r) => ({ libelle: `T${r * colonnes + 1}`,
    groupes: Array.from({ length: colonnes }, (_, c) => Array.from({ length: places }, (_, p) => ({
      adresse: `${nom}-1-${r * colonnes + c + 1}-${p + 1}`, remplie: rempli(i++, remplissage) }))) }));
  const fiche = ficheAppareil({ id, nom, type: "Congélateur à tiroirs", genre: "tiroirs", temperature, dimensions,
    blocs: [{ titre: ["Tiroirs"], entetes: Array(colonnes).fill(""), lignes }] });
  if (places === 9) fiche.rangees_tiroirs = lignes.map((l,r) => l.groupes.map((_,c) =>
    ({ numero:r*colonnes+c+1, largeur:1, couches:3 })));
  return fiche;
}

/** Réfrigérateur à clayettes : une clayette ouverte par étage, largeur en boîtes. */
export function ficheFrigo({ id = "AP-F4", nom = "Frigo +4", clayettes = 4, largeur = 4, remplissage = 0.55,
  temperature = "+4 °C", dimensions = [] } = {}) {
  let i = 0;
  const blocs = Array.from({ length: clayettes }, (_, c) => ({ titre: [`Clayette ${c + 1}`], entetes: [""],
    lignes: [{ libelle: "", groupes: [Array.from({ length: largeur }, (_, p) => ({ adresse: `${nom}-${c + 1}-${p + 1}`,
      remplie: rempli(i++, remplissage) }))] }] }));
  return ficheAppareil({ id, nom, type: "Réfrigérateur", genre: "vertical", temperature, dimensions, blocs });
}

/** Appareil complet à partir d'une fiche ; porte ouverte si demandé. */
export function appareilDepuisFiche(fiche, { ouverte = false } = {}) {
  const d = decrireAppareil(fiche), g = construireAppareil(d);
  if (ouverte) { d.porte.rotation.y = Math.PI * 0.62; if (d.poignee) d.poignee.rotation.x = 0.5; }
  g.userData.description = d;
  return g;
}

/**
 * Combiné : réfrigérateur posé sur un congélateur à tiroirs. Les deux caissons prennent la même
 * largeur, la même profondeur et la même isolation ; celui du haut n'a ni socle ni roulettes.
 */
export function construireCombine(ficheHaut, ficheBas, { ouvertHaut = false, ouvertBas = false } = {}) {
  let dh = decrireAppareil(ficheHaut), db = decrireAppareil(ficheBas);
  const dims = [Math.max(dh.largeur, db.largeur) * UNITE_CM, 0, Math.max(dh.profondeur, db.profondeur) * UNITE_CM];
  ficheHaut.description.dimensions = dims; ficheBas.description.dimensions = dims;
  dh = decrireAppareil(ficheHaut); db = decrireAppareil(ficheBas);
  const ep = Math.min(dh.ep, db.ep);
  for (const d of [dh, db]) Object.assign(d, { ep, coqueL: d.largeur + 2 * ep, coqueH: d.hauteur + 2 * ep, porteP: ep * 0.92 });
  db.rehausse = db.socle + ep - 0.36;
  dh.empile = true;
  // Le combiné garde une seule allure d'électroménager : même laque, même poignée, mêmes pieds.
  db.allureFrigo = true;
  const g = new THREE.Group();
  const bas = construireAppareil(db), haut = construireAppareil(dh);
  haut.position.y = db.hauteur + 2 * ep + 0.03;
  g.add(bas, haut);
  for (const [d, o] of [[dh, ouvertHaut], [db, ouvertBas]]) if (o) {
    d.porte.rotation.y = Math.PI * 0.62; if (d.poignee) d.poignee.rotation.x = 0.5;
  }
  g.userData = { haut: dh, bas: db };
  return g;
}

// --- Congélateur −80 °C coffre ----------------------------------------------------------------------

/**
 * Congélateur coffre : la caisse se dimensionne d'après ses paniers (compartiments × colonnes × rangées,
 * boîtes empilées par panier). Groupe froid à droite, pupitre à écran tactile en façade, couvercle épais
 * à charnières brossées, couvercles intérieurs en mousse, socle perforé à roulettes.
 */
export function construireCoffre({ nom = "ULT coffre", temperature = "-80 °C", compartiments = 2, colonnes = 4, rangees = 4,
  boites = 6, remplissage = 0.8, ouverture = 0, compartimentOuvert = 0, contenuFictif = true,
  dimensionsInterieures = null, statistiques = null } = {}) {
  const d = { nom, a: { temperature, places: statistiques?.places ?? compartiments * colonnes * rangees * boites,
    boites: statistiques?.boites ?? 0 } };
  const accent = accentFroid(d), coque = laque();
  const inox = matiere("#e4ebef", { roughness: 0.42, metalness: 0.12 }), joint = matiere("#2b3742", { roughness: 0.7 });
  const pas = BOITE.l + 0.14, hb = BOITE.h + 0.025;
  const lC = colonnes * pas + 0.1, pC = rangees * pas + 0.1, hC = boites * hb + 0.75;
  const ep = 0.75, sep = 0.3, lm = 3.2, socle = 0.9, roues = 0.13, R = 0.3;
  // La galerie garde ses paniers fictifs ; l'application peut demander une coque vide
  // dimensionnée sur son plan réel, sans fabriquer ni inventer de boîtes.
  const Li = !contenuFictif && dimensionsInterieures ? dimensionsInterieures.largeur : compartiments * lC + (compartiments - 1) * sep;
  const Pi = !contenuFictif && dimensionsInterieures ? dimensionsInterieures.profondeur : pC;
  const Hi = !contenuFictif && dimensionsInterieures ? dimensionsInterieures.hauteur : hC;
  const Ls = Li + 2 * ep, Lt = Ls + lm, Pt = Pi + 2 * ep, bas = -ep - socle + roues;
  const g = new THREE.Group();
  // Repère : x = 0 au bord gauche de la caisse, y = 0 au fond utile, z = 0 en façade.
  // Coque : flancs, façade, dos et fond de la caisse, puis bloc du groupe froid.
  // `facade` : la paroi avant et ce qu'elle porte, que l'atelier rend transparents pour montrer l'intérieur.
  const devant = (o) => { o.userData.facade = true; return o; };
  devant(piece(g, coque, Ls, Hi + ep, ep, Ls / 2, (Hi - ep) / 2, -ep / 2, 0.12));
  piece(g, coque, Ls, Hi + ep, ep, Ls / 2, (Hi - ep) / 2, -Pt + ep / 2, 0.12);
  piece(g, coque, ep, Hi + ep, Pi, ep / 2, (Hi - ep) / 2, -Pt / 2, 0.12);
  piece(g, coque, ep, Hi + ep, Pi, Ls - ep / 2, (Hi - ep) / 2, -Pt / 2, 0.08);
  piece(g, coque, Li, ep, Pi, Ls / 2, -ep / 2, -Pt / 2, 0.08);
  const bloc = pave(lm, Hi + ep + 0.9, Pt, coque, { rayon: R });
  bloc.position.set(Ls + lm / 2, (Hi - ep + 0.9) / 2, -Pt / 2); g.add(bloc);
  // Cuve claire et bord supérieur graphite (joint du couvercle).
  for (const [l, h, p, x, y, z] of [[Li, 0.02, Pi, ep + Li / 2, 0.01, -ep - Pi / 2], [Li, Hi, 0.02, ep + Li / 2, Hi / 2, -ep - 0.01],
    [Li, Hi, 0.02, ep + Li / 2, Hi / 2, -ep - Pi + 0.01], [0.02, Hi, Pi, ep + 0.01, Hi / 2, -ep - Pi / 2],
    [0.02, Hi, Pi, ep + Li - 0.01, Hi / 2, -ep - Pi / 2]]) (z === -ep - 0.01 ? devant : (o) => o)(piece(g, inox, l, h, p, x, y, z, 0));
  for (const [l, p, x, z] of [[Ls - 0.1, ep * 0.5, Ls / 2, -ep * 0.5], [Ls - 0.1, ep * 0.5, Ls / 2, -Pt + ep * 0.5],
    [ep * 0.5, Pt - 1.5 * ep, ep * 0.5, -Pt / 2], [ep * 0.5, Pt - 1.5 * ep, Ls - ep * 0.5, -Pt / 2]]) piece(g, joint, l, 0.04, p, x, Hi + 0.02, z, 0.02);
  // Socle : panneau blanc séparé par un joint, champ perforé sous le groupe froid, roulettes.
  const hs = socle - roues;
  piece(g, joint, Lt - 0.3, 0.035, 0.02, Lt / 2, -ep - 0.02, 0.005, 0.01);
  piece(g, coque, Lt - 0.04, hs - 0.06, Pt - 0.1, Lt / 2, -ep - hs / 2 - 0.03, -Pt / 2, 0.06);
  const lp = lm * 0.86, hp = (hs - 0.06) * 0.8;
  const perfore = new THREE.Mesh(new THREE.PlaneGeometry(lp, hp), new THREE.MeshStandardMaterial({ map: texturePerforee(lp, hp),
    transparent: true, roughness: 0.75 }));
  perfore.position.set(Ls + lm / 2, -ep - hs / 2 - 0.03, 0.025); g.add(perfore);
  // Grilles d'aération sur la façade et le flanc du groupe froid.
  const lg = lm * 0.7, hg = Hi * 0.42;
  const grille = new THREE.MeshStandardMaterial({ map: texturePerforee(lg, hg), transparent: true, roughness: 0.75 });
  const gf = new THREE.Mesh(new THREE.PlaneGeometry(lg, hg), grille); gf.position.set(Ls + lm / 2, hg / 2 + 0.1, 0.002); g.add(gf);
  const gc = new THREE.Mesh(new THREE.PlaneGeometry(Pt * 0.6, hg), new THREE.MeshStandardMaterial({ map: texturePerforee(Pt * 0.6, hg),
    transparent: true, roughness: 0.75 }));
  gc.rotation.y = Math.PI / 2; gc.position.set(Lt + 0.002, hg / 2 + 0.1, -Pt / 2); g.add(gc);
  const noir = matiere("#11181f", { roughness: 0.85 }), chape = matiere("#9aa6ae", { metalness: 0.8, roughness: 0.3 });
  for (const x of [0.4, Lt - 0.4]) for (const z of [-0.4, -Pt + 0.4]) {
    const roue = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 20), noir);
    roue.rotation.x = Math.PI / 2; roue.position.set(x, bas - 0.07, z); g.add(roue);
    piece(g, chape, 0.09, 0.05, 0.08, x, bas - 0.02, z, 0.015);
  }
  // Pupitre : cadre d'accent, écran tactile, nom, bouton de veille à anneau lumineux, lecteur de badge.
  const le = Math.min(2.2, lm * 0.7), he = le * 0.64, xe = Ls + lm / 2, ye = Hi + 0.9 - he / 2 - 0.55, z = 0;
  piece(g, matiere(accent, { roughness: 0.3, metalness: 0.3 }), le + 0.3, he + 0.3, 0.05, xe, ye, z + 0.005, 0.16);
  piece(g, graphite(), le + 0.24, he + 0.24, 0.07, xe, ye, z + 0.015, 0.13);
  const ecran = new THREE.Mesh(new THREE.PlaneGeometry(le, he), new THREE.MeshBasicMaterial({ map: textureEcran(d, accent, le, he), toneMapped: false }));
  ecran.position.set(xe, ye, z + 0.052); g.add(ecran);
  const reflet = new THREE.Mesh(new THREE.PlaneGeometry(le + 0.16, he + 0.16), new THREE.MeshBasicMaterial({ map: textureReflet(),
    transparent: true, depthWrite: false }));
  reflet.position.set(xe, ye, z + 0.056); g.add(reflet);
  const ln = Math.min(Ls * 0.5, 4), hn = Math.min(0.55, ln * 0.16);
  const nomP = new THREE.Mesh(new THREE.PlaneGeometry(ln, hn), new THREE.MeshBasicMaterial({ map: textureNom(d, ln, hn), transparent: true }));
  nomP.position.set(Ls / 2, Hi * 0.62, 0.003); g.add(devant(nomP));
  const bouton = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.03, 28), graphite());
  bouton.rotation.x = Math.PI / 2; bouton.position.set(xe - le / 2 + 0.07, ye - he / 2 - 0.3, 0.015); g.add(bouton);
  const anneauLed = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.012, 8, 32), new THREE.MeshBasicMaterial({ color: accent, toneMapped: false }));
  anneauLed.position.set(xe - le / 2 + 0.07, ye - he / 2 - 0.3, 0.032); g.add(anneauLed);
  piece(g, graphite(), 0.32, 0.2, 0.025, xe + le / 2 - 0.16, ye - he / 2 - 0.3, 0.012, 0.05);
  // Paniers : cornières inox, fond, anse ; boîtes empilées, toutes du modèle courant.
  const ids = contenuFictif ? boitesConnues() : [];
  const metal = matiere("#c9d1d6", { metalness: 0.75, roughness: 0.3 });
  let nb = 0;
  for (let c = 0; contenuFictif && c < compartiments; c++) {
    const x0 = ep + c * (lC + sep) + 0.05;
    if (c > 0) piece(g, matiere("#cfd5d9", { roughness: 0.95 }), sep, Hi - 0.1, Pi, x0 - 0.05 - sep / 2, (Hi - 0.1) / 2, -ep - Pi / 2, 0.04);
    for (let i = 0; i < colonnes; i++) for (let j = 0; j < rangees; j++) {
      const p = new THREE.Group();
      const n = Math.max(1, Math.round(boites * remplissage) - ((i * 3 + j + c) % 3 === 0 ? 1 : 0));
      const hpan = boites * hb + 0.06;
      for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) piece(p, metal, 0.04, hpan, 0.04, sx * (pas / 2 - 0.09), hpan / 2, sz * (pas / 2 - 0.09), 0.008);
      piece(p, metal, pas - 0.14, 0.03, pas - 0.14, 0, 0.015, 0, 0.008);
      piece(p, metal, pas * 0.5, 0.04, 0.04, 0, hpan + 0.22, 0, 0.015);
      for (const s of [-1, 1]) piece(p, metal, 0.04, 0.24, 0.04, s * pas * 0.25, hpan + 0.1, 0, 0.01);
      for (let b = 0; b < n; b++) {
        const y = 0.035 + b * hb + BOITE.h / 2;
        if (!ids.length) break;
        const modele = globalThis.etat.boites[ids[(nb + b) % ids.length]];
        const boite = construireBoite({ ...modele, id: `coffre-${c}-${i}-${j}-${b}` });
        boite.position.y = y - (BOITE.h - hauteurBoiteFermee(modele)) / 2; p.add(boite);
      }
      nb++;
      p.position.set(x0 + pas * (i + 0.5), 0.02, -ep - 0.05 - pas * (j + 0.5));
      g.add(p);
    }
    // Couvercle intérieur en mousse, avec sa prise, sauf sur le compartiment ouvert.
    if (c !== compartimentOuvert) {
      piece(g, matiere("#d4d9dc", { roughness: 0.95 }), lC - 0.04, 0.32, Pi - 0.04, x0 - 0.05 + lC / 2, Hi - 0.16, -ep - Pi / 2, 0.08);
      piece(g, graphite(), lC * 0.3, 0.08, 0.16, x0 - 0.05 + lC / 2, Hi + 0.04, -ep - 0.5, 0.04);
    }
  }
  if (contenuFictif) d.a.boites = nb;
  // Couvercle : épais, grands arrondis, poignée graphite sur toute la façade avec un liseré d'accent,
  // joint sombre dessous, charnières brossées à l'arrière.
  const pivot = new THREE.Group();
  pivot.position.set(0, Hi + 0.04, -Pt);
  g.add(pivot);
  const cv = new THREE.Group(); pivot.add(cv);
  piece(cv, coque, Ls - 0.04, 0.9, Pt, Ls / 2, 0.45, Pt / 2, 0.28);
  piece(cv, matiere("#e4ebef", { roughness: 0.6 }), Ls - 2 * ep, 0.05, Pt - 2 * ep, Ls / 2, -0.02, Pt / 2, 0.03);
  piece(cv, graphite(), Ls * 0.72, 0.22, 0.2, Ls / 2, 0.3, Pt + 0.08, 0.08);
  piece(cv, matiere(accent, { roughness: 0.3, metalness: 0.3 }), Ls * 0.72 - 0.1, 0.035, 0.02, Ls / 2, 0.43, Pt + 0.18, 0.01);
  for (const u of [0.15, 0.85]) {
    piece(g, brosse(), 0.5, 0.24, 0.18, Ls * u, Hi + 0.1, -Pt - 0.06, 0.03);
    const axe = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.6, 20), brosse());
    axe.rotation.z = Math.PI / 2; axe.position.set(Ls * u, Hi + 0.1, -Pt - 0.12); g.add(axe);
  }
  pivot.rotation.x = -ouverture;
  // Recentrer sur le sol : le bas des roulettes à y = 0.
  const groupe = new THREE.Group();
  g.position.y = -(bas - 0.13);
  groupe.add(g);
  groupe.userData = { description: d, couvercle: pivot,
    interieur: { x: ep, y: g.position.y, z: -ep, largeur: Li, profondeur: Pi, hauteur: Hi } };
  return groupe;
}

// --- Aperçus de la galerie ---------------------------------------------------------------------------

function rangee(objets, ecart = 1.2) {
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
  // Deux configurations : 5 tiroirs de 6 boîtes, fermé ; 4 rangées de 2 tiroirs de 4 boîtes, ouvert.
  "moins-20": (ex, options = {}) => options.miniature ? appareilDepuisFiche(ficheTiroirs({ id: "AP-T20a", nom: "Congélateur −20" })) : rangee([
    appareilDepuisFiche(ficheTiroirs({ id: "AP-T20a", nom: "Congélateur −20" })),
    appareilDepuisFiche(ficheTiroirs({ id: "AP-T20b", nom: "Biobanque −20", tiroirs: 4, colonnes: 2, places: 4 }), { ouverte: true }),
  ]),
  // 4 clayettes de 4 boîtes, fermé puis ouvert ; 3 clayettes de 6 boîtes, ouvert.
  "frigo-4": (ex, options = {}) => options.miniature ? appareilDepuisFiche(ficheFrigo({ id: "AP-F4a" })) : rangee([
    appareilDepuisFiche(ficheFrigo({ id: "AP-F4a" })),
    appareilDepuisFiche(ficheFrigo({ id: "AP-F4b" }), { ouverte: true }),
    appareilDepuisFiche(ficheFrigo({ id: "AP-F4c", nom: "Frigo milieux", clayettes: 3, largeur: 6 }), { ouverte: true }),
  ]),
  "combine": (ex, options = {}) => options.miniature
    ? construireCombine(ficheFrigo({ id: "AP-Ca", nom: "Combiné +4", clayettes: 3, largeur: 3 }),
      ficheTiroirs({ id: "AP-Cb", nom: "Combiné −20", tiroirs: 3, colonnes: 3, places: 4 })) : rangee([
    construireCombine(ficheFrigo({ id: "AP-Ca", nom: "Combiné +4", clayettes: 3, largeur: 3 }),
      ficheTiroirs({ id: "AP-Cb", nom: "Combiné −20", tiroirs: 3, colonnes: 3, places: 4 })),
    construireCombine(ficheFrigo({ id: "AP-Cc", nom: "Combiné +4", clayettes: 3, largeur: 3 }),
      ficheTiroirs({ id: "AP-Cd", nom: "Combiné −20", tiroirs: 3, colonnes: 3, places: 4 }),
      { ouvertHaut: true, ouvertBas: true }),
  ]),
  "moins-80-coffre": (ex, options = {}) => options.miniature ? construireCoffre()
    : rangee([construireCoffre(), construireCoffre({ ouverture: 1.4, compartiments: 3, colonnes: 3 })], 1.6),
};
