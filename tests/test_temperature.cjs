/* Y19 : formatage français/anglais et conversion de saisie avec la préférence locale. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("interface/preferences.js", "utf8");
const donnees = new Map();
class Storage {
  getItem(cle) { return donnees.get(cle) ?? null; }
  setItem(cle, valeur) { donnees.set(String(cle), String(valeur)); }
  removeItem(cle) { donnees.delete(String(cle)); }
  key(index) { return [...donnees.keys()][index] ?? null; }
  get length() { return donnees.size; }
}
const localStorage = new Storage();
const document = { querySelector(selecteur) {
  if (selecteur === 'meta[name="inventaire"]') return { content: "inventaire-A" };
  if (selecteur === 'meta[name="contexte-utilisateur"]') return { content: "utilisateur-A" };
  return null;
} };
const window = { localStorage };
vm.runInNewContext(source, { Storage, window, document });
const temperature = window.CryoTemperature;

assert.equal(temperature.unite(), "C");
assert.equal(temperature.afficher("-80 °C", "fr"), "-80 °C");
localStorage.setItem("cryotheque-temperature-unit", "F");
assert.equal(temperature.afficher("-80 °C", "fr"), "-112 °F");
assert.equal(temperature.afficher("-196 °C (azote)", "fr"), "-320,8 °F (azote)");
assert.equal(temperature.afficher("-196 °C", "en"), "-320.8 °F");
assert.equal(temperature.versCelsius("-112 °F"), "-80 °C");
assert.equal(temperature.versCelsius("−320,8 °F (azote)"), "-196 °C (azote)");
assert.equal(temperature.versCelsius("-80 °C"), "-80 °C");
assert.equal(temperature.afficher("ambiante", "fr"), "ambiante");
assert.equal(temperature.afficher("+2,25 °C", "fr"), "+36,1 °F");
assert.equal(temperature.afficher("-80", "en"), "-112 °F");
assert.equal(temperature.afficher("Zone 4 °C", "en"), "Zone 39.2 °F");
assert.equal(temperature.versCelsius("32 °F"), "0 °C");
assert.equal(temperature.versCelsius("32 F"), "0 °C");
assert.equal(temperature.afficher(temperature.versCelsius("-80 C"), "fr"), "-112 °F");
assert.equal(temperature.afficher("Zone 4", "en"), "Zone 4");
assert.equal(temperature.afficher("-80 °C à -70 °C", "fr"), "-112 °F à -94 °F");
assert.equal(temperature.versCelsius("-112 °F to -94 °F"), "-80 °C to -70 °C");
assert.equal(temperature.versCelsius("Zone −320,8 °F", "C"), "Zone -196 °C");
const config = fs.readFileSync("interface/configuration.js", "utf8");
const sauvegarder = vm.runInNewContext(config.slice(config.indexOf("function formulaireAuto("),
  config.indexOf("/** Garde un <details>")) + "\nformulaireAuto", {
  h: (tag) => ({ addEventListener: (_, f) => { if (tag === "form") globalThis.changementTest = f; },
    reportValidity: () => true, elements: { temperature: { value: "36,1 °F" } } }),
  FormData: class { *[Symbol.iterator]() { yield ["temperature", "36,1 °F"]; yield ["nom", "A"]; } },
  document: {}, window, traduire: (s) => s, clearTimeout() {}, setTimeout: (f) => f(),
});
let soumis;
sauvegarder("appareil", (valeurs) => { soumis = valeurs; });
globalThis.changementTest({ target: { closest() {} } });
assert.equal(soumis.nom, "A");
assert.ok(!("temperature" in soumis), "Un renommage ne doit pas arrondir la température enregistrée");
