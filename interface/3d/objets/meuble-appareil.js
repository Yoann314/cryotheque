/* Enveloppe 3D des appareils « à plateaux » (genre paillasse) selon leur forme choisie :
 * étagère sur pieds, étagère murale, paillasse, placard à rideaux, armoire à produits, incubateur.
 *
 * Le contenu (plateaux, boîtes, places libres) est dessiné par appareil.js comme pour toute
 * étagère : ici, seulement ce qui l'entoure. Rien n'est cliquable, rien ne cache les clics.
 * Repère de l'appareil : contenu en x ∈ [0, W], y ∈ [0, H], z ∈ [−D, 0] ; le sol est à
 * y = −0,36 − d.rehausse. Une unité ≈ 13 cm.
 */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, matiere, pave } from "../outils.js";
import { UNITE_CM } from "../dimensions.js";
import { creerEffetFroid } from "../froid.js";
import { etagereFil, etagereMurale, paillasse, textureArmoire } from "./meubles.js";
import { textureEcran, textureNom, textureReflet } from "./congelateur.js";
import { facePorte } from "./decor-porte.js";

const traduireTexte = (texte) => (typeof globalThis.traduire === "function" ? globalThis.traduire(texte) : texte);

/** Épaisseur de paroi et socle (en unités) de chaque forme ; lus par plan-appareil.js. */
export const GABARITS_MEUBLES = {
  etagere: { ep: 0, socle: 0.36 },
  etagere_murale: { ep: 0, socle: 0.36 },
  paillasse: { ep: 0.12, socle: 0.36 },
  placard: { ep: 0.16, socle: 0.62 },
  armoire: { ep: 0.3, socle: 0.62 },
  incubateur: { ep: 0.42, socle: 0.36 },
};

/** Pavé donné par ses bornes. */
function bloc(groupe, mat, x0, x1, y0, y1, z0, z1, rayon = 0) {
  const p = pave(Math.abs(x1 - x0), Math.abs(y1 - y0), Math.abs(z1 - z0), mat, { rayon });
  p.position.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  groupe.add(p);
  return p;
}

/** Plateaux : matière selon la forme (grillage chromé, mélaminé, inox perforé). */
export function matierePlateau(allure) {
  if (allure === "paillasse" || allure === "placard" || allure === "armoire") return matiere("#e6e8e6", { roughness: 0.55 });
  if (allure === "incubateur") return matiere("#cfd5d9", { roughness: 0.32, metalness: 0.8 });
  return matiere("#c9d0d5", { roughness: 0.3, metalness: 0.85 });
}

/**
 * Étagère sur pieds, étagère murale et paillasse : exactement les modèles de la galerie, vides,
 * à la taille de l'appareil. Leurs plateaux sont les surfaces de dépôt des étages (d.etages[].y) :
 * appareil.js ne dessine alors pas de plateau en plus. Renvoie vrai si le modèle a été posé.
 */
function modeleGalerie(groupe, d, allure) {
  const W = d.largeur, D = d.profondeur, sol = -0.36 - d.rehausse, cm = (y) => (y - sol) * UNITE_CM;
  const l = W * UNITE_CM, p = D * UNITE_CM;
  let modele;
  if (allure === "etagere") {
    // Dessus du grillage 0,47 cm au-dessus de la hauteur nominale du plateau.
    // Les montants s'arrêtent à la dernière tablette : le dessus de l'étagère est un étage à part entière.
    const ys = d.etages.map((e) => cm(e.y) - 0.47);
    modele = etagereFil({ l, p, h: Math.max(...ys) + 3, garnie: false, ys, separes: d.piecesSeparees });
  } else if (allure === "etagere_murale") {
    // Dessus de la tablette 1 cm au-dessus de sa cote ; le fond (crémaillères) contre l'arrière.
    // Petit pan de mur derrière l'étagère murale seulement (les autres appareils n'en ont pas).
    modele = etagereMurale({ l, p: Math.max(10, p - 1.5), garnie: false, mur: true,
      ys: d.etages.map((e) => cm(e.y) - 1) });
    modele.position.z = -p / UNITE_CM;
  } else if (allure === "paillasse") {
    const [plan, ...tablettes] = d.etages;
    // Paillasse tout inox. La goulotte à prises (12 cm) est derrière la dernière rangée de cases :
    // le plan est plus profond d'autant, pour que rien ne se pose dans la goulotte.
    const GOULOTTE = 12;
    modele = paillasse({ l, p: p + GOULOTTE, h: cm(plan.y), garnie: false, inox: true,
      etageres: tablettes.map((e) => cm(e.y) - 1),
      profondeurs: tablettes.map((e) => (D - (e.recul || 0)) * UNITE_CM + 1 + GOULOTTE) });
  } else return false;
  modele.position.y = sol;
  modele.traverse((o) => { if (o.isMesh) { o.receiveShadow = true; o.raycast = () => {}; } });
  // Les tablettes séparées rejoignent l'appareil, au même endroit : le modèle n'est que déplacé, jamais tourné.
  for (const n of modele.children.filter((o) => o.userData.niveau !== undefined)) {
    n.position.add(modele.position);
    n.userData.etage = d.etages[n.userData.niveau]?.numero;
    groupe.add(n);
  }
  groupe.add(modele);
  d.surfacesFournies = true;
  return true;
}

