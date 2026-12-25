"use strict";
/* Contrôle de l'inventaire : on se tient devant l'appareil, on ouvre une boîte, on compare avec ce qui est écrit.
 * Rien à toucher si tout est là ; sinon on touche ce qui manque, ou la place où il y a un tube de plus.
 * ui.controle = { mois, ouvert (appareil déplié), bilan, boite, constat { manquants, retrouves, trouves } }. */

const MOIS_CONTROLE = "controle-cryotheque-mois";
const constatVide = () => ({ manquants: new Set(), retrouves: new Set(), trouves: new Map() });
const ecartsConstat = (c) => c.manquants.size + c.retrouves.size + c.trouves.size;

async function lireBilanControle() {
  const c = ui.controle;
  try {
    const bilan = await appel("/api/calcul", { calcul: "controle", parametres: { mois: c.mois } });
    if (ui.controle === c) { c.bilan = bilan; dessiner(); }
  } catch (e) { message(e.message, true); }
}

/** Ouvre la page ; avec une boîte, va droit à son contrôle. */
function ouvrirControle(boite = null) {
  const avant = ui.controle;
  fermerFiche();
  fermerPages();
  ui.controle = { mois: Number(localStorage.getItem(MOIS_CONTROLE)) || 12, ouvert: avant?.ouvert || null, bilan: avant?.bilan || null, boite, constat: constatVide() };
  if (boite) ui.controle.ouvert = etat.boites[boite]?.appareil;
  ui.appareil = null;
  dessiner();
  lireBilanControle();
}

const lignesControle = () => (ui.controle.bilan?.appareils || []).flatMap((a) => a.detail).filter((l) => etat.boites[l.boite]);
/** La boîte suivante à voir : d'abord dans le même appareil, dans l'ordre des emplacements. */
function suivanteControle(apres = null) {
  const lignes = lignesControle(), rang = lignes.findIndex((l) => l.boite === apres), ici = etat.boites[apres]?.appareil;
  const suite = [...lignes.slice(rang + 1), ...lignes.slice(0, Math.max(0, rang))].filter((l) => l.a_controler && l.boite !== apres);
  return (suite.find((l) => etat.boites[l.boite].appareil === ici) || suite[0])?.boite || null;
}
const allerControle = (boite) => { Object.assign(ui.controle, { boite, constat: constatVide() }); if (boite) ui.controle.ouvert = etat.boites[boite].appareil; dessiner(); $("vue").scrollTop = 0;
  document.querySelector(".controle-gestes .principal")?.focus({ preventScroll: true }); };      // Entrée : « Tout est là »

// --- La liste : où en est chaque appareil ----------------------------------------------------------

function dessinerControle() {
  const c = ui.controle;
  if (c.boite && etat.boites[c.boite]) return dessinerControleBoite(etat.boites[c.boite]);
  c.boite = null;
  const b = c.bilan;
  const delais = h("label", { class: "controle-delai" }, h("span", {}, "Revoir chaque boîte"),
    h("select", { onchange: (e) => { c.mois = Number(e.target.value); localStorage.setItem(MOIS_CONTROLE, c.mois); lireBilanControle(); } },
      [[3, "tous les 3 mois"], [6, "tous les 6 mois"], [12, "tous les ans"], [24, "tous les 2 ans"]].map(([v, nom]) => h("option", { value: v, selected: v === c.mois || null }, nom))));
  const suite = b && suivanteControle();
  const page = enPage("page-controle", "Contrôle de l'inventaire", "Devant l'appareil, ouvrez chaque boîte et dites si elle correspond à ce qui est noté.",
    [delais, suite ? h("button", { type: "button", class: "principal", onclick: () => allerControle(suite) }, b.a_controler === b.boites ? "Commencer" : "Continuer") : null],
    !b ? h("p", { class: "aide" }, "Chargement…") : !b.boites ? vide("Aucune boîte à contrôler pour l'instant.") : [
      h("div", { class: "page-chiffres" }, chiffre(b.a_controler, "à voir"), chiffre(b.boites - b.a_controler, "à jour"),
        b.introuvables ? chiffre(b.introuvables, "introuvable(s)", null, { classe: "alerte" }) : null),
      b.a_controler ? null : etatPage("✓", "bon", "Tout est à jour", "Chaque boîte a été vue depuis moins longtemps que le délai choisi."),
      ...b.appareils.map(carteControle)]);
  montrerPage(page);
}

