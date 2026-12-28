"use strict";
/* Outils de l'écran Configuration : enregistrement automatique des fiches, racks, appareils à
 * contenants emboîtés, échange de gabarits. La page elle-même est dans reglages.js.
 * Partage les outils d'app.js (h, $, etat, ui, agir, confirmer, message, champ, formulaire).
 */

const TEMPERATURES = ["-80 °C", "-20 °C", "+4 °C", "ambiante", "-150 °C", "-196 °C (azote)"];
const GENRES_CHAMP = [
  ["texte", "texte court"], ["texte_long", "texte long"], ["nombre", "nombre"], ["date", "date"],
  ["liste", "liste de choix"], ["multi", "choix multiples"], ["case", "case à cocher"], ["lien", "lien"],
  ["reference", "référence à un tube"], ["tag", "tag"],
];
const LIBELLES_PERSONNALISES = {
  fr: ["Étage", "Rack", "Tiroir", "Place"], en: ["Shelf", "Rack", "Drawer", "Box position"],
  de: ["Ebene", "Rack", "Schublade", "Boxenplatz"], es: ["Nivel", "Bastidor", "Cajón", "Posición de caja"],
  zh: ["层", "架", "抽屉", "盒位"], ko: ["층", "랙", "서랍", "상자 위치"],
};
const libellesPersonnalisesDefaut = () => LIBELLES_PERSONNALISES[langueCryo] || LIBELLES_PERSONNALISES.fr;

const cfg = () => etat.configuration;

// --- Enregistrement automatique ---------------------------------------------------------------
// Les fiches de réglage s'enregistrent seules dès qu'un champ change (à la sortie du champ pour un
// texte, tout de suite pour une liste ou une case) : plus de bouton « Enregistrer ». Après le
// redessin, le curseur revient dans le champ où l'on était.

function formulaireAuto(cle, envoyer, ...contenu) {
  const etatAuto = h("small", { class: "etat-auto", "aria-live": "polite" }, "Enregistré automatiquement");
  const f = h("form", { class: "formulaire-auto", "data-auto": cle, onsubmit: (e) => e.preventDefault() }, ...contenu, etatAuto);
  const temperatureInitiale = f.elements.temperature?.value;
  let minuteur = null;
  f.addEventListener("change", (e) => {
    if (e.target.closest(".sans-auto")) return;
    clearTimeout(minuteur);
    minuteur = setTimeout(async () => {
      if (!f.reportValidity()) return;
      const valeurs = Object.fromEntries(new FormData(f));
      if (Object.hasOwn(valeurs, "temperature")) {
        // Une autre modification ne doit pas réenregistrer une température arrondie pour l’affichage.
        if (valeurs.temperature === temperatureInitiale) delete valeurs.temperature;
        else valeurs.temperature = window.CryoTemperature?.versCelsius(valeurs.temperature) ?? valeurs.temperature;
      }
      const actif = document.activeElement;
      const retour = actif && f.contains(actif) && actif.name ? actif.name : null;
      const ailleurs = actif && !f.contains(actif) && actif.closest?.("[data-auto]") && actif.name
        ? [actif.closest("[data-auto]").dataset.auto, actif.name] : null;
      etatAuto.textContent = traduire("Enregistrement…");
      await envoyer(valeurs);
      const [formCle, nom] = ailleurs || [cle, retour];
      if (nom) document.querySelector(`[data-auto="${CSS.escape(formCle)}"] [name="${CSS.escape(nom)}"]`)?.focus();
    }, 120);
  });
  return f;
}

/** Garde un <details> ouvert d'un redessin à l'autre (l'enregistrement automatique redessine). */
const detailsMemorise = (cle, ...contenu) => h("details", { open: ui.rubriquesOuvertes.has(cle) || null,
  ontoggle: (e) => memoriserRubrique(cle, e.currentTarget.open) }, ...contenu);
let echangeGabarits = null;

function ouvrirConfiguration(onglet = "appareils") {
  fermerFiche();
  fermerPages();
  ui.configAppareil = null;
  ui.config = onglet;
  dessiner();
}

function editerAppareil(a) {
  ouvrirNouvelAppareil(a);
}

