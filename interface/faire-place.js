"use strict";
/* Faire de la place : les boîtes vides à retirer et les boîtes peu remplies à réunir, à cocher une fois le travail fait.
 * Le calcul vient du programme (faire_place) ; rien n'est enregistré avant « C'est fait ».
 * ui.place = { appareil, personne, souple, r (le calcul), choisis, ouvertes }. Partage les outils d'app.js, pages.js et rangement.js. */

async function ouvrirPlace(options = {}) {
  const avant = ui.place;
  try {
    const p = { appareil: "", personne: "", souple: false, ...(avant && { appareil: avant.appareil, personne: avant.personne, souple: avant.souple }), ...options };
    const r = await appel("/api/calcul", { calcul: "faire_place", parametres: { appareil: p.appareil, personne: p.personne, souple: p.souple } });
    const connus = new Set([...r.vides, ...r.regroupements].map(clePlace));
    fermerFiche();
    fermerPages();
    ui.place = { ...p, r, choisis: new Set([...(avant?.choisis || [])].filter((x) => connus.has(x))), ouvertes: avant?.ouvertes || new Set() };
    ui.appareil = null;
    dessiner();
  } catch (e) { message(e.message, true); }
}

/** Ce qui identifie une proposition : si l'arrivée change après un enregistrement, la coche tombe. */
const clePlace = (x) => (x.vers ? `${x.de}>${x.vers}` : x.boite);

function dessinerPlace() {
  const p = ui.place, { vides, regroupements, appareils } = p.r, gens = personnesActives(), tous = [...vides, ...regroupements];
  const aEliminer = lotsGarde(0, p.personne).filter((l) => l.entiere && (!p.appareil || l.b.appareil === p.appareil)).length;
  const defilement = $("vue").querySelector(":scope > .page-place") ? $("vue").scrollTop : 0;
  const cocher = (xs, oui) => { for (const x of xs) p.choisis[oui ? "add" : "delete"](clePlace(x)); dessiner(); };
  const avec = appareils.filter((a) => a.gain);
  montrerPage(enPage("page-place", "Faire de la place", "Les boîtes vides à retirer et les boîtes peu remplies à réunir, sans jamais mélanger deux propriétaires.",
    [tous.length ? h("button", { type: "button", onclick: () => imprimerPlace(tous.filter((x) => !p.choisis.size || p.choisis.has(clePlace(x)))) }, "🖨 Imprimer la feuille") : null],
    h("div", { class: "garde-filtres" },
      h("div", { class: "place-choix" },
        etat.appareils.length > 1 ? h("select", { "aria-label": "Appareil", onchange: (e) => ouvrirPlace({ appareil: e.target.value }) }, h("option", { value: "" }, "Tous les appareils"),
          etat.appareils.map((a) => h("option", { value: a.id, selected: a.id === p.appareil || null }, texteBrut(a.nom)))) : null,
        gens.length > 1 ? h("select", { "aria-label": "Propriétaire", onchange: (e) => ouvrirPlace({ personne: e.target.value }) }, h("option", { value: "" }, "Toute l'équipe"),
          gens.map((t) => h("option", { value: t.nom, selected: t.nom === p.personne || null }, texteBrut(t.nom)))) : null),
      h("label", { class: "place-souple", title: "Sinon, deux boîtes ne sont proposées que si elles ont un projet ou un nom en commun." },
        h("input", { type: "checkbox", checked: p.souple || null, onchange: (e) => ouvrirPlace({ souple: e.target.checked }) }), h("span", {}, "Proposer aussi des contenus différents"))),
    tous.length || aEliminer ? h("div", { class: "page-chiffres" }, chiffre(tous.length, "place(s) à gagner"), vides.length ? chiffre(vides.length, "boîte(s) vide(s)") : null, chiffre(regroupements.length, "boîte(s) à réunir"),
      aEliminer ? chiffre(aEliminer, "boîte(s) à éliminer", () => ouvrirGarde({ personne: p.personne })) : null) : null,
    avec.length > 1 ? cartePage("Par appareil", null, h("ul", { class: "place-appareils" }, avec.map((a) => h("li", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirPlace({ appareil: a.id }) }, texteBrut(a.nom)),
      h("span", {}, `${a.libres} place(s) libre(s)`), h("b", {}, `+ ${a.gain} place(s)`))))) : null,
    vides.length ? cartePage("Boîtes vides", toutCocher(vides, cocher), h("p", { class: "aide" }, "Plus aucun tube dedans : sortez-les, puis cochez-les ici."),
      h("ul", { class: "page-lignes garde-lots" }, vides.map((x) => h("li", {}, h("div", { class: "garde-lot" }, casePlace(x, x.nom, cocher), h("span", { class: "page-ligne-texte" }, nomPlace(x.boite, x.nom), h("small", {}, texteBrut(x.adresse)))))))) : null,
    ...appareils.map((a) => [a, regroupements.filter((x) => x.appareil === a.id)]).filter(([, l]) => l.length).map(([a, l]) => cartePage(h("span", {}, traduire("À réunir"), texteBrut(` · ${a.nom}`)), toutCocher(l, cocher),
      h("ul", { class: "page-lignes garde-lots" }, l.map((x) => ligneReunion(x, cocher))))),
    tous.length ? null : etatPage("✓", "bon", "Rien à réunir", p.souple ? "Aucune boîte peu remplie ne peut rejoindre une autre boîte du même propriétaire." : "Aucune boîte peu remplie n'a d'équivalent. Cochez « Proposer aussi des contenus différents » pour chercher plus large."),
    barrePlace(tous)));
  $("vue").scrollTop = defilement;
}

