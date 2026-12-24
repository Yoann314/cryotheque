"use strict";
/* Écran Configuration (J4) : appareils et leur structure, assistant « Décris ton appareil »
 * avec aperçu 3D en direct, tags et catégories, types d'échantillons et champs, gabarits.
 * Partage les outils d'app.js (h, $, etat, ui, agir, confirmer, message, champ, formulaire).
 */

const ONGLETS_CONFIG = [
  ["appareils", "Appareils"], ["tags", "Tags"], ["types", "Types d'échantillons"], ["modeles", "Modèles de colonnes"], ["gabarits", "Gabarits"],
  ["glossaire", "Glossaire"], ["palettes", "Palettes"], ["positions", "Positions"],
];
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
let editionGabaritBoite = null;

function ouvrirConfiguration(onglet = "appareils") {
  fermerFiche();
  ui.rapportPersonne = null;
  ui.statistiques = null;
  ui.revueAnnuelle = null;
  ui.recherche = null;
  ui.rangement = null;
  ui.tableur = null;
  ui.configAppareil = null;
  $("recherche").value = "";
  ui.config = onglet;
  dessiner();
}

function editerAppareil(a) {
  ouvrirNouvelAppareil(a);
}

function dessinerConfiguration() {
  $("vue").className = "";
  if (PAGES_A_PART.includes(ui.config)) {
    $("vue").replaceChildren({ sauvegarde: configSauvegarde, labguru: configLabguru, telephones: configTelephones, miseajour: configMiseAJour, etiquettes: CryoEtiquettes.page }[ui.config]());
    return;
  }
  const corps = {
    appareils: configAppareils, tags: configTags, types: configTypes, gabarits: configGabarits,
    modeles: () => h("div", { class: "bloc" },
      h("button", { onclick: () => ouvrirModelesTubes() }, traduire("Gérer les modèles")),
      h("button", { onclick: () => ouvrirBibliothequeVariables() }, traduire("Bibliothèque de variables"))),
    glossaire: configGlossaire, palettes: configPalettes, positions: configPositions,
  }[ui.config]();
  $("vue").replaceChildren(
    h("div", { class: "onglets", role: "tablist" }, ONGLETS_CONFIG.map(([cle, nom]) =>
      h("button", { role: "tab", "aria-selected": String(ui.config === cle),
                    onclick: () => { ui.config = cle; ui.configAppareil = null; dessiner(); } }, nom))),
    corps);
}

function configPalettes() {
  const palettes = cfg().palettes || [];
  return h("div", {},
    h("p", { class: "aide" }, "Les jeux de couleurs viennent de Configuration.xlsx › Palettes. Modifiez cet onglet pour les personnaliser, puis actualisez l'inventaire."),
    palettes.length ? palettes.map((p) => h("section", { class: "bloc" },
      h("h3", {}, terme(p.nom)),
      h("div", { class: "echantillons-palette" }, p.couleurs.map((c) => h("span", { class: "echantillon-palette" },
        h("i", { style: `background:${c.code}` }), terme(c.nom), h("code", {}, c.code)))),
      h("p", { class: "aide" }, "L'aperçu montre cette palette sur les couleurs enregistrées des boîtes, racks, tags, groupes et bouchons."),
      h("button", { class: "principal", onclick: () => appliquerPaletteExistante(p.nom) },
        "Appliquer à tout l'existant…")))
      : h("p", { class: "aide" }, "Aucune palette visuelle n'est définie."));
}

