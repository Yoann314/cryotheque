/* L'appareil que l'on compose dans l'atelier : ses étages, leurs pièces, et ce que chaque geste y change.
 *
 * Aucun dessin et aucune page ici. Le modèle est un objet simple, copiable (structuredClone) : un geste
 * part toujours d'une copie, ce qui donne l'annulation sans rien d'autre.
 *
 *   m.niveaux, du bas vers le haut :
 *     tablette  { colonnes, rangees, hauteur, taille }         clayette, étagère, plan de travail
 *     tiroirs   { tiroirs: [{ colonnes, couches, boites }] }   une rangée de bacs côte à côte ; dans un congélateur
 *                 à tiroirs, chacun a aussi { hauteur, rangees, nom, etagere } (étagère : ouverte, on y empile)
 *     racks     { places, racks: [{ position, modele, tiroirs, boites }] }
 *     cloison   {}                                             entre frigo et congélateur
 *
 * Un appareil existant garde la trace de ses anciennes adresses (`depuis`) : une pièce que l'on déplace
 * emporte ses boîtes. planLocal() donne la fiche que lit decrireAppareil(), sans passer par le serveur.
 */
import { ECART_ETAGE, PLATEAU, UNITE_CM } from "../dimensions.js";

/** « Rack 2 » n'est qu'un nom de départ : l'atelier ne montre que les noms donnés. */
const nomDonne = (nom) => (/^(?:Rack|Pile|Stack|Tiroir|Drawer|Portoir|Canne|Cane) \d+$/.test(nom || "") ? "" : nom || "");

let compteur = 0;
const id = (prefixe) => `${prefixe}${++compteur}`;
const borner = (v, a, b) => Math.max(a, Math.min(b, v));
const mot = (texte) => (typeof globalThis.traduire === "function" ? globalThis.traduire(texte) : texte);

export const LIMITES = { etages: 12, colonnes: 20, rangees: 8, places: 12, tiroirs: 6, couches: 6, boitesDeHaut: 8, niveaux: 16, boites: 10, canisters: 12 };
const TIROIR_MAX = 40;             // boîtes par tiroir (LIMITE, structure.py)
const HAUTEUR_MIN = 10, HAUTEUR_MAX = 120;   // cm entre deux clayettes
const HAUT_ETAGERE = 3;                       // boîtes que l'on empile sur une étagère neuve de congélateur
const RACK = { modele: "tiroirs", tiroirs: 4, boites: 5 };

/** Façon de se composer : frigo (clayettes et tiroirs), facade (tiroirs seuls), racks, coffre, azote, meuble. */
export function famille(m) {
  if (m.type === "tiroirs") return "facade";
  if (m.type === "azote") return "azote";
  if (m.type === "paillasse") return "meuble";
  if (m.allure === "coffre") return "coffre";
  return ["frigo", "combine"].includes(m.allure) ? "frigo" : "racks";
}
/** Vu d'en haut, couvercle ouvert. */
export const parDessus = (m) => ["coffre", "azote"].includes(famille(m));

export const niveauDe = (m, cle) => m.niveaux.find((n) => n.id === cle || n.racks?.some((r) => r.id === cle));
const cloison = (m) => m.niveaux.findIndex((n) => n.genre === "cloison");
const etagesReels = (m) => m.niveaux.filter((n) => n.genre !== "cloison");
/** Premier niveau mobile : le plan de travail d'une paillasse, lui, ne bouge pas. */
const premierMobile = (m) => (m.type === "paillasse" && m.allure === "paillasse" ? 1 : 0);

// --- Pièces neuves ----------------------------------------------------------------------------------

export const tablette = (m, plus = {}) => ({ id: id("n"), genre: "tablette", colonnes: m.colonnes, rangees: m.rangees,
  hauteur: null, taille: m.type === "paillasse" ? 10 : 13, ...plus });
/** Une rangée de `nombre` tiroirs qui se partagent la largeur, sur `couches` boîtes de haut. */
export function rangeeTiroirs(m, nombre = 1, couches = 2) {
  const n = { id: id("n"), genre: "tiroirs", hauteur: null, tiroirs: Array.from({ length: nombre }, () => ({ id: id("t"), couches })) };
  return partager(m, n);
}
const etageRacks = (m, places) => ({ id: id("n"), genre: "racks", places, racks: [] });
export const rack = (position, r = RACK) => ({ id: id("r"), position, modele: r.modele, tiroirs: r.tiroirs, boites: r.boites });

/** Les tiroirs d'une rangée se partagent la largeur ; leur contenance est ce qui y tient vraiment. */
function partager(m, n) {
  const colonnes = Math.max(1, Math.floor(m.colonnes / n.tiroirs.length)), facade = famille(m) === "facade";
  for (const t of n.tiroirs) {
    t.colonnes = colonnes;
    if (t.rangees >= m.rangees) delete t.rangees;   // aussi profond que l'appareil : il le suit
    const fond = t.rangees || m.rangees;
    if (t.etagere) { t.couches = 1; t.boites = colonnes * Math.min(fond, Math.floor(TIROIR_MAX / colonnes)); }
    else {
      while (t.couches > 1 && colonnes * fond * t.couches > TIROIR_MAX) t.couches--;
      t.boites = Math.min(TIROIR_MAX, colonnes * fond * t.couches);
    }
    if (facade) t.hauteur = borner(t.hauteur || (t.etagere ? HAUT_ETAGERE : t.couches), t.couches, LIMITES.boitesDeHaut);
    delete t.gabarit;
  }
  n.mesure = true;            // la forme vient des dimensions, plus de l'ancienne règle « d'après le nombre »
  return n;
}

// --- Appareils de départ ----------------------------------------------------------------------------

const MEUBLES = {
  etagere: { etages: 5, colonnes: 7, rangees: 3 },
  etagere_murale: { etages: 3, colonnes: 9, rangees: 2 },
  paillasse: { etages: 3, colonnes: 14, rangees: 5, rehausse: 2 },   // plan de travail, puis deux tablettes étroites
  placard: { etages: 4, colonnes: 9, rangees: 3 },
  armoire: { etages: 4, colonnes: 8, rangees: 3 },
  incubateur: { etages: 3, colonnes: 4, rangees: 4 },
};

