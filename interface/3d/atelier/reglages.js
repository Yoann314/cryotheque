/* La réserve de pièces, et la bulle de réglage de la pièce choisie : des images, peu de mots. */
import { placerVignette3d, rendreObjet } from "../vignettes.js";
import { LIMITES, capaciteNiveau, cotes, couchesMax, enCm, famille, hautDe, niveauDe, niveauNeuf, nommerPiece, placesLibres, rack, rackDuGenre, reglerHauteur,
  reglerPlaces, reglerRack, reglerTablette, reglerTiroir, reglerTiroirs, remplir, tiroirsMax } from "./modele.js";
import { extraire } from "./scene.js";

const vignetteRack = (id) => placerVignette3d(id, h("span"), { miniature: true, taille: 160 });

/** Pièces proposées pour cet appareil : { cle, nom, creer(m), image() }. */
export function reserve(m) {
  const etage = (cle, nom, genre, nombre) => ({ cle, nom, creer: (t) => niveauNeuf(t, genre, nombre), image: () => photographier(m, genre, nombre) });
  const racks = () => GENRES_RACKS.map(([genre, nom, , vignette]) => ({ cle: genre, nom, creer: (t) => rack(1, rackDuGenre(t, genre)), image: () => vignetteRack(vignette) }));
  const tiroirs = ["Tiroir", "2 tiroirs", "3 tiroirs"].map((nom, i) => etage(`tiroirs${i + 1}`, nom, "tiroirs", i + 1));
  const clayette = etage("tablette", m.type === "paillasse" && m.allure !== "incubateur" ? "Tablette" : "Clayette", "tablette");
  return { frigo: () => [clayette, ...tiroirs.slice(0, 2)], facade: () => [...tiroirs, etage("bac", "Tiroir libre", "bac"), etage("etagere", "Étagère", "etagere")],
    racks: () => [etage("racks", "Étage", "racks"), etage("tablette", "Étage ouvert", "tablette"), ...racks()],
    coffre: racks, azote: () => [etage("canister", "Canister", "canister")], meuble: () => [clayette] }[famille(m)]();
}
/** La vraie pièce, photographiée seule. */
function photographier(m, genre, nombre) {
  const t = structuredClone(m);
  Object.assign(t, { colonnes: Math.min(t.colonnes, 6), rangees: Math.min(t.rangees, 3), niveaux: [], dimensions: [null, null, null] });
  const n = niveauNeuf(t, genre, nombre);
  if (n.genre === "racks" && genre === "racks") n.places = 3;
  // Le premier étage d'une paillasse est son plan de travail : la tablette vient au-dessus.
  t.niveaux = m.allure === "paillasse" ? [niveauNeuf(t, genre, nombre), n] : [n];
  const { groupe } = extraire(t, [n.id, ...(n.racks || []).map((r) => r.id)]);
  return h("img", { src: rendreObjet(groupe, { taille: 160 }), alt: "", draggable: "false" });
}

/** Ligne « libellé  − valeur + ». */
function compteur(cle, libelle, valeur, [min, max], regler, { pas = 1, texte = String } = {}) {
  const bouton = (delta, signe, mot) => h("button", { type: "button", "data-foyer": `${cle}${delta}`, "aria-label": `${traduire(libelle)} : ${traduire(mot)}`,
    disabled: (delta < 0 ? valeur <= min : valeur >= max) || null, onclick: () => regler(Math.max(min, Math.min(max, valeur + delta * pas))) }, signe);
  return h("div", { class: "bulle-ligne" }, h("span", {}, libelle),
    h("span", { class: "bulle-compteur" }, bouton(-1, "−", "un de moins"), h("output", {}, texteBrut(texte(valeur))), bouton(1, "+", "un de plus")));
}
const action = (cle, texte, agir, classe = null, attributs = {}) => h("button", { type: "button", class: classe, "data-foyer": cle, onclick: agir, ...attributs }, texte);

/** Ligne « Nom », facultative ; l'adresse des boîtes garde le numéro. */
const champNom = (at, id, valeur, libelle = "Nom") => h("label", { class: "bulle-ligne" }, h("span", {}, libelle), h("input", { value: valeur || "", maxlength: 40,
  placeholder: traduire("Facultatif"), "data-foyer": `nom-${id}`, onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); },
  onchange: (e) => at.regler((t) => nommerPiece(t, id, e.target.value.trim())) }));

