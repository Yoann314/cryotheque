"use strict";
/* Plan d'urgence : un appareil tombe en panne. Où mettre ses boîtes, qui prévenir, et cocher ce qui est déplacé.
 * Rien ne s'enregistre avant d'avoir coché les boîtes vraiment transférées. Marche aussi sur un téléphone.
 * Partage les outils d'app.js, pages.js et rangement.js (impression).
 */

const urgenceFaits = new Set();     // boîtes cochées : elles survivent à un nouveau calcul du plan

async function ouvrirPlanUrgence(appareil, accepter = []) {
  try {
    const plan = await appel("/api/calcul", { calcul: "plan_urgence", parametres: { appareil, accepter } });
    if (ui.urgence?.appareil !== plan.appareil) urgenceFaits.clear();
    const ici = new Set(plan.transferts.map((x) => x.boite));
    for (const id of urgenceFaits) if (!ici.has(id)) urgenceFaits.delete(id);
    fermerFiche();
    fermerPages();
    Object.assign(ui, { urgence: { ...plan, accepter }, appareil: plan.appareil });
    dessiner();
  } catch (e) { message(e.message, true); }
}

const ECARTS_URGENCE = { meme: ["Même température", "bon"], plus_froid: ["Plus froid", ""], plus_chaud: ["Plus chaud : dépannage de courte durée", "alerte"], inconnue: ["Température inconnue", "alerte"] };

