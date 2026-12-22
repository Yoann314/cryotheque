/* Galerie des objets 3D : ce qui est fait, à refaire ou à faire, d'après catalogue.json.
 *
 * Les vignettes sont rendues une à une par un seul moteur WebGL puis copiées dans des
 * images (un navigateur limite le nombre de contextes WebGL). Un clic ouvre l'objet en
 * grand, à faire tourner. Les données sont fictives (exemples.json).
 */
import * as THREE from "../lib/three.module.min.js";
import { RoomEnvironment } from "../lib/RoomEnvironment.js";

const STATUTS = { "fait": "Fait", "a-refaire": "À refaire", "a-faire": "À faire" };
const filtre = { statut: "", famille: "", texte: "" };

// Les objets lisent quelques variables globales du logiciel : on leur en donne des fictives.
window.traduire ??= (s) => s;

const [catalogue, exemples] = await Promise.all([
  fetch("catalogue.json", { cache: "no-store" }).then((r) => r.json()),
  fetch("exemples.json", { cache: "no-store" }).then((r) => r.json()),
]);
globalThis.etat = { boites: exemples.boites, tubes: exemples.tubes, bouchons: exemples.bouchons, appareils: exemples.appareils };

// Aperçus : apercus.js pour les objets existants, ou le module déclaré par l'objet.
const modules = new Map();
async function apercu(objet) {
  const chemin = objet.module || "apercus.js";
  if (!modules.has(chemin)) modules.set(chemin, import(`./${chemin}`).catch((e) => ({ erreur: e })));
  const m = await modules.get(chemin);
  if (m.erreur) throw m.erreur;
  const f = m.apercus?.[objet.id];
  return f ? f(exemples) : null;
}

// --- Rendu ---------------------------------------------------------------------------------

const moteur = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
moteur.setPixelRatio(1);
moteur.toneMapping = THREE.ACESFilmicToneMapping;
moteur.outputColorSpace = THREE.SRGBColorSpace;
const environnement = new THREE.PMREMGenerator(moteur).fromScene(new RoomEnvironment(), 0.04).texture;

function scenePour(objet) {
  const scene = new THREE.Scene();
  scene.environment = environnement;
  scene.add(new THREE.HemisphereLight("#ffffff", "#8090a0", 0.9));
  const soleil = new THREE.DirectionalLight("#ffffff", 1.6);
  soleil.position.set(4, 8, 6);
  scene.add(soleil);
  scene.add(objet);
  return scene;
}

/** Caméra de trois quarts qui cadre tout l'objet. */
function cadrer(objet, camera, lacet = 0.6, tangage = 0.45, marge = 1.25) {
  const boite = new THREE.Box3().setFromObject(objet);
  const centre = boite.getCenter(new THREE.Vector3());
  const rayon = Math.max(0.3, boite.getSize(new THREE.Vector3()).length() / 2);
  const distance = (rayon * marge) / Math.sin((camera.fov * Math.PI) / 360);
  camera.position.set(centre.x + distance * Math.sin(lacet) * Math.cos(tangage),
                      centre.y + distance * Math.sin(tangage),
                      centre.z + distance * Math.cos(lacet) * Math.cos(tangage));
  camera.near = distance / 100; camera.far = distance * 10;
  camera.lookAt(centre);
  camera.updateProjectionMatrix();
  return { centre, distance };
}

function vignette(objet, largeur = 440, hauteur = 330) {
  moteur.setSize(largeur, hauteur, false);
  const camera = new THREE.PerspectiveCamera(32, largeur / hauteur, 0.01, 1000);
  const scene = scenePour(objet);
  cadrer(objet, camera);
  moteur.render(scene, camera);
  const image = document.createElement("canvas");
  image.width = largeur; image.height = hauteur;
  image.getContext("2d").drawImage(moteur.domElement, 0, 0);
  scene.remove(objet);
  return image;
}

// --- Page ----------------------------------------------------------------------------------

const h = (nom, attributs = {}, ...enfants) => {
  const el = document.createElement(nom);
  for (const [k, v] of Object.entries(attributs)) if (v != null) el.setAttribute(k, v);
  el.append(...enfants.flat().filter((x) => x != null));
  return el;
};

const vignettes = new Map();   // id → élément déjà rendu (canvas, image ou message)

async function contenuVignette(objet) {
  if (vignettes.has(objet.id)) return vignettes.get(objet.id);
  let el;
  try {
    const rendu = objet.statut === "a-faire" && !objet.module ? null : await apercu(objet);
    if (typeof rendu === "string") {
      el = h("img", { alt: objet.nom, src: "data:image/svg+xml;charset=utf-8," + encodeURIComponent(rendu) });
    } else if (rendu) {
      el = vignette(rendu);
    } else {
      el = null;
    }
  } catch (e) {
    console.error(objet.id, e);
    el = h("span", {}, "Aperçu en erreur : " + (e.message || e));
  }
  vignettes.set(objet.id, el);
  return el;
}

