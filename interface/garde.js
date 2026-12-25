"use strict";
/* À éliminer : ce dont la durée de garde est passée, boîte par boîte, à prolonger ou à jeter.
 * La fin de garde d'un tube (garde_fin) est calculée par le programme : sa date, celle de sa boîte, ou la durée de son type.
 * ui.garde = { jours, personne, choisis (tubes et boîtes cochés), ouvertes }. Partage les outils d'app.js, pages.js et reglages.js. */

const jourIso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const dansJours = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return jourIso(d); };
const dansMois = (n) => { const d = new Date(), jour = d.getDate(); d.setDate(1); d.setMonth(d.getMonth() + n); d.setDate(Math.min(jour, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate())); return jourIso(d); };
const gardePassee = (x) => Boolean(x.garde_fin) && x.garde_fin < dansJours(0);
const typesConfigures = () => etat.configuration?.types || [];

function ouvrirGarde(options = {}) {
  fermerFiche();
  fermerPages();
  ui.garde = { jours: 0, personne: "", choisis: new Set(), ouvertes: new Set(), ...options };
  ui.appareil = null;
  dessiner();
}

/** Les boîtes concernées : { b, tubes (à éliminer), presents, entiere, fin }. */
function lotsGarde(jours, personne) {
  const limite = dansJours(jours), parBoite = new Map(), presents = new Map();
  const a = (x) => !personne || x.tags.includes(personne) || x.tags_herites.includes(personne);
  for (const t of Object.values(etat.tubes)) {
    if (!["present", "sorti"].includes(t.statut)) continue;
    presents.set(t.boite, (presents.get(t.boite) || 0) + 1);
    if (t.garde_fin && t.garde_fin < limite && a(t)) parBoite.set(t.boite, [...(parBoite.get(t.boite) || []), t]);
  }
  const lots = [];
  for (const b of Object.values(etat.boites)) {
    const tubes = parBoite.get(b.id) || [], n = presents.get(b.id) || 0;
    const vide = !n && b.garder_jusqu_au && b.garder_jusqu_au < limite && a(b);
    if (!tubes.length && !vide) continue;
    lots.push({ b, tubes: tubes.sort((x, y) => comparateurListe.compare(x.position, y.position)), presents: n, entiere: tubes.length === n,
      fin: vide ? b.garder_jusqu_au : tubes.map((t) => t.garde_fin).sort()[0] });
  }
  return lots.sort((x, y) => comparateurListe.compare(x.b.adresse, y.b.adresse));
}

const dateGarde = (d) => window.formaterDateLocale(d, { day: "numeric", month: "short", year: "numeric" });
const preteGarde = (id) => etat.emprunts.some((e) => e.actif && e.objet === id);
/** Ce qu'une ligne coche : ses tubes qui ne sont pas prêtés, et la boîte elle-même si tout peut partir. */
const objetsLot = (l) => (l.b.empruntee ? [] : [...l.tubes.filter((t) => !preteGarde(t.id)).map((t) => t.id), ...(l.entiere && !l.tubes.some((t) => preteGarde(t.id)) ? [l.b.id] : [])]);

