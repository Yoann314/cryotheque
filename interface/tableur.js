"use strict";
// Vue tableur (§ 10.6) : un vrai tableau au plus près d'Excel. Saisie directe, Entrée / Tab,
// sélection de plage, copier / coller avec Excel, Ctrl+D, Suppr, colonnes masquables et déplaçables.
// Rien n'est écrit avant « Enregistrer » : les cellules modifiées sont surlignées.

const STATUTS_TUBE = { present: "présent", sorti: "sorti", epuise: "épuisé", jete: "jeté", perdu: "perdu" };
const COLONNES_FIXES = [
  { cle: "adresse", titre: "Adresse", lecture: true },
  { cle: "position", titre: "Position" },
  { cle: "nom", titre: "Nom" },
  { cle: "type", titre: "Type" },
  { cle: "tags", titre: "Tags" },
  { cle: "statut", titre: "Statut" },
  { cle: "congele", titre: "Congelé le" },
  { cle: "cycles", titre: "Cycles" },
  { cle: "bouchon", titre: "Bouchon" },
  { cle: "quantite", titre: "Quantité" },
  { cle: "lien_b414", titre: "Lien B414" },
  { cle: "lien_cle", titre: "Lien CLÉ / Labguru" },
  { cle: "issu_de", titre: "Issu de" },
  { cle: "notes", titre: "Notes" },
];

function ouvrirTableur(portee = {}) {
  fermerFiche();
  ui.rapportPersonne = null;
  ui.statistiques = null;
  ui.revueAnnuelle = null;
  ui.config = null;
  ui.rangement = null;
  const masquees = new Set(JSON.parse(localStorage.getItem("cryotheque-tableur-masquees") || "[]"));
  ui.tableur = { portee, modifs: new Map(), sel: { r0: 0, c0: 1, r1: 0, c1: 1 }, edition: null, masquees, ordre: null };
  dessiner();
}

function tubesTableur() {
  const p = ui.tableur.portee;
  let tubes = Object.values(etat.tubes).filter((t) => t.statut !== "corbeille");
  if (p.boite) tubes = tubes.filter((t) => t.boite === p.boite);
  if (p.appareil) tubes = tubes.filter((t) => etat.boites[t.boite]?.appareil === p.appareil);
  if (p.tag) tubes = tubes.filter((t) => t.tags.includes(p.tag) || t.tags_herites.includes(p.tag));
  if (p.q && ui.recherche) {
    const ids = new Set(ui.recherche.tubes.map((t) => t.id));
    const boites = new Set(ui.recherche.boites.map((b) => b.id));
    tubes = tubes.filter((t) => ids.has(t.id) || boites.has(t.boite));
  }
  if (p.tubes) tubes = tubes.filter((t) => p.tubes.includes(t.id));
  const rang = (t) => etat.boites[t.boite]?.positions.findIndex((x) => x.texte === t.position) ?? 0;
  return tubes.sort((a, b) => a.adresse.localeCompare(b.adresse, "fr", { numeric: true }) || rang(a) - rang(b));
}

function colonnesTableur(tubes) {
  const champs = new Map();
  for (const t of tubes) {
    const type = etat.configuration?.types.find((ty) => ty.nom === t.type);
    for (const c of type?.champs || []) if (c.visible || t.champs[c.cle]) champs.set(c.cle, c.libelle);
    for (const k of Object.keys(t.champs)) if (!champs.has(k) && k !== "personnel_microtubes") champs.set(k, k);
  }
  let cols = [...COLONNES_FIXES, ...[...champs].map(([cle, titre]) => ({ cle: `champ:${cle}`, titre }))];
  const T = ui.tableur;
  if (T.ordre) cols.sort((a, b) => (T.ordre.indexOf(a.cle) + 1 || 999) - (T.ordre.indexOf(b.cle) + 1 || 999));
  return cols.filter((c) => !T.masquees.has(c.cle));
}

