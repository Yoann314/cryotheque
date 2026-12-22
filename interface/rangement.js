"use strict";
// Rangement avancé (J6) : ranger plusieurs tubes, série, suggestions, plan de placement,
// impression (couvercle, porte, liste) et exports Excel / CSV.

/** replaceChildren qui ignore les absents et aplatit les listes (comme h()). */
const remplir = (el, ...x) => el.replaceChildren(...x.flat(Infinity).filter((e) => e !== null && e !== undefined && e !== false));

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

/** Plan de boîte au format couvercle (environ 13 cm de large). nouveaux : Map position → n°. */
function papierBoite(b, nouveaux = new Map(), noms = new Map()) {
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const parPosition = new Map(tubes.map((t) => [t.position, t]));
  const colonnes = b.genre === "grille" ? b.colonnes : 5;
  const cote = Math.min(1.6, 13 / colonnes);
  const lettres = b.genre === "grille" ? [...new Set(b.positions.map((p) => p.texte.replace(/\d+$/, "")))] : [];
  return h("section", { class: "papier-boite" },
    h("h2", {}, `${b.contenu}`), h("div", { class: "adresse" }, `${b.adresse} · ${b.id}`),
    h("div", { class: "couvercle" + (b.genre === "grille" ? " reperee" : ""), style: `--n:${colonnes};--cote:${cote}cm` },
      b.genre === "grille" ? [h("span"), Array.from({ length: colonnes }, (_, i) => h("span", { class: "repere" }, i + 1))] : null,
      b.positions.map((p, i) => {
        const t = parPosition.get(p.texte);
        const n = nouveaux.get(p.texte);
        const nom = n ? noms.get(p.texte) : t?.nom;
        const couleur = t && teinteBouchon(t.bouchon);
        return [
          b.genre === "grille" && i % colonnes === 0 ? h("span", { class: "repere" }, lettres[i / colonnes]) : null,
          h("div", { class: "alveole" + (n ? " nouvelle" : t ? " pleine" : ""), style: couleur ? `border-color:${couleur}` : null },
            h("small", {}, texteBrut(p.texte)), n ? h("b", {}, n) : null, h("span", {}, texteBrut(nom || ""))),
        ];
      })));
}

function listePapier(lignes, entetes) {
  return h("table", { class: "liste-papier" }, h("tr", {}, entetes.map((e) => h("th", {}, e))),
    lignes.map((l) => h("tr", {}, l.map((c) => h("td", {}, texteBrut(c ?? ""))))));
}

function imprimerListe(titre, boites, tubes) {
  imprimer(titre,
    boites.length ? listePapier(boites.map((b) => [b.adresse, b.contenu, b.tags.join(", ")]), ["Adresse", "Boîte", "Tags"]) : null,
    tubes.length ? listePapier(tubes.map((t) => [t.adresse, t.nom, t.type, t.tags.join(", ")]), ["Adresse", "Tube", "Type", "Tags"]) : null);
}

// --- Exports ----------------------------------------------------------------------

