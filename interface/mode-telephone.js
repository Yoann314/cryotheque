"use strict";

/* Mode téléphone : la même application et la même 3D, réduites aux gestes du congélateur (trouver, scanner,
 * sortir, remettre, déplacer, ajouter, noter). Chargé en tête de page pour que l'écran étroit n'affiche
 * jamais la version complète, même un instant ; les fonctions de app.js ne servent qu'à l'appel. */
(() => {
  // Réglages de l'appareil, pas de l'inventaire : sans « cryotheque- », preferences.js ne les renomme pas.
  const CLE = "telephone-cryotheque";      // « non » : la personne a demandé la version complète
  const petit = window.matchMedia("(max-width: 640px) and (pointer: coarse), (max-height: 500px) and (pointer: coarse)");
  let mode = false;       // celui de l'écran ; il ne change qu'avec un dessin complet
  const voulu = () => petit.matches && localStorage.getItem(CLE) !== "non";
  const enTelephone = () => mode;
  window.enTelephone = enTelephone;
  window.memoireComptee = () => petit.matches;      // la version complète, sur un téléphone, n'a pas plus de mémoire

  /* Un téléphone à court de mémoire ferme la page d'un coup, puis la rouvre : elle retomberait sans fin.
   * Une page visible qui n'a pas été quittée normalement revient donc en version téléphone et en liste, sans 3D,
   * jusqu'à ce qu'on la redemande. */
  const CLE_OUVERTE = "telephone-cryotheque-ouverte", CLE_PAUSE = "telephone-cryotheque-3d";
  if (petit.matches) {
    if (sessionStorage.getItem(CLE_OUVERTE)) { localStorage.setItem(CLE_PAUSE, "pause"); localStorage.removeItem(CLE); }
    const noter = () => { if (document.visibilityState === "visible") sessionStorage.setItem(CLE_OUVERTE, "oui"); else sessionStorage.removeItem(CLE_OUVERTE); };
    noter();
    document.addEventListener("visibilitychange", noter);
    window.addEventListener("pagehide", () => sessionStorage.removeItem(CLE_OUVERTE));
  }

  const marquer = () => {
    mode = voulu();
    document.documentElement.classList.toggle("telephone", enTelephone());
    document.documentElement.classList.toggle("telephone-possible", petit.matches);
  };
  marquer();
  const changer = () => {
    if (mode === voulu()) return;
    // Sur une tablette, c'est souvent le clavier qui vient de réduire la fenêtre : redessiner effacerait la saisie.
    if (document.activeElement?.matches("input, textarea, select, [contenteditable]")) {
      return document.addEventListener("focusout", () => setTimeout(changer, 400), { once: true });
    }
    marquer();
    if (typeof etat === "undefined" || !etat) return;
    window.Vue3D?.invalider?.();
    dessiner();
  };
  // Un navigateur en arrière-plan peut taire « change » : la taille de la fenêtre et le retour à l'écran le rattrapent.
  petit.addEventListener("change", changer);
  window.addEventListener("resize", changer);
  document.addEventListener("visibilitychange", changer);

  function basculer() {
    if (enTelephone()) localStorage.setItem(CLE, "non"); else localStorage.removeItem(CLE);
    location.reload();
  }

  const sans3d = () => localStorage.getItem(CLE_PAUSE) === "pause";
  const reprendre3d = () => { localStorage.removeItem(CLE_PAUSE); if (ui.appareil) choisirVue("3d"); else dessiner(); };

  /* Un appareil se parcourt en 3D ou en liste ; une boîte s'ouvre à plat (« 2D »), plus facile à toucher,
   * sauf si la personne a choisi la 3D sur ce téléphone. */
  const CLE_BOITE = "telephone-cryotheque-boite";
  const boiteAPlat = () => sans3d() || localStorage.getItem(CLE_BOITE) !== "3d";
  function choixVue() {
    const bouton = (nom, actif, choisir) => h("button", { type: "button", "aria-pressed": String(actif), onclick: choisir }, nom);
    const boite = ui.boite, plat = boiteAPlat();
    return h("div", { class: "segments tel-vues", role: "group", "aria-label": "Affichage" }, boite ? [
      bouton("2D", plat, () => { localStorage.setItem(CLE_BOITE, "2d"); dessiner(); }),
      bouton("3D", !plat, () => { localStorage.removeItem(CLE_PAUSE); localStorage.setItem(CLE_BOITE, "3d"); dessiner(); }),
    ] : [
      bouton("3D", !ui.liste, reprendre3d),
      bouton("Liste", Boolean(ui.liste), () => choisirVue("liste")),
    ]);
  }

  /** Avant chaque dessin : l'écran étroit a la 3D, la liste, et le plan à plat d'une boîte. */
  function preparer() {
    if (!enTelephone()) return;
    if (sans3d()) ui.liste = true;
    ui.excel = ui.tableur = null;
    ui.en3d = ui.boite ? !boiteAPlat() : !ui.liste;
    ui.duplicationBoites = null;
    ui.panneauFiltres = false;
    if (ui.config !== "etiquettes") ui.config = null;
    if (choix && choix.boite !== ui.boite) choix = null;
    navigation();
  }

  /* Pictogrammes de la barre du bas : une forme teintée et son trait, aux angles ronds comme les cartes. */
  const PICTOS = {
    appareils: ["M7.5 2.750h9a2.500 2.500 0 0 1 2.500 2.500v13.500a2.500 2.500 0 0 1-2.500 2.500h-9a2.500 2.500 0 0 1-2.500-2.500V5.250a2.500 2.500 0 0 1 2.500-2.500z", "M5 10h14M8.500 6v1.250M8.500 13v3.250"],
    sortis: ["M3.500 13.500h17v5A2.500 2.500 0 0 1 18 21H6a2.500 2.500 0 0 1-2.500-2.500z", "M9 3h6M10 3v11.500a2 2 0 0 0 4 0V3M18.500 9.750V4m-2.250 2.250L18.500 4l2.250 2.250", "M7 13.500H3.500v5A2.500 2.500 0 0 0 6 21h12a2.500 2.500 0 0 0 2.500-2.500v-5H17"],
    scanner: ["", "M4 8.500v-2A2.500 2.500 0 0 1 6.500 4h2M15.500 4h2A2.500 2.500 0 0 1 20 6.500v2M20 15.500v2a2.500 2.500 0 0 1-2.500 2.500h-2M8.500 20h-2A2.500 2.500 0 0 1 4 17.500v-2M7.500 12h9"],
    ajouter: ["M6.500 10.500h6v7a3 3 0 0 1-6 0z", "M5.250 3.250h8.500M6.500 3.250V17.500a3 3 0 0 0 6 0V3.250M6.500 10.500h6M18.500 9v6M15.500 12h6", ""],
    plus: ["M5.75 4h3a1.75 1.75 0 0 1 1.75 1.75v3a1.75 1.75 0 0 1-1.75 1.75h-3A1.75 1.75 0 0 1 4 8.75v-3A1.75 1.75 0 0 1 5.75 4zM15.25 4h3a1.75 1.75 0 0 1 1.75 1.75v3a1.75 1.75 0 0 1-1.75 1.75h-3A1.75 1.75 0 0 1 13.5 8.75v-3A1.75 1.75 0 0 1 15.25 4zM5.75 13.5h3a1.75 1.75 0 0 1 1.75 1.75v3a1.75 1.75 0 0 1-1.75 1.75h-3A1.75 1.75 0 0 1 4 18.25v-3A1.75 1.75 0 0 1 5.75 13.5zM15.25 13.5h3a1.75 1.75 0 0 1 1.75 1.75v3a1.75 1.75 0 0 1-1.75 1.75h-3A1.75 1.75 0 0 1 13.5 18.25v-3A1.75 1.75 0 0 1 15.25 13.5z", ""],
  };
  function picto(cle) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), [fond, trait, contour = fond] = PICTOS[cle];
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "tel-picto"); svg.setAttribute("aria-hidden", "true");
    for (const [classe, d] of [["fond", fond], ["trait", contour + trait]]) if (d) {
      const p = document.createElementNS(ns, "path");
      p.setAttribute("class", classe); p.setAttribute("d", d); svg.append(p);
    }
    return svg;
  }

  /* La barre du bas, sous le pouce. Elle s'efface dans une boîte, où tout l'écran sert aux tubes. */
  function navigation() {
    let barre = $("tel-nav");
    if (!barre) document.body.append(barre = h("nav", { id: "tel-nav", "aria-label": "Navigation" }));
    barre.hidden = Boolean(ui.boite);
    const sortis = tousSortis().length, page = ui.config || ui.recherche || pageLecture() ? "" : ui.telSortis ? "sortis" : "appareils";
    const langue = document.documentElement.lang;
    // Les boutons restent les mêmes d'un dessin à l'autre : un redessin pendant l'appui ferait perdre le clic.
    if (barre.dataset.langue !== langue || !barre.childElementCount) remplirBarre(barre, langue);
    for (const b of barre.children) {
      if (b.className === `tel-nav-${page}`) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    }
    const nombre = barre.querySelector(".tel-nav-sortis > b");
    nombre.textContent = sortis; nombre.hidden = !sortis;
  }
  function remplirBarre(barre, langue) {
    barre.dataset.langue = langue;
    const bouton = (cle, nom, onclick) => h("button", { type: "button", class: `tel-nav-${cle}`, onclick },
      picto(cle), h("span", {}, nom), cle === "sortis" ? h("b", { hidden: true }) : null);
    barre.replaceChildren(
      bouton("appareils", "Appareils", () => { fermerFiche(); ui.liste = sans3d(); aller(null); }),
      bouton("sortis", "Sortis", () => { fermerFiche(); aller(null); ui.telSortis = true; dessiner(); }),
      bouton("scanner", "Scanner", ouvrirScanner),
      bouton("ajouter", "Ajouter", () => choisirPlace()),
      bouton("plus", "Plus", () => { $("menu-principal").open = true; }));
  }

  const icone = (symbole) => iconeInterface(symbole);
  const pastille = (t) => h("i", { class: "tel-pastille", "aria-hidden": "true",
    style: couleurTube(t) ? `--couleur-tube:${couleurTube(t)}` : null });
  const carre = (b) => h("i", { class: "tel-pastille boite", "aria-hidden": "true", style: b.couleur ? `--couleur-tube:${b.couleur}` : null });
  /** Un geste enregistré se sent, sans message : l'écran le montre déjà, et la flèche du haut le défait. */
  const senti = (r) => { if (r?.applique && enTelephone()) navigator.vibrate?.(12); return r; };
  const poser = async (t, statut) => senti(await agir("modifier_tube", { tube: t.id, statut }));
  const microtubes = (t) => (window.CryoTableauBoite?.estFalcon(t) ? CryoTableauBoite.microtubes(t) : []);
  const poserPetit = async (t, m, statut) => senti(await PetitsTubes.poser(t, [m.id], statut));
  /** Tout ce qui est sorti : { t } pour un tube, { t, m } pour un petit tube pris dans un Falcon. */
  const tousSortis = () => Object.values(etat.tubes).filter((t) => etat.boites[t.boite] && ["present", "sorti"].includes(t.statut))
    .flatMap((t) => [...(t.statut === "sorti" ? [{ t }] : []), ...microtubes(t).filter((m) => m.statut === "sorti").map((m) => ({ t, m }))]);
  /** Le tube quitte la boîte : sa fiche se referme aussitôt. */
  const retirer = (t, statut) => { ui.tube = null; ui.position = null; return poser(t, statut); };
  const boutonStatut = (t, classe = "", m = null) => {
    const sorti = (m || t).statut === "sorti", statut = sorti ? "present" : "sorti";
    return h("button", { type: "button", class: `tel-statut${sorti ? " est-sorti" : ""} ${classe}`,
      onclick: (e) => { e.stopPropagation(); if (m) poserPetit(t, m, statut); else poser(t, statut); } },
      icone(sorti ? "📥" : "📤"), h("span", {}, sorti ? "Remettre" : "Sortir"));
  };
  /** Une ligne à toucher, avec son geste à droite. */
  const ligne = (ouvrir, avant, titre, detail, geste = null, attributs = {}) => h("li", { class: "tel-ligne", ...attributs },
    h("button", { type: "button", class: "tel-ouvrir", onclick: ouvrir }, avant,
      h("span", { class: "tel-textes" }, h("strong", {}, texteBrut(titre)), [detail].flat().filter(Boolean).map((x) => h("small", {}, texteBrut(x))))),
    geste);
  const occupants = (b) => Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  /** L'adresse sans le nom de l'appareil, déjà écrit au-dessus. */
  const adresseCourte = (b) => {
    const nom = etat.appareils.find((a) => a.id === b.appareil)?.nom || "";
    return b.adresse.startsWith(nom) ? b.adresse.slice(nom.length).replace(/^[\s/·:›>-]+/, "") || b.adresse : b.adresse;
  };

  // --- Accueil : les appareils, puis ce qui est sorti -------------------------------------------

  function vignetteAppareil(a) {
    const zone = h("span", { class: "tel-vignette", "aria-hidden": "true" });
    if (sans3d()) zone.append(icone("🧊") || "");
    else import("./3d/vignettes.js").then(({ placerVignette3d }) => zone.replaceChildren(placerVignette3d("un-appareil",
      icone("🧊") || "", { appareil: a.id, forme: [a.genre, a.allure, a.type, a.dimensions, a.etages?.length].flat().join("/") })))
      .catch(() => {});
    return zone;
  }

  /** Les dernières boîtes ouvertes sur ce téléphone : on y revient sans cesse. */
  const RECENTES = "cryotheque-boites-recentes";      // propre à l'inventaire ouvert : preferences.js s'en charge
  const recentes = () => { try { return JSON.parse(localStorage.getItem(RECENTES) || "[]").filter((id) => etat.boites[id]); } catch { return []; } };
  const noterRecente = (b) => localStorage.setItem(RECENTES, JSON.stringify([b.id, ...recentes().filter((id) => id !== b.id)].slice(0, 8)));
  const compter = (n, un, plusieurs) => `${n.toLocaleString(langueCryo)} ${traduire(n > 1 ? plusieurs : un)}`;

  /** Ce qui attend d'être remis, boîte par boîte. */
  function pageSortis() {
    const groupes = new Map();
    for (const x of tousSortis()) groupes.set(x.t.boite, [...(groupes.get(x.t.boite) || []), x]);
    const ouvrir = (x) => { if (x.m) PetitsTubes.retenir([{ id: x.t.id, microtubes: [{ id: x.m.id }] }]); ouvrirBoite(x.t.boite, x.t.id);
      ui.telRetour = { tube: x.t.id, revenir: () => { aller(null); ui.telSortis = true; dessiner(); } }; };
    const toutRemettre = async (b, siens) => {
      const tubes = siens.filter((x) => !x.m).map((x) => ({ tube: x.t.id, statut: "present" })), petits = new Map();
      for (const x of siens) if (x.m) petits.set(x.t, [...(petits.get(x.t) || []), x.m.id]);
      if (tubes.length) await agir("modifier_tubes", { modifications: tubes });
      for (const [t, ids] of petits) await PetitsTubes.poser(t, ids, "present");
    };
    $("vue").className = "tel-boites";
    $("vue").replaceChildren(
      h("div", { class: "tel-titre" }, h("h1", {}, "Sortis en ce moment"), h("p", {}, "Leur place reste réservée jusqu'à ce qu'ils reviennent.")),
      ...(groupes.size ? [...groupes].sort(([x], [y]) => etat.boites[x].adresse.localeCompare(etat.boites[y].adresse, undefined, { numeric: true })).map(([id, siens]) => {
        const b = etat.boites[id];
        return h("section", { class: "tel-groupe" },
          h("div", { class: "tel-groupe-titre" }, carre(b), h("span", { class: "tel-textes" }, h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse))),
            siens.length > 1 ? h("button", { type: "button", onclick: () => toutRemettre(b, siens) }, "Tout remettre") : null),
          h("ul", { class: "tel-liste" }, siens.sort((x, y) => (x.m || x.t).nom.localeCompare((y.m || y.t).nom, undefined, { numeric: true })).map((x) => ligne(() => ouvrir(x),
            x.m ? tuile("", teinteBouchon(x.m.bouchon)) : tuile(x.t.position, couleurTube(x.t)), (x.m || x.t).nom,
            x.m ? `${x.t.nom} · ${x.t.position || ""}` : termeFourni(x.t.type), boutonStatut(x.t, "", x.m)))));
      }) : [h("div", { class: "tel-vide" }, icone("🧺"), h("p", {}, "Tout est rangé."))]));
  }

  /** Un appui long prend l'appareil : on le lâche à la place d'un autre de la même salle. */
  function rangeable(attributs, a, visibles) {
    if (visibles.length < 2) return attributs;
    const piece = { piece: "appareil", appareil: a.id };
    return deposable(glissable(attributs, piece), (x) => Pieces.essayer(x, piece)?.texte,
      async (x) => senti(await Pieces.deposer(x, piece)));
  }

  function accueil() {
    ui.telRetour = null;
    if (ui.telSortis) return pageSortis();
    const boites = {}, tubes = {};
    for (const b of Object.values(etat.boites)) boites[b.appareil] = (boites[b.appareil] || 0) + 1;
    for (const t of Object.values(etat.tubes)) {
      const b = ["present", "sorti"].includes(t.statut) && etat.boites[t.boite];
      if (b) tubes[b.appareil] = (tubes[b.appareil] || 0) + 1;
    }
    const salles = listeSalles();
    const visibles = etat.appareils.filter(dansSalleCourante);
    const vues = recentes().map((id) => etat.boites[id]);
    $("vue").className = "tel-accueil";
    $("vue").replaceChildren(...[
      sans3d() ? h("div", { class: "tel-pause" }, h("p", {}, "La page s'était fermée toute seule. La 3D est en pause sur ce téléphone."),
        h("button", { type: "button", onclick: reprendre3d }, "Réactiver la 3D")) : null,
      vues.length ? h("section", { class: "tel-recentes" }, h("h2", {}, "Vues récemment"), h("div", { class: "tel-defile" }, vues.map((b) =>
        h("button", { type: "button", class: "tel-recente", style: b.couleur ? `--couleur-tube:${b.couleur}` : null, onclick: () => ouvrirBoite(b.id) },
          h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse)))))) : null,
      salles.length > 1 ? h("div", { class: "tel-defile tel-salles", role: "group", "aria-label": "Salle" }, [null, ...salles].map((s) =>
        h("button", { type: "button", "aria-pressed": String((ui.salle ?? null) === s), onclick: () => choisirSalle(s) }, texteBrut(nomSalle(s))))) : null,
      visibles.length ? h("div", { class: "tel-appareils" }, visibles.map((a) =>
        h("button", rangeable({ type: "button", class: "tel-appareil", "data-presence": a.id, onclick: () => aller(a.id) }, a, visibles), vignetteAppareil(a),
          h("span", { class: "tel-textes" }, h("span", { class: "tel-nom" }, h("strong", {}, texteBrut(a.nom)),
            a.temperature ? h("span", { class: "tel-degres" }, texteBrut(afficherTemperature(a.temperature).replace(/\s*\(.*\)/, ""))) : null),
            h("small", {}, texteBrut(`${compter(boites[a.id] || 0, "boîte", "boîtes")} · ${compter(tubes[a.id] || 0, "tube", "tubes")}`)), alerteEntretien(a)))))
        : h("p", { class: "aide" }, "Aucun appareil pour l'instant. Ajoutez-les depuis l'ordinateur."),
    ].filter(Boolean));
  }

  // --- Recherche : les tubes ou les boîtes trouvés, un par ligne ----------------------------------

  function resultats() {
    const texte = $("recherche").value.trim(), cherche = texte.toLocaleLowerCase();
    const tubes = ui.recherche.tubes.map((t) => etat.tubes[t.id]).filter((t) => t && etat.boites[t.boite]);
    const boites = ui.recherche.boites.map((b) => etat.boites[b.id]).filter(Boolean);
    // « hippocampe » trouve une boîte et ses 80 tubes : on montre d'abord ce qui porte ce nom.
    if (ui.telRecherche?.texte !== texte) ui.telRecherche = { texte, onglet: !boites.length || tubes.some((t) => t.nom.toLocaleLowerCase().includes(cherche)) && tubes.length ? "tubes" : "boites" };
    const choix = ui.telRecherche;
    const ouvrir = (boite, tube = null) => {
      document.activeElement?.blur();
      $("recherche").value = "";
      ui.recherche = null;
      ui.liste = false;
      ouvrirBoite(boite, tube);
      ui.telRetour = { tube, revenir: () => { $("recherche").value = texte; chercher(texte); } };
    };
    const onglet = (cle, libelle, nombre) => h("button", { type: "button", "aria-pressed": String(choix.onglet === cle),
      onclick: () => { choix.onglet = cle; resultats(); } }, texteBrut(`${traduire(libelle)} (${nombre})`));
    // Un petit tube trouvé dans un Falcon a sa propre ligne, avec son propre geste.
    const lignesTubes = tubes.flatMap((t) => {
      const petits = new Set((ui.recherche.tubes.find((y) => y.id === t.id)?.microtubes || []).map((m) => m.id)), siens = microtubes(t).filter((m) => petits.has(m.id));
      return [...(!siens.length || t.nom.toLocaleLowerCase().includes(cherche) ? [{ t }] : []), ...siens.map((m) => ({ t, m }))];
    });
    const MAX = 80, trouves = choix.onglet === "tubes" ? lignesTubes : boites;
    $("vue").className = "tel-boites";
    $("vue").replaceChildren(...[
      h("div", { class: "segments tel-onglets", role: "group" }, onglet("tubes", "Tubes", lignesTubes.length), onglet("boites", "Boîtes", boites.length)),
      trouves.length ? h("ul", { class: "tel-liste" }, trouves.slice(0, MAX).map((x) => choix.onglet === "tubes"
        ? ligne(() => { if (x.m) PetitsTubes.retenir([{ id: x.t.id, microtubes: [{ id: x.m.id }] }]); ouvrir(x.t.boite, x.t.id); },
          x.m ? tuile("", teinteBouchon(x.m.bouchon)) : tuile(x.t.position, couleurTube(x.t)), (x.m || x.t).nom,
          [[x.m ? x.t.nom : "", etat.boites[x.t.boite].contenu].filter(Boolean).join(" · "), etat.boites[x.t.boite].adresse], boutonStatut(x.t, "discret", x.m))
        : ligne(() => ouvrir(x.id), carre(x), x.contenu, x.adresse)))
        : h("div", { class: "tel-rien" }, h("p", { class: "aide" }, "Rien trouvé."), !lignesTubes.length && !boites.length ? pistesRecherche() : null),
      trouves.length > MAX ? h("p", { class: "aide" }, "Précisez la recherche pour voir les suivants.") : null,
    ].filter(Boolean));
  }

  /** Referme la fiche ; si elle venait d'une recherche ou de la page « Sortis », on y revient. */
  function refermer() {
    const retour = ui.telRetour;
    ui.telRetour = null;
    fermerFiche();
    if (retour) retour.revenir(); else dessiner();
  }

  // --- Liste des boîtes d'un appareil ------------------------------------------------------------

  function liste(a) {
    const compte = {};
    for (const t of Object.values(etat.tubes)) if (["present", "sorti"].includes(t.statut)) compte[t.boite] = (compte[t.boite] || 0) + 1;
    const boites = Object.values(etat.boites).filter((b) => b.appareil === a.id)
      .sort((x, y) => x.adresse.localeCompare(y.adresse, undefined, { numeric: true }));
    const places = new Map(a.blocs.flatMap((bloc) => bloc.lignes.flatMap((l) => l.groupes.flat())).filter((p) => p?.boite).map((p) => [p.boite, p]));
    $("vue").className = "tel-boites";
    $("vue").replaceChildren(
      h("div", { class: "tel-barre" },
        h("button", { type: "button", onclick: () => { ui.liste = false; aller(null); } }, icone("‹"), traduire("Retour")),
        h("strong", {}, texteBrut(a.nom)),
        choixVue()),
      ...(boites.length ? [...parEtage(a, boites)].map(([titre, siennes]) => h("section", { class: "tel-groupe" },
        titre ? h("h2", {}, texteBrut(titre)) : null,
        h("ul", { class: "tel-liste" }, siennes.map((b) => ligne(() => ouvrirBoite(b.id), carre(b), b.contenu, adresseCourte(b),
          h("span", { class: "tel-compte" }, texteBrut(b.capacite ? `${compte[b.id] || 0} / ${b.capacite}` : String(compte[b.id] || 0)),
            b.capacite ? h("i", { style: `--taux:${Math.min(100, Math.round(100 * (compte[b.id] || 0) / b.capacite))}%` }) : null),
          echangeable(b, places))))))
        : [h("div", { class: "tel-vide" }, icone("📦"), h("p", {}, "Aucune boîte dans cet appareil."))]),
      h("div", { class: "tel-pied" }, piecesDe(a).length > 1 ? h("button", { type: "button", onclick: () => deplacerPiece(a) }, "⇄ Déplacer un rack ou un tiroir…") : null,
        h("button", { type: "button", onclick: () => dialogueEntretien({ appareil: a.id }) }, "🔧 Noter un entretien…"),
        boites.length ? h("button", { type: "button", onclick: () => ouvrirPlanUrgence(a.id) }, "🚨 Plan d'urgence") : null));
  }

  /** Un appui long prend une boîte de la liste : lâchée sur une autre, elles échangent leurs places. */
  function echangeable(b, places) {
    if (b.empruntee) return {};
    const place = places.get(b.id);
    const possible = (x) => {
      const autre = x.type === "boite" && x.id !== b.id && etat.boites[x.id], sienne = places.get(x.id);
      return autre && place && sienne && !b.empruntee && place.compatibles?.includes(autre.gabarit) !== false && sienne.compatibles?.includes(b.gabarit) !== false
        && `${traduire(caseEtagere(place.adresse) ? "Poser dessus" : "Échanger avec")} ${b.contenu}`;
    };
    return deposable(glissable({}, { type: "boite", id: b.id }), possible, async (x) => senti(await deposerBoite(x.id, place)));
  }

  /** Les racks, tiroirs et étages d'un appareil, sous la forme que comprend deplacer.js. */
  function piecesDe(a) {
    if (a.description?.hierarchie_libre) return [];
    if (a.genre === "tiroirs") return (a.rangees_tiroirs || []).flat().map((t) => ({ piece: "tiroir", appareil: a.id, tiroir: t.numero }));
    const racks = [...(a.racks || [])].filter((r) => r.id && r.genre !== "pile").sort((x, y) => x.etage - y.etage || x.position - y.position);
    return [...(a.etages || []).map((e) => ({ piece: "etage", appareil: a.id, etage: e.numero })),
      ...racks.map((r) => ({ piece: "rack", id: r.id, appareil: a.id, etage: r.etage, position: r.position })),
      ...racks.flatMap((r) => (r.tiroirs?.length > 1 ? r.tiroirs.map((_, i) => ({ piece: "tiroir", appareil: a.id, etage: r.etage, rack: r.position, tiroir: i + 1 })) : []))];
  }
  /** Les emplacements de rack restés vides. */
  const placesDeRack = (a) => (a.etages || []).flatMap((e) => Array.from({ length: Number(a.description?.etages?.[e.numero - 1]?.racks) || 0 }, (_, i) => i + 1)
    .filter((position) => !(a.racks || []).some((r) => r.etage === e.numero && r.position === position))
    .map((position) => ({ piece: "rack", appareil: a.id, etage: e.numero, position })));

  /** Déplacer une pièce entière sans viser dans la 3D : la pièce, puis où elle va. */
  function deplacerPiece(a) {
    const d = $("dialogue");
    if (d.open) return;
    const siennes = piecesDe(a), partout = [...siennes, ...etat.appareils.filter((x) => x.id !== a.id).flatMap(piecesDe), ...etat.appareils.flatMap(placesDeRack)];
    const titre = (p) => {
      const rack = p.rack && etat.appareils.find((x) => x.id === p.appareil).racks.find((r) => r.etage === p.etage && r.position === p.rack);
      return [Pieces.nom(p), rack && termeFourni(rack.nom), p.piece !== "etage" && p.etage && Pieces.nom({ piece: "etage", appareil: p.appareil, etage: p.etage })].filter(Boolean).join(" · ");
    };
    const possibles = (p) => partout.map((c) => ({ c, effet: Pieces.essayer(p, c) })).filter((x) => x.effet);
    const bougent = siennes.filter((p) => partout.some((c) => Pieces.essayer(p, c)));
    if (!bougent.length) return message("Rien ne peut s'échanger dans cet appareil.", true);
    const genres = [["rack", "Racks"], ["tiroir", "Tiroirs"], ["etage", "Étages"]];
    const quoi = h("select", { name: "quoi", required: true }, genres.map(([genre, nom]) => {
      const du = bougent.map((p, i) => [p, i]).filter(([p]) => p.piece === genre);
      return du.length ? h("optgroup", { label: traduire(nom) }, du.map(([p, i]) => h("option", { value: i }, texteBrut(titre(p))))) : null;
    }));
    const vers = h("select", { name: "vers", required: true });
    let choisies = [];
    const remplir = () => {
      choisies = possibles(bougent[Number(quoi.value)]);
      const groupes = new Map();
      choisies.forEach((x, i) => groupes.set(x.c.appareil, [...(groupes.get(x.c.appareil) || []), h("option", { value: i },
        texteBrut(x.c.piece === "rack" && !x.c.id ? x.effet.texte : `${traduire("Échanger avec")} ${titre(x.c)}`))]));
      vers.replaceChildren(...[...groupes].map(([id, options]) => h("optgroup", { label: texteBrut(etat.appareils.find((x) => x.id === id).nom) }, options)));
    };
    quoi.addEventListener("change", remplir);
    remplir();
    d.replaceChildren(h("h3", {}, "Déplacer un rack ou un tiroir"), formulaire(async () => {
      const p = bougent[Number(quoi.value)], { c } = choisies[Number(vers.value)];
      d.close();
      senti(await Pieces.deposer(p, c));
    }, h("p", { class: "aide" }, "Tout ce qu'il contient le suit."), champ("Quoi", quoi), champ("Où", vers),
    h("div", { class: "actions" }, h("button", { class: "principal" }, "Déplacer"), h("button", { type: "button", onclick: () => d.close() }, "Annuler"))));
    d.showModal();
  }

  /** Les boîtes sous le nom de leur étagère (ou canister), dans l'ordre de l'appareil. */
  function parEtage(a, boites) {
    const etage = new Map();
    for (const bloc of a.blocs) for (const l of bloc.lignes) for (const g of l.groupes) for (const p of g)
      if (p?.adresse) etage.set(p.adresse, [bloc.titre].flat().filter(Boolean).join(" · "));
    const groupes = new Map();
    for (const b of boites) { const nom = etage.get(b.adresse) || ""; groupes.set(nom, [...(groupes.get(nom) || []), b]); }
    return groupes;
  }

  // --- Choisir plusieurs tubes d'une boîte ---------------------------------------------------------

  let choix = null;      // { boite, ids } pendant le choix
  function choisir(b, tubes) {
    choix ||= { boite: b.id, ids: new Set() };
    ui.tube = ui.position = null;
    const tous = tubes.every((t) => choix.ids.has(t.id));      // une ligne déjà choisie en entier se retire
    for (const t of tubes) if (tous) choix.ids.delete(t.id); else choix.ids.add(t.id);
    dessiner();
  }
  const finirChoix = () => { choix = null; dessiner(); };

  function ficheChoix(b) {
    const choisis = occupants(b).filter((t) => choix.ids.has(t.id)), dedans = choisis.filter((t) => t.statut === "present"), dehors = choisis.filter((t) => t.statut === "sorti");
    const poserTous = async (tubes, statut) => {
      const r = await agir("modifier_tubes", { modifications: tubes.map((t) => ({ tube: t.id, statut, attendu: { boite: t.boite, statut: t.statut } })) });
      if (r?.applique) { choix = null; dessiner(); senti(r); }
    };
    const geste = (symbole, nom, n, onclick, classe = "") => h("button", { type: "button", class: `tel-grand ${classe}`, onclick }, icone(symbole), h("span", {}, `${traduire(nom)}${n > 1 ? ` (${n})` : ""}`));
    return h("div", { class: "tel-fiche" },
      entete(finirChoix, "Fermer", h("h2", {}, choisis.length ? compter(choisis.length, "tube choisi", "tubes choisis") : "Choisir des tubes"),
        h("small", {}, "Touchez les tubes, ou le nom d'une ligne ou d'une colonne.")),
      choisis.length ? h("div", { class: "tel-gestes" },
        dedans.length ? geste("📤", "Sortir", dedans.length, () => poserTous(dedans, "sorti"), "tel-statut") : null,
        dehors.length ? geste("📥", "Remettre", dehors.length, () => poserTous(dehors, "present"), "tel-statut est-sorti") : null,
        geste("📦", "Déplacer", choisis.length, () => choisirPlace(choisis)),
        geste("🎫", "Étiquettes", choisis.length, () => CryoEtiquettes.ouvrir({ boite: b.id, tubes: choisis.map((t) => t.id) }))) : null,
      choisis.length ? h("div", { class: "tel-choisis" }, choisis.map((t) => h("span", { style: couleurTube(t) ? `--teinte:${couleurTube(t)};--encre-teinte:${contrasteCouleur(couleurTube(t))}` : null },
        texteBrut(t.nom)))) : null);
  }

  // --- Plan à plat d'une boîte : un carré par place, à la couleur du bouchon, comme dans Excel --------

  /** Ce qui distingue les noms d'une même boîte (« M12-01, M12-02 » : « 01, 02 »), s'il tient dans un carré. */
  function abreges(tubes) {
    const noms = tubes.map((t) => t.nom);
    let n = 0;
    if (noms.length > 1) while (noms.every((x) => x[n] && x[n] === noms[0][n])) n++;
    while (n && /\d/.test(noms[0][n - 1])) n--;
    const courts = noms.map((x) => { const reste = x.slice(n).trim() || x; return reste.length <= 4 ? reste : x.match(/\d[\d.]*[a-z]?$/i)?.[0] || ""; });
    const compte = (liste) => liste.reduce((m, x) => m.set(x, (m.get(x) || 0) + 1), new Map());
    // Deux séries aux mêmes numéros : tous prennent leur première lettre, pas seulement ceux qui se répètent.
    const melange = [...compte(courts.filter(Boolean)).values()].some((v) => v > 1);
    const precis = courts.map((x, i) => (melange && x && x !== noms[i] ? noms[i][0] + x : x)), restes = compte(precis);
    return new Map(tubes.map((t, i) => [t.id, courts[i] && precis[i].length <= 4 && restes.get(precis[i]) === 1 ? precis[i] : ""]));
  }
  const tuile = (texte, teinte) => h("i", { class: "tel-tuile", style: teinte ? `--teinte:${teinte};--encre-teinte:${contrasteCouleur(teinte)}` : null }, texteBrut(texte || ""));

  function plan(b) {
    const parPlace = new Map(occupants(b).map((t) => [t.position, t]));
    const places = b.positions || [];
    const enGrille = places.length && b.colonnes > 2 && places.every((p) => p.ligne && p.colonne);
    const courts = b.colonnes <= 12 ? abreges([...parPlace.values()]) : new Map();
    const rond = (p) => {
      const t = parPlace.get(p.texte), choisi = choix ? Boolean(t && choix.ids.has(t.id)) : t ? ui.tube === t.id : ui.position === p.texte;
      const attributs = { type: "button", class: `tel-puits${t ? "" : " libre"}${enGrille && t && (courts.get(t.id) || "").length > 3 ? " serre" : ""}${t?.statut === "sorti" ? " sorti" : ""}`, disabled: choix && !t || null,
        "aria-pressed": String(choisi), "aria-label": t ? `${p.texte} — ${t.nom}` : `${p.texte} — ${traduire("place libre")}`,
        style: [enGrille ? `grid-area:${p.ligne + 1}/${p.colonne + 1}` : "", t && couleurTube(t) ? `--couleur-tube:${couleurTube(t)};--encre-teinte:${contrasteCouleur(couleurTube(t))}` : ""].filter(Boolean).join(";") || null,
        onclick: () => { if (choix) return choisir(b, [t]); ui.tube = t ? t.id : null; ui.position = t ? null : p.texte; dessiner(); } };
      // Un appui long prend le tube : on le glisse vers une autre place, ou on le relâche pour en choisir plusieurs.
      if (!choix) {
        if (t) glissable(Object.assign(attributs, { "onappui-long": () => choisir(b, [t]) }), { type: "tube", id: t.id });
        deposable(attributs, (o) => o.type === "tube" && o.id !== t?.id && etat.tubes[o.id]
          && (t ? `${traduire("Échanger avec")} ${t.nom}` : `${traduire("Déposer en")} ${p.texte}`), async (o) =>
          senti(await (t ? echangerTubes(o.id, t.id) : deposerTube(o.id, b.id, p.texte))));
      }
      return h("button", attributs,
        enGrille ? t ? texteBrut(courts.get(t.id) || "") : null : texteBrut(p.texte));
    };
    const repere = (texte, zone, tubes) => h("button", { type: "button", style: `grid-area:${zone}`, disabled: !tubes.length || null,
      "aria-label": `${traduire("Choisir")} ${texte}`, onclick: () => choisir(b, tubes) }, texteBrut(texte));
    const rangee = (cle, n) => places.filter((p) => p[cle] === n).map((p) => parPlace.get(p.texte)).filter(Boolean);
    const reperes = enGrille ? reperesGrille(b) : null;
    $("vue").className = "tel-plan";
    $("vue").replaceChildren(...[
      h("div", { class: "tel-barre" }, h("button", { type: "button", onclick: choix ? finirChoix : refermer }, icone("‹"), traduire("Retour")), h("strong", {}),
        parPlace.size > 1 ? h("button", { type: "button", class: "tel-choisir", "aria-pressed": String(Boolean(choix)), onclick: () => (choix ? finirChoix() : choisir(b, [])) }, "Choisir") : null, choixVue()),
      !places.length ? null : h("div", { class: `tel-grille${enGrille ? "" : " en-file"}`, role: "group", "aria-label": "Plan de la boîte",
        style: `--colonnes:${b.colonnes || 1};--lignes:${b.lignes || 1}` },
        reperes ? [reperes.colonnes.map((c, i) => repere(c, `1/${i + 2}`, rangee("colonne", i + 1))), reperes.lignes.map((l, i) => repere(l, `${i + 2}/1`, rangee("ligne", i + 1)))].flat() : [],
        places.map(rond)),
    ].filter(Boolean));
  }

  // --- Panneau du bas : une boîte, ou un de ses tubes ----------------------------------------------

  /** Barre à toucher ou à faire glisser pour donner tout l'écran au panneau. */
  function poignee() {
    let depart = null;
    const regler = (haute) => { ui.ficheHaute = haute; $("fiche").classList.toggle("haute", haute); };
    return h("button", { type: "button", class: "tel-poignee", "aria-label": "Agrandir ou réduire la fiche",
      onpointerdown: (e) => { depart = e.clientY; e.currentTarget.setPointerCapture?.(e.pointerId); },
      onpointerup: (e) => {
        const d = depart === null ? 0 : e.clientY - depart;
        depart = null;
        regler(Math.abs(d) < 12 ? !ui.ficheHaute : d < 0);
      },
      onclick: (e) => { if (!e.detail) regler(!ui.ficheHaute); } }, h("i"));    // clavier et lecteurs d'écran
  }

  function fiche(b) {
    if (!b) return null;
    $("fiche").classList.toggle("haute", Boolean(ui.ficheHaute));
    const t = ui.tube && etat.tubes[ui.tube]?.boite === b.id ? etat.tubes[ui.tube] : null;
    noterRecente(b);
    return [poignee(), choix ? ficheChoix(b) : t ? ficheTube(t, b) : ficheBoite(b)];
  }

  function entete(retour, libelleRetour, ...contenu) {
    return h("div", { class: "tel-entete" },
      h("button", { type: "button", class: "tel-retour", onclick: retour, "aria-label": libelleRetour }, icone("‹")),
      h("div", { class: "tel-textes" }, contenu));
  }

  function ficheBoite(b) {
    const rang = new Map((b.positions || []).map((p, i) => [p.texte, i]));
    const tubes = occupants(b).sort((x, y) => (rang.get(x.position) ?? 1e6) - (rang.get(y.position) ?? 1e6));
    const emprunt = etat.emprunts.find((e) => e.objet === b.id && e.actif);
    return h("div", { class: "tel-fiche" },
      entete(refermer, "Fermer la boîte",
        h("h2", {}, texteBrut(b.contenu)),
        h("small", {}, texteBrut([adresseCourte(b),
          b.capacite ? `${tubes.length} / ${b.capacite} ${traduire(b.plaque ? "puits remplis" : "tubes")}` : accorder(`${tubes.length} ${traduire("tube(s)")}`)].join(" · ")))),
      b.risque ? h("p", { class: "alerte-urgence" }, "☣ ", texteBrut(b.risque)) : null,
      emprunt ? h("div", { class: "alerte-urgence" }, `Prêtée à ${emprunt.emprunteur}`,
        h("button", { type: "button", onclick: () => agir("rendre_emprunt", { emprunt: emprunt.id }) }, "Enregistrer le retour")) : null,
      ajout(b, tubes),
      tubes.length ? h("ul", { class: "tel-liste" }, tubes.map((t) => ligne(() => { ui.tube = t.id; ui.position = null; dessiner(); },
        tuile(t.position, couleurTube(t)), t.nom,
        [termeFourni(t.type), t.quantite].filter(Boolean).join(" · "), boutonStatut(t, "discret"))))
        : h("p", { class: "aide" }, "Cette boîte est vide."),
      emprunt ? null : h("button", { type: "button", class: "tel-grand", onclick: () => deplacerParListe(b) }, icone("📦"), h("span", {}, "Déplacer la boîte")),
      blocNote(`boite:${b.id}`, b.remarques, (remarques) => agir("modifier", { boite: b.id, remarques })));
  }

  const placesLibres = (b, sauf = null) => {
    const prises = new Set(occupants(b).filter((t) => t.id !== sauf).map((t) => t.position));
    return (b.positions || []).map((p) => p.texte).filter((p) => !prises.has(p));
  };

  /** Une place libre touchée ouvre l'ajout à cette place. */
  function ajout(b) {
    const libres = placesLibres(b);
    if (b.positions?.length && !libres.length) return null;
    const choisie = libres.includes(ui.position) ? ui.position : libres[0];
    return h("details", { class: "tel-ajout", open: ui.position || null },
      h("summary", {}, "＋ ", traduire(b.plaque ? "Remplir un puits" : "Ajouter un tube")),
      formulaire(async (v) => {
        const nom = String(v.nom || "").trim();
        if (!nom) return;
        const r = await agir("ajouter_tubes", { boite: b.id, noms: nom, position: v.position || null });
        if (r) { ui.position = null; dessiner(); senti(r); }
      },
      h("input", { name: "nom", required: true, autocomplete: "off", maxlength: 200, placeholder: b.plaque ? "Contenu du puits" : "Nom du nouveau tube",
        "aria-label": b.plaque ? "Contenu du puits" : "Nom du nouveau tube" }),
      libres.length ? h("select", { name: "position", "aria-label": "Position" },
        libres.map((p) => h("option", { value: p, selected: p === choisie || null }, texteBrut(p)))) : null,
      h("button", { class: "principal" }, b.plaque ? "Remplir" : "Ranger")));
  }

  function ficheTube(t, b) {
    if (ui.tubeRubriques !== t.id) { ui.tubeRubriques = t.id; ui.rubriquesOuvertes.clear(); }
    const emprunt = etat.emprunts.find((e) => e.objet === t.id && e.actif);
    const type = etat.configuration?.types.find((x) => x.nom === t.type);
    const seuil = type?.seuil_cycles;
    const bibliotheque = etat.configuration?.bibliotheque_variables || {};
    const definitions = new Map((type?.champs || []).map((c) => [c.cle, c]));
    const details = Object.entries(t.champs || {}).filter(([cle, v]) => cle !== "personnel_microtubes" && String(v ?? "").trim())
      .map(([cle, v]) => {
        const d = definitions.get(cle) || bibliotheque[cle] || { libelle: cle };
        return [termeFourni(d.libelle || cle), d.genre === "date" ? window.formaterDateLocale(v) : v];
      });
    if (t.congele) details.unshift([traduire("Congelé le"), window.formaterDateLocale(t.congele)]);
    if (t.code) details.unshift([traduire("Code-barres"), t.code]);
    if (Number(t.cycles)) details.push([traduire("Cycles congélation / décongélation"), t.cycles]);
    const utilisable = ["present", "sorti"].includes(t.statut) && !emprunt;
    return h("div", { class: "tel-fiche" },
      entete(() => { if (ui.telRetour?.tube === t.id) return refermer(); ui.tube = null; dessiner(); }, "Retour",
        h("h2", {}, texteBrut(t.nom)),
        h("small", {}, texteBrut([termeFourni(t.type_tube), termeFourni(t.type), t.quantite && window.formaterQuantiteLocale(t.quantite)]
          .filter(Boolean).join(" · ")))),
      h("p", { class: "tel-place" }, t.position ? tuile(t.position, couleurTube(t)) : pastille(t),
        h("span", {}, h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse)))),
      t.risque ? h("p", { class: "alerte-urgence" }, "☣ ", texteBrut(t.risque)) : null,
      emprunt ? h("p", { class: "alerte-urgence" }, `Prêté à ${emprunt.emprunteur}`,
        emprunt.retour_prevu ? ` · retour prévu ${window.formaterDateLocale(emprunt.retour_prevu)}` : "") : null,
      t.alerte_peremption ? h("p", { class: "alerte-urgence" }, t.alerte_peremption === "perime"
        ? `Périmé le ${window.formaterDateLocale(t.peremption)}` : `Périme bientôt le ${window.formaterDateLocale(t.peremption)}`) : null,
      seuil !== undefined && seuil !== null && Number(t.cycles || 0) > Number(seuil)
        ? h("p", { class: "alerte-urgence" }, `⚠ ${t.cycles} cycles — seuil d'alerte : ${seuil}`) : null,
      emprunt ? h("button", { type: "button", class: "principal tel-grand",
        onclick: () => agir("rendre_emprunt", { emprunt: emprunt.id }) }, "Enregistrer le retour")
        : !utilisable ? h("p", { class: "alerte-urgence" }, t.statut === "corbeille" ? "Dans la corbeille" : "Épuisé")
        : h("div", { class: "tel-gestes" }, boutonStatut(t, "principal tel-grand"),
          h("button", { type: "button", class: "tel-grand", onclick: () => choisirPlace([t]) }, icone("📦"), h("span", {}, "Déplacer"))),
      window.CryoTableauBoite?.estFalcon(t) ? PetitsTubes.panneau(t) : null,
      t.precieux ? h("strong", {}, "Précieux") : null,
      blocNote(`tube:${t.id}`, t.notes, (notes) => agir("modifier_tube", { tube: t.id, notes })),
      t.tags.length ? h("div", { class: "tags-tube" }, t.tags.map((nom) => puce(nom))) : null,
      details.length ? h("dl", { class: "tel-details" }, details.flatMap(([nom, valeur]) =>
        [h("dt", {}, texteBrut(nom)), h("dd", {}, texteBrut(String(valeur)))])) : null,
      [...new Set([t.lien, t.lien_b414, t.lien_cle])].map((lien) => lienExterneTube("Lien", "Ouvrir le lien", lien)),
      utilisable ? rubrique("Utiliser ou aliquoter", false, panneauUsage(t)) : null,
      utilisable ? rubrique("Plus", false, h("div", { class: "tel-gestes" },
        h("button", { type: "button", onclick: () => CryoEtiquettes.ouvrir({ boite: b.id, tubes: [t.id] }) }, icone("🎫"), h("span", {}, "Étiquette")),
        h("button", { type: "button", onclick: () => dialogueCode(t) }, icone("▥"), h("span", {}, "Code-barres")),
        h("button", { type: "button", onclick: () => retirer(t, "epuise") }, "Épuisé"),
        h("button", { type: "button", class: "danger", onclick: async () => {
          if (await confirmerCorbeille("Mettre le tube à la corbeille ?", [`${t.position || ""} — ${t.nom}`], "Mettre à la corbeille")) retirer(t, "corbeille");
        } }, "Mettre à la corbeille"))) : null);
  }

  /** Une boîte, puis une place, sans viser dans la 3D : pour déplacer des tubes, ou en ranger un nouveau (sans tubes). */
  function choisirPlace(tubes = []) {
    const d = $("dialogue");
    if (d.open) return;
    const nouveau = !tubes.length, dabord = recentes();
    // Plusieurs tubes : seulement les boîtes où ils tiennent tous, sans celle d'où ils partent.
    const convient = (b) => (nouveau ? !b.plaque : tubes.length === 1
      || tubes.some((t) => t.boite !== b.id) && (!b.positions?.length || placesLibres(b).length >= tubes.length));
    const boites = Object.values(etat.boites).filter(convient).sort((x, y) => x.adresse.localeCompare(y.adresse, undefined, { numeric: true }));
    const choixBoite = h("select", { name: "boite", required: true });
    const choixPlace = h("select", { name: "position" });
    const zonePlace = champ("Position", choixPlace);
    const remplirPlaces = () => {
      const b = etat.boites[choixBoite.value], t = tubes.length === 1 && tubes[0];
      const libres = b ? placesLibres(b, t?.id).filter((p) => !t || b.id !== t.boite || p !== t.position) : [];
      choixPlace.replaceChildren(...libres.map((p) => h("option", { value: p }, texteBrut(p))));
      zonePlace.hidden = !b?.positions?.length || tubes.length > 1;
      const manque = Boolean(b?.positions?.length && libres.length < Math.max(1, tubes.length));
      valider.disabled = !b || manque;
      pleine.hidden = !manque;
    };
    const remplirBoites = (filtre = "") => {
      const mots = filtre.toLocaleLowerCase().split(/\s+/).filter(Boolean), groupes = new Map();
      const ranger = (nom, b) => groupes.set(nom, [...(groupes.get(nom) || []), b]);
      if (!mots.length) for (const id of dabord) { const b = boites.find((x) => x.id === id); if (b) ranger(traduire("Vues récemment"), b); }
      for (const b of boites) {
        const texte = `${b.contenu} ${b.adresse}`.toLocaleLowerCase();
        if (mots.every((m) => texte.includes(m)) && (mots.length || !dabord.includes(b.id))) ranger(etat.appareils.find((a) => a.id === b.appareil)?.nom || "", b);
      }
      const garde = choixBoite.value || tubes.length === 1 && tubes[0].boite;
      choixBoite.replaceChildren(...[...groupes].map(([nom, siennes]) => h("optgroup", { label: texteBrut(nom) }, siennes.map((b) => h("option",
        { value: b.id, selected: b.id === garde || null }, texteBrut(`${b.contenu} — ${b.adresse}`))))));
      remplirPlaces();
    };
    const valider = h("button", { class: "principal" }, nouveau ? "Ranger" : "Déplacer");
    const pleine = h("p", { class: "aide", hidden: true }, tubes.length > 1 ? "Pas assez de places libres dans cette boîte." : "Cette boîte est pleine.");
    choixBoite.addEventListener("change", remplirPlaces);
    remplirBoites();
    d.replaceChildren(...[
      nouveau ? h("h3", {}, "Ranger un nouveau tube") : h("h3", {}, "Déplacer", " ", texteBrut(tubes.length > 1 ? compter(tubes.length, "tube", "tubes") : tubes[0].nom)),
      formulaire(async (v) => {
        const nom = String(v.nom || "").trim(), b = etat.boites[v.boite];
        if (!b || nouveau && !nom) return;
        d.close();
        const r = nouveau ? await agir("ajouter_tubes", { boite: b.id, noms: nom, position: v.position || null })
          : tubes.length > 1 ? await agir("deplacer_tubes", { tubes: tubes.map((t) => t.id), boite: b.id })
          : await agir("deplacer_tube", { tube: tubes[0].id, boite: b.id, position: v.position || null });
        if (!r?.applique) return;
        choix = null;
        if (nouveau || ui.boite !== b.id) ouvrirBoite(b.id, nouveau ? r.resultat?.[0] : tubes.length === 1 ? tubes[0].id : null); else dessiner();
        senti(r);
      },
      nouveau ? champ("Nom du tube", h("input", { name: "nom", required: true, autocomplete: "off", maxlength: 200 })) : null,
      boites.length > 12 ? champ("Chercher une boîte", h("input", { type: "search", autocomplete: "off", oninput: (e) => remplirBoites(e.target.value) })) : null,
      champ("Boîte", choixBoite), zonePlace, pleine,
      nouveau ? h("button", { type: "button", class: "lien", onclick: () => { d.close(); rangerParListe(); } }, "Ranger plutôt une nouvelle boîte") : null,
      h("div", { class: "actions" }, valider, h("button", { type: "button", onclick: () => d.close() }, "Annuler"))),
    ].filter(Boolean));
    d.showModal();
  }
  window.ModeTelephone = Object.freeze({ senti, preparer, accueil, resultats, liste, plan, fiche, basculer, choixVue });
})();
