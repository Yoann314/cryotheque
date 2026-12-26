"use strict";
// Tournée sans réseau. Sur l'ordinateur : préparer la copie, recevoir les mouvements. Sur le téléphone (page de
// tournée, window.CryoTournee) : ouvrir la copie, rapporter les mouvements. Le fichier voyage chiffré (AES-GCM) ;
// la clé ne passe que par le code scanné. Même enveloppe que programme/tournee.py.

const ENTETE_TOURNEE = "CRYOTOURNEE1 ";
const versOctets = (texte) => Uint8Array.from(atob(texte.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
function versBase64(octets) {
  let suite = "";
  for (let i = 0; i < octets.length; i += 0x8000) suite += String.fromCharCode(...octets.subarray(i, i + 0x8000));
  return btoa(suite);
}
function cleTournee(cle) {
  if (!globalThis.crypto?.subtle) throw new Error("Ce navigateur ne sait pas chiffrer le fichier. Utilisez un navigateur récent.");
  return crypto.subtle.importKey("raw", versOctets(cle), "AES-GCM", false, ["encrypt", "decrypt"]);
}

async function emballerTournee(fiche, contenu, cle) {
  const tete = new TextEncoder().encode(`${JSON.stringify(fiche)}\n`), charge = new Uint8Array(tete.length + contenu.length);
  charge.set(tete);
  charge.set(contenu, tete.length);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const secret = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await cleTournee(cle), charge));
  return ["Cryotheque", ENTETE_TOURNEE + JSON.stringify({ id: fiche.id, iv: versBase64(iv) }), ...versBase64(secret).match(/.{1,76}/g), ""].join("\n");
}

async function deballerTournee(texte, cles) {
  const lignes = String(texte).split(/\r?\n/).map((l) => l.trim()), debut = lignes.findIndex((l) => l.startsWith(ENTETE_TOURNEE));
  let entete, charge;
  try {
    entete = JSON.parse(lignes[debut].slice(ENTETE_TOURNEE.length));
    charge = versOctets(lignes.slice(debut + 1).join(""));
  } catch { throw new Error("Ce fichier n'est pas une tournée de Cryothèque."); }
  if (entete.iv) {
    let clair = null;
    for (const cle of cles) {
      try { clair = await crypto.subtle.decrypt({ name: "AES-GCM", iv: versOctets(entete.iv) }, await cleTournee(cle), charge); break; }
      catch { /* la clé d'un autre inventaire */ }
    }
    if (!clair) throw Object.assign(new Error("Ce fichier vient d'un autre inventaire, ou il a été abîmé en route."), { code: "CLE" });
    charge = new Uint8Array(clair);
  }
  const coupe = charge.indexOf(10);
  return { fiche: JSON.parse(new TextDecoder().decode(charge.subarray(0, coupe))), contenu: charge.slice(coupe + 1) };
}

