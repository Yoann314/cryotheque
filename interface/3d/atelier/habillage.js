/* Ce qui se pose par-dessus la 3D et suit la caméra : contours des pièces, numéros d'étage, cotes. */
import * as THREE from "../../lib/three.module.min.js";
import { cotes, enCm, famille, hautDe, parDessus } from "./modele.js";

const V = THREE.Vector3, SVG = "http://www.w3.org/2000/svg";
const trace = (nom, classe) => { const e = document.createElementNS(SVG, nom); e.setAttribute("class", classe); return e; };
const en = (el, x, y) => { el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; };
const enPuce = (el, x, y) => { if (!("fixe" in el.dataset)) en(el, x, y); };
const cadreDe = (points) => { const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; };
const AXES = { largeur: ["Largeur", "ew"], hauteur: ["Hauteur", "ns"], profondeur: ["Profondeur", "ew"] };

export class Habillage {
  /** surTirer(axe, e), surCompter(axe, delta), surEtage(id, e) : appui sur une poignée, un − ou +, un numéro. */
  constructor(vue, { surTirer, surCompter, surEtage, surTouche }) {
    this.vue = vue;
    this.surEtage = surEtage;
    this.surTouche = surTouche;
    this.traits = trace("svg", "atelier-traits");
    this.traits.setAttribute("aria-hidden", "true");
    this.contours = Object.fromEntries(["survol", "choix", "cible"].map((nom) => [nom, trace("polygon", `contour ${nom}`)]));
    this.lignes = Object.fromEntries(["largeur", "profondeur", "lien"].map((axe) => [axe, trace("path", axe === "lien" ? "lien-bulle" : "cote-ligne")]));
    this.traits.append(...Object.values(this.lignes), ...Object.values(this.contours));
    this.couche = h("div", { class: "atelier-reperes" });
    this.etages = new Map();
    this.cotes = Object.fromEntries(Object.entries(AXES).map(([axe, [nom, sens]]) => {
      const texte = h("span", { class: "cote-texte", style: `cursor:${sens}-resize`, title: "Tirez pour étirer l'appareil", onpointerdown: (e) => surTirer(axe, e) });
      const bouton = (delta, signe, mot) => h("button", { type: "button", "data-foyer": `${axe}${delta}`, "aria-label": `${traduire(nom)} : ${traduire(mot)}`,
        onclick: () => { puce.dataset.fixe = ""; surCompter(axe, delta); } }, signe);
      const puce = h("div", { class: "cote-puce", role: "group", "aria-label": nom,
        // Après un clic la puce attend sous la souris, le temps de cliquer encore.
        onpointerleave: () => { delete puce.dataset.fixe; this.placer(); } }, bouton(-1, "−", "un de moins"), texte, bouton(1, "+", "un de plus"));
      const poignee = h("span", { class: "cote-poignee", style: `cursor:${sens}-resize`, onpointerdown: (e) => surTirer(axe, e) });
      this.couche.append(poignee, puce);
      return [axe, { puce, texte, poignee, moins: puce.firstChild, plus: puce.lastChild }];
    }));
    this.mot = h("div", { class: "atelier-mot", hidden: true });
    this.couche.append(this.mot);
    this.survole = this.choisi = this.tenu = this.bulle = null;
  }

