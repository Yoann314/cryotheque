/* Le salon : douze appareils vivants, chacun dans sa vitrine. On en touche un pour l'emporter à l'atelier. */
import { famille, modeleNeuf } from "./modele.js";
import { Vue, angleDe } from "./scene.js";

/** [type, nom, température, allure, nom proposé] */
export const TYPES = [
  ["vertical", "Congélateur −80 °C", "-80 °C", "congelateur", "Congélateur"],
  ["vertical", "Congélateur coffre −80 °C", "-80 °C", "coffre", "Coffre"],
  ["vertical", "Réfrigérateur blanc", "+4 °C", "frigo", "Frigo"],
  ["vertical", "Combiné réfrigérateur-congélateur", "-20 °C", "combine", "Combiné"],
  ["tiroirs", "Frigo à tiroirs", "-20 °C", "", "Congélateur"],
  ["azote", "Cuve d'azote", "-196 °C (azote)", "", "Cuve"],
  ["paillasse", "Étagère sur pieds", "ambiante", "etagere", "Étagère"],
  ["paillasse", "Étagère murale", "ambiante", "etagere_murale", "Étagère"],
  ["paillasse", "Paillasse", "ambiante", "paillasse", "Paillasse"],
  ["paillasse", "Placard à rideaux", "ambiante", "placard", "Placard"],
  ["paillasse", "Armoire à produits", "ambiante", "armoire", "Armoire"],
  ["paillasse", "Incubateur à CO₂", "+37 °C", "incubateur", "Incubateur"],
];
const MARGES = [10, 16, 8, 14];
const SANS_PORTE = ["etagere", "etagere_murale", "paillasse", "placard"];
const DEBORD = [0.3, 0.62, 0.06, 0.4];             // au survol, l'appareil sort de sa vitrine : haut, droite, bas, gauche
const PRES = 0.9;                                  // et s'approche un peu
const touche = (a, b) => a.x < b.x + b.l && b.x < a.x + a.l && a.y < b.y + b.h && b.y < a.y + a.h;

export class Salon {
  /** choisir(cellule), copier(appareil), fermer(), reveiller() */
  constructor(theatre, { choisir, copier, fermer, reveiller }) {
    this.theatre = theatre;
    this.reveiller = reveiller;
    this.cellules = TYPES.map(([type, nom, temperature, allure, base]) => {
      const c = { type, nom, temperature, allure, base, m: null, vue: null, rect: null };
      const montrer = (ouvert) => () => {
        c.survole = Boolean(ouvert);
        if (!c.vue) return;
        c.vue.ouvertureVoulue = ouvert; c.vue.angle.zoom = ouvert ? PRES : 1; this.cadrer(c, Boolean(ouvert), false); reveiller(); };
      c.scene = h("span", { class: "salon-scene" });
      c.bouton = h("button", { type: "button", class: "salon-appareil", onclick: () => { this.monter(c); choisir(c); },
        onpointerenter: montrer(1), onpointerleave: montrer(0), onfocus: montrer(1), onblur: montrer(0) },
      c.scene, h("span", { class: "salon-nom" }, nom), h("span", { class: "salon-detail" }, texteBrut(afficherTemperature(traduire(temperature)))));
      return c;
    });
    const modeles = etat.appareils.filter((a) => a.description && !a.description.hierarchie_libre);
    const famille = (nom, cellules) => h("section", { class: "salon-famille" }, h("h3", {}, nom), h("div", { class: "salon-rangee" }, cellules.map((c) => c.bouton)));
    this.element = h("section", { class: "atelier-salon" },
      h("header", {}, h("h2", { id: "titre-atelier" }, "Quel appareil ajoutez-vous ?"),
        modeles.length ? h("select", { "aria-label": "Copier l'intérieur d'un appareil", onchange: (e) => {
          const a = modeles.find((x) => x.id === e.target.value);
          e.target.value = "";
          if (a) copier(a);
        } }, h("option", { value: "" }, "Copier l'intérieur d'un appareil…"), modeles.map((a) => h("option", { value: a.id }, texteBrut(a.nom)))) : null,
        h("button", { type: "button", class: "atelier-fermer", "aria-label": "Fermer", onclick: fermer }, "×")),
      famille("Au froid", this.cellules.slice(0, 6)), famille("Au labo", this.cellules.slice(6)));
  }

