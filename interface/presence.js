"use strict";

/* Qui regarde ou modifie quoi en ce moment : les initiales des collègues sur l'appareil et la boîte où ils sont, et une
   ligne en haut de la boîte ouverte. Une information, jamais un verrou. Le signe de vie de la page porte tout. */
window.CryoPresence = (() => {
  const PAGE = Math.random().toString(36).slice(2), CLE_DISCRET = "cryotheque-presence-discrete";
  const AU_CALME = 20000, A_PLUSIEURS = 10000, APRES_UN_GESTE = 5000, MODIFIE = 120000, ABSENT = 600000;
  const COULEURS = ["#1f5f99", "#8a4b08", "#6b3fa0", "#0f766e", "#a3195b", "#3f6212", "#9a3412", "#334e9e"];
  let autres = [], dit = "", touchee = { boite: null, quand: -Infinity }, minuterie = null, envoi = 0;
  const maintenant = () => performance.now();

  const discret = () => localStorage.getItem(CLE_DISCRET) === "oui";

  function initiales(nom) {
    const mots = nom.trim().split(/[\s._-]+/).filter(Boolean);
    return (mots.length > 1 ? [...mots[0]][0] + [...mots.at(-1)][0] : [...(mots[0] || "?")].slice(0, 2).join("")).toLocaleUpperCase();
  }
  const couleur = (nom) => COULEURS[[...nom].reduce((n, c) => (n * 31 + c.codePointAt(0)) >>> 0, 7) % COULEURS.length];

  function phrase(p, boite) {
    const b = boite && etat?.boites?.[p.boite];
    const geste = traduire(p.modifie ? "{nom} modifie" : "{nom} regarde").replace("{nom}", p.nom);
    return b ? `${geste} · ${b.contenu}` : geste;
  }

  function pastilles(tous) {
    const gens = tous.filter((p, i) => tous.findIndex((x) => x.nom === p.nom) === i);      // une personne sur deux ordinateurs
    const boite = h("span", { class: "presence", role: "img", title: texteBrut(gens.map((p) => phrase(p, true)).join("\n")),
      "aria-label": texteBrut(gens.map((p) => phrase(p, true)).join(", ")) });
    gens.slice(0, 3).forEach((p) => boite.append(h("i", { class: p.modifie ? "modifie" : null, style: `--qui:${couleur(p.nom)}` }, texteBrut(initiales(p.nom)))));
    if (gens.length > 3) boite.append(h("i", { class: "reste" }, texteBrut(`+${gens.length - 3}`)));
    return boite;
  }

  /** Après chaque dessin, et quand quelqu'un arrive, part ou change de place. */
  function poser() {
    document.querySelectorAll(".presence, .presence-avis").forEach((el) => el.remove());
    if (!autres.length || typeof etat === "undefined" || !etat) return;
    const par = (cle) => autres.reduce((m, p) => p[cle] ? m.set(p[cle], [...(m.get(p[cle]) || []), p]) : m, new Map());
    const appareils = par("appareil"), boites = par("boite");
    for (const el of document.querySelectorAll("#appareils [data-appareil], #vue [data-presence]")) {
      const gens = appareils.get(el.dataset.appareil || el.dataset.presence);
      if (gens) el.append(pastilles(gens));
    }
    if (boites.size) for (const el of document.querySelectorAll('#vue [data-glisse*="boite"]')) {
      let o = null;
      try { o = JSON.parse(el.dataset.glisse); } catch { continue; }
      if (o.type === "boite" && boites.has(o.id)) el.append(pastilles(boites.get(o.id)));
    }
    const ici = ui.boite && boites.get(ui.boite), entete = document.querySelector("#fiche .boite-entete, #fiche .tel-entete");
    if (ici && entete) entete.after(...ici.slice(0, 3).map((p) => h("div", { class: `presence-avis${p.modifie ? " modifie" : ""}`, role: "status" },
      h("i", { style: `--qui:${couleur(p.nom)}`, "aria-hidden": "true" }, texteBrut(initiales(p.nom))),
      h("span", {}, texteBrut(traduire(p.modifie ? "{nom} modifie cette boîte en ce moment" : "{nom} regarde aussi cette boîte").replace("{nom}", p.nom))))));
  }

  function ou() {
    // Une page oubliée ouverte ne regarde rien.
    if (typeof etat === "undefined" || !etat || discret() || document.visibilityState !== "visible" || CryoSaisies.tranquille(ABSENT)) return {};
    const boite = ui.boite && etat.boites[ui.boite] ? ui.boite : null, appareil = boite ? etat.boites[boite].appareil : ui.appareil;
    if (!appareil) return {};
    return { appareil, ...(boite ? { boite } : {}), ...(touchee.boite === (boite || appareil) && maintenant() - touchee.quand < MODIFIE ? { modifie: "1" } : {}) };
  }

  async function battre() {
    clearTimeout(minuterie);
    const numero = ++envoi, place = ou(), nouvelle = dit !== JSON.stringify(place);
    dit = JSON.stringify(place);
    try {
      const r = await fetch(`/api/battement?${new URLSearchParams({ page: PAGE, ...place, ...(discret() ? { discret: "1" } : {}) })}`,
        { headers: { "X-Cryotheque": jeton } });
      const recu = r.ok ? (await r.json()).autres || [] : [];
      if (numero === envoi && JSON.stringify(recu) !== JSON.stringify(autres)) { autres = recu; poser(); }
    } catch { /* programme arrêté ou réseau coupé : le prochain signe de vie le dira */ }
    if (numero === envoi) programmer(nouvelle && !document.hidden ? APRES_UN_GESTE : autres.length ? A_PLUSIEURS : AU_CALME);
  }
  function programmer(delai) { clearTimeout(minuterie); minuterie = setTimeout(battre, delai); }

  /** L'écran vient d'être redessiné : si la personne a changé de place, les collègues l'apprennent sans attendre. */
  function suivre() {
    if (autres.length) poser();
    if (JSON.stringify(ou()) !== dit) programmer(1200);
  }
  function modifier() {
    if (typeof ui === "undefined" || !(ui.boite || ui.appareil)) return;
    touchee = { boite: ui.boite || ui.appareil, quand: maintenant() };
    if (JSON.stringify(ou()) !== dit) programmer(1200);
  }

  document.getElementById("fiche")?.addEventListener("input", modifier);
  document.addEventListener("visibilitychange", () => programmer(document.hidden ? 0 : 800));
  const reglage = document.getElementById("presence-visible");
  if (reglage) {
    reglage.value = discret() ? "non" : "oui";
    reglage.parentElement.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(reglage.options[i].selected)));
    reglage.addEventListener("change", () => { localStorage.setItem(CLE_DISCRET, reglage.value === "non" ? "oui" : "non"); battre(); });
  }
  programmer(3000);
  return { suivre, modifier, poser };
})();
