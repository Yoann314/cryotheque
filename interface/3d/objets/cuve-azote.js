/* Cuve d'azote cylindrique et ses portoirs. */
import * as THREE from "../../lib/three.module.min.js";
import { construireTiroir } from "./rack.js";
import { creerEffetFroid } from "../froid.js";
import { cliquable, matiere, panneau, teintesTheme, pave, piece, temperatureAffichee, toile } from "../outils.js";

const dire = (texte) => (typeof globalThis.traduire === "function" ? globalThis.traduire(texte) : texte);

/** Inox brossé : stries fines horizontales et reflets doux, répétés autour du fût. */
function textureBrossee() {
  const tex = toile("inox-brosse", 256, 256, (g) => {
    g.fillStyle = "#cfd4d8"; g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 1400; i++) {
      const y = Math.random() * 256, c = 195 + Math.random() * 40;
      g.strokeStyle = `rgba(${c},${c + 3},${c + 6},${0.05 + Math.random() * 0.08})`;
      g.lineWidth = 0.3 + Math.random() * 0.6;
      g.beginPath(); g.moveTo(0, y); g.lineTo(256, y + (Math.random() - 0.5) * 1.5); g.stroke();
    }
  });
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.repeat.set(4, 6);
  return tex;
}

/** Cadran de manomètre : fond blanc, graduations, zone rouge, aiguille noire. */
function textureCadran() {
  return toile("manometre-ln2", 256, 256, (g) => {
    const c = 128;
    g.fillStyle = "#fbfbf8"; g.beginPath(); g.arc(c, c, 124, 0, Math.PI * 2); g.fill();
    const a0 = Math.PI * 0.75, a1 = Math.PI * 2.25;
    g.strokeStyle = "#d33"; g.lineWidth = 9; g.beginPath(); g.arc(c, c, 100, a0 + (a1 - a0) * 0.82, a1); g.stroke();
    g.strokeStyle = "#1c1c1c";
    for (let i = 0; i <= 40; i++) {
      const a = a0 + (a1 - a0) * i / 40, l = i % 5 ? 8 : 16;
      g.lineWidth = i % 5 ? 1.5 : 3;
      g.beginPath(); g.moveTo(c + Math.cos(a) * 108, c + Math.sin(a) * 108);
      g.lineTo(c + Math.cos(a) * (108 - l), c + Math.sin(a) * (108 - l)); g.stroke();
    }
    g.fillStyle = "#1c1c1c"; g.font = "600 20px system-ui, sans-serif"; g.textAlign = "center";
    for (let i = 0; i <= 8; i += 2) {
      const a = a0 + (a1 - a0) * i / 8;
      g.fillText(String(i / 2), c + Math.cos(a) * 74, c + Math.sin(a) * 74 + 7);
    }
    g.font = "600 17px system-ui, sans-serif"; g.fillText("bar", c, c + 50);
    const an = a0 + (a1 - a0) * 0.36;
    g.strokeStyle = "#111"; g.lineWidth = 5; g.lineCap = "round";
    g.beginPath(); g.moveTo(c - Math.cos(an) * 18, c - Math.sin(an) * 18);
    g.lineTo(c + Math.cos(an) * 96, c + Math.sin(an) * 96); g.stroke();
    g.fillStyle = "#222"; g.beginPath(); g.arc(c, c, 10, 0, Math.PI * 2); g.fill();
  });
}

/** Plaque signalétique gravée : nom, température, contenu. */
function texturePlaque(d) {
  const temperature = temperatureAffichee(d.a.temperature || "−196 °C");
  return toile(`plaque-ln2|${d.nom}|${temperature}`, 512, 256, (g) => {
    const fond = g.createLinearGradient(0, 0, 0, 256);
    fond.addColorStop(0, "#e9ecee"); fond.addColorStop(1, "#c3c9cd");
    g.fillStyle = fond; g.fillRect(0, 0, 512, 256);
    g.strokeStyle = "#7d868c"; g.lineWidth = 4; g.strokeRect(10, 10, 492, 236);
    for (const [x, y] of [[26, 26], [486, 26], [26, 230], [486, 230]]) {
      g.fillStyle = "#8c959b"; g.beginPath(); g.arc(x, y, 7, 0, Math.PI * 2); g.fill();
    }
    g.fillStyle = "#1f2a30"; g.textAlign = "center";
    g.font = "800 68px system-ui, sans-serif"; g.fillText(d.nom, 256, 94, 452);
    g.font = "600 30px system-ui, sans-serif"; g.fillStyle = "#3b4750";
    g.fillText(temperature, 256, 142);
    g.fillStyle = "#1d4ed8"; g.fillRect(40, 172, 432, 46);
    g.fillStyle = "#fff"; g.font = "700 26px system-ui, sans-serif";
    g.fillText(dire("AZOTE LIQUIDE") + " · LN₂", 256, 204, 410);
  });
}

