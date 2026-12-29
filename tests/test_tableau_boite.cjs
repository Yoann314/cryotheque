/* Exerce le mini-tableur avec 150 tubes et vérifie que la frappe ne reconstruit pas la table. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class Element {
  constructor(tag, attrs = {}, children = []) {
    this.tag = tag; this.attrs = attrs || {}; this.children = []; this.textContent = "";
    this.value = this.attrs.value || ""; this.replaceCount = 0;
    this.style = { setProperty: (cle, v) => { this.style[cle] = v; } };
    this.append(...children);
  }
  append(...children) { this.children.push(...children.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false)); }
  replaceChildren(...children) { assert.ok(!children.includes(null), "replaceChildren afficherait le texte null"); this.replaceCount++; this.children = []; this.append(...children); }
  querySelector() { return this.cell || null; }
  querySelectorAll(tag) { return this.all().filter((e) => e.tag === tag); }
  getBoundingClientRect() { return { left: 0, top: 0, bottom: 20, width: 20, height: 20 }; }
  contains(e) { return this.all().includes(e); }
  remove() { corps.children = corps.children.filter((e) => e !== this); }
  focus() { this.focused = true; }
  showModal() {}
  close() {}
  setAttribute(key, value) { this.attrs[key] = value; }
  all() { return [this, ...this.children.filter((x) => x instanceof Element).flatMap((x) => x.all())]; }
  text() { return this.children.map((x) => x instanceof Element ? x.text() : String(x)).join(""); }
}
const corps = new Element("body");
const h = (tag, attrs, ...children) => new Element(tag, attrs, children);
const racine = process.cwd();
const source = fs.readFileSync(`${racine}/interface/tableau-boite.js`, "utf8");
const sourceModeles = fs.readFileSync(`${racine}/interface/modeles-tubes.js`, "utf8");
const memoire = new Map();
const donnees = {
  configuration: {
    types: [{ nom: "Organoïde", champs: [{ cle: "souche", libelle: "Souche", visible: true }] }],
    gabarits_boites: [{ id: "GB01", types_codes: ["TT01"] }], vues_colonnes_boites: [],
  },
  bouchons: { Bleu: "#2671B8", Rouge: "#C62828" },
};
const tubes = Array.from({ length: 150 }, (_, i) => ({
  id: `TU${i + 1}`, nom: `Tube ${i + 1}`, boite: "BX1", statut: "present", position: `A${i + 1}`,
  champs: { souche: `S${i + 1}` }, bouchon: "Bleu", precieux: false,
}));
const appels = [];
let annuler = false;
const nomModeleColonnes = vm.runInNewContext(sourceModeles + "\nnomModeleColonnes", {
  traduire: (s) => s, texteBrut: (s) => s, termeFourni: (s) => s,
});
const table = vm.runInNewContext(source + "\nwindow.CryoTableauBoite", {
  window: { dispatchEvent: (e) => assert.equal(e.type, "cryo-selection-tableau") },
  CustomEvent: class { constructor(type, { detail }) { this.type = type; this.detail = detail; } },
  localStorage: { getItem: (k) => memoire.get(k) || null, setItem: (k, v) => memoire.set(k, v) },
  texteBrut: (s) => s, termeFourni: (s) => s, libVariable: (s) => s, bouchonsProposes: () => Object.entries(donnees.bouchons), teinteBouchon: (nom) => donnees.bouchons[nom] || "", nomModeleColonnes, FormData: class { get() { return "Vue"; } }, document: { documentElement: { lang: "fr" }, body: corps, querySelector: () => null,
    addEventListener() {}, removeEventListener() {} }, innerWidth: 1280, innerHeight: 800, setInterval: () => 0, clearInterval() {}, CSS: { escape: (s) => s },
  requestAnimationFrame: () => {}, glissable: (e) => e, deposable: (e) => e, echangerTubes() {}, placerTubes() {}, ouvrirCouleur() {}, icone: () => new Element("i"), labguruRelie: () => false,
  ouvrirModelesTubes: (...args) => appels.push(["modeles", ...args]),
  etat: donnees, ui: {}, h, traduire: (s) => s, agir: async (...args) => { appels.push(args); if (annuler) return null; return { applique: true, resultat: "VC1" }; }, dessiner: () => {},
});
const racineTable = table.dessiner({ id: "BX1", positions: [{ texte: "A151" }], gabarit: "GB01" }, tubes);
const lignes = racineTable.all().filter((e) => e.tag === "tr" && String(e.attrs.class || "").includes("tableau-boite-ligne"));
assert.equal(lignes.length, 150);
assert.ok(racineTable.all().some((e) => e.attrs.placeholder === "Nouveau tube en A151…"));
// La ligne « Nouveau tube » propose la couleur du bouchon (celle du dernier tube) et range le tube avec.
const choixBouchon = racineTable.all().find((e) => e.attrs["aria-label"] === "Couleur du bouchon du nouveau tube");
assert.ok(choixBouchon);
const clic = { stopPropagation() {} };
/** Ouvre la palette d'une pastille, comme un clic, et rend ses nuances. */
const nuances = (pastille) => { pastille.attrs.onclick(clic); return corps.querySelectorAll("button"); };
assert.equal(nuances(choixBouchon).find((n) => n.attrs["aria-selected"] === "true").attrs.title, "Bleu");
choixBouchon.attrs.onclick(clic);
assert.equal(corps.children.length, 0, "Un second clic referme la palette");
// Plus d'épingle ni de barre de saisie à part : on écrit directement dans les cases.
assert.ok(!racineTable.all().some((e) => String(e.attrs["aria-label"] || "").startsWith("Épingler")));
assert.ok(!racineTable.all().some((e) => e.attrs.class === "tableau-boite-editeur"));
const tableauSortie = table.dessiner({ id: "BX_SORTIE", positions: [], gabarit: "GB01" }, tubes.slice(0, 4));
const ligne4 = tableauSortie.all().find((e) => e.attrs["data-tube"] === "TU4");
ligne4.all().find((e) => e.attrs["aria-label"] === "Sortir Tube 4").attrs.onclick();
assert.deepEqual(JSON.parse(JSON.stringify(appels.at(-1))), ["modifier_tubes", { modifications: [
  { tube: "TU4", statut: "sorti", attendu: { boite: "BX1", statut: "present" } },
] }]);
nuances(ligne4.all().find((e) => e.attrs["aria-label"] === "Couleur du bouchon"))
  .find((n) => n.attrs.title === "Rouge").attrs.onclick(clic);
