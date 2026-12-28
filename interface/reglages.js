"use strict";
/* Page Configuration : un sommaire à gauche, une rubrique à droite.
 * Chaque rubrique montre l'essentiel en une ligne ou une carte ; créer ou modifier ouvre une fenêtre,
 * les gestes rares sont sous « ⋯ ». Partage les outils d'app.js et de configuration.js
 * (h, $, etat, ui, agir, confirmer, champ, formulaire, formulaireAuto, selection…).
 */

const RUBRIQUES_CONFIG = [
  ["Inventaire", [["appareils", "Appareils", "🗄", () => etat.appareils.length],
    ["tags", "Tags", "🏷", () => cfg().tags.filter((t) => t.etat === "actif").length]]],
  ["Échantillons", [["types", "Types d'échantillons", "🧬", () => cfg().types.length],
    ["modeles", "Modèles de colonnes", "📑", () => modelesDeColonnes().length],
    ["glossaire", "Glossaire", "📝", () => (cfg().glossaire || []).filter((g) => g.actif).length]]],
  ["Matériel", [["gabarits", "Gabarits", "📦", () => cfg().gabarits_racks.length + cfg().gabarits_boites.length]]],
  ["Affichage", [["palettes", "Palettes", "🎨"], ["positions", "Positions", "📏"]]],
];

// --- Pièces communes à toutes les rubriques ---------------------------------------------------------

/** Une rubrique : son titre, une phrase, ses boutons, puis son contenu. */
function pageReglage(titre, aide, actions, ...contenu) {
  return h("section", { class: "reglages-page" },
    h("div", { class: "reglages-entete" },
      h("div", {}, h("h2", {}, titre), aide ? h("p", { class: "aide" }, aide) : null),
      h("div", { class: "reglages-actions" }, actions)),
    contenu);
}

/** Menu accroché à un bouton : [texte, geste, { classe, actif }], « - » pour un trait, « # Titre » pour un intertitre. */
function menuFlottant(titre, entrees, ancre) {
  document.getElementById("menu-reglage")?.remove();
  const pop = h("div", { popover: "auto", class: "menu-flottant", id: "menu-reglage" },
    h("p", { class: "menu-titre" }, titre),
    entrees.filter(Boolean).map((x) => x === "-" ? h("hr") : typeof x === "string" ? h("p", { class: "menu-titre" }, x.slice(2))
      : h("button", { type: "button", class: x[2]?.classe || null, "aria-pressed": x[2]?.actif === undefined ? null : String(x[2].actif),
        onclick: () => { pop.hidePopover(); x[1](); } }, x[0])));
  // Derrière une fenêtre modale, le reste de la page ne répond plus : le menu s'ouvre dedans.
  (ancre.closest("dialog") || document.body).append(pop);
  ouvrirPopover(pop, ancre);
}

/** Bouton « ⋯ » : entrees() rend les lignes de menuFlottant. */
function plusDActions(titre, entrees) {
  return h("button", { type: "button", class: "reglages-plus", title: "Autres actions", "aria-haspopup": "menu",
    "aria-label": texteBrut(`${traduire("Autres actions")} : ${titre}`),
    onclick: (e) => { e.preventDefault(); menuFlottant(texteBrut(titre), entrees(), e.currentTarget); } }, "⋯");
}

/** Petite fenêtre de création ou de modification ; envoyer(valeurs, form) rend le résultat d'agir : refusé, elle reste ouverte. */
function dialogueReglage(titre, bouton, envoyer, ...contenu) {
  const d = $("dialogue");
  const f = h("form", { class: "dialogue-reglage", onsubmit: async (e) => {
    e.preventDefault();
    const r = await envoyer(Object.fromEntries(new FormData(f)), f);
    if (r?.applique) d.close();
  } }, h("h3", {}, titre), contenu, h("div", { class: "actions" }, h("button", { class: "principal" }, bouton),
    h("button", { type: "button", onclick: () => d.close() }, "Annuler")));
  d.replaceChildren(f);
  d.showModal();
  f.querySelector("input:not([type=hidden]):not([type=color]), select, textarea")?.focus();
  return f;
}

/** Interrupteur oui / non, appliqué aussitôt. */
const interrupteur = (libelle, actif, changer) => h("input", { type: "checkbox", role: "switch", class: "interrupteur",
  "aria-label": texteBrut(libelle), checked: actif || null, onchange: (e) => changer(e.target.checked) });

/** Icône d'une catégorie de tags : dessinée si elle est connue, sinon telle qu'elle a été saisie. */
const iconeCategorie = (x) => iconeInterface(x.icone || "🏷") || h("span", {}, texteBrut(x.icone));

const etiquetteReglage = (texte, classe = "") => h("span", { class: `reglages-badge ${classe}`.trim() }, texte);

/** Un objet 3D du catalogue, dessiné seulement quand sa carte arrive à l'écran. */
function vignetteReglage(id, options = {}, taille = 160) {
  const zone = h("span", { class: "reglages-vignette", "aria-hidden": "true" });
  const dessinerVignette = () => import("./3d/vignettes.js").then(({ placerVignette3d }) =>
    zone.replaceChildren(placerVignette3d(id, h("span"), { miniature: true, taille, ...options }))).catch(() => {});
  if (!window.IntersectionObserver) dessinerVignette();
  else {
    const guet = new IntersectionObserver((vues) => { if (vues.some((v) => v.isIntersecting)) { guet.disconnect(); dessinerVignette(); } }, { rootMargin: "200px" });
    guet.observe(zone);
  }
  return zone;
}