/** Cuve d'azote façon réservoir inox : fût brossé sur roulettes, tête bombée qui bascule
 *  (avec col, manomètre, vannes en laiton et rambarde), canisters et portoirs de l'inventaire. */
export function construireCuveAzote(d) {
  const groupe = new THREE.Group(), W = d.largeur, H = d.hauteur, rayon = W / 2;
  const cx = W / 2, cz = -W / 2, sol = -0.28, bas = 0.0, haut = H + 0.1;
  const brosse = textureBrossee();
  const inox = new THREE.MeshPhysicalMaterial({ color: "#d5dade", map: brosse, metalness: 1, roughness: 0.24,
    anisotropy: 0.85, anisotropyRotation: Math.PI / 2, clearcoat: 0.3, clearcoatRoughness: 0.18 });
  const inoxVif = matiere("#e4e8eb", { metalness: 1, roughness: 0.16 });
  const inoxSombre = matiere("#6c757b", { metalness: 0.85, roughness: 0.4, side: THREE.BackSide });
  const laiton = new THREE.MeshPhysicalMaterial({ color: "#d9a82a", metalness: 1, roughness: 0.28, clearcoat: 0.3 });
  const noir = matiere("#151719", { roughness: 0.45 });
  const bleu = matiere("#1f56a8", { roughness: 0.4 });
  const jaune = matiere("#f2cc1b", { roughness: 0.5 });
  const caoutchouc = matiere("#1a1c1e", { roughness: 0.85 });

  // Fût : profil tourné, fond arrondi, paroi droite jusqu'au bord.
  const profil = [];
  const rb = 0.22;
  for (let i = 0; i <= 8; i++) {
    const a = (i / 8) * Math.PI / 2;
    profil.push(new THREE.Vector2(rayon - rb + Math.sin(a) * rb, bas + rb - Math.cos(a) * rb));
  }
  profil.unshift(new THREE.Vector2(0.001, bas));
  profil.push(new THREE.Vector2(rayon, haut));
  const fut = new THREE.Mesh(new THREE.LatheGeometry(profil, 96), inox);
  fut.position.set(cx, 0, cz); fut.castShadow = true; fut.receiveShadow = true; groupe.add(fut);
  cliquable(fut, { type: "appareil", id: d.id, texte: `Ouvrir ${d.nom}`, seulementSalle: true });
  // Intérieur sombre (vu cuve ouverte), fond et bord roulé.
  const interieur = new THREE.Mesh(new THREE.CylinderGeometry(rayon - 0.07, rayon - 0.07, haut - 0.12, 72, 1, true), inoxSombre);
  interieur.position.set(cx, (haut + 0.12) / 2, cz); groupe.add(interieur);
  const fondInt = new THREE.Mesh(new THREE.CircleGeometry(rayon - 0.07, 72), matiere("#4b5359", { metalness: 0.7, roughness: 0.5 }));
  fondInt.rotation.x = -Math.PI / 2; fondInt.position.set(cx, 0.13, cz); groupe.add(fondInt);
  const couronne = (r, y, tube, mat, parent = groupe, x = cx, z = cz) => {
    const o = new THREE.Mesh(new THREE.TorusGeometry(r, tube, 14, 96), mat);
    o.rotation.x = Math.PI / 2; o.position.set(x, y, z); parent.add(o); return o;
  };
  couronne(rayon - 0.035, haut, 0.04, inoxVif);
  // Cordons de soudure qui cerclent le fût, comme sur la photo.
  couronne(rayon + 0.004, bas + rb + 0.05, 0.014, inoxVif);
  couronne(rayon + 0.004, haut - 0.09, 0.014, inoxVif);

  // Roulettes pivotantes sous une platine.
  for (let i = 0; i < 4; i++) {
    const a = Math.PI / 4 + i * Math.PI / 2, rr = rayon * 0.86;
    const x = cx + Math.cos(a) * rr, z = cz + Math.sin(a) * rr;
    piece(groupe, inoxVif, 0.32, 0.03, 0.32, x, bas - 0.015, z, 0.01);
    piece(groupe, inoxVif, 0.06, 0.08, 0.06, x, bas - 0.07, z, 0.01);
    for (const s of [-1, 1]) piece(groupe, inoxVif, 0.025, 0.16, 0.12, x + s * 0.065, sol + 0.17, z - 0.03, 0.008);
    const roue = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.09, 28), caoutchouc);
    roue.rotation.z = Math.PI / 2; roue.position.set(x, sol + 0.1, z - 0.05); groupe.add(roue);
    const moyeu = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.1, 16), inoxVif);
    moyeu.rotation.z = Math.PI / 2; moyeu.position.copy(roue.position); groupe.add(moyeu);
  }

  // Plaque signalétique sur l'avant, cliquable pour modifier l'appareil.
  const lp = Math.min(1.3, W * 0.36), hp = lp * 0.5;
  const plaque = new THREE.Mesh(new THREE.PlaneGeometry(lp, hp),
    new THREE.MeshStandardMaterial({ map: texturePlaque(d), metalness: 0.5, roughness: 0.4 }));
  plaque.position.set(cx, H * 0.62, cz + rayon + 0.012); groupe.add(plaque);
  cliquable(plaque, { type: "editer_appareil", id: d.id, texte: `Modifier ${d.nom}` });

  // Tête bombée qui bascule vers l'arrière autour de sa charnière.
  const pivot = new THREE.Group();
  pivot.position.set(cx, haut, cz - rayon); groupe.add(pivot); d.porte = pivot;
  const tete = new THREE.Group(); tete.position.z = rayon; pivot.add(tete);
  const hd = Math.min(rayon * 0.34, 0.85), rCol = Math.max(0.16, rayon * 0.1);
  const yDome = (r) => hd * Math.sqrt(Math.max(0, 1 - (r / rayon) ** 2));
  const dome = [new THREE.Vector2(rayon + 0.01, 0)];
  for (let i = 1; i <= 24; i++) {
    const a = (i / 24) * Math.PI / 2, r = (rayon + 0.01) * Math.cos(a);
    if (r < rCol * 1.6) break;
    dome.push(new THREE.Vector2(r, hd * Math.sin(a)));
  }
  const yBaseCol = yDome(rCol * 1.6);
  // Évasement en trompette jusqu'au col.
  for (let i = 1; i <= 6; i++) {
    const u = i / 6;
    dome.push(new THREE.Vector2(rCol * (1.6 - 0.6 * Math.sin(u * Math.PI / 2)), yBaseCol + u * 0.22));
  }
  const ytCol = yBaseCol + 0.22;
  dome.push(new THREE.Vector2(rCol, ytCol + 0.12), new THREE.Vector2(0.001, ytCol + 0.12));
  // Dôme : même inox, sans stries (elles se tasseraient vers le col).
  const inoxDome = inox.clone(); inoxDome.map = null; inoxDome.anisotropy = 0.4; inoxDome.color.set("#cfd5d9");
  const coque = new THREE.Mesh(new THREE.LatheGeometry(dome, 96), inoxDome);
  coque.castShadow = true; tete.add(coque);
  const dessous = new THREE.Mesh(new THREE.CircleGeometry(rayon - 0.02, 72), matiere("#bfc5c9", { roughness: 0.85 }));
  dessous.rotation.x = Math.PI / 2; dessous.position.y = -0.005; tete.add(dessous);
  couronne(rayon - 0.09, -0.02, 0.035, noir, tete, 0, 0);
  couronne(rayon + 0.01, 0.015, 0.022, inoxVif, tete, 0, 0);
  couronne(rCol + 0.01, ytCol + 0.12, 0.025, inoxVif, tete, 0, 0);

  // Collecteur au sommet : croix de tubes, manomètre, vannes à volant.
  const yc = ytCol + 0.2;
  const tube = (l, x, y, z, rot, mat = inoxVif, r = 0.065) => {
    const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, l, 18), mat);
    o.position.set(x, y, z); if (rot === "x") o.rotation.z = Math.PI / 2; if (rot === "z") o.rotation.x = Math.PI / 2;
    tete.add(o); return o;
  };
  tube(0.2, 0, ytCol + 0.2, 0, null, inoxVif, 0.07);
  const bras = Math.min(rayon * 0.55, 0.9);
  tube(bras * 2, 0, yc + 0.05, 0, "x");
  tube(bras * 1.4, 0, yc + 0.05, 0, "z");
  const vanne = (x, z, volant) => {
    const v = new THREE.Group(); v.position.set(x, yc, z); v.scale.setScalar(1.45); tete.add(v);
    const ajoute = (o) => { o.position.x -= x; o.position.z -= z; o.position.y -= yc; v.add(o); };
    ajoute(tube(0.18, x, yc + 0.1, z, null, laiton, 0.05));
    const corps = new THREE.Mesh(new THREE.SphereGeometry(0.07, 18, 12), laiton);
    corps.position.set(x, yc + 0.2, z); ajoute(corps);
    ajoute(tube(0.14, x, yc + 0.3, z, null, laiton, 0.025));
    const roue = new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.017, 10, 28), volant);
    roue.rotation.x = Math.PI / 2; roue.position.set(x, yc + 0.37, z); ajoute(roue);
    for (const r of [0, Math.PI / 3, -Math.PI / 3]) {
      const rayonV = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.018, 0.022), volant);
      rayonV.rotation.y = r; rayonV.position.set(x, yc + 0.37, z); ajoute(rayonV);
    }
  };
  vanne(-bras, 0, noir); vanne(bras, 0, noir); vanne(0, -bras * 0.7, bleu); vanne(bras * 0.5, -bras * 0.35, bleu);
  // Soupape inox et manomètre tourné vers l'avant.
  tube(0.3, -bras * 0.45, yc + 0.2, 0, null, inoxVif, 0.035);
  const chapeau = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.05, 0.09, 18), inoxVif);
  chapeau.position.set(-bras * 0.45, yc + 0.38, 0); tete.add(chapeau);
  tube(0.34, 0, yc + 0.22, bras * 0.7 - 0.02, null, laiton, 0.03);
  const rm = 0.3;
  const boitier = new THREE.Mesh(new THREE.CylinderGeometry(rm, rm, 0.1, 40), inoxVif);
  boitier.rotation.x = Math.PI / 2; boitier.position.set(0, yc + 0.39 + rm, bras * 0.7); tete.add(boitier);
  const cadran = new THREE.Mesh(new THREE.CircleGeometry(rm * 0.88, 40),
    new THREE.MeshStandardMaterial({ map: textureCadran(), roughness: 0.3 }));
  cadran.position.set(0, yc + 0.39 + rm, bras * 0.7 + 0.052); tete.add(cadran);
  const verre = new THREE.Mesh(new THREE.CircleGeometry(rm * 0.9, 40),
    new THREE.MeshPhysicalMaterial({ color: "#ffffff", transparent: true, opacity: 0.12, roughness: 0.05, clearcoat: 1 }));
  verre.position.set(0, yc + 0.39 + rm, bras * 0.7 + 0.058); tete.add(verre);
  const lunette = new THREE.Mesh(new THREE.TorusGeometry(rm * 0.93, 0.025, 10, 40), inoxVif);
  lunette.position.copy(verre.position); tete.add(lunette);

  // Rambarde de protection : anneau tubulaire posé sur des poteaux plantés dans le dôme.
  const rr = rayon * 0.95, yRail = Math.max(yDome(rayon * 0.95) + 0.55, ytCol + 0.12), nPoteaux = rayon > 1.6 ? 8 : 6;
  couronne(rr, yRail, 0.065, inoxVif, tete, 0, 0);
  for (let i = 0; i < nPoteaux; i++) {
    const a = (i + 0.5) * 2 * Math.PI / nPoteaux, x = Math.cos(a) * rr, z = Math.sin(a) * rr;
    const y0 = yDome(rr) - 0.03, lg = yRail - y0;
    const p = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, lg, 20), inoxVif);
    p.position.set(x, y0 + lg / 2, z); tete.add(p);
    const bague = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.115, 0.09, 20), inoxVif);
    bague.position.set(x, y0 + 0.04, z); tete.add(bague);
  }
  // Étiquette jaune suspendue à la rambarde, côté avant droit.
  const aT = Math.PI * 0.3;
  const tag = pave(0.03, 0.5, 0.24, jaune, { rayon: 0.01 });
  tag.position.set(Math.cos(aT) * rr, yRail - 0.25, Math.sin(aT) * rr); tag.rotation.y = -aT; tete.add(tag);

  pivot.traverse((o) => { if (o.isMesh) cliquable(o, { type: "porte_appareil", id: d.id,
    texte: `Ouvrir ou fermer ${d.nom}` }); });

  for (const e of d.etages) {
    e.canister = new THREE.Group();
    const hauteur = Math.max(1.1, ...e.racks.map((r) => r.hauteur || 1));
    const nom = panneau(`${e.titre || `Canister ${e.numero}`} ✎`, { taille: 0.16, encre: "#d8fbf8", fond: "#1b3e50" });
    nom.position.set(0, hauteur + 0.2, e.rayonCanister + 0.03); e.canister.add(cliquable(nom, { type: "renommer_etage", id: d.id, numero: e.numero, texte: "Renommer ce canister" }));
    e.canister.position.set(e.centreX, e.y, e.centreZ); groupe.add(e.canister);
    for (const r of e.racks) {
      r.groupe = construirePortoirAzote(d, r);
      r.groupe.position.set(r.x, e.y, r.z); groupe.add(r.groupe);
    }
  }
  // Nom flottant au-dessus de la cuve, comme pour les autres appareils de la salle.
  // Même pastille que les autres (taille constante à l'écran, réglée par vue3d.js).
  const theme = teintesTheme();
  const titre = panneau(d.nom, { taille: 0.68, fond: theme.enseigne, encre: theme.encreEnseigne, rayon: 16 });
  titre.userData.enseigne = true;
  titre.position.set(cx, haut + yc + 0.39 + 2 * rm + 1.5, cz);
  titre.userData.aspect = titre.scale.x / titre.scale.y;
  d.titreSalle = titre;
  groupe.add(titre);
  const etiquetteSol = panneau(`${d.nom} · ${d.a.boites} / ${d.a.places}`, { taille: 0.4, encre: "#374151", gras: false });
  etiquetteSol.userData.enseigne = true;
  etiquetteSol.center.set(0.5, 0.25);
  Object.assign(etiquetteSol.userData, { aspect: etiquetteSol.scale.x / etiquetteSol.scale.y, taille: etiquetteSol.scale.y, place: 2 * rayon + 1.8, z: 0.75 });
  d.solSalle = etiquetteSol;
  etiquetteSol.position.set(cx, sol + 0.08, 0.75); groupe.add(etiquetteSol);
  // Brouillard d'azote : il déborde du col et tombe le long de la cuve (froid.js).
  d.buee = creerEffetFroid(groupe, "azote", { x: cx, y: haut, z: cz, rayon, sol: sol - haut + 0.05 });
  const liquide = new THREE.Mesh(new THREE.CircleGeometry(rayon - 0.075, 72),
    matiere("#b4dfed", { roughness:0.16, transparent:true, opacity:0.78, depthWrite:false }));
  liquide.rotation.x = -Math.PI / 2;
  liquide.position.y = -0.13;
  d.buee.nuage.add(liquide);
  d.buee.liquide = liquide;
  return groupe;
}

