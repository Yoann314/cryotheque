"use strict";
// Ajouter plusieurs tubes d'un coup dans une boîte (liste, série, tableau Excel), impression et exports Excel / CSV.

// --- Impression ------------------------------------------------------------------

/** Imprime un contenu seul, sans l'interface, avec titre et date. */
function imprimer(titre, ...contenu) {
  document.getElementById("impression")?.remove();
  const jour = window.formaterDateLocale(new Date(), { day: "numeric", month: "long", year: "numeric" });
  const zone = h("div", { id: "impression" },
    h("header", {}, h("h1", {}, titre), h("div", {}, `${etat.nom} · imprimé le ${jour}`)), ...contenu);
  document.body.append(zone);
  document.body.classList.add("impression-en-cours");
  const fin = () => { document.body.classList.remove("impression-en-cours"); zone.remove(); };
  window.addEventListener("afterprint", fin, { once: true });
  window.print();
}

function listePapier(lignes, entetes) {
  return h("table", { class: "liste-papier" }, h("thead", {}, h("tr", {}, entetes.map((e) => h("th", {}, e)))),
    h("tbody", {}, lignes.map((l) => h("tr", {}, l.map((c) => h("td", {}, texteBrut(c ?? "")))))));
}

function imprimerListe(titre, boites, tubes) {
  // Une colonne vide pour toutes les lignes ne prend pas de place sur la feuille.
  const tableau = (lignes, titres) => {
    const utiles = titres.map((_, i) => i).filter((i) => lignes.some((l) => l[i]));
    return lignes.length ? listePapier(lignes.map((l) => utiles.map((i) => l[i])), utiles.map((i) => titres[i])) : null;
  };
  imprimer(titre,
    tableau(boites.map((b) => [b.adresse, b.contenu, b.tags.join(", ")]), ["Adresse", "Boîte", "Tags"]),
    tableau(tubes.map((t) => [t.adresse, t.nom, etat.boites[t.boite]?.contenu, t.type, t.tags.join(", ")]), ["Adresse", "Tube", "Boîte", "Type", "Tags"]));
}

// --- Exports ----------------------------------------------------------------------

/** Nom donné par le serveur : sa forme en %XX garde les accents, le chinois et le coréen. */
function nomDuFichier(reponse) {
  const entete = reponse.headers.get("Content-Disposition") || "", complet = /filename\*=UTF-8''([^;]+)/.exec(entete)?.[1];
  return complet ? decodeURIComponent(complet) : /filename="([^"]+)"/.exec(entete)?.[1];
}

async function exporter(format, portee = {}) {
  const q = new URLSearchParams({ format, ...Object.fromEntries(Object.entries(portee).filter(([, v]) => v)),
    unite: window.CryoTemperature?.unite() || "C" });
  try {
    const r = await fetch(`/api/export?${q}`, { headers: { "X-Cryotheque": jeton } });
    if (!r.ok) throw new Error((await r.json()).message);
    const nom = nomDuFichier(r) || `export.${format}`;
    telecharger(nom, await r.blob());
  } catch (e) {
    message(e.message, true);
  }
}

function telecharger(nom, blob) {
  const a = h("a", { href: URL.createObjectURL(blob), download: nom });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  message(`Téléchargé : ${nom}`);
}

async function pdfConsultation() {
  try {
    const unite = window.CryoTemperature?.unite() || "C";
    const r = await fetch(`/api/consultation?unite=${encodeURIComponent(unite)}`, { headers: { "X-Cryotheque": jeton } });
    if (!r.ok) throw new Error((await r.json()).message);
    const nom = nomDuFichier(r) || "Plans (consultation).pdf";
    telecharger(nom, await r.blob());
  } catch (e) {
    message(e.message, true);
  }
}

// --- Mouvements demandés dans Excel (§ 17.3) ---------------------------------------------