function dessinerConfiguration() {
  const vue = $("vue"), defilement = ui.configDessinee === ui.config + (ui.configAppareil || "") ? vue.scrollTop : 0;
  vue.className = "";
  if (PAGES_A_PART.includes(ui.config)) {
    vue.replaceChildren({ sauvegarde: configSauvegarde, labguru: configLabguru, telephones: configTelephones, miseajour: configMiseAJour, etiquettes: CryoEtiquettes.page }[ui.config]());
    return;
  }
  const corps = {
    appareils: configAppareils, tags: configTags, types: configTypes, gabarits: configGabarits, modeles: configModeles,
    glossaire: configGlossaire, palettes: configPalettes, positions: configPositions,
  }[ui.config]();
  const ouvrirRubrique = (cle) => { ui.config = cle; ui.configAppareil = null; dessiner(); };
  const sommaire = h("nav", { class: "reglages-sommaire", role: "tablist", "aria-label": "Configuration" },
    RUBRIQUES_CONFIG.map(([groupe, rubriques]) => [h("p", { class: "reglages-groupe" }, groupe),
      rubriques.map(([cle, nom, icone, compter]) => h("button", { role: "tab", "aria-selected": String(ui.config === cle),
        onclick: () => ouvrirRubrique(cle) }, iconeInterface(icone), h("span", {}, nom), compter ? h("small", {}, String(compter())) : null))]));
  vue.replaceChildren(h("div", { class: "reglages" }, sommaire, corps));
  // L'enregistrement automatique redessine la page : elle reste où elle était.
  ui.configDessinee = ui.config + (ui.configAppareil || "");
  vue.scrollTop = defilement;
  const actif = sommaire.querySelector('[aria-selected="true"]');
  if (sommaire.scrollWidth > sommaire.clientWidth) sommaire.scrollLeft = actif.offsetLeft - 16;
}

// --- Appareils ------------------------------------------------------------------------------

const ficheCourte = (a) => texteBrut(`${traduire(natureAppareil(a))} · ${afficherTemperature(a.temperature)}`);

function remplissageAppareil(a) {
  const part = a.places ? Math.min(100, Math.round(100 * a.boites / a.places)) : 0;
  return h("span", { class: "reglages-remplissage" },
    h("span", { class: "reglages-jauge", role: "img", "aria-label": texteBrut(`${part} %`) }, h("i", { style: `width:${part}%` })),
    h("small", {}, `${a.boites} boîte(s) sur ${a.places} places`));
}

function actionsAppareil(a) {
  return [["📂 Ouvrir", () => aller(a.id)],
    ["✎ Renommer…", async () => {
      const nom = await demanderTexte("Renommer l'appareil", "Le nom sert d'adresse : les étiquettes déjà imprimées garderont l'ancien.", a.nom, "Renommer");
      if (nom && nom !== a.nom) agir("modifier_appareil", { appareil: a.id, nom });
    }], "-",
    ["🔧 Noter un entretien…", () => dialogueEntretien({ appareil: a.id })],
    aPorte(a) ? ["🖼 Façade : photo, nom, écran…", () => reglerFacade(a)] : null,
    ["⧉ Dupliquer…", () => dupliquer(a)],
    ["➕ Nouveau à partir de celui-ci…", () => ouvrirNouvelAppareil(a, true)],
    ["📤 Exporter comme gabarit partageable", () => exporterGabarit("appareil", a.id)], "-",
    ["🗑 Supprimer l'appareil…", () => supprimerAppareil(a), { classe: "danger" }]];
}

function carteAppareil(a) {
  const ouvrirFiche = () => { ui.configAppareil = a.id; dessiner(); };
  return h("article", { class: "reglages-carte", "data-fiche-appareil": a.id },
    h("button", { type: "button", class: "reglages-carte-corps", title: "Fiche technique, maintenance et réglages", onclick: ouvrirFiche },
      vignetteReglage("un-appareil", { appareil: a.id }),
      h("span", { class: "reglages-carte-texte" }, h("strong", {}, texteBrut(a.nom)), h("small", {}, ficheCourte(a)),
        remplissageAppareil(a), alerteEntretien(a))),
    h("footer", {}, h("button", { type: "button", onclick: () => editerAppareil(a) }, "✎ Modifier"),
      h("button", { type: "button", onclick: ouvrirFiche }, "Fiche"),
      plusDActions(a.nom, () => actionsAppareil(a))));
}

function configAppareils() {
  const seul = ui.configAppareil && etat.appareils.find((x) => x.id === ui.configAppareil);
  if (seul) return ficheAppareil(seul);
  ui.configAppareil = null;
  const salles = listeSalles().map((s) => [s, etat.appareils.filter((a) => (a.piece || "").trim() === s)]).filter(([, l]) => l.length);
  return pageReglage("Appareils", "Ouvrez une fiche pour la maintenance, la consigne de panne ou la photo. Le crayon change les étages, les racks et les tiroirs.",
    h("button", { class: "principal", onclick: () => ouvrirNouvelAppareil() }, "＋ Nouvel appareil"),
    salles.map(([s, appareils]) => [salles.length > 1 ? h("h3", { class: "reglages-intertitre" }, texteBrut(nomSalle(s))) : null,
      h("div", { class: "reglages-grille" }, appareils.map(carteAppareil))]),
    etat.appareils.length ? null : h("p", { class: "reglages-vide" }, "Aucun appareil pour l'instant."));
}

