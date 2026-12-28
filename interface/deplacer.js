/* Déplacer une pièce entière avec son contenu (rack, tiroir, étage, canister) ou ranger les appareils d'une
 * salle. Une pièce est décrite par { piece, appareil, … } ; la vue 2D et la vue 3D partagent ces règles, et le
 * serveur (programme/deplacements.py) garde le dernier mot. */
window.Pieces = (() => {
  const appareilDe = (id) => etat.appareils.find((a) => a.id === id);
  const rackDe = (p) => appareilDe(p.appareil)?.racks.find((r) => (p.id ? r.id === p.id : r.etage === p.etage && r.position === p.position));
  const famille = (a) => (a.genre === "azote" ? "azote" : ["frigo", "combine"].includes(a.allure) ? "frigo" : a.genre);
  const facade = (p) => p.rack === undefined;

  /** Adresse qui désigne la pièce pour le serveur. */
  function adresse(p) {
    const nom = appareilDe(p.appareil)?.nom;
    if (p.piece === "rack") return p.id || `${nom}-${p.etage}-${p.position}`;
    if (p.piece === "etage") return `${nom}-${p.etage}`;
    return facade(p) ? `${nom}-${p.tiroir}` : `${nom}-${p.etage}-${p.rack}-${p.tiroir}`;
  }

  function nom(p) {
    const a = appareilDe(p.appareil);
    if (p.piece === "appareil") return a.nom;
    if (p.piece === "rack") return termeFourni(rackDe(p)?.nom || "");
    if (p.piece === "etage") {
      const e = a.etages.find((x) => x.numero === p.etage);
      return e?.nom || `${traduire(a.genre === "azote" ? "Canister" : "Étage")} ${p.etage}`;
    }
    const t = facade(p) && (a.rangees_tiroirs || []).flat().find((x) => x.numero === p.tiroir);
    return t?.nom || `${traduire(t?.etagere && !t.bac ? "Étagère" : "Tiroir")} ${p.tiroir}`;
  }

  /** Ce que ferait `source` lâchée sur `cible` : { action, parametres, texte }, ou null si c'est impossible. */
  function essayer(source, cible) {
    if (!source || !cible || source.piece !== cible.piece) return null;
    const a = appareilDe(source.appareil), b = appareilDe(cible.appareil);
    if (!a || !b) return null;
    if (source.piece === "appareil") {
      if (a === b) return null;
      const liste = salle(), apres = liste.indexOf(b.id) > liste.indexOf(a.id);
      return { action: "ordonner_appareils", parametres: { ordre: ordre(a.id, b.id) },
        texte: `${traduire(apres ? "Placer après" : "Placer avant")} ${b.nom}` };
    }
    if (adresse(source) === adresse(cible) || famille(a) !== famille(b)) return null;
    const echange = `${traduire("Échanger avec")} ${nom(cible)}`;
    if (source.piece === "rack") {
      const r = rackDe(source), autre = rackDe(cible);
      if (!r?.id || r === autre || (famille(a) === "frigo" && r.gabarit !== autre?.gabarit)) return null;
      return { action: "deplacer_rack", parametres: { rack: r.id, vers: autre?.id || adresse(cible) },
        texte: autre ? echange : `${traduire("Déposer en")} ${b.nom}-${cible.etage}-${cible.position}` };
    }
    if (source.piece === "etage") {
      if (a !== b && a.genre !== "azote") return null;
      if (a.allure === "paillasse" && [source.etage, cible.etage].includes(1)) return null;   // le plan de travail
      return { action: "echanger_etages", parametres: { etage: adresse(source), avec: adresse(cible) }, texte: echange };
    }
    if (facade(source) !== facade(cible)) return null;
    const places = (p) => rackDe({ appareil: p.appareil, etage: p.etage, position: p.rack })?.tiroirs[p.tiroir - 1];
    if (!facade(source) && places(source) !== places(cible)) return null;
    return { action: "echanger_tiroirs", parametres: { tiroir: adresse(source), avec: adresse(cible) }, texte: echange };
  }

  function deposer(source, cible) {
    const e = essayer(source, cible);
    return e ? agir(e.action, e.parametres) : null;
  }

  /** Appareils de la salle affichée, dans l'ordre. */
  const salle = () => etat.appareils.filter(dansSalleCourante).map((a) => a.id);
  /** L'ordre de la salle une fois l'appareil passé à la place de l'autre. */
  function ordre(id, place) {
    const liste = salle(), i = liste.indexOf(place);
    const reste = liste.filter((x) => x !== id);
    reste.splice(i, 0, id);
    return reste;
  }
  /** Décale un appareil d'un cran dans sa salle ; null s'il est déjà au bout. */
  function voisin(id, pas) {
    const liste = salle();
    return liste[liste.indexOf(id) + pas] || null;
  }
  const decaler = (id, pas) => deposer({ piece: "appareil", appareil: id }, { piece: "appareil", appareil: voisin(id, pas) });

  return { essayer, deposer, voisin, decaler, nom };
})();