async function appliquerPaletteExistante(nom) {
  const action = "appliquer_palette", parametres = { palette: nom };
  try {
    const apercu = await appel("/api/action", { action, parametres });
    if (!apercu.effets.length) return message("Cette palette correspond déjà aux couleurs enregistrées.");
    const c = apercu.resultat || {};
    const lignes = [
      h("span", {}, "Palette : ", nom),
      h("span", {}, apercu.effets.length, " ", "modification(s) à inscrire dans le journal."),
      h("span", {}, "À traiter : ", c.boites || 0, " ", "boîte(s)", ", ", c.racks || 0, " ", "rack(s)",
        ", ", c.tags || 0, " ", "tag(s)", ", ", c.groupes || 0, " ", "groupe(s)", ", ",
        c.tubes || 0, " ", "tube(s)", "."),
      "Les bouchons adopteront la couleur disponible la plus proche.",
      ...apercu.effets.slice(0, 6).map((e) => h("span", {}, e.objet, " · ", e.champ)),
      apercu.effets.length > 6 ? h("span", {}, "… et ", apercu.effets.length - 6, " ", "autre(s).") : "",
      "Tu pourras annuler cette action pendant la session.",
    ].filter(Boolean);
    if (await confirmer("Appliquer à tout l'existant ?", lignes, "Appliquer"))
      await agir(action, parametres, undefined, apercu.apercu);
  } catch (e) {
    message(e.message || "Impossible d'appliquer cette palette.", true);
  }
}

const selection = (nom, options, valeur, attributs = {}) =>
  h("select", { name: nom, ...attributs }, options.map(([v, lib]) =>
    h("option", { value: v, selected: String(v) === String(valeur) || null },
      options === GENRES_CHAMP || options.every(([cle]) => ["racks", "ouverte", "vide"].includes(cle))
        || !["garder", "absorber", "categorie"].includes(nom) ? lib : texteBrut(lib))));

function listesCommunes() {
  return [
    h("datalist", { id: "liste-temperatures" }, TEMPERATURES.map((t) => h("option", { value: afficherTemperature(t) }))),
    h("datalist", { id: "liste-tags" }, etat.tags.map((t) => h("option", { value: t.nom }))),
    h("datalist", { id: "liste-salles" }, listeSalles().filter(Boolean).map((s) => h("option", { value: s }))),
  ];
}

async function dupliquer(a) {
  const d = $("dialogue");
  d.replaceChildren(h("h3", {}, `Dupliquer ${a.nom}`),
    h("p", {}, "Un deuxième appareil identique, vide, sous un autre nom."),
    formulaire(async (v) => { d.close(); await agir("dupliquer_appareil", { appareil: a.id, nom: v.nom }); },
      champ("Nom du nouvel appareil", h("input", { name: "nom", required: true, value: `${a.nom} 2` })),
      h("div", { class: "actions" }, h("button", { class: "principal" }, "Dupliquer"),
        h("button", { type: "button", onclick: () => d.close() }, "Annuler"))));
  d.showModal();
}

/** Le nom libre d'un étage, d'un rack ou d'un tiroir : le même petit dialogue partout. L'adresse des boîtes garde son numéro.
 *  `ecrire` (vue 3D) : on tape directement sur l'étiquette, sans dialogue. */
function renommerPiece(titre, valeur, action, parametres, defaut = "", ecrire = null) {
  const sauver = (nom) => agir(action, { ...parametres, nom: nom.trim() || defaut });
  if (ecrire) return ecrire({ titre, valeur, sauver, defaut });
  dialogueReglage(texteBrut(titre), "Enregistrer", (v) => sauver(v.nom),
    h("p", { class: "aide" }, "Un nom libre (« Anticorps », « Équipe X »). L'adresse des boîtes garde le numéro."),
    champ("Nom", h("input", { name: "nom", value: valeur, maxlength: 40, autocomplete: "off" })));
}
const appareilDe = (id) => etat.appareils.find((a) => a.id === id);

function renommerEtage(appareilId, numero, ecrire = null) {
  const a = appareilDe(appareilId);
  if (a) renommerPiece(`${a.nom} — ${traduire(a.genre === "azote" ? "Canister" : "Étage")} ${numero}`, (a.etages || []).find((e) => e.numero === numero)?.nom || "",
    "modifier_etage", { appareil: a.id, etage: numero }, "", ecrire);
}
window.renommerEtage = renommerEtage;

