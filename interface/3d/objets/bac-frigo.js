/* Bac de réfrigérateur ou de congélateur : cuve translucide moulée, façade givrée dans un cadre blanc,
 * bandeau de préhension galbé sur toute la largeur. Seul un petit numéro gris y est marqué, et seulement
 * s'il faut distinguer plusieurs tiroirs : l'étiquette de l'étage reste l'information principale. */
import * as THREE from "../../lib/three.module.min.js";
import { echelleTexte, matiere, pave, profiles, toile } from "../outils.js";
import { scotch } from "./etiquette-etage.js";

const BANDEAU = 0.15, CADRE = 0.045, EP = 0.04;

function rectangle(trace, x0, x1, y0, y1, r) {
  trace.moveTo(x0 + r, y0); trace.lineTo(x1 - r, y0); trace.quadraticCurveTo(x1, y0, x1, y0 + r);
  trace.lineTo(x1, y1 - r); trace.quadraticCurveTo(x1, y1, x1 - r, y1); trace.lineTo(x0 + r, y1);
  trace.quadraticCurveTo(x0, y1, x0, y1 - r); trace.lineTo(x0, y0 + r); trace.quadraticCurveTo(x0, y0, x0 + r, y0);
  return trace;
}

/**
 * Bac de largeur w (place occupée), de façade haute de h, profond de prof ; le fond est à y = 0 et la
 * façade à z = 0. `cible` : son nom (`sansNom` : « Tiroir 2 ») est écrit sur un scotch, et un clic dessus renomme le bac. `clair` : parois presque invisibles, pour voir ce qui s'empile contre elles. Renvoie le groupe et les objets à rendre cliquables.
 */