function ficheAppareil(a) {
  const envoyer = (v) => agir("modifier_appareil", { appareil: a.id, ...v });
  const texte = (nom, libelle, attributs = {}) => champ(libelle, h("input", { name: nom, value: a[nom] || "", ...attributs }));
  const herite = [["", "Suivre le réglage de l'inventaire"]];
  return h("section", { class: "reglages-page", "data-fiche-appareil": a.id },
    h("button", { type: "button", class: "reglages-retour", onclick: () => { ui.configAppareil = null; dessiner(); } }, "← Tous les appareils"),
    h("div", { class: "reglages-entete" },
      h("div", {}, h("h2", {}, texteBrut(a.nom)), h("p", { class: "aide" }, ficheCourte(a)),
        h("p", { class: "aide" }, "Chaque champ s'enregistre dès que vous en sortez."), alerteEntretien(a)),
      h("div", { class: "reglages-actions" }, h("button", { onclick: () => aller(a.id) }, "📂 Ouvrir"),
        h("button", { class: "principal", onclick: () => editerAppareil(a) }, "✎ Modifier la structure"),
        plusDActions(a.nom, () => actionsAppareil(a).slice(1)))),
    h("div", { class: "reglages-fiche" },
      h("div", { class: "bloc reglages-portrait" }, vignetteReglage("un-appareil", { appareil: a.id }, 256), remplissageAppareil(a),
        lienFournisseur(`appareil:${a.id}`, a.nom), panneauPhotoAppareil(a)),
      h("div", { class: "reglages-colonne" },
        h("section", { class: "bloc" }, h("h3", {}, "Emplacement"),
          formulaireAuto(`appareil:${a.id}:lieu`, envoyer, h("div", { class: "colonnes" },
            texte("piece", "Salle", { list: "liste-salles", placeholder: "ex. Salle 204" }),
            champ("Température", h("input", { name: "temperature", list: "liste-temperatures", value: afficherTemperature(a.temperature) || "" }))),
          listesCommunes())),
        sectionEntretien(a, formulaireAuto(`appareil:${a.id}:maintenance`, envoyer, h("div", { class: "colonnes" },
          texte("prochaine_maintenance", "Prochaine visite de maintenance", { type: "date" }), texte("contrat_maintenance", "Contrat de maintenance")))),
        h("section", { class: "bloc" }, h("h3", {}, "En cas de panne"),
          formulaireAuto(`appareil:${a.id}:panne`, envoyer, h("div", { class: "colonnes" },
            texte("contact_alarme", "Contact en cas d'alarme"), texte("emplacement_cle", "Emplacement de la clé")),
          champ("Consigne en cas de panne", h("textarea", { name: "consigne_panne", rows: 3 }, texteBrut(a.consigne_panne || "")))),
          h("div", { class: "actions" }, h("button", { type: "button", onclick: () => imprimerConsigne(etat.appareils.find((x) => x.id === a.id) || a) }, "🖨 Affiche pour la porte"))),
        h("section", { class: "bloc" }, h("h3", {}, "Fiche technique"),
          formulaireAuto(`appareil:${a.id}:technique`, envoyer, h("div", { class: "colonnes" },
            texte("marque", "Marque"), texte("modele", "Modèle"), texte("numero_serie", "N° de série"), texte("numero_inventaire", "N° d'inventaire"),
            texte("date_achat", "Date d'achat", { type: "date" })))),
        detailsMemorise(`appareil:${a.id}:infos`, h("summary", {}, "Positions et tags des boîtes de cet appareil"),
          formulaireAuto(`appareil:${a.id}:infos`, envoyer, h("div", { class: "colonnes" },
            champ("Tags de l'appareil et du rack", selection("heriter_tags", [["oui", "Repris par la boîte"], ["non", "Ignorés"]], a.heriter_tags === false ? "non" : "oui")),
            champ("Numérotation des places", selection("notation_positions",
              [...herite, ["alphanumerique", "A1, A2…"], ["numerique", "1, 2, 3…"]], a.notation_positions || "")),
            champ("Sens de remplissage", selection("ordre_remplissage",
              [...herite, ["ligne", "Par ligne"], ["colonne", "Par colonne"], ["serpentin", "En serpentin"]], a.ordre_remplissage || "")),
            champ("Lettre I", selection("sauter_i", [...herite, ["non", "Utilisée"], ["oui", "Sautée"]],
              a.sauter_i === null || a.sauter_i === undefined ? "" : a.sauter_i ? "oui" : "non"))),
          a.genre === "personnalise" ? champ(a.description.hierarchie_libre
            ? "Libellés des niveaux (séparés par ›)" : "Libellés des niveaux (4 segments, séparés par ›)",
          h("input", { name: "libelles_niveaux", required: !a.description.hierarchie_libre,
            value: (a.description.libelles_niveaux || libellesPersonnalisesDefaut()).join(" › ") })) : null)))));
}

// --- Tags et catégories ---------------------------------------------------------------------------

const estPersonne = (categorie) => ["personne", "person"].includes((categorie || "").toLowerCase());

