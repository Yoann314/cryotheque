"use strict";

let suiviMaj = null;
let demandeMajEnCours = false;
let relanceMaj = false;
let minuteurMaj = null;
let lecturesMaj = 0;
let relancerApres = false;      // « Installer et relancer » : un seul clic pour les deux

function configMiseAJour() {
  const zone = h("div", { class: "page", id: "suivi-maj" });
  remplirMiseAJour(zone);
  setTimeout(surveillerMiseAJour, 0);
  return zone;
}

/** Une liste par version ; une entrée sans numéro est encore à l'essai. */
function listeNouveautes(entrees) {
  return entrees.map((e) => h("div", { class: "nouveautes" },
    h("h4", {}, e.version ? texteBrut(e.version) : "En préparation"),
    h("ul", {}, e.notes.map((n) => h("li", {}, texteBrut(n[langueCryo] || n.en || n.fr))))));
}

/** Une seule question : quelles versions s'installent toutes seules ? */
function choixMajAutomatique(s) {
  const actuel = s.automatique ? s.canal : "non", bloque = demandeMajEnCours || !!s.travail || null;
  const choix = [
    ["stable", "Versions stables (conseillé)", "Elles ont été essayées avant d'être publiées."],
    ["essai", "Dernières versions", "Les nouveautés tout de suite, après les tests automatiques seulement. En revenant aux stables, vous gardez la version actuelle jusqu'à la prochaine stable."],
    ["non", "Aucune", "Vous cherchez et installez vous-même."]];
  return h("fieldset", { class: "choix-maj" }, h("legend", {}, "Mises à jour automatiques"),
    choix.map(([valeur, titre, aide]) => h("label", {},
      h("input", { type: "radio", name: "maj-automatique", value: valeur, checked: actuel === valeur || null, disabled: bloque,
        onchange: () => agirMiseAJour("automatique", valeur !== "non", valeur === "non" ? undefined : valeur) }),
      h("span", {}, h("strong", {}, titre), h("small", {}, aide)))),
    h("p", { class: "aide" }, "Cryothèque se met à jour seule quand vous la fermez : la nouvelle version vous attend à l'ouverture suivante. Ce choix vaut pour toute l'équipe qui partage ce dossier."));
}