function carte(objet) {
  const zone = h("div", { class: "vignette vide" }, objet.statut === "a-faire" ? "À créer" : "…");
  const c = h("article", { class: "carte" }, zone,
    h("div", { class: "texte" },
      h("span", { class: `pastille ${objet.statut}` }, STATUTS[objet.statut] || objet.statut),
      h("span", { class: "nom" }, objet.nom),
      objet.note ? h("span", { class: "note" }, objet.note) : null,
      h("span", { class: "ident" }, objet.id + (objet.module ? ` · ${objet.module}` : ""))));
  contenuVignette(objet).then((el) => {
    if (!el) { if (objet.statut !== "a-faire") zone.textContent = "Pas d'aperçu dans la galerie"; return; }
    zone.className = "vignette";
    zone.replaceChildren(el);
    if (el.tagName === "CANVAS") {
      c.classList.add("cliquable");
      c.title = "Ouvrir en grand";
      c.addEventListener("click", () => ouvrir(objet));
    }
  });
  return c;
}

function afficher() {
  // Les tailles d'un même objet (Schott 100 mL…2 L) sont déjà montrées ensemble par leur modèle.
  const visibles = catalogue.objets.filter((o) => !o.variante && (!filtre.statut || o.statut === filtre.statut)
    && (!filtre.famille || o.famille === filtre.famille)
    && (!filtre.texte || (o.nom + " " + o.id).toLowerCase().includes(filtre.texte.toLowerCase())));
  const liste = document.getElementById("liste");
  liste.replaceChildren();
  for (const famille of catalogue.familles) {
    const objets = visibles.filter((o) => o.famille === famille);
    if (!objets.length) continue;
    const faits = objets.filter((o) => o.statut === "fait").length;
    liste.append(h("h2", {}, famille, h("small", {}, `${faits} / ${objets.length} faits`)),
                 h("div", { class: "grille" }, objets.map(carte)));
  }
  if (!liste.childElementCount) liste.append(h("p", { class: "resume" }, "Aucun objet ne correspond."));
}

function resumer() {
  const compte = (s) => catalogue.objets.filter((o) => o.statut === s).length;
  document.getElementById("resume").textContent =
    `${catalogue.objets.length} objets : ${compte("fait")} faits, ${compte("a-refaire")} à refaire, ${compte("a-faire")} à faire.`;
  const barre = document.getElementById("filtres");
  const bouton = (texte, cle, valeur) => {
    const b = h("button", { type: "button", "aria-pressed": String(filtre[cle] === valeur) }, texte);
    b.addEventListener("click", () => { filtre[cle] = valeur; resumer(); afficher(); });
    return b;
  };
  const recherche = h("input", { type: "search", placeholder: "Chercher un objet…", value: filtre.texte });
  recherche.addEventListener("input", () => { filtre.texte = recherche.value; afficher(); });
  barre.replaceChildren(
    bouton("Tous", "statut", ""), ...Object.entries(STATUTS).map(([k, v]) => bouton(`${v} (${compte(k)})`, "statut", k)),
    h("span", { class: "sep" }),
    bouton("Toutes familles", "famille", ""), ...catalogue.familles.map((f) => bouton(f, "famille", f)),
    h("span", { class: "sep" }), recherche);
  if (document.activeElement?.type !== "search") recherche.blur();
}

// --- Visionneuse ---------------------------------------------------------------------------

const dialogue = document.getElementById("dialogue");
const toile = document.getElementById("scene");
let vue = null;

async function ouvrir(objet) {
  document.getElementById("titre").textContent = objet.nom;
  dialogue.showModal();
  const rendu = await apercu(objet);
  const moteurGrand = vue?.moteur || new THREE.WebGLRenderer({ canvas: toile, antialias: true, alpha: true });
  moteurGrand.toneMapping = THREE.ACESFilmicToneMapping;
  moteurGrand.outputColorSpace = THREE.SRGBColorSpace;
  moteurGrand.setPixelRatio(Math.min(2, devicePixelRatio));
  const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 1000);
  const scene = scenePour(rendu);
  scene.environment = new THREE.PMREMGenerator(moteurGrand).fromScene(new RoomEnvironment(), 0.04).texture;
  const orbite = { lacet: 0.6, tangage: 0.45, zoom: 0.85 };
  vue = { moteur: moteurGrand, camera, scene, orbite, rendu };
  dessiner();
}

function dessiner() {
  if (!vue || !dialogue.open) return;
  const { moteur: m, camera, scene, orbite, rendu } = vue;
  const l = toile.clientWidth, ht = toile.clientHeight;
  m.setSize(l, ht, false);
  camera.aspect = l / ht;
  cadrer(rendu, camera, orbite.lacet, orbite.tangage, orbite.zoom);
  m.render(scene, camera);
}

let glisse = null;
toile.addEventListener("pointerdown", (e) => { glisse = { x: e.clientX, y: e.clientY }; toile.setPointerCapture(e.pointerId); });
toile.addEventListener("pointermove", (e) => {
  if (!glisse || !vue) return;
  vue.orbite.lacet -= (e.clientX - glisse.x) * 0.01;
  vue.orbite.tangage = Math.max(-0.2, Math.min(1.45, vue.orbite.tangage + (e.clientY - glisse.y) * 0.01));
  glisse = { x: e.clientX, y: e.clientY };
  dessiner();
});
toile.addEventListener("pointerup", () => { glisse = null; });
toile.addEventListener("wheel", (e) => {
  if (!vue) return;
  e.preventDefault();
  vue.orbite.zoom = Math.max(0.35, Math.min(4, vue.orbite.zoom * Math.exp(e.deltaY * 0.0012)));
  dessiner();
}, { passive: false });
document.getElementById("fermer").addEventListener("click", () => dialogue.close());
addEventListener("resize", dessiner);

resumer();
afficher();