/** Nom d'une pièce, comme on le lit sur l'appareil. */
export function nommer(m, id) {
  const n = niveauDe(m, id), f = famille(m), numero = m.niveaux.indexOf(n) + 1, r = n?.racks?.find((x) => x.id === id);
  if (f === "azote") return [`${traduire("Canister")} ${numero}`, ""];
  if (r) return [`${r.modele === "pile" ? traduire("Pile") : "Rack"} ${r.position}`, `${traduire("Étage")} ${numero}`];
  if (f === "facade") return [traduire(n.tiroirs.every((t) => t.bac) ? "Tiroir libre" : n.tiroirs.every((t) => t.etagere) ? "Étagère" : n.tiroirs.length > 1 ? "Rangée de tiroirs" : "Tiroir"), ""];
  const genre = n.genre === "tiroirs" ? (n.tiroirs.length > 1 ? "Tiroirs" : "Tiroir") : n.genre === "racks" ? "" : m.allure === "paillasse" && numero === 1 ? "Plan de travail"
    : f === "meuble" && m.allure !== "incubateur" ? "Tablette" : "Clayette";
  return [`${traduire("Étage")} ${numero}`, genre && traduire(genre)];
}

/** Réglages d'un tiroir de congélateur ; quand ils sont plusieurs côte à côte, on choisit d'abord lequel. */
function reglagesTiroir(at, m, n, regler, boites) {
  const t = n.tiroirs.find((x) => x.id === at.tiroir) || n.tiroirs[0], changer = (change) => regler((x) => reglerTiroir(x, n.id, t.id, change));
  const lignes = [], fond = t.rangees || m.rangees;
  if (n.tiroirs.length > 1) lignes.push(h("div", { class: "bulle-choix", role: "group", "aria-label": "Tiroir à régler" }, n.tiroirs.map((x, i) =>
    h("button", { type: "button", "data-foyer": `tiroir${i}`, "aria-pressed": String(x === t), onclick: () => { at.tiroir = x.id; at.rafraichir(); } },
      texteBrut(x.nom || `${traduire(x.etagere && !x.bac ? "Étagère" : "Tiroir")} ${x.numero || i + 1}`)))));
  lignes.push(h("label", { class: "bulle-ligne" }, h("span", {}, "Nom"), h("input", { value: t.nom || "", maxlength: 40, placeholder: traduire("Facultatif"),
    "data-foyer": "nom-tiroir", onchange: (e) => changer({ nom: e.target.value.trim() }) })));
  lignes.push(h("div", { class: "bulle-choix", role: "group", "aria-label": "Forme" }, [["", "Tiroir"], ["bac", "Tiroir libre"], ["etagere", "Étagère"]].map(([forme, nom]) =>
    h("button", { type: "button", "data-foyer": `forme${forme}`, "aria-pressed": String((t.bac ? "bac" : t.etagere ? "etagere" : "") === forme),
      onclick: () => changer({ etagere: Boolean(forme), bac: forme === "bac" }) }, nom))));
  if (!t.etagere) lignes.push(compteur("couches", "Étages de boîtes", t.couches, [1, Math.min(LIMITES.couches, Math.max(1, Math.floor(40 / (t.colonnes * fond))))], (v) => changer({ couches: v })),
    h("p", { class: "bulle-aide" }, t.couches < hautDe(n) ? "Un seul grand espace par étage : de quoi ranger des boîtes à Falcon." : "Moins d'étages que de boîtes de haut : de quoi ranger des boîtes à Falcon."));
  else lignes.push(h("p", { class: "bulle-aide" }, t.bac ? "Il se tire comme un tiroir ; dedans, on empile les boîtes comme on veut, jusqu'à sa hauteur." : "On y pose et on y empile librement boîtes et objets."));
  if (m.rangees > 1) lignes.push(compteur("fond", "Profondeur", fond, [1, m.rangees], (v) => changer({ rangees: v }), { texte: boites }));
  return lignes;
}