function valeurOrigine(t, cle) {
  if (cle.startsWith("champ:")) return t.champs[cle.slice(6)] ?? "";
  if (cle === "tags") return t.tags.join(", ");
  if (cle === "statut") return STATUTS_TUBE[t.statut] || t.statut;
  return t[cle] ?? "";
}

function valeur(t, cle) {
  const m = ui.tableur.modifs.get(t.id);
  return m && cle in m ? m[cle] : String(valeurOrigine(t, cle));
}

function estNombre(t, cle) {
  if (cle === "quantite") return true;
  if (!cle.startsWith("champ:")) return false;
  const type = etat.configuration?.types.find((x) => x.nom === t.type);
  return type?.champs.find((c) => c.cle === cle.slice(6))?.genre === "nombre";
}

function estDate(t, cle) {
  if (cle === "congele") return true;
  if (!cle.startsWith("champ:")) return false;
  const type = etat.configuration?.types.find((x) => x.nom === t.type);
  return type?.champs.find((c) => c.cle === cle.slice(6))?.genre === "date";
}

function valeurAffichee(t, cle) {
  const v = valeur(t, cle);
  if (estDate(t, cle) && /^\d{4}-\d{2}-\d{2}$/.test(v)) return window.formaterDateLocale(v);
  return estNombre(t, cle) ? window.formaterQuantiteLocale(v) : versLangue(t, cle, v);
}

/** Valeurs fournies avec l'application (statuts, types, choix d'une liste) : écrites en français dans Excel, montrées traduites. */
function valeursFournies(t, cle) {
  if (cle === "statut") return Object.values(STATUTS_TUBE);
  if (cle === "type") return etat.types;
  if (cle === "couleur") return (etat.configuration?.palettes || []).flatMap((p) => p.couleurs.map((c) => c.nom));
  if (!cle.startsWith("champ:")) return [];
  const type = etat.configuration?.types.find((x) => x.nom === t.type);
  return type?.champs.find((c) => c.cle === cle.slice(6))?.choix || [];
}
const traduireValeur = (cle, v) => cle === "statut" ? traduire(v) : termeFourni(v);
const versLangue = (t, cle, v) => valeursFournies(t, cle).includes(v) ? traduireValeur(cle, v) : v;
const versExcel = (t, cle, v) => valeursFournies(t, cle).find((x) => x === v || traduireValeur(cle, x) === v) ?? v;

function ecrire(t, col, v) {
  if (col.lecture) return;
  if (estDate(t, col.cle)) {
    v = window.normaliserDateLocale(v);
    if (v === window.normaliserDateLocale(String(valeurOrigine(t, col.cle)))) v = undefined;
  } else if (estNombre(t, col.cle)) {
    v = window.normaliserQuantiteLocale(v);
    if (window.normaliserQuantiteLocale(String(valeurOrigine(t, col.cle))) === v) v = undefined;
  }
  if (typeof v === "string") v = versExcel(t, col.cle, v);
  const T = ui.tableur;
  const m = T.modifs.get(t.id) || {};
  if (v === undefined || String(valeurOrigine(t, col.cle)) === v) delete m[col.cle];
  else m[col.cle] = v;
  if (Object.keys(m).length) T.modifs.set(t.id, m);
  else T.modifs.delete(t.id);
}

function titreTableur() {
  const p = ui.tableur.portee;
  if (p.boite) return `Tableur — boîte ${etat.boites[p.boite]?.contenu}`;
  if (p.appareil) return `Tableur — ${etat.appareils.find((a) => a.id === p.appareil)?.nom}`;
  if (p.tag) return `Tableur — tag ${p.tag}`;
  if (p.q) return `Tableur — recherche « ${p.q} »`;
  return "Tableur — tout l'inventaire";
}

