"use strict";
// Grille d'import : aperçu, correspondance manuelle, correction des lignes et confirmation.

const CHAMPS_IMPORT = [
  ["nom", "Tube / échantillon"], ["boite", "Boîte (nom ou ID)"], ["contenu_boite", "Étiquette de boîte"],
  ["format_boite", "Format de boîte"], ["adresse", "Adresse de boîte"], ["position", "Position du tube"], ["appareil", "Appareil"],
  ["rack", "Rack"],
  ["type_echantillon", "Type d'échantillon"], ["type_tube", "Type de tube"], ["tags", "Tags"],
  ["notes", "Notes"], ["date_congelation", "Date de congélation"], ["bouchon", "Bouchon"],
  ["quantite", "Quantité"], ["risque", "Risque"], ["cycles", "Cycles"], ["precieux", "Précieux"], ["id", "ID tube"],
  ["statut", "Statut"], ["provenance", "Provenance"], ["lien", "Lien"],
  ["lien_b414", "Lien B414"], ["lien_cle", "Lien CLÉ / Labguru"], ["issu_de", "Issu du tube"], ["code", "Code-barres"],
];
const COLONNES_GRILLE = CHAMPS_IMPORT.map(([cle]) => cle);

function ouvrirImportation() {
  fermerFiche();
  fermerPages();
  ui.importation = { fichier: null, base64: "", source: null,
    mapping: {}, lignes: [], debut: 0, mode: "ajouter", creer_boites: true, boite: "", appareil: "",
    fichiers: [], collage: "", apercu: null, resultat: null, enCours: false, erreur: "" };
  dessiner();
}

function invaliderApercuImport(i) {
  i.apercu = null;
  i.resultat = null;
  $("vue")?.querySelector(".apercu-import")?.remove();
}

function valeursImportBrutes(i) {
  if (!i.source || i.source.type !== "tableau") return [];
  return i.source.lignes.map((ligne) => Object.fromEntries(CHAMPS_IMPORT.map(([cle]) => {
    const index = i.mapping[cle];
    return [cle, index === undefined || index === "" ? "" : String(ligne[Number(index)] ?? "").trim()];
  })));
}

async function lireFichierImport(fichier) {
  const i = ui.importation;
  if (!fichier) return;
  if (fichier.size > 25_000_000) return message("Le fichier d'import dépasse 25 Mo.", true);
  invaliderApercuImport(i);
  i.fichier = fichier.name;
  i.base64 = await fichierEnBase64(fichier);
  i.fichiers = [];
  i.apercu = i.resultat = null;
  try {
    i.source = await appel("/api/calcul", { calcul: "lire_import", parametres: { nom: fichier.name, contenu: i.base64 } });
    i.erreur = "";
    if (i.source.type === "archive") {
      i.mode = "remplacer";
      i.lignes = [];
    } else {
      i.mode = "ajouter";
      i.mapping = { ...i.source.correspondance };
      i.lignes = valeursImportBrutes(i);
      i.debut = 0;
    }
  } catch (e) {
    i.source = null;
    i.erreur = e.message;
  }
  dessinerImportation();
}

async function changerFeuilleImport(nom) {
  const i = ui.importation;
  invaliderApercuImport(i);
  try {
    i.source = await appel("/api/calcul", { calcul: "lire_import", parametres: {
      nom: i.fichier, contenu: i.base64, feuille: nom,
    } });
    i.mapping = { ...i.source.correspondance };
    i.lignes = valeursImportBrutes(i);
    i.debut = 0;
    i.erreur = "";
  } catch (e) {
    i.source = null;
    i.erreur = e.message;
  }
  dessinerImportation();
}

