/* L'atelier : l'appareil occupe tout l'écran, on le compose à la main.
 *
 * On choisit un appareil au salon, on glisse des pièces de la réserve jusque dans l'appareil, on les
 * déplace, on tire ses cotes. Une seule fenêtre et un seul moteur 3D, gardés d'une ouverture à l'autre. */
import { bilan, contenuDe, cotes, deplacable, deplacer, depuisAppareil, dupliquer, etirer, famille, inserer, niveauDe, placeNaturelle,
  porteObjets, poserRack, premierePlace, rack, reglerHauteur, reglerTiroirs, retirable, tiroirOccupe, versDescription } from "./modele.js";
import { fondDegrade } from "../lumiere.js";
import { Facade } from "./facade.js";
import { etirerCote, oter, porter, suivre, tourner } from "./gestes.js";
import { Habillage } from "./habillage.js";
import { bulle, reserve } from "./reglages.js";
import { Salon, TYPES } from "./salon.js";
import { Theatre, Vue, angleDe, desserrer, mouvementReduit, reglerCote } from "./scene.js";

const CLE_VU = "cryo-atelier-vu";
const MAX_HISTORIQUE = 60;
let theatre = null;                                // gardé : un moteur 3D est long à créer

export async function ouvrirAtelier(appareil = null, copie = false) {
  if (document.getElementById("dialogue-appareil")?.open) return;
  try { theatre ||= new Theatre(document.createElement("canvas")); }
  catch { return message("La 3D n'est pas disponible sur ce poste : activez l'accélération graphique du navigateur pour composer un appareil.", true); }
  new Atelier(appareil, copie);
}

class Atelier {
  /** reprise : { m, contenu, photo } d'un appareil qui n'a pas pu être enregistré, remis sur l'établi tel quel. */
  constructor(appareil, copie, reprise = null) {
    this.passe = []; this.futur = [];
    this.images = new Map();                       // vignettes de la réserve
    this.salon = this.vue = this.habillage = this.cellule = null;
    this.contenu = this.facade = null;
    this.photo = reprise?.photo;                   // photo de façade choisie ici ; "" : retirée ; undefined : inchangée
    this.choisi = null;
    this.dernier = 0;
    this.construire();
    this.dialogue.showModal();
    this.taille();
    this.observateur = new ResizeObserver(() => { this.taille(); this.reveiller(); });
    this.observateur.observe(this.dialogue);
    this.surPalette = () => this.peindreFond();
    window.addEventListener("cryo-palette", this.surPalette);
    if (reprise) { this.composer(reprise.m, reprise.contenu); this.depart = null; }
    else if (appareil && !copie) this.composer(depuisAppareil(appareil, etat.configuration.gabarits_racks), contenuDe(etat, appareil));
    else if (appareil) this.copier(appareil);
    else this.allerAuSalon();
  }

  // --- Fenêtre ------------------------------------------------------------------------------------------

  construire() {
    document.getElementById("dialogue-appareil")?.remove();
    const bouton = (attributs, ...contenu) => h("button", { type: "button", ...attributs }, ...contenu);
    this.fondu = h("canvas", { class: "atelier-fondu", "aria-hidden": "true" });
    this.surface = h("div", { class: "atelier-surface", tabindex: 0, role: "application",
      "aria-label": "Appareil en 3D. Flèches : choisir un étage. Alt et flèches : le déplacer. Suppr : le retirer.",
      onpointerdown: (e) => this.appuyer(e), onpointermove: (e) => this.survoler(e), onpointerleave: () => this.survoler(null),
      onwheel: (e) => this.zoomer(e), ondblclick: (e) => this.revenir(e) });
    this.nom = h("input", { class: "atelier-nom", maxlength: 40, autocomplete: "off", spellcheck: "false", "aria-label": "Nom de l'appareil", placeholder: "Nom de l'appareil",
      title: "Le nom sert d'adresse : FIFI-2-3-1-4.", oninput: () => { this.m.nom = this.nom.value; this.nom.removeAttribute("aria-invalid"); this.ajusterNom(); this.renommer(); },
      onkeydown: (e) => { if (e.key === "Enter") this.surface.focus(); } });
    this.puces = h("div", { class: "atelier-puces" });
    this.retour = bouton({ class: "atelier-retour", onclick: () => this.retourSalon() }, iconeInterface("←"), h("span", {}, "Autre appareil"));
    this.annuler = bouton({ title: "Annuler", "aria-label": "Annuler", onclick: () => this.remonterTemps(-1) }, iconeInterface("↶"));
    this.refaire = bouton({ title: "Rétablir", "aria-label": "Rétablir", onclick: () => this.remonterTemps(1) }, iconeInterface("↷"));
    this.dock = h("div", { class: "atelier-reserve", role: "group", "aria-label": "Pièces à ajouter" });
    this.conseil = h("p", { class: "atelier-conseil" });
    this.total = h("aside", { class: "atelier-total" });
    this.zoneBulle = h("div", { class: "atelier-zone-bulle" });
    this.avis = h("div", { class: "atelier-avis", role: "status", "aria-live": "polite", hidden: true });
    this.etabli = h("div", { class: "atelier-etabli" }, this.surface,
      h("header", { class: "atelier-haut" }, this.retour, h("div", { class: "atelier-identite" }, this.nom, this.puces),
        h("div", { class: "atelier-temps" }, this.annuler, this.refaire), bouton({ class: "atelier-fermer", "aria-label": "Fermer", onclick: () => this.quitter() }, "×")),
      this.zoneBulle,
      h("footer", { class: "atelier-bas" }, h("div", { class: "atelier-milieu" }, this.conseil, this.dock), this.total));
    this.etabli.hidden = true;
    theatre.toile.className = "atelier-toile";
    theatre.toile.setAttribute("aria-hidden", "true");
    this.dialogue = h("dialog", { id: "dialogue-appareil", class: "atelier", "aria-label": "Composer un appareil", onclose: () => this.nettoyer(),
      oncancel: (e) => e.preventDefault(), onkeydown: (e) => this.clavier(e) }, theatre.toile, this.fondu, this.etabli, this.avis);
    this.peindreFond();
    document.body.append(this.dialogue);
  }
  peindreFond() { this.dialogue.style.backgroundImage = `url(${fondDegrade().image.toDataURL()})`; }

