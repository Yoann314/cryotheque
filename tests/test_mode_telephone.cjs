// Le clavier d'une tablette réduit la fenêtre : la version de la page ne change pas sous la saisie.
const assert = require("node:assert"), fs = require("node:fs"), vm = require("node:vm");
const ecoute = {}, classes = new Set(), minuteries = [], media = { matches: false, addEventListener() {} };
let dessins = 0, champ = null;
const memoire = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v), removeItem: (k) => m.delete(k) }; };
const document = {
  visibilityState: "visible",
  documentElement: { classList: { toggle: (c, oui) => (oui ? classes.add(c) : classes.delete(c)), contains: (c) => classes.has(c) } },
  get activeElement() { return { matches: () => Boolean(champ) }; },
  addEventListener: (nom, f, o) => { if (!(o?.once && ecoute[nom]?.length)) (ecoute[nom] ||= []).push(f); },
};
const fenetre = { matchMedia: () => media, addEventListener: document.addEventListener };
vm.runInNewContext(fs.readFileSync("interface/mode-telephone.js", "utf8"), { window: fenetre, document, localStorage: memoire(), sessionStorage: memoire(),
  etat: {}, dessiner: () => dessins++, setTimeout: (f) => minuteries.push(f) });
const taille = (petite) => { media.matches = petite; ecoute.resize.forEach((f) => f()); };

champ = true;
taille(true);
assert.deepEqual([fenetre.enTelephone(), classes.has("telephone"), dessins], [false, false, 0]);
taille(false);                      // le clavier se referme : rien n'a bougé
champ = null;
ecoute.focusout.forEach((f) => f()); minuteries.splice(0).forEach((f) => f());
assert.deepEqual([fenetre.enTelephone(), dessins], [false, 0]);
taille(true);                       // une vraie réduction, sans saisie
assert.deepEqual([fenetre.enTelephone(), classes.has("telephone"), dessins], [true, true, 1]);
