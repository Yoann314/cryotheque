/**
 * Premiers pas : l'écran d'un inventaire encore vide. Trois questions (le laboratoire, ce qu'il conserve, son premier
 * appareil), puis la même liste de types tout prêts reste disponible dans Configuration › Types d'échantillons.
 */
"use strict";

const ACTIVITES = {
  animal: ["Animaux et tissus", "Organes, coupes, sérums"],
  moleculaire: ["Biologie moléculaire", "ADN, ARN, plasmides, amorces"],
  culture: ["Culture cellulaire", "Lignées, organoïdes, virus"],
  microbiologie: ["Microbiologie", "Bactéries, levures, champignons"],
  proteines: ["Protéines", "Lysats, protéines purifiées, anticorps"],
  clinique: ["Patients, biobanque", "Sang, biopsies, plasma codés"],
  plantes: ["Plantes", "Graines, feuilles, racines"],
  terrain: ["Terrain, environnement", "Eau, sol, sédiments"],
};
let typesPrets = null;
const lireTypesPrets = async () => (typesPrets = await appel("/api/calcul", { calcul: "types_prets", parametres: {} }));

/** L'inventaire n'a encore ni appareil ni tube, et personne n'a demandé à voir la pièce vide. */
const departAttendu = () => !etat.appareils.length && !Object.keys(etat.boites).length && !ui.departPasse;

/** Enregistre les réponses données ; rend faux si l'enregistrement a échoué. */
async function enregistrerDepart(d) {
  const personnes = d.personnes.split(",").map((x) => x.trim()).filter(Boolean);
  const nouvelles = personnes.filter((p) => !(etat.configuration.tags || []).some((t) => t.nom.toLowerCase() === p.toLowerCase()));
  const nom = d.nom.trim(), profils = [...d.profils].sort();
  const change = (nom && nom !== etat.nom) || nouvelles.length || (profils.length && String(profils) !== d.enregistres);
  if (!change) return true;
  const r = await agir("premiers_pas", { nom, personnes: nouvelles.join(","), profils: profils.join(",") });
  if (!r?.applique) return false;
  d.enregistres = String(profils);
  return true;
}