  taille() {
    this.l = this.dialogue.clientWidth; this.h = this.dialogue.clientHeight;
    const change = theatre.ajuster(this.l, this.h, Boolean(window.Vue3D?.economie?.()));
    if (this.salon && !this.salon.element.hidden) { this.salon.mesurer(); if (change) this.salon.redessiner(); }
    if (this.vue) { this.vue.sale = true; this.cadrer(); if (this.choisi || this.facade.fermee) this.dessinerBulle(); }
  }
  /** Marges occupées par l'interface, mesurées sur la page. */
  marges() {
    const haut = this.etabli.querySelector(".atelier-haut").getBoundingClientRect().bottom, bas = this.h - this.conseil.getBoundingClientRect().top;
    const cote = this.l > 900 ? 330 : this.l > 640 ? 90 : 34;
    // En étroit, le panneau de la façade couvre le bas : la porte entière se tient au-dessus.
    if (this.facade?.fermee && this.l <= 900) return [haut + 58, 30, (this.zoneBulle.firstChild?.offsetHeight || 0) + 30, 30];
    // En étroit, les cotes de profondeur et de largeur se posent l'une sous l'autre : il leur faut deux lignes.
    return [haut + 58, cote, bas + (this.l > 640 ? 62 : 100), this.l > 900 ? 230 : this.l > 640 ? 110 : 64];
  }
  cadrer(options) { this.vue.cadrer(this.l, this.h, this.marges(), options); }

  /** Dessine tant que quelque chose bouge, puis s'arrête. */
  reveiller() {
    if (this.image) return;
    this.dernier = 0;
    const tour = (t) => {
      this.image = requestAnimationFrame(tour);
      if (theatre.economie && this.dernier && t - this.dernier < 32) return;
      const dt = this.dernier ? Math.min(0.05, (t - this.dernier) / 1000) : 0.016;
      this.dernier = t;
      let bouge = false;
      if (this.vue) {
        bouge = this.vue.avancer(dt);
        if (bouge) { theatre.dessiner(this.vue, { x: 0, y: 0, l: this.l, h: this.h }); this.habillage.placer(); this.facade.placer(); }
      } else if (this.salon) bouge = this.salon.avancer(dt);
      if (!bouge) { cancelAnimationFrame(this.image); this.image = 0; }
    };
    this.image = requestAnimationFrame(tour);
  }

