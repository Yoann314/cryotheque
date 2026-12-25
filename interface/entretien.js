"use strict";
/* Entretien : ce qui revient pour chaque appareil, les pannes en cours et le carnet de ce qui a été fait.
 * Les échéances (a.echeances) et le carnet (etat.entretiens) sont préparés par le programme.
 * ui.entretien = { appareil, genre, tout }. Partage les outils d'app.js, pages.js, garde.js et reglages.js. */

const GENRES_ENTRETIEN = { degivrage: ["❄", "Dégivrage"], nettoyage: ["🧽", "Nettoyage"], maintenance: ["🔧", "Visite de maintenance"],
  azote: ["💧", "Azote liquide"], temperature: ["🌡", "Relevé de température"], panne: ["⚠", "Panne ou alarme"], autre: ["📝", "Autre"] };
const A_RYTHME = ["degivrage", "nettoyage", "maintenance", "azote", "temperature"];
const MESURES_ENTRETIEN = { azote: ["Niveau d'azote", "24 cm"], temperature: ["Température lue", "−79 °C"] };
const RYTHMES_COURANTS = [["", "Pas de rythme"], ["1j", "Chaque jour"], ["1s", "Chaque semaine"], ["2s", "Toutes les 2 semaines"], ["1m", "Chaque mois"],
  ["3m", "Tous les 3 mois"], ["6m", "Tous les 6 mois"], ["1a", "Chaque année"], ["2a", "Tous les 2 ans"]];

const nomGenre = (genre) => GENRES_ENTRETIEN[genre]?.[1] || "Autre";
const iconeGenre = (genre) => h("span", { class: "entretien-icone", "aria-hidden": "true" }, iconeInterface(GENRES_ENTRETIEN[genre]?.[0] || "📝"));
const dateEntretien = (d) => (d ? window.formaterDateLocale(d, { day: "numeric", month: "short", year: "numeric" }) : "");
const froidExtreme = (a) => a.genre === "azote" || /^\s*[-−–](1[5-9]\d|2\d\d)/.test(a.temperature || "");
const entretiensDe = (id) => (etat.entretiens || []).filter((e) => e.appareil === id);
const rythmeDe = (a, genre) => (a.rythmes || {})[genre] || "";

/** Une cuve ne se dégivre pas ; un congélateur n'a pas d'azote. Un rythme déjà choisi reste toujours visible. */
const genresDe = (a) => A_RYTHME.filter((g) => rythmeDe(a, g) || (g === "azote" ? froidExtreme(a) : g === "degivrage" ? !froidExtreme(a) : true));

function rythmeParle(duree) {
  const connu = RYTHMES_COURANTS.find(([v]) => v === duree);
  if (connu) return traduire(connu[1]);
  const n = Number(duree.slice(0, -1));
  return traduire({ j: `Tous les ${n} jours`, s: `Toutes les ${n} semaines`, m: `Tous les ${n} mois`, a: `Tous les ${n} ans` }[duree.slice(-1)]);
}

/** « degivrage=1a; azote=1s », tel que le journal le garde. */
const rythmesParles = (texte) => texte.split("; ").map((x) => x.split("=")).map(([g, d]) => `${traduire(nomGenre(g))} (${rythmeParle(d).toLowerCase()})`).join(", ");

const delaiParle = (e) => (e.jours < 0 ? `En retard de ${-e.jours} jour(s)` : e.jours === 0 ? "Aujourd'hui" : e.jours === 1 ? "Demain"
  : e.jours <= 60 ? `Dans ${e.jours} jour(s)` : texteBrut(dateEntretien(e.prochain)));

/** Le plus pressé, en un mot, pour la carte et la fiche d'un appareil. */
function alerteEntretien(a) {
  if (a.panne) return h("span", { class: "reglages-badge alerte" }, "Panne en cours");
  const e = (a.echeances || []).find((x) => x.alerte);
  return e ? h("span", { class: "reglages-badge alerte" }, texteBrut(`${traduire(nomGenre(e.genre))} · ${accorder(traduire(delaiParle(e)))}`)) : null;
}