async function exporter(format, portee = {}) {
  const q = new URLSearchParams({ format, ...Object.fromEntries(Object.entries(portee).filter(([, v]) => v)),
    unite: window.CryoTemperature?.unite() || "C" });
  try {
    const r = await fetch(`/api/export?${q}`, { headers: { "X-Cryotheque": jeton } });
    if (!r.ok) throw new Error((await r.json()).message);
    const nom = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || `export.${format}`;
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
    const nom = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || "Plans (consultation).pdf";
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
    h("strong", {}, `${liste.length} ${traduire("mouvement(s) demandé(s) dans")} Détails.xlsx › Mouvements :`),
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

/** Boutons Imprimer / Excel / CSV / Tableur pour une portée. */
function barreExport(portee, imprimerFn) {
  return h("div", { class: "barre-export" },
    imprimerFn ? h("button", { onclick: imprimerFn, title: "Imprimer sans l'interface" }, "🖨 Imprimer") : null,
    h("button", { onclick: () => exporter("xlsx", portee), title: "Liste des tubes + un plan par boîte" }, "Excel"),
    h("button", { onclick: () => exporter("csv", portee) }, "CSV"),
    Object.keys(portee || {}).length === 0
      ? h("button", { onclick: () => exporter("archive"), title: "Copie complète des trois classeurs Cryothèque" }, "Archive Cryothèque") : null,
    h("button", { onclick: () => ouvrirTableur(portee), title: "Modifier comme dans Excel" }, "Tableur"));
}

// --- Ranger plusieurs tubes -----------------------------------------------------------

function ouvrirRangement(boite = null, position = null) {
  fermerFiche();
  ui.rapportPersonne = null;
  ui.statistiques = null;
  ui.revueAnnuelle = null;
  ui.config = null;
  ui.tableur = null;
  ui.rangement = {
    mode: "liste", texte: "", boite, position, nouvelle_ligne: false,
    communs: { type: "", tags: "", congele: "", champs: {} },
    serie: { modele: "", premier: 1, nombre: 10, chiffres: 0 },
    plan: null, suggestions: [], fait: null,
  };
  dessiner();
  actualiserPlan();
  window.scrollTo(0, 0);
}

function texteSerie(s) {
  if (!s.modele.trim() || !(s.nombre > 0)) return "";
  const modele = s.modele.includes("{n}") ? s.modele : `${s.modele}{n}`;
  return Array.from({ length: Math.min(s.nombre, 500) },
    (_, i) => modele.replace("{n}", String(Number(s.premier) + i).padStart(Number(s.chiffres) || 0, "0"))).join("\n");
}

function parametresRangement() {
  const r = ui.rangement;
  return { texte: r.mode === "serie" ? texteSerie(r.serie) : r.texte, boite: r.boite, position: r.position,
           nouvelle_ligne: r.nouvelle_ligne, communs: r.communs };
}

function actualiserPlan() {
  clearTimeout(actualiserPlan.minuteur);
  actualiserPlan.minuteur = setTimeout(async () => {
    const r = ui.rangement;
    if (!r) return;
    const p = parametresRangement();
    try {
      // Les suggestions viennent du plan lui-même (tags et types des lignes collées compris).
      const plan = p.texte.trim() ? await appel("/api/calcul", { calcul: "plan_placement", parametres: p }) : null;
      r.plan = plan;
      r.suggestions = plan ? plan.suggestions : (await appel("/api/calcul", { calcul: "suggestions",
        parametres: { nombre: 1, tags: r.communs.tags, type: r.communs.type } })).suggestions;
      r.erreur = null;
    } catch (e) {
      r.plan = null;
      r.erreur = e.message;
    }
    if (ui.rangement === r) dessinerPlanRangement();
  }, 250);
}

function changerRangement(modif) {
  Object.assign(ui.rangement, modif);
  ui.rangement.fait = null;
  actualiserPlan();
}

async function chargerFichier(fichier) {
  if (!fichier) return;
  if (fichier.size > 5_000_000) return message("Fichier trop gros (5 Mo au plus).", true);
  const octets = new Uint8Array(await fichier.arrayBuffer());
  let binaire = "";
  for (let i = 0; i < octets.length; i += 0x8000) binaire += String.fromCharCode(...octets.subarray(i, i + 0x8000));
  try {
    const r = await appel("/api/calcul", { calcul: "lire_fichier", parametres: { nom: fichier.name, contenu: btoa(binaire) } });
    ui.rangement.mode = "liste";
    changerRangement({ texte: r.lignes.map((l) => l.join("\t")).join("\n") });
    dessiner();
  } catch (e) {
    message(e.message, true);
  }
}

function dessinerRangement() {
  const r = ui.rangement;
  $("vue").className = "";
  const type = etat.configuration?.types.find((t) => t.nom === r.communs.type);
  const boites = Object.values(etat.boites).filter((b) => b.positions.length)
    .sort((x, y) => x.adresse.localeCompare(y.adresse, "fr", { numeric: true }));
  const onglet = (mode, libelle) => h("button", { role: "tab", "aria-selected": String(r.mode === mode),
    onclick: () => { changerRangement({ mode }); dessiner(); } }, libelle);
  const saisie = r.mode === "liste"
    ? [champ("Coller ici les cellules copiées dans Excel (avec ou sans ligne d'en-tête), ou un nom par ligne. « ×3 » : 3 aliquots.",
        h("textarea", { rows: 10, class: "collage", placeholder: "Nom\tType\tTags\nLEC2-S1 ×3\tSérum\tAlice\nLEC2-S2\tSérum\tAlice",
                        oninput: (e) => changerRangement({ texte: e.target.value }) }, r.texte)),
       h("div", { class: "ligne" },
         h("label", { class: "bouton-fichier" }, "Charger un fichier .xlsx ou .csv…",
           h("input", { type: "file", accept: ".xlsx,.xlsm,.csv,.txt", onchange: (e) => chargerFichier(e.target.files[0]) })),
         r.texte ? h("button", { onclick: () => { changerRangement({ texte: "" }); dessiner(); } }, "Vider") : null)]
    : [h("div", { class: "colonnes" },
        champ("Modèle de nom ({n} = numéro)", h("input", { value: r.serie.modele, placeholder: "LEC2-S{n}",
          oninput: (e) => changerRangement({ serie: { ...r.serie, modele: e.target.value } }) })),
        champ("Premier numéro", h("input", { type: "number", value: r.serie.premier,
          oninput: (e) => changerRangement({ serie: { ...r.serie, premier: Number(e.target.value) || 0 } }) })),
        champ("Nombre de tubes", h("input", { type: "number", min: 1, max: 500, value: r.serie.nombre,
          oninput: (e) => changerRangement({ serie: { ...r.serie, nombre: Number(e.target.value) || 0 } }) })),
        champ("Chiffres (015 → 3)", h("input", { type: "number", min: 0, max: 6, value: r.serie.chiffres,
          oninput: (e) => changerRangement({ serie: { ...r.serie, chiffres: Number(e.target.value) || 0 } }) }))),
       h("p", { class: "aide" }, texteSerie(r.serie).split("\n").slice(0, 4).join(", ") + (r.serie.nombre > 4 ? "…" : ""))];

  $("vue").replaceChildren(h("div", { class: "rangement" },
    h("div", { class: "bloc" },
      h("h2", {}, "Ranger des tubes"),
      h("div", { class: "onglets", role: "tablist" }, onglet("liste", "Coller une liste"), onglet("serie", "Remplir une série")),
      saisie,
      h("h3", {}, "Où ?"),
      h("div", { class: "colonnes" },
        champ("Boîte", h("select", { onchange: (e) => { changerRangement({ boite: e.target.value || null, position: null }); dessiner(); } },
          h("option", { value: "" }, "Automatique (suggestions ci-dessous)"),
          boites.map((b) => h("option", { value: b.id, selected: b.id === r.boite || null },
            texteBrut(`${b.adresse} — ${b.contenu} (${b.remplissage || traduire("vide")})`))))),
        r.boite ? champ("À partir de", h("select", { onchange: (e) => changerRangement({ position: e.target.value || null }) },
          h("option", { value: "" }, "première place libre"),
          etat.boites[r.boite].positions.map((p) => h("option", { value: p.texte, selected: p.texte === r.position || null }, p.texte))))
          : null),
      h("label", { class: "coche" }, h("input", { type: "checkbox", checked: r.nouvelle_ligne || null,
        onchange: (e) => changerRangement({ nouvelle_ligne: e.target.checked }) }), " Commencer chaque groupe (aliquots, colonne Groupe) sur une nouvelle rangée"),
      r.boite ? null : h("div", { id: "suggestions" }),
      h("h3", {}, "Pour tous ces tubes"),
      h("p", { class: "aide" }, "Une colonne du collage l'emporte sur ces valeurs communes."),
      h("div", { class: "colonnes" },
        champ("Type d'échantillon", h("select", { onchange: (e) => {
          changerRangement({ communs: { ...r.communs, type: e.target.value, champs: {} } }); dessiner(); } },
          h("option", { value: "" }, "—"), etat.types.map((t) => h("option", { value: t, selected: t === r.communs.type || null }, terme(t))))),
        champ("Tags", h("input", { value: r.communs.tags, list: "liste-tags", placeholder: "Alice, LEC2",
          oninput: (e) => changerRangement({ communs: { ...r.communs, tags: e.target.value } }) })),
        champ("Congelé le", h("input", { type: "date", value: r.communs.congele,
          oninput: (e) => changerRangement({ communs: { ...r.communs, congele: e.target.value } }) }))),
      type ? h("div", { class: "colonnes", oninput: (e) => {
        const cle = e.target.name?.slice(6);
        if (cle) changerRangement({ communs: { ...r.communs, champs: { ...r.communs.champs, [cle]: e.target.value } } });
      } }, type.champs.filter((c) => c.visible).map((c) => saisieChamp(c, r.communs.champs[c.cle]))) : null,
      h("datalist", { id: "liste-tags" }, etat.tags.map((t) => h("option", { value: t.nom })))),
    h("div", { class: "bloc plan-rangement", id: "plan-rangement" })));
  dessinerPlanRangement();
}

function dessinerPlanRangement() {
  const r = ui.rangement;
  const zone = $("plan-rangement");
  if (!zone) return;
  const sugg = $("suggestions");
  if (sugg) sugg.replaceChildren(r.suggestions.length || !r.plan?.tubes.length
    ? h("div", {}, h("div", { class: "aide" }, "Boîtes proposées (cliquer pour choisir) :"),
        h("ol", { class: "suggestions" }, r.suggestions.slice(0, 5).map((s) => h("li", {},
          h("button", { onclick: () => { changerRangement({ boite: s.boite, position: null }); dessiner(); } },
            h("b", {}, `${s.adresse} — ${s.contenu}`), ` · ${s.libres} libre(s) dès ${s.position}`,
            h("div", { class: "raisons" }, texteBrut(s.raisons.map((x) => traduire(x)).join(" · "))))))))
    : h("p", { class: "aide" }, "Aucune boîte détaillée n'a de place libre : choisissez une boîte ou créez-en une."));

  const plan = r.plan;
  if (r.fait) {
    return remplir(zone, h("h2", {}, `✓ ${r.fait.tubes.length} tube(s) rangé(s)`),
      h("div", { class: "actions" },
        h("button", { class: "principal", onclick: () => imprimerPlacement(r.fait) }, "🖨 Imprimer le plan de placement"),
        h("button", { onclick: () => ouvrirRangement() }, "Ranger d'autres tubes"),
        h("button", { onclick: () => { const b = Object.keys(r.fait.boites)[0]; ui.rangement = null; aller(etat.boites[b]?.appareil); ouvrirBoite(b); } }, "Voir la boîte")),
      visuelPlacement(r.fait));
  }
  if (r.erreur) return remplir(zone, h("h2", {}, "Plan de placement"), h("p", { class: "erreur-texte" }, r.erreur));
  if (!plan) return remplir(zone, h("h2", {}, "Plan de placement"),
    h("p", { class: "aide" }, "Collez une liste ou décrivez une série : le plan s'affiche ici en direct, avant d'enregistrer."));
  const n = plan.tubes.length;
  remplir(zone, 
    h("h2", {}, `Plan de placement : ${n} tube(s)` + (plan.demandes !== n ? ` sur ${plan.demandes}` : "")),
    plan.colonnes.length > 1 ? h("p", { class: "aide" }, "Colonnes reconnues : " + plan.colonnes.map(libelleColonne).join(", ")) : null,
    plan.erreurs.length ? h("div", { class: "erreurs" }, h("b", {}, `${plan.erreurs.length} ligne(s) à corriger :`),
      h("ul", {}, plan.erreurs.slice(0, 12).map((e) => h("li", {}, `ligne ${e.ligne} : ${e.message}`)))) : null,
    h("div", { class: "actions" },
      h("button", { class: "principal", disabled: !n || plan.erreurs.length ? true : null, onclick: async () => {
        const res = await agir("placer_tubes", parametresRangement());
        if (res?.applique) { r.fait = plan; dessinerPlanRangement(); }
      } }, `Ranger les ${n} tube(s)`),
      h("button", { disabled: !n || null, onclick: () => imprimerPlacement(plan) }, "🖨 Imprimer"),
      h("button", { disabled: !n || null, onclick: () => copierPlan(plan) }, "Copier pour Excel"),
      h("button", { disabled: !n || null, onclick: () => telecharger("plan-de-placement.csv", new Blob(
        ["﻿" + lignesPlan(plan).map((l) => l.map(csvCellule).join(";")).join("\r\n")], { type: "text/csv" })) }, "CSV")),
    visuelPlacement(plan));
}

const LIBELLES = { nom: "Nom", type_echantillon: "Type", tags: "Tags", notes: "Notes", boite: "Boîte",
  position: "Position", date_congelation: "Congelé le", bouchon: "Bouchon", quantite: "Quantité", groupe: "Groupe",
  precieux: "Précieux", provenance: "Provenance", lien: "Lien", issu_de: "Issu de", nombre: "Nombre", adresse: "Adresse" };
function libelleColonne(c) {
  if (c.startsWith("champ:")) {
    const cle = c.slice(6);
    for (const t of etat.configuration?.types || []) { const x = t.champs.find((y) => y.cle === cle); if (x) return termeFourni(x.libelle); }
    return cle;
  }
  return LIBELLES[c] || c;
}

function lignesPlan(plan) {
  return [["N°", "Adresse", "Boîte", "Position", "Nom"], ...plan.tubes.map((t, i) =>
    [i + 1, t.adresse, plan.boites[t.boite].contenu, t.position, t.nom])];
}
const csvCellule = (v) => /[;"\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v);

async function copierPlan(plan) {
  try {
    await navigator.clipboard.writeText(lignesPlan(plan).map((l) => l.join("\t")).join("\n"));
    message("Plan copié : collez-le dans Excel.");
  } catch {
    message("Copie refusée par le navigateur.", true);
  }
}

function visuelPlacement(plan) {
  return Object.values(plan.boites).map((x) => {
    const b = etat.boites[x.id];
    const nouveaux = new Map(), noms = new Map();
    plan.tubes.forEach((t, i) => { if (t.boite === x.id) { nouveaux.set(t.position, i + 1); noms.set(t.position, t.nom); } });
    return papierBoite(b, nouveaux, noms);
  });
}

function imprimerPlacement(plan) {
  imprimer(`Plan de placement — ${plan.tubes.length} tube(s)`, ...visuelPlacement(plan),
    listePapier(lignesPlan(plan).slice(1).map((l) => [l[0], l[1], l[4], "☐"]), ["N°", "Adresse", "Nom", "Rangé"]));
}