  monter(c) {
    if (c.vue) return;
    c.m ||= modeleNeuf(c.type, c.allure, c.temperature);
    c.vue = new Vue(this.theatre);
    c.vue.ecart = c.allure === "incubateur" ? -0.3 : 0;
    Object.assign(c.vue.angle, Object.fromEntries(["lacet", "tangage"].map((axe, i) => [axe, angleDe(c.m)[i]])), { zoom: 1.25 });
    c.vue.montrer(c.m);
    if (!c.rect) this.mesurer();
    this.cadrer(c);
    c.vue.angle.zoom = 1;                          // entre en s'approchant doucement
    c.vue.recadrer();
    if (c.survole) { c.vue.ouvertureVoulue = 1; c.vue.angle.zoom = PRES; this.cadrer(c, true, false); }   // la souris l'attendait
  }
  /** Relit la place de chaque vitrine ; à rappeler quand la fenêtre change. */
  mesurer() {
    for (const c of this.cellules) {
      const r = c.scene.getBoundingClientRect();
      c.rect = { x: Math.round(r.left), y: Math.round(r.top), l: Math.round(r.width), h: Math.round(r.height) };
      if (c.vue) this.cadrer(c);
    }
  }
  /** La caméra voit plus large que la vitrine : la porte ouverte a la place d'en sortir. */
  cadrer(c, ouvert = false, aussitot = true) {
    const { x, y, l, h } = c.rect, [haut, droite, bas, gauche] = DEBORD.map((d, i) => Math.round(d * (i % 2 ? l : h)));
    c.large = { x: x - gauche, y: y - haut, l: l + gauche + droite, h: h + haut + bas };
    // La porte s'ouvre vers nous : l'appareil se décale un peu, elle tient avant l'appareil d'à côté.
    const pas = ouvert && !["coffre", "azote"].includes(famille(c.m)) && !SANS_PORTE.includes(c.allure) ? l * 0.1 : 0;
    c.vue.cadrer(c.large.l, c.large.h, [haut, droite + pas, bas, gauche - pas].map((d, i) => d + MARGES[i]), { aussitot });
  }
  /** Place de la vitrine, en marges de la fenêtre entière : l'atelier part de là. */
  marges(c, l, h) {
    const [haut, droite, bas, gauche] = MARGES, { x, y, l: cl, h: ch } = c.rect;
    return [y + haut, l - x - cl + droite, h - y - ch + bas, x + gauche];
  }
  /** Une vitrine garnie par image, puis seules celles qui bougent sont redessinées. */
  avancer(dt) {
    const vide = this.cellules.find((c) => !c.vue);
    if (vide) this.monter(vide);
    let bouge = Boolean(vide);
    const pretes = this.cellules.filter((c) => c.vue), mues = pretes.filter((c) => c.vue.avancer(dt));
    const sort = (c) => c.vue.ouverture > 0 || c.vue.ouvertureVoulue > 0;
    // Une porte passe devant les vitrines voisines : on les redessine d'abord, puis elle, la dernière.
    const zones = mues.length ? pretes.filter((c) => c.sortie || sort(c)) : [];
    const voisines = pretes.filter((c) => mues.includes(c) || zones.some((z) => touche(z.large, c.large)));
    for (const z of zones) this.theatre.effacer(z.large);
    for (const c of voisines) if (!sort(c)) this.dansSaVitrine(c);
    for (const c of voisines.filter(sort).sort((a, b) => a.vue.ouvertureVoulue - b.vue.ouvertureVoulue)) this.theatre.dessiner(c.vue, c.large, true);
    for (const c of pretes) c.sortie = sort(c);
    return bouge || mues.length > 0;
  }
  dansSaVitrine(c) { this.theatre.dessiner(c.vue, c.large, false, c.rect); }
  redessiner() { for (const c of this.cellules) if (c.vue) c.vue.sale = true; }
  /** L'appareil modifié à l'atelier reste dans sa vitrine. */
  garder(c, m) { c.m = m; c.vue.montrer(m, null, { anime: false }); c.vue.ouvertureVoulue = c.vue.ouverture = 0; c.vue.angle.zoom = 1; this.cadrer(c); }
  liberer() { for (const c of this.cellules) { c.vue?.fermer(); c.vue = null; } }
}