function carteControle(a) {
  const c = ui.controle, ouvert = c.ouvert === a.appareil, faites = a.boites - a.a_controler;
  const nom = etat.appareils.find((x) => x.id === a.appareil)?.nom || a.nom;
  const suite = a.detail.find((l) => l.a_controler && etat.boites[l.boite]);
  return h("section", { class: `bloc page-carte controle-appareil${ouvert ? " ouvert" : ""}` },
    h("div", { class: "controle-entete" },
      h("button", { type: "button", class: "controle-deplier", "aria-expanded": String(ouvert), onclick: () => { c.ouvert = ouvert ? null : a.appareil; dessiner(); } },
        h("strong", {}, texteBrut(nom)), h("small", {}, a.a_controler ? `${faites} sur ${a.boites} à jour` : `${a.boites} boîte(s), tout est à jour`)),
      jauge(Math.round(100 * faites / a.boites), texteBrut(`${faites} / ${a.boites}`)),
      suite ? h("button", { type: "button", class: ouvert ? "principal" : "", onclick: () => allerControle(suite.boite) }, faites ? "Continuer" : "Commencer") : iconeInterface("✓")),
    ouvert ? h("ul", { class: "controle-liste" }, a.detail.filter((l) => etat.boites[l.boite]).map((l) => {
      const b = etat.boites[l.boite];
      return h("li", {}, h("button", { type: "button", class: l.a_controler ? "" : "fait", onclick: () => allerControle(l.boite) },
        h("i", { class: "controle-teinte", style: b.couleur ? `--teinte:${b.couleur}` : null, "aria-hidden": "true" }),
        h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(sansAppareil(b)))),
        h("span", { class: `reglages-badge${l.constat === "introuvable" ? " alerte" : l.a_controler ? "" : " bon"}` },
          l.constat === "introuvable" ? "Introuvable" : l.verifiee_le ? texteBrut(window.formaterDateLocale(l.verifiee_le, { day: "numeric", month: "short", year: "numeric" })) : "Jamais vue")));
    })) : null);
}

const sansAppareil = (b) => {
  const nom = etat.appareils.find((a) => a.id === b.appareil)?.nom || "";
  return b.adresse.startsWith(nom) ? b.adresse.slice(nom.length).replace(/^[\s/·:›>-]+/, "") || b.adresse : b.adresse;
};

// --- Une boîte : son plan en grand, chaque place se touche --------------------------------------------