/** Un appareil neuf, déjà utilisable tel quel. */
export function modeleNeuf(type, allure, temperature) {
  const m = { type, allure, temperature, nom: "", piece: "", tags: [], gabarit_boite: "GB01", dimensions: [null, null, null], voulu: [null, null, null],
    colonnes: 4, rangees: 3, rackChoisi: { ...RACK }, niveaux: [], origine: null, edition: null };
  const f = famille(m), repeter = (n, creer) => Array.from({ length: n }, creer);
  if (f === "facade") { m.colonnes = 2; m.niveaux = repeter(5, () => rangeeTiroirs(m, 2, 3)); }
  else if (allure === "frigo") m.niveaux = [rangeeTiroirs(m, 2), ...repeter(3, () => tablette(m))];
  else if (allure === "combine") m.niveaux = [...repeter(3, () => rangeeTiroirs(m, 1)), { id: id("n"), genre: "cloison" }, ...repeter(3, () => tablette(m))];
  else if (f === "azote") { m.rackChoisi = { modele: "tiroirs", tiroirs: 5, boites: 1 }; m.niveaux = repeter(4, () => canister(m)); }
  else if (f === "meuble") {
    const x = MEUBLES[allure] || MEUBLES.etagere;
    Object.assign(m, { colonnes: x.colonnes, rangees: x.rangees });
    m.niveaux = repeter(x.etages, (_, i) => tablette(m, x.rehausse && i ? { rangees: x.rehausse } : {}));
  } else m.niveaux = repeter(f === "coffre" ? 1 : 4, () => etageRacks(m, 4));
  return m;
}
function canister(m) {
  return { id: id("n"), genre: "racks", places: 1, racks: [rack(1, m.rackChoisi)] };
}

// --- Appareil existant ------------------------------------------------------------------------------

/** Lit un appareil de l'inventaire. `copie` : même intérieur, mais vide et sans lien avec l'original. */
export function depuisAppareil(a, gabarits, copie = false) {
  const o = structuredClone(a.description), fiche = (g) => gabarits.find((x) => x.id === g) || {};
  const m = { type: o.type, allure: o.allure || "", temperature: o.temperature, nom: a.nom, piece: o.piece || "", tags: o.tags || [],
    gabarit_boite: o.gabarit_boite, dimensions: o.dimensions || [null, null, null], colonnes: 0, rangees: 0,
    rackChoisi: { ...RACK }, niveaux: [], origine: o, edition: copie ? null : a.id, decor: copie ? "" : a.decor_porte || "" };
  m.voulu = [m.dimensions[0], null, m.dimensions[2]];
  const garde = (x) => (copie ? {} : x);
  const nomme = (i, position) => { const nom = !copie && nomDonne(a.racks?.find((r) => r.etage === i + 1 && r.position === position)?.nom); return nom ? { nom } : {}; };
  if (o.type === "tiroirs") {
    m.niveaux = [...(a.rangees_tiroirs || o.rangees || [])].reverse().map((r) => ({ id: id("n"), genre: "tiroirs", hauteur: null, mesure: true,
      tiroirs: r.map((t) => ({ id: id("t"), colonnes: t.largeur, couches: t.couches, boites: t.places, hauteur: t.hauteur || t.couches,
        ...(t.etagere ? { etagere: true } : {}), ...(t.bac ? { bac: true } : {}), ...(t.nom && !copie ? { nom: t.nom } : {}), ...garde({ numero: t.numero, avant: t }) })) }));
    m.colonnes = Math.max(1, ...m.niveaux.map((n) => n.tiroirs.reduce((s, t) => s + t.colonnes, 0)));
    const fond = (t) => Math.ceil(t.boites / (t.couches * t.colonnes)), tous = m.niveaux.flatMap((n) => n.tiroirs);
    m.rangees = Math.max(1, ...tous.map(fond));
    for (const t of tous) if (fond(t) < m.rangees) t.rangees = fond(t);
  } else {
    m.niveaux = (o.etages || []).map((e, i) => {
      const commun = { id: id("n"), hauteur: e.hauteur_utile || null, ...(e.nom && !copie ? { nom: e.nom } : {}), ...garde({ depuis: i + 1 }) };
      if (e.disposition === "vide") return { ...commun, genre: "cloison" };
      if (e.disposition === "ouverte") {
        const colonnes = e.colonnes_plateau || e.places, rangees = e.rangees_plateau || 1;
        return { ...commun, genre: "tablette", colonnes, rangees, taille: e.taille_carreau_cm || 10, avant: [colonnes, rangees],
          ...(e.colonnes_plateau ? {} : { sansGrille: true }) };
      }
      const poses = e.poses || Array.from({ length: e.racks }, (_, p) => ({ position: p + 1, gabarit: e.gabarit }));
      if (famille(m) === "frigo" && poses.length === e.racks && poses.every((p) => fiche(p.gabarit).tiroirs === 1)) {
        return { ...commun, genre: "tiroirs", mesure: Boolean(e.colonnes_plateau), tiroirs: poses.map((p) => {
          const boites = fiche(p.gabarit).places, colonnes = e.colonnes_plateau || (Math.ceil(boites / (boites >= 4 ? 2 : 1)) > 8 ? 3 : Math.ceil(boites / (boites >= 4 ? 2 : 1)) > 4 ? 2 : 1);
          return { id: id("t"), boites, colonnes, couches: e.colonnes_plateau ? Math.max(1, Math.ceil(boites / (colonnes * (e.rangees_plateau || 1)))) : boites >= 4 ? 2 : 1,
            gabarit: p.gabarit, ...nomme(i, p.position), ...garde({ depuis: [i + 1, p.position] }) };
        }) };
      }
      return { ...commun, genre: "racks", places: e.racks, gabarit: e.gabarit, racks: poses.map((p) => {
        const g = fiche(p.gabarit);
        return { id: id("r"), position: p.position, modele: g.genre || "tiroirs", tiroirs: g.tiroirs || 1, boites: g.places || 1, gabarit: p.gabarit,
          ...(o.type === "azote" ? {} : nomme(i, p.position)), ...garde({ depuis: [i + 1, p.position] }) };
      }) };
    });
    const tablettes = m.niveaux.filter((n) => n.genre === "tablette"), bacs = m.niveaux.filter((n) => n.genre === "tiroirs");
    m.colonnes = Math.max(1, ...tablettes.map((n) => n.colonnes), ...(tablettes.length ? [] : bacs.map((n) => n.tiroirs.reduce((s, t) => s + t.colonnes, 0))));
    m.rangees = Math.max(1, ...tablettes.map((n) => n.rangees), ...(tablettes.length ? [] : bacs.flatMap((n) => n.tiroirs.map((t) => Math.ceil(t.boites / (t.couches * t.colonnes))))));
    const premier = m.niveaux.flatMap((n) => n.racks || [])[0], vide = fiche((o.etages || []).find((e) => e.disposition === "racks")?.gabarit);
    if (premier) m.rackChoisi = { modele: premier.modele, tiroirs: premier.tiroirs, boites: premier.boites };
    else if (vide.id) m.rackChoisi = { modele: vide.genre || "tiroirs", tiroirs: vide.tiroirs, boites: vide.places };
  }
  m.structure = structure(m);
  return m;
}
/** Empreinte de l'intérieur : identique, la description d'origine est rendue telle quelle. */
const structure = (m) => JSON.stringify([m.niveaux, m.allure, m.type]);