/** { pannes (ouvertes), aFaire, ensuite } : ce qui attend, tous appareils confondus ou pour un seul. */
function entretiensEnAttente(id = "") {
  const appareils = etat.appareils.filter((a) => !id || a.id === id);
  const tout = appareils.flatMap((a) => (a.echeances || []).map((e) => ({ ...e, a }))).sort((x, y) => x.jours - y.jours);
  return { pannes: (etat.entretiens || []).filter((e) => e.en_cours && !e.parti && (!id || e.appareil === id)), aFaire: tout.filter((e) => e.alerte), ensuite: tout.filter((e) => !e.alerte) };
}

function ouvrirEntretien(appareil = "") {
  fermerFiche();
  fermerPages();
  ui.entretien = { appareil, genre: "", tout: false };
  ui.appareil = null;
  dessiner();
}

// --- Noter ----------------------------------------------------------------------------------------------

/** Noter un entretien, ou corriger une ligne du carnet (entree). */
function dialogueEntretien({ appareil = "", genre = "", entree = null } = {}) {
  if (!etat.appareils.length) return message("Créez d'abord un appareil.", true);
  const depart = entree || { appareil, genre: genre || "degivrage", date: dansJours(0) };
  const seul = etat.appareils.length === 1 ? etat.appareils[0].id : "";
  const a = () => etat.appareils.find((x) => x.id === (depart.appareil || seul));
  const choisi = entree ? entree.genre : genre || (a() ? genresDe(a())[0] : "degivrage");
  const mesure = h("input", { name: "mesure", maxlength: 60, value: depart.mesure || "" }), titreMesure = h("span", {}, "Mesure"), blocMesure = champ(titreMesure, mesure);
  const prochaine = champ("Prochaine visite (facultatif)", h("input", { type: "date", name: "prochaine", min: dansJours(1) }));
  const fin = champ("Réparée le (vide : panne en cours)", h("input", { type: "date", name: "termine_le", max: dansJours(0), value: depart.termine_le || "" }));
  const remarques = h("textarea", { name: "remarques", rows: 2, maxlength: 1000 }, texteBrut(depart.remarques || ""));
  const ajuster = (g) => {
    blocMesure.hidden = !MESURES_ENTRETIEN[g] && !mesure.value;
    titreMesure.textContent = traduire(MESURES_ENTRETIEN[g]?.[0] || "Mesure");
    mesure.placeholder = MESURES_ENTRETIEN[g] ? `${traduire("ex.")} ${MESURES_ENTRETIEN[g][1]}` : "";
    prochaine.hidden = g !== "maintenance" || Boolean(entree);
    fin.hidden = g !== "panne";
    remarques.placeholder = traduire(g === "panne" ? "Ce qui s'est passé, où sont allées les boîtes, qui a été prévenu…" : "Facultatif");
  };
  const genres = h("div", { class: "entretien-genres", role: "radiogroup", "aria-label": "Entretien" }, Object.entries(GENRES_ENTRETIEN).map(([g, [icone, nom]]) =>
    h("label", {}, h("input", { type: "radio", name: "genre", value: g, checked: g === choisi || null, onchange: () => ajuster(g) }), iconeInterface(icone), h("span", {}, nom))));
  const f = dialogueReglage(entree ? "Corriger une ligne du carnet" : "Noter un entretien", entree ? "Enregistrer" : "Noter", (v) => {
    const { genre: g, date, remarques: notes, par, mesure: lue, termine_le, prochaine: suite } = v;
    if (entree) return agir("modifier_entretien", { entretien: entree.id, genre: g, date, remarques: notes, par, mesure: lue, termine_le });
    return agir("noter_entretien", { appareil: v.appareil, genre: g, date, remarques: notes, mesure: lue,
      ...(par.trim() ? { par } : {}), ...(g === "panne" ? { termine_le } : {}), ...(g === "maintenance" && suite ? { prochaine: suite } : {}) });
  },
  entree ? h("p", { class: "aide" }, texteBrut(entree.nom)) : champ("Appareil", h("select", { name: "appareil", required: true },
    depart.appareil || seul ? null : h("option", { value: "" }, "Choisir…"), etat.appareils.map((x) => h("option", { value: x.id, selected: x.id === (depart.appareil || seul) || null }, texteBrut(x.nom))))),
  genres,
  h("div", { class: "colonnes" }, champ("Date", h("input", { type: "date", name: "date", required: true, max: dansJours(0), value: depart.date || dansJours(0) })), blocMesure, fin, prochaine,
    champ("Fait par", h("input", { name: "par", list: "liste-personnes-entretien", maxlength: 80, value: entree?.par || "", placeholder: entree ? null : traduire("Vous") }))),
  champ("Remarques", remarques),
  h("datalist", { id: "liste-personnes-entretien" }, personnesActives().map((t) => h("option", { value: t.nom }))));
  ajuster(choisi);
  return f;
}

