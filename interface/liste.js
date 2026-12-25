"use strict";
/* Liste des boîtes et des tubes : un tableau que l'on trie, où l'on coche pour agir sur plusieurs lignes à la fois.
 * Sert à la vue Liste, aux réponses de la recherche, aux filtres et aux alertes de l'accueil.
 * Partage les outils d'app.js et de pages.js.
 */

const PAR_PAGE = 150;
const vueListe = { onglet: "tout", tri: { boites: ["adresse", 1], tubes: ["adresse", 1] }, choisis: new Set(), montres: PAR_PAGE, cle: "" };

const comparateurListe = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const presentsDe = (() => {
  let source = null, comptes = null;
  return (b) => {
    if (source !== etat.tubes) {
      source = etat.tubes;
      comptes = new Map();
      for (const t of Object.values(etat.tubes)) if (["present", "sorti"].includes(t.statut)) comptes.set(t.boite, (comptes.get(t.boite) || 0) + 1);
    }
    return comptes.get(b.id) || 0;
  };
})();
const placesDe = (b) => (b.positions?.length || b.capacite || 0);

/** Le nom, avec ce qui a été cherché en surbrillance. */
function surligner(texte, cherche) {
  const source = String(texte ?? ""), mots = String(cherche || "").split(/\s+/).map((m) => m.replace(/[*@"]/g, "")).filter((m) => m.length > 1);
  if (!mots.length) return texteBrut(source);
  const plat = (s) => [...s].map((c) => c.normalize("NFD")[0].toLowerCase()).join("");
  const lettres = [...source], cible = plat(source), marques = new Array(lettres.length).fill(false);
  for (const m of mots.map(plat)) for (let i = cible.indexOf(m); i >= 0; i = cible.indexOf(m, i + m.length)) marques.fill(true, i, i + m.length);
  const morceaux = [];
  for (let i = 0; i < lettres.length;) {
    let j = i;
    while (j < lettres.length && marques[j] === marques[i]) j++;
    const bout = texteBrut(lettres.slice(i, j).join(""));
    morceaux.push(marques[i] ? h("mark", {}, bout) : bout);
    i = j;
  }
  return morceaux;
}

const signes = (x) => [x.precieuse || x.precieux ? h("span", { class: "liste-signe", title: "Précieux" }, "★") : null,
  x.risque ? h("span", { class: "liste-signe", title: texteBrut(x.risque) }, iconeInterface("⚠")) : null,
  x.empruntee ? h("span", { class: "liste-signe", title: texteBrut(x.emprunteur) }, iconeInterface("🤝")) : null,
  (x.remarques || x.notes) ? h("span", { class: "liste-signe", title: texteBrut(x.remarques || x.notes) }, iconeInterface("📝")) : null];
const STATUTS_LISTE = { sorti: "Sorti", epuise: "Épuisé", jete: "Jeté", perdu: "Perdu", corbeille: "À la corbeille" };

/** Colonnes : [clé, titre, valeur à trier, cellule, classe]. */
const COLONNES_LISTE = {
  boites: [
    ["nom", "Boîte", (b) => b.contenu, (b, q) => [h("i", { class: "liste-pastille", style: `background:${b.couleur || "var(--boite)"}` }), h("span", { class: "liste-nom" }, surligner(b.contenu, q)), signes(b)]],
    ["adresse", "Emplacement", (b) => b.adresse, (b) => texteBrut(b.adresse), "adresse"],
    ["remplissage", "Remplissage", (b) => presentsDe(b) / (placesDe(b) || 1), (b) => {
      const n = presentsDe(b), places = placesDe(b);
      return places ? h("span", { class: "liste-remplissage" }, jauge(Math.round(100 * n / places)), h("small", {}, texteBrut(`${n} / ${places}`))) : h("small", {}, texteBrut(b.remplissage || "—"));
    }],
    ["tags", "Tags", (b) => b.tags.join(", "), (b) => h("span", { class: "page-tags" }, b.tags.map((t) => puce(t)))],
  ],
  tubes: [
    ["nom", "Tube", (t) => t.nom, (t, q) => [h("i", { class: "liste-pastille ronde", style: `background:${etat.bouchons[t.bouchon] || "var(--boite)"}` }), h("span", { class: "liste-nom" }, surligner(t.nom, q)), petitsTrouves(t), signes(t),
      STATUTS_LISTE[t.statut] ? h("small", { class: "reglages-badge" }, STATUTS_LISTE[t.statut]) : null, t.alerte_peremption === "perime" ? h("small", { class: "reglages-badge alerte" }, "Périmé") : null,
      t.genealogie ? h("small", { class: "reglages-badge" }, "↳ descendant") : null]],
    ["type", "Type", (t) => t.type || "", (t) => terme(t.type || "")],
    ["boite", "Boîte", (t) => etat.boites[t.boite]?.contenu || "", (t, q) => surligner(etat.boites[t.boite]?.contenu || "", q)],
    ["adresse", "Emplacement", (t) => t.adresse, (t) => texteBrut(t.adresse), "adresse"],
    ["congele", "Congelé le", (t) => t.congele || "", (t) => texteBrut(t.congele ? window.formaterDateLocale(t.congele) : ""), "secondaire"],
    ["quantite", "Quantité", (t) => t.quantite || "", (t) => texteBrut(t.quantite || ""), "secondaire"],
    ["tags", "Tags", (t) => t.tags.join(", "), (t) => h("span", { class: "page-tags" }, t.tags.map((x) => puce(x)))],
  ],
};

function trierListe(genre, lignes, cherche) {
  if (cherche && !vueListe.trie) {
    // Sans tri choisi, ce qui porte le nom cherché passe avant ce qui n'y touche que par sa fiche.
    const plat = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), q = plat(cherche.replace(/[*@"]/g, "").trim());
    const rang = new Map(lignes.map((x) => { const nom = plat(x.contenu || x.nom); return [x, nom === q ? 0 : nom.startsWith(q) ? 1 : nom.includes(q) ? 2 : 3]; }));
    return [...lignes].sort((x, y) => rang.get(x) - rang.get(y) || comparateurListe.compare(x.adresse, y.adresse));
  }
  const [cle, sens] = vueListe.tri[genre], valeur = COLONNES_LISTE[genre].find(([c]) => c === cle)[2];
  return lignes.map((x) => [valeur(x), x]).sort(([a, x], [b, y]) =>
    // Une case vide va toujours à la fin, quel que soit le sens.
    (a === "" ? 1 : 0) - (b === "" ? 1 : 0) || sens * (typeof a === "number" ? a - b : comparateurListe.compare(a, b)) || comparateurListe.compare(x.adresse, y.adresse)).map(([, x]) => x);
}

function tableauListe(genre, lignes, montrees, cherche) {
  // Une colonne que personne n'a remplie ne prend pas de place.
  const colonnes = COLONNES_LISTE[genre].filter(([cle, , valeur]) => ["nom", "adresse", "remplissage"].includes(cle) || lignes.some((x) => valeur(x)));
  const [tri, sens] = cherche && !vueListe.trie ? [null, 1] : vueListe.tri[genre];
  const ouvrir = (x) => (genre === "boites" ? ouvrirBoite(x.id) : ouvrirBoite(x.boite, x.id));
  const cocher = (ids, oui) => { for (const id of ids) vueListe.choisis[oui ? "add" : "delete"](id); dessiner(); };
  const tous = lignes.length > 0 && lignes.every((x) => vueListe.choisis.has(x.id));
  const coche = (attributs) => h("label", { class: "liste-coche" }, h("input", { type: "checkbox", ...attributs }));
  const tete = h("tr", {}, h("th", {}, coche({ checked: tous || null, "aria-label": "Tout sélectionner", onchange: (e) => cocher(lignes.map((x) => x.id), e.target.checked) })),
    colonnes.map(([cle, titre, , , classe]) => h("th", { class: classe === "secondaire" ? classe : null, "aria-sort": tri === cle ? (sens > 0 ? "ascending" : "descending") : null },
      h("button", { type: "button", onclick: () => { vueListe.tri[genre] = [cle, tri === cle ? -sens : 1]; vueListe.trie = true; dessiner(); } }, titre, tri === cle ? (sens > 0 ? " ↑" : " ↓") : ""))), h("th", {}));
  return h("div", { class: "bloc liste-cadre" }, h("table", { class: `liste-tableau ${genre}` }, h("thead", {}, tete), h("tbody", {},
    montrees.map((x) => h("tr", { class: (vueListe.choisis.has(x.id) ? "choisie" : "") + ((genre === "boites" ? ui.boite === x.id && !ui.tube : ui.tube === x.id) ? " ouverte" : ""),
      onclick: (e) => { if (!e.target.closest("button, input, label, a")) ouvrir(x); } },
    h("td", {}, coche({ checked: vueListe.choisis.has(x.id) || null, "aria-label": texteBrut(x.contenu || x.nom), onchange: (e) => cocher([x.id], e.target.checked) })),
    colonnes.map(([cle, , , cellule, classe]) => h("td", { class: classe || null }, cle === "nom" ? h("button", { type: "button", class: "liste-ouvrir", onclick: () => ouvrir(x) }, cellule(x, cherche)) : cellule(x, cherche))),
    h("td", { class: "liste-gestes" }, genre === "boites" || etat.boites[x.boite] ? h("button", { type: "button", class: "reglages-plus", title: "Montrer sa position dans la 3D", "aria-label": "Montrer sa position dans la 3D",
      onclick: () => (genre === "boites" ? revelerEn3D(x.id) : revelerEn3D(x.boite, x.id)) }, iconeInterface("📍")) : null))))));
}

// --- Gestes sur les lignes cochées --------------------------------------------------------------------

/** Les tubes concernés : ceux qui sont cochés, et ceux des boîtes cochées. */
function tubesChoisis(boites, tubes) {
  const dans = new Set(boites);
  return [...new Set([...tubes, ...Object.values(etat.tubes).filter((t) => dans.has(t.boite) && t.statut !== "corbeille").map((t) => t.id)])];
}

function dialogueTagsLot(objets) {
  dialogueReglage("Tags de la sélection", "Appliquer", (v) => agir("modifier_lot", { objets, ajouter_tags: separerListe(v.ajouter), retirer_tags: separerListe(v.retirer) }),
    champBloc("À ajouter", selecteurPuces("ajouter", "", optionsTags(), { placeholder: "Choisir ou créer un tag…" })),
    champBloc("À retirer", selecteurPuces("retirer", "", optionsTags(), { placeholder: "Choisir un tag…" })));
}

function dialogueValeursLot(objets) {
  const garder = ["", "Ne pas changer"];
  dialogueReglage("Modifier les tubes choisis", "Appliquer", (v) => {
    const valeurs = Object.fromEntries(Object.entries(v).filter(([, x]) => x !== ""));
    if (!Object.keys(valeurs).length) return message("Indiquez au moins un changement.", true);
    return agir("modifier_lot", { objets, valeurs });
  }, h("p", { class: "aide" }, "Un champ laissé vide ne change pas."),
  h("div", { class: "colonnes" },
    champ("État", selection("statut", [garder, ["present", "Présent"], ["sorti", "Sorti"], ["epuise", "Épuisé"], ["jete", "Jeté"], ["perdu", "Perdu"]], "")),
    champ("Type d'échantillon", h("select", { name: "type" }, h("option", { value: "" }, garder[1]), etat.types.map((t) => h("option", { value: t }, terme(t)))))),
  h("div", { class: "colonnes" },
    champ("Bouchon", h("select", { name: "bouchon" }, h("option", { value: "" }, garder[1]), etat.bouchons_proposes.map((b) => h("option", { value: b }, terme(b))))),
    champCongele()),
  h("div", { class: "colonnes" }, champ("Quantité restante", h("input", { name: "quantite", placeholder: "50 µL" })), champ("À garder jusqu'au", h("input", { type: "date", name: "garder_jusqu_au" }))));
}

function barreSelection(boites, tubes) {
  const b = boites.filter((x) => vueListe.choisis.has(x.id)).map((x) => x.id), t = tubes.filter((x) => vueListe.choisis.has(x.id)).map((x) => x.id);
  if (!b.length && !t.length) return null;
  const objets = [...b, ...t], uneBoite = !b.length && new Set(t.map((id) => etat.tubes[id].boite)).size === 1 ? etat.tubes[t[0]].boite : null;
  const vider = () => { vueListe.choisis.clear(); dessiner(); };
  const compte = [b.length ? `${b.length} boîte(s)` : "", t.length ? `${t.length} tube(s)` : ""].filter(Boolean).map((x) => traduire(x)).join(" · ");
  const jeter = async () => {
    if (!(await confirmerCorbeille("Mettre la sélection à la corbeille ?", [texteBrut(compte), "Vous pourrez tout restaurer depuis la corbeille."], "Mettre à la corbeille"))) return;
    if ((await agir("modifier_lot", { objets, corbeille: true }))?.applique) vider();
  };
  return h("div", { class: "liste-selection", role: "toolbar", "aria-label": "Sélection" },
    h("strong", { "aria-live": "polite" }, texteBrut(compte)),
    h("button", { type: "button", onclick: () => dialogueTagsLot(objets) }, "🏷 Tags…"),
    personnesActives().length ? h("button", { type: "button", onclick: () => dialogueDonner(objets) }, "👤 Donner à…") : null,
    b.length ? null : h("button", { type: "button", onclick: () => dialogueValeursLot(t) }, "✎ Modifier…"),
    uneBoite ? h("button", { type: "button", onclick: () => CryoEtiquettes.ouvrir({ boite: uneBoite, tubes: t }) }, "🎫 Étiquettes") : null,
    h("button", { type: "button", onclick: () => dialoguePret(objets, objets.length === 1 ? (etat.boites[objets[0]]?.contenu || etat.tubes[objets[0]]?.nom) : "") }, "🤝 Prêter…"),
    h("button", { type: "button", "aria-haspopup": "menu", onclick: (e) => {
      const portee = { tubes: tubesChoisis(b, t).join(",") };
      menuFlottant("Exporter la sélection", [["📊 Classeur Excel (tubes et plans)", () => exporter("xlsx", portee)], ["📑 Tableau CSV", () => exporter("csv", portee)],
        ["🖨 Imprimer la liste", () => imprimerListe(traduire("Sélection"), b.map((id) => etat.boites[id]), t.map((id) => etat.tubes[id]))]], e.currentTarget);
    } }, "📤 Exporter ▾"),
    h("button", { type: "button", class: "danger", onclick: jeter }, "🗑 Corbeille"),
    h("button", { type: "button", class: "reglages-plus", title: "Annuler la sélection", "aria-label": "Annuler la sélection", onclick: vider }, "✕"));
}

// --- La page --------------------------------------------------------------------------------------------

/** options : { cle, aide, portee (export), objets (objets posés), cherche, retour } */
function dessinerTableauListe(titre, boites, tubes, options = {}) {
  const objets = options.objets || [];
  if (vueListe.cle !== options.cle) Object.assign(vueListe, { cle: options.cle, onglet: "tout", montres: PAR_PAGE, choisis: new Set(), trie: false });
  const dispo = [["boites", boites.length], ["tubes", tubes.length], ["objets", objets.length]].filter(([, n]) => n);
  const onglet = dispo.length === 1 ? dispo[0][0] : dispo.some(([o]) => o === vueListe.onglet) ? vueListe.onglet : "tout";
  const changer = (o) => { Object.assign(vueListe, { onglet: o, montres: PAR_PAGE }); dessiner(); $("vue").scrollTop = 0; };
  const section = (genre, nom, lignes) => {
    if (!lignes.length || (onglet !== "tout" && onglet !== genre)) return null;
    const triees = trierListe(genre, lignes, options.cherche), limite = onglet === "tout" ? (genre === "boites" ? 8 : 60) : vueListe.montres;
    const reste = triees.length - limite;
    return h("section", { class: "liste-section" }, onglet === "tout" ? h("h3", { class: "reglages-intertitre" }, `${lignes.length} ${traduire(nom)}`) : null,
      tableauListe(genre, triees, triees.slice(0, limite), options.cherche),
      reste > 0 ? h("div", { class: "page-suite" }, h("button", { type: "button", onclick: () => { if (onglet === "tout") changer(genre); else { vueListe.montres += PAR_PAGE; dessiner(); } } },
        onglet === "tout" ? texteBrut(`${traduire("Tout voir")} (${enNombre(lignes.length)})`) : "Afficher la suite"), h("small", {}, texteBrut(`${enNombre(limite)} / ${enNombre(lignes.length)}`))) : null);
  };
  const portee = options.portee;
  const page = enPage("liste-page", titre, options.aide || null,
    [options.retour ? h("button", { type: "button", onclick: options.retour }, "← Retour") : null,
      portee || tubes.length || boites.length ? h("button", { type: "button", "aria-haspopup": "menu", onclick: (e) => {
        const p = portee || { tubes: tubesChoisis(boites.map((b) => b.id), tubes.map((t) => t.id)).join(",") };
        menuFlottant("Exporter cette liste", [["📊 Classeur Excel (tubes et plans)", () => exporter("xlsx", p)], ["📑 Tableau CSV", () => exporter("csv", p)],
          ["🖨 Imprimer la liste", () => imprimerListe(typeof titre === "string" ? traduire(titre) : titre.valeur, boites, tubes)],
          portee ? ["▦ Ouvrir dans le tableur", () => ouvrirTableur(portee)] : null], e.currentTarget);
      } }, "📤 Exporter ▾") : null, options.actions],
    options.avant,
    dispo.length > 1 ? pastilles("Afficher", [["tout", "Tout"], ...dispo.map(([o, n]) => [o, { boites: "Boîtes", tubes: "Tubes", objets: "Objets posés" }[o], n])], onglet, changer) : null,
    section("boites", "boîte(s)", boites), section("tubes", options.titreTubes || "tube(s)", tubes),
    objets.length && ["tout", "objets"].includes(onglet) ? h("section", { class: "liste-section" }, onglet === "tout" ? h("h3", { class: "reglages-intertitre" }, `${objets.length} ${traduire("objet(s) posé(s)")}`) : null,
      h("div", { class: "bloc page-carte" }, h("ul", { class: "page-lignes" }, objets.map((o) => h("li", {}, h("span", { class: "page-picto", "aria-hidden": "true" }, iconeInterface("🧪")),
        h("span", { class: "page-ligne-texte" }, h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => { aller(o.appareil); ouvrirObjetPose(o.id); } }, surligner(o.nom, options.cherche))),
          h("small", { class: "adresse" }, texteBrut(o.adresse)))))))) : null,
    !dispo.length ? vide(options.vide || "Aucune boîte ni aucun tube ici.", options.siVide) : null,
    barreSelection(boites, tubes));
  const memeListe = $("vue").querySelector(":scope > .liste-page")?.dataset.cle === options.cle, defilement = memeListe ? $("vue").scrollTop : 0;
  page.dataset.cle = options.cle;
  montrerPage(page);
  $("vue").scrollTop = defilement;
}

/** Vue « Liste » : les boîtes d'un appareil, d'une salle ou de tout l'inventaire. */
function dessinerListeVue(appareil) {
  const boites = Object.values(etat.boites).filter((b) => (appareil ? b.appareil === appareil.id
    : !ui.salle || etat.appareils.some((a) => a.id === b.appareil && a.piece === ui.salle)));
  dessinerTableauListe(appareil ? texteBrut(appareil.nom) : "Boîtes", boites, [], { cle: `liste:${appareil?.id || ui.salle || ""}`,
    actions: [h("button", { type: "button", class: "principal", title: "Vous montrez ensuite la place, sur le plan", onclick: () => rangerNouvelleBoite({ appareil: appareil?.id }) }, "＋ Boîte")],
    portee: appareil ? { appareil: appareil.id } : ui.salle ? null : {}, vide: "Aucune boîte ici pour l'instant." });
}

/** Une liste précise, ouverte depuis l'accueil : ce qui est périmé, les boîtes sans propriétaire… */
function montrerSelection(titre, { boites = [], tubes = [] }, retour = null) {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { appareil: null, selection: { titre, boites, tubes, retour } });
  dessiner();
  $("vue").scrollTop = 0;
}

function dessinerSelection() {
  const s = ui.selection, vivants = (ids, table) => ids.map((id) => table[id]).filter((x) => x && x.statut !== "corbeille");
  dessinerTableauListe(s.titre, vivants(s.boites, etat.boites), vivants(s.tubes, etat.tubes), { cle: `selection:${s.titre}`, retour: s.retour || (() => aller(null)) });
}

/** « › ALQ-01.07 » : le petit tube du Falcon qui porte le nom cherché. */
function petitsTrouves(t) {
  const petits = ui.recherche?.tubes.find((x) => x.id === t.id)?.microtubes;
  return petits?.length ? h("b", { class: "petit-trouve" }, texteBrut(` › ${petits.slice(0, 3).map((m) => m.nom).join(", ")}${petits.length > 3 ? "…" : ""}`)) : null;
}

/** Rien trouvé : les demandes voisines qui, elles, trouvent quelque chose (autre langue, un mot de moins, tubes utilisés, corbeille). */
function pistesRecherche() {
  const r = ui.recherche, zone = h("div", { class: "pistes" });
  if (!r) return null;
  const relancer = (demande) => { $("recherche").value = demande; chercher(demande); };
  const nombre = (p) => [["boîte(s)", p.boites], ["tube(s)", p.tubes]].filter(([, n]) => n).map(([nom, n]) => accorder(`${n} ${traduire(nom)}`)).join(", ");
  const piste = (texte, detail, geste) => h("button", { type: "button", onclick: geste }, h("span", {}, texte), h("small", {}, texteBrut(detail)));
  const montrer = () => {
    const mots = r.demande.toLowerCase().split(/\s+/).filter(Boolean);
    const jetes = (etat.corbeille || []).filter((c) => mots.every((m) => `${c.nom} ${c.origine}`.toLowerCase().includes(m))).length;
    const boutons = [
      ...r.pistes.map((p) => (p.raison === "anciens"
        ? piste("Parmi les tubes utilisés, jetés ou perdus", nombre(p), () => { ui.filtres.inclureAnciens = true; chercher(r.demande); })
        : piste(texteBrut(`« ${p.demande} »`), nombre(p), () => relancer(p.demande)))),
      jetes ? piste("Dans la corbeille", enNombre(jetes), () => { $("recherche").value = ""; ui.recherche = null; $("corbeille").click(); }) : null,
    ].filter(Boolean);
    zone.replaceChildren(...(boutons.length ? [h("p", {}, "Essayez plutôt :"), ...boutons] : []));
  };
  if (r.pistes) montrer();
  else appel("/api/calcul", { calcul: "pistes_recherche", parametres: { q: r.demande, mode: ui.modeTags, inclure_anciens: Boolean(ui.filtres.inclureAnciens) } })
    .then((x) => { r.pistes = x.pistes; if (ui.recherche === r && zone.isConnected) montrer(); }).catch(() => {});
  return zone;
}

/** Réponses de la recherche et des filtres. */
function dessinerResultats() {
  const texte = $("recherche").value.trim(), f = ui.filtres;
  const boitesSource = ui.recherche ? ui.recherche.boites.map((b) => etat.boites[b.id]).filter(Boolean) : Object.values(etat.boites);
  const tubesSource = ui.recherche ? ui.recherche.tubes.map((t) => etat.tubes[t.id] && { ...etat.tubes[t.id], genealogie: t.genealogie }).filter(Boolean) : Object.values(etat.tubes);
  const tubes = tubesSource.filter((t) => filtreTube(t, etat.boites[t.boite]));
  const boitesAvecTubes = new Set(tubes.map((t) => t.boite));
  const filtreTubeActif = Boolean(f.type || f.souche || f.resistance || f.lignee || f.statut || f.lien || f.inclureAnciens || f.date);
  const boites = boitesSource.filter((b) => filtreCommunBoite(b) && correspond(b)
    && (!ui.risquesSeulement || b.risque || boitesAvecTubes.has(b.id))
    && (!filtreTubeActif || boitesAvecTubes.has(b.id))
    && (!f.precieux || b.precieuse || boitesAvecTubes.has(b.id)));
  const titre = texte ? texteBrut(`« ${texte} »`) : ui.risquesSeulement ? "Échantillons à risque biologique"
    : ui.tags.size === 1 && !ui.tagsExclus.size ? texteBrut([...ui.tags][0]) : "Boîtes et tubes filtrés";
  const filtres = nombreFiltresActifs();
  dessinerTableauListe(titre, boites, tubes, { cle: `resultats:${texte}:${filtresEnCours().map((x) => x.libelle).join("|")}`, cherche: texte,
    portee: texte && !filtres ? { q: texte } : !texte && filtres === 1 && ui.tags.size === 1 ? { tag: [...ui.tags][0] } : null,
    objets: !filtreTubeActif && !f.precieux ? ui.recherche?.objets_poses || [] : [],
    vide: texte ? "Rien ne correspond. Essayez un mot plus court, ou une partie du nom suivie de *." : "Rien ne correspond à ces filtres.",
    siVide: filtres ? h("button", { type: "button", onclick: effacerFiltres }, "Effacer les filtres")
      : texte && !boites.length && !tubes.length ? pistesRecherche() : null });
}