function dessinerDepart() {
  const d = ui.depart ||= { nom: /^(Mon inventaire|My inventory)$/.test(etat.nom) ? "" : etat.nom,
    personnes: (etat.configuration.tags || []).filter((t) => estPersonne(t.categorie)).map((t) => t.nom).join(", "), profils: new Set(), enregistres: "" };
  if (!typesPrets) lireTypesPrets().then(() => { if (ui.depart === d && departAttendu()) dessiner(); }, () => {});
  const suite = (ensuite) => async (e) => {
    const boutons = e.currentTarget.closest(".depart").querySelectorAll("button");
    boutons.forEach((b) => { b.disabled = true; });
    const fait = await enregistrerDepart(d);
    boutons.forEach((b) => { b.disabled = false; });
    if (fait) ensuite();
  };
  const etape = (n, titre, aide, ...contenu) => h("section", { class: "bloc depart-etape" },
    h("h3", {}, h("i", {}, String(n)), titre), aide ? h("p", { class: "aide" }, aide) : null, contenu);
  const choix = (id) => h("button", { type: "button", class: "depart-choix", "aria-pressed": String(d.profils.has(id)),
    onclick: (e) => {
      if (d.profils.has(id)) d.profils.delete(id); else d.profils.add(id);
      e.currentTarget.setAttribute("aria-pressed", String(d.profils.has(id)));
      resumer();
    } }, h("span", { class: "depart-icone" }, iconeInterface(typesPrets?.profils.find((p) => p.id === id)?.icone || ICONES_ACTIVITES[id])),
    h("span", {}, h("strong", {}, ACTIVITES[id][0]), h("small", {}, ACTIVITES[id][1])));
  const resume = h("p", { class: "aide depart-resume", "aria-live": "polite" });
  const resumer = () => {
    const ids = new Set((typesPrets?.profils || []).filter((p) => d.profils.has(p.id)).flatMap((p) => p.types));
    const noms = ids.size ? typesPrets.types.filter((t) => ids.has(t.id)).map((t) => t.nom) : etat.configuration.types.filter((t) => t.champs.length).map((t) => t.nom);
    resume.textContent = `${traduire("Types d'échantillons proposés :")} ${noms.map(termeFourni).join(" · ")}`;
  };
  resumer();
  const page = h("div", { class: "page depart" },
    h("div", { class: "depart-entete" }, h("img", { src: "logo.png", alt: "", width: 72, height: 72 }),
      h("div", {}, h("h2", {}, "Installons votre cryothèque"),
        h("p", { class: "aide" }, "Trois réponses, une minute. Rien n'est obligatoire, et tout se change ensuite dans Configuration."))),
    etape(1, "Votre laboratoire", null, h("div", { class: "depart-champs" },
      champ("Nom", h("input", { value: d.nom, maxlength: 80, placeholder: "ex. Équipe Curie", oninput: (e) => { d.nom = e.target.value; } })),
      champ("Qui y range des échantillons ?", h("input", { value: d.personnes, placeholder: "Alice, Bob, Chloé", oninput: (e) => { d.personnes = e.target.value; } })))),
    etape(2, "Que conservez-vous ?", "Un ou plusieurs choix. Chacun prépare les champs utiles : organe et génotype, passage, résistance…",
      h("div", { class: "depart-grille" }, Object.keys(ACTIVITES).map(choix)), resume),
    etape(3, "Votre premier appareil", null, h("div", { class: "depart-grille deux" },
      h("button", { type: "button", class: "depart-choix phare", onclick: suite(() => window.ouvrirNouvelAppareil?.()) }, h("span", { class: "depart-icone" }, iconeInterface("❄")),
        h("span", {}, h("strong", {}, "Décrire un appareil"), h("small", {}, "Congélateur, frigo ou cuve d'azote : ses étages, ses racks, ses tiroirs."))),
      h("button", { type: "button", class: "depart-choix", onclick: suite(() => window.CryoImport?.ouvrir()) }, h("span", { class: "depart-icone" }, iconeInterface("📥")),
        h("span", {}, h("strong", {}, "J'ai déjà une liste dans Excel"), h("small", {}, "Les boîtes et les tubes sont lus, puis vérifiés avec vous."))))),
    h("p", { class: "depart-pied" }, suiviCopies?.possible === false ? null : h("button", { type: "button", class: "discret", onclick: () => ouvrirConfiguration("sauvegarde") }, "Reprendre une sauvegarde"),
      h("button", { type: "button", class: "discret", onclick: suite(() => { ui.departPasse = true; dessiner(); }) }, "Plus tard : voir la pièce vide")));
  montrerPage(page);
}
const ICONES_ACTIVITES = { animal: "🐭", moleculaire: "🧬", culture: "🧫", microbiologie: "🦠", proteines: "⚗", clinique: "🩸", plantes: "🌱", terrain: "🏞" };

/** Configuration › Types d'échantillons : ajouter un type déjà écrit, avec ses champs. */
async function dialogueTypesPrets() {
  const { types } = await lireTypesPrets(), absents = types.filter((t) => !t.present);
  if (!absents.length) return message("Tous les types tout prêts sont déjà dans votre inventaire.");
  dialogueReglage("Types tout prêts", "Ajouter à l'inventaire", async (_v, f) => {
    const choisis = [...f.querySelectorAll("input:checked")].map((i) => i.value);
    return choisis.length ? agir("installer_types", { types: choisis.join(",") }) : message("Cochez au moins un type.", true);
  }, h("ul", { class: "types-prets" }, absents.map((t) => h("li", {}, h("label", {}, h("input", { type: "checkbox", value: t.id }),
    h("span", {}, h("strong", {}, terme(t.nom)), h("small", {}, texteBrut(t.champs.map(termeFourni).join(" · ")))))))));
}

/** Combien de tubes portent ce type : un type utilisé se renomme, mais ne se retire pas. */
const tubesDuType = (nom) => Object.values(etat.tubes).filter((t) => t.type === nom).length;
const nombreTubesType = (ty) => { const n = tubesDuType(ty.nom); return n ? `${n} tube(s)` : ""; };
const menuType = (ty) => plusDActions(ty.nom, () => {
  const n = tubesDuType(ty.nom);
  return [["✏ Renommer…", () => dialogueReglage("Renommer le type", "Renommer", (v) => agir("renommer_type", { type: ty.nom, nom: v.nom }),
    champ("Nom", h("input", { name: "nom", required: true, maxlength: 80, value: termeFourni(ty.nom) })))],
  n ? null : ["🗑 Retirer de la liste", () => agir("supprimer_type", { type: ty.nom }), { classe: "danger" }]];
});
