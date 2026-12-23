"use strict";

let suiviMaj = null;
let demandeMajEnCours = false;
let relanceMaj = false;
let minuteurMaj = null;

function configMiseAJour() {
  const zone = h("section", { class: "bloc", id: "suivi-maj" });
  remplirMiseAJour(zone);
  if (!suiviMaj) lireMiseAJour();
  return zone;
}

function remplirMiseAJour(zone) {
  const s = suiviMaj;
  const ligne = (titre, valeur) => h("p", {}, h("strong", {}, titre, " : "), texteBrut(valeur));
  const bouton = (titre, action, actif = true) => h("button", {
    disabled: !actif || demandeMajEnCours || !!s?.travail || null,
    onclick: () => agirMiseAJour(action),
  }, titre);
  const contenu = [h("h2", {}, "Mise à jour")];
  if (!s) contenu.push(h("p", {}, "Chargement…"));
  else if (!s.possible) {
    const raisons = {
      demo: "La démo en ligne est mise à jour par GitHub.",
      source: "Cette copie de développement se met à jour depuis les sources.",
      partage: "La mise à jour se fait sur l'ordinateur qui fait tourner Cryothèque.",
    };
    contenu.push(h("p", {}, raisons[s.raison]));
  } else {
    const date = (v) => v?.date ? new Date(v.date).toLocaleString(langueCryo) : traduire("Date inconnue");
    const version = (v) => v ? `${v.version} · ${date(v)}` : traduire("Aucune");
    contenu.push(ligne("Version en marche", version(s.version)),
      ligne("Version installée", version(s.installee)),
      ligne("Version publiée", version(s.publiee)),
      h("label", { class: "coche" }, h("input", { type: "checkbox", checked: s.automatique || null,
        onchange: (e) => agirMiseAJour("automatique", e.target.checked) }), " Mise à jour automatique"),
      h("p", { class: "aide" }, "La recherche et l'installation automatiques ont lieu à l'ouverture puis une fois par jour. Relancez pour utiliser la version installée."),
      h("div", { class: "actions" }, bouton("Rechercher", "rechercher"),
        bouton("Installer", "installer", s.nouvelle && !s.a_relancer),
        bouton("Relancer", "relancer", s.a_relancer),
        bouton("Revenir à la version précédente", "revenir", !!s.precedente)),
      s.precedente ? ligne("Version précédente", version(s.precedente)) : null);
    if (s.travail) {
      const titres = { recherche: "Recherche en cours…", telechargement: "Téléchargement…", essai: "Vérification de l'inventaire…" };
      contenu.push(h("p", { role: "status" }, titres[s.travail] || "Mise à jour en cours…"));
      if (s.travail === "telechargement")
        contenu.push(h("progress", { max: 1, value: s.part }));
    }
    if (s.a_relancer) contenu.push(h("p", {}, "La version installée attend la relance."));
    else if (s.publiee && !s.nouvelle) contenu.push(h("p", {}, "La version installée est à jour."));
    if (s.echec) contenu.push(h("p", {}, "La dernière relance a échoué. Recherchez une nouvelle version avant de réessayer."));
    if (s.erreur) contenu.push(h("p", { class: "alerte-urgence", role: "alert" }, s.erreur));
  }
  zone.replaceChildren(...contenu.filter(Boolean));
}

function actualiserBadgeMaj() {
  const disponible = !!((suiviMaj?.nouvelle && !suiviMaj?.ecartee) || suiviMaj?.a_relancer);
  $("menu-maj").hidden = $("entree-maj").hidden = !disponible;
  document.querySelector("#menu-principal > summary").setAttribute("aria-label",
    disponible ? `${traduire("Plus d'actions")} · ${traduire("Mise à jour disponible")}` : traduire("Plus d'actions"));
  $("mise-a-jour").title = disponible ? traduire("Mise à jour disponible") : "";
  $("mise-a-jour").querySelector("span[data-i18n]").textContent = traduire("Mise à jour");
}

async function lireMiseAJour() {
  if (demandeMajEnCours || relanceMaj) return;
  try {
    const ancien = suiviMaj;
    suiviMaj = await appel("/api/mise-a-jour");
    if (JSON.stringify(ancien) !== JSON.stringify(suiviMaj)) {
      actualiserBadgeMaj();
      const zone = document.getElementById("suivi-maj");
      if (zone) remplirMiseAJour(zone);
    }
  } catch (_) { /* La connexion habituelle est surveillée par l'interface. */ }
}

async function agirMiseAJour(action, actif) {
  if (demandeMajEnCours || relanceMaj) return;
  demandeMajEnCours = true;
  try {
    const resultat = await appel("/api/mise-a-jour", { action, actif });
    if (action === "relancer") {
      relanceMaj = true;
      // Le nouveau serveur a un nouveau jeton. Attendre qu'il réponde avant de recharger.
      for (let i = 0; i < 180; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        try {
          const r = await fetch("/api/mise-a-jour", { headers: { "X-Cryotheque": jeton }, cache: "no-store" });
          if (r.status === 401) { location.reload(); return; }
        } catch (_) {}
      }
      relanceMaj = false;
      message("Cryothèque n'a pas pu se relancer. Rouvrez-la par son icône.", true);
    } else suiviMaj = resultat;
  } catch (e) { message(e.message, true); }
  finally {
    demandeMajEnCours = false;
    const zone = document.getElementById("suivi-maj");
    if (zone) remplirMiseAJour(zone);
    if (!relanceMaj) surveillerMiseAJour();
  }
}

async function surveillerMiseAJour() {
  clearTimeout(minuteurMaj);
  await lireMiseAJour();
  minuteurMaj = setTimeout(surveillerMiseAJour, suiviMaj?.travail ? 1000 : 5000);
}
$("mise-a-jour").addEventListener("click", () => ouvrirConfiguration("miseajour"));
minuteurMaj = setTimeout(surveillerMiseAJour, 1000);
