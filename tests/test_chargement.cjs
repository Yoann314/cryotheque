// La page se recharge deux fois quand un fichier manque, puis propose de réessayer ; un chargement complet remet le compte à zéro.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("interface/chargement.js", "utf8");
class HTMLScriptElement {}
class HTMLLinkElement {}
const memoire = new Map();

function ouvrir(manque) {
  const ecouteurs = {}, ajouts = [];
  let recharges = 0;
  const element = () => ({ style: {}, setAttribute() {}, append(...x) { this.contenu = x; } });
  const contexte = {
    HTMLScriptElement, HTMLLinkElement, console: { error() {} }, navigator: { language: "fr-FR" }, location: { reload: () => { recharges += 1; } },
    sessionStorage: { getItem: (k) => memoire.get(k) ?? null, setItem: (k, v) => memoire.set(k, String(v)) },
    addEventListener: (nom, f) => { ecouteurs[nom] = f; }, setTimeout: (f) => f(),
    document: { createElement: element, body: { append: (x) => ajouts.push(x) } },
  };
  vm.runInNewContext(source, contexte);
  ecouteurs.error({ target: { src: "image.png" } });          // une image manquante n'empêche pas de travailler
  if (manque) ecouteurs.error({ target: Object.assign(new HTMLScriptElement(), { src: "app.js" }) });
  ecouteurs.load();
  return { recharges, ajouts };
}

assert.deepEqual([ouvrir(true), ouvrir(true)].map((x) => [x.recharges, x.ajouts.length]), [[1, 0], [1, 0]]);
const troisieme = ouvrir(true);
assert.equal(troisieme.recharges, 0);
assert.match(troisieme.ajouts[0].contenu[0], /pas arrivée en entier/);
troisieme.ajouts[0].contenu[1].onclick();
assert.equal(ouvrir(true).recharges, 1);
const complet = ouvrir(false);
assert.deepEqual([complet.recharges, complet.ajouts.length], [0, 0]);
assert.equal(memoire.get("rechargements-de-page"), "0");
console.log("chargement : ok");