// --- Description envoyée au serveur -------------------------------------------------------------------

const ANCIENNES_BOITES = ["GB07", "GB08", "GB09", "GBF50"];
export function versDescription(m) {
  const d = structuredClone(m.origine || {});
  Object.assign(d, { nom: m.nom.trim(), type: m.type, temperature: m.temperature, piece: m.piece, tags: [...m.tags], allure: m.allure,
    gabarit_boite: ANCIENNES_BOITES.includes(m.gabarit_boite) ? "GB01" : m.gabarit_boite, dimensions: [...m.dimensions] });
  delete d.rangees;
  if (m.origine && m.structure === structure(m)) return d;
  for (const cle of ["tiroirs", "colonnes_tiroirs", "facade_tiroirs", "numeros_tiroirs"]) delete d[cle];
  if (m.type === "tiroirs") {
    d.etages = [];
    d.rangees_tiroirs = [...m.niveaux].reverse().map((n) => n.tiroirs.map((t) => ({ ...(t.numero ? { numero: t.numero } : {}),
      places: t.boites, largeur: t.colonnes, couches: t.couches, hauteur: t.hauteur || t.couches, etagere: Boolean(t.etagere), bac: Boolean(t.bac), nom: t.nom || "" })));
  } else d.etages = m.niveaux.map((n) => ({ ...etageDecrit(m, n), nom: n.nom || "", ...(m.edition ? { depuis: n.depuis || 0 } : {}) }));
  return d;
}

function etageDecrit(m, n) {
  const hauteur = n.hauteur ? { hauteur_utile: n.hauteur } : {};
  if (n.genre === "cloison") return { disposition: "vide" };
  if (n.genre === "tablette") return n.sansGrille ? { disposition: "ouverte", places: n.colonnes, ...hauteur }
    : { disposition: "ouverte", places: n.colonnes * n.rangees, colonnes_plateau: n.colonnes, rangees_plateau: n.rangees, taille_carreau_cm: n.taille, ...hauteur };
  if (n.genre === "tiroirs") return { disposition: "racks", racks: n.tiroirs.length, gabarit: n.tiroirs[0].gabarit || "GR04", tiroirs: 1, places_tiroir: n.tiroirs[0].boites,
    ...(n.mesure ? { colonnes_plateau: n.tiroirs[0].colonnes, rangees_plateau: n.tiroirs[0].rangees || m.rangees } : {}), ...hauteur,
    poses: n.tiroirs.map((t, i) => ({ position: i + 1, tiroirs: 1, places_tiroir: t.boites, genre: "tiroirs", nom: t.nom || "",
      ...(t.gabarit ? { gabarit: t.gabarit } : {}), ...(t.depuis ? { depuis: t.depuis } : {}) })) };
  const premier = n.racks[0] || { modele: m.rackChoisi.modele, tiroirs: m.rackChoisi.tiroirs, boites: m.rackChoisi.boites, gabarit: n.gabarit };
  return { disposition: "racks", racks: n.places, genre: premier.modele, tiroirs: premier.tiroirs, places_tiroir: premier.boites, ...(premier.gabarit ? { gabarit: premier.gabarit } : {}),
    poses: n.racks.map((r) => ({ position: r.position, genre: r.modele, tiroirs: r.tiroirs, places_tiroir: r.boites,
      ...(m.type === "azote" ? {} : { nom: r.nom || "" }), ...(r.gabarit ? { gabarit: r.gabarit } : {}), ...(r.depuis ? { depuis: r.depuis } : {}) })) };
}

// --- Contenu d'un appareil existant ---------------------------------------------------------------------

const cle = (etage, rackN, tiroir, place) => [etage, rackN, tiroir, place].map((x) => x ?? "").join("|");
/** Boîtes et objets posés de l'appareil modifié, rangés par ancienne adresse. */
export function contenuDe(etat, appareil) {
  const boites = new Map(), dessus = new Map();     // dessus : boîtes empilées sur chaque case d'une étagère
  let total = 0;
  for (const b of Object.values(etat.boites || {})) {
    if (b.appareil !== appareil.id || !b.adresse) continue;
    // NOM-étage-rack-tiroir-place, NOM-étage-place sur une tablette, NOM-tiroir-place en façade.
    const n = b.adresse.slice(appareil.nom.length + 1).split("-").map(Number);
    total++;
    const sol = n.length === 2 && appareil.genre !== "tiroirs" && etat.plateaux_objets?.[`${appareil.id}:${n[0]}`]?.places;
    if (sol && n[1] > sol) {
      const ici = cle(n[0], null, null, (n[1] - 1) % sol + 1);
      dessus.set(ici, [...(dessus.get(ici) || []), { id: b.id, couche: Math.floor((n[1] - 1) / sol) }]);
      continue;
    }
    boites.set(n.length > 2 ? cle(...n) : appareil.genre === "tiroirs" ? cle(null, null, ...n) : cle(n[0], null, null, n[1]), b.id);
  }
  return { boites, dessus, total, objets: Object.values(etat.objets_poses || {}).filter((o) => o.appareil === appareil.id) };
}
/** Ancienne adresse de la place `p` d'une tablette dont le nombre de colonnes a pu changer. */
function anciennePlace(n, p) {
  if (!n.avant || n.sansGrille) return p;
  const c = (p - 1) % n.colonnes, r = Math.floor((p - 1) / n.colonnes);
  return c < n.avant[0] && r < n.avant[1] ? r * n.avant[0] + c + 1 : null;
}
/** Boîte rangée à une ancienne adresse, ou null. */
const boiteDe = (contenu, ...adresse) => contenu?.boites.get(cle(...adresse)) || null;
/** Boîtes empilées sur la case `p` d'une ancienne étagère : [{id, couche}]. */
const empileesDe = (contenu, etage, p) => contenu?.dessus?.get(cle(etage, null, null, p)) || [];