function dessinerUrgence() {
  const p = ui.urgence, total = p.transferts.length + p.sans_place.length, prioritaires = [...p.transferts, ...p.sans_place].filter((x) => x.prioritaire).length;
  const a = etat.appareils.find((x) => x.id === p.appareil);
  const choisir = (id, oui) => ouvrirPlanUrgence(p.appareil, oui ? [...p.accepter, id] : p.accepter.filter((x) => x !== id));
  const faits = p.transferts.filter((x) => urgenceFaits.has(x.boite));
  const cocher = (x, oui) => { urgenceFaits[oui ? "add" : "delete"](x.boite); dessiner(); };
  const signes = (x) => [x.prioritaire ? h("span", { class: "reglages-badge alerte" }, "Précieuse") : null, x.risque ? h("span", { class: "reglages-badge" }, "⚠ ", texteBrut(x.risque)) : null];
  const nom = (x) => h("strong", {}, h("button", { type: "button", class: "lien", onclick: () => ouvrirBoite(x.boite) }, texteBrut(x.contenu)));
  const consignes = [["Contact en cas d'alarme", p.contact], ["Emplacement de la clé", p.cle], ["Consigne", p.consigne]].filter(([, v]) => v);
  montrerPage(enPage("page-urgence", texteBrut(`${traduire("Plan d'urgence")} — ${p.nom}`), "Où mettre les boîtes de cet appareil s'il tombe en panne. Rien n'est enregistré avant que vous ayez coché les boîtes déplacées.",
    [h("button", { type: "button", onclick: () => { ui.urgence = null; dessiner(); } }, "← Retour"),
      a ? h("button", { type: "button", onclick: () => imprimerConsigne(a) }, "🖨 Affiche pour la porte") : null,
      total ? h("button", { type: "button", onclick: imprimerUrgence }, "🖨 Imprimer le plan") : null],
    h("div", { class: "page-chiffres" }, chiffre(total, "boîte(s) à déplacer"), prioritaires ? chiffre(prioritaires, "boîte(s) précieuse(s) d'abord", null, { classe: "alerte" }) : null,
      chiffre(p.transferts.length, "avec une place trouvée"), p.sans_place.length ? chiffre(p.sans_place.length, "sans place", null, { classe: "alerte" }) : null),
    consignes.length || p.prevenir.length ? cartePage("Qui prévenir", p.prevenir.length ? h("button", { type: "button", class: "lien", onclick: copierPrevenir }, "Copier la liste") : null,
      consignes.length ? h("dl", { class: "tube-faits" }, consignes.map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, texteBrut(v))))) : null,
      h("ul", { class: "urgence-gens" }, p.prevenir.map((x) => h("li", {}, h("strong", {}, texteBrut(x.nom)), h("small", {}, `${x.boites} boîte(s)`, x.prioritaires ? `, ${x.prioritaires} ${traduire("précieuse(s)")}` : ""))))) : null,
    cartePage("Où les mettre", null, p.candidats.length ? h("ul", { class: "page-lignes urgence-choix" }, p.candidats.map((c) => h("li", {}, h("label", { class: "liste-coche" },
      h("input", { type: "checkbox", checked: c.retenu || null, disabled: c.ecart === "meme" || null, onchange: (e) => choisir(c.id, e.target.checked) }),
      h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(c.nom)), h("small", {}, texteBrut([afficherTemperature(c.temperature), nomSalle((c.piece || "").trim()), accorder(`${c.places} ${traduire("place(s) libre(s)")}`)].filter(Boolean).join(" · "))))),
    h("span", { class: `reglages-badge ${ECARTS_URGENCE[c.ecart][1]}` }, ECARTS_URGENCE[c.ecart][0]))))
      : h("p", { class: "aide" }, "Aucun autre appareil n'a de place. Demandez à un laboratoire voisin, ou prévoyez de la carboglace.")),
    p.transferts.length ? cartePage("Boîtes à déplacer", h("button", { type: "button", class: "lien", onclick: () => {
      const tout = faits.length < p.transferts.length;
      for (const x of p.transferts) urgenceFaits[tout ? "add" : "delete"](x.boite);
      dessiner();
    } }, faits.length < p.transferts.length ? "Tout cocher" : "Tout décocher"),
    h("ul", { class: "page-lignes urgence-boites" }, p.transferts.map((x) => h("li", { class: urgenceFaits.has(x.boite) ? "fait" : null },
      h("label", { class: "liste-coche" }, h("input", { type: "checkbox", checked: urgenceFaits.has(x.boite) || null, "aria-label": texteBrut(x.contenu), onchange: (e) => cocher(x, e.target.checked) })),
      h("span", { class: "page-ligne-texte" }, nom(x), h("small", {}, texteBrut(x.origine))), signes(x),
      h("span", { class: "urgence-vers" }, h("i", { "aria-hidden": "true" }, "→"), h("b", {}, texteBrut(x.destination)))))),
    ) : null,
    p.sans_place.length ? cartePage("Sans place pour l'instant", null, p.candidats.some((c) => !c.retenu) ? h("p", { class: "aide" }, "Cochez un autre appareil ci-dessus pour leur trouver une place.") : null,
      h("ul", { class: "page-lignes urgence-boites" }, p.sans_place.map((x) => h("li", {}, h("span", { class: "page-ligne-texte" }, nom(x), h("small", {}, texteBrut(x.origine))), signes(x))))) : null,
    p.empruntees ? h("p", { class: "aide" }, `${p.empruntees} boîte(s) prêtée(s) : elles ne sont pas dans l'appareil.`) : null,
    !total ? vide(a ? "Cet appareil ne contient aucune boîte." : "Appareil introuvable.") : null,
    faits.length ? h("div", { class: "liste-selection", role: "toolbar", "aria-label": "Transferts" }, h("strong", { "aria-live": "polite" }, `${faits.length} boîte(s) déplacée(s)`),
      h("button", { type: "button", class: "principal", onclick: () => enregistrerTransferts(faits) }, "Enregistrer leur nouvelle place")) : null));
}

async function enregistrerTransferts(faits) {
  const p = ui.urgence;
  const r = await agir("transfert_urgence", { empreinte: p.empreinte, deplacements: faits.map((x) => ({ boite: x.boite, vers: x.destination })) });
  if (r?.applique) await ouvrirPlanUrgence(p.appareil, p.accepter);
}

