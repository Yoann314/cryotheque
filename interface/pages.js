"use strict";
/* Les pages ouvertes depuis l'accueil ou le menu : vue d'ensemble, historique, salle d'attente, emprunts, statistiques.
 * Même mise en page que la Configuration (reglages.js) : un titre, une phrase, les gestes à droite, des cartes.
 * Partage les outils d'app.js (h, $, etat, ui, agir, appel, confirmer, champ, formulaire…).
 */

// --- Pièces communes ----------------------------------------------------------------------------

const enPage = (classe, titre, aide, actions, ...contenu) =>
  h("div", { class: `page ${classe}` }, pageReglage(titre, aide, actions, ...contenu));

function montrerPage(page) {
  $("vue").className = "";
  $("vue").replaceChildren(page);
}

const enNombre = (n) => new Intl.NumberFormat(document.documentElement.lang || "fr").format(n);

/** Une carte : titre à gauche, geste ou précision à droite, puis le contenu. */
const cartePage = (titre, suite, ...contenu) => h("section", { class: "bloc page-carte" },
  h("h3", {}, h("span", {}, titre), suite ? h("span", { class: "page-carte-suite" }, suite) : null), contenu);

/** Un grand chiffre et son nom ; avec un geste, c'est un bouton. */
const chiffre = (n, nom, geste = null, options = {}) => h(geste ? "button" : "div",
  { class: `page-chiffre ${options.classe || ""}`.trim(), type: geste ? "button" : null, onclick: geste, title: options.titre || null },
  h("b", {}, texteBrut(typeof n === "number" ? enNombre(n) : n)),
  h("span", {}, typeof n === "number" ? texteBrut(accorder(`${n} ${traduire(nom)}`).replace(/^\S+ /, "")) : nom));

/** Des onglets en pastilles : [[valeur, libellé, nombre]]. */
const pastilles = (titre, choix, valeur, choisirValeur) => h("div", { class: "page-pastilles", role: "group", "aria-label": titre },
  choix.map(([v, nom, n]) => h("button", { type: "button", "aria-pressed": String(v === valeur), onclick: () => choisirValeur(v) },
    nom, n === undefined ? null : h("small", {}, texteBrut(enNombre(n))))));

const jauge = (part, libelle = null) => h("span", { class: "reglages-jauge", role: "img", "aria-label": libelle || texteBrut(`${part} %`) },
  h("i", { class: part >= 90 ? "plein" : null, style: `width:${Math.min(100, Math.max(0, part))}%` }));

const vide = (texte, ...suite) => h("div", { class: "reglages-vide" }, h("p", {}, texte), suite);

/** « 14:32 », « hier », « jeudi 24 décembre » : la date telle qu'on la dit. */
const heureCourte = (date) => window.formaterDateLocale(date, { hour: langueCryo === "en" ? "numeric" : "2-digit", minute: "2-digit" });
function jourParle(date) {
  const d = new Date(date), minuit = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const ecart = Math.round((minuit(new Date()) - minuit(d)) / 86400000);
  return ecart === 0 ? traduire("Aujourd'hui") : ecart === 1 ? traduire("Hier")
    : window.formaterDateLocale(d, { weekday: "long", day: "numeric", month: "long", ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: "numeric" }) });
}

// --- Chronologie : chaque enregistrement en quelques faits ------------------------------------------

const GESTES = { ajout: ["➕", "Ajout"], suppression: ["🗑", "Suppression"], corbeille: ["🗑", "Mise à la corbeille"],
  restauration: ["↩", "Sorti de la corbeille"], pret: ["🤝", "Prêt"], retour: ["↩", "Retour de prêt"], sortie: ["📤", "Sortie"],
  elimination: ["🗑", "Éliminé"], epuisement: ["⌛", "Épuisé"], perte: ["⚠", "Perdu"],
  rentree: ["📥", "Remise en place"], deplacement: ["✥", "Déplacement"], modification: ["✎", "Modification"],
  attente: ["⌛", "Salle d'attente"], reglage: ["⚙", "Réglages"], controle: ["📋", "Contrôle"], entretien: ["🔧", "Entretien"] };
/** Vu depuis le passé : ce qui a été créé depuis disparaît, ce qui a été supprimé réapparaît. */
const RETOURS = { ajout: "Réapparaît", suppression: "Disparaît (créé depuis)", restauration: "Réapparaît" };
const SUJETS = { boite: "boîte(s)", tube: "tube(s)", petit: "petit(s) tube(s)", objet: "objet(s)", appareil: "appareil(s)", etage: "étage(s)",
  rack: "rack(s)", tiroir: "tiroir(s)", contenant: "contenant(s)", tag: "tag(s)", reglage: "réglage(s)", demande: "demande(s)",
  verification: "point(s) à vérifier" };
const ORIGINES = { Excel: "dans Excel", commande: "par commande", IA: "par une IA", import: "par un import", migration: "à l'installation", catalogue: "par une mise à jour", MCP: "par une IA", annulation: "par une annulation", "rétablissement": "par une annulation" };
const CHAMPS_JOURNAL = { adresse: "Emplacement", contenu: "Nom", nom: "Nom", tags: "Tags", couleur: "Couleur", gabarit: "Format", notes: "Notes",
  remarques: "Notes", statut: "État", etat: "État", type: "Type d'échantillon", type_tube: "Type de tube", bouchon: "Bouchon",
  congele: "Congelé le", quantite: "Quantité", cycles: "Décongélations", precieux: "Précieux", risque: "Risque biologique", issu_de: "Issu de",
  provenance: "Provenance", lien: "Lien", champs: "Variables", date_entree: "Date d'entrée", heriter_tags: "Tags repris de l'appareil",
  groupes_positions: "Groupes de positions", "Photo du couvercle": "Photo du couvercle", verifiee_le: "Vérifiée le", verifiee_par: "Vérifiée par", reglages: "Réglages", constat: "Constat",
  stock_min: "Alerte de stock", garder_jusqu_au: "À garder jusqu'au", garde_mois: "Durée de garde", code: "Code-barres", "création": "Création", "nouveau tube": "Nouveau tube", retrait: "Retrait",
  "retrait tube": "Retrait", "tag créé": "Nouveau tag", "entretien noté": "Noté", "entretien retiré": "Retiré du carnet", rythmes_entretien: "Rythmes", mesure: "Mesure", par: "Fait par", termine_le: "Réparé le", "emprunt créé": "Nouvel emprunt", "emprunt retiré": "Emprunt retiré",
  "objet posé créé": "Nouvel objet", "objet posé retiré": "Objet retiré" };
const nomChamp = (c) => {
  const [avant, apres] = c.split(" : ");
  return CHAMPS_JOURNAL[c] ? traduire(CHAMPS_JOURNAL[c]) : apres && CHAMPS_JOURNAL[apres] ? traduire(CHAMPS_JOURNAL[apres])
    : apres ? apres.replaceAll("_", " ") : avant.replaceAll("_", " ");
};
const valeurJournal = (v) => (!v ? "∅" : /^\w+=\d+[jsma](; |$)/.test(v) ? rythmesParles(v) : motHistorique(v));