/** Où va la place p d'un tiroir ou d'une étagère de façade qui change de forme (_place_apres, structure.py). */
function placeApres(p, avant, apres) {
  if (!avant.etagere && !apres.etagere) return p <= apres.places ? p : null;
  const [solAvant, solApres] = [avant, apres].map((f) => (f.etagere ? f.places : Math.ceil(f.places / f.couches)));
  const couche = Math.floor((p - 1) / solAvant), reste = (p - 1) % solAvant, colonne = reste % avant.largeur;
  const q = Math.floor(reste / avant.largeur) * apres.largeur + colonne + 1;
  if (colonne >= apres.largeur || q > solApres || couche >= (apres.etagere ? apres.hauteur : apres.couches)) return null;
  const n = q + couche * solApres;
  return apres.etagere || n <= apres.places ? n : null;
}
/** Boîtes d'un tiroir de façade, par place d'arrivée. */
function boitesDuTiroir(contenu, t) {
  const res = new Map();
  if (!contenu || !t.numero) return res;
  const avant = t.avant || { etagere: false, places: t.boites, couches: t.couches, largeur: t.colonnes };
  const apres = { etagere: Boolean(t.etagere), places: t.boites, couches: t.couches, hauteur: t.hauteur || t.couches, largeur: t.colonnes };
  for (let p = 1; p <= avant.places * (avant.etagere ? LIMITES.boitesDeHaut : 1); p++) {
    const b = boiteDe(contenu, null, null, t.numero, p), q = b && placeApres(p, avant, apres);
    if (q) res.set(q, b);
  }
  return res;
}

/** Ce qui ne trouve plus sa place : boîtes à ranger ailleurs, objets posés qui bloquent, places libres. */
export function bilan(m, contenu) {
  const places = capacite(m);
  if (!contenu) return { places, boites: 0, perdues: [], objets: [], libres: places };
  const gardees = new Set(), voir = (b) => { if (b) gardees.add(b); };
  for (const n of m.niveaux) {
    if (n.genre === "tablette" && n.depuis) for (let p = 1; p <= n.colonnes * n.rangees; p++) { const q = anciennePlace(n, p);
      if (q) { voir(boiteDe(contenu, n.depuis, null, null, q)); for (const b of empileesDe(contenu, n.depuis, q)) voir(b.id); } }
    for (const t of n.tiroirs || []) if (t.numero) boitesDuTiroir(contenu, t).forEach(voir);
      else if (t.depuis) for (let p = 1; p <= t.boites; p++) voir(boiteDe(contenu, ...t.depuis, 1, p));
    for (const r of n.racks || []) if (r.depuis) for (let t = 1; t <= r.tiroirs; t++) for (let p = 1; p <= r.boites; p++) voir(boiteDe(contenu, ...r.depuis, t, p));
  }
  const objets = contenu.objets.filter((o) => {
    if (m.type === "tiroirs") {
      const t = m.niveaux.flatMap((x) => x.tiroirs).find((x) => x.numero === o.plateau);
      return !t?.etagere || o.colonne + o.largeur - 1 > t.colonnes || (o.rangee + o.profondeur - 1) * t.colonnes > t.boites;
    }
    const n = m.niveaux.find((x) => x.genre === "tablette" && x.depuis === o.plateau);
    return !n || o.colonne + o.largeur - 1 > n.colonnes || o.rangee + o.profondeur - 1 > n.rangees;
  });
  const toutes = [...contenu.boites.values(), ...[...contenu.dessus.values()].flat().map((b) => b.id)];
  return { places, boites: contenu.total, perdues: toutes.filter((b) => !gardees.has(b)), objets, libres: places - gardees.size };
}

export const capaciteNiveau = (n) => (n.genre === "tablette" ? n.colonnes * n.rangees
  : (n.tiroirs || []).reduce((s, t) => s + t.boites, 0) + (n.racks || []).reduce((s, r) => s + r.tiroirs * r.boites, 0));
export const capacite = (m) => m.niveaux.reduce((s, n) => s + capaciteNiveau(n), 0);

/** Ce tiroir contient-il des boîtes ? */
export const tiroirOccupe = (contenu, t) => Boolean(contenu) && (t.numero ? boitesDuTiroir(contenu, t).size > 0 || contenu.objets.some((o) => o.plateau === t.numero)
  : Boolean(t.depuis) && Array.from({ length: t.boites }, (_, p) => boiteDe(contenu, ...t.depuis, 1, p + 1)).some(Boolean));
/** Des objets (portoirs, flacons…) sont posés sur cette étagère : ils n'ont pas d'autre place où aller. */
export const porteObjets = (contenu, n) => Boolean(contenu?.objets.some((o) => (n?.genre === "tablette" ? n.depuis === o.plateau
  : n?.tiroirs?.some((t) => t.etagere && t.numero === o.plateau))));

// --- Fiche lue par la 3D ----------------------------------------------------------------------------------

/** Numéros des tiroirs d'une façade : les anciens gardent le leur, les neufs prennent le suivant, de bas en haut. */
export function numerosFacade(m) {
  const pris = new Set(m.niveaux.flatMap((n) => n.tiroirs.map((t) => t.numero).filter(Boolean)));
  let suivant = 1;
  return m.niveaux.map((n) => n.tiroirs.map((t) => {
    if (t.numero) return t.numero;
    while (pris.has(suivant)) suivant++;
    pris.add(suivant);
    return suivant;
  }));
}

