"use strict";
/* Garder ce que la personne est en train de faire quand la page se redessine.
 *
 * La page est reconstruite après chaque changement, chez soi ou chez un collègue. Sans précaution, le texte pas
 * encore enregistré, le curseur, les volets ouverts et le défilement disparaissaient. relever() les note juste avant,
 * remettre() les replace juste après, si l'écran montre toujours la même chose :
 *   « exterieur » (relecture, erreur, inventaire changé par un collègue) : tout revient ;
 *   « action » ou un simple geste : tout sauf le bloc où l'on vient de cliquer, puisqu'il vient d'être enregistré ou annulé.
 */
window.CryoSaisies = (() => {
  const RACINES = ["fiche", "vue"];
  const BLOC = "form, fieldset, details, tr, section, .bloc, .note-edition, h2";
  const touches = new Map();      // champ modifié à la main → { origine, quand }
  const origines = new WeakMap(); // champ → sa valeur quand on y est entré
  const zones = new Set();        // éléments qu'on a fait défiler
  const volets = new Set();       // volets ouverts ou fermés à la main
  let geste = null, action = null, enReprise = false, dernierMouvement = 0;

  const estChamp = (e) => e?.matches?.("input, textarea, select") && !["file", "password", "button", "submit"].includes(e.type);
  const coche = (e) => e.type === "checkbox" || e.type === "radio";
  const lue = (e) => (coche(e) ? e.checked : e.value);
  const maintenant = () => performance.now();
  /** Valeur de départ d'une liste ouverte sans que le navigateur ait signalé qu'on y entrait. */
  const depart = (e) => (e.tagName === "SELECT" ? ([...e.options].find((o) => o.defaultSelected) || e.options[0])?.value : undefined);

  for (const type of ["focusin", "beforeinput"]) document.addEventListener(type, (e) => { if (estChamp(e.target) && !origines.has(e.target)) origines.set(e.target, lue(e.target)); }, true);
  for (const type of ["input", "change"]) document.addEventListener(type, (e) => {
    if (enReprise || !estChamp(e.target)) return;
    touches.set(e.target, { origine: touches.get(e.target)?.origine ?? origines.get(e.target) ?? depart(e.target), quand: maintenant() });
  }, true);
  for (const type of ["pointerdown", "keydown", "click"]) document.addEventListener(type, (e) => {
    geste = e.target;
    const volet = type === "click" && e.target.closest?.("summary")?.parentElement;
    if (volet?.tagName === "DETAILS") volets.add(volet);
  }, true);
  for (const type of ["pointermove", "pointerdown", "keydown", "wheel"]) document.addEventListener(type, () => { dernierMouvement = maintenant(); }, { capture: true, passive: true });
  document.addEventListener("scroll", (e) => { if (e.target.nodeType === 1) zones.add(e.target); }, { capture: true, passive: true });

  /** Un même élément d'un dessin à l'autre : ce qui le nomme, puis son rang parmi ses semblables. */
  const marque = (e) => (e.tagName === "DETAILS" ? `volet|${e.querySelector("summary")?.textContent.replace(/\d+/g, "").trim()}`
    : e.dataset.cible ? `champ|${e.dataset.cible}`                 // son étiquette peut changer : « Nouveau tube en F1 » puis F2
      : estChamp(e) ? ["champ", e.type, e.name, e.id, e.getAttribute("aria-label"), e.placeholder, coche(e) ? e.defaultValue : "",
        e.closest("label")?.firstChild?.textContent].map((x) => x || "").join("|")
      : `zone|${e.tagName}|${e.id}|${e.classList[0] || ""}`);
  const semblables = (racine, e) => (estChamp(e) ? "input, textarea, select" : e.tagName === "DETAILS" ? "details" : e.classList[0] ? `.${CSS.escape(e.classList[0])}` : e.tagName);
  const reperer = (racine, e) => {
    const cle = marque(e), choix = semblables(racine, e);
    return { choix, cle, rang: [...racine.querySelectorAll(choix)].filter((x) => marque(x) === cle).indexOf(e) };
  };
  const retrouver = (racine, r) => [...racine.querySelectorAll(r.choix)].filter((x) => marque(x) === r.cle)[r.rang] || null;

  /** Ce que montre l'écran : on ne remet rien si la personne est passée à autre chose. */
  const sujet = (id) => JSON.stringify(id === "fiche" ? [ui.corbeille, ui.boite, ui.tube, ui.objetPose].map((x) => x || null)
    : [PAGES_LECTURE.filter((p) => ui[p]), ui.config, ui.appareil, ui.boite, ui.excel?.feuille, Boolean(ui.liste), Boolean(ui.en3d), Boolean(ui.excel), Boolean(ui.recherche)].map((x) => x || null));

  /** Vrai si le geste vient de traiter ce champ : il l'a enregistré, effacé ou annulé. */
  function traite(champ, racine, mode, quand = 0) {
    if (mode === "exterieur") return false;
    const de = mode === "action" ? action : { geste, quand: Infinity };
    if (!de || quand > de.quand) return false;                     // tapé pendant l'enregistrement
    if (typeof champ.value === "string" && champ.value.trim() && de.contenu?.includes(JSON.stringify(champ.value.trim().split("\n")[0].trim()).slice(1, -1))) return true;
    if (!racine.contains(de.geste)) return de.geste?.isConnected === false;
    const bloc = (e) => { const b = e.closest("form") || e.closest(BLOC); return b && racine.contains(b) ? b : null; };
    const clique = bloc(de.geste), saisi = bloc(champ);
    return !clique && !saisi || Boolean(clique?.contains(champ) || saisi?.contains(de.geste));
  }

  function relever(mode) {
    if (enReprise) return null;
    const releve = RACINES.map((id) => {
      const racine = $(id);
      if (!racine || racine.hidden) return null;
      const dedans = (e) => e.isConnected && racine.contains(e) && e !== racine;
      const champs = [...touches].filter(([e, t]) => dedans(e) && lue(e) !== t.origine && !traite(e, racine, mode, t.quand))
        .map(([e, t]) => ({ ...reperer(racine, e), valeur: lue(e), origine: t.origine, quand: t.quand }));
      const actif = document.activeElement;
      return { id, sujet: sujet(id), champs,
        curseur: estChamp(actif) && dedans(actif) && (mode === "exterieur" || champs.some((c) => c.cle === marque(actif)))
          ? { ...reperer(racine, actif), de: actif.selectionStart, a: actif.selectionEnd } : null,
        zones: [...zones].filter((e) => dedans(e) && (e.scrollTop || e.scrollLeft)).map((e) => ({ ...reperer(racine, e), haut: e.scrollTop, gauche: e.scrollLeft })),
        volets: [...volets].filter((e) => dedans(e) && !traite(e, racine, mode)).map((e) => ({ ...reperer(racine, e), ouvert: e.open })) };
    });
    for (const suivis of [touches, zones, volets]) for (const e of suivis.keys()) if (!e.isConnected) suivis.delete(e);
    return releve;
  }

  function remettre(releve, mode) {
    for (const r of releve || []) {
      const racine = r && $(r.id);
      if (!racine || racine.hidden || r.sujet !== sujet(r.id)) continue;
      for (const v of r.volets) { const e = retrouver(racine, v); if (e) { e.open = v.ouvert; volets.add(e); } }
      for (const c of r.champs) {
        const e = retrouver(racine, c);
        e?.completer?.();                                           // une longue liste ne se remplit qu'au besoin
        if (!e || e.disabled || e.readOnly || lue(e) === c.valeur) continue;
        const autre = mode === "exterieur" && !coche(e) && c.origine !== undefined && lue(e) !== c.origine ? lue(e) : null;
        origines.set(e, lue(e));
        touches.set(e, { origine: lue(e), quand: c.quand });
        enReprise = true;
        try {
          if (coche(e)) e.checked = c.valeur; else e.value = c.valeur;
          if (e.tagName !== "SELECT") e.dispatchEvent(new Event("input", { bubbles: true }));
        } finally { enReprise = false; }
        if (autre) message(`${traduire("Changé entre-temps par un collègue :")} « ${autre} ». ${traduire("Votre saisie est gardée, pas encore enregistrée.")}`, true);
      }
      for (const z of r.zones) { const e = retrouver(racine, z); if (e && !e.scrollTop && !e.scrollLeft) [e.scrollTop, e.scrollLeft] = [z.haut, z.gauche]; }
      const e = r.curseur && retrouver(racine, r.curseur);
      if (e && document.activeElement !== e && !document.querySelector("dialog[open]")) {
        e.focus({ preventScroll: true });
        try { if (r.curseur.de !== null) e.setSelectionRange(r.curseur.de, r.curseur.a); } catch { /* champ sans curseur (date, nombre) */ }
      }
    }
  }

  return { relever, remettre,
    /** Le dernier élément touché, au doigt, à la souris ou au clavier. */
    geste: () => geste,
    /** Personne n'a touché à la page depuis tant de millisecondes. */
    tranquille: (duree) => maintenant() - dernierMouvement > duree,
    /** Au début d'une action : le geste qui la lance et ce qu'elle enregistre. */
    debutAction: (parametres) => { action = { geste, quand: maintenant(), contenu: JSON.stringify(parametres || {}) }; } };
})();
