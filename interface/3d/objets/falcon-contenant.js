/*
 * Falcon de 50 mL qui sert de contenant à des microtubes de 0,5 mL.
 *
 * Ouvert, le vrai bouchon du Falcon (toutes ses pièces) se dévisse et monte tout en haut ; les
 * microtubes sortent par le goulot et restent en suspension au-dessus du Falcon, en hélice autour de l’axe du goulot, sous le bouchon. Un trait relie chaque tube
 * à une étiquette plate qui dit ce qu'il contient.
 *
 * Renvoie la même structure que fabriquerBoiteOuverte, plus animer(v) que vue3d.js appelle à chaque
 * image avec l'avancement de l'ouverture (0 fermé → 1 ouvert).
 */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, toile } from "../outils.js";
import { construireFalconDebout, construireTube, placeMicro, echelleMicro } from "./tubes.js";

const ECHELLE = 3;

/** Étiquette plate (toujours face à l'écran, taille fixe) : nom en gras, contenu en dessous. */
function etiquetteTube(t) {
  const lignes = [t.nom || "", [t.position, t.statut === "sorti" ? traduire("Sorti") : t.echantillon || t.type_echantillon].filter(Boolean).join(" · ")];
  const carte = toile(`falcon-etiquette|${lignes.join("|")}|${t.couleur_vue || t.bouchon || ""}`, 384, 112, (g) => {
    g.clearRect(0, 0, 384, 112);
    g.fillStyle = "rgba(255,255,255,0.96)";
    g.beginPath(); g.roundRect(4, 4, 376, 104, 22); g.fill();
    g.strokeStyle = "rgba(15,23,42,0.18)"; g.lineWidth = 3; g.stroke();
    g.fillStyle = t.couleur_vue || (typeof etat !== "undefined" && etat?.bouchons?.[t.bouchon]) || "#f28c28";
    g.beginPath(); g.roundRect(18, 22, 12, 68, 6); g.fill();
    g.fillStyle = "#0f172a"; g.textBaseline = "middle";
    g.font = "700 40px system-ui, sans-serif"; g.fillText(lignes[0], 46, lignes[1] ? 40 : 56, 320);
    if (lignes[1]) { g.fillStyle = "#475569"; g.font = "500 28px system-ui, sans-serif"; g.fillText(lignes[1], 46, 80, 320); }
  });
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: carte, depthTest: false, transparent: true,
    toneMapped: false, sizeAttenuation: false }));
  sprite.scale.set(0.1, 0.029, 1);
  sprite.center.set(0, 0.5);
  sprite.renderOrder = 10;
  return sprite;
}