function dialogueTag() {
  const c = cfg(), couleurs = c.palettes?.[0]?.couleurs || [];
  dialogueReglage("Nouveau tag", "Créer le tag", (v) => agir("ajouter_tag", v),
    champ("Nom", h("input", { name: "nom", required: true, maxlength: 60, autocomplete: "off", placeholder: "ex. Alice Martin" })),
    h("div", { class: "colonnes" },
      champ("Catégorie", h("select", { name: "categorie" }, c.categories.map((x) => h("option", { value: x.nom }, terme(x.nom))))),
      champ("Couleur", h("input", { type: "color", name: "couleur", value: (couleurs[c.tags.length % (couleurs.length || 1)]?.code || "#4a9bef").toLowerCase() }))),
    champ("Synonymes", h("input", { name: "synonymes", placeholder: "ex. Alice M" })));
}

function dialogueCategorie() {
  dialogueReglage("Nouvelle catégorie", "Ajouter la catégorie",
    (v) => agir("ajouter_categorie", { ...v, un_seul: v.un_seul === "on", obligatoire: v.obligatoire === "on" }),
    h("div", { class: "colonnes" },
      champ("Nom", h("input", { name: "nom", required: true, placeholder: "ex. Cohorte" })),
      champ("Icône", h("input", { name: "icone", placeholder: "🐭", maxlength: 4 }))),
    h("label", { class: "coche" }, h("input", { type: "checkbox", name: "un_seul" }), " Un seul par objet"),
    h("label", { class: "coche" }, h("input", { type: "checkbox", name: "obligatoire" }), " Obligatoire sur les boîtes"));
}

function dialogueFusionTag(t) {
  const autres = cfg().tags.filter((x) => x.etat === "actif" && x.nom !== t.nom);
  if (!autres.length) return message("Il n'y a pas d'autre tag actif.", true);
  dialogueReglage("Fusionner deux tags", "Fusionner", (v) => agir("fusionner_tags", { garder: v.garder, absorber: t.nom }),
    h("p", {}, h("strong", {}, texteBrut(t.nom)), " ", h("span", { class: "aide" }, "est remplacé partout par le tag choisi, et devient un de ses synonymes.")),
    champ("Tag à garder", h("select", { name: "garder" }, autres.map((x) => h("option", { value: x.nom }, texteBrut(x.nom))))));
}

function ligneTag(t, categories) {
  const envoyer = (v) => agir("modifier_tag", { tag: t.nom, ...v });
  const saisie = (cle, attributs) => h("input", { value: t[cle] || "", class: "reglages-saisie", autocomplete: "off", onchange: (e) => {
    const v = e.target.value.trim();
    if (v === (t[cle] || "") || (cle === "nom" && !v)) { e.target.value = t[cle] || ""; return; }
    envoyer({ [cle]: v });
  }, ...attributs });
  const archive = t.etat === "archive";
  return h("li", { class: "reglages-ligne tag" + (archive ? " archive" : "") },
    h("input", { type: "color", class: "reglages-couleur", value: /^#[0-9a-f]{6}$/i.test(t.couleur) ? t.couleur : "#d6d6d6",
      "aria-label": `Couleur de ${t.nom}`, onchange: (e) => envoyer({ couleur: e.target.value }) }),
    saisie("nom", { "aria-label": `Nom du tag ${t.nom}` }),
    saisie("synonymes", { "aria-label": `Synonymes de ${t.nom}`, placeholder: "＋ synonymes" }),
    h("small", { class: "reglages-compte" }, `${t.objets} objet(s)`),
    plusDActions(t.nom, () => [
      estPersonne(t.categorie) ? ["👤 Voir ce qui est à cette personne", () => ouvrirPersonne(t.nom)] : null,
      ["🔀 Fusionner avec un autre tag…", () => dialogueFusionTag(t)],
      [archive ? "↩ Réactiver" : "📥 Archiver", () => envoyer({ etat: archive ? "actif" : "archive" })],
      "# Catégorie",
      ...categories.map((x) => [[iconeCategorie(x), terme(x.nom)], () => { if (x.nom !== t.categorie) envoyer({ categorie: x.nom }); }, { actif: x.nom === t.categorie }]),
    ]));
}

function configTags() {
  const c = cfg(), actifs = c.tags.filter((t) => t.etat !== "archive"), archives = c.tags.filter((t) => t.etat === "archive");
  // Une catégorie tapée dans Excel mais jamais déclarée garde sa place dans la page.
  const inconnues = [...new Set(actifs.map((t) => t.categorie))].filter((n) => !c.categories.some((x) => x.nom === n)).map((nom) => ({ nom }));
  return pageReglage("Tags", "Une étiquette de couleur à poser sur les boîtes et les tubes : une personne, un projet, une équipe. Renommer un tag le change partout, Excel compris.",
    [h("button", { onclick: dialogueCategorie }, "Nouvelle catégorie…"), h("button", { class: "principal", onclick: dialogueTag }, "＋ Nouveau tag")],
    c.sans_personne.length ? detailsMemorise("config:sans-personne",
      h("summary", { class: "reglages-alerte" }, `${c.sans_personne.length} boîte(s) sans propriétaire`),
      h("ul", { class: "reglages-boites" }, c.sans_personne.slice(0, 50).map((b) => h("li", {},
        h("button", { onclick: () => { ui.config = null; ouvrirBoite(b.id); } }, h("span", { class: "adresse" }, texteBrut(b.adresse)), " ", texteBrut(b.contenu)))))) : null,
    [...c.categories, ...inconnues].map((x) => {
      const tags = actifs.filter((t) => t.categorie === x.nom);
      return h("section", { class: "bloc reglages-liste" },
        h("h3", {}, iconeCategorie(x), terme(x.nom), x.un_seul ? etiquetteReglage("un seul par objet") : null,
          x.obligatoire ? etiquetteReglage("obligatoire sur les boîtes") : null,
          x.description ? h("span", { class: "aide" }, texteBrut(termeFourni(x.description))) : null),
        tags.length ? h("ul", {}, tags.map((t) => ligneTag(t, c.categories))) : h("p", { class: "aide" }, "Aucun tag dans cette catégorie."));
    }),
    archives.length ? detailsMemorise("config:tags-archives", h("summary", {}, `Tags archivés : ${archives.length}`),
      h("p", { class: "aide" }, "Un tag archivé (ex. une personne partie) reste sur les objets mais n'est plus proposé."),
      h("section", { class: "bloc reglages-liste" }, h("ul", {}, archives.map((t) => ligneTag(t, c.categories))))) : null);
}

