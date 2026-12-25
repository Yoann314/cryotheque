"use strict";
/* Personnes : à qui appartient quoi. Une page pour l'équipe, une page par personne, et de quoi
 * confier des boîtes à quelqu'un d'autre (départ, partage d'un projet, boîtes sans propriétaire).
 * Une personne est un tag de la catégorie « Personne ». Partage les outils d'app.js, pages.js, liste.js et reglages.js.
 */

const personnesActives = () => etat.tags.filter((t) => estPersonne(t.categorie));
const personneDe = (nom) => personnesActives().find((t) => t.nom === nom);

function ouvrirPersonnes() {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { personnes: true, appareil: null });
  dessiner();
}

function ouvrirPersonne(nom) {
  fermerFiche();
  fermerPages();
  Object.assign(ui, { personne: nom, appareil: null });
  dessiner();
}

/** Ce que porte une personne : ses boîtes, et ses tubes rangés dans les boîtes des autres. */
function biensDe(nom) {
  const porte = (x) => x.tags.includes(nom) || x.tags_herites.includes(nom);
  const boites = Object.values(etat.boites).filter(porte), siennes = new Set(boites.map((b) => b.id));
  const tubes = Object.values(etat.tubes).filter((t) => porte(t) && !["corbeille", "jete", "epuise"].includes(t.statut));
  return { boites, tubes, ailleurs: tubes.filter((t) => !siennes.has(t.boite)), sortis: tubes.filter((t) => t.statut === "sorti"),
    perimes: tubes.filter((t) => t.alerte_peremption === "perime") };
}

const pastillePersonne = (nom, couleur) => h("span", { class: "personne-pastille", "aria-hidden": "true", style: `--teinte:${couleur || "var(--accent)"}` },
  texteBrut(nom.split(/\s+/).map((m) => [...m][0]).slice(0, 2).join("").toUpperCase()));

function dessinerPersonnes() {
  const gens = personnesActives().map((t) => ({ ...t, ...biensDe(t.nom) }))
    .sort((a, b) => b.boites.length - a.boites.length || comparateurListe.compare(a.nom, b.nom));
  const noms = new Set(gens.map((g) => g.nom)), total = Object.keys(etat.boites).length;
  const orphelines = Object.values(etat.boites).filter((b) => ![...b.tags, ...b.tags_herites].some((t) => noms.has(t)));
  const plus = Math.max(1, ...gens.map((g) => g.boites.length));
  montrerPage(enPage("page-personnes", "Personnes", "À qui appartient chaque boîte, et comment la confier à quelqu'un d'autre.",
    [h("button", { type: "button", class: "principal", onclick: nouvellePersonne }, "＋ Ajouter une personne")],
    gens.length ? h("section", { class: "bloc page-carte" }, h("ul", { class: "page-lignes personnes" }, gens.map((g) => h("li", {},
      pastillePersonne(g.nom, g.couleur),
      h("span", { class: "page-ligne-texte" }, h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirPersonne(g.nom) }, texteBrut(g.nom))),
        h("small", {}, `${g.boites.length} boîte(s), ${g.tubes.length} tube(s)`, g.sortis.length ? ` · ${g.sortis.length} ${traduire("sorti(s)")}` : "")),
      h("span", { class: "reglages-jauge" }, h("i", { style: `width:${100 * g.boites.length / plus}%;background:${g.couleur || "var(--accent)"}` })),
      plusDActions(g.nom, () => actionsPersonne(g.nom)))))) : vide("Aucune personne pour l'instant. Ajoutez les membres de l'équipe, puis donnez-leur leurs boîtes."),
    total && orphelines.length ? h("section", { class: "bloc page-carte page-orphelines" }, h("div", {}, h("strong", {}, `${orphelines.length} boîte(s) sans propriétaire`),
      h("p", { class: "aide" }, "Cochez-les dans la liste, puis choisissez « Donner à… ».")),
      h("button", { type: "button", onclick: () => montrerSelection("Boîtes sans propriétaire", { boites: orphelines.map((b) => b.id) }) }, "Voir ces boîtes")) : null));
}

const nouvellePersonne = () => dialogueReglage("Ajouter une personne", "Ajouter", (v) => agir("ajouter_tag", { nom: v.nom, categorie: categoriePersonne() }),
  champ("Nom", h("input", { name: "nom", required: true, maxlength: 60, autocomplete: "off" })));

/** Le nom de la catégorie dans cet inventaire : « Personne » ou « Person ». */
const categoriePersonne = () => personnesActives()[0]?.categorie || (etat.configuration?.categories || []).map((c) => c.nom).find(estPersonne) || (etat.configuration?.langue === "en" ? "Person" : "Personne");

const actionsPersonne = (nom) => [
  ["📂 Voir ses boîtes", () => ouvrirPersonne(nom)],
  "-",
  ["👥 Tout donner à quelqu'un d'autre…", () => dialogueDepart(nom)],
  ["🏷 Modifier son tag", () => ouvrirConfiguration("tags")],
];