function configPositions() {
  const r = cfg().reglages_positions || { notation: "alphanumerique", ordre: "ligne", sauter_i: false };
  return h("section", { class: "bloc" },
    h("h2", {}, "Notation et ordre des positions"),
    h("p", { class: "aide" },
      "Les coordonnées des tubes restent stockées sous forme de ligne et colonne. Ces réglages changent l'affichage et l'ordre de rangement, sans déplacer les tubes."),
    formulaireAuto("positions", async (v) => {
      await agir("modifier_regles_positions", { portee: "inventaire", notation: v.notation,
        ordre: v.ordre, sauter_i: v.sauter_i });
    },
    h("div", { class: "colonnes" },
      champ("Notation par défaut", selection("notation", [["alphanumerique", "Alphanumérique (A1)"],
        ["numerique", "Numérique (1…n)"]], r.notation)),
      champ("Ordre de remplissage", selection("ordre", [["ligne", "Par ligne"], ["colonne", "Par colonne"],
        ["serpentin", "En serpentin"]], r.ordre)),
      champ("Sauter la lettre I", selection("sauter_i", [["oui", "Oui"], ["non", "Non"]],
        r.sauter_i ? "oui" : "non"))),
    h("div", { class: "actions" },
      h("button", { type: "button", onclick: async (e) => {
        const valeurs = Object.fromEntries(new FormData(e.target.closest("form")));
        if (!(await confirmer("Appliquer à toutes les boîtes ?",
          ["Ces valeurs remplaceront les réglages particuliers de chaque boîte existante."], "Appliquer partout"))) return;
        await agir("modifier_regles_positions", { portee: "toutes_boites", notation: valeurs.notation,
          ordre: valeurs.ordre, sauter_i: valeurs.sauter_i });
      } }, "Appliquer à toutes les boîtes existantes"))));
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

// --- Appareils ------------------------------------------------------------------------------

function configAppareils() {
  const seul = ui.configAppareil && etat.appareils.find((x) => x.id === ui.configAppareil);
  if (seul) {
    return h("div", {},
      h("div", { class: "barre-retour" },
        h("button", { class: "principal", onclick: () => { ui.configAppareil = null; aller(seul.id); } },
          `← Retour à ${seul.nom}`),
        h("button", { onclick: () => { ui.configAppareil = null; dessiner(); } }, "Voir tous les appareils"),
        h("span", { class: "aide" }, `Modification de ${seul.nom}`)),
      ficheAppareil(seul));
  }
  ui.configAppareil = null;
  return h("div", {},
    h("div", { class: "actions" },
      h("button", { class: "principal", onclick: () => ouvrirNouvelAppareil() }, "＋ Nouvel appareil")),
    etat.appareils.map(ficheAppareil),
    etat.appareils.length ? null : h("p", { class: "aide" }, "Aucun appareil pour l'instant."));
}

function ficheAppareil(a) {
  const libres = a.places - a.boites;
  return h("div", { class: "bloc", "data-fiche-appareil": a.id },
    h("h3", {}, `${a.nom} `, h("span", { class: "aide" }, texteBrut(`${traduire(NOMS_ALLURES[a.allure] || a.type)} · ${afficherTemperature(a.temperature)}${a.piece ? " · " + a.piece : ""}`))),
    h("div", {}, `${a.boites} boîte(s), ${libres} place(s) libre(s) sur ${a.places}.`),
    panneauPhotoAppareil(a),
    a.alerte_maintenance ? h("p", { class: "alerte-urgence" },
      a.alerte_maintenance === "en_retard" ? `Maintenance en retard : ${window.formaterDateLocale(a.prochaine_maintenance)}`
        : `Maintenance à prévoir : ${window.formaterDateLocale(a.prochaine_maintenance)}`) : null,
    h("button", { class:"modifier-direct", onclick:()=>editerAppareil(a) }, "✎ Modifier ", texteBrut(a.nom)),
    detailsMemorise(`appareil:${a.id}:infos`,
      h("summary", {}, "Héritage et notation des positions"),
      formulaireAuto(`appareil:${a.id}:infos`, (v) => agir("modifier_appareil", { appareil: a.id, ...v }),
        h("div", { class: "colonnes" },
          champ("Hériter les tags du contenant", selection("heriter_tags", [["oui", "Oui"], ["non", "Non"]],
            a.heriter_tags === false ? "non" : "oui")),
          champ("Notation des positions (hériter)", selection("notation_positions",
            [["", "Suivre le réglage de l'inventaire"], ["alphanumerique", "Alphanumérique (A1)"],
              ["numerique", "Numérique (1)"]], a.notation_positions || "")),
          champ("Ordre de remplissage (hériter)", selection("ordre_remplissage",
            [["", "Suivre le réglage de l'inventaire"], ["ligne", "Par ligne"], ["colonne", "Par colonne"],
              ["serpentin", "En serpentin"]], a.ordre_remplissage || "")),
          champ("Sauter la lettre I (hériter)", selection("sauter_i",
            [["", "Suivre le réglage de l'inventaire"], ["oui", "Oui"], ["non", "Non"]],
            a.sauter_i === null || a.sauter_i === undefined ? "" : a.sauter_i ? "oui" : "non"))),
        a.genre === "personnalise" ? champ(a.description.hierarchie_libre
          ? "Libellés des niveaux (séparés par ›)" : "Libellés des niveaux (4 segments, séparés par ›)",
          h("input", { name: "libelles_niveaux", required: !a.description.hierarchie_libre,
            value: (a.description.libelles_niveaux || libellesPersonnalisesDefaut()).join(" › ") })) : null,
        listesCommunes())),
    detailsMemorise(`appareil:${a.id}:technique`,
      h("summary", {}, "Fiche technique et maintenance"),
      formulaireAuto(`appareil:${a.id}:technique`, (v) => agir("modifier_appareil", { appareil: a.id, ...v }),
        h("div", { class: "colonnes" },
          champ("Marque", h("input", { name: "marque", value: a.marque || "" })),
          champ("Modèle", h("input", { name: "modele", value: a.modele || "" })),
          champ("N° de série", h("input", { name: "numero_serie", value: a.numero_serie || "" })),
          champ("N° d'inventaire", h("input", { name: "numero_inventaire", value: a.numero_inventaire || "" })),
          champ("Date d'achat", h("input", { name: "date_achat", type: "date", value: a.date_achat || "" })),
          champ("Contrat de maintenance", h("input", { name: "contrat_maintenance", value: a.contrat_maintenance || "" })),
          champ("Dernier dégivrage", h("input", { name: "dernier_degivrage", type: "date", value: a.dernier_degivrage || "" })),
          champ("Prochaine maintenance", h("input", { name: "prochaine_maintenance", type: "date", value: a.prochaine_maintenance || "" })),
          champ("Contact en cas d'alarme", h("input", { name: "contact_alarme", value: a.contact_alarme || "" })),
          champ("Emplacement de la clé", h("input", { name: "emplacement_cle", value: a.emplacement_cle || "" }))),
        champ("Consigne en cas de panne", h("textarea", { name: "consigne_panne", rows: 4 }, a.consigne_panne || "")),
        a.consigne_panne ? h("div", { class: "actions" },
          h("button", { type: "button", onclick: () => imprimerConsigne(a) }, "Imprimer la consigne panne")) : null)),
    h("div", { class: "actions" },
      h("button", { onclick: () => ouvrirNouvelAppareil(a, true) }, "Nouveau à partir de celui-ci…"),
      h("button", { onclick: () => exporterGabarit("appareil", a.id) }, "Exporter comme gabarit partageable"),
      h("button", { onclick: () => dupliquer(a) }, "Dupliquer"),
      h("button", { class: "danger", onclick: () => supprimerAppareil(a) }, "🗑 Supprimer l'appareil")));
}

function imprimerConsigne(a) {
  imprimer(`Consignes panne — ${a.nom}`,
    h("section", { class: "porte" },
      h("h2", {}, `Appareil : ${a.nom}`),
      a.numero_serie ? h("p", {}, `N° de série : ${a.numero_serie}`) : null,
      a.contact_alarme ? h("p", {}, h("strong", {}, "Contact en cas d'alarme : "), a.contact_alarme) : null,
      a.emplacement_cle ? h("p", {}, h("strong", {}, "Emplacement de la clé : "), a.emplacement_cle) : null,
      a.prochaine_maintenance ? h("p", {}, `Prochaine maintenance : ${window.formaterDateLocale(a.prochaine_maintenance)}`) : null,
      h("h3", {}, "Consigne"), h("p", {}, texteBrut(a.consigne_panne))));
}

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

function renommerEtage(appareilId, numero) {
  const a = etat.appareils.find((x) => x.id === appareilId);
  if (!a) return;
  const actuel = (a.etages || []).find((e) => e.numero === numero)?.nom || "";
  const d = $("dialogue");
  d.replaceChildren(h("h3", {}, `${a.nom} — étage ${numero}`),
    h("p", { class: "aide" }, "Un nom libre (« Anticorps », « Haut », « Équipe X »). L'adresse des boîtes garde le numéro. "
      + "Le nom est aussi modifiable dans Configuration.xlsx › Structure, colonne « Nom (étage) »."),
    formulaire(async (v) => { d.close(); await agir("modifier_etage", { appareil: a.id, etage: numero, nom: v.nom }); },
      champ("Nom de l'étage", h("input", { name: "nom", value: actuel, maxlength: 40, autofocus: true })),
      h("div", { class: "actions" }, h("button", { class: "principal" }, "Enregistrer"),
        h("button", { type: "button", onclick: () => d.close() }, "Annuler"))));
  d.showModal();
}
window.renommerEtage = renommerEtage;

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
];
/** Rack sans tiroir : on y compte des tablettes. */
const rackOuvert = (genre) => genre === "etagere" || genre === "etagere_falcon";
const nomGabaritRack = (g) => `${g.tiroirs} ${traduire(rackOuvert(g.genre) ? "tablettes" : "tiroirs")} × ${g.places} ${traduire("boîtes")}`;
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

