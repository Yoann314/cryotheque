/* La façade dans l'atelier : porte fermée, la photo, le nom et l'écran se placent directement sur elle.
 *
 * Les places sont en % de la porte (decor-porte.js) et vivent dans m.decor : elles s'annulent comme le reste. */
import * as THREE from "../../lib/three.module.min.js";
import { PLACE_PHOTO, disposerDecor, ecrireDecor, lireDecor, poserPhoto, texturePhoto } from "../objets/decor-porte.js";

const V = THREE.Vector3, { clamp } = THREE.MathUtils, FERMEE = 0.02;
const NOMS = { photo: "Photo", nom: "Nom", ecran: "Écran de température" };
const DESSUS = ["ecran", "nom", "photo"];          // du premier plan au dernier
const svg = (nom, classe) => { const e = document.createElementNS("http://www.w3.org/2000/svg", nom); e.setAttribute("class", classe); return e; };
const maxi = (sorte) => (sorte === "photo" ? 300 : 100);
const cadreValide = (l) => clamp(l, 5, 300);

export class Facade {
  constructor(atelier) {
    this.at = atelier;
    this.fermee = false;
    this.choisie = "photo";
    this.texture = this.image = this.essai = null;
    this.contours = { survol: svg("polygon", "contour survol"), choix: svg("polygon", "contour choix") };
    this.coin = svg("circle", "facade-coin");
    this.coin.setAttribute("r", 8);
  }
  get d() { return this.at.vue?.montage?.d; }
  get face() { return this.d?.facePorte; }
  get origine() { const { m } = this.at; return (m?.edition && etat.appareils.find((a) => a.id === m.edition)) || null; }
  get avecPhoto() { return this.at.photo === undefined ? Boolean(this.origine?.photo_disponible) : Boolean(this.at.photo); }
  get decor() { return this.essai || lireDecor(this.at.montre?.decor, this.avecPhoto); }
  /** On compose : porte fermée et immobile, sur un appareil dont la porte a une façade. */
  get active() { return this.fermee && Boolean(this.face) && this.at.vue.ouverture < FERMEE; }

  // --- Porte --------------------------------------------------------------------------------------------

  basculer(fermee = !this.fermee) {
    const { at } = this;
    if (!at.vue || fermee === this.fermee || (fermee && !this.face)) return;
    this.fermee = fermee;
    at.vue.ouvertureVoulue = fermee ? 0 : 1;
    at.dialogue.classList.toggle("porte-fermee", fermee);
    if (fermee) { at.choisi = null; at.oublierGeste(); this.angle = { ...at.vue.angle }; }
    // La façade se regarde bien en face ; la porte rouverte, on revient où l'on était.
    Object.assign(at.vue.angle, fermee ? { lacet: 0, tangage: 0.02, zoom: 1 } : this.angle);
    at.rafraichir();
    at.reveiller();
  }

  // --- Photo --------------------------------------------------------------------------------------------