/** Tiroir ou étagère de la façade d'un congélateur à tiroirs. */
function renommerTiroir(appareilId, numero, ecrire = null) {
  const a = appareilDe(appareilId), fiche = (a?.rangees_tiroirs || []).flat().find((t) => t.numero === numero);
  if (a) renommerPiece(`${a.nom} — ${traduire(fiche?.etagere && !fiche.bac ? "Étagère" : "Tiroir")} ${numero}`, fiche?.nom || "", "modifier_tiroir", { parent: a.id, tiroir: numero }, "", ecrire);
}
window.renommerTiroir = renommerTiroir;

/** « Rack 2 » n'est qu'un nom de départ : on ne le propose pas à la correction. */
const nomDonne = (nom) => (/^(?:Rack|Pile|Stack|Tiroir|Drawer|Portoir|Canne|Cane) \d+$/.test(nom || "") ? "" : nom || "");

/** Un rack, une canne de cuve ou un tiroir de réfrigérateur (la même pièce), et ses tiroirs. */
function renommerRack(appareilId, rackId, tiroir = null, ecrire = null) {
  const a = appareilDe(appareilId), r = a?.racks.find((x) => x.id === rackId);
  if (!r) return;
  if (tiroir) return renommerPiece(`${termeFourni(r.nom)} — ${traduire("Tiroir")} ${tiroir}`, r.noms?.[tiroir - 1] || "", "modifier_tiroir", { parent: r.id, tiroir }, "", ecrire);
  renommerPiece(`${a.nom} — ${traduire("Étage")} ${r.etage} · ${traduire(aTiroirs(a) ? "Tiroir" : "Rack")} ${r.position}`, nomDonne(r.nom), "modifier_rack", { rack: r.id }, `Rack ${r.position}`, ecrire);
}

function profondeurHiérarchie(contenants = []) {
  return Math.max(1, ...contenants.map((c) => c.chemin?.length || 1));
}

function prochainNumeroLibre(numeros) {
  const pris = new Set(numeros);
  for (let n = 1; n <= 40; n++) if (!pris.has(n)) return n;
  return null;
}

function ajouterRacineLibre(d) {
  d.contenants ||= [];
  if (d.contenants.length >= 10000) return;
  const numero = prochainNumeroLibre(d.contenants.filter((c) => c.chemin?.length === 1).map((c) => c.chemin[0]));
  if (numero === null) return;
  d.contenants.push({ chemin: [numero], capacite: 8, tags: [], remarques: "" });
  d.libelles_niveaux ||= [];
  while (d.libelles_niveaux.length < profondeurHiérarchie(d.contenants))
    d.libelles_niveaux.push(`Niveau ${d.libelles_niveaux.length + 1}`);
}

function ajouterEnfantLibre(d, index) {
  d.contenants ||= [];
  const parent = d.contenants[index];
  if (!parent || parent.chemin.length >= 32 || d.contenants.length >= 10000) return;
  const prefixe = parent.chemin;
  const enfants = d.contenants.filter((c) => c.chemin.length === prefixe.length + 1 &&
    prefixe.every((n, i) => c.chemin[i] === n));
  const numero = prochainNumeroLibre(enfants.map((c) => c.chemin.at(-1)));
  if (numero === null) return;
  parent.capacite = 0;
  d.contenants.push({ chemin: [...prefixe, numero], capacite: 8, tags: [], remarques: "" });
  d.libelles_niveaux ||= [];
  while (d.libelles_niveaux.length < profondeurHiérarchie(d.contenants))
    d.libelles_niveaux.push(`Niveau ${d.libelles_niveaux.length + 1}`);
}

function retirerContenantLibre(d, index) {
  const cible = d.contenants[index];
  if (!cible || d.contenants.length <= 1) return;
  const prefixe = cible.chemin;
  d.contenants = d.contenants.filter((c) => !(c.chemin.length >= prefixe.length &&
    prefixe.every((n, i) => c.chemin[i] === n)));
  if (prefixe.length > 1) {
    const parent = d.contenants.find((c) => c.chemin.length === prefixe.length - 1 &&
      c.chemin.every((n, i) => n === prefixe[i]));
    if (parent && !d.contenants.some((c) => c.chemin.length === parent.chemin.length + 1 &&
        parent.chemin.every((n, i) => n === c.chemin[i]))) parent.capacite = 8;
  }
}

