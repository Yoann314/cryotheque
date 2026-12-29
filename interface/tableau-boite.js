/* Mini-tableau de la boîte, affiché à côté de la scène 3D. */
(() => {
  const PREFIXE = "cryotheque-tableau-boite:";
  const COLONNES_FIXES = [
    { cle: "position", libelle: "Pos" },
    { cle: "nom", libelle: "Nom" },
  ];
  // Ce qui est écrit sur l'étiquette ronde du bouchon, à côté du nom écrit sur le flanc du tube.
  const CHAMP_DESSUS = "personnel_dessus";
  let replacer = () => {};      // remet le défilement du tableau affiché, dès qu'il est dans la page
  let montre = null;            // le tableau à l'écran : { enveloppe, reprendre() }, pour ne pas le refaire à chaque clic
  const cache = new Map();
  // Le préfixe « personnel_ » fait garder le champ dans Détails.xlsx (lecture.py).
  const CHAMP_MICROTUBES = "personnel_microtubes";
  // Champs gérés par le tableau lui-même (les microtubes d'un Falcon), jamais affichés en colonne.
  const CHAMPS_INTERNES = new Set([CHAMP_MICROTUBES]);

  /* Microtubes rangés dans un Falcon : une liste JSON dans le champ « personnel_microtubes » du Falcon.
     N'importe quel Falcon (15 ou 50 mL, debout ou couché) peut en recevoir. */
  const estFalcon = (t) => {
    const nom = `${t?.type_tube || ""}`;
    const type = (etat?.configuration?.types_tubes_catalogue || []).find((x) => x.nom === nom || x.noms?.includes(nom));
    return ["TT04", "TT05"].includes(type?.id) || /falcon|conique|conical/i.test(nom);
  };
  function typesPossibles(b) {
    const g = etat.configuration?.gabarits_boites?.find((x) => x.id === b.gabarit);
    if (g?.types?.length) return g.types.filter((_, i) => b.gabarit !== "GB07" || ["TT04", "TT05"].includes(g.types_codes[i]));
    const catalogue = etat.configuration?.types_tubes_catalogue;
    return catalogue ? catalogue.filter((x) => /^TT0[1-6]$/.test(x.id)).map((x) => x.nom) : etat.configuration?.types_tubes || [];
  }

  function microtubes(t) {
    try { const l = JSON.parse(t?.champs?.[CHAMP_MICROTUBES] || "[]"); return Array.isArray(l) ? l.filter((m) => m && typeof m === "object") : []; }
    catch { return []; }
  }
  const nouvelIdMicro = () => `m${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
  let langueCollateur = "";
  let collateur = null;

  function lire(b) {
    // Chaque boîte garde son propre modèle de colonnes : en ouvrir une autre ne le change pas.
    const precedente = cache.get(b.id);
    if (precedente && (!precedente.vueActive || [...(etat.configuration.vues_colonnes_boites || []), ...(etat.configuration.modeles_tubes || [])]
          .some((v) => v.id === precedente.vueActive))) {
      return precedente;
    }
    let sauvegarde = {};
    try { sauvegarde = JSON.parse(localStorage.getItem(PREFIXE + b.id) || "{}"); } catch { /* réglage absent */ }
    const config = {
      largeurs: sauvegarde.largeurs || {},
      ordre: Array.isArray(sauvegarde.ordre) ? sauvegarde.ordre : [],
      visibles: Array.isArray(sauvegarde.visibles) ? sauvegarde.visibles : [],
      personnelles: Array.isArray(sauvegarde.personnelles) ? sauvegarde.personnelles : [],
      masquees: Array.isArray(sauvegarde.masquees) ? sauvegarde.masquees : [],
      selectionTubes: Array.isArray(sauvegarde.selectionTubes) ? sauvegarde.selectionTubes : [],
      replies: Array.isArray(sauvegarde.replies) ? sauvegarde.replies : [],
      vueActive: sauvegarde.vueActive || null,
      sansDessus: Boolean(sauvegarde.sansDessus),
      panneau: Boolean(sauvegarde.panneau),
      tri: sauvegarde.tri || { cle: "position", sens: 1 },
      cellule: sauvegarde.cellule || null,
    };
    const partagee = [...(etat?.configuration?.vues_colonnes_boites || []), ...(etat?.configuration?.modeles_tubes || [])].find((v) => v.id === config.vueActive);
    if (partagee) {
      if (!config.ordre.length) {
        config.ordre = [...partagee.ordre];
        config.visibles = [...partagee.colonnes];
      }
      for (const d of partagee.definitions || []) {
        if (!config.personnelles.some((p) => p.cleDonnee === d.key)) {
          config.personnelles.push({ id: d.key.replace(/^personnel_/, "") || d.key,
            cleDonnee: d.key, libelle: d.label, numerique: !!d.numerique });
        }
      }
    }
    else config.vueActive = null;
    cache.set(b.id, config);
    return config;
  }

  const reglages = (config) => JSON.stringify({
    largeurs: config.largeurs, ordre: config.ordre, visibles: config.visibles, personnelles: config.personnelles, masquees: config.masquees,
    selectionTubes: config.selectionTubes, replies: config.replies, vueActive: config.vueActive, sansDessus: config.sansDessus,
    panneau: config.panneau, tri: config.tri, cellule: config.cellule,
  });

  function sauver(b, config) {
    try { localStorage.setItem(PREFIXE + b.id, reglages(config)); } catch { /* le tableau reste utilisable si le navigateur bloque le stockage local */ }
    // La vue 3D d'une plaque ou d'un portoir allume les puits cochés ici.
    window.dispatchEvent(new CustomEvent("cryo-selection-tableau", { detail: { id: b.id, selection: config.selectionTubes || [] } }));
  }
  /** Lignes cochées dans le tableau d'une boîte, d'une plaque ou d'un portoir (identifiants). */
  function selection(id) {
    try { return JSON.parse(localStorage.getItem(PREFIXE + id) || "{}").selectionTubes || []; } catch { return []; }
  }

  function catalogueColonnes(tubes, config, dessus = false) {
    const res = [...COLONNES_FIXES];
    const vues = new Map(res.map((x) => [x.cle, x]));
    const ajouter = (cle, libelle, personnel = false) => {
      if (!cle || vues.has(cle)) return;
      const col = { cle, libelle: libelle || cle, personnel };
      vues.set(cle, col);
      res.push(col);
    };
    if (dessus) ajouter(CHAMP_DESSUS, "Dessus du tube");
    // Seules les variables des types d'échantillons présents dans la boîte : sans ce filtre,
    // une boîte de tissus affichait aussi les 50 champs des plasmides, anticorps, virus…
    for (const [cle] of Object.entries(etat?.configuration?.bibliotheque_variables || {})) {
      if (config.ordre.includes(cle) && !config.masquees.includes(cle)) ajouter(cle, libVariable(cle));
    }
    const typesBoite = new Set(tubes.map((t) => t.type).filter(Boolean));
    for (const type of etat?.configuration?.types || []) {
      if (!typesBoite.has(type.nom)) continue;
      for (const champ of type.champs || []) {
        if (champ.visible !== false) ajouter(champ.cle, champ.libelle || champ.cle);
      }
    }
    const clesPersonnelles = new Set(config.personnelles.map((p) => p.cleDonnee));
    for (const tube of tubes) {
      for (const cle of tube.variables_modele || []) if (!config.masquees.includes(cle)) ajouter(cle, libVariable(cle));
      for (const cle of Object.keys(tube.champs || {})) {
        if (CHAMPS_INTERNES.has(cle) || (cle === CHAMP_DESSUS && !dessus)) continue;
        if (!clesPersonnelles.has(cle) && !config.masquees.includes(cle)) ajouter(cle, cle);
      }
    }
    for (const personnelle of config.personnelles) {
      ajouter(`perso:${personnelle.id}`, personnelle.libelle, true);
    }
    return res;
  }

  function ordreEtVisibles(config, colonnes) {
    const existantes = new Set(colonnes.map((c) => c.cle));
    const ordre = [...config.ordre.filter((k) => existantes.has(k))];
    // L'étiquette du dessus suit le nom, quel que soit le modèle, sauf si on l'a masquée.
    if (existantes.has(CHAMP_DESSUS)) {
      if (!ordre.includes(CHAMP_DESSUS)) ordre.splice(ordre.indexOf("nom") + 1 || ordre.length, 0, CHAMP_DESSUS);
      if (config.visibles.length) config.visibles = config.sansDessus ? config.visibles.filter((k) => k !== CHAMP_DESSUS) : [...new Set([...config.visibles, CHAMP_DESSUS])];
    }
    for (const col of colonnes) if (!ordre.includes(col.cle)) ordre.push(col.cle);
    config.ordre = ordre;
    if (!config.visibles.length) config.visibles = ordre.slice();
    config.visibles = [...new Set(config.visibles.filter((k) => existantes.has(k)))];
    if (!config.visibles.includes("nom")) config.visibles.push("nom");
    config.visibles.sort((a, b) => ordre.indexOf(a) - ordre.indexOf(b));
    return { ordre, visibles: config.visibles };
  }

  function cleDonnee(colonne, config) {
    if (colonne.cle.startsWith("perso:")) {
      return config.personnelles.find((p) => `perso:${p.id}` === colonne.cle)?.cleDonnee || "";
    }
    return colonne.cle;
  }

  function valeur(tube, colonne, config) {
    if (colonne.cle === "position") return tube.position || "";
    if (colonne.cle === "nom") return tube.nom || "";
    return tube.champs?.[cleDonnee(colonne, config)] ?? "";
  }

  function label(colonne) {
    if (colonne.cle === "position") return traduire("Pos");
    if (colonne.personnel) return colonne.libelle;
    const dit = termeFourni(colonne.libelle);
    return dit === colonne.libelle ? traduire(dit) : dit;
  }

  function comparer(a, b, colonne, config) {
    const langue = document.documentElement.lang || "fr";
    if (langueCollateur !== langue) {
      langueCollateur = langue;
      collateur = new Intl.Collator(langue, { numeric: true, sensitivity: "base" });
    }
    return collateur.compare(valeur(a, colonne, config), valeur(b, colonne, config));
  }

  function premierLibre(b, tubes, source = null) {
    const prises = new Set(tubes.filter((t) => ["present", "sorti"].includes(t.statut)).map((t) => t.position));
    // Une place libre choisie dans le plan passe avant la première place libre.
    const choisie = source ? source.placeChoisie : ui.position;
    if (choisie && !prises.has(choisie) && (b.positions || []).some((p) => p.texte === choisie)) return choisie;
    return (b.positions || []).find((p) => !prises.has(p.texte))?.texte || "";
  }

  /* Copier-coller de tubes : Cmd/Ctrl+C copie les tubes cochés (sinon le tube ouvert),
     Cmd/Ctrl+V range leurs copies dans la boîte ouverte, la même ou une autre, à la place
     choisie dans le plan ou aux premières places libres. */
  const presse = { tubes: [], texte: "" };

  function tubesACopier(b) {
    const config = lire(b);
    const coches = (config.selectionTubes || []).filter((id) => etat.tubes[id]?.boite === b.id);
    if (coches.length) return coches;
    return ui.tube && etat.tubes[ui.tube]?.boite === b.id ? [ui.tube] : [];
  }

  function copier(b) {
    const ids = tubesACopier(b);
    if (!ids.length) return false;
    presse.tubes = ids;
    presse.texte = ids.map((id) => etat.tubes[id]?.nom || "").join("\n");
    try { navigator.clipboard?.writeText(presse.texte).catch(() => {}); } catch { /* presse-papiers facultatif */ }
    message(`${ids.length} ${traduire(ids.length > 1 ? "tubes copiés" : "tube copié")} — ${traduire("ouvrez une boîte et faites Cmd/Ctrl+V pour coller")}`);
    globalThis.dessiner();
    return true;
  }

  async function coller(b) {
    const sources = presse.tubes.filter((id) => etat.tubes[id]);
    if (!sources.length) return false;
    const r = await agir("coller_tubes", { boite: b.id, tubes: sources, position: ui.position || "" });
    if (r?.applique || r) {
      const nouveaux = Array.isArray(r?.resultat) ? r.resultat : [];
      if (nouveaux.length) {
        const config = lire(b);
        config.selectionTubes = nouveaux; sauver(b, config);
        ui.position = null;
        globalThis.dessiner();
      }
    }
    return true;
  }

  /** Copie des tubes dans leur boîte, à la suite d'eux s'il y a la place, sinon aux premières places libres. */
  async function dupliquer(b, ids) {
    const prises = new Set(Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut)).map((t) => t.position));
    const places = (b.positions || []).map((p) => p.texte), dernier = Math.max(...ids.map((id) => places.indexOf(etat.tubes[id]?.position)));
    const suite = places.slice(dernier + 1).filter((p) => !prises.has(p));
    const r = await agir("coller_tubes", { boite: b.id, tubes: ids, position: suite.length >= ids.length ? suite[0] : "" });
    if (Array.isArray(r?.resultat)) {
      const config = lire(b);
      config.selectionTubes = r.resultat; sauver(b, config);
      ui.position = null;
      globalThis.dessiner();
    }
    return r;
  }

  /** Barre d'actions sur les tubes cochés : sortir, remettre, étiquettes, corbeille. */
  function barreSelection(b, lignes, config, rendre, source = null) {
    const choisis = lignes.filter((t) => config.selectionTubes?.includes(t.id));
    if (!choisis.length) return null;
    const communs = (lire) => (choisis.every((t) => lire(t) === lire(choisis[0])) ? lire(choisis[0]) : "");
    const couleur = (changer, actuel) => {
      const pastille = choixBouchon(actuel, changer, "Couleur des bouchons sélectionnés", "conic-gradient(#d9466f, #f3d67a, #35a98c, #2459c4, #7457d1, #d9466f)");
      pastille.append(h("span", {}, traduire("Bouchons")));
      return pastille;
    };
    if (source) {
      return h("div", { class: "tableau-boite-selection", role: "toolbar", "aria-label": traduire("Puits sélectionnés") },
        h("strong", {}, source.portoir ? `${choisis.length} ${traduire(choisis.length > 1 ? "tubes sélectionnés" : "tube sélectionné")}`
          : choisis.length > 1 ? `${choisis.length} ${traduire("puits")}` : traduire("1 puits")),
        source.portoir ? couleur(async (c) => { for (const t of choisis) await source.modifier(t, { couleur: teinteBouchon(c) }); }, communs((t) => t.bouchon || "")) : null,
        h("button", { type: "button", class: "danger", onclick: async () => {
          if (await confirmer("Vider les puits sélectionnés ?", choisis.map((t) => `${t.position} — ${t.nom}`), "Vider")) {
            config.selectionTubes = []; sauver(b, config); source.vider(choisis);
          }
        } }, "🗑 ", traduire("Vider")),
        h("button", { type: "button", class: "tableau-boite-selection-fermer", title: traduire("Tout désélectionner"),
          "aria-label": traduire("Tout désélectionner"), onclick: () => { config.selectionTubes = []; sauver(b, config); rendre(); } }, "✕"));
    }
    const changerStatut = (statut) => {
      const modifications = choisis.filter((t) => t.statut !== statut)
        .map((t) => ({ tube: t.id, statut, attendu: { boite: t.boite, statut: t.statut } }));
      if (modifications.length) agir("modifier_tubes", { modifications });
    };
    const bouton = (icone, libelle, onclick, classe = "") => h("button", { type: "button", class: classe || null, onclick },
      typeof iconeInterface === "function" ? iconeInterface(icone) : null, h("span", {}, libelle));
    return h("div", { class: "tableau-boite-selection", role: "toolbar", "aria-label": traduire("Tubes sélectionnés") },
      h("strong", {}, `${choisis.length} ${traduire(choisis.length > 1 ? "tubes sélectionnés" : "tube sélectionné")}`),
      couleur((c) => agir("modifier_tubes", { modifications: choisis.map((t) => ({ tube: t.id, bouchon: c, attendu: { boite: t.boite, statut: t.statut } })) }),
        communs((t) => t.bouchon || "")),
      choisis.length === 2 && choisis.every((t) => t.position) ? bouton("⇄", "Échanger", () => echangerTubes(choisis[0].id, choisis[1].id)) : null,
      choisis.some((t) => t.statut === "present") ? bouton("📤", "Sortir", () => changerStatut("sorti")) : null,
      choisis.some((t) => t.statut === "sorti") ? bouton("↩", "Remettre", () => changerStatut("present")) : null,
      bouton("⧉", "Dupliquer", () => dupliquer(b, choisis.map((t) => t.id))),
      bouton("📋", "Copier", () => copier(b)),
      bouton("🏷", "Tags", () => {
        const partages = (choisis[0].tags || []).filter((nom) => choisis.every((t) => t.tags.includes(nom)));
        modifierTags(`${choisis.length} ${traduire("tubes sélectionnés")}`, partages, (tags) =>
          agir("modifier_tubes", { modifications: choisis.map((t) => ({ tube: t.id,
            tags: [...new Set([...t.tags.filter((x) => !partages.includes(x)), ...tags])].join(", ") })) }));
      }),
      bouton("🎫", "Étiquettes", () => CryoEtiquettes.ouvrir({ boite: b.id, tubes: choisis.map((t) => t.id) })),
      labguruRelie() ? bouton("📝", "Noter dans Labguru", () => noterDansLabguru(choisis)) : null,
      bouton("🗑", "Corbeille", async () => {
        if (await confirmer("Mettre les tubes sélectionnés à la corbeille ?", choisis.map((t) => `${t.position} — ${t.nom}`),
          "Mettre à la corbeille")) changerStatut("corbeille");
      }, "danger"),
      h("button", { type: "button", class: "tableau-boite-selection-fermer", title: traduire("Tout désélectionner"),
        "aria-label": traduire("Tout désélectionner"), onclick: () => { config.selectionTubes = []; sauver(b, config); rendre(); } }, "✕"));
  }

  /**
   * Pastille de couleur de bouchon. Un clic ouvre une petite palette de vraies pastilles (le nom en
   * info-bulle), au lieu d'une liste déroulante qui n'affichait que des noms.
   */
  function choixBouchon(actuel, changer, libelle = "Couleur du bouchon", repli = "#d1d5db") {
    const nomCouleur = (c) => c ? traduire(c.charAt(0).toUpperCase() + c.slice(1)) : traduire("Sans couleur");
    const pastille = h("i", { style: `--couleur-bouchon:${teinteBouchon(actuel) || repli}` });
    const bouton = h("button", { type: "button", class: "tableau-boite-bouchon",
      title: `${traduire("Couleur du bouchon")} : ${nomCouleur(actuel)}`, "aria-label": traduire(libelle),
      "aria-haspopup": "true", "aria-expanded": "false", onclick: (e) => { e.stopPropagation(); ouvrir(); } }, pastille);
    let palette = null, veille = 0;
    const fermer = () => {
      palette?.remove(); palette = null; bouton.setAttribute("aria-expanded", "false");
      clearInterval(veille);
      document.removeEventListener("pointerdown", dehors, true);
    };
    const dehors = (e) => { if (palette && !palette.contains(e.target) && e.target !== bouton) fermer(); };
    const choisir = (c) => {
      actuel = c; fermer();
      pastille.style.setProperty("--couleur-bouchon", teinteBouchon(c) || repli);
      bouton.title = `${traduire("Couleur du bouchon")} : ${nomCouleur(c)}`;
      bouton.focus(); changer(c);
    };
    function ouvrir() {
      if (palette) return fermer();
      const couleurs = [["", "#ffffff"], ...bouchonsProposes(actuel)];
      palette = h("div", { class: "palette-bouchon", role: "listbox", "aria-label": traduire(libelle),
        onkeydown: (e) => {
          const items = [...palette.querySelectorAll("button")], i = items.indexOf(document.activeElement);
          if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fermer(); bouton.focus(); }
          if (["ArrowRight", "ArrowDown"].includes(e.key)) { e.preventDefault(); items[(i + 1) % items.length]?.focus(); }
          if (["ArrowLeft", "ArrowUp"].includes(e.key)) { e.preventDefault(); items[(i - 1 + items.length) % items.length]?.focus(); }
        } },
        couleurs.map(([c, hex]) => h("button", { type: "button", role: "option", class: c ? "" : "sans",
          "aria-selected": String(c === (actuel || "")), title: nomCouleur(c), "aria-label": nomCouleur(c),
          style: `--nuance:${hex}`, onclick: (e) => { e.stopPropagation(); choisir(c); } })),
        h("button", { type: "button", class: "nuance-plus", title: "Autre couleur", "aria-label": "Autre couleur",
          onclick: (e) => { e.stopPropagation(); fermer(); ouvrirCouleur(bouton, teinteBouchon(actuel), { valider: choisir }); } }, texteBrut("+")));
      document.body.append(palette);
      const r = bouton.getBoundingClientRect(), p = palette.getBoundingClientRect();
      palette.style.left = `${Math.max(8, Math.min(innerWidth - p.width - 8, r.left - 6))}px`;
      palette.style.top = `${r.bottom + 6 + p.height > innerHeight ? r.top - p.height - 6 : r.bottom + 6}px`;
      bouton.setAttribute("aria-expanded", "true");
      document.addEventListener("pointerdown", dehors, true);
      // Le tableau se redessine souvent : la palette disparaît avec sa pastille.
      veille = setInterval(() => { if (!bouton.isConnected) fermer(); }, 250);
      (palette.querySelector('[aria-selected="true"]') || palette.querySelector("button"))?.focus();
    }
    return bouton;
  }

  /** Tous les modèles dans un menu, avec une recherche : plus simple quand il y en a beaucoup. */
  function choisirModele(ancre, modeles, actif, teinte, appliquer) {
    document.getElementById("menu-modeles")?.remove();
    const sansAccent = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const ligne = (m) => h("button", { type: "button", "aria-pressed": String((m?.id || null) === (actif || null)), style: m ? `--teinte:${teinte(m.nom || m.id)}` : null,
      onclick: () => { pop.hidePopover(); appliquer(m?.id || ""); } },
      h("i", { class: m ? null : "sans", "aria-hidden": "true" }), h("span", {}, m ? nomModeleColonnes(m) : traduire("Aucun modèle")),
      m ? h("small", {}, String((m.colonnes || []).length)) : null);
    const liste = h("div", { class: "menu-modeles-liste" });
    const montrer = () => {
      const q = sansAccent(cherche.value.trim());
      const trouves = modeles.filter((m) => sansAccent(nomModeleColonnes(m)).includes(q) || sansAccent(m.nom).includes(q));
      liste.replaceChildren(...(q ? [] : [ligne(null)]), ...trouves.map(ligne));
      if (!trouves.length) liste.append(h("p", { class: "aide" }, traduire("Aucun modèle trouvé")));
    };
    const cherche = h("input", { type: "search", placeholder: traduire("Chercher un modèle…"), "aria-label": traduire("Chercher un modèle…"), autocomplete: "off", oninput: () => montrer() });
    const pop = h("div", { popover: "auto", class: "menu-flottant menu-modeles", id: "menu-modeles",
      onkeydown: (e) => {
        const items = [...liste.querySelectorAll("button")], i = items.indexOf(document.activeElement);
        if (e.key === "Enter" && e.target === cherche) { e.preventDefault(); items[0]?.click(); }
        if (e.key === "ArrowDown") { e.preventDefault(); (items[i + 1] || items[0])?.focus(); }
        if (e.key === "ArrowUp") { e.preventDefault(); (i > 0 ? items[i - 1] : cherche).focus(); }
      } }, cherche, liste);
    montrer();
    document.body.append(pop);
    ouvrirPopover(pop, ancre);
    cherche.focus();
  }

  /** Amène une ligne dans la partie visible du tableau, sans bouger la fiche : la carte du tube ouvert reste à l'écran.
   * `avecSuite` : ses petits tubes, dessous, doivent se voir aussi. */
  function montrerLigne(ligne, avecSuite = false) {
    const zone = ligne?.closest(".tableau-boite-defilement");
    if (!zone) return;
    const z = zone.getBoundingClientRect(), l = ligne.getBoundingClientRect(), haut = z.top + (zone.querySelector("thead")?.offsetHeight || 0);
    if (l.top < haut || (avecSuite && l.bottom + 3 * l.height > z.bottom)) zone.scrollTop += l.top - haut;
    else if (l.bottom > z.bottom) zone.scrollTop += l.bottom - z.bottom;
  }

  /**
   * Tableau des tubes d'une boîte (ou des puits d'une plaque posée, avec `source`).
   * On écrit directement dans les cases : Entrée enregistre et descend d'une ligne, Échap annule,
   * ↑ ↓ passent d'une ligne à l'autre. Un Falcon montre, en retrait sous lui, les microtubes qu'il
   * contient, et une ligne pour en ranger d'autres.
   *
   * `source` (plaque posée) : { placeChoisie, ouverte(l), ouvrir(l), modifier(l, {nom|champs}),
   * creer(nom, puits), vider(lignes) }.
   */
  function dessiner(b, tubes, source = null) {
    const config = lire(b);
    if (!source && montre?.reprendre(b, tubes, config)) return h("template", { class: "tableau-boite-garde" });
    // Redessiné (enregistrement, actualisation), le tableau reste où il était ; rouvert, il repart du haut.
    const affiche = document.querySelector(".tableau-boite");
    if (affiche?.dataset.boite !== b.id || !affiche.getClientRects().length) config.defilement = config.ligneMontree = null;
    const plaque = Boolean((source && !source.portoir) || b.plaque);
    let colonnes = [], ordre = [], visibles = [], parCle = new Map(), colonnesVisibles = [];
    const enveloppe = h("section", { class: "tableau-boite" + (source ? " tableau-boite-puits" : ""), "data-boite": b.id,
      "aria-label": traduire(plaque ? "Puits" : "Tubes") });
    const rendre = () => {
      colonnes = catalogueColonnes(tubes, config, !source && !plaque);
      ({ ordre, visibles } = ordreEtVisibles(config, colonnes));
      parCle = new Map(colonnes.map((c) => [c.cle, c]));
      // « Pos » est la première colonne fixe (case, bouchon, position, sortie) : jamais déplacée.
      colonnesVisibles = ordre.filter((k) => k !== "position" && visibles.includes(k)).map((k) => parCle.get(k)).filter(Boolean);
      sauver(b, config);
      const lignes = [...tubes].sort((a, b2) => comparer(a, b2,
        parCle.get(config.tri.cle) || parCle.get("position"), config) * (config.tri.sens || 1));

      // Une seule ligne en haut : le choix d'un modèle, les modèles (qui défilent), leur gestion et les colonnes.
      // Le tri se fait d'un clic sur l'en-tête d'une colonne.
      // L'impression du plan de boîte est dans le menu de la vue 3D (« Imprimer le plan de la boîte »).
      const modeles = [...(etat.configuration?.modeles_tubes || []), ...(etat.configuration?.vues_colonnes_boites || [])];
      const actif = modeles.find((m) => m.id === config.vueActive);
      const appliquerModele = (id) => {
        const m = modeles.find((x) => x.id === id);
        config.vueActive = m?.id || null;
        if (m) {
          for (const d of m.definitions || []) {
            if (d.key && !config.personnelles.some((p) => p.cleDonnee === d.key)) {
              config.personnelles.push({ id: d.key.replace(/^personnel_/, ""), cleDonnee: d.key, libelle: d.label, numerique: !!d.numerique });
            }
          }
          config.ordre = ["position", ...m.ordre]; config.visibles = [...m.colonnes];
        }
        sauver(b, config); rendre();
      };
      // Chaque modèle a sa teinte, tirée de son nom : on le reconnaît d'un coup d'œil d'une boîte à l'autre.
      const teinte = (texte) => [...String(texte)].reduce((s, c) => (s * 31 + c.charCodeAt(0)) % 360, 7);
      const modifie = actif && JSON.stringify(actif.ordre.filter((k) => k !== "position"))
        !== JSON.stringify(config.ordre.filter((k) => k !== "position" && config.visibles.includes(k)
          && (k !== CHAMP_DESSUS || actif.ordre.includes(CHAMP_DESSUS))));
      const puceModele = (m) => h("button", { type: "button", role: "radio",
        class: "tableau-modele-puce" + (m.id === config.vueActive ? " actif" : ""),
        "aria-checked": m.id === config.vueActive ? "true" : "false", style: `--teinte:${teinte(m.nom || m.id)}`,
        title: (m.colonnes || []).map((k) => parCle.get(k) ? label(parCle.get(k)) : libVariable(k)).join(" · "),
        onclick: () => appliquerModele(m.id === config.vueActive ? "" : m.id) },
        h("i", { "aria-hidden": "true" }), nomModeleColonnes(m), h("small", {}, String((m.colonnes || []).length)));
      const rail = h("div", { class: "tableau-modeles-rail", role: "radiogroup", "aria-label": traduire("Modèle de colonnes"),
        onscroll: () => { if (rail.isConnected) config.railModeles = rail.scrollLeft; },
        // La molette verticale fait aussi défiler cette ligne.
        onwheel: (e) => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && rail.scrollWidth > rail.clientWidth) { e.preventDefault(); rail.scrollLeft += e.deltaY; } } },
        modeles.map(puceModele));
      const barreActions = h("div", { class: "tableau-boite-actions tableau-modeles" },
        h("button", { type: "button", class: "tableau-modeles-choisir", "aria-haspopup": "dialog", title: traduire("Choisir un modèle"),
          onclick: (e) => choisirModele(e.currentTarget, modeles, config.vueActive, teinte, appliquerModele) },
          traduire("Modèles"), h("span", { "aria-hidden": "true" }, " ▾")),
        rail,
        modifie ? h("button", { type: "button", class: "tableau-modele-modifie",
          title: traduire("Enregistrer l'ordre actuel dans ce modèle"),
          onclick: () => ouvrirModelesTubes({ ...actif, ordre: config.ordre.filter((k) => config.visibles.includes(k)) }) },
          traduire("Modèle modifié")) : null,
        h("button", { type: "button", class: "tableau-modeles-gerer", title: traduire("Gérer les modèles"), "aria-label": traduire("Gérer les modèles"),
          onclick: () => ouvrirModelesTubes() }, h("span", { "aria-hidden": "true" }, "⚙"), h("span", { class: "large-seulement" }, traduire("Gérer"))),
        h("button", { type: "button", class: "tableau-boite-colonnes-bouton", title: traduire("Colonnes"), "aria-label": traduire("Colonnes"),
          "aria-expanded": config.panneau ? "true" : "false", onclick: () => {
            config.panneau = !config.panneau; rendre();
          } }, h("span", { "aria-hidden": "true" }, "≡"), h("span", { class: "large-seulement" }, traduire("Colonnes"))));
      const toutesCochees = lignes.length > 0 && lignes.every((t) => config.selectionTubes?.includes(t.id));
      const triPos = config.tri.cle === "position";
      // Rangées par position, les lignes se glissent par leur poignée : les tubes prennent la place les uns des autres.
      const deplacables = triPos && !source && lignes.filter((t) => t.position).length > 1;
      const cles = ["position", ...colonnesVisibles.map((col) => col.cle)];
      const largeur = (cle) => config.largeurs[cle] || (cle === "position" ? (deplacables ? 194 : 178) : cle === "nom" ? 232 : 140);
      function appliquerLargeurs(table) {
        table.style.width = cles.reduce((total, cle) => total + largeur(cle), 0) + "px";
        table.style.tableLayout = "fixed";
        table.style.minWidth = "0";
        cles.forEach((cle, i) => { table.rows[0].cells[i].style.width = largeur(cle) + "px"; });
      }
      function poignee(cle) {
        let depart;
        return h("span", { class: "poignee-colonne", role: "separator", "aria-orientation": "vertical",
          title: traduire("Redimensionner la colonne"), onpointerdown: (e) => {
            if (e.button !== 0) return;
            e.preventDefault();
            const table = e.currentTarget.closest("table");
            const mesures = Array.from(table.rows[0].cells, (c) => c.offsetWidth);
            cles.forEach((k, i) => { config.largeurs[k] = mesures[i]; });
            depart = largeur(cle) - e.clientX;
            e.currentTarget.setPointerCapture(e.pointerId);
          }, onpointermove: (e) => {
            if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
            const minimum = cle === "position" ? (source ? 100 : 168) : cle === "nom" ? 152 : 60;
            config.largeurs[cle] = Math.max(minimum, Math.round(depart + e.clientX));
            appliquerLargeurs(e.currentTarget.closest("table"));
          }, onlostpointercapture: () => sauver(b, config),
          ondblclick: () => { delete config.largeurs[cle]; sauver(b, config); rendre(); }
        });
      }
      const tableau = h("div", { class: "tableau-boite-defilement", onscroll: () => { if (tableau.isConnected) config.defilement = [tableau.scrollTop, tableau.scrollLeft]; } },
        h("table", {},
          h("thead", {}, h("tr", {},
            h("th", { class: "tableau-boite-commandes", scope: "col",
              "aria-sort": triPos ? (config.tri.sens === -1 ? "descending" : "ascending") : "none" },
              h("input", { type: "checkbox", class: "tableau-boite-tout", checked: toutesCochees || null,
                "aria-label": traduire("Tout sélectionner"), onchange: (e) => {
                  config.selectionTubes = e.currentTarget.checked ? lignes.map((t) => t.id) : [];
                  sauver(b, config); rendre();
                } }),
              h("button", { type: "button", class: "tableau-boite-tri-entete", onclick: () => {
                config.tri.sens = triPos ? -(config.tri.sens || 1) : 1;
                config.tri.cle = "position"; rendre();
              } }, plaque ? traduire("Puits") : traduire("Pos"), triPos ? h("span", { class: "tableau-boite-fleche" }, config.tri.sens === -1 ? " ▼" : " ▲") : ""), poignee("position")),
            colonnesVisibles.map((col) => h("th", { scope: "col" }, h("button", { type: "button",
              class: "tableau-boite-tri-entete", onclick: () => {
                config.tri.sens = config.tri.cle === col.cle ? -(config.tri.sens || 1) : 1;
                config.tri.cle = col.cle; rendre();
              }, "aria-sort": config.tri.cle === col.cle ? (config.tri.sens === -1 ? "descending" : "ascending") : "none" },
              plaque && col.cle === "nom" ? traduire("Contenu") : col.personnel ? label(col) : traduire(label(col)),
              config.tri.cle === col.cle ? (config.tri.sens === -1 ? " ↓" : " ↑") : ""), poignee(col.cle))))),
          h("tbody", {},
            ligneNouveau(),
            lignes.flatMap((tube) => [ligneTube(tube), ...lignesMicrotubes(tube)]))));
      if (Object.keys(config.largeurs).length) appliquerLargeurs(tableau.querySelector("table"));
      // La première colonne change de largeur avec la langue et la taille du texte ; la ligne de saisie s'y accole.
      const premiere = tableau.querySelector("th");
      if (premiere && window.ResizeObserver) new ResizeObserver(() => tableau.style.setProperty("--premiere-colonne", `${premiere.offsetWidth}px`)).observe(premiere);
      const panneau = config.panneau ? construirePanneau(b, config, colonnes, ordre, visibles, rendre) : null;
      const selectionActive = barreSelection(b, lignes, config, rendre, source);
      const enPresse = source ? [] : presse.tubes.filter((id) => etat.tubes[id]);
      const bandeauColler = enPresse.length ? h("div", { class: "tableau-boite-presse", role: "status" },
        h("span", { class: "tableau-boite-presse-icone", "aria-hidden": "true" }, "⧉"),
        h("span", {}, `${enPresse.length} ${traduire(enPresse.length > 1 ? "tubes copiés" : "tube copié")}`,
          h("small", {}, ` · ${enPresse.slice(0, 3).map((id) => etat.tubes[id].nom).join(", ")}${enPresse.length > 3 ? "…" : ""}`)),
        h("button", { type: "button", class: "principal", onclick: () => coller(b) },
          `${traduire("Coller")} ${ui.position ? `${traduire("en")} ${ui.position}` : traduire("ici")}`),
        h("button", { type: "button", class: "tableau-boite-presse-vider", title: traduire("Vider"), "aria-label": traduire("Vider"),
          onclick: () => { presse.tubes = []; presse.texte = ""; rendre(); } }, "✕")) : null;
      const place = config.defilement, fiche = enveloppe.isConnected ? enveloppe.closest("#fiche") : null, haut = fiche?.scrollTop;
      // La barre de sélection vient sous le tableau (collée en bas) : en apparaissant, elle ne décale pas les lignes
      // au-dessus, sinon le clic suivant tombait sur la ligne d'à côté.
      enveloppe.replaceChildren(...[barreActions, panneau, bandeauColler, tableau, selectionActive].filter(Boolean));
      // Le tableau et le panneau restent où ils étaient : aussitôt, puis une fois la page mise en place.
      const remettre = () => {
        if (place) [tableau.scrollTop, tableau.scrollLeft] = place;
        if (config.railModeles) rail.scrollLeft = config.railModeles;
        if (fiche && fiche.scrollTop !== haut) fiche.scrollTop = haut;
      };
      // La case où l'on écrivait reste active après l'enregistrement (le tableau est redessiné).
      const poser = () => { replacer = remettre; remettre(); requestAnimationFrame(() => {
        remettre();
        // Le tube qu'on vient de choisir, en 3D ou ailleurs, défile une fois jusqu'à l'écran.
        const ouvert = !source && ui.tube;
        if (ouvert && config.ligneMontree !== ouvert) montrerLigne(enveloppe.querySelector(".tableau-boite-ligne.est-ouvert"), microtubes(etat.tubes[ouvert] || {}).length > 0);
        config.ligneMontree = ouvert || null;
        const actif = document.activeElement;
        const recent = config.reprise && Date.now() - (config.repriseQuand || 0) < 8000;
        if (!recent || (actif && actif !== document.body && !enveloppe.contains(actif))) return;
        const champ = enveloppe.querySelector(`[data-cible="${CSS.escape(config.reprise)}"]`);
        if (champ && champ !== actif) { champ.focus({ preventScroll: true }); champ.select?.(); montrerLigne(champ.closest("tr")); }
      }); };
      poser();
      // Choisir un tube ou une place ne change rien d'autre : le même tableau resservira (100 lignes × 13 colonnes
      // coûtent les deux tiers d'un redessin). Au moindre autre changement, il est refait.
      const cle = () => JSON.stringify([document.documentElement.lang, reglages(config), config.ajoutMicro, labguruRelie(), presse.tubes, presse.tubes.length ? ui.position : null]);
      const de = { etat, tubes: [...tubes], cle: cle() };
      let placeMontree = ui.position;
      if (!source) montre = { enveloppe, reprendre: (boite, actuels, c) => {
        if (boite !== b || etat !== de.etat || c !== config || enveloppe.closest("#fiche") === null || cle() !== de.cle
          || actuels.length !== de.tubes.length || actuels.some((t, i) => t !== de.tubes[i])) return false;
        for (const tr of enveloppe.querySelectorAll(".tableau-boite-ligne")) {
          const ouvert = tr.dataset.tube === ui.tube;
          if (tr.classList.contains("est-ouvert") === ouvert) continue;
          tr.classList.toggle("est-ouvert", ouvert);
          tr.querySelector(".tableau-boite-pos").setAttribute("aria-pressed", String(ouvert));
        }
        if (placeMontree !== ui.position) enveloppe.querySelector("tr.tableau-boite-nouveau")?.replaceWith(ligneNouveau());
        placeMontree = ui.position;
        poser();
        return true;
      } };
      const reprendre = (cible) => { config.reprise = cible; config.repriseQuand = Date.now(); };

      /** Case modifiable sur place. */
      function saisie(initiale, cible, enregistrer, attributs = {}, surFocus = null) {
        return h("input", { class: "tableau-boite-saisie", value: initiale, "data-cible": cible, spellcheck: "false",
          autocomplete: "off", ...attributs,
          onfocus: (e) => {
            config.reprise = cible;
            enveloppe.querySelectorAll("tr.a-le-focus").forEach((x) => x.classList.remove("a-le-focus"));
            e.currentTarget.closest("tr")?.classList.add("a-le-focus");
            surFocus?.();
          },
          onblur: (e) => {
            // Parti ailleurs (autre champ, 3D…) : on ne lui reprendra pas la main après l'enregistrement.
            if (e.relatedTarget && !enveloppe.contains(e.relatedTarget)) config.reprise = null;
            e.currentTarget.closest("tr")?.classList.remove("a-le-focus");
          },
          onkeydown: (e) => {
            const champ = e.currentTarget;
            if (e.key === "Escape") { champ.value = initiale; champ.blur(); return; }
            if (!["Enter", "ArrowDown", "ArrowUp"].includes(e.key)) return;
            e.preventDefault();
            const voisins = [...enveloppe.querySelectorAll(`input.tableau-boite-saisie[data-colonne="${CSS.escape(champ.dataset.colonne || "")}"]`)];
            const suivant = voisins[voisins.indexOf(champ) + (e.key === "ArrowUp" ? -1 : 1)];
            if (suivant) reprendre(suivant.dataset.cible);
            if (champ.value !== initiale) { champ.dispatchEvent(new Event("change")); initiale = champ.value; }
            if (suivant) suivant.focus(); else if (e.key === "Enter") champ.blur();
          },
          onchange: (e) => {
            const v = e.currentTarget.value;
            if (v === initiale) return;
            const key = attributs["data-colonne"];
            const nombre = config.personnelles.some(p => "perso:" + p.id === key && p.numerique)
              || etat.configuration?.bibliotheque_variables?.[key]?.genre === "nombre";
            if (nombre && v.trim() && !/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(v.trim())) {
              e.currentTarget.value = initiale;
              return message("Saisis un nombre, par exemple 12 ou 12,5.", true);
            }
            initiale = v;
            if (config.reprise === cible || !config.reprise) reprendre(cible);
            else config.repriseQuand = Date.now();
            enregistrer(v.trim());
          } });
      }

      async function enregistrerCellule(tube, col, v) {
        const cle = cleDonnee(col, config);
        if (source) return source.modifier(tube, col.cle === "nom" ? { nom: v } : { champs: { [cle]: v } });
        const modification = { tube: tube.id, attendu: { boite: tube.boite, statut: tube.statut } };
        if (col.cle === "nom") { modification.nom = v; modification.attendu.nom = tube.nom || ""; }
        else { modification.champs = { [cle]: v }; modification.attendu.champs = { [cle]: valeur(tube, col, config) }; }
        const resultat = await agir("modifier_tubes", { modifications: [modification] });
        // Refus (conflit, nom vide…) : on remet ce qui est enregistré.
        if (!resultat?.applique) globalThis.dessiner();
      }

      function boutonTags(t, enregistrer) {
        const tags = t.tags || [];
        const libelle = traduire("Tags");
        return h("button", { type: "button", class: "tags-ligne", title: tags.join(" · ") || libelle,
          "aria-label": `${libelle} · ${t.nom}`, onclick: () => modifierTags(t.nom, tags, enregistrer) },
          typeof iconeInterface === "function" ? iconeInterface("🏷") : libelle,
          tags.length ? h("b", {}, String(tags.length)) : null);
      }

      function ligneTube(tube) {
        const selectionnee = config.selectionTubes?.includes(tube.id) || false;
        const ouvert = source ? source.ouverte(tube) : ui.tube === tube.id;
        const micros = !source && estFalcon(tube) ? microtubes(tube) : null;
        const sorti = tube.statut === "sorti";
        const attributs = { class: `tableau-boite-ligne${sorti ? " est-sorti" : ""}${selectionnee ? " est-coche" : ""}${
          ouvert ? " est-ouvert" : ""}${micros?.length ? " est-falcon-plein" : ""}`, "data-tube": tube.id };
        const mobile = deplacables && tube.position;
        if (mobile) deposable(attributs, (o) => o.type === "tube" && o.id !== tube.id && etat.tubes[o.id]?.boite === b.id, (o) => rangerLigne(o.id, tube.id));
        return h("tr", attributs,
          h("td", { class: "tableau-boite-commandes" },
            mobile ? h("span", glissable({ class: "tableau-boite-glisser", title: traduire("Glisser pour changer de place") }, { type: "tube", id: tube.id }),
              "⠿", h("b", {}, texteBrut(tube.nom))) : null,
            h("input", { type: "checkbox", checked: selectionnee || null, "aria-label": `${traduire("Sélectionner")} ${tube.nom}`,
              onchange: (e) => {
                const selection = new Set(config.selectionTubes || []);
                e.currentTarget.checked ? selection.add(tube.id) : selection.delete(tube.id);
                if (!source) oublierPlace();
                config.selectionTubes = [...selection]; sauver(b, config); rendre();
              } }),
            source?.portoir ? choixBouchon(tube.bouchon || "", (c) => source.modifier(tube, { couleur: teinteBouchon(c) }),
              "Couleur du tube", tube.couleur_vue || undefined)
            : source ? null : choixBouchon(tube.bouchon || "", (c) => agir("modifier_tubes", { modifications: [{ tube: tube.id, bouchon: c,
              attendu: { boite: tube.boite, statut: tube.statut, bouchon: tube.bouchon || "" } }] })),
            // La position ouvre la fiche du tube (au-dessus du tableau) ; un second clic la referme.
            h("button", { type: "button", class: "tableau-boite-pos", title: traduire(source ? "Voir ce puits" : "Ouvrir la fiche du tube"),
              "aria-pressed": ouvert ? "true" : "false", "data-colonne": "position",
              onclick: source ? () => source.ouvrir(tube)
                : () => { ui.tube = ui.tube === tube.id ? null : tube.id; ui.position = null; globalThis.dessiner(); } },
              texteBrut(tube.position || "")),
            // Sortir (à emporter) : le bouton dit ce qu'il fait ; une fois le tube sorti, il propose de le remettre.
            source ? null : h("button", { type: "button", class: `tableau-boite-sortir${sorti ? " est-sorti" : ""}`,
              title: traduire(tube.statut === "sorti" ? "Remettre" : "Sortir"),
              "aria-label": `${traduire(tube.statut === "sorti" ? "Remettre" : "Sortir")} ${tube.nom}`,
              disabled: !["present", "sorti"].includes(tube.statut) || null, onclick: () => agir("modifier_tubes", {
                modifications: [{ tube: tube.id, statut: sorti ? "present" : "sorti",
                  attendu: { boite: tube.boite, statut: tube.statut } }] }) },
              h("span", {}, sorti ? "↩ " : "📤 ", traduire(sorti ? "Remettre" : "Sortir"))), boutonTags(tube, (tags) => source
                ? source.modifier(tube, { tags }) : agir("modifier_tube", { tube: tube.id, tags: tags.join(", ") }))),
          colonnesVisibles.map((col) => h("td", { "data-colonne": col.cle, class: col.cle !== "nom" ? null
            : `tableau-boite-col-nom${!micros ? "" : micros.length ? " avec-micros" : " avec-micros micros-vide"}` },
            col.cle === "nom" && micros ? boutonMicrotubes(tube, micros) : null,
            saisie(valeur(tube, col, config), `${tube.id}|${col.cle}`, (v) => enregistrerCellule(tube, col, v),
              { "data-colonne": col.cle, "aria-label": `${label(col)} · ${tube.position || ""}`,
                placeholder: col.cle === "nom" ? "" : "—" },
              () => {
                if (source) return;
                window.Vue3D?.surlignerTube?.(tube.id);
                oublierPlace();
              }))));
      }

      /** Lignes glissées sur une autre : les tubes se suivent dans le nouvel ordre, sur les mêmes places. */
      function rangerLigne(id, cible) {
        const places = lignes.filter((t) => t.position), ids = places.map((t) => t.id);
        const bloc = config.selectionTubes?.includes(id) ? ids.filter((x) => config.selectionTubes.includes(x)) : [id];
        if (bloc.includes(cible)) return;
        const suite = ids.filter((x) => !bloc.includes(x));
        suite.splice(suite.indexOf(cible) + (ids.indexOf(id) < ids.indexOf(cible) ? 1 : 0), 0, ...bloc);
        return placerTubes(suite.map((x, i) => [x, places[i].position]));
      }

      /** Bouton du Falcon : « ＋ microtubes » s'il est vide, sinon ▾ et leur nombre (replier / déplier). */
      function boutonMicrotubes(tube, micros) {
        const replie = config.replies.includes(tube.id);
        const vide = !micros.length;
        return h("button", { type: "button", class: `tableau-boite-micros${vide ? " vide" : ""}`,
          title: traduire(vide ? "Ranger des microtubes dans ce Falcon" : replie ? "Afficher les microtubes" : "Masquer les microtubes"),
          "aria-expanded": String(vide ? config.ajoutMicro === tube.id : !replie),
          onclick: () => {
            if (vide) {
              config.ajoutMicro = config.ajoutMicro === tube.id ? null : tube.id;
              if (config.ajoutMicro) reprendre(`${tube.id}|microtube`);
            } else {
              const r = new Set(config.replies);
              r.has(tube.id) ? r.delete(tube.id) : r.add(tube.id);
              config.replies = [...r];
            }
            sauver(b, config); rendre();
          } }, vide ? h("span", {}, "＋") : h("span", { class: "tableau-boite-chevron" }, replie ? "▸" : "▾"),
          h("b", {}, vide ? traduire("microtubes") : String(micros.length)));
      }

      /** Les microtubes d'un Falcon, en retrait sous lui, puis la ligne qui en range un de plus. */
      function lignesMicrotubes(tube) {
        if (source || !estFalcon(tube)) return [];
        const micros = microtubes(tube);
        if (micros.length ? config.replies.includes(tube.id) : config.ajoutMicro !== tube.id) return [];
        // Le serveur ne touche qu'à ce tube-là : deux saisies rapides ne s'écrasent pas.
        const changer = (m, quoi) => PetitsTubes.modifier(tube, [{ microtube: m.id, ...quoi }]);
        const lignesMicro = micros.map((m, i) => h("tr", { class: `tableau-boite-sous-ligne${m.statut === "sorti" ? " est-sorti" : ""}`, "data-tube": `${tube.id}:${m.id}` },
          h("td", { class: "tableau-boite-commandes" },
            h("span", { class: "tableau-boite-branche", "aria-hidden": "true" }),
            choixBouchon(m.bouchon || "", (c) => changer(m, { bouchon: c }),
              "Couleur du bouchon du microtube"),
            h("span", { class: "tableau-boite-sous-pos", title: traduire("Microtube dans le Falcon") }, texteBrut(`${tube.position || ""}·${i + 1}`)),
            h("button", { type: "button", class: `tableau-boite-sortir${m.statut === "sorti" ? " est-sorti" : ""}`,
              title: traduire(m.statut === "sorti" ? "Remettre" : "Sortir"),
              "aria-label": `${traduire(m.statut === "sorti" ? "Remettre" : "Sortir")} ${m.nom || ""}`,
              onclick: () => changer(m, { statut: m.statut === "sorti" ? "present" : "sorti" }) },
              h("span", {}, m.statut === "sorti" ? "↩ " : "📤 ", traduire(m.statut === "sorti" ? "Remettre" : "Sortir"))),
            h("button", { type: "button", class: "tableau-boite-sous-retirer", title: traduire("Retirer ce microtube du Falcon"),
              "aria-label": `${traduire("Retirer ce microtube du Falcon")} ${m.nom || ""}`, onclick: async () => {
                if (await confirmer("Retirer ce microtube du Falcon ?", [m.nom || ""], "Retirer")) {
                  changer(m, { retirer: true });
                }
              } }, "✕"), boutonTags(m, (tags) => changer(m, { tags }))),
          colonnesVisibles.map((col) => h("td", { "data-colonne": col.cle, class: col.cle === "nom" ? "tableau-boite-col-nom" : null },
            saisie(col.cle === "nom" ? m.nom || "" : m.champs?.[cleDonnee(col, config)] ?? "", `${tube.id}:${m.id}|${col.cle}`,
              (v) => changer(m, col.cle === "nom" ? { nom: v } : { champs: { [cleDonnee(col, config)]: v } }),
              { "data-colonne": col.cle, "aria-label": `${label(col)} · ${traduire("microtube")} ${i + 1}`, placeholder: "—" })))));
        const ajout = h("tr", { class: "tableau-boite-sous-ligne tableau-boite-sous-nouveau" },
          h("td", { class: "tableau-boite-commandes" },
            h("span", { class: "tableau-boite-branche fin", "aria-hidden": "true" }),
            h("span", { class: "tableau-boite-nouveau-plus", "aria-hidden": "true" }, "＋")),
          h("td", { class: "micro-ajout", colspan: Math.max(1, colonnesVisibles.length) },
            h("input", { class: "tableau-boite-micro-nom", "data-cible": `${tube.id}|microtube`, autocomplete: "off",
              placeholder: `${traduire("Ranger un microtube dans")} ${tube.nom || traduire("ce Falcon")}… (${traduire("Entrée")})`,
              "aria-label": traduire("Nom du microtube à ranger dans le Falcon"),
              onfocus: () => { config.reprise = `${tube.id}|microtube`; },
              onkeydown: (e) => {
                if (e.key === "Escape") { config.ajoutMicro = null; config.reprise = null; rendre(); return; }
                if (e.key !== "Enter") return;
                e.preventDefault();
                // Plusieurs noms d'un coup : séparés par des retours à la ligne ou des points-virgules.
                const noms = e.currentTarget.value.split(/[\n;]+/).map((x) => x.trim()).filter(Boolean);
                if (!noms.length) return;
                const bouchon = micros.at(-1)?.bouchon || tube.bouchon || "";
                config.ajoutMicro = null;
                config.replies = config.replies.filter((x) => x !== tube.id);
                reprendre(`${tube.id}|microtube`);
                sauver(b, config);
                PetitsTubes.modifier(tube, [], noms.map((nom) => ({ id: nouvelIdMicro(), nom, bouchon })));
              } })));
        return [ajout, ...lignesMicro];
      }

      /** Un tube existant est choisi : celui qui attendait son nom dans une case vide disparaît. */
      function oublierPlace() {
        if (!ui.position) return;
        placeMontree = ui.position = null;
        window.Vue3D?.oublierPosition?.();
        enveloppe.querySelector("tr.tableau-boite-nouveau")?.replaceWith(ligneNouveau());
      }

      /* Ligne « Nouveau tube » : on tape le nom, on choisit la couleur du bouchon et le type de
         tube, Entrée range le tube à la place choisie (ou la première libre) et la ligne reste prête
         pour le suivant. Pas de fenêtre : tout se passe dans le tableau. */
      function ligneNouveau() {
        const types = source ? [] : typesPossibles(b);
        const nouveau = config.nouveau ||= {};
        if (!types.includes(nouveau.type)) nouveau.type = types[0] || "";
        if (nouveau.bouchon === undefined) {
          nouveau.bouchon = [...tubes].reverse().find((t) => t.bouchon)?.bouchon || "";
        }
        const place = premierLibre(b, tubes, source);
        const choisie = Boolean(source ? source.placeChoisie && place === source.placeChoisie : ui.position && place === ui.position);
        const pleine = !place && (b.positions || []).length > 0;
        const nouveauNom = h("input", { class: "tableau-boite-nouveau-nom", "data-cible": "nouveau|nom", autocomplete: "off",
          // Plaque : on remplit un puits, on ne range pas un tube.
          placeholder: plaque ? (place ? `${traduire("Contenu du puits")} ${place}…` : traduire("Plaque pleine"))
            : place ? `${traduire("Nouveau tube en")} ${place}…` : pleine ? traduire("Boîte pleine") : traduire("Nouveau tube…"),
          disabled: pleine || null,
          "aria-label": traduire(plaque ? "Contenu du puits" : "Nom du nouveau tube"),
          onfocus: () => { config.reprise = "nouveau|nom"; },
          onkeydown: (e) => {
            if (e.key === "Enter") { e.preventDefault(); creerTube(e.currentTarget.value); }
            if (e.key === "Escape" && !source && ui.position) { ui.position = null; globalThis.dessiner(); }
          } });
        return h("tr", { class: "tableau-boite-nouveau" + (choisie ? " est-choisie" : "") },
          h("td", { class: "tableau-boite-commandes tableau-boite-nouvelle-place",
            title: traduire(choisie ? "Place choisie dans le plan" : "Première place libre") },
            h("span", { class: "tableau-boite-nouveau-plus", "aria-hidden": "true" }, "＋"),
            plaque ? null : choixBouchon(nouveau.bouchon, (c) => { nouveau.bouchon = c; }, "Couleur du bouchon du nouveau tube"),
            h("b", { class: "tableau-boite-nouveau-pos" }, place || "—")),
          h("td", { class: "tableau-boite-nouveau-saisie", colspan: Math.max(1, colonnesVisibles.length) },
            h("div", {},
              nouveauNom,
              plaque ? null : types.length > 1 ? h("select", { class: "tableau-boite-nouveau-type", title: traduire("Type de tube"),
                "aria-label": traduire("Type du nouveau tube"), onchange: (e) => { nouveau.type = e.currentTarget.value; } },
                types.map((t) => h("option", { value: t, selected: t === nouveau.type || null }, terme(t))))
                : null,
              h("button", { type: "button", class: "principal tableau-boite-creer", disabled: pleine || null,
                title: traduire(plaque ? "Remplir le puits" : "Ranger le tube"), onclick: () => creerTube(nouveauNom.value) },
                traduire(plaque ? "Remplir" : "Ranger")))));
      }

      async function creerTube(nom) {
        const libelle = String(nom || "").trim();
        if (!libelle || config.creationEnCours) return;
        const position = premierLibre(b, tubes, source);
        const nouveau = config.nouveau || {};
        config.creationEnCours = true;
        reprendre("nouveau|nom");
        try {
          const r = source ? await source.creer(libelle, position, teinteBouchon(nouveau.bouchon))
            : await agir("ajouter_tubes", { boite: b.id, noms: libelle, position, type_tube: nouveau.type || null,
              bouchon: nouveau.bouchon || "", modele: config.vueActive || "" });
          if (r && !source) {
            // La place est prise : la ligne passe à la suivante, prête pour le tube d'après.
            ui.position = null;
            globalThis.dessiner();
          }
        } finally { config.creationEnCours = false; }
      }
    };
    rendre();
    return enveloppe;
  }

  function construirePanneau(b, config, colonnes, ordre, visibles, rendre) {
    const parCle = new Map(colonnes.map((c) => [c.cle, c]));
    const vuePartagee = etat.configuration?.vues_colonnes_boites || [];
    // Comme sur la photo « Colonnes » : Nom en tête, toujours affiché et immobile ; « Pos » n'y figure pas.
    const listees = ["nom", ...ordre.filter((cle) => cle !== "nom" && cle !== "position")].filter((cle) => parCle.has(cle));
    const affichees = listees.filter((cle) => visibles.includes(cle)).length;
    const definition = h("div", { class: "tableau-boite-panneau", role: "dialog", "aria-label": traduire("Colonnes") },
      h("div", { class: "tableau-boite-panneau-titre" }, h("strong", {}, traduire("Colonnes")),
        h("span", { class: "tableau-boite-compte" }, `${affichees} ${traduire("sur")} ${listees.length} ${traduire("affichées")}`),
        h("button", { type: "button", title: traduire("Fermer"), "aria-label": traduire("Fermer"), onclick: () => {
          config.panneau = false; rendre();
        } }, "×")),
      h("div", {class:"modeles-actions-colonnes"},
        h("details", {}, h("summary", {}, "＋ ", traduire("Nouvelle colonne")),
          h("form", { class: "tableau-boite-ajout-colonne", onsubmit: (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const libelle = String(new FormData(form).get("libelle") || "").trim();
        if (!libelle || config.personnelles.some((p) => p.libelle.toLocaleLowerCase() === libelle.toLocaleLowerCase())
            || colonnes.some((c) => c.libelle.toLocaleLowerCase() === libelle.toLocaleLowerCase())) return;
        const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
        config.personnelles.push({ id, cleDonnee: `personnel_${id}`, libelle, numerique: !!form.elements?.numerique?.checked });
        config.ordre.push(`perso:${id}`); config.visibles.push(`perso:${id}`);
        sauver(b, config); rendre();
      } }, h("input", { name: "libelle", required:true, maxlength: 80, placeholder: traduire("Nom de la colonne"),
        "aria-label": traduire("Nouvelle colonne") }),
      h("label", {class:"case-nombre"}, h("input", {type:"checkbox",name:"numerique"}), "Numérique uniquement"),
      h("button", { type: "submit" }, "＋ ", traduire("Ajouter")))),
      h("button", { type: "button", onclick: () => ouvrirBibliothequeVariables((cles) => {
        for (const cle of cles) {
          if (!config.ordre.includes(cle)) config.ordre.push(cle);
          if (!config.visibles.includes(cle)) config.visibles.push(cle);
        }
        sauver(b, config); rendre();
      }) }, traduire("Chercher une variable"))),
      h("p", { class: "aide tableau-boite-consigne" },
        traduire("Cochez ce qu'il faut afficher ; glissez ⠿ ou utilisez ↑ ↓ pour changer l'ordre.")),
      h("div", { class: "tableau-boite-liste-colonnes" }, listees.map((cle) => {
        const col = parCle.get(cle);
        const personnel = cle.startsWith("perso:");
        const fixe = cle === "nom";
        // Rang dans la partie mobile de la liste (après Nom).
        const index = config.ordre.indexOf(cle);
        const mobiles = config.ordre.filter((x) => x !== "nom" && x !== "position" && parCle.has(x));
        const rang = mobiles.indexOf(cle);
        if (fixe) return h("div", { class: "tableau-boite-colonne est-fixe" },
          h("span", { class: "tableau-boite-poignee", "aria-hidden": "true" }, ""),
          h("input", { type: "checkbox", checked: true, disabled: true, "aria-label": `${traduire("Afficher la colonne")} ${label(col)}` }),
          h("span", { class: "tableau-boite-libelle-colonne" }, traduire(label(col))),
          h("button", { type: "button", class: "tableau-boite-ordre", disabled: true, "aria-label": traduire("Monter") }, "↑"),
          h("button", { type: "button", class: "tableau-boite-ordre", disabled: true, "aria-label": traduire("Descendre") }, "↓"));
        return h("div", { class: "tableau-boite-colonne", draggable: "true",
          ondragstart: (e) => { e.dataTransfer.setData("text/plain", cle); e.dataTransfer.effectAllowed = "move"; },
          ondragover: (e) => e.preventDefault(),
          ondrop: (e) => {
            e.preventDefault();
            const source = e.dataTransfer.getData("text/plain");
            const depuis = config.ordre.indexOf(source), vers = config.ordre.indexOf(cle);
            if (depuis >= 0 && vers >= 0) {
              config.ordre.splice(depuis, 1); config.ordre.splice(vers, 0, source); sauver(b, config); rendre();
            }
          } },
          h("span", { class: "tableau-boite-poignee", title: traduire("Glisser pour déplacer") }, "⠿"),
          h("input", { type: "checkbox", checked: visibles.includes(cle) || null, disabled: cle === "nom" || null,
            "aria-label": `${traduire("Afficher la colonne")} ${label(col)}`,
            onchange: (e) => {
              const actifs = new Set(config.visibles);
              e.currentTarget.checked ? actifs.add(cle) : actifs.delete(cle);
              if (!actifs.has("nom")) actifs.add("nom");
              if (cle === CHAMP_DESSUS) config.sansDessus = !actifs.has(cle);
              config.visibles = config.ordre.filter((x) => actifs.has(x)); sauver(b, config); rendre();
            } }),
          h("span", { class: "tableau-boite-libelle-colonne" }, label(col)),
          personnel ? h("small", { class: "tableau-boite-a-moi" }, traduire("à moi")) : null,
          h("button", { type: "button", class: "tableau-boite-ordre", title: traduire("Monter"), disabled: rang === 0 || null,
            onclick: () => deplacer(-1) }, "↑"),
          h("button", { type: "button", class: "tableau-boite-ordre", title: traduire("Descendre"), disabled: rang === mobiles.length - 1 || null,
            onclick: () => deplacer(1) }, "↓"),
          personnel ? h("button", { type: "button", class: "tableau-boite-supprimer-colonne", title: traduire("Supprimer cette colonne personnelle"),
            onclick: () => {
              const retiree = config.personnelles.find((p) => `perso:${p.id}` === cle);
              if (retiree && !config.masquees.includes(retiree.cleDonnee)) config.masquees.push(retiree.cleDonnee);
              config.personnelles = config.personnelles.filter((p) => `perso:${p.id}` !== cle);
              config.ordre = config.ordre.filter((x) => x !== cle);
              config.visibles = config.visibles.filter((x) => x !== cle);
              sauver(b, config); rendre();
            } }, "×") : null);

        function deplacer(decalage) {
          // Échange avec la colonne mobile voisine (Nom et Pos ne bougent pas).
          const voisine = mobiles[rang + decalage];
          if (!voisine) return;
          const j = config.ordre.indexOf(voisine);
          [config.ordre[index], config.ordre[j]] = [config.ordre[j], config.ordre[index]];
          sauver(b, config); rendre();
        }
      })),
      h("div", { class: "tableau-boite-raccourcis" },
        h("button", { type: "button", onclick: () => { config.sansDessus = false; config.visibles = config.ordre.slice(); sauver(b, config); rendre(); } }, traduire("Tout afficher")),
        h("button", { type: "button", onclick: () => { config.sansDessus = true; config.visibles = ["nom"]; sauver(b, config); rendre(); } }, traduire("Nom seul")),
        h("button", { type: "button", onclick: () => {
          config.ordre = colonnes.map((c) => c.cle); config.visibles = config.ordre.slice();
          config.sansDessus = false; config.tri = { cle: "position", sens: 1 }; sauver(b, config); rendre();
        } }, traduire("Ordre par défaut"))),
      h("div", { class: "tableau-boite-vues" },
        h("label", {}, h("span", {}, traduire("Vue partagée")),
          h("select", { value: config.vueActive || "", onchange: (e) => {
            const vue = vuePartagee.find((v) => v.id === e.currentTarget.value);
            if (!vue) {
              config.vueActive = null;
              config.ordre = colonnes.map((c) => c.cle); config.visibles = config.ordre.slice();
              sauver(b, config); rendre(); return;
            }
            for (const d of vue.definitions || []) {
              config.masquees = config.masquees.filter((cle) => cle !== d.key);
              if (!config.personnelles.some((p) => p.cleDonnee === d.key)) {
                config.personnelles.push({ id: d.key.replace(/^personnel_/, "") || d.key,
                  cleDonnee: d.key, libelle: d.label, numerique: !!d.numerique });
              }
            }
            config.ordre = [...vue.ordre]; config.visibles = [...vue.colonnes]; config.vueActive = vue.id;
            sauver(b, config); rendre();
          } }, h("option", { value: "" }, traduire("Choisir une vue")),
          vuePartagee.map((v) => h("option", { value: v.id, selected: config.vueActive === v.id || null }, texteBrut(v.nom))))),
        h("form", { class: "tableau-boite-enregistrer-vue", onsubmit: async (e) => {
          e.preventDefault();
          const nom = String(new FormData(e.currentTarget).get("nom") || "").trim();
          if (!nom) return;
          const colonnesPartagees = config.visibles.slice();
          const ordrePartage = config.ordre.filter((cle) => colonnesPartagees.includes(cle));
          const definitions = config.personnelles.filter((p) => colonnesPartagees.includes(`perso:${p.id}`))
            .map((p) => ({ key: p.cleDonnee, label: p.libelle, ...(p.numerique ? {numerique:true} : {}) }));
          const resultat = await agir("enregistrer_vue_colonnes_boite", { nom, colonnes: colonnesPartagees,
            ordre: ordrePartage, definitions });
          if (resultat?.applique) { config.vueActive = resultat.resultat; sauver(b, config); rafraichirVue(); }
        } }, h("input", { name: "nom", maxlength: 80, placeholder: traduire("Nom de la vue"),
          "aria-label": traduire("Nom de la vue") }), h("button", { type: "submit" }, traduire("Partager"))),
        config.vueActive ? h("button", { type: "button", class: "tableau-boite-retirer-vue", onclick: async () => {
          if (!(await confirmer("Supprimer la vue partagée ?", [
            vuePartagee.find((v) => v.id === config.vueActive)?.nom || config.vueActive,
          ], "Supprimer"))) return;
          const resultat = await agir("supprimer_vue_colonnes_boite", { id: config.vueActive,
            attendu: vuePartagee.find((v) => v.id === config.vueActive) });
          if (resultat?.applique) { config.vueActive = null; sauver(b, config); rafraichirVue(); }
        } }, traduire("Supprimer la vue partagée")) : null));
    function rafraichirVue() {
      // agir() a déjà remplacé la fiche à partir de l’état reçu du serveur.
      if (ui.boite === b.id) dessinerFiche();
      else rendre();
    }
    return definition;
  }

  function ouvrirPlanA4(identifiant) {
    const url = `/api/plan-boite-a4?id=${encodeURIComponent(identifiant)}`;
    return window.open(url, "_blank", "noopener");
  }

  /** Le tableau à l'écran entre dans la fiche refaite sans quitter la page : ni recréé, ni remis en page. */
  function garder(fiche, contenu) {
    const place = contenu.map((x) => x.querySelector?.(":scope > template.tableau-boite-garde")).find(Boolean);
    if (!place) return false;
    const neuf = place.parentNode, tableau = montre.enveloppe, ancien = tableau.parentNode;
    const entourer = (parent, reste, enfants, rang) => {
      for (const x of [...parent.childNodes]) if (x !== reste) x.remove();
      reste.before(...enfants.slice(0, rang)); reste.after(...enfants.slice(rang + 1));
    };
    const dedans = [...neuf.childNodes];
    ancien.className = neuf.className;
    entourer(ancien, tableau, dedans, dedans.indexOf(place));
    entourer(fiche, ancien, contenu, contenu.indexOf(neuf));
    return true;
  }

  window.CryoTableauBoite = { selection, garder, estFalcon, microtubes, nouvelIdMicro, typesPossibles, dessiner, ouvrirPlanA4, copier, coller, presse, dupliquer, replacer: () => replacer() };
})();