export function construireBac(w, h, prof, numero = null, nom = "", cible = null, sansNom = "", clair = false) {
  const groupe = new THREE.Group();
  const blanc = matiere("#f3f7f9", { roughness: 0.34 });
  const givre = matiere("#d9eaf2", { roughness: 0.2, transparent: true, opacity: clair ? 0.14 : 0.4, depthWrite: false });
  const paroi = matiere("#cfe2ec", { roughness: 0.3, transparent: true, opacity: clair ? 0.16 : 0.36, depthWrite: false });
  const g = 0.02, L = w - 2 * g;

  // Cuve : fond, deux flancs nervurés et dos, surmontés d'un rebord blanc continu.
  const hc = h * 0.82, m = 0.045;
  const fond = pave(L - 0.05, 0.026, prof - 0.03, matiere("#e9f1f5", { roughness: 0.4 }), { rayon: 0.01 });
  fond.position.set(w / 2, 0.014, -prof / 2);
  profiles(groupe, [[m, hc / 2, -prof / 2, 0.022, hc, prof - 0.03], [w - m, hc / 2, -prof / 2, 0.022, hc, prof - 0.03],
    [w / 2, hc / 2, -prof + 0.026, w - 2 * m, hc, 0.022]], paroi);
  const nervures = [];
  for (const y of [hc * 0.36, hc * 0.68]) for (const x of [m - 0.012, w - m + 0.012]) nervures.push([x, y, -prof / 2, 0.012, 0.018, prof - 0.08]);
  profiles(groupe, [[m, hc, -prof / 2, 0.045, 0.026, prof - 0.01], [w - m, hc, -prof / 2, 0.045, 0.026, prof - 0.01],
    [w / 2, hc, -prof + 0.026, w - 2 * m, 0.026, 0.045], ...nervures], blanc);

  // Façade : cadre blanc d'une pièce, ajouré, et panneau givré au travers duquel on devine les boîtes.
  const forme = rectangle(new THREE.Shape(), g, w - g, 0, h, 0.06);
  const haut = h - BANDEAU;
  forme.holes.push(rectangle(new THREE.Path(), g + CADRE, w - g - CADRE, CADRE, haut, 0.045));
  const cadre = new THREE.Mesh(new THREE.ExtrudeGeometry(forme, { depth: EP - 0.02, bevelEnabled: true, bevelThickness: 0.01,
    bevelSize: 0.01, bevelOffset: -0.01, bevelSegments: 3, curveSegments: 8 }), blanc);
  cadre.position.z = 0.01;
  cadre.castShadow = cadre.receiveShadow = true;
  const panneau = pave(L - 2 * CADRE + 0.02, haut - CADRE + 0.02, 0.016, givre, { ombre: false });
  panneau.position.set(w / 2, (haut + CADRE) / 2, 0.018);

  // Bandeau galbé : la main passe dessous. Profil (z, y) extrudé sur toute la largeur.
  const p = new THREE.Shape(), zb = EP - 0.004, yh = h - 0.012;
  p.moveTo(zb, yh); p.lineTo(zb + 0.03, yh); p.quadraticCurveTo(zb + 0.092, yh - 0.006, zb + 0.092, yh - 0.066);
  p.lineTo(zb + 0.09, yh - 0.088); p.quadraticCurveTo(zb + 0.08, yh - 0.098, zb + 0.072, yh - 0.086);
  p.quadraticCurveTo(zb + 0.07, yh - 0.034, zb, yh - 0.03); p.closePath();
  const prise = new THREE.ExtrudeGeometry(p, { depth: L - 0.09, curveSegments: 8, bevelEnabled: true, bevelSegments: 2, bevelSize: 0.003, bevelThickness: 0.004 });
  prise.rotateY(-Math.PI / 2);
  const poignee = new THREE.Mesh(prise, blanc);
  poignee.position.x = w - g - 0.045;
  poignee.castShadow = poignee.receiveShadow = true;
  // Creux ombré sous le bandeau : on voit où glisser les doigts.
  const creux = new THREE.Mesh(new THREE.PlaneGeometry(L - 0.12, 0.085), matiere("#8fa3af", { roughness: 0.8 }));
  creux.position.set(w / 2, h - 0.088, EP + 0.0015);

  groupe.add(fond, cadre, panneau, creux, poignee);
  if (cible) {
    const marque = scotch(nom ? [numero, nom].filter((x) => x != null).join(" · ") : sansNom, w - 2 * (g + CADRE) - 0.12,
      Math.min(0.24, Math.max(0.2, (haut - CADRE) / echelleTexte())), cible, `${cible.rackId || cible.id}|${numero}`);
    marque.position.set(w / 2, (haut + CADRE) / 2, EP + 0.005);   // au milieu de la façade
    groupe.add(marque);
  } else if (numero != null) {
    // Le numéro seul, ou suivi du nom donné par l'équipe : toujours un simple marquage gris, sur une ligne.
    const place = w - 2 * (g + CADRE) - 0.1, texte = nom ? `${numero} · ${nom}` : String(numero);
    const l = nom ? Math.min(place, 0.13 + texte.length * 0.075) : 0.25, px = Math.round(l * 325);
    const marque = new THREE.Mesh(new THREE.PlaneGeometry(l, 0.16), new THREE.MeshBasicMaterial({ transparent: true, toneMapped: false,
      map: toile(`numero-bac|${texte}|${px}`, px, 52, (c) => { let t = 42;
        const police = () => { c.font = `600 ${t}px ui-rounded, system-ui, sans-serif`; };
        police();
        while (t > 26 && c.measureText(texte).width > px - 8) { t -= 2; police(); }
        c.textAlign = "left"; c.textBaseline = "middle"; c.fillStyle = "#5d7382"; c.fillText(texte, 4, 28, px - 8); }) }));
    marque.position.set(g + CADRE + 0.05 + l / 2, CADRE + 0.1, EP + 0.004);
    marque.raycast = () => {};
    groupe.add(marque);
  }
  return { groupe, cliquables: [cadre, panneau, creux, poignee], fond };
}