/** « 9 tubes », ou le nom de la chose s'il n'y en a qu'une. */
const sujetDuFait = (f) => (f.nombre === 1 && !["reglage", "demande", "verification"].includes(f.sujet) ? texteBrut(f.objets[0].nom)
  : `${f.nombre} ${traduire(SUJETS[f.sujet] || "objet(s)")}`);

/** La suite de la ligne : quels tubes, d'où, vers où. */
function precisionDuFait(f) {
  const noms = f.nombre > 1 && f.sujet !== "reglage" ? f.objets.slice(0, 3).map((o) => o.nom).join(", ") + (f.nombre > 3 ? "…" : "") : "";
  if (f.geste === "deplacement") {
    const trajets = f.objets.map((o) => o.changements.find(([c]) => c === "adresse")).filter(Boolean);
    const lieu = (a) => (f.sujet === "tube" && f.nombre > 1 ? a.split(":")[0] : a);
    const de = [...new Set(trajets.map((t) => lieu(t[1])))].filter(Boolean), vers = [...new Set(trajets.map((t) => lieu(t[2])))].filter(Boolean);
    const trajet = !vers.length ? "" : vers.length > 1 ? "" : de.length === 1 && de[0] !== vers[0] ? `${de[0]} → ${vers[0]}` : vers[0];
    return [noms, trajet].filter(Boolean).join(" · ");
  }
  if (f.geste === "entretien") {     // l'appareil est déjà nommé : reste à dire ce qui a été fait
    const [c, a, b] = f.objets[0]?.changements[0] || [];
    return c ? (/ (noté|retiré)$/.test(c) ? valeurJournal(b || a) : `${nomChamp(c)} ${valeurJournal(b)}`) : "";
  }
  const lieux = [...new Set(f.objets.map((o) => (f.nombre > 1 ? o.adresse.split(":")[0] : o.adresse)).filter(Boolean))];
  return [noms, lieux.length === 1 ? lieux[0] : ""].filter(Boolean).join(" · ");
}

const pictoGeste = (geste) => h("i", { class: `geste geste-${geste}`, "aria-hidden": "true" }, iconeInterface((GESTES[geste] || GESTES.modification)[0]));

/** Ouvre la boîte ou le tube d'une ligne, s'il existe encore. */
function ouvrirObjetJournal(id) {
  const ident = id.split(" · ")[0], t = etat.tubes[ident], b = etat.boites[ident];
  if (t && t.statut !== "corbeille") return () => { fermerPages(); ouvrirBoite(t.boite, t.id); };
  if (b) return () => { fermerPages(); ouvrirBoite(b.id); };
  if (etat.objets_poses?.[ident]) return () => { fermerPages(); aller(etat.objets_poses[ident].appareil); ouvrirObjetPose(ident); };
  if (etat.appareils.some((a) => a.id === ident)) return () => aller(ident);
  return null;
}

function detailDuFait(f) {
  return h("ul", { class: "chrono-objets" }, f.objets.map((o) => {
    const ouvrir = ouvrirObjetJournal(o.id);
    const nom = f.sujet === "reglage" ? "" : o.nom;
    return h("li", {}, nom ? ouvrir ? h("button", { type: "button", class: "lien", onclick: ouvrir }, texteBrut(nom)) : h("b", {}, texteBrut(nom)) : null,
      o.adresse && !["deplacement", "entretien"].includes(f.geste) ? h("small", { class: "adresse" }, texteBrut(o.adresse)) : null,
      o.changements.map(([c, a, b]) => h("span", { class: "chrono-champ" }, h("em", {}, texteBrut(nomChamp(c))), " ",
        a ? h("s", {}, texteBrut(valeurJournal(a))) : null, a ? " → " : null, h("b", {}, texteBrut(valeurJournal(b))))),
      o.autres ? h("small", {}, `… et ${o.autres} autre(s).`) : null);
  }), f.nombre > f.objets.length ? h("li", {}, h("small", {}, `… et ${f.nombre - f.objets.length} autre(s).`)) : null);
}

/** Une entrée courte (accueil, fiche d'une boîte) : un seul rang par enregistrement. */
const entreeCourte = (e, geste = null) => {
  const f = e.faits[0];
  if (!f) return null;
  return h("li", {}, h(geste ? "button" : "div", { type: geste ? "button" : null, onclick: geste, class: "chrono-courte" }, pictoGeste(f.geste),
    h("span", {}, h("strong", {}, sujetDuFait(f)), h("small", {}, (GESTES[f.geste] || GESTES.modification)[1],
      texteBrut(` · ${e.auteur} · ${jourParle(e.date)} ${heureCourte(e.date)}`)))));
};

function entreeHistorique(e) {
  const origine = ORIGINES[e.origine] || (String(e.origine).startsWith("import") ? "par un import" : null);
  return h("details", { class: "chrono-entree" },
    h("summary", {},
      h("time", {}, texteBrut(heureCourte(e.date))),
      h("div", { class: "chrono-faits" }, e.faits.length ? e.faits.slice(0, 5).map((f) => h("div", { class: "chrono-fait" }, pictoGeste(f.geste),
        h("p", {}, h("small", { class: `chrono-geste geste-${f.geste}` }, (GESTES[f.geste] || GESTES.modification)[1]), h("strong", {}, sujetDuFait(f)),
          h("span", { class: "chrono-precision" }, texteBrut(precisionDuFait(f)))))) : h("p", {}, h("strong", {}, "Classeurs réenregistrés")),
        e.faits.length > 5 ? h("small", {}, `… et ${e.faits.length - 5} autre(s).`) : null),
      h("span", { class: "chrono-qui" }, h("b", {}, texteBrut(e.auteur)), origine ? h("small", {}, origine) : null),
      e.sauvegarde ? plusDActions(`${jourParle(e.date)} ${heureCourte(e.date)}`, () => [
        ["↶ Voir l'inventaire juste avant", () => ouvrirEtatPasse(e.sauvegarde)],
        ["🕘 Revenir juste avant…", () => restaurerTout(e.sauvegarde), { classe: "danger" }]]) : h("span", {})),
    e.faits.map((f) => h("section", {}, e.faits.length > 1 ? h("h4", {}, (GESTES[f.geste] || GESTES.modification)[1], " · ", sujetDuFait(f)) : null, detailDuFait(f))));
}

// --- Historique -------------------------------------------------------------------------------------

/** `objet` = {id, nom} : l'histoire d'une seule boîte ou d'un seul tube. */
async function ouvrirHistorique(objet = null, genre = "") {
  fermerFiche();
  fermerPages();
  ui.historique = { entrees: [], total: 0, auteurs: [], q: "", auteur: "", genre, objet, chargement: true, passe: null };
  dessiner();
  $("vue").scrollTop = 0;
  await chargerHistorique();
}

