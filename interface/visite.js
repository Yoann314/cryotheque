"use strict";
/* Visite guidée : chaque étape montre pour de vrai ce dont elle parle, sur l'inventaire ouvert (un appareil
 * s'ouvre, une boîte sort, la recherche se lance…), sans rien y modifier. Les étapes qui n'ont rien à
 * montrer (inventaire vide) sont sautées. Elle se lance seule la première fois (mémorisé dans le
 * navigateur) et se relance depuis le menu ☰ ou la vue 3D. À la fin, l'écran de départ revient.
 * Échap passe la visite ; Entrée ou → avance ; ← revient.
 */

const CLE_VISITE = "cryotheque-visite-vue";

/** Ce que la visite montre : la boîte la plus remplie d'un appareil à racks, et un plateau s'il y en a un. */
const exempleVisite = { boite: null, plateau: null };

function choisirExemples() {
  const comptes = new Map();
  for (const t of Object.values(etat.tubes)) if (t.statut === "present") comptes.set(t.boite, (comptes.get(t.boite) || 0) + 1);
  const note = (b) => (b.genre === "grille" ? 1000 : 0) + (b.rack != null ? 500 : 0) + (comptes.get(b.id) || 0);
  exempleVisite.boite = Object.values(etat.boites).filter((b) => etat.appareils.some((a) => a.id === b.appareil))
    .sort((a, b) => note(b) - note(a))[0] || null;
  const objet = Object.values(etat.objets_poses || {})[0];
  exempleVisite.plateau = objet?.appareil || Object.keys(etat.plateaux_objets || {})[0]?.split(":")[0] || null;
}

function vueVisite(mode, appareil = null) {
  const actuel = ui.excel ? "excel" : ui.liste ? "liste" : ui.en3d ? "3d" : "2d";
  if (actuel !== mode || ui.recherche || ui.config || ui.tableur) choisirVue(mode);
  if (ui.appareil !== appareil || ui.boite || ui.revele || ui.objetPose) aller(appareil);
}

function ouvrirVisite() {
  if (!exempleVisite.boite) choisirExemples();
  if (!exempleVisite.boite) return;
  const { id } = exempleVisite.boite;
  if (ui.boite === id && ui.en3d) return;
  vueVisite("3d", exempleVisite.boite.appareil);
  ouvrirBoite(id);
}

/** telephone : étape montrée aussi (true) ou seulement (« seul ») sur téléphone, où l'écran n'a ni onglets ni tableur. */
const ETAPES_VISITE = [
  { cible: "#vue", preparer: () => vueVisite("3d"), telephone: true,
    titre: "Bienvenue dans Cryothèque 👋",
    texte: "Une minute pour voir les gestes de base, sur votre propre inventaire. Rien ne sera modifié. Tout est enregistré dans les fichiers Excel de l'équipe." },
  { cible: "#appareils",
    titre: "Les appareils",
    texte: "Chaque onglet est un appareil : congélateur, frigo, cuve d'azote. Le ＋ en ajoute un ; le bouton de gauche change de salle." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => vueVisite("3d", exempleVisite.boite.appareil), telephone: true,
    titre: "Ouvrir un appareil",
    texte: "Un clic sur un appareil ouvre sa porte. Glissez pour tourner autour, molette ou pincement pour zoomer." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => { vueVisite("3d"); revelerEn3D(exempleVisite.boite.id); },
    titre: "Sortir une boîte",
    texte: "Cliquez sur un rack pour le tirer, puis sur un tiroir ou une boîte. Un « + » marque une place libre. Un appui long sur une boîte permet de la porter ailleurs." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Dans la boîte",
    texte: "La boîte s'ouvre sur ses tubes. Cliquez un tube pour le prendre, un trou libre pour y ranger ; glissez un tube pour le déplacer." },
  { cible: "#fiche", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(), telephone: "seul",
    titre: "Dans la boîte",
    texte: "Touchez un tube pour voir sa fiche, le sortir, le remettre ou le déplacer." },
  { cible: "#tel-nav", preparer: () => vueVisite("3d"), telephone: "seul",
    titre: "Chercher",
    texte: "Tapez un nom en haut, ou scannez une étiquette. Le scanner sait aussi sortir ou remettre des tubes à la chaîne." },
  { cible: "#fiche .tableau-boite-defilement", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Le tableau des tubes",
    texte: "Chaque ligne est un tube. Cliquez une cellule pour l'écrire, comme dans un tableur. Colonnes choisit les variables affichées et leur ordre." },
  { cible: "#fiche .tableau-modeles", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Les modèles de tubes",
    texte: "Un modèle remplit d'avance les colonnes d'un type d'échantillon : plasmide, anticorps, cellules… Choisissez-en un ici ; « Gérer les modèles » crée ceux de l'équipe." },
  { cible: "#fiche .note-ajout, #fiche .note-collee", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Laisser une note",
    texte: "Un mot pour l'équipe sur une boîte ou un tube : couvercle fendu, lot à finir d'abord… La note reste collée dessus et se voit aussi sur les plans." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => vueVisite("2d", exempleVisite.boite.appareil),
    titre: "Le plan en 2D",
    texte: "Le même appareil, à plat, case par case. Un « + » crée une boîte à cet endroit ; une boîte se glisse d'une case à l'autre." },
  { cible: ".modifier-direct", si: () => exempleVisite.boite, preparer: () => vueVisite("2d", exempleVisite.boite.appareil),
    titre: "Modifier un appareil",
    texte: "Étages, racks, dimensions, nom : tout se change après coup avec ce bouton, sans perdre les boîtes." },
  { cible: "#vue", si: () => exempleVisite.plateau, preparer: () => vueVisite("3d", exempleVisite.plateau),
    titre: "Les plateaux",
    texte: "Étagères et paillasses portent des objets : portoirs, plaques, flacons. Cliquez sur une place libre pour en poser un." },
  { cible: "#appareils .bascule", preparer: () => vueVisite("excel"),
    titre: "Liste, 2D, 3D ou Excel",
    texte: "Quatre façons de voir le même inventaire. Ici, les classeurs tels qu'ils sont dans Excel, feuille par feuille." },
  { cible: "#vue .resultat", si: () => exempleVisite.boite, preparer: () => { vueVisite("liste"); $("recherche").value = exempleVisite.boite.contenu; chercher(exempleVisite.boite.contenu); },
    titre: "Chercher",
    texte: "Tapez un nom, une personne (@Alice) ou une adresse (FIFI-2-*). « Voir en 3D » montre où se trouve chaque résultat." },
  { cible: "#tags", preparer: () => { vueVisite("3d"); basculerFiltres(true); },
    titre: "Filtrer",
    texte: "Tags, statut, type, date : chaque choix s'applique aussitôt et le compte s'affiche en bas. « ⊘ » écarte un tag." },
  { cible: ".groupe-boutons",
    titre: "Annuler, rétablir",
    texte: "Une erreur ? ↶ annule la dernière action, ↷ la rétablit. Rien ne disparaît pour de bon : ce qu'on retire va dans la corbeille." },
  { cible: "#menu-principal .menu-contenu", preparer: () => { $("menu-principal").open = true; },
    titre: "Le menu ☰",
    texte: "Configuration, import, historique, corbeille, langue et thème. La visite guidée se relance d'ici." },
];