/** Bandeau des demandes écrites dans Détails.xlsx › Mouvements : cocher, appliquer ou refuser. */
function bandeauMouvements(liste) {
  const choisis = new Set(liste.map((m) => m.ligne));
  const motifs = {};
  return h("div", { class: "bandeau mouvements" },
    h("strong", {}, `${liste.length} ${traduire("mouvement(s) demandé(s) dans")} ${dansExcel("Détails.xlsx › Mouvements", "Details.xlsx › Movements")} :`),
    h("table", { class: "tableau" },
      h("tr", {}, ["", "Date", "Par", "Action", "Objet", "Vers / valeur", "Commentaire", "Refuser (motif)"].map((t) => h("th", {}, t))),
      liste.map((m) => h("tr", {},
        h("td", {}, h("input", { type: "checkbox", checked: true, "aria-label": `${traduire("Appliquer la ligne")} ${m.ligne}`,
          onchange: (e) => (e.target.checked ? choisis.add(m.ligne) : choisis.delete(m.ligne)) })),
        h("td", {}, texteBrut(m.date)), h("td", {}, texteBrut(m.demandeur)), h("td", {}, texteBrut(m.action_texte)), h("td", { class: "adresse" }, texteBrut(m.objet)),
        h("td", {}, texteBrut(m.destination || m.valeur)), h("td", {}, texteBrut(m.commentaire)),
        h("td", {}, h("input", { placeholder: "motif…", "aria-label": `${traduire("Motif de refus ligne")} ${m.ligne}`,
          oninput: (e) => (motifs[m.ligne] = e.target.value) }))))),
    h("div", { class: "actions" },
      h("button", { class: "principal", onclick: async () => {
        const refuser = Object.fromEntries(Object.entries(motifs).filter(([l, v]) => v.trim() && !choisis.has(+l)));
        const r = await agir("traiter_mouvements", { appliquer: [...choisis], refuser });
        if (r?.resultat) {
          const refus = r.resultat.filter((x) => x.etat === "refuse");
          message(`${r.resultat.length - refus.length} appliqué(s), ${refus.length} refusé(s)`
            + (refus.length ? ` : ${refus.map((x) => `ligne ${x.ligne} — ${x.motif}`).join(" ; ")}` : "."), refus.length > 0);
        }
      } }, "Appliquer les lignes cochées"),
      h("span", { class: "aide" }, "Décochez une ligne et écrivez un motif pour la refuser. Le résultat est noté dans l'onglet.")));
}

// --- Ajouter plusieurs tubes d'un coup --------------------------------------------------

/** Titres de colonnes compris dans un tableau collé : français, sinon anglais. */
const COLONNES_AJOUT = [["Nom", "Name"], ["Type", "Type"], ["Tags", "Tags"], ["Congelé le", "Frozen on"], ["Quantité", "Quantity"], ["Notes", "Notes"],
  ["Nombre de tubes", "Number of tubes"], ["Position", "Position"], ["Boîte", "Box"], ["Groupe", "Group"], ["Code-barres", "Barcode"], ["À garder jusqu'au", "Keep until"],
  ["Précieux", "Precious"], ["Risque", "Hazard"], ["Issu de", "Derived from"], ["Provenance", "Source"]];
const TITRES_PLAN = { type_echantillon: "Type", type_tube: "Type de tube", tags: "Tags", date_congelation: "Congelé le", quantite: "Quantité", notes: "Notes", groupe: "Groupe",
  code: "Code-barres", garder_jusqu_au: "À garder jusqu'au", precieux: "Précieux", risque: "Risque", issu_de: "Issu de", provenance: "Provenance", bouchon: "Bouchon", lien: "Lien" };
const titreColonne = (c) => c.startsWith("champ:")
  ? termeFourni((etat.configuration?.types || []).flatMap((t) => t.champs).find((x) => x.cle === c.slice(6))?.libelle || c.slice(6)) : TITRES_PLAN[c] || c;

/** Un tableau (colonnes séparées par des tabulations, « ; » ou « , ») part tel quel ; sinon chaque ligne est un nom, virgules comprises. */
function lireSaisieTubes(texte) {
  const lignes = String(texte).split(/\r?\n/).filter((l) => l.trim());
  const reguliere = (s) => lignes.length > 1 && lignes[0].includes(s) && new Set(lignes.map((l) => l.split(s).length)).size === 1;
  return { noms: { lignes: lignes.map((l) => [l.trim()]) },
    tableau: lignes.some((l) => l.includes("\t")) ? "sûr" : reguliere(";") || reguliere(",") ? "peut-être" : "", texte: lignes.join("\n"), nombre: lignes.length };
}