function champsHierarchieLibre(d, redessiner) {
  function changerDescription(modifier) {
    modifier(d);
    redessiner();
  }
  d.contenants ||= [];
  d.libelles_niveaux ||= [];
  const profondeur = profondeurHiérarchie(d.contenants);
  return h("div", {},
    h("p", {}, "Décris les contenants de haut en bas. Chaque feuille termine par des places pour les boîtes ; les chemins peuvent avoir des profondeurs différentes."),
    h("fieldset", { class: "bloc" }, h("legend", {}, "Noms des niveaux"),
      Array.from({ length: profondeur }, (_, i) => champ(`Niveau ${i + 1}`,
        h("input", { value: d.libelles_niveaux[i] || `Niveau ${i + 1}`, maxlength: 40, required: true,
          oninput: (ev) => { d.libelles_niveaux[i] = ev.target.value; } })))),
    h("table", { class: "tableau" },
      h("tr", {}, ["Chemin", "Places", "Tags", "Actions"].map((x) => h("th", {}, x))),
      d.contenants.map((c, i) => {
        const prefixe = c.chemin || [];
        const aEnfants = d.contenants.some((x) => x.chemin.length === prefixe.length + 1 &&
          prefixe.every((n, j) => x.chemin[j] === n));
        const chemin = prefixe.map((n) => String(n)).join(" › ");
        return h("tr", {},
          h("td", { class: "adresse" }, `${d.libelles_niveaux[prefixe.length - 1] || `Niveau ${prefixe.length}`} ${chemin}`),
          h("td", {}, aEnfants ? "Sous-contenants" : h("input", { type: "number", min: 1, max: 40, value: c.capacite || 1,
            class: "nombre", "aria-label": `Places dans ${chemin}`,
            onchange: (ev) => changerDescription((x) => { x.contenants[i].capacite = Number(ev.target.value) || 1; }) })),
          h("td", {}, h("input", { value: (c.tags || []).join(", "), "aria-label": `Tags de ${chemin}`,
            onchange: (ev) => changerDescription((x) => { x.contenants[i].tags = ev.target.value.split(",").map((t) => t.trim()).filter(Boolean); }) })),
          h("td", {}, h("button", { type:"button", class: "petit", disabled: prefixe.length >= 32 || d.contenants.length >= 10000 ||
            aEnfants && !prochainNumeroLibre(d.contenants.filter((x) => x.chemin.length === prefixe.length + 1 &&
              prefixe.every((n, j) => x.chemin[j] === n)).map((x) => x.chemin.at(-1))) || null,
            title: "Ajouter un sous-contenant",
            onclick: () => changerDescription((x) => ajouterEnfantLibre(x, i)) }, "＋ sous-contenant"),
          h("button", { type:"button", class: "petit danger", disabled: d.contenants.length <= 1 || null,
            onclick: () => changerDescription((x) => retirerContenantLibre(x, i)) }, "Retirer")));
      })),
    h("div", { class: "actions" },
      h("button", { type:"button", disabled: d.contenants.length >= 10000 ||
        !prochainNumeroLibre(d.contenants.filter((x) => x.chemin.length === 1).map((x) => x.chemin[0])) || null,
        onclick: () => changerDescription((x) => ajouterRacineLibre(x)) }, "＋ Contenant au niveau supérieur")));
}

// --- Racks : ajouter, supprimer (vues 2D et 3D) -----------------------------------------------------
const GENRES_RACKS = [
  ["tiroirs", "Rack à tiroirs", "Boîtes de 5 cm, un tiroir par niveau", "rack-tiroirs"],
  ["etagere", "Étagère à boîtes", "Sans tiroir, les boîtes sortent par le côté", "rack-tablettes"],
  ["falcon", "Tiroirs pour Falcon", "Tiroirs hauts, boîtes à Falcon debout", "rack-falcon"],
  ["etagere_falcon", "Étagère à Falcon", "Niveaux hauts, les boîtes sortent par le côté", "rack-tablettes-falcon"],
  ["pile", "Pile libre", "Aucun rack : les boîtes sont empilées à même l'étage", "rack-pile"],
];
/** Rack sans tiroir : on y compte des tablettes. */
const rackOuvert = (genre) => genre === "etagere" || genre === "etagere_falcon";
const nomGabaritRack = (g) => `${g.tiroirs} ${traduire(g.genre === "pile" ? "niveaux" : rackOuvert(g.genre) ? "tablettes" : "tiroirs")} × ${g.places} ${traduire("boîtes")}`;
let dernierRack = null;   // modèle choisi la dernière fois : on en pose souvent plusieurs de suite

