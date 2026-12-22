/* Page de démonstration des palettes (palettes.html) : pour chaque palette et chaque mode,
 * une boîte 9×9 garnie et quelques tubes en 2D, et la même boîte en 3D (Three.js local). */
import * as THREE from "./lib/three.module.min.js";
import { RoundedBoxGeometry } from "./lib/RoundedBoxGeometry.js";

const P = window.CryoPalettes;
const LIGNES = "ABCDEFGHI";
// Garnissage reproductible : 60 tubes sur 81, la place E5 est sélectionnée.
const garni = (i) => (i * 37 + 11) % 81 < 60;
const SELECTION = 4 * 9 + 4;

function el(balise, attributs = {}, ...enfants) {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(attributs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  e.append(...enfants.flat().filter((x) => x !== null && x !== undefined));
  return e;
}

function capuchon(bouchons, i) { return bouchons[(i * 5 + Math.floor(i / 9)) % bouchons.length]; }

function boite2d(bouchons) {
  const cases = [el("b")];
  for (let c = 1; c <= 9; c++) cases.push(el("b", {}, String(c)));
  for (let l = 0; l < 9; l++) {
    cases.push(el("b", {}, LIGNES[l]));
    for (let c = 0; c < 9; c++) {
      const i = l * 9 + c;
      cases.push(el("span", { class: `p${garni(i) ? " t" : ""}${i === SELECTION ? " sel" : ""}`,
        title: `${LIGNES[l]}${c + 1}`, style: garni(i) ? `background:${capuchon(bouchons, i)}` : null }));
    }
  }
  return el("div", { class: "boite2d", role: "img", "aria-label": "Boîte 9×9 garnie, vue de dessus" }, cases);
}

function ligneContraste(libelle, a, b, seuil = 4.5) {
  const r = P.contraste(a, b);
  return el("tr", {}, el("td", {}, libelle), el("td", {}, `${r.toFixed(1)}:1`),
    el("td", { class: r >= seuil ? "ok" : "non" }, r >= seuil ? (r >= 7 ? "AAA" : "AA") : "insuffisant"));
}

function scene3d(toile, c, bouchons) {
  let rendu;
  try { rendu = new THREE.WebGLRenderer({ canvas: toile, antialias: true }); }
  catch { toile.replaceWith(el("p", {}, "WebGL indisponible : pas d'aperçu 3D.")); return; }
  rendu.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  rendu.outputColorSpace = THREE.SRGBColorSpace;
  rendu.toneMapping = THREE.ACESFilmicToneMapping;
  rendu.toneMappingExposure = 0.95;
  rendu.shadowMap.enabled = true;
  const scene = new THREE.Scene();
  // Fond : même dégradé radial que la vue 3D de Cryothèque.
  const fond = document.createElement("canvas"); fond.width = fond.height = 256;
  const g = fond.getContext("2d"), d = g.createRadialGradient(102, 83, 18, 122, 107, 210);
  c.fond3d.forEach((x, i, t) => d.addColorStop(t.length === 3 && i === 1 ? 0.65 : i / (t.length - 1), x));
  g.fillStyle = d; g.fillRect(0, 0, 256, 256);
  scene.background = new THREE.CanvasTexture(fond); scene.background.colorSpace = THREE.SRGBColorSpace;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8c97a3, 1.5));
  const soleil = new THREE.DirectionalLight(0xffffff, 2.2);
  soleil.position.set(-4, 9, 6); soleil.castShadow = true; scene.add(soleil);
  const matiere = (couleur, o = {}) => new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.55, ...o });
  const pas = 0.5, cote = pas * 9 + 0.3;
  const socle = new THREE.Mesh(new RoundedBoxGeometry(cote, 0.5, cote, 2, 0.06), matiere(c["--boite"]));
  socle.position.y = 0.25; socle.receiveShadow = true; scene.add(socle);
  const sol = new THREE.Mesh(new THREE.PlaneGeometry(30, 30), new THREE.ShadowMaterial({ opacity: 0.18 }));
  sol.rotation.x = -Math.PI / 2; sol.receiveShadow = true; scene.add(sol);
  const corps = new THREE.CylinderGeometry(0.17, 0.15, 0.9, 20), tete = new THREE.CylinderGeometry(0.2, 0.2, 0.2, 20);
  const verre = matiere(0xe8eef2, { roughness: 0.3 });
  const trou = new THREE.Mesh(new THREE.CircleGeometry(0.17, 20), matiere(0x55606a));
  for (let i = 0; i < 81; i++) {
    const x = (i % 9 - 4) * pas, z = (Math.floor(i / 9) - 4) * pas;
    if (!garni(i)) { const t = trou.clone(); t.rotation.x = -Math.PI / 2; t.position.set(x, 0.505, z); scene.add(t); continue; }
    const leve = i === SELECTION ? 0.45 : 0;  // le tube choisi se soulève, comme dans Cryothèque
    const tube = new THREE.Mesh(corps, verre); tube.position.set(x, 0.75 + leve, z); tube.castShadow = true; scene.add(tube);
    const bouchon = new THREE.Mesh(tete, matiere(capuchon(bouchons, i)));
    bouchon.position.set(x, 1.3 + leve, z); bouchon.castShadow = true; scene.add(bouchon);
    if (i === SELECTION) {
      const anneau = new THREE.Mesh(new THREE.TorusGeometry(0.27, 0.04, 8, 28), matiere(c["--surbrillance"]));
      anneau.rotation.x = Math.PI / 2; anneau.position.set(x, 0.52, z); scene.add(anneau);
    }
  }
  const camera = new THREE.PerspectiveCamera(34, 1.6, 0.1, 100);
  camera.position.set(-3.2, 6.4, 6.6); camera.lookAt(0, 0.6, 0.2);
  const dessiner = () => {
    const w = toile.clientWidth, h = toile.clientHeight;
    if (!w || !h) return;
    rendu.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    rendu.render(scene, camera);  // une seule image : la page ne consomme rien au repos
  };
  dessiner();
  new ResizeObserver(dessiner).observe(toile);
}