function dessinerControleBoite(b) {
  const c = ui.controle, x = c.constat, n = ecartsConstat(x);
  const tubes = Object.values(etat.tubes).filter((t) => t.boite === b.id && ["present", "sorti"].includes(t.statut));
  const parPlace = new Map(tubes.map((t) => [t.position, t])), places = b.positions || [];
  const enGrille = places.length && b.colonnes > 2 && places.every((p) => p.ligne && p.colonne);
  const prete = (t) => etat.emprunts.find((e) => e.objet === t.id && e.actif);
  const basculer = (ens, id) => { ens.has(id) ? ens.delete(id) : ens.add(id); navigator.vibrate?.(10); dessiner();
    document.querySelector(`.controle-boite [data-tube="${id}"]`)?.focus({ preventScroll: true }); };
  const toucherTube = (t) => (t.statut === "sorti" ? basculer(x.retrouves, t.id) : basculer(x.manquants, t.id));
  const etatTube = (t) => (x.manquants.has(t.id) ? "manque" : x.retrouves.has(t.id) ? "retrouve" : t.statut === "sorti" ? "sorti" : "la");
  const MOTS = { manque: "manque", retrouve: "retrouvé", sorti: "noté sorti", la: "présent", trouve: "en plus" };
  const courts = nomsCourtsControle(tubes);
  const place = (p) => {
    const t = parPlace.get(p.texte), plus = x.trouves.get(p.texte), quoi = t ? etatTube(t) : plus ? "trouve" : "libre";
    const nom = t ? t.nom : plus ? plus.nom : traduire("place libre");
    return h("button", { type: "button", "data-tube": t?.id || null, class: `controle-place ${quoi}`, title: texteBrut(`${p.texte} · ${nom}`),
      "aria-label": texteBrut(`${p.texte} — ${nom}${MOTS[quoi] ? ` — ${traduire(MOTS[quoi])}` : ""}`), "aria-pressed": String(["manque", "retrouve", "trouve"].includes(quoi)),
      style: [enGrille ? `grid-area:${p.ligne + 1}/${p.colonne + 1}` : "", t && couleurTube(t) ? `--teinte:${couleurTube(t)};--encre-teinte:${contrasteCouleur(couleurTube(t))}` : ""].filter(Boolean).join(";") || null,
      onclick: () => (t ? toucherTube(t) : plus ? (x.trouves.delete(p.texte), dessiner()) : dialogueTrouve(b, p.texte, x)) },
    t ? texteBrut(quoi === "manque" ? "✕" : enGrille ? courts.get(t.id) || "" : `${p.texte} ${t.nom}`) : plus ? texteBrut("+") : enGrille ? null : texteBrut(p.texte));
  };
  const reperes = enGrille ? reperesGrille(b) : null;
  const plan = !places.length ? null : h("div", { class: `controle-grille${enGrille ? "" : " en-file"}`, role: "group", "aria-label": "Plan de la boîte", style: `--colonnes:${b.colonnes || 1};--lignes:${b.lignes || 1}` },
    reperes ? [reperes.colonnes.map((t, i) => h("span", { style: `grid-area:1/${i + 2}` }, texteBrut(t))), reperes.lignes.map((t, i) => h("span", { style: `grid-area:${i + 2}/1` }, texteBrut(t)))].flat() : [],
    places.map(place));
  // Un sachet ou un vrac n'a pas de places : la liste des tubes, à cocher.
  const vrac = places.length ? tubes.filter((t) => !t.position || !places.some((p) => p.texte === t.position)) : tubes;
  const liste = vrac.length ? h("ul", { class: "controle-vrac" }, vrac.map((t) => h("li", {}, h("button", { type: "button", "data-tube": t.id, class: etatTube(t), "aria-pressed": String(["manque", "retrouve"].includes(etatTube(t))), onclick: () => toucherTube(t) },
    h("strong", {}, texteBrut(t.nom)), h("small", {}, MOTS[etatTube(t)]))))) : null;
  const plusVrac = places.length ? null : h("div", { class: "controle-plus" }, [...x.trouves].map(([cle, v]) => h("button", { type: "button", class: "puce", title: "Retirer", onclick: () => { x.trouves.delete(cle); dessiner(); } }, texteBrut(`+ ${v.nom} ✕`))),
    h("button", { type: "button", onclick: () => dialogueTrouve(b, "", x) }, "➕ Un tube de plus"));
  const lignes = lignesControle().filter((l) => etat.boites[l.boite].appareil === b.appareil), rang = lignes.findIndex((l) => l.boite === b.id);
  const reste = lignes.filter((l) => l.a_controler && l.boite !== b.id).length;
  const avant = lignes[rang - 1]?.boite, apres = lignes[rang + 1]?.boite;
  const libelleEcart = (t) => { const p = t.position ? `${t.position} · ` : ""; return texteBrut(`${p}${t.nom}`); };
  const constats = n ? h("ul", { class: "controle-ecarts" },
    [...x.manquants].map((id) => h("li", { class: "manque" }, h("b", {}, "Manque"), h("span", {}, libelleEcart(etat.tubes[id])), prete(etat.tubes[id]) ? h("small", {}, "prêté") : null)),
    [...x.retrouves].map((id) => h("li", { class: "retrouve" }, h("b", {}, "Retrouvé"), h("span", {}, libelleEcart(etat.tubes[id])))),
    [...x.trouves].map(([p, v]) => h("li", { class: "trouve" }, h("b", {}, "En plus"), h("span", {}, texteBrut([places.length ? p : "", v.nom].filter(Boolean).join(" · "))))))
    : h("p", { class: "aide" }, tubes.length ? "Touchez un tube qui manque, ou une place vide qui ne l'est pas." : "La boîte est notée vide. Touchez une place s'il y a quelque chose.");
  const enregistrer = async (introuvable = false) => {
    const bilan = c.bilan;
    const r = await agirAussitot("controler_boite", introuvable ? { boite: b.id, introuvable: true } : { boite: b.id, manquants: [...x.manquants], retrouves: [...x.retrouves],
      trouves: [...x.trouves].map(([p, v]) => ({ ...(places.length ? { position: p } : {}), ...(v.tube ? { tube: v.tube } : { nom: v.nom }) })) }, () => {
      const l = bilan && lignesControle().find((y) => y.boite === b.id), a = bilan?.appareils.find((y) => y.appareil === b.appareil);
      if (l) {
        if (l.a_controler) { bilan.a_controler--; a.a_controler--; }
        const avantLa = l.constat === "introuvable", maintenant = introuvable;
        if (avantLa !== maintenant) { bilan.introuvables += maintenant ? 1 : -1; a.introuvables += maintenant ? 1 : -1; }
        Object.assign(l, { a_controler: false, constat: introuvable ? "introuvable" : n ? "ecarts" : "conforme", verifiee_le: new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10) });
      }
      if (ui.controle === c) allerControle(suivanteControle(b.id));
    });
    if (r?.applique) { navigator.vibrate?.(15); message(texteBrut(`${b.contenu} · ${traduire(introuvable ? "Introuvable" : n ? "écarts enregistrés" : "tout est là")}`).valeur, false, ["Annuler ce geste", () => agir("annuler").then(lireBilanControle)]); }
  };
  const derniere = b.constat === "introuvable" ? h("span", { class: "reglages-badge alerte" }, "Introuvable au dernier contrôle")
    : b.verifiee_le ? h("span", { class: "reglages-badge" }, texteBrut(`${traduire("Vue le")} ${window.formaterDateLocale(b.verifiee_le)}${b.verifiee_par ? ` · ${b.verifiee_par}` : ""}`)) : h("span", { class: "reglages-badge" }, "Jamais vue");
  montrerPage(h("div", { class: "page controle-boite" },
    h("div", { class: "controle-titre" },
      h("button", { type: "button", class: "controle-retour", onclick: () => allerControle(null) }, "◀ ", traduire("Appareils")),
      h("div", { class: "page-ligne-texte" }, h("h2", {}, texteBrut(b.contenu)), h("small", {}, texteBrut(b.adresse))),
      h("div", { class: "controle-pas" }, h("button", { type: "button", disabled: !avant || null, "aria-label": "Boîte précédente", title: "Boîte précédente", onclick: () => allerControle(avant) }, "◀"),
        h("span", {}, texteBrut(`${rang + 1} / ${lignes.length}`)), h("button", { type: "button", disabled: !apres || null, "aria-label": "Boîte suivante", title: "Boîte suivante", onclick: () => allerControle(apres) }, "▶"))),
    h("div", { class: "controle-corps" }, h("div", { class: "controle-plan bloc" }, plan, liste, plusVrac),
      h("aside", { class: "bloc controle-suivi" }, h("div", { class: "controle-compte" }, h("strong", {}, `${tubes.length - x.manquants.size + x.trouves.size} tube(s)`), derniere), constats,
        b.remarques ? h("p", { class: "aide" }, texteBrut(b.remarques)) : null,
        h("div", { class: "controle-gestes" },
          h("button", { type: "button", class: "principal", onclick: () => enregistrer() }, n ? `Enregistrer ${n} écart(s)` : "✓ Tout est là"),
          n ? h("button", { type: "button", onclick: () => { c.constat = constatVide(); dessiner(); } }, "Recommencer") : h("button", { type: "button", onclick: async () => {
            if (await confirmer("Cette boîte n'est pas à sa place ?", [b.adresse, "Elle reste dans l'inventaire, marquée « introuvable », jusqu'à ce que quelqu'un la revoie."], "Marquer introuvable")) enregistrer(true); } }, "Boîte introuvable"),
          reste ? h("button", { type: "button", class: "lien", onclick: () => allerControle(suivanteControle(b.id)) }, "Passer") : null,
          places.length && !n && !enTelephone() ? h("button", { type: "button", class: "lien", onclick: () => ouvrirScanRack(b, () => { lireBilanControle(); allerControle(suivanteControle(b.id)); }) }, "Lire un scan de rack…") : null),
        h("small", { class: "controle-reste" }, reste ? `Encore ${reste} boîte(s) à voir dans cet appareil.` : "C'est la dernière à voir dans cet appareil.")))));
}

