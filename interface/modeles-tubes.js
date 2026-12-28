/* Bibliothèque commune et modèles de colonnes des tubes. */
function dialogueModeles(titre) {
  const d = h("dialog", { class: "dialogue-objet-pose", onclose: () => d.remove() });
  document.body.append(d);
  d.showModal();
  return { d, zone: d, titre };
}

function libVariable(c) {
  const v = etat.configuration?.bibliotheque_variables?.[c];
  if (!v) return c;
  const terme = termeFourni(v.libelle), nom = terme === v.libelle ? traduire(v.libelle) : terme;
  return v.unite ? `${nom} (${traduire(v.unite)})` : nom;
}

function nomModeleColonnes(m) {
  const noms = ["ADN / ARN", "Plasmide", "Tissu animal", "Anticorps", "Cellules", "Sérum / plasma"];
  const index = noms.indexOf(m.nom);
  return index >= 0 && m.id === `MT0${index + 1}` ? traduire(m.nom) : texteBrut(m.nom);
}

function ouvrirBibliothequeVariables(selectionner = null, choixInitiaux = [], creation = false) {
  const { d } = dialogueModeles();
  const zone = h("div", {});
  d.classList.add("variables-dialogue");
  const recherche = h("input", { type: "search", placeholder: traduire("Chercher une variable"), oninput: afficher });
  const liste = h("div", { class: "bibliotheque-variables" });
  const choisies = new Set(choixInitiaux);
  const valider = h("button", { type: "button", class: "principal", onclick: () => {
    d.close(); selectionner([...choisies]);
  } }, traduire("Ajouter"));
  function actualiserValidation() {
    valider.disabled = !choisies.size;
    valider.textContent = traduire("Ajouter") + (choisies.size ? " (" + choisies.size + ")" : "");
  }
  function afficher() {
    const normal = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
    const q = normal(recherche.value);
    const vars = Object.values(etat.configuration.bibliotheque_variables || {}).filter((v) =>
      !q || normal(v.libelle + (v.unite || "") + v.cle).includes(q));
    liste.replaceChildren(...vars.map((v) => h("div", { class: "variable-ligne" },
      selectionner ? h("label", {}, h("input", { type: "checkbox", checked: choisies.has(v.cle) || null,
        onchange: (e) => { if (e.target.checked) choisies.add(v.cle); else choisies.delete(v.cle); actualiserValidation(); } }),
        h("span", { title: v.aide || null }, libVariable(v.cle))) :
        h("span", { title: v.aide || null }, libVariable(v.cle)),
      h("small", {class:"variable-format"}, traduire(({nombre:"Nombre", texte:"Texte et chiffres", date:"Date",
        liste:"Liste", oui_non:"Oui / non", lien:"Lien", personne:"Personne"})[v.genre] || "Texte et chiffres")),
      selectionner ? null : h("button", { type: "button", onclick: () => editer(v) }, traduire("Modifier")))));
    if (!vars.length) liste.append(h("p", {class:"aide"}, "Aucun résultat. Vous pouvez créer cette variable."));
    actualiserValidation();
  }
  function editer(v = {}) {
    const numerique = h("input", { type:"checkbox", checked:v.genre === "nombre" || null });
    const f = formulaire(async (p) => {
      if (!p.genre) p.genre = numerique.checked ? "nombre" : "texte";
      const r = await agir("enregistrer_variable", { ...p, cle: v.cle || "" });
      if (!r?.applique) return;
      if (selectionner && r.resultat) choisies.add(r.resultat);
      if (creation && selectionner) { d.close(); selectionner([...choisies]); return; }
      recherche.value = "";
      bibliotheque();
    }, champ("Nom", h("input", { name: "libelle", required: true, value: v.libelle || recherche.value })),
      v.genre && !["texte","nombre"].includes(v.genre)
        ? h("input",{type:"hidden",name:"genre",value:v.genre})
        : h("label", {class:"case-nombre"}, numerique, "Numérique uniquement"),
      v.genre && !["texte","nombre"].includes(v.genre) ? null :
        h("small", {class:"aide"}, "Cochez pour accepter 12 ou 12,5. Laissez vide pour accepter aussi des codes comme A12."),
      champ("Unité", h("input", { name: "unite", value: v.unite || "" })),
      v.genre !== "liste" ? null : champ("Choix (liste)", h("input", { name: "choix", value: v.choix || "" })),
      champ("Aide facultative", h("textarea", { name: "aide", value: v.aide || "" })),
      h("footer", {},
        h("button", { type:"button", onclick: () => creation ? d.close() : bibliotheque() }, traduire("Annuler")),
        h("button", { class:"principal" }, traduire(creation ? "Ajouter au modèle" : "Enregistrer"))));
    zone.replaceChildren(h("h2", {}, v.cle ? "Modifier la variable" : creation ? "Nouvelle colonne" : "Nouvelle variable"),
      h("p", {class:"aide"}, "Cette variable sera disponible dans la bibliothèque de l’équipe."), f);
    f.elements.libelle.focus();
  }
  function bibliotheque() {
    zone.replaceChildren(h("header", {}, h("h2", {}, traduire("Bibliothèque de variables")),
      h("button", {type:"button", class:"principal", onclick: () => editer()}, "＋ ", traduire("Nouvelle variable"))),
      recherche, liste, h("footer", {},
        h("button", {type:"button", onclick: () => d.close()}, traduire("Fermer")), selectionner ? valider : null));
    afficher(); recherche.focus();
  }
  d.append(zone);
  if (creation) editer(); else bibliotheque();
}

