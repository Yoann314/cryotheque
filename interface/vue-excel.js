"use strict";
/* Vue Excel : les trois classeurs de l'inventaire, montrés comme dans Excel (feuilles, colonnes A, B, C…,
 * numéros de lignes, couleurs, cellules fusionnées, volets figés). Lecture seule : on modifie dans les autres
 * vues ou dans Excel même, et la vue suit les fichiers.
 */
(() => {
  const NOMS = { plans: "Inventaire", details: "Détails", configuration: "Configuration" };
  let liste = null;         // classeurs et feuilles, tels qu'à la dernière lecture
  let page = null;          // feuille affichée
  let source = null;        // état pour lequel la feuille a été lue
  let suivi = undefined;    // appareil pour lequel on a choisi la feuille
  let demande = 0;

  const classeur = () => liste?.find((c) => c.id === ui.excel.classeur) || liste?.[0];
  const zone = () => $("vue").querySelector(".xl");

  /** Le plan de l'appareil ouvert, sinon la première feuille visible. */
  function feuilleParDefaut(c) {
    const app = c.id === "plans" && etat.appareils.find((a) => a.id === ui.appareil);
    const visibles = c.feuilles.filter((f) => !f.masquee);
    return (app && visibles.find((f) => f.nom.endsWith(` ${app.nom}`)) || visibles[0] || c.feuilles[0])?.nom;
  }

  async function charger(debut = 1) {
    const moi = ++demande;
    zone()?.setAttribute("aria-busy", "true");
    try {
      if (!liste || source !== etat) liste = (await appel("/api/classeurs")).classeurs;
      if (moi !== demande || !ui.excel) return;
      const c = classeur();
      ui.excel.classeur = c.id;
      if (!c.feuilles.some((f) => f.nom === ui.excel.feuille)) ui.excel.feuille = feuilleParDefaut(c);
      const lue = await appel(`/api/feuille?classeur=${c.id}&feuille=${encodeURIComponent(ui.excel.feuille)}&debut=${debut}`);
      if (moi !== demande || !ui.excel) return;
      page = lue;
      source = etat;
      peindre();
    } catch (e) {
      if (moi !== demande) return;
      zone()?.removeAttribute("aria-busy");
      message(e.message, true);
    }
  }

  /** cible : cellule visée par un lien ; la vue s'y rend et l'allume. */
  function choisirFeuille(nom, id = ui.excel.classeur, cible = null) {
    Object.assign(ui.excel, { classeur: id, feuille: nom, cellule: null, cible: cible && cible !== "A1" ? cible : null });
    const ligne = Number(cible?.match(/\d+$/)?.[0] || 1);
    charger(ligne > 250 ? ligne - 20 : 1);
  }

  function allerALaCible() {
    const td = ui.excel.cible && zone().querySelector(`td[data-c="${CSS.escape(ui.excel.cible)}"]`);
    ui.excel.cible = null;
    if (!td) return;
    td.click();
    td.scrollIntoView({ block: "center", inline: "center" });
  }

  function choisirCellule(td, colonne, ligne, valeur) {
    zone().querySelector("td.choisie")?.classList.remove("choisie");
    td.classList.add("choisie");
    ui.excel.cellule = colonne + ligne;
    zone().querySelector(".xl-adresse").textContent = colonne + ligne;
    zone().querySelector(".xl-valeur").textContent = valeur;
  }

  const texteCellule = (v) => typeof v === "number" ? String(v).replace(".", document.documentElement.lang === "en" ? "." : ",")
    : /^\d{4}-\d{2}-\d{2}$/.test(v) ? window.formaterDateLocale(v) : v;

  function cssStyle(s) {
    return [s.fond && `background:${s.fond}`, s.encre && `color:${s.encre}`, s.gras && "font-weight:700", s.italique && "font-style:italic",
      s.taille && `font-size:${Math.min(20, s.taille) * 1.2}px`, s.align && `text-align:${s.align}`,
      s.vertical && `vertical-align:${s.vertical === "center" ? "middle" : "top"}`, s.retour && "white-space:pre-wrap", s.cadre && "border-color:#b6bec6"].filter(Boolean).join(";");
  }

  function grilleFeuille() {
    const ENTETE = 24, NUMEROS = 46;
    const styles = page.styles.map(cssStyle);
    const rang = new Map(page.colonnes.map((c, i) => [c.n, i]));
    const largeurs = page.colonnes.map((c) => Math.max(18, Math.round(c.largeur * 7 + 5)));
    const [lignesFigees, colonnesFigees] = page.figees;
    const gauche = [];
    largeurs.reduce((x, l, i) => { gauche[i] = x; return x + l; }, NUMEROS);
    const couvertes = new Set(), etendues = new Map();
    for (const [l1, c1, l2, c2] of page.fusions) {
      const visibles = page.colonnes.filter((c) => c.n >= c1 && c.n <= c2).map((c) => c.n);
      const haut = Math.max(l1, page.debut), bas = Math.min(l2, page.fin);
      for (let l = haut; l <= bas; l++) for (const c of visibles) couvertes.add(`${l}:${c}`);
      couvertes.delete(`${haut}:${visibles[0]}`);
      etendues.set(`${haut}:${visibles[0]}`, [bas - haut + 1, visibles.length]);
    }
    let y = ENTETE;
    const corps = page.lignes.map((ligne) => {
      const hauteur = Math.round((ligne.hauteur || 15) * 4 / 3) + 1, figee = ligne.n <= lignesFigees;
      const haut = y;
      if (figee) y += hauteur;
      const parColonne = new Map(ligne.cellules.map((c) => [c[0], c]));
      return h("tr", { style: `height:${hauteur}px` },
        h("th", { scope: "row", class: figee ? "figee" : null, style: figee ? `top:${haut}px` : null }, texteBrut(String(ligne.n))),
        page.colonnes.map((c) => {
          const cle = `${ligne.n}:${c.n}`;
          if (couvertes.has(cle)) return null;
          const [, valeur = "", style, lien] = parColonne.get(c.n) || [];
          const [rowspan, colspan] = etendues.get(cle) || [];
          const texte = texteCellule(valeur), fixe = c.n <= colonnesFigees;
          const place = `${fixe ? `left:${gauche[rang.get(c.n)]}px;` : ""}${figee ? `top:${haut}px;` : ""}`;
          return h("td", { "data-c": c.lettre + ligne.n, rowspan: rowspan > 1 ? rowspan : null, colspan: colspan > 1 ? colspan : null,
            class: [fixe && "fixe", figee && "figee", typeof valeur === "number" && "nombre"].filter(Boolean).join(" ") || null,
            style: `${styles[style] || ""};${place}`, title: String(texte).length > 14 ? texteBrut(texte) : null,
            onclick: (e) => choisirCellule(e.currentTarget, c.lettre, ligne.n, texte) },
            lien?.feuille && classeur().feuilles.some((f) => f.nom === lien.feuille)
              ? h("button", { type: "button", class: "xl-lien", onclick: (e) => { e.stopPropagation(); choisirFeuille(lien.feuille, undefined, lien.cellule); } }, texteBrut(texte))
              : lien?.url ? h("a", { href: lien.url, target: "_blank", rel: "noopener noreferrer" }, texteBrut(texte)) : texteBrut(texte));
        }));
    });
    return h("table", { class: "xl-grille", style: `width:${NUMEROS + largeurs.reduce((a, b) => a + b, 0)}px` },
      h("colgroup", {}, h("col", { style: `width:${NUMEROS}px` }), largeurs.map((l) => h("col", { style: `width:${l}px` }))),
      h("thead", {}, h("tr", { style: `height:${ENTETE}px` }, h("th", { class: "xl-coin" }), page.colonnes.map((c, i) =>
        h("th", { scope: "col", class: c.n <= colonnesFigees ? "fixe" : null, style: c.n <= colonnesFigees ? `left:${gauche[i]}px` : null }, texteBrut(c.lettre))))),
      h("tbody", {}, corps));
  }

  function peindre() {
    const c = classeur(), feuilles = c.feuilles.filter((f) => !f.masquee || ui.excel.masquees || f.nom === page.feuille);
    const suite = page.fin < page.total || page.debut > 1;
    $("vue").className = "vue-excel";
    $("vue").replaceChildren(h("section", { class: "xl", "aria-label": "Vue Excel" },
      h("div", { class: "xl-ruban" },
        h("div", { class: "xl-classeurs", role: "group", "aria-label": "Classeurs" }, liste.map((x) =>
          h("button", { type: "button", "aria-pressed": String(x.id === c.id), title: texteBrut(x.nom),
            onclick: () => { ui.excel.feuille = null; ui.excel.classeur = x.id; charger(); } }, NOMS[x.id] || texteBrut(x.nom)))),
        h("span", { class: "xl-fichier" }, texteBrut(c.nom)),
        h("span", { class: "xl-lecture" }, "Lecture seule"),
        h("label", { class: "coche" }, h("input", { type: "checkbox", checked: ui.excel.masquees || null,
          onchange: (e) => { ui.excel.masquees = e.target.checked; peindre(); } }), " Feuilles masquées")),
      h("div", { class: "xl-formule" }, h("span", { class: "xl-adresse" }, "A1"), h("span", { class: "xl-valeur" })),
      h("div", { class: "xl-cadre", tabindex: "0", role: "region", "aria-label": texteBrut(page.feuille) }, grilleFeuille()),
      suite ? h("div", { class: "xl-suite" },
        h("button", { type: "button", disabled: page.debut <= 1 || null, onclick: () => charger(Math.max(1, page.debut - 300)) }, "← Lignes précédentes"),
        h("span", {}, `${traduire("Lignes")} ${page.debut}–${page.fin} / ${page.total}`),
        h("button", { type: "button", disabled: page.fin >= page.total || null, onclick: () => charger(page.fin + 1) }, "Lignes suivantes →")) : null,
      h("div", { class: "xl-onglets", role: "tablist", "aria-label": "Feuilles" }, feuilles.map((f) =>
        h("button", { type: "button", role: "tab", "aria-selected": String(f.nom === page.feuille), class: f.masquee ? "masquee" : null,
          onclick: () => choisirFeuille(f.nom) }, texteBrut(f.nom))))));
    zone().querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
    allerALaCible();
  }

  window.dessinerExcel = function dessinerExcel() {
    if (suivi !== ui.appareil) {
      // Ouvrir un autre appareil montre son plan.
      suivi = ui.appareil;
      if (ui.appareil) { ui.excel.classeur = "plans"; ui.excel.feuille = null; }
    }
    if (page && source === etat && page.feuille === ui.excel.feuille && page.classeur === ui.excel.classeur) return peindre();
    if (!zone()) {
      $("vue").className = "vue-excel";
      $("vue").replaceChildren(h("section", { class: "xl" }, h("p", { class: "aide" }, "Lecture des classeurs…")));
    }
    charger(page?.feuille === ui.excel.feuille ? page.debut : 1);
  };
})();