// --- Types d'échantillons ---------------------------------------------------------------------------

function dialogueChamp(ty) {
  const choix = champ("Choix (séparés par des virgules)", h("input", { name: "choix", placeholder: "A, B, C" }));
  const adapter = (genre) => { choix.hidden = !["liste", "multi"].includes(genre); };
  adapter("texte");
  dialogueReglage("Nouveau champ", "Ajouter le champ", (v) => agir("ajouter_champ", { type: ty.nom, ...v }),
    h("p", { class: "aide" }, terme(ty.nom)),
    champ("Nom", h("input", { name: "libelle", required: true, placeholder: "ex. Date de sacrifice" })),
    h("div", { class: "colonnes" },
      champ("Genre", selection("genre", GENRES_CHAMP, "texte", { onchange: (e) => adapter(e.target.value) })),
      champ("Unité", h("input", { name: "unite", placeholder: "µL" }))),
    choix);
}

function configTypes() {
  return pageReglage("Types d'échantillons", "Chaque type a ses champs, proposés dans la fiche des tubes de ce type. Masquer un champ ne perd aucune valeur.",
    [h("button", { onclick: dialogueTypesPrets }, "🧪 Types tout prêts…"),
      h("button", { class: "principal", onclick: () => dialogueReglage("Nouveau type d'échantillon", "Ajouter le type", (v) => agir("ajouter_type", v),
        champ("Nom", h("input", { name: "nom", required: true, placeholder: "ex. Organoïde" }))) }, "＋ Nouveau type")],
    h("div", { class: "reglages-accordeon" }, cfg().types.map((ty) => {
      const visibles = ty.champs.filter((c) => c.visible);
      const d = detailsMemorise(`type:${ty.nom}`,
        h("summary", {}, h("strong", {}, terme(ty.nom)),
          h("span", { class: "reglages-extrait" }, texteBrut(visibles.slice(0, 5).map((c) => termeFourni(c.libelle)).join(" · "))),
          h("small", {}, texteBrut([`${visibles.length} champ(s)`, nombreTubesType(ty)].filter(Boolean).map(traduire).join(" · "))), menuType(ty)),
        ty.champs.length ? h("ul", { class: "reglages-champs" }, ty.champs.map((c) => h("li", { class: c.visible ? null : "archive" },
          interrupteur(`${traduire("Afficher")} ${termeFourni(c.libelle)}`, c.visible, (visible) => agir("modifier_champ", { type: ty.nom, cle: c.cle, visible })),
          h("span", {}, terme(c.libelle), c.unite ? h("small", {}, texteBrut(` (${c.unite})`)) : null),
          h("small", {}, GENRES_CHAMP.find(([k]) => k === c.genre)?.[1] || c.genre,
            c.choix ? texteBrut(` : ${c.choix.split(",").map((x) => termeFourni(x.trim())).join(", ")}`) : null))))
          : h("p", { class: "aide" }, "Aucun champ : nom et notes seulement."),
        h("div", { class: "reglages-pied" }, h("button", { type: "button", onclick: () => dialogueChamp(ty) }, "＋ Ajouter un champ"),
          formulaireAuto(`type:${ty.nom}:seuil`, (v) => agir("modifier_seuil_cycles", { type: ty.nom, seuil_cycles: v.seuil_cycles }),
            champ("Alerter après combien de décongélations", h("input", { name: "seuil_cycles", type: "number", min: 0, step: 1, value: ty.seuil_cycles ?? "", placeholder: "Jamais" }))),
          h("label", {}, "Durée de garde", champDuree(ty))));
      d.classList.add("bloc");
      return d;
    })));
}

function configModeles() {
  return pageReglage("Modèles de colonnes", "Un modèle choisit les colonnes du tableur et leur ordre. Il se partage avec toute l'équipe.",
    [h("button", { onclick: () => ouvrirBibliothequeVariables() }, "Bibliothèque de variables"),
      h("button", { class: "principal", onclick: () => ouvrirModelesTubes({}, true) }, "＋ Nouveau modèle")],
    h("div", { class: "modeles-grille" }, modelesDeColonnes().map((m, i) => carteModeleColonnes(m, i, (x) => ouvrirModelesTubes(x, true)))),
    modelesDeColonnes().length ? null : h("p", { class: "reglages-vide" }, "Aucun modèle pour l'instant."));
}

// --- Glossaire de synonymes -----------------------------------------------------------------------