let visite = null;

function demarrerVisite() {
  arreterVisite(false);
  choisirExemples();
  const depart = { mode: ui.excel ? "excel" : ui.liste ? "liste" : ui.en3d ? "3d" : "2d", appareil: ui.appareil };
  const voile = h("div", { class: "visite-voile", onclick: (e) => { if (e.target === voile) avancerVisite(1); } });
  const projecteur = h("div", { class: "visite-projecteur", "aria-hidden": "true" });
  const bulle = h("div", { class: "visite-bulle", role: "dialog", "aria-modal": "true", "aria-live": "polite" });
  document.body.append(voile, projecteur, bulle);
  visite = { etape: 0, etapes: ETAPES_VISITE.filter((e) => (enTelephone() ? e.telephone : e.telephone !== "seul") && (!e.si || e.si())), depart, voile, projecteur, bulle,
    // Ce qui est montré bouge encore après le changement d'étape (fiche qui s'ouvre, résultats qui arrivent).
    suivi: setInterval(placerVisite, 200) };
  document.addEventListener("keydown", toucheVisite, true);
  window.addEventListener("resize", placerVisite);
  requestAnimationFrame(() => voile.classList.add("visible"));
  montrerEtape();
}

function arreterVisite(memoriser = true) {
  if (!visite) return;
  const { voile, projecteur, bulle, depart, suivi } = visite;
  visite = null;
  clearInterval(suivi);
  document.removeEventListener("keydown", toucheVisite, true);
  window.removeEventListener("resize", placerVisite);
  $("menu-principal").open = false;
  if (ui.panneauFiltres) basculerFiltres(false);
  choisirVue(depart.mode);
  aller(etat.appareils.some((a) => a.id === depart.appareil) ? depart.appareil : null);
  for (const el of [voile, projecteur, bulle]) el.classList.remove("visible");
  setTimeout(() => { voile.remove(); projecteur.remove(); bulle.remove(); }, 260);
  if (memoriser) localStorage.setItem(CLE_VISITE, "1");
}

document.addEventListener("cryotheque:langue", () => { if (visite) montrerEtape(); });

function avancerVisite(pas) {
  if (!visite) return;
  const suivante = visite.etape + pas;
  if (suivante < 0) return;
  if (suivante >= visite.etapes.length) return arreterVisite();
  visite.etape = suivante;
  montrerEtape();
}

function toucheVisite(e) {
  if (!visite) return;
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); arreterVisite(); }
  else if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); avancerVisite(1); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); avancerVisite(-1); }
}