function dessinerGarde() {
  const g = ui.garde, lots = lotsGarde(g.jours, g.personne), regles = typesConfigures().filter((ty) => ty.garde_mois);
  const connus = new Set(lots.flatMap(objetsLot));
  for (const id of g.choisis) if (!connus.has(id)) g.choisis.delete(id);
  const utilise = regles.length || lots.length || Object.values(etat.boites).some((b) => b.garder_jusqu_au) || Object.values(etat.tubes).some((t) => t.garde_fin);
  const gens = personnesActives(), tubes = lots.reduce((n, l) => n + l.tubes.length, 0), entieres = lots.filter((l) => l.entiere).length;
  const cocher = (ids, oui) => { for (const id of ids) g.choisis[oui ? "add" : "delete"](id); dessiner(); };
  const tous = connus.size > 0 && [...connus].every((id) => g.choisis.has(id));
  const defilement = $("vue").querySelector(":scope > .page-garde") ? $("vue").scrollTop : 0;
  montrerPage(enPage("page-garde", "À éliminer", "Ce dont la durée de garde est passée. Prolongez, ou notez ce que vous avez détruit.",
    [utilise ? h("button", { type: "button", onclick: () => ouvrirHistorique(null, "corbeille") }, "🕘 Déjà éliminé") : null,
      lots.length ? h("button", { type: "button", onclick: () => imprimerGarde(lots) }, "🖨 Imprimer la liste") : null],
    utilise ? h("div", { class: "garde-filtres" },
      pastilles("Période", [[0, "Dépassée"], [30, "D'ici 30 jours"], [90, "D'ici 3 mois"], [365, "D'ici un an"]], g.jours, (v) => { g.jours = v; dessiner(); }),
      gens.length > 1 ? h("select", { "aria-label": "Propriétaire", onchange: (e) => { g.personne = e.target.value; dessiner(); } }, h("option", { value: "" }, "Toute l'équipe"),
        gens.map((t) => h("option", { value: t.nom, selected: t.nom === g.personne || null }, texteBrut(t.nom)))) : null) : null,
    lots.length ? [h("div", { class: "page-chiffres" }, chiffre(tubes, "tube(s)"), chiffre(lots.length, "boîte(s) concernée(s)"), chiffre(entieres, "boîte(s) entière(s)")),
      h("section", { class: "bloc page-carte" }, h("label", { class: "garde-tout" }, h("input", { type: "checkbox", checked: tous || null, onchange: (e) => cocher(connus, e.target.checked) }), h("span", {}, "Tout sélectionner")),
        h("ul", { class: "page-lignes garde-lots" }, lots.map((l) => ligneLot(l, cocher))))]
      : utilise ? etatPage("✓", "bon", "Rien à éliminer", g.jours ? "Aucune durée de garde ne se termine d'ici là." : "Aucune durée de garde n'est dépassée.") : null,
    carteDurees(utilise),
    barreGarde(lots)));
  $("vue").scrollTop = defilement;
}

function ligneLot(l, cocher) {
  const g = ui.garde, ids = objetsLot(l), ouverte = g.ouvertes.has(l.b.id), n = ids.filter((id) => g.choisis.has(id)).length;
  const case_ = h("input", { type: "checkbox", checked: (ids.length && n === ids.length) || null, disabled: !ids.length || null, "aria-label": texteBrut(l.b.contenu), onchange: (e) => cocher(ids, e.target.checked) });
  case_.indeterminate = n > 0 && n < ids.length;
  const passee = l.fin < dansJours(0);
  return h("li", { class: ouverte ? "ouverte" : null },
    h("div", { class: "garde-lot" }, h("label", { class: "liste-coche" }, case_), h("i", { class: "controle-teinte", style: l.b.couleur ? `--teinte:${l.b.couleur}` : null, "aria-hidden": "true" }),
      h("span", { class: "page-ligne-texte" }, h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirBoite(l.b.id) }, texteBrut(l.b.contenu))), h("small", {}, texteBrut(l.b.adresse))),
      l.b.empruntee ? h("span", { class: "reglages-badge" }, "Prêtée") : null,
      l.b.risque ? h("span", { class: "puce-risque", title: "Risque biologique" }, "☣ ", texteBrut(l.b.risque)) : null,
      h("span", { class: "reglages-badge" }, l.entiere ? "Toute la boîte" : `${l.tubes.length} ${traduire("sur")} ${l.presents} ${traduire("tubes")}`),
      h("span", { class: `garde-date${passee ? " passee" : ""}` }, texteBrut(dateGarde(l.fin))),
      l.tubes.length ? h("button", { type: "button", class: "reglages-plus garde-deplier", "aria-expanded": String(ouverte), title: ouverte ? "Masquer les tubes" : "Voir les tubes", "aria-label": ouverte ? "Masquer les tubes" : "Voir les tubes",
        onclick: () => { g.ouvertes[ouverte ? "delete" : "add"](l.b.id); dessiner(); } }, h("i", { "aria-hidden": "true" })) : null),
    ouverte ? h("ul", { class: "garde-tubes" }, l.tubes.map((t) => { const prete = l.b.empruntee || preteGarde(t.id);
      return h("li", {}, h("label", {}, h("input", { type: "checkbox", checked: g.choisis.has(t.id) || null, disabled: prete || null, onchange: (e) => cocher(e.target.checked ? [t.id] : [t.id, l.b.id], e.target.checked) }),
        h("b", { class: "adresse" }, texteBrut(t.position || "·")), h("span", {}, texteBrut(t.nom))), h("small", {}, terme(t.type || "")), prete ? h("small", { class: "reglages-badge" }, "Prêté") : null,
        h("small", { class: `garde-date${gardePassee(t) ? " passee" : ""}`, title: { tube: "Date fixée sur ce tube", boite: "Date fixée sur sa boîte", type: "Durée de garde de son type d'échantillon" }[t.garde_selon] }, texteBrut(dateGarde(t.garde_fin)))); })) : null);
}