function dialogueGlossaire(g = null) {
  dialogueReglage(g ? "Modifier le groupe" : "Nouveau groupe de synonymes", g ? "Enregistrer" : "Ajouter au glossaire",
    (v) => g ? agir("modifier_glossaire", { id: g.id, groupe: v.groupe, termes: v.termes }) : agir("ajouter_glossaire", v),
    champ("Termes équivalents (=)", h("input", { name: "termes", required: true, value: g?.termes || "", placeholder: "kanamycine = kana = KanR = Kan" })),
    champ("Nom du groupe", h("input", { name: "groupe", required: Boolean(g), value: g?.groupe || "", placeholder: "ex. Antibiotique kanamycine" })));
}

function configGlossaire() {
  const groupes = cfg().glossaire || [];
  return pageReglage("Glossaire", "Des mots équivalents pour la recherche : en taper un trouve aussi les autres.",
    h("button", { class: "principal", onclick: () => dialogueGlossaire() }, "＋ Nouveau groupe"),
    h("section", { class: "bloc reglages-liste" }, h("ul", {}, groupes.map((g) => h("li", { class: "reglages-ligne glossaire" + (g.actif ? "" : " archive") },
      interrupteur(`${traduire("Groupe actif dans les recherches")} : ${g.groupe}`, g.actif, (actif) => agir("modifier_glossaire", { id: g.id, actif })),
      h("div", {}, h("strong", {}, texteBrut(g.groupe)), g.fourni ? etiquetteReglage("fourni") : null,
        h("p", { class: "reglages-termes" }, g.termes.split(/[=,;]/).map((t) => t.trim()).filter(Boolean).map((t) => h("span", {}, texteBrut(t))))),
      g.fourni ? null : plusDActions(g.groupe, () => [["✎ Modifier…", () => dialogueGlossaire(g)],
        ["🗑 Supprimer…", async () => {
          if (await confirmer("Supprimer ce groupe du glossaire ?", [g.groupe, g.termes], "Supprimer")) await agir("retirer_glossaire", { id: g.id });
        }, { classe: "danger" }]]))))));
}

// --- Gabarits ----------------------------------------------------------------------------------------

function configGabarits() {
  const rubriques = [["boites", "Boîtes", gabaritsBoites], ["racks", "Racks", gabaritsRacks], ["tubes", "Tubes", gabaritsTubes]];
  const [cle, , contenu] = rubriques.find(([k]) => k === ui.configGabarits) || rubriques[0];
  return pageReglage("Gabarits", "Les formats proposés à la création d'une boîte ou d'un rack. Ce qui est déjà en place garde le sien.",
    [h("label", { class: "bouton-fichier", title: "Un fichier exporté par un autre labo : appareils vides, racks et boîtes" }, "Importer…",
      h("input", { type: "file", accept: ".json,application/json", onchange: (e) => {
        const fichier = e.target.files[0]; e.target.value = ""; chargerBibliothequeGabarits(fichier);
      } })),
    cle === "racks" ? h("button", { class: "principal", onclick: dialogueRack }, "＋ Nouveau format de rack")
      : cle === "boites" ? h("button", { class: "principal", onclick: () => ouvrirGabaritBoite() }, "＋ Nouveau format de boîte") : null],
    apercuImportGabarits(),
    h("div", { class: "menu-segments reglages-segments", role: "group", "aria-label": "Gabarits" }, rubriques.map(([k, nom]) =>
      h("button", { type: "button", "aria-pressed": String(k === cle), onclick: () => { ui.configGabarits = k; dessiner(); } }, nom))),
    contenu());
}

function apercuImportGabarits() {
  if (!echangeGabarits) return null;
  const r = echangeGabarits.apercu.resultat;
  return h("section", { class: "bloc reglages-import" }, h("h3", {}, texteBrut(echangeGabarits.nom)),
    h("p", {}, `${r.crees} ajout(s), ${r.reutilises} gabarit(s) déjà présent(s).`),
    h("ul", { class: "liste" }, r.modeles.map((m) => {
      const type = { appareil: "Appareil", rack: "Rack", boite: "Boîte" }[m.type] || m.type;
      const action = { cree: "Ajouté", reutilise: "Déjà présent" }[m.action] || m.action;
      return h("li", {}, traduire(type), " · ", texteBrut(m.nom), " — ", traduire(action),
        m.nom_source ? [" · ", traduire("renommé depuis"), " ", texteBrut(m.nom_source)] : null,
        m.dependance ? [" · ", traduire("dépendance")] : null);
    })),
    h("div", { class: "actions" },
      h("button", { class: "principal", disabled: echangeGabarits.enCours, onclick: confirmerBibliothequeGabarits },
        echangeGabarits.enCours ? "Importation…" : "Confirmer l'import des gabarits"),
      h("button", { disabled: echangeGabarits.enCours, onclick: () => { echangeGabarits = null; dessiner(); } }, "Annuler l'import")));
}

