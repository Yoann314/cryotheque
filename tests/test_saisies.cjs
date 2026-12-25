// Ce qui est tapé survit au redessin de la page, sauf ce que le geste vient de traiter (interface/saisies.js).
const fs = require("fs"), vm = require("vm"), assert = require("assert");

class El {
  constructor(tag, attrs = {}, ...enfants) {
    Object.assign(this, { tagName: tag.toUpperCase(), attrs, type: attrs.type || (tag === "input" ? "text" : tag), name: attrs.name || "", id: attrs.id || "",
      value: attrs.value || "", checked: Boolean(attrs.checked), defaultValue: attrs.value || "", placeholder: "", dataset: {}, scrollTop: 0, scrollLeft: 0, open: false,
      nodeType: 1, enfants: [], parentElement: null, hidden: false, selectionStart: 0, selectionEnd: 0, classList: (attrs.class || "").split(" ").filter(Boolean) });
    this.append(...enfants);
  }
  append(...e) { for (const x of e) { this.enfants.push(x); x.parentElement = this; } }
  remplacer(...e) { for (const x of this.enfants) x.parentElement = null; this.enfants = []; this.append(...e); }
  get isConnected() { let e = this; while (e.parentElement) e = e.parentElement; return e === corps; }
  get textContent() { return this.attrs.texte || this.enfants.map((e) => e.textContent).join(""); }
  get firstChild() { return this.enfants[0]; }
  getAttribute(k) { return this.attrs[k] ?? null; }
  matches(s) { return s.split(",").map((x) => x.trim()).some((x) => (x[0] === "." ? this.classList.includes(x.slice(1)) : x.toUpperCase() === this.tagName)); }
  closest(s) { for (let e = this; e; e = e.parentElement) if (e.matches(s)) return e; return null; }
  contains(x) { for (let e = x; e; e = e.parentElement) if (e === this) return true; return false; }
  querySelectorAll(s) { return this.enfants.flatMap((e) => [...(e.matches(s) ? [e] : []), ...e.querySelectorAll(s)]); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  dispatchEvent(ev) { ev.target = this; for (const f of ecoutes[ev.type] || []) f(ev); this.recus = [...(this.recus || []), ev.type]; }
  focus() { contexte.document.activeElement = this; this.dispatchEvent({ type: "focusin" }); }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
}
const ecoutes = {}, messages = [];
const fiche = new El("aside", { id: "fiche" }), vue = new El("main", { id: "vue" }), menu = new El("button", {}), corps = new El("body", {}, menu, fiche, vue);
let temps = 0;
const contexte = {
  window: {}, ui: { boite: "BX1" }, PAGES_LECTURE: [], $: (id) => ({ fiche, vue })[id], CSS: { escape: (s) => s }, performance: { now: () => ++temps },
  Event: class { constructor(type) { this.type = type; } }, traduire: (s) => s, texteBrut: (s) => s, message: (s) => messages.push(s),
  document: { activeElement: corps, addEventListener: (t, f) => (ecoutes[t] ||= []).push(f), querySelector: () => null },
};
vm.runInNewContext(fs.readFileSync("interface/saisies.js", "utf8"), contexte);
const S = contexte.window.CryoSaisies;

/** La fiche telle que l'application la construit : une note, un formulaire, un volet, un tableau qui défile. */
const construire = ({ note = "", nom = "Plasmides" } = {}) => {
  const e = { note: new El("textarea", { name: "note", value: note }), garder: new El("button", { texte: "Enregistrer la note" }),
    nom: new El("input", { name: "nom", value: nom }), volume: new El("input", { name: "volume" }), valider: new El("button", {}),
    volet: new El("details", {}, new El("summary", { texte: "Numérotation 3" })), tableau: new El("div", { class: "defilement" }) };
  fiche.remplacer(new El("div", { class: "note-edition" }, e.note, e.garder), new El("form", {}, e.nom, e.volume, e.valider), e.volet, e.tableau);
  return e;
};
const geste = (el) => { el.dispatchEvent({ type: "pointerdown" }); el.dispatchEvent({ type: "click" }); };
const taper = (el, v) => { el.focus(); el.dispatchEvent({ type: "keydown" }); el.value = v; el.setSelectionRange(v.length, v.length); el.dispatchEvent({ type: "input" }); };
const redessiner = (mode, donnees) => { const r = S.relever(mode); const e = construire(donnees); S.remettre(r, mode); return e; };

// Un collègue enregistre, ou l'enregistrement est refusé : tout revient, curseur compris.
let e = construire();
taper(e.nom, "Plasmides 2027"); taper(e.note, "à trier");
e.nom.focus(); e.nom.setSelectionRange(4, 4);
e = redessiner("exterieur");
assert.deepEqual([e.nom.value, e.note.value, contexte.document.activeElement === e.nom, e.nom.selectionStart], ["Plasmides 2027", "à trier", true, 4]);
assert.ok(e.nom.recus.includes("input"), "l'application est prévenue du texte remis");
assert.deepEqual(messages, []);

// Le même champ a changé chez un collègue : la saisie reste, et on le dit.
e = redessiner("exterieur", { nom: "Plasmides d'Ada" });
assert.equal(e.nom.value, "Plasmides 2027");
assert.match(messages.pop(), /Plasmides d'Ada/);

// Enregistrer la note vide la note, sans toucher au formulaire ouvert à côté.
geste(e.garder); S.debutAction({ remarques: "à trier" });
e = redessiner("action", { note: "" });
assert.deepEqual([e.note.value, e.nom.value], ["", "Plasmides 2027"]);

// Valider le formulaire l'emporte en entier, même un nombre réécrit (« 0,5 » devient 0.5).
taper(e.volume, "0,5"); geste(e.valider); S.debutAction({ contenu: "Plasmides 2027", volume: 0.5 });
taper(e.note, "tapé pendant l'enregistrement");
e = redessiner("action", { nom: "Plasmides 2027" });
assert.deepEqual([e.nom.value, e.volume.value, e.note.value], ["Plasmides 2027", "", "tapé pendant l'enregistrement"]);

// Un geste ailleurs (menu, vue 3D) garde le texte ; un geste dans son bloc (Annuler) l'abandonne.
geste(menu); e = redessiner("geste");
assert.equal(e.note.value, "tapé pendant l'enregistrement");
geste(e.garder); e = redessiner("geste");
assert.equal(e.note.value, "");

// Volet ouvert à la main et défilement : gardés ; le chiffre du titre peut changer.
geste(e.volet.enfants[0]); e.volet.open = true; e.tableau.scrollTop = 240; e.tableau.dispatchEvent({ type: "scroll" });
geste(menu); e = redessiner("geste");
assert.deepEqual([e.volet.open, e.tableau.scrollTop], [true, 240]);

// Une autre boîte : rien ne la suit.
taper(e.note, "pour la première boîte"); geste(menu);
const releve = S.relever("exterieur"); contexte.ui.boite = "BX2"; e = construire(); S.remettre(releve, "exterieur");
assert.deepEqual([e.note.value, e.volet.open, e.tableau.scrollTop], ["", false, 0]);
console.log("ok");