/** Même forme que l'appareil rendu par /api/etat : de quoi le décrire et le construire en 3D tout de suite. */
export function planLocal(m, contenu = null) {
  const f = famille(m), nom = m.nom || "—", total = capacite(m);
  const a = { id: m.edition || "atelier", nom, type: "", genre: m.type, temperature: m.temperature, allure: m.allure, decor_porte: m.decor || "", tags: [], places: total,
    boites: contenu?.total || 0, empiles: [], racks: [], etages: [], rangees_tiroirs: null, plateaux: {}, description: { etages: [], dimensions: m.dimensions } };
  if (f === "facade") {
    const numeros = numerosFacade(m), large = Math.max(1, ...m.niveaux.flatMap((n) => n.tiroirs.map((t) => t.boites)));
    const lignes = m.niveaux.map((n, i) => ({ libelle: `T${numeros[i][0]}`, groupes: n.tiroirs.map((t, j) => {
      const base = `${nom}-${numeros[i][j]}-`, boites = boitesDuTiroir(contenu, t);
      for (const [q, boite] of boites) if (q > t.boites)
        a.empiles.push({ adresse: base + q, boite, couche: Math.floor((q - 1) / t.boites), sur: `${base}${(q - 1) % t.boites + 1}` });
      return Array.from({ length: large }, (_, p) => (p < t.boites ? { adresse: base + (p + 1), boite: boites.get(p + 1) || null } : null));
    }) }));
    a.empiles.sort((x, y) => x.couche - y.couche);
    a.rangees_tiroirs = m.niveaux.map((n, i) => n.tiroirs.map((t, j) => ({ numero: numeros[i][j], places: t.boites, largeur: t.colonnes, couches: t.couches,
      hauteur: t.hauteur || t.couches, etagere: Boolean(t.etagere), bac: Boolean(t.bac), nom: t.nom || "" }))).reverse();
    a.blocs = [{ titre: [""], entetes: [], lignes: lignes.reverse() }];
    return a;
  }
  const positions = Math.max(0, ...m.niveaux.map((n) => (n.genre === "racks" ? n.places : n.tiroirs?.length || 0)));
  a.blocs = m.niveaux.map((n, i) => {
    const numero = i + 1, titre = [`${mot(m.type === "paillasse" ? "Étagère" : f === "azote" ? "Canister" : "Étage")} ${numero}${n.nom ? ` — ${n.nom}` : ""}`];
    a.description.etages.push(etageDecrit(m, n));
    a.etages.push({ numero, nom: n.nom || "", disposition: n.genre === "tablette" ? "ouverte" : n.genre === "cloison" ? "vide" : "racks", niveaux: m.rackChoisi.tiroirs });
    if (n.genre === "cloison") return { titre, entetes: [], lignes: [{ libelle: "", groupes: [[null]] }] };
    if (n.genre === "tablette") {
      a.plateaux[numero] = n.depuis || 0;
      return { titre, entetes: [], lignes: [{ libelle: "", groupes: [Array.from({ length: n.colonnes * n.rangees }, (_, p) => {
        const q = n.depuis ? anciennePlace(n, p + 1) : null;
        if (q) for (const b of [...empileesDe(contenu, n.depuis, q)].sort((x, y) => x.couche - y.couche))
          a.empiles.push({ adresse: `${nom}-${numero}-${b.couche * n.colonnes * n.rangees + p + 1}`, boite: b.id, couche: b.couche, sur: `${nom}-${numero}-${p + 1}` });
        return { adresse: `${nom}-${numero}-${p + 1}`, boite: q ? boiteDe(contenu, n.depuis, null, null, q) : null };
      })] }] };
    }
    const pieces = n.tiroirs ? n.tiroirs.map((t, j) => ({ position: j + 1, tiroirs: 1, boites: t.boites, depuis: t.depuis })) : n.racks;
    const parPosition = new Map(pieces.map((p) => [p.position, p])), hauts = Math.max(1, ...pieces.map((p) => p.tiroirs));
    for (const r of n.racks || []) a.racks.push({ etage: numero, position: r.position, genre: r.modele, nom: r.nom || "", tags: [] });
    (n.tiroirs || []).forEach((t, j) => a.racks.push({ etage: numero, position: j + 1, genre: "tiroirs", nom: t.nom || "", tags: [] }));
    const lignes = Array.from({ length: hauts }, (_, t) => ({ libelle: `T${t + 1}`, groupes: Array.from({ length: Math.max(1, positions) }, (_, g) => {
      const p = parPosition.get(g + 1);
      if (!p || t >= p.tiroirs) return Array(p ? p.boites : f === "racks" || f === "coffre" ? m.rackChoisi.boites : 1).fill(null);
      return Array.from({ length: p.boites }, (_, q) => ({ adresse: `${nom}-${numero}-${g + 1}-${t + 1}-${q + 1}`, boite: p.depuis ? boiteDe(contenu, ...p.depuis, t + 1, q + 1) : null }));
    }) }));
    return { titre, entetes: Array.from({ length: positions }, (_, g) => (parPosition.has(g + 1) ? f === "azote" ? `${mot("Portoir")} ${g + 1}` : parPosition.get(g + 1).nom || `Rack ${g + 1}` : "")), lignes };
  });
  // Un étage n'a pas plus de positions que ses places : au-delà, ce n'est pas une place libre.
  m.niveaux.forEach((n, i) => { if (n.genre === "racks") for (const l of a.blocs[i].lignes) l.groupes.length = Math.max(1, n.places); });
  return a;
}

// --- Gestes : chacun modifie le modèle reçu (une copie) et rend l'identifiant concerné, ou null --------------

/** L'appareil reprend la taille de son contenu, sauf les cotes saisies en centimètres. */
const ajuste = (m) => { m.dimensions = [...(m.voulu || [null, null, null])]; };
/** Nom libre d'un étage, d'un canister, d'un rack ou d'un tiroir ; son numéro reste l'adresse. */
export function nommerPiece(m, piece, nom) {
  const n = niveauDe(m, piece) || m.niveaux.find((x) => x.tiroirs?.some((t) => t.id === piece));
  const cible = [n, ...(n?.racks || []), ...(n?.tiroirs || [])].find((x) => x?.id === piece);
  if (!cible || (cible.nom || "") === nom) return null;
  if (nom) cible.nom = nom; else delete cible.nom;
  return n.id;
}

/** Où une pièce cliquée dans la réserve va se ranger d'elle-même. */
export function placeNaturelle(m, genre) {
  const c = cloison(m);
  if (genre !== "tiroirs" || famille(m) === "facade") return m.niveaux.length;
  if (c >= 0) return c;                            // combiné : en haut du congélateur
  let i = 0;                                       // réfrigérateur : au-dessus des bacs du bas
  while (m.niveaux[i]?.genre === "tiroirs") i++;
  return i;
}

