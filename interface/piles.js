/* Boîtes et objets empilés : ce qui repose sur quoi, ce qui tient où, et l'effet d'un déplacement montré
 * avant la réponse du serveur. Mêmes règles que programme/piles.py : rien ne flotte jamais. */
window.Piles = (() => {
  const niveauObjet = (o) => Number(o.champs?.niveau) || 0;
  const cases = (x, dc = 0, dr = 0) => {
    const res = [];
    for (let c = 0; c < x.largeur; c++) for (let r = 0; r < x.profondeur; r++) res.push(`${x.colonne + c + dc},${x.rangee + r + dr}`);
    return res;
  };
  const touche = (a, b) => a.colonne < b.colonne + b.largeur && b.colonne < a.colonne + a.largeur
    && a.rangee < b.rangee + b.profondeur && b.rangee < a.rangee + a.profondeur;
  const lireCle = (cle) => { const i = cle.lastIndexOf(":"); return [cle.slice(0, i), Number(cle.slice(i + 1))]; };

  /** Ce que porte une étagère (« appareil:plateau »), du bas vers le haut. */
  function elements(e, cle) {
    const p = e.plateaux_objets?.[cle], [appareil, plateau] = lireCle(cle);
    if (!p) return [];
    return [...(p.boites || []).map(([colonne, rangee, niveau, id]) => ({ type: "boite", id, colonne, rangee, niveau, largeur: 1, profondeur: 1 })),
      ...Object.values(e.objets_poses || {}).filter((o) => o.appareil === appareil && o.plateau === plateau)
        .map((o) => ({ type: "objet_pose", id: o.id, colonne: o.colonne, rangee: o.rangee, niveau: niveauObjet(o),
          largeur: o.largeur, profondeur: o.profondeur }))].sort((a, b) => a.niveau - b.niveau);
  }

  /** L'étagère qui porte une boîte ou un objet, et sa place dessus ; null s'il n'est pas sur une étagère. */
  function trouver(e, id) {
    const o = e.objets_poses?.[id];
    const cle = o ? `${o.appareil}:${o.plateau}`
      : Object.keys(e.plateaux_objets || {}).find((k) => e.plateaux_objets[k].boites?.some((b) => b[3] === id));
    const element = cle && elements(e, cle).find((x) => x.id === id);
    return element ? { cle, element } : null;
  }

  /** Ce qui repose sur un élément, en cascade, du bas vers le haut (sans lui). */
  function dessus(e, id) {
    const ici = trouver(e, id);
    if (!ici) return [];
    const tous = elements(e, ici.cle), pile = [ici.element];
    for (const porteur of pile) for (const x of tous)
      if (x.niveau === porteur.niveau + 1 && touche(x, porteur) && !pile.some((y) => y.id === x.id)) pile.push(x);
    return pile.slice(1).sort((a, b) => a.niveau - b.niveau);
  }

  /** Fait descendre ce qui ne repose sur rien. */
  function tasser(liste) {
    const hauteurs = new Map();
    return [...liste].sort((a, b) => a.niveau - b.niveau).map((x) => {
      const niveau = Math.max(0, ...cases(x).map((c) => hauteurs.get(c) || 0));
      for (const c of cases(x)) hauteurs.set(c, niveau + 1);
      return { ...x, niveau };
    });
  }

  /**
   * Où se poserait un élément (`quoi.id`) ou un nouvel objet (`quoi.type`) lâché sur la case `c`
   * {appareil, plateau, colonne, rangee} : au-dessus de ce qui s'y trouve. null s'il n'y tient pas.
   */
  function essayer(e, c, quoi) {
    const cle = `${c.appareil}:${c.plateau}`, p = e.plateaux_objets?.[cle];
    if (!p) return null;
    const source = quoi.id ? trouver(e, quoi.id) : null;
    const taille = quoi.type ? e.catalogue_objets?.[quoi.type]?.encombrement : null;
    if (quoi.type && !taille) return null;
    const element = source?.element || { type: quoi.type ? "objet_pose" : "boite", id: quoi.id || null, colonne: c.colonne, rangee: c.rangee,
      niveau: 0, largeur: taille?.largeur || 1, profondeur: taille?.profondeur || 1 };
    const groupe = [element, ...(source && quoi.avecDessus ? dessus(e, quoi.id) : [])], ids = new Set(groupe.map((x) => x.id));
    const reste = tasser(elements(e, cle).filter((x) => !ids.has(x.id)));
    const dc = c.colonne - element.colonne, dr = c.rangee - element.rangee;
    const but = new Set(cases(element, dc, dr));
    const niveau = Math.max(0, ...reste.filter((x) => cases(x).some((k) => but.has(k))).map((x) => x.niveau + 1));
    const arrives = groupe.map((x) => ({ ...x, colonne: x.colonne + dc, rangee: x.rangee + dr, niveau: x.niveau - element.niveau + niveau }));
    for (const x of arrives) {
      if (x.colonne < 1 || x.rangee < 1 || x.colonne + x.largeur - 1 > p.colonnes || x.rangee + x.profondeur - 1 > p.rangees) return null;
      if ((x.rangee + x.profondeur - 2) * p.colonnes + x.colonne + x.largeur - 1 > (p.places || Infinity)) return null;
      if (x.niveau >= (p.niveaux || 1)) return null;
      if (reste.some((y) => y.niveau === x.niveau && touche(x, y))) return null;
      const type = quoi.type || e.objets_poses?.[x.id]?.type;
      if (x.type === "objet_pose" && !p.compatibles.includes(type)) return null;
    }
    return { cle, source, reste, arrives, niveau };
  }

  /** Réécrit tout ce que l'état dit d'une étagère : cases au sol, couches du dessus, adresses, niveaux. */
  function ecrire(e, cle, liste) {
    const p = e.plateaux_objets[cle], [appareil, plateau] = lireCle(cle);
    const a = e.appareils.find((x) => x.id === appareil), prefixe = `${a.nom}-${plateau}-`;
    const sol = new Map();
    for (const bloc of a.blocs || []) for (const l of bloc.lignes) for (const g of l.groupes) for (const x of g)
      if (x?.adresse?.startsWith(prefixe) && /^\d+$/.test(x.adresse.slice(prefixe.length))) { sol.set(x.adresse, x); x.boite = null; }
    a.empiles = (a.empiles || []).filter((x) => !sol.has(x.sur));
    p.boites = []; p.occupees = [];
    for (const x of liste) {
      if (!x.niveau) for (const k of cases(x)) p.occupees.push(k.split(",").map(Number));
      if (x.type === "objet_pose") {
        const { niveau: _, ...champs } = e.objets_poses[x.id].champs || {};
        Object.assign(e.objets_poses[x.id], { appareil, plateau, colonne: x.colonne, rangee: x.rangee,
          champs: x.niveau ? { ...champs, niveau: x.niveau } : champs });
        continue;
      }
      const n = (x.rangee - 1) * p.colonnes + x.colonne, adresse = `${prefixe}${x.niveau * p.places + n}`;
      p.boites.push([x.colonne, x.rangee, x.niveau, x.id]);
      if (x.niveau) a.empiles.push({ adresse, boite: x.id, couche: x.niveau, sur: `${prefixe}${n}` });
      else if (sol.has(adresse)) sol.get(adresse).boite = x.id;
      Object.assign(e.boites[x.id], { adresse, appareil });
    }
  }

  /** Une pile libre (« rack » sans métal) : les boîtes d'une même colonne se resserrent vers le bas. */
  function tasserPilesLibres(e) {
    for (const a of e.appareils) for (const r of a.racks || []) {
      if (r.genre !== "pile") continue;
      const lignes = a.blocs?.[r.etage - 1]?.lignes || [], fond = Math.max(0, ...lignes.map((l) => l.groupes[r.position - 1]?.length || 0));
      for (let i = 0; i < fond; i++) {
        const colonne = lignes.map((l) => l.groupes[r.position - 1]?.[i]).filter(Boolean), boites = colonne.map((x) => x.boite).filter(Boolean);
        colonne.forEach((x, k) => {
          x.boite = boites[k] || null;
          if (x.boite) e.boites[x.boite].adresse = x.adresse;
        });
      }
    }
  }

  /** L'élément quitte son étagère (ou son tiroir) ; ce qu'il portait descend. */
  function quitter(e, id) {
    const source = trouver(e, id);
    if (source) return ecrire(e, source.cle, tasser(elements(e, source.cle).filter((x) => x.id !== id)));
    for (const a of e.appareils) for (const bloc of a.blocs || []) for (const l of bloc.lignes) for (const g of l.groupes)
      for (const x of g) if (x?.boite === id) x.boite = null;
    tasserPilesLibres(e);
  }

  /** Déplace un élément dans l'état affiché ; false s'il ne tient pas (le serveur dira pourquoi). */
  function deplacer(e, id, c, avecDessus = false) {
    const essai = essayer(e, c, { id, avecDessus });
    if (!essai) return false;
    const { cle, source, reste, arrives } = essai;
    if (!source) quitter(e, id);
    else if (source.cle !== cle) {
      const ids = new Set(arrives.map((x) => x.id));
      ecrire(e, source.cle, tasser(elements(e, source.cle).filter((x) => !ids.has(x.id))));
    }
    ecrire(e, cle, tasser([...reste, ...arrives]));
  }

  return { elements, trouver, dessus, essayer, deplacer, quitter, tasserPilesLibres };
})();
