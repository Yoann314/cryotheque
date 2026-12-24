"use strict";
// « Écrire à l'auteur » : un problème ou une idée. GitHub s'ouvre avec le message déjà prêt ; c'est la personne qui l'envoie.
(() => {
  const SORTES = [
    ["probleme", "Un problème", "Quelque chose ne marche pas ou s'affiche mal.", "Que faisiez-vous, et que s'est-il passé ?", "M12 8v5M12 16.5v.5M10.3 3.9 2.6 17.2A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0Z"],
    ["idee", "Une idée", "Une fonction qui vous manque.", "Que voudriez-vous pouvoir faire ?", "M9 18h6M10 21h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-.7.6-1 1.2-1 2.5h-5c0-1.3-.3-1.9-1-2.5Z"],
  ];
  const LIEN_MAX = 7000;       // GitHub refuse une adresse trop longue
  const brouillon = { sorte: "probleme", texte: "", details: true };
  let infos = null;

  const trait = (d) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS(svg.namespaceURI, "path");
    for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
    p.setAttribute("d", d); svg.append(p);
    return svg;
  };
  const navigateur = () => (navigator.userAgent.match(/(Edg|Firefox|Chrome|Version)\/(\d+)/) || []).slice(1).join(" ")
    .replace("Edg", "Edge").replace("Version", "Safari");
  const details = () => ["Cryothèque " + (infos?.version || "?"), infos?.systeme, navigateur(), langueCryo].filter(Boolean).join(" · ");
  const corps = () => brouillon.texte.trim() + (brouillon.details ? `\n\n---\n${details()}` : "");

  /** Adresse de la page GitHub, message écrit. Un texte trop long y est coupé : le presse-papiers le porte en entier. */
  function lienPublic() {
    const titre = brouillon.texte.trim().split("\n")[0].slice(0, 90);
    let texte = corps(), lien;
    do {
      lien = `${infos.depot}/issues/new?${new URLSearchParams({ title: `${traduire(SORTES.find(([s]) => s === brouillon.sorte)[1])} : ${titre}`, body: texte })}`;
      texte = `${[...texte].slice(0, Math.floor([...texte].length * .8)).join("")}…`;
    } while (lien.length > LIEN_MAX);
    return lien;
  }

  async function copier() {
    try { await navigator.clipboard.writeText(corps()); return true; } catch { return false; }
  }

  function ouvrir() {
    const d = $("dialogue");
    const fermer = () => { d.close(); d.classList.remove("dialogue-avis"); };
    const zone = h("textarea", { rows: 6, maxlength: 6000, "aria-label": "Votre message", value: brouillon.texte,
      oninput: (e) => { brouillon.texte = e.target.value; montrerEnvoi(); } });
    const envoi = h("div", { class: "avis-envoi" });
    const vide = () => !brouillon.texte.trim() || !infos || null;
    const partir = (prive) => {
      const copie = copier();
      window.open(prive ? `${infos.depot}/security/advisories/new` : lienPublic(), "_blank", "noopener");
      if (prive) copie.then((ok) => message(ok ? "Message copié. Collez-le dans la page GitHub qui vient de s'ouvrir." : "Recopiez votre message dans la page GitHub qui vient de s'ouvrir.", !ok));
      if (!prive) fermer();
    };
    const montrerEnvoi = () => envoi.replaceChildren(...[
      infos?.prive ? h("button", { type: "button", class: "principal", disabled: vide(), onclick: () => partir(true) }, "Envoyer en privé") : null,
      h("button", { type: "button", class: infos?.prive ? null : "principal", disabled: vide(), onclick: () => partir(false) }, "Écrire sur GitHub"),
      h("button", { type: "button", class: "discret", disabled: vide(), onclick: async () => message(await copier() ? "Message copié." : "Le navigateur n'a pas permis la copie.") }, "Copier"),
      h("p", { class: "aide" }, infos?.prive
        ? "En privé : seul l'auteur le lit. Sur GitHub : tout le monde peut le lire et y répondre. Il faut un compte GitHub, gratuit."
        : "GitHub s'ouvre avec votre message déjà écrit : vérifiez, puis validez. Il est visible par tous et demande un compte GitHub, gratuit."),
    ].filter(Boolean));
    const precisions = h("small", {});
    const montrerDetails = () => { precisions.textContent = details(); };
    const sortes = SORTES.map(([valeur, titre, aide, invite, dessin]) => h("label", { class: "avis-sorte" },
      h("input", { type: "radio", name: "avis-sorte", value: valeur, checked: brouillon.sorte === valeur || null,
        onchange: () => { brouillon.sorte = valeur; zone.placeholder = traduire(invite); zone.focus(); } }),
      trait(dessin), h("strong", {}, titre), h("small", {}, aide)));
    zone.placeholder = traduire(SORTES.find(([s]) => s === brouillon.sorte)[3]);
    d.classList.add("dialogue-avis");
    d.replaceChildren(h("h3", {}, "Écrire à l'auteur"),
      h("div", { class: "avis-sortes", role: "radiogroup", "aria-label": "Votre message" }, sortes), zone,
      h("label", { class: "avis-details" },
        h("input", { type: "checkbox", checked: brouillon.details || null, onchange: (e) => { brouillon.details = e.target.checked; } }),
        h("span", {}, "Joindre la version et le système", precisions, h("small", {}, "Rien de votre inventaire n'est envoyé."))),
      envoi, h("button", { type: "button", class: "avis-fermer", "aria-label": "Fermer", onclick: fermer }, texteBrut("×")));
    d.oncancel = () => d.classList.remove("dialogue-avis");
    montrerEnvoi(); montrerDetails();
    d.showModal(); zone.focus();
    appel("/api/avis").then((r) => { infos = r; montrerEnvoi(); montrerDetails(); }).catch((e) => message(e.message, true));
  }

  window.CryoAvis = { ouvrir };
  $("ecrire-auteur").addEventListener("click", ouvrir);
})();