export function fabriquerFalconContenant(b, tubes) {
  const groupe = new THREE.Group();
  const L = 6, P = 6;
  // Le Falcon lui-même, debout, à l'échelle des microtubes qu'il contient ; vidé de son contenu congelé.
  const petit = /15\s*ml/i.test(b.parent?.type_tube || "");
  const falcon = construireFalconDebout({ nom: b.contenu, couleur_vue: b.couleur || "#2b7bd6" }, petit);
  falcon.scale.setScalar(ECHELLE);
  groupe.add(falcon);
  if (falcon.userData.contenu) falcon.userData.contenu.visible = false;
  falcon.updateMatrixWorld(true);
  const hauteur = falcon.userData.hauteur * ECHELLE;

  // Le bouchon entier (corps, jupe, nervures, dessus) dans un seul groupe, centré sur son axe.
  const pieces = (falcon.userData.piecesBouchon || [falcon.userData.bouchon]).filter(Boolean);
  const encombrement = new THREE.Box3();
  for (const p of pieces) encombrement.expandByObject(p);
  const centreBouchon = encombrement.getCenter(new THREE.Vector3());
  const bouchon = new THREE.Group();
  bouchon.position.copy(centreBouchon);
  groupe.add(bouchon);
  groupe.updateMatrixWorld(true);
  for (const p of pieces) bouchon.attach(p);
  const yBouchon = centreBouchon.y;
  const charniere = new THREE.Group();
  groupe.add(charniere);
  const ouvrir = b.parent ? { type: "tube", id: b.parent.id, texte: traduire("Fermer le Falcon") } : { type: "couvercle", texte: `${b.contenu} — ouvrir ou refermer le Falcon` };
  falcon.traverse((o) => { if (o.isMesh) cliquable(o, ouvrir); });
  bouchon.traverse((o) => { if (o.isMesh) cliquable(o, ouvrir); });

  // Chaque microtube : rangé dans le Falcon (fermé), en suspension au-dessus de lui (ouvert).
  const formes = new Map();
  const n = tubes.length;
  const rayon = 3.2, pas = Math.PI * 2 / 5;
  const base = hauteur + 1.3;                       // les tubes flottent au-dessus du goulot
  const trouInvisible = new THREE.MeshBasicMaterial({ visible: false });
  const positions = tubes.map((t, i) => {
    const angle = 0.13 - i * pas;
    const enLair = new THREE.Vector3(rayon * Math.cos(angle), base + i * 1.78, rayon * Math.sin(angle));
    const dedans = placeMicro(i, petit, n).multiplyScalar(ECHELLE);
    const penche = new THREE.Euler(0.18 * Math.sin(angle), 0, -0.18 * Math.cos(angle));
    const g = new THREE.Group();
    groupe.add(g);
    const corps = construireTube({ ...t, statut: t.statut || "present" }, 1, false, formes);
    corps.scale.setScalar(ECHELLE * 0.50);
    const cible = { type: b.parent ? "microtube" : "tube", id: t.id, texte: `${t.nom}` };
    corps.traverse((o) => { if (o.isMesh && !o.userData.inerte) cliquable(o, cible); });
    g.add(corps);
    // Zone de clic un peu plus large que le tube : un tube qui flotte s'attrape facilement.
    const zone = new THREE.Mesh(new THREE.BoxGeometry(1, 2.4, 1), trouInvisible);
    zone.position.y = 1.1;
    cliquable(zone, cible);
    g.add(zone);
    const trou = new THREE.Mesh(new THREE.CircleGeometry(0.01, 3), trouInvisible);
    trou.visible = false;
    g.add(trou);
    // Le trait part du tube vers l'étiquette, posée vers l'extérieur, du côté où flotte le tube.
    const etiquette = etiquetteTube(t);
    const decalage = new THREE.Vector3();
    const trait = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), decalage]),
      new THREE.LineBasicMaterial({ color: "#8299a7", transparent: true, opacity: 0.9, depthTest: false }));
    trait.frustumCulled = false;
    trait.renderOrder = 9;
    trait.raycast = () => {};
    etiquette.position.copy(decalage);
    etiquette.raycast = () => {};
    const repere = new THREE.Group();
    repere.add(trait, etiquette);
    repere.position.y = 1.25;
    g.add(repere);
    return { texte: t.position || t.id, groupe: g, tube: t, trou, corps, x: 0, z: 0, ligne: 0, colonne: i,
      hauteurBase: 0, angle, enLair, dedans, penche, repere, etiquette, trait };
  });

  // Répartir les noms dans le plan de la caméra, même après une rotation de la boîte.
  function placerEtiquettes(camera, largeur, hauteurVue) {
    groupe.updateWorldMatrix(true, true);
    const axe = groupe.getWorldPosition(new THREE.Vector3()).project(camera).x;
    const cotes = [[], []];
    for (const p of positions) if (p.repere.visible) {
      const point = p.repere.getWorldPosition(new THREE.Vector3()).project(camera);
      p.etiquette.visible = p.trait.visible = Math.abs(point.x) <= 1 && Math.abs(point.y) <= 1 && point.z < 1;
      if (!p.etiquette.visible) continue;
      cotes[Number(point.x >= axe)].push({ p, point, y: (1 - point.y) * hauteurVue / 2 });
    }
    const largeurNom = Math.min(116, largeur * 0.27);
    const taille = largeurNom * 2 / (hauteurVue * camera.projectionMatrix.elements[5] * groupe.getWorldScale(new THREE.Vector3()).x);
    for (const [droite, liste] of cotes.entries()) {
      liste.sort((a, b) => a.y - b.y);
      let precedent = 48;
      const pas = Math.min(37, (hauteurVue - 80) / Math.max(1, liste.length));
      for (const [i, { p, point, y }] of liste.entries()) {
        const ecart = Math.min(largeur * 0.17, 22 * (camera.view?.enabled ? camera.view.fullWidth / camera.view.width : 1));
        const bord = (point.x + 1) * largeur / 2 + (droite ? ecart : -ecart);
        const x = THREE.MathUtils.clamp(bord, droite ? 6 : largeurNom + 6, largeur - (droite ? largeurNom + 6 : 6));
        precedent = Math.min(Math.max(precedent + pas, y), hauteurVue - 18 - pas * (liste.length - i - 1));
        const cible = new THREE.Vector3(2 * x / largeur - 1, 1 - 2 * precedent / hauteurVue, point.z).unproject(camera);
        p.repere.worldToLocal(cible);
        p.etiquette.center.x = droite ? 0 : 1;
        p.etiquette.scale.set(taille, taille * 112 / 384, 1);
        p.etiquette.position.copy(cible);
        const points = p.trait.geometry.attributes.position;
        points.setXYZ(1, cible.x, cible.y, cible.z);
        points.needsUpdate = true;
      }
    }
  }

  const sommetNuee = Math.max(base, ...positions.map((p) => p.enLair.y)) + 1.9 + 0.5 + 1.5;

  // Fermé : tubes cachés dans le Falcon. En s'ouvrant : le bouchon se dévisse (il tourne en montant)
  // puis file tout en haut ; les tubes sortent l'un après l'autre par le goulot et se posent en l'air.
  const lisser = (x) => x * x * (3 - 2 * x);
  const goulot = new THREE.Vector3(0, hauteur + 0.4, 0);
  function animer(v) {
    const devisse = lisser(Math.min(1, v / 0.18));
    const monte = lisser(Math.max(0, Math.min(1, (v - 0.12) / 0.3)));
    bouchon.position.set(centreBouchon.x + monte * 0.4, yBouchon + devisse * 0.6 + monte * (sommetNuee - yBouchon), centreBouchon.z);
    bouchon.rotation.set(monte * 0.35, devisse * Math.PI * 4, 0);
    positions.forEach((p, i) => {
      const debut = 0.3 + 0.45 * ((n - 1 - i) / Math.max(1, n));
      const s = lisser(Math.max(0, Math.min(1, (v - debut) / 0.25)));
      // D'abord droit hors du goulot, puis vers sa place en l'air.
      const sortie = Math.min(1, s * 2), place = Math.max(0, s * 2 - 1);
      const avance = lisser(place);
      const angle = p.angle + (1 - avance) * Math.PI;
      p.groupe.scale.y = THREE.MathUtils.lerp(echelleMicro(n, petit), 1, sortie);
      p.groupe.position.lerpVectors(p.dedans, goulot, sortie);
      if (place) p.groupe.position.set(rayon * avance * Math.cos(angle),
        goulot.y + (p.enLair.y - goulot.y) * avance, rayon * avance * Math.sin(angle));
      p.groupe.rotation.set(p.penche.x * place, p.penche.y * place, p.penche.z * place);
      p.groupe.visible = true;
      p.repere.visible = s > 0.95;
      // L'étiquette et son trait restent droits, même si le tube penche.
      p.repere.quaternion.copy(p.groupe.quaternion).invert();
    });
  }
  animer(0);
  const plan = { cellule: 1, colonnes: 1, lignes: 1, libre: true, falconContenant: true, positions: [] };
  return { plan, groupe, charniere, couvercle: null, positions, L, P, hauteur: sommetNuee + 1, hauteurFalcon: hauteur,
    texturePlan: null, reperes: null, bandes: null, animer, placerEtiquettes, falconContenant: true };
}