function dessinerPersonne() {
  const nom = ui.personne, tag = personneDe(nom);
  if (!tag) { ui.personne = null; return ouvrirPersonnes(); }
  const { boites, tubes, ailleurs, sortis, perimes } = biensDe(nom), prets = etat.emprunts.filter((e) => e.actif && e.emprunteur === nom);
  const aEliminer = tubes.filter((t) => ["present", "sorti"].includes(t.statut) && gardePassee(t));
  const revue = ui.revueAnnuelle?.proprietaire === nom ? ui.revueAnnuelle : null;
  dessinerTableauListe(texteBrut(nom), boites, ailleurs, {
    cle: `personne:${nom}`, portee: { tag: nom }, retour: ouvrirPersonnes,
    vide: "Aucune boîte ni aucun tube à son nom.",
    actions: [h("button", { type: "button", "aria-haspopup": "menu", onclick: (e) => menuRevue(nom, e.currentTarget) }, "📋 Revue annuelle ▾"),
      h("button", { type: "button", onclick: () => dialogueDepart(nom) }, "👥 Tout donner…")],
    avant: [h("div", { class: "page-chiffres" }, chiffre(boites.length, "boîte(s)"), chiffre(tubes.length, "tube(s)"),
      sortis.length ? chiffre(sortis.length, "tube(s) sorti(s)", () => montrerSelection("Tubes sortis", { tubes: sortis.map((t) => t.id) })) : null,
      prets.length ? chiffre(prets.length, "emprunt(s) en cours", ouvrirEmprunts) : null,
      perimes.length ? chiffre(perimes.length, "tube(s) périmé(s)", () => montrerSelection("Tubes périmés", { tubes: perimes.map((t) => t.id) }), { classe: "alerte" }) : null,
      aEliminer.length ? chiffre(aEliminer.length, "tube(s) à éliminer", () => ouvrirGarde({ personne: nom }), { classe: "alerte" }) : null),
    revue ? panneauRevue(revue) : null],
    titreTubes: "tube(s) dans les boîtes des autres",
  });
}

/** Départ : tout ce que porte une personne passe à une autre, et son tag est archivé. */
function dialogueDepart(nom) {
  const autres = personnesActives().filter((t) => t.nom !== nom), { boites, tubes } = biensDe(nom);
  if (!autres.length) return message("Ajoutez d'abord la personne qui reprendra ces boîtes.", true);
  dialogueReglage(texteBrut(`${traduire("Tout donner à quelqu'un d'autre")} — ${nom}`), "Tout donner", async (v) => {
    if (!v.nouveau) return message("Choisissez une personne.", true);
    const r = await agir("reattribuer_proprietaire", { ancien: nom, nouveau: v.nouveau });
    if (r?.applique) ouvrirPersonne(v.nouveau);
    return r;
  }, h("p", {}, `${boites.length} boîte(s), ${tubes.length} tube(s)`),
  champ("À qui ?", h("select", { name: "nouveau", required: true }, h("option", { value: "" }, "— Choisir —"), autres.map((t) => h("option", { value: t.nom }, texteBrut(t.nom))))),
  h("p", { class: "aide" }, "Pour quelqu'un qui quitte l'équipe : ses appareils, racks, boîtes et tubes changent de nom, et le sien est archivé. Cela peut s'annuler."));
}

/** Donne les objets cochés à une personne : elle remplace le propriétaire actuel. */
function dialogueDonner(objets) {
  const gens = personnesActives(), noms = new Set(gens.map((t) => t.nom)), fiche = (id) => etat.boites[id] || etat.tubes[id];
  if (!gens.length) return ouvrirPersonnes();
  const herites = objets.filter((id) => fiche(id).tags_herites.some((t) => noms.has(t))).length;
  dialogueReglage("Donner la sélection à quelqu'un", "Donner", (v) => (v.nouveau ? agir("modifier_lot", { objets, ajouter_tags: [v.nouveau],
    retirer_tags: [...new Set(objets.flatMap((id) => fiche(id).tags))].filter((t) => noms.has(t) && t !== v.nouveau) }) : message("Choisissez une personne.", true)),
  champ("À qui ?", h("select", { name: "nouveau", required: true }, h("option", { value: "" }, "— Choisir —"), gens.map((t) => h("option", { value: t.nom }, texteBrut(t.nom))))),
  herites ? h("p", { class: "aide" }, `${herites} objet(s) portent aussi le nom donné à leur rack ou à leur boîte : celui-là ne change pas.`) : null);
}

// --- Revue annuelle : une liste Excel où la personne écrit Garder, Jeter ou Transférer -----------------

function menuRevue(nom, ancre) {
  menuFlottant("Une liste Excel où écrire Garder, Jeter ou Transférer", [
    ["📥 Télécharger la liste à remplir", () => exporter("revue", { tag: nom })],
    ["📤 Charger la liste remplie…", () => {
      const f = h("input", { type: "file", accept: ".xlsx,.xlsm", onchange: () => chargerRevueAnnuelle(f.files[0], nom) });
      f.click();
    }]], ancre);
}

function panneauRevue(revue) {
  const a = revue.apercu, titres = { garder: "Garder", jeter: "Jeter" };
  return h("section", { class: "bloc page-carte revue-prete" }, h("h3", {}, "Revue prête à appliquer"),
    h("p", {}, `${a.garder} à garder, ${a.jeter} à jeter, ${a.transferer} à transférer.`),
    a.decisions.length ? h("details", {}, h("summary", {}, "Afficher les décisions"), h("ul", { class: "liste" }, a.decisions.map((x) => h("li", {},
      texteBrut([titres[x.decision] ? traduire(titres[x.decision]) : `${traduire("Transférer à")} ${x.cible}`, x.nom, x.adresse].join(" · ")))))) : null,
    h("div", { class: "actions" }, h("button", { type: "button", class: "principal", disabled: !a.total || null, onclick: appliquerRevueAnnuelle }, "Appliquer les décisions"),
      h("button", { type: "button", onclick: () => { ui.revueAnnuelle = null; dessiner(); } }, "Annuler la revue")));
}