/** Teinte d'un modèle, tirée de son nom : la même dans la bibliothèque et dans le rail du tableur. */
function teinteModele(texte) {
  return [...String(texte)].reduce((s, c) => (s * 31 + c.charCodeAt(0)) % 360, 7);
}

const modelesDeColonnes = () => [...(etat.configuration.modeles_tubes || []), ...(etat.configuration.vues_colonnes_boites || [])];

const nomColonne = (k, definitions = []) => k === "nom" ? traduire("Nom")
  : definitions.find((x) => x.key === k || (k.startsWith("perso:") && x.key === `personnel_${k.slice(6)}`))?.label || libVariable(k);

/** En-tête de tableur miniature : les colonnes du modèle telles qu'elles apparaîtront. */
const apercuColonnes = (cols, definitions = [], max = 7) => h("div", { class: "modeles-apercu", "aria-hidden": "true" },
  h("span", { class: "modeles-apercu-pos" }, "Pos"),
  cols.slice(0, max).map((k) => h("span", {}, nomColonne(k, definitions))),
  cols.length > max ? h("span", { class: "modeles-apercu-plus" }, `+${cols.length - max}`) : null);

/** Un modèle en carte, dans la bibliothèque comme dans Configuration ; supprime() suit une suppression. */
function carteModeleColonnes(m, i, editer, supprime = () => {}) {
  return h("article", { class: "modele-carte", style: `--teinte:${teinteModele(m.nom || m.id)};--rang:${i}` },
    h("button", { type: "button", class: "modele-carte-corps", onclick: () => editer(m) },
      h("span", { class: "modele-carte-nom" }, nomModeleColonnes(m)),
      h("span", { class: "modele-carte-compte" }, `${(m.ordre || []).length} ${traduire("colonnes")}`),
      apercuColonnes(m.ordre || [], m.definitions)),
    h("div", { class: "modele-carte-actions" }, lienFournisseur(`modele:${m.id}`, nomModeleColonnes(m)),
      h("button", { type: "button", onclick: () => editer(m) }, traduire("Modifier")),
      plusDActions(m.nom, () => [["⧉ Dupliquer…", () => editer({ ...m, id: "", nom: m.nom + " (2)" })],
        ["🗑 Supprimer…", async () => {
        const n = Object.values(etat.boites).filter((b) => {
          try { return JSON.parse(localStorage.getItem("cryotheque-tableau-boite:" + b.id) || "{}").vueActive === m.id; } catch { return false; }
        }).length;
        if (!(await confirmer(traduire("Supprimer le modèle ?"), [m.nom, `${n} ${traduire("boîte(s) l'utilisent sur cet appareil")}`], "Supprimer"))) return;
        const ancien = (etat.configuration.vues_colonnes_boites || []).some((v) => v.id === m.id);
        const r = await agir(ancien ? "supprimer_vue_colonnes_boite" : "supprimer_modele_tubes", { id: m.id, attendu: m });
        if (r?.applique) supprime();
      }, { classe: "danger" }]])));
}