function barreGarde(lots) {
  const g = ui.garde, tubes = [...g.choisis].filter((id) => etat.tubes[id]), boites = [...g.choisis].filter((id) => etat.boites[id]);
  if (!g.choisis.size) return null;
  // Une boîte ne part entière que si tous ses tubes sont cochés.
  const entieres = boites.filter((id) => lots.find((l) => l.b.id === id)?.tubes.every((t) => g.choisis.has(t.id)));
  const compte = [entieres.length ? `${entieres.length} boîte(s)` : "", tubes.length ? `${tubes.length} tube(s)` : ""].filter(Boolean).map((x) => traduire(x)).join(" · ");
  const vider = () => { g.choisis.clear(); dessiner(); };
  const prolonger = async (jusque) => {
    // Une date écrite sur un tube l'emporte sur celle de sa boîte : on la met à jour aussi.
    const objets = [...entieres, ...tubes.filter((id) => !entieres.includes(etat.tubes[id].boite) || etat.tubes[id].garde_selon === "tube")];
    const r = await agir("modifier_lot", { objets, valeurs: { garder_jusqu_au: jusque } });
    if (r?.applique) { vider(); message(`${traduire("À garder jusqu'au")} ${window.formaterDateLocale(jusque)}`, false, ["Annuler ce geste", () => agir("annuler")]); }
    return r;
  };
  const eliminer = async () => {
    const seuls = tubes.filter((id) => !entieres.includes(etat.tubes[id].boite)).length, avec = tubes.length - seuls;
    const lignes = [seuls ? `${seuls} tube(s) noté(s) « jeté » : leur fiche reste dans l'inventaire, leur place se libère.` : null,
      entieres.length ? (avec ? `${entieres.length} boîte(s) entière(s) à la corbeille, avec ${avec} tube(s).` : `${entieres.length} boîte(s) entière(s) à la corbeille.`) : null,
      "À faire une fois les échantillons détruits selon les règles de votre laboratoire."].filter(Boolean);
    if (!(await confirmer("Noter ces échantillons comme éliminés ?", lignes, "Éliminer"))) return;
    if ((await agir("eliminer", { objets: [...tubes, ...entieres] }))?.applique) vider();
  };
  return h("div", { class: "liste-selection", role: "toolbar", "aria-label": "Sélection" }, h("strong", { "aria-live": "polite" }, texteBrut(compte)),
    h("button", { type: "button", "aria-haspopup": "menu", onclick: (e) => menuFlottant("Garder encore", [
      ["6 mois de plus", () => prolonger(dansMois(6))], ["1 an de plus", () => prolonger(dansMois(12))], ["2 ans de plus", () => prolonger(dansMois(24))], ["5 ans de plus", () => prolonger(dansMois(60))], "-",
      ["Jusqu'à une date…", () => dialogueReglage("Garder jusqu'au", "Garder", (v) => prolonger(v.jusque), champ("Date", h("input", { type: "date", name: "jusque", required: true, min: dansJours(1) })))]], e.currentTarget) }, "⌛ Garder encore ▾"),
    h("button", { type: "button", onclick: () => imprimerGarde(lots.map((l) => ({ ...l, tubes: l.tubes.filter((t) => g.choisis.has(t.id)), entiere: entieres.includes(l.b.id) })).filter((l) => l.tubes.length || l.entiere)) }, "🖨 Imprimer la liste"),
    h("button", { type: "button", class: "danger", onclick: eliminer }, "🗑 Éliminer…"),
    h("button", { type: "button", class: "reglages-plus", title: "Annuler la sélection", "aria-label": "Annuler la sélection", onclick: vider }, "✕"));
}