/**
 * Portoir vertical de cuve d'azote (tour inox) : flancs pleins emboutis d'une glissière à chaque
 * niveau, plaques de fond et de dessus, dos plein, cornières avant, anse en fil sur le dessus.
 * Les boîtes se glissent par l'avant (z = 0) ; chaque niveau est un « tiroir » sans façade.
 */
export function construirePortoirAzote(d, r) {
  const groupe = new THREE.Group(), L = r.largeur || 1, P = r.profondeur || 1, H = r.hauteur || 1;
  r.azote = true;
  const brosse = textureBrossee();
  const inox = new THREE.MeshStandardMaterial({ color: "#eef1f3", map: brosse, metalness: 0.92, roughness: 0.26 });
  const inoxMat = new THREE.MeshStandardMaterial({ color: "#d3d9dd", map: brosse, metalness: 0.88, roughness: 0.36 });
  const ep = 0.018;
  const cible = { type: "rack", cle: r.cle, rack: r.cle, texte: `${r.nom} — sortir le portoir` };
  const ajouter = (o, x, y, z) => { o.position.set(x, y, z); groupe.add(cliquable(o, cible)); return o; };
  // Plaques de fond et de dessus, un peu plus larges que les flancs.
  ajouter(pave(L + 2 * ep, ep * 1.6, P + ep, inox, { rayon: 0.006 }), L / 2, -ep * 0.8, -P / 2);
  ajouter(pave(L + 2 * ep, ep * 1.6, P + ep, inox, { rayon: 0.006 }), L / 2, H + ep * 0.8, -P / 2);
  // Flancs et dos pleins.
  for (const x of [-ep / 2, L + ep / 2]) ajouter(pave(ep, H, P, inoxMat), x, H / 2, -P / 2);
  ajouter(pave(L, H, ep, inoxMat), L / 2, H / 2, -P - ep / 2);
  // Cornières avant : retour de tôle de chaque côté de l'ouverture.
  for (const x of [0.03, L - 0.03]) ajouter(pave(0.06, H + ep, ep * 1.2, inox, { rayon: 0.004 }), x, H / 2, ep * 0.1);
  for (const x of [-ep * 0.6, L + ep * 0.6]) ajouter(pave(ep * 1.4, H + ep, 0.06, inox, { rayon: 0.004 }), x, H / 2, -0.03);
  // À chaque niveau : glissière emboutie (bossage dehors, rebord dedans) et fine tablette sous les boîtes.
  for (const t of r.tiroirs) {
    for (const [x, xi] of [[-ep, 0.022], [L + ep, L - 0.022]]) {
      ajouter(pave(ep * 0.9, 0.03, P * 0.9, inox, { rayon: 0.006 }), x, t.y + 0.012, -P / 2);
      ajouter(pave(0.044, 0.016, P * 0.94, inox), xi, t.y + 0.008, -P / 2);
    }
    ajouter(pave(L - 0.02, 0.01, P * 0.97, inox), L / 2, t.y + 0.004, -P / 2);
  }
  // Anse en fil sur le dessus, articulée sur deux chapes.
  const xa = L * 0.22, xb = L * 0.78, ya = H + ep * 1.6, yh = ya + Math.min(0.34, L * 0.32), z = -P / 2;
  const chemin = new THREE.CatmullRomCurve3([[xa, ya + 0.02], [xa, yh - 0.08], [xa + 0.06, yh], [xb - 0.06, yh], [xb, yh - 0.08], [xb, ya + 0.02]]
    .map(([x, y]) => new THREE.Vector3(x, y, z)), false, "centripetal");
  ajouter(new THREE.Mesh(new THREE.TubeGeometry(chemin, 48, 0.016, 8), inox), 0, 0, 0);
  for (const x of [xa, xb]) ajouter(pave(0.05, 0.05, 0.045, inox, { rayon: 0.008 }), x, ya + 0.02, z);
  // Nom gravé sur le chant avant du dessus.
  const nom = panneau(r.nom || "Portoir", { taille: 0.09, encre: "#1f2933", fond: "#e8ecef" });
  nom.position.set(L / 2, H + ep * 1.6 + 0.055, 0.012);
  groupe.add(d.sobre && r.id ? cliquable(nom, { type: "renommer_rack", id: d.id, rackId: r.id, cle: r.cle, texte: "Renommer ce portoir" }) : nom);
  // Volume invisible : tout le portoir se prend d'un clic.
  const volume = new THREE.Mesh(new THREE.BoxGeometry(L, H, P), new THREE.MeshBasicMaterial({ visible: false }));
  volume.position.set(L / 2, H / 2, -P / 2);
  groupe.add(cliquable(volume, { ...cible, volume: true }));
  for (const t of r.tiroirs) {
    t.groupe = construireTiroir(d, r, t, P);
    t.groupe.position.y = t.y; groupe.add(t.groupe);
  }
  return groupe;
}