/** Tablette à l'image de sa voisine ; au-dessus d'un plan de travail, elle est moins profonde que lui. */
const comme = (m, voisin) => (!voisin ? {} : { colonnes: voisin.colonnes, taille: voisin.taille,
  ...(premierMobile(m) && voisin === m.niveaux[0] ? { rangees: Math.min(2, m.rangees) } : { rangees: voisin.rangees, hauteur: voisin.hauteur }) });

/** Un niveau neuf du genre demandé, à l'image de ceux qui sont déjà là. `nombre` : tiroirs côte à côte. */
export function niveauNeuf(m, genre, nombre = 1) {
  const voisin = [...m.niveaux].reverse().find((n) => n.genre === genre);
  if (genre === "tablette" && !voisin && famille(m) === "racks") {
    // Étage ouvert d'un congélateur : aussi large et profond que ses racks.
    const c = cotes(m);
    return tablette(m, { colonnes: c.largeur.n, rangees: c.profondeur.n });
  }
  if (genre === "tablette") return tablette(m, comme(m, voisin));
  if (genre === "etagere" || genre === "bac") {                       // congélateur à tiroirs : une étagère ouverte sur toute la largeur
    const n = rangeeTiroirs(m, 1, 1);
    n.tiroirs[0].etagere = true;
    if (genre === "bac") n.tiroirs[0].bac = true;      // la même place, dans un tiroir qui se tire
    delete n.tiroirs[0].hauteur;
    return partager(m, n);
  }
  if (genre === "tiroirs") return rangeeTiroirs(m, Math.min(nombre, tiroirsMax(m)), voisin?.tiroirs.find((t) => !t.etagere)?.couches || 2);
  if (genre === "canister") return canister(m);
  return etageRacks(m, Math.max(1, ...m.niveaux.map((n) => n.places || 0)));
}

/** Où un étage peut vraiment se poser : au-dessus d'un plan de travail, et sans vider une partie d'un combiné. */
export function indexPossible(m, index) {
  const c = cloison(m), n = m.niveaux.length;
  if (c === 0) return 0;
  return c > 0 && c === n - 1 ? n : borner(index, premierMobile(m), n);
}
export function inserer(m, niveau, index) {
  if (etagesReels(m).length >= LIMITES.etages) return null;
  m.niveaux.splice(indexPossible(m, index), 0, niveau);
  ajuste(m);
  return niveau.id;
}

/** Peut-on retirer cette pièce ? Il reste toujours un étage, et un dans chaque partie d'un combiné. */
export function retirable(m, piece) {
  const i = m.niveaux.findIndex((n) => n.id === piece);
  if (i < 0) return true;
  const c = cloison(m);
  if (m.niveaux[i].genre === "cloison" || i < premierMobile(m)) return false;
  if (c < 0) return m.niveaux.length > 1;
  return i < c ? c > 1 : m.niveaux.length - c > 2;
}
export const deplacable = (m, piece) => { const i = m.niveaux.findIndex((n) => n.id === piece);
  return i < 0 || (i >= premierMobile(m) && m.niveaux[i].genre !== "cloison"); };

export function retirer(m, piece) {
  const n = niveauDe(m, piece);
  if (!n || !retirable(m, piece)) return null;
  if (n.id !== piece) { n.racks = n.racks.filter((r) => r.id !== piece); return piece; }
  m.niveaux = m.niveaux.filter((x) => x !== n);
  ajuste(m);
  return piece;
}

/** Change un étage de rang ; `index` se compte sans lui. */
export function deplacer(m, piece, index) {
  const i = m.niveaux.findIndex((n) => n.id === piece);
  if (i < 0 || !deplacable(m, piece)) return null;
  const [n] = m.niveaux.splice(i, 1);
  m.niveaux.splice(indexPossible(m, index), 0, n);
  return m.niveaux.indexOf(n) === i ? null : piece;
}
/** Deux canisters échangent leurs places : autour d'une cuve, rien d'autre ne bouge. */
export function echanger(m, a, b) {
  const [i, j] = [a, b].map((x) => m.niveaux.findIndex((n) => n.id === x));
  if (i < 0 || j < 0 || i === j) return null;
  [m.niveaux[i], m.niveaux[j]] = [m.niveaux[j], m.niveaux[i]];
  return a;
}

/** Copie d'un étage, vide, posée juste au-dessus ; copie d'un rack à la première place libre. */
export function dupliquer(m, piece) {
  const n = niveauDe(m, piece);
  if (!n) return null;
  if (n.id !== piece) {
    const r = n.racks.find((x) => x.id === piece), place = premierePlace(m, n);
    return place ? poserRack(m, place.niveau, place.position, rack(place.position, r)) : null;
  }
  const c = n.genre === "tablette" ? tablette(m, comme(m, n)) : structuredClone(n);
  c.id = id("n"); delete c.depuis; delete c.nom;
  for (const t of c.tiroirs || []) { t.id = id("t"); delete t.depuis; delete t.numero; delete t.avant; delete t.nom; }
  for (const r of c.racks || []) { r.id = id("r"); delete r.depuis; delete r.nom; }
  return inserer(m, c, m.niveaux.indexOf(n) + 1);
}

/** Règle une rangée : nombre de tiroirs côte à côte, boîtes empilées. `occupe(t)` : ce tiroir contient des
 *  boîtes ; on retire d'abord les tiroirs vides. */