/** seul : la fenêtre ne sert qu'à ce modèle et se ferme avec lui (page Configuration). */
function ouvrirModelesTubes(prefill = null, seul = false) {
  const { d } = dialogueModeles();
  d.className = "dialogue-objet-pose bibliotheque-modeles";
  const zone = h("div", {}); d.append(zone);
  const entete = (surtitre, titre, retour = null) => h("header", { class: "modeles-entete" },
    h("div", {}, h("p", { class: "modeles-surtitre" }, surtitre), h("h2", {}, titre)),
    h("div", { class: "modeles-entete-actions" },
      retour ? h("button", { type: "button", class: "modeles-pastille", onclick: retour }, "← ", traduire("Modèles")) : null,
      h("button", { type: "button", class: "modeles-pastille modeles-fermer", "aria-label": traduire("Fermer"), onclick: () => d.close() }, "×")));
  function liste() {
    zone.replaceChildren(entete(traduire("Tableur des boîtes"), traduire("Modèles de colonnes")),
      h("p", { class: "modeles-intro" }, traduire("Un modèle choisit les colonnes du tableur et leur ordre. Il se partage avec toute l'équipe.")),
      h("div", { class: "modeles-grille" },
        h("button", { type: "button", class: "modele-carte modele-carte-nouveau", onclick: () => editer({}) },
          h("span", { class: "modele-carte-plus", "aria-hidden": "true" }, "＋"), h("strong", {}, traduire("Créer un modèle"))),
        ...modelesDeColonnes().map((m, i) => carteModeleColonnes(m, i, editer, liste))),
      h("footer", { class: "modeles-pied" },
        h("button", { type: "button", class: "modeles-pastille", onclick: () => ouvrirBibliothequeVariables() }, "📚 ", traduire("Bibliothèque de variables")),
        h("button", { type: "button", class: "modeles-pastille", onclick: () => d.close() }, traduire("Fermer"))));
  }
  const finir = seul ? () => d.close() : liste;
  function editer(m) {
    let cols = [...new Set(["nom", ...(m.ordre || []).filter((c) => c !== "nom" && c !== "position")])];
    const definitions = m.definitions || [];
    const definition = (cle) => definitions.find((d) => d.key === cle
      || (cle.startsWith("perso:") && d.key === `personnel_${cle.slice(6)}`));
    const nom = h("input", { class: "modeles-nom", value: m.nom || "", placeholder: traduire("Nom du modèle"),
      "aria-label": traduire("Nom du modèle"), oninput: () => teinter() });
    const lignes = h("ol", { class: "modeles-colonnes" });
    const apercu = h("div", { class: "modeles-apercu-grand" });
    const cadre = h("div", { class: "modeles-editeur" });
    let prise = null;      // la colonne qu'on fait glisser : jamais en texte, un champ l'aurait collée
    function teinter() { cadre.style?.setProperty?.("--teinte", teinteModele(nom.value || m.id || "?")); }
    function afficher() {
      lignes.replaceChildren(...cols.map((c, i) => h("li", { class: "modeles-colonne" + (i ? "" : " fixe"), draggable: i ? "true" : null,
        ondragstart: (e) => { e.dataTransfer.setData("text/plain", ""); e.dataTransfer.effectAllowed = "move"; prise = c; e.currentTarget.classList.add("en-vol"); },
        ondragend: (e) => { prise = null; e.currentTarget.classList.remove("en-vol"); },
        ondragover: (e) => { e.preventDefault(); e.currentTarget.classList.add("survolee"); },
        ondragleave: (e) => e.currentTarget.classList.remove("survolee"),
        ondrop: (e) => { e.preventDefault(); const j = cols.indexOf(prise);
          if (i && j > 0 && i !== j) cols.splice(i, 0, ...cols.splice(j, 1));
          afficher(); } },
        h("span", { class: "modeles-poignee", "aria-hidden": "true" }, i ? "⋮⋮" : "🔒"),
        h("span", { class: "modeles-colonne-rang" }, String(i + 1)),
        h("span", { class: "modeles-colonne-nom" }, nomColonne(c, definitions)),
        i ? h("button", { type: "button", "aria-label": traduire("Monter"), disabled: i <= 1 || null, onclick: () => { [cols[i-1], cols[i]] = [cols[i], cols[i-1]]; afficher(); } }, "↑") : null,
        i ? h("button", { type: "button", "aria-label": traduire("Descendre"), disabled: i === cols.length-1 || null, onclick: () => { [cols[i+1], cols[i]] = [cols[i], cols[i+1]]; afficher(); } }, "↓") : null,
        i ? h("button", { type: "button", class: "modeles-retirer", "aria-label": traduire("Retirer"), onclick: () => { cols.splice(i, 1); afficher(); } }, "×") : null)));
      // Aperçu vivant : l'en-tête du tableur et une ligne d'exemple, tels que l'équipe les verra.
      apercu.replaceChildren(h("p", { class: "modeles-surtitre" }, traduire("Aperçu dans le tableur")),
        h("div", { class: "modeles-apercu-tableur" },
          h("div", { class: "modeles-apercu-ligne entete" }, h("span", {}, "Pos"), cols.map((k) => h("span", {}, nomColonne(k, definitions)))),
          h("div", { class: "modeles-apercu-ligne" }, h("span", {}, "A1"), cols.map((k, i) => h("span", {}, i ? (etat.configuration.bibliotheque_variables?.[k]?.genre === "nombre" || definition(k)?.numerique ? "12,5" : "A12") : "TUBE-01")))));
    }
    function ajouter(cles) {
      for (const c of cles) if (!cols.includes(c)) cols.push(c);
      afficher();
      lignes.lastElementChild?.scrollIntoView?.({block:"nearest"});
    }
    teinter();
    cadre.replaceChildren(
      h("div", { class:"modeles-editeur-gauche" }, h("label", {}, traduire("Nom du modèle"), nom),
        h("div", {class:"modeles-actions-colonnes"},
          h("button", { type:"button", class:"principal", onclick: () => ouvrirBibliothequeVariables(ajouter, [], true) }, "＋ ", traduire("Ajouter une colonne")),
          h("button", { type:"button", onclick: () => ouvrirBibliothequeVariables(ajouter) }, traduire("Chercher une variable"))),
        lignes),
      apercu);
    zone.replaceChildren(entete(traduire("Modèles de colonnes"), m.id ? nomModeleColonnes(m) : traduire("Nouveau modèle"), seul ? null : liste), cadre,
      h("footer", { class: "modeles-pied" }, h("button", { type: "button", class: "modeles-pastille", onclick: finir }, traduire(seul ? "Annuler" : "Retour")),
      h("button", { class: "principal", onclick: async () => {
        const ancien = (etat.configuration.vues_colonnes_boites || []).some((v) => v.id === m.id);
        const vuePersonnelle = ancien || definitions.length > 0;
        const r = await agir(vuePersonnelle ? "enregistrer_vue_colonnes_boite" : "enregistrer_modele_tubes", {
          id: m.id || "", ...(m.id ? { attendu: m } : {}), nom: nom.value, colonnes: cols, ordre: cols,
          definitions: definitions.filter((d) => cols.some((c) => definition(c) === d)) });
        if (r?.applique) finir();
      } }, traduire("Enregistrer"))));
    afficher();
  }
  if (prefill) editer(prefill); else liste();
}
