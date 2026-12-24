"use strict";

/* Les petits tubes rangés dans un Falcon : un carré par tube, à la couleur de son bouchon, comme dans Excel.
 * On en touche un ou plusieurs, puis on les prend (« Sortir ») ou on les remet. Le même panneau sert à la
 * fiche de l'ordinateur, à la 3D et au téléphone. */
(() => {
  const T = () => window.CryoTableauBoite;
  let choix = { falcon: null, ids: new Set() }, trouves = new Map();

  /** Un petit tube trouvé par la recherche : son Falcon s'ouvrira avec lui déjà choisi. */
  function retenir(tubes) {
    trouves = new Map(tubes.filter((t) => t.microtubes?.length).map((t) => [t.id, t.microtubes.map((m) => m.id)]));
    if (trouves.has(choix.falcon)) choix.falcon = null;
  }
  const choisis = (t) => (choix.falcon === t.id ? choix.ids : (choix = { falcon: t.id, ids: new Set(trouves.get(t.id)) }).ids);
  const redessiner = (t) => document.querySelectorAll(`.petits-tubes[data-falcon="${CSS.escape(t.id)}"]`)
    .forEach((x) => x.replaceWith(panneau(etat.tubes[t.id] || t) || ""));

  /** Une seule action du serveur, tube par tube : deux personnes peuvent servir dans le même Falcon. */
  const modifier = (t, modifications, ajouts = []) => agir("modifier_microtubes", { tube: t.id, modifications, ajouts });
  const poser = (t, ids, statut) => modifier(t, ids.map((microtube) => ({ microtube, statut })));

  /** Touché dans la 3D ou dans le panneau. */
  function choisir(t, id) {
    const ids = choisis(t);
    if (!ids.delete(id)) ids.add(id);
    redessiner(t);
  }

  function carre(t, m, i, ids) {
    const teinte = teinteBouchon(m.bouchon) || "", sorti = m.statut === "sorti";
    return h("button", { type: "button", class: `petit-tube${sorti ? " est-sorti" : ""}`, "aria-pressed": String(ids.has(m.id)),
      style: teinte ? `--teinte:${teinte};--encre-teinte:${contrasteCouleur(teinte)}` : null,
      title: texteBrut([m.nom, sorti ? traduire("Sorti") : "", ...(m.tags || [])].filter(Boolean).join(" · ")),
      onclick: () => choisir(t, m.id) },
      h("small", { "aria-hidden": "true" }, String(i + 1)), h("span", {}, texteBrut(m.nom || "—")),
      sorti ? h("em", {}, "Sorti") : null);
  }

  /** Le tube choisi seul se lit en entier : nom, tags, variables. */
  function detail(m) {
    const bibliotheque = etat.configuration?.bibliotheque_variables || {};
    const lignes = Object.entries(m.champs || {}).filter(([, v]) => String(v ?? "").trim())
      .map(([cle, v]) => `${termeFourni(bibliotheque[cle]?.libelle || cle)} : ${v}`);
    return h("div", { class: "petits-tubes-detail" }, h("strong", {}, texteBrut(m.nom)),
      m.tags?.length ? h("span", { class: "tags-tube" }, m.tags.map((nom) => puce(nom))) : null,
      lignes.length ? h("small", {}, texteBrut(lignes.join(" · "))) : null);
  }

  function panneau(t) {
    const liste = T()?.microtubes(t) || [];
    if (!liste.length) return null;
    const ids = choisis(t), actuels = liste.filter((m) => ids.has(m.id));
    for (const id of ids) if (!liste.some((m) => m.id === id)) ids.delete(id);
    const dedans = actuels.filter((m) => m.statut !== "sorti"), dehors = actuels.filter((m) => m.statut === "sorti");
    const sortis = liste.filter((m) => m.statut === "sorti").length;
    const fini = (r) => { if (r) { ids.clear(); redessiner(t); } };
    const compte = (n) => (actuels.length > 1 || n > 1 ? ` (${n})` : "");
    return h("section", { class: "petits-tubes", "data-falcon": t.id, "aria-label": "Microtubes du Falcon" },
      h("div", { class: "petits-tubes-titre" },
        h("strong", {}, `${liste.length} ${traduire("microtubes")}`),
        sortis ? h("span", { class: "badge-sorti" }, `${sortis} ${traduire("sortis")}`) : null,
        h("button", { type: "button", class: "lien", onclick: () => {
          if (ids.size === liste.length) ids.clear(); else liste.forEach((m) => ids.add(m.id));
          redessiner(t);
        } }, ids.size === liste.length ? "Tout désélectionner" : "Tout sélectionner")),
      h("div", { class: "petits-tubes-grille", role: "group" }, liste.map((m, i) => carre(t, m, i, ids))),
      actuels.length === 1 ? detail(actuels[0]) : null,
      actuels.length ? h("div", { class: "petits-tubes-gestes" },
        dedans.length ? h("button", { type: "button", class: "petit-sortir", onclick: async () => fini(await poser(t, dedans.map((m) => m.id), "sorti")) },
          iconeInterface("📤"), h("span", {}, traduire("Sortir") + compte(dedans.length))) : null,
        dehors.length ? h("button", { type: "button", class: "petit-remettre", onclick: async () => fini(await poser(t, dehors.map((m) => m.id), "present")) },
          iconeInterface("📥"), h("span", {}, traduire("Remettre") + compte(dehors.length))) : null,
        h("button", { type: "button", class: "discret", onclick: () => CryoEtiquettes.ouvrir({ boite: t.boite, quoi: "petits", tubes: actuels.map((m) => `${t.id}/${m.id}`) }) },
          iconeInterface("🎫"), h("span", {}, "Étiquettes")),
        h("button", { type: "button", class: "discret", onclick: async () => {
          if (await confirmer("Retirer ce microtube du Falcon ?", actuels.map((m) => m.nom), "Retirer"))
            fini(await modifier(t, actuels.map((m) => ({ microtube: m.id, retirer: true }))));
        } }, "Retirer du Falcon"))
        : h("p", { class: "aide" }, "Touchez un ou plusieurs tubes pour les prendre."));
  }

  window.PetitsTubes = Object.freeze({ panneau, choisir, retenir, modifier, poser, choisis: (t) => [...choisis(t)] });
})();
