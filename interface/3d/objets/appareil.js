/* Appareil complet (congélateur, frigo, cuve) à partir de sa description. */
import * as THREE from "../../lib/three.module.min.js";
import { LARGEUR_RACK, PAS_PLACE, PLATEAU } from "../dimensions.js";
import { construireCuveAzote } from "./cuve-azote.js";
import { creerEffetFroid, genreFroid } from "../froid.js";
import { construireCaisson, construirePorte } from "./congelateur.js";
import { plateauPerfore } from "./portoirs.js";
import { ETIQUETTE_ETAGE, etiquetteEtage } from "./etiquette-etage.js";
import { construireRack, placeRackLibre } from "./rack.js";
import { construireCoffre, habillerFrigo } from "./electromenager.js";
import { habillerMeuble, matierePlateau } from "./meuble-appareil.js";
import { cliquable, etiquette, matiere, panneau, teintesTheme, pave, piece, profiles, textureBuee, toile } from "../outils.js";

export function construireAppareil(d) {
  if (d.azote) return construireCuveAzote(d);
  const groupe = new THREE.Group();
  const W = d.largeur, H = d.hauteur, D = d.profondeur, k=d.k;
  const coque = matiere(d.paillasse ? "#d9c8a9" : "#eef1f4", { roughness: 0.4 });
  const interieur = matiere("#c3d6df", { roughness: 0.38,metalness:0.21 });

  if (d.coffre) {
    const coqueCoffre = construireCoffre({ nom: d.nom, temperature: d.a.temperature, contenuFictif: false,
      dimensionsInterieures: { largeur: W, profondeur: D, hauteur: H },
      statistiques: { places: d.a.places, boites: d.a.boites } });
    const interieur = coqueCoffre.userData.interieur;
    coqueCoffre.position.set(-interieur.x, -interieur.y, -interieur.z);
    d.porte = coqueCoffre.userData.couvercle;
    groupe.add(coqueCoffre);
    const zone = new THREE.Mesh(new THREE.BoxGeometry(d.coqueL, H + d.ep, D + 2 * d.ep),
      new THREE.MeshBasicMaterial({ visible: false }));
    zone.position.set(-d.ep + d.coqueL / 2, (H - d.ep) / 2, -D / 2);
    groupe.add(cliquable(zone, { type: "appareil", id: d.id, texte: `Ouvrir ${d.nom}`, seulementSalle: true }));
  } else if (d.paillasse) {
    // Étagère, paillasse, placard, armoire ou incubateur selon la forme choisie ; pas de porte isolante.
    habillerMeuble(groupe, d);
  } else {
    // Caisson d'un seul bloc : voir congelateur.js.
    construireCaisson(groupe,d);
  }

  // Étages.
  for (const e of d.etages) {
    // Réfrigérateur : clayettes en verre (le profil avant est ajouté par habillerFrigo).
    // Clayette opaque (verre dépoli laqué) : ce qui est posé dessus se lit nettement, sans voir au travers.
    const matPlateau = d.frigo ? new THREE.MeshPhysicalMaterial({ color: "#e2edf0", roughness: 0.3, metalness: 0.05, clearcoat: 0.6, clearcoatRoughness: 0.2 })
      : d.paillasse ? matierePlateau(d.allure)
      : matiere("#b8cbd3", { roughness: 0.38,metalness:0.48 });
    // Meubles de la galerie (étagères, paillasse) : leurs propres plateaux portent les objets.
    if (e.cloison) {
      // Cloison isolante du combiné : le frigo au-dessus, le congélateur en dessous.
      const cloison = pave(W, e.hauteur * k, D, matiere("#e8edf1", { roughness: 0.5 }), { rayon: 0.03 });
      cloison.position.set(W / 2, e.y + e.hauteur * k / 2 - PLATEAU * k, -D / 2);
      cloison.userData.etage = e.numero;
      groupe.add(cloison);
      continue;
    }
    if (!d.surfacesFournies) {
      const jeu = d.frigo || d.allure === "incubateur" ? 0.05 : 0;
      const ep = PLATEAU*k;
      // Étagère moins profonde que les autres : sa tablette s'arrête plus tôt, contre le fond.
      const retrait = Math.max(0, (e.recul || 0) - (d.recul || 0));
      const plateau = d.allure === "incubateur"
        ? plateauPerfore(W - jeu, D - jeu, ep)
        : pave(W - jeu, ep, D - jeu - retrait, matPlateau, { rayon: 0.018 });
      plateau.position.set(W / 2, e.y - PLATEAU*k / 2, -(D + retrait) / 2);
      plateau.userData.etage = e.numero;
      groupe.add(plateau);
      e.plateauFixe = plateau;
    }
    const longueur=Math.max(0,...e.racks.map(r=>r.x+r.largeur),
      ...(e.vides||[]).map(v=>v.x+LARGEUR_RACK));
    const decalage=(W-longueur*k)/2;
    for (const r of e.racks) {
      r.groupe = construireRack(d,e,r);
      r.groupe.scale.setScalar(k);
      // Position de repos : contre le fond pour les tablettes reculées (paillasse) et les clayettes de frigo.
      r.zBase = -(e.recul ?? d.recul ?? 0);
      r.groupe.position.set(decalage+r.x*k, e.y+(r.y||0)*k, r.zBase);
      groupe.add(r.groupe);
      // Quadrillage invisible : les cases n'apparaissent que pendant un dépôt (vue3d.js).
      if (r.grille && d.quadrillageVisible) {
        const points = [];
        for (let x = 0; x <= r.grille.colonnes; x++) points.push(x * PAS_PLACE, 0, 0, x * PAS_PLACE, 0, -r.profondeur);
        for (let z = 0; z <= r.grille.rangees; z++) points.push(0, 0, -z * PAS_PLACE, r.largeur, 0, -z * PAS_PLACE);
        const geometrie = new THREE.BufferGeometry();
        geometrie.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
        const lignes = new THREE.LineSegments(geometrie, new THREE.LineBasicMaterial({ color: "#427b89", transparent: true, opacity: 0.45, depthWrite: false }));
        lignes.scale.setScalar(k);
        lignes.position.set(decalage + r.x * k, e.y + 0.012, -(e.recul ?? d.recul ?? 0));
        groupe.add(lignes);
      }
    }
    for (const v of e.vides || []) {
      const place = placeRackLibre(d, e, v);
      place.scale.setScalar(k);
      place.position.set(decalage + v.x * k, e.y, -(e.recul ?? d.recul ?? 0));
      v.groupe = place;
      groupe.add(place);
    }
    // Étiquette de l'étage. Un étage qui se tire la porte sur sa réglette et l'emmène avec lui ; sinon
    // elle tient dans l'épaisseur libre sous l'étage, sans mordre sur les racks que l'on sort.
    const tirable = e.racks.find((r) => r.reglette && !r.deTiroir);
    if (tirable) {
      const { reglette } = tirable;
      if (reglette.userData.etiquette) reglette.remove(reglette.userData.etiquette);
      const plaque = etiquetteEtage(d, e);
      plaque.position.set(reglette.userData.gauche + ETIQUETTE_ETAGE.l * reglette.userData.echelle / 2, reglette.userData.milieu, 0.004);
      plaque.scale.setScalar(reglette.userData.echelle);
      reglette.add(plaque);
      reglette.userData.etiquette = plaque;
    } else if (!d.fixe && !d.paillasse) {
      const plaque = etiquetteEtage(d, e);
      plaque.scale.setScalar(k);
      plaque.position.set(ETIQUETTE_ETAGE.l * k / 2 + 0.05, e.y - (PLATEAU + 0.03) * k,
        e === d.etages.reduce((a, b) => (b.y < a.y ? b : a)) ? 0.12 : 0.03);   // en bas : devant le joint de la cuve
      plaque.userData.etage = e.numero;
      groupe.add(plaque);
    } else if (d.paillasse) {
      // Tablette qui ne se tire pas (étagère murale, paillasse, placard, armoire) : l'étiquette est sur son chant.
      const plaque = etiquetteEtage(d, e), s = Math.min(2.1, W * 0.46 / ETIQUETTE_ETAGE.l);
      const montant = d.animerPorte || ["placard", "armoire"].includes(d.allure) ? 0.5 : 0.12;   // à côté du rideau replié
      plaque.scale.setScalar(s);
      plaque.position.set(ETIQUETTE_ETAGE.l * s / 2 + montant, e.y - ETIQUETTE_ETAGE.h * s / 2 + 0.03, (e.recul ? 0.16 : 0.03) - (e.recul || 0));
      plaque.userData.etage = e.numero;
      groupe.add(plaque);
      e.etiquetteFixe = plaque;
    }
  }

  // Les coordonnées de la porte vont de 0 à L. La charnière à droite
  // reste fixe pendant que la porte isolante pivote vers l'observateur.
  if (!d.paillasse) {
    let pivot, ecran;
    if (d.combine) {
      // La cloison sépare les deux portes ; sans cloison, le premier étage à clayette.
      const cloison = d.etages.find((e) => e.cloison);
      const limite = cloison ? cloison.y + cloison.hauteur * k / 2 - PLATEAU * k
        : d.etages.find((e) => e.racks.some((r) => r.ouvert))?.y || H / 2;
      const separation = THREE.MathUtils.clamp(limite, H * 0.2, H * 0.8);
      d.portes = [];
      for (const [bas, hauteur] of [[0, separation], [separation, H - separation]]) {
        const partie = new THREE.Group(); partie.position.y = bas; groupe.add(partie);
        const forme = { ...d, hauteur, coqueH: hauteur + d.ep, allureFrigo: true, frigo: true };
        const porte = construirePorte(partie, forme);
        d.portes.push(porte.pivot);
        if (!ecran) ecran = porte.ecran;
      }
      pivot = d.portes[0];
    } else ({pivot,ecran}=d.coffre ? { pivot: d.porte, ecran: null } : construirePorte(groupe,d));
    d.porte=pivot;
    if (d.frigo) habillerFrigo(groupe, pivot.children[0], d);
    // Neige à −80 °C, vapeur à −20 °C, rien à 4 °C (froid.js).
    // Coffre : l'air froid sort par le dessus et passe par-dessus le rebord.
    d.buee = d.coffre
      ? creerEffetFroid(groupe, genreFroid(d), { x: W / 2, y: H + (d.ep || 0), z: -D / 2, largeur: W, profondeur: D + 2 * (d.ep || 0),
        coffre: true, sol: -0.3 - (d.rehausse || 0) - H - (d.ep || 0) })
      : creerEffetFroid(groupe, genreFroid(d), { x: W / 2, y: H * 0.54, z: (d.porteP || 0) + 0.3, largeur: W, hauteur: H,
        sol: -0.3 - (d.rehausse || 0) - H * 0.54 });
    for (const porte of d.portes || [pivot]) porte.traverse(o=>{if(o.isMesh&&!o.userData.inerte)cliquable(o,{type:"porte_appareil",id:d.id,texte:`Ouvrir ou fermer ${d.nom}`});});
    if (ecran) ecran.userData.cible = { type: "editer_appareil", id: d.id, texte: `Modifier ${d.nom}` };
  }
  {
    const theme = teintesTheme();
    const titre = panneau(d.nom, { taille: 0.68, fond: theme.enseigne, encre: theme.encreEnseigne, rayon: 16 });
    titre.userData.enseigne = true;
    // Au-dessus du meuble : au-dessus de la rehausse d'une paillasse, du chapeau d'une armoire.
    titre.position.set(W / 2, d.hauteur + (d.allure === "paillasse" ? 3.9 : d.ep ? 1.4 + d.ep : 0.5), -D / 2);
    titre.userData.aspect = titre.scale.x / titre.scale.y;
    d.titreSalle = titre;
    groupe.add(titre);
  }
  if (d.paillasse) {
    const zone = pave(W, d.hauteur, 0.02, new THREE.MeshBasicMaterial({ visible: false }));
    zone.position.set(W / 2, d.hauteur / 2, 0.05);
    groupe.add(cliquable(zone, { type: "appareil", id: d.id, texte: `Ouvrir ${d.nom}`, seulementSalle: true }));
  }

  // Étiquette au sol : nom et capacité.
  if (d.empile) return groupe;
  const sol = panneau(`${d.nom} · ${d.a.boites} / ${d.a.places}`, { taille: 0.42, encre: "#374151", gras: false });
  sol.userData.enseigne = true;
  sol.center.set(0.5, 0.25);   // le bas du texte à son point d'ancrage : agrandi, il ne s'enfonce pas dans le sol
  Object.assign(sol.userData, { aspect: sol.scale.x / sol.scale.y, taille: sol.scale.y, place: W + 1.8, z: d.porteP + 0.88 });
  d.solSalle = sol;
  sol.position.set(W/2,-0.2-d.rehausse,d.porteP+0.88);
  groupe.add(sol);
  return groupe;
}
