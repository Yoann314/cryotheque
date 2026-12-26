/* Étiquette d'un étage : son numéro dans une pastille, son nom, et un crayon qui dit qu'on peut le changer. */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, direTerme, echelleTexte, teintesTheme, toile } from "../outils.js";

/** Un étage laisse 0,18 de libre au-dessus des racks du dessous (tablette et jeu) : l'étiquette le remplit. */
export const ETIQUETTE_ETAGE = { l: 1.17, h: 0.18 };

/** Petit crayon penché, dans un carré de 30 × 30 dont (x, y) est le centre. */
function dessinerCrayon(g, x, y, couleur) {
  g.save();
  g.translate(x, y); g.rotate(Math.PI / 4);
  g.strokeStyle = couleur; g.lineWidth = 3.2; g.lineJoin = "round"; g.lineCap = "round";
  g.beginPath(); g.moveTo(-5, -15); g.lineTo(5, -15); g.lineTo(5, 8); g.lineTo(0, 16); g.lineTo(-5, 8); g.closePath(); g.stroke();
  g.beginPath(); g.moveTo(-5, -8); g.lineTo(5, -8); g.moveTo(-5, 8); g.lineTo(5, 8); g.stroke();
  g.restore();
}

/** Plaque sombre juste assez large pour son texte (toile de 390 × 60) : numéro en pastille, nom, crayon. */
function plaqueEtage(numero, nom) {
  const n = String(numero ?? ""), t = String(nom || "").trim(), { nuit, glace, encreGlace } = teintesTheme(), e = echelleTexte();
  return toile(`plaque-etage|${n}|${t}|${nuit}|${glace}`, 390, 60, (g) => {
    const police = (taille, graisse = 700) => { g.font = `${graisse} ${taille}px ui-rounded, "SF Pro Rounded", system-ui, sans-serif`; };
    police(38 * e, 800);
    const pastille = Math.max(52, g.measureText(n).width + 22), x = pastille + 18, place = 334 - x;
    let taille = 34 * e, s = t;
    police(taille);
    while (g.measureText(s).width > place && taille > 24) { taille -= 2; police(taille); }
    while (g.measureText(s).width > place && s.length > 3) s = s.slice(0, -2) + "…";
    const fin = x + g.measureText(s).width;
    g.beginPath(); g.roundRect(1, 1, fin + 48, 58, 12); g.fillStyle = nuit; g.fill();
    g.textBaseline = "middle"; g.textAlign = "left"; g.fillStyle = "#ffffff"; g.fillText(s, x, 32);
    dessinerCrayon(g, fin + 25, 30, glace);
    g.beginPath(); g.roundRect(6, 6, pastille, 48, 9); g.fillStyle = glace; g.fill();
    police(38 * e, 800); g.textAlign = "center"; g.fillStyle = encreGlace; g.fillText(n, 6 + pastille / 2, 32);
  });
}

const POLICE_FEUTRE = '"Marker Felt", "Segoe Print", "Noteworthy", "Comic Sans MS", ui-rounded, system-ui, sans-serif';
let mesureur = null;

/**
 * Nom d'un tiroir écrit au feutre sur un bout de scotch ; un clic le change. Le scotch est long comme son texte
 * (au plus `place`, en unités 3D), haut de `h`, déchiré aux deux bouts et collé un peu de travers : toujours le
 * même pour un même tiroir (`graine`). Son milieu est à l'origine.
 */
