"use strict";
/* Codes-barres déjà collés par le fabricant ou le laboratoire (tubes à code 2D, étiquettes préimprimées) :
 * en associer un à un tube ou à une boîte, et lire le fichier d'un lecteur de rack. */

/** Associer un code : la douchette l'écrit et valide toute seule ; sinon la caméra, ou le clavier. */
function dialogueCode(objet) {
  const tube = Boolean(etat.tubes[objet.id]);
  const enregistrer = (code) => agir(tube ? "modifier_tube" : "modifier", { [tube ? "tube" : "boite"]: objet.id, code });
  const saisie = h("input", { name: "code", value: objet.code || "", autocomplete: "off", spellcheck: "false", maxlength: 80, placeholder: "Scannez ou tapez le code" });
  dialogueReglage(objet.code ? "Changer le code-barres" : "Associer un code-barres", "Enregistrer", (v) => enregistrer(v.code.trim()),
    h("p", {}, h("strong", {}, texteBrut(objet.nom || objet.contenu))), champ("Code-barres", saisie),
    h("p", { class: "aide" }, "Une douchette remplit la case toute seule. Ensuite, ce code retrouve l'objet dans la recherche et avec le scanner."),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { $("dialogue").close(); ouvrirScanner(async (code) => { if ((await enregistrer(code))?.applique) message("Code associé."); }); } }, "📷 Lire avec la caméra"),
      objet.code ? h("button", { type: "button", onclick: async () => { if ((await enregistrer(""))?.applique) $("dialogue").close(); } }, "Retirer le code") : null));
  saisie.select();
}

/** Dans une fiche : le code s'il y en a un, sinon de quoi en associer un. */
const ligneCode = (objet) => h("button", { type: "button", class: `lien-fournisseur${objet.code ? "" : " vide"} ligne-code`, title: "Changer le code-barres", onclick: () => dialogueCode(objet) },
  objet.code ? [iconeInterface("▥"), texteBrut(objet.code)] : ["＋ ", traduire("Code-barres")]);

const CONSTATS_SCAN = { ok: "à sa place", associe: "code associé", deplace: "changé de place", arrive: "venu d'une autre boîte", nouveau: "nouveau", illisible: "code illisible", manque: "manque", sorti: "noté sorti" };