/** Les quatre familles de racks, en tuiles illustrées. */
function tuilesGenreRack(actif, choisir) {
  return h("div", { class: "genres-rack", role: "group", "aria-label": "Type de rack" }, GENRES_RACKS.map(([genre, nom, detail, vignette]) => {
    const image = h("span", { class: "type-icone", "aria-hidden": "true" });
    import("./3d/vignettes.js").then(({ placerVignette3d }) =>
      image.replaceChildren(placerVignette3d(vignette, h("span"), { miniature: true, taille: 160 }))).catch(() => {});
    return h("button", { type: "button", class: "type-tuile", "data-genre": genre, "aria-pressed": String(genre === actif),
      onclick: () => choisir(genre) }, image, h("span", { class: "type-nom" }, nom), h("span", { class: "type-detail" }, detail));
  }));
}

/** Bacs d'un frigo et cannes d'une cuve : leur forme vient de l'appareil, pas d'un modèle de rack. */
const racksInterchangeables = (app) => app.genre !== "azote" && !["frigo", "combine"].includes(app.allure);

/** Étages d'un appareil qui portent des racks (canisters d'une cuve), avec leurs positions libres. */
function etagesARacks(app) {
  return (app?.etages || []).filter((e) => e.disposition === "racks").map((e) => {
    const prises = new Set(app.racks.filter((r) => r.etage === e.numero).map((r) => r.position));
    const capacite = Math.max(app.description?.etages?.[e.numero - 1]?.racks || 0, ...prises, 0);
    const libres = [];
    for (let p = 1; p <= Math.min(40, capacite + 1); p++) if (!prises.has(p)) libres.push(p);
    return { ...e, capacite, libres };
  }).filter((e) => e.libres.length);
}

/** Un réfrigérateur ou un combiné n'a pas de racks : la même pièce y est un tiroir. */
const aTiroirs = (app) => ["frigo", "combine"].includes(app?.allure);

/** Ajouter un tiroir ou un rack se fait dans l'éditeur, où l'on voit où il va. Une place vide que l'on
 * a cliquée est déjà choisie : il ne reste que le modèle du rack. */
function ajouterPiece(app, cible = null) {
  return app && (cible ? aTiroirs(app) : app.genre !== "azote") ? editerAppareil(app) : dialogueAjoutRack(app, cible);
}

