/* Les gestes de l'atelier : tourner autour de l'appareil, porter une pièce, étirer une cote.
 *
 * Un geste est { bouger(x, y), lacher(), annuler() }, en pixels de la fenêtre. Il part du modèle en place
 * (at.m) et montre à mesure un modèle d'essai : rien n'est adopté avant le relâchement. */
import * as THREE from "../../lib/three.module.min.js";
import { cotes, deplacerRack, echanger, etirer, famille, glisser, indexPossible, inserer, niveauDe, parDessus, placeNaturelle,
  poserRack, premierePlace, retirable, retirer } from "./modele.js";
import { demonter, extraire, milieux, monter } from "./scene.js";

const V = THREE.Vector3, { clamp } = THREE.MathUtils;
const SEUIL = 5;                                   // pixels à partir desquels un appui devient un geste

/** Suit le pointeur jusqu'au relâchement. `commencer` rend le geste ; sans mouvement, c'est `cliquer`. */
export function suivre(surface, e, commencer, cliquer = null) {
  const { pointerId, clientX, clientY } = e, fin = new AbortController();
  let geste = null;
  const ecouter = (nom, agir) => window.addEventListener(nom, agir, { signal: fin.signal, capture: true });
  const finir = () => { fin.abort(); if (surface.hasPointerCapture(pointerId)) surface.releasePointerCapture(pointerId); };
  ecouter("pointermove", (x) => {
    if (x.pointerId !== pointerId) return;
    if (!geste) {
      if (Math.hypot(x.clientX - clientX, x.clientY - clientY) < SEUIL) return;
      geste = commencer();
      if (!geste) return finir();
      surface.setPointerCapture(pointerId);
    }
    geste.bouger(x.clientX, x.clientY);
  });
  ecouter("pointerup", (x) => {
    if (x.pointerId !== pointerId) return;
    finir();
    if (!geste) return cliquer?.();
    // Le relâchement d'un geste n'est pas un clic sur le bouton d'où il est parti.
    const avaler = (c) => { c.stopPropagation(); c.preventDefault(); };
    window.addEventListener("click", avaler, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", avaler, { capture: true }), 60);
    geste.lacher();
  });
  ecouter("pointercancel", (x) => { if (x.pointerId === pointerId) { finir(); geste?.annuler(); } });
  ecouter("keydown", (x) => {
    if (x.key !== "Escape" || !geste) return;
    x.preventDefault(); x.stopPropagation();
    finir(); geste.annuler();
  });
}

/** Tourne autour de l'appareil, sans jamais passer derrière lui. */
export function tourner(at, x0, y0) {
  const { vue } = at, avant = { ...vue.angle }, limite = parDessus(at.m) ? 1.5 : 1.1;
  return {
    bouger(x, y) {
      vue.angle.lacet = clamp(avant.lacet - (x - x0) * 0.008, -limite, limite);
      vue.angle.tangage = clamp(avant.tangage + (y - y0) * 0.006, -0.05, 1.45);
      vue.recadrer(true);
      at.reveiller();
    },
    lacher() { at.reposer(); },
    annuler() { Object.assign(vue.angle, avant); at.reposer(); vue.recadrer(); at.reveiller(); },
  };
}

/** Étire l'appareil : chaque cran ajoute ou retire une boîte, un rack ou un étage. */
export function etirerCote(at, axe, x0, y0) {
  const { n, min, max } = cotes(at.m)[axe], { sens, pas } = at.habillage.direction(axe), essais = new Map([[n, at.m]]);
  const essai = (k) => {                           // un cran à la fois depuis le départ : les pièces gardent leur identité
    if (!essais.has(k)) { const t = structuredClone(essai(k + Math.sign(n - k))); etirer(t, axe, k); essais.set(k, t); }
    return essais.get(k);
  };
  let courant = n;
  return {
    bouger(x, y) {
      const k = clamp(n + Math.round(((x - x0) * sens[0] + (y - y0) * sens[1]) / pas), min, Math.max(max, n));
      if (k === courant) return;
      courant = k;
      at.essayer(essai(k));
    },
    lacher() { at.conclure(essai(courant)); },
    annuler() { at.conclure(); },
  };
}

/** Porte une pièce : `id` est déjà dans l'appareil, `piece` sort de la réserve (un étage ou un rack neuf). */
export function porter(at, { id = null, piece = null }, x0, y0) {
  const { vue, contenu } = at, depart = at.m, dessus = parDessus(depart), azote = famille(depart) === "azote";
  const niveau = id ? niveauDe(depart, id) : piece, estRack = id ? niveau.id !== id : Boolean(piece.modele);
  const avec = id ? depart : structuredClone(depart), sans = id ? structuredClone(depart) : depart;
  if (!id) {                                       // une pièce neuve : a-t-elle une place ?
    const place = estRack && premierePlace(avec);
    if (estRack ? !place || !poserRack(avec, place.niveau, place.position, piece) : !inserer(avec, piece, placeNaturelle(avec, piece.genre)))
      return at.refuser(estRack ? "Plus une place libre : ajoutez un étage, ou élargissez l'appareil." : "L'appareil est plein : douze étages au plus.");
  } else if (estRack) { const n = niveauDe(sans, id); n.racks = n.racks.filter((r) => r.id !== id); }
  else sans.niveaux = sans.niveaux.filter((n) => n.id !== id);
  const ids = id ? [id, ...(estRack ? [] : (niveau.racks || []).map((r) => r.id))] : [piece.id, ...(piece.racks || []).map((r) => r.id)];
  const { groupe: seule, monde: repos, taille } = extraire(avec, ids, contenu);
  const empeche = id && at.empeche(id);            // pourquoi elle ne peut pas partir, ou null

  // Le point saisi reste sous le pointeur ; une pièce neuve se tient par le milieu.
  const saisi = id && vue.montage.pieces.get(id), touche = id && vue.sous(x0, y0);
  const prise = !id ? new V(0, dessus ? taille.y : piece.genre === "tablette" ? 0 : taille.y / 2, 0)
    : (touche?.piece === saisi ? touche.point : vue.surPlan(x0, y0, saisi.boite.max)).clone().sub(repos);
  // On la sort juste assez pour coulisser ; entièrement pour un rack, ou pour quitter l'appareil.
  const sortie = dessus ? taille.y + 0.3 : taille.z + 0.4;
  const viser = (x, y, avance) => {
    const plan = repos.clone().add(prise);
    if (dessus) plan.y += avance; else plan.z += avance;
    return vue.surPlan(x, y, plan)?.sub(prise);
  };

  const zone = at.habillage.emprise(), dehors = (x, y) => x < zone[0] - 46 || x > zone[2] + 46 || y < zone[1] - 80 || y > zone[3] + 24;
  const proposer = estRack ? placesPossibles(at, sans, depart, id, piece) : azote ? cuve(at, avec, depart, id) : etages(at, sans, depart, niveau, id, repos);
  let courant = id ? "départ" : "dehors", essai = depart;
  vue.prendre(ids, seule, id ? repos.clone().add(saisi.dec) : viser(x0, y0, sortie), id ? 1 : 0.2);
  at.porte(id && !empeche);

  const bouger = (x, y) => {
    const loin = dehors(x, y), ou = viser(x, y, loin || estRack || dessus ? sortie : 0.35);
    if (!ou) return;
    const [cle, creer] = loin ? ["dehors", () => (id && empeche ? depart : sans)] : proposer(ou, x, y);
    if (cle !== courant) { courant = cle; essai = creer(); at.essayer(essai); }
    if (!loin && !estRack && !dessus) ou.x = repos.x + clamp((ou.x - repos.x) * 0.12, -0.25, 0.25);   // sur ses rails
    vue.viser(ou);
    at.habillage.porter(ids[0], x, y, loin && id ? empeche || "Lâcher pour retirer" : null, loin && id && !empeche);
    at.reveiller();
  };
  return {
    bouger,
    lacher() {
      vue.lacher();
      if (courant === "dehors") at.conclure(id && !empeche ? sans : null);
      else at.conclure(essai, ids[0]);
    },
    annuler() {
      if (id) vue.montrer(depart, contenu);        // elle repart du pointeur vers sa place
      vue.lacher();
      at.conclure();
    },
  };
}

/** Étages vus de face : le rang se lit sur l'appareil refermé sans la pièce ; au même rang, une clayette glisse. */
function etages(at, sans, depart, niveau, id, repos) {
  const marches = sans.niveaux.length ? milieux(sans, at.contenu) : [], pieces = [...at.vue.montage.pieces.values()].filter((p) => !p.rack);
  const i0 = id ? depart.niveaux.indexOf(niveau) : -1, glisse = id && niveau.genre === "tablette" && pieces[i0]?.hauteur;
  const [hauteurs, minis] = [pieces.map((p) => p.hauteur), pieces.map((p) => p.mini)], { k } = at.vue.montage.d;
  return (ou) => {
    const rang = indexPossible(sans, marches.filter((y) => y < ou.y).length);
    if (rang !== i0) return [`rang ${rang}`, () => { const t = structuredClone(sans); inserer(t, structuredClone(niveau), rang); return t; }];
    const dy = (ou.y - repos.y) / k;
    if (!glisse || Math.abs(dy) < 0.04) return ["départ", () => depart];
    const t = structuredClone(depart);
    return glisser(t, i0, dy, hauteurs, minis) ? [`${t.niveaux[i0 - 1].hauteur} cm`, () => t] : ["départ", () => depart];
  };
}

/** Racks : la place la plus proche du pointeur. Un rack déjà posé échange avec celui qu'il trouve. */
function placesPossibles(at, sans, depart, id, piece) {
  const repere = monter(sans, at.contenu), cases = repere.places.filter((p) => id || !p.rack)
    .map((p) => ({ ...p, cadre: at.habillage.cadre(p.boite) }));
  demonter(repere.groupe);
  const ecart = ([x0, y0, x1, y1], x, y) => Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1)) + Math.hypot((x0 + x1) / 2 - x, (y0 + y1) / 2 - y) / 1000;
  return (ou, x, y) => {
    const place = cases.reduce((a, b) => (ecart(b.cadre, x, y) < ecart(a.cadre, x, y) ? b : a));
    return [`${place.niveau}:${place.position}`, () => {
      const t = structuredClone(depart);
      if (id) deplacerRack(t, id, place.niveau, place.position); else poserRack(t, place.niveau, place.position, structuredClone(piece));
      return t;
    }];
  };
}

/** Cuve : un canister échange sa place avec le plus proche ; un neuf prend la suite du cercle. */
function cuve(at, avec, depart, id) {
  if (!id) return () => ["neuf", () => avec];
  const centres = [...at.vue.montage.pieces.values()].filter((p) => !p.rack).map((p) => [p.id, p.boite.getCenter(new V())]);
  return (ou) => {
    const [autre] = centres.reduce((a, b) => (Math.hypot(b[1].x - ou.x, b[1].z - ou.z) < Math.hypot(a[1].x - ou.x, a[1].z - ou.z) ? b : a));
    if (autre === id) return ["départ", () => depart];
    return [autre, () => { const t = structuredClone(depart); echanger(t, id, autre); return t; }];
  };
}

/** Retire une pièce sans geste (bouton, touche Suppr). */
export function oter(at, id) {
  const t = structuredClone(at.m);
  return retirable(t, id) && retirer(t, id) ? t : null;
}