const cloreEntretien = (e) => dialogueReglage("Panne réparée", "Enregistrer", (v) => agir("modifier_entretien", { entretien: e.id, termine_le: v.termine_le, remarques: v.remarques }),
  h("p", { class: "aide" }, texteBrut(`${e.nom} · ${dateEntretien(e.date)}`)),
  champ("Réparée le", h("input", { type: "date", name: "termine_le", required: true, min: e.date, max: dansJours(0), value: dansJours(0) })),
  champ("Remarques", h("textarea", { name: "remarques", rows: 3, maxlength: 1000 }, texteBrut(e.remarques))));

async function retirerEntretien(e) {
  const r = await agir("retirer_entretien", { entretien: e.id });
  if (r?.applique) message("Ligne retirée du carnet.", false, ["Annuler ce geste", () => agir("annuler")]);
}

// --- Rythmes --------------------------------------------------------------------------------------------

function choixRythme(a, genre) {
  const valeur = rythmeDe(a, genre), connus = RYTHMES_COURANTS.some(([v]) => v === valeur) ? RYTHMES_COURANTS : [...RYTHMES_COURANTS, [valeur, rythmeParle(valeur)]];
  const regler = async (voulu) => { const r = await agir("regler_entretien", { appareil: a.id, genre, tous_les: voulu }); if (!r?.applique) liste.value = valeur; return r; };
  const liste = h("select", { "aria-label": texteBrut(`${traduire(nomGenre(genre))} · ${a.nom}`), onchange: () => {
    if (liste.value !== "autre") return regler(liste.value);
    liste.value = valeur;
    dialogueReglage("Autre rythme", "Choisir", (v) => regler(`${v.nombre}${v.unite}`), h("div", { class: "colonnes" },
      champ("Tous les", h("input", { type: "number", name: "nombre", min: 1, max: 999, required: true, value: parseInt(valeur, 10) || "" })),
      champ("Unité", h("select", { name: "unite" }, [["j", "jours"], ["s", "semaines"], ["m", "mois"], ["a", "ans"]].map(([v, nom]) => h("option", { value: v, selected: v === (valeur.slice(-1) || "m") || null }, nom))))));
  } }, connus.map(([v, nom]) => h("option", { value: v, selected: v === valeur || null }, nom)), h("option", { value: "autre" }, "Autre…"));
  return liste;
}

/** Dernière fois qu'un entretien a été noté pour cet appareil. */
const dernierEntretien = (a, genre) => [entretiensDe(a.id).find((e) => e.genre === genre)?.date, genre === "degivrage" ? a.dernier_degivrage : ""].filter(Boolean).sort().pop() || "";

const lignesRythmes = (a) => h("ul", { class: "entretien-rythmes" }, genresDe(a).map((g) => h("li", {}, iconeGenre(g), h("span", {}, nomGenre(g)), choixRythme(a, g),
  h("small", {}, dernierEntretien(a, g) ? texteBrut(`${traduire("dernier :")} ${dateEntretien(dernierEntretien(a, g))}`) : "jamais noté"))));