function montrerEtape() {
  const v = visite;
  const etape = v.etapes[v.etape];
  $("menu-principal").open = false;
  if (ui.panneauFiltres) basculerFiltres(false);
  etape.preparer?.();
  const derniere = v.etape === v.etapes.length - 1;
  v.bulle.classList.remove("visible");
  // La bulle disparaît, le projecteur glisse vers la cible, puis la nouvelle bulle apparaît.
  setTimeout(() => {
    if (visite !== v) return;
    v.bulle.replaceChildren(
      h("div", { class: "visite-points", "aria-hidden": "true" },
        v.etapes.map((_, i) => h("i", { class: i === v.etape ? "actif" : i < v.etape ? "fait" : "" }))),
      h("h3", {}, traduire(etape.titre)),
      h("p", {}, traduire(etape.texte)),
      h("div", { class: "actions" },
        derniere ? null : h("button", { type: "button", class: "discret", onclick: () => arreterVisite() }, traduire("Passer la visite")),
        v.etape > 0 ? h("button", { type: "button", onclick: () => avancerVisite(-1) }, traduire("← Précédent")) : null,
        h("button", { type: "button", class: "principal", onclick: () => avancerVisite(1) },
          traduire(derniere ? "Commencer" : v.etape === 0 ? "C'est parti →" : "Suivant →"))));
    placerVisite();
    v.bulle.classList.add("visible");
    v.bulle.querySelector(".principal")?.focus({ preventScroll: true });
  }, v.bulle.childElementCount ? 180 : 0);
  placerVisite();
}

function placerVisite() {
  const v = visite;
  if (!v) return;
  const etape = v.etapes[v.etape];
  const cible = [...document.querySelectorAll(etape.cible)].find((x) => x.getBoundingClientRect().height > 0);
  // Un élément de la fiche peut être plus bas : on l'amène sous les yeux, une seule fois.
  if (cible && v.amenee !== etape && cible.closest("#fiche")) { v.amenee = etape; cible.scrollIntoView({ block: "center" }); }
  const r = cible?.getBoundingClientRect();
  const visibleCible = r && r.width > 0 && r.height > 0;
  const marge = 6;
  if (visibleCible) {
    const haut = Math.max(4, r.top - marge), gauche = Math.max(4, r.left - marge);
    const largeur = Math.min(innerWidth - gauche - 4, r.width + 2 * marge);
    const hauteur = Math.min(innerHeight - haut - 4, r.height + 2 * marge);
    Object.assign(v.projecteur.style, { top: `${haut}px`, left: `${gauche}px`, width: `${largeur}px`, height: `${hauteur}px` });
    v.projecteur.classList.add("visible");
    v.voile.classList.add("transparent");
  } else {
    v.projecteur.classList.remove("visible");
    v.voile.classList.remove("transparent");
  }
  // Bulle sous la cible si la place le permet, sinon au-dessus, sinon au centre de l'écran.
  const b = v.bulle;
  const lb = Math.min(380, innerWidth - 24);
  b.style.width = `${lb}px`;
  const hb = b.offsetHeight || 180;
  let top, left;
  if (!visibleCible) { top = (innerHeight - hb) / 2; left = (innerWidth - lb) / 2; }
  // Grande zone : la bulle se pose à côté s'il y a la place, sinon en bas, pour ne pas cacher ce qu'elle montre.
  else if (r.height > innerHeight * 0.5) {
    const cote = r.left - lb - 14 > 12 ? r.left - lb - 14 : r.right + 14 + lb < innerWidth ? r.right + 14 : null;
    top = cote == null ? Math.min(r.bottom, innerHeight) - hb - 18 : Math.max(12, r.top + 24);
    left = cote ?? Math.min(innerWidth - lb - 12, Math.max(12, r.left + 18));
  }
  else {
    top = r.bottom + 14 + hb < innerHeight ? r.bottom + 14 : Math.max(12, r.top - hb - 14);
    left = Math.min(innerWidth - lb - 12, Math.max(12, r.left + r.width / 2 - lb / 2));
  }
  Object.assign(b.style, { top: `${top}px`, left: `${left}px` });
}

window.demarrerVisite = demarrerVisite;

// Première utilisation : on attend que l'inventaire soit affiché, puis on lance la visite.
$("visite-guidee")?.addEventListener("click", () => { $("menu-principal").open = false; demarrerVisite(); });
if (!localStorage.getItem(CLE_VISITE)) {
  const attendre = setInterval(() => {
    // Un inventaire encore vide montre d'abord les premiers pas : il n'y a rien à visiter.
    if (typeof etat !== "undefined" && etat?.appareils.length && document.querySelector("#appareils button")) {
      clearInterval(attendre);
      setTimeout(() => { if (!localStorage.getItem(CLE_VISITE) && !visite) demarrerVisite(); }, 700);
    }
  }, 300);
  setTimeout(() => clearInterval(attendre), 60000);
}
