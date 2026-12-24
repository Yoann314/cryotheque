/* Étiquette d'un étage : son numéro dans une pastille, son nom, et un crayon qui dit qu'on peut le changer. */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, direTerme, teintesTheme, toile } from "../outils.js";

/** Un étage laisse 0,18 de libre au-dessus des racks du dessous (tablette et jeu) : l'étiquette y tient. */
export const ETIQUETTE_ETAGE = { l: 0.975, h: 0.15 };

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
  const n = String(numero ?? ""), t = String(nom || "").trim(), { nuit, glace, encreGlace } = teintesTheme();
  return toile(`plaque-etage|${n}|${t}|${nuit}|${glace}`, 390, 60, (g) => {
    const police = (taille, graisse = 700) => { g.font = `${graisse} ${taille}px ui-rounded, "SF Pro Rounded", system-ui, sans-serif`; };
    police(38, 800);
    const pastille = Math.max(52, g.measureText(n).width + 22), x = pastille + 18, place = 334 - x;
    let taille = 34, s = t;
    police(taille);
    while (g.measureText(s).width > place && taille > 24) { taille -= 2; police(taille); }
    while (g.measureText(s).width > place && s.length > 3) s = s.slice(0, -2) + "…";
    const fin = x + g.measureText(s).width;
    g.beginPath(); g.roundRect(1, 1, fin + 48, 58, 12); g.fillStyle = nuit; g.fill();
    g.textBaseline = "middle"; g.textAlign = "left"; g.fillStyle = "#ffffff"; g.fillText(s, x, 32);
    dessinerCrayon(g, fin + 25, 30, glace);
    g.beginPath(); g.roundRect(6, 6, pastille, 48, 9); g.fillStyle = glace; g.fill();
    police(38, 800); g.textAlign = "center"; g.fillStyle = encreGlace; g.fillText(n, 6 + pastille / 2, 32);
  });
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
