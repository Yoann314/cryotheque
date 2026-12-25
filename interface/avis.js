"use strict";
// « Écrire à l'auteur » : un problème ou une idée. Le message part par mail, sans compte à créer ; à défaut, GitHub s'ouvre
// avec le message déjà prêt.
(() => {
  const SORTES = [
    ["probleme", "Un problème", "Quelque chose ne marche pas ou s'affiche mal.", "Que faisiez-vous, et que s'est-il passé ?", "M12 8v5M12 16.5v.5M10.3 3.9 2.6 17.2A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0Z"],
    ["idee", "Une idée", "Une fonction qui vous manque.", "Que voudriez-vous pouvoir faire ?", "M9 18h6M10 21h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-.7.6-1 1.2-1 2.5h-5c0-1.3-.3-1.9-1-2.5Z"],
  ];
  const LIEN_MAX = 7000;       // GitHub refuse une adresse trop longue
  const brouillon = { sorte: "probleme", texte: "", mail: "", details: true };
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

  const sujet = () => `${traduire(SORTES.find(([s]) => s === brouillon.sorte)[1])} : ${brouillon.texte.trim().split("\n")[0].slice(0, 90)}`;

  /** Le relais transmet le message à l'auteur ; il ne donne son adresse à personne. */
  async function envoyer() {
    const reponse = await fetch(infos.courrier.adresse, { method: "POST", signal: AbortSignal.timeout(25000),
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ access_key: infos.courrier.cle, from_name: "Cryothèque", subject: `Cryothèque · ${sujet()}`,
        message: corps(), ...(brouillon.mail ? { email: brouillon.mail } : {}) }) });
    if (!reponse.ok || !(await reponse.json()).success) throw new Error(String(reponse.status));
  }

  /** Adresse de la page GitHub, message écrit. Un texte trop long y est coupé : le presse-papiers le porte en entier. */
  function lienPublic() {
    let texte = corps(), lien;
    do {
      lien = `${infos.depot}/issues/new?${new URLSearchParams({ title: sujet(), body: texte })}`;
      texte = `${[...texte].slice(0, Math.floor([...texte].length * .8)).join("")}…`;
    } while (lien.length > LIEN_MAX);
    return lien;
  }

  async function copier() {
    try { await navigator.clipboard.writeText(corps()); return true; } catch { return false; }
  }

  /** sorte, texte : ce qui est déjà connu, par exemple l'erreur qui vient de s'afficher. */
  function ouvrir({ sorte, texte } = {}) {
    if (sorte) brouillon.sorte = sorte;
    if (texte && !brouillon.texte.includes(texte)) brouillon.texte = `${brouillon.texte.trim()}\n\n${texte}`.trimStart();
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
    const mail = h("input", { type: "email", autocomplete: "email", maxlength: 200, value: brouillon.mail, placeholder: "prenom@exemple.org",
      oninput: (e) => { brouillon.mail = e.target.value.trim(); } });
    const reponse = h("label", { class: "avis-reponse", hidden: true }, h("span", {}, "Votre mail, si vous voulez une réponse"), mail);
    const poster = async (bouton) => {
      if (!mail.reportValidity()) return;
      bouton.disabled = true;
      bouton.textContent = traduire("Envoi…");
      try { await envoyer(); }
      catch {
        montrerEnvoi();
        return message("Le message n'est pas parti. Vérifiez la connexion à Internet, puis réessayez.", true);
      }
      brouillon.texte = "";
      const fin = h("button", { type: "button", class: "principal", onclick: fermer }, "Fermer");
      d.replaceChildren(h("div", { class: "avis-parti", role: "status" }, trait("M4 12.5 9.5 18 20 6.5"), h("h3", {}, "Message envoyé, merci !"),
        h("p", {}, brouillon.mail ? "La réponse arrivera dans votre boîte mail." : "L'auteur l'a reçu par mail."), fin));
      fin.focus();
    };
    const montrerEnvoi = () => { reponse.hidden = !infos?.courrier; envoi.replaceChildren(...infos?.courrier ? [
      h("button", { type: "button", class: "principal", disabled: vide(), onclick: (e) => poster(e.currentTarget) }, "Envoyer"),
      h("button", { type: "button", class: "discret", disabled: vide(), onclick: () => partir(false) }, "Écrire plutôt sur GitHub"),
      h("p", { class: "aide" }, "Le message part par mail, sans compte à créer. Seul l'auteur le lit ; le service Web3Forms le transmet."),
    ] : [
      infos?.prive ? h("button", { type: "button", class: "principal", disabled: vide(), onclick: () => partir(true) }, "Envoyer en privé") : null,
      h("button", { type: "button", class: infos?.prive ? null : "principal", disabled: vide(), onclick: () => partir(false) }, "Écrire sur GitHub"),
      h("button", { type: "button", class: "discret", disabled: vide(), onclick: async () => message(await copier() ? "Message copié." : "Le navigateur n'a pas permis la copie.") }, "Copier"),
      h("p", { class: "aide" }, infos?.prive
        ? "En privé : seul l'auteur le lit. Sur GitHub : tout le monde peut le lire et y répondre. Il faut un compte GitHub, gratuit."
        : "GitHub s'ouvre avec votre message déjà écrit : vérifiez, puis validez. Il est visible par tous et demande un compte GitHub, gratuit."),
    ].filter(Boolean)); };
    const precisions = h("small", {});
    const montrerDetails = () => { precisions.textContent = details(); };
    const sortes = SORTES.map(([valeur, titre, aide, invite, dessin]) => h("label", { class: "avis-sorte" },
      h("input", { type: "radio", name: "avis-sorte", value: valeur, checked: brouillon.sorte === valeur || null,
        onchange: () => { brouillon.sorte = valeur; zone.placeholder = traduire(invite); zone.focus(); } }),
      trait(dessin), h("strong", {}, titre), h("small", {}, aide)));
    zone.placeholder = traduire(SORTES.find(([s]) => s === brouillon.sorte)[3]);
    d.classList.add("dialogue-avis");
    d.replaceChildren(h("h3", {}, "Un bug, une idée ? Écrivez-moi"),
      h("p", { class: "avis-invite" }, "Vos messages arrivent directement à l'auteur et aident à choisir les prochaines nouveautés. Deux lignes suffisent."),
      h("div", { class: "avis-sortes", role: "radiogroup", "aria-label": "Votre message" }, sortes), zone, reponse,
      h("label", { class: "avis-details" },
        h("input", { type: "checkbox", checked: brouillon.details || null, onchange: (e) => { brouillon.details = e.target.checked; } }),
        h("span", {}, "Joindre la version et le système", precisions, h("small", {}, "Rien de votre inventaire n'est envoyé."))),
      envoi, h("button", { type: "button", class: "avis-fermer", "aria-label": "Fermer", onclick: fermer }, texteBrut("×")));
    d.oncancel = () => d.classList.remove("dialogue-avis");
    montrerEnvoi(); montrerDetails();
    d.showModal(); zone.focus();
    appel("/api/avis").then((r) => {
      infos = window.CryoTournee ? { ...r, courrier: null } : r;      // la page de tournée ne parle à aucun autre site
      montrerEnvoi(); montrerDetails(); }).catch((e) => message(e.message, true));
  }

  /** Le rappel posé dans les pages : écrire, tout simplement. */
  const rappel = () => h("section", { class: "bloc page-carte avis-rappel" }, h("p", {}, h("strong", {}, "Un bug, une idée ?"), texteBrut(" "),
    h("span", {}, "Dites-le-moi : c'est comme ça que Cryothèque s'améliore.")), h("button", { type: "button", class: "principal", onclick: () => ouvrir() }, "Écrire à l'auteur"));
  window.CryoAvis = { ouvrir, rappel };
  for (const id of ["ecrire-auteur", "avis-bouton"]) $(id).addEventListener("click", () => ouvrir());
  // Une panne de la page elle-même ne dit rien : on propose de la signaler, une fois par ouverture.
  addEventListener("error", (e) => {
    if (!e.error?.stack || ouvrir.panne) return;
    ouvrir.panne = true;
    message("Quelque chose n'a pas marché.", true, ["Le signaler", () => ouvrir({ sorte: "probleme", texte: `${e.message}\n${String(e.error.stack).split("\n").slice(0, 5).join("\n")}` })]);
  });
})();
