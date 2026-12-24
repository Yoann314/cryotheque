"use strict";

const jeton = document.querySelector('meta[name="jeton"]').content;
const $ = (id) => document.getElementById(id);
const afficherTemperature = (temperature) => window.CryoTemperature?.afficher(temperature, langueCryo) ?? String(temperature ?? "");
const CLE_ACTIONS_EN_ATTENTE = "cryotheque-actions-en-attente";
let actionsEnAttente = (() => {
  try {
    const stockees = JSON.parse(localStorage.getItem(CLE_ACTIONS_EN_ATTENTE) || "[]");
    return Array.isArray(stockees) ? stockees.filter((x) => x && x.requete && x.id) : [];
  } catch { return []; }
})();
let envoiEnAttente = false;
function modificationsLocalesEnAttente() {
  try {
    const stockees = JSON.parse(localStorage.getItem(CLE_ACTIONS_EN_ATTENTE) || "[]");
    return envoiEnAttente || actionsEnAttente.length > 0 || !Array.isArray(stockees) || stockees.length > 0;
  } catch { return true; }
}
const themeAffichage = localStorage.getItem("cryotheque-theme") || "sombre";
const tailleTexte = localStorage.getItem("cryotheque-taille-texte") || "1";
function appliquerPreferencesAffichage() {
  // Le thème règle la luminosité ; la palette (palettes.js) ses couleurs.
  document.documentElement.dataset.themeChoisi = themeAffichageActuel;
  window.CryoPalettes?.appliquer();
  document.documentElement.style.setProperty("--echelle-texte", ["1", "1.15", "1.3"].includes(tailleTexteActuelle)
    ? tailleTexteActuelle : "1");
}
/** Jeu de couleurs des tubes. « Okabe-Ito » accompagnait Cryotech avant d'avoir le sien : il lui laisse une seule fois la place. */
function paletteDesTubes() {
  const conseillee = window.CryoPalettes?.actuelle?.()?.bouchons || "Okabe-Ito";
  let choisie = localStorage.getItem("cryotheque-palette");
  if (choisie === "Okabe-Ito" && conseillee === "Cryotech" && !localStorage.getItem("cryotheque-tubes-cryotech"))
    localStorage.setItem("cryotheque-palette", choisie = conseillee);
  localStorage.setItem("cryotheque-tubes-cryotech", "1");
  return choisie || conseillee;
}
let themeAffichageActuel = themeAffichage;
let tailleTexteActuelle = tailleTexte;
appliquerPreferencesAffichage();
if ($("theme-affichage")) $("theme-affichage").value = ["clair", "sombre", "systeme"].includes(themeAffichageActuel)
  ? themeAffichageActuel : "systeme";
if ($("taille-texte")) $("taille-texte").value = ["1", "1.15", "1.3"].includes(tailleTexteActuelle)
  ? tailleTexteActuelle : "1";
const uniteTemperature = localStorage.getItem("cryotheque-temperature-unit") === "F" ? "F" : "C";
if ($("unite-temperature")) $("unite-temperature").value = uniteTemperature;
$("theme-affichage")?.addEventListener("change", (e) => {
  themeAffichageActuel = ["clair", "sombre", "systeme"].includes(e.target.value) ? e.target.value : "systeme";
  localStorage.setItem("cryotheque-theme", themeAffichageActuel);
  appliquerPreferencesAffichage();
  window.CryoPalettes?.changerTheme();
});
function remplirPalettesInterface() {
  if (!$("palette-interface") || !window.CryoPalettes) return;
  // (h() n'est pas encore utilisable ici : ses constantes sont déclarées plus bas.)
  $("palette-interface").replaceChildren(...CryoPalettes.liste.map((p) => {
    const option = document.createElement("option");
    option.value = p.id;
    option.selected = p.id === CryoPalettes.actuelle().id;
    option.textContent = traduire(p.nom) + (p.recommandee ? ` (${traduire("recommandée")})` : "");
    return option;
  }));
}
remplirPalettesInterface();
$("palette-interface")?.addEventListener("change", (e) => window.CryoPalettes?.choisir(e.target.value));
window.addEventListener("cryo-palette", (e) => {
  window.Vue3D?.invalider?.();  // le fond et les accents de la 3D suivent la palette
  if (typeof etat === "undefined" || !etat) return;
  // Le jeu de bouchons conseillé par la palette, s'il existe dans Configuration.xlsx › Palettes.
  const bouchons = e.detail?.bouchons;
  if (bouchons && etat.configuration?.palettes?.some((p) => p.nom === bouchons)) {
    ui.paletteCouleurs = bouchons;
    localStorage.setItem("cryotheque-palette", bouchons);
  }
  dessiner();
});
$("taille-texte")?.addEventListener("change", (e) => {
  tailleTexteActuelle = ["1", "1.15", "1.3"].includes(e.target.value) ? e.target.value : "1";
  localStorage.setItem("cryotheque-taille-texte", tailleTexteActuelle);
  appliquerPreferencesAffichage();
});
$("unite-temperature")?.addEventListener("change", (e) => {
  localStorage.setItem("cryotheque-temperature-unit", e.target.value === "F" ? "F" : "C");
  window.Vue3D?.invalider?.(); // les étiquettes 3D (console du congélateur) suivent aussi l'unité
  if (etat) dessiner();
});
if (document.querySelector('meta[name="partage"]')?.content === "oui") {
  const quitter = document.createElement("button");
  quitter.type = "button";
  quitter.textContent = traduire("Quitter la session");
  quitter.addEventListener("click", () => {
    if (modificationsLocalesEnAttente())
      return message("Résolvez les modifications en attente avant d’effacer les données locales.", true);
    localStorage.clear();
    window.location.assign("/deconnexion");
  });
  (document.querySelector(".menu-contenu") || document.querySelector("header"))?.append(quitter);
}
document.getElementById("effacer-donnees-locales")?.addEventListener("click", async () => {
  if (modificationsLocalesEnAttente())
    return message("Résolvez les modifications en attente avant d’effacer les données locales.", true);
  if (!(await confirmer("Effacer les données locales ?", [
    "Les préférences et la visite de ce navigateur seront réinitialisées. Les classeurs restent inchangés."
  ], "Effacer"))) return;
  localStorage.clear();
  window.location.reload();
});
const MARQUE_TEXTE_BRUT = Symbol("texte issu des données");
const texteBrut = (valeur) => ({ [MARQUE_TEXTE_BRUT]: true, valeur: String(valeur ?? "") });
/** Mot du vocabulaire fourni, traduit ; un mot ajouté par l'équipe s'affiche tel quel. */
const terme = (valeur) => texteBrut(termeFourni(valeur));
const PAGES_A_PART = ["miseajour", "sauvegarde", "labguru", "telephones", "etiquettes"];   // ouvertes depuis le menu, hors des onglets de Configuration

let etat = null;
const photosBoitesCache = new Map();
const photosBoitesEnChargement = new Set();
const photosAppareilsCache = new Map();
const photosAppareilsEnChargement = new Set();
const tagsTubesParEtat = new WeakMap();
let generationRecherche = 0;
const ui = {
  appareil: null,        // ID de l'appareil affiché (null : vue d'ensemble)
  boite: null,           // ID de la boîte ouverte
  tube: null,            // ID du tube ouvert
  position: null,        // position vide choisie dans la boîte
  duplicationBoites: null, // copies en préparation : noms, places et aperçu
  nouvelle: null,        // adresse d'une place libre choisie
  gabaritNouvelle: null, // gabarit présélectionné dans l'assistant d'ajout de boîte
  corbeille: false,
  tags: new Set(),
  tagsExclus: new Set(),
  modeTags: localStorage.getItem("cryotheque-mode-tags") === "ou" ? "ou" : "et",
  tagPersonnel: localStorage.getItem("cryotheque-tag-personnel") || "",
  modePersonnel: false,
  filtres: { appareil: "", temperature: "", categorieTag: "", type: "", souche: "", resistance: "",
    lignee: "", statut: "", precieux: false, lien: false, inclureAnciens: false,
    date: "", dateDebut: "", dateFin: "" },
  filtresOuverts: false,
  panneauFiltres: false, // panneau « Filtres » ouvert par-dessus la vue
  rubriquesOuvertes: new Set(), // rubriques repliables de la fiche que l'utilisateur a ouvertes
  risquesSeulement: false,
  recherche: null,       // résultat de recherche ou null
  deplacement: null,     // {type: "boite" | "tube", id}
  config: null,          // onglet de l'écran Configuration
  rangement: null,       // écran « Ranger des tubes » (liste collée, série, plan de placement)
  excel: null,           // vue Excel : classeur, feuille et cellule choisis
  tableur: null,         // vue tableur : portée, modifications en attente, sélection
  urgence: null,
  emprunts: false,
  statistiques: null,
  historique: null,
  importation: null,
  salleAttente: false,
  attenteForm: null,
  rapportPersonne: null,
  revueAnnuelle: null,
  // Le logiciel s'ouvre toujours en 3D ; la liste et la 2D restent un choix du moment.
  en3d: true,
  liste: false,
  coloration: localStorage.getItem("cryotheque-coloration") || "bouchon",
  paletteCouleurs: paletteDesTubes(),
};

// --- Outils ---------------------------------------------------------------

/** Crée un élément. Les textes passent toujours par textContent. */
// Icônes vectorielles de l'interface : les textes fournis par l'utilisateur
// restent intacts (texteBrut), seuls les pictogrammes des libellés sont dessinés.
const TRACES_ICONES = {
  "➕": "M12 4v16M4 12h16",
  // Tube sorti de sa boîte : le tube soulevé au-dessus de la boîte ouverte, une flèche qui monte.
  "🧺": "M3 13v6.5A1.5 1.5 0 0 0 4.5 21h15a1.5 1.5 0 0 0 1.5-1.5V13M3 13h5m8 0h5M10 8.5v8a2 2 0 0 0 4 0v-8M9 5.5h6v3H9zM19 10V3m-2.2 2.2L19 3l2.2 2.2",
  "🗑": "M4 7h16M9 7V4h6v3m-9 0 1 13h10l1-13M10 10v7m4-7v7",
  "🖨": "M6 9V3h12v6M6 18H4V9h16v9h-2M7 14h10v7H7zm10-2h.1",
  "✏": "m4 20 4-.8L19 8l-3-3L5 16zm10-13 3 3",
  "✎": "m4 20 4-.8L19 8l-3-3L5 16zm10-13 3 3",
  "📊": "M4 20h17M6 17v-5h3v5m3 0V6h3v11m3 0v-8h3v8",
  "🧪": "M9 3h6M10 3v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3M8 15h8",
  "🚨": "M5 18h14M7 18v-6a5 5 0 0 1 10 0v6M12 2v3M4 7l2 2m14-2-2 2",
  "📂": "M3 7h7l2 2h9l-3 10H3zm0 0V5h7l2 2",
  "📷": "M4 7h4l2-2h4l2 2h4v12H4zm8 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
  "📍": "M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.500C5 14.800 12 21 12 21zM12 7a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5",
  "📝": "M4 4h16v11l-5 5H4zM15 20v-5h5M8 9h8M8 13h4",
  "🏷": "M3 4h9l9 9-8 8-10-10zm5 4h.1",
  "🎫": "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM6.500 9H10v3.500H6.500zM6.500 15.500H10M13 9.500h4.500M13 12.500h4.500M13 15.500h2.500",
  "💡": "M9 18h6m-5 3h4M12 3a6 6 0 0 0-3.500 10.900c.6.500 1 1.200 1 2.100h5c0-.9.4-1.600 1-2.100A6 6 0 0 0 12 3z",
  "🗄": "M5 3h14v18H5zM5 10h14M8.500 6v1.500M8.500 13v3",
  "📐": "M4 20 20 4v16zm7-3h6v-6z",
  "🎨": "M12 3a9 9 0 1 0 0 18c1.500 0 2-1 1.500-2.200-.6-1.500.3-2.800 2-2.800H18a3 3 0 0 0 3-3.200C20.700 7 17 3 12 3M7.500 11.500h.1M10 7.500h.1M15 7.800h.1",
  "📏": "M3 7h18v10H3zm4 0v4m4-4v3m4-3v4m4-4v3",
  "📦": "m3 7 9-4 9 4v10l-9 4-9-4zm0 0 9 4 9-4m-9 4v10",
  "📥": "M4 14v6h16v-6M12 3v11m-4-4 4 4 4-4",
  "📤": "M4 14v6h16v-6M12 15V4m-4 4 4-4 4 4",
  "📑": "M6 3h11v14H6zm-3 4v14h11M9 7h5M9 11h5",
  "📁": "M3 6h7l2 2h9v11H3z",
  "📱": "M7 3h10v18H7zm3 15h4",
  "👤": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8m-7 8c0-4 3-6 7-6s7 2 7 6",
  "👥": "M9 12a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7m-6 8c0-4 2-6 6-6s6 2 6 6M16 5a3.5 3.5 0 0 1 0 7m1 2c3 .5 4 2.5 4 6",
  "🧫": "M3 10c0-3 4-5 9-5s9 2 9 5-4 5-9 5-9-2-9-5zm0 0v4c0 3 4 5 9 5s9-2 9-5v-4M9 9h.1m5 2h.1",
  "🧊": "m12 3 8 4v10l-8 4-8-4V7zm-8 4 8 4 8-4m-8 4v10",
  "⏱": "M9 2h6m-3 3a8 8 0 1 0 0 16 8 8 0 0 0 0-16m0 3v4l3 2",
  "❄": "M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 2 3-2M9 20l3-2 3 2",
  "☰": "M4 6h16M4 12h16M4 18h16",
  "⚙": "M12 3v2m0 14v2M3 12h2m14 0h2M5.5 5.5 7 7m10 10 1.5 1.5m0-13L17 7M7 17l-1.5 1.5M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8",
  "🧬": "M6 3c0 8 12 10 12 18M18 3C18 11 6 13 6 21M7 7h10M7 17h10M9 12h6",
  "🧩": "M4 4h6c-1 4 4 4 3 0h7v7c-4-1-4 4 0 3v6h-7c1-4-4-4-3 0H4v-6c4 1 4-4 0-3z",
  "🔀": "M3 6h3c6 0 6 12 12 12h3m-3-3 3 3-3 3M3 18h3c2 0 3-1 4-3m4-6c1-2 2-3 4-3h3m-3-3 3 3-3 3",
  "🤝": "m3 10 4-4 4 1 2-1 8 5-4 7-3-1-2 2-2-1-2 1-5-5zM9 10l3-2 4 3",
  "🚪": "M4 21h16M7 21V4l10-2v19M14 12h.1",
  "🏢": "M4 21V4h16v17M8 8h2m4 0h2M8 12h2m4 0h2m-5 9v-5h3v5",
  "⚠": "M12 3 2 21h20zm0 6v5m0 3v.2",
  "☣": "M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4M12 3a5 5 0 0 0-4 8M3 17a5 5 0 0 0 9 1m9-1a5 5 0 0 0-5-6",
  "✂": "M4 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4m0 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4M6 8l14 11M6 16 20 5",
  // Panneau de boîte (refonte) : déplacer, dupliquer, remettre, épuisé, liste.
  "✥": "M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3",
  "⧉": "M9 9h11v11H9zM5 15H4V4h11v1",
  "←": "M20 12H5m6-6-6 6 6 6",
  "↶": "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
  "↷": "M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3",
  "↩": "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
  "⌛": "M6 3h12M6 21h12M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9s10 4 10 9",
  "≡": "M4 6h16M4 12h16M4 18h10",
};

function iconeInterface(symbole) {
  const trace = TRACES_ICONES[symbole.replace(/\uFE0F/g, "")];
  if (!trace) return null;
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
  for (const [k,v] of Object.entries({ viewBox:"0 0 24 24", class:"icone-interface", fill:"none", stroke:"currentColor",
    "stroke-width":"1.8", "stroke-linecap":"round", "stroke-linejoin":"round", "aria-hidden":"true" })) svg.setAttribute(k,v);
  p.setAttribute("d", trace); svg.append(p); return svg;
}

function h(balise, attributs = {}, ...enfants) {
  const el = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else if (k === "value") el.value = v;
    else {
      const valeur = v?.[MARQUE_TEXTE_BRUT] ? v.valeur
        : ["title", "aria-label", "placeholder", "alt"].includes(k) ? traduire(v) : v;
      el.setAttribute(k, valeur === true ? "" : valeur);
    }
  }
  el.append(...enfants.flat(Infinity).filter((e) => e !== null && e !== undefined && e !== false).flatMap((e) => {
    if (e?.[MARQUE_TEXTE_BRUT]) return [document.createTextNode(e.valeur)];
    if (typeof e === "string") {
      const traduit = traduire(e);
      const symbole = !["option", "textarea"].includes(balise) && e.match(/^([^\s]+)(?=\s|$)/)?.[1];
      const icone = symbole && iconeInterface(symbole);
      if (icone) {
        const reste = traduit.replace(/^([^\s]+)(?=\s|$)/, (mot) => iconeInterface(mot) ? "" : mot);
        return [icone, document.createTextNode(reste)];
      }
      return [document.createTextNode(traduit)];
    }
    return [e];
  }));
  return el;
}

/** Message bref en bas de l'écran ; `action` = [libellé, geste] y ajoute un bouton, et il reste plus longtemps. */
function message(texte, erreur = false, action = null) {
  const m = $("message");
  // Rouvert à chaque fois : le dernier ouvert passe devant une fenêtre de dialogue.
  const montrer = (oui) => { m.hidden = !oui; try { m.togglePopover?.(false); if (oui) m.togglePopover?.(true); } catch { /* navigateur ancien */ } };
  m.textContent = traduire(texte);
  if (action) m.append(h("button", { type: "button", onclick: () => { montrer(false); action[1](); } }, action[0]));
  m.className = erreur ? "erreur" : "";
  montrer(true);
  clearTimeout(message.minuteur);
  message.minuteur = setTimeout(() => montrer(false), action ? 7000 : erreur ? 7000 : 3000);
}

function enregistrerFileEnAttente() {
  try {
    localStorage.setItem(CLE_ACTIONS_EN_ATTENTE, JSON.stringify(actionsEnAttente));
    return true;
  } catch { return false; }
}

function nouveauIdOperationClient() {
  return globalThis.crypto?.randomUUID?.() || `op-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function mettreEnAttente(requete, remplacerId = null) {
  requete.client_operation_id = remplacerId || requete.client_operation_id || nouveauIdOperationClient();
  const action = { id: requete.client_operation_id, requete,
    etat: requete.appliquer ? "attente" : "previsualiser", creeLe: new Date().toISOString() };
  actionsEnAttente = remplacerId
    ? actionsEnAttente.map((x) => x.id === remplacerId ? action : x)
    : [...actionsEnAttente, action];
  action.persiste = enregistrerFileEnAttente();
  if (etat) dessiner(); else dessinerBandeaux();
  const texte = action.requete.appliquer
    ? "La réponse du serveur tarde. La modification est conservée sur cet ordinateur et sera réessayée automatiquement."
    : "La modification est conservée sur cet ordinateur. Au retour du serveur, un aperçu sera préparé pour confirmation.";
  message(action.persiste ? texte
    : "La réponse du serveur tarde. Gardez cet onglet ouvert : la modification est conservée en mémoire, mais le navigateur n'a pas pu la stocker durablement.", !action.persiste);
}

async function rejouerActionEnAttente() {
  const action = actionsEnAttente[0];
  if (!action || envoiEnAttente || !["attente", "erreur", "previsualiser"].includes(action.etat)) return;
  envoiEnAttente = true;
  try {
    if (!action.requete.appliquer) {
      action.apercu = await appel("/api/action", action.requete);
      action.etat = "revue";
      action.message = "Aperçu prêt. Vérifiez les changements proposés avant de les enregistrer.";
      action.persiste = enregistrerFileEnAttente();
      message(action.message);
      return;
    }
    const resultat = await appel("/api/action", action.requete);
    actionsEnAttente = actionsEnAttente.filter((x) => x.id !== action.id);
    enregistrerFileEnAttente();
    if (etat) await charger();
    if (action.requete.action === "restaurer_historique" && ui.historique) await chargerHistorique();
    message(resultat.applique ? "Modification différée enregistrée." : "La demande différée n'a entraîné aucun changement.");
  } catch (e) {
    if (e.code === "SERVEUR_INJOIGNABLE") return;
    if (e.status === 401) action.etat = "connexion";
    else if (["SOURCE_MODIFIEE", "CONFLIT"].includes(e.erreur)) action.etat = "revue";
    else action.etat = "erreur";
    action.message = e.message;
    action.persiste = enregistrerFileEnAttente();
    message(e.status === 401 ? "Reconnectez-vous pour reprendre la modification différée."
      : action.etat === "revue" ? "L'inventaire a changé ; la modification reste en attente et doit être revue."
      : e.message, true);
  } finally {
    envoiEnAttente = false;
    if (etat) dessiner(); else dessinerBandeaux();
  }
}

function telechargerActionEnAttente(action) {
  const fichier = new Blob([JSON.stringify({ requete: action.requete, apercu: action.apercu || null }, null, 2)],
    { type: "application/json" });
  const adresse = URL.createObjectURL(fichier);
  const lien = document.createElement("a");
  lien.href = adresse;
  lien.download = `cryotheque-demande-${action.id}.json`;
  lien.click();
  setTimeout(() => URL.revokeObjectURL(adresse), 1000);
}

async function confirmerActionEnAttente(action) {
  if (!action.apercu) return rejouerActionEnAttente();
  const resultat = await agir(action.requete.action, action.requete.parametres || {},
    action.requete.resolutions, action.apercu.apercu, action.id);
  if (resultat?.apercu_modifiee) {
    action.apercu = resultat.apercu;
    action.message = "L'inventaire a changé depuis cet aperçu. Vérifiez le nouveau plan avant de confirmer.";
    action.persiste = enregistrerFileEnAttente();
    message(action.message, true);
    if (etat) dessiner(); else dessinerBandeaux();
  }
}

async function retirerActionEnAttente(action) {
  if (!(await confirmer("Retirer cette demande différée ?", [
    "La demande ne sera plus réessayée. Téléchargez-en une copie si vous devez la conserver.",
  ], "Retirer la demande"))) return;
  actionsEnAttente = actionsEnAttente.filter((x) => x.id !== action.id);
  enregistrerFileEnAttente();
  if (etat) dessiner(); else dessinerBandeaux();
}

/** connu : étiquette (ETag) de la réponse déjà reçue ; rend null si le serveur n'a rien de nouveau. */
async function appel(url, corps, connu = null) {
  let reponse;
  const controleur = new AbortController();
  // Le programme tourne sur cet ordinateur : s'il s'arrête, on le sait aussitôt. S'il tarde, c'est le dossier partagé
  // qui est lent, et l'enregistrement va à son terme : abandonner trop tôt ferait croire à un échec, puis refaire
  // deux fois la même chose. Labguru, lui, se lit et s'écrit par internet, tube par tube.
  const patience = { "/api/labguru": 600000, "/api/action": 300000, "/api/calcul": 180000 }[url] || 60000;
  const minuteur = setTimeout(() => controleur.abort(), patience);
  try {
    reponse = await fetch(url, {
      method: corps ? "POST" : "GET",
      headers: { "X-Cryotheque": jeton, "Content-Type": "application/json",
        ...(connu ? { "If-None-Match": connu } : {}) },
      body: corps ? JSON.stringify(corps) : undefined,
      signal: controleur.signal,
    });
  } catch (cause) {
    throw Object.assign(new Error("Le logiciel ne répond plus. La connexion sera réessayée."),
      { code: "SERVEUR_INJOIGNABLE", cause });
  } finally {
    clearTimeout(minuteur);
  }
  if (connu && reponse.status === 304) return null;
  const donnees = await reponse.json();
  if (!reponse.ok) throw Object.assign(new Error(donnees.message), donnees, { code: donnees.erreur, status: reponse.status });
  if (url === "/api/etat") etiquetteEtat = reponse.headers.get("ETag");
  return donnees;
}

function confirmer(titre, lignes, bouton, persistable = false) {
  return new Promise((resoudre) => {
    const d = $("dialogue");
    const fin = (v) => { d.close(); resoudre(v); };
    // Mises à la corbeille : « ne plus demander » est retenu sur ce poste (et se rétablit dans la corbeille).
    const coche = persistable ? h("label", { class: "coche-sans-demande" },
      h("input", { type: "checkbox", name: "sans-demande" }), h("span", {}, "Ne plus demander avant de mettre à la corbeille")) : null;
    d.replaceChildren(
      h("h3", {}, titre),
      h("ul", {}, lignes.map((l) => h("li", {}, l))),
      ...(coche ? [coche] : []),
      h("div", { class: "actions" },
        h("button", { class: "principal", onclick: () => {
          if (coche?.querySelector("input").checked) reglerCorbeilleSansDemande(true);
          fin(true);
        } }, bouton),
        h("button", { onclick: () => fin(false) }, "Annuler")));
    d.oncancel = () => resoudre(false);
    d.showModal();
  });
}

/** Question à plusieurs réponses : choix = [[valeur, libellé, classe]]. Rend la valeur, ou null si on annule. */
function choisir(titre, lignes, choix) {
  return new Promise((resoudre) => {
    const d = $("dialogue");
    const fin = (v) => { d.close(); resoudre(v); };
    d.replaceChildren(h("h3", {}, titre), h("ul", {}, lignes.map((l) => h("li", {}, l))),
      h("div", { class: "actions" },
        choix.map(([valeur, libelle, classe]) => h("button", { class: classe || null, onclick: () => fin(valeur) }, libelle)),
        h("button", { onclick: () => fin(null) }, "Annuler")));
    d.oncancel = () => resoudre(null);
    d.showModal();
  });
}

/** Mise à la corbeille : respecte la préférence « ne plus demander » de ce poste. */
const corbeilleSansDemande = () => localStorage.getItem("cryotheque:corbeille-sans-demande") === "1";
const reglerCorbeilleSansDemande = (oui) => localStorage.setItem("cryotheque:corbeille-sans-demande", oui ? "1" : "0");
async function confirmerCorbeille(titre, lignes, bouton) {
  if (corbeilleSansDemande()) return true;
  return confirmer(titre, lignes, bouton, true);
}

const decrire = (e) =>
  `${e.adresse || e.objet} — ${e.champ} : ${e.avant || "(vide)"} → ${e.apres || "(vide)"}`;

const ESSAIS_ECRITURE = 8;
/** Un collègue enregistrait au même instant : la demande peut repartir seule de l'état à jour.
 *  Les conflits qui portent sur le même tube ou le même modèle, eux, sont toujours montrés. */
const ecritureCroisee = (e, enregistrement) => ["VERROUILLE", "REPRISE_REQUISE"].includes(e.code)
  || (enregistrement && e.code === "SOURCE_MODIFIEE" && !e.details?.length);

/* Écrire les classeurs prend une seconde ou deux. Le serveur sait déjà, dès la simulation, à quoi
 * ressemblera l'inventaire : l'interface le montre aussitôt, et l'enregistrement se termine derrière.
 * En cas d'échec, l'état d'avant est rendu. */
const CHAMPS_DU_POSTE = ["revision", "annulation", "verrou", "excel_ouvert", "pdf_etat"];

function montrerEtatPrevu(prevu) {
  if (!prevu || !etat || ui.recherche || ui.historique || ui.importation) return null;
  const avant = etat;
  etat = { ...prevu };
  for (const cle of CHAMPS_DU_POSTE) etat[cle] = avant[cle];
  photosBoitesCache.clear();
  photosAppareilsCache.clear();
  if (ui.boite && !etat.boites[ui.boite]) ui.boite = null;
  if (ui.tube && !etat.tubes[ui.tube]) ui.tube = null;
  dessiner();
  return avant;
}

function rendreEtat(avant) {
  if (!avant) return;
  etat = avant;
  dessiner();
}

const memeInventaire = (a, b) => {
  const sans = (e) => JSON.stringify(Object.keys(e).filter((k) => !CHAMPS_DU_POSTE.includes(k)).sort().map((k) => [k, e[k]]));
  return sans(a) === sans(b);
};

// Deux gestes rapprochés : le second part pendant que le premier s'enregistre. Relire l'inventaire entre les
// deux ferait revenir l'écran en arrière ; la relecture du dernier vaut pour tous.
let numeroAction = 0, relectureDue = false, volEnCours = null;

/** Simule, fait confirmer les saisies Excel en attente, montre le résultat, puis enregistre. */
async function agir(...demande) {
  const numero = ++numeroAction;
  try { return await executerAction(numero, ...demande); }
  finally {
    if (relectureDue && numero === numeroAction) { relectureDue = false; await charger({ prevu: true }); }
  }
}

/** Comme agir ; `montre` est appelé dès que le résultat est à l'écran, sans attendre la fin de l'enregistrement. */
const agirAussitot = (action, parametres, montre) => agir(action, parametres, undefined, undefined, null, 1, montre);

async function executerAction(numero, action, parametres = {}, resolutions, apercuValide, fileId = null, essaiNumero = 1, montre = null) {
  let enregistrement = false, avant = null;
  if (actionsEnAttente.length && actionsEnAttente[0].id !== fileId) {
    message("Une modification attend le serveur. Résolvez-la avant de commencer une autre écriture.", true);
    return null;
  }
  try {
    const essai = await appel("/api/action", { action, parametres, resolutions, etat: true });
    const prevu = essai.etat;
    delete essai.etat;
    if (apercuValide && essai.apercu !== apercuValide)
      return { apercu_modifiee: true, apercu: essai };
    if (action === "restaurer_historique") {
      const exemples = essai.effets.slice(0, 8).map(decrire);
      const lignes = [
        `Sauvegarde : ${parametres.sauvegarde}`,
        parametres.tout ? "L'inventaire complet, y compris les boîtes, tubes, demandes et la corbeille, sera restauré." :
          `L'objet ${parametres.objet} sera restauré depuis cet état.`,
        `${essai.effets.length} changement(s) seront inscrits dans le journal.`,
        ...exemples,
        essai.effets.length > exemples.length ? `… et ${essai.effets.length - exemples.length} autre(s).` : "",
      ].filter(Boolean);
      if (essai.effets.length && !(await confirmer("Confirmer la restauration historique", lignes, "Restaurer"))) return null;
    }
    if (action === "restaurer" && essai.restauration?.adresse && !(await confirmer(
      "L'emplacement d'origine n'est plus disponible", [essai.restauration.adresse,
        "L'objet sera restauré à cette place libre et le changement restera dans le journal."], "Restaurer ici"))) return null;
    const excel = essai.effets.filter((e) => e.origine === "Excel");
    if (action !== "synchroniser" && excel.length && !(await confirmer(
      "Ces saisies faites dans Excel seront aussi enregistrées", excel.map(decrire), "Enregistrer"))) return null;
    const requete = { action, parametres, resolutions, appliquer: true, apercu: essai.apercu,
      client_operation_id: fileId || nouveauIdOperationClient() };
    let r;
    // L'objet apparaît à sa place quand l'animation l'y dépose, pas avant.
    if (volEnCours) { await volEnCours; volEnCours = null; }
    enregistrement = true;
    avant = montrerEtatPrevu(prevu);
    if (avant) {
      montre?.(essai.resultat);
      montre = null;
      message("Enregistrement…");
    }
    try { r = await appel("/api/action", requete); }
    catch (e) {
      if (e.code !== "SERVEUR_INJOIGNABLE") throw e;
      rendreEtat(avant);
      mettreEnAttente(requete, fileId);
      return { en_attente: true };
    }
    if (fileId) {
      actionsEnAttente = actionsEnAttente.filter((x) => x.id !== fileId);
      enregistrerFileEnAttente();
    }
    if (avant && numero !== numeroAction) relectureDue = true;
    else { relectureDue = false; await charger({ prevu: Boolean(avant) }); }
    if (action === "restaurer_historique" && ui.historique) await chargerHistorique();
    message(r.restauration?.adresse ? `${traduire("Restauration à une nouvelle adresse : ")}${r.restauration.adresse}` :
      r.applique ? action === "annuler" ? "Action annulée." : action === "retablir" ? "Action rétablie." : "Enregistré."
                 : "Aucun changement.");
    return r;
  } catch (e) {
    if (ecritureCroisee(e, enregistrement) && essaiNumero < ESSAIS_ECRITURE && !apercuValide
        && !["annuler", "retablir", "restaurer_historique"].includes(action)) {
      // Attente inégale d'un poste à l'autre, pour ne pas se croiser de nouveau.
      rendreEtat(avant);
      await new Promise((suite) => setTimeout(suite, 300 + Math.random() * 300 * essaiNumero));
      return executerAction(numero, action, parametres, resolutions, apercuValide, fileId, essaiNumero + 1, montre);
    }
    if (e.code === "SOURCE_MODIFIEE" && e.details?.[0]?.modele) {
      message(traduire("Ce modèle a été modifié entre-temps. Rouvrez-le pour vérifier sa version actuelle."), true);
      await charger(); return null;
    }
    if (action === "modifier_tubes" && e.code === "SOURCE_MODIFIEE" && e.details?.[0]?.tube) {
      const conflit = e.details[0];
      const modifications = (parametres.modifications || []).map((m) =>
        m.tube === conflit.tube ? { ...m, attendu: conflit.actuel } : m);
      const lignes = [`${conflit.tube} · ${conflit.auteur || traduire("inconnu")}`,
        ...Object.entries(conflit.actuel || {}).map(([k, v]) => `${traduire(k)} : ${typeof v === "object" ? JSON.stringify(v) : v}`)];
      if (await confirmer(traduire("Ce tube a été modifié entre-temps"), lignes, "Remplacer"))
        return agir(action, { ...parametres, modifications });
      await charger(); return null;
    }
    if (e.status === 401) { window.location.replace("/"); return; }
    if (e.code === "SERVEUR_INJOIGNABLE") {
      mettreEnAttente({ action, parametres, resolutions, appliquer: false }, fileId);
      return { en_attente: true };
    }
    message(e.message, true);
    await charger();
    return null;
  }
}

let etiquetteEtat = null;

/** Relit l'inventaire. siChange : simple vérification (retour sur la fenêtre, PDF terminé) ; quand rien n'a
 *  bougé, la page et la salle 3D restent telles quelles au lieu d'être reconstruites.
 *  prevu : l'écran montre déjà l'état attendu ; seul un écart le fait redessiner. */
async function charger({ siChange = false, prevu = false } = {}) {
  try {
    const revisionAvant = etat?.revision;
    const nouvelEtat = await appel("/api/etat", undefined, siChange && etat ? etiquetteEtat : null);
    if (!nouvelEtat) { dessinerBandeaux(); return; }
    if (prevu && etat && memeInventaire(nouvelEtat, etat)) {
      for (const cle of CHAMPS_DU_POSTE) etat[cle] = nouvelEtat[cle];
      dessinerEntete();
      return;
    }
    if (siChange && etat && nouvelEtat.revision === revisionAvant) {
      const sansPdf = (e) => JSON.stringify({ ...e, pdf_etat: null });
      if (sansPdf(nouvelEtat) === sansPdf(etat)) {   // seul le PDF de consultation a avancé
        etat.pdf_etat = nouvelEtat.pdf_etat;
        dessinerBandeaux();
        return;
      }
    }
    if (revisionAvant !== undefined && nouvelEtat.revision !== revisionAvant) {
      photosBoitesCache.clear();
      photosAppareilsCache.clear();
    }
    etat = nouvelEtat;
    if (ui.recherche) await chercher($("recherche").value, false);
    if (ui.boite && !etat.boites[ui.boite]) ui.boite = null;
    if (ui.tube && !etat.tubes[ui.tube]) ui.tube = null;
    dessiner();
  } catch (e) {
    if (e.status === 401) { window.location.replace("/"); return; }
    message(e.message, true);
    if (e.erreur === "REPRISE_REQUISE") $("vue").replaceChildren(h("p", {}, e.message));
    if (actionsEnAttente.length) dessinerBandeaux();
  }
}

async function ouvrirHistorique() {
  try {
    const r = await appel("/api/calcul", { calcul: "historique_liste" });
    ui.historique = { sauvegardes: r.sauvegardes, sauvegarde: "", empreinte: "", detail: null,
      q: "", debut: 0, chargement: false, erreur: "" };
    if (r.sauvegardes.length) {
      ui.historique.sauvegarde = r.sauvegardes[0].id;
      await chargerHistorique();
    }
    dessiner();
  } catch (e) {
    message(e.message, true);
  }
}

async function chargerHistorique(debut = 0) {
  const hst = ui.historique;
  if (!hst?.sauvegarde || hst.chargement) return;
  hst.chargement = true;
  try {
    hst.detail = await appel("/api/calcul", { calcul: "historique_apercu", parametres: {
      sauvegarde: hst.sauvegarde, q: hst.q, debut, limite: 50,
    } });
    hst.empreinte = hst.detail.empreinte;
    hst.debut = debut;
    hst.erreur = "";
  } catch (e) {
    hst.erreur = e.message;
    hst.detail = null;
  } finally {
    hst.chargement = false;
    dessiner();
  }
}

// --- Filtres --------------------------------------------------------------

function correspond(boite, objet = null) {
  let tagsTubes;
  if (objet) tagsTubes = [...(objet.tags || []), ...(objet.tags_herites || [])];
  else {
    let parBoite = tagsTubesParEtat.get(etat);
    if (!parBoite) {
      parBoite = new Map();
      for (const t of Object.values(etat.tubes)) {
        if (!parBoite.has(t.boite)) parBoite.set(t.boite, new Set());
        for (const tag of [...(t.tags || []), ...(t.tags_herites || [])]) parBoite.get(t.boite).add(tag);
      }
      tagsTubesParEtat.set(etat, parBoite);
    }
    tagsTubes = [...(parBoite.get(boite.id) || [])];
  }
  const portes = new Set([...(boite.tags || []), ...(boite.tags_herites || []), ...tagsTubes]);
  if ([...ui.tagsExclus].some((t) => portes.has(t))) return false;
  if (ui.tags.size) {
    const matches = [...ui.tags].filter((t) => portes.has(t)).length;
    if (ui.modeTags === "et" ? matches !== ui.tags.size : matches === 0) return false;
  }
  if (ui.modePersonnel && (!ui.tagPersonnel || !portes.has(ui.tagPersonnel))) return false;
  if (ui.filtres.categorieTag) {
    const categories = new Set(etat.tags.filter((t) => t.categorie === ui.filtres.categorieTag).map((t) => t.nom));
    if (![...portes].some((t) => categories.has(t))) return false;
  }
  const appareil = etat.appareils.find((a) => a.id === boite.appareil);
  if (ui.filtres.appareil && boite.appareil !== ui.filtres.appareil) return false;
  if (ui.filtres.temperature && filtrerTexte(appareil?.temperature) !== filtrerTexte(ui.filtres.temperature)) return false;
  if (ui.risquesSeulement && !boite.risque &&
      !Object.values(etat.tubes).some((t) => t.boite === boite.id && t.risque)) return false;
  return true;
}

function compteursTagTexte(c = {}) {
  return `${c.appareils || 0} ${traduire("appareil(s)")}, ${c.racks || 0} ${traduire("rack(s)")}, `
    + `${c.boites || 0} ${traduire("boîte(s)")}, ${c.tubes || 0} ${traduire("tube(s)")}, `
    + `${c.places_occupees || 0} ${traduire("place(s) occupée(s)")}`;
}

function filtrerTexte(valeur) {
  return String(valeur ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase();
}

function filtresAvancesActifs() {
  return Object.values(ui.filtres).some((v) => typeof v === "boolean" ? v : Boolean(v));
}

function filtreCommunBoite(b) {
  const f = ui.filtres;
  const appareil = etat.appareils.find((a) => a.id === b.appareil);
  if (f.appareil && b.appareil !== f.appareil) return false;
  if (f.temperature && filtrerTexte(appareil?.temperature) !== filtrerTexte(f.temperature)) return false;
  return true;
}

function filtreTube(t, b) {
  const f = ui.filtres;
  if (!b || !filtreCommunBoite(b) || !correspond(b, t)) return false;
  if (ui.risquesSeulement && !t.risque) return false;
  if (f.categorieTag) {
    const noms = new Set([...(b.tags || []), ...(b.tags_herites || []), ...(t.tags || []), ...(t.tags_herites || [])]);
    if (!etat.tags.some((tag) => tag.categorie === f.categorieTag && noms.has(tag.nom))) return false;
  }
  if (f.type && filtrerTexte(t.type) !== filtrerTexte(f.type)) return false;
  const champs = t.champs || {};
  const champContient = (cle, val) => !val || filtrerTexte(champs[cle]).includes(filtrerTexte(val));
  if (!champContient("souche", f.souche) || !champContient("resistance", f.resistance)
      || !champContient("lignee", f.lignee)) return false;
  if (f.statut ? t.statut !== f.statut
    : !f.inclureAnciens && !["present", "sorti"].includes(t.statut)) return false;
  if (f.precieux && !t.precieux && !b.precieuse) return false;
  if (f.lien && !(t.lien || t.lien_b414 || t.lien_cle)) return false;

  const date = t.congele || "";
  if (f.date === "sans" && date) return false;
  if (f.date && f.date !== "sans" && !date) return false;
  if (["7jours", "30jours", "12mois", "plus12"].includes(f.date)) {
    const d = new Date(`${date}T00:00:00`);
    if (!Number.isFinite(d.getTime())) return false;
    const limite = new Date();
    if (f.date === "7jours") limite.setDate(limite.getDate() - 7);
    if (f.date === "30jours") limite.setDate(limite.getDate() - 30);
    if (f.date === "12mois" || f.date === "plus12") limite.setMonth(limite.getMonth() - 12);
    if (f.date === "plus12" ? d >= limite : d < limite) return false;
  }
  if (f.date === "intervalle" && date && (f.dateDebut && date < f.dateDebut || f.dateFin && date > f.dateFin)) return false;
  return true;
}

function changerFiltreAvance(cle, valeur) {
  ui.filtres[cle] = valeur;
  const recherche = $("recherche").value.trim();
  if (recherche) chercher(recherche);
  else dessiner();
}

/** Critères précis du panneau des filtres : les plus courants d'abord, les autres repliés. */
function filtresAvancesUI() {
  const f = ui.filtres;
  const select = (cle, libelle, options, tous = "Tous") => champ(libelle,
    h("select", { value: f[cle], "data-filtre": cle, class: f[cle] ? "choisi" : null, onchange: (e) => changerFiltreAvance(cle, e.target.value) },
      h("option", { value: "" }, tous),
      options.map(([value, name]) => h("option", { value, selected: f[cle] === value || null }, name))));
  const texte = (cle, libelle) => champ(libelle, h("input", { value: f[cle], "data-filtre": cle, class: f[cle] ? "choisi" : null, placeholder: "Filtrer…",
    onchange: (e) => changerFiltreAvance(cle, e.target.value.trim()) }));
  const types = [...new Set(etat.types || [])].map((x) => [x, terme(x)]);
  const categories = [...new Set(etat.tags.map((t) => t.categorie).filter(Boolean))].map((x) => [x, terme(x)]);
  const appareils = etat.appareils.map((a) => [a.id, texteBrut(a.nom)]);
  const temperatures = [...new Set(etat.appareils.map((a) => a.temperature).filter(Boolean))]
    .map((x) => [x, afficherTemperature(x)]);
  const rares = ["temperature", "categorieTag", "souche", "resistance", "lignee", "inclureAnciens"];
  return h("section", {},
    h("h3", {}, "Contenu"),
    h("div", { class: "filtres-champs" },
      select("appareil", "Appareil", appareils), select("type", "Type d'échantillon", types),
      select("statut", "Statut", STATUTS_FILTRE), select("date", "Date de congélation", DATES_FILTRE, "Toutes les dates"),
      f.date === "intervalle" ? champ("À partir du", h("input", { type: "date", value: f.dateDebut,
        onchange: (e) => changerFiltreAvance("dateDebut", e.target.value) })) : null,
      f.date === "intervalle" ? champ("Jusqu'au", h("input", { type: "date", value: f.dateFin,
        onchange: (e) => changerFiltreAvance("dateFin", e.target.value) })) : null),
    h("details", { class: "filtres-rares", open: ui.filtresOuverts || rares.some((cle) => f[cle]) || null,
      ontoggle: (e) => { ui.filtresOuverts = e.currentTarget.open; } }, h("summary", {}, "Plus de critères"),
      h("div", { class: "filtres-champs" },
        select("temperature", "Espace de température", temperatures), select("categorieTag", "Catégorie de tag", categories),
        texte("souche", "Souche"), texte("resistance", "Résistance"), texte("lignee", "Lignée")),
      h("label", { class: "coche" }, h("input", { type: "checkbox", checked: f.inclureAnciens || null,
        onchange: (e) => changerFiltreAvance("inclureAnciens", e.target.checked) }), " Inclure les tubes épuisés, jetés, perdus et à la corbeille")));
}

const STATUTS_FILTRE = [["present", "Présent"], ["sorti", "Sorti"], ["epuise", "Épuisé"],
  ["jete", "Jeté"], ["perdu", "Perdu"], ["corbeille", "Dans la corbeille"]];
const DATES_FILTRE = [["7jours", "7 derniers jours"], ["30jours", "30 derniers jours"],
  ["12mois", "12 derniers mois"], ["plus12", "Plus de 12 mois"], ["sans", "Sans date"], ["intervalle", "Intervalle personnalisé"]];

function trouvees() {
  if (!ui.recherche) return null;
  return new Set([...ui.recherche.boites.map((b) => b.id), ...ui.recherche.tubes.map((t) => t.boite)]);
}

async function chercher(texte, redessiner = true) {
  const generation = ++generationRecherche;
  if (texte.trim()) {
    ui.salleAttente = false;
    ui.urgence = null;
    ui.emprunts = false;
    ui.statistiques = null;
    ui.rapportPersonne = null;
    ui.revueAnnuelle = null;
    // Les réponses remplacent les pages de réglages ; une saisie en cours, elle, n'est jamais perdue.
    if (redessiner) {
      ui.config = null;
      if (ui.tableur && !ui.tableur.modifs.size) ui.tableur = null;
      if (ui.tableur || ui.rangement) message("Enregistrez ou quittez cette page pour voir les réponses.");
    }
  }
  if (!texte.trim()) ui.recherche = null;
  else {
    try {
      const r = await appel("/api/recherche?q=" + encodeURIComponent(texte)
        + "&mode=" + encodeURIComponent(ui.modeTags)
        + "&anciens=" + (ui.filtres.inclureAnciens || ui.filtres.statut && !["present", "sorti"].includes(ui.filtres.statut) ? "1" : "0"));
      if (generation !== generationRecherche || texte !== $("recherche").value) return;
      ui.recherche = r;
    } catch (e) { if (generation === generationRecherche) message(e.message, true); }
  }
  PetitsTubes.retenir(ui.recherche?.tubes || []);
  if (texte.trim()) ui.revele = null;
  if (texte.trim() && enTelephone()) fermerFiche();    // les résultats prennent tout l'écran
  if (redessiner) dessiner();
}

// --- Navigation -------------------------------------------------------------

function fermerFiche() {
  const boiteDialogue = $("boite-dialogue");
  if (boiteDialogue?.open) boiteDialogue.close();
  Object.assign(ui, { boite: null, tube: null, position: null, nouvelle: null, corbeille: false, objetPose: null,
    gabaritNouvelle: null, nouvelleValeurs: null, deplacement: null, emprunts: false, attenteForm: null, revele: null });
}

/** Montre dans la 3D où se trouve une boîte (ou le tube qu'elle contient) : l'appareil s'ouvre, le rack
 * et le tiroir sortent, la boîte s'éclaire. Un bouton ramène aux résultats. */
function revelerEn3D(boite, tube = null) {
  const b = etat.boites[boite];
  if (!b) return;
  const texte = $("recherche").value.trim();
  choisirVue("3d");
  aller(b.appareil);
  ui.revele = { boite, tube, texte };
  dessiner();
  const montrer = () => (window.Vue3D ? window.Vue3D.reveler(boite) : setTimeout(montrer, 200));
  montrer();
}

function revenirAuxResultats() {
  const texte = ui.revele?.texte || "";
  fermerFiche();
  if (!texte) return dessiner();
  $("recherche").value = texte;
  chercher(texte);
}

$("boite-dialogue").addEventListener("close", () => {
  delete $("boite-dialogue").dataset.adresse;
  if (!ui.nouvelle) return;
  Object.assign(ui, { nouvelle: null, gabaritNouvelle: null, attenteForm: null, nouvelleValeurs: null });
  if (etat) dessiner();
});

function ouvrirBoite(id, tube = null) {
  fermerFiche();
  ui.rapportPersonne = null;
  ui.revueAnnuelle = null;
  ui.boite = id;
  ui.tube = tube;
  ui.appareil = etat.boites[id].appareil;
  dessiner();
}

function contrasteCouleur(hex) {
  if (!/^#[\da-f]{6}$/i.test(hex || "")) return "#111827";
  const canaux = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((x) => x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
  const l = 0.2126 * canaux[0] + 0.7152 * canaux[1] + 0.0722 * canaux[2];
  return (l + 0.05) / 0.05 >= 1.05 / (l + 0.05) ? "#111827" : "#ffffff";
}

function formatsPlace(adresse) {
  for (const a of etat.appareils) for (const bloc of a.blocs) for (const l of bloc.lignes)
    for (const groupe of l.groupes) for (const p of groupe)
      if (p && p.adresse === adresse) return p.compatibles;
}

async function cliquerPlace(place, gabaritDefaut = null, valeurs = null) {
  if (ui.duplicationBoites?.mode === "manuel") {
    const duplication = ui.duplicationBoites;
    const adresse = place?.adresse;
    if (!adresse) return message(traduire("Cette place ne peut pas être sélectionnée."), true);
    const dejaSelectionnee = duplication.destinations.indexOf(adresse);
    if (dejaSelectionnee >= 0) duplication.destinations.splice(dejaSelectionnee, 1);
    else {
      if (place.boite) return message(`${traduire("Cette place est occupée")}: ${adresse}`, true);
      if (place.compatibles?.includes(etat.boites[duplication.source].gabarit) === false)
        return message("Ce format est incompatible avec cet emplacement de rack.", true);
      if (duplication.destinations.length >= duplication.nombre)
        return message(traduire("Le nombre de places est déjà atteint."), true);
      duplication.destinations.push(adresse);
      if (duplication.nombre === 1) return validerPlacesDuplication();   // une seule copie : c'est choisi
    }
    duplication.apercu = null;
    dessiner();
    return;
  }
  if (["attente", "attente_form"].includes(ui.deplacement?.type)) {
    if (place.boite) return message("Choisissez une place libre pour ranger cette boîte.", true);
    const selection = ui.deplacement;
    if (selection.type === "attente") {
      ui.deplacement = null;
      const r = await agir("placer_attente", { ligne: selection.ligne, id: selection.id, vers: place.adresse });
      if (!r?.applique) { ui.deplacement = selection; dessiner(); }
    } else {
      ui.deplacement = null;
      ui.nouvelle = place.adresse;
      ui.gabaritNouvelle = gabaritDefaut || etat.appareils.find((a) => a.id === ui.appareil)?.gabarit_boite || null;
      ui.attenteForm = selection;
      dessiner();
      $("boite-dialogue").querySelector('input[name="contenu"]')?.focus();
    }
    return;
  }
  if (ui.deplacement?.type === "boite") {
    const id = ui.deplacement.id;
    if (place.boite === id) return;
    // Sur une étagère ou une pile libre, on pose par-dessus : aucun échange à confirmer.
    const surface = caseEtagere(place.adresse);
    if (surface) { ui.deplacement = null; return empilerBoite(id, surface); }
    if (place.compatibles?.includes(etat.boites[id].gabarit) === false ||
        (place.boite && formatsPlace(etat.boites[id].adresse)?.includes(etat.boites[place.boite].gabarit) === false))
      return message("Ce format est incompatible avec cet emplacement de rack.", true);
    if (place.boite && !(await confirmer("Échanger les deux boîtes ?",
      [etat.boites[id].contenu, etat.boites[place.boite].contenu], "Échanger"))) return;
    ui.deplacement = null;
    const echanger = Boolean(place.boite);
    montrerAvantServeur((e) => boiteDeplaceeLocalement(e, id, place.adresse, echanger));
    const r = await agir("deplacer", { boite: id, vers: place.adresse, echanger });
    if (!r?.applique && !r?.en_attente) await charger();
    return r;
  }
  if (ui.deplacement?.type === "tube") {
    if (!place.boite) return message("Choisissez une boîte, puis une position.", true);
    ui.boite = place.boite;
    return dessiner();
  }
  if (place.boite) return ouvrirBoite(place.boite);
  fermerFiche();
  ui.nouvelle = place.adresse;
  ui.gabaritNouvelle = gabaritDefaut || etat.appareils.find((a) => a.id === ui.appareil)?.gabarit_boite || null;
  ui.nouvelleValeurs = valeurs;
  dessiner();
  $("boite-dialogue").querySelector('input[name="contenu"]')?.focus();
}

/** La case d'étagère {appareil, plateau, colonne, rangee} d'une adresse (de n'importe quelle couche), ou null. */
function caseEtagere(adresse) {
  const m = /^(.*)-(\d+)-(\d+)$/.exec(adresse || ""), a = m && etat.appareils.find((x) => x.nom === m[1]);
  const p = a && etat.plateaux_objets?.[`${a.id}:${m[2]}`];
  if (!p?.places) return null;
  const n = (Number(m[3]) - 1) % p.places;
  return { appareil: a.id, plateau: Number(m[2]), colonne: n % p.colonnes + 1, rangee: Math.floor(n / p.colonnes) + 1 };
}

// --- Glisser-déposer (vue 2D) -------------------------------------------------
// Une boîte se glisse sur une place du plan (libre, ou occupée pour échanger) ; un tube se
// glisse sur une position libre de la boîte ouverte, ou sur une autre boîte du plan (il prend
// alors sa première position libre). Les vérifications restent celles du serveur.
//
// Le glisser natif du navigateur (draggable) ne fonctionne pas sur les boutons dans Safari et
// Firefox, ni au doigt : on suit donc nous-mêmes le pointeur. Un élément glissable porte
// data-glisse ; une cible porte data-depot et répond aux événements « depot-test » et « depot ».

function glissable(attributs, objet) {
  return Object.assign(attributs, { "data-glisse": JSON.stringify(objet) });
}

function deposable(attributs, accepte, deposer) {
  return Object.assign(attributs, {
    "data-depot": "",
    "ondepot-test": (e) => { if (accepte(e.detail.objet)) e.detail.ok = true; },
    ondepot: (e) => deposer(e.detail.objet),
  });
}

/** Une pièce entière (rack, tiroir, étage, appareil) : `poignee` la prend, `zone` en reçoit une autre. */
const poigneePiece = (attributs, piece) => (piece ? glissable({ title: traduire("Glisser pour déplacer ou échanger"), ...attributs }, piece) : attributs);
const zonePiece = (attributs, piece) => (piece ? deposable(attributs, (x) => Boolean(Pieces.essayer(x, piece)), (x) => Pieces.deposer(x, piece)) : attributs);

const glisser2d = { depart: null, actif: false, fantome: null, cible: null, clicAIgnorer: 0 };

function cibleDepot(x, y) {
  const g = glisser2d;
  g.fantome.hidden = true;
  let sous = document.elementFromPoint(x, y)?.closest("[data-depot]");
  g.fantome.hidden = false;
  // Une case dans un tiroir, dans un rack, dans un étage : la première qui accepte ce qu'on porte.
  for (; sous; sous = sous.parentElement?.closest("[data-depot]")) {
    const detail = { objet: g.depart.objet, ok: false };
    if (sous !== g.depart.element) sous.dispatchEvent(new CustomEvent("depot-test", { detail }));
    if (detail.ok) return sous;
  }
  return null;
}

/** S'arrêter sur l'onglet d'un autre appareil pendant un glisser l'ouvre : on y dépose alors ce qu'on porte. */
function ongletSurvole(x, y) {
  const g = glisser2d, id = g.depart.objet.piece === "appareil" ? null
    : document.elementFromPoint(x, y)?.closest("#appareils [data-appareil]")?.dataset.appareil;
  if (id === g.onglet) return;
  clearTimeout(g.minuteur);
  g.onglet = id;
  if (id && id !== ui.appareil) g.minuteur = setTimeout(() => aller(id), 700);
}

function finirGlisser2d() {
  const g = glisser2d;
  clearTimeout(g.minuteur);
  g.onglet = null;
  g.fantome?.remove();
  g.cible?.classList.remove("depot-survol");
  g.depart?.element.classList.remove("glisse-source");
  document.body.classList.remove("glisse-en-cours");
  Object.assign(g, { depart: null, actif: false, fantome: null, cible: null });
}

document.addEventListener("pointerdown", (e) => {
  if (e.button !== 0 || !e.isPrimary) return;
  const element = e.target.closest?.("[data-glisse]");
  if (!element) return;
  glisser2d.depart = { element, objet: JSON.parse(element.dataset.glisse), x: e.clientX, y: e.clientY,
                       pointeur: e.pointerId };
});

document.addEventListener("pointermove", (e) => {
  const g = glisser2d;
  if (!g.depart || e.pointerId !== g.depart.pointeur) return;
  if (!g.actif) {
    if (Math.hypot(e.clientX - g.depart.x, e.clientY - g.depart.y) < 6) return;
    g.actif = true;
    const source = g.depart.element;
    const r = source.getBoundingClientRect();
    g.fantome = source.cloneNode(true);
    g.fantome.removeAttribute("data-glisse");
    g.fantome.classList.add("fantome-glisse");
    Object.assign(g.fantome.style, { width: `${r.width}px`, height: `${r.height}px` });
    document.body.append(g.fantome);
    source.classList.add("glisse-source");
    document.body.classList.add("glisse-en-cours");
    getSelection()?.removeAllRanges();
  }
  e.preventDefault();
  g.fantome.style.transform = `translate(${e.clientX + 8}px, ${e.clientY + 8}px)`;
  const cible = cibleDepot(e.clientX, e.clientY);
  ongletSurvole(e.clientX, e.clientY);
  if (cible !== g.cible) {
    g.cible?.classList.remove("depot-survol");
    cible?.classList.add("depot-survol");
    g.cible = cible;
  }
});

document.addEventListener("pointerup", (e) => {
  const g = glisser2d;
  if (!g.depart || e.pointerId !== g.depart.pointeur) return;
  if (!g.actif) { g.depart = null; return; }
  const cible = cibleDepot(e.clientX, e.clientY);
  const objet = g.depart.objet;
  // Le relâchement produit un clic : il ne doit pas ouvrir ce qui se trouve dessous.
  g.clicAIgnorer = performance.now() + 400;
  finirGlisser2d();
  cible?.dispatchEvent(new CustomEvent("depot", { detail: { objet } }));
});

document.addEventListener("pointercancel", () => { if (glisser2d.depart) finirGlisser2d(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && glisser2d.actif) finirGlisser2d(); }, true);
document.addEventListener("click", (e) => {
  if (performance.now() < glisser2d.clicAIgnorer) { e.preventDefault(); e.stopPropagation(); glisser2d.clicAIgnorer = 0; }
}, true);
// Pas de glisser natif (images, liens, texte) qui court-circuiterait le nôtre.
document.addEventListener("dragstart", (e) => { if (e.target.closest?.("[data-glisse]")) e.preventDefault(); });

/** Dépose une boîte sur une place : même chemin que le bouton « Déplacer ». */
async function deposerBoite(id, place) {
  if (place.boite === id) return;
  ui.deplacement = { type: "boite", id };
  const resultat = await cliquerPlace(place);
  if (ui.deplacement?.type === "boite" && ui.deplacement.id === id) { ui.deplacement = null; dessiner(); }
  return resultat;
}

async function deposerTube(id, boite, position = null) {
  const t = etat.tubes[id];
  if (!t || (t.boite === boite && (!position || t.position === position))) return;
  montrerAvantServeur((e) => tubeDeplaceLocalement(e, id, boite, position));
  const r = await agir("deplacer_tube", { tube: id, boite, position });
  if (r?.applique) { ui.tube = id; dessiner(); }
  else if (!r?.en_attente) await charger();
  return r;
}

// --- Déplacement affiché tout de suite --------------------------------------------------------
// Enregistrer un déplacement demande trois échanges avec le serveur (essai, écriture des classeurs,
// relecture) : une à deux secondes pendant lesquelles l'objet semblait revenir à sa place. On montre
// donc le résultat attendu sur une copie de l'état ; la relecture qui suit remet l'état exact, et un
// refus du serveur ramène l'objet là où il était.

function montrerAvantServeur(modifier) {
  try {
    const copie = structuredClone(etat);
    if (modifier(copie) === false) return;
    etat = copie;
    dessiner();
  } catch { /* simple confort d'affichage : le serveur reste seul juge */ }
}

function boiteDeplaceeLocalement(e, id, vers, echanger) {
  const b = e.boites[id];
  if (!b || (echanger && Piles.trouver(e, id))) return false;
  if (!echanger) Piles.quitter(e, id);
  let depart = null, arrivee = null, appDepart = null, appArrivee = null;
  for (const a of e.appareils) for (const bloc of a.blocs || []) for (const l of bloc.lignes) for (const g of l.groupes)
    for (const c of g) {
      if (!c) continue;
      if (c.boite === id) { depart = c; appDepart = a; }
      if (c.adresse === vers) { arrivee = c; appArrivee = a; }
    }
  if (!arrivee || (arrivee.boite && !echanger)) return false;
  const autre = arrivee.boite && arrivee.boite !== id ? e.boites[arrivee.boite] : null;
  if (depart) depart.boite = autre ? autre.id : null;
  arrivee.boite = id;
  if (autre && depart) Object.assign(autre, { adresse: depart.adresse, appareil: appDepart.id });
  Object.assign(b, { adresse: vers, appareil: appArrivee.id });
  Piles.tasserPilesLibres(e);
}

function tubeDeplaceLocalement(e, id, boite, position) {
  const t = e.tubes[id], b = e.boites[boite];
  if (!t || !b) return false;
  const voisins = Object.values(e.tubes).filter((x) => x.boite === boite && x.id !== id && ["present", "sorti"].includes(x.statut));
  const prises = new Set(voisins.map((x) => x.position));
  let pos = position;
  if (!pos && b.positions?.length) pos = b.positions.map((p) => p.texte).find((p) => !prises.has(p));
  if ((b.positions?.length && !pos) || (pos && prises.has(pos))) return false;
  Object.assign(t, { boite, position: pos || null });
}

// --- Dessin -----------------------------------------------------------------

/** « modifier tube — notes » (écrit par le serveur) → « Modification d'un tube », dans la langue choisie. */
function libelleAction(description) {
  const action = String(description || "").split(" — ")[0].replaceAll(" ", "_");
  const noms = [[/^(ajouter_tubes|placer_tubes|coller_tubes|creer_aliquots)$/, "Ajout de tubes"],
    [/^(ranger|dupliquer_boites)$/, "Nouvelle boîte"], [/^deplacer$/, "Déplacement d'une boîte"], [/^deplacer_tubes?$/, "Déplacement d'un tube"],
    [/^(retirer|retirer_objet_pose|archiver_appareil)$/, "Mise à la corbeille"], [/^(creer|dupliquer)_appareil$/, "Nouvel appareil"],
    [/objet_pose$/, "Modification d'un objet posé"], [/(tube|tubes|consommer)$/, "Modification d'un tube"],
    [/(appareil|etage|rack|tiroir|tiroirs|places|salle)$/, "Modification d'un appareil"],
    [/^(modifier|parametrer_boite|changer_format_boite|trier_boite)$|groupe/, "Modification d'une boîte"],
    [/gabarit|tag|palette|categorie|type|champ|variable|modele|glossaire|regles|inventaire/, "Modification des réglages"]];
  const trouve = action && noms.find(([motif]) => motif.test(action));
  return trouve ? traduire(trouve[1]) : "";
}

function puce(nom, herite = false) {
  const couleur = etat.tags.find((t) => t.nom === nom)?.couleur || "#d6d6d6";
  return h("span", { class: "puce" + (herite ? " herite" : ""), style: `background:${couleur};color:${contrasteCouleur(couleur)}`,
                     title: herite ? "Tag hérité du contenant" : null }, texteBrut(nom));
}

function compterCorbeille() {
  const tubesActifs = Object.values(etat.tubes || {}).filter((t) => t.statut === "corbeille").length;
  const tubesBoitesRetirees = (etat.corbeille || []).reduce((n, b) => n + (b.tubes || 0), 0);
  const objets = etat.corbeille || [];
  const boites = objets.filter((c) => c.type_objet === "boite").length;
  const racks = objets.filter((c) => c.type_objet === "rack").length;
  const tiroirs = objets.filter((c) => c.type_objet === "tiroir").length;
  const etages = objets.filter((c) => c.type_objet === "etage").length;
  const appareils = objets.filter((c) => c.type_objet === "appareil").length;
  const poses = objets.filter((c) => c.type_objet === "objet_pose").length;
  const tubes = tubesActifs + tubesBoitesRetirees;
  return { boites, racks, tiroirs, etages, appareils, tubes, poses,
    total: boites + racks + tiroirs + etages + appareils + tubes + poses };
}

/** Boutons du haut qui suivent l'inventaire : corbeille, salle d'attente, annuler et rétablir, bandeaux. */
function dessinerEntete() {
  for (const [id, n] of [["corbeille", compterCorbeille().total], ["salle-attente", etat.salle_attente?.length || 0]]) {
    const compte = $(id).querySelector(".menu-nombre");
    compte.hidden = !n;
    compte.textContent = n;
  }
  $("annuler").disabled = !etat.annulation?.annuler;
  $("annuler").title = libelleAction(etat.annulation?.annuler_description)
    ? `${traduire("Annuler la dernière action")} : ${libelleAction(etat.annulation.annuler_description)}`
    : traduire("Annuler la dernière action");
  $("retablir").disabled = !etat.annulation?.retablir;
  $("retablir").title = libelleAction(etat.annulation?.retablir_description)
    ? `${traduire("Rétablir la dernière action annulée")} : ${libelleAction(etat.annulation.retablir_description)}`
    : traduire("Rétablir la dernière action annulée");
  // Le menu ☰ signale ce qui attend : salle d'attente non vide.
  const enAttente = etat.salle_attente?.length || 0;
  $("menu-compte").hidden = !enAttente;
  $("menu-compte").textContent = enAttente;
  $("menu-compte").classList.add("alerte");
  actualiserBadgeMaj();
  dessinerBandeaux();
}

function dessiner() {
  if (!etat) return;
  ModeTelephone.preparer();
  const telephone = enTelephone();
  appliquerCouleursVue();
  $("nom").textContent = etat.nom;
  document.title = `${etat.nom} — Cryothèque`;
  dessinerEntete();
  const enPause = Boolean(ui.historique || ui.importation);
  for (const id of ["recherche", "salle-attente", "configuration", "sauvegarde", "labguru", "telephones", "etiquettes", "mise-a-jour", "corbeille", "annuler", "retablir", "actualiser", "filtres-bouton"])
    $(id).hidden = enPause;
  $("importer").hidden = Boolean(ui.historique);
  document.querySelector(".choix-langue").hidden = Boolean(ui.historique);
  $("historique").setAttribute("aria-pressed", String(Boolean(ui.historique)));
  $("accueil").setAttribute("aria-current", String(!ui.appareil && !ui.recherche && !ui.config && !ui.rangement));
  dessinerFiltres();
  dessinerBarreAppareils();
  $("appareils").hidden = enPause;
  if (ui.historique) {
    $("fiche").hidden = true;
    $("vue").className = "vue-historique";
    $("vue").replaceChildren(dessinerHistorique());
    return;
  }
  $("vue").className = "";
  if (ui.importation) {
    $("fiche").hidden = true;
    window.CryoImport?.dessiner();
    return;
  }
  const appareil = etat.appareils.find((a) => a.id === ui.appareil);
  // La fiche d'abord : sa largeur détermine la place laissée à la vue.
  dessinerFiche();
  $("configuration").setAttribute("aria-pressed", String(Boolean(ui.config && !PAGES_A_PART.includes(ui.config))));
  $("mise-a-jour").setAttribute("aria-pressed", String(ui.config === "miseajour"));
  $("sauvegarde").setAttribute("aria-pressed", String(ui.config === "sauvegarde"));
  $("labguru").setAttribute("aria-pressed", String(ui.config === "labguru"));
  $("telephones").setAttribute("aria-pressed", String(ui.config === "telephones"));
  $("etiquettes").setAttribute("aria-pressed", String(ui.config === "etiquettes"));
  $("version-telephone").textContent = traduire(telephone ? "Version complète" : "Version téléphone");
  if (ui.config) dessinerConfiguration();
  else if (ui.rapportPersonne) dessinerRapportPersonne();
  else if (ui.salleAttente) dessinerSalleAttente();
  else if (ui.statistiques) dessinerStatistiques();
  else if (ui.rangement) dessinerRangement();
  else if (ui.tableur) dessinerTableur();
  else if (ui.emprunts) dessinerEmprunts();
  else if (ui.urgence && !ui.recherche) dessinerUrgence();
  else if (ui.en3d && ui.falcon && ui.falcon === ui.tube) dessiner3d();
  else if (ui.revele && ui.en3d) dessiner3d();
  else if (telephone && ui.recherche) ModeTelephone.resultats();
  else if (ui.recherche || filtresAvancesActifs()) dessinerResultats();
  else if (telephone && !appareil) ModeTelephone.accueil();
  else if (telephone && ui.boite && !ui.en3d) ModeTelephone.plan(etat.boites[ui.boite]);
  else if (telephone && ui.liste && !ui.boite) ModeTelephone.liste(appareil);
  else if (ui.excel && !ui.boite && !ui.nouvelle && !ui.deplacement) dessinerExcel();
  else if (ui.liste && appareil && planBoiteAuCentre()) dessinerBoiteCentrale(etat.boites[ui.boite]);
  else if (ui.liste && !ui.deplacement && !ui.nouvelle) dessinerListeVue(appareil);
  else if (ui.en3d) dessiner3d();
  else if (appareil && planBoiteAuCentre()) dessinerBoiteCentrale(etat.boites[ui.boite]);
  else if (appareil) dessinerPlan(appareil);
  else if (filtresAvancesActifs() || ui.risquesSeulement || ui.tags.size || ui.tagsExclus.size || ui.modePersonnel)
    dessinerResultats();
  else dessinerEnsemble();
  if (ui.en3d) window.Vue3D?.langue?.();
}

/** Nombre de filtres en cours : tags inclus ou exclus, risques, « mes affaires », filtres détaillés. */
function nombreFiltresActifs() {
  const avances = Object.entries(ui.filtres).filter(([cle, v]) => !["dateDebut", "dateFin"].includes(cle) && v).length;
  return ui.tags.size + ui.tagsExclus.size + Number(ui.risquesSeulement) + Number(ui.modePersonnel) + avances;
}

function effacerFiltres() {
  ui.tags.clear();
  ui.tagsExclus.clear();
  ui.risquesSeulement = false;
  ui.modePersonnel = false;
  ui.filtres = { appareil: "", temperature: "", categorieTag: "", type: "", souche: "", resistance: "", lignee: "",
    statut: "", precieux: false, lien: false, inclureAnciens: false, date: "", dateDebut: "", dateFin: "" };
  if ($("recherche").value.trim()) chercher($("recherche").value);
  else dessiner();
}

function basculerFiltres(ouvrir = !ui.panneauFiltres) {
  ui.panneauFiltres = ouvrir;
  if (ouvrir) $("menu-principal").open = false;
  dessinerFiltres();
  if (ouvrir) $("tags").querySelector("button, select, input")?.focus({ preventScroll: true });
}

/** Filtres en cours, chacun avec le geste qui l'enlève. */
function filtresEnCours() {
  const f = ui.filtres, liste = [];
  const ajouter = (libelle, retirer, traduit = false) => liste.push({ libelle: traduit ? traduire(libelle) : libelle, retirer });
  for (const nom of ui.tags) ajouter(nom, () => ui.tags.delete(nom));
  for (const nom of ui.tagsExclus) ajouter(`${traduire("SAUF")} ${nom}`, () => ui.tagsExclus.delete(nom));
  if (ui.risquesSeulement) ajouter("Risques biologiques", () => { ui.risquesSeulement = false; }, true);
  if (ui.modePersonnel) ajouter("Mes affaires", () => { ui.modePersonnel = false; }, true);
  const noms = { precieux: "Précieux", lien: "A un lien", inclureAnciens: "Anciens tubes compris" };
  for (const [cle, valeur] of Object.entries(f)) {
    if (!valeur || cle === "dateDebut" || cle === "dateFin") continue;
    const vider = () => { f[cle] = typeof valeur === "boolean" ? false : ""; if (cle === "date") f.dateDebut = f.dateFin = ""; };
    if (noms[cle]) ajouter(noms[cle], vider, true);
    else if (cle === "appareil") ajouter(etat.appareils.find((a) => a.id === valeur)?.nom || valeur, vider);
    else if (cle === "statut" || cle === "date") ajouter([...STATUTS_FILTRE, ...DATES_FILTRE].find(([v]) => v === valeur)?.[1] || valeur, vider, true);
    else if (cle === "temperature") ajouter(afficherTemperature(valeur), vider);
    else ajouter(valeur, vider);
  }
  return liste;
}

/** Relance la recherche ou redessine, après un changement de filtre. */
function appliquerFiltres() {
  if ($("recherche").value.trim()) chercher($("recherche").value);
  else dessiner();
}

/** Tags du panneau : un clic garde les boîtes qui le portent, « ⊘ » les écarte. */
function filtreTagsUI() {
  const cles = new Map();
  for (const t of etat.tags) {
    const c = t.categorie || "Autres tags";
    if (!cles.has(c)) cles.set(c, []);
    cles.get(c).push(t);
  }
  const basculer = (dans, autre, nom) => { autre.delete(nom); if (!dans.delete(nom)) dans.add(nom); appliquerFiltres(); };
  const groupes = h("div", { class: "filtre-tags" }, [...cles].map(([categorie, tags]) => h("div", { class: "filtre-tags-groupe" },
    cles.size > 1 ? h("h4", {}, categorie === "Autres tags" ? "Autres tags" : terme(categorie)) : null,
    h("div", { class: "liste-puces" }, tags.map((t) => {
      const inclus = ui.tags.has(t.nom), exclu = ui.tagsExclus.has(t.nom);
      return h("span", { class: "filtre-tag" + (inclus ? " inclus" : exclu ? " exclu" : ""), "data-nom": t.nom.toLocaleLowerCase(),
        style: `--teinte:${t.couleur}`, title: texteBrut(compteursTagTexte(t.compteurs)) },
        h("button", { type: "button", "aria-pressed": String(inclus), onclick: () => basculer(ui.tags, ui.tagsExclus, t.nom) },
          h("i", { "aria-hidden": "true" }), texteBrut(t.nom), h("small", {}, texteBrut(String(t.compteurs?.tubes || 0)))),
        h("button", { type: "button", class: "sauf", "aria-pressed": String(exclu), title: "Écarter ce tag",
          "aria-label": texteBrut(`${traduire("Écarter ce tag")} : ${t.nom}`),
          onclick: () => basculer(ui.tagsExclus, ui.tags, t.nom) }, "⊘"));
    })))));
  const trier = (texte) => {
    ui.filtreTagsTexte = texte;
    const cherche = texte.trim().toLocaleLowerCase();
    for (const g of groupes.children) {
      for (const p of g.querySelectorAll(".filtre-tag")) p.hidden = !p.dataset.nom.includes(cherche);
      g.hidden = !g.querySelector(".filtre-tag:not([hidden])");
    }
  };
  if (ui.filtreTagsTexte) trier(ui.filtreTagsTexte);
  return h("section", {},
    h("div", { class: "filtres-titre" }, h("h3", {}, "Tags"),
      ui.tags.size > 1 ? h("span", { class: "segments", role: "group", "aria-label": "Combiner les tags" },
        [["et", "Tous ces tags"], ["ou", "Au moins un"]].map(([mode, nom]) => h("button", { type: "button", "aria-pressed": String(ui.modeTags === mode),
          onclick: () => { ui.modeTags = mode; localStorage.setItem("cryotheque-mode-tags", mode); appliquerFiltres(); } }, nom))) : null,
      etat.tags.length > 10 ? h("input", { type: "search", class: "filtre-tags-recherche", value: ui.filtreTagsTexte || "", placeholder: "Trouver un tag…",
        "aria-label": "Trouver un tag", oninput: (e) => trier(e.target.value) }) : null),
    etat.tags.length ? groupes : h("p", { class: "aide" }, "Aucun tag dans cet inventaire."));
}

/** Le panneau des filtres, accroché sous son bouton : tout ce qui filtre se voit et se règle là. */
function dessinerFiltres() {
  const n = nombreFiltresActifs();
  $("filtres-compte").hidden = !n;
  $("filtres-compte").textContent = n;
  $("filtres-bouton").classList.toggle("actifs", n > 0);
  $("filtres-bouton").setAttribute("aria-expanded", String(Boolean(ui.panneauFiltres)));
  const panneau = $("tags");
  const ferme = panneau.hidden;
  panneau.hidden = !ui.panneauFiltres || Boolean(ui.historique || ui.importation);
  if (panneau.hidden) return;
  placerFiltres();
  const position = panneau.querySelector(".filtres-corps")?.scrollTop || 0;
  const champActif = panneau.contains(document.activeElement) ? document.activeElement.dataset?.filtre : null;
  const tagsPersonnels = etat.tags.filter((t) => ["personne", "person", "owner"].includes(
    String(t.categorie || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()));
  const choixTagPersonnel = tagsPersonnels.length ? tagsPersonnels : etat.tags;
  const bascule = (actif, libelle, changer) => h("button", { type: "button", class: "filtre-bascule", "aria-pressed": String(Boolean(actif)),
    onclick: () => { changer(); appliquerFiltres(); } }, libelle);
  const cherchees = trouvees();
  const boites = Object.values(etat.boites).filter((b) => (!cherchees || cherchees.has(b.id)) && correspond(b));
  const gardees = new Set(boites.map((b) => b.id));
  const tubes = Object.values(etat.tubes).filter((t) => gardees.has(t.boite) && filtreTube(t, etat.boites[t.boite]));
  panneau.replaceChildren(...[
    h("div", { class: "entete-panneau" },
      h("h2", {}, "Filtres"),
      h("button", { class: "petit", type: "button", "aria-label": "Fermer", onclick: () => basculerFiltres(false) }, "✕")),
    n ? h("div", { class: "filtres-en-cours", role: "group", "aria-label": "Filtres actifs" },
      filtresEnCours().map((x) => h("button", { type: "button", title: "Retirer ce filtre", onclick: () => { x.retirer(); appliquerFiltres(); } },
        texteBrut(x.libelle), h("span", { "aria-hidden": "true" }, "✕"))),
      h("button", { type: "button", class: "tout", onclick: effacerFiltres }, "Tout effacer")) : null,
    h("div", { class: "filtres-corps" },
      h("section", {},
        h("h3", {}, "Raccourcis"),
        h("div", { class: "rangee" },
          bascule(ui.risquesSeulement, "⚠ Risques biologiques", () => { ui.risquesSeulement = !ui.risquesSeulement; }),
          bascule(ui.filtres.precieux, "★ Précieux", () => { ui.filtres.precieux = !ui.filtres.precieux; }),
          bascule(ui.filtres.lien, "🔗 A un lien", () => { ui.filtres.lien = !ui.filtres.lien; }),
          ui.tagPersonnel ? bascule(ui.modePersonnel, "Mes affaires", () => { ui.modePersonnel = !ui.modePersonnel; }) : null,
          choixTagPersonnel.length ? h("label", { class: "filtre-personnel" }, "Mon tag",
            h("select", { "aria-label": "Mon tag personnel", value: ui.tagPersonnel, "data-filtre": "personnel",
              onchange: (e) => { ui.tagPersonnel = e.target.value;
                localStorage.setItem("cryotheque-tag-personnel", ui.tagPersonnel);
                ui.modePersonnel = Boolean(ui.tagPersonnel);
                appliquerFiltres(); } },
              h("option", { value: "" }, "Choisir…"),
              ...choixTagPersonnel.map((t) => h("option", { value: t.nom, selected: t.nom === ui.tagPersonnel || null }, texteBrut(t.nom))))) : null)),
      filtreTagsUI(),
      filtresAvancesUI(),
      h("section", {}, h("h3", {}, "Couleurs des tubes"), choixCouleurs())),
    h("div", { class: "filtres-pied" },
      h("span", { "aria-live": "polite" }, texteBrut(`${boites.length} ${traduire("boîte(s)")} · ${tubes.length} ${traduire("tube(s)")}`)),
      h("button", { type: "button", class: "principal", onclick: () => basculerFiltres(false) }, "Voir"))].filter(Boolean));
  if (!ferme) panneau.querySelector(".filtres-corps").scrollTop = position;
  if (champActif) panneau.querySelector(`[data-filtre="${champActif}"]`)?.focus({ preventScroll: true });
}

/** Pose le panneau juste sous le bouton Filtres, sans sortir de l'écran. */
function placerFiltres() {
  const r = $("filtres-bouton").getBoundingClientRect(), largeur = Math.min(520, innerWidth - 16);
  const gauche = Math.min(innerWidth - largeur - 8, Math.max(8, r.right - largeur));
  Object.assign($("tags").style, { top: `${r.bottom + 10}px`, left: `${gauche}px`, width: `${largeur}px`,
    maxHeight: `${innerHeight - r.bottom - 22}px` });
  $("tags").style.setProperty("--fleche", `${r.left + r.width / 2 - gauche}px`);
}
window.addEventListener("resize", () => { if (ui.panneauFiltres) placerFiltres(); });

function dessiner3d() {
  $("vue").className = "vue-3d";
  // La 3D est un module chargé après ce fichier : il redessine dès qu'il est prêt.
  if (!window.Vue3D) return $("vue").replaceChildren(h("p", { class: "aide" }, "Chargement de la vue 3D…"));
  const scene = Vue3D.afficher();
  // Garder le même élément : la caméra et l'animation ne repartent pas de zéro.
  if ($("vue").firstChild !== scene || $("vue").childNodes.length !== 1) $("vue").replaceChildren(scene);
}

function choisirVue(mode) {
  ui.excel = mode === "excel" ? ui.excel || { classeur: null, feuille: null, cellule: null, masquees: false } : null;
  if (ui.excel) fermerFiche();
  ui.en3d = mode === "3d";
  if (!ui.en3d) ui.falcon = null;
  ui.liste = mode === "liste";
  ui.urgence = null;
  ui.config = ui.rangement = ui.tableur = null;
  ui.recherche = null;
  $("recherche").value = "";
  if (!ui.excel) localStorage.setItem("cryotheque-vue", mode);
  if (!ui.excel) localStorage.setItem("cryotheque-3d", ui.en3d ? "oui" : "non");
  dessiner();
}

function dessinerListeVue(appareil) {
  const boites = Object.values(etat.boites).filter((b) => appareil ? b.appareil === appareil.id :
    !ui.salle || etat.appareils.some((a) => a.id === b.appareil && a.piece === ui.salle));
  boites.sort((a, b) => String(a.adresse).localeCompare(String(b.adresse), undefined, { numeric: true }));
  dessinerListe("Boîtes", boites, []);
}

function choixCouleurs() {
  const categories = etat.configuration?.categories || [];
  const modes = [
    ["bouchon", "Bouchon du tube"], ["champ:lignee", "Souche"], ["champ:resistance", "Résistance"],
    ["groupe", "Groupe"], ["champ:plasmide", "Plasmide"], ["provenance", "Provenance"],
    ["mois", "Mois de congélation"], ["type", "Type d'échantillon"],
    ...categories.map((c) => [`tag:${c.nom}`, texteBrut(`${traduire("Tag")} : ${termeFourni(c.nom)}`)]),
  ];
  return h("span", { class: "choix-couleurs" },
    h("label", {}, traduire("Coloration des tubes"), h("select", { "aria-label": "Coloration des tubes",
      value: ui.coloration, onchange: (e) => {
        ui.coloration = e.target.value;
        localStorage.setItem("cryotheque-coloration", ui.coloration);
        dessiner();
      } }, modes.map(([valeur, libelle]) => h("option", { value: valeur,
        selected: valeur === ui.coloration || null }, traduire(libelle))))),
    h("label", {}, traduire("Palette visuelle"), h("select", { "aria-label": "Palette visuelle",
      value: ui.paletteCouleurs, onchange: (e) => {
        ui.paletteCouleurs = e.target.value;
        localStorage.setItem("cryotheque-palette", ui.paletteCouleurs);
        dessiner();
      } }, (etat.configuration?.palettes || []).map((p) => h("option", { value: p.nom,
        selected: p.nom === ui.paletteCouleurs || null }, terme(p.nom))))));
}

function appliquerCouleursVue() {
  const palette = etat.configuration?.palettes?.find((p) => p.nom === ui.paletteCouleurs)
    || etat.configuration?.palettes?.[0];
  const couleurs = palette?.couleurs || [];
  const normaliserCle = (v) => String(v ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/[^a-z0-9]/g, "");
  const aliases = {
    "champ:lignee": ["lignee", "souche", "strain", "line"],
    "champ:resistance": ["resistance", "resistant", "antibiotique"],
    "champ:plasmide": ["plasmide", "plasmid"],
  };
  for (const tube of Object.values(etat.tubes)) {
    let valeur = "", couleur = "";
    if (ui.coloration === "bouchon") {
      valeur = tube.bouchon || "Bouchon non défini";
      couleur = teinteBouchon(tube.bouchon);
    } else if (ui.coloration.startsWith("tag:")) {
      const categorie = ui.coloration.slice(4);
      const noms = [...(tube.tags || []), ...(tube.tags_herites || [])];
      const tag = noms.map((n) => etat.tags.find((t) => t.nom === n))
        .find((t) => t?.categorie === categorie);
      valeur = tag?.nom || "";
      couleur = tag?.couleur || "";
    } else if (ui.coloration.startsWith("champ:")) {
      const champs = Object.entries(tube.champs || {});
      const attendus = aliases[ui.coloration] || [];
      const entree = champs.find(([cle]) => attendus.includes(normaliserCle(cle)));
      valeur = entree?.[1] || "";
    } else if (ui.coloration === "groupe") valeur = tube.groupe || "";
    else if (ui.coloration === "provenance") valeur = tube.provenance || "";
    else if (ui.coloration === "mois") valeur = String(tube.congele || "").slice(0, 7);
    else if (ui.coloration === "type") valeur = tube.type || "";
    valeur = String(valeur || "").trim();
    if (!couleur && valeur && couleurs.length) {
      let hash = 0;
      for (const caractere of valeur) hash = (hash * 31 + caractere.codePointAt(0)) | 0;
      couleur = couleurs[Math.abs(hash) % couleurs.length].code;
    }
    tube.couleur_vue = couleur;
    tube.valeur_couleur_vue = valeur || "Non renseigné";
  }
}

/** Vue 2D : une boîte ouverte s'affiche au centre, sauf pendant un choix de place dans l'appareil. */
function planBoiteAuCentre() {
  const b = ui.boite && etat.boites[ui.boite];
  return Boolean(b && b.appareil === ui.appareil && !ui.deplacement && !ui.duplicationBoites && !ui.nouvelle);
}

/** Libellés des lignes (A, B…) et des colonnes (1, 2…) d'une grille, tirés des positions réelles. */
function reperesGrille(b) {
  const lignes = Array.from({ length: b.lignes || 0 }, (_, i) => {
    const p = b.positions.find((x) => x.ligne === i + 1 && x.colonne === 1);
    return (p?.texte.replace(/\d+$/, "") || "") || String(i + 1);
  });
  const colonnes = Array.from({ length: b.colonnes || 0 }, (_, j) => {
    const p = b.positions.find((x) => x.ligne === 1 && x.colonne === j + 1);
    const chiffres = /\d+$/.exec(p?.texte || "")?.[0];
    return p && /^[A-Za-z]/.test(p.texte) && chiffres ? chiffres : String(j + 1);
  });
  return { lignes, colonnes };
}

/** Le plan de la boîte au centre de la vue 2D, avec repères de lignes et de colonnes. */
function dessinerBoiteCentrale(b) {
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const plan = grille(b, tubes);
  let contenuPlan = plan;
  if (b.genre === "grille" && !b.lames && !b.horizontal && b.lignes && b.colonnes) {
    const { lignes, colonnes } = reperesGrille(b);
    contenuPlan = h("div", { class: "grille-reperee", style: `--colonnes:${b.colonnes};--lignes:${b.lignes}` },
      h("span", { class: "repere-coin", "aria-hidden": "true" }),
      h("div", { class: "reperes-colonnes", "aria-hidden": "true" }, colonnes.map((c) => h("span", {}, c))),
      h("div", { class: "reperes-lignes", "aria-hidden": "true" }, lignes.map((l) => h("span", {}, l))),
      plan);
  }
  $("vue").className = "vue-boite-2d";
  $("vue").replaceChildren(h("section", { class: "bloc plan-boite-centre",
    style: b.couleur ? `--couleur-boite:${b.couleur}` : null, "aria-label": `${traduire("Plan de la boîte")} ${b.contenu}` },
    h("div", { class: "plan-boite-entete" },
      h("button", { type: "button", class: "retour-plan", onclick: () => { fermerFiche(); dessiner(); } },
        "← ", traduire("Plan de l'appareil")),
      h("div", {}, h("h2", {}, texteBrut(b.contenu)),
        h("span", { class: "adresse" }, texteBrut([b.adresse, b.remplissage].filter(Boolean).join(" · "))))),
    contenuPlan, legendeCouleurs(tubes)));
}

/** Une couleur ou un type fourni se traduit ; un tag, un groupe ou un champ de l'équipe garde son nom. */
const nomLegende = (valeur) => ["Non renseigné", "Bouchon non défini"].includes(valeur) ? traduire(valeur)
  : ["bouchon", "type"].includes(ui.coloration) ? termeFourni(valeur) : valeur;

function legendeCouleurs(tubes) {
  const comptes = new Map();
  for (const tube of tubes) {
    const cle = `${tube.valeur_couleur_vue}\u0000${tube.couleur_vue}`;
    const item = comptes.get(cle) || { valeur: tube.valeur_couleur_vue, couleur: tube.couleur_vue, nombre: 0 };
    item.nombre++;
    comptes.set(cle, item);
  }
  return comptes.size ? h("section", { class: "legende-couleurs", "aria-label": "Légende des couleurs" },
    h("strong", {}, traduire("Légende des couleurs")),
    [...comptes.values()].sort((a, b) => a.valeur.localeCompare(b.valeur)).map((item) =>
      h("span", {}, h("i", { class: "pastille-legende", style: item.couleur ? `background:${item.couleur}` : null }),
        texteBrut(`${nomLegende(item.valeur)} · ${item.nombre}`)))) : null;
}

// --- Salles et barre des appareils ------------------------------------------------------------------
// Une salle est la « pièce » des appareils. Une salle encore vide (créée mais sans appareil)
// est gardée dans ce navigateur jusqu'à ce qu'on y range un appareil.
const CLE_SALLE = "cryotheque-salle", CLE_SALLES_VIDES = "cryotheque-salles-vides";
ui.salle = localStorage.getItem(CLE_SALLE);   // null : toutes les salles

function sallesVides() {
  try { return JSON.parse(localStorage.getItem(CLE_SALLES_VIDES) || "[]"); } catch { return []; }
}

function listeSalles() {
  const pieces = new Set(etat.appareils.map((a) => (a.piece || "").trim()));
  for (const s of sallesVides()) pieces.add(s);
  return [...pieces].sort((a, b) => (a === "") - (b === "") || a.localeCompare(b, "fr"));
}

function nomSalle(s) { return s === null ? traduire("Toutes les salles") : s || traduire("Sans salle"); }

function dansSalleCourante(a) {
  return ui.salle === null || !listeSalles().includes(ui.salle) || (a.piece || "").trim() === ui.salle;
}
window.dansSalleCourante = dansSalleCourante;

function choisirSalle(s) {
  ui.salle = s;
  if (s === null) localStorage.removeItem(CLE_SALLE); else localStorage.setItem(CLE_SALLE, s);
  const a = ui.appareil && etat.appareils.find((x) => x.id === ui.appareil);
  if (a && !dansSalleCourante(a)) ui.appareil = null;
  etat = { ...etat };   // la salle 3D se reconstruit avec les seuls appareils de la salle
  document.querySelectorAll("#appareils [popover]").forEach((p) => p.hidePopover?.());
  dessiner();
}

function ouvrirPopover(pop, ancre) {
  const r = ancre.getBoundingClientRect();
  pop.style.left = `${Math.max(8, Math.min(r.left, innerWidth - 300))}px`;
  pop.style.top = `${r.bottom + 6}px`;
  pop.togglePopover?.();
  // Près du bas de la fenêtre, le menu s'ouvre au-dessus de son bouton.
  if (r.bottom + 6 + pop.offsetHeight > innerHeight - 8) pop.style.top = `${Math.max(8, Math.min(r.top - 6, innerHeight - 8) - pop.offsetHeight)}px`;
}

async function demanderTexte(titre, aide, valeur = "", bouton = "Valider") {
  const d = $("dialogue");
  return new Promise((fin) => {
    const champTexte = h("input", { value: valeur, required: true, maxlength: 80, autocomplete: "off" });
    d.replaceChildren(h("h3", {}, titre), aide ? h("p", { class: "aide" }, aide) : null,
      formulaire(async () => { d.close(); fin(champTexte.value.trim()); }, champTexte,
        h("div", { class: "actions" }, h("button", { class: "principal" }, bouton),
          h("button", { type: "button", onclick: () => { d.close(); fin(null); } }, "Annuler"))));
    d.addEventListener("close", () => fin(null), { once: true });
    d.showModal();
    champTexte.select();
  });
}

async function nouvelleSalle() {
  const nom = await demanderTexte("Nouvelle salle", "Par exemple « Salle 204 » ou « Pièce froide ». Rangez-y ensuite des appareils avec le bouton ＋ ou depuis leur fiche.");
  if (!nom) return;
  if (!listeSalles().includes(nom)) localStorage.setItem(CLE_SALLES_VIDES, JSON.stringify([...sallesVides(), nom]));
  choisirSalle(nom);
}

async function renommerSalle(ancien) {
  const nom = await demanderTexte("Renommer la salle", null, ancien, "Renommer");
  if (!nom || nom === ancien) return;
  localStorage.setItem(CLE_SALLES_VIDES, JSON.stringify(sallesVides().map((s) => (s === ancien ? nom : s))));
  if (etat.appareils.some((a) => (a.piece || "").trim() === ancien)) await agir("renommer_salle", { ancien, nom });
  choisirSalle(nom);
}

async function supprimerSalle(ancien) {
  const nombre = etat.appareils.filter((a) => (a.piece || "").trim() === ancien).length;
  if (!await confirmer(`Supprimer la salle « ${ancien} » ?`,
    [nombre ? `Ses ${nombre} appareil(s) seront conservés et déplacés dans « Sans salle ».` : "Cette salle est vide."], "Supprimer la salle")) return;
  if (nombre && !await agir("supprimer_salle", { ancien })) return;
  localStorage.setItem(CLE_SALLES_VIDES, JSON.stringify(sallesVides().filter((s) => s !== ancien)));
  choisirSalle(null);
}

function iconeSalle() {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
  for (const [k,v] of Object.entries({ viewBox:"0 0 24 24", width:18, height:18, fill:"none", stroke:"currentColor", "stroke-width":1.8, "stroke-linecap":"round", "stroke-linejoin":"round", "aria-hidden":"true" })) svg.setAttribute(k,v);
  p.setAttribute("d", "M3 21h18M6 21V4l11-2v19M17 6h2v15M13.5 12h.1"); svg.append(p); return svg;
}

async function renommerLabo() {
  const nom = await demanderTexte("Nom du labo", "Affiché en haut à gauche, sur les plans imprimés et dans les fichiers Excel.", etat.nom, "Renommer");
  if (nom && nom !== etat.nom) await agir("renommer_inventaire", { nom });
}

/** Supprimer un appareil : toujours après confirmation ; il part à la corbeille, d'où on peut le restaurer. */
async function supprimerAppareil(a) {
  const boites = Object.values(etat.boites).filter((b) => b.appareil === a.id);
  const objets = Object.values(etat.objets_poses || {}).filter((o) => o.appareil === a.id);
  if (boites.length || objets.length) {
    const ids = new Set(boites.map((b) => b.id));
    const tubes = Object.values(etat.tubes).filter((t) => ids.has(t.boite) && t.statut !== "corbeille").length;
    const choix = await choisir(`${a.nom} : ${traduire("cet appareil n'est pas vide")}`, [
      [[boites.length, "boîte(s)"], [tubes, "tube(s)"], [objets.length, "objet(s) posé(s)"]]
        .filter(([n]) => n).map(([n, nom]) => `${n} ${traduire(nom)}`).join(", "),
      "L'appareil et tout son contenu iront à la corbeille. Restaurer l'appareil les remettra à leur place."],
    [["tout", "Tout mettre à la corbeille", "danger"]]);
    if (choix !== "tout") return;
    await agirAussitot("archiver_appareil", { appareil: a.id, avec_contenu: true }, () => quitterAppareilSupprime(a));
    return;
  }
  if (!await confirmer(`Supprimer ${a.nom} ?`,
    ["L'appareil est vide. Il part à la corbeille avec sa structure (étages, racks, tiroirs) :",
      "vous pourrez le restaurer tant que la corbeille n'est pas vidée."], "🗑 Supprimer"))
    return;
  await agirAussitot("archiver_appareil", { appareil: a.id }, () => quitterAppareilSupprime(a));
}

function quitterAppareilSupprime(a) {
  document.getElementById("dialogue-appareil")?.close();
  if (ui.appareil === a.id) aller(null);
}

/** Menu d'un appareil (clic droit ou appui long sur son bouton) : ouvrir, salle, renommer, supprimer. */
function menuAppareil(a, ancre) {
  document.getElementById("menu-un-appareil")?.remove();
  const pop = h("div", { popover: "auto", class: "menu-flottant", id: "menu-un-appareil" },
    h("p", { class: "menu-titre" }, texteBrut(a.nom)),
    h("button", { onclick: () => { pop.hidePopover(); aller(a.id); } }, "📂 Ouvrir"),
    h("button", { onclick: async () => {
      pop.hidePopover();
      const nom = await demanderTexte("Renommer l'appareil", "Le nom sert d'adresse : les étiquettes déjà imprimées garderont l'ancien.", a.nom, "Renommer");
      if (nom && nom !== a.nom) agir("modifier_appareil", { appareil: a.id, nom });
    } }, "✎ Renommer…"),
    [[-1, "← Déplacer à gauche"], [1, "→ Déplacer à droite"]].map(([pas, texte]) => (Pieces.voisin(a.id, pas)
      ? h("button", { onclick: () => { pop.hidePopover(); Pieces.decaler(a.id, pas); } }, texte) : null)),
    h("p", { class: "menu-titre" }, "Ranger dans la salle"),
    listeSalles().map((s) => h("button", { "aria-pressed": String((a.piece || "").trim() === s), onclick: () => {
      pop.hidePopover();
      if ((a.piece || "").trim() !== s) agir("modifier_appareil", { appareil: a.id, piece: s });
    } }, "🚪 ", texteBrut(nomSalle(s)))),
    h("hr"),
    h("button", { class: "danger", onclick: () => { pop.hidePopover(); supprimerAppareil(a); } }, "🗑 Supprimer l'appareil…"));
  $("appareils").append(pop);
  ouvrirPopover(pop, ancre);
}

function dessinerBarreAppareils() {
  const salles = listeSalles();
  if (ui.salle !== null && !salles.includes(ui.salle)) ui.salle = null;
  const visibles = etat.appareils.filter(dansSalleCourante);
  const piece = (a) => ({ piece: "appareil", appareil: a.id });
  const menuSalles = h("div", { popover: "auto", class: "menu-flottant", id: "menu-salles" },
    h("p", { class: "menu-titre" }, "Salles"),
    [null, ...salles].map((s) => h("button", { "aria-pressed": String(ui.salle === s), onclick: () => choisirSalle(s) },
      s === null ? "🏢 " : "🚪 ", texteBrut(nomSalle(s)),
      h("small", {}, String(etat.appareils.filter((a) => s === null || (a.piece || "").trim() === s).length)))),
    h("hr"),
    h("button", { onclick: nouvelleSalle }, "＋ Nouvelle salle…"),
    ui.salle !== null && ui.salle !== "" ? h("button", { onclick: () => renommerSalle(ui.salle) }, "Renommer cette salle…") : null,
    ui.salle !== null && ui.salle !== "" ? h("button", { class: "danger", onclick: () => supprimerSalle(ui.salle) }, "Supprimer cette salle…") : null);
  const menuCaches = h("div", { popover: "auto", class: "menu-flottant", id: "menu-appareils" },
    h("button", { class: "principal", onclick: () => { menuCaches.hidePopover?.(); window.ouvrirNouvelAppareil?.(); } },
      "＋ Ajouter un appareil"),
    h("div", { class: "appareils-caches" }));
  const liste = h("div", { class: "liste-appareils" },
    h("button", { "aria-current": String(!ui.appareil && !ui.recherche), onclick: () => aller(null) }, "Vue d'ensemble"),
    ...visibles.map((a) => h("button", zonePiece(poigneePiece({ "data-appareil": a.id, "aria-current": String(ui.appareil === a.id && !ui.recherche),
      title: "Glisser : changer l'ordre. Clic droit : salle, renommer, supprimer",
      onclick: () => aller(a.id), oncontextmenu: (e) => { e.preventDefault(); menuAppareil(a, e.currentTarget); } }, piece(a)), piece(a)),
      texteBrut(a.nom))));
  const plus = h("button", { class: "ajout-appareil", title: "Ajouter un appareil",
    "aria-label": "Ajouter un appareil", onclick: () => window.ouvrirNouvelAppareil?.() },
    "＋", h("span", {}, traduire("Ajouter un appareil")));
  $("appareils").replaceChildren(
    salles.length > 1 || ui.salle !== null || sallesVides().length
      ? h("button", { class: "choix-salle", title: "Changer de salle", onclick: (e) => ouvrirPopover(menuSalles, e.currentTarget) },
        iconeSalle(), " ", texteBrut(nomSalle(ui.salle)), " ▾")
      : h("button", { class: "choix-salle discret", title: "Ranger les appareils par salle",
         onclick: (e) => ouvrirPopover(menuSalles, e.currentTarget) }, iconeSalle(), " ▾"),
    liste, plus,
    h("span", { class: "espace" }),
    h("span", { class: "bascule", role: "group", "aria-label": "Type de vue" },
      [["liste", "Liste"], ["2d", "2D"], ["3d", "3D"], ["excel", "Excel"]].map(([mode, nom]) =>
        h("button", { "data-vue": mode, title: mode === "excel" ? "Voir les classeurs comme dans Excel" : null,
          "aria-pressed": String(ui.excel ? mode === "excel" : mode === "liste" ? ui.liste : mode !== "excel" && !ui.liste && (mode === "3d") === ui.en3d),
          onclick: () => choisirVue(mode) }, nom))),
    menuSalles, menuCaches);
  replierAppareils();
  if (!replierAppareils.observateur) {
    replierAppareils.observateur = new ResizeObserver(() => replierAppareils());
    replierAppareils.observateur.observe($("appareils"));
  }
}

/** Les appareils qui ne tiennent pas dans la barre passent dans le menu du ＋ (qui défile). */
function replierAppareils() {
  const liste = document.querySelector("#appareils .liste-appareils");
  if (liste) liste.querySelector('button[aria-current="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function aller(appareil) {
  const cible = appareil && etat.appareils.find((a) => a.id === appareil);
  if (cible && !dansSalleCourante(cible)) {
    // Aller vers un appareil d'une autre salle (recherche, lien) : on change de salle avec lui.
    ui.salle = (cible.piece || "").trim();
    localStorage.setItem(CLE_SALLE, ui.salle);
    etat = { ...etat };
  }
  ui.historique = null;
  ui.importation = null;
  ui.telSortis = false;
  ui.appareil = appareil;
  ui.salleAttente = false;
  ui.urgence = null;
  ui.emprunts = false;
  ui.statistiques = null;
  ui.rapportPersonne = null;
  ui.revueAnnuelle = null;
  ui.config = ui.rangement = ui.tableur = null;
  ui.recherche = null;
  $("recherche").value = "";
  if (!ui.deplacement) fermerFiche();
  dessiner();
  $("vue").scrollTop = 0;
}

function ouvrirRapportPersonne(nom) {
  Object.assign(ui, { rapportPersonne: nom, config: null, rangement: null, tableur: null,
    emprunts: false, urgence: null, statistiques: null, recherche: null, boite: null, tube: null, appareil: null,
    revueAnnuelle: null });
  dessiner();
}

function dessinerRapportPersonne() {
  const nom = ui.rapportPersonne;
  const porte = (x) => x.tags.includes(nom) || x.tags_herites.includes(nom);
  const boites = Object.values(etat.boites).filter(porte);
  const tubes = Object.values(etat.tubes).filter(porte);
  const parAppareil = new Map(etat.appareils.map((a) => [a.id, a.nom]));
  const items = [
    ...boites.map((b) => ({ type: "Boîte", id: b.id, appareil: b.appareil, adresse: b.adresse, nom: b.contenu,
      ouvrir: () => ouvrirBoite(b.id) })),
    ...tubes.map((t) => ({ type: "Tube", id: t.id, appareil: etat.boites[t.boite]?.appareil, adresse: t.adresse, nom: t.nom,
      ouvrir: () => ouvrirBoite(t.boite, t.id) })),
  ].sort((a, b) => String(parAppareil.get(a.appareil) || "").localeCompare(parAppareil.get(b.appareil) || "")
    || a.adresse.localeCompare(b.adresse, "fr", { numeric: true }));
  const autres = etat.tags.filter((t) => t.nom !== nom && ["personne", "person"].includes((t.categorie || "").toLowerCase()));
  const lignes = items.map((x) => h("tr", {}, h("td", {}, parAppareil.get(x.appareil) || ""),
    h("td", {}, texteBrut(x.adresse)), h("td", {}, x.type), h("td", {}, texteBrut(x.nom)),
    h("td", {}, texteBrut(x.id)), h("td", {}, h("button", { onclick: x.ouvrir }, "Ouvrir"))));
  const blocTransfert = autres.length ? h("details", { class: "bloc" }, h("summary", {}, "Réattribuer ce propriétaire en lot"),
    h("p", { class: "aide" }, "Tous les appareils, boîtes et tubes associés à ce tag seront réattribués ; l'ancien tag sera archivé."),
    formulaire(async (v) => {
      const cible = v.nouveau;
      if (!cible || cible === nom) return message("Choisissez un autre propriétaire.", true);
      const ok = await confirmer("Réattribuer tous ses objets ?",
        [`Les appareils, éléments de structure, boîtes et tubes associés à ${nom} seront concernés.`,
          `Le tag ${nom} sera remplacé par ${cible} puis archivé.`], "Réattribuer en lot");
      if (!ok) return;
      const r = await agir("reattribuer_proprietaire", { ancien: nom, nouveau: cible });
      if (r?.applique) { ui.rapportPersonne = cible; dessiner(); }
    }, champ("Nouveau propriétaire", h("select", { name: "nouveau", required: true },
      h("option", { value: "" }, "— Choisir —"), autres.map((t) => h("option", { value: t.nom }, texteBrut(t.nom))))),
    h("div", { class: "actions" }, h("button", { class: "principal" }, "Réattribuer")))) : null;
  $("vue").className = "";
  $("vue").replaceChildren(h("section", { class: "bloc" },
    panneauRevueAnnuelle(nom),
    h("div", { class: "actions" }, h("button", { onclick: () => { ui.rapportPersonne = null; ui.config = "tags"; dessiner(); } }, "Retour aux tags")),
    h("h2", {}, `Rapport — ${nom}`),
    h("p", {}, `${items.length} objet(s) : ${boites.length} boîte(s), ${tubes.length} tube(s), par appareil.`),
    barreExport({ tag: nom }, () => imprimer(`Rapport — ${nom}`,
      h("table", { class: "tableau" }, h("tr", {}, ["Appareil", "Adresse", "Type", "Nom", "ID"].map((x) => h("th", {}, x))),
        items.map((x) => h("tr", {}, [parAppareil.get(x.appareil) || "", x.adresse, x.type, x.nom, x.id].map((v) => h("td", {}, texteBrut(v))))))),
    lignes.length ? h("table", { class: "tableau" },
      h("tr", {}, ["Appareil", "Adresse", "Type", "Nom", "ID", ""].map((x) => h("th", {}, x))), lignes)
      : h("p", { class: "aide" }, "Aucun objet n'est associé à ce propriétaire.")), blocTransfert,
    h("button", { onclick: () => aller(null) }, "Vue d'ensemble")));
}

function panneauRevueAnnuelle(nom) {
  const revue = ui.revueAnnuelle?.proprietaire === nom ? ui.revueAnnuelle : null;
  return h("div", { class: "bloc revue-annuelle" },
    h("h3", {}, "Revue annuelle"),
    h("p", { class: "aide" }, "Téléchargez la liste Excel, faites choisir Garder, Jeter ou Transférer pour chaque objet, puis chargez le classeur rempli. Les tags hérités sont signalés ; leur transfert se fait depuis le contenant qui les porte."),
    h("div", { class: "actions" },
      h("button", { class: "principal", onclick: () => exporter("revue", { tag: nom }) }, "Télécharger la revue annuelle Excel"),
      h("label", { class: "bouton-fichier" }, "Charger la revue remplie…",
        h("input", { type: "file", accept: ".xlsx,.xlsm", onchange: (e) => {
          const fichier = e.target.files[0];
          e.target.value = "";
          chargerRevueAnnuelle(fichier, nom);
        } }))),
    revue ? h("div", {},
      h("p", {}, "Revue prête : " + revue.apercu.total + " objet(s), " + revue.apercu.garder
        + " à garder, " + revue.apercu.jeter + " à jeter, " + revue.apercu.transferer + " à transférer."),
      revue.apercu.decisions.length ? h("details", {},
        h("summary", {}, "Afficher les décisions"),
        h("ul", { class: "liste" }, revue.apercu.decisions.map((x) =>
          h("li", {}, (x.decision === "garder" ? "Garder" : x.decision === "jeter" ? "Jeter"
            : "Transférer vers " + x.cible) + " — " + x.id + " · " + x.adresse + " · " + x.nom)))) :
        h("p", {}, "Aucun objet dans cette revue."),
      h("div", { class: "actions" },
        h("button", { class: "principal", disabled: !revue.apercu.total || null,
          onclick: appliquerRevueAnnuelle }, "Appliquer les décisions"),
        h("button", { onclick: () => { ui.revueAnnuelle = null; dessiner(); } }, "Annuler la revue"))) : null);
}

async function fichierEnBase64(fichier) {
  const octets = new Uint8Array(await fichier.arrayBuffer());
  let binaire = "";
  for (let i = 0; i < octets.length; i += 0x8000)
    binaire += String.fromCharCode(...octets.subarray(i, i + 0x8000));
  return btoa(binaire);
}

async function chargerRevueAnnuelle(fichier, proprietaire) {
  if (!fichier) return;
  if (fichier.size > 5_000_000) return message("Le classeur de revue dépasse 5 Mo.", true);
  try {
    const contenu = await fichierEnBase64(fichier);
    const apercu = await appel("/api/calcul", { calcul: "previsualiser_revue",
      parametres: { nom: fichier.name, contenu, proprietaire } });
    ui.revueAnnuelle = { proprietaire, nom: fichier.name, contenu, apercu };
    dessiner();
    message("Revue annuelle vérifiée. Aucune modification n'a encore été enregistrée.");
  } catch (e) {
    ui.revueAnnuelle = null;
    message(e.message, true);
  }
}

async function appliquerRevueAnnuelle() {
  const revue = ui.revueAnnuelle;
  if (!revue || !revue.apercu.total) return;
  const ok = await confirmer("Appliquer cette revue annuelle ?", [
    revue.apercu.garder + " objet(s) conservé(s).",
    revue.apercu.jeter + " objet(s) jeté(s) ; les boîtes vont dans la corbeille et les tubes restent tracés comme jetés.",
    revue.apercu.transferer + " objet(s) transféré(s) au nouveau propriétaire indiqué dans le classeur.",
  ], "Appliquer la revue");
  if (!ok) return;
  const r = await agir("traiter_revue_annuelle", { contenu: revue.contenu, proprietaire: revue.proprietaire });
  if (r) {
    ui.revueAnnuelle = null;
    dessiner();
  }
}

function bandeauActionEnAttente() {
  const action = actionsEnAttente[0];
  if (!action) return null;
  if (action.etat === "revue" && action.apercu) {
    const effets = action.apercu.effets || [];
    return h("div", { class: "bandeau attente-hors-ligne", role: "alert" },
      h("strong", {}, "Aperçu de la modification différée"),
      h("p", {}, `${effets.length} changement(s) seront inscrits dans le journal.`,
        action.message ? ` ${action.message}` : ""),
      h("ul", {}, effets.slice(0, 8).map(decrire)),
      effets.length > 8 ? h("p", {}, `… et ${effets.length - 8} autre(s).`) : null,
      h("div", { class: "actions" },
        h("button", { class: "principal", onclick: () => confirmerActionEnAttente(action) }, "Confirmer l'enregistrement"),
        h("button", { onclick: () => telechargerActionEnAttente(action) }, "Télécharger la demande"),
        h("button", { class: "danger", onclick: () => retirerActionEnAttente(action) }, "Retirer la demande")));
  }
  if (action.etat === "revue") return h("div", { class: "bandeau attente-hors-ligne", role: "alert" },
    h("strong", {}, "L'inventaire a changé pendant l'interruption."),
    h("p", {}, action.message || "La modification conservée n'a pas été appliquée automatiquement. Vérifiez l'état puis reprenez-la.",
      action.requete.action ? ` Action : ${action.requete.action.replaceAll("_", " ")}.` : ""),
    h("div", { class: "actions" },
      h("button", { onclick: () => telechargerActionEnAttente(action) }, "Télécharger la demande"),
      h("button", { class: "danger", onclick: () => retirerActionEnAttente(action) }, "Retirer la demande")));
  if (action.etat === "connexion") return h("div", { class: "bandeau attente-hors-ligne", role: "alert" },
    h("strong", {}, "La modification différée attend une reconnexion."),
    h("button", { class: "principal", onclick: () => window.location.assign("/") }, "Se reconnecter"),
    h("button", { onclick: () => telechargerActionEnAttente(action) }, "Télécharger la demande"));
  if (action.etat === "previsualiser") return h("div", { class: "bandeau attente-hors-ligne", role: "status" },
    h("strong", {}, "La demande attend le serveur ; elle ne sera pas enregistrée sans votre confirmation."),
    h("button", { class: "principal", disabled: envoiEnAttente || null, onclick: rejouerActionEnAttente },
      envoiEnAttente ? "Préparation de l'aperçu…" : "Préparer l'aperçu maintenant"));
  return h("div", { class: "bandeau attente-hors-ligne", role: "status" },
    h("strong", {}, "Une modification est conservée sur cet ordinateur et attend le serveur."),
    h("p", {}, action.persiste === false
      ? "Le navigateur ne l'a gardée qu'en mémoire : laissez cet onglet ouvert."
      : "Elle sera enregistrée si l'aperçu reste valide ; sinon Cryothèque vous demandera de la revoir."),
    h("button", { class: "principal", disabled: envoiEnAttente || null, onclick: rejouerActionEnAttente },
      envoiEnAttente ? "Vérification en cours…" : "Réessayer maintenant"));
}

function dessinerBandeaux() {
  const b = [];
  const attente = bandeauActionEnAttente();
  if (attente) b.push(attente);
  if (!etat) { $("bandeaux").replaceChildren(...b); return; }
  if (etat.pdf_etat?.en_cours) {
    if (!window.attentePdf) window.attentePdf = setTimeout(() => {
      window.attentePdf = null; charger({ siChange: true });
    }, 2000);
  } else if (etat.pdf_etat?.erreur) {
    b.push(h("p", { class: "alerte-urgence" }, traduire("Le PDF n'a pas pu être mis à jour.")));
  } else if (etat.pdf_etat?.a_actualiser) {
    b.push(h("p", { class: "alerte-urgence" }, traduire("Le PDF de consultation est périmé.")));
  }
  if (etat.excel_ouvert.length)
    b.push(h("div", { class: "bandeau" }, `Ouvert dans Excel : ${etat.excel_ouvert.map((n) => n.replace(/^~\$|^\.~lock\.|#$/g, "")).join(", ")}. Fermez ce fichier avant de modifier ici ce qu'il contient.`));
  if (etat.verrou)
    b.push(h("div", { class: "bandeau" }, `Inventaire en cours de modification par ${etat.verrou.auteur}.`));
  if (etat.conflits.length > 1 && etat.conflits.every(c => c.choix.length))
    b.push(bandeauChoixConflits(etat.conflits));
  else if (etat.conflits.length)
    b.push(h("div", { class: "bandeau" },
      h("strong", {}, "À trancher avant de pouvoir modifier :"),
      h("ul", {}, etat.conflits.map((c) => h("li", {}, c.type === "CASE_TUBE_VIDEE"
        ? `${traduire("La valeur du tube a été effacée")} · ${c.objet} · ${c.adresse}` : c.message,
        c.choix.map((choix) => h("button", { onclick: async () => {
          if (c.type === "CASE_TUBE_VIDEE" && choix === "retirer" &&
              !(await confirmerCorbeille("Mettre ce tube à la corbeille ?", [`${c.objet} · ${c.adresse}`], "Mettre à la corbeille"))) return;
          agir("synchroniser", {}, { [c.objet]: choix });
        } },
          LIBELLES_CHOIX[choix] || choix))))),
      etat.conflits.length > 1 ? h("div", {}, "S'il y en a plusieurs, corrigez-les dans Excel ou avec la commande.") : null));
  else if (etat.changements.length)
    b.push(h("div", { class: "bandeau" },
      h("strong", {}, "Modifié dans Excel depuis la dernière fois :"),
      h("ul", {}, etat.changements.slice(0, 20).map((e) => h("li", {}, decrire(e)))),
      h("button", { class: "principal", onclick: () => agir("synchroniser") }, "Intégrer ces changements")));
  if (etat.colonnes_a_verifier && !etat.conflits.length)
    b.push(h("div", { class: "bandeau" },
      traduire("Les colonnes ajoutées dans Excel seront conservées dans « À vérifier »."),
      h("button", { class: "principal", onclick: () => agir("synchroniser") }, "Intégrer ces changements")));
  if (etat.mouvements?.length && !etat.conflits.length)
    b.push(bandeauMouvements(etat.mouvements));
  if (ui.duplicationBoites?.mode === "manuel")
    b.push(h("div", { class: "bandeau bandeau-duplication", role: "status" },
      h("strong", {}, traduire(ui.duplicationBoites.nombre > 1 ? "Cliquez sur les places libres où poser les copies."
        : "Cliquez sur la place libre où poser la copie."), ` ${ui.duplicationBoites.destinations.length} / ${ui.duplicationBoites.nombre}`),
      h("button", { type: "button", onclick: annulerDuplicationBoites }, traduire("Annuler")),
      h("button", { type: "button", class: "principal",
        disabled: ui.duplicationBoites.destinations.length !== ui.duplicationBoites.nombre || null,
        onclick: validerPlacesDuplication }, traduire("Continuer"))));
  else if (ui.deplacement)
    b.push(h("div", { class: "bandeau" },
      ["attente", "attente_form"].includes(ui.deplacement.type)
        ? h("span", {}, "Ranger l'élément à la place libre : ", texteBrut(ui.deplacement.contenu),
            " — choisissez un appareil puis une place libre. ")
        : ui.deplacement.type === "boite"
        ? `Déplacement de « ${etat.boites[ui.deplacement.id]?.contenu} » : cliquez sur la place de destination. `
        : `Déplacement du tube « ${etat.tubes[ui.deplacement.id]?.nom} » : ouvrez une boîte, puis cliquez sur une position libre. `,
      h("button", { onclick: () => { ui.deplacement = null; dessiner(); } }, "Annuler")));
  $("bandeaux").replaceChildren(...b);
}

const LIBELLES_CHOIX = {
  reparer: "Refaire le classeur", plan: "Garder le plan", tableau: "Garder l'onglet Boîtes", restaurer: "Remettre", retirer: "Mettre à la corbeille",
  ignorer: "Effacer ce texte",
};

function bandeauChoixConflits(conflits) {
  const resolutions = {};
  const valider = h("button", { class: "principal", disabled: true, onclick: async () => {
    const retraits = conflits.filter(c => c.type === "CASE_TUBE_VIDEE" && resolutions[c.objet] === "retirer");
    if (retraits.length && !(await confirmerCorbeille("Mettre ces tubes à la corbeille ?",
      retraits.map(c => `${c.objet} · ${c.adresse}`), "Mettre à la corbeille"))) return;
    agir("synchroniser", {}, resolutions);
  } }, "Intégrer ces changements");
  return h("div", { class: "bandeau" }, h("strong", {}, "À trancher avant de pouvoir modifier :"),
    h("ul", {}, conflits.map(c => h("li", {},
      c.type === "CASE_TUBE_VIDEE" ? `${traduire("La valeur du tube a été effacée")} · ${c.objet} · ${c.adresse}` : c.message,
      h("select", { onchange: e => {
        if (e.target.value) resolutions[c.objet] = e.target.value;
        else delete resolutions[c.objet];
        valider.disabled = conflits.some(x => !resolutions[x.objet]);
      } }, h("option", { value: "" }, "Choisir"),
      c.choix.map(choix => h("option", { value: choix }, LIBELLES_CHOIX[choix] || choix)))))),
    valider);
}

/** Le nom courant d'un appareil d'après sa forme : un réfrigérateur n'est pas un « congélateur vertical ». */
const NOMS_ALLURES = { frigo: "Réfrigérateur", combine: "Combiné réfrigérateur-congélateur", coffre: "Congélateur coffre",
  etagere: "Étagère sur pieds", etagere_murale: "Étagère murale", paillasse: "Paillasse", placard: "Placard à rideaux",
  armoire: "Armoire à produits", incubateur: "Incubateur à CO₂" };

function dessinerEnsemble() {
  $("vue").className = "";
  const barre = barreExport({}, null);
  const enCours = etat.emprunts.filter((e) => e.actif);
  const retards = enCours.filter((e) => e.retard).length;
  barre.prepend(h("button", { onclick: ouvrirEmprunts, title: "Suivi des emprunts en cours et des retards" },
    `Emprunts en cours : ${enCours.length} · retards : ${retards}`));
  barre.prepend(h("button", { onclick: () => exporter("biosafety"), title: "Export du registre des risques biologiques" },
    "🧪 Registre biosécurité"));
  barre.prepend(h("button", { onclick: ouvrirStatistiques, title: "Remplissage, propriétaires et évolution" },
    "📊 Statistiques"));
  barre.prepend(h("button", { onclick: pdfConsultation,
    title: "Index, plans, boîtes et tubes de A à Z, par tag : à mettre sur le serveur pour les téléphones" }, "📱 PDF de consultation"));
  // Les alertes sont regroupées par sujet et repliées : les appareils restent visibles d'emblée.
  const sujets = [["peremption", "Péremption"], ["appareil_plein", "Appareils presque pleins"],
    ["boite_pleine", "Boîtes presque pleines"], ["", "Boîtes sans propriétaire"]];
  const groupes = new Map(sujets.map(([cle]) => [cle, []]));
  for (const a of etat.alertes || []) {
    let libelle = texteBrut(`${a.nom} (${a.adresse})`), ouvrir = () => ouvrirBoite(a.boite);
    if (a.type === "peremption") {
      libelle = a.etat === "perime" ? `Périmé le ${window.formaterDateLocale(a.date)} : ${a.nom}`
        : `Périme bientôt (${window.formaterDateLocale(a.date)}) : ${a.nom}`;
      const t = etat.tubes[a.tube];
      ouvrir = t ? () => ouvrirBoite(t.boite, t.id) : null;
    } else if (a.type === "appareil_plein") {
      libelle = texteBrut(a.nom);
      ouvrir = () => aller(a.appareil);
    }
    (groupes.get(a.type) || groupes.get("")).push(h("li", {}, ouvrir ? h("button", { onclick: ouvrir }, libelle) : libelle));
  }
  const blocAlertes = etat.alertes?.length ? h("section", { class: "alertes-inventaire" },
    h("h2", {}, "À surveiller"),
    sujets.filter(([cle]) => groupes.get(cle).length).map(([cle, titre]) => h("details", { name: "alertes" },
      h("summary", {}, h("span", {}, titre), h("b", {}, String(groupes.get(cle).length))),
      h("ul", {}, groupes.get(cle))))) : null;
  // replaceChildren écrirait « null » en toutes lettres pour un bloc absent.
  $("vue").replaceChildren(...[barre, blocAlertes].filter(Boolean), h("div", { class: "cartes" }, etat.appareils.filter(dansSalleCourante).map((a) => {
    const taux = a.places ? Math.round((100 * a.boites) / a.places) : 0;
    const piece = { piece: "appareil", appareil: a.id };
    return h("button", zonePiece(poigneePiece({ class: "carte", title: "Glisser pour changer l'ordre", onclick: () => aller(a.id) }, piece), piece),
          h("strong", {}, texteBrut(a.nom)),
      h("div", {}, `${traduire(NOMS_ALLURES[a.allure] || a.type)} · ${afficherTemperature(a.temperature)}`, ui.salle === null && a.piece ? ` · ${a.piece}` : ""),
      a.alerte_maintenance ? h("div", { class: "alerte-urgence" },
        a.alerte_maintenance === "en_retard" ? `Maintenance en retard (${window.formaterDateLocale(a.prochaine_maintenance)})`
          : `Maintenance à prévoir (${window.formaterDateLocale(a.prochaine_maintenance)})`) : null,
      h("div", { class: "jauge" }, h("i", { style: `width:${taux}%` })),
      h("div", {}, `${a.boites} boîte(s), ${a.places - a.boites} place(s) libre(s)`));
  }), h("button", { class: "carte nouvelle", onclick: () => window.ouvrirNouvelAppareil?.() },
    h("strong", {}, "＋ Nouvel appareil"), h("div", { class: "aide" }, "Décris ton appareil en quelques étapes"))));
}

async function ouvrirStatistiques() {
  try {
    const statistiques = await appel("/api/calcul", { calcul: "statistiques", parametres: {} });
    Object.assign(ui, { statistiques, rapportPersonne: null, revueAnnuelle: null, config: null,
      rangement: null, tableur: null, emprunts: false, urgence: null, recherche: null,
      boite: null, tube: null, appareil: null });
    $("recherche").value = "";
    dessiner();
  } catch (e) { message(e.message, true); }
}

function dessinerStatistiques() {
  const s = ui.statistiques;
  const taux = (x) => x === null || x === undefined ? "—" : x + " %";
  const table = (entetes, lignes) => lignes.length
    ? h("table", { class: "tableau" }, h("tr", {}, entetes.map((x) => h("th", {}, x))),
      lignes.map((ligne) => h("tr", {}, ligne.map((x) => h("td", {}, texteBrut(x ?? "—"))))))
    : h("p", { class: "aide" }, "Aucune donnée pour cette section.");
  $("vue").className = "";
  $("vue").replaceChildren(h("section", { class: "bloc" },
    h("h2", {}, "Statistiques"),
    h("p", { class: "aide" }, "Occupation calculée sur la capacité réelle. Le remplissage par tag n'est défini que pour les places couvertes par un tag posé sur un appareil, un contenant, un étage, un rack ou un tiroir."),
    h("p", {}, "Actualisé le " + s.date + " · Évolution fondée sur le journal des modifications."),
    h("div", { class: "actions" },
      h("button", { class: "principal", onclick: () => exporter("stats") }, "Exporter les statistiques Excel"),
      h("button", { onclick: ouvrirStatistiques }, "Actualiser"),
      h("button", { onclick: () => aller(null) }, "Vue d'ensemble")),
    h("h3", {}, "Appareils et estimation"),
    table(["Appareil", "Boîtes", "Places", "Libres", "Remplissage", "Solde sur 6 mois", "Boîtes / mois", "Estimation"],
      s.appareils.map((x) => [x.appareil, x.boites, x.places, x.libres, taux(x.remplissage_pct),
        x.net_6_mois, x.net_par_mois ?? "—", traduire(x.estimation) || "—"])),
    h("h3", {}, "Étages"),
    table(["Appareil", "Étage", "Boîtes", "Places", "Libres", "Remplissage"],
      s.etages.map((x) => [x.appareil, termeFourni(x.etage), x.boites, x.places, x.libres, taux(x.remplissage_pct)])),
    h("h3", {}, "Racks"),
    table(["Appareil", "Rack", "Nom", "Boîtes", "Places", "Libres", "Remplissage"],
      s.racks.map((x) => [x.appareil, x.rack, x.nom, x.boites, x.places, x.libres, taux(x.remplissage_pct)])),
    h("h3", {}, "Contenants"),
    table(["Appareil", "Contenant", "Boîtes", "Places", "Libres", "Remplissage"],
      s.contenants.map((x) => [x.appareil, x.contenant, x.boites, x.places, x.libres, taux(x.remplissage_pct)])),
    h("h3", {}, "Tags"),
    table(["Tag", "Catégorie", "Boîtes", "Tubes", "Places affectées", "Places occupées", "Remplissage"],
      s.tags.map((x) => [x.tag, termeFourni(x.categorie), x.boites, x.tubes, x.places_affectees, x.places_occupees,
        taux(x.remplissage_pct)])),
    h("h3", {}, "Évolution mensuelle"),
    h("p", { class: "aide" }, s.evenements_6_mois + " création(s) ou retrait(s) de boîte(s) dans les six derniers mois."),
    table(["Mois", "Nouvelles boîtes", "Retraits", "Solde"],
      s.evolution.map((x) => [x.mois, x.creations, x.retraits, x.net]))));
}

function dessinerHistorique() {
  const hst = ui.historique;
  const detail = hst.detail;
  const fermerHistorique = () => { ui.historique = null; dessiner(); };
  const select = h("select", { "aria-label": "Sauvegarde" }, h("option", { value: "" }, "Choisir une sauvegarde"),
    hst.sauvegardes.map((s) => h("option", { value: s.id, selected: s.id === hst.sauvegarde || null },
      `${s.date} · ${s.operation}`)));
  select.addEventListener("change", async () => {
    hst.sauvegarde = select.value;
    hst.detail = null;
    hst.empreinte = "";
    await chargerHistorique(0);
  });
  const recherche = formulaire(() => {
    hst.q = recherche.querySelector("input").value.trim();
    chargerHistorique(0);
  }, champ("Chercher dans cet état", h("input", { value: hst.q, placeholder: "ID, nom ou adresse" })),
  h("div", { class: "actions" }, h("button", { class: "principal" }, "Rechercher")));
  const items = detail?.elements || [];
  const restaurer = (x) => agir("restaurer_historique", {
    sauvegarde: hst.sauvegarde, empreinte: hst.empreinte, objet: x.id, type_objet: x.type_objet,
  });
  return h("section", { class: "bloc historique" },
    h("div", { class: "actions" },
      h("button", { onclick: fermerHistorique }, "← Retour à l'inventaire"),
      detail ? h("button", { class: "danger", onclick: () => agir("restaurer_historique", {
        sauvegarde: hst.sauvegarde, empreinte: hst.empreinte, tout: true,
      }) }, "Restaurer tout l'inventaire") : null),
    h("h2", {}, "Retour dans le temps"),
    h("p", { class: "aide" }, "Chaque sauvegarde correspond à l'état juste avant une écriture. La restauration crée une nouvelle écriture journalisée et garde toutes les sauvegardes."),
    h("p", { class: "aide" }, "Restaurer une boîte rétablit sa fiche et son adresse ; ses tubes gardent leur état courant. Pour revenir exactement à un état global, restaurez tout l'inventaire."),
    h("label", {}, "État sauvegardé", select),
    !hst.sauvegardes.length ? h("p", {}, "Aucune sauvegarde disponible pour cet inventaire.") : null,
    hst.chargement ? h("p", { class: "aide" }, "Lecture de la sauvegarde…") : null,
    hst.erreur ? h("p", { class: "alerte-urgence" }, texteBrut(hst.erreur)) : null,
    detail ? h("div", {},
      h("p", {}, `${detail.inventaire} — ${detail.date} — après ${detail.operation}`),
      h("p", {}, `${detail.appareils} appareil(s), ${detail.boites} boîte(s), ${detail.tubes} tube(s). ` +
        `${detail.changements} différence(s) avec l'état courant.`),
      recherche,
      h("p", { class: "aide" }, `${detail.total_elements} objet(s) correspondant(s).`),
      items.length ? h("ul", { class: "liste" }, items.map((x) => h("li", {},
        h("div", {}, h("strong", {}, `${x.type_objet === "boite" ? "Boîte" : "Tube"} ${x.id}`),
          h("div", {}, texteBrut([x.nom, x.adresse || traduire("sans adresse"), ...String(x.details).split(" · ").map(motHistorique)].join(" · "))),
          x.tags?.length ? h("small", {}, texteBrut(x.tags.join(", "))) : null),
        h("button", { onclick: () => restaurer(x) }, "Restaurer cet objet"))))
        : h("p", { class: "aide" }, "Aucun objet dans cette page."),
      detail.total_elements > detail.debut + items.length ? h("div", { class: "actions" },
        h("button", { onclick: () => chargerHistorique(detail.debut + items.length) }, "Charger la suite")) : null,
      detail.exemples_changements.length ? h("details", {},
        h("summary", {}, `Voir les premiers changements (${detail.changements})`),
        h("ul", {}, detail.exemples_changements.map((e) => h("li", {}, decrire(e))))) : null)
      : null);
}

/** Une place du plan. `plateau` : sa case sur une étagère ouverte, où l'on pose aussi des objets. */
function casePlan(place, gabaritDefaut = null, plateau = null) {
  if (!place) return h("div", { class: "inexistante", title: "Cet emplacement n'existe pas" });
  const b = place.boite && etat.boites[place.boite];
  if (!b) {
    const rang = ui.duplicationBoites?.destinations.indexOf(place.adresse) ?? -1;
    const selectionnee = rang >= 0;
    const attributs = deposable({ class: "case libre" + (ui.nouvelle === place.adresse ? " active" : "")
    + (selectionnee ? " selectionnee-duplication" : ""),
    title: `Place libre ${place.adresse}`, "aria-label": `Place libre ${place.adresse}`,
    "aria-pressed": String(selectionnee),
    onclick: () => plateau && !ui.deplacement && !ui.duplicationBoites ? ouvrirAjoutObjet(plateau)
      : cliquerPlace(place, gabaritDefaut) },
    (o) => o.type === "boite" || (o.type === "fantome" && Boolean(ui.duplicationBoites) && !selectionnee)
      || (o.type === "objet_pose" && Boolean(plateau) && placeObjetPossible(plateau, null, o.id)),
    (o) => o.type === "fantome" ? deplacerFantome(o.adresse, place.adresse)
      : o.type === "objet_pose" ? poserObjet(o.id, plateau) : deposerBoite(o.id, place));
    if (!selectionnee) return h("button", attributs, "+");
    // Point 9 : la future boîte est dessinée en transparence ; on la fait glisser vers une autre place libre.
    attributs.title = `${place.adresse} — ${traduire("glissez la boîte fantôme vers une autre place libre")}`;
    return h("button", ui.duplicationBoites.mode === "manuel"
      ? glissable(attributs, { type: "fantome", adresse: place.adresse }) : attributs, fantomeDuplication(rang));
  }
  const classes = ["case", "boite"];
  if (b.precieuse) classes.push("precieuse");
  if (b.empruntee) classes.push("empruntee");
  if (ui.boite === b.id) classes.push("active");
  if (!correspond(b) || window.Vue3D?.enAttente("boite",b.id)) classes.push("estompe");
  const detail = [b.empruntee && `↗ Prêtée à ${b.emprunteur}`, b.risque && `⚠ ${b.risque}`, b.remplissage].filter(Boolean).join(" · ");
  const attributs = deposable({ class: classes.join(" "), style: b.couleur
    ? `background:${b.couleur};color:${contrasteCouleur(b.couleur)}` : null,
                       title: `${b.adresse} — ${b.contenu}`, onclick: () => cliquerPlace(place) },
    (o) => (o.type === "boite" && o.id !== b.id) || (o.type === "tube" && etat.tubes[o.id]?.boite !== b.id)
      || (o.type === "objet_pose" && Boolean(plateau) && placeObjetPossible(plateau, null, o.id)),
    (o) => (o.type === "objet_pose" ? poserObjet(o.id, plateau) : o.type === "boite" ? deposerBoite(o.id, place) : deposerTube(o.id, b.id)));
  return h("button", b.empruntee ? attributs : glissable(attributs, { type: "boite", id: b.id }),
    texteBrut(b.contenu), b.remarques ? h("span", { class: "marque-note", title: texteBrut(b.remarques), "aria-label": "Note" }) : null, detail ? h("small", {}, texteBrut(detail)) : null);
}

/** Boîte « fantôme » d'une duplication : couleur et nom de la future copie, en transparence. */
function fantomeDuplication(rang) {
  const d = ui.duplicationBoites, source = etat.boites[d.source] || {};
  const nom = d.noms[rang] || source.contenu || "";
  return h("span", { class: "fantome-boite", "aria-hidden": "true",
    style: source.couleur ? `--fantome:${source.couleur}` : null },
    h("b", {}, String(rang + 1)), texteBrut(nom));
}

/** Déplace une boîte fantôme avant validation ; l'ordre des copies est conservé. */
function deplacerFantome(de, vers) {
  const d = ui.duplicationBoites;
  if (!d || d.mode !== "manuel") return;
  const rang = d.destinations.indexOf(de);
  if (rang < 0 || d.destinations.includes(vers)) return;
  d.destinations[rang] = vers;
  d.apercu = null;
  dessiner();
}

/** Après un conflit, les places prises entre-temps quittent la sélection (on n'y pose plus de fantôme). */
function retirerPlacesOccupees(d) {
  const occupees = new Set(Object.values(etat.boites).map((b) => b.adresse).filter(Boolean));
  for (const [cle, plateau] of Object.entries(etat.plateaux_objets || {})) {
    const [appareil, numero] = cle.split(":");
    const nom = etat.appareils.find((a) => a.id === appareil)?.nom;
    if (!nom) continue;
    for (const [colonne, rangee] of plateau.occupees || [])
      occupees.add(`${nom}-${numero}-${(rangee - 1) * plateau.colonnes + colonne}`);
  }
  const avant = d.destinations.length;
  d.destinations = d.destinations.filter((adresse) => !occupees.has(adresse));
  return avant - d.destinations.length;
}

/** Frigo à tiroirs : la façade du frigo, un bac par tiroir, rangés comme dans l'appareil. */
function placesParTiroir(a) {
  const parTiroir = new Map();
  for (const bloc of a.blocs) for (const ligne of bloc.lignes) for (const g of ligne.groupes) for (const p of g) {
    if (!p) continue;
    const n = Number(p.adresse.split("-").slice(-2, -1)[0]);
    if (!parTiroir.has(n)) parTiroir.set(n, []);
    parTiroir.get(n).push(p);
  }
  return parTiroir;
}

/** Plan de porte : une seule feuille A4 à scotcher sur l'appareil — vue de face et contenu de chaque tiroir. */
let mesureMots = null;
/** Nom d'une case, réduit juste ce qu'il faut pour qu'aucun mot ne soit coupé (coupure permise après - _ / . seulement). */
function motsEntiers(texte) {
  const morceaux = String(texte).split(/(?<=[-_/.+,;:])|(?<=\s)/).filter(Boolean);
  mesureMots ||= document.createElement("canvas").getContext("2d");
  mesureMots.font = "100px Arial, Helvetica, sans-serif";   // la police de .porte-nom : mêmes proportions à toute taille
  const large = Math.max(0.5, ...morceaux.map((m) => mesureMots.measureText(m.trim()).width / 100));
  return h("span", { class: "porte-nom", style: `--mot:${(large * 1.04).toFixed(3)}` },
    morceaux.map((m) => [texteBrut(m), h("wbr")]));
}

function imprimerPlanPorte(a) {
  const objets = objetsParAdresse(a);
  const boiteDe = (p) => p && (etat.boites[p.boite] || (objets.has(p.adresse) && { contenu: objets.get(p.adresse) }));
  const casePapier = (p) => {
    if (!p) return h("div", { class: "porte-case porte-absente" });
    const b = boiteDe(p);
    return h("div", { class: "porte-case" + (b ? " occupee" : " libre") },
      h("small", {}, texteBrut(p.adresse.split("-").at(-1))),
      b ? motsEntiers(b.contenu) : null);
  };
  let plan;
  if (a.genre === "tiroirs") {
    const parTiroir = placesParTiroir(a);
    const rangees = a.rangees_tiroirs || [];
    const largeur = Math.max(1, ...rangees.map((r) => r.reduce((s, t) => s + t.largeur, 0)));
    plan = h("div", { class: "porte-facade" }, rangees.map((r) => {
      const somme = r.reduce((s, t) => s + t.largeur, 0);
      return h("div", { class: "porte-rangee" }, r.map((t) => {
        const places = parTiroir.get(t.numero) || [];
        const couches = Math.max(1, t.couches || 1);
        const parCouche = Math.max(1, Math.ceil(places.length / couches));
        const plans = Array.from({ length: couches }, (_, c) => places.slice(c * parCouche, (c + 1) * parCouche)).reverse();
        return h("section", { class: "porte-tiroir", style: `flex:${t.largeur} 1 0` },
          h("div", { class: "porte-tiroir-titre" }, h("strong", {}, nomTiroir(t)),
            h("small", {}, `${places.filter(boiteDe).length}/${places.length}`)),
          plans.map((c, i) => h("div", { class: "porte-couche" },
            couches > 1 ? h("div", { class: "porte-couche-titre" }, `Niveau ${couches - i}`) : null,
            h("div", { class: "porte-grille", style: `grid-template-columns:repeat(${t.etagere ? t.largeur : colonnesTiroir(t, parCouche)}, minmax(0, 1fr))` },
              (t.etagere ? rangeesDuFond(c, t.largeur) : c).map(casePapier)))));
      }), somme < largeur ? h("div", { class: "porte-espace", style: `flex:${largeur - somme} 1 0` }) : null);
    }));
  } else {
    plan = h("div", { class: "porte-blocs" }, a.blocs.map((bloc, k) => ({ bloc, plateau: plateauDe(a, bloc, a.etages[k]) }))
      .filter(({ bloc }) => bloc.lignes.length).reverse().map(({ bloc, plateau }) => h("section", { class: "porte-bloc" },
      h("h3", {}, texteBrut(titreBloc(bloc) || a.nom)),
      plateau ? h("div", { class: "porte-grille", style: `grid-template-columns:repeat(${plateau.colonnes}, minmax(0, 1fr))` },
        Array.from({ length: plateau.rangees }, (_, r) => placesBloc(bloc).slice((plateau.rangees - 1 - r) * plateau.colonnes,
          (plateau.rangees - r) * plateau.colonnes)).flat().map(casePapier))
      : h("table", { class: "porte-table" },
        bloc.entetes.some(Boolean) ? h("tr", {}, h("th"), bloc.entetes.map((titre, i) => h("th", {
          colspan: Math.max(1, bloc.lignes[0]?.groupes[i]?.length || 1) }, h("div", { class: "porte-entete" }, motsEntiers(titre || ""))))) : null,
        [...bloc.lignes].reverse().map((ligne) => h("tr", {}, h("th", {}, terme(ligne.libelle || "")),
          ligne.groupes.flat().map((p) => h("td", {}, casePapier(p)))))))));
  }
  const titre = `${a.nom} · ${afficherTemperature(a.temperature)}`;
  const contenu = h("div", { class: "plan-porte" },
      h("div", { class: "porte-infos" },
        h("span", {}, `${a.boites} boîte(s) · ${a.places - a.boites} place(s) libre(s)`),
        a.piece ? h("span", {}, "Salle : ", texteBrut(a.piece)) : null,
        a.contact_alarme ? h("span", {}, "Alarme : ", texteBrut(a.contact_alarme)) : null,
        a.emplacement_cle ? h("span", {}, "Clé : ", texteBrut(a.emplacement_cle)) : null), plan);
  const dialogue = $("dialogue");
  dialogue.replaceChildren(
    h("div", { class: "boite-dialogue-entete" }, h("h2", {}, "Plan de porte A4"),
      h("button", { type: "button", class: "fermer", "aria-label": "Fermer", onclick: () => dialogue.close() }, "×")),
    h("p", { class: "aide" }, "Aperçu de la façade. Les grands plans peuvent occuper plusieurs pages."),
    h("div", { class: "apercu-plan-porte" }, h("h3", {}, texteBrut(titre)), contenu),
    h("div", { class: "boite-dialogue-actions" },
      h("button", { type: "button", onclick: () => dialogue.close() }, "Fermer"),
      h("button", { type: "button", class: "principal", onclick: () => { dialogue.close(); imprimer(titre, contenu); } },
        "Imprimer ou enregistrer en PDF")));
  dialogue.showModal();
}

/** Colonnes d'un bac : deux boîtes côte à côte au moins, sans jamais étirer une boîte sur toute la largeur. */
function colonnesTiroir(t, parCouche) {
  const n = Math.max(1, t.largeur || 1);
  return parCouche <= 3 * n ? Math.max(1, parCouche) : Math.max(3 * n, Math.ceil(parCouche / 3));
}

/** Les cases d'une étagère, la rangée du fond en haut, comme on la voit. */
const rangeesDuFond = (places, colonnes) => Array.from({ length: Math.ceil(places.length / colonnes) }, (_, r) =>
  places.slice(r * colonnes, (r + 1) * colonnes)).reverse().flat();

/** « Tiroir 3 », « Étagère 4 », ou le numéro suivi du nom que l'équipe a donné. */
const nomTiroir = (t) => t.nom ? `${t.numero} · ${t.nom}` : `${traduire(t.etagere ? "Étagère" : "Tiroir")} ${t.numero}`;

function planTiroirs(a) {
  const parTiroir = placesParTiroir(a);
  const rangees = a.rangees_tiroirs || [];
  const unites = Math.max(1, ...rangees.map((r) => r.reduce((s, t) => s + t.largeur, 0)));
  return h("div", { class: "meuble-2d etroit" }, rangees.map((r) => {
    const somme = r.reduce((s, t) => s + t.largeur, 0);
    return h("div", { class: "rangee-frigo" }, r.map((t) => {
      const places = parTiroir.get(t.numero) || [], piece = { piece: "tiroir", appareil: a.id, tiroir: t.numero };
      const nb = Math.max(1, t.couches || 1);
      const renommer = { titre: t.etagere ? "Renommer cette étagère" : "Renommer ce tiroir", action: () => renommerTiroir(a.id, t.numero) };
      const plateau = t.etagere && etat.plateaux_objets?.[`${a.id}:${t.numero}`];
      if (plateau) return casier2d({ titre: nomTiroir(t), piece, places, tiroir: true, style: `flex:${t.largeur} 0 0`, renommer,
        colonnes: t.largeur, gabarit: a.gabarit_boite, contenu: planPlateau(a, places, t.numero, plateau) });
      // Une couche par ligne du bac, de haut (dessus de la pile) en bas, comme on les voit en ouvrant.
      const parCouche = Math.max(1, Math.ceil(places.length / nb));
      const couches = Array.from({ length: nb }, (_, c) => places.slice(c * parCouche, (c + 1) * parCouche)).reverse();
      return casier2d({ titre: nomTiroir(t), piece, renommer, places, tiroir: true, style: `flex:${t.largeur} 0 0`,
        niveaux: couches.map((c, k) => ({ libelle: nb > 1 ? String(nb - k) : "", places: c,
          titre: "Couche (1 = au fond du bac)" })),
        colonnes: colonnesTiroir(t, parCouche), gabarit: a.gabarit_boite });
    }), somme < unites ? h("div", { style: `flex:${unites - somme} 0 0` }) : null);
  }));
}

const placesBloc = (bloc) => bloc.lignes.flatMap((l) => l.groupes.flat()).filter(Boolean);
/** Mot d'une ligne d'historique : genre, état ou type de tube, écrits par le serveur. */
const motHistorique = (mot) => {
  const etats = { present: "présent", epuise: "épuisé", jete: "jeté", occupee: "occupée" };
  const m = etats[mot] || mot, dit = termeFourni(m);
  return dit === m ? traduire(m) : dit;
};
const titreBloc = (bloc) => bloc.titre.filter(Boolean).map((t) =>
  termeFourni(t.replace(/^Shelf (\d+)$/, "Étage $1"))).join(" · ");

/** Le plateau (grille d'une étagère ouverte) d'un étage, si ses places suivent bien cette grille. */
function plateauDe(a, bloc, etage) {
  const p = etage?.disposition === "ouverte" && etat.plateaux_objets?.[`${a.id}:${etage.numero}`];
  return p && placesBloc(bloc).length === p.colonnes * p.rangees ? p : null;
}

/** Objets posés d'un appareil, par adresse de case : « Flacon », « Flacon + Kit » pour une pile. */
function objetsParAdresse(a) {
  const noms = new Map();
  for (const o of Object.values(etat.objets_poses || {})) {
    const p = o.appareil === a.id && etat.plateaux_objets?.[`${a.id}:${o.plateau}`];
    if (!p) continue;
    for (let c = o.colonne; c < o.colonne + o.largeur; c++) for (let r = o.rangee; r < o.rangee + o.profondeur; r++) {
      const adresse = `${a.nom}-${o.plateau}-${(r - 1) * p.colonnes + c}`;
      noms.set(adresse, [noms.get(adresse), o.nom].filter(Boolean).join(" + "));
    }
  }
  return noms;
}

/** Un casier du meuble vu de face : rack, tiroir de frigo ou canne. `niveaux` va du haut vers le bas. */
function casier2d({ titre, places, niveaux, colonnes, gabarit, tags = [], couleur = null, tiroir = false, haut = false,
  style = "", retirer = null, renommer = null, contenu = null, piece = null }) {
  const pleines = places.filter((p) => p.boite).length;
  return h("section", zonePiece({ class: `casier-2d${tiroir ? " tiroir" : ""}${haut ? " haut" : ""}`,
    style: `--colonnes:${colonnes};${couleur ? `--casier:${couleur};` : ""}${style}` }, piece),
    h("div", poigneePiece({ class: "casier-tete" }, piece), h("strong", {}, texteBrut(titre)), tags.map((t) => puce(t)),
      h("small", {}, `${pleines} / ${places.length}`),
      renommer ? h("button", { type: "button", class: "retirer-rack renommer", title: traduire(renommer.titre), "aria-label": `${traduire(renommer.titre)} : ${titre}`,
        onclick: renommer.action }, "✎") : null,
      retirer ? h("button", { type: "button", class: "retirer-rack", title: retirer.titre, "aria-label": `${traduire(retirer.titre)} : ${titre}`,
        onclick: retirer.action }, "×") : null),
    contenu || niveaux.map((n) => h("div", zonePiece({ class: "casier-niveau" }, n.piece),
      n.libelle ? h("span", poigneePiece({ class: "casier-repere", ...(n.titre ? { title: n.titre } : {}) }, n.piece), texteBrut(n.libelle)) : null,
      h("div", { class: "casier-places" }, n.places.map((p) => casePlan(p, gabarit))))));
}

function dessinerPlan(a) {
  $("vue").className = ["boite", "attente", "attente_form", "duplication_boites"].includes(ui.deplacement?.type)
    ? "destination" : "";
  const barre = h("div", { class: "barre-export" }, h("button", { onclick: () => ouvrirPlanUrgence(a.id),
    title: "Préparer les transferts en cas de panne" }, "🚨 Plan d'urgence"));
  const consigne = a.consigne_panne || a.contact_alarme || a.emplacement_cle
    ? h("div", { class: "bloc consigne-appareil" },
      a.alerte_maintenance ? h("p", { class: "alerte-urgence" },
        a.alerte_maintenance === "en_retard" ? `Maintenance en retard : ${window.formaterDateLocale(a.prochaine_maintenance)}`
          : `Maintenance à prévoir : ${window.formaterDateLocale(a.prochaine_maintenance)}`) : null,
      a.contact_alarme ? h("p", {}, `Contact alarme : ${a.contact_alarme}`) : null,
      a.emplacement_cle ? h("p", {}, `Clé : ${a.emplacement_cle}`) : null,
      a.consigne_panne ? h("p", {}, a.consigne_panne) : null,
      a.consigne_panne ? h("button", { onclick: () => imprimerConsigne(a) }, "Imprimer la consigne panne") : null) : null;
  barre.prepend(h("button", { onclick: () => imprimerPlanPorte(a), title: "Une feuille A4 à scotcher sur la porte" }, "🖨 Plan de porte A4"));
  barre.prepend(h("button", { class:"modifier-direct", onclick: () => editerAppareil(a), title: "Modifier les propriétés et la structure" }, "Modifier cet appareil"));
  barre.append(h("button", { class: "danger", title: "Supprimer cet appareil (après confirmation)", onclick: () => supprimerAppareil(a) }, "🗑 Supprimer"));
  const frigo = aTiroirs(a);
  if (a.genre !== "tiroirs" && etagesARacks(a).length)
    barre.prepend(h("button", { class: "ajouter-rack2d", onclick: () => dialogueAjoutRack(a) },
      frigo ? "＋ Ajouter un tiroir" : "＋ Ajouter un rack"));
  barre.prepend(h("div", { class: "plan-titre" }, h("h2", {}, texteBrut(a.nom)),
    h("span", {}, traduire(`${afficherTemperature(a.temperature)} · ${a.boites} boîte(s), ${a.places - a.boites} place(s) libre(s)`))));
  $("vue").replaceChildren(...[barre, consigne].filter(Boolean), a.genre === "tiroirs" ? planTiroirs(a)
    : h("div", { class: "meuble-2d" + (a.genre === "azote" ? " cuve" : frigo ? " etroit" : "") },
      a.blocs.map((bloc, k) => planEtage(a, bloc, a.etages[k], frigo)).reverse()));
}

/** Un étage vu de face : étagère ouverte (boîtes et objets), ou racks / tiroirs côte à côte. */
function planEtage(a, bloc, etage, frigo) {
  const plateau = plateauDe(a, bloc, etage);
  const casiers = plateau || !bloc.lignes.length ? []
    : bloc.lignes[0].groupes.map((_, i) => planCasier(a, bloc, etage, i, frigo)).filter(Boolean);
  if (!plateau && !casiers.length)   // le « vide » d'un combiné est la cloison entre le réfrigérateur et le congélateur
    return a.allure === "combine" ? h("div", { class: "cloison-2d", role: "separator" }) : null;
  const titre = titreBloc(bloc);
  const piece = etage && !a.description?.hierarchie_libre ? { piece: "etage", appareil: a.id, etage: etage.numero } : null;
  return h("section", zonePiece({ class: "etage-2d" }, piece), titre ? h("h3", poigneePiece({}, piece), terme(titre)) : null,
    plateau ? planPlateau(a, placesBloc(bloc), etage.numero, plateau)
      : h("div", { class: "etage-casiers", style: `--colonnes:${Math.max(1, ...casiers.map((c) => Number(c.style.getPropertyValue("--colonnes")) || 1))}` }, casiers));
}

function planCasier(a, bloc, etage, i, frigo) {
  const aRacks = etage?.disposition === "racks" && !a.description?.hierarchie_libre;
  const r = aRacks ? a.racks.find((x) => x.etage === etage.numero && x.position === i + 1) : null;
  if (aRacks && !r) {
    if (i >= (a.description?.etages?.[etage.numero - 1]?.racks || 0)) return null;
    const texte = frigo ? "Ajouter un tiroir" : "Ajouter un rack";
    return h("button", zonePiece({ type: "button", class: "rack-libre2d", "aria-label": `${traduire(texte)} — ${traduire("Étage")} ${etage.numero}, ${traduire("Place")} ${i + 1}`,
      onclick: () => dialogueAjoutRack(a, { etage: etage.numero, position: i + 1 }) }, { piece: "rack", appareil: a.id, etage: etage.numero, position: i + 1 }), h("b", {}, "+"), h("span", {}, texte));
  }
  const niveaux = bloc.lignes.map((l, k) => ({ libelle: l.libelle, places: (l.groupes[i] || []).filter(Boolean),
    piece: r && r.genre === "tiroirs" ? { piece: "tiroir", appareil: a.id, etage: r.etage, rack: r.position, tiroir: k + 1 } : null }))
    .filter((n) => n.places.length).reverse();
  if (!niveaux.length) return null;
  const places = niveaux.flatMap((n) => n.places), seul = niveaux.length === 1;
  const max = Math.max(...niveaux.map((n) => n.places.length));
  const tiroir = frigo && seul && r;
  // Un tiroir de frigo garde son nom s'il en a reçu un ; « Rack 2 » n'est qu'un nom de départ.
  const nom = r ? (tiroir ? r.nom.replace(/^(?:Rack|Tiroir|Drawer) (\d+)$/, (_, n) => `${traduire("Tiroir")} ${n}`) : termeFourni(r.nom))
    : termeFourni((bloc.entetes[i] || "").replace(/\s+/g, " ").trim());
  return casier2d({ titre: nom, places, tiroir, tags: r?.tags || [], couleur: r?.couleur, gabarit: a.gabarit_boite,
    haut: ["falcon", "etagere_falcon"].includes(r?.genre), piece: r ? { piece: "rack", id: r.id, appareil: a.id, etage: r.etage, position: r.position } : null,
    niveaux: seul ? [{ ...niveaux[0], libelle: "" }] : niveaux, colonnes: seul && max > 4 ? Math.max(3, Math.ceil(max / 3)) : max,
    retirer: r ? { titre: tiroir ? "Supprimer ce tiroir" : "Supprimer ce rack", action: () => supprimerRack(a.id, r.id) } : null });
}

/** Étagère ouverte vue de dessus : chaque objet occupe sa vraie surface ; ce qui est empilé s'écrit au-dessus. */
function planPlateau(a, places, numero, p) {
  const niveau = (o) => Number(o.champs?.niveau) || 0;
  const cle = `${a.id}:${numero}`, objets = Object.values(etat.objets_poses || {}).filter((o) => o.appareil === a.id && o.plateau === numero);
  const couvre = (o, c, r) => c >= o.colonne && c < o.colonne + o.largeur && r >= o.rangee && r < o.rangee + o.profondeur;
  const bouton = (o) => {
    const ici = { appareil: a.id, plateau: numero, colonne: o.colonne, rangee: o.rangee };
    const attributs = deposable(glissable({ type: "button", class: "case boite objet-2d" + (ui.objetPose === o.id ? " active" : "")
      + (window.Vue3D?.enAttente("objet_pose", o.id) ? " estompe" : ""), title: texteBrut(o.nom), onclick: () => ouvrirObjetPose(o.id) },
      { type: "objet_pose", id: o.id }),
      (x) => (x.type === "boite" && Boolean(Piles.essayer(etat, ici, { id: x.id })))
        || (x.type === "objet_pose" && x.id !== o.id && placeObjetPossible(ici, null, x.id)),
      (x) => (x.type === "boite" ? empilerBoite(x.id, ici) : poserObjet(x.id, ici)));
    return h("button", attributs, h("span", {}, texteBrut(o.nom)), o.quantite > 1 ? h("small", {}, `× ${o.quantite}`) : null);
  };
  // Ce qui est empilé s'écrit au-dessus, dans l'ordre où on le voit : le haut de la pile en premier.
  const empiles = (o) => Piles.elements(etat, cle).filter((x) => x.niveau > 0 && couvre(o, x.colonne, x.rangee)).reverse();
  const empile = (x) => x.type === "objet_pose" ? bouton(etat.objets_poses[x.id])
    : casePlan({ adresse: etat.boites[x.id]?.adresse, boite: x.id }, a.gabarit_boite, { appareil: a.id, plateau: numero, colonne: x.colonne, rangee: x.rangee });
  const poser = (o, contenu) => h("div", { class: "pile-2d", style: `grid-column:${o.colonne} / span ${o.largeur};`
    + `grid-row:${p.rangees - o.rangee - o.profondeur + 2} / span ${o.profondeur}` }, empiles(o).map(empile), contenu);
  const bases = objets.filter((o) => !niveau(o));
  const cases = bases.map((o) => poser(o, bouton(o)));
  for (let r = 1; r <= p.rangees; r++) for (let c = 1; c <= p.colonnes; c++) {
    if (bases.some((o) => couvre(o, c, r))) continue;
    cases.push(poser({ colonne: c, rangee: r, largeur: 1, profondeur: 1 }, casePlan(places[(r - 1) * p.colonnes + c - 1],
      a.gabarit_boite, { appareil: a.id, plateau: numero, colonne: c, rangee: r })));
  }
  return h("div", { class: "plateau-2d", style: `--colonnes:${p.colonnes}` }, cases);
}

async function ouvrirPlanUrgence(appareil) {
  try {
    const plan = await appel("/api/calcul", { calcul: "plan_urgence", parametres: { appareil } });
    Object.assign(ui, { urgence: plan, appareil, config: null, rangement: null, tableur: null,
      recherche: null, boite: null, tube: null, position: null, rapportPersonne: null,
      revueAnnuelle: null, statistiques: null });
    $("recherche").value = "";
    dessiner();
  } catch (e) { message(e.message, true); }
}

function dessinerUrgence() {
  const p = ui.urgence;
  const lignes = p.transferts.map((x) => [x.prioritaire ? "⚠" : "", x.contenu, x.origine,
    x.destination, x.appareil]);
  const imprimable = [
    h("h2", {}, `Plan d'urgence — ${p.nom}`),
    h("p", {}, `Température : ${afficherTemperature(p.temperature)}. ${p.boites} boîte(s) dans l'appareil source ; ${p.transferts.length} transfert(s) proposé(s).`),
    !p.temperature_connue ? h("p", { class: "alerte-urgence" }, "Température source inconnue : aucun transfert automatique proposé.") :
      p.appareils.length ? h("p", {}, `Appareils de même température avec place : ${p.appareils.join(", ")}.`) :
        h("p", { class: "alerte-urgence" }, "Aucun autre appareil de même température ne dispose de place."),
    p.empruntees ? h("p", { class: "aide" }, `${p.empruntees} boîte(s) prêtée(s) exclue(s) du transfert automatique.`) : null,
    p.transferts.length ? listePapier(lignes, ["Priorité", "Contenu", "Origine", "Destination", "Appareil"]) :
      h("p", {}, "Aucune boîte ne peut être transférée automatiquement."),
    p.sans_place.length ? h("div", { class: "alerte-urgence" },
      h("strong", {}, `${p.sans_place.length} boîte(s) sans destination dans les appareils compatibles`),
      listePapier(p.sans_place.map((x) => [x.contenu, x.origine]), ["Contenu", "Origine"])) : null,
    h("p", {}, "Après le transfert physique, enregistrez le plan pour mettre à jour l'inventaire."),
  ];
  $("vue").className = "plan-urgence";
  $("vue").replaceChildren(h("section", { class: "bloc" }, ...imprimable,
    h("div", { class: "actions" },
      h("button", { onclick: () => imprimer(`Plan d'urgence — ${p.nom}`,
        ...imprimable.filter(Boolean).map((el) => el.cloneNode(true))) }, "🖨 Imprimer le plan"),
      h("button", { class: "principal", disabled: !p.transferts.length, onclick: () => appliquerPlanUrgence() },
        "Enregistrer les transferts effectués"),
      h("button", { onclick: () => { ui.urgence = null; dessiner(); } }, "Retour à l'appareil"))));
}

function ouvrirEmprunts() {
  Object.assign(ui, { emprunts: true, urgence: null, recherche: null, config: null, rangement: null, tableur: null,
    boite: null, tube: null, position: null, appareil: null, rapportPersonne: null, revueAnnuelle: null,
    statistiques: null });
  $("recherche").value = "";
  dessiner();
}

function dessinerEmprunts() {
  const actifs = etat.emprunts.filter((e) => e.actif).sort((a, b) => Number(b.retard) - Number(a.retard)
    || String(a.retour_prevu || "9999-12-31").localeCompare(String(b.retour_prevu || "9999-12-31")));
  const ligne = (e) => {
    const b = etat.boites[e.objet], t = etat.tubes[e.objet];
    return h("li", { class: e.retard ? "emprunt-retard" : "" },
      h("strong", {}, texteBrut(e.nom)), ` — ${e.emprunteur}`,
      h("div", { class: "adresse" }, texteBrut(e.adresse)),
      e.adresse_origine && e.adresse_origine !== e.adresse
        ? h("div", { class: "adresse" }, `Emplacement d'origine : ${e.adresse_origine}`) : null,
      h("div", {}, e.retour_prevu ? `Retour prévu : ${window.formaterDateLocale(e.retour_prevu)}` : "Aucune date de retour prévue",
        e.retard ? " · En retard" : ""),
      h("div", { class: "actions" },
        b ? h("button", { onclick: () => ouvrirBoite(b.id) }, "Ouvrir la boîte")
          : t ? h("button", { onclick: () => ouvrirBoite(t.boite, t.id) }, "Ouvrir le tube") : null,
        h("button", { class: "principal", onclick: () => agir("rendre_emprunt", { emprunt: e.id }) }, "Enregistrer le retour")));
  };
  $("vue").className = "";
  $("vue").replaceChildren(h("section", { class: "bloc" },
    h("h2", {}, "Emprunts en cours"),
    actifs.length ? h("ul", { class: "liste" }, actifs.map(ligne)) : h("p", {}, "Aucun emprunt en cours."),
    h("button", { onclick: () => aller(null) }, "Retour à l'inventaire")));
}

function ouvrirSalleAttente() {
  Object.assign(ui, { salleAttente: true, attenteForm: null, deplacement: null, nouvelle: null,
    gabaritNouvelle: null,
    emprunts: false, urgence: null, statistiques: null, rapportPersonne: null, revueAnnuelle: null,
    config: null, rangement: null, tableur: null, recherche: null, boite: null, tube: null });
  $("recherche").value = "";
  dessiner();
}

function commencerAttente(item, formulaireAjout = false) {
  Object.assign(ui, { salleAttente: false, attenteForm: null, deplacement: {
    type: formulaireAjout ? "attente_form" : "attente", ligne: item.ligne, id: item.id,
    contenu: item.objet, tags: item.valeur || "" }, appareil: null, en3d: false,
    recherche: null, urgence: null, statistiques: null, rapportPersonne: null, revueAnnuelle: null,
    config: null, rangement: null, tableur: null, boite: null, tube: null, nouvelle: null,
    gabaritNouvelle: null });
  $("recherche").value = "";
  dessiner();
  message("Choisissez un appareil, puis une place libre dans son plan.");
}

function dessinerSalleAttente() {
  const items = etat.salle_attente || [];
  const liste = items.length ? h("ul", { class: "liste" }, items.map((item) => h("li", { class: "bloc" },
    h("strong", {}, texteBrut(item.objet)),
    h("div", { class: "adresse" }, [item.date, item.demandeur, item.commentaire].filter(Boolean).join(" · ")),
    item.valeur ? h("div", {}, "Tags : ", texteBrut(item.valeur)) : null,
    h("div", { class: "actions" },
      h("button", { class: "principal", onclick: () => commencerAttente(item) }, "Prendre en main · choisir une place"),
      h("button", { onclick: () => commencerAttente(item, true) }, "Vers le formulaire d'ajout"),
      h("button", { class: "danger", onclick: async () => {
        if (await confirmer("Retirer cet élément de la salle d'attente ?", [item.objet], "Retirer"))
          await agir("retirer_attente", { ligne: item.ligne, id: item.id });
      } }, "Retirer")))))
  : h("p", {}, "La salle d'attente est vide.");
  const formulaireAttente = formulaire(async (v) => {
    const elements = v.contenus.split(/\r?\n/).map((contenu) => contenu.trim()).filter(Boolean)
      .map((contenu) => ({ contenu, tags: v.tags, origine: "interface" }));
    if (!elements.length) return message("Saisissez au moins un contenu, un par ligne.", true);
    await agir("ajouter_attente", { elements, origine: "interface" });
  },
    champ("Contenu des boîtes (un par ligne)", h("textarea", { name: "contenus", rows: 3, required: true })),
    champBloc("Tags communs", selecteurPuces("tags", "", optionsTags(), { placeholder: "Choisir ou créer un tag…" })),
    h("div", { class: "actions" }, h("button", { class: "principal" }, "Ajouter à la salle d'attente")));
  $("vue").className = "";
  $("vue").replaceChildren(h("section", { class: "bloc" },
    h("h2", {}, `Salle d'attente · ${items.length}`),
    h("p", { class: "aide" }, "Les demandes proviennent de l'onglet Mouvements, de la commande IA ou d'un import. Prendre en main permet de choisir une place libre ; le formulaire permet d'ajouter des tags et un risque biologique."),
    h("div", { class: "actions" },
      h("label", { class: "bouton-fichier" }, "Importer CSV / Excel…", h("input", { type: "file", accept: ".csv,.xlsx,.xlsm", onchange: async (e) => {
        const fichier = e.target.files[0]; e.target.value = "";
        if (!fichier) return;
        if (fichier.size > 5_000_000) return message("Le fichier dépasse 5 Mo.", true);
        try {
          const lu = await appel("/api/calcul", { calcul: "lire_import_attente",
            parametres: { nom: fichier.name, contenu: await fichierEnBase64(fichier) } });
          if (await confirmer("Ajouter les éléments importés ?", [`${lu.elements.length} boîte(s) seront mises en attente.`], "Importer"))
            await agir("ajouter_attente", { elements: lu.elements, origine: `import ${fichier.name}` });
        } catch (erreur) { message(erreur.message, true); }
      } })),
      h("button", { onclick: () => aller(null) }, "Vue d'ensemble")),
    items.length ? liste : null,
    h("h3", {}, "Ajouter une demande"), formulaireAttente,
    h("datalist", { id: "liste-tags" }, etat.tags.map((t) => h("option", { value: t.nom })))));
}

async function appliquerPlanUrgence() {
  const p = ui.urgence;
  if (!p?.transferts.length) return;
  const ok = await confirmer("Les boîtes ont-elles déjà été transférées physiquement ?",
    p.transferts.map((x) => `${x.contenu} : ${x.origine} → ${x.destination}`),
    "Oui, enregistrer les transferts");
  if (!ok) return;
  const r = await agir("transfert_urgence", { empreinte: p.empreinte,
    deplacements: p.transferts.map((x) => ({ boite: x.boite, vers: x.destination })) });
  if (r?.applique) await ouvrirPlanUrgence(p.appareil);
}

function dessinerListe(titre, boites, tubes, portee = null) {
  $("vue").className = "";
  const entete = `${traduire(titre)} · ${boites.length}` + (tubes.length ? ` · ${traduire("Tubes")} : ${tubes.length}` : "");
  $("vue").replaceChildren(h("div", { class: "bloc" },
    portee ? barreExport(portee, () => imprimerListe(entete, boites, tubes)) : null,
    h("h3", {}, entete),
    h("ul", { class: "liste" },
      boites.map((b) => h("li", { class: "resultat" }, h("button", { title: b.remarques ? texteBrut(b.remarques) : null, onclick: () => ouvrirBoite(b.id) },
        h("span", { class: "adresse" }, texteBrut(b.adresse)), ` ${b.contenu} `, b.tags.map((t) => puce(t)), b.remarques ? iconeInterface("📝") : null),
        boutonReveler(b.id))),
      tubes.map((t) => h("li", { class: "resultat" }, h("button", { title: t.notes ? texteBrut(t.notes) : null, onclick: () => ouvrirBoite(t.boite, t.id) },
        h("span", { class: "adresse" }, texteBrut(t.adresse)), texteBrut(` ${t.nom} (${t.type ? termeFourni(t.type) : traduire("tube")})`),
        petitsTrouves(t),
        t.notes ? iconeInterface("📝") : null,
        t.genealogie ? h("span", { class: "badge-genealogie" }, " ↳ descendant de la correspondance") : null),
        etat.boites[t.boite] ? boutonReveler(t.boite, t.id) : null)))));
}

/** « › ALQ-01.07 » : le petit tube du Falcon qui porte le nom cherché. */
function petitsTrouves(t) {
  const petits = ui.recherche?.tubes.find((x) => x.id === t.id)?.microtubes;
  return petits?.length ? h("b", { class: "petit-trouve" }, texteBrut(` › ${petits.slice(0, 3).map((m) => m.nom).join(", ")}${petits.length > 3 ? "…" : ""}`)) : null;
}

function boutonReveler(boite, tube = null) {
  return h("button", { type: "button", class: "reveler-3d", title: "Montrer sa position dans la 3D",
    onclick: () => revelerEn3D(boite, tube) }, "📍 Voir en 3D");
}

function dessinerResultats() {
  const texte = $("recherche").value.trim();
  const boitesSource = ui.recherche ? ui.recherche.boites.map((b) => etat.boites[b.id]).filter(Boolean)
    : Object.values(etat.boites);
  const tubesSource = ui.recherche ? ui.recherche.tubes.map((t) => etat.tubes[t.id]).filter(Boolean)
    : Object.values(etat.tubes);
  const tubes = tubesSource.filter((t) => filtreTube(t, etat.boites[t.boite]));
  const boitesAvecTubes = new Set(tubes.map((t) => t.boite));
  const filtreTubeActif = Boolean(ui.filtres.type || ui.filtres.souche || ui.filtres.resistance
    || ui.filtres.lignee || ui.filtres.statut || ui.filtres.lien
    || ui.filtres.inclureAnciens || ui.filtres.date);
  const boites = boitesSource.filter((b) => filtreCommunBoite(b) && correspond(b)
    && (!ui.risquesSeulement || b.risque || boitesAvecTubes.has(b.id))
    && (!filtreTubeActif || boitesAvecTubes.has(b.id))
    && (!ui.filtres.precieux || b.precieuse || boitesAvecTubes.has(b.id)));
  const titre = ui.risquesSeulement ? "Échantillons à risque biologique"
    : ui.tags.size || ui.tagsExclus.size || ui.modePersonnel ? "Boîtes portant ces tags" : "Résultats";
  const portee = texte ? { q: texte } : ui.tags.size === 1 && !ui.tagsExclus.size && !ui.modePersonnel
    ? { tag: [...ui.tags][0] } : null;
  dessinerListe(titre, boites, tubes, portee);
  if (ui.recherche?.objets_poses?.length && !filtreTubeActif && !ui.filtres.precieux) {
    $("vue").append(h("section", { class: "bloc" }, h("h3", {}, traduire("Objets posés")),
      h("ul", { class: "liste" }, ui.recherche.objets_poses.map((o) => h("li", {},
        h("button", { onclick: () => { aller(o.appareil); ouvrirObjetPose(o.id); } },
          h("span", { class: "adresse" }, texteBrut(o.adresse)), " ", texteBrut(o.nom)))))));
  }
}

// --- Fiche (panneau de droite) ------------------------------------------------

function champ(libelle, element) {
  return h("label", {}, libelle, element);
}
/** Comme champ(), pour un groupe de choix (pastilles) : pas de <label> englobant. */
function champGroupe(libelle, element) {
  return h("div", { class: "champ-groupe" }, h("span", { class: "champ-groupe-titre" }, traduire(libelle)), element);
}

function formulaire(envoyer, ...contenu) {
  return h("form", { onsubmit: (e) => { e.preventDefault(); envoyer(Object.fromEntries(new FormData(e.target))); } },
    ...contenu);
}

// --- Sélecteur à puces (tags, risques) -----------------------------------------
// Puces choisies + champ de saisie ; la liste déroulante propose les valeurs existantes
// (y compris les anciennes) et « Créer … » pour une valeur nouvelle. La valeur envoyée
// au formulaire est le texte habituel « a, b, c », dans un champ caché.

const RISQUES_COURANTS = ["Classe 1", "Classe 2", "Classe 3", "OGM", "Virus", "Lentivirus", "AAV",
  "Bactérie", "Échantillon humain", "Prion", "Toxique", "Radioactif"];

function separerListe(texte) {
  return String(texte || "").split(",").map((x) => x.trim()).filter(Boolean);
}

function optionsTags() {
  const conf = etat.configuration?.tags || [];
  const vus = new Set();
  const options = [];
  for (const t of [...etat.tags, ...conf]) {
    const cle = t.nom.toLocaleLowerCase();
    if (vus.has(cle)) continue;
    vus.add(cle);
    options.push({ valeur: t.nom, couleur: t.couleur, groupe: t.categorie || "Tags",
      ancien: t.etat && t.etat !== "actif" });
  }
  // Les microtubes et les puits sont enregistrés avec leur contenant.
  const ajouter = (tags) => {
    for (const valeur of tags || []) {
      const cle = valeur.toLocaleLowerCase();
      if (vus.has(cle)) continue;
      vus.add(cle);
      options.push({ valeur, groupe: "Tags" });
    }
  };
  for (const t of Object.values(etat.tubes)) if (t.champs?.personnel_microtubes)
    for (const m of CryoTableauBoite.microtubes(t)) ajouter(m.tags);
  for (const o of Object.values(etat.objets_poses || {}))
    for (const d of Object.values(o.champs?.puits_details || {})) ajouter(d.tags);
  return options;
}

function modifierTags(nom, tags, enregistrer) {
  const d = h("dialog", { class: "dialogue-objet-pose dialogue-tags", onclose: () => d.remove() });
  const valider = h("button", { class: "principal" }, "Enregistrer");
  d.append(formulaire(async (v) => {
    if (valider.disabled) return;
    valider.disabled = true;
    const choix = separerListe(v.tags);
    if (JSON.stringify(choix) === JSON.stringify(tags) || (await enregistrer(choix))?.applique) d.close();
    valider.disabled = false;
  }, h("h3", {}, traduire("Tags"), " · ", texteBrut(nom)),
  selecteurPuces("tags", tags, optionsTags(), { placeholder: "Choisir ou créer un tag…" }),
  h("div", { class: "actions" }, h("button", { type: "button", onclick: () => d.close() }, "Annuler"), valider)));
  document.body.append(d);
  d.showModal();
  d.querySelector(".selecteur-saisie").focus();
}

function optionsRisques() {
  const vus = new Map();
  const ajouter = (r, groupe) => {
    for (const v of separerListe(r)) if (!vus.has(v.toLocaleLowerCase())) vus.set(v.toLocaleLowerCase(), { valeur: v, groupe });
  };
  Object.values(etat.boites || {}).forEach((b) => ajouter(b.risque, "Déjà utilisés"));
  Object.values(etat.tubes || {}).forEach((t) => ajouter(t.risque, "Déjà utilisés"));
  RISQUES_COURANTS.forEach((r) => ajouter(r, "Suggestions"));
  return [...vus.values()];
}

function selecteurPuces(nom, valeurs, options, { placeholder = "Ajouter…", couleurs = true } = {}) {
  let choisies = [...new Set(separerListe(Array.isArray(valeurs) ? valeurs.join(",") : valeurs))];
  let actif = -1;
  const cache = h("input", { type: "hidden", name: nom });
  const saisie = h("input", { class: "selecteur-saisie", type: "text", autocomplete: "off", placeholder,
    role: "combobox", "aria-expanded": "false", "aria-autocomplete": "list" });
  const liste = h("div", { class: "selecteur-liste", role: "listbox", hidden: true });
  const zone = h("div", { class: "selecteur-zone" }, saisie);
  const racine = h("div", { class: "selecteur-puces" }, zone, liste, cache);
  const couleur = (v) => couleurs ? options.find((o) => o.valeur === v)?.couleur : null;

  const synchroniser = () => {
    cache.value = choisies.join(", ");
    zone.querySelectorAll(".puce-choisie").forEach((el) => el.remove());
    saisie.before(...choisies.map((v) => h("span", { class: "puce puce-choisie",
      style: couleur(v) ? `background:${couleur(v)};color:${contrasteCouleur(couleur(v))}` : null },
      texteBrut(v), h("button", { type: "button", class: "puce-retirer", "aria-label": `Retirer ${v}`,
        onclick: (e) => { e.stopPropagation(); choisies = choisies.filter((x) => x !== v); synchroniser(); saisie.focus(); } }, "×"))));
  };
  const ajouter = (v) => {
    v = String(v || "").trim().replace(/,/g, " ");
    if (v && !choisies.some((x) => x.toLocaleLowerCase() === v.toLocaleLowerCase())) choisies.push(v);
    saisie.value = "";
    actif = -1;
    synchroniser();
    afficher();
    saisie.focus();
  };
  const afficher = () => {
    const q = saisie.value.trim().toLocaleLowerCase();
    const pris = new Set(choisies.map((x) => x.toLocaleLowerCase()));
    const trouves = options.filter((o) => !pris.has(o.valeur.toLocaleLowerCase()) &&
      (!q || o.valeur.toLocaleLowerCase().includes(q))).slice(0, 60);
    const exact = options.some((o) => o.valeur.toLocaleLowerCase() === q) || pris.has(q);
    const lignes = [];
    let groupe = null;
    const entrees = [];
    for (const o of trouves) {
      if (o.groupe !== groupe) { groupe = o.groupe; lignes.push(h("div", { class: "selecteur-groupe" }, terme(groupe))); }
      const el = h("div", { class: "selecteur-option", role: "option",
        onpointerdown: (e) => { e.preventDefault(); ajouter(o.valeur); } },
        o.couleur ? h("i", { class: "pastille", style: `background:${o.couleur}` }) : null,
        h("span", {}, texteBrut(o.valeur)), o.ancien ? h("small", {}, "ancien") : null);
      entrees.push(el);
      lignes.push(el);
    }
    if (q && !exact) {
      const el = h("div", { class: "selecteur-option creer", role: "option",
        onpointerdown: (e) => { e.preventDefault(); ajouter(saisie.value); } },
        h("span", {}, "＋ ", traduire("Créer"), " « ", texteBrut(saisie.value.trim()), " »"));
      if (trouves.length) { entrees.push(el); lignes.push(el); } else { entrees.unshift(el); lignes.unshift(el); }
    }
    if (!lignes.length) lignes.push(h("div", { class: "selecteur-vide" }, "Aucune autre valeur : tapez pour créer"));
    liste.replaceChildren(...lignes);
    actif = Math.min(actif, entrees.length - 1);
    entrees.forEach((el, i) => el.classList.toggle("actif", i === actif));
    racine._entrees = entrees;
    liste.hidden = false;
    if (flottante()) {
      liste.popover = "manual";
      if (!liste.matches(":popover-open")) liste.showPopover();
    }
    placer();
    window.addEventListener("scroll", suivre, true);
    window.addEventListener("resize", suivre);
    saisie.setAttribute("aria-expanded", "true");
  };
  // La liste flotte au-dessus de tout (une fenêtre qui défile la couperait sinon). Dans la couche
  // supérieure du navigateur, sa position se compte depuis l'écran : un panneau animé ne la décale plus.
  const flottante = () => Boolean(liste.showPopover) && !racine.closest(".dialogue-tags");
  const placer = () => {
    const r = zone.getBoundingClientRect();
    const bas = window.innerHeight - r.bottom - 8;
    const haut = r.top - 8;
    const versLeHaut = bas < 180 && haut > bas;
    liste.style.left = `${r.left}px`;
    liste.style.width = `${r.width}px`;
    liste.style.maxHeight = `${Math.max(120, Math.min(260, versLeHaut ? haut : bas))}px`;
    liste.style.top = versLeHaut ? "" : `${r.bottom + 4}px`;
    liste.style.bottom = versLeHaut ? `${window.innerHeight - r.top + 4}px` : "";
  };
  const masquer = () => {
    window.removeEventListener("scroll", suivre, true);
    window.removeEventListener("resize", suivre);
    if (liste.popover && liste.isConnected && liste.matches(":popover-open")) liste.hidePopover();
    liste.hidden = true; actif = -1; saisie.setAttribute("aria-expanded", "false");
  };
  // Le panneau défile : la liste reste collée à son champ.
  const suivre = (e) => { if (!racine.isConnected) masquer(); else if (e.target !== liste) placer(); };

  saisie.addEventListener("focus", afficher);
  saisie.addEventListener("input", () => {
    actif = saisie.value.trim() ? 0 : -1;
    // Un texte tapé mais pas encore validé part quand même avec le formulaire.
    cache.value = [...choisies, saisie.value.trim().replace(/,/g, " ")].filter(Boolean).join(", ");
    afficher();
  });
  saisie.addEventListener("blur", () => setTimeout(() => {
    if (!saisie.isConnected || document.activeElement === saisie) return;
    if (saisie.value.trim()) ajouter(saisie.value);
    masquer();
  }, 120));
  saisie.addEventListener("keydown", (e) => {
    const entrees = racine._entrees || [];
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (liste.hidden) afficher();
      actif = Math.max(0, Math.min(entrees.length - 1, actif + (e.key === "ArrowDown" ? 1 : -1)));
      entrees.forEach((el, i) => el.classList.toggle("actif", i === actif));
      entrees[actif]?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" || e.key === "," || e.key === "Tab") {
      if (e.key === "Tab" && !saisie.value.trim()) return;
      if (e.key !== "Tab" || saisie.value.trim()) e.preventDefault();
      if (actif >= 0 && entrees[actif]) entrees[actif].dispatchEvent(new Event("pointerdown"));
      else if (saisie.value.trim()) ajouter(saisie.value);
    } else if (e.key === "Backspace" && !saisie.value && choisies.length) {
      choisies.pop();
      synchroniser();
      afficher();
    } else if (e.key === "Escape" && !liste.hidden) {
      e.stopPropagation();
      masquer();
    }
  });
  zone.addEventListener("click", () => saisie.focus());
  synchroniser();
  return racine;
}

function champBloc(libelle, element) {
  return h("div", { class: "champ-bloc" }, h("span", { class: "champ-titre" }, libelle), element);
}

const champTags = (valeurs, nom = "tags") =>
  champBloc("Tags", selecteurPuces(nom, valeurs, optionsTags(), { placeholder: "Choisir ou créer un tag…" }));
const champRisques = (valeur, nom = "risque") =>
  champBloc("Risques biologiques", selecteurPuces(nom, valeur, optionsRisques(),
    { placeholder: "Aucun · choisir ou créer…", couleurs: false }));

async function lirePhotoReduite(fichier) {
  if (!fichier || !fichier.type.startsWith("image/")) throw new Error(traduire("Choisissez un fichier image."));
  if (typeof createImageBitmap !== "function") throw new Error(traduire("Ce navigateur ne peut pas lire cette image."));
  const image = await createImageBitmap(fichier);
  try {
    let echelle = Math.min(1, 1800 / Math.max(image.width, image.height));
    let qualite = 0.86;
    for (let essai = 0; essai < 10; essai += 1) {
      const toile = document.createElement("canvas");
      toile.width = Math.max(1, Math.round(image.width * echelle));
      toile.height = Math.max(1, Math.round(image.height * echelle));
      toile.getContext("2d").drawImage(image, 0, 0, toile.width, toile.height);
      const blob = await new Promise((resolve) => toile.toBlob(resolve, "image/jpeg", qualite));
      if (blob && blob.size <= 1_500_000) {
        return await new Promise((resolve, reject) => {
          const lecteur = new FileReader();
          lecteur.onload = () => resolve(lecteur.result);
          lecteur.onerror = () => reject(new Error(traduire("La photo n'a pas pu être lue.")));
          lecteur.readAsDataURL(blob);
        });
      }
      if (qualite > 0.56) qualite -= 0.1;
      else echelle *= 0.78;
    }
  } finally {
    image.close?.();
  }
  throw new Error(traduire("La photo reste trop volumineuse après compression."));
}

async function chargerPhotoBoite(id) {
  if (photosBoitesCache.has(id) || photosBoitesEnChargement.has(id)) return;
  photosBoitesEnChargement.add(id);
  if (ui.boite === id) dessiner();
  try {
    const resultat = await appel(`/api/photo-boite?id=${encodeURIComponent(id)}`);
    if (resultat.revision !== etat?.revision) {
      await charger();
      return;
    }
    if (resultat.photo) photosBoitesCache.set(id, resultat.photo);
    else throw new Error(traduire("La photo de cette boîte est introuvable."));
  } catch (e) {
    message(e.message || traduire("La photo n'a pas pu être chargée."), true);
  } finally {
    photosBoitesEnChargement.delete(id);
    if (ui.boite === id) dessiner();
  }
}

async function enregistrerPhotoBoite(id, fichier) {
  try {
    const photo = fichier ? await lirePhotoReduite(fichier) : "";
    const resultat = await agir("modifier_photo_boite", { boite: id, photo });
    if (resultat?.applique) {
      if (photo) photosBoitesCache.set(id, photo);
      else photosBoitesCache.delete(id);
      if (ui.boite === id) dessiner();
    }
  } catch (e) {
    message(e.message || traduire("La photo n'a pas pu être enregistrée."), true);
  }
}

function panneauPhotoBoite(b) {
  if (!b.photo_disponible) photosBoitesCache.delete(b.id);
  const photo = photosBoitesCache.get(b.id);
  const enChargement = photosBoitesEnChargement.has(b.id);
  return h("section", { class: "bloc photo-boite" },
    h("h3", {}, traduire("Photo du couvercle ou de l'intérieur")),
    h("p", { class: "aide" }, traduire("La photo est conservée dans le classeur de l'inventaire. JPEG, PNG ou WebP ; compression automatique.")),
    photo ? h("img", { class: "photo-boite-image", src: photo, alt: traduire("Photo du couvercle ou de l'intérieur") }) : null,
    b.photo_disponible && !photo ? h("button", { type: "button", disabled: enChargement || null,
      onclick: () => chargerPhotoBoite(b.id) }, enChargement ? traduire("Chargement…") : traduire("Afficher la photo")) : null,
    h("div", { class: "actions" },
      h("label", { class: "bouton-fichier" },
        traduire(b.photo_disponible ? "Remplacer la photo" : "Ajouter une photo"),
        h("input", { type: "file", accept: "image/*", onchange: async (e) => {
          const fichier = e.target.files?.[0];
          e.target.value = "";
          if (fichier) await enregistrerPhotoBoite(b.id, fichier);
        } })),
      b.photo_disponible ? h("button", { type: "button", class: "danger", onclick: () => enregistrerPhotoBoite(b.id, "") },
        traduire("Supprimer la photo")) : null));
}

async function chargerPhotoAppareil(id) {
  if (photosAppareilsCache.has(id) || photosAppareilsEnChargement.has(id)) return;
  photosAppareilsEnChargement.add(id);
  dessiner();
  try {
    const resultat = await appel(`/api/photo-appareil?id=${encodeURIComponent(id)}`);
    if (resultat.revision !== etat?.revision) {
      await charger();
      return;
    }
    if (resultat.photo) photosAppareilsCache.set(id, resultat.photo);
    else throw new Error(traduire("La photo de cet appareil est introuvable."));
  } catch (e) {
    message(e.message || traduire("La photo n'a pas pu être chargée."), true);
  } finally {
    photosAppareilsEnChargement.delete(id);
    dessiner();
  }
}

async function enregistrerPhotoAppareil(id, fichier) {
  try {
    const photo = fichier ? await lirePhotoReduite(fichier) : "";
    const resultat = await agir("modifier_photo_appareil", { appareil: id, photo });
    if (resultat?.applique) {
      if (photo) photosAppareilsCache.set(id, photo);
      else photosAppareilsCache.delete(id);
      dessiner();
    }
  } catch (e) {
    message(e.message || traduire("La photo n'a pas pu être enregistrée."), true);
  }
}

function panneauPhotoAppareil(appareil) {
  if (!appareil.photo_disponible) photosAppareilsCache.delete(appareil.id);
  const photo = photosAppareilsCache.get(appareil.id);
  const enChargement = photosAppareilsEnChargement.has(appareil.id);
  return h("section", { class: "bloc photo-boite" },
    h("h3", {}, traduire("Photo de l'appareil")),
    h("p", { class: "aide" }, traduire("La photo de l'appareil est conservée dans le classeur de l'inventaire.")),
    photo ? h("img", { class: "photo-boite-image", src: photo, alt: traduire("Photo de l'appareil") }) : null,
    appareil.photo_disponible && !photo ? h("button", { type: "button", disabled: enChargement || null,
      onclick: () => chargerPhotoAppareil(appareil.id) },
      enChargement ? traduire("Chargement…") : traduire("Afficher la photo")) : null,
    h("div", { class: "actions" },
      h("label", { class: "bouton-fichier" },
        traduire(appareil.photo_disponible ? "Remplacer la photo" : "Ajouter une photo"),
        h("input", { type: "file", accept: "image/*", onchange: async (e) => {
          const fichier = e.target.files?.[0];
          e.target.value = "";
          if (fichier) await enregistrerPhotoAppareil(appareil.id, fichier);
        } })),
      appareil.photo_disponible ? h("button", { type: "button", class: "danger",
        onclick: () => enregistrerPhotoAppareil(appareil.id, "") }, traduire("Supprimer la photo")) : null));
}

const fermer = () => h("button", { class: "fermer", "aria-label": "Fermer",
  onclick: () => { fermerFiche(); dessiner(); } }, "✕");

// --- Largeur de la fiche : la 3D cède de la place à la colonne de droite ---------------------------
// Poignée à glisser entre la vue et la fiche, flèches au clavier, et un bouton « agrandir ».
const CLE_LARGEUR_FICHE = "cryotheque-largeur-fiche";
const LARGEUR_FICHE_NORMALE = 400;

function largeurFicheMax() {
  const main = document.querySelector("main");
  return Math.max(LARGEUR_FICHE_NORMALE, (main?.clientWidth || 1200) - 280);
}

function reglerLargeurFiche(largeur, memoriser = true) {
  const l = Math.round(Math.max(320, Math.min(largeurFicheMax(), largeur)));
  // Boîte ouverte : sa colonne a sa propre largeur (large par défaut, la boîte en garde le minimum).
  const boite = Boolean(ui.boite && document.querySelector("#fiche > .boite-entete"));
  document.documentElement.style.setProperty(boite ? "--largeur-fiche-boite" : "--largeur-fiche", `${l}px`);
  if (memoriser) localStorage.setItem(boite ? CLE_LARGEUR_FICHE + "-boite" : CLE_LARGEUR_FICHE, String(l));
  $("poignee-fiche")?.setAttribute("aria-valuenow", String(l));
  document.body.classList.toggle("fiche-large", l > 560);
  return l;
}

function largeurFiche() {
  const fiche = $("fiche");
  if (ui.boite && fiche?.querySelector(":scope > .boite-entete")) return fiche.getBoundingClientRect().width;
  return parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--largeur-fiche")) || LARGEUR_FICHE_NORMALE;
}
{ const l = Number(localStorage.getItem(CLE_LARGEUR_FICHE + "-boite"));
  if (l > 0) document.documentElement.style.setProperty("--largeur-fiche-boite", `${l}px`); }

/** Les éléments de la fiche, tableaux imbriqués compris, sans les vides. */
function aplatirFiche(contenu) {
  return [contenu].flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false);
}
// La largeur se règle uniquement avec la poignée (glisser, flèches, double-clic pour revenir à 400 px) :
// l'ancien bouton « agrandir / réduire » de la fiche a été retiré.

function installerPoigneeFiche() {
  const poignee = $("poignee-fiche");
  if (!poignee || poignee.dataset.pret) return;
  poignee.dataset.pret = "1";
  const memorisee = Number(localStorage.getItem(CLE_LARGEUR_FICHE));
  if (memorisee) reglerLargeurFiche(memorisee, false);
  poignee.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    poignee.setPointerCapture(e.pointerId);
    document.body.classList.add("redimensionne-fiche");
    const droite = document.querySelector("main").getBoundingClientRect().right - 12;
    const bouger = (ev) => reglerLargeurFiche(droite - ev.clientX, false);
    const finir = () => {
      poignee.removeEventListener("pointermove", bouger);
      document.body.classList.remove("redimensionne-fiche");
      reglerLargeurFiche(largeurFiche());
      dessinerFiche();
    };
    poignee.addEventListener("pointermove", bouger);
    poignee.addEventListener("pointerup", finir, { once: true });
    poignee.addEventListener("pointercancel", finir, { once: true });
  });
  poignee.addEventListener("dblclick", () => { reglerLargeurFiche(LARGEUR_FICHE_NORMALE); dessinerFiche(); });
  poignee.addEventListener("keydown", (e) => {
    const pas = e.shiftKey ? 80 : 24;
    if (e.key === "ArrowLeft") reglerLargeurFiche(largeurFiche() + pas);
    else if (e.key === "ArrowRight") reglerLargeurFiche(largeurFiche() - pas);
    else return;
    e.preventDefault();
  });
}

function dessinerFiche() {
  const boiteDialogue = $("boite-dialogue");
  if (ui.nouvelle) {
    $("fiche").hidden = true;
    // Déjà ouvert pour cette place : ne pas le reconstruire. Sinon chaque rafraîchissement de l'écran
    // ramenait le dialogue à l'étape 1 et effaçait le choix en cours (« ça recharge, ça n'ouvre rien »).
    if (boiteDialogue.open && boiteDialogue.dataset.adresse === ui.nouvelle) return;
    boiteDialogue.dataset.adresse = ui.nouvelle;
    afficherDialogueNouvelleBoite(boiteDialogue);
    return;
  }
  if (boiteDialogue.open) boiteDialogue.close();
  let contenu = null;
  if (ui.salleAttente) contenu = null;
  else if (ui.corbeille) contenu = ficheCorbeille();
  else if (ui.boite) contenu = enTelephone() ? ModeTelephone.fiche(etat.boites[ui.boite]) : ficheBoite(etat.boites[ui.boite]);
  else if (ui.objetPose && etat.objets_poses?.[ui.objetPose]) contenu = ficheObjetPose(etat.objets_poses[ui.objetPose]);
  installerPoigneeFiche();
  $("fiche").hidden = !contenu;
  $("poignee-fiche").hidden = !contenu;
  if (contenu) {
    // Garder la position de lecture : la fiche est redessinée à chaque changement.
    const cle = ui.corbeille ? "corbeille" : ui.boite || ui.objetPose || "";
    const defilement = $("fiche").dataset.cle === cle ? $("fiche").scrollTop : 0;
    $("fiche").dataset.cle = cle;
    // La fiche peut contenir des groupes d'éléments : on les aplatit, sinon le navigateur
    // afficherait « [object HTMLDivElement] » à la place de la grille.
    const croix = enTelephone() && ui.boite ? [] : [fermer()];    // la fiche du téléphone a son bouton Retour
    $("fiche").replaceChildren(...croix, ...aplatirFiche(contenu));
    $("fiche").scrollTop = defilement;
  }
}

/** Dessins vectoriels fixes (aucune donnée de l'utilisateur dedans). */
const PICTO_FALCON = (() => {
  // Quatre tubes Falcon 50 mL couchés : pointe conique, corps gradué, gros bouchon bleu strié.
  const tube = (y) => `<path d="M4 ${y + 4.5} L13 ${y} H45 V${y + 9} H13 Z" fill="#fff"/>` +
    `<path d="M19 ${y} v3.2 M25 ${y} v3.2 M31 ${y} v3.2 M37 ${y} v3.2" stroke-width=".8"/>` +
    `<rect x="22" y="${y + 4.4}" width="17" height="3.4" rx=".6" fill="#e2e8f0" stroke-width=".6"/>` +
    `<rect x="45" y="${y - 1.2}" width="12" height="11.4" rx="2" fill="#2563eb"/>` +
    `<path d="M48 ${y - 1.2} v11.4 M51 ${y - 1.2} v11.4 M54 ${y - 1.2} v11.4" stroke="#1e3a8a" stroke-width=".7"/>`;
  return `<svg viewBox="0 0 62 62" width="56" height="56"><g stroke="#475569" stroke-width="1.1" stroke-linejoin="round">` +
    [6, 19, 32, 45].map(tube).join("") + "</g></svg>";
})();
const PICTO_LAMES = (() => {
  // Boîte à lames ouverte : des lames debout dans leurs fentes, partie dépolie blanche en haut.
  const lame = (x) => `<rect x="${x}" y="7" width="4.2" height="38" rx=".8" fill="#d6ebf3"/>` +
    `<rect x="${x}" y="7" width="4.2" height="11" rx=".8" fill="#ffffff"/>`;
  return `<svg viewBox="0 0 62 62" width="56" height="56"><g stroke="#64748b" stroke-width=".8">` +
    `<rect x="5" y="15" width="52" height="40" rx="3" fill="#e2e8f0" stroke="#475569" stroke-width="1.3"/>` +
    [9, 16, 23, 30, 37, 44, 51].map((x) => lame(x - 1)).join("") +
    `<rect x="5" y="31" width="52" height="24" rx="3" fill="#cbd5e1" stroke="#475569" stroke-width="1.3"/>` +
    `<path d="M10 43 H52" stroke="#94a3b8"/></g></svg>`;
})();
function pictoDessine(classe, svg) {
  const el = h("span", { class: `gabarit-picto ${classe}`, "aria-hidden": "true" });
  el.innerHTML = svg;
  return el;
}

function pictogrammeGabarit(g) {
  if (["GB11", "GB13", "GBL100"].includes(g.id) || (g.types?.length && g.types.every((t) => /lame|slide/i.test(t))))
    return pictoDessine("lame-picto", PICTO_LAMES);
  if (g.id === "GB12") return h("span", { class: "gabarit-picto sachet-picto", "aria-hidden": "true" }, h("i"));
  if (g.genre === "grille" || g.genre === "compartiments") {
    const colonnes = g.genre === "grille" ? Math.max(1, g.colonnes || 1) : Math.min(4, g.capacite || 4);
    const compte = g.genre === "grille" ? Math.min(100, (g.lignes || 1) * colonnes) : g.capacite || 12;
    return h("span", { class: "gabarit-picto grille-picto", "aria-hidden": "true",
      style: `--gabarit-colonnes:${colonnes}` }, Array.from({ length: compte }, () => h("i")));
  }
  if (g.id === "GB10" || g.horizontal) return pictoDessine("falcon-picto", PICTO_FALCON);
  return h("span", { class: "gabarit-picto libre-picto", "aria-hidden": "true" }, h("i"), h("i"), h("i"));
}

// Les familles regroupent les gabarits existants sans changer leurs identifiants Excel.
const FAMILLES_BOITES = [
  ["grille", "Boîte à grille", "boite-grille", ["GB01", "GB02", "GB03", "GB04", "GB05"]],
  ["falcon", "Boîte à Falcon", "boite-falcon", ["GBF15", "GB15", "GB14"]],
  ["couche", "Falcon couchés", "boite-falcon-couches", ["GB10"]],
  ["falcon-tubes", "Falcon de microtubes", "falcon-50", ["GBF50"]],
  ["lames", "Boîte à lames", "boite-lames", ["GB11", "GB13", "GBL100"]],
  ["fermee", "Boîte fermée ou carton", "boite-fermee", ["GB08"]],
  ["portoir", "Portoir ouvert", "portoir-ouvert", ["GB16"]],
  ["cannes", "Portoir à cannes", "portoir-azote", ["GB09"]],
  ["pcr", "Portoir PCR", "portoir-pcr", ["GB17"]],
  ["plaque", "Plaque", "plaques", ["GB06", "GB19", "GB20", "GB21", "GB22", "GB23", "GB24", "GB25"]],
  ["sachet", "Sachet", "sachet", ["GB12"]],
];

/** Formats retirés des choix ; les boîtes déjà rangées avec eux restent lues et affichées. */
const FORMATS_RETIRES = ["GB07", "GB18"];

/** « Boîte à grille 4 » : le nom de la famille suivi du premier numéro que personne n'a pris. */
function nomBoiteParDefaut(famille) {
  const base = traduire(famille?.nom || "Boîte");
  const motif = new RegExp(`^${base.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} (\\d+)$`);
  const pris = Object.values(etat.boites || {}).reduce((m, b) => Math.max(m, Number(motif.exec(b.contenu || "")?.[1] || 0)), 0);
  return `${base} ${pris + 1}`;
}

function afficherDialogueNouvelleBoite(dialogue) {
  const adresse = ui.nouvelle, attente = ui.attenteForm;
  const autorises = formatsPlace(adresse);
  // Seulement les formats du commerce : plus de gabarits d'équipe (les formats « sur mesure » déjà
  // créés restent valables pour leurs boîtes, mais ne sont plus proposés ; on règle lignes et colonnes).
  const formatStandard = (id) => /^GB(?:0[1-9]|1\d|2[0-5]|L100|F15|F50)$/.test(id) && !FORMATS_RETIRES.includes(id);
  const gabarits = (etat.configuration?.gabarits_boites || []).filter((g) => formatStandard(g.id)
    && !["GB08","GB09","GBF50"].includes(g.id) && (!autorises || autorises.includes(g.id)));
  if (!gabarits.length) {
    dialogue.replaceChildren(h("p", {}, "Aucun format compatible avec cette place."),
      h("button", { onclick: () => { ui.nouvelle = null; dessiner(); } }, traduire("Fermer")));
    return;
  }
  // Le format demandé peut manquer (inventaire plus ancien, place trop basse) : on reste alors dans sa
  // famille. Sans cela, une boîte à Falcon demandée ouvrait la fiche de la boîte à grille.
  const famille0 = FAMILLES_BOITES.find((f) => f[3].includes(ui.gabaritNouvelle));
  const defaut = gabarits.find((g) => g.id === ui.gabaritNouvelle)
    || famille0?.[3].map((id) => gabarits.find((g) => g.id === id)).find(Boolean) || gabarits[0];
  const horsFamille = ui.gabaritNouvelle && famille0 && !famille0[3].includes(defaut.id);
  if (horsFamille) message(`${traduire(famille0[1])} : ${traduire("ce format n'est pas possible à cette place. Choisissez-en un autre.")}`, true);
  const formatsConnus = new Set(FAMILLES_BOITES.flatMap((f) => f[3]).concat("GB09"));
  const familles = FAMILLES_BOITES.map(([id, nom, image, ids]) => ({
    id, nom, image, formats: gabarits.filter((g) => ids.includes(g.id) ||
      (!formatsConnus.has(g.id) && id === (g.genre !== "grille" ? "fermee" : g.types_codes?.length && g.types_codes.every((c) => ["TT04", "TT05"].includes(c)) ? "falcon" : "grille")))
  })).filter((f) => f.formats.length);
  const initiale = familles.find((f) => f.formats.includes(defaut)) || familles[0];
  const valeurs = ui.nouvelleValeurs;
  // Venue de la vitrine (format déjà choisi) : on passe directement au format, sans redemander la famille.
  const choix = { famille: initiale?.id, format: defaut?.id, surMesure: false, etape: valeurs && ui.gabaritNouvelle && !horsFamille ? 2 : 1,
    lignes: 9, colonnes: 9, capacite: 10, genre: "grille", nom: attente?.contenu || valeurs?.nom || "",
    tags: attente?.tags || valeurs?.tags || "", risque: attente?.risque || "", type: "" };
  // Venue de la vitrine « Que voulez-vous poser ? » : le retour y ramène, au même endroit, au lieu
  // d'ouvrir une autre liste de familles.
  const vitrine = valeurs?.vitrine;
  const revenirVitrine = vitrine ? () => {
    ui.nouvelleValeurs = null; dialogue.close();
    ouvrirAjoutObjet(vitrine.c, { famille: vitrine.famille });
  } : null;
  const zone = h("div", {});
  const nomLocal = (element) => {
    if (!element?.noms) return element?.nom || "";
    if (/^(GB(?:0[1-9]|1\d|2[0-5]|L100|F15|F50)|TT0[1-8])$/.test(element.id)) {
      const traduit = termeFourni(element.noms[0]);
      return traduit === element.noms[0] && langueCryo === "en" ? element.noms[1] : traduit;
    }
    return element.noms[langueCryo === "en" ? 1 : 0] || element.nom || "";
  };
  const vignette = (id, repli, options = {}) => {
    const emplacement = h("span", { class: "tuile-vignette" }, repli);
    import("./3d/vignettes.js").then(({ placerVignette3d }) => {
      emplacement.replaceChildren(placerVignette3d(id, repli, { miniature: true, ...options }));
    }).catch(() => {});
    return emplacement;
  };
  const tuile = (nom, image, selection, action) => h("button", { type: "button",
    class: "format-tuile" + (selection ? " selectionne" : ""), "aria-pressed": String(selection),
    onclick: action }, image, h("span", { class: "format-nom" }, nom));
  const nombre = (nom, valeur, max, modifier) => molette(nom, h("input", { type: "number", min: 1, max,
    value: valeur, "aria-label": traduire(nom), onchange: (e) => {
      const n = Math.max(1, Math.min(max, Math.round(Number(e.target.value) || 1)));
      modifier(n); dessinerEtape();
      zone.querySelector(`input[aria-label="${traduire(nom)}"]`)?.focus({preventScroll:true});
    } }));
  // En-tête « vitrine » : l'adresse en surtitre, un grand titre, retour et fermeture en pastilles.
  const entete = (titre, retour = null) => h("header", { class: "vitrine-entete" },
    h("div", {},
      h("p", { class: "vitrine-surtitre" }, traduire("Nouvelle boîte"), " · ", texteBrut(adresse)),
      h("h2", { id: "boite-dialogue-titre" }, titre)),
    h("div", { class: "vitrine-actions-haut" },
      retour ? h("button", { type: "button", class: "vitrine-retour", onclick: revenirVitrine || retour },
        "← ", vitrine ? traduire(vitrine.famille) : traduire("Familles")) : null,
      h("button", { type: "button", class: "fermer", "aria-label": traduire("Fermer"), onclick: () => dialogue.close() }, "×")));
  // Chaque format de plaque a sa propre image (6, 12… 384 puits, deep-well), pas une plaque générique.
  const PLAQUES = { GB06: "plaque-96", GB19: "plaque-6", GB20: "plaque-12", GB21: "plaque-24", GB22: "plaque-48",
    GB23: "plaque-96", GB24: "plaque-384", GB25: "deep-well" };
  const imageFormat = (famille, g) => (famille.id === "plaque" && PLAQUES[g?.id]) || famille.image;
  // Grande scène : socle de lumière glacée et vignette 3D de la boîte.
  const scene = (id, repli, options = {}, classe = "") => h("span", { class: `vitrine-scene ${classe}` },
    h("span", { class: "vitrine-socle" }), vignette(id, repli, options));
  function dessinerEtape() {
    const famille = familles.find((f) => f.id === choix.famille) || initiale;
    if (choix.etape === 1) {
      zone.replaceChildren(entete(traduire("Quelle boîte rangez-vous ?")),
        h("div", { class: "vitrine-familles familles-boites" }, familles.map((f, i) =>
          h("button", { type: "button", class: "vitrine-famille" + (f === famille ? " choisie" : ""), style: `--rang:${i}`,
            "aria-pressed": String(f === famille), onclick: () => {
              if (choix.famille !== f.id) {
                choix.famille = f.id; choix.format = f.formats[0].id; choix.surMesure = false; choix.type = "";
              }
              choix.etape = 2; dessinerEtape();
            } },
            scene(f.image, pictogrammeGabarit(f.formats[0]), { contenu: true }),
            h("span", { class: "vitrine-famille-nom" }, traduire(f.nom)),
            h("span", { class: "vitrine-compte" }, String(f.formats.length), " ",
              traduire(f.formats.length > 1 ? "formats" : "format"))))));
      return;
    }
    if (famille.id === "plaque" && choix.format === "GB06" && famille.formats.some(x => x.id === "GB23")) choix.format = "GB23";
    const g = famille?.formats.find((x) => x.id === choix.format) || famille?.formats[0];
    if (g?.id === "GB16" && !choix.surMesure)
      Object.assign(choix, { surMesure:true, genre:"grille", lignes:g.lignes, colonnes:g.colonnes });
    const grille = choix.surMesure ? choix.genre === "grille" : g?.genre === "grille";
    const dimensions = grille ? (choix.surMesure
      ? { lignes: choix.lignes, colonnes: choix.colonnes } : { lignes: g.lignes, colonnes: g.colonnes }) : null;
    const capacite = dimensions ? dimensions.lignes * dimensions.colonnes
      : choix.surMesure ? choix.capacite : g?.capacite;
    const falcon = famille.id === "falcon", carree = famille.id === "grille" && grille;
    const formatFixe = ["plaque", "pcr", "lames", "couche", "falcon"].includes(famille.id);
    const types = falcon ? ["TT04","TT05"] : g?.types_codes || [];
    if (falcon && grille && !choix.type) choix.type = g.types_codes?.[0] || "TT04";
    const catalogueTypes = etat.configuration?.types_tubes_catalogue || [];
    const formulaireBoite = formulaire(async (v) => {
      choix.nom = v.contenu || ""; choix.tags = v.tags || choix.tags; choix.risque = v.risque || choix.risque;
      if (choix.surMesure) {
        v.format = grille ? { genre: "grille", ...dimensions, ...(g.id === "GB16" ? { portoir:true } : {}) } : { genre: "libre", capacite: choix.capacite };
        delete v.gabarit;
      } else v.gabarit = g.id;
      if (choix.type) v.type_tube = choix.type;
      const r = await agir(attente ? "ajouter_boite_attente" : "ranger", attente
        ? { ...v, ligne: attente.ligne, id: attente.id, vers: adresse } : { ...v, ou: adresse });
      if (r?.resultat) ouvrirBoite(r.resultat);
    },
      h("div", { class: "vitrine-boite-detail" },
      // À gauche, la boîte en grand (elle suit le format et le nombre de cases) ; à droite, les réglages.
      h("div", { class: "vitrine-boite-apercu" },
        scene(choix.surMesure && grille && g.id !== "GB16"
          ? "boite-grille" : imageFormat(famille, g), pictogrammeGabarit(g),
          { format: dimensions, contenu:true, volume:choix.type, taille:512 }, "vitrine-scene-boite"),
        h("strong", { class: "vitrine-boite-capacite" }, capacite
          ? `${capacite} ${traduire(famille.id === "plaque" ? "puits" : "places")}` : traduire("Sans positions individuelles")),
      // Nombre de cases réglable tout de suite : on part du format par défaut et on ajuste.
      falcon && grille ? h("div", {class:"volume-falcon"}, types.map(id => h("button", {
        type:"button", "aria-pressed":String(choix.type === id), onclick:() => {
          memoriser(); choix.type = id;
          const standard = famille.formats.find(x => x.id === (id === "TT04" ? "GBF15" : "GB15"));
          if (standard) choix.format = standard.id;
          dessinerEtape();
        }}, id === "TT04" ? "15 mL" : "50 mL"))) : null,
      // Plaques, portoirs PCR, boîtes à lames et à Falcon : formats fixes, pas de molette.
      // Boîte à grille : toujours carrée, un seul nombre règle les lignes et les colonnes.
      formatFixe ? null : h("div", { class: "boite-cases" },
        carree
          ? nombre("Cases par côté", dimensions.lignes, 26, (n) => { personnaliser(); choix.lignes = choix.colonnes = n; })
          : grille
          ? [nombre("Lignes", dimensions.lignes, 26, (n) => { personnaliser(); choix.lignes = n; }),
             h("span", { class: "boite-cases-fois", "aria-hidden": "true" }, "×"),
             nombre("Colonnes", dimensions.colonnes, 26, (n) => { personnaliser(); choix.colonnes = n; })]
          : nombre("Capacité", capacite || 10, 1600, (n) => { personnaliser(); choix.capacite = n; }),
        choix.surMesure && g.id !== "GB16" ? h("button", { type: "button", class: "format-revenir",
          title: traduire("Revenir au format") + " " + texteBrut(nomLocal(g)), onclick: () => {
          memoriser(); choix.surMesure = false; dessinerEtape(); } }, h("span", { "aria-hidden": "true" }, "↺"),
          " ", traduire("Revenir au format"), " ", h("b", {}, texteBrut(nomLocal(g)))) : null)),
      h("div", { class: "vitrine-boite-reglages" },
      h("input", { name: "contenu", class: "nom-boite", required: true,
        // Nom proposé d'office (« Plaque 3 »…) : on peut créer tout de suite, ou le remplacer.
        value: choix.nom && choix.nom !== choix.nomAuto ? choix.nom : (choix.nomAuto = nomBoiteParDefaut(famille)),
        onfocus: (e) => { if (e.currentTarget.value === choix.nomAuto) e.currentTarget.select(); },
        placeholder: traduire("Nom de la boîte"), "aria-label": traduire("Nom de la boîte"), autocomplete: "off" }),
      h("fieldset", { class: "boite-formats" + (famille.id === "plaque" ? " choix-plaques" : "") }, h("legend", {}, traduire("Format")),
        g.id === "GB16" ? null : h("div", { class: "formats-tuiles" }, famille.formats.filter(f => f.id !== "GB06" || !famille.formats.some(x => x.id === "GB23")).map((f) =>
          tuile(texteBrut(nomLocal(f)), vignette(imageFormat(famille, f), pictogrammeGabarit(f),
            famille.id === "plaque" ? { taille:256 } : { format: f.genre === "grille" ? { lignes: f.lignes, colonnes: f.colonnes } : null }),
          !choix.surMesure && f.id === g.id, () => {
            memoriser(); choix.format = f.id; choix.surMesure = false; choix.type = ""; dessinerEtape();
          })),
          formatFixe ? null : tuile(traduire("Sur mesure"), h("span", { class: "gabarit-picto libre-picto" }, "✎"),
            choix.surMesure, () => { personnaliser(); dessinerEtape(); })),
        grille && types.length > 1 && ["grille", "portoir", "pcr"].includes(famille.id)
          ? h("fieldset", {}, h("legend", {}, traduire("Type de tube")),
            h("div", { class: "formats-tuiles" },
              tuile(traduire("Tous les types acceptés"), h("span", { class: "gabarit-picto libre-picto" }, "✓"),
                !choix.type, () => { memoriser(); choix.type = ""; dessinerEtape(); }),
              types.map((id) => {
                const image = { TT01: "cryo-2", TT02: "micro-1-5", TT03: "micro-0-5", TT04: "falcon-15",
                  TT05: "falcon-50", TT06: "micro-2", TT07: "paillette", TT08: "boite-lames" }[id];
                return tuile(texteBrut(nomLocal(catalogueTypes.find((t) => t.id === id)) || id),
                  vignette(image, pictogrammeGabarit(g)), choix.type === id,
                  () => { memoriser(); choix.type = id; dessinerEtape(); });
              }))) : null),
      h("div", { class: "boite-champs" }, champTags(choix.tags), champRisques(choix.risque)))),
      h("div", { class: "boite-dialogue-actions vitrine-pied" },
        h("button", { type: "button", class: "vitrine-retour", onclick: revenirVitrine || (() => { memoriser(); choix.etape = 1; dessinerEtape(); }) },
          "← ", traduire(vitrine ? "Autre objet" : "Autre famille")),
        h("button", { class: "principal" }, traduire("Créer et ouvrir"))));
    function personnaliser() {
      memoriser();
      if (choix.surMesure) return;
      choix.surMesure = true; choix.genre = grille ? "grille" : "libre";
      if (dimensions) { choix.lignes = dimensions.lignes; choix.colonnes = dimensions.colonnes; }
      else choix.capacite = capacite || choix.capacite;
    }
    function memoriser() {
      const v = Object.fromEntries(new FormData(formulaireBoite));
      choix.nom = v.contenu || ""; choix.tags = v.tags || ""; choix.risque = v.risque || "";
    }
    zone.replaceChildren(entete(traduire(famille.nom), () => { memoriser(); choix.etape = 1; dessinerEtape(); }), formulaireBoite);
  }
  dialogue.className = "boite-dialogue vitrine vitrine-boite";
  dialogue.replaceChildren(zone);
  dessinerEtape();
  if (!dialogue.open) dialogue.showModal();
}

// Ajout d'un objet sur un plateau. Le serveur vérifie à nouveau toutes les cases à l'enregistrement.
/** L'objet et les autres objets qui reposent dessus, en cascade. */
function pileObjet(id) {
  return [id, ...Piles.dessus(etat, id).filter((x) => x.type === "objet_pose").map((x) => x.id)];
}

/** Un objet de ce type (ou l'objet `ignorer`, avec ce qu'il porte) tient-il ici, au-dessus de ce qui s'y trouve ? */
function placeObjetPossible(c, type, ignorer = null, avecDessus = true) {
  return Boolean(Piles.essayer(etat, c, ignorer ? { id: ignorer, avecDessus } : { type }));
}

/** Une boîte lâchée sur une étagère : elle se pose au-dessus de ce qui est à cette place. */
async function empilerBoite(id, c, avecDessus = false) {
  const p = etat.plateaux_objets?.[`${c.appareil}:${c.plateau}`], a = etat.appareils.find((x) => x.id === c.appareil);
  if (!p || !a) return;
  const vers = `${a.nom}-${c.plateau}-${(c.rangee - 1) * p.colonnes + c.colonne}`;
  montrerAvantServeur((e) => Piles.deplacer(e, id, c, avecDessus));
  const r = await agir("deplacer", { boite: id, vers, empiler: true, avec_dessus: avecDessus });
  if (!r?.applique && !r?.en_attente) await charger();
  return r;
}

/** La place de boîte offerte par une case d'étagère : au sol, ou au-dessus de ce qui s'y trouve. */
function placeEtagere(c) {
  const p = etat.plateaux_objets?.[`${c.appareil}:${c.plateau}`], a = etat.appareils.find((x) => x.id === c.appareil);
  const essai = p && a && Piles.essayer(etat, c, {});
  return essai ? { adresse: `${a.nom}-${c.plateau}-${essai.niveau * p.places + (c.rangee - 1) * p.colonnes + c.colonne}`, boite: null } : null;
}

/** Un objet lâché sur une étagère, avec ou sans ce qu'il porte. */
async function poserObjet(id, c, avecDessus = true) {
  montrerAvantServeur((e) => Piles.deplacer(e, id, c, avecDessus));
  const r = await agir("deplacer_objet_pose", { id, appareil: c.appareil, plateau: c.plateau, colonne: c.colonne, rangee: c.rangee,
    empiler: true, avec_dessus: avecDessus });
  if (!r?.applique && !r?.en_attente) await charger();
  return r;
}

function dialogueObjet(contenu) {
  const d = h("dialog", { class: "dialogue-objet-pose", onclose: () => d.remove() });
  d.append(contenu); document.body.append(d); d.showModal(); return d;
}

function nomObjetCatalogue(id, objet) {
  const noms = {
    "boite-grille": "Boîte à grille", "boite-falcon": "Boîte à Falcon", "boite-falcon-couches": "Falcon couchés",
    "boite-lames": "Boîte à lames", "sachet": "Sachet", "boite-fermee": "Boîte fermée",
    "portoir-ouvert": "Portoir ouvert", "portoir-pcr": "Portoir PCR",
    "plaques": "Plaques", "plaque-384": "Plaque 384 puits", "deep-well": "Plaque deep-well 96 puits",
    "petri": "Boîte de Pétri", "flasques": "Flasques", "flasque-multicouche": "Flasque multicouche",
    "flacon-milieu": "Flacon de milieu", "schott": "Bouteille Schott", "flacon-svf": "Flacon de sérum",
    "vial": "Flacon de réactif", "erlenmeyer": "Erlenmeyer", "bidon": "Bidon",
    "boite-kit": "Boîte de kit", "tiroir": "Tiroir", "carton": "Carton", "classeur": "Classeur de lames",
  };
  if (noms[id]) return traduire(noms[id]);
  let m = id.match(/^plaque-(6|12|24|48|96)$/);
  if (m) return traduire(`Plaque ${m[1]} puits`);
  m = id.match(/^flasque-(t25|t75|t175)$/);
  if (m) return `${traduire("Flasque")} ${m[1].toUpperCase()}`;
  m = id.match(/^schott-(500|1000|2000)$/);
  if (m) return `${traduire("Bouteille Schott")} ${m[1]} mL`;
  return objet?.nom ? traduire(objet.nom) : id;
}

function ouvrirAjoutObjet(c, reprise = {}) {
  const plateau = etat.plateaux_objets?.[`${c.appareil}:${c.plateau}`];
  if (!plateau) return;
  const p = { ...plateau, compatibles: plateau.compatibles.filter(id =>
    !etat.catalogue_objets[id]?.legacy && !etat.catalogue_objets[id]?.retire && !etat.catalogue_objets[id]?.interne && !["boite-fermee","portoir-azote","rack-etagere","rack-tablettes","rack-tablettes-falcon","rack-falcon","rack-pile","rack-tiroirs"].includes(etat.catalogue_objets[id]?.modele || id)) };
  const cat = etat.catalogue_objets, familles = [...new Set(p.compatibles.map((id) => cat[id].famille))];
  const zone = h("div", {}); let type = reprise.type || null, famille = cat[type]?.famille || reprise.famille || null;
  let nom = reprise.nom || "", tags = reprise.tags || "", quantite = reprise.quantite || 1;
  let enFiche = Boolean(reprise.type);   // objet choisi : sa fiche remplace les cartes
  const vignette = (id) => {
    const repli = h("span", { class: "objet-repli" }, "◇");
    const zone = h("span", { class: "tuile-vignette" }, repli);
    import("./3d/vignettes.js").then(({ placerVignette3d }) =>
      zone.replaceChildren(placerVignette3d(cat[id].modele || id, repli, { miniature: true, contenu: true }))).catch(() => {});
    return zone;
  };
  const tuile = (libelle, image, action, active = false) => h("button", { type: "button",
    class: "format-tuile" + (active ? " selectionne" : ""), onclick: action }, image, h("span", { class: "format-nom" }, libelle));
  const d = dialogueObjet(zone);
  let glisse = null, ignorerClic = false;
  const indication = h("div", { class: "indication-glisse-objet", hidden: true });
  d.append(indication);
  d.addEventListener("pointerdown", (e) => {
    const bouton = e.target.closest("[data-type-objet]");
    if (!bouton || e.button !== 0 || !e.isPrimary || !ui.en3d) return;
    glisse = { id: e.pointerId, x: e.clientX, y: e.clientY, type: bouton.dataset.typeObjet, bouton };
    bouton.setPointerCapture(e.pointerId);
  });
  d.addEventListener("pointermove", (e) => {
    if (!glisse || e.pointerId !== glisse.id) return;
    if (!glisse.actif && Math.hypot(e.clientX - glisse.x, e.clientY - glisse.y) < 8) return;
    glisse.actif = true; d.classList.add("objet-en-glisse");
    const cible = window.Vue3D?.apercuDepotObjet(e.clientX, e.clientY, glisse.type);
    const valide = cible && placeObjetPossible(cible, glisse.type);
    indication.hidden = !cible;
    indication.textContent = traduire(valide ? "Place disponible" : "L'objet ne tient pas à cette place.");
    indication.classList.toggle("invalide", !valide);
    indication.style.transform = `translate(${e.clientX + 14}px, ${e.clientY + 16}px)`;
  });
  function terminerGlisse(e, annuler = false) {
    if (!glisse || e.pointerId !== glisse.id) return;
    const depart = glisse; glisse = null;
    indication.hidden = true;
    if (!depart.actif) return;
    ignorerClic = true;
    setTimeout(() => { ignorerClic = false; }, 0);
    const cible = annuler ? null : window.Vue3D?.apercuDepotObjet(e.clientX, e.clientY, depart.type);
    window.Vue3D?.apercuDepotObjet(0, 0);
    d.classList.remove("objet-en-glisse");
    if (cible && placeObjetPossible(cible, depart.type)) {
      const f = d.querySelector("form");
      const valeurs = f ? Object.fromEntries(new FormData(f)) : {};
      d.close(); ouvrirAjoutObjet(cible, { ...valeurs, type: depart.type });
    }
  }
  d.addEventListener("pointerup", (e) => terminerGlisse(e));
  d.addEventListener("pointercancel", (e) => terminerGlisse(e, true));
  d.addEventListener("click", (e) => {
    if (ignorerClic) { e.preventDefault(); e.stopPropagation(); ignorerClic = false; }
  }, true);
  d.addEventListener("close", () => { indication.remove(); window.Vue3D?.apercuDepotObjet(0, 0); });
  // --- Vitrine : familles, puis toutes les tailles de la famille, en grand et animées au survol.
  const vitrine = import("./3d/vitrine.js").catch(() => null);
  const appareil = etat.appareils.find((a) => a.id === c.appareil);
  // Une entrée générique (« schott ») s'efface derrière ses tailles (100 mL… 2 L) quand elles existent.
  const mesure = (i) => { const o = cat[i]?.options || {};
    return Number(o.volume ?? o.diametre ?? o.puits ?? String(o.format || "").replace(/\D/g, "")) || 0; };
  const tailles = (ids) => ids.filter((i) => cat[i].variante || !ids.some((j) => cat[j].variante && cat[j].modele === i))
    // Groupées par modèle, de la plus petite à la plus grande.
    .map((i, rang, liste) => { const m = cat[i].modele || i;
      return { i, groupe: liste.findIndex((j) => (cat[j].modele || j) === m), taille: mesure(i) }; })
    .sort((a, b) => a.groupe - b.groupe || a.taille - b.taille).map((x) => x.i);
  const emprise = (id) => {
    const e = cat[id]?.encombrement || { largeur: 1, profondeur: 1 };
    return e.largeur * e.profondeur === 1 ? traduire("1 case") : `${e.largeur} × ${e.profondeur} ${traduire("cases")}`;
  };
  /** Survol d'une carte : l'objet s'ouvre ; dès que la souris sort, il se referme par le chemin inverse.
   * `lancer(encore)` crée l'animation ; `encore()` dit si la souris est toujours dessus. */
  const animerAuSurvol = (cadre, lancer) => {
    let animation = null, survole = false, attente = false;
    const encore = () => survole && cadre.isConnected && !window.Vue3D?.economie();
    cadre.addEventListener("pointerenter", async () => {
      survole = true;
      if (animation) return animation.ouvrir();
      if (attente || !encore()) return;
      attente = true;
      try {
        animation = await lancer(encore);
        if (animation) cadre.classList.add("anime");
      } catch { /* l'image fixe reste en place */ } finally { attente = false; }
      if (animation && !survole) refermer();
    });
    const refermer = () => animation?.refermer(() => { animation = null; cadre.classList.remove("anime"); });
    cadre.addEventListener("pointerleave", () => { survole = false; refermer(); });
  };
  /** Scène d'une carte : image fixe au repos, objet animé (avance, flotte, se dévisse) au survol. */
  const scene = (id, { grande = true } = {}) => {
    const image = h("img", { alt: "", class: "vitrine-image", draggable: "false" });
    const toile = h("canvas", { class: "vitrine-toile", "aria-hidden": "true" });
    const cadre = h("span", { class: "vitrine-scene" }, h("span", { class: "vitrine-socle" }), image, toile);
    vitrine.then((v) => {
      const def = v?.definitionObjet(id, cat);
      if (v && def && v.MODELES_VITRINE.has(def.modele)) {
        v.imageObjet(id, grande ? 640 : 480).then((src) => { image.src = src; cadre.classList.add("prete"); }).catch(() => {});
        if (window.Vue3D?.economie()) return;
        animerAuSurvol(cadre, async () => v.animerObjet(toile, id));
        return;
      }
      // Objets que la vitrine ne dessine pas (boîtes de tubes, types de l'équipe) : la vignette du
      // catalogue au repos, et le même objet 3D animé au survol (sauf en mode économie).
      import("./3d/vignettes.js").then(({ placerVignette3d, objetApercu }) => {
        const modele = cat[id].modele || id, options = { miniature: true, contenu: true };
        image.replaceWith(placerVignette3d(modele, h("span", { class: "objet-repli" }, "◇"), options));
        cadre.classList.add("prete");
        if (!v || window.Vue3D?.economie()) return;
        animerAuSurvol(cadre, async (encore) => {
          const objet = await objetApercu(modele, options);
          return objet && encore() ? v.animerObjet(toile, id, objet) : null;
        });
      }).catch(() => {});
    });
    return cadre;
  };
  const entete = (titre, retour = null, libelleRetour = traduire("Familles")) => h("header", { class: "vitrine-entete" },
    h("div", {},
      h("p", { class: "vitrine-surtitre" }, texteBrut(appareil?.nom || ""), " · ", traduire("Plateau"), " ", String(c.plateau)),
      h("h2", {}, titre)),
    h("div", { class: "vitrine-actions-haut" },
      retour ? h("button", { type: "button", class: "vitrine-retour", onclick: retour }, "← ", libelleRetour) : null,
      h("button", { type: "button", class: "fermer", "aria-label": traduire("Fermer"), onclick: () => d.close() }, "×")));
  function dessiner() {
    d.classList.add("vitrine");
    if (!famille) {
      zone.replaceChildren(entete(traduire("Que voulez-vous poser ?")),
        h("div", { class: "vitrine-familles" }, familles.map((f, i) => {
          const ids = tailles(p.compatibles.filter((x) => cat[x].famille === f));
          return h("button", { type: "button", class: "vitrine-famille", style: `--rang:${i}`,
            onclick: () => { famille = f; type = null; dessiner(); } },
            // Une famille se reconnaît à son objet le plus typique : une boîte de tubes pour les boîtes.
            scene(["boite-grille", "boite-falcon"].find((x) => ids.includes(x)) || ids.find((x) => cat[x].variante) || ids[0], { grande: false }),
            h("span", { class: "vitrine-famille-nom" }, traduire(f)),
            h("span", { class: "vitrine-compte" }, String(ids.length), " ", traduire(ids.length > 1 ? "modèles" : "modèle")));
        })),
        h("footer", { class: "vitrine-pied" },
          h("button", { type: "button", class: "discret", onclick: () => nouveauTypeObjet(d, p, (id) => { d.close(); ouvrirAjoutObjet(c, id ? { type: id } : {}); }) },
            "+ ", traduire("Créer un type d'objet")),
          h("p", { class: "aide" }, traduire("Glissez une carte sur un plateau de la vue 3D pour la poser ailleurs."))));
      return;
    }
    const ids = tailles(p.compatibles.filter((i) => cat[i].famille === famille));
    const gabaritBoite = (id) => ({ "boite-grille": "GB01", "boite-falcon": "GBF15", "boite-falcon-couches": "GB10",
      "boite-lames": "GB11", "sachet": "GB12" })[id];
    const choisir = (id) => {
      if (!placeObjetPossible(c, id)) return message(traduire("L'objet ne tient pas à cette place."), true);
      // Une boîte de tubes ou de lames : on passe directement à sa fiche de boîte (format, cases, nom).
      const place = gabaritBoite(id) && placeEtagere(c);
      if (place) {
        d.close();
        return cliquerPlace(place, gabaritBoite(id), { nom: "", tags: "", vitrine: { c, famille } });
      }
      type = id; enFiche = true; dessiner();
      const champNom = d.querySelector(".vitrine-fiche input[name=nom]");
      champNom?.focus({ preventScroll: true }); champNom?.select();
    };
    const fiche = type && enFiche ? formulaire(async (v) => {
      if (!placeObjetPossible(c, type)) return message(traduire("L'objet ne tient pas à cette place."), true);
      const g = gabaritBoite(type), place = g && placeEtagere(c);
      const vol = volEnCours = envolerVers3d(d.querySelector(".vitrine-scene-fiche")?.photographier?.(), c);
      d.close();
      if (place) { volEnCours = null; return cliquerPlace(place, g, { nom: v.nom, tags: v.tags, vitrine: { c, famille } }); }
      const champs = Object.fromEntries(Object.entries(v).filter(([k, x]) => k.startsWith("champ:") && x !== "")
        .map(([k, x]) => [k.slice(6), x]));
      if ((cat[type].modele || type) === "portoir-ouvert") Object.assign(champs, { nx:Number(v.nx), nz:Number(v.nz) });
      await Promise.all([vol, agir("ajouter_objet_pose", { appareil: c.appareil, plateau: c.plateau, colonne: c.colonne, rangee: c.rangee,
        empiler: true, type, nom: v.nom, tags: v.tags, quantite: Number(v.quantite) || 1, champs })]);
    },
      h("div", { class: "vitrine-fiche-titre" }, h("strong", {}, texteBrut(nomObjetCatalogue(type, cat[type]))),
        h("span", { class: placeObjetPossible(c, type) ? "objet-place-ok" : "objet-place-non" },
          placeObjetPossible(c, type) ? `${traduire("Place disponible")} · ${emprise(type)}` : traduire("L'objet ne tient pas à cette place."))),
      h("div", { class: "vitrine-fiche-champs" },
        champ("Nom", h("input", { name: "nom", value: nom || nomObjetCatalogue(type, cat[type]), required: true, autocomplete: "off" })),
        champTags(tags), champ("Quantité", h("input", { type: "number", name: "quantite", min: 1, value: quantite || 1 })),
        champsCaracteristiques(type, {}),
        h("button", { class: "principal", disabled: !placeObjetPossible(c, type) || null }, traduire("Poser sur le plateau"))),
      h("p", { class: "aide" }, traduire("Les unités supplémentaires occupent les premières places libres du plateau."))) : null;
    fiche?.classList.add("vitrine-fiche");
    if (fiche) {
      // Fiche de l'objet choisi : l'objet en grand, qui tourne doucement, et ce qu'il faut saisir.
      const portoir = (cat[type].modele || type) === "portoir-ouvert";
      const grande = sceneManipulable();
      fiche.id = "fiche-objet-pose";
      // Portoir : ses lignes et colonnes se règlent sous l'aperçu, comme pour une nouvelle boîte.
      const reglages = portoir ? h("div", { class: "reglages-apercu" }, ...dimensionsPortoir(reprise)) : null;
      reglages?.querySelectorAll("input").forEach((i) => i.setAttribute("form", fiche.id));
      zone.replaceChildren(entete(texteBrut(nomObjetCatalogue(type, cat[type])), () => { enFiche = false; dessiner(); }, traduire(famille)),
        h("div", { class: "vitrine-detail" }, h("div", { class: "vitrine-colonne-apercu" }, grande, reglages), fiche));
      const choisi = type;
      const actualiser = async () => {
        const v = Object.fromEntries(new FormData(fiche)), champs = {};
        if (portoir) {
          if (!fiche.elements.nx.validity.valid || !fiche.elements.nz.validity.valid) return;
          Object.assign(champs, { nx: Number(v.nx), nz: Number(v.nz) });
        }
        if (v["champ:couleur"]) champs.couleur = v["champ:couleur"];
        if (v["champ:remplissage"] !== undefined) champs.remplissage = Number(v["champ:remplissage"]) / 100;
        await grande.montrer(choisi, champs, v.nom === nomObjetCatalogue(choisi, cat[choisi]) ? "" : v.nom);
      };
      let attente = 0;
      d.querySelector(".vitrine-detail").addEventListener("input", () => { clearTimeout(attente); attente = setTimeout(actualiser, 60); });
      actualiser();
      return;
    }
    zone.replaceChildren(entete(traduire(famille), () => { famille = type = null; dessiner(); }),
      h("div", { class: "vitrine-cartes", style:`--colonnes:${Math.ceil(Math.sqrt(ids.length*1.35))};--rangees:${Math.ceil(ids.length/Math.ceil(Math.sqrt(ids.length*1.35)))}` }, ids.map((id, i) => {
        const tient = placeObjetPossible(c, id);
        const carte = h("button", { type: "button", style: `--rang:${i}`,
          class: "vitrine-carte" + (type === id ? " choisie" : "") + (tient ? "" : " trop-grande"),
          "aria-pressed": String(type === id), onclick: () => choisir(id) },
          scene(id),
          h("span", { class: "vitrine-nom" }, texteBrut(nomObjetCatalogue(id, cat[id]))),
          h("span", { class: "vitrine-emprise" }, tient ? emprise(id) : traduire("Trop grand pour cette place")));
        carte.dataset.typeObjet = id;
        // Seuls les objets créés par l'équipe se suppriment ; ceux du logiciel restent.
        return /^CO\d/.test(id) ? h("div", { class: "vitrine-carte-perso" }, carte,
          h("button", { type: "button", class: "vitrine-supprimer", title: traduire("Supprimer cet objet du catalogue"),
            "aria-label": `${traduire("Supprimer cet objet du catalogue")} : ${texteBrut(nomObjetCatalogue(id, cat[id]))}`,
            onclick: async () => {
              if (!await supprimerTypeObjet(id)) return;
              d.close();
              ouvrirAjoutObjet(c, ids.length > 1 ? { famille } : {});
            } }, iconeInterface("🗑"))) : carte;
      })));
  }
  dessiner();
}

/** Retire du catalogue un type d'objet créé par l'équipe. Rend vrai s'il a été supprimé. */
async function supprimerTypeObjet(id) {
  const nom = nomObjetCatalogue(id, etat.catalogue_objets[id]);
  const poses = Object.values(etat.objets_poses || {}).filter((o) => o.type === id);
  const choix = await choisir("Supprimer cet objet du catalogue ?", [nom,
    ...(poses.length ? [`${poses.length} ${traduire(poses.length > 1 ? "exemplaires sont encore posés : ils iront à la corbeille, d'où ils pourront être restaurés."
      : "exemplaire est encore posé : il ira à la corbeille, d'où il pourra être restauré.")}`] : ["Aucun exemplaire n'est posé."])],
  [["oui", "Supprimer", "danger"]]);
  if (choix !== "oui") return false;
  return Boolean((await agir("supprimer_type_objet", { id, avec_objets: poses.length > 0 }))?.applique);
}

/**
 * Caractéristiques d'un objet posé, selon sa famille : contenu, remplissage et couleur d'une
 * bouteille, lignée et passage d'une plaque ou d'une flasque. Les champs s'appellent « champ:… ».
 */
const COULEURS_LIQUIDE = [["#f4d03f", "Jaune paille"], ["#e8836b", "Rose (rouge de phénol)"], ["#d1495b", "Rouge"],
  ["#7fb3d5", "Bleu"], ["#a9dfbf", "Vert"], ["#f0f3f4", "Incolore"], ["#8e5b3a", "Ambre"]];
function famillePose(type) { return etat.catalogue_objets?.[type]?.famille || ""; }
/**
 * Molette en compteur rotatif : un tambour 3D dont le chiffre courant est en face, le précédent
 * au-dessus et le suivant en dessous, qui fuient en profondeur. On le fait tourner à la molette de
 * la souris, en le glissant vers le haut ou le bas, en cliquant sur le chiffre voisin, ou aux
 * flèches du clavier ; on peut aussi taper un nombre. Il boucle : après le maximum revient le 1.
 */
const PAS_MOLETTE = 36;                    // degrés entre deux chiffres du tambour
let derniereMolette = null;                // { titre, delta, quand } : reprise de l'animation après redessin
function molette(titre, input) {
  const min = () => Number(input.min) || 1, max = () => Number(input.max) || 99;
  const borne = (n) => { const a = min(), e = max() - a + 1; return ((((n - a) % e) + e) % e) + a; };
  const chiffres = [-2, -1, 0, 1, 2].map((k) => h("span", { class: k ? "" : "centre", "data-k": String(k), "aria-hidden": "true" }));
  const tambour = h("span", { class: "molette-tambour" }, chiffres);
  const fenetre = h("span", { class: "molette-fenetre" }, tambour, input);
  const opacite = (angle) => Math.max(0.06, 1 - Math.abs(angle) / PAS_MOLETTE * 0.42);
  // Le chiffre k est incliné de −k·PAS (précédents au-dessus, suivants en dessous).
  function poser(rotation, anime) {
    tambour.style.transition = anime ? "" : "none";
    tambour.style.transform = `translateZ(-46px) rotateX(${rotation}deg)`;
    for (const c of chiffres) {
      c.style.transition = anime ? "" : "none";
      c.style.opacity = String(opacite(rotation - Number(c.dataset.k) * PAS_MOLETTE));
    }
  }
  function etiqueter() {
    const n = Number(input.value) || min();
    for (const c of chiffres) c.textContent = String(borne(n + Number(c.dataset.k)));
  }
  // Le chiffre quitté part vers le haut (ou le bas) pendant que le nouveau arrive en face.
  function animer(delta) {
    etiqueter();
    fenetre.classList.add("tourne");
    poser(-delta * PAS_MOLETTE, false);
    void tambour.offsetHeight;
    poser(0, true);
    clearTimeout(animer.fin);
    animer.fin = setTimeout(() => fenetre.classList.remove("tourne"), 280);
  }
  function tourner(delta) {
    if (!delta) return;
    const n = borne((Number(input.value) || min()) + delta);
    if (String(n) === input.value) return;
    input.value = String(n);
    derniereMolette = { titre, delta: Math.sign(delta), quand: performance.now() };
    animer(Math.sign(delta));
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }
  input.addEventListener("input", () => { if (!fenetre.classList.contains("tourne")) etiqueter(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); tourner(e.key === "ArrowUp" ? 1 : -1); }
  });
  // Molette de la souris : un cran = un chiffre (les pavés tactiles envoient beaucoup de petits pas).
  let cumul = 0;
  fenetre.addEventListener("wheel", (e) => {
    e.preventDefault();
    cumul += e.deltaY;
    if (Math.abs(cumul) < 40) return;
    tourner(cumul > 0 ? 1 : -1); cumul = 0;
  }, { passive: false });
  // Glisser : vers le haut fait monter le chiffre suivant ; un clic sur un voisin y va.
  let prise = null;
  fenetre.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    prise = { y: e.clientY, depart: e.clientY, bouge: false, id: e.pointerId };
  });
  fenetre.addEventListener("pointermove", (e) => {
    if (!prise || e.pointerId !== prise.id) return;
    const dy = prise.y - e.clientY;
    if (Math.abs(e.clientY - prise.depart) > 4 && !prise.bouge) { prise.bouge = true; fenetre.setPointerCapture(e.pointerId); }
    if (Math.abs(dy) >= 22) { tourner(dy > 0 ? 1 : -1); prise.y = e.clientY; }
  });
  fenetre.addEventListener("pointerup", (e) => {
    if (!prise || e.pointerId !== prise.id) return;
    const { bouge } = prise; prise = null;
    if (bouge) return;
    const r = fenetre.getBoundingClientRect(), y = e.clientY - r.top;
    if (y < r.height / 2 - 20) tourner(-1);
    else if (y > r.height / 2 + 20) tourner(1);
    else { input.focus(); input.select(); }
  });
  fenetre.addEventListener("pointercancel", () => { prise = null; });
  etiqueter();
  // Redessinée juste après un cran (la fenêtre se reconstruit) : l'animation continue ici.
  const reprise = derniereMolette?.titre === titre && performance.now() - derniereMolette.quand < 250 ? derniereMolette : null;
  if (reprise) { derniereMolette = null; requestAnimationFrame(() => animer(reprise.delta)); }
  else poser(0, false);
  return h("span", { class: "molette" }, h("small", {}, traduire(titre)), fenetre);
}

function dimensionsPortoir({ nz = 5, nx = 16 } = {}) {
  const champNombre = (titre, name, value) => molette(titre,
    h("input", { name, "aria-label":titre, type:"number", required:true, min:1, max:26, value }));
  return [champNombre("Lignes", "nz", nz), champNombre("Colonnes", "nx", nx)];
}

function champsCaracteristiques(type, valeurs = {}) {
  // Un objet créé à la main n'a pas de liquide : sa couleur est celle de son type.
  const famille = etat.catalogue_objets?.[type]?.modele === "objet-generique" ? "" : famillePose(type);
  const texte = (cle, libelle, indice = "") => champ(libelle, h("input", { name: `champ:${cle}`, value: valeurs[cle] || "",
    placeholder: indice, autocomplete: "off" }));
  if (famille === "Bouteilles et flacons") {
    const remplissage = Number(valeurs.remplissage ?? 70);
    const sortie = h("output", {}, `${remplissage} %`);
    return h("div", { class: "fiche-caracteristiques" },
      texte("contenu", "Contenu", "ex. PBS 1×, éthanol 70 %"),
      champ("Remplissage", h("span", { class: "curseur-valeur" },
        h("input", { type: "range", name: "champ:remplissage", min: 0, max: 100, step: 5, value: remplissage,
          oninput: (e) => { sortie.textContent = `${e.target.value} %`; } }), sortie)),
      champ("Couleur du liquide", h("div", { class: "nuancier", role: "radiogroup" },
        COULEURS_LIQUIDE.map(([c, nom], i) => h("label", { class: "nuance", title: traduire(nom) },
          h("input", { type: "radio", name: "champ:couleur", value: c,
            checked: (valeurs.couleur ? valeurs.couleur === c : i === 5) || null }),
          h("span", { style: `--nuance:${c}` }))),
        couleurLibre("champ:couleur", valeurs.couleur, COULEURS_LIQUIDE.map(([c]) => c)))),
      texte("lot", "Lot / référence"), texte("ouverture", "Ouvert le", "jj/mm/aaaa"));
  }
  if (famille === "Plaques et culture cellulaire")
    return h("div", { class: "fiche-caracteristiques" },
      texte("contenu", "Cellules ou contenu", "ex. HEK293T"), texte("passage", "Passage", "ex. P12"),
      texte("date", "Ensemencé le", "jj/mm/aaaa"), texte("milieu", "Milieu", "ex. DMEM 10 % SVF"));
  return h("div", { class: "fiche-caracteristiques" }, texte("contenu", "Contenu", "facultatif"));
}

/** L'image de l'objet choisi s'envole de la fiche vers sa place dans la vue 3D. */
function envolerVers3d(image, c) {
  const depart = image?.place || image?.getBoundingClientRect?.();
  const arrivee = window.Vue3D?.ecranCase?.(c);
  if (window.Vue3D?.economie() || !depart?.width || !arrivee || matchMedia("(prefers-reduced-motion: reduce)").matches) return Promise.resolve();
  const vol = h("img", { src: image.src, class: "objet-en-vol", alt: "" });
  Object.assign(vol.style, { left: `${depart.left}px`, top: `${depart.top}px`, width: `${depart.width}px`, height: `${depart.height}px` });
  document.body.append(vol);
  const dx = arrivee.x - (depart.left + depart.width / 2), dy = arrivee.y - (depart.top + depart.height / 2);
  const echelle = Math.max(0.08, Math.min(0.5, (arrivee.taille || 60) / depart.width));
  const animation = vol.animate([
    { transform: "translate(0,0) scale(1)", opacity: 1 },
    { transform: `translate(${dx * 0.45}px, ${dy * 0.45 - 90}px) scale(${(1 + echelle) / 1.6}) rotate(-6deg)`, opacity: 1, offset: 0.5 },
    { transform: `translate(${dx}px, ${dy}px) scale(${echelle})`, opacity: 0.15 },
  ], { duration: 720, easing: "cubic-bezier(.5,0,.3,1)" });
  return animation.finished.catch(() => {}).then(() => vol.remove());
}

/**
 * Aperçu d'une fiche : l'objet 3D que l'on tourne à la souris (immobile en mode économie).
 * `montrer(type, réglages, nom)` le redessine ; `photographier()` en donne une image, pour l'envol.
 */
function sceneManipulable() {
  const toile = h("canvas", { class: "vitrine-toile" });
  const mobile = !window.Vue3D?.economie();
  const cadre = h("span", { class: "vitrine-scene vitrine-scene-fiche anime" + (mobile ? " manipulable" : "") },
    h("span", { class: "vitrine-socle" }), toile,
    mobile ? h("small", { class: "geste-apercu", "aria-hidden": "true" }, "Glissez pour tourner l'objet") : null);
  let vue = null, tour = 0;
  cadre.montrer = async (type, reglages = {}, nom = "") => {
    const numero = ++tour, cat = etat.catalogue_objets;
    try {
      const v = await import("./3d/vitrine.js");
      const { sansCibles } = await import("./3d/outils.js");
      const def = v.definitionObjet(type, cat);
      const objet = v.MODELES_VITRINE.has(def.modele)
        ? sansCibles(() => v.fabriquerObjet(def.modele, { ...def.options, ...reglages }, nom))
        : await (await import("./3d/vignettes.js")).objetApercu(def.modele, { miniature: true, contenu: true });
      if (numero !== tour || !objet) return;
      vue ??= v.manipulerObjet(toile, { mobile });
      vue.montrer(objet);
    } catch { cadre.classList.add("sans-3d"); }
  };
  cadre.photographier = () => vue && { src: vue.image(), place: toile.getBoundingClientRect() };
  return cadre;
}

const FORMES_OBJET = [["boite", "Boîte"], ["bac", "Bac ouvert"], ["pot", "Pot"], ["bouteille", "Bouteille"], ["instrument", "Instrument"]];
const COULEURS_OBJET = [["#5b8fb9", "Bleu"], ["#2f9e8f", "Vert d'eau"], ["#4c9a4a", "Vert"], ["#e0b02f", "Jaune"],
  ["#d9772b", "Orange"], ["#c8433f", "Rouge"], ["#8a57a8", "Violet"], ["#68747d", "Gris"], ["#eef1f3", "Blanc"]];

/** Créer un type d'objet : son aspect à gauche, qui suit chaque réglage ; son nom et sa forme à droite. */
function nouveauTypeObjet(dialogue, plateau, terminer, famille = null) {
  const cat = etat.catalogue_objets, GENERIQUE = "objet-generique";
  const familles = [...new Set(plateau.compatibles.map((id) => cat[id].famille))];
  let modele = GENERIQUE;
  const apercu = sceneManipulable();
  const mesure = (nom, titre, valeur, max) => molette(titre,
    h("input", { type: "number", name: nom, "aria-label": titre, min: 1, max, value: valeur, required: true, form: "fiche-type-objet" }));
  const dimensions = h("div", { class: "reglages-apercu" }, mesure("largeur", "Largeur", 1, 12),
    mesure("profondeur", "Profondeur", 1, 12), mesure("hauteur", "Hauteur", 1, 6));
  const tuiles = h("div", { class: "formes-objet", role: "radiogroup", "aria-label": "Forme" },
    FORMES_OBJET.map(([id, nom], i) => h("label", { class: "forme-objet" },
      h("input", { type: "radio", name: "forme", value: id, checked: !i || null }),
      h("img", { alt: "", "data-forme": id }), h("span", {}, nom))));
  const couleurs = h("div", { class: "nuancier", role: "radiogroup", "aria-label": "Couleur" },
    COULEURS_OBJET.map(([c, nom], i) => h("label", { class: "nuance", title: traduire(nom) },
      h("input", { type: "radio", name: "couleur", value: c, checked: !i || null }), h("span", { style: `--nuance:${c}` }))),
    couleurLibre("couleur", null, COULEURS_OBJET.map(([c]) => c)));
  const existants = plateau.compatibles.filter((id) => !cat[id].legacy && !/^CO\d/.test(id));
  const reprise = h("select", { name: "reprise", "aria-label": "Reprendre la forme d'un objet du catalogue" },
    h("option", { value: "" }, "Forme générique"),
    familles.map((f) => h("optgroup", { label: traduire(f) }, existants.filter((id) => cat[id].famille === f)
      .map((id) => h("option", { value: id }, texteBrut(nomObjetCatalogue(id, cat[id])))))));
  const generiques = h("div", { class: "reglages-generiques" }, h("div", { class: "champ-large" }, h("b", {}, "Forme"), tuiles),
    h("div", { class: "champ-large" }, h("b", {}, "Couleur"), couleurs));
  const fiche = formulaire(async (v) => {
    const r = await agir("enregistrer_type_objet", { nom: v.nom, famille: v.famille, modele, forme: v.forme, couleur: v.couleur,
      largeur: v.largeur, profondeur: v.profondeur, hauteur: v.hauteur, lien: v.lien });
    if (r?.applique) terminer(r.resultat);
  },
    champ("Nom", h("input", { name: "nom", required: true, maxlength: 120, autocomplete: "off", placeholder: traduire("ex. Bac à glace") })),
    familles.length > 1 ? champ("Rubrique", h("select", { name: "famille" }, familles.map((f) =>
      h("option", { value: f, selected: f === (famille || "Boîtes et portoirs") || null }, f))))
      : h("input", { type: "hidden", name: "famille", value: familles[0] }),
    generiques,
    champ("Reprendre la forme d'un objet du catalogue", reprise),
    h("p", { class: "aide" }, "Une case mesure environ 13 cm de côté."),
    champLienFournisseur(),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { dialogue.close(); terminer(); } }, "Annuler"),
      h("button", { class: "principal" }, "Créer cet objet")));
  fiche.id = "fiche-type-objet";
  fiche.classList.add("vitrine-fiche", "fiche-type-objet");
  const montrer = () => {
    const v = Object.fromEntries(new FormData(fiche));
    const taille = Object.fromEntries(["largeur", "profondeur", "hauteur"].map((k) => [k, Math.max(1, Number(v[k]) || 1)]));
    apercu.montrer(modele, modele === GENERIQUE ? { forme: v.forme, couleur: v.couleur, ...taille } : {}, v.nom);
  };
  reprise.addEventListener("change", () => {
    modele = reprise.value || GENERIQUE;
    generiques.hidden = modele !== GENERIQUE;
    // Un objet du catalogue apporte son emprise ; on peut encore la changer.
    const e = cat[modele]?.encombrement || {};
    for (const i of dimensions.querySelectorAll("input")) { i.value = e[i.name] || 1; i.dispatchEvent(new Event("input", { bubbles: true })); }
    montrer();
  });
  dialogue.classList.add("vitrine");
  dialogue.replaceChildren(h("div", {}, h("header", { class: "vitrine-entete" }, h("div", {}, h("h2", {}, "Créer un type d'objet")),
    h("button", { type: "button", class: "fermer", "aria-label": "Fermer", onclick: () => { dialogue.close(); terminer(); } }, "×")),
    h("div", { class: "vitrine-detail" }, h("div", { class: "vitrine-colonne-apercu" }, apercu, dimensions), fiche)));
  let attente = 0;
  dialogue.querySelector(".vitrine-detail").addEventListener("input", () => { clearTimeout(attente); attente = setTimeout(montrer, 60); });
  montrer();
  // Les vignettes des formes sont rendues une à une, une seule fois.
  Promise.all([import("./3d/vignettes.js"), import("./3d/objets/generique.js")]).then(([{ rendreObjet }, { objetGenerique }]) => {
    for (const image of tuiles.querySelectorAll("img")) image.src = rendreObjet(objetGenerique({ forme: image.dataset.forme, couleur: "#5b8fb9" }), { taille: 96 });
  }).catch(() => tuiles.classList.add("sans-3d"));
  fiche.elements.nom.focus({ preventScroll: true });
}

function positionsPuits(n) {
  const [lignes, colonnes] = ({ 6: [2, 3], 12: [3, 4], 24: [4, 6], 48: [6, 8], 96: [8, 12], 384: [16, 24] })[n] || [0, 0];
  return Array.from({ length: lignes * colonnes }, (_, i) => String.fromCharCode(65 + Math.floor(i / colonnes)) + (i % colonnes + 1));
}

/** Portoirs de paillasse rangés comme une boîte (même grille que leur modèle 3D, portoirs.js) :
 * [rangées A, B…, colonnes 1, 2…]. Mêmes valeurs côté serveur (objets_poses.GRILLES_PORTOIRS). */
const GRILLES_PORTOIRS = { "portoir-ouvert": [5, 16], "portoir-pcr": [8, 12] };
/** Grille d'un objet posé : les puits d'une plaque ou les trous d'un portoir ; null sinon. */
function grilleObjet(type, champs = {}) {
  const cat = etat.catalogue_objets || {};
  const n = cat[type]?.options?.puits;
  if (n) return { n, colonnes: ({ 6: 3, 12: 4, 24: 6, 48: 8, 96: 12, 384: 24 })[n] || 12, positions: positionsPuits(n), portoir: false };
  const g = GRILLES_PORTOIRS[cat[type]?.modele || type];
  if (!g) return null;
  const [lignes, colonnes] = (cat[type]?.modele || type) === "portoir-ouvert" ? [champs?.nz || 5, champs?.nx || 16] : g;
  return { n: lignes * colonnes, colonnes, portoir: true,
    positions: Array.from({ length: lignes * colonnes }, (_, i) => String.fromCharCode(65 + Math.floor(i / colonnes)) + (i % colonnes + 1)) };
}

/* Objet posé (plaque, bouteille, flasque…) : il s'ouvre dans le panneau de droite, comme une boîte.
   Une plaque montre le tableau des puits, une bouteille son apparence (bouchon, liquide,
   remplissage) que la vue 3D suit à chaque geste. */
function ouvrirObjetPose(id) {
  if (!etat.objets_poses[id]) return;
  fermerFiche();
  ui.objetPose = id;
  ui.puitsChoisi = null;
  // Le fil d'Ariane de la 3D remonte vers l'appareil où l'objet est posé.
  if (etat.appareils.some((a) => a.id === etat.objets_poses[id].appareil)) ui.appareil = etat.objets_poses[id].appareil;
  dessiner();
}

/** Bouteilles dont la 3D sait montrer le bouchon, le liquide et le remplissage choisis. */
function bouteilleReglable(type) {
  const cat = etat.catalogue_objets || {};
  const base = cat[type]?.modele || type;
  return ["schott", "erlenmeyer", "flacon-milieu", "flacon-svf"].includes(cat[base]?.modele || base);
}

const COULEURS_BOUCHON_FLACON = [["#1f4fbf", "Bleu"], ["#c62828", "Rouge"], ["#f2c200", "Jaune"], ["#2e7d32", "Vert"],
  ["#ef6c00", "Orange"], ["#6a1b9a", "Violet"], ["#1d1f22", "Noir"], ["#f4f4f1", "Blanc"]];

/** Portoir ouvert : la même fiche que celle d'une boîte (en-tête, remplissage, outils, onglets). */
const ONGLETS_PORTOIR = [["puits", "≡", "Tubes"], ["ajout", "➕", "Ajout en série"], ["reglages", "⚙", "Réglages"]];

function fichePortoir(o, grille) {
  const cat = etat.catalogue_objets || {};
  const appareil = etat.appareils.find((a) => a.id === o.appareil);
  const { positions, colonnes } = grille;
  const puits = o.champs?.puits || {};
  const remplis = positions.filter((p) => String(puits[p] || "").trim()).length;
  const taux = Math.round(100 * remplis / (positions.length || 1));
  // Une place choisie dans la 3D s'écrit dans le tableau : on y revient, comme pour une boîte.
  if (ui.puitsChoisi && ui.ongletPuits !== ui.puitsChoisi) ui.ongletObjet = "puits";
  ui.ongletPuits = ui.puitsChoisi || null;
  const reglable = (cat[o.type]?.modele || o.type) === "portoir-ouvert";
  const onglets = ONGLETS_PORTOIR.filter(([cle]) => cle !== "reglages" || reglable);
  const onglet = onglets.some(([cle]) => cle === ui.ongletObjet) ? ui.ongletObjet : "puits";
  const enregistrer = (champs, autres = {}) => {
    const frais = etat.objets_poses?.[o.id] || o;
    return agir("modifier_objet_pose", { id: o.id, nom: frais.nom, tags: frais.tags, quantite: frais.quantite,
      champs: { ...(frais.champs || {}), ...champs }, ...autres });
  };
  const outil = (icone, libelle, onclick, classe = "") => h("button", { type: "button",
    class: `outil-boite${classe ? ` ${classe}` : ""}`, title: traduire(libelle), onclick },
    iconeInterface(icone), h("span", {}, traduire(libelle)));
  const contenu = {
    puits: () => { const [, tableau, fiche] = panneauPuits(o, grille, positions, puits, enregistrer); return [fiche, tableau]; },
    ajout: () => ajoutTubesPortoir(o, positions, puits, enregistrer),
    reglages: () => reglagesPortoir(o, enregistrer),
  }[onglet]();
  return [
    h("header", { class: "boite-entete" },
      h("div", { class: "boite-entete-pastille", "aria-hidden": "true" }, iconeInterface("📦")),
      h("div", { class: "boite-entete-texte" },
        titreModifiable(`objet:${o.id}`, o.nom, (nom) => enregistrer({}, { nom })),
        h("div", { class: "boite-entete-adresse" },
          h("span", { class: "adresse-pastille" }, texteBrut(appareil?.nom || o.appareil), ` · P${o.plateau} · ${o.colonne},${o.rangee}`),
          h("span", { class: "boite-entete-format" }, `${positions.length / colonnes} × ${colonnes}`),
          h("span", { class: "id-discret" }, texteBrut(o.id)),
          lienFournisseur(`objet:${o.type}`, nomObjetCatalogue(o.type, cat[o.type]))))),
    h("div", { class: "boite-remplissage" },
      h("div", { class: "boite-remplissage-chiffres" },
        h("span", {}, h("strong", {}, String(remplis)), ` / ${positions.length} ${traduire("tubes")}`),
        h("span", { class: "boite-remplissage-libres" }, `${positions.length - remplis} ${traduire("places libres")}`)),
      h("div", { class: "jauge", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": taux,
        "aria-label": traduire("Remplissage") }, h("i", { style: `width:${taux}%` }))),
    o.tags.length ? h("div", { class: "fiche-puces" }, o.tags.map((t) => puce(t))) : null,
    h("div", { class: "boite-outils", role: "toolbar", "aria-label": traduire("Actions sur l'objet") },
      outil("✥", "Déplacer", () => document.querySelector(".transit3d") ? Vue3D.mettreDeCote("objet_pose", o.id) : ouvrirObjetPoseDialogue(o.id, true)),
      outil("⧉", "Dupliquer", () => dupliquerObjetPose(o)),
      outil("🏷", "Tags", () => modifierTags(o.nom, o.tags, (tags) => enregistrer({}, { tags }))),
      window.CryoTableauBoite ? outil("🖨", "Plan", () => window.CryoTableauBoite.ouvrirPlanA4(o.id)) : null,
      outil("🗑", "Corbeille", async () => {
        if (await confirmerCorbeille("Mettre l'objet à la corbeille ?", [o.nom], "Mettre à la corbeille")
            && (await agir("retirer_objet_pose", { id: o.id }))?.applique) { fermerFiche(); dessiner(); }
      }, "danger")),
    h("div", { class: "boite-onglets", role: "tablist", "aria-label": traduire("Rubriques de l'objet") },
      onglets.map(([cle, icone, libelle]) => h("button", { type: "button", role: "tab",
        class: cle === onglet ? "actif" : null, "aria-selected": cle === onglet ? "true" : "false",
        onclick: () => { if (cle !== "puits") ui.puitsChoisi = null; ui.ongletObjet = cle; dessiner(); } },
        iconeInterface(icone), h("span", {}, traduire(libelle)),
        cle === "puits" ? h("span", { class: "boite-onglet-compte" }, String(remplis)) : null))),
    h("div", { class: `boite-onglet-contenu onglet-${onglet}`, role: "tabpanel" }, contenu),
  ];
}

/** Un portoir vide du même format, à la première place libre (même plateau, puis les autres de l'appareil). */
async function dupliquerObjetPose(o) {
  const plateaux = Object.entries(etat.plateaux_objets || {}).filter(([cle]) => cle.startsWith(`${o.appareil}:`))
    .map(([cle, p]) => [Number(cle.split(":").pop()), p])
    .sort(([a], [b]) => Math.abs(a - o.plateau) - Math.abs(b - o.plateau));
  for (const [plateau, p] of plateaux)
    for (let rangee = 1; rangee <= p.rangees; rangee++) for (let colonne = 1; colonne <= p.colonnes; colonne++) {
      const place = { appareil: o.appareil, plateau, colonne, rangee };
      if (Piles.essayer(etat, place, { type: o.type })?.niveau !== 0) continue;
      const { puits, puits_details, niveau, ...champs } = o.champs || {};
      const r = await agir("ajouter_objet_pose", { ...place, type: o.type, nom: o.nom, tags: o.tags, champs });
      if (r?.applique) message(traduire("Portoir vide ajouté à la première place libre."));
      return;
    }
  message(traduire("Aucune place libre pour un portoir de plus dans cet appareil."), true);
}

/** Onglet « Ajout en série » d'un portoir : la même saisie que pour une boîte, rangée à la suite. */
function ajoutTubesPortoir(o, positions, puits, enregistrer) {
  const libres = positions.filter((p) => !String(puits[p] || "").trim());
  const { noms, compteur, serie } = saisieNomsTubes(Object.values(puits).map((x) => String(x || "").trim()).filter(Boolean), libres.length);
  const depart = h("select", { name: "depart" }, libres.map((p) => h("option", { value: p }, texteBrut(p))));
  return formulaire(async (v) => {
    const liste = v.noms.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
    const places = libres.slice(Math.max(0, libres.indexOf(v.depart)));
    if (!liste.length) return;
    if (liste.length > places.length)
      return message(`${traduire("Pas assez de places libres à partir de cette position.")} (${places.length})`, true);
    const couleur = teinteBouchon(v.bouchon), details = structuredClone(o.champs?.puits_details || {});
    if (couleur) liste.forEach((_, i) => { details[places[i]] = { ...(details[places[i]] || {}), couleur }; });
    const r = await enregistrer({ puits: { ...puits, ...Object.fromEntries(liste.map((nom, i) => [places[i], nom])) }, puits_details: details });
    if (r?.applique) { ui.ongletObjet = "puits"; dessiner(); }
  },
    champ("Noms des tubes", noms), compteur, serie,
    champ("À partir de la position", depart),
    champGroupe("Couleur du tube", nuancierBouchon("bouchon", "", [["", "Couleur automatique", "∅"]])),
    h("button", { class: "principal", disabled: libres.length ? null : true }, traduire("Ranger les tubes")));
}

/** Onglet « Réglages » d'un portoir ouvert : son format (le nom et les tags se changent dans l'en-tête). */
function reglagesPortoir(o, enregistrer) {
  return formulaire(async (v) => {
    const r = await enregistrer({ nx: Number(v.nx), nz: Number(v.nz) });
    if (r?.applique) message(traduire("Réglages enregistrés."));
  },
    h("div", { class: "reglages-apercu" }, ...dimensionsPortoir(o.champs)),
    h("button", { class: "principal" }, traduire("Enregistrer")));
}

function ficheObjetPose(o) {
  const portoir = grilleObjet(o.type, o.champs);
  if (portoir?.portoir) return fichePortoir(o, portoir);
  const cat = etat.catalogue_objets || {};
  const bouteille = bouteilleReglable(o.type);
  const grille = grilleObjet(o.type, o.champs);
  const n = grille?.n;
  const positions = grille?.positions || [];
  const puits = o.champs?.puits || {};
  const appareil = etat.appareils.find((a) => a.id === o.appareil);
  const onglets = [n ? ["puits", grille.portoir ? "🧪" : "🧫", grille.portoir ? "Tubes" : "Puits"] : null,
    bouteille ? ["apparence", "🧪", "Apparence"] : null,
    ["infos", "✏", "Informations"]].filter(Boolean);
  const onglet = onglets.some(([cle]) => cle === ui.ongletObjet) ? ui.ongletObjet : onglets[0][0];
  // Enregistre les caractéristiques modifiées en gardant le reste de l'objet tel quel.
  const enregistrer = (champs, autres = {}) => agir("modifier_objet_pose", { id: o.id, nom: o.nom, tags: o.tags,
    quantite: o.quantite, champs: { ...(o.champs || {}), ...champs }, ...autres });
  const outil = (icone, libelle, onclick, classe = "") => h("button", { type: "button", class: `outil-boite${classe ? ` ${classe}` : ""}`, title: traduire(libelle), onclick },
    iconeInterface(icone), h("span", {}, traduire(libelle)));
  const remplis = positions.filter((p) => String(puits[p] || "").trim()).length;
  const contenu = {
    puits: () => panneauPuits(o, grille, positions, puits, enregistrer),
    apparence: () => panneauApparence(o, enregistrer),
    infos: () => panneauInfosObjet(o, enregistrer),
  }[onglet]();
  return [
    h("header", { class: "boite-entete objet-entete" },
      h("div", { class: "boite-entete-pastille", "aria-hidden": "true" }, iconeInterface(bouteille ? "🧪" : n ? "🧫" : "📦")),
      h("div", { class: "boite-entete-texte" },
        titreModifiable(`objet:${o.id}`, o.nom, (nom) => enregistrer({}, { nom })),
        h("div", { class: "boite-entete-adresse" },
          h("span", { class: "adresse-pastille" }, texteBrut(appareil?.nom || o.appareil), ` · P${o.plateau} · ${o.colonne},${o.rangee}`),
          h("span", { class: "boite-entete-format" }, texteBrut(nomObjetCatalogue(o.type, cat[o.type]))),
          o.quantite > 1 ? h("span", { class: "boite-entete-format" }, `× ${o.quantite}`) : null,
          lienFournisseur(`objet:${o.type}`, nomObjetCatalogue(o.type, cat[o.type]))))),
    n ? h("div", { class: "boite-remplissage" },
      h("div", { class: "boite-remplissage-chiffres" },
        h("span", {}, h("strong", {}, String(remplis)), ` / ${positions.length} ${traduire(grille.portoir ? "tubes" : "puits")}`),
        h("span", { class: "boite-remplissage-libres" }, `${positions.length - remplis} ${traduire(grille.portoir ? "places libres" : "puits vides")}`)),
      h("div", { class: "jauge", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100,
        "aria-valuenow": Math.round(100 * remplis / (positions.length || 1)) },
        h("i", { style: `width:${Math.round(100 * remplis / (positions.length || 1))}%` }))) : null,
    resumeObjetPose(o, bouteille, n),
    o.tags.length ? h("div", { class: "fiche-puces" }, o.tags.map((t) => puce(t))) : null,
    h("div", { class: "boite-outils", role: "toolbar", "aria-label": traduire("Actions sur l'objet") },
      outil("✥", "Déplacer", () => document.querySelector(".transit3d") ? Vue3D.mettreDeCote("objet_pose", o.id) : ouvrirObjetPoseDialogue(o.id, true)),
      outil("🏷", "Tags", () => modifierTags(o.nom, o.tags, (tags) => enregistrer({}, { tags }))),
      outil("🗑", "Corbeille", async () => {
        if (await confirmerCorbeille("Mettre l'objet à la corbeille ?", [o.nom], "Mettre à la corbeille")
            && (await agir("retirer_objet_pose", { id: o.id }))?.applique) { fermerFiche(); dessiner(); }
      }, "danger")),
    h("div", { class: "boite-onglets", role: "tablist", "aria-label": traduire("Rubriques de l'objet") },
      onglets.map(([cle, icone, libelle]) => h("button", { type: "button", role: "tab", class: cle === onglet ? "actif" : null,
        "aria-selected": cle === onglet ? "true" : "false", onclick: () => { ui.ongletObjet = cle; dessiner(); } },
        iconeInterface(icone), h("span", {}, traduire(libelle))))),
    h("div", { class: `boite-onglet-contenu onglet-${onglet}`, role: "tabpanel" }, contenu),
  ];
}

/**
 * L'essentiel d'un objet posé en un coup d'œil, selon ce qu'il est : pour une bouteille son contenu,
 * son niveau, son lot et depuis quand elle est ouverte ; pour une plaque ce qu'il y a dans les puits ;
 * pour une flasque son passage et son milieu ; pour un carton ce qu'il contient.
 */
function resumeObjetPose(o, bouteille, n) {
  const ch = o.champs || {};
  const faits = [];
  const fait = (libelle, valeur, detail = "") => { if (String(valeur ?? "").trim()) faits.push([libelle, String(valeur), detail]); };
  const depuis = (texte) => {
    const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(texte || "").trim());
    if (!m) return "";
    const jours = Math.floor((Date.now() - new Date(+m[3], +m[2] - 1, +m[1]).getTime()) / 86400000);
    return jours >= 0 ? `${jours} ${traduire(jours > 1 ? "jours" : "jour")}` : "";
  };
  if (bouteille) {
    fait("Contenu", ch.contenu);
    fait("Niveau", ch.remplissage !== undefined && ch.remplissage !== "" ? `${ch.remplissage} %` : "");
    fait("Lot", ch.lot);
    fait("Ouvert le", ch.ouverture, depuis(ch.ouverture));
  } else if (n) {
    // Les trois contenus les plus fréquents de la plaque.
    const compte = new Map();
    for (const v of Object.values(ch.puits || {})) if (String(v).trim()) compte.set(v, (compte.get(v) || 0) + 1);
    const portoir = grilleObjet(o.type, o.champs)?.portoir;
    [...compte].sort((a, b) => b[1] - a[1]).slice(0, 3)
      .forEach(([v, k]) => fait(v, !portoir && k === 1 ? traduire("1 puits") : `${k} ${traduire(portoir ? (k > 1 ? "tubes" : "tube") : "puits")}`));
    fait("Milieu", ch.milieu);
    fait("Passage", ch.passage);
    fait("Date", ch.date, depuis(ch.date));
  } else {
    for (const [cle, libelle] of [["contenu", "Contenu"], ["milieu", "Milieu"], ["passage", "Passage"], ["lot", "Lot"], ["niveau", "Niveau"]])
      fait(libelle, ch[cle]);
    fait("Date", ch.date, depuis(ch.date));
  }
  if (!faits.length) return null;
  return h("dl", { class: "resume-objet" }, faits.map(([libelle, valeur, detail]) => h("div", {},
    h("dt", {}, traduire(libelle)), h("dd", {}, texteBrut(valeur), detail ? h("small", {}, ` · ${detail}`) : null))));
}

/** Puits d'une plaque (ou trous d'un portoir) : le tableau des contenus ; le plan est sur le couvercle de la vue 3D. */
function panneauPuits(o, grille, positions, puits, enregistrer) {
  const brouillon = { ...puits };
  const sauver = async () => {
    const propre = Object.fromEntries(Object.entries(brouillon).map(([k, v]) => [k, String(v || "").trim()]).filter(([, v]) => v));
    if (JSON.stringify(propre) === JSON.stringify(Object.fromEntries(Object.entries(puits).filter(([, v]) => String(v || "").trim()))))
      return;
    await enregistrer({ puits: propre });
  };
  // Remplir une série : un contenu dans une plage de puits (A1:A12, B1:H1…), comme une pipette multicanal.
  const plage = h("input", { placeholder: "A1:A12", "aria-label": traduire("Plage de puits"), class: "plage-puits" });
  const valeur = h("input", { placeholder: traduire("Contenu"), "aria-label": traduire("Contenu de la plage") });
  const serie = h("form", { class: "serie-puits", onsubmit: async (e) => {
    e.preventDefault();
    const [a, b = a] = plage.value.toUpperCase().replace(/\s/g, "").split(/[:\-–]/);
    const coord = (x) => { const m = /^([A-Z])(\d+)$/.exec(x || ""); return m ? [m[1].charCodeAt(0) - 65, Number(m[2]) - 1] : null; };
    const [d, f] = [coord(a), coord(b)];
    if (!d || !f) return message(traduire("Plage de puits invalide (ex. A1:A12)."), true);
    for (const p of positions) {
      const [l, c] = coord(p);
      if (l >= Math.min(d[0], f[0]) && l <= Math.max(d[0], f[0]) && c >= Math.min(d[1], f[1]) && c <= Math.max(d[1], f[1]))
        brouillon[p] = valeur.value;
    }
    await sauver();
  } }, h("span", {}, traduire("Remplir")), plage, h("span", {}, "→"), valeur, h("button", { class: "principal" }, traduire("Appliquer")));
  // Le même tableur que pour les tubes d'une boîte : une ligne par puits rempli, la ligne verte pour
  // remplir le puits choisi (ou le premier vide), les colonnes et modèles partagés.
  const details = o.champs?.puits_details || {};
  const lignes = positions.filter((p) => String(puits[p] || "").trim()).map((p) => ({ id: `puits:${p}`, boite: o.id,
    position: p, tags: details[p]?.tags || [], nom: String(puits[p]), statut: "present", type: "",
    // La couleur et les tags ont leur place à eux : ce ne sont pas des colonnes.
    ...(({ tags, couleur, ...champs }) => ({ champs, bouchon: grille.portoir ? nomBouchon(couleur) : "",
      couleur_vue: grille.portoir ? couleur || window.Vue3D?.teintePortoir?.(String(puits[p])) || "" : "" }))(details[p] || {}) }));
  // Toujours repartir de l'état reçu du serveur : deux saisies rapides ne s'écrasent pas.
  const ecrire = (changer) => {
    const frais = etat.objets_poses?.[o.id] || o;
    const puitsMaj = { ...(frais.champs?.puits || {}) }, detailsMaj = structuredClone(frais.champs?.puits_details || {});
    changer(puitsMaj, detailsMaj);
    const propres = Object.fromEntries(Object.entries(puitsMaj).map(([k, v]) => [k, String(v || "").trim()]).filter(([, v]) => v));
    const detailsPropres = Object.fromEntries(Object.entries(detailsMaj).filter(([k, v]) => propres[k] && Object.keys(v || {}).length));
    return agir("modifier_objet_pose", { id: frais.id, nom: frais.nom, tags: frais.tags, quantite: frais.quantite,
      champs: { ...(frais.champs || {}), puits: propres, puits_details: detailsPropres } });
  };
  const source = {
    // Portoir : les mêmes mots que pour les tubes d'une boîte (Pos, Nom, Ranger).
    portoir: grille.portoir,
    placeChoisie: ui.puitsChoisi && !String(puits[ui.puitsChoisi] || "").trim() ? ui.puitsChoisi : null,
    ouverte: (l) => ui.puitsChoisi === l.position,
    ouvrir: (l) => { ui.puitsChoisi = ui.puitsChoisi === l.position ? null : l.position; dessiner(); },
    modifier: (l, m) => ecrire((pu, de) => {
      if (m.nom !== undefined) { pu[l.position] = m.nom; return; }
      if (m.tags) {
        const d = de[l.position] ||= {};
        if (m.tags.length) d.tags = m.tags; else delete d.tags;
        return;
      }
      const [cle, v] = Object.entries(m.champs || {})[0] || [];
      const d = de[l.position] ||= {};
      if (m.couleur !== undefined) {
        if (m.couleur) d.couleur = m.couleur; else delete d.couleur;
        return;
      }
      if (v) d[cle] = v; else delete d[cle];
    }),
    creer: async (nom, p, couleur = "") => { ui.puitsChoisi = null;
      return ecrire((pu, de) => { pu[p] = nom; if (couleur) (de[p] ||= {}).couleur = couleur; }); },
    deplacer: (l, vers) => { ui.puitsChoisi = vers;
      return ecrire((pu, de) => { pu[vers] = pu[l.position]; delete pu[l.position];
        if (de[l.position]) { de[vers] = de[l.position]; delete de[l.position]; } }); },
    vider: (choisis) => ecrire((pu) => { for (const l of choisis) delete pu[l.position]; }),
  };
  const pseudo = { id: o.id, gabarit: "", plaque: grille.portoir ? "" : "oui", positions: positions.map((p) => ({ texte: p })) };
  const tableau = window.CryoTableauBoite ? window.CryoTableauBoite.dessiner(pseudo, lignes, source) : null;
  const choisi = grille.portoir && lignes.find((l) => l.position === ui.puitsChoisi);
  return [serie, tableau, choisi ? ficheTubePortoir(o, choisi, source, positions.filter((p) => !String(puits[p] || "").trim())) : null];
}

/** Tube choisi dans un portoir : la même fiche que pour un tube de boîte, avec le tube 3D couché. */
function ficheTubePortoir(o, l, source, libres) {
  const pcr = (etat.catalogue_objets?.[o.type]?.modele || o.type) === "portoir-pcr";
  const type = pcr ? "Tube PCR 0,2 mL" : "Microtube 1,5 mL";
  const outil = (icone, libelle, onclick, classe = "") => h("button", { type: "button", class: `outil-fiche ${classe}`,
    title: traduire(libelle), onclick }, h("span", { class: "outil-icone", "aria-hidden": "true" }, icone), h("span", {}, traduire(libelle)));
  const nuances = nuancierBouchon("bouchon", l.bouchon, [["", "Couleur automatique", "∅"]]);
  nuances.addEventListener("change", (e) => source.modifier(l, { couleur: teinteBouchon(e.target.value) }));
  const faits = Object.entries(l.champs).filter(([, v]) => String(v ?? "").trim());
  const bibliotheque = etat.configuration?.bibliotheque_variables || {};
  return h("div", { class: "bloc fiche-tube" },
    h("div", { class: "fiche-tube-entete", style: l.couleur_vue ? `--couleur-tube:${l.couleur_vue}` : null },
      profilTube({ nom: l.nom, type_tube: type, couleur_vue: l.couleur_vue }),
      h("div", { class: "fiche-entete-texte" },
        h("h3", {}, texteBrut(l.nom)),
        l.tags.length ? h("div", { class: "tags-tube" }, l.tags.map((nom) => puce(nom))) : null,
        h("small", {}, traduire(type)),
        h("div", { class: "fiche-adresse" }, h("span", { class: "adresse-pastille" }, `${traduire("Position")} ${l.position}`))),
      h("button", { type: "button", class: "fermer", "aria-label": "Fermer la fiche du tube", title: "Fermer la fiche du tube",
        onclick: () => { ui.puitsChoisi = null; dessiner(); } }, "✕")),
    rubrique("Détails et actions", false,
      champGroupe("Couleur du tube", nuances),
      champ("Déplacer vers", h("select", { disabled: libres.length ? null : true,
        onchange: (e) => { if (e.target.value) source.deplacer(l, e.target.value); } },
        h("option", { value: "" }, l.position), libres.map((p) => h("option", { value: p }, p)))),
      h("div", { class: "barre-fiche" },
        outil("🏷", "Tags", () => modifierTags(l.nom, l.tags, (tags) => source.modifier(l, { tags }))),
        outil("🗑", "Retirer", () => { ui.puitsChoisi = null; source.vider([l]); }, "danger")),
      faits.length ? h("dl", { class: "fiche-tube-faits" }, faits.map(([k, v]) =>
        h("div", {}, h("dt", {}, termeFourni(bibliotheque[k]?.libelle || k)), h("dd", {}, texteBrut(String(v)))))) : null));
}

/** Apparence d'une bouteille : bouchon, liquide et remplissage, suivis en direct par la vue 3D. */
function panneauApparence(o, enregistrer) {
  const ch = { ...(o.champs || {}) };
  const courant = { bouchon: ch.bouchon || "", couleur: ch.couleur || "", remplissage: Number(ch.remplissage ?? 70) };
  let file = Promise.resolve();
  // Pendant le geste, la vue 3D suit ; on enregistre quand le geste est fini (un clic, le curseur lâché).
  const apercu = (modif) => {
    Object.assign(courant, modif);
    jauge.style.setProperty("--liquide", courant.couleur || "#7fb3d5");
    window.Vue3D?.apercuObjetPose?.(o.id, { ...courant, remplissage: String(courant.remplissage) });
  };
  // Un enregistrement à la fois : un second geste pendant l'envoi du premier attend son tour.
  const valider = () => {
    file = file.then(() => enregistrer({ ...courant, remplissage: String(courant.remplissage) })).catch(() => {});
  };
  const appliquer = (modif) => { apercu(modif); valider(); };
  const nuancier = (liste, cle, libelle) => h("div", { class: "apparence-ligne" },
    h("span", { class: "apparence-titre" }, traduire(libelle)),
    h("div", { class: "nuancier nuancier-grand", role: "radiogroup", "aria-label": traduire(libelle) },
      liste.map(([c, nom]) => h("label", { class: "nuance", title: traduire(nom) },
        h("input", { type: "radio", name: `apparence-${cle}`, value: c, checked: courant[cle] === c || null,
          onchange: () => appliquer({ [cle]: c }) }),
        h("span", { style: `--nuance:${c}` }))),
      couleurLibre(`apparence-${cle}`, courant[cle], liste.map(([c]) => c), {
        apercu: (hex) => apercu({ [cle]: hex }), change: (hex) => appliquer({ [cle]: hex }) })));
  const sortie = h("output", { class: "apparence-pourcent" }, `${courant.remplissage} %`);
  const jauge = h("div", { class: "apparence-niveau", style: `--niveau:${courant.remplissage}%;--liquide:${courant.couleur || "#7fb3d5"}` });
  return h("section", { class: "apparence-objet" },
    h("p", { class: "aide" }, traduire("Chaque réglage se voit tout de suite sur la bouteille, à gauche.")),
    nuancier(COULEURS_BOUCHON_FLACON, "bouchon", "Couleur du bouchon"),
    nuancier(COULEURS_LIQUIDE, "couleur", "Couleur du liquide"),
    h("div", { class: "apparence-ligne" },
      h("span", { class: "apparence-titre" }, traduire("Remplissage")),
      h("div", { class: "apparence-remplissage" }, jauge,
        h("input", { type: "range", min: 0, max: 100, step: 5, value: courant.remplissage, "aria-label": traduire("Remplissage"),
          oninput: (e) => {
            const v = Number(e.currentTarget.value);
            sortie.textContent = `${v} %`;
            jauge.style.setProperty("--niveau", `${v}%`);
            apercu({ remplissage: v });
          }, onchange: valider }), sortie)),
    h("div", { class: "apparence-ligne" },
      h("span", { class: "apparence-titre" }, traduire("Contenu")),
      h("input", { value: ch.contenu || "", placeholder: traduire("ex. PBS 1×, éthanol 70 %"),
        onchange: (e) => enregistrer({ ...courant, remplissage: String(courant.remplissage), contenu: e.currentTarget.value }) })));
}

/** Informations générales d'un objet posé : nom, tags, quantité, caractéristiques et variables. */
function panneauInfosObjet(o, enregistrer) {
  const connus = ["puits", "contenu", "niveau", "remplissage", "couleur", "bouchon", "lot", "ouverture", "passage", "date", "milieu"];
  const variables = new Set(Object.keys(o.champs || {}).filter((c) => !connus.includes(c)));
  const lignesVariables = h("div", { class: "fiche-caracteristiques" });
  const afficherVariable = (cle, valeur) =>
    lignesVariables.append(champ(libVariable(cle), h("input", { name: "variable:" + cle, value: valeur })));
  for (const cle of variables) afficherVariable(cle, o.champs[cle]);
  const ajouterVariable = (cle) => { if (variables.has(cle)) return; variables.add(cle); afficherVariable(cle, ""); };
  const bouteille = bouteilleReglable(o.type);
  return formulaire(async (v) => {
    const champs = {};
    for (const [k, x] of Object.entries(v)) if (k.startsWith("champ:")) champs[k.slice(6)] = x;
    for (const cle of variables) champs[cle] = v["variable:" + cle] || "";
    await enregistrer(champs, { nom: v.nom, tags: v.tags, ...(v.quantite ? { quantite: Number(v.quantite) } : {}) });
  },
    champ("Nom", h("input", { name: "nom", value: o.nom, required: true, autocomplete: "off" })),
    champTags(o.tags.join(", ")),
    champ("Quantité", h("input", { type: "number", name: "quantite", min: 1, max: o.quantite, value: o.quantite,
      title: traduire("Pour en ajouter, posez de nouveaux objets.") })),
    // Pour une bouteille, l'apparence a son onglet : ici seulement le lot et la date d'ouverture.
    bouteille ? h("div", { class: "fiche-caracteristiques" },
      champ("Lot / référence", h("input", { name: "champ:lot", value: o.champs?.lot || "" })),
      champ("Ouvert le", h("input", { name: "champ:ouverture", value: o.champs?.ouverture || "", placeholder: "jj/mm/aaaa" })))
      : champsCaracteristiques(o.type, o.champs || {}),
    lignesVariables,
    h("div", { class: "fiche-objet-actions" },
      h("button", { type: "button", onclick: () => ouvrirBibliothequeVariables((cles) => cles.forEach(ajouterVariable)) },
        "＋ ", traduire("Variables")),
      h("button", { class: "principal" }, traduire("Enregistrer"))));
}

/** Ancienne fiche en fenêtre : sert encore pour déplacer un objet vers un autre plateau. */
function ouvrirObjetPoseDialogue(id, enDeplacement = false) {
  const o = etat.objets_poses[id];
  if (!o) return;
  const zone = h("div", {});
  const d = dialogueObjet(zone);
  d.classList.add("vitrine", "fiche-objet-pose");
  const cat = etat.catalogue_objets;
  const appareil = etat.appareils.find((a) => a.id === o.appareil);
  // L'objet en grand, comme dans la vitrine, à côté de ce que l'on peut modifier tout de suite.
  const apercu = () => {
    const image = h("img", { alt: "", class: "vitrine-image", draggable: "false" });
    const cadre = h("span", { class: "vitrine-scene vitrine-scene-fiche" }, h("span", { class: "vitrine-socle" }), image);
    import("./3d/vitrine.js").then((v) => {
      const def = v.definitionObjet(o.type, cat);
      if (def && v.MODELES_VITRINE.has(def.modele)) v.imageObjet(o.type, 360).then((src) => { image.src = src; cadre.classList.add("prete"); });
      else import("./3d/vignettes.js").then(({ placerVignette3d }) => {
        image.replaceWith(placerVignette3d(cat[o.type]?.modele || o.type, h("span", { class: "objet-repli" }, "◇"), { miniature: true, contenu: true }));
        cadre.classList.add("prete");
      });
    }).catch(() => {});
    return cadre;
  };
  const entete = (titre) => h("header", { class: "vitrine-entete" },
    h("div", {}, h("p", { class: "vitrine-surtitre" }, texteBrut(appareil?.nom || o.appareil), " · ", traduire("Plateau"), " ",
      String(o.plateau), " · ", `${o.colonne}, ${o.rangee}`), h("h2", {}, titre)),
    h("div", { class: "vitrine-actions-haut" },
      h("button", { type: "button", class: "fermer", "aria-label": traduire("Fermer"), onclick: () => d.close() }, "×")));
  function dessiner() {
    const n = cat[o.type]?.options?.puits;
    const positions = positionsPuits(n);
    const connus = ["puits", "contenu", "niveau", "remplissage", "couleur", "lot", "ouverture", "passage", "date", "milieu"];
    const variables = new Set(Object.keys(o.champs || {}).filter((c) => !connus.includes(c)));
    const lignesVariables = h("div", { class: "fiche-caracteristiques" });
    const afficherVariable = (cle, valeur) =>
      lignesVariables.append(champ(libVariable(cle), h("input", { name: "variable:" + cle, value: valeur })));
    const ajouterVariable = (cle) => { if (variables.has(cle)) return; variables.add(cle); afficherVariable(cle, ""); };
    for (const cle of variables) afficherVariable(cle, o.champs[cle]);
    const modeles = etat.configuration?.modeles_tubes || [];
    const f = formulaire(async (v) => {
      const champs = { ...o.champs };
      for (const [k, x] of Object.entries(v)) if (k.startsWith("champ:")) champs[k.slice(6)] = x;
      if (n) champs.puits = Object.fromEntries(positions.filter((p) => v[p]).map((p) => [p, v[p]]));
      for (const cle of variables) champs[cle] = v["variable:" + cle] || "";
      const r = await agir("modifier_objet_pose", { id, nom: v.nom, tags: v.tags, champs,
        ...(v.quantite ? { quantite: Number(v.quantite) } : {}) });
      if (r?.applique) d.close();
    },
      h("div", { class: "vitrine-fiche-titre" }, h("strong", {}, texteBrut(nomObjetCatalogue(o.type, cat[o.type])))),
      h("div", { class: "vitrine-fiche-champs" },
        champ("Nom", h("input", { name: "nom", value: o.nom, required: true, autocomplete: "off" })),
        champTags(o.tags.join(", ")),
        champ("Quantité", h("input", { type: "number", name: "quantite", min: 1, max: o.quantite, value: o.quantite,
          title: traduire("Pour en ajouter, posez de nouveaux objets.") }))),
      champsCaracteristiques(o.type, o.champs || {}),
      n ? h("details", { class: "fiche-puits", open: true }, h("summary", {}, `${traduire("Puits")} · ${n}`),
        h("div", { class: "grille-puits", style: `--colonnes-puits:${({ 6: 3, 12: 4, 24: 6, 48: 8, 96: 12, 384: 24 })[n]}` },
          positions.map((p) => h("label", {}, texteBrut(p), h("input", { name: p, value: o.champs?.puits?.[p] || "" }))))) : null,
      lignesVariables,
      h("div", { class: "fiche-objet-actions" },
        modeles.length ? h("select", { "aria-label": traduire("Modèle de colonnes"), onchange: (e) => {
          const modele = modeles.find((m) => m.id === e.target.value);
          for (const cle of modele?.colonnes || []) if (cle !== "nom" && cle !== "position") ajouterVariable(cle);
        } }, h("option", { value: "" }, traduire("Modèle de colonnes…")), modeles.map((m) => h("option", { value: m.id }, texteBrut(m.nom)))) : null,
        h("button", { type: "button", onclick: () => ouvrirBibliothequeVariables((cles) => cles.forEach(ajouterVariable)) },
          "＋ ", traduire("Variables")),
        h("button", { type: "button", onclick: deplacer }, traduire("Déplacer…")),
        h("button", { class: "principal" }, traduire("Enregistrer"))));
    f.classList.add("vitrine-fiche");
    zone.replaceChildren(entete(texteBrut(o.nom)), h("div", { class: "vitrine-detail" }, apercu(), f));
  }
  function deplacer() {
    const destinations = Object.entries(etat.plateaux_objets).filter(([, p]) => p.compatibles.includes(o.type));
    const f = formulaire(async (v) => {
      const [appareil, plateau] = v.destination.split(":");
      d.close(); await agir("deplacer_objet_pose", { id, appareil, plateau: Number(plateau),
        colonne: Number(v.colonne), rangee: Number(v.rangee), empiler: true });
    }, champ("Plateau", h("select", { name: "destination" }, destinations.map(([cle]) =>
      h("option", { value: cle, selected: cle === `${o.appareil}:${o.plateau}` || null }, texteBrut(cle))))),
      champ("Colonne", h("input", { name: "colonne", type: "number", min: 1, value: o.colonne })),
      champ("Rangée", h("input", { name: "rangee", type: "number", min: 1, value: o.rangee })),
      h("div", { class: "fiche-objet-actions" }, h("button", { type: "button", onclick: dessiner }, traduire("Annuler")),
        h("button", { class: "principal" }, traduire("Déplacer"))));
    zone.replaceChildren(entete(traduire("Déplacer")), f);
  }
  if (enDeplacement) deplacer();
  else dessiner();
}

function grilleApercuParametrage(lignes, colonnes, types = []) {
  const format = { lignes:Number(lignes), colonnes:Number(colonnes) };
  const zone = h("div", { class:"parametrage-apercu-grille" });
  if (!Object.values(format).every(n => Number.isInteger(n) && n >= 1 && n <= 26)) return zone;
  const volume = types.length === 1 && ["TT04","TT05"].includes(types[0]) ? types[0] : null;
  import("./3d/vignettes.js").then(({placerVignette3d}) => {
    if (zone.isConnected) zone.replaceChildren(placerVignette3d(volume ? "boite-falcon" : "boite-grille",
      h("span", {}, `${lignes} × ${colonnes}`), { miniature:true, taille:384, format, volume }));
  });
  return zone;
}

async function enregistrerParametrageBoite(boite, parametres) {
  try {
    const apercu = await appel("/api/calcul", { calcul: "apercu_parametrage_boite", parametres });
    parametres.empreinte = apercu.empreinte;
    if (apercu.empreinte) {
      const changements = apercu.changement?.tubes || [];
      const lignes = [
        `${traduire("Format actuel")}: ${apercu.ancien}`,
        `${traduire("Nouveau format")}: ${apercu.nouveau} · ${apercu.lignes} × ${apercu.colonnes}`,
        `${traduire("Types de tubes")}: ${apercu.types.join(" · ") || traduire("Types standards")}`,
        `${changements.length} ${traduire("tube(s) vérifié(s) ; les coordonnées restent identiques.")}`,
        ...changements.slice(0, 12).map((t) => `${t.id} · ${t.nom}: ${t.avant} → ${t.apres}`),
        changements.length > 12 ? `… ${changements.length - 12} ${traduire("autre(s) tube(s)")}` : "",
      ].filter(Boolean);
      if (!(await confirmer(traduire("Vérifier le changement de format"), lignes,
        traduire("Enregistrer les réglages")))) return;
    }
    await agir("parametrer_boite", { ...parametres, boite, gabarit: parametres.gabarit });
  } catch (e) { message(e.message, true); }
}

/** Noms proposés pour des copies : le numéro final continue (« Vaccin 4 » → « Vaccin 5 »), sans doublon. */
function nomsDeCopies(nom, nombre) {
  const m = String(nom || "").match(/^(.*?)(\d{1,9})$/);
  const prefixe = m ? m[1] : `${nom} `, largeur = m ? m[2].length : 0;
  const pris = new Set(Object.values(etat.boites).map((x) => x.contenu.toLocaleLowerCase()));
  const noms = [];
  for (let n = m ? Number(m[2]) + 1 : 2; noms.length < nombre; n++) {
    const propose = prefixe + String(n).padStart(largeur, "0");
    if (!pris.has(propose.toLocaleLowerCase())) noms.push(propose);
  }
  return noms;
}

/** « Dupliquer » : la copie est prête d'emblée (nom suivant, première place libre après l'originale). */
function ouvrirDuplicationBoites(b) {
  ui.duplicationBoites = { source: b.id, nombre: 1, noms: nomsDeCopies(b.contenu, 1), mode: "auto",
    destinations: [], apercu: null, erreur: "" };
  dessiner();
  previsualiserDuplicationBoites(ui.duplicationBoites);
}

function parametresDuplication(duplication, avecPlaces) {
  const parametres = { boite: duplication.source, nombre: duplication.nombre, noms: [...duplication.noms] };
  if (avecPlaces) parametres.destinations = [...duplication.destinations];
  return parametres;
}

function reglerNombreCopies(duplication, nombre) {
  nombre = Math.max(1, Math.min(100, Math.round(Number(nombre)) || 1));
  if (nombre === duplication.nombre) return;
  duplication.nombre = nombre;
  duplication.noms = [...duplication.noms.slice(0, nombre),
    ...nomsDeCopies(duplication.noms.at(-1) || etat.boites[duplication.source].contenu, nombre).slice(0, Math.max(0, nombre - duplication.noms.length))];
  duplication.places = null;   // les places choisies à la main ne correspondent plus au nombre
  previsualiserDuplicationBoites(duplication);
}

async function previsualiserDuplicationBoites(duplication) {
  const demande = duplication.demande = (duplication.demande || 0) + 1;
  try {
    const apercu = await appel("/api/calcul", { calcul: "apercu_duplication_boites",
      parametres: parametresDuplication(duplication, Boolean(duplication.places)) });
    if (ui.duplicationBoites !== duplication || demande !== duplication.demande) return;
    duplication.apercu = apercu;
    duplication.erreur = "";
    duplication.destinations = apercu.boites.map((x) => x.adresse);
    dessiner();
  } catch (e) {
    if (ui.duplicationBoites !== duplication || demande !== duplication.demande) return;
    duplication.apercu = null;
    duplication.places = null;
    duplication.erreur = e.message;
    await charger(); // l'inventaire a pu changer chez un collègue
    if (ui.duplicationBoites !== duplication) return;
    retirerPlacesOccupees(duplication);
    dessiner();
  }
}

/** Choix des places à la main, dans le plan ou en 3D : on clique les places libres voulues. */
function choisirPlacesDuplication() {
  const duplication = ui.duplicationBoites;
  if (!duplication) return;
  duplication.mode = "manuel";
  duplication.destinations = [];
  ui.boite = ui.tube = null;
  ui.deplacement = { type: "duplication_boites" };
  const appareil = etat.boites[duplication.source]?.appareil;
  if (appareil) aller(appareil); else dessiner();
}

/** Les places sont choisies : retour à la carte, qui montre où ira chaque copie. */
function validerPlacesDuplication() {
  const duplication = ui.duplicationBoites, source = etat.boites[duplication?.source];
  if (!source || duplication.destinations.length !== duplication.nombre) return;
  duplication.mode = "auto";
  duplication.places = true;
  ui.deplacement = null;
  ui.boite = source.id;
  ui.appareil = source.appareil;
  dessiner();
  previsualiserDuplicationBoites(duplication);
}

function annulerDuplicationBoites() {
  const source = ui.duplicationBoites?.source;
  ui.duplicationBoites = null;
  ui.deplacement = null;
  if (source && etat.boites[source]) {
    ui.boite = source;
    ui.appareil = etat.boites[source].appareil;
  }
  dessiner();
}

async function creerBoitesDupliquees() {
  const duplication = ui.duplicationBoites;
  if (!duplication?.apercu || duplication.enCours) return;
  if (duplication.noms.some((nom) => !nom.trim())) return message(traduire("Donnez un nom à chaque copie."), true);
  duplication.enCours = true;
  let resultat = null;
  try {
    // Les noms ont pu être retouchés depuis l'aperçu : l'empreinte est recalculée sur ce que l'on voit.
    const parametres = parametresDuplication(duplication, true);
    const { empreinte } = await appel("/api/calcul", { calcul: "apercu_duplication_boites", parametres });
    resultat = await agir("dupliquer_boites", { ...parametres, empreinte });
  } catch (e) { message(e.message, true); }
  duplication.enCours = false;
  if (ui.duplicationBoites !== duplication) return;
  if (resultat?.applique || resultat?.en_attente) {
    ui.duplicationBoites = null;
    dessiner();
    if (resultat.applique) message(`${traduire("Copie rangée en")} ${duplication.destinations.join(", ")}`);
  } else if (!resultat) {
    // Une place a pu être prise entre-temps : on en propose d'autres, sans perdre les noms.
    await charger();
    if (ui.duplicationBoites !== duplication) return;
    retirerPlacesOccupees(duplication);
    duplication.places = null;
    previsualiserDuplicationBoites(duplication);
  }
}

function panneauDuplicationBoites(b) {
  const d = ui.duplicationBoites;
  const nombre = h("input", { type: "number", min: 1, max: 100, value: d.nombre, "aria-label": "Nombre de copies",
    onchange: (e) => reglerNombreCopies(d, e.currentTarget.value) });
  const pas = (signe, delta, libelle) => h("button", { type: "button", "aria-label": libelle, title: libelle,
    disabled: d.nombre + delta < 1 || d.nombre + delta > 100 || null, onclick: () => reglerNombreCopies(d, d.nombre + delta) }, signe);
  return h("form", { class: "duplication", onsubmit: (e) => { e.preventDefault(); creerBoitesDupliquees(); } },
    h("div", { class: "duplication-nombre" }, h("span", {}, "Combien de copies ?"),
      h("span", { class: "pas-a-pas" }, pas("−", -1, "Une copie de moins"), nombre, pas("+", 1, "Une copie de plus"))),
    h("ul", { class: "duplication-copies" }, d.noms.map((nom, i) => h("li", {},
      h("i", { "aria-hidden": "true", style: `--couleur-boite:${b.couleur || "var(--accent)"}` }, String(i + 1)),
      h("input", { value: nom, maxlength: 160, required: true, autocomplete: "off", "aria-label": `${traduire("Nom de la copie")} ${i + 1}`,
        oninput: (e) => { d.noms[i] = e.currentTarget.value; } }),
      h("span", { class: "duplication-place" }, d.apercu?.boites[i] ? texteBrut(`→ ${d.apercu.boites[i].adresse}`) : "…")))),
    d.erreur ? h("p", { class: "duplication-erreur", role: "alert" }, texteBrut(traduire(d.erreur))) : null,
    h("p", { class: "aide" }, "Mêmes format, couleur, tags et réglages ; les copies sont vides."),
    h("div", { class: "actions" },
      h("button", { type: "button", onclick: choisirPlacesDuplication }, "Choisir les places"),
      h("button", { class: "principal", disabled: !d.apercu || null },
        texteBrut(d.nombre > 1 ? `${traduire("Créer")} ${d.nombre} ${traduire("copies")}` : traduire("Créer la copie")))));
}

/** Nom de la boîte, dans l'en-tête : un clic l'ouvre, Entrée (ou un clic ailleurs) l'enregistre, Échap annule. */
/** Lien vers le fournisseur d'un modèle : « boite:GB01 », « rack:… », « tube:… », « objet:… », « modele:… », « appareil:… ». */
const champLienFournisseur = (quoi = null) => champ("Lien du fournisseur", h("input", { name: "lien", type: "text", inputmode: "url", maxlength: 500, autocomplete: "off",
  placeholder: "https://…", value: (quoi && etat.configuration?.liens_fournisseurs?.[quoi]) || "" }));
function lienFournisseur(quoi, nom, siConnu = false) {
  const lien = etat.configuration?.liens_fournisseurs?.[quoi];
  if (siConnu && !lien) return null;
  const regler = () => {
    const d = $("dialogue");
    const enregistrer = async (valeur) => { if ((await agir("modifier_lien_fournisseur", { quoi, lien: valeur }))?.applique) d.close(); };
    d.replaceChildren(h("h3", {}, "Lien du fournisseur"), h("p", {}, h("strong", {}, typeof nom === "string" ? texteBrut(nom) : nom)),
      formulaire((v) => enregistrer(v.lien), champLienFournisseur(quoi),
        h("p", { class: "aide" }, "La page où commander cet article. Toute l'équipe la retrouve d'un clic."),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Enregistrer"),
          lien ? h("button", { type: "button", onclick: () => enregistrer("") }, "Retirer le lien") : null,
          h("button", { type: "button", onclick: () => d.close() }, "Annuler"))));
    d.showModal();
    d.querySelector("input").select();
  };
  // L'adresse a été vérifiée à l'enregistrement ; on la revérifie, un classeur se modifie aussi à la main.
  if (!/^https?:\/\//i.test(lien || "")) return h("button", { type: "button", class: "lien-fournisseur vide", onclick: regler }, "＋ ", traduire("Lien du fournisseur"));
  return h("span", { class: "lien-fournisseur" },
    h("a", { href: lien, target: "_blank", rel: "noopener noreferrer", title: lien }, traduire("Fournisseur"), " ↗"),
    h("button", { type: "button", title: traduire("Changer le lien"), "aria-label": traduire("Changer le lien"), onclick: regler }, "✎"));
}

function titreModifiable(cle, nom, enregistrer) {
  if (ui.titreModifie !== cle) return h("h2", {}, h("button", { type: "button", class: "titre-modifiable",
    title: traduire("Cliquez pour renommer"), onclick: () => { ui.titreModifie = cle; ui.noteOuverte = null; dessinerFiche(); } },
    h("span", {}, texteBrut(nom)), iconeInterface("✎")));
  let fini = false;
  const saisie = h("input", { class: "titre-saisie", value: nom, maxlength: 160, autocomplete: "off", "aria-label": "Nom" });
  const clore = async (garder) => {
    if (fini) return;
    fini = true;
    const neuf = saisie.value.trim();
    ui.titreModifie = null;
    if (garder && neuf && neuf !== nom) await enregistrer(neuf);
    dessinerFiche();
  };
  saisie.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); clore(true); }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); clore(false); }
  });
  saisie.addEventListener("blur", () => { if (saisie.isConnected) clore(true); });
  requestAnimationFrame(() => { if (saisie.isConnected && document.activeElement !== saisie) { saisie.focus({ preventScroll: true }); saisie.select(); } });
  return h("h2", {}, saisie);
}

/* Panneau d'une boîte ouverte (refonte) :
   1. en-tête : couleur, nom, adresse, format, remplissage, étiquettes ;
   2. barre d'outils : Déplacer, Dupliquer, Tags, Plan, Corbeille ;
   3. onglets : Tubes (tableau et fiche du tube choisi), Ajouter, Réglages, Photo.
   Une seule chose à la fois sous les onglets : le panneau reste court et lisible. */
const ONGLETS_BOITE = [["tubes", "≡", "Tubes"], ["ajout", "➕", "Ajout en série"], ["reglages", "⚙", "Réglages"], ["photo", "📷", "Photo"]];

/** Note libre d'une boîte ou d'un tube, comme un papier collé dessus : un clic l'ouvre, on écrit, on enregistre. */
function blocNote(cle, valeur, enregistrer) {
  const ouvrir = (oui) => { ui.noteOuverte = oui ? cle : null; if (oui) ui.titreModifie = null; dessinerFiche(); };
  if (ui.noteOuverte !== cle) return valeur
    ? h("button", { type: "button", class: "note-collee", title: "Modifier la note", onclick: () => ouvrir(true) },
      iconeInterface("📝"), h("span", {}, texteBrut(valeur)))
    : h("button", { type: "button", class: "note-ajout", onclick: () => ouvrir(true) }, "📝 Ajouter une note");
  const saisie = h("textarea", { rows: 3, maxlength: 2000, placeholder: "Écrire une note…", "aria-label": "Note" }, texteBrut(valeur || ""));
  const valider = async (texte) => {
    if (texte.trim() === (valeur || "").trim()) return ouvrir(false);
    if ((await enregistrer(texte.trim()))?.applique) ouvrir(false);
  };
  saisie.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); valider(saisie.value); }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); ouvrir(false); }
  });
  requestAnimationFrame(() => { if (saisie.isConnected && document.activeElement !== saisie) { saisie.focus({ preventScroll: true }); saisie.setSelectionRange(saisie.value.length, saisie.value.length); } });
  return h("div", { class: "note-edition" }, saisie, h("div", { class: "actions" },
    valeur ? h("button", { type: "button", class: "danger", onclick: () => valider("") }, "Effacer la note") : null,
    h("button", { type: "button", onclick: () => ouvrir(false) }, "Annuler"),
    h("button", { type: "button", class: "principal", onclick: () => valider(saisie.value) }, "Enregistrer la note")));
}

function ficheBoite(b) {
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const tube = ui.tube && etat.tubes[ui.tube]?.boite === b.id ? etat.tubes[ui.tube] : null;
  const emprunt = etat.emprunts.find((e) => e.objet === b.id && e.actif);
  const capacite = b.capacite || b.positions.length || 0;
  const presents = tubes.filter((t) => t.statut === "present").length;
  const taux = capacite ? Math.min(100, Math.round(100 * tubes.length / capacite)) : 0;
  const gabarit = (etat.configuration?.gabarits_boites || []).find((g) => g.id === b.gabarit);
  const format = b.lignes > 1 && b.colonnes > 1 ? `${b.lignes} × ${b.colonnes}` : gabarit?.nom || "";
  // Un tube ou une place choisis dans le plan ramènent sur l'onglet « Tubes » (une fois, au moment du choix).
  if (tube && ui.ongletTube !== tube.id) ui.ongletBoite = "tubes";
  // Une place libre choisie : le nouveau tube s'écrit dans la ligne « Nouveau tube » du tableau.
  if (ui.position && ui.ongletPosition !== ui.position) ui.ongletBoite = "tubes";
  ui.ongletTube = tube?.id || null;
  ui.ongletPosition = ui.position || null;
  const onglet = ONGLETS_BOITE.some(([id]) => id === ui.ongletBoite) ? ui.ongletBoite : "tubes";
  // Une autre boîte ouverte abandonne la copie en préparation (sauf pendant le choix des places).
  if (ui.duplicationBoites && ui.duplicationBoites.mode !== "manuel" && ui.duplicationBoites.source !== b.id) ui.duplicationBoites = null;
  const enDuplication = ui.duplicationBoites?.source === b.id;
  const outil = (icone, libelle, onclick, classe = "") => h("button", { type: "button",
    class: `outil-boite${classe ? ` ${classe}` : ""}`, title: libelle, onclick },
    iconeInterface(icone), h("span", {}, libelle));
  const contenu = {
    tubes: () => [
      tube ? ficheTube(tube) : null,
      window.CryoTableauBoite
      ? window.CryoTableauBoite.dessiner(b, tubes)
      : [grille(b, tubes), legendeCouleurs(tubes)]],
    ajout: () => ui.deplacement
      ? h("p", { class: "aide" }, traduire("Terminez le déplacement en cours avant d'ajouter des tubes."))
      : ajoutTubes(b),
    reglages: () => reglagesBoite(b),
    photo: () => panneauPhotoBoite(b),
  }[onglet]();
  return [
    h("header", { class: "boite-entete", style: b.couleur ? `--couleur-boite:${b.couleur}` : null },
      h("div", { class: "boite-entete-pastille", "aria-hidden": "true" }, iconeInterface(b.plaque ? "🧫" : "📦")),
      h("div", { class: "boite-entete-texte" },
        titreModifiable(`boite:${b.id}`, b.contenu, (contenu) => agir("modifier", { boite: b.id, contenu })),
        h("div", { class: "boite-entete-adresse" },
          h("span", { class: "adresse-pastille" }, texteBrut(b.adresse)),
          // Une plaque se dit par son nombre de puits (« Plaque 24 puits »), pas par sa grille.
          b.plaque ? h("span", { class: "boite-entete-format" }, terme(gabarit?.nom || `Plaque ${capacite} puits`))
            : format ? h("span", { class: "boite-entete-format" }, terme(format)) : null,
          lienFournisseur(`boite:${b.gabarit}`, terme(gabarit?.nom || format || ""), true),
          h("span", { class: "id-discret" }, texteBrut(b.id))))),
    capacite ? h("div", { class: "boite-remplissage" },
      h("div", { class: "boite-remplissage-chiffres" },
        h("span", {}, h("strong", {}, String(tubes.length)), ` / ${capacite} ${traduire(b.plaque ? "puits remplis" : "tubes")}`),
        tubes.length > presents ? h("span", { class: "boite-remplissage-sortis" },
          `${tubes.length - presents} ${traduire("sortis")}`) : null,
        h("span", { class: "boite-remplissage-libres" },
          `${Math.max(0, capacite - tubes.length)} ${traduire(b.plaque ? "puits vides" : "places libres")}`)),
      h("div", { class: "jauge", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": taux,
        "aria-label": traduire("Remplissage") }, h("i", { style: `width:${taux}%` }))) : null,
    b.tags.length || b.tags_herites.length || b.risque ? h("div", { class: "fiche-puces" },
      b.risque ? h("span", { class: "puce-risque", title: traduire("Risque biologique") }, "☣ ", texteBrut(b.risque)) : null,
      b.tags.map((t) => puce(t)), b.tags_herites.map((t) => puce(t, true))) : null,
    emprunt ? h("div", { class: "alerte-urgence" }, `Prêtée à ${emprunt.emprunteur}`,
      emprunt.retour_prevu ? ` · retour prévu ${window.formaterDateLocale(emprunt.retour_prevu)}` : "",
      h("button", { onclick: () => agir("rendre_emprunt", { emprunt: emprunt.id }) }, "Enregistrer le retour")) : null,
    window.bandeLabguru?.(b),
    blocNote(`boite:${b.id}`, b.remarques, (remarques) => agir("modifier", { boite: b.id, remarques })),
    h("div", { class: "boite-outils", role: "toolbar", "aria-label": traduire("Actions sur la boîte") },
      emprunt || ui.deplacement ? null : outil("✥", "Déplacer", () => { if (document.querySelector(".transit3d")) return Vue3D.mettreDeCote("boite", b.id); ui.deplacement = { type: "boite", id: b.id }; dessiner(); }),
      outil("⧉", "Dupliquer", () => {
        if (enDuplication) annulerDuplicationBoites(); else ouvrirDuplicationBoites(b);
      }, enDuplication ? "actif" : ""),
      outil("🏷", "Tags", () => modifierTags(b.contenu, b.tags, (tags) => agir("modifier", { boite: b.id, tags: tags.join(", ") }))),
      window.CryoTableauBoite ? outil("🖨", "Plan", () => window.CryoTableauBoite.ouvrirPlanA4(b.id)) : null,
      b.plaque ? null : outil("🎫", "Étiquettes", () => CryoEtiquettes.ouvrir({ boite: b.id })),
      emprunt ? null : outil("🗑", "Corbeille", async () => {
        if (await confirmerCorbeille("Mettre la boîte à la corbeille ?", [`${b.adresse} — ${b.contenu}`], "Mettre à la corbeille"))
          await agir("retirer", { boite: b.id });
      }, "danger")),
    enDuplication ? h("section", { class: "boite-carte" },
      h("div", { class: "boite-carte-titre" }, iconeInterface("⧉"), h("strong", {}, traduire("Dupliquer cette boîte")),
        h("button", { type: "button", class: "boite-carte-fermer", "aria-label": "Fermer", onclick: annulerDuplicationBoites }, "✕")),
      panneauDuplicationBoites(b)) : null,
    h("div", { class: "boite-onglets", role: "tablist", "aria-label": traduire("Rubriques de la boîte") },
      ONGLETS_BOITE.map(([id, icone, libelle]) => h("button", { type: "button", role: "tab",
        class: id === onglet ? "actif" : null, "aria-selected": id === onglet ? "true" : "false",
        onclick: () => {
          if (id === onglet) return;
          ui.ongletBoite = id;
          if (id !== "tubes" && !(id === "ajout" && ui.tube && CryoTableauBoite.estFalcon(etat.tubes[ui.tube]))) ui.tube = null;
          if (id !== "tubes" && id !== "ajout") ui.position = null;
          dessiner();
        } }, iconeInterface(id === "tubes" && b.plaque ? "🧫" : icone), h("span", {}, id === "tubes" && b.plaque ? "Puits" : libelle),
        id === "tubes" ? h("span", { class: "boite-onglet-compte" }, String(tubes.length)) : null))),
    h("div", { class: `boite-onglet-contenu onglet-${onglet}`, role: "tabpanel" }, contenu),
  ];
}

/** Choix court présenté d'un seul coup d'œil : des boutons côte à côte plutôt qu'une liste à dérouler. */
function segments(nom, valeur, choix) {
  return h("div", { class: "segments", role: "radiogroup" }, choix.map(([v, libelle]) => h("label", {},
    h("input", { type: "radio", name: nom, value: v, checked: String(valeur || "") === v || null }), h("span", {}, traduire(libelle)))));
}

/** Famille d'un format ; un format sur mesure se reconnaît aux tubes qu'il accepte. */
function familleFormat(g) {
  const connue = FAMILLES_BOITES.find((f) => f[3].includes(g.id));
  if (connue) return connue[0];
  if (g.id === "GB07") return "falcon";   // ancien format compartimenté
  const seulement = (...codes) => g.types_codes?.length && g.types_codes.every((c) => codes.includes(c));
  return seulement("TT08") ? "lames" : seulement("TT04", "TT05") ? "falcon" : "grille";
}

/** Onglet « Réglages » : couleur, format, types de tubes et risques ; le reste est replié. */
function reglagesBoite(b) {
  const autorises = formatsPlace(b.adresse);
  const tousFormats = etat.configuration?.gabarits_boites || [];
  const famille = familleFormat(tousFormats.find((g) => g.id === b.gabarit)
    || { id: b.gabarit, types_codes: b.lames ? ["TT08"] : b.falcon ? [b.falcon === "15" ? "TT04" : "TT05"] : [] });
  // On change de format à l'intérieur de sa famille ; les boîtes à grille restent carrées.
  // Une boîte d'un ancien modèle (non ordonnée, compartimentée) encore vide peut devenir une boîte actuelle.
  const ancienneVide = ((b.genre === "libre" && famille === "fermee") || b.genre === "compartiments") && !Object.values(etat.tubes).some((t) => t.boite === b.id);
  const formatsCompatibles = tousFormats.filter((g) => (g.genre === b.genre || (ancienneVide && g.genre === "grille")) && (g.id === b.gabarit ||
    (!["GB08","GB09","GBF50", ...FORMATS_RETIRES].includes(g.id) && (!autorises || autorises.includes(g.id)) &&
      (g.genre !== "grille" || ((ancienneVide ? !g.equipe && ["grille", "falcon", "lames"].includes(familleFormat(g)) : familleFormat(g) === famille) && (famille !== "grille" || g.lignes === g.colonnes))))));
  const libre = famille === "portoir", carree = famille === "grille";
  const formatCible = ui.gabaritChanger?.boite === b.id && formatsCompatibles.some((g) => g.id === ui.gabaritChanger.id) ? ui.gabaritChanger.id : b.gabarit;
  if (b.gabarit?.startsWith("LOCAL-")) formatsCompatibles.unshift({ id:b.gabarit, nom:"Format actuel",
    genre:b.genre, lignes:b.lignes, colonnes:b.colonnes, capacite:b.capacite, types_codes:b.types_codes });
  const gabaritCible = formatsCompatibles.find((g) => g.id === formatCible) || formatsCompatibles.find((g) => g.id === b.gabarit);
  const typesCatalogue = etat.configuration?.types_tubes_catalogue || [];
  const typesParDefaut = ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"];
  const typesCibles = gabaritCible?.types_codes?.length ? gabaritCible.types_codes : typesParDefaut;
  return h("form", { class: "parametrage-boite",
        onsubmit: async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const donnees = Object.fromEntries(new FormData(form));
          donnees.boite = b.id;
          if (donnees.couleur.toUpperCase() === (b.couleur || "#4A9BEF").toUpperCase()) delete donnees.couleur;
          donnees.types = [...new FormData(form).getAll("types")];
          await enregistrerParametrageBoite(b.id, donnees);
        } },
        h("input", { type: "hidden", name: "contenu", value: b.contenu }),   // le nom se change dans le titre
        champGroupe("Couleur", nuancierCouleur("couleur", b.couleur || "#4A9BEF", COULEURS_BOITE)),
        h("div", { class: "parametrage-format" }, formatsCompatibles.length ? champ("Format", h("select", { name: "gabarit", value: formatCible,
          onchange: (e) => {
            const form = e.currentTarget.form;
            const g = formatsCompatibles.find((x) => x.id === e.currentTarget.value);
            if (g && g.genre !== gabaritCible?.genre) { ui.gabaritChanger = { boite: b.id, id: g.id }; dessiner(); return; }
            if (g?.genre === "grille") {
              form.elements.lignes.value = g.lignes || 1;
              form.elements.colonnes.value = g.colonnes || 1;
              const cote = form.querySelector(".cote-boite input");
              if (cote) { cote.value = g.lignes || 1; cote.closest(".cote-boite").hidden = g.lignes !== g.colonnes; }
              for (const x of [form.elements.lignes, form.elements.colonnes, cote].filter(Boolean)) x.dispatchEvent(new Event("input", { bubbles: true }));
              const codes = g.types_codes?.length ? g.types_codes : typesParDefaut;
              form.querySelectorAll('input[name="types"]').forEach((x) => { x.checked = codes.includes(x.value); });
            }
          } }, formatsCompatibles.map((g) => h("option", { value: g.id, selected: g.id === formatCible || null },
            texteBrut(`${termeFourni(traduire(g.nom))} · ${g.capacite ?? traduire("sans limite")}`))))) : null,
        gabaritCible?.genre === "grille" && !libre ? [
          h("input", { type: "hidden", name: "lignes", value: gabaritCible.lignes || b.lignes || 1 }),
          h("input", { type: "hidden", name: "colonnes", value: gabaritCible.colonnes || b.colonnes || 1 }),
          // Une ancienne boîte rectangulaire garde sa grille ; la molette n'apparaît que pour un carré.
          carree ? h("div", { class: "parametrage-dimensions cote-boite", hidden: gabaritCible.lignes !== gabaritCible.colonnes || null },
            molette("Cases par côté", h("input", { "aria-label": "Cases par côté", type: "number", min: 1, max: 26,
              value: gabaritCible.lignes || 1, oninput: (e) => {
                const { lignes, colonnes } = e.currentTarget.form.elements;
                lignes.value = colonnes.value = e.currentTarget.value;
              } }))) : null] : null,
        gabaritCible?.genre === "grille" && libre ? h("div", { class: "parametrage-dimensions" },
          molette("Lignes", h("input", { "aria-label":"Lignes", name: "lignes", type: "number", min: 1, max: 26,
            value: gabaritCible.lignes || b.lignes || 1 })),
          molette("Colonnes", h("input", { "aria-label":"Colonnes", name: "colonnes", type: "number", min: 1, max: 26,
            value: gabaritCible.colonnes || b.colonnes || 1 }))) : null),
        gabaritCible?.genre === "grille" ? h("fieldset", { class: "parametrage-types", hidden: !libre && !carree || null },
          h("legend", {}, traduire("Types de tubes")),
          h("div", { class: "parametrage-types-choix" }, typesCatalogue.map((type) => h("label", {},
            h("input", { type: "checkbox", name: "types", value: type.id,
              checked: typesCibles.includes(type.id) || null, "data-nom": type.nom }),
            h("span", {}, type.nom))))) : null,
        champRisques(b.risque || ""),
        h("details", { class: "parametrage-avance" }, h("summary", {}, traduire("Numérotation et tags hérités")),
          champGroupe("Numérotation des places", segments("notation_positions", b.notation_positions,
            [["", "Automatique"], ["alphanumerique", "A1, A2…"], ["numerique", "1, 2, 3…"]])),
          champGroupe("Sens de remplissage", segments("ordre_remplissage", b.ordre_remplissage,
            [["", "Automatique"], ["ligne", "Par ligne"], ["colonne", "Par colonne"], ["serpentin", "En serpentin"]])),
          champGroupe("Lettre I", segments("sauter_i", b.sauter_i === null || b.sauter_i === undefined ? "" : b.sauter_i ? "oui" : "non",
            [["", "Automatique"], ["non", "Utilisée"], ["oui", "Sautée"]])),
          champGroupe("Tags de l'appareil et du rack", segments("heriter_tags", b.heriter_tags !== false ? "oui" : "non",
            [["oui", "Repris par la boîte"], ["non", "Ignorés"]])),
          h("p", { class: "aide" }, "Automatique : comme dans le reste de l'appareil.")),
        h("div", { class: "actions" }, h("button", { class: "principal" }, traduire("Enregistrer les réglages"))));
}

/** Rubrique repliable de la fiche ; elle reste ouverte ou fermée d'un rendu à l'autre. */
// Pictogramme de chaque rubrique de la fiche du tube.
const ICONES_RUBRIQUES = {
  "Modifier les informations": ["✏"],
  "Utiliser ou aliquoter": ["🧪"],
  "Prêter ce tube": ["🤝"],
  "Généalogie": ["🧬"],
  "Groupe de positions": ["📐"],
};

function rubrique(titre, ouvrirDeForce, ...contenu) {
  const [icone] = ICONES_RUBRIQUES[titre] || [];
  return h("details", { class: "rubrique",
    open: ouvrirDeForce || ui.rubriquesOuvertes.has(titre) || null,
    ontoggle: (e) => memoriserRubrique(titre, e.currentTarget.open) },
    h("summary", {}, icone ? h("span", { class: "rubrique-icone", "aria-hidden": "true" }, iconeInterface(icone)) : null,
      h("span", { class: "rubrique-titre" }, titre)), ...contenu);
}

function memoriserRubrique(titre, ouverte) {
  if (ouverte) ui.rubriquesOuvertes.add(titre);
  else ui.rubriquesOuvertes.delete(titre);
}

/** Prépare l'ajout de tubes dans une boîte sans positions : le formulaire de la fiche. */
function ajouterIci(b) {
  ui.tube = null;
  ui.position = null;
  ui.ongletBoite = "tubes";
  dessiner();
  focaliserNouveauTube();
}

function couleurTube(t) {
  return t.couleur_vue || teinteBouchon(t.bouchon);
}

/** Boîte à Falcon couchés : une place par tube, dans l'ordre de rangement. */
function profilTube(t) {
  const zone = h("span", { class: "profil-tube", "aria-hidden": "true" });
  import("./3d/vignettes.js").then(({ vignette3d }) => {
    if (!zone.isConnected) return;
    return vignette3d("profil", { nom: t.nom, type_tube: t.type_tube, couleur_vue: couleurTube(t),
      lame: !!etat.boites[t.boite]?.lames, falcon: CryoTableauBoite.estFalcon(t), taille: 240 }).then((img) => zone.replaceChildren(img));
  }).catch(() => { zone.textContent = t.type_tube || ""; });
  return zone;
}

function placesFalcon(b, tubes) {
  const n = Math.max(b.capacite || 4, tubes.length);
  return h("div", { class: "places-falcon" }, Array.from({ length: n }, (_, i) => {
    const t = tubes[i];
    if (t) {
      const attributs = { class: "falcon-place pleine" + (ui.tube === t.id ? " active" : ""),
        title: `${i + 1} — ${t.nom}`, style: couleurTube(t) ? `--couleur-tube:${couleurTube(t)}` : "",
        onclick: () => { ui.tube = ui.tube === t.id ? null : t.id; ui.position = null; dessiner(); } };
      return h("button", glissable(attributs, { type: "tube", id: t.id }),
        texteBrut(t.nom));
    }
    return h("button", deposable({ class: "falcon-place vide place-vide", title: "Place libre : ajouter un tube",
      onclick: () => ajouterIci(b) }, (o) => o.type === "tube", (o) => deposerTube(o.id, b.id)),
    h("span", { class: "falcon-nom" }, "+ Ajouter un tube"));
  }));
}

/** Boîte sans positions : la liste de ses tubes et un bouton d'ajout ; on peut y déposer un tube. */
function listeLibre(b, tubes) {
  const pleine = b.capacite && tubes.length >= b.capacite;
  return h("div", deposable({ class: "liste-libre" },
    (o) => o.type === "tube" && etat.tubes[o.id]?.boite !== b.id, (o) => deposerTube(o.id, b.id)),
  tubes.length ? h("ul", { class: "liste" }, tubes.map((t) => h("li", {},
    h("button", glissable({ class: ui.tube === t.id ? "active" : "",
      onclick: () => { ui.tube = t.id; dessiner(); } }, { type: "tube", id: t.id }), texteBrut(t.nom))))) : null,
  h("button", { class: "ajout-libre", disabled: pleine || null, onclick: () => ajouterIci(b) },
    pleine ? "Boîte pleine" : "+ Ajouter un tube"));
}

function grille(b, tubes) {
  if (b.horizontal) return placesFalcon(b, tubes);
  if (!b.positions.length) return listeLibre(b, tubes);
  const parPosition = new Map(tubes.map((t) => [t.position, t]));
  // Boîte à lames : une fente par lame, les unes sous les autres, comme vues de dessus.
  const colonnes = b.lames ? 1 : b.genre === "grille" ? b.colonnes : 5;
  const trouves = new Set(ui.recherche?.tubes.map((t) => t.id));
  const groupes = b.groupes_positions || [];
  const parGroupe = new Map();
  for (const groupe of groupes) for (const position of groupe.positions) parGroupe.set(position, groupe);
  return h("div", { class: "grille" + (b.lames ? " grille-lames" : ""), style: `grid-template-columns:repeat(${colonnes}, 1fr)` },
    b.positions.map((p, rang) => {
      const t = parPosition.get(p.texte);
      const groupe = parGroupe.get(p.texte);
      const classes = ["position", t ? "pleine" : "vide"];
      if (b.lames) classes.push("lame");
      if (t?.statut === "sorti" || (t && window.Vue3D?.enAttente("tube",t.id))) classes.push("sorti");
      if (t && ui.tube === t.id) classes.push("active");
      if (!t && ui.position === p.texte) classes.push("active");
      if (t && trouves.has(t.id)) classes.push("trouvee");
      if (groupe) classes.push("groupe-position");
      const titre = [groupe?.titre, t ? `${p.texte} — ${t.nom}` : `${p.texte} libre`].filter(Boolean).join(" · ");
      const attributs = { class: classes.join(" "), title: titre,
        style: [groupe && `--couleur-groupe:${groupe.couleur}`,
          t?.couleur_vue && `--couleur-tube:${t.couleur_vue};--encre-tube:${contrasteCouleur(t.couleur_vue)}`].filter(Boolean).join(";"),
        onclick: () => cliquerPosition(b, p.texte, t) };
      return h("button", t
        ? glissable(attributs, { type: "tube", id: t.id })
        : deposable(attributs, (o) => o.type === "tube", (o) => deposerTube(o.id, b.id, p.texte)),
        // Lames : fente numérotée 1…n, comme sur la boîte et dans la 3D.
        b.lames ? [h("b", { class: "repere-lame" }, String(rang + 1)), t ? texteBrut(t.nom) : null]
          : texteBrut(t ? t.nom : p.texte));
    }));
}

async function cliquerPosition(b, position, tube) {
  if (ui.deplacement?.type === "tube") {
    if (tube) return message("Cette position est occupée.", true);
    const id = ui.deplacement.id;
    ui.deplacement = null;
    ui.tube = id;
    await deposerTube(id, b.id, position);
    return dessiner();
  }
  ui.tube = tube ? tube.id : null;
  ui.position = tube ? null : position;
  // Case libre : on écrit tout de suite le nom du tube qui va y prendre place, dans la ligne
  // « Nouveau tube » du tableau (un tube fantôme l'attend dans la boîte).
  if (!tube) ui.ongletBoite = "tubes";
  dessiner();
  if (!tube) focaliserNouveauTube();
}

function focaliserNouveauTube() {
  requestAnimationFrame(() => {
    const champ = $("fiche").querySelector(".tableau-boite-nouveau-nom") || $("fiche").querySelector('textarea[name="noms"]');
    champ?.focus({ preventScroll: true });
    champ?.scrollIntoView({ block: "nearest" });
  });
}

/** Plusieurs noms d'un coup : une liste (un par ligne, ou collée depuis Excel), ou une série générée
 * qui continue le dernier nom connu. `libres` : nombre de places, ou null si on ne les compte pas. */
function saisieNomsTubes(existants, libres) {
  const noms = h("textarea", { name: "noms", rows: 4, required: true, class: "noms-tubes",
    placeholder: "Un nom par ligne, ou collez une colonne Excel\nex. PLAS-31\nPLAS-32", oninput: () => compter() });
  const compteur = h("small", { class: "compteur-noms" });
  const compter = () => {
    const n = noms.value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean).length;
    compteur.textContent = `${n} ${traduire(n > 1 ? "tubes" : "tube")}` + (libres !== null ? ` · ${libres} ${traduire("places libres")}` : "");
    compteur.classList.toggle("trop", libres !== null && n > libres);
  };
  const dernier = [...existants].sort().at(-1) || "";
  const motif = dernier.match(/^(.*?)(\d+)$/);
  const prefixe = h("input", { value: motif ? motif[1] : "", placeholder: "Préfixe", "aria-label": "Préfixe" });
  const debut = h("input", { type: "number", min: 0, class: "nombre", value: motif ? Number(motif[2]) + 1 : 1, "aria-label": "Premier numéro" });
  const combien = h("input", { type: "number", min: 1, max: 500, class: "nombre", value: Math.min(10, libres ?? 10) || 1, "aria-label": "Nombre de tubes" });
  const serie = h("div", { class: "serie-tubes" },
    h("span", { class: "serie-titre" }, "Remplir en série"),
    champ("Préfixe", prefixe), champ("À partir de", debut), champ("Combien", combien),
    h("button", { type: "button", onclick: () => {
      const largeur = motif ? motif[2].length : 0;
      const d = Number(debut.value) || 0;
      const liste = Array.from({ length: Math.min(500, Number(combien.value) || 0) },
        (_, i) => `${prefixe.value}${String(d + i).padStart(largeur, "0")}`);
      const deja = noms.value.trim();
      noms.value = (deja ? deja + "\n" : "") + liste.join("\n");
      compter();
    } }, "Générer"));
  compter();
  return { noms, compteur, serie };
}

function ajoutTubes(b) {
  if (ui.deplacement) return null;
  const parent = etat.tubes[ui.falcon || ui.tube];
  if (parent?.boite === b.id && CryoTableauBoite.estFalcon(parent)) {
    const noms = h("textarea", { required:true, rows:6, placeholder:"Un nom par ligne ou séparé par un point-virgule" });
    return h("form", { class:"serie-falcon", onsubmit:async (ev) => {
      ev.preventDefault();
      const liste = noms.value.split(/[\n;]+/).map(x => x.trim()).filter(Boolean);
      if (!liste.length) return;
      const T = CryoTableauBoite, bouchon = T.microtubes(parent).at(-1)?.bouchon || parent.bouchon || "";
      const r = await PetitsTubes.modifier(parent, [], liste.map(nom => ({ id:T.nouvelIdMicro(), nom, bouchon })));
      if (r?.applique) { ui.ongletBoite = "tubes"; ui.tube = parent.id; ui.falcon = parent.id; dessiner(); }
    } }, h("strong", {}, "Microtubes dans ", texteBrut(parent.nom)), noms,
      h("button", {class:"principal"}, "Ranger dans le Falcon"));
  }
  const typesTubes = CryoTableauBoite.typesPossibles(b);
  const precedent = Object.values(etat.tubes).filter((t) => t.boite === b.id && t.bouchon).at(-1);
  const occupes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut)).length;
  const libres = Number.isFinite(b.capacite) ? Math.max(0, b.capacite - occupes) : null;
  const { noms, compteur, serie } = saisieNomsTubes(
    Object.values(etat.tubes).filter((t) => t.boite === b.id).map((t) => t.nom), libres);
  const herites = [...b.tags, ...(b.tags_herites || [])];
  return formulaire(async (v) => {
    const position = ui.position;
    // Y06 : un nom et au moins un tag (celui de la boîte compte) ; le serveur fait la même vérification.
    if (!herites.length && !String(v.tags || "").trim())
      return message("Ajoutez au moins un tag (propriétaire ou projet) : il permet de retrouver le tube.", true);
    const r = await agir("ajouter_tubes", { ...v, boite: b.id, position, exiger_tag: true });
    // Les tubes rangés s'affichent aussitôt dans l'onglet « Tubes ».
    if (r) { ui.position = null; ui.ongletBoite = "tubes"; dessiner(); }
    const nouveaux = Array.isArray(r?.resultat) ? r.resultat.filter((id) => etat.tubes[id]) : [];
    if (nouveaux.length) message(nouveaux.length > 1 ? `${nouveaux.length} ${traduire("tubes rangés.")}` : "Tube rangé.", false,
      ["Imprimer les étiquettes", () => CryoEtiquettes.ouvrir({ boite: b.id, tubes: nouveaux })]);
  },
    champ(ui.position ? `Noms des tubes, rangés à partir de ${ui.position}`
                      : "Noms des tubes, rangés dans les premières places libres", noms),
    compteur, serie,
    champTags(""),
    herites.length ? h("p", { class: "aide" }, traduire("Hérités de la boîte"), " : ", texteBrut(herites.join(", "))) : null,
    champ("Type d'échantillon", h("select", { name: "type" },
      h("option", { value: "" }, "—"), etat.types.map((t) => h("option", { value: t }, terme(t))))),
    typesTubes.length < 2 ? h("input", { type: "hidden", name: "type_tube", value: typesTubes[0] || "" }) : champ("Type de tube", h("select", { name: "type_tube" },
      typesTubes.map((t, i) => h("option", { value: t, selected: i === 0 || null }, terme(t))))),
    champGroupe("Couleur du bouchon", nuancierBouchon("bouchon", "auto", [["auto", "Automatique (palette)", "A"],
      ["@precedent", "Comme le tube précédent", "↺", !precedent], ["", "Sans couleur", "∅"]])),
    h("div", { class: "actions" }, h("button", { class: "principal" }, "Ranger les tubes")));
}

/**
 * Couleur du bouchon d'un tube : de vraies pastilles de couleur (le nom en info-bulle), plus des
 * choix spéciaux (automatique, comme le précédent, sans couleur) en petites pastilles à symbole.
 * speciaux : [[valeur, libellé, symbole, désactivé]].
 */
function nuancierBouchon(nom, valeur, speciaux = []) {
  const nomCouleur = (c) => traduire(c.charAt(0).toUpperCase() + c.slice(1));
  return h("div", { class: "nuancier nuancier-bouchon", role: "radiogroup", "aria-label": traduire("Couleur du bouchon") },
    speciaux.map(([v, libelle, symbole, inactif]) => h("label", { class: "nuance nuance-speciale", title: traduire(libelle) },
      h("input", { type: "radio", name: nom, value: v, checked: valeur === v || null, disabled: inactif || null,
        "aria-label": traduire(libelle) }),
      h("span", { "aria-hidden": "true" }, symbole))),
    bouchonsProposes().map(([c, hex]) => h("label", { class: "nuance", title: nomCouleur(c) },
      h("input", { type: "radio", name: nom, value: c, checked: valeur === c || null, "aria-label": nomCouleur(c) }),
      h("span", { style: `--nuance:${hex}` }))),
    couleurLibre(nom, valeur, bouchonsProposes().map(([c]) => c)));
}

/** Couleurs proposées pour une boîte : celles du thème d'abord, puis les classiques, adoucies pour s'y accorder. */
const COULEURS_BOITE = [["#4A9BEF", "Azur"], ["#A9D6FB", "Glace"], ["#2459C4", "Bleu roi"], ["#182C7A", "Nuit"],
  ["#A89DF5", "Lavande"], ["#6F52CC", "Améthyste"], ["#35B5C4", "Lagon"], ["#E79CCB", "Rose givré"], ["#35A98C", "Vert"],
  ["#F3D67A", "Jaune"], ["#F5A66B", "Orange"], ["#D9466F", "Rouge"], ["#9AA9C8", "Gris"], ["#F8FAFC", "Blanc"]];

/**
 * Choix d'une couleur en pastilles, avec un « + » pour une couleur précise (couleurs.js). Le champ envoyé s'appelle « nom ».
 */
function nuancierCouleur(nom, valeur, liste) {
  const v = String(valeur || "").toUpperCase();
  return h("div", { class: "nuancier nuancier-grand nuancier-couleur", role: "radiogroup", "aria-label": traduire("Couleur") },
    liste.map(([c, libelle]) => h("label", { class: "nuance", title: terme(libelle) },
      h("input", { type: "radio", name: nom, value: c, checked: c.toUpperCase() === v || null, "aria-label": terme(libelle) }),
      h("span", { style: `--nuance:${c}` }))),
    couleurLibre(nom, valeur, liste.map(([c]) => c)));
}

/** Champ de saisie adapté au genre d'un champ de type d'échantillon. */
function saisieChamp(c, valeur) {
  const nom = `champ:${c.cle}`;
  const libelle = c.libelle + (c.unite ? ` (${c.unite})` : "") + (c.obligatoire ? " *" : "");
  let el;
  if (c.genre === "liste") {
    el = h("select", { name: nom }, h("option", { value: "" }, "—"),
      (c.choix || "").split(",").map((x) => x.trim()).filter(Boolean).map((x) => h("option", { value: x, selected: x === valeur || null }, terme(x))));
  } else if (c.genre === "case" || c.genre === "oui_non") {
    el = h("select", { name: nom }, [["", "—"], ["oui", "oui"], ["non", "non"]].map(([v, l]) =>
      h("option", { value: v, selected: v === (valeur || "") || null }, l)));
  } else if (c.genre === "texte_long") {
    el = h("textarea", { name: nom, rows: 2 }, valeur ?? "");
  } else {
    const type = { nombre: "text", date: "date", lien: "url" }[c.genre] || "text";
    const affiche = c.genre === "nombre" ? window.formaterQuantiteLocale(valeur) : (valeur ?? "");
    el = h("input", { name: nom, type, value: affiche, inputmode: c.genre === "nombre" ? "decimal" : null,
                      placeholder: c.aide || null });
  }
  return champ(terme(libelle), el);
}

function urlExterneTube(valeur) {
  try {
    const url = new URL(String(valeur || "").trim());
    return ["http:", "https:"].includes(url.protocol) && url.hostname && !url.username && !url.password
      ? url.href : null;
  } catch { return null; }
}

function lienExterneTube(libelle, action, valeur) {
  const href = urlExterneTube(valeur);
  if (!href) return null;
  const hote = new URL(href).host;
  return h("p", { class: "adresse" }, h("strong", {}, libelle), " · ",
    h("a", { href, target: "_blank", rel: "noopener noreferrer" }, action, ` (${hote})`));
}

/** Vignette 3D d'un type de tube du catalogue (même rendu que dans « Nouvelle boîte »). */
const VIGNETTE_TYPE_TUBE = { TT01: "cryo-2", TT02: "micro-1-5", TT03: "micro-0-5", TT04: "falcon-15",
  TT05: "falcon-50", TT06: "micro-2", TT07: "paillette", TT08: "boite-lames" };

/**
 * Forme et volume d'un tube (2 mL à vis, 1,5 mL, 0,5 mL…), modifiables à tout moment parmi les
 * types acceptés par la boîte : une tuile illustrée chacun, un clic suffit.
 */
function formeEtVolumeTube(t, emprunt) {
  const b = etat.boites[t.boite];
  // Puits d'une plaque, lame de microscope : une seule forme possible, rien à choisir.
  if (b?.plaque || b?.lames) return null;
  const g = (etat.configuration?.gabarits_boites || []).find((x) => x.id === b?.gabarit);
  const catalogue = etat.configuration?.types_tubes_catalogue || [];
  let codes = g?.types_codes?.length ? g.types_codes : ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"];
  // Un Falcon change de taille, 15 ou 50 mL, là où sa boîte accepte les deux.
  if (window.CryoTableauBoite?.estFalcon(t)) codes = codes.filter((x) => x === "TT04" || x === "TT05");
  if (b?.falcon_contenant) return null;
  const nomType = (x) => {
    if (!x.noms) return x.nom;
    const traduit = termeFourni(x.noms[0]);
    return traduit === x.noms[0] && langueCryo === "en" ? x.noms[1] : traduit;
  };
  const norme = (s) => String(s || "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/\s+/g, " ").trim();
  const actuel = catalogue.find((x) => [x.nom, ...(x.noms || [])].some((n) => norme(n) === norme(t.type_tube)));
  const modifiable = !emprunt && ["present", "sorti"].includes(t.statut);
  if (!modifiable || codes.length < 2) return null;
  const tuile = (x) => {
    const choisi = x === actuel;
    const image = h("span", { class: "tuile-vignette" });
    import("./3d/vignettes.js").then(({ placerVignette3d }) => image.replaceChildren(
      placerVignette3d(VIGNETTE_TYPE_TUBE[x.id] || "cryo-2", "🧪", { miniature: true }))).catch(() => {});
    return h("button", { type: "button", class: "forme-tube" + (choisi ? " choisie" : ""), "aria-pressed": String(choisi),
      disabled: !modifiable || null, title: nomType(x),
      onclick: () => { if (!choisi) agir("modifier_tube", { tube: t.id, type_tube: x.nom }); } },
      image, h("span", {}, texteBrut(nomType(x))));
  };
  return h("section", { class: "forme-volume-tube", "aria-label": traduire("Forme et volume du tube") },
    h("div", { class: "forme-volume-titre" }, h("strong", {}, traduire("Forme et volume du tube")),
      h("span", { class: "aide" }, traduire("Cliquez pour changer"))),
    h("div", { class: "formes-tube" }, catalogue.filter((x) => codes.includes(x.id)).map(tuile)));
}

function ficheTube(t) {
  // Un autre tube : ses rubriques repartent repliées, comme à la première ouverture.
  if (ui.tubeRubriques !== t.id) { ui.tubeRubriques = t.id; ui.rubriquesOuvertes.clear(); }
  const outilTube = (icone, libelle, onclick, classe = "") => h("button", { type: "button", class: `outil-fiche ${classe}`,
    title: libelle, onclick }, h("span", { class: "outil-icone", "aria-hidden": "true" }, icone), h("span", {}, libelle));
  const type = etat.configuration?.types.find((ty) => ty.nom === t.type);
  const boiteTube = etat.boites[t.boite];
  const groupesPositions = boiteTube?.groupes_positions || [];
  const groupePosition = groupesPositions.find((g) => g.positions.includes(t.position));
  const emprunt = etat.emprunts.find((e) => e.objet === t.id && e.actif);
  const parent = etat.tubes[t.issu_de];
  const enfants = Object.values(etat.tubes).filter((x) => x.issu_de === t.id).sort((a, b) => a.nom.localeCompare(b.nom));
  const parentsPossibles = Object.values(etat.tubes).filter((x) => x.id !== t.id)
    .sort((a, b) => a.nom.localeCompare(b.nom));
  const utilisable = ["present", "sorti"].includes(t.statut) && !emprunt;
  const seuilCycles = type?.seuil_cycles;
  const alerteCycles = seuilCycles !== undefined && seuilCycles !== null && Number(t.cycles || 0) > Number(seuilCycles);
  const bibliotheque = etat.configuration?.bibliotheque_variables || {};
  const visibles = (type?.champs || []).filter((c) => c.visible || t.champs[c.cle]);
  const connus = new Set(visibles.map((c) => c.cle));
  for (const cle of new Set([...(t.variables_modele || []), ...Object.keys(t.champs || {})])) {
    // Les microtubes d'un Falcon sont montrés dans le tableau de la boîte, pas en champ brut.
    if (connus.has(cle) || cle === "personnel_microtubes") continue;
    connus.add(cle);
    const definition = bibliotheque[cle] || { cle, libelle: cle, genre: "texte" };
    visibles.push({ ...definition, libelle: termeFourni(definition.libelle) });
  }
  const enregistrer = (v) => {
    if (window.normaliserQuantiteLocale(v.quantite) === window.normaliserQuantiteLocale(t.quantite)) delete v.quantite;
    const champs = {};
    const typeSaisi = etat.configuration?.types.find((x) => x.nom === v.type);
    for (const [k, val] of Object.entries(v)) if (k.startsWith("champ:")) {
      const cle = k.slice(6);
      const definition = typeSaisi?.champs.find((c) => c.cle === cle) || bibliotheque[cle];
      delete v[k];
      if (definition?.genre === "nombre") {
        const normalisee = window.normaliserQuantiteLocale(val);
        if (normalisee !== window.normaliserQuantiteLocale(t.champs[cle])) champs[cle] = normalisee;
      } else champs[cle] = val;
    }
    return agir("modifier_tube", { tube: t.id, ...v, champs, precieux: v.precieux === "on" });
  };
  const couleur = couleurTube(t);
  return h("div", { class: "bloc fiche-tube" },
    h("div", { class: "fiche-tube-entete", style: couleur ? `--couleur-tube:${couleur}` : null },
      !boiteTube?.plaque ? profilTube(t) : h("span", { class: "fiche-tube-bouchon", "aria-hidden": "true" }),
      h("div", { class: "fiche-entete-texte" },
        h("h3", {}, texteBrut(t.nom)),
        t.tags.length ? h("div", { class: "tags-tube" }, t.tags.map((nom) => puce(nom))) : null,
        h("small", {}, texteBrut([termeFourni(t.type_tube), termeFourni(t.type), t.quantite, t.congele].filter(Boolean).join(" · "))),
        h("div", { class: "fiche-adresse" },
          t.position ? h("span", { class: "adresse-pastille" }, `${traduire("Position")} ${t.position}`) : null,
          h("span", { class: "id-discret" }, texteBrut(t.id)),
          t.statut === "sorti" ? h("span", { class: "badge-sorti", title: "Sorti de la boîte : sa place lui reste réservée" },
            "🧺", h("span", {}, "Sorti")) : null,
          lienFournisseur(`tube:${etat.configuration?.types_tubes_catalogue?.find((x) => x.nom === t.type_tube)?.id}`, termeFourni(t.type_tube), true))),
      h("button", { type: "button", class: "fermer", "aria-label": "Fermer la fiche du tube", title: "Fermer la fiche du tube",
        onclick: () => { ui.tube = null; dessiner(); } }, "✕")),
    ui.en3d && window.CryoTableauBoite?.estFalcon(t) && CryoTableauBoite.microtubes(t).length
      ? h("button", { class: "ouvrir-falcon", onclick: () => {
          if (ui.falcon === t.id) return Vue3D.fermerFalcon();
          ui.falcon = t.id;
          ui.recherche = null; $("recherche").value = "";
          dessiner();
        } }, ui.falcon === t.id ? "Fermer le Falcon" : "Ouvrir le Falcon") : null,
    emprunt ? h("p", { class: "alerte-urgence" }, `Prêté à ${emprunt.emprunteur}`,
      emprunt.retour_prevu ? ` · retour prévu ${window.formaterDateLocale(emprunt.retour_prevu)}` : "") : null,
    t.alerte_peremption ? h("p", { class: "alerte-urgence" },
      t.alerte_peremption === "perime" ? `Périmé le ${window.formaterDateLocale(t.peremption)}`
        : `Périme bientôt le ${window.formaterDateLocale(t.peremption)}`) : null,
    alerteCycles ? h("p", { class: "alerte-urgence" },
      `⚠ ${t.cycles} cycles — seuil d'alerte : ${seuilCycles}`) : null,
    t.precieux ? h("strong", {}, traduire("Précieux")) : null,
    window.CryoTableauBoite?.estFalcon(t) ? PetitsTubes.panneau(t) : null,
    blocNote(`tube:${t.id}`, t.notes, (notes) => agir("modifier_tube", { tube: t.id, notes })),
    rubrique("Détails et actions", false,
      emprunt ? h("div", { class: "actions" },
        h("button", { class: "principal", onclick: () => agir("rendre_emprunt", { emprunt: emprunt.id }) }, "Enregistrer le retour"))
        : h("div", { class: "barre-fiche" },
          outilTube("✥", "Déplacer", () => { if (document.querySelector(".transit3d")) return Vue3D.mettreDeCote("tube", t.id); ui.deplacement = { type: "tube", id: t.id }; dessiner(); }),
          outilTube("🎫", "Étiquette", () => CryoEtiquettes.ouvrir({ boite: t.boite, tubes: [t.id] })),
          outilTube("⌛", "Épuisé", () => agir("modifier_tube", { tube: t.id, statut: "epuise" })),
          labguruRelie() ? outilTube("📝", "Noter dans Labguru", () => noterDansLabguru([t])) : null,
          outilTube("🗑", "Retirer", () => agir("modifier_tube", { tube: t.id, statut: "corbeille" }), "danger")),
      formeEtVolumeTube(t, emprunt),
      ...[...new Set([t.lien, t.lien_b414, t.lien_cle])].map((lien) => lienExterneTube("Lien", "Ouvrir le lien", lien)),
      window.experiencesLabguru?.(t),
      rubrique("Modifier les informations", false, formulaire(enregistrer,
        champ("Nom", h("input", { name: "nom", value: t.nom, required: true })),
        h("div", { class: "colonnes" },
          champ("Type d'échantillon", h("select", { name: "type", onchange: (ev) => {
            // Changer de type montre tout de suite ses champs (rien n'est enregistré avant « Enregistrer »).
            etat.tubes[t.id] = { ...t, type: ev.target.value };
            dessinerFiche();
            etat.tubes[t.id] = t;
          } }, h("option", { value: "" }, "—"),
            etat.types.map((x) => h("option", { value: x, selected: x === t.type || null }, terme(x))))),
          champ("Quantité restante", h("input", { name: "quantite", placeholder: "ex. 0,5 mL",
            value: window.formaterQuantiteLocale(t.quantite || "") })),
          champ("Congelé le", h("input", { name: "congele", type: "date", value: t.congele || "" })),
          visibles.map((c) => saisieChamp(c, t.champs[c.cle]))),
        champGroupe("Couleur", nuancierBouchon("bouchon", t.bouchon || "", [["", "Sans couleur", "∅"]])),
        champTags(t.tags),
        rubrique("Plus d'options", false,
          h("div", { class: "colonnes" },
            champ("Issu de (tube parent)", h("select", { name: "issu_de" },
              h("option", { value: "" }, "— Aucun parent —"),
              t.issu_de && !parent ? h("option", { value: t.issu_de, selected: true }, texteBrut(t.issu_de)) : null,
              parentsPossibles.map((x) => h("option", { value: x.id, selected: x.id === t.issu_de || null },
                texteBrut(`${x.nom} — ${x.id}`))))),
            champ("Cycles congélation / décongélation", h("input", { name: "cycles", type: "number", min: 0, step: 1, value: t.cycles || 0 })),
            champ("Hériter les tags du contenant", h("select", { name: "heriter_tags" },
              [["oui", "Oui"], ["non", "Non"]].map(([v, lib]) => h("option", {
                value: v, selected: String(t.heriter_tags !== false ? "oui" : "non") === v || null }, lib))))),
          champRisques(t.risque || ""),
          h("label", { class: "coche" }, h("input", { type: "checkbox", name: "precieux", checked: t.precieux || null }), " Précieux")),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Enregistrer le tube")))),
      utilisable ? rubrique("Utiliser ou aliquoter", false, panneauUsage(t)) : null,
      emprunt || t.statut !== "present" ? null : rubrique("Prêter ce tube", false,
        formulaire((v) => agir("emprunter", { objet: t.id, ...v }),
          h("div", { class: "colonnes" },
            champ("Emprunté par", h("input", { name: "emprunteur", required: true })),
            champ("Retour prévu", h("input", { name: "retour_prevu", type: "date" }))),
          champ("Motif / remarques", h("input", { name: "remarques" })),
          h("div", { class: "actions" }, h("button", { class: "principal" }, "Enregistrer l'emprunt")))),
      groupesPositions.length ? rubrique("Groupe de positions", false,
        formulaire((v) => agir("affecter_tube_groupe", { tube: t.id, groupe: v.groupe }),
          champ("Groupe", h("select", { name: "groupe" },
            h("option", { value: "" }, "Aucun groupe"),
            groupesPositions.map((g) => h("option", { value: g.id, selected: g.id === groupePosition?.id || null },
              texteBrut(g.titre))))),
          h("button", { class: "principal" }, "Affecter la position au groupe"))) : null,
      parent || enfants.length ? rubrique("Généalogie", false,
        parent ? h("div", {}, "Issu de : ", h("button", { onclick: () => ouvrirBoite(parent.boite, parent.id) },
          texteBrut(`${parent.nom} — ${parent.id}`))) : null,
        enfants.length ? h("ul", {}, enfants.map((x) => h("li", {},
          h("button", { onclick: () => ouvrirBoite(x.boite, x.id) }, texteBrut(`${x.nom} — ${x.id}`))))) : null) : null));
}

/** « 1,5 mL » → { n: 1.5, unite: "mL" } ; null si ce n'est pas un nombre suivi d'une unité. */
function lireQuantite(texte) {
  const m = /^\s*(\d+(?:[.,]\d+)?)\s*(.*?)\s*$/.exec(texte || "");
  return m ? { n: Number(m[1].replace(",", ".")), unite: m[2] } : null;
}
const FAMILLES_UNITES = [{ L: 1, mL: 1e-3, "µL": 1e-6, nL: 1e-9 }, { g: 1, mg: 1e-3, "µg": 1e-6, ng: 1e-9 }];
/** Unités convertibles dans celle du tube, avec leur valeur dans cette unité. */
function unitesVoisines(unite) {
  const cle = (u) => u.replace("μ", "µ").replace(/^u(?=[lg]$)/i, "µ").toLowerCase();
  const famille = FAMILLES_UNITES.find((f) => Object.keys(f).some((u) => cle(u) === cle(unite)));
  if (!famille) return new Map([[unite, 1]]);
  const base = famille[Object.keys(famille).find((u) => cle(u) === cle(unite))];
  return new Map(Object.entries(famille).map(([u, v]) => [cle(u) === cle(unite) ? unite : u, v / base]));
}
/** Places encore libres d'une boîte (Infinity si elle n'a pas de limite). */
function placesLibres(b) {
  const total = b.positions?.length || b.capacite || Infinity;
  return total - Object.values(etat.tubes).filter((x) => x.boite === b.id && ["present", "sorti"].includes(x.statut)).length;
}

/** « Utiliser » ou « Aliquoter » : le bilan se calcule pendant la saisie, le bouton ne s'allume que si tout tient. */
function panneauUsage(t) {
  const stock = lireQuantite(t.quantite), unites = unitesVoisines(stock?.unite || "mL");
  const arrondi = (n) => Number(n.toFixed(6));
  const dire = (n, unite = stock?.unite) => window.formaterQuantiteLocale(`${arrondi(n)} ${unite || ""}`.trim());
  const zone = h("div", { class: "usage-tube" });

  /** Un nombre et son unité ; `lire()` donne la quantité dans l'unité du tube. */
  const saisie = (changer) => {
    const nombre = h("input", { type: "text", inputmode: "decimal", placeholder: "0", "aria-label": "Quantité" });
    const unite = h("select", { "aria-label": "Unité" }, [...unites.keys()].map((u) =>
      h("option", { value: u, selected: u === (stock?.unite || "mL") || null }, texteBrut(u || "—"))));
    nombre.addEventListener("input", changer);
    unite.addEventListener("change", changer);
    return { element: h("span", { class: "usage-quantite" }, nombre, unite),
      lire: () => { const q = lireQuantite(nombre.value); return q && !q.unite && q.n > 0 ? arrondi(q.n * unites.get(unite.value)) : null; },
      texte: () => `${nombre.value.trim()} ${unite.value}`.trim(),
      ecrire: (n) => { unite.value = stock.unite; nombre.value = window.formaterQuantiteLocale(String(arrondi(n))); changer(); } };
  };
  const bilan = () => {
    const jauge = h("i"), texte = h("span");
    return { element: h("div", { class: "usage-bilan", role: "status" }, stock ? h("div", { class: "jauge" }, jauge) : null, texte),
      montrer: (reste, message, erreur = false) => {
        texte.textContent = message;
        texte.classList.toggle("alerte-urgence", erreur);
        jauge.style.width = `${stock?.n ? Math.max(0, Math.min(100, 100 * reste / stock.n)) : 0}%`;
      } };
  };
  const fini = () => {
    const coche = h("input", { type: "checkbox", checked: true });
    const element = h("label", { class: "coche", hidden: true }, coche, h("span", {}, "Tube fini : libérer sa place"));
    return { element, montrer: (oui) => { element.hidden = !oui; }, lire: () => !element.hidden && coche.checked };
  };
  const raccourci = (texte, action) => h("button", { type: "button", onclick: action }, texte);

  const utiliser = () => {
    if (!stock) {
      const q = h("input", { name: "quantite", required: true, placeholder: "ex. 1,5 mL" });
      return formulaire((v) => agir("modifier_tube", { tube: t.id, quantite: v.quantite }),
        h("p", { class: "aide" }, "Indiquez d'abord combien il y a dans ce tube : le reste se décomptera tout seul."),
        champ("Quantité dans le tube", q),
        h("div", { class: "actions" }, h("button", { class: "principal" }, "Enregistrer")));
    }
    const suivi = bilan(), fin = fini(), valider = h("button", { class: "principal", disabled: true }, "Enregistrer l'utilisation");
    const changer = () => {
      const n = q.lire(), reste = n === null ? stock.n : arrondi(stock.n - n);
      valider.disabled = n === null || reste < 0;
      fin.montrer(n !== null && reste === 0);
      suivi.montrer(reste, reste < 0 ? `${traduire("Il ne reste que")} ${dire(stock.n)}` : n === null ? `${traduire("Dans le tube :")} ${dire(stock.n)}`
        : `${traduire("Il restera")} ${dire(reste)}`, reste < 0);
    };
    const q = saisie(changer);
    changer();
    return formulaire(() => agir("consommer", { tube: t.id, quantite: q.texte(), epuiser: fin.lire() }),
      champGroupe("Quantité à utiliser", h("div", { class: "usage-ligne" }, q.element,
        raccourci("¼", () => q.ecrire(stock.n / 4)), raccourci("½", () => q.ecrire(stock.n / 2)), raccourci("Tout", () => q.ecrire(stock.n)))),
      suivi.element, fin.element, h("div", { class: "actions" }, valider));
  };

  const aliquoter = () => {
    const suivi = bilan(), fin = fini(), valider = h("button", { class: "principal" });
    const boites = Object.values(etat.boites).filter((b) => !b.empruntee && !b.lames && (b.id === t.boite || placesLibres(b) > 0));
    const appareil = etat.boites[t.boite]?.appareil;
    boites.sort((a, b) => (b.id === t.boite) - (a.id === t.boite) || (b.appareil === appareil) - (a.appareil === appareil)
      || String(a.adresse).localeCompare(String(b.adresse), undefined, { numeric: true }));
    const libres = (b) => { const n = placesLibres(b); return n === Infinity ? "" : ` (${n} ${traduire(n > 1 ? "places libres" : "place libre")})`; };
    const vers = h("select", {}, boites.map((b) => h("option", { value: b.id },
      texteBrut((b.id === t.boite ? `${traduire("Cette boîte")} · ${b.contenu}` : `${b.contenu} · ${b.adresse || ""}`) + libres(b)))));
    const type = h("select"), champType = champ("Type de tube", type);
    const nombre = h("input", { type: "number", min: 1, max: 384, step: 1, required: true, value: 5 });
    const nom = h("input", { placeholder: texteBrut(`${t.nom} — aliquot {n}`) });
    const choisirTypes = () => {
      const noms = CryoTableauBoite.typesPossibles(etat.boites[vers.value]);
      type.replaceChildren(...noms.map((x) => h("option", { value: x, selected: x === t.type_tube || null }, terme(x))));
      champType.hidden = noms.length < 2;
    };
    const changer = () => {
      const n = Number(nombre.value), q = part.lire(), place = placesLibres(etat.boites[vers.value]);
      const juste = Number.isInteger(n) && n >= 1 && n <= 384, reste = stock && q !== null && juste ? arrondi(stock.n - n * q) : null;
      let texte = "", erreur = true;
      if (!juste) texte = traduire("Le nombre d'aliquots doit être compris entre 1 et 384.");
      else if (n > place) texte = `${traduire("Pas assez de place dans cette boîte :")} ${place} / ${n}`;
      else if (reste !== null && reste < 0) texte = `${n} × ${part.texte()} = ${dire(n * q)} · ${traduire("Il ne reste que")} ${dire(stock.n)}`;
      else {
        erreur = false;
        texte = reste !== null ? `${n} × ${part.texte()} = ${dire(n * q)} · ${traduire("Il restera")} ${dire(reste)}`
          : stock ? `${traduire("Dans le tube :")} ${dire(stock.n)}` : traduire("Quantité inconnue dans ce tube : rien ne sera décompté.");
      }
      suivi.montrer(reste ?? stock?.n ?? 0, texte, erreur);
      fin.montrer(!erreur && (reste === 0 || !stock));
      valider.disabled = erreur || Boolean(stock && q === null);
      valider.textContent = juste ? `${traduire(n > 1 ? "Créer les aliquots" : "Créer l'aliquot")} (${n})` : traduire("Créer les aliquots");
    };
    const part = saisie(changer);
    nombre.addEventListener("input", changer);
    vers.addEventListener("change", () => { choisirTypes(); changer(); });
    if (!stock) fin.element.querySelector("input").checked = false;
    choisirTypes();
    changer();
    return formulaire(async () => {
      const boite = vers.value;
      const r = await agir("creer_aliquots", { tube: t.id, nombre: Number(nombre.value), quantite: part.lire() === null ? "" : part.texte(),
        nom: nom.value, vers: boite, type_tube: type.value, epuiser: fin.lire() });
      if (r?.applique && boite !== t.boite) ouvrirBoite(boite, r.resultat?.[0]);
    },
      h("div", { class: "colonnes" }, champ("Nombre d'aliquots", nombre),
        champGroupe("Quantité par aliquot", h("div", { class: "usage-ligne" }, part.element,
          stock ? raccourci("Tout répartir", () => part.ecrire(Math.floor(stock.n / Math.max(1, Number(nombre.value) || 1) * 1e4) / 1e4)) : null))),
      champ("Ranger dans", vers), champType, champ("Nom ({n} = numéro)", nom),
      suivi.element, fin.element, h("div", { class: "actions" }, valider));
  };

  const modes = [["Utiliser", utiliser], ["Aliquoter", aliquoter]];
  const montrer = (i) => {
    ui.modeUsage = i;
    zone.replaceChildren(h("div", { class: "usage-modes", role: "group" }, modes.map(([libelle], k) =>
      h("button", { type: "button", "aria-pressed": String(k === i), onclick: () => montrer(k) }, libelle))), modes[i][1]());
  };
  montrer(ui.modeUsage || 0);
  return zone;
}

function ficheCorbeille() {
  const tubes = Object.values(etat.tubes).filter((t) => t.statut === "corbeille");
  const compte = compterCorbeille();
  const total = compte.total;
  return [
    h("h2", {}, "Corbeille"),
    total ? null : h("p", {}, "La corbeille est vide."),
    h("ul", { class: "liste" },
      etat.corbeille.filter((c) => c.type_objet === "boite").map((c) => h("li", {}, h("div", {}, `Boîte « ${c.nom} » (${c.origine}) `,
        c.tubes ? ` — ${c.tubes} ${traduire("tube(s)")}` : ""),
        h("button", { onclick: () => restaurerDepuisCorbeille("boite", c.id,
          () => agir("restaurer", { id: c.id, type_objet: c.type_objet })) }, "Restaurer"),
        h("button", { class: "danger", onclick: () => supprimerDefinitivementCorbeille("boite", c.id, `Boîte « ${c.nom} »`, c.tubes) }, "Supprimer définitivement"))),
      etat.corbeille.filter((c) => ["appareil", "rack", "tiroir", "etage", "objet_pose"].includes(c.type_objet)).map((c) => {
        const libelle = c.type_objet === "appareil" ? traduire("Appareil") :
          c.type_objet === "rack" ? traduire("Rack") : c.type_objet === "objet_pose" ? traduire("Objet") :
            c.type_objet === "tiroir" ? traduire("Tiroir") : traduire("Étage");
        const nom = c.type_objet === "rack" ? c.nom : `${libelle} ${c.nom}`;
        return h("li", {}, h("div", {}, `${nom} (${c.origine}) `),
          h("button", { onclick: () => agir("restaurer", { id: c.id, type_objet: c.type_objet }) }, "Restaurer"),
          h("button", { class: "danger", onclick: () => supprimerDefinitivementCorbeille(
            c.type_objet, c.id, `${libelle} « ${c.nom} »`) }, "Supprimer définitivement"));
      }),
      tubes.map((t) => h("li", {}, h("div", {}, `Tube « ${t.nom} » (${t.adresse}) `),
        h("button", { onclick: () => restaurerDepuisCorbeille("tube", t.id,
          () => agir("modifier_tube", { tube: t.id, statut: "present" })) }, "Restaurer"),
        h("button", { class: "danger", onclick: () => supprimerDefinitivementCorbeille("tube", t.id, `Tube « ${t.nom} »`) }, "Supprimer définitivement")))),
    h("label", { class: "coche-sans-demande" }, h("input", { type: "checkbox", checked: !corbeilleSansDemande() || null,
      onchange: (e) => reglerCorbeilleSansDemande(!e.currentTarget.checked) }),
      h("span", {}, "Demander confirmation avant chaque mise à la corbeille")),
    total ? h("div", { class: "actions" }, h("button", { class: "danger", onclick: viderCorbeille }, "Vider la corbeille")) : null,
  ];
}

/** Point 15 : en 3D, la restauration se voit (sortie du collecteur, rangement, fermeture). */
async function restaurerDepuisCorbeille(type, id, restaurer) {
  const r = await restaurer();
  if (r?.applique && ui.en3d) window.Vue3D?.animerRestauration?.(type, id);
  return r;
}

async function supprimerDefinitivementCorbeille(type, id, nom, tubes = 0) {
  const lignes = [nom];
  if (type === "boite" && tubes) lignes.push(
    `${tubes} ${traduire("tube(s)")}`, "Les tubes de cette boîte seront aussi supprimés définitivement.");
  lignes.push("Cette action est irréversible. L'entrée restera dans le journal.");
  if (!await confirmer("Supprimer définitivement cet élément ?", lignes,
    "Supprimer définitivement")) return;
  return agir("supprimer_definitivement", { type_objet: type, objet: id });
}

async function viderCorbeille() {
  const compte = compterCorbeille();
  if (!compte.total) return;
  if (!await confirmer("Vider la corbeille ?", [
    `${compte.boites} ${traduire("boîte(s)")}`, `${compte.tubes} ${traduire("tube(s)")}`,
    `${compte.racks} ${traduire("rack(s)")}`, `${compte.tiroirs} ${traduire("tiroir(s)")}`,
    `${compte.etages} ${traduire("étage(s)")}`, `${compte.appareils} ${traduire("appareil(s)")}`, `${compte.poses} ${traduire("objet(s)")}`,
    "Tous ces éléments seront supprimés définitivement.",
  ], "Continuer")) return;
  if (!await confirmer("Confirmer le vidage permanent", [
    "Les boîtes, tubes, objets, racks, tiroirs, étages et appareils de la corbeille seront retirés des classeurs.",
    "Les entrées de journal resteront conservées.",
  ], "Vider définitivement")) return;
  return agir("vider_corbeille");
}

// --- Démarrage -------------------------------------------------------------

$("accueil").addEventListener("click", () => { ui.tags.clear(); ui.tagsExclus.clear(); ui.modePersonnel = false; aller(null); });
$("accueil").addEventListener("dblclick", (e) => { e.preventDefault(); renommerLabo(); });
$("renommer-labo").addEventListener("click", () => renommerLabo());
$("actualiser").addEventListener("click", async () => { await charger(); message("Fichiers relus."); });
$("corbeille").addEventListener("click", () => { ui.salleAttente = false; fermerFiche(); ui.corbeille = true; dessiner(); });
$("historique").addEventListener("click", () => {
  if (ui.historique) { ui.historique = null; dessiner(); }
  else ouvrirHistorique();
});
$("importer").addEventListener("click", () => window.CryoImport?.ouvrir());
$("scanner").addEventListener("click", ouvrirScanner);
$("telephones").addEventListener("click", () => (ui.config === "telephones" ? aller(ui.appareil) : ouvrirConfiguration("telephones")));
$("version-telephone").addEventListener("click", ModeTelephone.basculer);
$("annuler").addEventListener("click", () => agir("annuler"));
$("retablir").addEventListener("click", () => agir("retablir"));
$("configuration").addEventListener("click", () => (ui.config && !PAGES_A_PART.includes(ui.config) ? aller(ui.appareil) : ouvrirConfiguration()));
$("salle-attente").addEventListener("click", ouvrirSalleAttente);
$("filtres-bouton").addEventListener("click", () => basculerFiltres());
// Le menu ☰ se referme dès qu'on a choisi une action (les listes de préférences restent ouvertes).
document.querySelector(".menu-contenu").addEventListener("click", (e) => {
  if (e.target.closest("button:not([data-garde])")) $("menu-principal").open = false;
});
$("menu-principal").addEventListener("toggle", (e) => {
  voletMenu(false);
  if (e.currentTarget.open && ui.panneauFiltres) basculerFiltres(false);
});
/** Le menu a deux volets : les actions, et les réglages d'affichage de cet ordinateur. */
function voletMenu(reglages) {
  $("menu-actions").hidden = reglages;
  $("menu-preferences").hidden = !reglages;
  const choisi = (id) => $(id).selectedOptions[0]?.textContent || "";
  $("menu-affichage").querySelector("small").textContent = `${choisi("langue")} · ${choisi("theme-affichage")}`;
}
$("menu-affichage").addEventListener("click", () => { voletMenu(true); $("menu-retour").focus({ preventScroll: true }); });
$("menu-retour").addEventListener("click", () => { voletMenu(false); $("menu-affichage").focus({ preventScroll: true }); });
// Peu de choix : des boutons côte à côte, reliés à la liste déroulante qu'ils remplacent.
for (const liste of document.querySelectorAll(".en-segments select")) {
  const groupe = document.createElement("span");
  groupe.className = "menu-segments";
  groupe.setAttribute("role", "group");
  const montrer = () => groupe.replaceChildren(...[...liste.options].map((o) => {
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.garde = "";
    b.setAttribute("aria-pressed", String(o.selected));
    b.textContent = o.textContent.replace(/^.*\((°.)\)$/, "$1");
    b.title = o.textContent;
    b.addEventListener("click", (e) => { e.preventDefault(); liste.value = o.value; liste.dispatchEvent(new Event("change", { bubbles: true })); montrer(); });
    return b;
  }));
  liste.hidden = true;
  liste.after(groupe);
  montrer();
  document.addEventListener("cryotheque:langue", montrer);
}
// Un clic ailleurs referme le menu et le panneau des filtres.
document.addEventListener("pointerdown", (e) => {
  if ($("menu-principal").open && !e.target.closest("#menu-principal")) {
    $("menu-principal").open = false;
    ui.clicFermeture = performance.now();
  }
  if (ui.panneauFiltres && !e.target.closest("#tags, #filtres-bouton")) {
    basculerFiltres(false);
    ui.clicFermeture = performance.now();
  }
});
$("recherche").addEventListener("input", (e) => {
  clearTimeout(chercher.minuteur);
  chercher.minuteur = setTimeout(() => chercher(e.target.value), 200);
});
document.addEventListener("cryotheque:langue", () => {
  remplirPalettesInterface();
  window.Vue3D?.invalider?.();  // écrans, enseignes et étiquettes de la 3D sont peints : ils se refont dans la langue choisie
  if (etat) dessiner();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("menu-principal").open) { $("menu-principal").open = false; return; }
  if (e.key === "Escape" && ui.panneauFiltres) { basculerFiltres(false); $("filtres-bouton").focus(); return; }
  if (e.key === "Escape" && !$("dialogue").open) {
    if (ui.historique) ui.historique = null;
    fermerFiche();
    dessiner();
  }
  if (e.defaultPrevented || $("dialogue").open || !(e.metaKey || e.ctrlKey) || e.altKey) return;
  const cible = e.target;
  // Copier-coller de tubes dans la boîte ouverte (Cmd/Ctrl+C, Cmd/Ctrl+V).
  const boiteOuverte = ui.boite && etat?.boites?.[ui.boite];
  const tableur = window.CryoTableauBoite;
  const touche0 = e.key.toLowerCase();
  if (boiteOuverte && tableur && (touche0 === "c" || touche0 === "v") && !e.shiftKey) {
    const saisie = cible?.matches?.("input, textarea, [contenteditable='true']");
    const editeurTableau = cible?.matches?.(".tableau-boite-saisie, .tableau-boite-nouveau-nom");
    const texteChoisi = saisie && cible.selectionStart !== cible.selectionEnd;
    if (touche0 === "c" && (!saisie || (editeurTableau && !texteChoisi))) {
      if (tableur.copier(boiteOuverte)) { e.preventDefault(); return; }
    }
    if (touche0 === "v" && !saisie && tableur.presse.tubes.length) {
      e.preventDefault();
      tableur.coller(boiteOuverte);
      return;
    }
  }
  if (cible?.matches?.("input, textarea, select, [contenteditable='true']")) return;
  if (ui.tableur?.modifs?.size) return message("Enregistrez ou quittez le tableur avant d'annuler une action.", true);
  const touche = e.key.toLowerCase();
  if (touche === "z") {
    e.preventDefault();
    agir(e.shiftKey ? "retablir" : "annuler");
  } else if (touche === "y" && !e.shiftKey) {
    e.preventDefault();
    agir("retablir");
  }
});
// Dans les cases du tableur, coller ce qu'on vient de copier depuis des tubes colle les tubes.
document.addEventListener("paste", (e) => {
  const tableur = window.CryoTableauBoite;
  const b = ui.boite && etat?.boites?.[ui.boite];
  if (!b || !tableur?.presse.tubes.length || !e.target?.matches?.(".tableau-boite-saisie, .tableau-boite-nouveau-nom")) return;
  const texte = e.clipboardData?.getData("text/plain") || "";
  if (texte.replace(/\r/g, "") !== tableur.presse.texte) return;
  e.preventDefault();
  tableur.coller(b);
});
window.addEventListener("focus", () => {
  // Au retour d'Excel : relire, sans effacer un formulaire en cours de saisie.
  if (!document.activeElement?.matches("input, textarea, select")) charger({ siChange: true });
});
// Signes de vie : le programme lancé par double-clic s'arrête quand plus aucun onglet n'est ouvert.
setInterval(() => fetch("/api/battement", { headers: { "X-Cryotheque": jeton } }).catch(() => {}), 20000);
window.addEventListener("online", rejouerActionEnAttente);
setInterval(rejouerActionEnAttente, 8000);
window.addEventListener("pagehide", () => navigator.sendBeacon(`/api/fermer?jeton=${encodeURIComponent(jeton)}`));
charger();
if (actionsEnAttente.length) setTimeout(rejouerActionEnAttente, 2500);