/** Dans la fiche d'un appareil. */
function sectionEntretien(a, suite) {
  const n = entretiensDe(a.id).length;
  return h("section", { class: "bloc" }, h("h3", {}, "Entretien"), lignesRythmes(a), suite,
    h("div", { class: "actions" }, h("button", { type: "button", onclick: () => dialogueEntretien({ appareil: a.id }) }, "＋ Noter un entretien"),
      h("button", { type: "button", onclick: () => ouvrirEntretien(a.id) }, "📋 Voir le carnet", n ? texteBrut(` (${n})`) : null),
      h("button", { type: "button", onclick: () => imprimerCarnet(a) }, "🖨 Feuille à afficher")));
}

// --- La page --------------------------------------------------------------------------------------------

function dessinerEntretien() {
  const p = ui.entretien, a = etat.appareils.find((x) => x.id === p.appareil);
  if (p.appareil && !a) p.appareil = "";
  const { pannes, aFaire, ensuite } = entretiensEnAttente(p.appareil), carnet = (etat.entretiens || []).filter((e) => !p.appareil || e.appareil === p.appareil);
  const utilise = carnet.length || aFaire.length || ensuite.length, plusieurs = etat.appareils.length > 1;
  const defilement = $("vue").querySelector(":scope > .page-entretien") ? $("vue").scrollTop : 0;
  montrerPage(enPage("page-entretien", "Entretien", "Dégivrages, pleins d'azote, visites et pannes : ce qui a été fait, et ce qui revient.",
    [utilise ? h("button", { type: "button", onclick: () => imprimerCarnet(a) }, "🖨 Imprimer") : null,
      etat.appareils.length ? h("button", { type: "button", class: "principal", onclick: () => dialogueEntretien({ appareil: p.appareil }) }, "＋ Noter un entretien") : null],
    !etat.appareils.length ? vide("Aucun appareil pour l'instant.") : [
      plusieurs ? h("div", { class: "garde-filtres" }, h("select", { "aria-label": "Appareil", onchange: (e) => { p.appareil = e.target.value; p.genre = ""; p.tout = false; dessiner(); } },
        h("option", { value: "" }, "Tous les appareils"), etat.appareils.map((x) => h("option", { value: x.id, selected: x.id === p.appareil || null }, texteBrut(x.nom))))) : null,
      pannes.length ? cartePage("Pannes en cours", null, h("ul", { class: "page-lignes entretiens" }, pannes.map((e) => h("li", {}, iconeGenre("panne"),
        h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(e.nom)), h("small", {}, texteBrut([`${traduire("depuis le")} ${dateEntretien(e.date)}`, e.remarques].filter(Boolean).join(" · ")))),
        h("button", { type: "button", onclick: () => ouvrirPlanUrgence(e.appareil) }, "🚨 Plan d'urgence"),
        h("button", { type: "button", class: "principal", onclick: () => cloreEntretien(e) }, "✓ Réparée"))))) : null,
      aFaire.length ? cartePage("À faire", null, h("ul", { class: "page-lignes entretiens" }, aFaire.map((e) => ligneEcheance(e, plusieurs))))
        : utilise && !pannes.length ? etatPage("✓", "bon", "Rien à faire", ensuite.length ? texteBrut(`${traduire("Prochain :")} ${ensuite[0].a.nom} · ${traduire(nomGenre(ensuite[0].genre))} · ${accorder(traduire(delaiParle(ensuite[0])))}`)
          : "Choisissez un rythme pour être prévenu du prochain entretien.") : null,
      ensuite.length > (aFaire.length || pannes.length ? 0 : 1) ? h("section", { class: "bloc page-carte" }, detailsMemorise("entretien:ensuite", h("summary", {}, h("strong", {}, "Ensuite"), h("span", { class: "reglages-extrait" }, texteBrut(enNombre(ensuite.length)))),
        h("ul", { class: "page-lignes entretiens" }, ensuite.map((e) => ligneEcheance(e, plusieurs))))) : null,
      carnet.length ? carteCarnet(carnet, a) : null,
      carteRythmes(utilise, a)]));
  $("vue").scrollTop = defilement;
}

