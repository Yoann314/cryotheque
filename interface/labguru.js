"use strict";
// Labguru (CLÉ à l'Inserm) : boîtes reliées et comparées dans les deux sens, tubes notés dans une expérience.

let suiviLabguru = null;
let labguruOccupe = false;
let liaisonDemandee = false;
let serveurLabguru = "";
let boitesLabguru = null;       // dernière recherche : { cherche, elements, total, complete }

const hoteLabguru = (adresse) => String(adresse || "").replace(/^https?:\/\//, "");
const demanderLabguru = (corps) => appel("/api/labguru", { langue: langueCryo, ...corps });

function configLabguru() {
  const zone = h("div", { class: "page page-labguru", id: "page-labguru" });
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
  const page = (...contenu) => {
    const vue = pageReglage("Labguru", "Une boîte reliée existe dans Cryothèque et dans Labguru (CLÉ à l'Inserm). Un changement fait d'un côté se reporte de l'autre quand vous synchronisez.", null, ...contenu);
    vue.querySelector("h2").replaceChildren(h("img", { class: "logo-labguru", src: "labguru.svg", alt: "" }), "Labguru");
    zone.replaceChildren(vue);
  };
  if (!s) return page(vide("Chargement…"));
  if (!s.possible) return page(vide(s.raison === "demo" ? "La démo en ligne ne se relie pas à Labguru. Téléchargez Cryothèque pour l'utiliser."
    : "Labguru se règle sur l'ordinateur qui fait tourner Cryothèque."));
  if (!s.relie) return page(cartePage("Relier votre Labguru", null, formulaireLabguru(s)));
  page(etatPage("✓", "bon", texteBrut(`${traduire("Relié à")} ${hoteLabguru(s.serveur)}`), "Pour noter des tubes dans une expérience : ouvrez une boîte, cochez les tubes, puis « Noter dans Labguru ».",
    plusDActions(texteBrut("Labguru").valeur, () => [["Oublier le jeton", async () => {
      if (await confirmer("Oublier le jeton ?", ["Les boîtes reliées le restent. Il faudra coller un nouveau jeton pour synchroniser."], "Oublier")) agirLabguru({ action: "oublier" });
    }, { classe: "danger" }]])),
  cartePage("Boîtes reliées", null, boitesReliees()),
  h("div", { class: "page-duo" },
    cartePage("Envoyer une boîte de Cryothèque", null, relierUneBoite()),
    cartePage("Importer une boîte de Labguru", null,
      listeLabguru("boites", boitesLabguru, (r) => { boitesLabguru = r; }, (x) => {
        const id = Object.entries(s.pont?.boites || {}).find(([b, l]) => l.id === x.id && etat.boites[b])?.[0];
        return id ? h("button", { type: "button", onclick: () => boiteLabguru(etat.boites[id]) }, "Comparer")
          : h("button", { type: "button", onclick: (ev) => importerBoiteLabguru(x, ev.currentTarget) }, "Importer…");
      }))));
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
    ui.importation.labguru = x.id;      // une fois enregistrée, la boîte reste reliée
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
  /** Sans remplacer le lien d'un tube relié à son jumeau de Labguru : l'expérience se lit aussi dans la fiche. */
  const garderLien = (plan, partout) => {
    const modifications = tubes.filter((t) => etat.tubes[t.id] && (partout ? etat.tubes[t.id].lien_cle !== plan.lien : !etat.tubes[t.id].lien_cle)).map((t) => ({ tube: t.id, lien_cle: plan.lien }));
    return modifications.length ? agir("modifier_tubes", { modifications }) : null;
  };
  const montrerPlan = (plan, x) => {
    const ajouter = h("button", { class: "principal", disabled: plan.deja_note || null, onclick: async () => {
      ajouter.disabled = true;
      try {
        const r = await demanderLabguru({ action: "ecrire", experience: plan.experience, tubes: tubes.map((t) => t.id), empreinte: plan.empreinte });
        fermer();
        await garderLien(plan, false);
        relirePontLabguru(true);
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
      h("div", { class: "actions" }, ajouter,
        h("button", { type: "button", onclick: () => { fermer(); garderLien(plan, true); } }, "Garder seulement le lien"),
        h("button", { type: "button", onclick: choisir }, "Autre expérience")),
    ].filter(Boolean));
  };
  d.replaceChildren(h("div", { class: "entete-labguru" }, h("h3", {}, "Noter dans Labguru"),
    h("button", { type: "button", class: "fermer", "aria-label": "Fermer", title: "Fermer", onclick: fermer }, "✕")), corps);
  d.oncancel = null;
  choisir();
  d.showModal();
}

/** Une boîte et sa jumelle dans Labguru : ce qui diffère, dans quel sens l'écrire, puis les deux d'accord. */
function boiteLabguru(b, labguru = null) {
  const d = $("dialogue"), corps = h("div", { class: "pont-labguru" });
  const fermer = () => d.close();
  const nomBoite = etat.boites[b.id]?.contenu || b.contenu;
  let choix = {}, lieu = null, fiche = "", numero = 0, bilan = null;
  d.classList.add("dialogue-labguru", "dialogue-pont");
  d.addEventListener("close", () => { numero++; d.classList.remove("dialogue-labguru", "dialogue-pont"); }, { once: true });
  const attendre = (texte) => corps.replaceChildren(h("p", { class: "attente-labguru", role: "status" }, texte));

  const comparer = async () => {
    const mien = ++numero;
    attendre("Comparaison avec Labguru…");
    try {
      const plan = await demanderLabguru({ action: "comparer", boite: b.id, ...(labguru ? { labguru } : {}) });
      if (mien !== numero) return;
      choix = Object.fromEntries(plan.lignes.map((x) => [x.cle, x.defaut]));
      lieu = plan.lieu;
      montrer(plan);
      relirePontLabguru(true);
    } catch (e) {
      if (mien === numero) corps.replaceChildren(h("p", { class: "alerte-urgence", role: "alert" }, e.message, e.details?.length ? texteBrut(` (${e.details.join(" · ")})`) : null),
        h("div", { class: "actions" }, h("button", { onclick: comparer }, "Réessayer"), labguru ? h("button", { onclick: choisir }, "Choisir une autre boîte") : null));
    }
  };

  const choisir = () => corps.replaceChildren(
    h("p", { class: "aide" }, "Quelle boîte de Labguru est la même que celle-ci ? Rien n'est écrit avant la comparaison."),
    listeLabguru("boites", null, null, (x) => h("button", { type: "button", onclick: () => { labguru = x.id; comparer(); } }, "Comparer")),
    h("div", { class: "actions" }, h("button", { onclick: () => { labguru = null; comparer(); } }, "Retour")));

  const synchroniser = async (plan, bouton) => {
    bouton.disabled = true;
    bouton.textContent = traduire("Synchronisation…");
    try {
      const f = await demanderLabguru({ action: "synchroniser", boite: b.id, empreinte: plan.empreinte, choix, lieu, fiche: fichesLabguru.find((x) => x.nom === fiche),
        ...(labguru ? { labguru } : {}) });
      labguru = null;
      const recu = !f.recevoir || await agir("recevoir_labguru", f.recevoir);
      bilan = recu ? { envoyes: f.envoyes, recus: f.recus, refus: f.refus.length } : null;
    } catch (e) { message(e.message, true); }
    if (d.open) comparer();
  };

  const montrer = (plan) => {
    const ouvrir = plan.lien ? h("a", { class: "bouton-lien", href: plan.lien, target: "_blank", rel: "noopener noreferrer" }, "Ouvrir dans Labguru", texteBrut(" ↗")) : null;
    const bouton = h("button", { class: "principal", onclick: () => synchroniser(plan, bouton) });
    const resume = h("p", { class: "resume-pont", role: "status" });
    const compter = () => {
      const vers = (sens) => plan.lignes.filter((x) => choix[x.cle] === sens).length;
      const [ici, la, reste] = [vers("ici"), vers("la"), vers("")];
      const range = lieu !== plan.lieu;
      bouton.disabled = !(ici || la || range || plan.a_creer || !plan.reliee);
      bouton.textContent = traduire(plan.a_creer ? "Créer la boîte dans Labguru" : plan.reliee || ici || la ? "Synchroniser" : "Relier ces deux boîtes");
      resume.replaceChildren(...[ici && `${ici} → Labguru`, la && `${la} → Cryothèque`, reste && `${reste} ${traduire(reste > 1 ? "laissés tels quels" : "laissé tel quel")}`]
        .filter(Boolean).map((x) => h("span", {}, texteBrut(x))));
    };
    const rangees = plan.lignes.map((x) => ligneDuPont(x, choix, compter));
    const tout = (sens) => h("button", { type: "button", onclick: () => {
      plan.lignes.forEach((x) => { if (x.choix.includes(sens)) choix[x.cle] = sens; });
      rangees.forEach((r) => r.actualiser());
      compter();
    } }, sens === "ici" ? "Cryothèque a raison partout" : "Labguru a raison partout");
    const sansFiche = plan.lignes.some((x) => x.genre === "nouveau_ici" && !x.fiche);
    compter();
    corps.replaceChildren(...[
      bilan ? h("p", { class: "bilan-pont", role: "status" }, h("strong", {}, "C'est fait."), " ", texteBrut(`${bilan.envoyes} → Labguru · ${bilan.recus} → Cryothèque`),
        bilan.refus ? h("span", { class: "alerte-urgence" }, "Certaines places sont déjà prises dans Labguru : ces lignes restent à régler.") : null) : null,
      plan.perdue ? h("p", { class: "alerte-urgence" }, "La boîte reliée n'existe plus dans Labguru.") : null,
      plan.a_creer ? h("div", { class: "depart-pont" },
        h("p", {}, "Cette boîte n'est pas encore dans Labguru. Elle y sera créée avec ses tubes à la même place, visible par votre équipe, et restera reliée à celle-ci."),
        plan.homonymes.map((x) => h("p", { class: "alerte-urgence" }, "Une boîte porte déjà ce nom dans Labguru.", " ",
          h("button", { type: "button", onclick: () => { labguru = x.id; comparer(); } }, "Comparer avec elle"))),
        h("button", { type: "button", class: "lien-discret", onclick: choisir }, "Elle existe déjà dans Labguru sous un autre nom…"))
        : !plan.lignes.length ? h("p", { class: "accord-pont", role: "status" }, h("span", { "aria-hidden": "true" }, texteBrut("✓ ")), "Les deux boîtes sont d'accord.", " ",
          texteBrut(`${plan.pareils} `), plan.pareils > 1 ? "tubes identiques" : "tube identique")
          : h("p", { class: "aide" }, texteBrut(`${plan.pareils} `), plan.pareils > 1 ? "tubes identiques" : "tube identique", ". ",
            "La flèche dit où écrire. Ce qui n'a changé que d'un côté est déjà choisi ; le reste attend votre décision."),
      plan.lignes.length > 3 && !plan.a_creer && plan.lignes.some((x) => !x.defaut) ? h("div", { class: "tout-pont" }, tout("ici"), tout("la")) : null,
      plan.lignes.length ? h("div", { class: "apercu-labguru table-pont" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Place"), h("th", {}, texteBrut("Cryothèque")), h("th", { class: "sens-pont", "aria-label": "Sens" }), h("th", {}, texteBrut("Labguru")))),
        h("tbody", {}, rangees))) : null,
      h("div", { class: "reglages-pont" }, choixLieuLabguru(lieu, (v) => { lieu = v; compter(); }),
        sansFiche ? choixFicheLabguru(fiche, (v) => { fiche = v; }) : null),
      resume,
      h("div", { class: "actions" }, bouton, ouvrir,
        plan.reliee ? h("button", { type: "button", onclick: async () => {
          if (!(await confirmerSansFermer("Séparer ces deux boîtes ?", "Elles restent toutes les deux, mais ne se compareront plus. Vous pourrez les relier de nouveau."))) return;
          suiviLabguru.pont = await demanderLabguru({ action: "separer", boite: b.id });
          d.close();
          dessiner();
        } }, "Séparer") : null),
    ].flat().filter(Boolean));
  };
  /** Une question dans le dialogue déjà ouvert : « confirmer » le remplacerait. */
  const confirmerSansFermer = (titre, texte) => new Promise((repondre) => {
    const avant = [...corps.childNodes];
    const finir = (oui) => { corps.replaceChildren(...avant); repondre(oui); };
    corps.replaceChildren(h("h4", {}, titre), h("p", {}, texte), h("div", { class: "actions" },
      h("button", { class: "principal", onclick: () => finir(true) }, "Séparer"), h("button", { onclick: () => finir(false) }, "Annuler")));
  });
  d.replaceChildren(h("div", { class: "entete-labguru" }, h("h3", {}, h("img", { class: "logo-labguru", src: "labguru.svg", alt: "Labguru" }), " ", texteBrut(nomBoite)),
    h("button", { type: "button", class: "fermer", "aria-label": "Fermer", title: "Fermer", onclick: fermer }, "✕")), corps);
  d.oncancel = null;
  comparer();
  d.showModal();
}

const ETATS_LABGURU = { consomme: "Consommé", supprime: "Supprimé", epuise: "Épuisé", jete: "Jeté", perdu: "Perdu", corbeille: "Dans la corbeille" };

/** Une différence : ce qu'il y a ici, ce qu'il y a dans Labguru, et la flèche entre les deux. */
function ligneDuPont(x, choix, change) {
  const tube = (...suite) => [h("strong", {}, texteBrut(x.nom)), ...suite.filter(Boolean).map((v) => h("small", {}, v))];
  const rien = h("span", { class: "rien-pont" }, texteBrut("—"));
  const etatTube = (vers) => h("em", {}, x.genre.startsWith("deplace") || x.etat === "ailleurs" ? ["Rangé ailleurs", texteBrut(vers ? ` : ${vers}` : "")] : ETATS_LABGURU[x.etat] || x.etat);
  const champ = { nom: "Nom", rang: "Place", quantite: "Quantité" }[x.champ];
  const [ici, la, versLa, versIci] = {
    boite: () => [[texteBrut(x.ici)], [texteBrut(x.la)], "Renommer dans Labguru", "Renommer ici"],
    champ: () => [[x.champ === "nom" ? null : h("strong", {}, texteBrut(x.nom)), h("span", {}, texteBrut(x.ici || "—"))], [h("span", {}, texteBrut(x.la || "—"))],
      "Corriger Labguru", "Corriger ici"],
    nouveau_ici: () => [tube(x.ici && texteBrut(x.ici)), [x.fiche ? h("small", {}, "Fiche", texteBrut(` : ${x.fiche}`)) : rien], "Ajouter à Labguru", ""],
    nouveau_la: () => [[x.etat === "sans_place" ? h("small", {}, "Sans place dans Labguru : première place libre ici") : rien], tube(x.la && texteBrut(x.la), x.fiche && texteBrut(x.fiche)), "", "Ajouter ici"],
    parti_la: () => [tube(), [etatTube(x.la)], "Remettre dans Labguru", "Marquer épuisé ici"],
    parti_ici: () => [[etatTube("")], tube(), "Marquer consommé", "Recréer ici"],
    deplace_ici: () => [x.vers ? [etatTube(x.etat)] : tube(), x.vers ? tube() : [etatTube("")], "Déplacer dans Labguru", ""],
    deplace_la: () => [x.place && x.vers && etat.tubes[x.tube]?.boite !== x.vers ? tube() : [etatTube(etat.boites[etat.tubes[x.tube]?.boite]?.contenu || "")], [etatTube(etat.boites[x.vers]?.contenu || "")], "Remettre dans Labguru", "Déplacer ici"],
  }[x.genre]();
  const fleche = (sens, signe, titre) => x.choix.includes(sens) ? h("button", { type: "button", "data-sens": sens, title: titre, "aria-label": titre,
    onclick: () => { choix[x.cle] = choix[x.cle] === sens ? "" : sens; ligne.actualiser(); change(); } }, texteBrut(signe)) : h("span", {});
  const boutons = h("div", { class: "fleches-pont", role: "group" }, fleche("la", "←", versIci), fleche("ici", "→", versLa));
  const phrase = h("small", { class: "phrase-pont" });
  const ligne = h("tr", {}, h("td", {}, texteBrut(x.genre === "boite" ? "" : x.place || "—"), champ && x.champ !== "rang" || x.genre === "boite" ? h("small", {}, x.genre === "boite" ? "Boîte" : champ) : null),
    h("td", { class: "cote-ici" }, ici), h("td", { class: "sens-pont" }, h("div", {}, boutons, phrase)), h("td", { class: "cote-la" }, la));
  ligne.actualiser = () => {
    const sens = choix[x.cle];
    ligne.dataset.sens = sens;
    boutons.querySelectorAll("button").forEach((o) => o.setAttribute("aria-pressed", String(o.dataset.sens === sens)));
    phrase.textContent = traduire(sens === "ici" ? versLa : sens === "la" ? versIci : x.etat === "meme_place" ? "Est-ce le même tube ?" : x.defaut ? "Ne rien faire" : "À décider");
  };
  ligne.actualiser();
  return ligne;
}

let lieuxLabguru = null, fichesLabguru = [];

/** Où la boîte se trouve dans Labguru : la liste arrive après l'écran. */
function choixLieuLabguru(valeur, change) {
  const liste = h("select", { onchange: (e) => change(Number(e.target.value) || null) });
  const remplir = () => liste.replaceChildren(h("option", { value: "" }, "Sans lieu"),
    ...(lieuxLabguru || []).map((x) => h("option", { value: x.id, selected: x.id === valeur || null }, texteBrut(x.nom))));
  remplir();
  if (!lieuxLabguru) demanderLabguru({ action: "lieux" }).then((r) => { lieuxLabguru = r; remplir(); }).catch(() => {});
  return h("label", {}, h("span", {}, "Lieu dans Labguru"), liste);
}

/** Labguru range chaque tube sous une fiche. Du même nom si elle existe ; sinon celle-ci. */
function choixFicheLabguru(valeur, change) {
  const noms = h("datalist", { id: "fiches-labguru" });
  const remplir = () => noms.replaceChildren(...fichesLabguru.map((x) => h("option", { value: x.nom })));
  remplir();
  if (!fichesLabguru.length) demanderLabguru({ action: "fiches" }).then((r) => { fichesLabguru = r; remplir(); }).catch(() => {});
  return h("label", { title: "Labguru range chaque tube sous une fiche (anticorps, plasmide, consommable…). Un tube du même nom qu'une fiche s'y range seul ; les autres vont sous celle-ci." },
    h("span", {}, "Fiche des nouveaux tubes"), h("input", { list: "fiches-labguru", value: valeur, autocomplete: "off", placeholder: "Échantillons (Cryothèque)",
      oninput: (e) => change(e.target.value.trim()) }), noms);
}

// --- L'état du pont, dans les fiches

let revisionPont = null;

/** Relu sur l'ordinateur, sans interroger Labguru, quand l'inventaire a changé. */
async function relirePontLabguru(force = false) {
  if (!labguruRelie() || (!force && revisionPont === etat?.revision)) return;
  revisionPont = etat?.revision;
  try {
    suiviLabguru.pont = await demanderLabguru({ action: "suivre" });
    const bande = document.getElementById("bande-labguru");
    if (bande && ui.boite && etat.boites[ui.boite]) bande.replaceWith(bandeLabguru(etat.boites[ui.boite]));
    const zone = document.getElementById("boites-reliees");
    if (zone) zone.replaceWith(boitesReliees());
  } catch { /* le prochain passage relira */ }
}

const lienBoiteLabguru = (id) => suiviLabguru?.pont?.boites?.[id];

function etatDuPont(x) {
  if (x.changes) return h("span", { class: "etat-pont a-envoyer" }, texteBrut(`${x.changes} `), x.changes > 1 ? "changements à synchroniser" : "changement à synchroniser",
    x.reste ? [texteBrut(` · ${x.reste} `), "à décider"] : null);
  if (x.reste) return h("span", { class: "etat-pont a-decider" }, texteBrut(`${x.reste} `), "à décider");
  return h("span", { class: "etat-pont d-accord" }, "D'accord", texteBrut(` · ${window.formaterDateLocale(x.vu.slice(0, 10))}`));
}

/** Fiche d'une boîte : reliée ou non, et ce qui attend. */
function bandeLabguru(b) {
  if (etat.configuration?.gabarits_boites?.find((g) => g.id === b.gabarit)?.genre !== "grille") return null;
  if (!suiviLabguru) {      // première fiche ouverte : l'état de la liaison se lit en arrière-plan
    if (!liaisonDemandee) { liaisonDemandee = true; chargerLabguru().then(() => { if (suiviLabguru && ui.boite) dessinerFiche(); }); }
    return null;
  }
  if (!labguruRelie()) return !suiviLabguru.possible && suiviLabguru.raison !== "demo" ? null : h("div", { id: "bande-labguru", class: "bande-labguru a-relier" },
    h("button", { type: "button", title: "Relier Cryothèque à Labguru", onclick: () => document.getElementById("labguru").click() },
      h("img", { class: "logo-labguru", src: "labguru.svg", alt: "" }), "Relier à Labguru"));
  relirePontLabguru();
  const x = lienBoiteLabguru(b.id);
  return h("div", { id: "bande-labguru", class: "bande-labguru" },
    h("img", { class: "logo-labguru", src: "labguru.svg", alt: "Labguru" }),
    x ? etatDuPont(x) : h("span", { class: "etat-pont" }, "Pas encore dans Labguru"),
    h("button", { type: "button", onclick: () => boiteLabguru(b) }, x ? "Comparer" : "Relier…"),
    x ? h("a", { href: x.lien, target: "_blank", rel: "noopener noreferrer", title: "Ouvrir dans Labguru", "aria-label": "Ouvrir dans Labguru" }, texteBrut("↗")) : null);
}

/** Fiche d'un tube : les expériences où il est noté. */
function experiencesLabguru(t) {
  const notees = suiviLabguru?.pont?.experiences?.[t.id] || [];
  return notees.length ? h("div", { class: "experiences-labguru" }, h("strong", {}, "Noté dans Labguru"),
    notees.map((x) => h("a", { href: x.lien, target: "_blank", rel: "noopener noreferrer" }, texteBrut(`${x.titre} · ${window.formaterDateLocale(x.date)} ↗`)))) : null;
}

/** Page Labguru : toutes les boîtes reliées, et leur mise d'accord d'un seul geste. */
function boitesReliees() {
  const reliees = Object.entries(suiviLabguru?.pont?.boites || {}).filter(([id]) => etat.boites[id]);
  const suites = {};
  const tout = h("button", { class: "principal", onclick: async () => {
    tout.disabled = true;
    let changees = 0, pannes = 0;
    for (const [id] of reliees) {
      suites[id].replaceChildren(h("span", { class: "etat-pont" }, "Synchronisation…"));
      try {
        const f = await demanderLabguru({ action: "synchroniser", boite: id, auto: true });
        if (f.recevoir && !(await agir("recevoir_labguru", f.recevoir))) throw new Error("Cette boîte n'a pas pu être mise à jour ici.");
        const plan = await demanderLabguru({ action: "comparer", boite: id });
        changees += f.envoyes + f.recus;
        suites[id].replaceChildren(plan.lignes.length ? h("span", { class: "etat-pont a-decider" }, texteBrut(`${plan.lignes.length} `), "à décider") : h("span", { class: "etat-pont d-accord" }, "D'accord"));
      } catch (e) {
        pannes++;
        suites[id].replaceChildren(h("span", { class: "etat-pont a-decider", title: traduire(e.message) }, "Échec"));
        if (e.code === "LABGURU_REFUSE") { message(e.message, true); break; }
      }
    }
    message(pannes ? "Certaines boîtes n'ont pas pu être synchronisées." : changees ? "Les boîtes reliées sont synchronisées." : "Rien n'avait changé.", Boolean(pannes));
    tout.disabled = false;
    relirePontLabguru(true);
  } }, "Tout synchroniser");
  return h("div", { id: "boites-reliees" }, reliees.length ? [
    h("ul", { class: "liste-copies liste-pont" }, reliees.map(([id, x]) => h("li", {},
      h("span", {}, h("b", {}, texteBrut(etat.boites[id].contenu)), h("small", {}, texteBrut(etat.boites[id].adresse))),
      suites[id] = h("span", { class: "suite-pont" }, etatDuPont(x)),
      h("button", { type: "button", onclick: () => boiteLabguru(etat.boites[id]) }, "Comparer"),
      h("a", { href: x.lien, target: "_blank", rel: "noopener noreferrer", title: "Ouvrir dans Labguru", "aria-label": "Ouvrir dans Labguru" }, texteBrut("↗"))))),
    h("div", { class: "actions" }, tout),
    h("p", { class: "aide" }, "Écrit seulement ce qui n'a changé que d'un côté. Un tube disparu ou changé des deux côtés attend toujours votre décision."),
  ] : h("p", {}, "Aucune boîte reliée pour l'instant."));
}

/** Relier une boîte d'ici sans quitter la page. */
function relierUneBoite() {
  const grilles = new Set((etat.configuration?.gabarits_boites || []).filter((g) => g.genre === "grille").map((g) => g.id));
  const libres = Object.values(etat.boites).filter((b) => grilles.has(b.gabarit) && !lienBoiteLabguru(b.id));
  const parNom = new Map(libres.map((b) => [`${b.contenu} · ${b.adresse}`, b]));
  const champBoite = h("input", { list: "boites-a-relier", autocomplete: "off", placeholder: "Nom ou adresse de la boîte", "aria-label": "Boîte de Cryothèque à relier",
    oninput: (e) => { const b = parNom.get(e.target.value); if (b) { e.target.value = ""; boiteLabguru(b); } } });
  return h("div", { class: "recherche-labguru" }, champBoite, h("datalist", { id: "boites-a-relier" }, [...parNom.keys()].map((nom) => h("option", { value: nom }))));
}

$("labguru").addEventListener("click", () => ouvrirConfiguration("labguru"));
setTimeout(chargerLabguru, 2500);