  /** Accorde numéros et cotes au modèle montré. */
  composer(m) {
    this.m = m;
    const f = famille(m), { cm } = this.vue.montage, valeurs = cotes(m);
    for (const [axe, c] of Object.entries(this.cotes)) {
      const v = valeurs[axe];
      c.puce.hidden = !v;
      c.poignee.hidden = !v || f === "azote";
      if (!v) continue;
      const mesure = f === "azote" ? "" : ` · ${cm[axe]} cm`;
      c.texte.replaceChildren(h("b", {}, `${v.n} ${traduire(v.unite[v.n > 1 ? 1 : 0])}`), h("small", {}, `${traduire(AXES[axe][0])}${mesure}`));
      c.moins.disabled = v.n <= v.min;
      c.plus.disabled = v.n >= v.max;
    }
    const montres = f === "azote" || (f === "coffre" && m.niveaux.length === 1) ? [] : m.niveaux.filter((n) => n.genre !== "cloison");
    for (const [id, b] of this.etages) if (!montres.some((n) => n.id === id)) { b.remove(); this.etages.delete(id); }
    for (const n of montres) {
      let b = this.etages.get(n.id);
      if (!b) {
        b = h("button", { type: "button", class: "repere-etage", onpointerdown: (e) => this.surEtage(n.id, e), onclick: () => this.surEtage(n.id),
          onkeydown: (e) => this.surTouche(n.id, e) });
        this.etages.set(n.id, b);
        this.couche.append(b);
      }
      const numero = m.niveaux.indexOf(n) + 1, hauteur = this.vue.montage.pieces.get(n.id)?.hauteur;
      const cmLibres = n.genre === "tablette" && hauteur ? `${enCm(hauteur)} cm` : "";
      const haut = f === "facade" && hautDe(n);
      b.replaceChildren(...(haut ? [h("small", {}, `${haut} ${traduire(haut > 1 ? "boîtes" : "boîte")}`)]
        : [h("span", {}, String(numero)), ...(cmLibres ? [h("small", {}, cmLibres)] : [])]));
      b.setAttribute("aria-label", `${traduire(f === "facade" ? "Rangée" : "Étage")} ${numero}${cmLibres ? `, ${cmLibres}` : ""}`);
    }
    this.marquer();
  }
  marquer() { for (const [id, b] of this.etages) b.setAttribute("aria-pressed", String(id === this.choisi || id === this.tenu)); }
  /** `cible` : ce que rend vue.sous(), ou null. */
  survoler(cible) { this.survole = cible && { place: cible.place, piece: cible.piece?.id }; }
  choisir(id) { this.choisi = id; this.marquer(); }
  /** Pièce portée : la place où elle ira se dessine, et un mot suit le pointeur si elle est dehors. */
  porter(id, x = 0, y = 0, texte = null, retrait = false) {
    if (id !== this.tenu) { this.tenu = id; this.marquer(); }
    this.mot.hidden = !texte;
    this.mot.classList.toggle("retrait", retrait);
    if (texte && this.mot.dataset.texte !== texte) { this.mot.dataset.texte = texte; this.mot.replaceChildren(h("span", {}, retrait ? `🗑 ${traduire(texte)}` : texte)); }
    if (texte) en(this.mot, x, y);
  }

  // Projections

  /** Rectangle, à l'écran, de la face visible d'un volume. */
  cadre(boite) { return cadreDe(this.vue.face(boite)); }
  /** Rectangle de l'appareil entier. */
  emprise() {
    const { min, max } = this.vue.montage.dehors, avant = parDessus(this.m) ? [min.z, max.z] : [max.z];
    return cadreDe([min.x, max.x].flatMap((x) => [min.y, max.y].flatMap((y) => avant.map((z) => this.vue.ecran(new V(x, y, z))))));
  }
  /** Bouts de la cote : le premier ne bouge pas, on tire l'autre. */
  bouts(axe) {
    const { min, max } = this.vue.montage.dehors, gauche = this.vue.cam.lacet <= 0, dessus = parDessus(this.m);
    const cote = gauche ? min.x : max.x, oppose = gauche ? max.x : min.x;
    const segment = { largeur: [[min.x, 0, max.z], [max.x, 0, max.z]], profondeur: [[cote, 0, max.z], [cote, 0, min.z]],
      hauteur: dessus ? [[oppose, 0, max.z], [oppose, max.y, max.z]] : [[(min.x + max.x) / 2, 0, max.z], [(min.x + max.x) / 2, max.y, max.z]] }[axe];
    return segment.map((p) => this.vue.ecran(new V(...p)));
  }
  /** Direction de la cote à l'écran et longueur d'un cran, en pixels. L'appareil est centré : un cran de large se tire de moitié. */
  direction(axe) {
    const [a, b] = this.bouts(axe), l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    return { sens: [(b[0] - a[0]) / l, (b[1] - a[1]) / l], pas: Math.max(12, l / cotes(this.m)[axe].n / (axe === "largeur" ? 2 : 1)) };
  }