async function lireDossierImport(fileList) {
  const i = ui.importation;
  const tous = [...(fileList || [])];
  const racine = tous[0]?.webkitRelativePath?.split("/")[0] || "";
  // Les classeurs des pièces et ceux du logiciel, sans l'historique ni les fichiers cachés.
  const fichiers = tous.filter((f) => {
    const morceaux = (f.webkitRelativePath || f.name).split("/");
    return morceaux.length <= 4 && /\.xlsx$/i.test(f.name) && !morceaux.includes("historique")
      && morceaux.every((m) => !m.startsWith(".") && !m.startsWith("~$"));
  });
  if (!fichiers.length) return;
  invaliderApercuImport(i);
  const total = fichiers.reduce((n, f) => n + f.size, 0);
  if (total > 25_000_000) return message("Le dossier d'import dépasse 25 Mo.", true);
  i.fichier = racine || "Dossier Cryothèque";
  i.base64 = "";
  i.fichiers = await Promise.all(fichiers.map(async (f) => ({
    nom: f.webkitRelativePath || f.name, contenu: await fichierEnBase64(f),
  })));
  try {
    i.source = await appel("/api/calcul", { calcul: "lire_import", parametres: { nom: i.fichier, fichiers: i.fichiers } });
    i.mode = "remplacer";
    i.lignes = [];
    i.erreur = "";
  } catch (e) { i.source = null; i.erreur = e.message; }
  dessinerImportation();
}

async function lireCollageImport() {
  const i = ui.importation;
  if (!i?.collage.trim()) return message("Collez d'abord des cellules Excel.", true);
  invaliderApercuImport(i);
  i.source = null;
  const octets = new TextEncoder().encode(i.collage);
  let binaire = "";
  for (let debut = 0; debut < octets.length; debut += 0x8000)
    binaire += String.fromCharCode(...octets.subarray(debut, debut + 0x8000));
  i.fichier = "collage.csv";
  i.base64 = btoa(binaire);
  i.fichiers = [];
  i.mode = "ajouter";
  try {
    i.source = await appel("/api/calcul", { calcul: "lire_import", parametres: { nom: i.fichier, contenu: i.base64 } });
    i.mapping = { ...i.source.correspondance };
    i.lignes = valeursImportBrutes(i);
    i.debut = 0;
    i.apercu = i.resultat = null;
    i.erreur = "";
  } catch (e) { i.erreur = e.message; }
  dessinerImportation();
}

function parametresImport() {
  const i = ui.importation;
  if (i.mode === "remplacer") return { mode: "remplacer", nom: i.fichier,
    ...(i.fichiers.length ? { fichiers: i.fichiers } : { contenu: i.base64 }) };
  return { mode: "ajouter", nom: i.fichier || "grille.csv", lignes: i.lignes,
    boite: i.boite, appareil: i.appareil, creer_boites: i.creer_boites };
}

function selecteurImport(cle, libelle, i) {
  const choix = [h("option", { value: "" }, "— Ignorer —"), ...(i.source?.colonnes || []).map((c) =>
    h("option", { value: String(c.index), selected: String(i.mapping[cle] ?? "") === String(c.index) }, texteBrut(c.nom)))];
  return h("label", { class: "champ" }, h("span", {}, libelle), h("select", { value: String(i.mapping[cle] ?? ""),
    onchange: (e) => {
      i.mapping[cle] = e.target.value;
      i.lignes = valeursImportBrutes(i);
      invaliderApercuImport(i);
      i.debut = 0;
      dessinerImportation();
    } }, choix));
}

const nomChampImport = (cle) => CHAMPS_IMPORT.find((x) => x[0] === cle)?.[1] || cle;