export function reglerTiroirs(m, niveau, { nombre, couches, hauteur }, occupe = () => false) {
  const n = niveauDe(m, niveau);
  if (nombre) {
    nombre = borner(nombre, 1, tiroirsMax(m));
    while (n.tiroirs.length > nombre) {
      const vide = n.tiroirs.findLastIndex((t) => !occupe(t));
      n.tiroirs.splice(vide < 0 ? n.tiroirs.length - 1 : vide, 1);
    }
    const modele = n.tiroirs[0];
    while (n.tiroirs.length < nombre) n.tiroirs.push({ id: id("t"), couches: modele.couches, hauteur: modele.hauteur,
      ...(modele.etagere ? { etagere: true } : {}), ...(modele.bac ? { bac: true } : {}), ...(modele.rangees ? { rangees: modele.rangees } : {}) });
  }
  if (couches) for (const t of n.tiroirs) t.couches = borner(couches, 1, LIMITES.couches);
  // Une rangée a la hauteur de son tiroir le plus haut : ils la partagent tous.
  if (hauteur) for (const t of n.tiroirs) { t.hauteur = borner(hauteur, 1, LIMITES.boitesDeHaut); t.couches = Math.min(t.couches, t.hauteur); }
  partager(m, n);
  ajuste(m);
  return n.id;
}
/** Règle un seul tiroir de congélateur : { couches }, { rangees }, { etagere } ou { nom }. */
export function reglerTiroir(m, niveau, tiroir, change) {
  const n = niveauDe(m, niveau), t = n?.tiroirs?.find((x) => x.id === tiroir);
  if (!t) return null;
  Object.assign(t, change);
  if (change.couches) for (const x of n.tiroirs) x.hauteur = Math.max(x.hauteur || 1, change.couches);
  if ("nom" in change) return n.id;                // rien d'autre ne bouge
  if (!t.bac) delete t.bac;
  if (change.etagere === false) { delete t.etagere; t.couches = 1; }
  partager(m, n);
  ajuste(m);
  return n.id;
}
/** Boîtes de haut d'une rangée de congélateur. */
export const hautDe = (n) => Math.max(...n.tiroirs.map((t) => t.hauteur || t.couches));
export const tiroirsMax = (m) => Math.min(LIMITES.tiroirs, m.colonnes);
/** Boîtes que l'on peut empiler dans les tiroirs de cette rangée. */
export const couchesMax = (m, n) => borner(Math.floor(TIROIR_MAX / (n.tiroirs[0].colonnes * m.rangees)), 1, LIMITES.couches);

// Racks

const libresDe = (n) => { const prises = new Set(n.racks.map((r) => r.position));
  return Array.from({ length: n.places }, (_, i) => i + 1).filter((p) => !prises.has(p)); };
/** Le dernier rack choisi, dans une autre famille : un tiroir à Falcon est deux fois plus haut qu'un autre. */
export function rackDuGenre(m, modele) {
  const haut = (x) => x.includes("falcon"), { tiroirs, boites } = m.rackChoisi;
  const niveaux = haut(modele) === haut(m.rackChoisi.modele) ? tiroirs : haut(modele) ? Math.ceil(tiroirs / 2) : tiroirs * 2;
  return { modele, tiroirs: borner(niveaux, 1, LIMITES.niveaux), boites };
}
/** Nombre de places d'un seul étage à racks, jamais en deçà d'un rack déjà posé. */
export function reglerPlaces(m, niveau, places) {
  const n = niveauDe(m, niveau);
  if (!n?.racks) return null;
  n.places = borner(places, Math.max(1, ...n.racks.map((r) => r.position)), LIMITES.places);
  ajuste(m);
  return n.id;
}
/** Première place libre : l'étage donné d'abord, puis les autres, de haut en bas comme on les regarde. */
export function premierePlace(m, dabord = null) {
  for (const n of [dabord, ...[...m.niveaux].reverse()]) if (n?.racks) { const [position] = libresDe(n); if (position) return { niveau: n.id, position }; }
  return null;
}
export function poserRack(m, niveau, position, r) {
  const n = niveauDe(m, niveau);
  if (!n?.racks || position < 1 || position > n.places || n.racks.some((x) => x.position === position)) return null;
  n.racks.push({ ...r, position });
  n.racks.sort((a, b) => a.position - b.position);
  m.rackChoisi = { modele: r.modele, tiroirs: r.tiroirs, boites: r.boites };
  return r.id;
}
/** Déplace un rack ; à une place prise, les deux échangent. */
export function deplacerRack(m, piece, niveau, position) {
  const de = niveauDe(m, piece), vers = niveauDe(m, niveau);
  if (!de || !vers?.racks || position < 1 || position > vers.places) return null;
  const r = de.racks.find((x) => x.id === piece), autre = vers.racks.find((x) => x.position === position);
  if (autre === r) return piece;
  de.racks = de.racks.filter((x) => x !== r);
  if (autre) { vers.racks = vers.racks.filter((x) => x !== autre); autre.position = r.position; niveauDe(m, de.id).racks.push(autre); }
  r.position = position;
  vers.racks.push(r);
  for (const n of [de, vers]) n.racks.sort((a, b) => a.position - b.position);
  return piece;
}
/** Le même rack à toutes les places libres de l'étage (ou de tout l'appareil). */
export function remplir(m, modele, niveau = null) {
  let n = 0;
  for (const e of m.niveaux) if (e.racks && (!niveau || e.id === niveau)) for (const p of libresDe(e)) { e.racks.push(rack(p, modele)); n++; }
  for (const e of m.niveaux) e.racks?.sort((a, b) => a.position - b.position);
  return n;
}
export const placesLibres = (m, niveau = null) => m.niveaux.reduce((s, n) => s + (n.racks && (!niveau || n.id === niveau) ? libresDe(n).length : 0), 0);
export function reglerRack(m, piece, change) {
  const r = niveauDe(m, piece)?.racks.find((x) => x.id === piece);
  if (!r) return null;
  if (change.tiroirs) change.tiroirs = borner(change.tiroirs, 1, LIMITES.niveaux);
  if (change.boites) change.boites = borner(change.boites, 1, LIMITES.boites);
  Object.assign(r, change);
  delete r.gabarit;
  m.rackChoisi = { modele: r.modele, tiroirs: r.tiroirs, boites: r.boites };
  return piece;
}

// Dimensions : les trois cotes de l'appareil

const tousRacks = (m) => m.niveaux.flatMap((n) => n.racks || []);
const maxi = (valeurs, repli) => (valeurs.length ? Math.max(...valeurs) : repli);