const ligneEcheance = (e, nommer) => h("li", {}, iconeGenre(e.genre),
  h("span", { class: "page-ligne-texte" }, h("strong", {}, nomGenre(e.genre), nommer ? texteBrut(` · ${e.a.nom}`) : null),
    h("small", {}, texteBrut([e.tous_les ? rythmeParle(e.tous_les) : traduire("Visite fixée"), e.dernier ? `${traduire("dernier :")} ${dateEntretien(e.dernier)}` : e.tous_les ? traduire("jamais noté") : ""].filter(Boolean).join(" · ")))),
  h("span", { class: `reglages-badge${e.alerte ? " alerte" : ""}`, title: texteBrut(dateEntretien(e.prochain)) }, delaiParle(e)),
  h("button", { type: "button", class: e.alerte ? "principal" : null, onclick: () => dialogueEntretien({ appareil: e.a.id, genre: e.genre }) }, "✓ Fait"));

const LIGNES_CARNET = 40;
function carteCarnet(carnet, a) {
  const p = ui.entretien, compte = {};
  for (const e of carnet) compte[e.genre] = (compte[e.genre] || 0) + 1;
  if (p.genre && !compte[p.genre]) p.genre = "";
  const lignes = carnet.filter((e) => !p.genre || e.genre === p.genre), montrees = p.tout ? lignes : lignes.slice(0, LIGNES_CARNET);
  const genres = Object.keys(GENRES_ENTRETIEN).filter((g) => compte[g]);
  return cartePage("Carnet", null,
    genres.length > 1 ? pastilles("Entretien", [["", "Tout", carnet.length], ...genres.map((g) => [g, nomGenre(g), compte[g]])], p.genre, (v) => { p.genre = v; p.tout = false; dessiner(); }) : null,
    a ? Object.keys(MESURES_ENTRETIEN).filter((g) => !p.genre || p.genre === g).map((g) => courbeMesures(g, carnet.filter((e) => e.genre === g))) : null,
    h("ul", { class: "page-lignes entretiens carnet" }, montrees.map((e) => h("li", {}, iconeGenre(e.genre),
      h("span", { class: "page-ligne-texte" }, h("strong", {}, nomGenre(e.genre), a ? null : texteBrut(` · ${e.nom}`)),
        h("small", {}, texteBrut([e.par, e.termine_le ? `${traduire("réparée le")} ${dateEntretien(e.termine_le)}` : "", e.remarques].filter(Boolean).join(" · ")))),
      e.en_cours && !e.parti ? h("span", { class: "reglages-badge alerte" }, "En cours") : null,
      e.mesure ? h("span", { class: "reglages-badge" }, texteBrut(e.mesure)) : null,
      h("span", { class: "garde-date" }, texteBrut(dateEntretien(e.date))),
      plusDActions(`${traduire(nomGenre(e.genre))} · ${e.nom}`, () => [["✎ Corriger…", () => dialogueEntretien({ entree: e })], ["🗑 Retirer du carnet", () => retirerEntretien(e), { classe: "danger" }]])))),
    lignes.length > montrees.length ? h("button", { type: "button", onclick: () => { p.tout = true; dessiner(); } }, `Voir les ${lignes.length} lignes`) : null);
}

