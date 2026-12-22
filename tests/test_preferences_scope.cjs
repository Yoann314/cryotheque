/* Vérifie que le même navigateur ne partage ni file hors ligne ni préférences entre scopes. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("interface/preferences.js", "utf8");
const donnees = new Map();
donnees.set("cryotheque-actions-en-attente", "ancienne file non qualifiée");

function stockagePour(inventaire, utilisateur) {
  class Storage {
    getItem(cle) { return donnees.has(cle) ? donnees.get(cle) : null; }
    setItem(cle, valeur) { donnees.set(String(cle), String(valeur)); }
    removeItem(cle) { donnees.delete(String(cle)); }
    key(index) { return [...donnees.keys()][index] ?? null; }
    get length() { return donnees.size; }
  }
  const localStorage = new Storage();
  const document = { querySelector(selecteur) {
    if (selecteur === 'meta[name="inventaire"]') return { content: inventaire };
    if (selecteur === 'meta[name="contexte-utilisateur"]') return { content: utilisateur };
    return null;
  } };
  vm.runInNewContext(source, { Storage, window: { localStorage }, document });
  return localStorage;
}

const alphaAlice = stockagePour("inventaire-A", "utilisateur-A");
assert.equal(alphaAlice.getItem("cryotheque-actions-en-attente"), null);
alphaAlice.setItem("cryotheque-actions-en-attente", JSON.stringify([{ id: "op-A" }]));
alphaAlice.setItem("cryotheque-salle", "Salle A");
assert.equal(alphaAlice.getItem("cryotheque-actions-en-attente"), '[{"id":"op-A"}]');

const betaAlice = stockagePour("inventaire-B", "utilisateur-A");
assert.equal(betaAlice.getItem("cryotheque-actions-en-attente"), null);
assert.equal(betaAlice.getItem("cryotheque-salle"), null);
betaAlice.setItem("cryotheque-actions-en-attente", "B");

const alphaBob = stockagePour("inventaire-A", "utilisateur-B");
assert.equal(alphaBob.getItem("cryotheque-actions-en-attente"), null);
assert.equal(alphaAlice.getItem("cryotheque-actions-en-attente"), '[{"id":"op-A"}]');

const alphaAliceAgain = stockagePour("inventaire-A", "utilisateur-A");
assert.equal(alphaAliceAgain.getItem("cryotheque-actions-en-attente"), '[{"id":"op-A"}]');
alphaAliceAgain.clear();
assert.equal(alphaAliceAgain.getItem("cryotheque-actions-en-attente"), null);
assert.equal(betaAlice.getItem("cryotheque-actions-en-attente"), "B");

const sansContexte = stockagePour("__INVENTAIRE_ID__", "__CONTEXTE_UTILISATEUR__");
sansContexte.setItem("cryotheque-actions-en-attente", "non-scopée");
const pageSuivanteSansContexte = stockagePour("__INVENTAIRE_ID__", "__CONTEXTE_UTILISATEUR__");
assert.equal(pageSuivanteSansContexte.getItem("cryotheque-actions-en-attente"), null);

const traduire = vm.runInNewContext(fs.readFileSync("interface/langues.js", "utf8") + "\ntraduire", {
  navigator: { language: "en" }, localStorage: alphaAlice, window: {},
  document: { documentElement: {}, querySelectorAll: () => [], getElementById: () => null },
});
assert.match(traduire("Une autre modification a eu lieu. Impossible d’annuler ou de rétablir sans écraser des données."), /undo or redo/);
assert.match(traduire("Le tube TU42 a changé depuis son affichage. Vérifiez la cellule."), /Tube TU42 has changed/);
assert.match(traduire("Les vues partagées dépassent la taille d’une cellule Excel. Réduisez le nombre de colonnes ou de vues."), /Excel cell/);
