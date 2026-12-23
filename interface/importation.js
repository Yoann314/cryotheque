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
  ["lien_b414", "Lien B414"], ["lien_cle", "Lien CLÉ / Labguru"], ["issu_de", "Issu du tube"],
];
const COLONNES_GRILLE = CHAMPS_IMPORT.map(([cle]) => cle);

function ouvrirImportation() {
  Object.assign(ui, { salleAttente: false, importation: { fichier: null, base64: "", source: null,
    mapping: {}, lignes: [], debut: 0, mode: "ajouter", creer_boites: true, boite: "", appareil: "",
    fichiers: [], collage: "", apercu: null, resultat: null, enCours: false, erreur: "" }, historique: null, config: null, rangement: null,
    tableur: null, revueAnnuelle: null, recherche: null, boite: null, tube: null, emprunts: false,
    urgence: null, statistiques: null, rapportPersonne: null });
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

function dessinerGrilleImport(i) {
  const total = i.lignes.length;
  const debut = Math.min(i.debut, Math.max(0, total - 1));
  const page = i.lignes.slice(debut, debut + 100);
  return [
    h("details", {}, h("summary", {}, "Correspondance des colonnes"),
      h("div", { class: "grille-correspondance" }, CHAMPS_IMPORT.map(([cle, libelle]) => selecteurImport(cle, libelle, i)))),
    h("div", { class: "actions" },
      h("button", { onclick: () => { i.lignes.push(Object.fromEntries(CHAMPS_IMPORT.map(([cle]) => [cle, ""])));
        invaliderApercuImport(i); i.debut = Math.floor((i.lignes.length - 1) / 100) * 100; dessinerImportation(); } }, "＋ Ajouter une ligne"),
      h("button", { onclick: () => { i.lignes = []; i.debut = 0; invaliderApercuImport(i); dessinerImportation(); } }, "Vider la grille"),
      h("span", { class: "aide" }, `${total} ligne(s) · affichage ${total ? debut + 1 : 0}–${Math.min(debut + 100, total)}`)),
    h("div", { class: "tableau-debordement" }, h("table", { class: "tableau grille-import" },
      h("thead", {}, h("tr", {}, [...COLONNES_GRILLE.map((cle) => h("th", {}, CHAMPS_IMPORT.find((x) => x[0] === cle)?.[1] || cle), h("th", {}, ""))])),
      h("tbody", {}, page.map((ligne, index) => h("tr", {},
        COLONNES_GRILLE.map((cle) => h("td", {}, h("input", { value: ligne[cle] || "", "aria-label": `${CHAMPS_IMPORT.find((x) => x[0] === cle)?.[1]}, ligne ${debut + index + 1}`,
          oninput: (e) => { ligne[cle] = e.target.value; invaliderApercuImport(i); } }))),
        h("td", {}, h("button", { title: "Retirer cette ligne", onclick: () => { i.lignes.splice(debut + index, 1); invaliderApercuImport(i); dessinerImportation(); } }, "×"))))))),
    total > 100 ? h("div", { class: "actions" },
      h("button", { disabled: debut === 0, onclick: () => { i.debut = Math.max(0, debut - 100); dessinerImportation(); } }, "← Précédent"),
      h("button", { disabled: debut + 100 >= total, onclick: () => { i.debut = debut + 100; dessinerImportation(); } }, "Suivant →")) : null,
  ];
}

function rapportImport(r) {
  if (!r) return null;
  if (r.mode === "remplacer") return h("section", { class: "bloc rapport-import" },
    h("h3", {}, "Inventaire à remplacer"),
    h("p", {}, `${r.inventaire} · ${r.cree.appareils} appareil(s), ${r.cree.boites} boîte(s), ${r.cree.tubes} tube(s).`),
    h("p", {}, "L'inventaire actuel sera sauvegardé automatiquement. L'action pourra être annulée dans cette session."));
  return h("section", { class: "bloc rapport-import" },
    h("h3", {}, "Rapport d'import"),
    h("p", {}, `${r.cree.length} ligne(s) créée(s), dont ${r.boites_creees} boîte(s) et ${r.tubes_crees} tube(s) · ${r.ignores.length} ignoré(s) · ${r.erreurs.length} en erreur · ${r.a_verifier} À vérifier`),
    r.erreurs.length ? h("details", {}, h("summary", {}, "Lignes à corriger"), h("ul", {}, r.erreurs.slice(0, 100).map((x) =>
      h("li", {}, `Ligne ${x.ligne} : ${x.motif}`)))) : null,
    r.ignores.length ? h("details", {}, h("summary", {}, "Lignes ignorées"), h("ul", {}, r.ignores.slice(0, 100).map((x) =>
      h("li", {}, `Ligne ${x.ligne} : ${x.motif}`)))) : null,
    r.a_verifier ? h("p", { class: "aide" }, "Les emplacements automatiques, boîtes créées et erreurs sont consignés dans Détails.xlsx › À vérifier.") : null);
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
}

async function confirmerImport() {
  const i = ui.importation;
  if (!i?.apercu || i.enCours) return;
  const r = i.apercu.resultat || {};
  const resume = i.mode === "remplacer"
    ? [`Remplacer l'inventaire actuel par « ${r.inventaire} » ?`, `${r.cree.boites} boîte(s), ${r.cree.tubes} tube(s) et ${r.cree.appareils} appareil(s) dans l'archive.`]
    : [`${r.cree.length} élément(s) seront créés.`, `${r.ignores.length} ignoré(s), ${r.erreurs.length} erreur(s), ${r.a_verifier} ligne(s) envoyées dans À vérifier.`];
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

function dessinerImportation() {
  const i = ui.importation;
  if (!i) return;
  $("fiche").hidden = true;
  $("vue").className = "vue-importation";
  $("vue").replaceChildren(h("section", { class: "bloc" },
    h("h2", {}, "Importer des données"),
    h("p", { class: "aide" }, "Choisissez un CSV ou un classeur Excel. Les en-têtes sont proposés automatiquement et restent modifiables avant l'aperçu."),
    h("p", { class: "aide" }, "Import web : 25 Mo maximum. Les tableaux sont limités à 20 000 lignes et 100 colonnes. Pour une grande sauvegarde, utilisez restaurer-copie dans le terminal."),
    h("div", { class: "actions" },
      h("label", { class: "bouton-fichier" }, i.fichier || "Choisir CSV, Excel ou archive Cryothèque…",
        h("input", { type: "file", accept: ".csv,.xlsx,.xlsm,.zip", onchange: (e) => {
          const fichier = e.target.files[0]; e.target.value = ""; lireFichierImport(fichier);
        } })),
      h("label", { class: "bouton-fichier" }, "Choisir un dossier Cryothèque…",
        h("input", { type: "file", webkitdirectory: true, directory: true, multiple: true,
          onchange: (e) => { const fichiers = [...e.target.files]; e.target.value = ""; lireDossierImport(fichiers); } })),
      h("button", { onclick: () => aller(null) }, "Fermer")),
    i.erreur ? h("p", { class: "erreur" }, i.erreur) : null,
    i.source?.type === "archive" ? [
      h("p", {}, `Archive Cryothèque reconnue : ${i.source.nom} · ${i.source.appareils} appareil(s), ${i.source.boites} boîte(s), ${i.source.tubes} tube(s).`),
      h("p", { class: "aide" }, "Une archive complète remplace l'inventaire courant. Les classeurs actuels seront sauvegardés automatiquement."),
      h("div", { class: "actions" }, h("button", { class: "principal", onclick: previsualiserImport }, "Prévisualiser le remplacement")),
    ] : null,
    h("details", { class: "bloc collage-import" }, h("summary", {}, "Coller des cellules Excel"),
      h("textarea", { rows: 4, placeholder: "Copiez des cellules dans Excel, puis collez-les ici.", value: i.collage,
        oninput: (e) => { i.collage = e.target.value; } }),
      h("button", { onclick: lireCollageImport }, "Charger la grille collée")),
    i.source?.type === "tableau" ? [
      i.source.feuilles?.length > 1 ? h("label", { class: "champ" }, h("span", {}, "Feuille du classeur"),
        h("select", { value: i.source.feuille, onchange: (e) => changerFeuilleImport(e.target.value) },
          i.source.feuilles.map((f) => h("option", { value: f }, texteBrut(f))))) : null,
      h("label", { class: "champ" }, h("span", {}, "Boîte cible si la grille n'en indique pas"),
      h("input", { value: i.boite, placeholder: "ID, adresse ou nom", oninput: (e) => { i.boite = e.target.value; invaliderApercuImport(i); } })),
      h("label", { class: "champ" }, h("span", {}, "Appareil pour les nouvelles boîtes"), h("select", { value: i.appareil,
        onchange: (e) => { i.appareil = e.target.value; invaliderApercuImport(i); } },
        h("option", { value: "" }, "Première place libre de l'inventaire"),
        etat.appareils.map((a) => h("option", { value: a.id }, texteBrut(a.nom))))),
      h("label", { class: "champ case-a-cocher" }, h("input", { type: "checkbox", checked: i.creer_boites,
        onchange: (e) => { i.creer_boites = e.target.checked; invaliderApercuImport(i); } }), "Créer les boîtes manquantes"),
      ...dessinerGrilleImport(i),
      h("div", { class: "actions" }, h("button", { class: "principal", disabled: !i.lignes.length,
        onclick: previsualiserImport }, "Prévisualiser l'import")),
    ] : null,
    i.apercu ? h("div", { class: "apercu-import" }, rapportImport(i.apercu.resultat), h("div", { class: "actions import-confirm" },
      h("button", { class: "principal", disabled: i.enCours, onclick: confirmerImport }, i.enCours ? "Enregistrement…" : "Confirmer et enregistrer"),
      h("button", { onclick: () => { invaliderApercuImport(i); dessinerImportation(); } }, "Revenir à la grille"))) : null,
    i.resultat ? rapportImport(i.resultat) : null,
    i.resultat ? boutonsBoitesImportees(i.resultat) : null));
}

/** Après l'enregistrement : aller voir ce qui vient d'être rangé. */
function boutonsBoitesImportees(r) {
  const boites = [...new Set((Array.isArray(r.cree) ? r.cree : []).map((x) => etat.tubes[x.objet]?.boite || x.objet))].filter((id) => etat.boites[id]);
  return boites.length ? h("div", { class: "actions" }, boites.slice(0, 6).map((id) => h("button", { class: boites.length === 1 ? "principal" : "",
    onclick: () => { ui.importation = null; ouvrirBoite(id); } }, "Ouvrir la boîte", boites.length > 1 ? texteBrut(` ${etat.boites[id].contenu}`) : null))) : null;
}

window.CryoImport = { ouvrir: ouvrirImportation, dessiner: dessinerImportation };
