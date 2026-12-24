/* Aperçus des objets 3D existants pour la galerie (3d/galerie.html).
 *
 * Chaque aperçu reçoit les exemples fictifs (exemples.json) et rend un objet Three.js,
 * ou une chaîne SVG pour les objets dessinés à plat. Un nouvel objet peut déclarer ses
 * aperçus dans son propre module (export const apercus = {…}) : voir catalogue.json.
 */
import * as THREE from "../lib/three.module.min.js";
import { construireTube, construireFalcon, construireFalconDebout, construireLame } from "./objets/tubes.js";
import { construireBoite, fabriquerBoiteOuverte } from "./objets/boite.js";
import { construireAppareil } from "./objets/appareil.js";
import { construireRack, construireTiroir } from "./objets/rack.js";
import { decrireAppareil } from "./objets/plan-appareil.js";
import { construireDasri } from "./objets/dasri.js";
import { BOITE } from "./dimensions.js";
import { dire } from "./outils.js";

const tube = (nom, type_tube, extra = {}) => ({ id: nom, nom, type_tube, position: "A1", statut: "present", ...extra });

/** Plusieurs objets côte à côte, de gauche à droite, avec un écart. */
function rangee(objets, ecart = 0.4) {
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

function boiteOuverte(ex, cle, ouvert = 1.9) {
  const b = ex.boites[ex.boites_galerie[cle]];
  const tubes = Object.values(ex.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const o = fabriquerBoiteOuverte(b, tubes);
  o.charniere.rotation.x = -ouvert;
  return o.groupe;
}

// Les vignettes montrent les boîtes fermées, avec les mêmes pièces que dans l'inventaire.
function coffret(ex, options, lames = false) {
  const n = options.format?.colonnes || 6, lignes = options.format?.lignes || n;
  const grand = options.volume ? options.volume === "TT05" : n === 4;
  const b = ex.boites[ex.boites_galerie[lames ? "lames25" : grand ? "falcon50" : "falcon15"]];
  if (lames) return construireBoite({ ...b, contenu: dire("Lames"), couleur: null, capacite: options.format ? n * options.format.lignes : 100 });
  const tubes = Array.from({length: n*lignes}, (_,i) => ({ligne: Math.floor(i/n)+1, colonne: i%n+1}));
  return construireBoite({ ...b, contenu: grand ? "50 mL" : "15 mL", couleur: null, colonnes:n, lignes },
    options.contenu === false ? [] : tubes);
}

/** Boîte à grille fermée du sélecteur : la même que dans un tiroir, au format demandé. */
function grilleFermee(ex, options) {
  const { lignes = 9, colonnes = 9 } = options.format || {};
  const b = { ...ex.boites[ex.boites_galerie.grille9], contenu: "", remplissage: "", couleur: null, lignes, colonnes };
  const couleurs = ["#2459c4", "#a9d6fb", "#a89df5", "#f4f4f1"];
  const tubes = options.contenu === false ? [] : Array.from({ length: lignes * colonnes }, (_, i) => i).filter((i) => i % 3 === 0)
    .map((i) => ({ ligne: Math.floor(i / colonnes) + 1, colonne: i % colonnes + 1, couleur_vue: couleurs[i % 4] }));
  return construireBoite(b, tubes);
}

/** Boîte à Falcon couchés, fermée, ses quatre tubes devinés sous le capot. */
function couchesFermee(ex, options) {
  const b = { ...ex.boites[ex.boites_galerie.falcon4], contenu: "", remplissage: "", couleur: null, capacite: 4 };
  return construireBoite(b, options.contenu === false ? [] : [{}, {}, {}, {}]);
}

function appareil(ex, genre) {
  const a = ex.appareils.find((x) => (genre === "azote" ? x.genre === "azote" : x.genre !== "azote"));
  return construireAppareil(decrireAppareil(a));
}

function microtubes(types) {
  return rangee(types.map(([nom, type]) => construireTube(tube(nom, type), 1, false)), 0.35);
}

/** Le même tube fermé puis bouchon ouvert (bouchon à pression : il bascule sur sa charnière). */
function ouvertFerme(nom, type) {
  const ferme = construireTube(tube(nom, type), 1, false), ouvert = construireTube(tube(nom, type), 1, false);
  const axe = ouvert.userData.charniere;
  if (axe) {
    const pivot = new THREE.Group(); pivot.position.copy(axe); ouvert.add(pivot);
    pivot.attach(ouvert.userData.bouchon); pivot.attach(ouvert.userData.dessus);
    pivot.rotation.z = -Math.PI * 0.72;
  } else {
    // Bouchon à vis ou enfoncé : retiré et posé à côté du tube, le col visible.
    const b = ouvert.userData.bouchon, d = ouvert.userData.dessus;
    const bas = new THREE.Box3().setFromObject(b).min.y;
    const decalage = new THREE.Box3().setFromObject(b).max.x - new THREE.Box3().setFromObject(ouvert).min.x + 0.15;
    for (const o of [b, d]) { o.position.x += decalage; o.position.y -= bas - 0.02; }
  }
  return rangee([ferme, ouvert], 0.35);
}

/** Rack garni d'un des autres genres : étagère à boîtes (4 niveaux), tiroirs à Falcon (2 niveaux), pile libre. */
function rackDeGenre(ex, genre, options) {
  const falcon = genre === "falcon" || genre === "etagere_falcon", pile = genre === "pile", niveaux = falcon ? 2 : 4, profondeur = pile ? 2 : 3;
  const modeles = (falcon ? ["falcon15", "falcon50"] : ["grille9", "grille10"]).map((k) => ex.boites[ex.boites_galerie[k]]);
  const place = (t, p) => {
    const n = t * profondeur + p;
    const plein = pile ? t < 4 - p : n % 5 !== 4;       // une pile n'a pas de trou : 4 boîtes devant, 3 derrière
    return !options.vide && plein ? { boite: modeles[n % modeles.length].id, adresse: "" } : { boite: null, adresse: "" };
  };
  const a = { id: "APERCU", nom: "", type: "vertical", genre: "vertical", temperature: "-80 °C",
    racks: [{ id: "RK", etage: 1, position: 1, genre }], etages: [{ numero: 1, disposition: "racks", niveaux }],
    blocs: [{ titre: [], entetes: [falcon ? "Falcon" : "Rack 1"], lignes: Array.from({ length: niveaux }, (_, t) =>
      ({ libelle: `T${t + 1}`, groupes: [Array.from({ length: profondeur }, (_, p) => place(t, p))] })) }] };
  const d = decrireAppareil(a), e = d.etages[0], r = e.racks[0];
  const g = construireRack(d, e, r);
  // Un tiroir à moitié sorti montre ce qu'il contient.
  if (genre === "falcon") r.tiroirs[1].groupe.position.z = 1.35;
  // Une étagère se montre par son côté ouvert, une boîte à moitié sortie.
  if (r.lateral && !pile) {
    const sortie = r.tiroirs[1].boites.find((x) => x.b);
    if (sortie) sortie.mesh.position.x -= 0.45;
    const tourne = new THREE.Group();
    g.rotation.y = Math.PI * 0.36;
    tourne.add(g);
    return tourne;
  }
  return g;
}

export const apercus = {
  "micro-0-5": () => ouvertFerme("0,5 mL", "Microtube 0,5 mL à pression"),
  "micro-1-5": () => ouvertFerme("1,5 mL", "Microtube 1,5 mL à pression"),
  "micro-2": () => ouvertFerme("2 mL", "Microtube 2 mL à pression"),
  "micro-vis": () => rangee([ouvertFerme("1,5 mL", "Microtube 1,5 mL à vis"), ouvertFerme("2 mL", "Microtube 2 mL à vis")], 0.6),
  "cryo-4-5": () => ouvertFerme("4,5 mL", "Cryotube 4,5 mL à vis"),
  "facs": () => ouvertFerme("FACS", "Tube FACS 5 mL 12 x 75"),
  "hemolyse": () => rangee([ouvertFerme("Hémolyse", "Tube à hémolyse 12 x 75", ),
    ...[["EDTA", "Tube de prélèvement EDTA"], ["Hépar.", "Tube de prélèvement héparine"], ["Citrate", "Tube de prélèvement citrate"],
      ["Sec", "Tube de prélèvement sec"], ["Gel", "Tube de prélèvement gel SST"], ["Fluor.", "Tube de prélèvement fluorure"]]
      .map(([nom, type]) => construireTube(tube(nom, type), 1, false))], 0.3),
  "cryo-1-2": () => microtubes([["1,2 mL", "Cryotube 1,2 mL"]]),
  "cryo-2": () => microtubes([["2 mL", "Cryotube 2 mL à vis"]]),
  "tube-5": () => ouvertFerme("5 mL", "Tube 5 mL à vis"),
  "tube-5-pression": () => ouvertFerme("5 mL", "Tube 5 mL à pression"),
  "paillette": () => microtubes([["Paillette", "Paillette (azote)"]]),
  "falcon-15": () => rangee([construireFalconDebout(tube("Milieu", "Tube 15 mL"), true),
                             construireFalcon(tube("Milieu", "Tube 15 mL"), true)], 0.5),
  "falcon-50": () => rangee([construireFalconDebout(tube("Sérum", "Tube 50 mL"), false),
                             construireFalcon(tube("Sérum", "Tube 50 mL"), false)], 0.5),
  "boite-grille": (ex, options = {}) => options.miniature ? grilleFermee(ex, options)
    : rangee([boiteOuverte(ex, "grille9"), boiteOuverte(ex, "grille10")], 1),
  "boite-falcon": (ex, options = {}) => options.miniature ? coffret(ex, options)
    : rangee([boiteOuverte(ex, "falcon15"), boiteOuverte(ex, "falcon50")], 1),
  "boite-falcon-couches": (ex, options = {}) => options.miniature ? couchesFermee(ex, options) : boiteOuverte(ex, "falcon4"),
  "boite-lames": (ex, options = {}) => options.miniature ? coffret(ex, options, true)
    : rangee([boiteOuverte(ex, "lames25"), construireLame(tube("Coupe 1", "Lame de microscope"), 3)], 0.6),
  "sachet": (ex) => boiteOuverte(ex, "libre"),
  // Boîte haute de 3 pouces, 7 × 7, cryotubes de 4,5 mL : même construction que les autres boîtes.
  "boite-3-pouces": (ex) => {
    const base = ex.boites[ex.boites_galerie.grille9], L = "ABCDEFG", couleurs = ["#2563eb", "#f59e0b", "#16a34a", "#dc2626", "#f4f4f1"];
    const positions = [];
    for (let l = 1; l <= 7; l++) for (let c = 1; c <= 7; c++) positions.push({ ligne: l, colonne: c, texte: `${L[l - 1]}${c}` });
    const b = { ...base, id: "BX3P", contenu: "Plasma J0", lignes: 7, colonnes: 7, capacite: 49, remplissage: "30 / 49",
      hauteur: 3.4, couleur: null, positions };
    const tubes = positions.slice(0, 30).map((p, i) => tube(`P${i + 1}`, "Cryotube 4,5 mL à vis",
      { boite: b.id, position: p.texte, ligne: p.ligne, colonne: p.colonne, couleur_vue: couleurs[(p.ligne - 1) % couleurs.length] }));
    const o = fabriquerBoiteOuverte(b, tubes);
    o.charniere.rotation.x = -1.9;
    return o.groupe;
  },
  "boite-fermee": (ex) => construireBoite(ex.boites[ex.boites_galerie.grille9]),
  "rack-tiroirs": (ex) => {
    const d = decrireAppareil(ex.appareils.find((x) => x.genre !== "azote"));
    const e = d.etages[0], r = e.racks[0];
    return construireRack(d, e, r);
  },
  "rack-tablettes": (ex, options = {}) => rackDeGenre(ex, "etagere", options),
  "rack-tablettes-falcon": (ex, options = {}) => rackDeGenre(ex, "etagere_falcon", options),
  "rack-falcon": (ex, options = {}) => rackDeGenre(ex, "falcon", options),
  "rack-pile": (ex) => rackDeGenre(ex, "pile", {}),
  "tiroir": (ex) => {
    // Le tiroir le plus garni de la démo, sorti seul avec ses boîtes.
    const d = decrireAppareil(ex.appareils.find((x) => x.genre !== "azote"));
    const paires = d.etages.flatMap((e) => e.racks.flatMap((r) => r.tiroirs.map((t) => [r, t])));
    const pleines = ([, t]) => (t.places || []).filter((p) => p.place?.boite).length;
    const [r, t] = paires.sort((a, b) => pleines(b) - pleines(a))[0];
    return construireTiroir(d, r, t, r.profondeur);
  },
  "portoir-azote": (ex) => {
    const d = decrireAppareil(ex.appareils.find((x) => x.genre === "azote"));
    construireAppareil(d);
    // Le portoir le plus garni.
    const pleins = (x) => x.tiroirs.reduce((n, t) => n + t.places.filter((p) => p.place?.boite).length, 0);
    const r = d.etages.flatMap((e) => e.racks).filter((x) => x.groupe).sort((a, b) => pleins(b) - pleins(a))[0];
    const g = r.groupe;
    // Comme sur la photo, la tour est pleine : les places libres reçoivent des boîtes fictives.
    const modele = r.tiroirs.flatMap((t) => t.boites).find((x) => x.b)?.b;
    let n = 1;
    if (modele) for (const t of r.tiroirs) for (const x of t.boites.filter((x) => x.libre)) {
      const m = construireBoite({ ...modele, id: `${modele.id}-apercu-${n}`, contenu: `Boîte ${++n}` });
      m.position.set(x.mesh.position.x, x.mesh.position.y - 0.04 + BOITE.h / 2 + 0.035, x.mesh.position.z);
      x.mesh.visible = false; t.groupe.add(m);
    }
    g.parent?.remove(g);
    g.position.set(0, 0, 0);
    g.rotation.set(0, 0, 0);
    return g;
  },
  "moins-80": (ex, options = {}) => {
    if (options.miniature) return appareil(ex, "froid");
    // Fermé, puis porte grande ouverte.
    const a = ex.appareils.find((x) => x.genre !== "azote");
    const ouvert = decrireAppareil(a), g2 = construireAppareil(ouvert);
    ouvert.porte.rotation.y = Math.PI * 0.62;
    if (ouvert.poignee) ouvert.poignee.rotation.x = 0.5;
    return rangee([appareil(ex, "froid"), g2], 1.4);
  },
  "cuve-azote": (ex, options = {}) => {
    // Fermée et ouverte, canisters visibles dans la cuve ouverte.
    const a = ex.appareils.find((x) => x.genre === "azote");
    const ferme = construireAppareil(decrireAppareil(a));
    if (options.miniature) return ferme;
    const d = decrireAppareil(a), ouverte = construireAppareil(d);
    d.porte.rotation.x = -Math.PI * 0.58;
    for (const e of d.etages) if (e.canister) e.canister.visible = true;
    return rangee([ferme, ouverte], 0.9);
  },
  "dasri": () => {
    // Fermée et ouverte côte à côte.
    const [a, b] = [construireDasri(), construireDasri()];
    b.ouvrir(1);
    return rangee([a.groupe, b.groupe], 0.7);
  },
};