async function chargerHistorique(suite = false) {
  const hst = ui.historique;
  if (!hst) return;
  const demande = hst.demande = (hst.demande || 0) + 1;
  hst.chargement = true;
  try {
    const r = await appel("/api/calcul", { calcul: "activite", parametres: { debut: suite ? hst.entrees.length : 0, limite: 40,
      q: hst.q, auteur: hst.auteur, genre: hst.genre, objet: hst.objet?.id || "" } });
    if (ui.historique !== hst || demande !== hst.demande) return;
    Object.assign(hst, { entrees: suite ? [...hst.entrees, ...r.entrees] : r.entrees, total: r.total, auteurs: r.auteurs, erreur: "" });
  } catch (e) { hst.erreur = e.message; }
  hst.chargement = false;
  if (ui.historique === hst && !hst.passe) dessiner();
}

const PERIODES = [["", "Tout"], ["ajouts", "Ajouts"], ["deplacements", "Déplacements"], ["sorties", "Sorties et prêts"], ["corbeille", "Corbeille et éliminations"],
  ["modifications", "Modifications"], ["controles", "Contrôles et entretien"]];

function dessinerHistorique() {
  const hst = ui.historique;
  if (hst.passe) return montrerPage(pageEtatPasse(hst.passe));
  const relancer = (v) => { Object.assign(hst, v); chargerHistorique(); dessiner(); };
  const ancien = document.activeElement?.id === "recherche-historique" ? document.activeElement.selectionStart : null;
  const recherche = h("input", { type: "search", id: "recherche-historique", value: hst.q, placeholder: "Boîte, tube, emplacement…", "aria-label": "Chercher dans l'historique",
    oninput: (e) => { clearTimeout(hst.minuteur); const q = e.target.value; hst.minuteur = setTimeout(() => relancer({ q }), 300); } });
  const jours = new Map();
  for (const e of hst.entrees) {
    const j = jourParle(e.date);
    if (!jours.has(j)) jours.set(j, []);
    jours.get(j).push(e);
  }
  montrerPage(enPage("historique", hst.objet ? texteBrut(`${traduire("Historique")} · ${hst.objet.nom}`) : "Historique",
    "Tout ce qui a changé, du plus récent au plus ancien. Ouvrez une ligne pour voir le détail ; le menu ⋯ ramène l'inventaire juste avant.",
    [hst.objet ? h("button", { type: "button", onclick: () => relancer({ objet: null }) }, "Tout l'historique") : null, recherche,
      hst.auteurs.length > 1 ? h("select", { "aria-label": "Par qui", onchange: (e) => relancer({ auteur: e.target.value }) },
        h("option", { value: "" }, "Tout le monde"), hst.auteurs.map((a) => h("option", { value: a, selected: a === hst.auteur || null }, texteBrut(a)))) : null],
    pastilles("Filtrer", PERIODES, hst.genre, (genre) => relancer({ genre })),
    hst.erreur ? h("p", { class: "alerte-urgence" }, hst.erreur) : null,
    [...jours].map(([jour, entrees]) => h("section", { class: "chrono-jour" }, h("h3", { class: "reglages-intertitre" }, texteBrut(jour)),
      h("div", { class: "bloc chrono" }, entrees.map(entreeHistorique)))),
    !hst.entrees.length && !hst.erreur ? vide(hst.chargement ? "Lecture du journal…" : hst.q || hst.auteur || hst.genre ? "Rien ne correspond à ces filtres." : "Aucune modification enregistrée pour l'instant.") : null,
    hst.total > hst.entrees.length ? h("div", { class: "page-suite" },
      h("button", { type: "button", disabled: hst.chargement || null, onclick: () => chargerHistorique(true) }, "Afficher la suite"),
      h("small", {}, texteBrut(`${enNombre(hst.entrees.length)} / ${enNombre(hst.total)}`))) : null));
  if (ancien !== null) { const r = $("recherche-historique"); r?.focus({ preventScroll: true }); r?.setSelectionRange(ancien, ancien); }
}

// --- L'inventaire tel qu'il était -------------------------------------------------------------------

async function lireEtatPasse(sauvegarde, q = "", debut = 0) {
  return appel("/api/calcul", { calcul: "historique_apercu", parametres: { sauvegarde, q, debut, limite: 50 } });
}

async function ouvrirEtatPasse(sauvegarde) {
  const hst = ui.historique;
  hst.passe = { sauvegarde, q: "", detail: null };
  dessiner();
  $("vue").scrollTop = 0;
  try {
    const detail = await lireEtatPasse(sauvegarde);
    if (ui.historique !== hst || !hst.passe) return;
    Object.assign(hst.passe, { detail, elements: detail.elements });
    dessiner();
  } catch (e) { hst.passe = null; message(e.message, true); dessiner(); }
}

async function restaurerTout(sauvegarde) {
  try {
    const { empreinte } = ui.historique?.passe?.detail || await lireEtatPasse(sauvegarde);
    const r = await agir("restaurer_historique", { sauvegarde, empreinte, tout: true });
    if (r?.applique && ui.historique) { ui.historique.passe = null; await chargerHistorique(); }
  } catch (e) { message(e.message, true); }
}