  /** Replace tout après chaque image. */
  placer() {
    const { vue } = this, { montage, cadre } = vue;
    if (!montage || !this.m) return;
    const points = (id) => { const p = montage.pieces.get(id); return p && vue.face(p.boite.clone().translate(p.id === this.tenu ? new V() : p.dec), p.rayon); };
    const dessiner = (nom, liste) => { const e = this.contours[nom];
      e.style.display = liste ? "" : "none";
      if (liste) e.setAttribute("points", liste.map((p) => p.map((v) => v.toFixed(1)).join()).join(" ")); };
    const libre = this.survole?.place;
    dessiner("survol", this.tenu ? null : libre ? vue.face(libre.boite) : this.survole?.piece && this.survole.piece !== this.choisi ? points(this.survole.piece) : null);
    dessiner("choix", this.choisi && !this.tenu ? points(this.choisi) : null);
    dessiner("cible", this.tenu ? points(this.tenu) : null);

    const bulle = this.choisi && !this.tenu && this.bulle?.isConnected && montage.pieces.get(this.choisi), lien = this.lignes.lien;
    lien.style.display = bulle ? "" : "none";
    if (bulle) {
      const [, y0, x1, y1] = cadreDe(points(this.choisi)), r = this.bulle.getBoundingClientRect(), y = (y0 + y1) / 2;
      const arrivee = Math.min(r.bottom - 18, Math.max(r.top + 18, y));
      if (r.left < x1 + 8) lien.style.display = "none";
      lien.setAttribute("d", `M${x1.toFixed(1)} ${y.toFixed(1)}C${((x1 + r.left) / 2).toFixed(1)} ${y.toFixed(1)} ${((x1 + r.left) / 2).toFixed(1)} ${arrivee.toFixed(1)} ${r.left.toFixed(1)} ${arrivee.toFixed(1)}`);
    }

    const { min, max } = montage.dehors, dessus = parDessus(this.m);
    const bord = (y) => vue.ecran(new V(min.x, y, max.z));
    for (const [id, b] of this.etages) {
      const p = montage.pieces.get(id);
      if (!p) continue;
      const [x, y] = bord((p.boite.min.y + p.boite.max.y) / 2 + (id === this.tenu ? 0 : p.dec.y));
      en(b, x - 8, y);
    }
    const centre = vue.ecran(new V((min.x + max.x) / 2, 0, (min.z + max.z) / 2));
    for (const axe of ["largeur", "profondeur"]) {
      const c = this.cotes[axe], montree = !c.puce.hidden;
      this.lignes[axe].style.display = montree ? "" : "none";
      if (!montree) continue;
      const [a, b] = this.bouts(axe), l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      let n = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l];               // vers l'extérieur de l'appareil
      if ((a[0] - centre[0]) * n[0] + (a[1] - centre[1]) * n[1] < 0) n = [-n[0], -n[1]];
      const e = 16, p = [a[0] + n[0] * e, a[1] + n[1] * e], q = [b[0] + n[0] * e, b[1] + n[1] * e], milieu = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
      const bout = ([x, y]) => `M${(x - n[0] * 5).toFixed(1)} ${(y - n[1] * 5).toFixed(1)}L${(x + n[0] * 5).toFixed(1)} ${(y + n[1] * 5).toFixed(1)}`;
      this.lignes[axe].setAttribute("d", `M${p[0].toFixed(1)} ${p[1].toFixed(1)}L${q[0].toFixed(1)} ${q[1].toFixed(1)}${bout(p)}${bout(q)}`);
      en(c.poignee, q[0], q[1]);
      // La puce de largeur se centre sous sa ligne ; celle de profondeur se tient dehors, contre la sienne.
      const demi = axe === "largeur" ? 0 : c.puce.offsetWidth / 2 + 12;
      enPuce(c.puce, Math.min(cadre.l - 60, Math.max(60, milieu[0] + Math.sign(n[0]) * demi)), milieu[1] + (axe === "largeur" ? 26 : 6));
    }
    const h0 = this.cotes.hauteur, [bas, haut] = this.bouts("hauteur");
    if (dessus) {
      const dehors = haut[0] < centre[0] ? -1 : 1;
      en(h0.poignee, haut[0], haut[1]);
      enPuce(h0.puce, Math.min(cadre.l - 60, Math.max(60, (haut[0] + bas[0]) / 2 + dehors * (h0.puce.offsetWidth / 2 + 14))), (haut[1] + bas[1]) / 2);
    } else {
      en(h0.poignee, haut[0], haut[1] - 2);
      enPuce(h0.puce, haut[0], haut[1] - 34);
    }
  }
}