function remplirMiseAJour(zone) {
  const s = suiviMaj;
  const page = (actions, ...contenu) => zone.replaceChildren(pageReglage("Mise à jour", null, actions, ...contenu, CryoAvis.rappel()));
  const nouveautes = (titre, entrees) => (entrees?.length ? cartePage(titre, null, listeNouveautes(entrees.slice(0, 1)),
    entrees.length > 1 ? h("details", {}, h("summary", {}, "Versions précédentes"), listeNouveautes(entrees.slice(1))) : null) : null);
  if (!s) return page(null, vide("Chargement…"));
  if (!s.possible) {
    const raisons = {
      demo: "La démo en ligne est mise à jour par GitHub.",
      source: "Cette copie de développement se met à jour depuis les sources.",
      partage: "La mise à jour se fait sur l'ordinateur qui fait tourner Cryothèque.",
    };
    return page(null, etatPage("✓", "bon", raisons[s.raison], null), nouveautes("Nouveautés", s.connues));
  }
  const libre = !demandeMajEnCours && !s.travail;
  const bouton = (titre, action, classe = null) => h("button", { type: "button", disabled: !libre || null, class: classe, onclick: () => agirMiseAJour(action) }, titre);
  const du = (v) => (v?.date ? ` · ${window.formaterDateLocale(v.date, { day: "numeric", month: "long", year: "numeric" })}` : "");
  const version = (v) => texteBrut(v ? `${traduire("Version")} ${v.version}${du(v)}` : traduire("Aucune"));
  const travaux = { recherche: "Recherche en cours…", telechargement: "Téléchargement…", essai: "Vérification de l'inventaire…", pose: "Installation…" };
  const etat = s.travail ? etatPage("⌛", "", travaux[s.travail] || "Mise à jour en cours…", version(s.publiee || s.version))
    : s.a_relancer ? etatPage("✓", "attention", "La nouvelle version est installée", "Elle démarrera à la prochaine ouverture, ou tout de suite si vous relancez Cryothèque.", bouton("Relancer", "relancer", "principal"))
      : s.nouvelle ? etatPage("↓", "attention", "Une nouvelle version est disponible", version(s.publiee), bouton("Installer et relancer", "installer", "principal"))
        : etatPage("✓", "bon", s.publiee ? "Cryothèque est à jour" : "Aucune mise à jour trouvée pour l'instant",
          texteBrut(`${traduire("Version")} ${s.version.version}${du(s.version)}${s.python ? ` · Python ${s.python.split("-")[0]}` : ""}`));
  page([bouton("Rechercher", "rechercher"), s.precedente ? plusDActions(traduire("Mise à jour"), () => [["↶ Revenir à la version précédente", async () => {
    if (libre && await confirmer("Revenir à la version précédente ?", [version(s.precedente), "L'inventaire ne change pas."], "Revenir")) agirMiseAJour("revenir");
  }]]) : null], etat,
  s.travail === "telechargement" ? h("progress", { max: 1, value: s.part }) : null,
  s.echec ? h("p", { class: "aide" }, "La dernière relance a échoué. Recherchez une nouvelle version avant de réessayer.") : null,
  s.erreur ? h("p", { class: "alerte-urgence", role: "alert" }, s.erreur) : null,
  s.nouveautes.length ? cartePage(s.a_relancer ? "Nouveautés après la relance" : "Ce que la mise à jour apporte", null, listeNouveautes(s.nouveautes)) : null,
  h("section", { class: "bloc page-carte" }, choixMajAutomatique(s),
    s.automatique ? null : h("label", { class: "champ" }, h("span", {}, "Versions recherchées"),
      h("select", { disabled: !libre || null, onchange: (e) => agirMiseAJour("canal", undefined, e.target.value) },
        h("option", { value: "stable", selected: s.canal === "stable" || null }, "Versions stables"),
        h("option", { value: "essai", selected: s.canal === "essai" || null }, "Dernières versions")))),
  nouveautes("Dans cette version", s.connues));
}

function actualiserBadgeMaj() {
  const disponible = !!((suiviMaj?.nouvelle && !suiviMaj?.ecartee) || suiviMaj?.a_relancer);
  $("entree-maj").hidden = !disponible;
  actualiserPointMenu();
  $("mise-a-jour").title = disponible ? traduire("Mise à jour disponible") : "";
  $("mise-a-jour").querySelector("span[data-i18n]").textContent = traduire("Mise à jour");
}

/** Le point rouge du menu : une mise à jour attend, ou la sauvegarde échoue depuis plusieurs jours. */
function actualiserPointMenu() {
  const raisons = [!$("entree-maj").hidden && "Mise à jour disponible", !$("entree-sauvegarde").hidden && "La sauvegarde échoue"].filter(Boolean);
  $("menu-maj").hidden = !raisons.length;
  document.querySelector("#menu-principal > summary").setAttribute("aria-label", ["Plus d'actions", ...raisons].map((r) => traduire(r)).join(" · "));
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

async function agirMiseAJour(action, actif, canal) {
  if (demandeMajEnCours || relanceMaj) return;
  demandeMajEnCours = true;
  relancerApres = action === "installer";
  try {
    const resultat = await appel("/api/mise-a-jour", { action, actif, canal });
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

/** Chaque seconde pendant un travail. Sinon rarement : la recherche automatique n'a lieu qu'à l'ouverture, puis une fois par jour. */
async function surveillerMiseAJour() {
  clearTimeout(minuteurMaj);
  await lireMiseAJour();
  clearTimeout(minuteurMaj);
  if (relancerApres && suiviMaj && !suiviMaj.travail) {
    relancerApres = false;
    if (suiviMaj.a_relancer && !suiviMaj.erreur) return agirMiseAJour("relancer");
  }
  lecturesMaj++;
  minuteurMaj = setTimeout(surveillerMiseAJour, suiviMaj?.travail ? 1000 : lecturesMaj < 3 ? 8000
    : document.getElementById("suivi-maj") ? 30_000 : 600_000);
}
$("mise-a-jour").addEventListener("click", () => ouvrirConfiguration("miseajour"));
minuteurMaj = setTimeout(surveillerMiseAJour, 1000);