/** Les mesures d'un appareil dans le temps : un trait, ses extrêmes et sa dernière valeur. */
function courbeMesures(genre, entrees) {
  const points = entrees.map((e) => ({ e, v: parseFloat(e.mesure.replace(/[−–]/g, "-").replace(",", ".")), t: Date.parse(e.date) }))
    .filter((x) => Number.isFinite(x.v) && Number.isFinite(x.t)).slice(0, 60).reverse();
  if (points.length < 3) return null;
  const valeurs = points.map((x) => x.v), bas = Math.min(...valeurs), haut = Math.max(...valeurs), t0 = points[0].t, dt = points.at(-1).t - t0 || 1;
  const x = (p) => 6 + 588 * (p.t - t0) / dt, y = (p) => (haut === bas ? 40 : 70 - 60 * (p.v - bas) / (haut - bas));
  const ns = "http://www.w3.org/2000/svg", el = (nom, attributs, ...suite) => { const n = document.createElementNS(ns, nom); for (const [k, v] of Object.entries(attributs)) n.setAttribute(k, v); n.append(...suite); return n; };
  const titre = (p) => { const n = document.createElementNS(ns, "title"); n.textContent = `${dateEntretien(p.e.date)} : ${p.e.mesure}`; return n; };
  const dessin = el("svg", { viewBox: "0 0 600 80", role: "img", "aria-label": `${traduire(MESURES_ENTRETIEN[genre][0])} : ${points.map((p) => p.e.mesure).join(", ")}`, preserveAspectRatio: "none" },
    el("polyline", { points: points.map((p) => `${x(p).toFixed(1)},${y(p).toFixed(1)}`).join(" "), fill: "none", "vector-effect": "non-scaling-stroke" }));
  const reperes = h("div", { class: "entretien-points", "aria-hidden": "true" }, points.map((p) => h("i", { style: `left:${(x(p) / 6).toFixed(2)}%;top:${(y(p) / 0.8).toFixed(1)}%`, title: titre(p).textContent })));
  const texte = (v) => points.find((p) => p.v === v).e.mesure;
  return h("figure", { class: "entretien-courbe" },
    h("figcaption", {}, h("strong", {}, MESURES_ENTRETIEN[genre][0]), h("span", {}, texteBrut(haut === bas ? texte(haut) : `${traduire("entre")} ${texte(bas)} ${traduire("et")} ${texte(haut)}`))),
    h("div", { class: "entretien-trace" }, dessin, reperes),
    h("div", { class: "entretien-dates" }, h("small", {}, texteBrut(dateEntretien(points[0].e.date))), h("small", {}, texteBrut(`${dateEntretien(points.at(-1).e.date)} : ${points.at(-1).e.mesure}`))));
}

function carteRythmes(utilise, seul) {
  const aide = h("p", { class: "aide" }, "Vous êtes prévenu à l'accueil quand le moment approche. Le délai se compte depuis la dernière fois.");
  const corps = (seul ? [seul] : etat.appareils).map((a) => h("section", { class: "entretien-appareil" }, seul ? null : h("h4", {}, texteBrut(a.nom)), lignesRythmes(a)));
  if (!utilise) return cartePage("Que faut-il faire régulièrement ?", null, aide, corps);
  return h("section", { class: "bloc page-carte" }, detailsMemorise("entretien:rythmes", h("summary", {}, h("strong", {}, "Rythmes")), aide, corps));
}

/** Une feuille par appareil à scotcher dessus : les dernières lignes du carnet, et de la place pour écrire. */
function imprimerCarnet(a) {
  const entetes = ["Date", "Entretien", "Mesure", "Fait par", "Remarques"], LIGNES = 24;
  imprimer("Carnet d'entretien", (a ? [a] : etat.appareils).map((x) => {
    const faits = entretiensDe(x.id).slice(0, a ? 14 : 200).reverse(), rythmes = (x.echeances || []).map((e) => `${traduire(nomGenre(e.genre))} : ${[e.tous_les ? rythmeParle(e.tous_les).toLowerCase() : "", `${traduire("prochain le")} ${dateEntretien(e.prochain)}`].filter(Boolean).join(", ")}`);
    if (!a && !faits.length && !rythmes.length) return null;
    return h("section", { class: "carnet-papier" }, h("h2", {}, texteBrut(x.nom)),
      h("p", {}, texteBrut([[x.marque, x.modele].filter(Boolean).join(" "), x.numero_serie ? `${traduire("N° de série")} ${x.numero_serie}` : "", x.contact_alarme ? `${traduire("Contact en cas d'alarme")} : ${x.contact_alarme}` : ""].filter(Boolean).join(" · "))),
      rythmes.length ? h("p", {}, texteBrut(rythmes.join(" · "))) : null,
      listePapier([...faits.map((e) => [dateEntretien(e.date), traduire(nomGenre(e.genre)), e.mesure, e.par, e.remarques]), ...(a ? Array.from({ length: LIGNES - faits.length }, () => ["", "", "", "", ""]) : [])], entetes));
  }));
}