assert.deepEqual(JSON.parse(JSON.stringify(appels.at(-1))), ["modifier_tubes", { modifications: [
  { tube: "TU4", bouchon: "Rouge", attendu: { boite: "BX1", statut: "present", bouchon: "Bleu" } },
] }]);
const caseNom = lignes[3].all().find((e) => e.attrs["data-cible"] === "TU4|nom");
assert.equal(caseNom.attrs.value, "Tube 4");
caseNom.attrs.onchange({ currentTarget: { value: "Tube renommé" } });
assert.equal(racineTable.replaceCount, 1, "Écrire dans une case ne reconstruit pas le tableau entier");
assert.deepEqual(JSON.parse(JSON.stringify(appels.at(-1))), ["modifier_tubes", { modifications: [
  { tube: "TU4", attendu: { boite: "BX1", statut: "present", nom: "Tube 4" }, nom: "Tube renommé" },
] }]);
memoire.set("cryotheque-tableau-boite:BX2", JSON.stringify({
  ordre: [], visibles: [], panneau: false, personnelles: [{ id: "p1", cleDonnee: "personal_p1", libelle: "Personnel" }],
}));
const tubesAvecDonneePerso = [{ ...tubes[0], id: "TUP1", champs: { personal_p1: "À conserver" } }];
const tableauPerso = table.dessiner({ id: "BX2", positions: [], gabarit: "GB01" }, tubesAvecDonneePerso);
tableauPerso.all().find((e) => e.attrs.class === "tableau-boite-colonnes-bouton").attrs.onclick();
tableauPerso.all().find((e) => e.attrs.class === "tableau-boite-supprimer-colonne").attrs.onclick();
const reglagesPerso = JSON.parse(memoire.get("cryotheque-tableau-boite:BX2"));
assert.deepEqual(reglagesPerso.personnelles, []);
assert.ok(reglagesPerso.masquees.includes("personal_p1"));
assert.equal(tubesAvecDonneePerso[0].champs.personal_p1, "À conserver", "Supprimer une colonne ne supprime pas ses valeurs");

const tableauZero = table.dessiner({ id: "BX_ZERO", positions: [], gabarit: "GB01" },
  [{ ...tubes[0], champs: { souche: 0 } }]);
const celluleZero = tableauZero.all().find((e) => e.tag === "input" && e.attrs["data-colonne"] === "souche");
assert.equal(String(celluleZero.attrs.value), "0", "Une valeur numérique nulle reste visible");