/** La liste à emporter devant l'appareil : une case par tube, et de quoi signer. */
function imprimerGarde(lots) {
  const risques = lots.some((l) => l.b.risque || l.tubes.some((t) => t.risque)) ? ["Risque"] : [];
  imprimer("Échantillons à éliminer",
    lots.map((l) => [h("h3", {}, texteBrut(`${l.b.adresse} — ${l.b.contenu}`), l.entiere ? h("small", {}, " · ", traduire("Toute la boîte")) : null),
      l.tubes.length ? listePapier(l.tubes.map((t) => ["☐", t.position, t.nom, termeFourni(t.type), dateGarde(t.garde_fin), ...risques.map(() => t.risque || l.b.risque)]), ["", "Position", "Nom", "Type", "Garde jusqu'au", ...risques]) : null]).flat(),
    h("p", { class: "garde-signature" }, traduire("Éliminé le"), " ______________   ", traduire("par"), " __________________________   ", traduire("Filière"), " ______________   ", traduire("Signature")));
}

// --- Les durées, type par type ------------------------------------------------------------------------

/** « 5 ans », « 18 mois » : ce que dit la durée d'un type. */
const dureeParlee = (mois) => (mois % 12 ? `${mois} ${traduire("mois")}` : traduire(`${mois / 12} an(s)`));

function champDuree(ty) {
  const mois = ty.garde_mois || 0, enAns = !mois || mois % 12 === 0;
  const nombre = h("input", { type: "number", min: 0, max: 1200, step: 1, value: mois ? (enAns ? mois / 12 : mois) : "", placeholder: "∞", "aria-label": "Durée de garde" });
  const unite = h("select", { "aria-label": "Unité" }, [["12", "ans"], ["1", "mois"]].map(([v, nom]) => h("option", { value: v, selected: (v === "12") === enAns || null }, nom)));
  const enregistrer = () => { const voulu = Math.round(Number(nombre.value || 0) * Number(unite.value)); if (voulu !== mois) agir("modifier_duree_garde", { type: ty.nom, mois: voulu }); };
  nombre.addEventListener("change", enregistrer);
  unite.addEventListener("change", () => nombre.value && enregistrer());
  return h("span", { class: "champ-duree" }, nombre, unite);
}

function carteDurees(utilise) {
  const types = typesConfigures(), avec = types.filter((ty) => ty.garde_mois);
  if (!types.length) return null;
  const liste = h("ul", { class: "garde-durees" }, types.map((ty) => h("li", {}, h("span", {}, terme(ty.nom)), champDuree(ty))));
  const aide = h("p", { class: "aide" }, "Comptée depuis la date de congélation. Une date écrite sur une boîte ou un tube passe avant ; un tube « précieux » n'est jamais proposé.");
  if (!utilise) return cartePage("Combien de temps gardez-vous vos échantillons ?", null, aide, liste);
  return h("section", { class: "bloc page-carte" }, detailsMemorise("garde:durees", h("summary", {}, h("strong", {}, "Durées de garde"), h("span", { class: "reglages-extrait" }, texteBrut(avec.length
    ? avec.map((ty) => `${termeFourni(ty.nom)} : ${dureeParlee(ty.garde_mois)}`).join(" · ") : traduire("Aucune")))), aide, liste));
}

/** Dans les réglages d'une boîte : jusqu'à quand la garder. */
const reglageGarde = (b) => h("section", { class: "reglage-stock" }, h("label", {}, h("span", {}, "À garder jusqu'au"),
  h("input", { type: "date", value: b.garder_jusqu_au || "", onchange: (e) => agir("modifier", { boite: b.id, garder_jusqu_au: e.target.value }) })),
b.garder_jusqu_au ? h("button", { type: "button", class: "lien", onclick: () => agir("modifier", { boite: b.id, garder_jusqu_au: "" }) }, "Retirer la date") : null);