function pageEtatPasse(p) {
  const d = p.detail, retour = () => { ui.historique.passe = null; dessiner(); };
  const boutonRetour = h("button", { type: "button", class: "reglages-retour", onclick: retour }, "← Tout l'historique");
  if (!d) return h("div", { class: "page" }, boutonRetour, vide("Lecture de la sauvegarde…"));
  const quand = d.date.replace(" ", "T");
  const chercherObjet = async (q, debut = 0) => {
    try {
      const r = await lireEtatPasse(p.sauvegarde, q, debut);
      if (ui.historique?.passe !== p || (debut === 0 && p.q !== q)) return;
      p.detail = { ...r, faits: d.faits };
      p.elements = debut ? [...p.elements, ...r.elements] : r.elements;
      zone.replaceChildren(...liste());
    } catch (e) { message(e.message, true); }
  };
  const liste = () => [p.elements.length ? h("ul", { class: "page-lignes" }, p.elements.map((x) => h("li", {},
    h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(x.nom)), h("small", {}, x.type_objet === "boite" ? "Boîte" : "Tube", texteBrut(` · ${x.adresse || traduire("sans adresse")}`))),
    h("button", { type: "button", onclick: () => agir("restaurer_historique", { sauvegarde: p.sauvegarde, empreinte: d.empreinte, objet: x.id, type_objet: x.type_objet }) }, "Récupérer")))) : vide("Rien ne correspond à ces filtres."),
    p.detail.total_elements > p.elements.length ? h("div", { class: "page-suite" }, h("button", { type: "button", onclick: () => chercherObjet(p.q, p.elements.length) }, "Afficher la suite"),
      h("small", {}, texteBrut(`${enNombre(p.elements.length)} / ${enNombre(p.detail.total_elements)}`))) : null].filter(Boolean);
  const zone = h("div", {}, liste());
  return h("div", { class: "page historique" }, boutonRetour, pageReglage(
    texteBrut(`${jourParle(quand)}, ${heureCourte(quand)}`), "L'inventaire tel qu'il était à ce moment. Rien n'est changé tant que vous ne demandez pas d'y revenir.",
    h("button", { type: "button", class: "principal", disabled: !d.changements || null, onclick: () => restaurerTout(p.sauvegarde) }, "↶ Revenir à cet état…"),
    h("div", { class: "page-chiffres" }, chiffre(d.appareils, "appareil(s)"), chiffre(d.boites, "boîte(s)"), chiffre(d.tubes, "tube(s)"),
      chiffre(d.changements, "différence(s) avec aujourd'hui")),
    d.faits.length ? cartePage("Ce qui changerait en y revenant", null, d.faits.map((f) => h("details", { class: "chrono-entree" }, h("summary", {},
      h("div", { class: "chrono-fait" }, pictoGeste(f.geste), h("p", {}, h("small", { class: "chrono-geste" }, RETOURS[f.geste] || (GESTES[f.geste] || GESTES.modification)[1]), h("strong", {}, sujetDuFait(f)),
        h("span", { class: "chrono-precision" }, texteBrut(precisionDuFait(f)))))), detailDuFait(f)))) : null,
    cartePage("Récupérer une seule boîte ou un seul tube",
      h("input", { type: "search", placeholder: "Nom ou emplacement…", "aria-label": "Chercher dans cet état", oninput: (e) => {
        p.q = e.target.value.trim(); clearTimeout(p.minuteur); p.minuteur = setTimeout(() => chercherObjet(p.q), 300); } }),
      h("p", { class: "aide" }, "Une boîte récupérée retrouve sa fiche et sa place ; ses tubes gardent leur état d'aujourd'hui."), zone)));
}

// --- Emprunts ----------------------------------------------------------------------------------------

function ouvrirEmprunts() {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { emprunts: true, appareil: null });
  dessiner();
}

/** Prêt d'une ou plusieurs choses à la fois ; sans objet, on commence par la chercher. */
function dialoguePret(objets = [], nom = "") {
  const choisis = new Map(objets.map((id) => [id, nom]));
  const dernier = etat.emprunts.map((e) => e.emprunteur).filter(Boolean);
  const chercherUn = !objets.length;
  const retenus = h("div", { class: "page-tags pret-choisis" }), reponses = h("ul", { class: "pret-reponses" });
  const montrer = () => retenus.replaceChildren(...[...choisis].map(([id, n]) => h("button", { type: "button", class: "puce", title: "Retirer",
    onclick: () => { choisis.delete(id); montrer(); } }, texteBrut(`${n} ✕`))));
  let minuteur, generation = 0;
  const saisie = h("input", { type: "search", placeholder: "Nom de la boîte ou du tube…", autocomplete: "off", oninput: (e) => {
    clearTimeout(minuteur);
    const q = e.target.value.trim(), g = ++generation;
    if (q.length < 2) return reponses.replaceChildren();
    minuteur = setTimeout(async () => {
      const r = await appel(`/api/recherche?q=${encodeURIComponent(q)}`).catch(() => null);
      if (!r || g !== generation) return;
      const libres = [...r.boites.map((b) => etat.boites[b.id]).filter((b) => b && !b.empruntee), ...r.tubes.map((t) => etat.tubes[t.id]).filter((t) => t?.statut === "present")]
        .filter((x) => !choisis.has(x.id)).slice(0, 6);
      reponses.replaceChildren(...(libres.length ? libres.map((x) => h("li", {}, h("button", { type: "button", onclick: () => {
        choisis.set(x.id, x.contenu || x.nom); saisie.value = ""; reponses.replaceChildren(); montrer(); saisie.focus(); } },
      h("strong", {}, texteBrut(x.contenu || x.nom)), h("small", {}, texteBrut(x.adresse))))) : [h("li", {}, h("small", {}, "Rien ne correspond."))]));
    }, 250);
  }, onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); reponses.querySelector("button")?.click(); } } });
  montrer();
  dialogueReglage(objets.length === 1 ? texteBrut(`${traduire("Prêter")} « ${nom} »`) : objets.length ? `Prêter ${objets.length} élément(s)` : "Nouveau prêt", "Enregistrer le prêt", (v) => {
    if (!choisis.size) return message("Choisissez d'abord ce qui est prêté.", true);
    return agir("emprunter", { objets: [...choisis.keys()], emprunteur: v.emprunteur, retour_prevu: v.retour_prevu, remarques: v.remarques });
  }, chercherUn ? h("div", {}, champ("Quoi", saisie), reponses, retenus) : null,
  champ("À qui", h("input", { name: "emprunteur", required: true, list: "liste-emprunteurs", autocomplete: "off" })),
  h("datalist", { id: "liste-emprunteurs" }, [...new Set([...dernier, ...personnesActives().map((t) => t.nom)])].map((x) => h("option", { value: x }))),
  champJour("Retour prévu", "retour_prevu", "", [["1 semaine", 7], ["1 mois", 30]], { min: dansJours(0) }),
  champ("Motif", h("input", { name: "remarques", placeholder: "Facultatif" })));
}