/** Les trois cotes que l'on étire : valeur, bornes et ce qu'elles comptent. */
export function cotes(m) {
  const f = famille(m), n = etagesReels(m).length;
  const etages = { n, min: cloison(m) >= 0 ? 2 : 1, max: LIMITES.etages, unite: f === "facade" ? ["rangée", "rangées"] : ["étage", "étages"] };
  if (f === "azote") return { largeur: { n, min: 1, max: LIMITES.canisters, unite: ["canister", "canisters"] },
    hauteur: { n: maxi(tousRacks(m).map((r) => r.tiroirs), 1), min: 1, max: LIMITES.niveaux, unite: ["niveau", "niveaux"] } };
  if (f === "racks" || f === "coffre") return {
    largeur: { n: maxi(m.niveaux.map((x) => x.places || x.colonnes || 0), 1), min: 1, max: LIMITES.places, unite: ["rack", "racks"] },
    hauteur: f === "coffre" && n === 1 ? { n: maxi(tousRacks(m).map((r) => r.tiroirs), m.rackChoisi.tiroirs), min: 1, max: LIMITES.niveaux, unite: ["niveau", "niveaux"] } : etages,
    profondeur: { n: maxi([...tousRacks(m).map((r) => r.boites), ...m.niveaux.map((x) => x.rangees || 0)].filter(Boolean), m.rackChoisi.boites), min: 1, max: LIMITES.boites, unite: ["boîte", "boîtes"] } };
  const serres = maxi(m.niveaux.filter((x) => x.tiroirs).map((x) => x.tiroirs.length), 1);
  return { largeur: { n: m.colonnes, min: serres, max: f === "facade" ? 8 : f === "frigo" ? 12 : LIMITES.colonnes, unite: ["boîte", "boîtes"] },
    hauteur: etages, profondeur: { n: m.rangees, min: 1, max: LIMITES.rangees, unite: ["boîte", "boîtes"] } };
}

export function etirer(m, axe, voulu) {
  const f = famille(m), c = cotes(m)[axe];
  if (!c) return null;
  const n = borner(voulu, c.min, Math.max(c.max, c.n));
  if (n === c.n) return null;
  if (m.voulu && axe !== "hauteur") m.voulu[axe === "largeur" ? 0 : 2] = null;
  if (axe === "hauteur" && c.unite[0] === "niveau") return pourTousLesRacks(m, "tiroirs", c.n, n);
  if (axe === "hauteur") return etagerEnHauteur(m, n - c.n);
  if (f === "azote") return etagerEnHauteur(m, n - c.n);
  if (f === "racks" || f === "coffre") {
    if (axe === "profondeur") return pourTousLesRacks(m, "boites", c.n, n);
    for (const e of m.niveaux) if (e.racks && (e.places === c.n || e.places > n)) { e.places = n; e.racks = e.racks.filter((r) => r.position <= n); }
      else if (e.genre === "tablette" && (e.colonnes === c.n || e.colonnes > n)) { delete e.sansGrille; e.colonnes = n; }
    ajuste(m);
    return true;
  }
  // Clayettes et tiroirs : ce qui occupait toute la largeur (ou la profondeur) la garde.
  const champ = axe === "largeur" ? "colonnes" : "rangees";
  for (const e of m.niveaux) if (e.genre === "tablette" && !e.sansGrille && (e[champ] === c.n || e[champ] > n)) e[champ] = n;
    else if (e.sansGrille && axe === "largeur") e.colonnes = n;
  m[champ] = n;
  for (const e of m.niveaux) if (e.tiroirs) partager(m, e);
  ajuste(m);
  return true;
}
function pourTousLesRacks(m, champ, avant, n) {
  for (const r of tousRacks(m)) if (r[champ] === avant || r[champ] > n) { r[champ] = n; delete r.gabarit; }
  if (champ === "boites") for (const e of m.niveaux) if (e.genre === "tablette" && (e.rangees === avant || e.rangees > n)) e.rangees = n;
  m.rackChoisi = { ...m.rackChoisi, [champ]: n };
  ajuste(m);
  return true;
}
/** Tirer vers le haut répète l'étage du dessus ; repousser retire les étages du dessus. */
function etagerEnHauteur(m, delta) {
  for (; delta > 0; delta--) {
    const modele = m.niveaux.at(-1), copie = dupliquer(m, modele.id);
    if (!copie) return null;
    const neuf = niveauDe(m, copie);
    if (neuf.racks && m.type !== "azote") neuf.racks = [];      // un étage neuf arrive vide
  }
  for (; delta < 0; delta++) if (!retirer(m, m.niveaux.at(-1).id)) return null;
  return true;
}
/** Nombre de rangées d'une seule tablette : elle peut être moins profonde que l'appareil. */
export function reglerTablette(m, niveau, rangees) {
  const n = niveauDe(m, niveau);
  if (n?.genre !== "tablette") return null;
  delete n.sansGrille;
  n.rangees = borner(rangees, 1, cotes(m).profondeur.n);
  return n.id;
}

// Hauteurs : une clayette que l'on glisse prend l'espace de sa voisine

/** Plus petite hauteur du niveau i, en unités ; `contenu` : hauteur des bacs qu'il porte. Au-dessus d'un
 *  plan de travail on garde de quoi travailler, et ses tablettes ont l'écart du modèle de la galerie. */
export function hauteurMini(m, i, contenu) {
  if (m.niveaux[i].genre !== "tablette") return contenu;
  return premierMobile(m) ? (i ? 26 : 42) / UNITE_CM - PLATEAU - ECART_ETAGE : HAUTEUR_MIN / UNITE_CM - ECART_ETAGE;
}
/** Hauteur libre en cm d'un niveau dessiné sur `unites`. */
export const enCm = (unites) => Math.round((unites + ECART_ETAGE) * UNITE_CM);
export function reglerHauteur(m, niveau, cm) {
  const n = niveauDe(m, niveau);
  if (!n || cm < HAUTEUR_MIN || cm > HAUTEUR_MAX) return null;
  n.hauteur = cm;
  ajuste(m);
  return n.id;
}
/** Glisse le niveau i de `dy` unités. hauteurs et minis : celles des étages dessinés, du bas vers le haut. */
export function glisser(m, i, dy, hauteurs, minis) {
  const dessous = m.niveaux[i - 1], n = m.niveaux[i], dernier = i === m.niveaux.length - 1;
  if (!dessous || dessous.genre === "cloison" || dessous.genre === "racks") return 0;
  const bas = minis[i - 1] - hauteurs[i - 1], haut = dernier ? 4 : hauteurs[i] - minis[i];
  const d = borner(dy, bas, Math.max(0, haut));
  dessous.hauteur = enCm(hauteurs[i - 1] + d);
  n.hauteur = enCm(Math.max(minis[i], hauteurs[i] - d));
  ajuste(m);
  return d;
}