  /** Fige l'écran actuel par-dessus la toile et le laisse s'effacer. `trou` : zone reprise tout de suite en 3D. */
  fondre(trou = null) {
    const { toile } = theatre, f = this.fondu;
    if (mouvementReduit()) return;
    f.width = toile.width; f.height = toile.height;
    const c = f.getContext("2d"), r = toile.width / this.l;
    c.drawImage(toile, 0, 0);
    if (trou) c.clearRect(trou.x * r, trou.y * r, trou.l * r, trou.h * r);
    f.getAnimations().forEach((a) => a.cancel());
    f.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 260, easing: "ease-out", fill: "forwards" });
  }

  // --- Salon --------------------------------------------------------------------------------------------

  allerAuSalon() {
    if (!this.salon) {
      this.salon = new Salon(theatre, { choisir: (c) => this.choisirType(c), copier: (a) => { this.salon.element.hidden = true; this.fondre(); this.copier(a); },
        fermer: () => this.quitter(), reveiller: () => this.reveiller() });
      this.dialogue.append(this.salon.element);
    }
    this.salon.element.hidden = false;
    this.etabli.hidden = true;
    this.dialogue.classList.add("au-salon");
    theatre.effacer();
    this.salon.mesurer();
    this.salon.redessiner();
    this.reveiller();
  }
  choisirType(c) {
    const depart = this.salon.marges(c, this.l, this.h);
    this.fondre(c.rect);
    this.salon.element.hidden = true;
    this.cellule = c;
    this.photo = c.photo;
    const m = structuredClone(c.m);
    m.piece ||= ui.salle || "";
    m.nom ||= nomLibre(c.base);
    this.composer(m, null, { depart, angle: { ...c.vue.angle }, ouverture: c.vue.ouverture * 0.78 });   // la même porte, qui s'ouvrira plus grand
  }
  copier(a) {
    const m = depuisAppareil(a, etat.configuration.gabarits_racks, true), type = TYPES.find(([t, , , allure]) => t === m.type && allure === m.allure);
    m.origine = null;                              // un appareil neuf : rien ne le relie à son modèle
    m.nom = nomLibre(type?.[4] || a.nom);
    this.cellule = null;
    this.photo = undefined;
    this.composer(m, null);
  }
  async retourSalon() {
    if (!this.cellule && this.passe.length && !await confirmer("Choisir un autre appareil ?", ["Celui que vous composez sera abandonné."], "Choisir un autre appareil")) return;
    this.fondre();
    if (this.cellule) { this.salon.garder(this.cellule, this.m); this.cellule.photo = this.photo; }
    this.rangerVue();
    this.allerAuSalon();
    (this.cellule?.bouton || this.salon.cellules[0].bouton).focus();
  }

  // --- Établi -------------------------------------------------------------------------------------------

  /** Pose un modèle sur l'établi. `arrivee` : d'où il vient au salon, pour continuer le mouvement. */
  composer(m, contenu, arrivee = null) {
    this.m = this.montre = m;
    this.depart = sansFacade(m);
    this.contenu = contenu;
    this.passe = []; this.futur = [];
    this.choisi = null;
    this.images.clear();
    this.etabli.hidden = false;
    this.dialogue.classList.remove("au-salon");
    this.retour.hidden = Boolean(m.edition);
    this.vue = new Vue(theatre, { ombres: !theatre.economie });
    const [lacet, tangage] = angleDe(m);
    Object.assign(this.vue.angle, arrivee?.angle || { lacet, tangage, zoom: 1 });
    this.facade = new Facade(this);
    this.vue.surMontage = () => this.facade.coller();
    this.vue.montrer(m, contenu);
    this.facade.charger();
    this.vue.ouverture = arrivee?.ouverture || 0;
    this.vue.ouvertureVoulue = 1;
    this.habillage = new Habillage(this.vue, { surTirer: (axe, e) => this.tirer(axe, e), surCompter: (axe, delta) => this.compter(axe, delta),
      surEtage: (id, e) => (e ? this.saisir(id, e) : this.choisir(id === this.choisi ? null : id)), surTouche: (id, e) => this.touche(id, e),
      surMesure: (quoi, valeur) => this.mesurer(quoi, valeur) });
    this.surface.after(this.habillage.traits, this.habillage.couche);
    this.nom.value = m.nom;
    this.ajusterNom();
    this.rafraichir();
    theatre.effacer();
    if (arrivee) { this.vue.cadrer(this.l, this.h, arrivee.depart, { aussitot: true }); this.vue.angle.zoom = 1; this.cadrer(); }
    else { this.vue.angle.zoom = 1.18; this.cadrer({ aussitot: true }); this.vue.angle.zoom = 1; this.vue.recadrer(); }
    if (!localStorage.getItem(CLE_VU)) this.montrerGeste();
    this.surface.focus({ preventScroll: true });
    this.reveiller();
  }
  rangerVue() {
    this.vue?.fermer();
    this.habillage?.traits.remove();
    this.habillage?.couche.remove();
    this.dialogue.classList.remove("porte-fermee");
    this.vue = this.habillage = this.facade = null;
  }
  /** Main qui glisse de la réserve vers l'appareil, la toute première fois. */
  montrerGeste() {
    this.main?.remove();
    this.main = h("div", { class: "atelier-main", "aria-hidden": "true" }, texteBrut("👆"));
    this.etabli.append(this.main);
  }
  oublierGeste() {
    if (!this.main) return;
    this.main.remove(); this.main = null;
    try { localStorage.setItem(CLE_VU, "1"); } catch { /* stockage indisponible */ }
  }

  // Ce que les gestes et les réglages demandent à l'atelier

  porte(retirable) {
    this.facade.basculer(false);
    this.vue.fige = true;
    this.oublierGeste();
    this.zoneBulle.replaceChildren();
    this.dialogue.classList.add("en-port");
    this.dialogue.classList.toggle("retirable", Boolean(retirable));
    this.dire(null);
    this.conseiller();
  }
  /** Montre un modèle d'essai, sans l'adopter. */
  essayer(m) {
    this.montre = m;
    this.vue.montrer(m, this.contenu);
    this.habillage.composer(m);
    this.compterBoites(m);
    this.reveiller();
  }
  /** Fin d'un geste : adopte `m` s'il change quelque chose, et choisit la pièce `id`. */
  conclure(m = null, id = undefined) {
    if (!this.vue) return;                       // la réponse à une question arrive après la fermeture
    const porte = this.dialogue.classList.contains("en-port"), avant = pieces(this.m);
    this.vue.fige = false;
    this.dialogue.classList.remove("en-port", "retirable");
    this.habillage.porter(null);
    if (m && m !== this.m) desserrer(m);
    if (m && m !== this.m && signature(m) !== signature(this.m)) {
      this.passe.push(this.m);
      if (this.passe.length > MAX_HISTORIQUE) this.passe.shift();
      this.futur = [];
      this.m = m;
    }
    this.montre = this.m;
    this.vue.montrer(this.m, this.contenu);
    if (id !== undefined) this.choisi = id;
    this.rafraichir();
    if (porte && pieces(this.m) < avant) this.dire("Pièce retirée.", true);
    // La pièce tenue ou le bouton cliqué a pu disparaître : le clavier reste dans l'atelier.
    if (!this.dialogue.contains(document.activeElement)) this.surface.focus({ preventScroll: true });
    this.reveiller();
  }
  /** Applique un geste à une copie ; il rend null ou faux s'il n'y a rien à faire. */
  regler(geste, id = undefined) {
    const t = structuredClone(this.m), r = geste(t);
    if (r === null || r === false) return null;
    this.conclure(t, id === undefined ? undefined : id(r));
    return r;
  }
  occupe = (t) => tiroirOccupe(this.contenu, t);
  /** Pourquoi cette pièce ne peut pas quitter l'appareil, ou null. */
  empeche(id) {
    const n = niveauDe(this.m, id);
    if (!retirable(this.m, id)) return "Il faut garder au moins un étage.";
    return n?.id === id && porteObjets(this.contenu, n) ? "Des objets y sont posés : déplacez-les d'abord." : null;
  }
  reposer() { this.surface.classList.remove("tourne"); }
  refuser(texte) { this.dire(texte); return null; }
  dupliquer(id) {
    if (!this.regler((t) => dupliquer(t, id), (neuf) => neuf)) this.dire("Plus une place libre : ajoutez un étage, ou élargissez l'appareil.");
  }
  retirer(id) {
    const refus = this.empeche(id), t = !refus && oter(this, id);
    if (!t) return this.dire(refus || "Il faut garder au moins un étage.");
    this.conclure(t, null);
    this.dire("Pièce retirée.", true);
    this.surface.focus({ preventScroll: true });
  }
  choisir(id) { if (id) this.facade.basculer(false); this.choisi = id; this.rafraichir(); this.reveiller(); }

  // Souris, doigt, clavier

  saisir(id, e) {
    e.preventDefault();
    if (e.button) return;
    const { clientX: x, clientY: y } = e, estRack = niveauDe(this.m, id).id !== id;
    if (!estRack && !deplacable(this.m, id)) return;
    suivre(this.surface, e, () => porter(this, { id }, x, y));
  }
  appuyer(e) {
    if (e.button) return;
    this.surface.focus({ preventScroll: true });
    if (this.facade.fermee) return this.appuyerFacade(e);
    const { clientX: x, clientY: y } = e, cible = this.vue.sous(x, y), piece = cible?.piece;
    const mobile = piece && (piece.rack || deplacable(this.m, piece.id));
    suivre(this.surface, e, () => {
      if (mobile) return porter(this, { id: piece.id }, x, y);
      this.surface.classList.add("tourne");
      this.habillage.survoler(null);
      return tourner(this, x, y);
    }, () => {
      if (cible?.place) return this.regler((t) => poserRack(t, cible.place.niveau, cible.place.position, rack(cible.place.position, t.rackChoisi)), (neuf) => neuf);
      this.choisir(piece && piece.id !== this.choisi ? piece.id : null);
    });
  }
  /** Porte fermée : on saisit ce qu'elle porte, ou l'on tourne autour de l'appareil. */
  appuyerFacade(e) {
    const { clientX: x, clientY: y } = e, active = this.facade.active;
    suivre(this.surface, e, () => {
      const geste = active && this.facade.saisir(x, y);
      if (geste) return geste;
      this.surface.classList.add("tourne");
      return tourner(this, x, y);
    }, () => active && this.facade.choisir(this.facade.sous(x, y)?.sorte));
  }
  survoler(e) {
    if (!this.vue || this.vue.tenu || this.surface.classList.contains("tourne")) return;
    if (this.facade.fermee) return this.facade.active && e?.buttons !== 1 ? this.facade.survoler(e?.clientX, e?.clientY) : undefined;
    const cible = e && this.vue.sous(e.clientX, e.clientY), cle = cible && (cible.piece?.id || `${cible.place.niveau}:${cible.place.position}`);
    if (cle === this.survole) return;
    this.survole = cle;
    this.surface.style.cursor = !cible ? "" : cible.place ? "copy" : cible.piece.rack || deplacable(this.m, cible.piece.id) ? "grab" : "pointer";
    this.habillage.survoler(cible);
    this.habillage.placer();
  }
  zoomer(e) {
    e.preventDefault();
    const { angle } = this.vue;
    angle.zoom = Math.min(1.7, Math.max(0.35, angle.zoom * Math.exp(e.deltaY * (e.ctrlKey ? 0.01 : 0.0016))));
    this.vue.recadrer();
    this.reveiller();
  }
  revenir(e) {
    if (this.facade.fermee ? this.facade.active && this.facade.sous(e.clientX, e.clientY) : this.vue.sous(e.clientX, e.clientY)) return;
    const [lacet, tangage] = angleDe(this.m);
    Object.assign(this.vue.angle, this.facade.fermee ? { lacet: 0, tangage: 0.02, zoom: 1 } : { lacet, tangage, zoom: 1 });
    this.vue.recadrer();
    this.reveiller();
  }
  tirer(axe, e) {
    e.preventDefault();
    if (e.button) return;
    suivre(this.surface, e, () => { this.vue.fige = true; this.oublierGeste(); this.zoneBulle.replaceChildren(); return etirerCote(this, axe, e.clientX, e.clientY); });
  }
  /** Mesure saisie au clavier : { axe } pour l'appareil, { id } pour un étage ou une rangée. */
  mesurer({ axe, id }, valeur) {
    if (axe) this.regler((t) => reglerCote(t, axe, valeur));
    else if (famille(this.m) === "facade") this.regler((t) => reglerTiroirs(t, id, { hauteur: valeur }, this.occupe));
    else this.regler((t) => reglerHauteur(t, id, valeur));
    const obtenu = axe && this.vue.montage.cm[axe];
    if (axe && Math.abs(obtenu - valeur) > 1) this.dire(texteBrut(traduire("Au plus près, avec ces pièces : {} cm.").replace("{}", obtenu)));
  }
  compter(axe, delta) { this.regler((t) => etirer(t, axe, cotes(t)[axe].n + delta)); }

  /** Ajoute une pièce de la réserve à sa place naturelle. */
  ajouter(p) {
    this.facade.basculer(false);
    this.oublierGeste();
    let refus = "L'appareil est plein : douze étages au plus.";
    const ok = this.regler((t) => {
      const piece = p.creer(t);
      if (!piece.modele) return inserer(t, piece, placeNaturelle(t, piece.genre));
      refus = "Plus une place libre : ajoutez un étage, ou élargissez l'appareil.";
      const place = premierePlace(t, this.choisi && niveauDe(t, this.choisi));
      return place && poserRack(t, place.niveau, place.position, piece);
    }, (neuf) => neuf);
    if (!ok) this.dire(refus);
  }

  /** Flèches sur un étage : aller au voisin, ou le déplacer avec Alt. */
  touche(id, e) {
    const monte = { ArrowUp: 1, ArrowDown: -1, ArrowRight: 1, ArrowLeft: -1 }[e.key], liste = this.m.niveaux.filter((n) => n.genre !== "cloison");
    const n = id && niveauDe(this.m, id);
    if (monte) {
      e.preventDefault();
      if (e.altKey && n) this.regler((t) => deplacer(t, n.id, t.niveaux.findIndex((x) => x.id === n.id) + monte));
      else this.choisir(n ? (liste[liste.indexOf(n) + monte] || n).id : liste.at(monte > 0 ? 0 : -1).id);
    } else if (["Delete", "Backspace"].includes(e.key) && id) { e.preventDefault(); this.retirer(id); }
    else return;
    this.habillage.etages.get(this.choisi)?.focus({ preventScroll: true });
  }
  clavier(e) {
    if (e.key === "Escape") {
      e.preventDefault(); e.stopPropagation();
      if (this.fiche) return this.fermerFiche();
      return this.vue && this.choisi ? this.choisir(null) : this.quitter();
    }
    if (!this.vue || e.target.matches("input, select, textarea")) return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") { e.preventDefault(); return this.remonterTemps(e.shiftKey ? 1 : -1); }
    if (e.target === this.surface) this.touche(this.choisi, e);
  }
  remonterTemps(sens) {
    const [de, vers] = sens < 0 ? [this.passe, this.futur] : [this.futur, this.passe];
    if (!de.length || this.vue.tenu) return;
    vers.push(this.m);
    const { nom, piece, tags } = this.m;           // l'identité n'est pas un geste : elle ne s'annule pas
    this.m = this.montre = Object.assign(de.pop(), { nom, piece, tags });
    this.dire(null);
    this.vue.montrer(this.m, this.contenu);
    this.rafraichir();
    this.reveiller();
  }

  // --- Panneaux -----------------------------------------------------------------------------------------

  rafraichir() {
    const { m } = this, foyer = document.activeElement?.dataset?.foyer;
    if (this.choisi && !this.vue.montage.pieces.has(this.choisi)) this.choisi = null;
    this.survole = null;
    this.habillage.survoler(null);
    this.habillage.composer(m);
    this.habillage.choisir(this.choisi);
    this.annuler.disabled = !this.passe.length;
    this.refaire.disabled = !this.futur.length;
    this.dessinerPuces();
    this.dessinerReserve();
    this.compterBoites(m);
    this.conseiller();
    this.cadrer();
    this.dessinerBulle();
    if (foyer) this.dialogue.querySelector(`[data-foyer="${foyer}"]:not(:disabled)`)?.focus({ preventScroll: true });
  }
  dessinerBulle() {
    const el = this.facade.panneau() || bulle(this), avant = this.zoneBulle.firstChild;
    // Sous la souris elle ne bouge pas : on peut cliquer dix fois de suite sur le même « + ».
    const tenue = avant?.matches(":hover") && avant.dataset.piece === (this.choisi || "facade") ? avant.style.cssText : null;
    this.zoneBulle.replaceChildren(...(el ? [el] : []));
    this.habillage.bulle = el;
    if (!el) return;
    el.dataset.piece = this.choisi || "facade";
    if (tenue !== null) { el.style.cssText = tenue; return; }
    if (this.l <= 900) { if (this.facade.fermee) this.cadrer(); return; }      // fenêtre étroite : un volet au-dessus de la réserve (style.css)
    // Position d'arrivée, une fois l'appareil recadré : la caméra peut encore être en route.
    const { cam } = this.vue;
    this.vue.cam = { ...this.vue.but };
    this.vue.reglerCamera();
    const [, , droite] = this.habillage.emprise(), p = this.vue.montage.pieces.get(this.choisi), [, y0, , y1] = p ? this.habillage.cadre(p.boite) : this.habillage.emprise();
    if (cam) { this.vue.cam = cam; this.vue.reglerCamera(); }
    const haut = this.etabli.querySelector(".atelier-haut").getBoundingClientRect().bottom + 12, bas = this.total.getBoundingClientRect().top - 12;
    el.style.left = `${Math.min(this.l - el.offsetWidth - 20, droite + 56)}px`;
    el.style.top = `${Math.max(haut, Math.min(bas - el.offsetHeight, (y0 + y1) / 2 - el.offsetHeight / 2))}px`;
  }
  dessinerReserve() {
    const pieces = reserve(this.m), cle = pieces.map((p) => p.cle).join();
    if (this.dock.dataset.cle === `${this.m.type}|${this.m.allure}|${cle}` && this.images.size) return;
    this.dock.dataset.cle = `${this.m.type}|${this.m.allure}|${cle}`;
    this.dock.replaceChildren(...pieces.map((p) => {
      if (!this.images.has(p.cle)) this.images.set(p.cle, p.image());
      return h("button", { type: "button", class: "atelier-piece", title: "Glissez dans l'appareil, ou cliquez pour ajouter", onclick: () => this.ajouter(p),
        ondragstart: (e) => e.preventDefault(), onpointerdown: (e) => {
          if (e.button) return;
          const { clientX: x, clientY: y } = e;
          suivre(this.surface, e, () => porter(this, { piece: p.creer(this.m) }, x, y));
        } }, h("span", { class: "atelier-piece-image" }, this.images.get(p.cle)), h("span", {}, p.nom));
    }));
  }
  conseiller() {
    const port = this.dialogue.classList.contains("en-port"), f = famille(this.m), vide = this.m.niveaux.some((n) => n.racks) && !this.m.niveaux.some((n) => n.racks?.length);
    if (this.facade.fermee) return this.conseil.replaceChildren(h("span", {}, "Glissez un élément pour le placer, tirez son coin pour le dimensionner."));
    const texte = port ? (this.dialogue.classList.contains("retirable") ? "Lâchez en dehors de l'appareil pour retirer la pièce." : "Lâchez à l'endroit voulu.")
      : vide ? "Glissez un rack dans l'appareil, ou touchez une place libre."
        : f === "azote" ? "Touchez un canister pour régler son portoir." : "Glissez une pièce dans l'appareil ; touchez-en une pour la régler.";
    this.conseil.replaceChildren(h("span", {}, texte));
  }
  compterBoites(m) {
    const b = this.bilan = bilan(m, this.contenu), manque = Math.max(0, b.perdues.length - b.libres), n = b.perdues.length;
    const alerte = b.objets.length ? "Des objets posés ne tiennent plus : agrandissez leur étage."
      : manque ? `${traduire("Il manque de la place pour ranger ses boîtes :")} ${manque}` : n ? `${n} ${traduire(n > 1 ? "boîtes sans place" : "boîte sans place")}` : null;
    const bloque = b.objets.length > 0 || manque > 0 || !b.places;
    this.total.replaceChildren(h("div", { class: "atelier-nombre" }, h("b", {}, texteBrut(String(b.places))),
      h("span", {}, b.places > 1 ? "places de boîtes" : "place de boîte"),
      this.contenu?.total ? h("small", {}, `${this.contenu.total} ${traduire("déjà rangées")}`) : null),
    ...(alerte ? [h("p", { class: "atelier-alerte" }, texteBrut(traduire(alerte)))] : []),
    ...(!b.places ? [h("p", { class: "atelier-note" }, "Ajoutez un rack, ou créez-le vide et garnissez-le plus tard.")] : []),
    h("button", { type: "button", class: "principal", disabled: (bloque && Boolean(b.places)) || this.envoi || null, onclick: () => this.enregistrer() },
      m.edition ? (n ? texteBrut(`${traduire("Enregistrer et ranger")} ${n} ${traduire(n > 1 ? "boîtes" : "boîte")}`) : "Enregistrer") : "Créer l'appareil"),
    ...(m.edition ? [h("button", { type: "button", class: "atelier-supprimer", onclick: () => { const a = etat.appareils.find((x) => x.id === m.edition); if (a) supprimerAppareil(a); } }, "🗑 Supprimer l'appareil")] : []));
  }

  // Identité : nom, température, pièce, tags

  ajusterNom() { this.nom.style.width = `${Math.max(6, this.nom.value.length + 2)}ch`; }
  dessinerPuces() {
    const { m } = this, temperatures = [...new Set([...TEMPERATURES, "+37 °C", m.temperature])];
    const salles = [...new Set([...listeSalles().filter(Boolean), m.piece].filter(Boolean))];
    const puce = (nom, options, changer) => h("select", { "aria-label": nom, title: nom, onchange: (e) => changer(e.target.value) }, options);
    const option = (valeur, texte, choisie) => h("option", { value: valeur, selected: choisie || null }, texte);
    this.puces.replaceChildren(
      puce("Température", [...temperatures.map((t) => option(t, texteBrut(afficherTemperature(t)), t === m.temperature)), option("…", "Autre température…")], async (v) => {
        if (v === "…") {
          const saisie = await demanderTexte("Température", "ex. +37 °C, −150 °C", afficherTemperature(m.temperature));
          v = saisie ? window.CryoTemperature?.versCelsius(saisie) ?? saisie : m.temperature;
        }
        this.regler((t) => { t.temperature = v; });
        this.dessinerPuces();
      }),
      puce("Pièce", [option("", "Sans pièce", !m.piece), ...salles.map((s) => option(s, texteBrut(s), s === m.piece)), option("…", "＋ Nouvelle pièce…")], async (v) => {
        if (v === "…") v = await demanderTexte("Nouvelle pièce", "ex. Salle 2042") ?? m.piece;
        this.m.piece = v;
        this.dessinerPuces();
      }),
      this.pucePhoto(),
      h("button", { type: "button", class: "atelier-tags", "aria-expanded": String(Boolean(this.fiche)), onclick: () => this.ouvrirFiche() },
        "🏷 ", m.tags.length ? texteBrut(m.tags.join(", ")) : h("span", {}, "Tags")));
  }
  /** Le nom écrit sur la porte suit celui que l'on tape. */
  renommer() {
    clearTimeout(this.minuteurNom);
    this.minuteurNom = setTimeout(() => { if (this.vue && !this.vue.tenu && !this.facade.essai) { this.vue.montrer(this.m, this.contenu); this.reveiller(); } }, 250);
  }
  retirerPhoto() {
    this.photo = etat.appareils.find((a) => a.id === this.m.edition)?.photo_disponible ? "" : undefined;
    this.facade.changerPhoto();
  }
  choisirPhoto() { this.puces.querySelector('.atelier-photo-choix input[type="file"]')?.click(); }
  /** La photo de la façade se choisit dès la composition ; elle part avec l'appareil. */
  pucePhoto() {
    const { m } = this, origine = m.edition && etat.appareils.find((a) => a.id === m.edition), garde = this.photo === undefined && origine?.photo_disponible;
    const champ = h("input", { type: "file", accept: "image/*", hidden: true, onchange: async (e) => {
      const fichier = e.target.files?.[0]; e.target.value = "";
      if (!fichier) return;
      try { const photo = await lirePhotoReduite(fichier); if (!this.vue) return; this.photo = photo; this.facade.changerPhoto(); } catch (erreur) { this.dire(erreur.message); }
    } });
    // Un clic ferme la porte et montre la façade à régler ; un second la rouvre. Sans porte, la photo se choisit tout de suite.
    const { face, fermee } = this.facade, montree = this.photo || garde;
    const bouton = h("button", { type: "button", class: "atelier-photo", "data-foyer": "facade", "aria-pressed": face ? String(fermee) : null,
      onclick: (e) => (face ? this.facade.basculer() : montree
        ? menuFlottant(traduire("Photo de façade"), [["🖼 Choisir une autre photo", () => champ.click()], ["🗑 Retirer la photo", () => this.retirerPhoto(), { classe: "danger" }]], e.currentTarget)
        : champ.click()) }, this.photo ? h("img", { src: this.photo, alt: "" }) : "📷 ", h("span", {}, face || montree ? "Photo de façade" : "Ajouter une photo"));
    return h("span", { class: "atelier-photo-choix" }, champ, bouton);
  }
  ouvrirFiche() {
    if (this.fiche) return this.fermerFiche();
    const choix = selecteurPuces("tags", this.m.tags, optionsTags(), { placeholder: "Choisir ou créer un tag…" });
    this.fiche = h("div", { class: "atelier-fiche" }, h("strong", {}, "Tags de l'appareil"), choix,
      h("button", { type: "button", class: "principal", onclick: () => this.fermerFiche() }, "OK"));
    this.etabli.append(this.fiche);
    const r = this.puces.lastChild.getBoundingClientRect();
    this.fiche.style.left = `${Math.max(12, Math.min(this.l - this.fiche.offsetWidth - 12, r.left))}px`;
    this.fiche.style.top = `${r.bottom + 8}px`;
    choix.querySelector(".selecteur-saisie").focus();
  }
  fermerFiche() {
    this.m.tags = separerListe(this.fiche.querySelector('input[name="tags"]').value);
    this.fiche.remove();
    this.fiche = null;
    this.dessinerPuces();
  }

  /** Message bref ; `annulable` : avec un bouton qui revient en arrière. */
  dire(texte, annulable = false) {
    clearTimeout(this.minuteurAvis);
    this.avis.hidden = !texte;
    if (!texte) return;
    this.avis.replaceChildren(h("span", {}, texte), ...(annulable ? [h("button", { type: "button", onclick: () => this.remonterTemps(-1) }, "Annuler")] : []));
    this.minuteurAvis = setTimeout(() => { this.avis.hidden = true; }, annulable ? 6000 : 5000);
  }

  // --- Fin ----------------------------------------------------------------------------------------------

  async enregistrer() {
    if (this.fiche) this.fermerFiche();
    const { m } = this, nom = m.nom.trim();
    const pris = etat.appareils.some((a) => a.id !== m.edition && a.nom.trim().toLowerCase() === nom.toLowerCase());
    if (!nom || pris) {
      this.nom.setAttribute("aria-invalid", "true");
      this.nom.focus();
      return this.dire(nom ? "Un autre appareil porte déjà ce nom." : "Donnez un nom à l'appareil.");
    }
    if (this.envoi) return;
    const { photo } = this, decor = m.decor || "", avant = (m.edition && etat.appareils.find((a) => a.id === m.edition)?.decor_porte) || "";
    const facade = (id) => { if (photo !== undefined || decor !== avant) void poserPhotoAppareil(id, photo, decor === avant ? undefined : decor); };
    if (m.edition && sansFacade(m) === this.depart) {       // l'appareil n'a pas bougé : une seule étape à annuler, sa façade
      this.dialogue.close(); ui.config = null; aller(m.edition);
      return facade(m.edition);
    }
    this.envoi = true;
    this.compterBoites(m);
    const description = versDescription(m);
    if (!m.edition) description.libelles_niveaux = [...libellesPersonnalisesDefaut()];
    // L'appareil est montré à sa place sans attendre la fin de l'enregistrement : l'atelier n'a plus rien à faire là.
    const contenu = this.contenu;
    let prevu = null;
    const finir = (id) => { prevu = m.edition || id; this.dialogue.close(); ui.config = null; aller(prevu); };
    const res = m.edition ? await agirAussitot("redefinir_appareil",
      { appareil: m.edition, description, ...(this.bilan.perdues.length ? { ranger: true } : {}) }, finir)
      : await agirAussitot("creer_appareil", { description }, finir);
    this.envoi = false;
    const pose = m.edition || res?.resultat;
    if (res && pose) facade(pose);
    if (prevu) {
      // Refusé après coup : l'appareil composé revient sur l'établi, rien n'est à refaire.
      if (!res) new Atelier(null, false, { m, contenu, photo }).dire($("message").textContent);
      else if (res.applique && !m.edition && res.resultat !== prevu) aller(res.resultat);
      return;
    }
    if (!this.dialogue.open) return;
    this.compterBoites(m);
    if (res?.applique) finir(res.resultat);
    else if (res) this.dialogue.close();           // rien n'avait changé, ou gardé sur ce poste en attendant le serveur
    else this.dire($("message").textContent);      // le message de l'application est caché derrière cette fenêtre
  }
  async quitter() {
    if (this.vue && (this.passe.length || this.photo !== undefined) && !await confirmer("Quitter sans enregistrer ?", ["Vos changements seront perdus."], "Quitter")) return;
    this.dialogue.close();
  }
  nettoyer() {
    cancelAnimationFrame(this.image);
    this.image = 0;
    clearTimeout(this.minuteurAvis);
    clearTimeout(this.minuteurNom);
    window.removeEventListener("cryo-palette", this.surPalette);
    this.observateur?.disconnect();
    this.rangerVue();
    this.salon?.liberer();
    theatre.fermer();
    this.dialogue.remove();
  }
}

const sansFacade = (m) => JSON.stringify({ ...m, decor: null });
/** Ce qui compte pour l'annulation : tout, sauf l'identité de l'appareil. */
const signature = (m) => JSON.stringify([m.niveaux, m.temperature, m.colonnes, m.rangees, m.dimensions, m.rackChoisi, m.decor || ""]);

const pieces = (m) => m.niveaux.reduce((n, x) => n + 1 + (x.racks?.length || 0), 0);

/** « Frigo », puis « Frigo 2 », « Frigo 3 »… */
function nomLibre(base) {
  const mot = traduire(base), pris = new Set(etat.appareils.map((a) => a.nom.trim().toLowerCase()));
  for (let n = 1; ; n++) { const nom = n > 1 ? `${mot} ${n}` : mot; if (!pris.has(nom.toLowerCase())) return nom; }
}
