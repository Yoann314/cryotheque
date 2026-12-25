"use strict";
// Page « Sauvegarde » : copie automatique de l'inventaire dans un autre dossier.

let suiviCopies = null;
let demandeCopiesEnCours = false;
let cheminCopies = "";
let cheminReprise = "", repriseEnCours = "";
let minuteurCopies = null;

function configSauvegarde() {
  const zone = h("div", { class: "page", id: "suivi-copies" });
  remplirSauvegarde(zone);
  setTimeout(surveillerCopies, 0);
  return zone;
}

/** Bandeau d'état d'une page : une icône, une phrase, ce qu'on peut y faire. */
const etatPage = (icone, classe, titre, texte, ...gestes) => h("section", { class: `bloc page-etat ${classe}` },
  h("span", { class: "page-picto", "aria-hidden": "true" }, iconeInterface(icone) || texteBrut(icone)),
  h("div", { class: "page-ligne-texte" }, h("strong", {}, titre), texte ? h("small", {}, texte) : null), gestes.length ? h("div", { class: "reglages-actions" }, gestes) : null);

const tailleMo = (octets) => texteBrut(`${(octets / 1e6).toLocaleString(langueCryo, { maximumFractionDigits: 1 })} ${traduire("Mo")}`);

function remplirSauvegarde(zone) {
  const s = suiviCopies, aide = "Une copie de l'inventaire et de son historique, gardée dans un autre dossier : disque externe, serveur ou dossier synchronisé.";
  const page = (actions, ...contenu) => zone.replaceChildren(pageReglage("Sauvegarde", aide, actions, ...contenu));
  if (!s) return page(null, vide("Chargement…"));
  if (!s.possible) return page(null, vide(s.raison === "demo" ? "La démo en ligne ne garde rien : il n'y a rien à sauvegarder."
    : "La sauvegarde se règle sur l'ordinateur qui fait tourner Cryothèque."));
  const libre = !s.travail && !demandeCopiesEnCours && !repriseEnCours;
  const bouton = (titre, corps, options = {}) => h("button", { type: "button", ...options, disabled: !libre || null, onclick: () => agirSauvegarde(corps()) }, titre);
  const quand = (d) => `${jourParle(d)}, ${heureCourte(d)}`;
  const coller = h("details", { open: zone.querySelector("details")?.open || null }, h("summary", {}, "Coller le chemin d'un dossier"),
    h("div", { class: "actions" }, h("input", { type: "text", "aria-label": "Chemin du dossier", value: cheminCopies, oninput: (e) => { cheminCopies = e.target.value; } }),
      bouton("Utiliser ce dossier", () => ({ action: "dossier", dossier: cheminCopies }))));
  const alertes = [repriseEnCours ? h("p", { role: "status", class: "aide" }, repriseEnCours) : null, s.travail ? h("p", { role: "status", class: "aide" }, s.travail === "choix" ? "Choisissez le dossier dans la fenêtre qui vient de s'ouvrir."
    : s.travail === "recherche" ? "Recherche des sauvegardes…" : "Copie en cours…") : null,
    s.erreur ? h("p", { class: "alerte-urgence", role: "alert" }, s.erreur) : null];
  // Ordinateur neuf, dossier perdu : les copies existent, mais ce poste ne les connaît pas encore.
  const vierge = !etat.appareils.length && !Object.keys(etat.boites).length;
  const ailleurs = cartePage("Reprendre une sauvegarde faite ailleurs", "Après une panne ou sur un nouvel ordinateur : désignez le dossier où sont rangées les copies.",
    h("div", { class: "actions" }, bouton("Chercher dans un dossier…", () => ({ action: "parcourir_reprise" }), { class: vierge ? "principal" : "" })),
    s.trouvees.length ? h("ul", { class: "page-lignes" }, s.trouvees.map((c) => h("li", {}, h("span", { class: "page-ligne-texte" },
      h("strong", {}, texteBrut([c.inventaire, quand(c.date)].filter(Boolean).join(" · "))),
      h("small", {}, [c.boites != null ? `${c.boites} boîte(s), ${c.tubes} tube(s)` : null, tailleMo(c.taille)].filter(Boolean).map((x, i) => [i ? " · " : "", h("span", {}, x)]))),
    h("button", { type: "button", disabled: !libre || null, onclick: () => reprendreCopie(c) }, "Reprendre…")))) : null,
    h("details", { open: zone.querySelector("#reprise-chemin")?.open || null, id: "reprise-chemin" }, h("summary", {}, "Coller le chemin d'un dossier"),
      h("div", { class: "actions" }, h("input", { type: "text", "aria-label": "Chemin du dossier", value: cheminReprise, oninput: (e) => { cheminReprise = e.target.value; } }),
        bouton("Chercher", () => ({ action: "chercher", dossier: cheminReprise })))));
  if (!s.dossier && vierge) return page(null, alertes, ailleurs);
  if (!s.dossier) return page(null, alertes,
    etatPage("⚠", "attention", "Rien n'est sauvegardé ailleurs", "L'inventaire et son historique sont pour l'instant au même endroit : une panne de disque emporterait les deux.",
      bouton("Choisir un dossier…", () => ({ action: "parcourir" }), { class: "principal" })), coller, ailleurs);
  const derniere = s.copies[0];
  page(bouton("Sauvegarder maintenant", () => ({ action: "copier" }), { class: "principal" }), alertes,
    etatPage(derniere ? "✓" : "⌛", derniere ? "bon" : "attention", derniere ? texteBrut(`${traduire("Dernière copie")} : ${quand(derniere.date)}`) : "Aucune copie pour l'instant", texteBrut(s.dossier),
      plusDActions(traduire("Dossier de sauvegarde"), () => [["📂 Changer de dossier…", () => libre && agirSauvegarde({ action: "parcourir" })],
        ["Arrêter la sauvegarde", async () => {
          if (libre && await confirmer("Arrêter la sauvegarde ?", ["Les copies déjà faites restent dans leur dossier.", "Aucune nouvelle copie ne sera faite."], "Arrêter")) agirSauvegarde({ action: "arreter" });
        }, { classe: "danger" }]])),
    h("p", { class: "aide" }, "La copie se fait seule : à l'ouverture, toutes les quatre heures et à la fermeture, s'il y a du nouveau."),
    s.meme_disque ? h("p", { class: "aide" }, "Ce dossier est sur le même disque que l'inventaire. Il ne protège d'une panne de ce disque que s'il est synchronisé ailleurs (OneDrive, iCloud…).") : null,
    s.copies.length ? cartePage("Copies gardées", "Une par jour pendant 30 jours, puis une par mois pendant un an.",
      h("ul", { class: "page-lignes" }, s.copies.map((c) => h("li", {}, h("span", { class: "page-ligne-texte" }, h("strong", {}, texteBrut(quand(c.date))),
        h("small", {}, tailleMo(c.taille))),
      h("button", { type: "button", disabled: !libre || null, onclick: () => reprendreCopie(c) }, "Reprendre…"))))) : null, coller, ailleurs);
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

/** Une reprise se voit dans la page tant qu'elle dure, et rien d'autre ne s'y lance. */
function annoncerReprise(texte) {
  repriseEnCours = texte;
  const zone = document.getElementById("suivi-copies");
  if (zone) remplirSauvegarde(zone);
}

/** Ce que contient la copie, puis sa reprise. L'archive est lue sur le disque : sa taille ne compte pas. */
async function reprendreCopie(copie) {
  const parametres = { copie: copie.id };
  let apercu;
  annoncerReprise("Lecture de la sauvegarde…");
  try { apercu = await appel("/api/action", { action: "reprendre_sauvegarde", parametres }); }
  catch (e) { return message(e.message, true); }
  finally { annoncerReprise(""); }
  const r = apercu.resultat, rempli = etat.appareils.length || Object.keys(etat.boites).length;
  if (!(await confirmer("Reprendre cette sauvegarde ?", [
    texteBrut(`${r.inventaire} · ${jourParle(copie.date)}, ${heureCourte(copie.date)}`),
    `${r.cree.boites} boîte(s), ${r.cree.tubes} tube(s) et ${r.cree.appareils} appareil(s).`,
    r.operations ? `Son historique revient avec elle : ${r.operations} enregistrement(s).` : null,
    r.autre ? "Elle vient d'un autre inventaire : son historique n'est pas repris." : null,
    rempli ? "L'inventaire actuel reste dans l'historique : vous pourrez y revenir." : null].filter(Boolean), "Reprendre"))) return;
  annoncerReprise("Reprise en cours… Un grand inventaire peut demander une minute.");
  const fait = await agir("reprendre_sauvegarde", parametres, undefined, apercu.apercu);
  annoncerReprise("");
  if (fait?.apercu_modifiee) return message("L'inventaire a changé entre-temps. Recommencez.", true);
  if (!fait) return;
  fermerPages();
  aller(null);
  message(fait.applique ? "Sauvegarde reprise." : "L'inventaire était déjà celui de cette sauvegarde.");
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
