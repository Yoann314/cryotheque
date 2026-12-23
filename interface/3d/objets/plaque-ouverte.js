/*
 * Plaque de culture rangée, ouverte dans la vue « boîte ».
 *
 * Le modèle est celui de la vue générale (culture.js : plaqueCulture, plaque384, deepWell), vide.
 * On y ajoute seulement ce qui fait d'elle une plaque de l'inventaire : le milieu dans chaque puits
 * rempli (de la couleur de son contenu) et une cible cliquable par puits.
 *
 * Renvoie la même structure que fabriquerBoiteOuverte : chaque puits est une « position », son contenu
 * un « tube » que l'on choisit, déplace et édite comme dans une boîte.
 */
import * as THREE from "../../lib/three.module.min.js";
import { cliquable, memoireComptee, pilule } from "../outils.js";
import { PLAQUES, deepWell, plaque384, plaqueCulture } from "./culture.js";

const MM = 0.05; // même échelle que culture.js

/** Format de la plaque : grille, pas, taille et forme des puits, hauteur et niveau du milieu (mm). */
export function formatPlaque(b) {
  const n = b.positions?.length || b.capacite;
  if (b.plaque === "deep") return { modele: () => deepWell({ remplis: 0 }), nx: 12, nz: 8, pas: 9, cote: 8.2, H: 44, fond: 6, niveau: 26 };
  if (n === 384) return { modele: () => plaque384({ remplis: 0 }), nx: 24, nz: 16, pas: 4.5, cote: 3.7, H: 14.4, fond: 2.4, niveau: 7.4 };
  const f = PLAQUES[n] || PLAQUES[96];
  const fond = n >= 96 ? 2.8 : 2.2;
  return { modele: () => plaqueCulture(PLAQUES[n] ? n : 96, { remplis: 0, couvercle: true }), nx: f.nx, nz: f.nz, pas: f.pas,
    rayon: f.d / 2, H: f.H, fond, niveau: fond + (f.H - fond) * f.milieu };
}

const centre = (i, n, pas) => (i - (n - 1) / 2) * pas * MM;