function dessinerTableur() {
  const T = ui.tableur;
  const tubes = tubesTableur();
  const cols = colonnesTableur(tubes);
  T.tubes = tubes;
  T.cols = cols;
  const n = [...T.modifs.values()].reduce((s, m) => s + Object.keys(m).length, 0);
  $("vue").className = "";
  const toutes = [...COLONNES_FIXES, ...colonnesTableur(tubes).filter((c) => c.cle.startsWith("champ:"))];
  const table = h("table", { class: "tableur", tabindex: 0, id: "tableur", onkeydown: clavierTableur,
                             oncopy: copierTableur, onpaste: collerTableur },
    h("thead", {}, h("tr", {}, h("th", { class: "num" }, "#"), cols.map((c, j) => h("th", {
      draggable: "true", title: "Glisser pour déplacer la colonne",
      ondragstart: (e) => e.dataTransfer.setData("text/plain", c.cle),
      ondragover: (e) => e.preventDefault(),
      ondrop: (e) => { e.preventDefault(); deplacerColonne(e.dataTransfer.getData("text/plain"), c.cle); },
      onclick: () => { T.sel = { r0: 0, c0: j, r1: tubes.length - 1, c1: j }; peindreSelection(); } },
      c.cle.startsWith("champ:") ? texteBrut(c.titre) : c.titre)))),
    h("tbody", {}, tubes.map((t, i) => h("tr", {}, h("th", { class: "num" }, i + 1), cols.map((c, j) => {
      const m = T.modifs.get(t.id);
      return h("td", { "data-r": i, "data-c": j, class: (c.lecture ? "lecture" : "") + (m && c.cle in m ? " modifiee" : ""),
        onmousedown: (e) => { if (e.detail > 1) return; choisirCellule(i, j, e.shiftKey); T.glisse = true; },
        onmouseover: () => { if (T.glisse) { T.sel.r1 = i; T.sel.c1 = j; peindreSelection(); } },
        ondblclick: () => editer(i, j) }, texteBrut(valeurAffichee(t, c.cle)));
    })))));
  document.onmouseup = () => { if (ui.tableur) ui.tableur.glisse = false; };
  $("vue").replaceChildren(h("div", { class: "bloc tableur-bloc" },
    h("div", { class: "ligne entete-tableur" },
      h("h2", {}, titreTableur()), h("span", { class: "aide" }, `${tubes.length} tube(s)`),
      h("span", { style: "flex:1" }),
      h("details", { class: "menu-colonnes" }, h("summary", {}, "Colonnes"),
        h("div", {}, toutes.map((c) => h("label", { class: "coche" }, h("input", { type: "checkbox",
          checked: !T.masquees.has(c.cle) || null, onchange: (e) => {
            e.target.checked ? T.masquees.delete(c.cle) : T.masquees.add(c.cle);
            try { localStorage.setItem("cryotheque-tableur-masquees", JSON.stringify([...T.masquees])); } catch { /* sans importance */ }
            dessinerTableur();
          } }), c.cle.startsWith("champ:") ? texteBrut(c.titre) : c.titre)))),
      h("button", { onclick: () => exporter("xlsx", T.portee) }, "Excel"),
      h("button", { disabled: !n || null, onclick: () => { T.modifs.clear(); dessinerTableur(); } }, "Annuler les changements"),
      h("button", { class: "principal", disabled: !n || null, onclick: enregistrerTableur },
        n ? `Enregistrer ${n} modification(s)` : "Rien à enregistrer")),
    h("p", { class: "aide" }, "Taper pour écrire · Entrée / Tab : valider · Maj+flèches : étendre · ⌘/Ctrl+C, V (avec Excel), D (recopier vers le bas), A · Suppr : effacer · Échap : annuler."),
    h("div", { class: "defilement" }, table),
    h("datalist", { id: "liste-tags" }, etat.tags.map((t) => h("option", { value: t.nom }))),
    h("datalist", { id: "liste-types" }, etat.types.map((t) => h("option", { value: termeFourni(t) }))),
    h("datalist", { id: "liste-statuts" }, Object.values(STATUTS_TUBE).map((t) => h("option", { value: traduire(t) })))));
  peindreSelection();
  table.focus({ preventScroll: true });
}

