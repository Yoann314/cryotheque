/* Le salon : douze appareils vivants, chacun dans sa vitrine. On en touche un pour l'emporter à l'atelier. */
import { modeleNeuf } from "./modele.js";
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
const MARGES = [10, 26, 8, 14];                    // la porte s'ouvre vers la droite

export class Salon {
  /** choisir(cellule), copier(appareil), fermer(), reveiller() */
  constructor(theatre, { choisir, copier, fermer, reveiller }) {
    this.theatre = theatre;
    this.reveiller = reveiller;
    this.cellules = TYPES.map(([type, nom, temperature, allure, base]) => {
      const c = { type, nom, temperature, allure, base, m: null, vue: null, rect: null };
      const montrer = (ouvert) => () => { if (c.vue) { c.vue.ouvertureVoulue = ouvert; reveiller(); } };
      c.scene = h("span", { class: "salon-scene" });
      c.bouton = h("button", { type: "button", class: "salon-appareil", onclick: () => { this.monter(c); choisir(c); },
        onpointerenter: montrer(1), onpointerleave: montrer(0), onfocus: montrer(1), onblur: montrer(0) },
      c.scene, h("span", { class: "salon-nom" }, nom), h("span", { class: "salon-detail" }, texteBrut(/^[a-z]|\(/.test(temperature) ? traduire(temperature) : afficherTemperature(temperature))));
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
    Object.assign(c.vue.angle, Object.fromEntries(["lacet", "tangage"].map((axe, i) => [axe, angleDe(c.m)[i]])), { zoom: 1.25 });
    c.vue.montrer(c.m);
    if (!c.rect) this.mesurer();
    c.vue.cadrer(c.rect.l, c.rect.h, MARGES, { aussitot: true });
    c.vue.angle.zoom = 1;                          // entre en s'approchant doucement
    c.vue.recadrer();
  }
  /** Relit la place de chaque vitrine ; à rappeler quand la fenêtre change. */
  mesurer() {
    for (const c of this.cellules) {
      const r = c.scene.getBoundingClientRect();
      c.rect = { x: Math.round(r.left), y: Math.round(r.top), l: Math.round(r.width), h: Math.round(r.height) };
      c.vue?.cadrer(c.rect.l, c.rect.h, MARGES, { aussitot: true });
    }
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
    for (const c of this.cellules) if (c.vue?.avancer(dt)) { this.theatre.dessiner(c.vue, c.rect); bouge = true; }
    return bouge;
  }
  redessiner() { for (const c of this.cellules) if (c.vue) c.vue.sale = true; }
  /** L'appareil modifié à l'atelier reste dans sa vitrine. */
  garder(c, m) { c.m = m; c.vue.montrer(m, null, { anime: false }); c.vue.ouvertureVoulue = c.vue.ouverture = 0; }
  liberer() { for (const c of this.cellules) { c.vue?.fermer(); c.vue = null; } }
}