export function fabriquerPlaqueOuverte(b, tubes) {
  const parTexte = new Map(tubes.map((t) => [t.position, t]));
  const f = formatPlaque(b);
  const groupe = new THREE.Group();
  const plaque = f.modele();
  groupe.add(plaque);
  plaque.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });

  // Le couvercle de la plaque se relève comme celui d'une boîte, autour de son bord arrière.
  const L = 127.8 * MM, P = 85.5 * MM, hauteur = f.H * MM;
  const charniere = new THREE.Group();
  charniere.position.set(0, hauteur + 0.08, -P / 2 - 0.05);
  groupe.add(charniere);
  const couvercle = plaque.getObjectByName("couvercle") || null;
  if (couvercle) {
    groupe.updateMatrixWorld(true);
    charniere.attach(couvercle);
    couvercle.traverse((o) => { if (o.isMesh) cliquable(o, { type: "couvercle", texte: "Couvercle de la plaque" }); });
  }

  // Milieu d'un puits rempli : même allure que dans la vue générale, teinte du contenu.
  const geoMilieu = f.rayon
    ? new THREE.CylinderGeometry((f.rayon - 0.05) * MM, (f.rayon - 0.05) * MM, (f.niveau - f.fond) * MM, 28)
    : new THREE.BoxGeometry((f.cote - 0.2) * MM, (f.niveau - f.fond) * MM, (f.cote - 0.2) * MM);
  const surface = new THREE.PlaneGeometry(f.pas * MM, f.pas * MM);
  const invisible = new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide });
  // Un anneau sur le bord du puits : allumé, il ne cache pas le milieu qui est dedans.
  const cadre = (c, i) => {
    const s = new THREE.Shape([[-c, -c], [c, -c], [c, c], [-c, c]].map(([x, y]) => new THREE.Vector2(x, y)));
    s.holes.push(new THREE.Path([[-i, -i], [-i, i], [i, i], [i, -i]].map(([x, y]) => new THREE.Vector2(x, y))));
    return new THREE.ShapeGeometry(s);
  };
  const ouverture = f.rayon ? new THREE.RingGeometry(f.rayon * MM * 0.74, f.rayon * MM, 32)
    : cadre(f.cote * MM / 2, f.cote * MM * 0.37);

  const positions = b.positions.map((p) => {
    const colonne = p.colonne - 1, ligne = p.ligne - 1;
    const x = centre(colonne, f.nx, f.pas), z = centre(ligne, f.nz, f.pas);
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    groupe.add(g);
    // Pastille au ras du puits : cachée au repos, vue3d.js l'allume sur le puits visé ou choisi.
    const trou = new THREE.Mesh(ouverture, new THREE.MeshBasicMaterial({ color: "#536775" }));
    trou.rotation.x = -Math.PI / 2;
    trou.position.y = hauteur + 0.01;
    trou.visible = false;
    trou.raycast = () => {};
    g.add(trou);
    const tube = parTexte.get(p.texte);
    const cible = tube ? { type: "tube", id: tube.id, texte: `${p.texte} — ${tube.nom}` }
      : { type: "position", texte: p.texte, texteInfo: `${p.texte} ${globalThis.traduire ? traduire("libre") : "libre"}` };
    const entree = { texte: p.texte, groupe: g, tube, trou, x, z, ligne, colonne, hauteurBase: 0 };
    if (tube) {
      const couleur = tube.couleur_vue || etat.bouchons?.[tube.bouchon] || "#d8325c";
      const m = new THREE.Mesh(geoMilieu, new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.15,
        transparent: true, opacity: 0.85, clearcoat: 0.6 }));
      m.position.y = ((f.fond + f.niveau) / 2) * MM;
      const corps = new THREE.Group();
      corps.add(m);
      // Le milieu ne « sort » pas du puits quand on le choisit (vue3d.js lève de hauteur + 0,8).
      corps.userData.hauteur = -0.8;
      cliquable(m, cible);
      g.add(corps);
      entree.corps = corps;
    }
    // La zone de clic est au niveau du milieu, pas au ras du bord : à travers le plastique on vise ce
    // que l'on voit au fond du puits ; au ras du bord, le clic tombait sur le puits de devant.
    const zone = new THREE.Mesh(surface, invisible);
    zone.rotation.x = -Math.PI / 2;
    zone.position.y = f.niveau * MM;
    g.add(zone);
    cliquable(zone, cible);
    return entree;
  });

  // Sous le couvercle, le contenu de chaque puits, écrit juste au-dessus de lui : couvercle relevé, on lit
  // la plaque comme dans un miroir, la rangée de devant en haut.
  const remplis = positions.filter((p) => p.tube);
  if (couvercle && remplis.length) {
    const echelle = (f.nx >= 24 && !memoireComptee() ? 2048 : 1024) / L;
    const c = document.createElement("canvas");
    c.width = Math.round(L * echelle); c.height = Math.round(P * echelle);
    const g = c.getContext("2d");
    const cote = f.pas * MM * echelle;
    g.textAlign = "center"; g.textBaseline = "middle";
    for (const p of remplis) {
      const cx = (p.x + L / 2) * echelle, cy = (P / 2 - p.z) * echelle;
      const couleur = p.tube.couleur_vue || etat.bouchons?.[p.tube.bouchon] || "#d8325c";
      g.fillStyle = "rgba(255,255,255,0.92)";
      g.beginPath(); g.arc(cx, cy, cote * 0.445, 0, Math.PI * 2); g.fill();
      g.strokeStyle = couleur; g.lineWidth = cote * 0.045; g.stroke();
      // Le nom, coupé en lignes courtes, à la plus grande taille qui tient dans la case.
      const mots = String(p.tube.nom || "").split(/\s+/).filter(Boolean);
      let taille = cote * 0.3, lignes = [];
      for (; taille >= cote * 0.12; taille *= 0.88) {
        g.font = `600 ${taille}px system-ui, sans-serif`;
        lignes = [];
        for (const mot of mots) {
          const essai = lignes.length ? `${lignes.at(-1)} ${mot}` : mot;
          if (lignes.length && g.measureText(essai).width <= cote * 0.72) lignes[lignes.length - 1] = essai;
          else lignes.push(mot);
        }
        if (lignes.length * taille * 1.1 <= cote * 0.54 && lignes.every((l) => g.measureText(l).width <= cote * 0.72)) break;
      }
      const max = Math.max(1, Math.floor(cote * 0.54 / (taille * 1.1)));
      if (lignes.length > max) { lignes = lignes.slice(0, max); lignes[max - 1] = `${lignes[max - 1].slice(0, -1)}…`; }
      g.fillStyle = "#14202b";
      lignes.forEach((l, i) => g.fillText(l, cx, cy + (i - (lignes.length - 1) / 2) * taille * 1.1, cote * 0.72));
    }
    const texture = new THREE.CanvasTexture(c);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 8;
    const etiquettes = new THREE.Mesh(new THREE.PlaneGeometry(L, P),
      new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false }));
    // Face tournée vers le bas quand le couvercle est fermé, vers nous quand il est relevé.
    etiquettes.rotation.x = Math.PI / 2;
    etiquettes.position.set(0, -0.075, P / 2 + 0.05);
    etiquettes.renderOrder = 3;
    etiquettes.raycast = () => {};
    charniere.add(etiquettes);
  }

  // Repères A, B… à gauche et 1, 2… devant, et bandes lumineuses : comme dans une boîte, la ligne et
  // la colonne du puits visé s'allument en entier (vue3d.js).
  const reperes = { lignes: [], colonnes: [] }, bandes = { lignes: [], colonnes: [] };
  const pas = f.pas * MM, taille = Math.min(0.3, Math.max(0.16, pas * 0.9));
  const lumiere = () => new THREE.MeshBasicMaterial({ color: "#ffd24d", transparent: true, opacity: 0,
    depthWrite: false, toneMapped: false, blending: THREE.AdditiveBlending });
  for (let j = 0; j < f.nz; j++) {
    const z = centre(j, f.nz, f.pas);
    const s = pilule(String.fromCharCode(65 + j), { taille });
    s.position.set(-L / 2 - 0.28, hauteur + 0.12, z);
    s.userData.taille = s.scale.clone();
    groupe.add(s); reperes.lignes[j] = s;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(L, pas * 0.92), lumiere());
    m.rotation.x = -Math.PI / 2; m.position.set(0, hauteur + 0.03, z);
    m.renderOrder = 3; m.visible = false; m.raycast = () => {};
    groupe.add(m); bandes.lignes[j] = m;
  }
  for (let i = 0; i < f.nx; i++) {
    const x = centre(i, f.nx, f.pas);
    const s = pilule(String(i + 1), { taille });
    s.position.set(x, hauteur + 0.12, P / 2 + 0.3);
    s.userData.taille = s.scale.clone();
    groupe.add(s); reperes.colonnes[i] = s;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(pas * 0.92, P), lumiere());
    m.rotation.x = -Math.PI / 2; m.position.set(x, hauteur + 0.032, 0);
    m.renderOrder = 3; m.visible = false; m.raycast = () => {};
    groupe.add(m); bandes.colonnes[i] = m;
  }

  const plan = { cellule: f.pas * MM, pasX: f.pas * MM, pasZ: f.pas * MM, colonnes: f.nx, lignes: f.nz, plaque: true,
    positions: positions.map((p) => ({ texte: p.texte, colonne: p.colonne, ligne: p.ligne, tube: p.tube })) };
  return { plan, groupe, charniere, couvercle, positions, L, P, hauteur, texturePlan: null, reperes, bandes };
}