const dateTournee = (d) => new Date(d).toLocaleString(langueCryo, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const nombreMouvements = (n) => `${n} ${traduire(n > 1 ? "mouvements" : "mouvement")}`;
const choisirFichier = (recevoir) => h("input", { type: "file", accept: ".txt,text/plain", hidden: true, onchange: async (e) => {
  const fichier = e.target.files?.[0];
  e.target.value = "";
  if (fichier) recevoir(await fichier.text());
} });

// --- Sur l'ordinateur ---------------------------------------------------------------------------------------

function configTournee() {
  const zone = h("section", { class: "bloc page-carte page-tournee", id: "page-tournee" }, h("h3", {}, "Au congélateur, sans réseau"));
  remplirTournee(zone);
  return zone;
}

async function remplirTournee(zone) {
  let s;
  try { s = await appel("/api/tournee", { action: "etat" }); }
  catch (e) { zone.append(h("p", { class: "alerte-urgence" }, e.message)); return; }
  const preparer = h("button", { class: "principal", onclick: async () => {
    preparer.disabled = true;
    try {
      const { contenu, ...fiche } = await appel("/api/tournee", { action: "preparer" });
      telecharger(`Cryotheque ${fiche.prepare.slice(0, 16).replace("T", " ").replace(":", "h")}.txt`,
        new Blob([await emballerTournee(fiche, versOctets(contenu), s.cle)], { type: "text/plain" }));
      relire();
    } catch (e) { message(e.message, true); }
    preparer.disabled = false;
  } }, "Préparer la copie");
  const recevoir = async (texte) => {
    try { revoirTournee((await deballerTournee(texte, [s.cle])).fiche, relire); }
    catch (e) { message(e.message, true); }
  };
  const relire = () => { if (zone.isConnected) remplirTournee(zone); };
  const fichier = choisirFichier(recevoir);
  const colle = h("textarea", { rows: 3, "aria-label": "Texte du retour", placeholder: "Collez ici le texte du retour" });
  const recues = s.tournees.filter((t) => t.recus);
  zone.replaceChildren(
    h("h3", {}, "Au congélateur, sans réseau"),
    h("p", { class: "aide" }, "Le téléphone emporte une copie de l'inventaire. Vous sortez, rangez et déplacez les tubes devant les congélateurs, puis l'ordinateur refait vos mouvements."),
    h("ol", { class: "etapes-tournee" },
      h("li", {}, h("h4", {}, "Une seule fois : scannez ce code"),
        CryoCodes.svg(`${s.adresse}#c=${s.cle}`),
        h("p", {}, "Le téléphone garde le programme, et la clé qui ouvre vos fichiers.")),
      h("li", {}, h("h4", {}, "Avant de partir : emportez l'inventaire"),
        h("p", {}, "Préparez la copie, puis envoyez-la au téléphone par mail ou messagerie. Elle est chiffrée : seul un téléphone qui a scanné le code peut l'ouvrir."),
        h("div", { class: "actions" }, preparer)),
      h("li", {}, h("h4", {}, "Au retour : recevez les mouvements"),
        h("p", {}, "Le téléphone vous envoie un petit fichier. Vous vérifiez chaque mouvement avant de l'enregistrer."),
        h("div", { class: "actions" }, fichier, h("button", { onclick: () => fichier.click() }, "Ouvrir le retour")),
        h("details", {}, h("summary", {}, "Coller le texte"), colle,
          h("div", { class: "actions" }, h("button", { onclick: () => colle.value.trim() && recevoir(colle.value) }, "Lire ce texte"))))),
    ...(recues.length ? [h("h4", {}, "Tournées reçues"), h("ul", { class: "liste-copies" }, recues.map((t) => h("li", {},
      h("span", {}, texteBrut(dateTournee(t.dernier || t.prepare))),
      h("span", {}, texteBrut([t.auteur, nombreMouvements(t.recus)].filter(Boolean).join(" · "))))))] : []));
}

const CHAMPS_TOURNEE = { statut: "Statut", notes: "Notes", cycles: "Cycles", nom: "Nom", quantite: "Quantité", tags: "Tags", type: "Type", bouchon: "Bouchon",
  congele: "Date de congélation", contenu: "Nom", couleur: "Couleur", remarques: "Remarques", risque: "Risque", provenance: "Provenance", place: "Place" };
const STATUTS_TOURNEE = { present: "présent", epuise: "épuisé", jete: "jeté" };
const champTournee = (champ) => traduire(CHAMPS_TOURNEE[champ] || champ);
const EFFETS_TOURNEE = { adresse: "Déplacé", "nouveau tube": "Nouveau tube", "création": "Nouvelle boîte", "retrait tube": "Retiré", retrait: "Retiré" };

/** « Statut : présent → sorti », « Déplacé : A → B », « Nouveau tube : adresse ». */
function phraseEffetTournee(e) {
  const libelle = EFFETS_TOURNEE[e.champ], valeur = (v) => (e.champ === "statut" ? traduire(STATUTS_TOURNEE[v] || v) : v) || "–";
  if (libelle && e.champ !== "adresse") return `${traduire(libelle)} : ${e.adresse || e.apres || e.avant}`;
  return `${libelle ? traduire(libelle) : champTournee(e.champ)} : ${valeur(e.avant)} → ${valeur(e.apres)}`;
}

const ETATS_TOURNEE = { fait: "Prêt", conflit: "À décider", impossible: "Impossible", deja: "Déjà reçu" };

/** Les mouvements du téléphone, un par ligne ; rien n'est écrit avant « Enregistrer ». */
function revoirTournee(retour, apres) {
  const d = $("dialogue"), corps = h("div", { class: "retour-tournee" });
  let garder = null, numero = 0;
  d.classList.add("dialogue-tournee");
  d.addEventListener("close", () => { numero++; d.classList.remove("dialogue-tournee"); }, { once: true });

  const simuler = async () => {
    const mien = ++numero;
    try {
      const essai = await appel("/api/action", { action: "recevoir_tournee", parametres: { retour, garder } });
      if (mien === numero) montrer(essai.resultat.rapport);
    } catch (e) {
      if (mien === numero) corps.replaceChildren(h("p", { class: "alerte-urgence", role: "alert" }, e.message),
        h("div", { class: "actions" }, h("button", { onclick: () => d.close() }, "Fermer")));
    }
  };

  const montrer = (rapport) => {
    const retenus = rapport.filter((x) => x.retenu), neufs = rapport.filter((x) => x.etat !== "deja"), deja = rapport.length - neufs.length;
    const aDecider = neufs.filter((x) => x.etat === "conflit").length;
    const enregistrer = h("button", { class: "principal", disabled: !retenus.length || null, onclick: async () => {
      enregistrer.disabled = true;
      const r = await agir("recevoir_tournee", { retour, garder: retenus.map((x) => x.uid) });
      if (r?.applique) { d.close(); message(`${nombreMouvements(retenus.length)} ${traduire(retenus.length > 1 ? "enregistrés." : "enregistré.")}`); apres?.(); }
      else simuler();
    } }, texteBrut(`${traduire("Enregistrer")} ${nombreMouvements(retenus.length)}`));
    const defilement = corps.querySelector(".table-defilante")?.scrollTop || 0;
    corps.replaceChildren(...[
      h("p", { class: "aide" }, texteBrut([retour.auteur, retour.prepare && `${traduire("copie du")} ${dateTournee(retour.prepare)}`].filter(Boolean).join(" · "))),
      aDecider ? h("p", { class: "alerte-urgence" }, "Des objets ont changé sur l'ordinateur pendant la tournée. Cochez les mouvements à refaire quand même.") : null,
      neufs.length ? h("div", { class: "table-defilante" }, h("ul", { class: "mouvements-tournee" }, neufs.map((x) => {
        const noms = Object.values(x.noms || {}), effets = x.effets.map(phraseEffetTournee);
        return h("li", { "data-etat": x.etat }, h("label", {},
          h("input", { type: "checkbox", checked: x.retenu, disabled: x.etat === "impossible", onchange: (e) => {
            garder = rapport.filter((y) => (y.uid === x.uid ? e.target.checked : y.retenu)).map((y) => y.uid);
            simuler();
          } }),
          h("span", { class: "quoi" }, h("strong", {}, texteBrut(noms.slice(0, 3).join(", ") + (noms.length > 3 ? ` +${noms.length - 3}` : "") || traduire(x.action.replace(/_/g, " ")))),
            effets.slice(0, 3).map((t) => h("small", {}, texteBrut(t))), effets.length > 3 ? h("small", {}, texteBrut(`+ ${effets.length - 3}`)) : null,
            x.raison ? h("small", { class: "raison" }, x.raison, x.ecarts.slice(0, 2).map((c) => texteBrut(` ${champTournee(c.champ)} ${traduire("ici")} : ${c.champ === "place" ? [c.actuel].flat().at(-1) : [c.actuel].flat().join(", ") || "–"}`))) : null)),
          h("span", { class: "quand" }, h("time", {}, texteBrut(x.quand ? new Date(x.quand).toLocaleTimeString(langueCryo, { hour: "2-digit", minute: "2-digit" }) : "")),
            h("b", { class: "etat-mouvement" }, ETATS_TOURNEE[x.etat])));
      }))) : h("p", { class: "accord-pont" }, "Tous ces mouvements sont déjà enregistrés."),
      deja && neufs.length ? h("p", { class: "aide" }, texteBrut(`${nombreMouvements(deja)} ${traduire(deja > 1 ? "déjà reçus" : "déjà reçu")}`)) : null,
      h("div", { class: "actions" }, neufs.length ? enregistrer : null, h("button", { onclick: () => d.close() }, neufs.length ? "Plus tard" : "Fermer")),
    ].filter(Boolean));
    const liste = corps.querySelector(".table-defilante");
    if (liste) liste.scrollTop = defilement;
  };

  corps.append(h("p", { role: "status" }, "Lecture des mouvements…"));
  d.replaceChildren(h("h3", {}, "Retour de tournée"), corps);
  d.showModal();
  simuler();
}

// --- Sur le téléphone ---------------------------------------------------------------------------------------

async function ouvrirTournee(texte, auteur) {
  const { fiche, contenu } = await deballerTournee(texte, (await Poche.lire("cles")) || []);
  if (fiche.mouvements) throw new Error("Ce fichier est un retour : ouvrez-le sur l'ordinateur.");
  await Poche.ecrire({ tournee: { fiche, auteur, archive: contenu, mouvements: "[]" } });
  CryoTournee.retenir({ ...fiche, mouvements: 0, rapportes: 0 });
  location.reload();
}

/** Rien en poche : la clé, le programme, puis le fichier. */
function departTournee() {
  const CLE_NOM = "telephone-tournee-nom", ecran = h("section", { id: "depart-tournee" });
  const nom = h("input", { type: "text", maxlength: 60, autocomplete: "name", value: localStorage.getItem(CLE_NOM) || "", oninput: () => { localStorage.setItem(CLE_NOM, nom.value.trim()); suivre(); } });
  const alerte = h("p", { class: "alerte-urgence", role: "alert", hidden: true });
  const fichier = choisirFichier(async (texte) => {
    try { await ouvrirTournee(texte, nom.value.trim()); }
    catch (e) {
      alerte.textContent = traduire(e.code === "CLE" && !CryoTournee.cle ? "Scannez d'abord le code affiché sur l'ordinateur." : e.message);
      alerte.hidden = false;
    }
  });
  const ouvrir = h("button", { class: "principal", onclick: () => fichier.click() }, "Ouvrir le fichier de tournée");
  const programme = h("li", {}), cle = h("li", {});
  const suivre = () => {
    const { pret, panne, faits, total } = CryoTournee;
    programme.className = pret ? "acquis" : panne ? "en-panne" : "";
    programme.replaceChildren(pret ? h("span", {}, "Le programme est dans ce téléphone.")
      : panne ? h("span", {}, "Le programme n'a pas pu être gardé dans ce téléphone. Rechargez la page avec du réseau, hors navigation privée, dans un navigateur à jour.")
      : h("span", {}, "Téléchargement du programme…", " ", h("progress", total ? { max: total, value: faits } : {})));
    cle.className = CryoTournee.cle ? "acquis" : "";
    cle.replaceChildren(CryoTournee.cle ? h("span", {}, "Ce téléphone a la clé de votre inventaire.")
      : h("span", {}, "Scannez le code affiché sur l'ordinateur : menu ☰, page Téléphone.", " ", h("button", { type: "button", onclick: ouvrirScanner }, "Scanner")));
    ouvrir.disabled = !CryoTournee.cle || !nom.value.trim();
  };
  CryoTournee.suivre = suivre;
  ecran.append(h("img", { src: "logo.png", alt: "", width: 96, height: 96 }), h("h1", {}, "Tournée sans réseau"),
    h("ul", { class: "acquis-tournee" }, programme, cle),
    h("label", {}, "Votre nom", nom), h("p", { class: "aide" }, "Il signera vos mouvements dans l'historique."),
    alerte, fichier, ouvrir,
    h("details", {}, h("summary", {}, "Où trouver le fichier ?"),
      h("p", {}, "Dans le mail ou le message reçu, touchez la pièce jointe, puis enregistrez-la dans Fichiers (iPhone) ou Téléchargements (Android).")),
    h("p", { class: "aide" }, "L'inventaire reste dans ce téléphone. Rien n'est envoyé sur internet."));
  suivre();
  document.body.append(ecran);
}

/** Le code affiché par l'ordinateur, lu depuis cette page : l'adresse porte la clé. */
async function recevoirCleTournee(adresse) {
  const cle = window.CryoTournee && /#c=([\w-]{40,})$/.exec(adresse)?.[1];
  if (!cle) return false;
  await CryoTournee.apprendre(cle);
  message("Clé reçue.");
  return true;
}

function bandeTournee() {
  const { fiche } = CryoTournee, bouton = h("button", { type: "button", onclick: () => rapporterTournee() });
  const bande = h("div", { id: "bande-tournee" }, h("span", {}, "Sans réseau", texteBrut(` · ${traduire("copie du")} ${dateTournee(fiche.prepare)}`)), bouton);
  const suivre = () => {
    const reste = CryoTournee.mouvements - (fiche.rapportes || 0);
    bouton.textContent = `${traduire("Rapporter")}${reste > 0 ? ` (${reste})` : ""}`;
    bouton.classList.toggle("principal", reste > 0);
    if (CryoTournee.perdus) {
      CryoTournee.perdus = 0;
      message("La page s'est fermée pendant votre dernier geste, qui n'a pas pu être terminé. Vérifiez-le.", true);
    }
  };
  CryoTournee.suivre = suivre;
  suivre();
  $("barre-haut").after(bande);
}

async function rapporterTournee() {
  const d = $("dialogue");
  if (ecrituresParties.size) {      // le retour emporte aussi le geste qu'on vient de faire
    d.replaceChildren(h("h3", {}, "Rapporter la tournée"), h("p", { role: "status" }, "Vos derniers mouvements s'enregistrent…"));
    d.showModal();
    await Promise.allSettled([...ecrituresParties]);
    if (!d.open) return;
  }
  const enPoche = await Poche.lire("tournee"), [cle] = (await Poche.lire("cles")) || [];
  const mouvements = JSON.parse(enPoche.mouvements), n = mouvements.length;
  const { id, prepare, nom } = enPoche.fiche;
  // Préparé d'avance : le partage doit partir au moment même où la personne touche le bouton.
  const texte = n && cle ? await emballerTournee({ id, prepare, nom, auteur: enPoche.auteur, mouvements }, new Uint8Array(), cle) : "";
  const fichier = new File([texte], `Retour ${dateTournee(new Date()).replace(/[\/:]/g, "-")}.txt`, { type: "text/plain" });
  const rapporte = () => {
    CryoTournee.fiche.rapportes = n;
    CryoTournee.noter(CryoTournee.mouvements);
  };
  const partager = navigator.canShare?.({ files: [fichier] });
  const actions = n ? [
    partager ? h("button", { class: "principal", onclick: async () => {
      try { await navigator.share({ files: [fichier] }); rapporte(); d.close(); message("Retour envoyé. Ouvrez-le sur l'ordinateur."); }
      catch (e) { if (e.name !== "AbortError") message("Le partage n'a pas fonctionné. Enregistrez le fichier.", true); }
    } }, "Envoyer le retour") : null,
    h("button", { class: partager ? null : "principal", onclick: () => { telecharger(fichier.name, fichier); rapporte(); } }, "Enregistrer le fichier"),
    h("button", { onclick: async () => {
      try { await navigator.clipboard.writeText(texte); rapporte(); message("Texte copié. Collez-le dans un message."); }
      catch { message("La copie n'a pas fonctionné. Enregistrez le fichier.", true); }
    } }, "Copier le texte")] : [];
  d.replaceChildren(h("h3", {}, "Rapporter la tournée"),
    h("p", {}, n ? texteBrut(`${nombreMouvements(n)} ${traduire("à refaire sur l'ordinateur.")}`) : "Aucun mouvement pour l'instant."),
    ...(n ? [h("ol", { class: "mouvements-tournee" }, mouvements.slice(-30).reverse().map((m) => h("li", {}, h("span", { class: "quoi" },
      h("strong", {}, texteBrut(Object.values(m.noms || {}).slice(0, 3).join(", ") || traduire(m.action.replace(/_/g, " ")))),
      m.effets.slice(0, 2).map((e) => h("small", {}, texteBrut(phraseEffetTournee(e)))))))),
      h("p", { class: "aide" }, "Envoyez-vous le fichier, puis ouvrez-le sur l'ordinateur : menu ☰, page Téléphone. Vous pouvez continuer la tournée et renvoyer : rien ne sera compté deux fois.")] : []),
    h("div", { class: "actions" }, ...actions, h("button", { onclick: () => d.close() }, "Fermer")),
    h("div", { class: "fin-tournee" }, h("button", { onclick: async () => {
      const oubli = CryoTournee.mouvements - (CryoTournee.fiche.rapportes || 0);
      if (!(await confirmer("Terminer cette tournée ?", [
        ...(oubli > 0 ? [texteBrut(`${nombreMouvements(oubli)} ${traduire(oubli > 1 ? "n'ont pas été rapportés et seront perdus." : "n'a pas été rapporté et sera perdu.")}`)] : []),
        "La copie de l'inventaire est effacée de ce téléphone. L'ordinateur garde le sien."], "Terminer"))) return;
      await Poche.effacer("tournee");
      CryoTournee.oublier();
      location.reload();
    } }, "Terminer la tournée")));
  if (!d.open) d.showModal();
}

if (window.CryoTournee) document.addEventListener("DOMContentLoaded", CryoTournee.fiche ? bandeTournee : departTournee);