export function scotch(texte, place, h, cible, graine = "") {
  h *= echelleTexte();
  const H = 80, bord = 13, marge = 17;
  let n = 2166136261;
  for (const c of `${graine}`) n = Math.imul(n ^ c.charCodeAt(0), 16777619);
  const depart = n >>> 0 || 1;
  const suite = () => { let x = depart; return () => (x = (Math.imul(x, 48271) >>> 0) % 2147483647) / 2147483647; };
  const ecrit = String(texte), police = (g, taille) => { g.font = `${taille}px ${POLICE_FEUTRE}`; };
  mesureur ||= document.createElement("canvas").getContext("2d");
  const maximum = place / h * H;
  let taille = 45, s = ecrit;
  const tient = () => { police(mesureur, taille); return mesureur.measureText(s).width + 2 * (bord + marge) <= maximum; };
  while (!tient() && taille > 29) taille -= 1;
  while (!tient() && s.length > 2) s = s.slice(0, -2) + "…";
  const L = Math.round(Math.min(maximum, Math.max(96, mesureur.measureText(s).width + 2 * (bord + marge))));
  const map = toile(`scotch|${s}|${L}|${taille}|${depart}`, L, H, (g) => {
    const hasard = suite();
    // Contour : longs côtés presque droits, bouts coupés aux dents du dévidoir.
    const points = [], haut = 9, bas = H - 11;
    for (let x = bord; x < L - bord; x += 26) points.push([x, haut + hasard() * 1.8]);
    for (let y = haut, i = 0; y <= bas; y += 7.5, i += 1) points.push([L - bord + (i % 2 ? 5 : -1) + hasard() * 4, y]);
    for (let x = L - bord; x > bord; x -= 26) points.push([x, bas - hasard() * 1.8]);
    for (let y = bas, i = 0; y >= haut; y -= 7.5, i += 1) points.push([bord - (i % 2 ? 5 : -1) - hasard() * 4, y]);
    const contour = () => { g.beginPath(); points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); };
    g.save(); g.shadowColor = "rgba(20,32,42,.42)"; g.shadowBlur = 7; g.shadowOffsetY = 3;
    contour(); g.fillStyle = "#f2e6c3"; g.fill(); g.restore();
    g.save(); contour(); g.clip();
    const fond = g.createLinearGradient(0, haut, 0, bas);
    for (const [x, c] of [[0, "#fbf3da"], [0.16, "#f4e9c9"], [0.8, "#eee0b9"], [1, "#dfcf9f"]]) fond.addColorStop(x, c);
    g.fillStyle = fond; g.fillRect(0, 0, L, H);
    // Fibres du papier, plis en travers, bouts un peu décollés.
    for (let i = 0; i < L / 5; i += 1) { g.fillStyle = hasard() > 0.5 ? "rgba(255,255,255,.2)" : "rgba(150,120,60,.09)"; g.fillRect(hasard() * L, haut + hasard() * (bas - haut), 8 + hasard() * 26, 1); }
    for (let i = 0; i < 1 + L / 210; i += 1) {
      const x = bord + 8 + hasard() * (L - 2 * bord - 16), p = (hasard() - 0.5) * 16;
      for (const [d, c] of [[0, "rgba(140,112,58,.24)"], [1.6, "rgba(255,255,255,.55)"]]) { g.strokeStyle = c; g.lineWidth = 1.3; g.beginPath(); g.moveTo(x + d, haut); g.lineTo(x + p + d, bas); g.stroke(); }
    }
    for (const [x0, x1] of [[bord - 9, bord + 15], [L - bord + 9, L - bord - 15]]) {
      const pli = g.createLinearGradient(x0, 0, x1, 0); pli.addColorStop(0, "rgba(255,255,255,.6)"); pli.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = pli; g.fillRect(Math.min(x0, x1), 0, 24, H);
    }
    g.restore();
    police(g, taille); g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#22303a";
    g.save(); g.translate(L / 2, H / 2 + 1); g.rotate((hasard() - 0.5) * 0.02); g.fillText(s, 0, 0); g.restore();
  });
  const bande = new THREE.Mesh(new THREE.PlaneGeometry(L / H * h, h),
    new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, toneMapped: false }));
  // Un long scotch penche moins : ses bouts resteraient sinon loin de la ligne.
  bande.rotation.z = (suite()() - 0.5) * 2 * Math.min(0.055, 0.035 / Math.max(0.4, L / H * h));
  bande.name = "Scotch";
  return cliquable(bande, { ...cible, papier: "scotch" });
}

/** « Étage 2 — Anticorps » → « Anticorps » ; « Étagère 3 » → « Étagère » : la pastille porte déjà le numéro. */
function nomSansNumero(titre, numero) {
  const m = new RegExp(`^(.+?) ${numero}(?: — (.+))?$`).exec(String(titre || "").split(" · ")[0].trim());
  return m ? m[2] || direTerme(m[1]) : direTerme(String(titre || "").trim() || "Étage");
}

/** Étiquette d'une étagère de congélateur à tiroirs : son numéro et son nom ; un clic la renomme. */
export function etiquetteTiroir(d, r) {
  const { l, h } = ETIQUETTE_ETAGE;
  const plaque = new THREE.Mesh(new THREE.PlaneGeometry(l, h),
    new THREE.MeshBasicMaterial({ map: plaqueEtage(r.numero, r.nom || direTerme("Étagère")), transparent: true, toneMapped: false }));
  plaque.name = "Étiquette d'étagère";
  return cliquable(plaque, { type: "renommer_tiroir", id: d.id, numero: r.numero, texte: "Renommer cette étagère" });
}

/** Étiquette de l'étage `e` ; un clic la renomme. */
export function etiquetteEtage(d, e) {
  const { l, h } = ETIQUETTE_ETAGE;
  const plaque = new THREE.Mesh(new THREE.PlaneGeometry(l, h),
    new THREE.MeshBasicMaterial({ map: plaqueEtage(e.numero, nomSansNumero(e.titre, e.numero)),
      transparent: true, toneMapped: false }));
  plaque.name = "Étiquette d'étage";
  return cliquable(plaque, { type: "renommer_etage", id: d.id, numero: e.numero, texte: "Renommer cet étage" });
}
