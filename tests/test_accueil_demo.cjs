// L'écran d'accueil de la démonstration et de la tournée : au moins deux secondes, puis il s'en va, quel que soit le premier prêt
// (le programme ou la page).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("outils/site_demo/demo.js", "utf8");

/** `suite` : [instant, "page" ou "programme"]. Rend l'instant où l'accueil disparaît, ou null s'il reste. */
function ouvrir(suite, tournee) {
  let maintenant = 0, moteur, dessiner, accueil = null, parti = null;
  const minuteurs = [];
  const element = () => ({ style: {}, setAttribute() {}, append() {}, classList: { contains: () => false, add() {} },
    remove() { if (accueil === this) { accueil = null; parti = maintenant; } } });
  const fenetre = { fetch() {}, open() {}, CryoTournee: tournee };
  vm.runInNewContext(source, { window: fenetre, navigator: { language: "fr" }, performance: { now: () => maintenant }, console, URL, Map, Promise, JSON,
    location: { href: "https://demo.test/", origin: "https://demo.test" }, Response: class {}, Image: class {}, Request: class {},
    Worker: class { constructor() { moteur = this; } postMessage() {} },
    setTimeout: (f, ms) => minuteurs.push([maintenant + ms, f]),
    document: { createElement: element, head: { append() {} }, body: { append: (x) => { accueil = x; } },
      addEventListener: (nom, f) => { if (nom === "DOMContentLoaded") dessiner = f; } } });
  const faits = { page: () => dessiner(), programme: () => moteur.onmessage({ data: { id: 1, statut: 200 } }) };
  for (const [quand, quoi] of suite) minuteurs.push([quand, faits[quoi]]);
  while (minuteurs.length) {
    minuteurs.sort((a, b) => a[0] - b[0]);
    const [quand, faire] = minuteurs.shift();
    maintenant = Math.max(maintenant, quand);
    faire();
  }
  return accueil ? null : parti;
}

for (const tournee of [undefined, { fiche: { nom: "Labo" }, gestes: () => [] }]) {
  assert.equal(ouvrir([[300, "page"], [900, "programme"]], tournee), 2000);        // tout est prêt avant : le logo se voit quand même
  assert.equal(ouvrir([[300, "page"], [7000, "programme"], [8000, "programme"]], tournee), 7000);
  assert.equal(ouvrir([[900, "programme"], [1200, "page"]], tournee), 2000);
  assert.notEqual(ouvrir([[4100, "programme"], [4600, "page"]], tournee), null);   // le programme répond avant que la page soit construite
  assert.equal(ouvrir([[300, "page"]], tournee), null);
}
console.log("accueil de la démonstration : ok");