function deplacerColonne(de, vers) {
  const T = ui.tableur;
  const ordre = T.ordre || colonnesTableur(T.tubes).map((c) => c.cle);
  const i = ordre.indexOf(de);
  if (i < 0 || de === vers) return;
  ordre.splice(i, 1);
  ordre.splice(ordre.indexOf(vers), 0, de);
  T.ordre = ordre;
  dessinerTableur();
}

function choisirCellule(r, c, etendre = false) {
  const T = ui.tableur;
  finirEdition(true);
  r = Math.max(0, Math.min(T.tubes.length - 1, r));
  c = Math.max(0, Math.min(T.cols.length - 1, c));
  if (etendre) { T.sel.r1 = r; T.sel.c1 = c; } else T.sel = { r0: r, c0: c, r1: r, c1: c };
  peindreSelection();
}

function bornes() {
  const s = ui.tableur.sel;
  return [Math.min(s.r0, s.r1), Math.max(s.r0, s.r1), Math.min(s.c0, s.c1), Math.max(s.c0, s.c1)];
}

function peindreSelection() {
  const [ra, rb, ca, cb] = bornes();
  const s = ui.tableur.sel;
  for (const td of document.querySelectorAll("#tableur td")) {
    const r = +td.dataset.r, c = +td.dataset.c;
    td.classList.toggle("choisie", r >= ra && r <= rb && c >= ca && c <= cb);
    td.classList.toggle("active", r === s.r1 && c === s.c1);
  }
  document.querySelector(`#tableur td[data-r="${s.r1}"][data-c="${s.c1}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

function cellule(r, c) {
  return document.querySelector(`#tableur td[data-r="${r}"][data-c="${c}"]`);
}

function editer(r, c, initial = null) {
  const T = ui.tableur;
  const col = T.cols[c];
  if (!col || col.lecture) return message("Cette colonne se lit seulement.", true);
  choisirCellule(r, c);
  const td = cellule(r, c);
  const t = T.tubes[r];
  const date = estDate(t, col.cle);
  const champ = h("input", { type: date ? "date" : "text",
    value: date ? valeur(t, col.cle) : initial ?? valeurAffichee(t, col.cle), class: "saisie-cellule",
    list: col.cle === "tags" ? "liste-tags" : col.cle === "type" ? "liste-types" : col.cle === "statut" ? "liste-statuts" : null });
  T.edition = { r, c, champ };
  td.replaceChildren(champ);
  champ.focus();
  if (initial === null) champ.select();
}

function finirEdition(garder) {
  const T = ui.tableur;
  const e = T?.edition;
  if (!e) return;
  T.edition = null;
  const t = T.tubes[e.r];
  if (garder) ecrire(t, T.cols[e.c], e.champ.value.trim());
  const td = cellule(e.r, e.c);
  if (td) {
    td.textContent = valeurAffichee(t, T.cols[e.c].cle);
    td.classList.toggle("modifiee", T.modifs.get(t.id)?.[T.cols[e.c].cle] !== undefined);
  }
  document.getElementById("tableur")?.focus({ preventScroll: true });
}

function clavierTableur(e) {
  const T = ui.tableur;
  const s = T.sel;
  const cmd = e.metaKey || e.ctrlKey;
  if (T.edition) {
    if (e.key === "Enter") { e.preventDefault(); finirEdition(true); choisirCellule(s.r1 + (e.shiftKey ? -1 : 1), s.c1); }
    else if (e.key === "Tab") { e.preventDefault(); finirEdition(true); choisirCellule(s.r1, s.c1 + (e.shiftKey ? -1 : 1)); }
    else if (e.key === "Escape") { e.preventDefault(); finirEdition(false); }
    return;
  }
  const fleches = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
  if (fleches[e.key]) {
    e.preventDefault();
    const [dr, dc] = fleches[e.key];
    return choisirCellule(s.r1 + dr, s.c1 + dc, e.shiftKey);
  }
  if (e.key === "Tab") { e.preventDefault(); return choisirCellule(s.r1, s.c1 + (e.shiftKey ? -1 : 1)); }
  if (e.key === "Enter" || e.key === "F2") { e.preventDefault(); return editer(s.r1, s.c1); }
  if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); return remplirSelection(() => ""); }
  if (cmd && e.key.toLowerCase() === "a") {
    e.preventDefault();
    T.sel = { r0: 0, c0: 0, r1: T.tubes.length - 1, c1: T.cols.length - 1 };
    return peindreSelection();
  }
  if (cmd && e.key.toLowerCase() === "d") {
    e.preventDefault();
    const [ra] = bornes();
    return remplirSelection((_r, c) => valeur(T.tubes[ra], T.cols[c].cle));
  }
  if (cmd && e.key.toLowerCase() === "s") { e.preventDefault(); return enregistrerTableur(); }
  if (e.key.length === 1 && !cmd && !e.altKey) { e.preventDefault(); editer(s.r1, s.c1, e.key); }
}