/** « Ajouter un rack » : son type, son format, puis sa place (ou toutes les places libres d'un coup). */
/** Un réfrigérateur ou un combiné n'a pas de racks : la même pièce y est un tiroir. */
const aTiroirs = (app) => ["frigo", "combine"].includes(app?.allure);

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
    const res = copie ? await agir("creer_appareil", { description: d }) : await agir("redefinir_appareil", { appareil: appareil.id, description: d });
    if (res?.applique) { dialogue.close(); ui.config = null; aller(copie ? res.resultat : appareil.id); }
  }, h("h3", {}, copie ? "Nouvel appareil" : "Modifier l'appareil"), champ("Nom court", nom), libre,
  h("div", { class: "actions" }, h("button", { type: "button", onclick: () => dialogue.close() }, "Annuler"), h("button", { class: "principal" }, "Enregistrer"))));
  document.body.append(dialogue);
  dialogue.showModal();
}

// --- Tags et catégories ---------------------------------------------------------------------------

function configTags() {
  const c = cfg();
  const categories = c.categories.map((x) => [x.nom, `${x.icone || ""} ${termeFourni(x.nom)}`.trim()]);
  const actifs = c.tags.filter((t) => t.etat === "actif");
  return h("div", {},
    h("div", { class: "bloc" },
      h("h3", {}, "Tags"),
      h("table", { class: "tableau" },
        h("tr", {}, ["Couleur", "Nom", "Catégorie", "Synonymes", "Objets", "État", ""].map((t) => h("th", {}, t))),
        c.tags.map((t) => {
          const id = `tag-${t.id || t.nom}`.replace(/\W/g, "_");
          const enregistrer = () => {
            const v = { nom: $(`${id}-nom`).value.trim(), couleur: $(`${id}-couleur`).value,
              categorie: $(`${id}-categorie`).value, synonymes: $(`${id}-synonymes`).value };
            if (!v.nom || (v.nom === t.nom && v.couleur === t.couleur && v.categorie === t.categorie
              && v.synonymes === (t.synonymes || ""))) return;
            agir("modifier_tag", { tag: t.nom, ...v });
          };
          return h("tr", { class: t.etat === "archive" ? "archive" : null, onchange: enregistrer },
            h("td", {}, h("input", { type: "color", value: t.couleur.length === 7 ? t.couleur : "#d6d6d6", id: `${id}-couleur`, "aria-label": `Couleur de ${t.nom}` })),
            h("td", {}, h("input", { value: t.nom, id: `${id}-nom`, "aria-label": `Nom du tag ${t.nom}` })),
            h("td", {}, selection("categorie", categories.some(([n]) => n === t.categorie) ? categories : [[t.categorie, termeFourni(t.categorie)], ...categories],
              t.categorie, { id: `${id}-categorie`, "aria-label": `Catégorie de ${t.nom}` })),
            h("td", {}, h("input", { value: t.synonymes, id: `${id}-synonymes`, placeholder: "ex. Alice M", "aria-label": `Synonymes de ${t.nom}` })),
            h("td", { class: "nombre" }, String(t.objets)),
            h("td", {}, t.etat === "archive" ? "archivé" : "actif"),
            h("td", {}, ["personne", "person"].includes((t.categorie || "").toLowerCase())
                ? h("button", { class: "petit", onclick: () => ouvrirRapportPersonne(t.nom) }, "Rapport") : null,
              h("button", { class: "petit", onclick: () => agir("modifier_tag", { tag: t.nom, etat: t.etat === "archive" ? "actif" : "archive" }) },
                t.etat === "archive" ? "Réactiver" : "Archiver")));
        })),
      h("p", { class: "aide" }, "Un tag archivé (ex. une personne partie) reste sur les objets mais n'est plus proposé. Renommer un tag le change partout, Excel compris.")),
    h("div", { class: "bloc" },
      h("h3", {}, "Fusionner deux tags"),
      formulaire(async (v) => {
        if (v.garder === v.absorber) return message("Choisissez deux tags différents.", true);
        if (await confirmer("Fusionner ces tags ?", [`« ${v.absorber} » est remplacé par « ${v.garder} » partout.`, `« ${v.absorber} » devient un synonyme de « ${v.garder} ».`], "Fusionner"))
          agir("fusionner_tags", v);
      },
        h("div", { class: "colonnes" },
          champ("Garder", selection("garder", actifs.map((t) => [t.nom, t.nom]), actifs[0]?.nom)),
          champ("Absorber", selection("absorber", actifs.map((t) => [t.nom, t.nom]), actifs[1]?.nom))),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Fusionner")))),
    h("div", { class: "bloc" },
      h("h3", {}, "Catégories"),
      h("ul", { class: "liste" }, c.categories.map((x) => h("li", {}, texteBrut(`${x.icone || "🏷"} ${termeFourni(x.nom)}`),
        x.un_seul ? h("span", { class: "aide" }, " · un seul par objet") : null,
        x.obligatoire ? h("span", { class: "aide" }, " · obligatoire sur les boîtes") : null,
        x.description ? h("span", { class: "aide" }, texteBrut(` — ${termeFourni(x.description)}`)) : null))),
      formulaire((v) => agir("ajouter_categorie", { ...v, un_seul: v.un_seul === "on", obligatoire: v.obligatoire === "on" }),
        h("div", { class: "colonnes" },
          champ("Nouvelle catégorie", h("input", { name: "nom", required: true, placeholder: "ex. Cohorte" })),
          champ("Icône", h("input", { name: "icone", placeholder: "🐭", maxlength: 4 }))),
        h("label", { class: "coche" }, h("input", { type: "checkbox", name: "un_seul" }), " Un seul par objet"),
        h("label", { class: "coche" }, h("input", { type: "checkbox", name: "obligatoire" }), " Obligatoire sur les boîtes"),
        h("div", { class: "actions" }, h("button", {}, "Ajouter la catégorie")))),
    h("div", { class: "bloc" },
      h("h3", {}, `Boîtes sans propriétaire (aucun tag Personne) : ${c.sans_personne.length}`),
      c.sans_personne.length ? h("ul", { class: "liste" }, c.sans_personne.slice(0, 50).map((b) =>
        h("li", {}, h("button", { onclick: () => { ui.config = null; ouvrirBoite(b.id); } },
          h("span", { class: "adresse" }, b.adresse), ` ${b.contenu}`)))) : h("p", { class: "aide" }, "Toutes les boîtes ont un propriétaire.")));
}

// --- Types d'échantillons ---------------------------------------------------------------------------

function configTypes() {
  return h("div", {},
    h("p", { class: "aide" }, "Chaque type a ses champs, proposés dans la fiche des tubes de ce type. Masquer un champ ne perd aucune valeur."),
    cfg().types.map((ty) => h("details", { class: "bloc" },
      h("summary", {}, h("strong", {}, terme(ty.nom)), h("span", { class: "aide" }, ` · ${ty.champs.filter((c) => c.visible).length} champ(s)`)),
      formulaireAuto(`type:${ty.nom}:seuil`, (v) => agir("modifier_seuil_cycles", { type: ty.nom, seuil_cycles: v.seuil_cycles }),
        h("div", { class: "colonnes" },
          champ("Seuil d'alerte cycles (alerter si le compteur le dépasse)", h("input", { name: "seuil_cycles",
            type: "number", min: 0, step: 1, value: ty.seuil_cycles ?? "", placeholder: "Sans seuil" })))),
      ty.champs.length ? h("table", { class: "tableau" },
        h("tr", {}, ["Champ", "Genre", "Unité", "Choix", "Visible"].map((t) => h("th", {}, t))),
        ty.champs.map((c) => h("tr", { class: c.visible ? null : "archive" },
          h("td", {}, terme(c.libelle)),
          h("td", {}, GENRES_CHAMP.find(([k]) => k === c.genre)?.[1] || c.genre),
          h("td", {}, texteBrut(c.unite || "")),
          h("td", { class: "aide" }, texteBrut((c.choix || "").split(",").map((x) => termeFourni(x.trim())).join(", "))),
          h("td", {}, h("input", { type: "checkbox", checked: c.visible || null, "aria-label": `Afficher ${termeFourni(c.libelle)}`,
            onchange: (ev) => agir("modifier_champ", { type: ty.nom, cle: c.cle, visible: ev.target.checked }) }))))) : h("p", { class: "aide" }, "Aucun champ : nom et notes seulement."),
      formulaire((v) => agir("ajouter_champ", { type: ty.nom, ...v }),
        h("div", { class: "colonnes" },
          champ("Nouveau champ", h("input", { name: "libelle", required: true, placeholder: "ex. Date de sacrifice" })),
          champ("Genre", selection("genre", GENRES_CHAMP, "texte")),
          champ("Unité", h("input", { name: "unite", placeholder: "µL" })),
          champ("Choix (liste)", h("input", { name: "choix", placeholder: "A, B, C" }))),
        h("div", { class: "actions" }, h("button", {}, "Ajouter le champ"))))),
    h("div", { class: "bloc" },
      formulaire((v) => agir("ajouter_type", v),
        champ("Nouveau type d'échantillon", h("input", { name: "nom", required: true, placeholder: "ex. Organoïde" })),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Ajouter le type")))));
}

// --- Glossaire de synonymes -----------------------------------------------------------------------

function configGlossaire() {
  const groupes = cfg().glossaire || [];
  return h("div", {},
    h("p", { class: "aide" }, "Les termes séparés par = sont équivalents pendant la recherche. Les groupes fournis peuvent être activés ou désactivés ; les groupes du laboratoire peuvent aussi être modifiés ou supprimés."),
    groupes.map((g) => h("details", { class: "bloc" },
      h("summary", {}, h("strong", {}, texteBrut(g.groupe)),
        h("span", { class: "aide" }, g.fourni ? " · fourni" : " · laboratoire")),
      h("p", {}, texteBrut(g.termes)),
      h("label", { class: "coche" }, h("input", { type: "checkbox", checked: g.actif || null,
        onchange: (e) => agir("modifier_glossaire", { id: g.id, actif: e.target.checked }) }), " Groupe actif dans les recherches"),
      g.fourni ? null : formulaireAuto(`glossaire:${g.id}`, (v) => agir("modifier_glossaire", { id: g.id, groupe: v.groupe, termes: v.termes }),
        champ("Nom du groupe", h("input", { name: "groupe", value: g.groupe, required: true })),
        champ("Termes équivalents (=)", h("input", { name: "termes", value: g.termes, required: true }))),
      g.fourni ? null : h("button", { class: "danger", onclick: async () => {
        if (await confirmer("Supprimer ce groupe du glossaire ?", [g.groupe, g.termes], "Supprimer"))
          await agir("retirer_glossaire", { id: g.id });
      } }, "Supprimer le groupe"))),
    h("div", { class: "bloc" },
      h("h3", {}, "Ajouter un groupe du laboratoire"),
      formulaire((v) => agir("ajouter_glossaire", v),
        champ("Nom du groupe", h("input", { name: "groupe", placeholder: "ex. Antibiotique kanamycine" })),
        champ("Termes équivalents (=)", h("input", { name: "termes", required: true,
          placeholder: "kanamycine = kana = KanR = Kan" })),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Ajouter au glossaire")))));
}

// --- Gabarits ----------------------------------------------------------------------------------------

function configGabarits() {
  const c = cfg();
  const dim = (v) => (v ? `${v}` : "—");
  return h("div", {},
    h("div", { class: "bloc bibliotheque-gabarits" },
      h("h3", {}, "Bibliothèque de gabarits partageables"),
      h("p", { class: "aide" }, "Exportez un appareil vide (sans tags, pièce, série ni consignes propres au labo), un gabarit de rack ou de boîte. Les dépendances de structure sont incluses."),
      h("div", { class: "actions" },
        h("label", { class: "bouton-fichier" }, "Importer un fichier de gabarits JSON…",
          h("input", { type: "file", accept: ".json,application/json", onchange: (e) => {
            const fichier = e.target.files[0]; e.target.value = ""; chargerBibliothequeGabarits(fichier);
          } }))),
      echangeGabarits ? [
        h("p", {}, traduire("Fichier"), " : ", texteBrut(echangeGabarits.nom)),
        h("p", {}, `${echangeGabarits.apercu.resultat.crees} ajout(s), ${echangeGabarits.apercu.resultat.reutilises} gabarit(s) déjà présent(s).`),
        h("ul", { class: "liste" }, echangeGabarits.apercu.resultat.modeles.map((m) => {
          const type = { appareil: "Appareil", rack: "Rack", boite: "Boîte" }[m.type] || m.type;
          const action = { cree: "Ajouté", reutilise: "Déjà présent" }[m.action] || m.action;
          return h("li", {}, traduire(type), " · ", texteBrut(m.nom), " — ", traduire(action),
            m.nom_source ? [" · ", traduire("renommé depuis"), " ", texteBrut(m.nom_source)] : null,
            m.dependance ? [" · ", traduire("dépendance")] : null);
        })),
        h("div", { class: "actions" },
          h("button", { class: "principal", disabled: echangeGabarits.enCours,
            onclick: confirmerBibliothequeGabarits }, echangeGabarits.enCours ? "Importation…" : "Confirmer l'import des gabarits"),
          h("button", { disabled: echangeGabarits.enCours, onclick: () => { echangeGabarits = null; dessiner(); } }, "Annuler l'import")),
      ] : null),
    h("div", { class: "bloc" },
      h("h3", {}, "Gabarits de racks"),
      h("table", { class: "tableau" },
        h("tr", {}, ["Nom", "Type de rack", "Niveaux", "Boîtes par niveau", "L × H × P (cm)", ""].map((t) => h("th", {}, t))),
        c.gabarits_racks.map((g) => h("tr", {}, h("td", {}, terme(g.nom)),
          h("td", {}, GENRES_RACKS.find(([k]) => k === g.genre)?.[1] || ""), h("td", { class: "nombre" }, String(g.tiroirs)),
          h("td", { class: "nombre" }, String(g.places)), h("td", {}, `${dim(g.largeur)} × ${dim(g.hauteur)} × ${dim(g.profondeur)}`),
          h("td", {}, h("button", { onclick: () => exporterGabarit("rack", g.id) }, "Exporter"))))),
      h("p", { class: "aide" }, "Modifier un gabarit ne change pas les racks déjà en place."),
      formulaire((v) => agir("ajouter_gabarit_rack", v),
        h("div", { class: "colonnes" },
          champ("Nom", h("input", { name: "nom", placeholder: "ex. 6 × 4 maison" })),
          champ("Type de rack", h("select", { name: "genre" }, GENRES_RACKS.map(([k, lib]) => h("option", { value: k }, lib)))),
          champ("Niveaux", h("input", { name: "tiroirs", type: "number", min: 1, max: 40, required: true, value: 4 })),
          champ("Boîtes par niveau", h("input", { name: "places", type: "number", min: 1, max: 40, required: true, value: 4 })),
          champ("Largeur (cm)", h("input", { name: "largeur", type: "number", step: "any" })),
          champ("Hauteur (cm)", h("input", { name: "hauteur", type: "number", step: "any" })),
          champ("Profondeur (cm)", h("input", { name: "profondeur", type: "number", step: "any" }))),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Ajouter le gabarit")))),
    h("div", { class: "bloc" },
      h("h3", {}, "Formats de boîtes"),
      h("ul", { class: "liste" }, c.gabarits_boites.map((g) => h("li", {},
        h("strong", {}, terme(g.nom)),
        h("span", { class: "aide" }, texteBrut(["", g.capacite ? `${g.capacite} ${traduire("positions")}` : traduire("sans positions"),
          g.types?.length ? g.types.map(termeFourni).join(", ") : null,
          `${g.boites || 0} ${traduire("boîte(s) en service")}`].filter((x) => x !== null).join(" · "))),
        h("button", { onclick: () => exporterGabarit("boite", g.id) }, "Exporter"),
        g.equipe ? h("button", { type:"button", class:"danger", onclick: async () => {
          if (!confirm(`Supprimer « ${g.nom} » des gabarits de l’équipe ? Les boîtes existantes conserveront leur format.`)) return;
          const r = await agir("supprimer_gabarit_boite", {gabarit:g.id});
          if (r?.applique) { editionGabaritBoite = null; dessiner(); }
        } }, "Supprimer") : null,
        h("button", { disabled: Boolean(g.boites), title: g.boites ? "Copiez ce format avant de le modifier." : null,
          onclick: () => { editionGabaritBoite = g; dessiner(); } }, "Modifier"),
        h("button", { onclick: () => { editionGabaritBoite = {
          ...g, id: "", noms: ["Copie " + (g.noms?.[0] || g.nom), "Copy " + (g.noms?.[1] || g.nom)],
        }; dessiner(); } }, "Copier pour personnaliser")))),
      h("p", { class: "aide" }, "Les formats modifiables s'appliquent aux boîtes futures. Les boîtes existantes gardent leur format."),
      editionGabaritBoite ? formulaireEditionGabaritBoite(editionGabaritBoite) : null,
      h("div", { class: "actions" }, h("button", { class: "principal", onclick: () => {
        editionGabaritBoite = { id: "", noms: ["", ""], genre: "grille", lignes: 9, colonnes: 9,
          capacite: null, hauteur: "", types_codes: ["TT01"] };
        dessiner();
      } }, "＋ Ajouter un gabarit de boîte"))));
}

function formulaireEditionGabaritBoite(g) {
  const noms = g.noms || [g.nom || "", g.nom || ""];
  const types = cfg().types_tubes_catalogue || [];
  const apercu = h("div", { class:"apercu-gabarit" }, grilleApercuParametrage(g.lignes, g.colonnes, g.types_codes));
  return h("div", { class: "bloc editeur-gabarit-boite" },
    h("h3", {}, g.id ? "Modifier le gabarit de boîte" : "Créer un gabarit de boîte"),
    h("p", { class: "aide" }, "Grille personnalisée : 1 à 26 lignes et colonnes ; compartiments : jusqu'à 60 positions."),
    apercu,
    h("form", { oninput: (e) => {
      const valeurs = new FormData(e.currentTarget);
      apercu.replaceChildren(grilleApercuParametrage(valeurs.get("lignes"), valeurs.get("colonnes"), valeurs.getAll("types")));
    }, onsubmit: (e) => {
      e.preventDefault();
      const formulaire = e.currentTarget;
      const donnees = Object.fromEntries(new FormData(formulaire));
      donnees.types = [...formulaire.querySelectorAll('input[name="types"]:checked')].map((x) => x.value);
      if (donnees.genre === "grille") delete donnees.capacite;
      const action = donnees.id ? "modifier_gabarit_boite" : "ajouter_gabarit_boite";
      if (!donnees.id) delete donnees.id;
      editionGabaritBoite = null;
      agir(action, donnees);
    } },
      h("input", { type: "hidden", name: "id", value: g.id || "" }),
      h("div", { class: "colonnes" },
        champ("Nom français", h("input", { name: "nom_fr", value: noms[0] || "", required: true })),
        champ("Nom anglais", h("input", { name: "nom_en", value: noms[1] || "", placeholder: noms[0] || "" })),
        champ("Genre", h("select", { name: "genre", value: g.genre || "grille" },
          [["grille", "Grille"], ["compartiments", "Compartimentée"], ["libre", "Non ordonnée"]]
            .filter(([v]) => v === "grille" || v === g.genre)   // anciens genres : seulement pour les relire
            .map(([v, lib]) => h("option", { value: v, selected: (g.genre || "grille") === v || null }, lib)))),
        molette("Lignes", h("input", { "aria-label":"Lignes", name: "lignes", type: "number", min: 1, max: 26, value: g.lignes ?? "" })),
        molette("Colonnes", h("input", { "aria-label":"Colonnes", name: "colonnes", type: "number", min: 1, max: 26, value: g.colonnes ?? "" })),
        champ("Capacité (compartiments max. 60)", h("input", { name: "capacite", type: "number", min: 1, max: 1600,
          value: g.genre === "grille" ? "" : g.capacite ?? "" })),
        champ("Hauteur (cm)", h("input", { name: "hauteur", type: "number", min: 0.1, step: "any", value: g.hauteur ?? "" }))),
      h("fieldset", { class: "types-gabarit" }, h("legend", {}, "Types de tubes acceptés"),
        h("div", { class: "colonnes" }, types.map((t) => h("label", { class: "coche" },
          h("input", { type: "checkbox", name: "types", value: t.id,
            checked: (g.types_codes || []).includes(t.id) || null }), terme(t.nom))))),
      h("div", { class: "actions" },
        h("button", { class: "principal" }, "Enregistrer le gabarit"),
        h("button", { type: "button", onclick: () => { editionGabaritBoite = null; dessiner(); } }, "Annuler"))));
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