const nomPlace = (id, nom) => h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirBoite(id) }, texteBrut(nom)));
const casePlace = (x, nom, cocher) => h("label", { class: "liste-coche" }, h("input", { type: "checkbox", checked: ui.place.choisis.has(clePlace(x)) || null, "aria-label": texteBrut(nom), onchange: (e) => cocher([x], e.target.checked) }));

function toutCocher(liste, cocher) {
  const plein = liste.every((x) => ui.place.choisis.has(clePlace(x)));
  return h("button", { type: "button", class: "lien", onclick: () => cocher(liste, !plein) }, plein ? "Tout décocher" : "Tout cocher");
}

/** Pourquoi ces deux boîtes vont ensemble. */
const raisonsPlace = ({ raisons }) => [raisons.nom ? traduire("Même nom") : null, ...(raisons.projets || []), raisons.type ? termeFourni(raisons.type) : null].filter(Boolean);

function ligneReunion(x, cocher) {
  const p = ui.place, cle = clePlace(x), ouverte = p.ouvertes.has(cle);
  return h("li", { class: ouverte ? "ouverte" : null },
    h("div", { class: "garde-lot place-lot" }, casePlace(x, x.nom, cocher),
      h("span", { class: "page-ligne-texte" }, nomPlace(x.de, x.nom), h("small", {}, texteBrut(x.adresse), " · ", `${x.tubes.length} tube(s)`)),
      h("i", { class: "place-fleche", "aria-hidden": "true" }, "→"),
      h("span", { class: "page-ligne-texte" }, nomPlace(x.vers, x.vers_nom), h("small", {}, texteBrut(x.vers_adresse), " · ", `${x.avant} → ${x.apres} ${traduire("sur")} ${x.capacite}`)),
      h("span", { class: "place-raisons" }, raisonsPlace(x).map((r) => h("span", { class: "reglages-badge" }, texteBrut(r))), x.risque ? h("span", { class: "puce-risque", title: "Risque biologique" }, "☣") : null),
      h("button", { type: "button", class: "reglages-plus garde-deplier", "aria-expanded": String(ouverte), title: ouverte ? "Masquer les tubes" : "Voir les tubes", "aria-label": ouverte ? "Masquer les tubes" : "Voir les tubes",
        onclick: () => { p.ouvertes[ouverte ? "delete" : "add"](cle); dessiner(); } }, h("i", { "aria-hidden": "true" }))),
    ouverte ? h("div", { class: "place-detail" }, tableReunion(x), grilleArrivee(x)) : null);
}

const tableReunion = (x) => h("table", { class: "place-table" }, h("thead", {}, h("tr", {}, ["", "Tube", "De", "Vers"].map((t) => h("th", {}, t)))),
  h("tbody", {}, x.tubes.map((t, i) => h("tr", {}, h("td", {}, String(i + 1)), h("td", {}, texteBrut(t.nom)), h("td", {}, texteBrut(t.de || "·")), h("td", {}, h("b", {}, texteBrut(t.vers)))))));