/** Bulle de la pièce choisie. `at.regler(geste)` applique un geste à une copie du modèle. */
export function bulle(at) {
  const { m, choisi: id } = at, n = id && niveauDe(m, id);
  if (!n || n.genre === "cloison") return null;
  const f = famille(m), azote = f === "azote", r = n.racks?.find((x) => x.id === id) || (azote ? n.racks[0] : null), [titre, detail] = nommer(m, id);
  const lignes = [], boites = (v) => `${v} ${traduire(v > 1 ? "boîtes" : "boîte")}`;
  const regler = (geste) => at.regler((t) => geste(t));
  if (n.genre !== "tiroirs") lignes.push(champNom(at, id, n.id === id ? n.nom : r?.nom));
  else if (f !== "facade") n.tiroirs.forEach((t, i) => lignes.push(champNom(at, t.id, t.nom, n.tiroirs.length > 1 ? texteBrut(`${traduire("Nom")} ${i + 1}`) : "Nom")));
  if (n.genre === "tablette") {
    const hauteur = at.vue.montage.pieces.get(id)?.hauteur;
    if (hauteur) lignes.push(compteur("hauteur", "Hauteur libre", enCm(hauteur), [enCm(at.vue.montage.pieces.get(id).mini), 120],
      (v) => regler((t) => reglerHauteur(t, id, v)), { pas: 2, texte: (v) => `${v} cm` }));
    if (m.allure !== "paillasse" || m.niveaux[0] !== n) lignes.push(compteur("fond", "Profondeur", n.rangees, [1, cotes(m).profondeur.n],
      (v) => regler((t) => reglerTablette(t, id, v)), { texte: boites }));
  }
  if (n.genre === "tiroirs") {
    const nombre = n.tiroirs.length;
    lignes.push(h("div", { class: "bulle-tiroirs", role: "group", "aria-label": "Tiroirs côte à côte" },
      Array.from({ length: Math.min(4, Math.max(nombre, tiroirsMax(m))) }, (_, i) => h("button", { type: "button", "data-foyer": `nombre${i}`, "aria-pressed": String(nombre === i + 1),
        "aria-label": `${i + 1} ${traduire(i ? "tiroirs" : "tiroir")}`, onclick: () => regler((t) => reglerTiroirs(t, id, { nombre: i + 1 }, at.occupe)) },
      Array.from({ length: i + 1 }, () => h("i"))))));
    if (f === "facade") lignes.push(compteur("haut", "Hauteur", hautDe(n), [1, LIMITES.boitesDeHaut], (v) => regler((t) => reglerTiroirs(t, id, { hauteur: v }, at.occupe)), { texte: boites }),
      ...reglagesTiroir(at, m, n, regler, boites));
    else lignes.push(compteur("couches", "Boîtes empilées", n.tiroirs[0].couches, [1, couchesMax(m, n)], (v) => regler((t) => reglerTiroirs(t, id, { couches: v }, at.occupe))));
  }
  if (r) {
    if (!azote) lignes.push(h("div", { class: "bulle-genres", role: "group", "aria-label": "Type de rack" }, GENRES_RACKS.map(([genre, nom, , vignette]) =>
      h("button", { type: "button", "data-foyer": genre, title: nom, "aria-label": nom, "aria-pressed": String(genre === r.modele),
        onclick: () => regler((t) => reglerRack(t, id, { ...rackDuGenre({ rackChoisi: r }, genre) })) }, vignetteRack(vignette)))),
    h("p", { class: "bulle-genre" }, GENRES_RACKS.find(([genre]) => genre === r.modele)?.[1] || ""));
    lignes.push(compteur("niveaux", "Niveaux", r.tiroirs, [1, LIMITES.niveaux], (v) => regler((t) => reglerRack(t, r.id, { tiroirs: v }))),
      compteur("boites", "Boîtes par niveau", r.boites, [1, LIMITES.boites], (v) => regler((t) => reglerRack(t, r.id, { boites: v }))));
    const pareil = (x) => x.modele === r.modele && x.tiroirs === r.tiroirs && x.boites === r.boites;
    if (azote && m.niveaux.some((x) => x.racks.some((y) => !pareil(y)))) lignes.push(action("tous", "Appliquer à tous les canisters",
      () => regler((t) => { for (const x of t.niveaux) for (const y of x.racks) reglerRack(t, y.id, { tiroirs: r.tiroirs, boites: r.boites }); return true; }), "bulle-large"));
  } else if (n.racks) lignes.push(compteur("places", "Places pour racks", n.places, [Math.max(1, ...n.racks.map((x) => x.position)), LIMITES.places],
    (v) => regler((t) => reglerPlaces(t, id, v))));
  if (n.racks && !azote && placesLibres(m)) {
    const modele = r || m.rackChoisi, ici = placesLibres(m, n.id), partout = placesLibres(m);
    lignes.push(h("div", { class: "bulle-remplir" }, h("span", {}, r ? "Le même rack :" : "Remplir de racks :"),
      ici ? action("etage", "Tout l'étage", () => regler((t) => remplir(t, modele, n.id))) : null,
      partout > ici ? action("partout", "Tout l'appareil", () => regler((t) => remplir(t, modele))) : null));
  }
  const refus = at.empeche(id);
  return h("section", { class: "atelier-bulle", "aria-label": `${titre} ${detail}` },
    h("header", {}, h("strong", {}, texteBrut(titre)), detail ? h("span", {}, texteBrut(detail)) : null,
      h("em", {}, texteBrut(boites(r ? r.tiroirs * r.boites : capaciteNiveau(n))))),
    ...lignes,
    h("footer", {}, action("double", "⧉ Dupliquer", () => at.dupliquer(id)),
      action("retirer", "🗑 Retirer", () => at.retirer(id), "danger", { disabled: Boolean(refus) || null, title: refus || null })));
}