function dessinerEmprunts() {
  const actifs = etat.emprunts.filter((e) => e.actif).sort((a, b) => Number(b.retard) - Number(a.retard)
    || String(a.retour_prevu || "9999-12-31").localeCompare(String(b.retour_prevu || "9999-12-31")));
  const rendus = etat.emprunts.filter((e) => !e.actif).sort((a, b) => String(b.rendu_le).localeCompare(String(a.rendu_le))).slice(0, 30);
  const carte = (e) => {
    const b = etat.boites[e.objet], t = etat.tubes[e.objet];
    const ouvrir = b ? () => ouvrirBoite(b.id) : t ? () => ouvrirBoite(t.boite, t.id) : null;
    return h("li", {}, h("span", { class: "page-avatar", "aria-hidden": "true" }, texteBrut((e.emprunteur || "?").trim().slice(0, 1).toUpperCase())),
      h("span", { class: "page-ligne-texte" },
        h("strong", {}, ouvrir ? h("button", { type: "button", class: "lien", onclick: ouvrir }, texteBrut(e.nom)) : texteBrut(e.nom)),
        h("small", {}, texteBrut([e.emprunteur, e.adresse_origine || e.adresse].filter(Boolean).join(" · ")))),
      e.actif ? h("span", { class: "reglages-badge" + (e.retard ? " alerte" : "") }, e.retour_prevu
        ? `${traduire(e.retard ? "En retard depuis le" : "Retour prévu le")} ${window.formaterDateLocale(e.retour_prevu)}` : "Sans date de retour")
        : h("small", {}, texteBrut(`${traduire("Rendu le")} ${window.formaterDateLocale(e.rendu_le)}`)),
      e.actif ? h("button", { type: "button", class: "principal", onclick: () => agir("rendre_emprunt", { emprunt: e.id }) }, "↩ Rendu") : null);
  };
  montrerPage(enPage("emprunts", "Emprunts", "Ce qui est sorti chez quelqu'un, et quand cela doit revenir.",
    [actifs.length > 1 ? h("button", { type: "button", onclick: async () => {
      if (await confirmer("Tout est revenu ?", [`${actifs.length} emprunt(s) à clore. Chaque chose retrouve sa place d'origine.`], "Tout est rendu")) agir("rendre_emprunt", { emprunts: actifs.map((e) => e.id) });
    } }, "↩ Tout est rendu…") : null, h("button", { type: "button", class: "principal", onclick: () => dialoguePret() }, "＋ Nouveau prêt")],
    actifs.length ? h("div", { class: "page-chiffres" }, chiffre(actifs.length, "emprunt(s) en cours"),
      chiffre(actifs.filter((e) => e.retard).length, "en retard", null, { classe: actifs.some((e) => e.retard) ? "alerte" : "" })) : null,
    actifs.length ? h("section", { class: "bloc page-carte" }, h("ul", { class: "page-lignes" }, actifs.map(carte))) : vide("Tout est à sa place : aucun emprunt en cours."),
    rendus.length ? detailsMemorise("emprunts:rendus", h("summary", {}, `Rendus récemment : ${rendus.length}`), h("ul", { class: "page-lignes" }, rendus.map(carte))) : null));
}

// --- Salle d'attente ---------------------------------------------------------------------------------

function ouvrirSalleAttente() {
  fermerFiche();
  fermerPages();
  ui.salleAttente = true;
  dessiner();
}

function commencerAttente(item, formulaireAjout = false) {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { deplacement: { type: formulaireAjout ? "attente_form" : "attente", ligne: item.ligne, id: item.id,
    contenu: item.objet, tags: item.valeur || "" }, appareil: null, en3d: false });
  dessiner();
  message("Choisissez un appareil, puis une place libre dans son plan.");
}

async function importerAttente(fichier) {
  if (!fichier) return;
  if (fichier.size > 5_000_000) return message("Le fichier dépasse 5 Mo.", true);
  try {
    const lu = await appel("/api/calcul", { calcul: "lire_import_attente", parametres: { nom: fichier.name, contenu: await fichierEnBase64(fichier) } });
    if (await confirmer("Ajouter les éléments importés ?", [`${lu.elements.length} boîte(s) à mettre en attente.`], "Importer"))
      await agir("ajouter_attente", { elements: lu.elements, origine: `import ${fichier.name}` });
  } catch (erreur) { message(erreur.message, true); }
}

function dessinerSalleAttente() {
  const items = etat.salle_attente || [];
  const ligne = (item) => h("li", {}, h("span", { class: "page-picto", "aria-hidden": "true" }, iconeInterface("📦")),
    h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(item.objet)),
      h("small", {}, texteBrut([item.date && window.formaterDateLocale(item.date), item.demandeur, item.commentaire].filter(Boolean).join(" · "))),
      item.valeur ? h("span", { class: "page-tags" }, item.valeur.split(/[,;]/).map((x) => x.trim()).filter(Boolean).map((x) => puce(x))) : null),
    h("button", { type: "button", class: "principal", onclick: () => commencerAttente(item) }, "Choisir sa place"),
    plusDActions(item.objet, () => [["✎ Compléter sa fiche puis la ranger", () => commencerAttente(item, true)],
      ["🗑 Retirer de la liste", async () => {
        if (await confirmer("Retirer cet élément de la salle d'attente ?", [texteBrut(item.objet)], "Retirer")) agir("retirer_attente", { ligne: item.ligne, id: item.id });
      }, { classe: "danger" }]]));
  const ajout = formulaire(async (v) => {
    const elements = v.contenus.split(/\r?\n/).map((contenu) => contenu.trim()).filter(Boolean).map((contenu) => ({ contenu, tags: v.tags, origine: "interface" }));
    if (!elements.length) return message("Saisissez au moins un contenu, un par ligne.", true);
    await agir("ajouter_attente", { elements, origine: "interface" });
  },
  champ("Boîtes à ranger (une par ligne)", h("textarea", { name: "contenus", rows: 4, required: true, placeholder: "Cerveaux cohorte 12\nSérums janvier" })),
  champBloc("Tags communs", selecteurPuces("tags", "", optionsTags(), { placeholder: "Choisir ou créer un tag…" })),
  h("div", { class: "actions" }, h("button", { class: "principal" }, "Mettre en attente"),
    h("label", { class: "bouton-fichier" }, "Importer CSV / Excel…", h("input", { type: "file", accept: ".csv,.xlsx,.xlsm",
      onchange: (e) => { importerAttente(e.target.files[0]); e.target.value = ""; } }))));
  montrerPage(enPage("attente", "Salle d'attente",
    "Les boîtes annoncées mais pas encore rangées : notez-les ici, chacun choisira leur place quand elles arriveront au congélateur.", null,
    h("div", { class: "page-colonnes" },
      items.length ? h("section", { class: "bloc page-carte" }, h("ul", { class: "page-lignes" }, items.map(ligne))) : vide("Rien n'attend d'être rangé."),
      cartePage("Annoncer des boîtes", null, ajout))));
}

// --- Statistiques ------------------------------------------------------------------------------------

async function ouvrirStatistiques() {
  try {
    const statistiques = await appel("/api/calcul", { calcul: "statistiques", parametres: {} });
    fermerFiche();
    fermerPages();
    Object.assign(ui, { statistiques, appareil: null });
    dessiner();
  } catch (e) { message(e.message, true); }
}

/** Barres mensuelles : ce qui entre au-dessus de la ligne, ce qui sort dessous. */
function barresMensuelles(mois) {
  const sommet = Math.max(1, ...mois.map((x) => Math.max(x.creations, x.retraits)));
  return h("div", { class: "stat-mois", role: "img", "aria-label": texteBrut(`${traduire("Évolution mensuelle")} : ${mois.map((x) => `${x.mois} +${x.creations} −${x.retraits}`).join(", ")}`) },
    mois.map((x) => h("div", { title: texteBrut(`${x.mois} : +${x.creations} / −${x.retraits}`) },
      h("span", { class: "entrees" }, h("b", {}, texteBrut(x.creations || "")), h("i", { style: `height:${100 * x.creations / sommet}%` })),
      h("span", { class: "sorties" }, h("i", { style: `height:${100 * x.retraits / sommet}%` }), h("b", {}, texteBrut(x.retraits || ""))),
      h("small", {}, texteBrut(window.formaterDateLocale(`${x.mois}-01`, { month: "short" }))))));
}

