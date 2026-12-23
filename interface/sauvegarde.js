"use strict";
// Page « Sauvegarde » : copie automatique de l'inventaire dans un autre dossier.

let suiviCopies = null;
let demandeCopiesEnCours = false;
let cheminCopies = "";
let minuteurCopies = null;

function configSauvegarde() {
  const zone = h("section", { class: "bloc", id: "suivi-copies" });
  remplirSauvegarde(zone);
  setTimeout(surveillerCopies, 0);
  return zone;
}

function remplirSauvegarde(zone) {
  const s = suiviCopies;
  const contenu = [h("h2", {}, "Sauvegarde")];
  if (!s) contenu.push(h("p", {}, "Chargement…"));
  else if (!s.possible) contenu.push(h("p", {}, s.raison === "demo" ? "La démo en ligne ne garde rien : il n'y a rien à sauvegarder."
    : "La sauvegarde se règle sur l'ordinateur qui fait tourner Cryothèque."));
  else {
    const libre = !s.travail && !demandeCopiesEnCours;
    const bouton = (titre, corps, options = {}) => h("button", { ...options, disabled: !libre || null,
      onclick: () => agirSauvegarde(corps()) }, titre);
    const date = (d) => new Date(d).toLocaleString(langueCryo, { dateStyle: "long", timeStyle: "short" });
    contenu.push(h("p", { class: "aide" }, "Cryothèque copie l'inventaire et son historique dans un autre dossier : disque externe, serveur, dossier synchronisé. La copie part à l'ouverture, toutes les quatre heures et à la fermeture, seulement si quelque chose a changé."));
    if (s.dossier) {
      contenu.push(h("p", {}, h("strong", {}, "Dossier de sauvegarde", " : "), h("span", { class: "chemin" }, texteBrut(s.dossier))),
        h("p", {}, h("strong", {}, "Dernière copie", " : "), texteBrut(s.copies.length ? date(s.copies[0].date) : traduire("Aucune"))));
      if (s.meme_disque) contenu.push(h("p", { class: "aide" }, "Ce dossier est sur le même disque que l'inventaire. Il ne protège d'une panne de ce disque que s'il est synchronisé ailleurs (OneDrive, iCloud…)."));
      contenu.push(h("div", { class: "actions" },
        bouton("Sauvegarder maintenant", () => ({ action: "copier" }), { class: "principal" }),
        bouton("Changer de dossier…", () => ({ action: "parcourir" })),
        bouton("Arrêter la sauvegarde", () => ({ action: "arreter" }))));
    } else {
      contenu.push(h("p", {}, "Aucun dossier choisi : l'inventaire et ses sauvegardes sont pour l'instant au même endroit."),
        h("div", { class: "actions" }, bouton("Choisir un dossier…", () => ({ action: "parcourir" }), { class: "principal" })));
    }
    contenu.push(h("details", { open: zone.querySelector("details")?.open || null }, h("summary", {}, "Coller le chemin d'un dossier"),
      h("div", { class: "actions" }, h("input", { type: "text", "aria-label": "Chemin du dossier", value: cheminCopies,
        oninput: (e) => { cheminCopies = e.target.value; } }),
      bouton("Utiliser ce dossier", () => ({ action: "dossier", dossier: cheminCopies })))));
    if (s.travail) contenu.push(h("p", { role: "status" }, s.travail === "choix"
      ? "Choisissez le dossier dans la fenêtre qui vient de s'ouvrir." : "Copie en cours…"));
    if (s.erreur) contenu.push(h("p", { class: "alerte-urgence", role: "alert" }, s.erreur));
    if (s.copies.length) contenu.push(h("h3", {}, "Copies gardées"),
      h("p", { class: "aide" }, "Une par jour pendant 30 jours, puis une par mois pendant un an. « Restaurer » montre un aperçu avant de remplacer l'inventaire."),
      h("ul", { class: "liste-copies" }, s.copies.map((c) => h("li", {},
        h("span", {}, texteBrut(`${date(c.date)} · ${(c.taille / 1e6).toLocaleString(langueCryo, { maximumFractionDigits: 1 })} ${traduire("Mo")}`)),
        h("button", { disabled: !libre || null, onclick: () => restaurerCopie(c.nom) }, "Restaurer…")))));
  }
  zone.replaceChildren(...contenu);
}

function montrerSauvegarde(etatRecu) {
  const change = JSON.stringify(etatRecu) !== JSON.stringify(suiviCopies);
  suiviCopies = etatRecu;
  $("entree-sauvegarde").hidden = !suiviCopies.alerte;
  actualiserPointMenu();
  const zone = document.getElementById("suivi-copies");
  if (zone && change) remplirSauvegarde(zone);
}

async function agirSauvegarde(corps) {
  if (demandeCopiesEnCours) return;
  demandeCopiesEnCours = true;
  try {
    montrerSauvegarde(await appel("/api/sauvegarde", corps));
    if (corps.action === "dossier") cheminCopies = "";
  } catch (e) { message(e.message, true); }
  finally {
    demandeCopiesEnCours = false;
    const zone = document.getElementById("suivi-copies");
    if (zone) remplirSauvegarde(zone);
    surveillerCopies();
  }
}

/** L'archive passe par la page d'import : aperçu, confirmation, et l'état actuel reste dans l'historique. */
async function restaurerCopie(nom) {
  try {
    const { contenu } = await appel("/api/sauvegarde", { action: "extraire", nom });
    ouvrirImportation();
    await lireFichierImport(new File([Uint8Array.from(atob(contenu), (c) => c.charCodeAt(0))], nom));
  } catch (e) { message(e.message, true); }
}

/** Souvent quand la page est ouverte ou qu'une copie est en cours ; sinon un coup d'œil toutes les dix minutes. */
async function surveillerCopies() {
  clearTimeout(minuteurCopies);
  try { montrerSauvegarde(await appel("/api/sauvegarde")); } catch { /* la connexion est surveillée ailleurs */ }
  clearTimeout(minuteurCopies);
  const ouverte = document.getElementById("suivi-copies");
  minuteurCopies = setTimeout(surveillerCopies, ouverte ? (suiviCopies?.travail ? 1000 : 10_000) : 600_000);
}

$("sauvegarde").addEventListener("click", () => ouvrirConfiguration("sauvegarde"));
minuteurCopies = setTimeout(surveillerCopies, 2000);