/** La boîte d'arrivée vue de dessus : ce qui y est déjà, et où poser chaque tube (son numéro dans la liste). */
function grilleArrivee(x) {
  const places = etat.boites[x.vers]?.positions || [];
  if (!places.length) return null;
  const rang = new Map(x.tubes.map((t, i) => [t.vers, i + 1]));
  const pris = new Set(Object.values(etat.tubes).filter((t) => t.boite === x.vers && ["present", "sorti"].includes(t.statut)).map((t) => t.position));
  const colonnes = Math.max(...places.map((q) => q.colonne || 1)), ligne = (q) => q.ligne || 1;
  const cases = [...places].sort((a, b) => ligne(a) - ligne(b) || a.colonne - b.colonne);
  const lettres = cases.every((q) => /^[A-Z]+\d+$/.test(q.texte));
  return h("figure", { class: "place-grille" }, h("div", { class: "place-cases", style: `grid-template-columns:${lettres ? "1.2em " : ""}repeat(${colonnes}, 1fr)` },
    lettres ? [h("small", {}), ...cases.slice(0, colonnes).map((q) => h("small", {}, texteBrut(q.texte.replace(/^[A-Z]+/, ""))))] : null,
    cases.map((q) => [lettres && q.colonne === 1 ? h("small", {}, texteBrut(q.texte.replace(/\d+$/, ""))) : null,
      h("i", { class: rang.has(q.texte) ? "arrive" : pris.has(q.texte) ? "pris" : null, title: texteBrut(q.texte) }, rang.has(q.texte) ? String(rang.get(q.texte)) : "")])),
  h("figcaption", {}, texteBrut(x.vers_nom)));
}

function barrePlace(tous) {
  const p = ui.place, faits = tous.filter((x) => p.choisis.has(clePlace(x)));
  if (!faits.length) return null;
  const vides = faits.filter((x) => !x.vers), reunis = faits.filter((x) => x.vers);
  const enregistrer = async () => {
    const tubes = reunis.reduce((n, x) => n + x.tubes.length, 0);
    const lignes = [reunis.length ? `${tubes} tube(s) changent de boîte ; ils gardent leurs tags et forment un groupe au nom de leur ancienne boîte.` : null,
      `${faits.length} boîte(s) vidée(s) à la corbeille : leur place se libère.`, "À faire une fois les tubes vraiment déplacés. Un seul geste, qui s'annule d'un clic."].filter(Boolean);
    if (!(await confirmer("Enregistrer ce rangement ?", lignes, "C'est fait"))) return;
    const r = await agir("regrouper_boites", { regroupements: reunis.map((x) => ({ de: x.de, vers: x.vers, tubes: x.tubes.map((t) => ({ tube: t.tube, vers: t.vers })) })), vides: vides.map((x) => x.boite) });
    if (!r?.applique) return;
    p.choisis.clear();
    await ouvrirPlace();
    message(`${faits.length} place(s) libérée(s)`, false, ["Annuler ce geste", async () => { await agir("annuler"); await ouvrirPlace(); }]);
  };
  return h("div", { class: "liste-selection", role: "toolbar", "aria-label": "Sélection" }, h("strong", { "aria-live": "polite" }, `${faits.length} place(s) libérée(s)`),
    h("button", { type: "button", onclick: () => imprimerPlace(faits) }, "🖨 Imprimer la feuille"),
    h("button", { type: "button", class: "principal", onclick: enregistrer }, "✓ C'est fait : enregistrer…"),
    h("button", { type: "button", class: "reglages-plus", title: "Annuler la sélection", "aria-label": "Annuler la sélection", onclick: () => { p.choisis.clear(); dessiner(); } }, "✕"));
}

/** La feuille à emporter : pour chaque boîte à vider, la liste de ses tubes et le plan de la boîte d'arrivée. */
function imprimerPlace(liste) {
  const vides = liste.filter((x) => !x.vers), reunis = liste.filter((x) => x.vers);
  imprimer("Faire de la place",
    vides.length ? [h("h3", {}, "Boîtes vides à sortir"), listePapier(vides.map((x) => ["☐", x.adresse, x.nom]), ["", "Emplacement", "Contenu"])] : null,
    reunis.map((x) => h("section", { class: "place-papier" }, h("h3", {}, "☐ ", texteBrut(`${x.adresse} « ${x.nom} »  →  ${x.vers_adresse} « ${x.vers_nom} »`)),
      h("div", { class: "place-detail" }, tableReunion(x), grilleArrivee(x)))));
}