function dessinerStatistiques() {
  const s = ui.statistiques;
  const somme = (cle) => s.appareils.reduce((n, a) => n + (a[cle] || 0), 0);
  const places = somme("places"), boites = somme("boites"), part = places ? Math.round(100 * boites / places) : 0;
  const barre = (nom, x, precision = null, geste = null) => h("li", {}, geste ? h("button", { type: "button", class: "lien stat-nom", onclick: geste }, texteBrut(nom)) : h("span", { class: "stat-nom" }, texteBrut(nom)),
    jauge(x.remplissage_pct || 0), h("b", {}, texteBrut(x.remplissage_pct === null || x.remplissage_pct === undefined ? "—" : `${Math.round(x.remplissage_pct)} %`)),
    h("small", {}, precision || `${x.boites} boîte(s), ${x.libres} place(s) libre(s)`));
  const parAppareil = (lignes, nom) => {
    const groupes = new Map();
    for (const x of lignes) groupes.set(x.appareil, [...(groupes.get(x.appareil) || []), x]);
    return [...groupes].map(([a, xs]) => h("div", {}, groupes.size > 1 ? h("h4", {}, texteBrut(a)) : null, h("ul", { class: "stat-barres" }, xs.map((x) => barre(nom(x), x)))));
  };
  const tags = [...s.tags].sort((a, b) => b.tubes - a.tubes || b.boites - a.boites), plusGros = Math.max(1, ...tags.map((t) => t.tubes));
  montrerPage(enPage("statistiques", "Statistiques", "Le remplissage réel, à qui appartiennent les boîtes et comment l'inventaire grandit.",
    [h("button", { type: "button", onclick: ouvrirStatistiques }, "Actualiser"), h("button", { type: "button", class: "principal", onclick: () => exporter("stats") }, "📥 Exporter vers Excel")],
    h("div", { class: "page-chiffres" }, chiffre(`${part} %`, "de remplissage"), chiffre(boites, "boîte(s)"), chiffre(Object.values(etat.tubes).filter((t) => ["present", "sorti"].includes(t.statut)).length, "tube(s)"),
      chiffre(places - boites, "place(s) libre(s)")),
    cartePage("Appareils", s.appareils.some((x) => x.boites) ? h("button", { type: "button", class: "lien", onclick: () => ouvrirPlace() }, "Faire de la place") : null, s.appareils.length ? h("ul", { class: "stat-barres" }, s.appareils.map((x) => barre(x.appareil, x,
      !x.libres ? "Plein" : x.mois_avant_plein ? `${x.libres} place(s) libre(s), plein dans ${Math.max(1, Math.round(x.mois_avant_plein))} mois environ` : null,
      () => { const a = etat.appareils.find((y) => y.nom === x.appareil); if (a) aller(a.id); }))) : vide("Aucun appareil pour l'instant.")),
    h("div", { class: "page-colonnes egales" },
      cartePage("Boîtes entrées et sorties", null, barresMensuelles(s.evolution),
        h("p", { class: "aide" }, `${s.evenements_6_mois} création(s) ou retrait(s) de boîte(s) dans les six derniers mois.`)),
      cartePage("Les tags les plus présents", null, tags.some((t) => t.tubes || t.boites) ? h("ul", { class: "stat-barres tags" }, tags.slice(0, 10).map((t) => h("li", {},
        h("button", { type: "button", class: "stat-nom sans-bord", onclick: () => { if (personneDe(t.tag)) return ouvrirPersonne(t.tag); fermerPages(); ui.tags = new Set([t.tag]); dessiner(); } }, puce(t.tag)),
        h("span", { class: "reglages-jauge" }, h("i", { style: `width:${100 * t.tubes / plusGros}%;background:${etat.tags.find((x) => x.nom === t.tag)?.couleur || "var(--accent)"}` })),
        h("small", {}, `${t.boites} boîte(s), ${t.tubes} tube(s)`)))) : vide("Aucun tag dans cet inventaire."))),
    carteACompleter(),
    s.etages.length ? detailsMemorise("stats:etages", h("summary", {}, "Étage par étage"), parAppareil(s.etages, (x) => (/^\d+$/.test(String(x.etage)) ? `${traduire("Étage")} ${x.etage}` : termeFourni(x.etage)))) : null,
    s.racks.length ? detailsMemorise("stats:racks", h("summary", {}, "Rack par rack"), parAppareil(s.racks, (x) => [x.rack, x.nom].filter((v, i, l) => v && l.indexOf(v) === i).join(" · "))) : null,
    s.contenants.length ? detailsMemorise("stats:contenants", h("summary", {}, "Contenant par contenant"), parAppareil(s.contenants, (x) => x.contenant)) : null));
}

/** Ce qui manque dans les fiches, et la liste pour le remplir d'un coup. */
function carteACompleter() {
  const tubes = Object.values(etat.tubes).filter((t) => ["present", "sorti"].includes(t.statut)), boites = Object.values(etat.boites);
  const gens = new Set(personnesActives().map((t) => t.nom)), aQuelquun = (x) => [...x.tags, ...x.tags_herites].some((t) => gens.has(t));
  const manques = [
    ["boîte(s) sans propriétaire", "Boîtes sans propriétaire", { boites: gens.size ? boites.filter((b) => !aQuelquun(b)) : [] }, boites.length],
    ["boîte(s) au contenu non détaillé", "Boîtes au contenu non détaillé", { boites: boites.filter((b) => !b.remplissage) }, boites.length],
    ["tube(s) sans type d'échantillon", "Tubes sans type d'échantillon", { tubes: tubes.filter((t) => !t.type) }, tubes.length],
    ["tube(s) sans date de congélation", "Tubes sans date de congélation", { tubes: tubes.filter((t) => !t.congele) }, tubes.length],
  ].map(([texte, titre, quoi, total]) => ({ texte, titre, quoi, total, n: (quoi.boites || quoi.tubes).length })).filter((m) => m.n);
  if (!manques.length) return null;
  return cartePage("Fiches à compléter", null, h("p", { class: "aide" }, "Ouvrez une liste, cochez les lignes et remplissez-les ensemble."),
    h("ul", { class: "stat-barres larges" }, manques.map((m) => h("li", {}, h("button", { type: "button", class: "lien stat-nom", onclick: () => montrerSelection(m.titre, Object.fromEntries(Object.entries(m.quoi).map(([k, l]) => [k, l.map((x) => x.id)])), ouvrirStatistiques) }, texteBrut(accorder(`${m.n} ${traduire(m.texte)}`))),
      h("span", { class: "reglages-jauge" }, h("i", { style: `width:${100 * (m.total - m.n) / m.total}%` })), h("b", {}, texteBrut(`${Math.floor(100 * (m.total - m.n) / m.total)} %`)), h("small", {}, `${m.total - m.n} ${traduire("sur")} ${m.total}`)))));
}

