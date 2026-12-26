"use strict";
/* Ce qui s'enregistre en ce moment : une barre dit depuis quand, et pour combien de temps encore.
 *
 * Une action est à l'abri sur le serveur dès que la page la montre (programme/gestes.py). Les fichiers Excel suivent,
 * plusieurs actions à la fois : c'est cette mise à jour que la barre mesure, d'après la durée des précédentes.
 */
window.CryoEcritures = (() => {
  const SUIVRE = 1000, PEINDRE = 250, FAIT = 3500;      // ms
  const VERBES = [[/^annuler/, "Annulation"], [/^retablir/, "Rétablissement"], [/^(restaurer|reprendre)/, "Restauration"],
    [/^(retirer|supprimer|archiver|vider)/, "Retrait"], [/^(deplacer|echanger|ordonner|transfert)/, "Déplacement"],
    [/^(ajouter|creer|ranger|dupliquer|placer|coller|importer|recevoir)/, "Ajout"]];
  const DUREE_LECTURE = "cryotheque:relecture";
  const parties = new Map();        // demandes de cette page que le programme n'a pas encore notées : numéro → action
  const vues = new Set();           // actions déjà comptées depuis que la barre est là
  let suivi = null, recu = 0;       // dernière réponse du programme, et quand elle est arrivée
  let depart = 0, reussies = 0, part = 0, compte = 0, finie = null, lecture = 0;
  let demande = false, encore = false, ouverte = false, prochaine = null, peintre = null, fermeture = null, montree = "";

  const maintenant = () => performance.now();
  const verbe = (action) => traduire(VERBES.find(([motif]) => motif.test(action))?.[1] || "Modification");
  const duree = (secondes) => {
    const s = Math.max(1, Math.round(secondes));
    return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
  };
  const nommer = (a) => [verbe(a.action), a.titre && String(a.titre).split("\n")[0]].filter(Boolean).join(" · ");

  function actions() {
    const toutes = new Map((suivi?.actions || []).map((a) => [a.id, a]));
    for (const [id, a] of parties) if (!toutes.has(id)) toutes.set(id, a);
    return [...toutes.values()];
  }
  const active = () => Boolean(parties.size || suivi?.actions.length);

  /** (secondes écoulées, secondes restantes ou null quand on ne sait pas encore). */
  function temps() {
    const depuis = (maintenant() - recu) / 1000;
    if (lecture) return [(maintenant() - lecture) / 1000, Number(localStorage.getItem(DUREE_LECTURE)) || null].map((x, i, t) => (i && x ? Math.max(0, x - t[0]) : x));
    const ecoule = Math.max(depart ? (maintenant() - depart) / 1000 : 0, suivi?.actions.length ? suivi.ecoule + depuis : 0);
    if (!suivi) return [ecoule, null];
    if (suivi.actions.length) return [ecoule, Math.max(0, suivi.reste - depuis)];
    return [ecoule, suivi.attendu > ecoule + 1 ? suivi.attendu - ecoule : null];       // le serveur tarde à répondre : on ne devine plus
  }

  async function suivre() {
    clearTimeout(prochaine);
    if (demande) { encore = true; return; }     // la réponse en route date d'avant : il en faudra une autre
    demande = true;
    const refusees = suivi?.refus.length || 0, ouverture = suivi?.ouverture;
    try { suivi = await appel("/api/ecritures"); recu = maintenant(); }
    catch { suivi = null; }                     // le programme ne répond plus : la page le dit déjà ailleurs
    finally { demande = false; }
    if (encore) { encore = false; return suivre(); }
    if (suivi?.actions.length && !depart) depart = maintenant() - suivi.ecoule * 1000;     // reprises d'une ouverture précédente
    for (const a of actions()) vues.add(a.id);
    if (!active() && depart) terminer();
    peindre();
    if ((suivi?.refus.length || 0) !== refusees) {
      dessinerBandeaux();
      if (suivi?.refus.length > refusees) charger();
    } else if (ouverture && suivi?.actions.length && !parties.size) charger();      // reprises : à montrer aussi
    if (active() || suivi?.ouverture) prochaine = setTimeout(suivre, SUIVRE);
  }

  function terminer() {
    if (reussies || vues.size > parties.size) {
      finie = { nombre: Math.max(reussies, vues.size), duree: (maintenant() - depart) / 1000 };
      setTimeout(() => { finie = null; peindre(); }, FAIT);
      window.dispatchEvent(new Event("classeurs-a-jour"));
    }
    depart = reussies = part = compte = 0;
    vues.clear();
    ouverte = false;
  }

  /** Le nom de ce que touche une demande, en attendant celui que donnera le programme. */
  function sujet({ boite, tube, appareil, nom } = {}) {
    return etat?.boites?.[boite]?.contenu || etat?.tubes?.[tube]?.nom || etat?.appareils?.find?.((a) => a.id === appareil)?.nom
      || (typeof nom === "string" ? nom : "");
  }

  /** Une demande part. Rend de quoi dire qu'elle est arrivée (vrai si elle a changé quelque chose). */
  function partie(id, action, parametres) {
    parties.set(id, { id, action, titre: sujet(parametres) });
    depart ||= maintenant();
    finie = null;
    suivre();
    return (reussie) => {
      parties.delete(id);
      if (reussie) reussies++; else vues.delete(id);
      suivre();
    };
  }

  /** L'état affiché date de la dernière ouverture : le vrai est en route. */
  function relecture(promesse) {
    lecture = maintenant();
    peindre();
    return promesse.finally(() => {
      localStorage.setItem(DUREE_LECTURE, ((maintenant() - lecture) / 1000).toFixed(1));
      lecture = part = 0;
      peindre();
    });
  }

  // --- La barre

  function contenu() {
    if (finie) return { classe: "fait", titre: finie.nombre > 1 ? `${finie.nombre} actions enregistrées` : "Enregistré",
      temps: `en ${duree(finie.duree)}`, part: 1 };
    const [ecoule, reste] = temps(), liste = actions(), n = liste.length;
    if (!lecture && !n) return null;
    if (suivi?.blocage && !lecture) return { classe: "bloque", titre: suivi.blocage.message, part, liste,
      temps: n > 1 ? `${n} actions à l'abri, en attente` : "Action à l'abri, en attente" };
    const cible = reste === null ? 0 : ecoule / (ecoule + reste || 1);
    // La barre ne recule que si une action s'ajoute, ou si l'estimation était vraiment fausse.
    part = Math.min(.97, n > compte || cible < part - .2 ? cible : Math.max(part, cible));
    compte = n;
    return {
      classe: reste === null ? "en-cours inconnu" : "en-cours", part, liste,
      titre: lecture ? "Dernier état connu, relecture du serveur" : suivi?.attend ? `En attente de ${suivi.attend}, qui enregistre aussi`
        : n > 1 ? `${n} actions en cours d'enregistrement` : `Enregistrement : ${nommer(liste[0])}`,
      temps: `depuis ${duree(ecoule)}` + (reste === null ? "" : reste < 1 ? " · presque fini" : ` · encore ${duree(reste)}`),
    };
  }

  const barre = () => h("div", { class: "te-barre", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100 }, h("i", {}));
  function remplir(zone, c) {
    const ecrire = (selecteur, texte) => { const x = zone.querySelector(selecteur); if (x && x.textContent !== texte) x.textContent = texte; };
    ecrire(".te-titre", traduire(c.titre));
    ecrire(".te-temps", c.temps.split(" · ").map(traduire).join(" · "));
    const b = zone.querySelector(".te-barre");
    b.firstChild.style.width = `${(c.part * 100).toFixed(1)}%`;
    b.setAttribute("aria-valuenow", Math.round(c.part * 100));
    b.setAttribute("aria-valuetext", zone.querySelector(".te-temps").textContent);
  }

  function peindre() {
    const t = $("temoin-ecriture"), c = contenu();
    if (!t.firstChild) t.append(
      h("button", { type: "button", class: "te-tete", "aria-expanded": "false", onclick: () => { ouverte = !ouverte; peindre(); } },
        h("span", { class: "te-signe", "aria-hidden": "true" }), h("span", { class: "te-titre", role: "status" }), h("span", { class: "te-temps" })),
      barre(), h("div", { class: "te-detail" }));
    t.hidden = !c;
    clearTimeout(peintre);
    if (fermeture) peindreFermeture(c);
    if (!c) { montree = ""; return; }
    t.className = c.classe;
    remplir(t, c);
    const montrer = ouverte && Boolean(c.liste?.length), tete = t.querySelector(".te-tete"), detail = t.querySelector(".te-detail");
    tete.disabled = !c.liste?.length;
    tete.setAttribute("aria-expanded", String(montrer));
    detail.hidden = !montrer;
    const lignes = montrer ? c.liste.slice(0, 12).map((a) => [nommer(a), traduire(a.en_route ? "dans Excel…"
      : parties.has(a.id) && !suivi?.actions.some((x) => x.id === a.id) ? "envoi…" : "à l'abri"), a.en_route ? "ecrit" : null]) : [];
    // Refait seulement s'il change : un bouton remplacé sous la souris perdrait le clic.
    const vu = JSON.stringify([c.classe, lignes, c.liste?.length, parties.size]);
    if (vu === montree) { peintre = c.classe === "fait" ? 0 : setTimeout(peindre, PEINDRE); return; }
    montree = vu;
    if (montrer) detail.replaceChildren(
      h("ul", {}, lignes.map(([nom, ou, classe]) => h("li", { class: classe }, nom, h("small", {}, ou)))),
      c.liste.length > 12 ? h("p", {}, `+ ${c.liste.length - 12}`) : "",
      parties.size ? "" : h("p", {}, "Les actions sont déjà à l'abri sur le serveur. Les fichiers Excel se mettent à jour ensuite, plusieurs à la fois."),
      h("button", { type: "button", class: "te-maintenant", onclick: () => { ouverte = false; maintenantMeme(); } }, "Mettre à jour maintenant"));
    // Les messages passagers se posent juste au-dessus.
    document.documentElement.style.setProperty("--temoin", `${Math.round(innerHeight - t.getBoundingClientRect().top + 10)}px`);
    if (c.classe !== "fait") peintre = setTimeout(peindre, PEINDRE);
  }

  async function maintenantMeme() {
    try { suivi = await appel("/api/ecritures", { action: "maintenant" }); recu = maintenant(); } catch { /* la barre suivra */ }
    suivre();
  }

  /** Actions que l'inventaire, changé entre-temps, n'a pas permis de refaire : montrées jusqu'à ce qu'on les ait vues. */
  function bandeau() {
    if (!suivi?.refus.length) return null;
    return h("div", { class: "bandeau", role: "alert" },
      h("strong", {}, "Ces actions n'ont pas été enregistrées, car l'inventaire a changé entre-temps :"),
      h("ul", {}, suivi.refus.slice(0, 20).map((r) => h("li", {}, `${nommer(r)} (${new Date(r.quand).toLocaleString(langueCryo)}) : ${traduire(r.raison)}`))),
      h("button", { class: "principal", onclick: async () => {
        try { suivi = await appel("/api/ecritures", { action: "vu" }); recu = maintenant(); dessinerBandeaux(); }
        catch (e) { message(e.message, true); }
      } }, "J'ai compris"));
  }

  // --- Fermer la fenêtre de l'application (fenetre_mac.py). Dans un navigateur, le programme finit seul, page fermée.

  const dire = (quoi) => window.webkit?.messageHandlers?.cryotheque?.postMessage(JSON.stringify(quoi));
  function avantFermeture() {
    if (!active() || fermeture) return dire({ fermer: true });      // rien en cours, ou fermeture demandée une seconde fois
    dire({ attend: true });
    fermeture = h("dialog", { class: "te-fermeture", "aria-label": traduire("Cryothèque finit d'enregistrer") },
      h("h3", {}, "Cryothèque finit d'enregistrer"), h("p", { class: "te-titre" }), barre(), h("p", { class: "te-temps" }),
      h("p", { class: "te-note" }, "La fenêtre se fermera toute seule. Vous pouvez aussi la fermer tout de suite : vos actions sont à l'abri, et l'enregistrement se terminera sans elle."),
      h("div", { class: "actions" },
        h("button", { type: "button", onclick: () => dire({ fermer: true }) }, "Fermer tout de suite"),
        h("button", { type: "button", onclick: () => fermeture.close() }, "Rester")));
    fermeture.onclose = () => { fermeture?.remove(); fermeture = null; };
    document.body.append(fermeture);
    fermeture.showModal();
    maintenantMeme();
  }
  function peindreFermeture(c) {
    if (c && c.classe !== "fait") return remplir(fermeture, c);
    fermeture.onclose = null;
    fermeture = null;       // tout est dans les classeurs
    dire({ fermer: true });
  }

  // Une demande qui n'est pas encore arrivée au programme se perdrait avec la page. En tournée, elle est notée d'abord.
  addEventListener("beforeunload", (e) => { if (parties.size && !window.CryoTournee) e.preventDefault(); });

  return { partie, relecture, suivre, bandeau, avantFermeture, active };
})();
CryoEcritures.suivre();     // des actions d'une ouverture précédente sont peut-être en train d'être reprises