function gabaritsRacks() {
  const dimensions = (g) => (g.largeur || g.hauteur || g.profondeur) ? [g.largeur, g.hauteur, g.profondeur].map((v) => v || "—").join("\u00a0×\u00a0") + "\u00a0cm" : "";
  return GENRES_RACKS.map(([genre, nom, detail, vignette]) => {
    const formats = cfg().gabarits_racks.filter((g) => (g.genre || "tiroirs") === genre);
    if (!formats.length) return null;
    return h("section", { class: "bloc reglages-famille" }, vignetteReglage(vignette),
      h("div", {}, h("h3", {}, nom, h("span", { class: "aide" }, detail)),
        h("ul", {}, formats.map((g) => h("li", { class: "reglages-ligne" }, h("strong", {}, terme(g.nom)),
          h("small", {}, texteBrut([nomGabaritRack(g).replaceAll(" ", "\u00a0"), dimensions(g)].filter(Boolean).join(" · "))),
          lienFournisseur(`rack:${g.id}`, terme(g.nom)),
          plusDActions(g.nom, () => [["📤 Exporter pour un autre labo", () => exporterGabarit("rack", g.id)]]))))));
  });
}

function dialogueRack() {
  const nombre = (nom, libelle, attributs = {}) => champ(libelle, h("input", { name: nom, type: "number", step: "any", min: 0, ...attributs }));
  dialogueReglage("Nouveau format de rack", "Ajouter le gabarit", (v) => agir("ajouter_gabarit_rack", v),
    h("div", { class: "colonnes" },
      champ("Nom", h("input", { name: "nom", placeholder: "ex. 6 × 4 maison" })),
      champ("Type de rack", h("select", { name: "genre" }, GENRES_RACKS.map(([k, lib]) => h("option", { value: k }, lib)))),
      nombre("tiroirs", "Niveaux", { min: 1, max: 40, step: 1, required: true, value: 4 }),
      nombre("places", "Boîtes par niveau", { min: 1, max: 40, step: 1, required: true, value: 4 }),
      nombre("largeur", "Largeur (cm)"), nombre("hauteur", "Hauteur (cm)"), nombre("profondeur", "Profondeur (cm)"), champLienFournisseur()));
}

function gabaritsBoites() {
  const formats = cfg().gabarits_boites, reste = new Set(formats);
  const prendre = (garder) => formats.filter((g) => reste.has(g) && garder(g) && reste.delete(g));
  const familles = [["Formats de l'équipe", prendre((g) => g.equipe)],
    ...FAMILLES_BOITES.map(([, nom, , ids]) => [nom, prendre((g) => ids.includes(g.id))]), ["Autres formats", prendre(() => true)]];
  return familles.filter(([, l]) => l.length).map(([nom, l]) => [h("h3", { class: "reglages-intertitre" }, nom),
    h("div", { class: "reglages-grille petite" }, l.map(carteFormatBoite))]);
}

function carteFormatBoite(g) {
  const copier = () => ouvrirGabaritBoite({ ...g, id: "", noms: ["Copie " + (g.noms?.[0] || g.nom), "Copy " + (g.noms?.[1] || g.nom)] });
  return h("article", { class: "reglages-format" }, pictogrammeGabarit(g),
    h("div", {}, h("strong", {}, terme(g.nom)),
      h("small", {}, texteBrut([g.capacite ? `${g.capacite} ${traduire("positions")}` : traduire("sans positions"),
        g.boites ? `${g.boites} ${traduire("boîte(s) en service")}` : null].filter(Boolean).join(" · "))),
      g.types?.length ? h("small", {}, texteBrut(g.types.map(termeFourni).join(", "))) : null,
      lienFournisseur(`boite:${g.id}`, terme(g.nom))),
    plusDActions(g.nom, () => [
      g.boites ? null : ["✎ Modifier…", () => ouvrirGabaritBoite(g)],
      ["⧉ Copier pour personnaliser…", copier],
      ["📤 Exporter pour un autre labo", () => exporterGabarit("boite", g.id)],
      g.equipe ? "-" : null,
      g.equipe ? ["🗑 Supprimer…", async () => {
        if (await confirmer("Supprimer ce format des gabarits de l'équipe ?", [g.nom, "Les boîtes existantes conserveront leur format."], "Supprimer"))
          await agir("supprimer_gabarit_boite", { gabarit: g.id });
      }, { classe: "danger" }] : null]));
}

function gabaritsTubes() {
  return h("section", { class: "bloc reglages-liste" }, h("ul", {}, (cfg().types_tubes_catalogue || []).map((t) =>
    h("li", { class: "reglages-ligne" }, h("strong", {}, terme(t.nom)), lienFournisseur(`tube:${t.id}`, terme(t.nom))))));
}