// --- Stocks à recommander ----------------------------------------------------------------------------

const boitesSuivies = () => Object.values(etat.boites).filter((b) => b.stock_min)
  .map((b) => ({ b, reste: tubesRestants(b), lien: etat.configuration?.liens_fournisseurs?.[`contenu:${b.id}`] || "" }))
  .sort((x, y) => x.reste / x.b.stock_min - y.reste / y.b.stock_min || x.b.contenu.localeCompare(y.b.contenu));
const tubesRestants = (b) => Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut)).length;

function ouvrirStocks() {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { stocks: true, appareil: null });
  dessiner();
}

/** Suivre une boîte de plus : son nom, et le nombre de tubes sous lequel prévenir. */
function dialogueStock() {
  let choisie = null;
  const reponses = h("ul", { class: "pret-reponses" });
  const saisie = h("input", { type: "search", placeholder: "Nom de la boîte…", autocomplete: "off", oninput: () => {
    choisie = null;
    const q = saisie.value.trim().toLowerCase();
    const trouvees = q.length < 2 ? [] : Object.values(etat.boites).filter((b) => !b.stock_min && b.contenu.toLowerCase().includes(q)).slice(0, 6);
    reponses.replaceChildren(...trouvees.map((b) => h("li", {}, h("button", { type: "button", onclick: () => { choisie = b; saisie.value = b.contenu; reponses.replaceChildren(); } },
      h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse))))));
  } });
  dialogueReglage("Suivre le stock d'une boîte", "Suivre", (v) => (choisie ? agir("modifier", { boite: choisie.id, stock_min: v.stock_min }) : message("Choisissez une boîte dans la liste.", true)),
    champ("Boîte", saisie), reponses, champ("Prévenir quand il reste ce nombre de tubes, ou moins", h("input", { name: "stock_min", type: "number", min: 1, max: 9999, value: 3, required: true })));
}

function dessinerStocks() {
  const suivies = boitesSuivies(), bas = suivies.filter((x) => x.reste <= x.b.stock_min), bon = suivies.filter((x) => x.reste > x.b.stock_min);
  const ligne = ({ b, reste, lien }) => h("li", {}, h("i", { class: "controle-teinte", style: b.couleur ? `--teinte:${b.couleur}` : null, "aria-hidden": "true" }),
    h("span", { class: "page-ligne-texte" }, h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirBoite(b.id) }, texteBrut(b.contenu))), h("small", {}, texteBrut(b.adresse))),
    h("span", { class: `reglages-badge${reste <= b.stock_min ? " alerte" : ""}` }, reste ? `Reste ${reste}` : "Épuisé"),
    h("label", { class: "stock-seuil" }, h("span", {}, "Prévenir à"), h("input", { type: "number", min: 0, max: 9999, value: b.stock_min, "aria-label": "Prévenir quand il reste ce nombre de tubes, ou moins",
      onchange: (e) => agir("modifier", { boite: b.id, stock_min: e.target.value || 0 }) })),
    lien && reste <= b.stock_min && /^https?:/i.test(lien) ? h("a", { class: "bouton principal", href: lien, target: "_blank", rel: "noopener noreferrer" }, "Commander", " ↗") : lienFournisseur(`contenu:${b.id}`, b.contenu),
    plusDActions(b.contenu, () => [["✎ Lien du fournisseur", () => reglerLienFournisseur(`contenu:${b.id}`, b.contenu)], ["Ne plus suivre", () => agir("modifier", { boite: b.id, stock_min: 0 })]]));
  const copier = async () => {
    try {
      await navigator.clipboard.writeText(bas.map((x) => [x.b.contenu, `${traduire("reste")} ${x.reste}`, x.lien].filter(Boolean).join("\t")).join("\n"));
      message("Liste copiée : collez-la dans un message ou un tableau.");
    } catch { message("La copie est bloquée par ce navigateur.", true); }
  };
  montrerPage(enPage("page-stocks", "Stocks", "Vous êtes prévenu à l'accueil quand une boîte se vide.",
    [bas.length ? h("button", { type: "button", onclick: copier }, "📋 Copier la liste à commander") : null, h("button", { type: "button", class: "principal", onclick: dialogueStock }, "＋ Suivre une boîte")],
    !suivies.length ? vide("Aucune boîte suivie. Choisissez une boîte d'aliquots ou de réactifs, et le nombre de tubes sous lequel prévenir.") : [
      bas.length ? cartePage("À recommander", null, h("ul", { class: "page-lignes stocks" }, bas.map(ligne))) : etatPage("✓", "bon", "Rien à recommander", "Toutes les boîtes suivies ont assez de tubes."),
      bon.length ? cartePage("En stock suffisant", null, h("ul", { class: "page-lignes stocks" }, bon.map(ligne))) : null]));
}

// --- Vue d'ensemble ----------------------------------------------------------------------------------

/** Ce qui demande un geste : [{cle, icone, titre, grave, ouvrir}]. */
function sujetsASurveiller() {
  const alertes = new Map();
  for (const a of etat.alertes || []) alertes.set(a.etat || a.type, [...(alertes.get(a.etat || a.type) || []), a]);
  const de = (cle) => alertes.get(cle) || [];
  const tubes = (cle, titre) => () => montrerSelection(titre, { tubes: de(cle).map((a) => a.tube) });
  const boites = (cle, titre) => () => montrerSelection(titre, { boites: de(cle).map((a) => a.boite) });
  const retards = etat.emprunts.filter((e) => e.actif && e.retard), enCours = etat.emprunts.filter((e) => e.actif && !e.retard);
  const { pannes, aFaire } = entretiensEnAttente();
  return [
    { n: pannes.length, icone: "⚠", titre: "panne(s) en cours", grave: true, ouvrir: () => ouvrirEntretien() },
    { n: retards.length, icone: "🤝", titre: "emprunt(s) en retard", grave: true, ouvrir: ouvrirEmprunts },
    { n: de("perime").length, icone: "⌛", titre: "tube(s) périmé(s)", grave: true, ouvrir: tubes("perime", "Tubes périmés") },
    { n: de("stock_bas").length, icone: "🛒", titre: "stock(s) à recommander", grave: de("stock_bas").some((a) => !a.reste), ouvrir: ouvrirStocks },
    { n: de("a_eliminer").length, icone: "🗑", titre: "boîte(s) avec des échantillons à éliminer", ouvrir: () => ouvrirGarde() },
    { n: de("bientot").length, icone: "⌛", titre: "tube(s) à utiliser avant 30 jours", ouvrir: tubes("bientot", "Tubes à utiliser avant 30 jours") },
    { n: aFaire.length, icone: "🔧", titre: "entretien(s) à faire", grave: aFaire.some((e) => e.alerte === "en_retard"), ouvrir: () => ouvrirEntretien() },
    { n: de("appareil_plein").length, icone: "🧊", titre: "appareil(s) presque plein(s)", ouvrir: () => ouvrirPlace({ appareil: de("appareil_plein").length === 1 ? de("appareil_plein")[0].appareil : "" }) },
    { n: de("boite_pleine").length, icone: "📦", titre: "boîte(s) presque pleine(s)", ouvrir: boites("boite_pleine", "Boîtes presque pleines") },
    { n: de("sans_proprietaire").length, icone: "👤", titre: "boîte(s) sans propriétaire", ouvrir: boites("sans_proprietaire", "Boîtes sans propriétaire") },
    { n: (etat.salle_attente || []).length, icone: "📥", titre: "boîte(s) à ranger", ouvrir: ouvrirSalleAttente },
    { n: enCours.length, icone: "🤝", titre: "emprunt(s) en cours", ouvrir: ouvrirEmprunts },
  ].filter((x) => x.n);
}