/** Prévoit où ira chaque tube. Un « tableau » sans titres reconnus n'en est pas un : « Cerveau, PFA » reste un nom. */
async function prevoirAjout(texte, reglages) {
  const lu = lireSaisieTubes(texte);
  const prevoir = async (saisie) => ({ saisie, plan: await appel("/api/calcul", { calcul: "plan_placement", parametres: { ...saisie, ...reglages } }) });
  if (lu.tableau) {
    const r = await prevoir({ texte: lu.texte });
    if (lu.tableau === "sûr" || r.plan.colonnes.length > 1) return r;
  }
  return prevoir(lu.noms);
}

/**
 * La saisie de l'onglet « Ajout en série » : noms, tableau Excel ou fichier, avec l'aperçu de ce qui sera rangé.
 * `brouillon` (texte, suite) survit à un redessin de la fiche. Rend { champs, valeurs() }.
 */
function saisieAjout(b, brouillon, libres, position) {
  const { noms, compteur, serie, compter } = saisieNomsTubes(Object.values(etat.tubes).filter((t) => t.boite === b.id).map((t) => t.nom), libres);
  const apercu = h("div", { class: "ajout-apercu", "aria-live": "polite" });
  noms.placeholder = traduire("Un nom par ligne, ou un tableau copié dans Excel\nPLAS-31\nPLAS-32 ×3");
  noms.value = brouillon.texte;
  noms.spellcheck = false;
  let minuteur, tour = 0, prevu = null;
  const relire = (delai = 250) => {
    brouillon.texte = noms.value;
    compter();
    clearTimeout(minuteur);
    const ce = ++tour;
    if (!noms.value.trim()) { prevu = null; return montrer(); }
    minuteur = setTimeout(async () => {
      try { prevu = await prevoirAjout(noms.value, { boite: b.id, position, suite: brouillon.suite || null }); } catch (e) { prevu = { erreur: e.message }; }
      if (ce === tour) montrer();
    }, delai);
  };
  function montrer() {
    const plan = prevu?.plan;
    serie.hidden = plan?.colonnes.length > 1;       // un tableau collé a déjà ses noms
    if (prevu?.erreur) return apercu.replaceChildren(h("p", { class: "alerte-urgence", role: "alert" }, prevu.erreur));
    if (!plan) return apercu.replaceChildren();
    const fautes = plan.erreurs.filter((e) => !e.place), autres = plan.colonnes.filter((c) => !["nom", "boite", "position", "nombre", "adresse"].includes(c));
    const riche = plan.colonnes.length > 1 || plan.demandes !== lireSaisieTubes(noms.value).nombre || Object.keys(plan.boites).some((id) => id !== b.id);
    compteur.textContent = `${plan.demandes} ${traduire(plan.demandes > 1 ? "tubes" : "tube")}` + (libres !== null ? ` · ${libres} ${traduire("places libres")}` : "");
    compteur.classList.toggle("trop", plan.manque > 0);
    const valeur = (x, c) => { const v = c.startsWith("champ:") ? x.champs?.[c.slice(6)] : x[c]; return /^\d{4}-\d\d-\d\d$/.test(v || "") ? window.formaterDateLocale(v) : v || ""; };
    const ailleurs = brouillon.suite && etat.boites[brouillon.suite];
    const vus = plan.tubes.slice(0, 6), suite = plan.tubes.slice(6);
    const ligne = (x) => h("tr", {}, h("td", { class: "ajout-place" }, texteBrut(x.boite === b.id ? x.position || "—" : `${etat.boites[x.boite]?.contenu || x.boite} ${x.position}`)),
      h("td", {}, h("b", {}, texteBrut(x.nom))), autres.map((c) => h("td", {}, texteBrut(valeur(x, c)))));
    const corps = h("tbody", {}, vus.map(ligne));
    apercu.replaceChildren(...[
      fautes.length ? h("div", { class: "alerte-urgence", role: "alert" }, h("b", {}, traduire(fautes.length > 1 ? "Lignes à corriger" : "Ligne à corriger")),
        h("ul", {}, fautes.slice(0, 8).map((e) => h("li", {}, texteBrut(`${traduire("Ligne")} ${e.ligne} : ${traduire(e.message)}`))))) : null,
      plan.ignorees.length ? h("p", { class: "aide" }, traduire("Colonnes non reconnues, laissées de côté :"), " ", texteBrut(plan.ignorees.join(", "))) : null,
      riche && plan.tubes.length ? h("div", { class: "ajout-tableau" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Place"), h("th", {}, "Nom"), autres.map((c) => h("th", {}, titreColonne(c))))), corps),
        suite.length ? h("button", { type: "button", class: "lien-action", onclick: (e) => { corps.append(...suite.map(ligne)); e.currentTarget.remove(); } }, `Voir les ${suite.length} autres`) : null) : null,
      plan.manque || ailleurs ? h("fieldset", { class: "ajout-suite" },
        h("legend", {}, plan.manque ? plan.manque > 1 ? `${plan.manque} tubes n'ont pas de place ici. Les ranger dans :` : `${plan.manque} tube n'a pas de place ici. Le ranger dans :` : "La suite est rangée dans :"),
        ailleurs ? h("button", { type: "button", class: "ajout-boite choisie", "aria-pressed": "true", onclick: () => { brouillon.suite = ""; relire(0); } },
          h("b", {}, texteBrut(ailleurs.contenu)), h("small", {}, texteBrut(ailleurs.adresse)), h("span", {}, "Changer")) : null,
        ailleurs ? null : plan.suggestions.slice(0, 3).map((s) => h("button", { type: "button", class: "ajout-boite", "aria-pressed": "false", onclick: () => { brouillon.suite = s.boite; relire(0); } },
          h("b", {}, texteBrut(s.contenu || s.boite)), h("small", {}, texteBrut(s.adresse)), h("span", {}, s.libres > 1 ? `${s.libres} places libres` : `${s.libres} place libre`))),
        plan.manque && !ailleurs && !plan.suggestions.length ? h("p", { class: "aide" }, "Aucune autre boîte n'a de place libre : créez-en une d'abord.") : null) : null,
    ].filter(Boolean));
  }
  const lireFichier = async (f) => {
    if (!f) return;
    if (f.size > 5_000_000) return message("Fichier trop gros (5 Mo au plus).", true);
    try {
      const r = await appel("/api/calcul", { calcul: "lire_fichier", parametres: { nom: f.name, contenu: await fichierEnBase64(f) } });
      noms.value = r.lignes.map((l) => l.map((c) => String(c).replace(/[\t\r\n]+/g, " ")).join("\t")).join("\n");
      relire(0);
    } catch (e) { message(e.message, true); }
  };
  const fichier = h("input", { type: "file", accept: ".xlsx,.xlsm,.csv,.txt,.tsv", hidden: true, onchange: (e) => { lireFichier(e.target.files?.[0]); e.target.value = ""; } });
  noms.addEventListener("input", () => relire());
  noms.addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("Files")) { e.preventDefault(); noms.classList.add("survol"); } });
  noms.addEventListener("dragleave", () => noms.classList.remove("survol"));
  noms.addEventListener("drop", (e) => { const f = e.dataTransfer?.files?.[0]; noms.classList.remove("survol"); if (f) { e.preventDefault(); lireFichier(f); } });
  serie.querySelector("button").addEventListener("click", () => relire(0));
  const variables = [...new Set((etat.configuration?.types || []).flatMap((t) => t.champs).filter((c) => c.visible !== false).map((c) => c.libelle))];
  const titres = COLONNES_AJOUT.map(([fr, en]) => dansExcel(fr, en));
  const outils = h("div", { class: "ajout-outils" }, h("button", { type: "button", onclick: () => fichier.click() }, "Charger un fichier Excel ou CSV…"), fichier,
    h("details", { class: "ajout-colonnes" }, h("summary", {}, "Colonnes reconnues"),
      h("p", { class: "aide" }, "La première ligne porte les titres. Seul le nom est obligatoire ; l'ordre est libre. « ×3 » après un nom : trois tubes identiques."),
      h("ul", {}, [...titres, ...variables].map((t) => h("li", {}, texteBrut(t)))),
      h("button", { type: "button", onclick: async () => {
        try { await navigator.clipboard.writeText(titres.join("\t")); message("Titres copiés : collez-les dans Excel."); } catch { message("Copie refusée par le navigateur.", true); }
      } }, "Copier les titres")));
  if (noms.value) relire(0);
  return { champs: [compteur, outils, serie, apercu], noms,
    /** Ce qui part à l'enregistrement : l'aperçu montré, ou la même lecture s'il n'est pas encore arrivé. */
    async valeurs() {
      const r = prevu?.plan && brouillon.texte === noms.value ? prevu : await prevoirAjout(noms.value, { boite: b.id, position, suite: brouillon.suite || null });
      return { ...r.saisie, boite: b.id, position, suite: brouillon.suite || null, plan: r.plan };
    } };
}