async function copierPrevenir() {
  const p = ui.urgence, lignes = p.prevenir.map((x) => `${x.nom} : ${accorder(`${x.boites} ${traduire("boîte(s)")}`)}`);
  try {
    await navigator.clipboard.writeText([`${traduire("Plan d'urgence")} — ${p.nom}`, ...lignes].join("\n"));
    message("Liste copiée : collez-la dans un message.");
  } catch { message("La copie est bloquée par ce navigateur.", true); }
}

/** L'affiche à coller sur la porte : elle se lit de loin, et ce qui n'est pas rempli se complète au stylo. */
function imprimerConsigne(a) {
  const lignes = (n) => Array.from({ length: n }, () => h("p", { class: "affiche-ligne" }));
  const bloc = (titre, valeur, vides) => h("section", {}, h("h2", {}, titre), valeur ? h("p", { class: "affiche-texte" }, texteBrut(valeur)) : lignes(vides));
  const precieuses = new Set(Object.values(etat.tubes).filter((t) => t.precieux && ["present", "sorti"].includes(t.statut)).map((t) => t.boite));
  const sauver = Object.values(etat.boites).filter((b) => b.appareil === a.id && (b.precieuse || precieuses.has(b.id)))
    .sort((x, y) => x.adresse.localeCompare(y.adresse, undefined, { numeric: true }));
  const MAX = 15;
  imprimer("En cas de panne", h("div", { class: "affiche-panne" },
    h("p", { class: "affiche-nom" }, texteBrut(a.nom), a.temperature ? h("span", {}, afficherTemperature(a.temperature)) : null),
    bloc("Prévenir", a.contact_alarme, 2),
    a.emplacement_cle ? bloc("Emplacement de la clé", a.emplacement_cle) : null,
    bloc("Consigne", a.consigne_panne, 4),
    sauver.length ? h("section", {}, h("h2", {}, "À sauver en premier"),
      listePapier(sauver.slice(0, MAX).map((b) => [b.contenu, b.adresse, b.tags.join(", ")]), ["Boîte", "Adresse", "Tags"]),
      sauver.length > MAX ? h("p", {}, "La liste complète est dans Cryothèque.") : null) : null,
    h("p", { class: "affiche-pied" }, "Où mettre les boîtes : ouvrez Cryothèque, puis cet appareil › Plan d'urgence.", h("br"),
      texteBrut([[a.marque, a.modele].filter(Boolean).join(" "), a.numero_serie ? traduire(`N° de série : ${a.numero_serie}`) : "", a.contrat_maintenance].filter(Boolean).join(" · ")))));
}

function imprimerUrgence() {
  const p = ui.urgence, brut = (x) => texteBrut(x);
  imprimer(brut(`${traduire("Plan d'urgence")} — ${p.nom}`),
    [["Contact en cas d'alarme", p.contact], ["Emplacement de la clé", p.cle], ["Consigne", p.consigne]].filter(([, v]) => v).map(([k, v]) => h("p", {}, h("strong", {}, k), brut(` : ${v}`))),
    p.prevenir.length ? h("p", {}, h("strong", {}, "Qui prévenir"), brut(` : ${p.prevenir.map((x) => `${x.nom} (${x.boites})`).join(", ")}`)) : null,
    p.transferts.length ? listePapier(p.transferts.map((x) => ["☐", x.prioritaire ? "⚠" : "", x.contenu, x.origine, x.destination, x.risque]), ["", "", "Contenu", "Origine", "Destination", "Risque"]) : null,
    p.sans_place.length ? [h("h3", {}, "Sans place pour l'instant"), listePapier(p.sans_place.map((x) => ["☐", x.prioritaire ? "⚠" : "", x.contenu, x.origine, "", x.risque]), ["", "", "Contenu", "Origine", "Destination", "Risque"])] : null);
}