/** « M12-01, M12-02 » se lisent « 01, 02 » dans les cases. */
function nomsCourtsControle(tubes) {
  const noms = tubes.map((t) => t.nom);
  let n = 0;
  if (noms.length > 1) while (noms.every((x) => x[n] && x[n] === noms[0][n])) n++;
  while (n && /\d/.test(noms[0][n - 1])) n--;
  return new Map(tubes.map((t) => { const reste = t.nom.slice(n).trim() || t.nom; return [t.id, reste.length <= 5 ? reste : t.nom.match(/\d[\d.]*[a-z]?$/i)?.[0] || reste.slice(0, 4)]; }));
}

/** Un tube de plus : son nom, ou celui d'un tube que l'inventaire croit ailleurs. */
function dialogueTrouve(b, position, x) {
  const reponses = h("ul", { class: "pret-reponses" });
  const garder = (v) => { x.trouves.set(position || `+${Date.now()}`, v); $("dialogue").close(); navigator.vibrate?.(10); dessiner(); };
  const OU = { perdu: "noté perdu", epuise: "noté épuisé", jete: "noté jeté", corbeille: "dans la corbeille", sorti: "noté sorti" };
  const pris = new Set([...x.trouves.values()].map((v) => v.tube));
  const saisie = h("input", { name: "nom", required: true, autocomplete: "off", placeholder: "Ce qui est écrit sur le tube", oninput: (e) => {
    const q = normaliserControle(e.target.value);
    const ici = q.length < 2 ? [] : Object.values(etat.tubes).filter((t) => normaliserControle(t.nom).includes(q) && !pris.has(t.id) && (t.boite !== b.id || !["present", "sorti"].includes(t.statut)))
      .sort((m, n) => Number(m.statut === "present") - Number(n.statut === "present")).slice(0, 5);
    reponses.replaceChildren(...ici.map((t) => h("li", {}, h("button", { type: "button", onclick: () => garder({ nom: t.nom, tube: t.id }) },
      h("strong", {}, texteBrut(t.nom)), h("small", {}, texteBrut([OU[t.statut] ? traduire(OU[t.statut]) : "", t.adresse].filter(Boolean).join(" · ")))))));
  } });
  dialogueReglage(position ? texteBrut(`${position} · ${traduire("un tube de plus")}`) : "Un tube de plus", "Ajouter ce tube", (v) => { if (v.nom.trim()) garder({ nom: v.nom.trim() }); return null; },
    champ("Nom", saisie), reponses, h("p", { class: "aide" }, "S'il est déjà noté ailleurs, choisissez-le dans la liste : il sera déplacé ici avec toutes ses informations."));
}
const normaliserControle = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