function remplirSelection(f) {
  const T = ui.tableur;
  const [ra, rb, ca, cb] = bornes();
  for (let r = ra; r <= rb; r++) for (let c = ca; c <= cb; c++) ecrire(T.tubes[r], T.cols[c], f(r, c));
  dessinerTableur();
}

function copierTableur(e) {
  if (ui.tableur.edition) return;
  e.preventDefault();
  const T = ui.tableur;
  const [ra, rb, ca, cb] = bornes();
  const lignes = [];
  for (let r = ra; r <= rb; r++) {
    const l = [];
    for (let c = ca; c <= cb; c++) l.push(valeurAffichee(T.tubes[r], T.cols[c].cle).replace(/[\t\n]/g, " "));
    lignes.push(l.join("\t"));
  }
  e.clipboardData.setData("text/plain", lignes.join("\n"));
  message(`${(rb - ra + 1) * (cb - ca + 1)} cellule(s) copiée(s).`);
}

function collerTableur(e) {
  if (ui.tableur.edition) return;
  e.preventDefault();
  const T = ui.tableur;
  const texte = e.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n$/, "");
  const lignes = texte.split("\n").map((l) => l.split("\t"));
  const [ra, rb, ca, cb] = bornes();
  // Une seule valeur collée sur une plage : elle remplit toute la plage (comme Excel).
  if (lignes.length === 1 && lignes[0].length === 1) return remplirSelection(() => lignes[0][0].trim());
  let ignorees = 0;
  lignes.forEach((l, i) => l.forEach((v, j) => {
    const t = T.tubes[ra + i], col = T.cols[ca + j];
    if (!t || !col) { ignorees++; return; }
    ecrire(t, col, v.trim());
  }));
  T.sel = { r0: ra, c0: ca, r1: Math.min(T.tubes.length - 1, ra + lignes.length - 1),
            c1: Math.min(T.cols.length - 1, ca + Math.max(...lignes.map((l) => l.length)) - 1) };
  dessinerTableur();
  if (ignorees) message(`${ignorees} cellule(s) hors du tableau ignorée(s). Pour ajouter des tubes : ouvrez la boîte, onglet « Ajout en série ».`, true);
}

async function enregistrerTableur() {
  const T = ui.tableur;
  finirEdition(true);
  if (!T.modifs.size) return;
  const statuts = Object.fromEntries(Object.entries(STATUTS_TUBE).map(([k, v]) => [v, k]));
  const modifications = [...T.modifs].map(([tube, m]) => {
    const d = { tube };
    for (const [cle, v] of Object.entries(m)) {
      if (cle.startsWith("champ:")) (d.champs ||= {})[cle.slice(6)] = v;
      else if (cle === "statut") d.statut = statuts[v.toLowerCase()] || v.toLowerCase();
      else d[cle] = v;
    }
    return d;
  });
  const r = await agir("modifier_tubes", { modifications });
  if (r?.applique && ui.tableur === T) { T.modifs.clear(); dessinerTableur(); }
}
