"use strict";

/* Mode téléphone : la même application et la même 3D, réduites aux gestes du congélateur (trouver, scanner,
 * sortir, remettre, déplacer, ajouter, noter). Chargé en tête de page pour que l'écran étroit n'affiche
 * jamais la version complète, même un instant ; les fonctions de app.js ne servent qu'à l'appel. */
(() => {
  // Réglages de l'appareil, pas de l'inventaire : sans « cryotheque- », preferences.js ne les renomme pas.
  const CLE = "telephone-cryotheque";      // « non » : la personne a demandé la version complète
  const petit = window.matchMedia("(max-width: 640px) and (pointer: coarse), (max-height: 500px) and (pointer: coarse)");
  const enTelephone = () => petit.matches && localStorage.getItem(CLE) !== "non";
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
    document.documentElement.classList.toggle("telephone", enTelephone());
    document.documentElement.classList.toggle("telephone-possible", petit.matches);
  };
  marquer();
  petit.addEventListener("change", () => {
    marquer();
    if (typeof etat === "undefined" || !etat) return;
    window.Vue3D?.invalider?.();
    dessiner();
  });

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
    ui.excel = ui.tableur = ui.rangement = null;
    ui.en3d = ui.boite ? !boiteAPlat() : !ui.liste;
    ui.duplicationBoites = null;
    ui.panneauFiltres = false;
    if (ui.config) ui.config = null;
  }

  const icone = (symbole) => iconeInterface(symbole);
  const pastille = (t) => h("i", { class: "tel-pastille", "aria-hidden": "true",
    style: couleurTube(t) ? `--couleur-tube:${couleurTube(t)}` : null });
  const carre = (b) => h("i", { class: "tel-pastille boite", "aria-hidden": "true", style: b.couleur ? `--couleur-tube:${b.couleur}` : null });
  const poser = (t, statut) => agir("modifier_tube", { tube: t.id, statut });
  /** Le tube quitte la boîte : sa fiche se referme aussitôt. */
  const retirer = (t, statut) => { ui.tube = null; ui.position = null; return poser(t, statut); };
  const boutonStatut = (t, classe = "") => {
    const sorti = t.statut === "sorti";
    return h("button", { type: "button", class: `tel-statut${sorti ? " est-sorti" : ""} ${classe}`,
      onclick: (e) => { e.stopPropagation(); poser(t, sorti ? "present" : "sorti"); } },
      icone(sorti ? "📥" : "📤"), h("span", {}, sorti ? "Remettre" : "Sortir"));
  };
  /** Une ligne à toucher, avec son geste à droite. */
  const ligne = (ouvrir, avant, titre, detail, geste = null) => h("li", { class: "tel-ligne" },
    h("button", { type: "button", class: "tel-ouvrir", onclick: ouvrir }, avant,
      h("span", { class: "tel-textes" }, h("strong", {}, texteBrut(titre)), detail ? h("small", {}, texteBrut(detail)) : null)),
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

  function accueil() {
    ui.retourRecherche = null;
    const boites = {}, tubes = {};
    for (const b of Object.values(etat.boites)) boites[b.appareil] = (boites[b.appareil] || 0) + 1;
    for (const t of Object.values(etat.tubes)) {
      const b = ["present", "sorti"].includes(t.statut) && etat.boites[t.boite];
      if (b) tubes[b.appareil] = (tubes[b.appareil] || 0) + 1;
    }
    const salles = listeSalles();
    const visibles = etat.appareils.filter(dansSalleCourante);
    const sortis = Object.values(etat.tubes).filter((t) => t.statut === "sorti" && etat.boites[t.boite])
      .sort((a, b) => a.nom.localeCompare(b.nom));
    $("vue").className = "tel-accueil";
    $("vue").replaceChildren(...[
      sans3d() ? h("div", { class: "tel-pause" }, h("p", {}, "La page s'était fermée toute seule. La 3D est en pause sur ce téléphone."),
        h("button", { type: "button", onclick: reprendre3d }, "Réactiver la 3D")) : null,
      salles.length > 1 ? h("label", { class: "tel-salle" }, "Salle",
        h("select", { onchange: (e) => choisirSalle(e.target.value === "*" ? null : e.target.value) },
          h("option", { value: "*" }, texteBrut(nomSalle(null))),
          salles.map((s) => h("option", { value: s, selected: ui.salle === s || null }, texteBrut(nomSalle(s)))))) : null,
      visibles.length ? h("div", { class: "tel-appareils" }, visibles.map((a) =>
        h("button", { type: "button", class: "tel-appareil", onclick: () => aller(a.id) }, vignetteAppareil(a),
          h("span", { class: "tel-textes" }, h("strong", {}, texteBrut(a.nom)),
            h("small", {}, texteBrut([a.temperature ? afficherTemperature(a.temperature).replace(/\s*\(.*\)/, "") : "",
              `${boites[a.id] || 0} ${traduire("boîte(s)")}`, `${tubes[a.id] || 0} ${traduire("tube(s)")}`].filter(Boolean).join(" · ")))))))
        : h("p", { class: "aide" }, "Aucun appareil pour l'instant. Ajoutez-les depuis l'ordinateur."),
      sortis.length ? h("section", { class: "tel-sortis" },
        h("h2", {}, `${traduire("Sortis en ce moment")} (${sortis.length})`),
        h("ul", { class: "tel-liste" }, sortis.slice(0, 60).map((t) => ligne(() => ouvrirBoite(t.boite, t.id), pastille(t), t.nom,
          [etat.boites[t.boite].adresse, t.position].filter(Boolean).join(" · "), boutonStatut(t))))) : null,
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
      ui.retourRecherche = { texte, tube };
    };
    const onglet = (cle, libelle, nombre) => h("button", { type: "button", "aria-pressed": String(choix.onglet === cle),
      onclick: () => { choix.onglet = cle; resultats(); } }, texteBrut(`${traduire(libelle)} (${nombre})`));
    const MAX = 80, trouves = choix.onglet === "tubes" ? tubes : boites;
    $("vue").className = "tel-boites";
    $("vue").replaceChildren(...[
      h("div", { class: "segments tel-onglets", role: "group" }, onglet("tubes", "Tubes", tubes.length), onglet("boites", "Boîtes", boites.length)),
      trouves.length ? h("ul", { class: "tel-liste" }, trouves.slice(0, MAX).map((x) => choix.onglet === "tubes"
        ? ligne(() => ouvrir(x.boite, x.id), pastille(x), x.nom, [etat.boites[x.boite].contenu, x.adresse].join(" · "), boutonStatut(x, "discret"))
        : ligne(() => ouvrir(x.id), carre(x), x.contenu, x.adresse)))
        : h("p", { class: "aide" }, "Rien trouvé."),
      trouves.length > MAX ? h("p", { class: "aide" }, "Précisez la recherche pour voir les suivants.") : null,
    ].filter(Boolean));
  }

  /** Referme la fiche ; si elle venait d'une recherche, ses résultats reviennent. */
  function refermer() {
    const retour = ui.retourRecherche;
    ui.retourRecherche = null;
    fermerFiche();
    if (!retour) return dessiner();
    $("recherche").value = retour.texte;
    chercher(retour.texte);
  }

  // --- Liste des boîtes d'un appareil ------------------------------------------------------------

  function liste(a) {
    const compte = {};
    for (const t of Object.values(etat.tubes)) if (["present", "sorti"].includes(t.statut)) compte[t.boite] = (compte[t.boite] || 0) + 1;
    const boites = Object.values(etat.boites).filter((b) => b.appareil === a.id)
      .sort((x, y) => x.adresse.localeCompare(y.adresse, undefined, { numeric: true }));
    $("vue").className = "tel-boites";
    $("vue").replaceChildren(
      h("div", { class: "tel-barre" },
        h("button", { type: "button", onclick: () => { ui.liste = false; aller(null); } }, "◀ ", traduire("Retour")),
        h("strong", {}, texteBrut(a.nom)),
        choixVue()),
      boites.length ? h("ul", { class: "tel-liste" }, boites.map((b) => ligne(() => ouvrirBoite(b.id),
        carre(b), b.contenu, adresseCourte(b),
        h("span", { class: "tel-compte" }, texteBrut(b.capacite ? `${compte[b.id] || 0} / ${b.capacite}` : String(compte[b.id] || 0))))))
        : h("p", { class: "aide" }, "Aucune boîte dans cet appareil."));
  }

  // --- Plan à plat d'une boîte : un rond par place ------------------------------------------------

  function plan(b) {
    const parPlace = new Map(occupants(b).map((t) => [t.position, t]));
    const places = b.positions || [];
    const enGrille = places.length && b.colonnes > 2 && places.every((p) => p.ligne && p.colonne);
    const rond = (p) => {
      const t = parPlace.get(p.texte), choisi = t ? ui.tube === t.id : ui.position === p.texte;
      return h("button", { type: "button", class: `tel-puits${t ? "" : " libre"}${t?.statut === "sorti" ? " sorti" : ""}`,
        "aria-pressed": String(choisi), "aria-label": t ? `${p.texte} — ${t.nom}` : `${p.texte} — ${traduire("place libre")}`,
        style: [enGrille ? `grid-area:${p.ligne + 1}/${p.colonne + 1}` : "", t && couleurTube(t) ? `--couleur-tube:${couleurTube(t)}` : ""].filter(Boolean).join(";") || null,
        onclick: () => { ui.tube = t ? t.id : null; ui.position = t ? null : p.texte; dessiner(); } },
        enGrille ? null : texteBrut(p.texte));
    };
    const repere = (texte, zone) => h("span", { "aria-hidden": "true", style: `grid-area:${zone}` }, texteBrut(texte));
    const reperes = enGrille ? reperesGrille(b) : null;
    $("vue").className = "tel-plan";
    $("vue").replaceChildren(...[
      h("div", { class: "tel-barre" }, h("button", { type: "button", onclick: refermer }, "◀ ", traduire("Retour")), h("strong", {}), choixVue()),
      !places.length ? null : h("div", { class: `tel-grille${enGrille ? "" : " en-file"}`, role: "group", "aria-label": "Plan de la boîte",
        style: `--colonnes:${b.colonnes || 1};--lignes:${b.lignes || 1}` },
        reperes ? [reperes.colonnes.map((c, i) => repere(c, `1/${i + 2}`)), reperes.lignes.map((l, i) => repere(l, `${i + 2}/1`))].flat() : [],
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
    return [poignee(), t ? ficheTube(t, b) : ficheBoite(b)];
  }

  function entete(retour, libelleRetour, ...contenu) {
    return h("div", { class: "tel-entete" },
      h("button", { type: "button", class: "tel-retour", onclick: retour, "aria-label": libelleRetour }, texteBrut("‹")),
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
          b.capacite ? `${tubes.length} / ${b.capacite} ${traduire(b.plaque ? "puits remplis" : "tubes")}` : `${tubes.length} ${traduire("tube(s)")}`].join(" · ")))),
      b.risque ? h("p", { class: "alerte-urgence" }, "☣ ", texteBrut(b.risque)) : null,
      emprunt ? h("div", { class: "alerte-urgence" }, `Prêtée à ${emprunt.emprunteur}`,
        h("button", { type: "button", onclick: () => agir("rendre_emprunt", { emprunt: emprunt.id }) }, "Enregistrer le retour")) : null,
      ajout(b, tubes),
      tubes.length ? h("ul", { class: "tel-liste" }, tubes.map((t) => ligne(() => { ui.tube = t.id; ui.position = null; dessiner(); },
        h("span", { class: "tel-position" }, pastille(t), texteBrut(t.position || "")), t.nom,
        [termeFourni(t.type), t.quantite].filter(Boolean).join(" · "), boutonStatut(t, "discret"))))
        : h("p", { class: "aide" }, "Cette boîte est vide."),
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
        if (r) { ui.position = null; dessiner(); }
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
    if (Number(t.cycles)) details.push([traduire("Cycles congélation / décongélation"), t.cycles]);
    const falcon = window.CryoTableauBoite?.estFalcon(t) ? CryoTableauBoite.microtubes(t) : [];
    const utilisable = ["present", "sorti"].includes(t.statut) && !emprunt;
    return h("div", { class: "tel-fiche" },
      entete(() => { if (ui.retourRecherche?.tube === t.id) return refermer(); ui.tube = null; dessiner(); }, "Retour",
        h("h2", {}, pastille(t), texteBrut(t.nom)),
        h("small", {}, texteBrut([termeFourni(t.type_tube), termeFourni(t.type), t.quantite && window.formaterQuantiteLocale(t.quantite)]
          .filter(Boolean).join(" · ")))),
      h("p", { class: "tel-place" }, t.position ? h("b", {}, texteBrut(t.position)) : null,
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
          h("button", { type: "button", class: "tel-grand", onclick: () => deplacer(t) }, icone("📦"), h("span", {}, "Déplacer"))),
      t.precieux ? h("strong", {}, "Précieux") : null,
      blocNote(`tube:${t.id}`, t.notes, (notes) => agir("modifier_tube", { tube: t.id, notes })),
      t.tags.length ? h("div", { class: "tags-tube" }, t.tags.map((nom) => puce(nom))) : null,
      details.length ? h("dl", { class: "tel-details" }, details.flatMap(([nom, valeur]) =>
        [h("dt", {}, texteBrut(nom)), h("dd", {}, texteBrut(String(valeur)))])) : null,
      falcon.length ? rubrique("Microtubes du Falcon", false, h("ul", { class: "tel-liste" },
        falcon.map((m) => h("li", { class: "tel-ligne" }, h("span", { class: "tel-ouvrir" }, texteBrut(m.nom)))))) : null,
      [...new Set([t.lien, t.lien_b414, t.lien_cle])].map((lien) => lienExterneTube("Lien", "Ouvrir le lien", lien)),
      utilisable ? rubrique("Utiliser ou aliquoter", false, panneauUsage(t)) : null,
      utilisable ? rubrique("Plus", false, h("div", { class: "tel-gestes" },
        h("button", { type: "button", onclick: () => retirer(t, "epuise") }, "Épuisé"),
        h("button", { type: "button", class: "danger", onclick: async () => {
          if (await confirmerCorbeille("Mettre le tube à la corbeille ?", [`${t.position || ""} — ${t.nom}`], "Mettre à la corbeille")) retirer(t, "corbeille");
        } }, "Mettre à la corbeille"))) : null);
  }

  /** Déplacer un tube sans viser dans la 3D : la boîte, puis la place. */
  function deplacer(t) {
    const d = $("dialogue");
    if (d.open) return;
    const boites = Object.values(etat.boites).sort((x, y) => x.adresse.localeCompare(y.adresse, undefined, { numeric: true }));
    const choixBoite = h("select", { name: "boite", required: true });
    const choixPlace = h("select", { name: "position" });
    const zonePlace = champ("Position", choixPlace);
    const remplirPlaces = () => {
      const b = etat.boites[choixBoite.value], libres = b ? placesLibres(b, t.id).filter((p) => b.id !== t.boite || p !== t.position) : [];
      choixPlace.replaceChildren(...libres.map((p) => h("option", { value: p }, texteBrut(p))));
      zonePlace.hidden = !b?.positions?.length;
      valider.disabled = !b || Boolean(b.positions?.length && !libres.length);
      pleine.hidden = !(b?.positions?.length && !libres.length);
    };
    const remplirBoites = (filtre = "") => {
      const mots = filtre.toLocaleLowerCase().split(/\s+/).filter(Boolean), groupes = new Map();
      for (const b of boites) {
        const texte = `${b.contenu} ${b.adresse}`.toLocaleLowerCase();
        if (mots.some((m) => !texte.includes(m))) continue;
        if (!groupes.has(b.appareil)) groupes.set(b.appareil, []);
        groupes.get(b.appareil).push(b);
      }
      const garde = choixBoite.value || t.boite;
      choixBoite.replaceChildren(...[...groupes].map(([id, siennes]) => h("optgroup",
        { label: etat.appareils.find((a) => a.id === id)?.nom || "" }, siennes.map((b) => h("option",
          { value: b.id, selected: b.id === garde || null }, texteBrut(`${b.contenu} — ${adresseCourte(b)}`))))));
      remplirPlaces();
    };
    const valider = h("button", { class: "principal" }, "Déplacer");
    const pleine = h("p", { class: "aide", hidden: true }, "Cette boîte est pleine.");
    choixBoite.addEventListener("change", remplirPlaces);
    remplirBoites();
    d.replaceChildren(...[
      h("h3", {}, "Déplacer", " ", texteBrut(t.nom)),
      formulaire(async (v) => {
        d.close();
        const r = await agir("deplacer_tube", { tube: t.id, boite: v.boite, position: v.position || null });
        if (r?.applique !== false && r && ui.boite !== v.boite) ouvrirBoite(v.boite, t.id);
      },
      boites.length > 12 ? champ("Chercher une boîte", h("input", { type: "search", autocomplete: "off", oninput: (e) => remplirBoites(e.target.value) })) : null,
      champ("Boîte", choixBoite), zonePlace, pleine,
      h("div", { class: "actions" }, valider, h("button", { type: "button", onclick: () => d.close() }, "Annuler"))),
    ].filter(Boolean));
    d.showModal();
  }

  window.ModeTelephone = Object.freeze({ preparer, accueil, resultats, liste, plan, fiche, basculer, choixVue });
})();
