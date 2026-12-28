"use strict";
/* Visite guidée : chaque étape montre pour de vrai ce dont elle parle, sur l'inventaire ouvert (un appareil
 * s'ouvre, une boîte sort, la recherche se lance…), sans rien y modifier. Deux gestes se font
 * soi-même : l'écran reste cliquable sous le projecteur et la visite avance quand le geste est fait. Les étapes qui
 * n'ont rien à montrer (inventaire vide) sont sautées. Elle se lance seule la première fois (mémorisé dans le
 * navigateur) et se relance depuis le menu ☰ ou la vue 3D. À la fin, l'écran de départ revient.
 * Échap passe la visite ; Entrée ou → avance ; ← revient.
 */

const CLE_VISITE = "cryotheque-visite-vue";

/** Ce que la visite montre : la boîte de tubes la plus remplie d'un rack, sinon la plus remplie de toutes. */
const exempleVisite = { boite: null };

function choisirExemples() {
  const comptes = new Map();
  for (const t of Object.values(etat.tubes)) if (t.statut === "present") comptes.set(t.boite, (comptes.get(t.boite) || 0) + 1);
  const racks = etat.appareils.flatMap((a) => (a.racks || []).map((r) => `${r.adresse}-`));
  const note = (b) => (b.genre === "grille" ? 2000 : 0) + (b.lames ? 0 : 1000) + (racks.some((r) => b.adresse.startsWith(r)) ? 500 : 0) + (comptes.get(b.id) || 0);
  exempleVisite.boite = Object.values(etat.boites).filter((b) => etat.appareils.some((a) => a.id === b.appareil))
    .sort((a, b) => note(b) - note(a))[0] || null;
}

function vueVisite(mode, appareil = null) {
  const actuel = ui.excel ? "excel" : ui.liste ? "liste" : ui.en3d ? "3d" : "2d";
  if (actuel !== mode || ui.recherche || ui.config || ui.tableur) choisirVue(mode);
  if (ui.appareil !== appareil || ui.boite || ui.revele || ui.objetPose) aller(appareil);
}

function ouvrirVisite() {
  if (!exempleVisite.boite) choisirExemples();
  if (!exempleVisite.boite) return;
  // La boîte que la personne vient de sortir reste ouverte, si elle a un tableau de tubes.
  if (ui.boite && ui.en3d && etat.boites[ui.boite]?.genre === "grille") return;
  const { id } = exempleVisite.boite;
  vueVisite("3d", exempleVisite.boite.appareil);
  ouvrirBoite(id);
}

/** telephone : étape montrée aussi (true) ou seulement (« seul ») sur téléphone, où l'écran n'a ni onglets ni tableur.
 * essai : la personne fait le geste elle-même ; dès qu'il est fait, la visite avance. « Montrez-moi » le fait à sa place. */
const ETAPES_VISITE = [
  { cible: "#vue", preparer: () => vueVisite("3d"), telephone: true,
    titre: "Bienvenue dans Cryothèque 👋",
    texte: "Une minute pour ouvrir un appareil, sortir une boîte et retrouver un tube. Rien n'est modifié dans votre inventaire." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => vueVisite("3d"), essai: () => !!ui.appareil, telephone: true,
    titre: "À vous : ouvrez un appareil",
    texte: "Cliquez sur un congélateur, un frigo ou une cuve : la porte s'ouvre. Glissez pour tourner autour, molette ou pincement pour zoomer." },
  { cible: "#vue", si: () => exempleVisite.boite, essai: () => !!ui.boite,
    // L'appareil que la personne vient d'ouvrir reste ouvert, s'il contient des boîtes.
    preparer: () => { if (!ui.appareil || ui.boite || !Object.values(etat.boites).some((b) => b.appareil === ui.appareil)) vueVisite("3d", exempleVisite.boite.appareil); },
    titre: "À vous : sortez une boîte",
    texte: "Cliquez sur un rack ou un tiroir pour le tirer, puis sur une boîte. Un « + » marque une place libre, pour ranger une nouvelle boîte." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Dans la boîte",
    texte: "Cliquez un tube pour le prendre, un trou libre pour y ranger. Glissez un tube, une boîte ou un rack pour le changer de place." },
  { cible: "#fiche", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(), telephone: "seul",
    titre: "Dans la boîte",
    texte: "Touchez un tube pour voir sa fiche, le sortir, le remettre ou le déplacer." },
  { cible: "#tel-nav", preparer: () => vueVisite("3d"), telephone: "seul",
    titre: "Chercher",
    texte: "Tapez un nom en haut, ou scannez une étiquette. Le scanner sait aussi sortir ou remettre des tubes à la chaîne." },
  { cible: "#fiche .tableau-boite-defilement", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Le tableau des tubes",
    texte: "Chaque ligne est un tube. Écrivez dans les cellules comme dans un tableur, ou collez un tableau copié depuis Excel avec « Ajout en série »." },
  { cible: "#fiche .tableau-modeles", si: () => exempleVisite.boite, preparer: () => ouvrirVisite(),
    titre: "Les modèles de tubes",
    texte: "Un modèle remplit d'avance les colonnes d'un type d'échantillon : plasmide, anticorps, cellules… Choisissez-en un ici ; « Gérer les modèles » crée ceux de l'équipe." },
  { cible: "#vue .liste-cadre", si: () => exempleVisite.boite, preparer: () => { vueVisite("liste"); $("recherche").value = exempleVisite.boite.contenu; chercher(exempleVisite.boite.contenu); },
    titre: "Chercher",
    texte: "Tapez un nom, une personne (@Alice) ou une adresse (FIFI-2-*). L'épingle, au bout de la ligne, montre en 3D où se trouve la boîte." },
  { cible: "#vue", si: () => exempleVisite.boite, preparer: () => vueVisite("3d", exempleVisite.boite.appareil),
    titre: "À l'image de votre labo",
    texte: "Cliquez sur le nom d'un rack, d'un tiroir ou d'une étagère pour l'écrire sur place. Le bouton « Modifier », en haut à gauche, change les étages, les racks et les dimensions." },
  { cible: "#appareils .bascule", preparer: () => vueVisite("excel"),
    titre: "Liste, 2D, 3D ou Excel",
    texte: "Quatre façons de voir le même inventaire. Tout est gardé dans de vrais fichiers Excel." },
  { cible: ".groupe-boutons", preparer: () => vueVisite("3d"),
    titre: "Annuler, rétablir",
    texte: "Une erreur ? ↶ annule la dernière action, ↷ la rétablit. Rien ne disparaît pour de bon : ce qu'on retire va dans la corbeille." },
  { cible: "#menu-principal .menu-contenu", preparer: () => { $("menu-principal").open = true; },
    titre: "Le menu ☰",
    texte: "Étiquettes, import, prêts, contrôle, sauvegarde, langue et thème. La visite guidée se relance d'ici." },
  { cible: "#avis-bouton, #ecrire-auteur", preparer: () => { vueVisite("3d"); if (enTelephone()) $("menu-principal").open = true; }, telephone: true, avis: true,
    titre: "Un bug, une idée ? Écrivez-moi",
    texte: "Cryothèque avance grâce à vos messages. Dès que quelque chose coince ou qu'une fonction vous manque, dites-le-moi par ce bouton. Pas de compte à créer : le message m'arrive directement." },
];

