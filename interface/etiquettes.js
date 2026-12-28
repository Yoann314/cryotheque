"use strict";
// Atelier d'étiquettes : quoi, quel format, quel contenu ; à côté, la feuille telle qu'elle sortira de l'imprimante.
// L'aperçu et l'impression dessinent les mêmes éléments, en millimètres.
(() => {
  // Planches A4 courantes. Leurs marges se déduisent : la grille est centrée sur la feuille.
  const FORMATS = [
    { id: "petite", nom: "Cryotube", l: 25.4, h: 10, colonnes: 7, rangees: 27, x: 2.5, y: 0, ref: "L4731" },
    { id: "micro", nom: "Microtube", l: 35.6, h: 16.9, colonnes: 5, rangees: 16, x: 2.5, y: 0, ref: "L4732" },
    { id: "moyenne", nom: "Tube", l: 38.1, h: 21.2, colonnes: 5, rangees: 13, x: 2.5, y: 0, ref: "L7651" },
    { id: "large", nom: "Tube large", l: 45.7, h: 21.2, colonnes: 4, rangees: 12, x: 2.5, y: 0, ref: "L7636" },
    { id: "grande", nom: "Falcon ou boîte", l: 63.5, h: 38.1, colonnes: 3, rangees: 7, x: 2.5, y: 0, ref: "L7160" },
    { id: "boite", nom: "Grande boîte", l: 99.1, h: 38.1, colonnes: 2, rangees: 7, x: 2.5, y: 0, ref: "L7163" },
  ];
  const SURIMPRIMANTE = ["rouleau", "fichier"];       // sinon « planche » ou « papier » : des feuilles A4
  // Les tailles courantes en laboratoire ; la première est proposée d'office.
  const ROULEAUX = [{ id: "cryo", nom: "Cryotube", l: 33, h: 13 }, { id: "petit", nom: "Petit tube", l: 25.4, h: 12.7 }, { id: "micro", nom: "Microtube", l: 38, h: 19 },
    { id: "carre", nom: "Carrée", l: 25.4, h: 25.4 }, { id: "tube", nom: "Falcon ou boîte", l: 50.8, h: 25.4 }, { id: "boite", nom: "Grande boîte", l: 76.2, h: 50.8 }];
  const CAPUCHONS = [9.5, 11, 12.7];      // diamètres courants des étiquettes de bouchon, en mm
  const MARQUES = [{ id: "brady", nom: "Brady" }, { id: "zebra", nom: "Zebra" }, { id: "sato", nom: "SATO" },
    { id: "brother", nom: "Brother", formats: [{ id: "cryo", nom: "Cryotube", l: 54, h: 17 }, { id: "petit", nom: "Petit tube", l: 23, h: 23 }, { id: "tube", nom: "Falcon ou boîte", l: 62, h: 29 }] },
    { id: "dymo", nom: "Dymo", formats: [{ id: "cryo", nom: "Cryotube", l: 25, h: 13 }, { id: "petit", nom: "Tube", l: 54, h: 25 }, { id: "tube", nom: "Falcon ou boîte", l: 57, h: 32 }] },
    { id: "epson", nom: "Epson" }, { id: "autre" }];
  const CHAMPS = [["qr", "Code QR"], ["couleur", "Couleur du bouchon"], ["adresse", "Emplacement"], ["date", "Date de congélation"],
    ["type", "Type"], ["quantite", "Quantité"], ["tags", "Tags"], ["id", "Identifiant"]];
  // Colonnes du classeur que lisent les logiciels des imprimantes de laboratoire (programme/etiquettes.py : COLONNES).
  const COLONNES = [["nom", "Nom"], ["adresse", "Emplacement"], ["appareil", "Appareil"], ["boite", "Boîte"], ["position", "Position"], ["date", "Date de congélation"],
    ["type", "Type"], ["quantite", "Quantité"], ["bouchon", "Couleur du bouchon"], ["tags", "Tags"], ["notes", "Notes"], ["id", "Identifiant"], ["qr", "Code QR"]];
  const LIGNES_MONTREES = 8;
  const A4 = { l: 210, h: 297 };
  const MODULE_MIN = 0.22;     // mm : en dessous, un téléphone ne lit plus le code QR
  const MAX = 2000;
  const CLE = "cryotheque-etiquettes";
  const POLICE = "Arial, Helvetica, sans-serif";

  const defaut = { format: "moyenne", support: "planche", marque: "brady", formatRouleau: "cryo", exemplaires: 1, contenu: ["qr", "couleur", "adresse", "date"], colonnes: ["nom", "adresse", "date", "qr"],
    perso: { l: 33, h: 13, colonnes: 5, rangees: 17, x: 3, y: 2, rond: false },
    capuchon: "non", diametre: 9.5, ecart: 3, surCapuchon: "nom" };      // étiquette ronde du bouchon : « non », « avec » celle du tube, ou « seul »
  let reglages = defaut;
  try {
    const lus = JSON.parse(localStorage.getItem(CLE) || "{}");
    reglages = { ...defaut, ...lus, perso: { ...defaut.perso, ...lus.perso } };
    if (["brady", "excel"].includes(reglages.support)) Object.assign(reglages, { marque: reglages.support === "brady" ? "brady" : "autre", support: "fichier" });   // anciens réglages
  } catch { /* réglages illisibles : ceux d'origine */ }
  const choix = { quoi: "tubes", boite: null, appareil: null, cherche: "", exclus: new Set(), debut: 0, page: 0, vue: null, retour: null };
  const garder = () => { try { localStorage.setItem(CLE, JSON.stringify(reglages)); } catch { /* navigation privée */ } };

  const formatsDuSupport = () => (SURIMPRIMANTE.includes(reglages.support) ? MARQUES.find((m) => m.id === reglages.marque)?.formats || ROULEAUX : FORMATS);
  const format = () => {
    const liste = formatsDuSupport(), choisi = liste === FORMATS ? reglages.format : reglages.formatRouleau;
    if (choisi === "perso") return { id: "perso", nom: "Sur mesure", ...reglages.perso };
    const f = liste.find((x) => x.id === choisi) || liste[liste === FORMATS ? 1 : 0];
    return liste === FORMATS ? f : { ...f, colonnes: 1, rangees: 1, x: 0, y: 0 };
  };

  // --- L'étiquette du bouchon : ronde, à côté de celle du tube, ou seule

  const capuchon = () => (["tubes", "petits"].includes(choix.quoi) && reglages.support !== "fichier" ? reglages.capuchon : "non");
  /** Une planche a ses places toutes découpées : le bouchon y prend la suivante. Ailleurs, on le met à côté. */
  const planchePrete = () => reglages.support === "planche";
  const enDuo = (f) => ({ ...f, l: f.l + reglages.ecart + reglages.diametre, h: Math.max(f.h, reglages.diametre), tube: f, duo: true, rond: false });
  /** Le format tel qu'il se pose sur la feuille ou le rouleau, bouchon compris. */
  function pose(f) {
    const c = capuchon();
    if (c === "non" || planchePrete()) return f;
    const p = c === "avec" ? enDuo(f) : { ...f, l: reglages.diametre, h: reglages.diametre, rond: true };
    if (reglages.support === "papier" || (c === "seul" && f.id !== "perso")) Object.assign(p, { x: 2, y: 2, colonnes: 99, rangees: 99 });
    borner(p, reglages.support === "papier" ? 5 : 0);
    return p;
  }
  /** Ce qui s'imprime pour un tube : une ou deux étiquettes. */
  const pieces = (e, f) => ({ non: [e], seul: [{ ...e, piece: "capuchon" }],
    avec: planchePrete() ? [e, { ...e, piece: "capuchon" }] : [{ ...e, piece: "duo" }] })[capuchon()];
  const parFeuille = (f) => (reglages.support === "rouleau" ? 1 : f.colonnes * f.rangees);
  const mm = (n) => `${Math.round(n * 1000) / 1000}mm`;

  // --- Ce qu'on étiquette

  const vivants = (b) => Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  function tubesRanges(b) {
    const rang = new Map(b.positions.map((p, i) => [p.texte, i]));
    return vivants(b).sort((x, y) => (rang.get(x.position) ?? 1e6) - (rang.get(y.position) ?? 1e6)
      || x.nom.localeCompare(y.nom, langueCryo, { numeric: true }));
  }
  const date = (v) => (v ? window.formaterDateLocale?.(v) || String(v) : "");
  const libelle = (cle) => termeFourni(etat.configuration?.bibliotheque_variables?.[cle]?.libelle || cle);
  const variables = (champs) => Object.fromEntries(Object.entries(champs || {})
    .filter(([k, v]) => k !== "personnel_microtubes" && String(v ?? "").trim()).map(([k, v]) => [`champ:${k}`, `${libelle(k)} ${v}`]));

  const deTube = (t) => ({ cle: t.id, place: t.position || "", type: "tube", id: t.id, nom: t.nom, dessus: t.champs?.personnel_dessus || "", couleur: couleurTube(t), adresse: t.adresse, date: date(t.congele), jour: t.congele || "",
    genre: t.type ? termeFourni(t.type) : "", quantite: t.quantite || "", tags: t.tags.join(", "), ...variables(t.champs) });
  const dePetit = (t, m) => ({ cle: `${t.id}/${m.id}`, type: "tube", id: `${t.id}/${m.id}`, nom: m.nom, couleur: teinteBouchon(m.bouchon),
    adresse: `${t.adresse} › ${t.nom}`, date: "", genre: "", quantite: "", tags: (m.tags || []).join(", "), ...variables(m.champs) });
  const deBoite = (b) => ({ cle: b.id, type: "boite", id: b.id, nom: b.contenu, couleur: b.couleur || "", adresse: b.adresse, date: "",
    genre: b.lignes > 1 && b.colonnes > 1 ? `${b.lignes} × ${b.colonnes}` : "", quantite: "", tags: b.tags.join(", ") });

  /** Tout ce que le choix du haut propose ; les éléments décochés y restent, éteints. */
  function proposes() {
    const b = etat.boites[choix.boite];
    if (choix.quoi === "appareil") return Object.values(etat.boites).filter((x) => x.appareil === choix.appareil && !x.plaque)
      .sort((x, y) => x.adresse.localeCompare(y.adresse, langueCryo, { numeric: true })).map(deBoite);
    if (!b) return [];
    if (choix.quoi === "boite") return [deBoite(b)];
    if (choix.quoi === "petits") return tubesRanges(b).flatMap((t) => CryoTableauBoite.microtubes(t).map((m) => dePetit(t, m)));
    return tubesRanges(b).map(deTube);
  }
  const retenus = () => proposes().filter((e) => !choix.exclus.has(e.cle));

  // --- Une étiquette

  const mesureur = document.createElement("canvas").getContext("2d");
  const largeur = (texte, taille, gras) => { mesureur.font = `${gras ? 700 : 400} 100px ${POLICE}`; return mesureur.measureText(texte).width * taille / 100; };

  /** Plus grande taille (mm) où `texte` tient dans la zone, et ses lignes. Une seule ligne d'abord, si elle reste lisible. */
  function ajuster(texte, l, h, max, { gras = true, uneLigne = 2.6, min = 1.3 } = {}) {
    const seule = Math.min(max, h / 1.08, l / largeur(texte, 1, gras));
    if (seule >= Math.min(uneLigne, max)) return { taille: seule, lignes: [texte] };
    const mots = texte.split(/(?<=[\s\-_./])/).filter(Boolean);
    for (let taille = Math.min(max, h); taille >= min; taille -= 0.1) {
      const lignes = [""];
      for (const mot of mots) {
        if (largeur((lignes.at(-1) + mot).trimEnd(), taille, gras) <= l) lignes[lignes.length - 1] += mot;
        else if (lignes.at(-1)) lignes.push(mot); else lignes[0] = mot;
      }
      if (lignes.length * taille * 1.08 <= h && lignes.every((x) => largeur(x.trimEnd(), taille, gras) <= l)) return { taille, lignes };
    }
    return { taille: Math.max(0.9, seule), lignes: [texte] };
  }

  const texteCode = (e, place) => CryoCodes.encoder(document.querySelector('meta[name="inventaire"]')?.content, e.type, e.id,
    { nom: e.nom, adresse: e.adresse, date: e.jour }, place);

  /** Pastille ronde à coller sur le bouchon : le nom, la place dans la boîte, ou les deux ; un anneau de la couleur du bouchon. */
  function etiquetteCapuchon(e, d) {
    const anneau = reglages.contenu.includes("couleur") && e.couleur ? Math.max(0.5, d * 0.07) : 0, utile = d - 2 * anneau;
    const place = reglages.surCapuchon !== "nom" && e.place, deux = reglages.surCapuchon === "deux" && place;
    const nom = place && !deux ? null : ajuster(String(e.dessus || e.nom || e.id), utile * (deux ? 0.78 : 0.86), utile * (deux ? 0.42 : 0.6), d * 0.34, { uneLigne: d * 0.17, min: 1 });
    const haut = place ? ajuster(place, utile * 0.6, utile * (deux ? 0.3 : 0.6), d * (deux ? 0.26 : 0.42)) : null;
    const ligne = (t, balise) => t && h(balise, { style: `font-size:${mm(t.taille)}` }, t.lignes.map((l) => h("span", {}, texteBrut(l.trimEnd()))));
    return h("div", { class: "etiquette ronde capuchon", style: `width:${mm(d)};height:${mm(d)};border-width:${mm(anneau)}${anneau ? `;border-color:${e.couleur}` : ""}` },
      h("div", { class: "etiquette-texte" }, ligne(haut, "strong"), ligne(nom, deux ? "small" : "strong")));
  }

  /** Ce que le format n'a pas la place de montrer est noté dans `refuses`. */
  function etiquette(e, f, refuses = new Set()) {
    if (e.piece === "capuchon") {
      const d = Math.min(reglages.diametre, f.l, f.h), rond = etiquetteCapuchon(e, d);
      rond.style.margin = `${mm((f.h - d) / 2)} ${mm((f.l - d) / 2)}`;
      return rond;
    }
    if (e.piece === "duo") {
      const tube = etiquette({ ...e, piece: null }, f.tube, refuses), rond = etiquetteCapuchon(e, reglages.diametre);
      tube.style.top = mm((f.h - f.tube.h) / 2);
      Object.assign(rond.style, { left: mm(f.tube.l + reglages.ecart), top: mm((f.h - reglages.diametre) / 2) });
      return h("div", { class: "etiquette-duo", "data-code": tube.dataset.code || null, style: `width:${mm(f.l)};height:${mm(f.h)}` }, tube, rond);
    }
    const veut = (c) => reglages.contenu.includes(c);
    const rond = Boolean(f.rond), marge = Math.min(1.4, f.h * 0.09);
    const bande = !rond && veut("couleur") && e.couleur ? Math.min(2.4, f.l * 0.05) : 0;
    const utileL = (rond ? f.l * 0.8 : f.l - 2 * marge) - (bande ? bande + 0.6 : 0), utileH = rond ? f.h * 0.62 : f.h - 2 * marge;
    let qr = null, cote = 0, code = "";
    if (veut("qr") && !rond) {
      try {
        cote = Math.min(utileH, f.l * 0.4, 22);
        // Le plus de texte lisible possible, sans que les carrés du code deviennent trop petits.
        const version = Math.min(CryoCodes.places.length - 1, Math.floor((cote / MODULE_MIN - 4 - 17) / 4));
        const texte = version > 0 ? texteCode(e, CryoCodes.places[version]) : "";
        if (texte && new TextEncoder().encode(texte).length <= CryoCodes.places[version]) { qr = CryoCodes.svg(texte, 2); code = texte; }
        else { cote = 0; refuses.add("qr"); }
      } catch { qr = null; refuses.add("qr"); }
    } else if (veut("qr")) refuses.add("qr");
    const zone = utileL - (cote ? cote + 0.8 : 0);
    const petit = Math.min(3, Math.max(1.6, f.h * 0.105));
    const infos = [["adresse", e.adresse], ["date", e.date], ["type", e.genre], ["quantite", e.quantite],
      ...reglages.contenu.filter((c) => c.startsWith("champ:")).map((c) => [c, e[c]]), ["tags", e.tags], ["id", e.id]].filter(([c, v]) => veut(c) && v);
    let reste = rond ? 0 : utileH - Math.max(2.4, utileH * 0.3);      // le nom garde au moins un tiers de la hauteur
    const lignes = [];
    for (const [c, v] of infos) {
      const t = ajuster(String(v), zone, petit * 2.2, petit, { gras: false, uneLigne: 1.5, min: 1.4 }), haut = t.lignes.length * t.taille * 1.18;
      if (haut > reste) { refuses.add(c); continue; }
      reste -= haut;
      lignes.push({ ...t, haut });
    }
    const nom = ajuster(String(e.nom || e.id), zone, utileH - lignes.reduce((n, t) => n + t.haut, 0), rond ? f.h * 0.3 : 6.5);
    const cadre = h("div", { class: `etiquette${rond ? " ronde" : ""}`, style: `width:${mm(f.l)};height:${mm(f.h)};padding:${mm(rond ? 0 : marge)}`
      + (rond && veut("couleur") && e.couleur ? `;background:${e.couleur};color:${contrasteCouleur(e.couleur)}` : "") },
      bande ? h("i", { class: "etiquette-bande", style: `width:${mm(bande)};background:${e.couleur}` }) : null,
      h("div", { class: "etiquette-texte", style: `width:${mm(zone)};${bande ? `margin-left:${mm(bande + 0.6)}` : ""}` },
        h("strong", { style: `font-size:${mm(nom.taille)}` }, nom.lignes.map((l) => h("span", {}, texteBrut(l.trimEnd())))),
        lignes.map((t) => h("small", { style: `font-size:${mm(t.taille)}` }, t.lignes.map((l) => h("span", {}, texteBrut(l.trimEnd())))))));
    if (qr) { qr.style.cssText = `width:${mm(cote)};height:${mm(cote)}`; cadre.dataset.code = code; cadre.append(qr); }
    return cadre;
  }

  // --- Les feuilles

  /** [[étiquette ou null, …], …] : une liste par page, places déjà utilisées comprises. */
  function pages(elements, f) {
    const n = parFeuille(f), debut = reglages.support === "rouleau" ? 0 : Math.min(choix.debut, n - 1);
    const toutes = [...Array(debut).fill(null), ...elements.flatMap((e) => Array.from({ length: reglages.exemplaires }, () => pieces(e, f)).flat())];
    const res = [];
    for (let i = 0; i < toutes.length; i += n) res.push(toutes.slice(i, i + n));
    return res;
  }

  function feuille(places, f, { refuses, choisir } = {}) {
    const rouleau = reglages.support === "rouleau", page = rouleau ? { l: f.l, h: f.h } : A4;
    const grille = { l: f.colonnes * f.l + (f.colonnes - 1) * f.x, h: f.rangees * f.h + (f.rangees - 1) * f.y };
    const depart = rouleau ? { x: 0, y: 0 } : { x: (page.l - grille.l) / 2, y: (page.h - grille.h) / 2 };
    const n = choisir ? parFeuille(f) : places.length;
    return h("div", { class: `feuille-etiquettes${reglages.support === "papier" ? " a-decouper" : ""}`, style: `width:${mm(page.l)};height:${mm(page.h)}` },
      Array.from({ length: n }, (_, i) => {
        const c = i % f.colonnes, r = Math.floor(i / f.colonnes), e = places[i];
        if (!e && !choisir) return null;
        return h(choisir ? "button" : "div", { class: `place-etiquette${e ? "" : i < choix.debut ? " utilisee" : " libre"}${f.rond ? " ronde" : ""}${e?.piece ? " a-part" : ""}`,
          type: choisir ? "button" : null, title: choisir ? "Commencer ici" : null, "aria-label": choisir ? `${traduire("Commencer ici")} (${i + 1})` : null,
          style: `left:${mm(depart.x + c * (f.l + f.x))};top:${mm(depart.y + r * (f.h + f.y))};width:${mm(f.l)};height:${mm(f.h)}`,
          onclick: choisir ? () => choisir(i) : null, onpointerenter: choisir && e ? () => choisir(i, e) : null }, e ? etiquette(e, f, refuses) : null);
      }));
  }

  // --- Le classeur pour les logiciels d'étiquettes

  const titreColonne = (c) => (c.startsWith("champ:") ? libelle(c.slice(6)) : traduire(COLONNES.find(([x]) => x === c)?.[1] || c));
  const demanderTableau = (elements, plus = {}) => appel("/api/calcul", { calcul: "etiquettes", parametres: {
    ids: elements.map((e) => e.cle), exemplaires: reglages.exemplaires, colonnes: reglages.colonnes.map((cle) => ({ cle, titre: titreColonne(cle) })), ...plus } });
  async function telechargerTableau(sorte) {
    const elements = retenus();
    if (!elements.length) return message("Choisissez au moins une étiquette.", true);
    if (!reglages.colonnes.length) return message("Choisissez au moins une colonne.", true);
    try {
      const r = await demanderTableau(elements, { [sorte]: true });
      telecharger(r.nom, new Blob([Uint8Array.from(atob(r.classeur || r.csv), (x) => x.charCodeAt(0))],
        { type: sorte === "csv" ? "text/csv" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
    } catch (e) { message(e.message, true); }
  }
  /** Les premières lignes, telles qu'elles seront dans Excel. */
  function apercuExcel(elements) {
    const zone = h("div", { class: "etq-tableau" });
    if (!elements.length || !reglages.colonnes.length) return zone;
    demanderTableau(elements.slice(0, LIGNES_MONTREES)).then((r) => zone.replaceChildren(h("table", {},
      h("thead", {}, h("tr", {}, r.entetes.map((t) => h("th", {}, texteBrut(t))))),
      h("tbody", {}, r.lignes.slice(0, LIGNES_MONTREES).map((l) => h("tr", {}, l.map((v) => h("td", {}, texteBrut(v)))))))))
      .catch((e) => zone.replaceChildren(h("p", { class: "etq-note" }, e.message)));
    return zone;
  }

  function imprimer() {
    const elements = retenus(), f = pose(format());
    if (!elements.length) return message("Choisissez au moins une étiquette.", true);
    if (elements.length * reglages.exemplaires * (capuchon() === "avec" ? 2 : 1) > MAX) return message(`Imprimez au plus ${MAX} étiquettes à la fois.`, true);
    const rouleau = reglages.support === "rouleau";
    const page = h("main", { id: "impression-etiquettes" }, pages(elements, f).map((p) => feuille(p, f)));
    const taille = h("style", {}, texteBrut(`@page { size: ${rouleau ? `${mm(f.l)} ${mm(f.h)}` : "A4 portrait"}; margin: 0; }`));
    const nettoyer = () => { document.body.classList.remove("impression-etiquettes-active"); page.remove(); taille.remove(); };
    document.head.append(taille);
    document.body.append(page);
    document.body.classList.add("impression-etiquettes-active");
    window.addEventListener("afterprint", nettoyer, { once: true });
    setTimeout(nettoyer, 120_000);
    requestAnimationFrame(() => window.print());
  }

  // --- La page

  const pastille = (actif, contenu, onclick, attributs = {}) => h("button", { type: "button", class: "etq-puce", "aria-pressed": String(actif), onclick, ...attributs }, contenu);
  const segments = (liste, actuel, changer) => h("div", { class: "etq-segments", role: "group" }, liste.map(([v, nom]) =>
    h("button", { type: "button", "aria-pressed": String(v === actuel), onclick: () => changer(v) }, nom)));
  const nombre = (titre, valeur, change, { min = 0, max = 300, pas = 1 } = {}) => h("label", { class: "etq-nombre" }, h("span", {}, titre),
    h("input", { type: "number", inputmode: "decimal", min, max, step: pas, value: valeur,
      onchange: (e) => { const n = Number(e.target.value); if (Number.isFinite(n)) change(Math.min(max, Math.max(min, n))); } }));

  function carres(refaire) {
    const liste = proposes(), b = etat.boites[choix.boite];
    if (!liste.length) return h("p", { class: "aide" }, "Rien à étiqueter ici.");
    const basculer = (cles, retirer) => { for (const c of cles) if (retirer) choix.exclus.add(c); else choix.exclus.delete(c); };
    const carre = (e, titre) => h("button", { type: "button", class: "etq-carre", "data-cle": e.cle, "aria-pressed": String(!choix.exclus.has(e.cle)), title: texteBrut(e.nom),
      "aria-label": texteBrut(e.nom), style: e.couleur ? `--teinte:${e.couleur};--encre-teinte:${contrasteCouleur(e.couleur)}` : null,
      onpointerdown: (x) => { souris = x.pointerType === "mouse"; if (souris) { x.preventDefault(); peinture = !choix.exclus.has(e.cle); basculer([e.cle], peinture); montrer(); } },
      onpointerenter: (x) => { if (x.buttons === 1 && peinture !== null) { basculer([e.cle], peinture); montrer(); } },
      onclick: () => { if (!souris) { basculer([e.cle], !choix.exclus.has(e.cle)); refaire(); } souris = false; } }, texteBrut(titre));
    let peinture = null, souris = false;      // à la souris, on glisse pour en cocher ou décocher plusieurs
    const montrer = () => zone.querySelectorAll("[data-cle]").forEach((el) => el.setAttribute("aria-pressed", String(!choix.exclus.has(el.dataset.cle))));
    const zone = h("div", { class: "etq-carres" });
    if (choix.quoi === "tubes" && b.positions.length && b.colonnes > 1) {
      const parPlace = new Map(tubesRanges(b).map((t) => [t.position, t.id])), parId = new Map(liste.map((e) => [e.cle, e]));
      zone.classList.add("en-grille");
      zone.style.setProperty("--colonnes", b.colonnes);
      const vus = new Set();
      zone.append(...b.positions.map((p) => {
        const e = parId.get(parPlace.get(p.texte));
        if (!e) return h("i", { class: "etq-vide" });
        vus.add(e.cle);
        return carre(e, p.texte);
      }));
      zone.append(...liste.filter((e) => !vus.has(e.cle)).map((e) => carre(e, "·")));
    } else zone.append(...liste.map((e) => carre(e, e.nom)));
    zone.addEventListener("pointerup", () => { if (peinture !== null) { peinture = null; refaire(); } });
    zone.addEventListener("pointerleave", (x) => { if (peinture !== null && x.buttons === 0) { peinture = null; refaire(); } });
    const tous = liste.every((e) => !choix.exclus.has(e.cle));
    return [zone, h("button", { type: "button", class: "etq-lien", onclick: () => { basculer(liste.map((e) => e.cle), tous); refaire(); } }, tous ? "Tout décocher" : "Tout cocher")];
  }

  /** Rien n'est choisi d'avance : l'appareil, puis la boîte. */
  function choisirBoite(refaire) {
    const dedans = Object.values(etat.boites).filter((b) => !b.plaque && (!choix.appareil || b.appareil === choix.appareil))
      .sort((x, y) => x.adresse.localeCompare(y.adresse, langueCryo, { numeric: true }));
    const liste = h("div", { class: "etq-boites", role: "group", "aria-label": "Boîte" }), sansAccent = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const montrer = () => {
      const q = sansAccent(choix.cherche), vues = dedans.filter((b) => sansAccent(`${b.contenu} ${b.adresse}`).includes(q));
      liste.replaceChildren(...vues.slice(0, 200).map((b) => { const n = vivants(b).length;
        return h("button", { type: "button", onclick: () => { choix.boite = b.id; choix.appareil = b.appareil; if (!n) choix.quoi = "boite"; choix.exclus.clear(); refaire(); } },
          h("i", { style: `background:${b.couleur || "var(--trait)"}` }), h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse)),
          h("em", {}, texteBrut(`${n} ${traduire(n > 1 ? "tubes" : "tube")}`))); }), ...(vues.length ? [] : [h("p", { class: "aide" }, "Aucune boîte ici.")]));
    };
    montrer();
    return [h("p", { class: "aide" }, "Choisissez d'abord la boîte."),
      h("div", { class: "etq-recherche" }, h("select", { "aria-label": "Appareil", onchange: (e) => { choix.appareil = e.target.value || null; refaire(); } },
        h("option", { value: "", selected: !choix.appareil || null }, "Tous les appareils"),
        etat.appareils.map((a) => h("option", { value: a.id, selected: a.id === choix.appareil || null }, texteBrut(a.nom)))),
      h("input", { type: "search", value: choix.cherche, placeholder: traduire("Chercher une boîte"), "aria-label": "Chercher une boîte", oninput: (e) => { choix.cherche = e.target.value; montrer(); } })),
      liste];
  }
  /** Le chemin dans le logiciel de chaque marque. Les boutons cités portent leur nom anglais. */
  const ETAPES = {
    brady: ["Dans Brady Workstation, ouvrez Custom Designer et créez une étiquette (« Label File ») à la taille de votre rouleau.",
      "Cliquez sur « Advanced Import », puis « Spreadsheet », et choisissez le fichier téléchargé.",
      "Faites glisser les colonnes sur l'étiquette. Pour « Code QR », choisissez d'abord un code-barres 2D dans la liste au-dessus des colonnes."],
    zebra: ["Dans ZebraDesigner Professional, ouvrez votre modèle d'étiquette. La version gratuite (Essentials) n'importe pas de fichier.",
      "Ajoutez le fichier téléchargé comme base de données.",
      "Reliez un texte à « Nom », et un code-barres QR à « Code QR »."],
    brother: ["Dans P-touch Editor, ouvrez votre étiquette, puis connectez le fichier téléchargé comme base de données.",
      "Reliez un texte au champ « Nom », et un code-barres QR au champ « Code QR »."],
    dymo: ["Dans DYMO Connect, choisissez l'étiquette, puis « Import Data » et le fichier téléchargé ; cochez la première ligne comme titres.",
      "Ajoutez un texte relié à « Nom », et un objet QR code relié à « Code QR »."],
    autre: ["Dans le logiciel de l'imprimante, ouvrez votre modèle d'étiquette et importez le fichier téléchargé comme base de données.",
      "Reliez un texte à la colonne « Nom », et un code-barres QR (ou Data Matrix) à la colonne « Code QR »."],
  };

  function dessinFormat(f) {
    const k = 58 / 66;      // toutes les cartes à la même échelle : les tailles se comparent d'un coup d'œil
    return h("span", { class: "etq-dessin", "aria-hidden": "true" }, h("i", { style: `width:${Math.min(66, f.l) * k}px;height:${Math.min(40, f.h) * k}px${f.rond ? ";border-radius:50%" : ""}` }, h("b"), h("em")));
  }

  const changerSupport = (support, plus = {}) => { Object.assign(reglages, { support }, plus); choix.debut = choix.page = 0; };

  /** Changer une dimension d'un format prêt en fait un format sur mesure, avec autant d'étiquettes que la feuille en accepte. */
  function redimensionner(f, cote, valeur) {
    if (f.id !== "perso") reglages.perso = { ...reglages.perso, l: f.l, h: f.h, x: f.x || 2, y: f.y || 2, rond: false };
    reglages.perso[cote] = valeur;
    if (reglages.perso.rond) reglages.perso.l = reglages.perso.h = valeur;
    if (f.id !== "perso") Object.assign(reglages.perso, { colonnes: 99, rangees: 99 });
    reglages[SURIMPRIMANTE.includes(reglages.support) ? "formatRouleau" : "format"] = "perso";
    borner(reglages.perso);
    choix.debut = choix.page = 0;
  }

  /** L'étiquette du bouchon : sans, avec celle du tube, ou seule ; son diamètre et ce qu'on y lit. */
  function reglagesCapuchon(f, refaire) {
    if (!["tubes", "petits"].includes(choix.quoi)) return null;
    const regler = (cle) => (v) => { reglages[cle] = v; choix.debut = choix.page = 0; refaire(); }, actif = reglages.capuchon !== "non";
    return [h("p", { class: "etq-sous-titre" }, "Étiquette du bouchon"),
      segments([["non", "Sans"], ["avec", "Tube et bouchon"], ["seul", "Bouchon seul"]], reglages.capuchon, regler("capuchon")),
      actif ? h("div", { class: "etq-puces" }, CAPUCHONS.map((d) => pastille(d === reglages.diametre, texteBrut(`Ø ${d.toLocaleString(langueCryo)} mm`), () => regler("diametre")(d)))) : null,
      actif ? h("div", { class: "etq-nombres" }, nombre("Diamètre (mm)", reglages.diametre, regler("diametre"), { min: 6, max: 40, pas: 0.1 }),
        reglages.capuchon === "avec" && !planchePrete() ? nombre("Écart avec le tube (mm)", reglages.ecart, regler("ecart"), { min: 0, max: 40, pas: 0.1 }) : null) : null,
      actif ? segments([["nom", "Nom"], ["place", "Position"], ["deux", "Les deux"]], reglages.surCapuchon, regler("surCapuchon")) : null,
      reglages.capuchon === "avec" && planchePrete() ? h("p", { class: "aide" }, "Sur cette planche, le bouchon prend l'étiquette suivante : découpez le rond.") : null];
  }

  /** 2. Une feuille A4 ou une imprimante à étiquettes ; sa marque règle les tailles proposées et le mode d'emploi. */
  function carteSupport(f, posee, fichier, refaire) {
    const imprimante = SURIMPRIMANTE.includes(reglages.support), rouleau = reglages.support === "rouleau";
    const seul = capuchon() === "seul" && reglages.support !== "planche";      // la taille du tube ne sert à rien
    const formats = [...formatsDuSupport(), { id: "perso", nom: "Sur mesure", ...reglages.perso }];
    return h("section", { class: "etq-carte" }, h("h3", {}, h("i", {}, "2"), "Imprimer sur quoi ?"),
      segments([["a4", "Feuilles A4"], ["imprimante", "Imprimante à étiquettes"]], imprimante ? "imprimante" : "a4", (v) => { changerSupport(v === "a4" ? "planche" : "rouleau"); refaire(); }),
      imprimante ? h("div", { class: "etq-puces" }, MARQUES.map((m) => pastille(m.id === reglages.marque, m.nom ? texteBrut(m.nom) : "Autre marque", () => { reglages.marque = m.id; reglages.formatRouleau = null; refaire(); },
        m.id === "autre" ? { title: "cab, TSC, Citizen, Godex…" } : {}))) : null,
      imprimante ? segments([["rouleau", "Imprimer d'ici"], ["fichier", "Fichier pour son logiciel"]], reglages.support, (v) => { changerSupport(v); refaire(); })
        : segments([["planche", "Planche autocollante"], ["papier", "Papier à découper"]], reglages.support, (v) => { changerSupport(v); refaire(); }),
      fichier ? h("ol", { class: "etq-etapes" }, [...(ETAPES[reglages.marque] || ETAPES.autre), "Imprimez : une étiquette par ligne."].map((t) => h("li", {}, t)))
      : seul ? null : h("div", { class: "etq-formats" }, formats.map((x) =>
        h("button", { type: "button", "aria-pressed": String(x.id === f.id), title: x.nom, onclick: () => { reglages[rouleau ? "formatRouleau" : "format"] = x.id; choix.debut = choix.page = 0; refaire(); } },
          dessinFormat(x), h("strong", {}, x.nom), h("small", {}, texteBrut(x.rond ? `Ø ${x.l} mm` : `${x.l.toLocaleString(langueCryo)} × ${x.h.toLocaleString(langueCryo)} mm`))))),
      fichier || seul ? null : h("div", { class: "etq-nombres" }, [["l", "Largeur (mm)", 200], ["h", "Hauteur (mm)", 280]].map(([c, titre, max]) =>
        nombre(titre, f[c], (v) => { redimensionner(f, c, v); refaire(); }, { min: 6, max, pas: 0.1 }))),
      f.id === "perso" && !fichier && !seul ? h("div", { class: "etq-nombres" },
        [...(rouleau ? [] : [["colonnes", "Colonnes", 1, 30, 1], ["rangees", "Rangées", 1, 60, 1], ["x", "Écart horizontal (mm)", 0, 40, 0.1], ["y", "Écart vertical (mm)", 0, 40, 0.1]])]
          .map(([c, titre, min, max, pas]) => nombre(titre, f[c], (v) => { reglages.perso[c] = v; borner(reglages.perso); choix.debut = 0; refaire(); }, { min, max, pas })),
        pastille(f.rond, "Ronde", () => { reglages.perso.rond = !f.rond; if (reglages.perso.rond) reglages.perso.h = reglages.perso.l; borner(reglages.perso); refaire(); })) : null,
      fichier ? null : reglagesCapuchon(f, refaire),
      fichier ? null : h("p", { class: "aide" }, rouleau ? "Toute imprimante installée sur cet ordinateur convient. Dans sa fenêtre, choisissez la même taille d'étiquette."
        : `${posee.colonnes * posee.rangees} ${traduire("étiquettes par feuille")}${f.ref && reglages.support === "planche" ? ` (${traduire("planche de type")} ${f.ref})` : ""}. ${traduire("À −80 °C ou dans l'azote, prenez des étiquettes prévues pour le froid.")}`));
  }

  function page() {
    const zone = h("section", { class: "atelier-etiquettes" });
    const refaire = () => {
      garder();
      const lieux = [$("vue"), ...zone.querySelectorAll(".etq-colonne")].map((e) => e.scrollTop);
      composer();
      [$("vue"), ...zone.querySelectorAll(".etq-colonne")].forEach((e, i) => { e.scrollTop = lieux[i] || 0; });
    };
    const composer = () => {
      const base = format(), f = pose(base), elements = retenus(), refuses = new Set(), fichier = reglages.support === "fichier", rouleau = reglages.support === "rouleau";
      const toutes = fichier || rouleau ? [] : pages(elements, f), n = elements.length * reglages.exemplaires * (capuchon() === "avec" ? 2 : 1);
      const b = etat.boites[choix.boite], appareils = etat.appareils;
      const aChoisir = choix.quoi === "appareil" ? !choix.appareil : !b;
      const petits = b && vivants(b).some((t) => CryoTableauBoite.microtubes(t).length);
      const variablesVues = [...new Set(elements.flatMap((e) => Object.keys(e).filter((k) => k.startsWith("champ:"))))].slice(0, 12).map((k) => [k, libelle(k.slice(6))])
        .filter(([, nom]) => !COLONNES.some(([, connu]) => traduire(connu) === nom));
      const champs = [...(fichier ? COLONNES : CHAMPS), ...variablesVues], cles = fichier ? "colonnes" : "contenu";

      // L'étiquette en grand, son vrai code QR, et ce qu'affiche n'importe quel lecteur en le scannant.
      const loupe = h("div", { class: "etq-loupe" }), lu = h("p", { class: "etq-lu" });
      const direLeCode = (texte) => lu.replaceChildren(...(texte ? [h("b", {}, "En scannant le code QR :"), " ", h("span", {}, texteBrut(texte))] : []));
      const agrandir = (e) => {
        choix.vue = e.cle;
        if (fichier) {
          const texte = texteCode(e);
          loupe.replaceChildren(h("div", { class: "etq-code-fichier" }, CryoCodes.svg(texte, 4), h("p", {}, "Le fichier contient le texte du code. Placez cette colonne comme code-barres QR, pas comme texte : l'imprimante dessinera ce code.")));
          return direLeCode(texte);
        }
        const c = capuchon(), g = c === "avec" ? enDuo(base) : c === "seul" ? { l: reglages.diametre, h: reglages.diametre } : f;
        const k = Math.min(c === "seul" ? 12 : 6, (loupe.clientWidth || 380) * 0.8 / (g.l * 3.78), (rouleau ? 260 : 130) / (g.h * 3.78));
        const vue = etiquette({ ...e, piece: { avec: "duo", seul: "capuchon" }[c] }, g);
        loupe.replaceChildren(h("div", { style: `width:${g.l * 3.78 * k}px;height:${g.h * 3.78 * k}px` }, h("div", { class: "a-l-echelle", style: `transform:scale(${k})` }, vue)));
        direLeCode(vue.dataset.code);
      };
      const montree = elements.find((e) => e.cle === choix.vue) || elements[0];
      const rang = elements.indexOf(montree), voisine = (pas) => () => { choix.vue = elements[(rang + pas + elements.length) % elements.length].cle; refaire(); };
      const defiler = (texte, avant, apres) => h("div", { class: "etq-defiler" }, h("button", { type: "button", "aria-label": "Précédente", onclick: avant }, "‹"), h("span", {}, texteBrut(texte)),
        h("button", { type: "button", "aria-label": "Suivante", onclick: apres }, "›"));

      choix.page = Math.max(0, Math.min(choix.page || 0, toutes.length - 1));
      const feuilles = fichier ? apercuExcel(elements) : rouleau ? null : h("div", { class: "etq-feuilles" },
        h("div", { class: "etq-feuille" }, h("div", { class: "a-l-echelle" }, feuille(toutes[choix.page] || [], f, { refuses, choisir: (k, e) => {
          if (e) return agrandir(e);
          if (!choix.page) { choix.debut = k === choix.debut ? 0 : k; refaire(); }
        } }))),
        h("div", { class: "etq-feuille-note" }, toutes.length > 1 ? defiler(`${choix.page + 1} / ${toutes.length}`, () => { choix.page = (choix.page - 1 + toutes.length) % toutes.length; refaire(); }, () => { choix.page = (choix.page + 1) % toutes.length; refaire(); }) : null,
          h("p", { class: "aide" }, "Planche déjà entamée ? Touchez la première place libre.")));
      if (rouleau) elements.slice(0, 40).forEach((e) => pieces(e, base).forEach((x) => etiquette(x, f, refuses)));

      const oublies = champs.filter(([c]) => refuses.has(c)).map(([, nom]) => traduire(nom));
      zone.classList.toggle("a-choisir", aChoisir);
      zone.replaceChildren(
        h("div", { class: "etq-entete" },
          choix.retour && etat.boites[choix.retour] ? h("button", { type: "button", class: "etq-retour", onclick: () => { const id = choix.retour; aller(etat.boites[id].appareil); ouvrirBoite(id); } }, "← ", texteBrut(etat.boites[choix.retour].contenu)) : null,
          h("h2", {}, "Étiquettes")),
        h("div", { class: "etq-colonnes" },
          h("div", { class: "etq-colonne" },
            h("section", { class: "etq-carte" }, h("h3", {}, h("i", {}, "1"), "Quoi ?"),
              segments([["tubes", "Tubes"], ...(petits ? [["petits", "Petits tubes"]] : []), ["boite", "La boîte"], ["appareil", "Toutes les boîtes"]], choix.quoi, (v) => { choix.quoi = v; choix.exclus.clear(); refaire(); }),
              choix.quoi === "appareil"
                ? h("select", { "aria-label": "Appareil", onchange: (e) => { choix.appareil = e.target.value; choix.exclus.clear(); refaire(); } },
                  choix.appareil ? null : h("option", { value: "", selected: true, disabled: true }, "Choisissez un appareil"),
                  appareils.map((a) => h("option", { value: a.id, selected: a.id === choix.appareil || null }, texteBrut(a.nom))))
                : b ? h("div", { class: "etq-boite" }, h("i", { style: `background:${b.couleur || "var(--trait)"}` }), h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse)),
                  h("button", { type: "button", onclick: () => { choix.boite = null; if (choix.quoi === "petits") choix.quoi = "tubes"; refaire(); } }, "Changer")) : choisirBoite(refaire),
              choix.quoi === "boite" || aChoisir ? null : carres(refaire))),
          aChoisir ? null : h("div", { class: "etq-colonne" }, carteSupport(base, f, fichier, refaire),
            h("section", { class: "etq-carte" }, h("h3", {}, h("i", {}, "3"), fichier ? "Quelles colonnes ?" : "Quoi dessus ?"),
              h("div", { class: "etq-puces" }, fichier ? null : h("span", { class: "etq-puce fixe" }, "Nom"), champs.map(([c, nom]) => pastille(reglages[cles].includes(c), nom, () => {
                reglages[cles] = reglages[cles].includes(c) ? reglages[cles].filter((x) => x !== c) : [...reglages[cles], c]; refaire(); }))),
              oublies.length ? h("p", { class: "etq-note", role: "status" }, "Ce format n'a pas la place pour :", " ", texteBrut(oublies.join(", "))) : null)),
          aChoisir ? null : h("div", { class: `etq-colonne etq-apercu${rouleau ? " seule" : ""}` },
            h("div", { class: "etq-carte etq-montree" }, loupe, lu, rouleau && elements.length > 1 ? defiler(`${rang + 1} / ${elements.length}`, voisine(-1), voisine(1)) : null), feuilles)),
        h("div", { class: "etq-pied", hidden: aChoisir || null },
          h("div", { class: "etq-exemplaires" }, h("span", {}, "Exemplaires"),
            h("button", { type: "button", "aria-label": "Un exemplaire de moins", disabled: reglages.exemplaires <= 1 || null, onclick: () => { reglages.exemplaires -= 1; refaire(); } }, "−"),
            h("output", {}, String(reglages.exemplaires)),
            h("button", { type: "button", "aria-label": "Un exemplaire de plus", disabled: reglages.exemplaires >= 20 || null, onclick: () => { reglages.exemplaires += 1; refaire(); } }, "+")),
          h("small", {}, fichier ? "Rien n'est modifié dans l'inventaire." : rouleau ? "Choisissez votre imprimante à étiquettes, échelle 100 %." : `${toutes.length} ${traduire(toutes.length > 1 ? "feuilles A4" : "feuille A4")} · ${traduire("échelle 100 %, sans marges")}`),
          fichier ? h("button", { type: "button", title: "Pour les logiciels qui n'ouvrent pas Excel", disabled: !n || !reglages.colonnes.length || null, onclick: () => telechargerTableau("csv") }, "En CSV") : null,
          fichier ? h("button", { type: "button", class: "principal", disabled: !n || !reglages.colonnes.length || null, onclick: () => telechargerTableau("excel") }, `${traduire("Télécharger l'Excel")} · ${n}`)
          : h("button", { type: "button", class: "principal", disabled: !n || null, onclick: imprimer }, iconeInterface("🖨"), ` ${traduire("Imprimer")} ${n} ${traduire(n > 1 ? "étiquettes" : "étiquette")}`)));
      if (montree && !aChoisir) agrandir(montree);
      requestAnimationFrame(() => { mettreALEchelle(); if (montree && !fichier && !aChoisir) agrandir(elements.find((e) => e.cle === choix.vue) || montree); });
    };
    // La feuille entière tient dans la place qui reste.
    const mettreALEchelle = () => zone.querySelectorAll(".etq-feuille").forEach((el) => {
      const cadre = el.parentElement, k = Math.min(cadre.clientWidth / A4.l, Math.max(230, cadre.clientHeight) / A4.h) * 25.4 / 96;
      el.style.width = `${A4.l * 96 / 25.4 * k}px`;
      el.style.height = `${A4.h * 96 / 25.4 * k}px`;
      el.firstElementChild.style.transform = `scale(${k})`;
    });
    new ResizeObserver(mettreALEchelle).observe(zone);
    composer();
    return zone;
  }

  /** Une grille sur mesure ne déborde jamais de la feuille. */
  function borner(p, bord = 0) {     // bord : ce qu'une imprimante de bureau n'imprime pas
    p.colonnes = Math.max(1, Math.min(p.colonnes, Math.floor((A4.l - 2 * bord + p.x) / (p.l + p.x))));
    p.rangees = Math.max(1, Math.min(p.rangees, Math.floor((A4.h - 2 * bord + p.y) / (p.h + p.y))));
  }

  /** Point d'entrée : une boîte, des tubes déjà choisis, ou rien (menu). */
  function ouvrir({ boite = null, tubes = null, quoi = null } = {}) {
    const premiere = boite || etat.boites[ui.boite]?.id || null;      // sans boîte ouverte, on la demande
    choix.exclus.clear();
    choix.boite = premiere;
    choix.appareil = etat.boites[premiere]?.appareil || etat.appareils.find((a) => a.id === ui.appareil)?.id || null;
    choix.cherche = "";
    choix.quoi = quoi || (premiere && !vivants(etat.boites[premiere]).length ? "boite" : "tubes");
    choix.retour = boite;
    choix.debut = choix.page = 0;
    choix.vue = null;
    if (tubes) for (const e of proposes()) if (!tubes.includes(e.cle)) choix.exclus.add(e.cle);
    ouvrirConfiguration("etiquettes");
  }

  window.CryoEtiquettes = { ouvrir, page };
  $("etiquettes").addEventListener("click", () => (ui.config === "etiquettes" ? aller(ui.appareil) : ouvrir()));
})();
