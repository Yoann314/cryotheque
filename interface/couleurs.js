/* Couleur libre : pastille « + » et petit sélecteur (carré de nuances, teinte, code hexadécimal). */
const HEXA = /^#[0-9a-f]{6}$/i;

/** Teinte d'un bouchon : un nom de la palette du classeur, ou une couleur libre « #rrggbb ». */
function teinteBouchon(nom) {
  return (typeof etat !== "undefined" && etat?.bouchons?.[nom]) || (HEXA.test(nom || "") ? nom : "");
}

/** Les couleurs qu'on distingue d'un coup d'œil : les autres restent possibles par le « + ». */
const BOUCHONS_COURANTS = [/^(rouge|red)$/i, /^orange$/i, /^(jaune|yellow)$/i, /^(vert|green)$/i, /^(bleu|blue)$/i, /^(violet|purple)$/i, /^(blanc|white)$/i, /^(noir|black)$/i];

/** Couleurs à proposer : [nom, code], dans la langue des classeurs. La couleur en place y figure toujours. */
function bouchonsProposes(actuel = "") {
  const tous = (etat?.bouchons_proposes || Object.keys(etat?.bouchons || {})).filter((nom) => !HEXA.test(nom));
  const courants = BOUCHONS_COURANTS.map((re) => tous.find((nom) => re.test(nom))).filter(Boolean);
  const noms = courants.length >= 5 ? courants : tous.slice(0, 8);
  if (actuel && teinteBouchon(actuel) && !noms.includes(actuel)) noms.push(actuel);
  return noms.map((nom) => [nom, teinteBouchon(nom)]);
}

/** Nom d'une couleur de bouchon de la palette d'après son code ; à défaut, le code lui-même. */
function nomBouchon(hex) {
  if (!hex) return "";
  return Object.entries(etat?.bouchons || {}).find(([, h]) => h.toLowerCase() === String(hex).toLowerCase())?.[0] || hex;
}

function hexVersTsv(hex) {
  const [r, v, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, v, b), d = max - Math.min(r, v, b);
  const t = !d ? 0 : max === r ? ((v - b) / d + 6) % 6 : max === v ? (b - r) / d + 2 : (r - v) / d + 4;
  return [t * 60, max ? d / max : 0, max];
}

function tsvVersHex([t, s, v]) {
  const canal = (n) => {
    const k = (n + t / 60) % 6;
    return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))).toString(16).padStart(2, "0");
  };
  return `#${canal(5)}${canal(3)}${canal(1)}`;
}

let fermerCouleurOuverte = null;

/**
 * Ouvre le sélecteur près de « ancre ». `apercu(hex)` suit le geste ; `valider(hex)` reçoit la
 * couleur retenue ; `annuler()` est appelé si l'on renonce (Échap ou clic ailleurs).
 */
