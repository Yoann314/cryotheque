"use strict";
// Labguru (CLÉ à l'Inserm) : relier cet ordinateur, noter des tubes dans une expérience, importer une boîte.

let suiviLabguru = null;
let labguruOccupe = false;
let serveurLabguru = "";
let boitesLabguru = null;       // dernière recherche : { cherche, elements, total, complete }

const hoteLabguru = (adresse) => String(adresse || "").replace(/^https?:\/\//, "");
const demanderLabguru = (corps) => appel("/api/labguru", { langue: langueCryo, ...corps });

function configLabguru() {
  const zone = h("section", { class: "bloc page-labguru", id: "page-labguru" });
  remplirLabguru(zone);
  if (!suiviLabguru) chargerLabguru();
  return zone;
}

async function chargerLabguru() {
  try { suiviLabguru = await appel("/api/labguru"); } catch { return; }
  const zone = document.getElementById("page-labguru");
  if (zone) remplirLabguru(zone);
}

async function agirLabguru(corps) {
  if (labguruOccupe) return;
  labguruOccupe = true;
  const zone = document.getElementById("page-labguru");
  zone?.setAttribute("aria-busy", "true");
  zone?.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try {
    suiviLabguru = await demanderLabguru(corps);
    boitesLabguru = null;
    message(corps.action === "relier" ? "Cryothèque est reliée à Labguru." : "Le jeton a été oublié sur cet ordinateur.");
  } catch (e) { message(e.message, true); }
  finally {
    labguruOccupe = false;
    zone?.removeAttribute("aria-busy");
    if (zone?.isConnected) remplirLabguru(zone);
  }
}

function remplirLabguru(zone) {
  const s = suiviLabguru;
  const contenu = [h("h2", {}, h("img", { class: "logo-labguru", src: "labguru.svg", alt: "" }), texteBrut("Labguru")),
    h("p", { class: "aide" }, "Reliez Cryothèque à votre cahier de laboratoire Labguru (CLÉ à l'Inserm) : notez les tubes choisis dans une expérience, gardez son lien dans leur fiche, importez une boîte.")];
  if (!s) contenu.push(h("p", {}, "Chargement…"));
  else if (!s.possible) contenu.push(h("p", {}, s.raison === "demo" ? "La démo en ligne ne se relie pas à Labguru. Téléchargez Cryothèque pour l'utiliser."
    : "Labguru se règle sur l'ordinateur qui fait tourner Cryothèque."));
  else if (!s.relie) contenu.push(formulaireLabguru(s));
  else contenu.push(
    h("p", {}, h("strong", {}, "Relié à", " "), texteBrut(hoteLabguru(s.serveur))),
    h("p", {}, "Pour noter des tubes : ouvrez une boîte, cochez-les, puis cliquez sur « Labguru »."),
    h("p", {}, "Pour envoyer une boîte entière : ouvrez-la, puis cliquez sur « Labguru » dans sa fiche."),
    h("h3", {}, "Importer une boîte"),
    listeLabguru("boites", boitesLabguru, (r) => { boitesLabguru = r; },
      (x) => h("button", { type: "button", onclick: (ev) => importerBoiteLabguru(x, ev.currentTarget) }, "Importer…")),
    h("div", { class: "actions" }, h("button", { onclick: () => agirLabguru({ action: "oublier" }) }, "Oublier le jeton")));
  zone.replaceChildren(...contenu);
}

function formulaireLabguru(s) {
  const connus = s.serveurs || [];
  serveurLabguru ||= s.serveur || connus[0] || "";
  const autre = !connus.includes(serveurLabguru);
  const libre = h("input", { name: "autre", type: "text", placeholder: "https://…", value: autre ? serveurLabguru.trim() : "",
    "aria-label": "Adresse de votre Labguru", hidden: !autre || null, spellcheck: "false", autocomplete: "off",
    oninput: (e) => { serveurLabguru = e.target.value || " "; } });
  const choix = h("select", { name: "serveur", onchange: (e) => {
    libre.hidden = e.target.value !== "autre";
    serveurLabguru = e.target.value === "autre" ? libre.value || " " : e.target.value;
  } }, connus.map((x) => h("option", { value: x, selected: x === serveurLabguru || null }, texteBrut(hoteLabguru(x)))),
    h("option", { value: "autre", selected: autre || null }, "Autre adresse…"));
  const jeton = h("input", { name: "jeton", type: "password", autocomplete: "off", spellcheck: "false", required: true });
  return h("form", { class: "relier-labguru", onsubmit: (e) => {
    e.preventDefault();
    const corps = { action: "relier", serveur: serveurLabguru.trim(), jeton: jeton.value };
    jeton.value = "";
    agirLabguru(corps);
  } },
    h("label", {}, h("span", {}, "Votre Labguru"), choix), libre,
    h("label", {}, h("span", {}, "Jeton d'accès"), jeton),
    h("p", { class: "aide" }, "Dans Labguru, ouvrez votre profil et cliquez sur « Get API token », puis collez le jeton ici. Il reste sur cet ordinateur et ne part que vers votre Labguru. Il expire au bout d'un mois environ."),
    h("div", { class: "actions" }, h("button", { class: "principal" }, "Relier")));
}

/** Champ de recherche et résultats ; sans texte, les plus récents d'abord. */
function listeLabguru(genre, depart, retenir, action) {
  const resultats = h("div", { class: "resultats-labguru", role: "status" });
  let numero = 0, minuteur = null;
  const montrer = (r) => resultats.replaceChildren(...[
    r.elements.length ? h("ul", { class: "liste-copies" }, r.elements.map((x) => h("li", {},
      h("span", {}, h("b", {}, texteBrut(x.titre)), h("small", {}, texteBrut([x.date && window.formaterDateLocale(x.date), x.auteur].filter(Boolean).join(" · ")))),
      action(x)))) : h("p", {}, "Aucun résultat."),
    r.total > r.elements.length ? h("p", { class: "aide" }, "Il y en a d'autres : précisez la recherche.") : null,
    r.complete ? null : h("p", { class: "aide" }, "Votre Labguru est très grand : seuls les éléments les plus récents sont parcourus."),
  ].filter(Boolean));
  const chercher = async () => {
    const mien = ++numero;
    if (!resultats.childElementCount) resultats.replaceChildren(h("p", {}, "Lecture de Labguru…"));
    try {
      const r = await demanderLabguru({ action: genre, cherche: champCherche.value });
      if (mien !== numero) return;
      r.cherche = champCherche.value;
      retenir?.(r);
      montrer(r);
    } catch (e) { if (mien === numero) resultats.replaceChildren(h("p", { class: "alerte-urgence", role: "alert" }, e.message)); }
  };
  const champCherche = h("input", { type: "search", value: depart?.cherche || "", autocomplete: "off",
    "aria-label": genre === "boites" ? "Chercher une boîte" : "Chercher une expérience",
    placeholder: genre === "boites" ? "Chercher une boîte" : "Chercher une expérience",
    oninput: () => { clearTimeout(minuteur); minuteur = setTimeout(chercher, 250); } });
  if (depart) montrer(depart); else setTimeout(chercher, 0);
  return h("div", { class: "recherche-labguru" }, champCherche, resultats);
}

/** Le contenu de la boîte passe par la page d'import : aperçu, corrections, confirmation. */
async function importerBoiteLabguru(x, bouton) {
  bouton.disabled = true;
  try {
    const { nom, contenu } = await demanderLabguru({ action: "extraire_boite", boite: x.id });
    ouvrirImportation();
    await lireFichierImport(new File([Uint8Array.from(atob(contenu), (c) => c.charCodeAt(0))], nom));
  } catch (e) { bouton.disabled = false; message(e.message, true); }
}

/** Bouton « Labguru » d'une sélection de tubes ; absent tant que cet ordinateur n'est pas relié. */
const labguruRelie = () => Boolean(suiviLabguru?.relie);

function noterDansLabguru(tubes) {
  const d = $("dialogue");
  const fermer = () => { d.close(); d.classList.remove("dialogue-labguru"); };
  d.classList.add("dialogue-labguru");
  d.addEventListener("close", () => d.classList.remove("dialogue-labguru"), { once: true });
  const corps = h("div", {});
  const choisir = () => corps.replaceChildren(
    h("p", { class: "aide" }, texteBrut(`${tubes.length} ${traduire(tubes.length > 1 ? "tubes sélectionnés" : "tube sélectionné")}`)),
    listeLabguru("experiences", null, null, (x) => h("button", { type: "button", onclick: () => apercu(x) }, "Choisir")));
  const apercu = async (x) => {
    corps.replaceChildren(h("p", { role: "status" }, "Lecture de Labguru…"));
    try { montrerPlan(await demanderLabguru({ action: "preparer", experience: x.id, tubes: tubes.map((t) => t.id) }), x); }
    catch (e) { message(e.message, true); choisir(); }
  };
  const garderLien = (plan) => {
    const modifications = tubes.filter((t) => etat.tubes[t.id]?.lien_cle !== plan.lien).map((t) => ({ tube: t.id, lien_cle: plan.lien }));
    return modifications.length ? agir("modifier_tubes", { modifications }) : null;
  };
  const montrerPlan = (plan, x) => {
    const lien = h("input", { type: "checkbox", checked: true });
    const ajouter = h("button", { class: "principal", disabled: plan.deja_note || null, onclick: async () => {
      ajouter.disabled = true;
      try {
        const r = await demanderLabguru({ action: "ecrire", experience: plan.experience, tubes: tubes.map((t) => t.id), empreinte: plan.empreinte });
        const garder = lien.checked;
        fermer();
        if (garder) await garderLien(plan);
        message(r.ecrit ? "Les tubes sont notés dans l'expérience." : "Ces tubes y étaient déjà notés aujourd'hui.");
      } catch (e) { message(e.message, true); ajouter.disabled = false; if (e.code === "SOURCE_MODIFIEE") apercu(x); }
    } }, "Ajouter à l'expérience");
    const vus = plan.lignes.slice(0, 60);
    corps.replaceChildren(...[
      h("p", {}, h("strong", {}, texteBrut(plan.titre)), texteBrut(plan.auteur ? ` · ${plan.auteur}` : "")),
      plan.deja_note ? h("p", { role: "status" }, "Ces tubes y étaient déjà notés aujourd'hui.")
        : h("p", { class: "aide" }, `Ce tableau sera ajouté à l'expérience, dans la section « ${plan.section} ». Rien d'autre n'y change.`),
      h("div", { class: "apercu-labguru" }, h("table", {},
        h("thead", {}, h("tr", {}, plan.colonnes.map((c) => h("th", {}, texteBrut(c))))),
        h("tbody", {}, vus.map((l) => h("tr", {}, l.map((v) => h("td", {}, texteBrut(v)))))))),
      plan.lignes.length > vus.length ? h("p", { class: "aide" }, texteBrut(`+ ${plan.lignes.length - vus.length}`)) : null,
      h("label", { class: "coche-sans-demande" }, lien, h("span", {}, "Garder le lien de l'expérience dans la fiche de ces tubes")),
      h("div", { class: "actions" }, ajouter,
        h("button", { type: "button", onclick: () => { fermer(); garderLien(plan); } }, "Garder seulement le lien"),
        h("button", { type: "button", onclick: choisir }, "Autre expérience")),
    ].filter(Boolean));
  };
  d.replaceChildren(h("div", { class: "entete-labguru" }, h("h3", {}, "Noter dans Labguru"),
    h("button", { type: "button", class: "fermer", "aria-label": "Fermer", title: "Fermer", onclick: fermer }, "✕")), corps);
  d.oncancel = null;
  choisir();
  d.showModal();
}

/** Fiche d'une boîte › Labguru : ce qui sera créé, puis la création. Une seconde fois : seulement ce qui manque. */
async function envoyerBoiteLabguru(b) {
  const d = $("dialogue"), corps = h("div", {});
  const fermer = () => d.close();
  d.classList.add("dialogue-labguru");
  d.addEventListener("close", () => d.classList.remove("dialogue-labguru"), { once: true });
  const lire = async () => {
    corps.replaceChildren(h("p", { role: "status" }, "Lecture de Labguru…"));
    try { montrer(await demanderLabguru({ action: "preparer_boite", boite: b.id })); }
    catch (e) { corps.replaceChildren(h("p", { role: "alert" }, texteBrut(traduire(e.message)))); }
  };
  const montrer = (plan) => {
    const vus = plan.tubes.slice(0, 100), lien = h("input", { type: "checkbox", checked: true });
    const rien = plan.labguru && !plan.tubes.length;
    const envoyer = h("button", { class: "principal", disabled: rien || null, onclick: async () => {
      envoyer.disabled = true;
      envoyer.textContent = traduire("Envoi à Labguru…");
      try {
        const r = await demanderLabguru({ action: "envoyer_boite", boite: b.id, empreinte: plan.empreinte });
        const modifications = lien.checked ? Object.entries(r.liens || {}).filter(([t]) => etat.tubes[t] && !etat.tubes[t].lien_cle)
          .map(([tube, lien_cle]) => ({ tube, lien_cle })) : [];
        corps.replaceChildren(h("p", { role: "status" }, "La boîte est dans Labguru."),
          h("div", { class: "actions" }, h("a", { href: r.lien, target: "_blank", rel: "noopener" }, "Ouvrir dans Labguru")));
        if (modifications.length) await agir("modifier_tubes", { modifications });
      } catch (e) { message(e.message, true); lire(); }
    } }, plan.labguru ? "Compléter la boîte dans Labguru" : "Créer la boîte dans Labguru");
    corps.replaceChildren(...[
      h("p", {}, h("strong", {}, texteBrut(plan.nom)), texteBrut(` · ${plan.format}`)),
      rien ? h("p", { role: "status" }, "Tous les tubes de cette boîte sont déjà dans Labguru.")
        : h("p", { class: "aide" }, plan.labguru ? "Cette boîte existe déjà dans Labguru. Seuls les tubes ci-dessous y seront ajoutés."
          : "Une nouvelle boîte sera créée dans Labguru, visible par votre équipe, avec ces tubes à la même place. Cryothèque ne pourra pas l'effacer."),
      plan.homonyme ? h("p", { class: "alerte-urgence" }, "Une autre boîte porte déjà ce nom dans Labguru.", " ",
        h("a", { href: plan.homonyme, target: "_blank", rel: "noopener" }, "Ouvrir dans Labguru")) : null,
      plan.occupees.length ? h("p", { class: "alerte-urgence" }, "Ces places portent un autre tube dans Labguru, elles sont laissées telles quelles :", " ",
        texteBrut(plan.occupees.join(" · "))) : null,
      vus.length ? h("div", { class: "apercu-labguru" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Position", "Tube", "Type", "Quantité"].map((c) => h("th", {}, c)))),
        h("tbody", {}, vus.map((t) => h("tr", {}, [t.position, t.nom, t.type, t.quantite].map((v) => h("td", {}, texteBrut(v || "")))))))) : null,
      plan.tubes.length > vus.length ? h("p", { class: "aide" }, texteBrut(`+ ${plan.tubes.length - vus.length}`)) : null,
      vus.length ? h("p", { class: "aide" }, "Labguru range chaque tube sous une fiche : Cryothèque utilise une fiche commune des consommables, « Échantillons (Cryothèque) », créée au premier envoi.") : null,
      vus.length ? h("label", { class: "coche-sans-demande" }, lien, h("span", {}, "Garder le lien Labguru dans la fiche des tubes qui n'en ont pas")) : null,
      h("div", { class: "actions" }, rien ? h("a", { href: plan.lien, target: "_blank", rel: "noopener" }, "Ouvrir dans Labguru") : envoyer),
    ].filter(Boolean));
  };
  d.replaceChildren(h("div", { class: "entete-labguru" }, h("h3", {}, "Envoyer la boîte dans Labguru"),
    h("button", { type: "button", class: "fermer", "aria-label": "Fermer", title: "Fermer", onclick: fermer }, "✕")), corps);
  d.oncancel = null;
  lire();
  d.showModal();
}

$("labguru").addEventListener("click", () => ouvrirConfiguration("labguru"));
setTimeout(chargerLabguru, 2500);