export function habillerMeuble(groupe, d) {
  const W = d.largeur, H = d.hauteur, D = d.profondeur, ep = d.ep, sol = -0.36 - d.rehausse;
  const allure = d.allure || "etagere";
  const haut = H + 0.12;
  if (modeleGalerie(groupe, d, allure)) return;
  // Meubles fermés : flancs, dessus, fond et socle autour du contenu. Leurs portes (ou rideaux) sont
  // fermées au repos et s'ouvrent comme celles des frigos quand on entre dans l'appareil :
  // d.animerPorte(v), v de 0 (fermé) à 1 (ouvert), est appelé par vue3d.js à chaque image.
  const couleurs = {
    placard: ["#e4e6e8", "#e4e6e8"],
    armoire: ["#c9cdce", "#e9a800"],
    incubateur: ["#f3f4f2", "#f3f4f2"],
  }[allure] || ["#e4e6e8", "#e4e6e8"];
  const caisse = allure === "incubateur"
    ? new THREE.MeshPhysicalMaterial({ color: couleurs[0], roughness: 0.3, clearcoat: 0.6, clearcoatRoughness: 0.25 })
    : matiere(couleurs[0], { roughness: 0.5, metalness: 0.1 });
  const dessus = haut + 0.1, CMu = 1 / UNITE_CM;
  bloc(groupe, caisse, -ep, 0, -0.02, dessus, -D - ep, 0.02, 0.03);
  bloc(groupe, caisse, W, W + ep, -0.02, dessus, -D - ep, 0.02, 0.03);
  bloc(groupe, caisse, -ep, W + ep, dessus, dessus + ep, -D - ep, 0.02, 0.03);
  const fond = allure === "incubateur" ? matiere("#d5dbdf", { metalness: 0.85, roughness: 0.27 }) : caisse;
  bloc(groupe, fond, 0, W, -0.02, dessus, -D - ep, -D - 0.04);
  bloc(groupe, matiere(allure === "armoire" ? "#3a4046" : "#5a6168", { roughness: 0.6 }), -ep, W + ep, sol, -0.02, -D - ep, -0.06);
  const portes = [];                       // { objet, angle } : pivots qui tournent de 0 à angle
  let autreAnimation = null;
  const cibleClic = { type: "porte_appareil", id: d.id, texte: `Ouvrir ou fermer ${d.nom}` };
  const pivotPorte = (x, z, angle) => {
    const pivot = new THREE.Group(); pivot.position.set(x, 0, z); groupe.add(pivot);
    portes.push({ objet: pivot, angle });
    return pivot;
  };
  const hauteurPorte = dessus + ep - sol - 0.1, basPorte = sol + 0.08;
  if (allure === "incubateur") {
    // Comme l'incubateur à CO₂ de la galerie : cuve inox, joint gris autour de l'ouverture, porte
    // intérieure vitrée, porte pleine laquée à bandeau graphite et écran (37 °C · 5 % CO₂ · 93 % HR).
    const inox = matiere("#d5dbdf", { metalness: 0.85, roughness: 0.27 });
    bloc(groupe, inox, -0.006, 0.018, -0.018, dessus - 0.02, -D, 0);
    bloc(groupe, inox, W - 0.018, W + 0.006, -0.018, dessus - 0.02, -D, 0);
    bloc(groupe, inox, 0, W, dessus - 0.02, dessus, -D, 0);
    const gris = matiere("#9ea6ac", { roughness: 0.7 });
    for (const [x0, x1, y0, y1] of [[-0.12, W + 0.12, -0.17, -0.05], [-0.12, W + 0.12, dessus, dessus + 0.12],
      [-0.12, 0, -0.05, dessus], [W, W + 0.12, -0.05, dessus]]) bloc(groupe, gris, x0, x1, y0, y1, 0.021, 0.06);
    // Porte intérieure vitrée (charnière à droite de l'ouverture).
    const vitre = pivotPorte(W + 0.02, 0.08, 1.75);
    const verre = new THREE.Mesh(new THREE.BoxGeometry(W + 0.04, dessus + 0.1, 0.05), new THREE.MeshPhysicalMaterial({
      color: "#e3f1f4", roughness: 0.04, transparent: true, opacity: 0.22, clearcoat: 1, depthWrite: false }));
    verre.position.set(-(W + 0.04) / 2, (dessus - 0.05) / 2, 0.03);
    vitre.add(verre);
    for (const [lw, hw, x, y] of [[W + 0.06, 0.1, -(W + 0.04) / 2, -0.07], [W + 0.06, 0.1, -(W + 0.04) / 2, dessus + 0.03],
      [0.1, dessus, -W - 0.03, dessus / 2 - 0.02], [0.1, dessus, -0.01, dessus / 2 - 0.02]]) {
      const cadre = pave(lw, hw, 0.08, inox); cadre.position.set(x, y, 0.03); vitre.add(cadre);
    }
    const loquet = pave(0.17, 0.7, 0.17, matiere("#41484e", { roughness: 0.5 }), { rayon: 0.03 });
    loquet.position.set(-W + 0.1, dessus / 2, 0.12); vitre.add(loquet);
    // Porte pleine, charnière à droite.
    const largeurPorte = W + 2 * ep;
    const exterieure = pivotPorte(W + ep, 0.33, 1.9);
    const porte = pave(largeurPorte, hauteurPorte, 0.36, caisse, { rayon: 0.08 });
    porte.position.set(-largeurPorte / 2, basPorte + hauteurPorte / 2, 0.18);
    // Façade comme celle des congélateurs : écran tactile épuré dans un cadre à liseré d'accent,
    // nom de l'appareil écrit sur la porte juste au-dessus.
    const accent = "#0d9488", zf = 0.36;
    const le = THREE.MathUtils.clamp(largeurPorte * 0.44, 1.1, 2.2), he = le * 0.64;
    const xe = -largeurPorte / 2 + 0.1, ye = basPorte + hauteurPorte * 0.66;
    const cadreAccent = pave(le + 0.3, he + 0.3, 0.05, matiere(accent, { roughness: 0.3, metalness: 0.3 }), { rayon: 0.16 });
    cadreAccent.position.set(xe, ye, zf + 0.005);
    const cadreSombre = pave(le + 0.24, he + 0.24, 0.07, matiere("#222b33", { roughness: 0.42, metalness: 0.35 }), { rayon: 0.13 });
    cadreSombre.position.set(xe, ye, zf + 0.015);
    const t = Number.parseFloat(String(d.a?.temperature || "").replace("−", "-").replace(",", "."));
    const fiche = { ...d, a: { ...d.a, temperature: Number.isFinite(t) && t > 20 ? d.a.temperature : "37 °C" } };
    const ecran = new THREE.Mesh(new THREE.PlaneGeometry(le, he), new THREE.MeshBasicMaterial({
      map: textureEcran(fiche, accent, le, he, { tuiles: [["CO₂", "5,0 %", 0.5], [traduireTexte("Humidité"), "93 %", 0.93]] }),
      toneMapped: false }));
    ecran.position.set(xe, ye, zf + 0.052);
    const reflet = new THREE.Mesh(new THREE.PlaneGeometry(le + 0.16, he + 0.16),
      new THREE.MeshBasicMaterial({ map: textureReflet(), transparent: true, depthWrite: false }));
    reflet.position.set(xe, ye, zf + 0.056); reflet.raycast = () => {};
    const ln = Math.min(largeurPorte * 0.8, le + 0.8), hn = Math.min(0.72, ln * 0.2);
    const nom = new THREE.Mesh(new THREE.PlaneGeometry(ln, hn),
      new THREE.MeshBasicMaterial({ map: textureNom(d, ln, hn, "INCUBATEUR CO₂"), transparent: true }));
    nom.position.set(xe, ye + he / 2 + 0.15 + hn / 2 + 0.06, zf + 0.003);
    const poignee = pave(0.12, 2.6, 0.18, matiere("#bfc6cc", { metalness: 0.85, roughness: 0.25 }), { rayon: 0.04 });
    poignee.position.set(-largeurPorte + 0.17, basPorte + hauteurPorte * 0.52, 0.42);
    const joint = pave(largeurPorte - 0.4, hauteurPorte - 0.4, 0.04, matiere("#b7bec3", { roughness: 0.7 }));
    joint.position.set(-largeurPorte / 2, porte.position.y, -0.01);
    const { pieces } = facePorte(d, exterieure, -largeurPorte, basPorte, largeurPorte, hauteurPorte, 0.36);
    pieces.ecran.groupe.add(cadreAccent, cadreSombre, ecran, reflet);
    pieces.nom.groupe.add(nom);
    pieces.ecran.cadre = { x: xe, y: ye, l: le + 0.3, h: he + 0.3 };
    pieces.nom.cadre = { x: xe, y: nom.position.y, l: ln, h: hn };
    exterieure.add(porte, poignee, joint);
    for (const x of [0.35, W - 0.35]) for (const z of [-0.4, -D + 0.4]) {
      const pied = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.17, 0.12, 16), matiere("#30363b", { roughness: 0.6 }));
      pied.position.set(x, sol - 0.02, z); groupe.add(pied);
    }
    // La porte vitrée s'ouvre un peu après la porte pleine.
    vitre.userData.vitre = true;
    // L'air chaud et saturé d'eau s'échappe en buée quand on ouvre la vitre.
    d.buee = creerEffetFroid(groupe, "vapeur", { x: W / 2, y: dessus * 0.4, z: 0.45, largeur: W, hauteur: dessus, sol });
    autreAnimation = (v, ouverture = 0) => { vitre.rotation.y = 1.75 * Math.min(v, ouverture); };
  } else if (allure === "armoire") {
    // Armoire de sécurité de la galerie : corps gris, deux portes jaunes à étiquette « liquides
    // inflammables », poignées encastrées, serrure, manchons de ventilation sur le toit.
    const jaune = matiere(couleurs[1], { roughness: 0.4, metalness: 0.15 });
    const sombre = matiere("#2b2f33", { roughness: 0.6 });
    const demi = (W + 2 * ep) / 2 - 0.03;
    for (const [x, sens] of [[-ep, 1], [W + ep, -1]]) {
      const pivot = pivotPorte(x, 0.06, sens * -1.75);
      const xc = sens * demi / 2;
      const porte = pave(demi, hauteurPorte, 0.23, jaune, { rayon: 0.04 });
      porte.position.set(xc, basPorte + hauteurPorte / 2, 0.12);
      const rainure = pave(demi - 0.45, 0.09, 0.03, sombre);
      rainure.position.set(xc, basPorte + hauteurPorte - 0.3, 0.24);
      const etiquetteArmoire = new THREE.Mesh(new THREE.PlaneGeometry(34 * CMu, 26 * CMu),
        new THREE.MeshStandardMaterial({ map: textureArmoire("inflammables", 34, 26), transparent: true, roughness: 0.5 }));
      etiquetteArmoire.position.set(xc, basPorte + hauteurPorte * 0.62, 0.236);
      const xp = sens * (demi - 0.38);
      const creux = pave(0.27, 1.7, 0.06, sombre, { rayon: 0.04 });
      creux.position.set(xp, basPorte + hauteurPorte * 0.48, 0.22);
      const barre = pave(0.12, 1.4, 0.09, matiere("#bfc5c9", { metalness: 0.8, roughness: 0.3 }), { rayon: 0.03 });
      barre.position.set(xp, basPorte + hauteurPorte * 0.48, 0.26);
      pivot.add(porte, rainure, etiquetteArmoire, creux, barre);
      if (sens < 0) {
        const serrure = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.085, 0.08, 20), matiere("#e8ecef", { metalness: 1, roughness: 0.15 }));
        serrure.rotation.x = Math.PI / 2; serrure.position.set(xp, basPorte + hauteurPorte * 0.48 + 1.15, 0.27);
        pivot.add(serrure);
      }
    }
    for (const x of [W * 0.3, W * 0.7]) {
      const manchon = new THREE.Mesh(new THREE.CylinderGeometry(0.29, 0.29, 0.46, 24), matiere("#9aa1a6", { metalness: 0.6, roughness: 0.35 }));
      manchon.position.set(x, dessus + ep + 0.23, -D * 0.6); groupe.add(manchon);
    }
    for (const x of [W * 0.3, W * 0.7]) bloc(groupe, matiere("#1c2024", { roughness: 0.8 }), x - 0.75, x + 0.75, sol + 0.1, sol + 0.4, -0.06, -0.03);
  } else {
    // Placard à rideaux : deux rideaux de lamelles qui partent du milieu et s'escamotent le long des
    // flancs, avec leur profil de tête en aluminium (serrure à droite), comme dans la galerie.
    const r = 4 * CMu, z0 = 0.0, pas = 2.3 * CMu, S0 = W / 2 - r - 0.02, arc = Math.PI * r / 2;
    const yb = -0.02, ht = dessus - 0.06 - yb, n = Math.ceil(S0 / pas) + 1;
    const lame = new THREE.BoxGeometry(pas * 0.94, ht, 0.8 * CMu);
    const matLame = matiere("#dfe3e6", { roughness: 0.38, metalness: 0.25 });
    const rideaux = [];
    for (const sens of [1, -1]) {
      const lot = new THREE.InstancedMesh(lame, matLame, n);
      cliquable(lot, cibleClic);
      const tete = new THREE.Group(); groupe.add(tete);
      const profil = pave(pas * 1.2, ht, 2.4 * CMu, matiere("#bfc6cc", { metalness: 0.85, roughness: 0.25 }));
      profil.position.set(-sens * 0.015, yb + ht / 2, 0.6 * CMu);
      const prise = pave(0.8 * CMu, ht * 0.4, 1 * CMu, matiere("#8b949b", { metalness: 0.8, roughness: 0.3 }));
      prise.position.set(-sens * pas * 0.45, yb + ht * 0.55, 1.6 * CMu);
      tete.add(profil, prise);
      if (sens > 0) {
        const serrure = new THREE.Mesh(new THREE.CylinderGeometry(0.9 * CMu, 0.9 * CMu, CMu, 20), matiere("#e8ecef", { metalness: 1, roughness: 0.15 }));
        serrure.rotation.x = Math.PI / 2; serrure.position.set(0, yb + ht * 0.55, 1.9 * CMu); tete.add(serrure);
      }
      groupe.add(lot);
      rideaux.push({ sens, lot, tete });
    }
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), un = new THREE.Vector3(1, 1, 1), axe = new THREE.Vector3(0, 1, 0);
    const placer = (t, sens) => {
      let x, z, a;
      if (t <= S0) { x = t; z = z0; a = 0; }
      else if (t <= S0 + arc) { const f = (t - S0) / r; x = S0 + r * Math.sin(f); z = z0 - r + r * Math.cos(f); a = f; }
      else { x = S0 + r; z = z0 - r - (t - S0 - arc); a = Math.PI / 2; }
      return [W / 2 + sens * (x + pas / 2), z, sens * a];
    };
    let derniere = -1;
    autreAnimation = (v) => {
      if (Math.abs(v - derniere) < 1e-4) return;
      derniere = v;
      for (const { sens, lot, tete } of rideaux) {
        for (let j = 0; j < n; j++) {
          const [x, z, a] = placer(j * pas + v * S0, sens);
          q.setFromAxisAngle(axe, a);
          m4.compose(new THREE.Vector3(x, yb + ht / 2, z), q, un);
          lot.setMatrixAt(j, m4);
        }
        lot.instanceMatrix.needsUpdate = true;
        lot.computeBoundingSphere();
        const [xt, zt, at] = placer(v * S0, sens);
        tete.position.set(xt, 0, zt); tete.rotation.y = at;
      }
    };
    autreAnimation(0);
  }
  // Un clic sur une porte (ou un rideau) ouvre ou referme l'appareil, comme pour un frigo.
  for (const { objet } of portes) objet.traverse((o) => { if (o.isMesh) cliquable(o, objet.userData.vitre ? { type:"vitre_incubateur", id:d.id, texte:"Ouvrir ou fermer la vitre" } : cibleClic); });
  d.animerPorte = (v, vitre) => {
    for (const { objet, angle } of portes) objet.rotation.y = angle * v;
    autreAnimation?.(v, vitre);
  };
  d.animerPorte(0);
}