function carte(p, mode) {
  const c = p.modes[mode], bouchons = P.bouchons[p.bouchons];
  const style = P.variables.map((v) => `${v}:${c[v]}`).join(";");
  const nuancier = [["Fond", "--fond"], ["Carte", "--carte"], ["Texte", "--encre"], ["Texte secondaire", "--gris"],
    ["Accent", "--accent"], ["Traits", "--trait"], ["Danger", "--danger"], ["Surbrillance", "--surbrillance"]];
  const toile = el("canvas", { class: "scene3d", role: "img", "aria-label": `Boîte 9×9 en 3D, palette ${p.nom}` });
  const section = el("section", { class: `palette${p.recommandee ? " recommandee" : ""}`, style, "data-palette": p.id,
    "data-mode": mode },
    el("div", { class: "entete" }, el("h2", {}, p.nom),
      p.recommandee ? el("span", { class: "badge" }, "Recommandée · par défaut") : null,
      el("span", { class: "mode" }, `thème ${mode}`)),
    el("p", { class: "description" }, p.description),
    el("div", { class: "corps" },
      el("div", { class: "carte" }, el("h3", {}, "Couleurs"),
        el("div", { class: "nuancier" }, nuancier.map(([nom, v]) => el("span", {}, el("i", { style: `background:${c[v]}` }), `${nom} ${c[v]}`))),
        el("h3", { style: "margin-top:10px" }, `Bouchons : ${p.bouchons}`),
        el("div", { class: "bouchons" }, bouchons.map((b) => el("i", { style: `background:${b}`, title: b }))),
        el("table", {}, el("tbody", {},
          ligneContraste("Texte / fond", c["--encre"], c["--fond"]),
          ligneContraste("Texte / carte", c["--encre"], c["--carte"]),
          ligneContraste("Texte secondaire / carte", c["--gris"], c["--carte"]),
          ligneContraste("Bouton principal", c["--accent-encre"], c["--accent"]),
          ligneContraste("Accent / carte", c["--accent"], c["--carte"]),
          ligneContraste("Danger / carte", c["--danger"], c["--carte"])))),
      el("div", { class: "carte" }, el("h3", {}, "2D · boîte BX12 (9×9)"), boite2d(bouchons),
        el("div", { class: "tubes" }, ["PLAS-01", "PLAS-02", "ARN-07", "SER-14", "ADN-03"].map((n, i) =>
          el("span", { class: "tube" }, el("i", { style: `background:${bouchons[(i * 3) % bouchons.length]}` }), el("s"), n))),
        el("div", { class: "boutons" }, el("button", { class: "principal" }, "Ranger des tubes"), el("button", {}, "Annuler"),
          el("button", { class: "danger" }, "Mettre à la corbeille")),
        el("div", { class: "alerte" }, "E5 sélectionné · 60 tubes, 21 places libres")),
      el("div", { class: "carte" }, el("h3", {}, "3D · même boîte"), toile)));
  return { section, toile, c, bouchons };
}

const cible = document.getElementById("palettes");
const cartes = [];
for (const p of P.liste) for (const mode of Object.keys(p.modes)) {
  const x = carte(p, mode);
  cible.append(x.section);
  cartes.push(x);
}
// Les scènes 3D se construisent après la mise en page (taille des toiles connue).
requestAnimationFrame(() => cartes.forEach((x) => scene3d(x.toile, x.c, x.bouchons)));