donnees.configuration.vues_colonnes_boites = [{ id: "VC1", nom: "Nom seulement", colonnes: ["nom"], ordre: ["nom"] }];
memoire.set("cryotheque-tableau-boite:BX3", JSON.stringify({ vueActive: "VC1" }));
const tableauVue = table.dessiner({ id: "BX3", positions: [], gabarit: "GB01" }, [tubes[0]]);
const entetesVue = tableauVue.all().filter((e) => e.attrs.class === "tableau-boite-tri-entete");
assert.equal(entetesVue.length, 3);   // « Dessus du tube » suit toujours le nom, tant qu'on ne le masque pas
assert.equal(entetesVue[0].text().replace(/[ ▲▼]/g, ""), "Pos");
assert.equal(entetesVue[1].text(), "Nom");
memoire.set("cryotheque-tableau-boite:BX_EXISTANTE", JSON.stringify({
  ordre: ["position", "nom", "souche"], visibles: ["nom", "souche"], sansDessus: true, vueActive: null,
  cellule: { tube: "nouveau", cle: "nom" },
}));
const tableauExistant = table.dessiner({ id: "BX_EXISTANTE", positions: [], gabarit: "GB01" }, [tubes[0]]);
assert.equal(tableauExistant.all().filter((e) => e.attrs.class === "tableau-boite-tri-entete").length, 3,
  "Le modèle choisi pour une boîte ne change pas les autres");

const element = (classe) => racineTable.all().find((e) => e.attrs.class === classe);
element("tableau-boite-nouveau-nom").attrs.onkeydown({
  key: "Enter", preventDefault() {}, currentTarget: { value: "Tube 151" },
});
assert.equal(appels.at(-1)[1].noms, "Tube 151");
assert.equal(appels.at(-1)[1].bouchon, "Bleu");
element("tableau-boite-colonnes-bouton").attrs.onclick();
racineTable.all().find((e) => e.tag === "button" && e.text() === "Nom seul").attrs.onclick();
assert.deepEqual(JSON.parse(memoire.get("cryotheque-tableau-boite:BX1")).visibles, ["nom"]);
assert.equal(racineTable.all().filter((e) => e.attrs.class === "tags-ligne").length, 150);
const poignees = racineTable.all().filter((e) => e.attrs.class === "poignee-colonne");
assert.equal(poignees.length, 2);
const cellules = [180, 230].map((offsetWidth) => ({ offsetWidth, style: {} }));
const grille = { rows: [{ cells: cellules }], style: {} };
const geste = { currentTarget: { closest: () => grille, setPointerCapture() {}, hasPointerCapture: () => true },
  clientX: 410, button: 0, pointerId: 1, preventDefault() {} };
poignees[1].attrs.onpointerdown(geste);
poignees[1].attrs.onpointermove({ ...geste, clientX: 495 });
poignees[1].attrs.onlostpointercapture();
assert.equal(cellules[0].style.width, "180px");
assert.equal(cellules[1].style.width, "315px");
assert.equal(JSON.parse(memoire.get("cryotheque-tableau-boite:BX1")).largeurs.nom, 315);
donnees.configuration.vues_colonnes_boites.push({ id: "VC2", nom: "Équipe", colonnes: ["nom", "perso:p2"],
  ordre: ["nom", "perso:p2"], definitions: [{ key: "personnel_p2", label: "Équipe" }] });
const tableauModele = table.dessiner({ id: "BX4", positions: [], gabarit: "GB01" }, [tubes[0]]);
tableauModele.all().find((e) => e.attrs.role === "radio" && e.text().startsWith("Équipe")).attrs.onclick();
assert.equal(JSON.parse(memoire.get("cryotheque-tableau-boite:BX4")).vueActive, "VC2");
assert.equal(JSON.parse(memoire.get("cryotheque-tableau-boite:BX1")).vueActive ?? null, null, "Un modèle reste attaché à sa boîte");
assert.ok(!tableauModele.all().some((e) => e.text() === "Enregistrer comme modèle…"));

async function verifierModelePersonnel() {
  const body = new Element("body");
  const operations = [];
  const contexte = { h, document: { body }, etat: donnees, lienFournisseur: () => null, plusDActions: () => null, traduire: (s) => s, texteBrut: (s) => s,
    agir: async (...args) => { operations.push(args); return { applique: true }; } };
  const sourceModeles = fs.readFileSync(`${racine}/interface/modeles-tubes.js`, "utf8");
  vm.runInNewContext(sourceModeles + "\nouvrirModelesTubes(prefill);", { ...contexte,
    prefill: donnees.configuration.vues_colonnes_boites[1] });
  const enregistrer = body.all().find((e) => e.tag === "button" && e.text() === "Enregistrer");
  await enregistrer.attrs.onclick();
  assert.equal(operations[0][0], "enregistrer_vue_colonnes_boite");
  assert.equal(operations[0][1].definitions[0].label, "Équipe");
}
verifierModelePersonnel().catch((e) => { console.error(e); process.exitCode = 1; });
process.stdout.write("Mini-tableur : 150 lignes, saisie dans les cases, suppression non destructive et vue partagée mémorisée.");