/** « Ajouter un rack » : son type, son format, puis sa place (ou toutes les places libres d'un coup). */
function dialogueAjoutRack(app, cible = null) {
  if (!app) return;
  const etages = etagesARacks(app).reverse();   // du haut vers le bas, comme dans l'appareil
  if (!etages.length) return message(traduire("Aucune place pour un rack de plus."), true);
  const azote = app.genre === "azote", choixGenre = racksInterchangeables(app);
  const modeles = (etat.configuration?.gabarits_racks || []).filter((g) => choixGenre || g.genre === "tiroirs");
  // D'abord la place cliquée, sinon un étage qui a une vraie place vide.
  const choisi = etages.find((e) => e.numero === cible?.etage) || etages.find((e) => e.libres[0] <= e.capacite) || etages[0];
  // Le format de départ : le dernier posé, sinon celui du voisin ou de l'appareil.
  const voisin = app.racks.find((r) => r.etage === choisi.numero) || app.racks[0];
  const habituel = modeles.find((g) => g.nom === voisin?.gabarit)
    || modeles.find((g) => g.id === app.description?.etages?.[choisi.numero - 1]?.gabarit) || modeles[0];
  let modele = (choixGenre && modeles.find((g) => g.id === dernierRack)) || habituel;

  const place = h("select", { name: "position" });
  const remplir = (numero) => {
    const e = etages.find((x) => x.numero === Number(numero));
    place.replaceChildren(...e.libres.map((p) => h("option", { value: p, selected: (numero === cible?.etage && p === cible.position) || null },
      `${p}${p > e.capacite ? ` · ${traduire("nouvelle place, au bout")}` : ""}`)));
  };
  remplir(choisi.numero);
  const format = h("select", { name: "gabarit", onchange: (e) => { modele = modeles.find((g) => g.id === e.target.value) || modele; } });
  const formats = () => format.replaceChildren(...modeles.filter((g) => g.genre === modele.genre).map((g) =>
    h("option", { value: g.id, selected: g.id === modele.id || null }, texteBrut(nomGabaritRack(g)
      + (g.hauteur && g.profondeur ? ` · ${g.largeur} × ${g.hauteur} × ${g.profondeur} cm` : "")))));
  formats();
  const tuiles = h("div", {});
  const genres = () => tuiles.replaceChildren(tuilesGenreRack(modele.genre, (genre) => {
    // Même profondeur (donc même nombre de boîtes par niveau) quand on change de type.
    const candidats = modeles.filter((g) => g.genre === genre);
    modele = candidats.find((g) => g.places === modele.places && g.tiroirs === modele.tiroirs)
      || candidats.find((g) => g.places === modele.places) || candidats[0] || modele;
    for (const b of tuiles.querySelectorAll("[data-genre]")) b.setAttribute("aria-pressed", String(b.dataset.genre === modele.genre));
    formats();
  }));
  if (choixGenre) genres();
  const nomEtage = traduire(azote ? "Canister" : "Étage");
  const d = h("dialog", { class: "dialogue-objet-pose dialogue-rack" + (choixGenre ? " avec-genres" : ""), onclose: () => d.remove() });
  d.append(formulaire(async (v) => {
    const portee = v.portee || "place";
    const r = await agir("ajouter_rack", { appareil: app.id, etage: Number(v.etage), gabarit: modele?.id || null,
      ...(portee === "place" ? { position: Number(v.position) } : { portee }) });
    if (!r?.applique) return;
    if (choixGenre) dernierRack = modele.id;
    d.close();
  }, h("h3", {}, traduire(aTiroirs(app) ? "Ajouter un tiroir" : "Ajouter un rack"), " · ", texteBrut(app.nom)),
  choixGenre ? tuiles : null,
  champ(choixGenre || aTiroirs(app) ? "Format" : "Modèle de rack", format),
  azote ? null : champ("Où le poser", h("select", { name: "portee", onchange: (e) => { place.closest("label").hidden = e.target.value !== "place"; } },
    [["place", "À une seule place"], ["etage", "Dans toutes les places libres de l'étage"],
      ["appareil", "Dans toutes les places libres de l'appareil"]].map(([v, lib]) => h("option", { value: v }, lib)))),
  h("div", { class: "colonnes" },
    champ(azote ? "Canister" : "Étage", h("select", { name: "etage", onchange: (e) => remplir(Number(e.target.value)) },
      etages.map((e) => h("option", { value: e.numero, selected: e === choisi || null }, texteBrut(e.nom || `${nomEtage} ${e.numero}`))))),
    champ("Place", place)),
  h("div", { class: "actions" }, h("button", { type: "button", onclick: () => d.close() }, "Annuler"),
    h("button", { class: "principal" }, "Ajouter"))));
  document.body.append(d);
  d.showModal();
}

/** Rack à la corbeille. Rempli, on choisit : le vider d'abord, ou tout y mettre avec lui. */
async function supprimerRack(appareil, id, vider = null) {
  const r = etat.appareils.find((a) => a.id === appareil)?.racks.find((x) => x.id === id);
  if (!r) return;
  const boites = Object.values(etat.boites).filter((b) => b.appareil === appareil && b.etage === r.etage && b.rack === r.position);
  if (!boites.length) {
    if (!await confirmerCorbeille("Mettre le rack à la corbeille ?", [r.nom, "Il est vide et pourra être restauré."], "Mettre à la corbeille")) return;
    return agir("retirer_rack", { rack: r.id });
  }
  const ids = new Set(boites.map((b) => b.id));
  const tubes = Object.values(etat.tubes).filter((t) => ids.has(t.boite) && t.statut !== "corbeille").length;
  const choix = await choisir("Ce rack n'est pas vide", [
    `${r.nom} : ${boites.length} ${traduire("boîte(s)")}, ${tubes} ${traduire("tube(s)")}`,
    ...boites.slice(0, 6).map((b) => `${b.adresse} — ${b.contenu}`),
    ...(boites.length > 6 ? [`… + ${boites.length - 6}`] : []),
    "Le rack et ses boîtes pourront être restaurés depuis la corbeille."],
  [["vider", "Le vider d'abord", "principal"], ["tout", "Tout mettre à la corbeille", "danger"]]);
  if (choix === "tout") return agir("retirer_rack", { rack: r.id, avec_contenu: true });
  if (choix === "vider") {
    vider?.();
    message("Déplacez ses boîtes ailleurs (ou sur l'étagère), puis supprimez le rack.");
  }
}

