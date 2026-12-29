/* Exercice des interactions de la façade sans serveur ni navigateur graphique. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class Element {
  constructor(tag, attrs = {}, children = []) {
    this.tag = tag; this.attrs = attrs; this.children = []; this.parent = null; this.style = {};
    this.append(...children);
  }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(name, callback) { this.attrs[`on${name}`] = callback; }
  append(...children) {
    for (const child of children.flat(Infinity)) {
      if (child == null || child === false) continue;
      if (child instanceof Element) child.parent = this;
      this.children.push(child);
    }
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  showModal() { this.open = true; }
  close() { this.open = false; }
  cloneNode() {
    const copie = new Element(this.tag, { ...this.attrs }, this.children.map((x) => x instanceof Element ? x.cloneNode(true) : x));
    return Object.assign(copie, { innerHTML: this.innerHTML });
  }
  replaceWith(other) {
    const index = this.parent.children.indexOf(this);
    this.parent.children[index] = other; other.parent = this.parent;
  }
  querySelector(selector) {
    return this.all().find((node) => selector.startsWith(".") &&
      (node.attrs.class || "").split(/\s+/).includes(selector.slice(1))) || null;
  }
  all() { return [this, ...this.children.filter((c) => c instanceof Element).flatMap((c) => c.all())]; }
  text() { return this.children.map((c) => c instanceof Element ? c.text() : String(c)).join(""); }
}
const h = (tag, attrs, ...children) => new Element(tag, attrs, children);
const champ = (label, field) => h("label", {}, label, field);
const app = fs.readFileSync("interface/app.js", "utf8");
const impression = app.slice(app.indexOf("function placesParTiroir(a)"), app.indexOf("function planTiroirs(a)"));
const dialogue = new Element("dialog");
const temperaturesRecues = [];
const imprimerPlan = vm.runInNewContext(impression + "\nimprimerPlanPorte", {
  h, texteBrut: (s) => s, traduire: (s) => s, objetsParAdresse: () => new Map(), plateauDe: () => null, titreBloc: (bloc) => bloc.titre[0], terme: (s) => s,
  document: { createElement: () => ({ getContext: () => ({ measureText: (mot) => ({ width: mot.length * 55 }) }) }) }, $: () => dialogue, imprimer: () => {},
  afficherTemperature: (temperature) => { temperaturesRecues.push(temperature); return "−4 °F"; },
  etat: { boites: { B1: { contenu: "Échantillon alpha" }, B2: { contenu: "Échantillon bêta" } } },
  Math, Array,
});
const places = Array.from({ length: 24 }, (_, i) => ({ adresse: `FRIGO-1-1-${i + 1}`,
  boite: i === 0 ? "B1" : i === 23 ? "B2" : null }));
const appareil = { nom: "Frigo", temperature: "−20 °C", genre: "tiroirs", boites: 2, places: 24,
  rangees_tiroirs: [[{ numero: 1, largeur: 2, couches: 3 }]],
  blocs: [{ lignes: [{ groupes: [places] }] }] };
imprimerPlan(appareil);
const feuille = dialogue.all().find((e) => e.attrs.class === "plan-porte");
assert.ok(dialogue.open);
assert.equal(feuille.all().filter((e) => e.attrs.class === "porte-rangee").length, 1);
assert.equal(feuille.all().filter((e) => e.attrs.class === "porte-couche").length, 3);
assert.equal(feuille.all().filter((e) => (e.attrs.class || "").startsWith("porte-case")).length, 24);
assert.match(feuille.text(), /Échantillon alpha/);
assert.match(feuille.text(), /Échantillon bêta/);
assert.match(dialogue.text(), /−4 °F/);
assert.deepEqual(temperaturesRecues, ["−20 °C"]);
assert.match(feuille.text(), /Niveau 3/);
const blocs = [1, 2].map((n) => ({ titre: ["Étage " + n], entetes: [],
  lignes: [1, 2].map((t) => ({ libelle: "T" + t, groupes: [[]] })) }));
imprimerPlan({ ...appareil, genre: "vertical", blocs, etages: [] });
const porte = dialogue.all().find((e) => e.attrs.class === "plan-porte").text();
assert.ok(porte.indexOf("Étage 2") < porte.indexOf("Étage 1"));
assert.ok(porte.indexOf("T2") < porte.indexOf("T1"));
assert.equal(blocs[0].titre[0], "Étage 1");
const codeIcones = app.slice(app.indexOf("const TRACES_ICONES ="), app.indexOf("function message("));
const brut = Symbol("texte brut");
const fabriquer = vm.runInNewContext(codeIcones + "\nh", {
  MARQUE_TEXTE_BRUT: brut,
  traduire: (s) => s === "🗑 Supprimer" ? "Remove" : s,
  document: { createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
    createTextNode: (s) => s }, Object,
});
const bouton = fabriquer("button", {}, "🗑 Supprimer");
assert.equal(bouton.all().filter((e) => e.tag === "svg").length, 1);
assert.equal(bouton.text(), "Remove");
const nomUtilisateur = fabriquer("button", {}, { [brut]: true, valeur: "🗑 Nom personnel" });
assert.equal(nomUtilisateur.text(), "🗑 Nom personnel");
assert.equal(nomUtilisateur.all().filter((e) => e.tag === "svg").length, 0);
const vue3d = fs.readFileSync("interface/vue3d.js", "utf8");
(async () => {
const { decrireAppareil } = await import(require("node:url").pathToFileURL("interface/3d/objets/plan-appareil.js"));
const paillettes = { id: "AZ", nom: "Azote", genre: "azote", type: "Cuve d’azote", temperature: "-196 °C",
  description: {}, racks: [{ id: "R1", etage: 1, position: 1 }, { id: "R2", etage: 1, position: 2 }],
  blocs: [{ titre: ["Canister 1"], entetes: ["Portoir 1", "Portoir 2"], lignes: [
    { libelle: "Niveau 1", groupes: [[{ adresse: "AZ-1-1-1-1" }], [{ adresse: "AZ-1-2-1-1" }]] },
    { libelle: "Niveau 2", groupes: [[{ adresse: "AZ-1-1-2-1" }], [{ adresse: "AZ-1-2-2-1" }]] },
  ] }] };
const cuve = decrireAppareil(paillettes);
assert.equal(cuve.azote, true);
const portoirs = cuve.etages.flatMap((e) => e.racks);
assert.equal(portoirs.length, 2);
assert.notEqual(portoirs[0].z, portoirs[1].z);
assert.ok(portoirs.every((r) => r.tiroirs.length === 2));
for (const r of portoirs) {
  const centreX = r.x + r.largeur / 2 - cuve.largeur / 2;
  const centreZ = r.z - r.profondeur / 2 + cuve.profondeur / 2;
  assert.ok(Math.hypot(centreX, centreZ) + Math.hypot(r.largeur, r.profondeur) / 2 < cuve.largeur / 2);
  assert.ok(Math.hypot(centreX + cuve.largeur / 2 - cuve.etages[0].centreX,
    centreZ - cuve.profondeur / 2 - cuve.etages[0].centreZ) + Math.hypot(r.largeur, r.profondeur) / 2
    < cuve.etages[0].rayonCanister);
}
const deuxCanisters = decrireAppareil({ ...paillettes, blocs: [paillettes.blocs[0],
  { ...paillettes.blocs[0], titre: ["Canister 2"] }] });
const [premier, second] = deuxCanisters.etages;
assert.ok(Math.hypot(premier.centreX - second.centreX, premier.centreZ - second.centreZ)
  > premier.rayonCanister + second.rayonCanister, "Les canisters ne se chevauchent pas");
const geometrie = vue3d.slice(vue3d.indexOf("function sortieTiroir(r, d)"), vue3d.indexOf("function niveau()"));
const { sortieTiroir, retraitTiroir, ecartCouches } = vm.runInNewContext(geometrie + "\n({ sortieTiroir, retraitTiroir, ecartCouches })",
  { PAS_PLACE: 1, ECLAT_COUCHE: 0.42, Math });
for (const profondeur of [1, 4, 10]) for (const recul of [0, -30]) {
  const tiroir = { fixe: true, profondeur, zBase: recul, tiroirs: [{ couches: 4 }] }, d = { k: 10, porteP: 5 };
  for (let i = 0; i <= 100; i++) {
    const ouverture = i / 100;
    if (ecartCouches(ouverture, tiroir, 4, d) > 0)
      assert.ok(sortieTiroir(tiroir, d) * ouverture >= retraitTiroir(tiroir, d) + profondeur - 1e-9,
        "Les niveaux ne doivent pas se relever à l'intérieur du frigo");
  }
  assert.ok(ecartCouches(1, tiroir, 4, d) > 0);
}
process.stdout.write("Façade et plan imprimable : contrôles réussis.\n");
})().catch(err => { console.error(err); process.exitCode = 1; });