/** Fichier d'un lecteur de rack, ou codes lus l'un après l'autre : aperçu sur le plan, puis un seul enregistrement. */
function ouvrirScanRack(b, fini = null) {
  const d = $("dialogue");
  let lu = null, manquants = "perdu";
  const zone = h("div", { class: "scan-resultat" });
  const fermer = () => d.close();
  async function lire(parametres) {
    try {
      lu = await appel("/api/calcul", { calcul: "lire_scan_rack", parametres: { boite: b.id, ...parametres } });
      montrer();
    } catch (e) { lu = null; d.classList.remove("lu"); zone.replaceChildren(h("p", { class: "alerte-urgence", role: "alert" }, e.message)); }
  }
  const charger = async (f) => { if (f) lire({ nom: f.name, contenu: await fichierEnBase64(f) }); };
  const fichier = h("input", { type: "file", accept: ".csv,.txt,.tsv,.xlsx,.xls,text/plain,text/csv", hidden: true, onchange: (e) => { charger(e.target.files?.[0]); e.target.value = ""; } });
  const depot = h("div", { class: "import-depot", ondragover: (e) => { e.preventDefault(); depot.classList.add("survol"); }, ondragleave: () => depot.classList.remove("survol"),
    ondrop: (e) => { e.preventDefault(); depot.classList.remove("survol"); charger(e.dataTransfer.files?.[0]); } },
    h("p", {}, "Déposez ici le fichier du lecteur de rack"), h("small", {}, "Micronic, Thermo, Ziath, FluidX… : une ligne par tube, sa position puis son code."),
    fichier, h("button", { type: "button", class: "principal", onclick: () => fichier.click() }, "Choisir le fichier"));
  let minuteur;
  const texte = h("textarea", { rows: 4, spellcheck: "false", placeholder: "FR01234567\nFR01234568", oninput: () => { clearTimeout(minuteur); minuteur = setTimeout(() => texte.value.trim() && lire({ texte: texte.value }), 500); } });
  function montrer() {
    const parPlace = new Map(lu.lignes.map((l) => [l.position, l])), places = b.positions;
    const enGrille = b.colonnes > 2 && places.every((p) => p.ligne && p.colonne), reperes = enGrille ? reperesGrille(b) : null;
    const c = lu.compte, absents = c.manque || 0;
    const changements = ["associe", "deplace", "arrive", "nouveau", "manque"].reduce((n, k) => n + (c[k] || 0), 0);
    const plan = h("div", { class: `controle-grille${enGrille ? "" : " en-file"}`, role: "img", "aria-label": "Plan de la boîte", style: `--colonnes:${b.colonnes || 1};--lignes:${b.lignes || 1}` },
      reperes ? [reperes.colonnes.map((t, i) => h("span", { style: `grid-area:1/${i + 2}` }, texteBrut(t))), reperes.lignes.map((t, i) => h("span", { style: `grid-area:${i + 2}/1` }, texteBrut(t)))].flat() : [],
      places.map((p) => {
        const l = parPlace.get(p.texte);
        return h("span", { class: `controle-place scan-${l?.constat || "libre"}`, style: enGrille ? `grid-area:${p.ligne + 1}/${p.colonne + 1}` : null,
          title: l ? texteBrut(`${p.texte} · ${l.nom || l.code} · ${traduire(CONSTATS_SCAN[l.constat])}`) : texteBrut(p.texte) },
        texteBrut(l ? { manque: "✕", nouveau: "+", illisible: "?", deplace: "↔", arrive: "↓" }[l.constat] || "" : ""));
      }));
    const legende = h("ul", { class: "scan-legende" }, Object.keys(CONSTATS_SCAN).filter((k) => c[k]).map((k) => h("li", {}, h("i", { class: `scan-${k}`, "aria-hidden": "true" }), h("b", {}, texteBrut(c[k])), h("span", {}, CONSTATS_SCAN[k]))));
    zone.replaceChildren(h("div", { class: "scan-apercu" }, plan, h("div", {}, legende,
      absents ? h("label", { class: "coche" }, h("input", { type: "checkbox", checked: manquants === "perdu" || null, onchange: (e) => { manquants = e.target.checked ? "perdu" : "laisser"; } }), " ", h("span", {}, `${absents} tube(s) absent(s) : noter perdu(s)`)) : null,
      h("p", { class: "aide" }, changements ? "Rien n'est encore enregistré." : "Tout correspond : enregistrer note seulement la date du contrôle."),
      h("button", { type: "button", class: "principal", onclick: async () => {
        const r = await agir("ranger_scan_rack", { boite: b.id, lectures: lu.lectures, manquants });
        if (r?.applique) { fermer(); message("Scan enregistré."); fini?.(); }
      } }, "Enregistrer"))));
    d.classList.add("lu");      // le plan prend la place du dépôt
  }
  d.className = "dialogue-scan";
  d.addEventListener("close", () => { d.className = ""; }, { once: true });
  d.replaceChildren(h("h3", {}, texteBrut(`${traduire("Scan de rack")} · ${b.contenu}`)), depot,
    h("details", {}, h("summary", {}, "Ou scanner les tubes un par un, à la douchette"), h("p", { class: "aide" }, "Un code par ligne, dans l'ordre des places. Si la boîte contient déjà des tubes, les codes vont aux places occupées."), texte),
    zone, h("div", { class: "actions" }, h("button", { type: "button", class: "scan-autre", onclick: () => { d.classList.remove("lu"); zone.replaceChildren(); texte.value = ""; } }, "Lire un autre scan"), h("button", { type: "button", onclick: fermer }, "Fermer")));
  d.showModal();
}