/** Étape 2 : la grille lue, modifiable. Les colonnes vides se cachent ; « Toutes les colonnes » les rend. */
function dessinerGrilleImport(i) {
  const total = i.lignes.length;
  const debut = Math.min(i.debut, Math.max(0, total - 1));
  const page = i.lignes.slice(debut, debut + 100);
  const colonnes = i.toutesColonnes ? COLONNES_GRILLE : COLONNES_GRILLE.filter((cle) => cle === "nom" || cle === "contenu" || i.lignes.some((l) => l[cle]));
  const modifier = (geste) => { geste(); invaliderApercuImport(i); dessinerImportation(); };
  return [
    h("div", { class: "reglages-actions" },
      h("strong", {}, `${total} ligne(s)`),
      h("button", { type: "button", onclick: () => modifier(() => { i.lignes.push(Object.fromEntries(CHAMPS_IMPORT.map(([cle]) => [cle, ""]))); i.debut = Math.floor((i.lignes.length - 1) / 100) * 100; }) }, "＋ Ajouter une ligne"),
      colonnes.length < COLONNES_GRILLE.length || i.toutesColonnes ? h("button", { type: "button", "aria-pressed": String(!!i.toutesColonnes), onclick: () => { i.toutesColonnes = !i.toutesColonnes; dessinerImportation(); } }, "Toutes les colonnes") : null),
    h("details", { open: i.correspondanceOuverte || null, ontoggle: (e) => { i.correspondanceOuverte = e.currentTarget.open; } }, h("summary", {}, "Quelle colonne va où ?"),
      h("div", { class: "grille-correspondance" }, CHAMPS_IMPORT.map(([cle, libelle]) => selecteurImport(cle, libelle, i)))),
    h("div", { class: "tableau-debordement" }, h("table", { class: "tableau grille-import" },
      h("thead", {}, h("tr", {}, colonnes.map((cle) => h("th", {}, nomChampImport(cle))), h("th", {}, ""))),
      h("tbody", {}, page.map((ligne, index) => h("tr", {},
        colonnes.map((cle) => h("td", {}, h("input", { value: ligne[cle] || "", "aria-label": `${nomChampImport(cle)}, ligne ${debut + index + 1}`,
          oninput: (e) => { ligne[cle] = e.target.value; invaliderApercuImport(i); } }))),
        h("td", {}, h("button", { type: "button", title: "Retirer cette ligne", "aria-label": "Retirer cette ligne", onclick: () => modifier(() => i.lignes.splice(debut + index, 1)) }, "×"))))))),
    total > 100 ? h("div", { class: "page-suite" },
      h("button", { type: "button", disabled: debut === 0 || null, onclick: () => { i.debut = Math.max(0, debut - 100); dessinerImportation(); } }, "← Précédent"),
      h("small", {}, texteBrut(`${debut + 1}–${Math.min(debut + 100, total)} / ${total}`)),
      h("button", { type: "button", disabled: debut + 100 >= total || null, onclick: () => { i.debut = debut + 100; dessinerImportation(); } }, "Suivant →")) : null,
  ];
}

/** Ce que l'import fait (ou a fait) : quelques chiffres, puis les lignes qui posent problème. */
function rapportImport(r, fait = false) {
  if (!r) return null;
  if (r.mode === "remplacer") return [
    h("p", {}, "Cette archive prendra la place de l'inventaire actuel, qui reste dans l'historique : vous pourrez y revenir."),
    h("div", { class: "page-chiffres" }, chiffre(r.cree.appareils, "appareil(s)"), chiffre(r.cree.boites, "boîte(s)"), chiffre(r.cree.tubes, "tube(s)"))];
  const lignes = (titre, liste) => (liste.length ? h("details", { open: liste.length < 8 || null }, h("summary", {}, `${traduire(titre)} : ${liste.length}`),
    h("ul", { class: "liste" }, liste.slice(0, 100).map((x) => h("li", {}, `Ligne ${x.ligne} : ${x.motif}`)))) : null);
  return [
    h("div", { class: "page-chiffres" }, chiffre(r.boites_creees, fait ? "boîte(s) créée(s)" : "boîte(s) à créer"), chiffre(r.tubes_crees, fait ? "tube(s) ajouté(s)" : "tube(s) à ajouter"),
      r.ignores.length ? chiffre(r.ignores.length, "ligne(s) ignorée(s)") : null, r.erreurs.length ? chiffre(r.erreurs.length, "ligne(s) à corriger", null, { classe: "alerte" }) : null),
    lignes("Lignes à corriger", r.erreurs), lignes("Lignes ignorées", r.ignores),
    r.a_verifier ? h("p", { class: "aide" }, `Les places choisies automatiquement et les lignes en erreur sont notées dans ${dansExcel("Détails.xlsx › À vérifier", "Details.xlsx › To check")}.`) : null];
}