/** Compose un appareil dans l'atelier 3D : neuf, modifié, ou copié d'un autre (`copie`). */
async function ouvrirNouvelAppareil(appareil = null, copie = false) {
  if (appareil?.description?.hierarchie_libre) return ouvrirHierarchieLibre(appareil, copie);
  const { ouvrirAtelier } = await import("./3d/atelier/atelier.js");
  return ouvrirAtelier(appareil, copie);
}
window.ouvrirNouvelAppareil = ouvrirNouvelAppareil;

/** Appareil décrit par des contenants emboîtés librement : un tableau, car il n'a pas de forme à montrer. */
function ouvrirHierarchieLibre(appareil, copie) {
  const d = structuredClone(appareil.description), libre = h("div", {});
  d.nom = copie ? `${appareil.nom} 2` : appareil.nom;
  const redessiner = () => libre.replaceChildren(champsHierarchieLibre(d, redessiner));
  redessiner();
  const nom = h("input", { value: d.nom, required: true, autocomplete: "off" });
  const dialogue = h("dialog", { class: "dialogue-hierarchie", onclose: () => dialogue.remove() });
  dialogue.append(formulaire(async () => {
    d.nom = nom.value.trim();
    const finir = (id) => { dialogue.close(); ui.config = null; aller(copie ? id : appareil.id); };
    const res = await (copie ? agirAussitot("creer_appareil", { description: d }, finir)
      : agirAussitot("redefinir_appareil", { appareil: appareil.id, description: d }, finir));
    if (res && dialogue.open) dialogue.close();
  }, h("h3", {}, copie ? "Nouvel appareil" : "Modifier l'appareil"), champ("Nom court", nom), libre,
  h("div", { class: "actions" }, h("button", { type: "button", onclick: () => dialogue.close() }, "Annuler"), h("button", { class: "principal" }, "Enregistrer"))));
  document.body.append(dialogue);
  dialogue.showModal();
}

async function exporterGabarit(type, id) {
  try {
    const r = await appel("/api/calcul", { calcul: "exporter_gabarit", parametres: { type, id } });
    telecharger(r.nom, new Blob([JSON.stringify(r.bibliotheque, null, 2)], { type: "application/json;charset=utf-8" }));
  } catch (e) { message(e.message, true); }
}

async function chargerBibliothequeGabarits(fichier) {
  if (!fichier) return;
  if (fichier.size > 1_000_000) return message("Le fichier de gabarits dépasse 1 Mo.", true);
  echangeGabarits = null;
  dessiner();
  try {
    const contenu = await fichierEnBase64(fichier);
    const apercu = await appel("/api/action", { action: "importer_gabarits", parametres: { contenu } });
    echangeGabarits = { nom: fichier.name, contenu, apercu, enCours: false };
    dessiner();
  } catch (e) { message(e.message, true); }
}

async function confirmerBibliothequeGabarits() {
  const e = echangeGabarits;
  if (!e || e.enCours) return;
  const r = e.apercu.resultat;
  const resume = r.modeles.slice(0, 20).map((m) => {
    const type = { appareil: "Appareil", rack: "Rack", boite: "Boîte" }[m.type] || m.type;
    const action = { cree: "Ajouté", reutilise: "Déjà présent" }[m.action] || m.action;
    return `${traduire(type)} · ${m.nom} : ${traduire(action)}`
      + (m.nom_source ? ` (${traduire("renommé depuis")} ${m.nom_source})` : "");
  });
  if (r.modeles.length > resume.length) resume.push(`… et ${r.modeles.length - resume.length} autre(s).`);
  resume.unshift(`${r.crees} création(s), ${r.reutilises} réutilisation(s).`);
  if (!(await confirmer("Importer cette bibliothèque de gabarits ?", resume, "Importer"))) return;
  e.enCours = true;
  dessiner();
  const applique = await agir("importer_gabarits", { contenu: e.contenu }, undefined, e.apercu.apercu);
  e.enCours = false;
  if (applique?.apercu_modifiee) {
    e.apercu = applique.apercu;
    message("L'inventaire a changé ; vérifiez le nouvel aperçu.", true);
  } else if (applique?.applique) {
    echangeGabarits = null;
    message("Bibliothèque de gabarits importée.");
  }
  dessiner();
}