const carteSurveiller = () => {
  const sujets = sujetsASurveiller();
  return cartePage("À surveiller", null, sujets.length ? h("ul", { class: "page-sujets" }, sujets.map((x) => h("li", {},
    h("button", { type: "button", class: x.grave ? "grave" : null, onclick: x.ouvrir }, iconeInterface(x.icone), h("b", {}, texteBrut(enNombre(x.n))),
      h("span", {}, texteBrut(accorder(`${x.n} ${traduire(x.titre)}`).replace(/^\S+ /, ""))), h("i", { "aria-hidden": "true" }, "›"))))) : h("p", { class: "aide" }, "Rien à signaler."));
};

/** Les derniers changements arrivent après la page : le journal se lit à part, une fois par révision. */
const dernieresNouvelles = { revision: null, entrees: null };
function carteActivite() {
  const liste = h("ul", { class: "chrono-courtes", id: "dernieres-nouvelles" });
  const montrer = (ul) => ul?.replaceChildren(...(dernieresNouvelles.entrees?.length ? dernieresNouvelles.entrees.map((e) => entreeCourte(e, () => ouvrirHistorique())).filter(Boolean)
    : [h("li", { class: "aide" }, dernieresNouvelles.entrees ? "Aucune modification enregistrée pour l'instant." : "Lecture du journal…")]));
  montrer(liste);
  if (dernieresNouvelles.revision !== etat.revision) {
    const revision = dernieresNouvelles.revision = etat.revision;
    appel("/api/calcul", { calcul: "activite", parametres: { limite: 6 } }).then((r) => {
      if (dernieresNouvelles.revision !== revision) return;
      dernieresNouvelles.entrees = r.entrees;
      montrer($("dernieres-nouvelles"));   // la page a pu être redessinée entre-temps
    }).catch(() => { dernieresNouvelles.revision = null; });
  }
  return cartePage("Dernières modifications", h("button", { type: "button", class: "lien", onclick: () => ouvrirHistorique() }, "Tout voir"), liste);
}

function carteAccueil(a) {
  const piece = { piece: "appareil", appareil: a.id };
  return h("button", zonePiece(poigneePiece({ type: "button", class: "accueil-appareil", title: "Glisser pour changer l'ordre", onclick: () => aller(a.id) }, piece), piece),
    vignetteReglage("un-appareil", { appareil: a.id }),
    h("span", { class: "reglages-carte-texte" }, h("strong", {}, texteBrut(a.nom)), h("small", {}, ficheCourte(a)), remplissageAppareil(a), alerteEntretien(a)));
}

const menuExports = () => [["📱 PDF à consulter partout", pdfConsultation], ["📊 Classeur Excel (tubes et plans)", () => exporter("xlsx", {})],
  ["📑 Tableau CSV", () => exporter("csv", {})], ["🧪 Registre des risques biologiques", () => exporter("biosafety")],
  ["📦 Archive complète des classeurs", () => exporter("archive")]];

function dessinerEnsemble() {
  const appareils = etat.appareils.filter(dansSalleCourante);
  const salles = listeSalles().map((s) => [s, appareils.filter((a) => (a.piece || "").trim() === s)]).filter(([, l]) => l.length);
  const places = appareils.reduce((n, a) => n + a.places, 0), boites = appareils.reduce((n, a) => n + a.boites, 0), ids = new Set(appareils.map((a) => a.id));
  const tubes = Object.values(etat.tubes).filter((t) => ["present", "sorti"].includes(t.statut) && ids.has(etat.boites[t.boite]?.appareil)).length;
  if (!etat.appareils.length) return montrerPage(h("div", { class: "page" }, h("div", { class: "accueil-vide" },
    h("img", { src: "logo.png", alt: "", width: 96, height: 96 }), h("h2", {}, "Commençons par votre premier congélateur"),
    h("p", { class: "aide" }, "Décrivez-le en quelques gestes : ses étages, ses racks ou ses tiroirs. Vous y rangerez ensuite vos boîtes."),
    h("button", { type: "button", class: "principal", onclick: () => window.ouvrirNouvelAppareil?.() }, "＋ Nouvel appareil"),
    h("button", { type: "button", onclick: () => window.CryoImport?.ouvrir() }, "J'ai déjà une liste dans Excel…"))));
  montrerPage(enPage("accueil", texteBrut(ui.salle === null ? etat.nom : nomSalle(ui.salle)), null,
    [h("button", { type: "button", onclick: ouvrirStatistiques }, "📊 Statistiques"),
      h("button", { type: "button", onclick: () => ouvrirTableur({}) , title: "Modifier comme dans Excel" }, "▦ Tableur"),
      h("button", { type: "button", "aria-haspopup": "menu", onclick: (e) => menuFlottant("Exporter tout l'inventaire", menuExports(), e.currentTarget) }, "📤 Exporter ▾")],
    h("div", { class: "page-chiffres" },
      chiffre(boites, "boîte(s)", () => choisirVue("liste")), chiffre(tubes, "tube(s)", () => montrerSelection("Tous les tubes", { tubes: Object.keys(etat.tubes).filter((id) => ids.has(etat.boites[etat.tubes[id].boite]?.appareil)) })),
      chiffre(places - boites, "place(s) libre(s)"), chiffre(places ? `${Math.round(100 * boites / places)} %` : "—", "de remplissage", ouvrirStatistiques)),
    h("div", { class: "accueil-corps" },
      h("div", { class: "accueil-appareils" }, salles.map(([s, liste]) => [salles.length > 1 ? h("h3", { class: "reglages-intertitre" }, texteBrut(nomSalle(s))) : null,
        h("div", { class: "reglages-grille" }, liste.map(carteAccueil))]),
        appareils.length ? null : vide("Aucun appareil dans cette salle.")),
      h("aside", { class: "accueil-cote" }, carteSurveiller(), carteActivite()))));
}