async function previsualiserImport() {
  const i = ui.importation;
  if (!i?.source) return;
  const parametres = parametresImport();
  const empreinteDemande = JSON.stringify(parametres);
  try {
    const apercu = await appel("/api/action", { action: "importer_donnees", parametres });
    const demandeToujoursIdentique = JSON.stringify(parametresImport()) === empreinteDemande;
    if (!demandeToujoursIdentique) {
      i.apercu = null;
      i.erreur = "La grille a changé pendant le calcul. Relancez l'aperçu.";
    } else i.apercu = apercu;
    if (demandeToujoursIdentique) i.erreur = "";
  } catch (e) {
    i.apercu = null;
    i.erreur = e.message;
  }
  dessinerImportation();
  $("vue").querySelector(i.apercu ? ".apercu-import" : ".alerte-urgence")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

async function confirmerImport() {
  const i = ui.importation;
  if (!i?.apercu || i.enCours) return;
  const r = i.apercu.resultat || {};
  const resume = i.mode === "remplacer"
    ? [texteBrut(r.inventaire), `${r.cree.boites} boîte(s), ${r.cree.tubes} tube(s) et ${r.cree.appareils} appareil(s) dans l'archive.`]
    : [`À créer : ${r.boites_creees} boîte(s) et ${r.tubes_crees} tube(s).`, r.erreurs.length ? `À corriger plus tard : ${r.erreurs.length} ligne(s).` : ""].filter(Boolean);
  if (!(await confirmer(i.mode === "remplacer" ? "Remplacer l'inventaire ?" : "Enregistrer cet import ?", resume, "Enregistrer l'import"))) return;
  const signature = i.apercu.apercu;
  const parametres = parametresImport();
  i.enCours = true;
  dessinerImportation();
  const applique = await agir("importer_donnees", parametres, undefined, signature);
  i.enCours = false;
  if (applique?.apercu_modifiee) {
    i.apercu = applique.apercu;
    i.erreur = "L'inventaire ou la grille a changé. Vérifiez le nouvel aperçu avant de confirmer.";
    dessinerImportation();
    return;
  }
  if (!applique?.applique) {
    dessinerImportation();
    return;
  }
  if (applique?.applique) {
    Object.assign(i, { resultat: applique.resultat, apercu: null });
    if (i.labguru) demanderLabguru({ action: "relier_importee", labguru: i.labguru }).then(() => relirePontLabguru(true)).catch((e) => message(e.message, true));
    // La grille déjà enregistrée s'efface : un second clic n'importerait pas deux fois.
    if (i.mode !== "remplacer") Object.assign(i, { source: null, lignes: [], fichier: null, base64: "" });
    dessiner();
  }
}

/** Une étape de l'import : son numéro, son titre, puis ce qu'il y a à faire. */
const etapeImport = (numero, titre, faite, ...contenu) => h("section", { class: `bloc page-carte etape${faite ? " faite" : ""}` },
  h("h3", {}, h("span", {}, h("i", { "aria-hidden": "true" }, texteBrut(faite ? "✓" : numero)), " ", titre)), contenu);

function dessinerImportation() {
  const i = ui.importation;
  if (!i) return;
  $("fiche").hidden = true;
  const fichier = (texte, options, choisi) => h("label", { class: "bouton-fichier" }, texte, h("input", { type: "file", ...options, onchange: (e) => { const f = [...e.target.files]; e.target.value = ""; choisi(f); } }));
  const depot = h("div", { class: `import-depot${i.source ? " choisi" : ""}`, ondragover: (e) => { e.preventDefault(); depot.classList.add("survol"); }, ondragleave: () => depot.classList.remove("survol"),
    ondrop: (e) => { e.preventDefault(); depot.classList.remove("survol"); lireFichierImport(e.dataTransfer.files[0]); } },
  iconeInterface("📥"), h("p", {}, i.fichier ? texteBrut(i.fichier) : "Déposez un fichier Excel, CSV ou une archive Cryothèque ici"),
  h("div", { class: "reglages-actions" }, fichier(i.fichier ? "Choisir un autre fichier…" : "Choisir un fichier…", { accept: ".csv,.xlsx,.xlsm,.zip" }, (f) => lireFichierImport(f[0])),
    fichier("Dossier Cryothèque…", { webkitdirectory: true, directory: true, multiple: true }, lireDossierImport)),
  i.source ? null : h("small", {}, "25 Mo et 20 000 lignes au plus."));
  const source = [depot, i.source ? null : h("details", { open: i.collage ? true : null }, h("summary", {}, "Ou coller des cellules copiées dans Excel"),
    h("textarea", { rows: 4, placeholder: "Copiez des cellules dans Excel, puis collez-les ici.", oninput: (e) => { i.collage = e.target.value; } }, texteBrut(i.collage)),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: lireCollageImport }, "Lire ces cellules")))];
  const tableau = i.source?.type === "tableau", archive = i.source?.type === "archive";
  montrerPage(enPage("importation", "Importer", "Faites entrer une liste de boîtes et de tubes, ou reprenez un inventaire complet. Rien n'est écrit avant votre accord.",
    h("button", { type: "button", onclick: () => aller(null) }, "Fermer"),
    i.erreur ? h("p", { class: "alerte-urgence", role: "alert" }, i.erreur) : null,
    i.resultat ? h("section", { class: "bloc page-carte" }, h("h3", {}, "Import enregistré"), rapportImport(i.resultat, true), boutonsBoitesImportees(i.resultat)) : null,
    etapeImport(1, "Choisir les données", Boolean(i.source), source),
    tableau ? etapeImport(2, "Vérifier la liste", Boolean(i.apercu),
      h("div", { class: "import-reglages" },
        i.source.feuilles?.length > 1 ? champ("Feuille du classeur", h("select", { onchange: (e) => changerFeuilleImport(e.target.value) },
          i.source.feuilles.map((f) => h("option", { value: f, selected: f === i.source.feuille || null }, texteBrut(f))))) : null,
        champ("Boîte, si la liste n'en indique pas", h("input", { value: i.boite, list: "import-boites", placeholder: "Nom ou adresse", oninput: (e) => { i.boite = e.target.value; invaliderApercuImport(i); } })),
        h("datalist", { id: "import-boites" }, Object.values(etat.boites).slice(0, 400).map((b) => h("option", { value: b.adresse }, texteBrut(b.contenu)))),
        champ("Appareil des nouvelles boîtes", h("select", { onchange: (e) => { i.appareil = e.target.value; invaliderApercuImport(i); } },
          h("option", { value: "" }, "Première place libre"), etat.appareils.map((a) => h("option", { value: a.id, selected: a.id === i.appareil || null }, texteBrut(a.nom))))),
        h("label", { class: "coche" }, h("input", { type: "checkbox", checked: i.creer_boites || null,
          onchange: (e) => { i.creer_boites = e.target.checked; invaliderApercuImport(i); } }), "Créer les boîtes qui manquent")),
      dessinerGrilleImport(i),
      h("div", { class: "actions" }, h("button", { type: "button", class: i.apercu ? null : "principal", disabled: !i.lignes.length || null, onclick: previsualiserImport }, "Voir ce qui sera créé"))) : null,
    archive ? etapeImport(2, "Vérifier l'archive", Boolean(i.apercu),
      h("p", {}, `${i.source.nom} : ${i.source.appareils} appareil(s), ${i.source.boites} boîte(s), ${i.source.tubes} tube(s).`),
      h("div", { class: "actions" }, h("button", { type: "button", class: i.apercu ? null : "principal", onclick: previsualiserImport }, "Voir ce qui changera"))) : null,
    i.apercu ? h("div", { class: "apercu-import" }, etapeImport(3, archive ? "Remplacer l'inventaire" : "Enregistrer", false, rapportImport(i.apercu.resultat),
      h("div", { class: "actions import-confirm" }, h("button", { type: "button", class: "principal", disabled: i.enCours || null, onclick: confirmerImport }, i.enCours ? "Enregistrement…" : archive ? "Remplacer l'inventaire…" : "Enregistrer l'import…")))) : null));
}

/** Après l'enregistrement : aller voir ce qui vient d'être rangé. */
function boutonsBoitesImportees(r) {
  const boites = [...new Set((Array.isArray(r.cree) ? r.cree : []).map((x) => etat.tubes[x.objet]?.boite || x.objet))].filter((id) => etat.boites[id]);
  return boites.length ? h("div", { class: "actions" }, boites.slice(0, 6).map((id) => h("button", { class: boites.length === 1 ? "principal" : "",
    onclick: () => { ui.importation = null; ouvrirBoite(id); } }, "Ouvrir la boîte", boites.length > 1 ? texteBrut(` ${etat.boites[id].contenu}`) : null))) : null;
}

window.CryoImport = { ouvrir: ouvrirImportation, dessiner: dessinerImportation };