function ouvrirCouleur(ancre, valeur, { apercu = () => {}, valider = () => {}, annuler = () => {} } = {}) {
  fermerCouleurOuverte?.();
  let tsv = hexVersTsv(HEXA.test(valeur || "") ? valeur : "#3b82f6");
  const point = h("i", { class: "couleur-point" });
  const carre = h("div", { class: "couleur-carre", tabindex: "0", role: "slider", "aria-label": "Saturation et luminosité" }, point);
  const teinte = h("input", { type: "range", class: "couleur-teinte", min: 0, max: 360, step: 1, "aria-label": "Teinte" });
  const code = h("input", { type: "text", class: "couleur-code", maxlength: 7, spellcheck: "false", "aria-label": "Code de la couleur" });
  const echantillon = h("i", { class: "couleur-echantillon" });
  const fermer = () => {
    panneau.remove(); fermerCouleurOuverte = null;
    document.removeEventListener("pointerdown", dehors, true);
    ancre.setAttribute?.("aria-expanded", "false");
  };
  const renoncer = () => { fermer(); annuler(); };
  const retenir = () => { const hex = tsvVersHex(tsv); fermer(); valider(hex); ancre.focus?.(); };
  const dehors = (e) => { if (!panneau.contains(e.target)) renoncer(); };
  const montrer = (saisie = false) => {
    const hex = tsvVersHex(tsv);
    carre.style.setProperty("--teinte", `hsl(${tsv[0]} 100% 50%)`);
    carre.setAttribute("aria-valuetext", hex);
    point.style.left = `${tsv[1] * 100}%`; point.style.top = `${(1 - tsv[2]) * 100}%`;
    point.style.background = echantillon.style.background = hex;
    teinte.value = tsv[0];
    if (!saisie) code.value = hex;
  };
  const changer = (nouvelle, saisie) => { tsv = nouvelle; montrer(saisie); apercu(tsvVersHex(tsv)); };
  const borner = (n) => Math.max(0, Math.min(1, n));
  const viser = (e) => {
    const r = carre.getBoundingClientRect();
    changer([tsv[0], borner((e.clientX - r.left) / r.width), 1 - borner((e.clientY - r.top) / r.height)]);
  };
  carre.addEventListener("pointerdown", (e) => { e.preventDefault(); carre.focus(); carre.setPointerCapture(e.pointerId); viser(e); });
  carre.addEventListener("pointermove", (e) => { if (carre.hasPointerCapture(e.pointerId)) viser(e); });
  carre.addEventListener("keydown", (e) => {
    const pas = { ArrowLeft: [-.02, 0], ArrowRight: [.02, 0], ArrowUp: [0, .02], ArrowDown: [0, -.02] }[e.key];
    if (!pas) return;
    e.preventDefault(); changer([tsv[0], borner(tsv[1] + pas[0]), borner(tsv[2] + pas[1])]);
  });
  teinte.addEventListener("input", () => changer([Number(teinte.value), tsv[1], tsv[2]]));
  code.addEventListener("input", () => {
    const hex = code.value.trim().replace(/^#?/, "#");
    const bon = HEXA.test(hex);
    code.classList.toggle("invalide", !bon);
    if (bon) changer(hexVersTsv(hex), true);
  });
  // La pipette n'existe que dans certains navigateurs.
  const pipette = window.EyeDropper ? h("button", { type: "button", class: "couleur-pipette", title: "Prélever une couleur à l'écran",
    onclick: () => new window.EyeDropper().open().then((r) => changer(hexVersTsv(r.sRGBHex))).catch(() => {}) }, traduire("Pipette")) : null;
  const panneau = h("div", { class: "choix-couleur", role: "dialog", "aria-label": "Autre couleur",
    onkeydown: (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); renoncer(); ancre.focus?.(); }
      if (e.key === "Enter" && e.target.tagName !== "BUTTON") { e.preventDefault(); e.stopPropagation(); retenir(); }
    } },
    carre, teinte, h("div", { class: "couleur-ligne" }, echantillon, code, pipette),
    h("div", { class: "couleur-ligne" }, h("button", { type: "button", class: "principal", onclick: retenir }, "Choisir"),
      h("button", { type: "button", onclick: renoncer }, "Annuler")));
  // Dans un dialogue modal, le panneau doit vivre dans ce dialogue pour rester au premier plan.
  (ancre.closest?.("dialog[open]") || document.body).append(panneau);
  const r = ancre.getBoundingClientRect(), p = panneau.getBoundingClientRect();
  const x = Math.max(8, Math.min(innerWidth - p.width - 8, r.left - 8));
  const y = r.bottom + 8 + p.height > innerHeight ? Math.max(8, r.top - p.height - 8) : r.bottom + 8;
  panneau.style.left = `${x}px`; panneau.style.top = `${y}px`;
  // Un dialogue transformé ou flouté déplace l'origine des éléments fixes : on corrige l'écart.
  const q = panneau.getBoundingClientRect();
  panneau.style.left = `${2 * x - q.left}px`; panneau.style.top = `${2 * y - q.top}px`;
  montrer();
  ancre.setAttribute?.("aria-expanded", "true");
  document.addEventListener("pointerdown", dehors, true);
  fermerCouleurOuverte = renoncer;
  carre.focus({ preventScroll: true });
}

/** Bouton rond « + » qui ouvre le sélecteur. `lire()` donne la couleur de départ. */
function boutonAutreCouleur(lire, suites) {
  const bouton = h("button", { type: "button", class: "nuance-plus", title: "Autre couleur", "aria-label": "Autre couleur",
    "aria-haspopup": "dialog", "aria-expanded": "false",
    onclick: (e) => { e.preventDefault(); e.stopPropagation(); ouvrirCouleur(bouton, lire(), suites); } }, texteBrut("+"));
  return bouton;
}

/**
 * Fin d'un nuancier à boutons radio : la pastille de la couleur libre (cachée tant qu'il n'y en a
 * pas) et le « + ». Le champ envoyé garde le même nom que les autres pastilles.
 */
function couleurLibre(nom, valeur, connues, { apercu, change } = {}) {
  const v = String(valeur || "");
  let courante = HEXA.test(v) && !connues.some((c) => String(c).toLowerCase() === v.toLowerCase()) ? v : "";
  const radio = h("input", { type: "radio", name: nom, value: courante || "#888888", checked: courante ? true : null,
    disabled: courante ? null : true, "aria-label": "Couleur personnalisée", onchange: () => change?.(radio.value) });
  const rond = h("span", { style: `--nuance:${courante || "transparent"}` });
  const pastille = h("label", { class: "nuance nuance-perso", title: courante || "Couleur personnalisée", hidden: !courante }, radio, rond);
  const montrer = (hex) => {
    pastille.hidden = !hex; radio.disabled = !hex;
    if (hex) { radio.value = hex; pastille.title = hex; rond.style.setProperty("--nuance", hex); }
  };
  let avant = null;   // la pastille cochée au moment d'ouvrir, à rétablir si l'on renonce
  const cochee = () => pastille.parentElement?.querySelector('input[type="radio"]:checked');
  return [pastille, boutonAutreCouleur(() => { avant = cochee(); return courante || (HEXA.test(avant?.value || "") ? avant.value : teinteBouchon(avant?.value)); }, {
    apercu: (hex) => { montrer(hex); radio.checked = true; apercu?.(hex); },
    valider: (hex) => {
      courante = hex; montrer(hex); radio.checked = true;
      radio.dispatchEvent(new Event("input", { bubbles: true }));
      radio.dispatchEvent(new Event("change", { bubbles: true }));
    },
    annuler: () => {
      montrer(courante);
      if (avant) avant.checked = true; else radio.checked = false;
      apercu?.(avant?.value || "");
    },
  })];
}