  /** Prépare l'image de la photo choisie, ou de celle que l'appareil porte déjà. */
  async charger() {
    const { photo } = this.at, a = this.origine, jeton = this.jeton = {};
    this.texture = null;
    this.coller();
    if (!this.avecPhoto) return;
    const lue = photo ? new THREE.TextureLoader().loadAsync(photo).then((t) => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }) : texturePhoto(a);
    const texture = await lue.catch(() => null);
    if (this.jeton !== jeton || !this.at.vue) return;
    this.texture = texture;
    this.coller();
    if (this.fermee) this.at.dessinerBulle();
    this.at.reveiller();
  }
  /** Une photo vient d'être choisie ("" : retirée) : la porte se ferme pour la montrer. */
  changerPhoto() {
    const { at } = this, garde = Boolean(at.photo);
    this.choisie = "photo";
    if (this.face) at.regler((t) => { const decor = lireDecor(t.decor, false); if (garde) decor.photo ||= { ...PLACE_PHOTO }; else delete decor.photo; t.decor = ecrireDecor(decor); });
    this.charger();
    if (garde && this.face && !this.fermee) this.basculer(true); else at.rafraichir();
  }
  /** Remet photo, nom et écran à leur place sur la porte qui vient d'être construite. */
  coller() {
    const f = this.face, decor = this.decor;
    this.image?.removeFromParent();
    this.image?.geometry.dispose(); this.image?.material.dispose();
    this.image = null;
    if (!f) return;
    for (const { groupe } of Object.values(f.pieces)) { groupe.visible = true; groupe.scale.set(1, 1, 1); groupe.position.set(0, 0, 0); }
    disposerDecor(this.d, decor);
    if (this.texture && decor.photo) this.image = poserPhoto(this.d, this.texture, decor.photo);
    this.at.vue.sale = true;
  }

  // --- Places -------------------------------------------------------------------------------------------

  /** Hauteur d'une pièce pour une largeur de 1, en % de la porte. */
  rapport(sorte) {
    const f = this.face, cadre = f.pieces[sorte]?.cadre, i = this.texture?.image;
    return (sorte === "photo" ? (i ? i.height / i.width : 1) : cadre.h / cadre.l) * f.l / f.h;
  }
  /** Place d'une pièce montrée : { x, y, l }, ou null si elle est cachée. */
  place(sorte) {
    const f = this.face, choix = this.decor[sorte];
    if (!f || choix === false) return null;
    if (sorte === "photo") return this.texture && choix ? choix : null;
    const cadre = f.pieces[sorte]?.cadre;
    return choix || (cadre && { x: 100 * (cadre.x - f.x) / f.l, y: 100 * (1 - (cadre.y - f.y) / f.h), l: 100 * cadre.l / f.l });
  }
  /** Le nom et l'écran ne quittent jamais la porte ; la photo peut la déborder, elle est alors coupée. */
  borner(sorte, { x, y, l }) {
    l = Math.min(maxi(sorte), cadreValide(l));
    const h = l * this.rapport(sorte), arrondi = (v) => Math.round(v * 10) / 10;
    const dans = (v, t) => (sorte === "photo" ? clamp(v, 0, 100) : t >= 100 ? 50 : clamp(v, t / 2, 100 - t / 2));
    return { x: arrondi(dans(x, l)), y: arrondi(dans(y, h)), l: arrondi(l) };
  }
  essayer(sorte, place) {
    this.essai = { ...this.decor, [sorte]: this.borner(sorte, place) };
    this.coller();
    this.at.reveiller();
  }
  /** Adopte l'essai en cours : une étape de plus que l'on peut annuler. */
  adopter(decor = this.essai) {
    this.essai = null;
    if (decor) this.at.regler((t) => { t.decor = ecrireDecor(decor); });
    else this.coller();
  }
  montrer(sorte, oui) {
    const decor = { ...this.decor };
    if (sorte === "photo") decor.photo = oui ? { ...PLACE_PHOTO } : false;
    else if (oui) delete decor[sorte]; else decor[sorte] = false;
    this.choisie = sorte;
    this.adopter(decor);
  }

  // --- Souris et doigt ----------------------------------------------------------------------------------

  /** Point de la porte sous le pointeur, en %. */
  point(x, y) {
    const f = this.face, monde = f.groupe.matrixWorld, o = new V(f.x, f.y, f.z).applyMatrix4(monde);
    const plan = new THREE.Plane().setFromNormalAndCoplanarPoint(new V(0, 0, 1).transformDirection(monde), o);
    const p = this.at.vue.rayon(x, y).intersectPlane(plan, new V());
    if (!p) return null;
    f.groupe.worldToLocal(p);
    return [100 * (p.x - f.x) / f.l, 100 * (1 - (p.y - f.y) / f.h)];
  }
  ecran(u, v) {
    const f = this.face;
    return this.at.vue.ecran(f.groupe.localToWorld(new V(f.x + f.l * u / 100, f.y + f.h * (1 - v / 100), f.z)));
  }
  /** Coins de la partie visible d'une pièce : [gauche, haut, droite, bas], en %. */
  cadre(sorte) {
    const p = this.place(sorte);
    if (!p) return null;
    const h = p.l * this.rapport(sorte);
    return [p.x - p.l / 2, p.y - h / 2, p.x + p.l / 2, p.y + h / 2].map((v) => clamp(v, 0, 100));
  }
  /** Pièce sous le pointeur : { sorte, coin }. */
  sous(x, y) {
    const c = this.cadre(this.choisie);
    if (c) { const [cx, cy] = this.ecran(c[2], c[3]); if (Math.hypot(cx - x, cy - y) < 16) return { sorte: this.choisie, coin: true }; }
    const p = this.point(x, y);
    const sorte = p && DESSUS.find((s) => { const k = this.cadre(s); return k && p[0] >= k[0] && p[0] <= k[2] && p[1] >= k[1] && p[1] <= k[3]; });
    return sorte ? { sorte, coin: false } : null;
  }
  survoler(x, y) {
    const cible = x === undefined ? null : this.sous(x, y);
    this.survolee = cible?.sorte;
    this.at.surface.style.cursor = !cible ? "" : cible.coin ? "nwse-resize" : "grab";
    this.placer();
  }
  choisir(sorte) { if (sorte && sorte !== this.choisie) { this.choisie = sorte; this.at.dessinerBulle(); } this.placer(); }
  /** Geste sur la pièce visée, à la façon de gestes.js ; null s'il n'y a rien sous le pointeur. */
  saisir(x0, y0) {
    const cible = this.sous(x0, y0), de = cible && { ...this.place(cible.sorte) }, p0 = cible && this.point(x0, y0);
    if (!p0) return null;
    const { sorte, coin } = cible, r = this.rapport(sorte);
    this.choisir(sorte);
    return {
      bouger: (x, y) => {
        const p = this.point(x, y);
        if (!p) return;
        const dx = p[0] - p0[0], dy = p[1] - p0[1];
        if (!coin) return this.essayer(sorte, { x: de.x + dx, y: de.y + dy, l: de.l });
        const l = Math.min(maxi(sorte), cadreValide(de.l + dx));      // le coin opposé ne bouge pas
        this.essayer(sorte, { x: de.x + (l - de.l) / 2, y: de.y + (l - de.l) * r / 2, l });
      },
      lacher: () => this.adopter(),
      annuler: () => { this.essai = null; this.adopter(null); this.at.reveiller(); },
    };
  }
  /** Les contours suivent la caméra, après chaque image. */
  placer() {
    const { at } = this, traits = at.habillage?.traits;
    if (!traits) return;
    if (this.coin.parentNode !== traits) traits.append(this.contours.survol, this.contours.choix, this.coin);
    const active = this.active, tracer = (e, sorte) => {
      const c = active && sorte ? this.cadre(sorte) : null;
      e.style.display = c ? "" : "none";
      if (c) e.setAttribute("points", [[0, 1], [2, 1], [2, 3], [0, 3]].map(([i, j]) => this.ecran(c[i], c[j]).map((v) => v.toFixed(1)).join()).join(" "));
      return c;
    };
    tracer(this.contours.survol, this.survolee !== this.choisie && this.survolee);
    const c = tracer(this.contours.choix, this.choisie);
    this.coin.style.display = c ? "" : "none";
    if (c) { const [x, y] = this.ecran(c[2], c[3]); this.coin.setAttribute("cx", x.toFixed(1)); this.coin.setAttribute("cy", y.toFixed(1)); }
  }

  // --- Panneau ------------------------------------------------------------------------------------------

  panneau() {
    if (!this.fermee || !this.face) return null;
    const lignes = Object.keys(NOMS).filter((sorte) => sorte === "photo" || this.face.pieces[sorte]?.cadre).map((sorte) => {
      const p = this.place(sorte), sans = sorte === "photo" && !this.avecPhoto;
      return h("div", { class: "facade-ligne" + (p && sorte === this.choisie ? " choisie" : ""), onpointerdown: () => { this.choisie = sorte; this.placer(); } },
        h("label", {}, h("input", { type: "checkbox", "data-foyer": `facade-${sorte}`, checked: p || (sorte === "photo" && this.avecPhoto && this.decor.photo) ? true : null, disabled: sans || null,
          onchange: (e) => this.montrer(sorte, e.target.checked) }), h("span", {}, NOMS[sorte])),
        h("input", { type: "range", min: 5, max: maxi(sorte), step: 1, value: p?.l || 50, disabled: !p || null, "data-foyer": `facade-taille-${sorte}`,
          "aria-label": texteBrut(`${traduire("Taille")} : ${traduire(NOMS[sorte])}`),
          oninput: (e) => { this.choisie = sorte; this.essayer(sorte, { ...this.place(sorte), l: Number(e.target.value) }); }, onchange: () => this.adopter() }));
    });
    return h("section", { class: "atelier-bulle atelier-facade", "aria-label": "Façade de l'appareil" },
      h("header", {}, h("strong", {}, "Façade de l'appareil"), h("button", { type: "button", class: "facade-fermer", "aria-label": "Ouvrir la porte", title: "Ouvrir la porte", onclick: () => this.basculer(false) }, "×")), ...lignes,
      h("footer", {}, h("button", { type: "button", onclick: () => this.at.choisirPhoto() }, this.avecPhoto ? "Choisir une autre photo" : "Choisir une photo"),
        ...(this.avecPhoto ? [h("button", { type: "button", class: "danger", onclick: () => this.at.retirerPhoto() }, "🗑 Retirer la photo")] : []),
        h("button", { type: "button", onclick: () => this.adopter(this.avecPhoto ? { photo: { ...PLACE_PHOTO } } : {}) }, "Remettre comme à l'origine")));
  }
}