/** Créer un format de boîte, ou modifier un format qu'aucune boîte n'utilise encore. */
function ouvrirGabaritBoite(g = { id: "", noms: ["", ""], genre: "grille", lignes: 9, colonnes: 9, capacite: null, hauteur: "", types_codes: ["TT01"] }) {
  const noms = g.noms || [g.nom || "", g.nom || ""];
  const types = cfg().types_tubes_catalogue || [];
  const grille = (g.genre || "grille") === "grille";
  const apercu = h("div", { class: "apercu-gabarit" });
  const nombre = (nom, libelle, attributs) => h("input", { "aria-label": libelle, name: nom, type: "number", ...attributs });
  const f = dialogueReglage(g.id ? "Modifier le format de boîte" : "Nouveau format de boîte", "Enregistrer le format", (v, form) => {
    const donnees = { ...v, types: [...form.querySelectorAll('input[name="types"]:checked')].map((x) => x.value) };
    if (donnees.genre === "grille") delete donnees.capacite;
    if (!donnees.id) delete donnees.id;
    return agir(g.id ? "modifier_gabarit_boite" : "ajouter_gabarit_boite", donnees);
  },
  h("input", { type: "hidden", name: "id", value: g.id || "" }), h("input", { type: "hidden", name: "genre", value: g.genre || "grille" }),
  grille ? h("div", { class: "reglages-format-tete" }, apercu,
    molette("Lignes", nombre("lignes", "Lignes", { min: 1, max: 26, value: g.lignes ?? "" })),
    molette("Colonnes", nombre("colonnes", "Colonnes", { min: 1, max: 26, value: g.colonnes ?? "" }))) : null,
  h("div", { class: "colonnes" },
    champ("Nom français", h("input", { name: "nom_fr", value: noms[0] || "", required: true })),
    champ("Nom anglais", h("input", { name: "nom_en", value: noms[1] || "", placeholder: noms[0] || "" })),
    grille ? null : champ("Capacité (60 au plus)", nombre("capacite", "Capacité (60 au plus)", { min: 1, max: 1600, value: g.capacite ?? "" })),
    champ("Hauteur (cm)", nombre("hauteur", "Hauteur (cm)", { min: 0.1, step: "any", value: g.hauteur ?? "" })),
    champLienFournisseur(g.id ? `boite:${g.id}` : null)),
  champGroupe("Types de tubes acceptés", h("div", { class: "parametrage-types-choix" }, types.map((t) => h("label", {},
    h("input", { type: "checkbox", name: "types", value: t.id, checked: (g.types_codes || []).includes(t.id) || null }), h("span", {}, terme(t.nom)))))));
  const montrer = () => { const v = new FormData(f); if (grille) apercu.replaceChildren(grilleApercuParametrage(v.get("lignes"), v.get("colonnes"), v.getAll("types"))); };
  f.addEventListener("input", montrer);
  montrer();
}

// --- Palettes et positions --------------------------------------------------------------------------

function configPalettes() {
  const palettes = cfg().palettes || [];
  return pageReglage("Palettes", "Les couleurs proposées pour les boîtes, les racks, les tags et les bouchons. Elles se personnalisent dans Configuration.xlsx, onglet Palettes.", null,
    palettes.length ? h("div", { class: "reglages-grille" }, palettes.map((p) => h("article", { class: "reglages-palette" },
      h("div", { class: "reglages-nuancier" }, p.couleurs.map((c) => h("i", { style: `background:${c.code}`, title: texteBrut(`${termeFourni(c.nom)} ${c.code}`) }))),
      h("footer", {}, h("strong", {}, terme(p.nom)),
        h("button", { type: "button", title: "Un aperçu montre d'abord ce qui changera", onclick: () => appliquerPaletteExistante(p.nom) }, "Appliquer partout…")))))
      : h("p", { class: "reglages-vide" }, "Aucune palette visuelle n'est définie."));
}

/** Une boîte 9 × 9 telle que ces réglages la numérotent ; la teinte suit l'ordre de remplissage. */
function apercuPositions({ notation, ordre, sauter_i }) {
  const n = 9, lettres = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].filter((x) => !(sauter_i === "oui" && x === "I"));
  return h("div", { class: "reglages-positions", role: "img", "aria-label": "Aperçu d'une boîte 9 × 9" }, Array.from({ length: n * n }, (_, i) => {
    const l = Math.floor(i / n), c = i % n;
    const rang = ordre === "colonne" ? c * n + l : ordre === "serpentin" && l % 2 ? l * n + n - 1 - c : i;
    return h("span", { style: `--rang:${(rang / (n * n - 1)).toFixed(3)}` }, texteBrut(notation === "numerique" ? String(rang + 1) : lettres[l] + (c + 1)));
  }));
}

function configPositions() {
  const r = cfg().reglages_positions || { notation: "alphanumerique", ordre: "ligne", sauter_i: false };
  const valeurs = (form) => Object.fromEntries(new FormData(form));
  const apercu = h("div", {}, apercuPositions({ ...r, sauter_i: r.sauter_i ? "oui" : "non" }));
  const f = formulaireAuto("positions", (v) => agir("modifier_regles_positions", { portee: "inventaire", ...v }),
    champGroupe("Numérotation des places", segments("notation", r.notation, [["alphanumerique", "A1, A2…"], ["numerique", "1, 2, 3…"]])),
    champGroupe("Sens de remplissage", segments("ordre", r.ordre, [["ligne", "Par ligne"], ["colonne", "Par colonne"], ["serpentin", "En serpentin"]])),
    champGroupe("Lettre I", segments("sauter_i", r.sauter_i ? "oui" : "non", [["non", "Utilisée"], ["oui", "Sautée"]])),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: async () => {
      if (await confirmer("Appliquer à toutes les boîtes ?", ["Ces valeurs remplaceront les réglages particuliers de chaque boîte existante."], "Appliquer partout"))
        await agir("modifier_regles_positions", { portee: "toutes_boites", ...valeurs(f) });
    } }, "Appliquer à toutes les boîtes existantes…")));
  f.addEventListener("change", () => apercu.replaceChildren(apercuPositions(valeurs(f))));
  return pageReglage("Positions", "Comment les places d'une boîte sont numérotées et dans quel ordre elles se remplissent. Aucun tube n'est déplacé.", null,
    h("section", { class: "bloc reglages-positions-page" }, f, h("figure", {}, apercu,
      h("figcaption", { class: "aide" }, "La couleur s'éclaircit dans l'ordre de remplissage."))));
}