let visite = null;

function demarrerVisite() {
  arreterVisite(false);
  choisirExemples();
  const depart = { mode: ui.excel ? "excel" : ui.liste ? "liste" : ui.en3d ? "3d" : "2d", appareil: ui.appareil };
  const voile = h("div", { class: "visite-voile", onclick: (e) => { if (e.target === voile && !voile.classList.contains("essai")) avancerVisite(1); } });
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
  // Pendant un essai, la personne peut être en train d'écrire (un nom, une boîte) : ces touches sont pour elle.
  if (!visite || document.querySelector("dialog[open]") || (e.target.matches?.("input, textarea, select, [contenteditable]") && !e.target.closest(".visite-bulle") && visite.etapes[visite.etape].essai)) return;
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
  v.reussie = false;
  v.voile.classList.toggle("essai", !!etape.essai);
  v.projecteur.classList.toggle("essai", !!etape.essai);
  const derniere = v.etape === v.etapes.length - 1;
  v.bulle.classList.remove("visible");
  // La bulle disparaît, le projecteur glisse vers la cible, puis la nouvelle bulle apparaît.
  setTimeout(() => {
    if (visite !== v) return;
    v.bulle.replaceChildren(
      h("div", { class: "visite-avance" }, h("progress", { max: v.etapes.length, value: v.etape + 1, "aria-hidden": "true" }),
        h("small", {}, texteBrut(`${v.etape + 1} / ${v.etapes.length}`))),
      h("h3", {}, traduire(etape.titre)),
      h("p", {}, traduire(etape.texte)),
      h("div", { class: "actions" },
        derniere ? null : h("button", { type: "button", class: "discret", onclick: () => arreterVisite() }, traduire("Passer la visite")),
        v.etape > 0 ? h("button", { type: "button", onclick: () => avancerVisite(-1) }, traduire("← Précédent")) : null,
        etape.avis ? h("button", { type: "button", onclick: () => { arreterVisite(); CryoAvis.ouvrir(); } }, traduire("Écrire maintenant")) : null,
        h("button", { type: "button", class: etape.essai ? null : "principal", onclick: () => avancerVisite(1) },
          traduire(derniere ? "Commencer" : v.etape === 0 ? "C'est parti →" : etape.essai ? "Montrez-moi →" : "Suivant →"))));
    placerVisite();
    v.bulle.classList.add("visible");
    v.bulle.querySelector(".actions button:last-child")?.focus({ preventScroll: true });
  }, v.bulle.childElementCount ? 180 : 0);
  placerVisite();
}

function placerVisite() {
  const v = visite;
  if (!v) return;
  const etape = v.etapes[v.etape];
  if (etape.essai && !v.reussie && etape.essai()) {
    v.reussie = true;
    v.bulle.querySelector(".actions")?.replaceChildren(h("strong", { class: "visite-bravo", role: "status" }, traduire("✓ C'est ça !")));
    setTimeout(() => { if (visite === v && v.etapes[v.etape] === etape) avancerVisite(1); }, 1300);
  }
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
    // Pendant un essai, le voile a un trou : seul ce qui est éclairé répond aux clics.
    v.voile.style.clipPath = etape.essai ? `path(evenodd, "M0 0H${innerWidth}V${innerHeight}H0Z M${gauche} ${haut}h${largeur}v${hauteur}h${-largeur}Z")` : "";
    v.projecteur.classList.add("visible");
    v.voile.classList.add("transparent");
  } else {
    v.projecteur.classList.remove("visible");
    v.voile.style.clipPath = "";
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
