/* Effets de froid à l'ouverture des appareils, calculés seulement pendant l'effet :
 * - −80 °C et en dessous : des plaques de givre se décrochent par paquets du cadre et des étages, tombent
 *   en tournoyant, rebondissent au sol et y fondent ; de la poudre de givre scintille derrière elles et une
 *   nappe d'air froid glisse hors de l'appareil et s'étale au sol (5 s) ;
 * - entre −50 °C et 0 °C : des volutes de buée sortent, gonflent et montent en se dissipant (3 s) ;
 * - azote liquide : un brouillard épais bouillonne dans le col, déborde, coule en voile le long de la cuve et
 *   roule au sol en tapis, pendant qu'un léger panache monte, tant que la cuve est ouverte ;
 * - 4 °C : rien.
 * Coffre (congélateur horizontal) : l'air froid passe par-dessus le rebord et descend le long de la
 * façade ; la poudre s'élève un peu au-dessus de l'ouverture puis retombe, le givre du rebord tombe devant.
 * Chaque particule a sa vie : elle naît, grossit (les volutes) et s'efface, sans clignoter.
 */
import * as THREE from "../lib/three.module.min.js";

let textureNeigeMemoire = null;
/** Paillette de givre : cœur net, bord à peine flou, liseré bleuté visible sur fond blanc. */
function textureNeige() {
  if (textureNeigeMemoire) return textureNeigeMemoire;
  const c = document.createElement("canvas");
  c.width = c.height = 32;
  const g = c.getContext("2d");
  const r = g.createRadialGradient(16, 16, 1, 16, 16, 15);
  r.addColorStop(0, "rgba(255,255,255,1)");
  r.addColorStop(0.45, "rgba(240,248,254,1)");
  r.addColorStop(0.7, "rgba(130,168,196,0.8)");
  r.addColorStop(1, "rgba(130,168,196,0)");
  g.fillStyle = r; g.fillRect(0, 0, 32, 32);
  textureNeigeMemoire = new THREE.CanvasTexture(c);
  textureNeigeMemoire.colorSpace = THREE.SRGBColorSpace;
  return textureNeigeMemoire;
}

let textureVoluteMemoire = null;
/**
 * Volutes de fumée : quatre bouffées différentes (planche 2 × 2), faites d'un bruit à plusieurs échelles
 * dont le bord s'effiloche. Seule la densité (alpha) compte : le relief est éclairé dans le fragment.
 */
function textureVolute() {
  if (textureVoluteMemoire) return textureVoluteMemoire;
  const N = 128, c = document.createElement("canvas");
  c.width = c.height = 2 * N;
  const g = c.getContext("2d"), image = g.createImageData(2 * N, 2 * N);
  const hasard = (x, y) => { const v = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return v - Math.floor(v); };
  const bruit = (x, y) => {
    const X = Math.floor(x), Y = Math.floor(y), u = lisse(x - X), v = lisse(y - Y);
    return (hasard(X, Y) * (1 - u) + hasard(X + 1, Y) * u) * (1 - v) + (hasard(X, Y + 1) * (1 - u) + hasard(X + 1, Y + 1) * u) * v;
  };
  const nuage = (x, y) => bruit(x, y) * 0.5 + bruit(x * 2.1 + 9, y * 2.1) * 0.27 + bruit(x * 4.3, y * 4.3 + 5) * 0.15 + bruit(x * 8.9, y * 8.9) * 0.08;
  for (let k = 0; k < 4; k++) for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const u = x / (N - 1) * 2 - 1, v = y / (N - 1) * 2 - 1, d = k * 31.7;
    // Le bruit se déforme lui-même : des enroulements plutôt que des taches.
    const tx = nuage(u * 1.6 + d, v * 1.6 + 3) - 0.5, ty = nuage(u * 1.6 + 17, v * 1.6 + d) - 0.5;
    const n = nuage(u * 2.4 + tx * 2.6 + d, v * 2.4 + ty * 2.6 + d);
    const rayon = Math.hypot(u + tx * 0.35, v + ty * 0.35);
    const densite = lisse((1 - rayon) * 1.5) * lisse((n - 0.16) * 2.0) * lisse((1 - Math.hypot(u, v)) * 5);
    image.data.set([255, 255, 255, Math.round(255 * densite)], (((k >> 1) * N + y) * 2 * N + (k & 1) * N + x) * 4);
  }
  g.putImageData(image, 0, 0);
  textureVoluteMemoire = new THREE.CanvasTexture(c);
  return textureVoluteMemoire;
}

/** Genre d'effet d'après la température affichée de l'appareil (« −80 °C »…). */
export function genreFroid(d) {
  if (d.azote) return "azote";
  const t = Number.parseFloat(String(d.a?.temperature || "").replace("−", "-").replace(",", "."));
  if (!Number.isFinite(t) || t >= 0) return null;
  return t <= -50 ? "neige" : "vapeur";
}

const DUREES = { neige: 5200, vapeur: 3000 };   // azote : tant que la cuve est ouverte
// Pseudo-hasard stable : le même appareil donne toujours le même effet.
const alea = (i, k) => { const x = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453; return x - Math.floor(x); };
const lisse = (x) => { const t = Math.min(1, Math.max(0, x)); return t * t * (3 - 2 * t); };

// Chaque particule est un petit panneau face à la caméra, avec sa taille, son opacité, sa rotation et son
// aplatissement (nappe au sol). Des panneaux plutôt que des points : la carte graphique borne la taille des
// points, et la fumée s'amincissait dès qu'on s'approchait.
const SOMMETS = `
attribute vec3 aCentre;
attribute vec4 aForme;   // taille, opacité, angle, aplatissement
attribute float aBouffee;
uniform float uPlanche;
uniform float uSol;
varying vec2 vUv;
varying vec2 vLumiere;
varying float vAlpha;
varying float vHauteur;
void main() {
  float c = cos(aForme.z), s = sin(aForme.z);
  vec2 coin = vec2(position.x * c - position.y * s, (position.x * s + position.y * c) * aForme.w) * aForme.x;
  vec4 centre = modelViewMatrix * vec4(aCentre, 1.0);
  vec4 mv = centre + vec4(coin, 0.0, 0.0);
  // Un peu devant son centre : la volute enveloppe la paroi au lieu d'y être à moitié enfouie.
  if (uPlanche > 0.5) mv.xyz *= 1.0 - min(0.2, aForme.x * 0.3 / max(0.1, -mv.z));
  gl_Position = projectionMatrix * mv;
  // Hauteur au-dessus du sol : la volute s'y fond au lieu d'être coupée net.
  vec3 haut = normalize((modelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
  vHauteur = aCentre.y - uSol + dot(vec3(coin, 0.0), haut);
  vec2 bouffee = vec2(mod(aBouffee, 2.0), floor(aBouffee / 2.0));
  vUv = uPlanche > 0.5 ? (position.xy + 0.5 + bouffee) * 0.5 : position.xy + 0.5;
  vLumiere = vec2(-0.35 * c + s, 0.35 * s + c) * 0.035;   // lumière d'en haut, ramenée dans le repère de la bouffée
  vAlpha = aForme.y;
}`;
const FRAGMENTS = `
uniform sampler2D uCarte;
uniform vec3 uCouleur;
uniform vec3 uOmbre;
uniform float uOpacite;
uniform float uPlanche;
varying vec2 vUv;
varying vec2 vLumiere;
varying float vAlpha;
varying float vHauteur;
void main() {
  vec4 t = texture2D(uCarte, vUv);
  float a = t.a * vAlpha * uOpacite;
  vec3 couleur = uCouleur * t.rgb;
  if (uPlanche > 0.5) {
    a *= smoothstep(0.0, 0.4, vHauteur);
    float relief = t.a - texture2D(uCarte, vUv + vLumiere).a;
    couleur = mix(uOmbre, uCouleur, clamp(0.6 + relief * 1.5, 0.0, 1.0));
  }
  if (a < 0.004) discard;
  gl_FragColor = vec4(couleur, a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
const PANNEAU = new THREE.PlaneGeometry(1, 1);

/**
 * Une couche de particules. sorte : flocons, nappe, volutes, brouillard (azote), panache (azote).
 * placer(i) donne la position de départ [x, y, z] dans le repère du nuage.
 */
function couche(sorte, n, texture, couleur, placer) {
  const bases = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) bases.set(placer(i), i * 3);
  const geometrie = new THREE.InstancedBufferGeometry();
  geometrie.index = PANNEAU.index;
  geometrie.setAttribute("position", PANNEAU.attributes.position);
  geometrie.instanceCount = n;
  const attribut = (tableau, k) => new THREE.InstancedBufferAttribute(tableau, k);
  geometrie.setAttribute("aCentre", attribut(bases.slice(), 3).setUsage(THREE.DynamicDrawUsage));
  geometrie.setAttribute("aForme", attribut(new Float32Array(n * 4), 4).setUsage(THREE.DynamicDrawUsage));
  geometrie.setAttribute("aBouffee", attribut(Float32Array.from({ length: n }, (_, i) => Math.floor(alea(i, 21) * 4)), 1));
  const materiau = new THREE.ShaderMaterial({
    uniforms: { uCarte: { value: texture }, uCouleur: { value: new THREE.Color(couleur) }, uOmbre: { value: new THREE.Color("#8fa9bb") },
      uOpacite: { value: 0 }, uSol: { value: -1e3 }, uPlanche: { value: sorte === "flocons" ? 0 : 1 } },
    vertexShader: SOMMETS, fragmentShader: FRAGMENTS, transparent: true, depthWrite: false });
  const mesh = new THREE.Mesh(geometrie, materiau);
  mesh.frustumCulled = false;
  mesh.raycast = () => {};
  mesh.renderOrder = sorte === "flocons" ? 6 : 5;
  return { sorte, n, bases, mesh };
}

// --- Brouillard d'azote : trois nappes continues, calculées par la carte graphique --------------------------
// Comme la vraie vapeur d'azote : elle bouillonne à ras du col, passe le bord, coule en langues le long de la
// cuve, puis roule au sol en un tapis qui s'effiloche. Des feuillets superposés lui donnent son épaisseur ; un
// même bruit les creuse et le courant l'emporte, sans répétition visible.
let textureBruitMemoire = null;
/** Bruit qui se raccorde à ses bords : r et v, deux nuages différents ; b, un grain plus fin. */
function textureBruit() {
  if (textureBruitMemoire) return textureBruitMemoire;
  const N = 256, donnees = new Uint8Array(N * N * 4);
  const champ = (graine, premier, octaves) => {
    const somme = new Float32Array(N * N);
    let force = 0.5, total = 0;
    for (let o = 0, mailles = premier; o < octaves; o++, mailles *= 2, force *= 0.52) {
      const grille = Float32Array.from({ length: mailles * mailles }, (_, i) => alea(i % 4093 + o * 97, graine + (i >> 12)));
      total += force;
      for (let y = 0; y < N; y++) {
        const v = y / N * mailles, Y = Math.floor(v), fv = lisse(v - Y), l0 = Y * mailles, l1 = (Y + 1) % mailles * mailles;
        for (let x = 0; x < N; x++) {
          const u = x / N * mailles, X = Math.floor(u), fu = lisse(u - X), X1 = (X + 1) % mailles;
          somme[y * N + x] += force * ((grille[l0 + X] * (1 - fu) + grille[l0 + X1] * fu) * (1 - fv) + (grille[l1 + X] * (1 - fu) + grille[l1 + X1] * fu) * fv);
        }
      }
    }
    // Étalé sur toute l'échelle : de vrais creux et de vrais pleins.
    return somme.map((x) => lisse((x / total - 0.24) / 0.52));
  };
  [champ(31, 4, 6), champ(47, 4, 6), champ(59, 16, 4)].forEach((c, k) => c.forEach((x, i) => { donnees[i * 4 + k] = x * 255; }));
  for (let i = 3; i < donnees.length; i += 4) donnees[i] = 255;
  const t = textureBruitMemoire = new THREE.DataTexture(donnees, N, N);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true; t.needsUpdate = true;
  return t;
}

const SOMMETS_NAPPE = `
attribute float aFeuille;     // 0 : feuillet du dessous (ou contre la paroi) ; 1 : le plus haut (ou le plus loin)
uniform float uRayon;
uniform float uSol;
varying vec3 vPos;
varying vec2 vUv;
varying float vFeuille;
void main() {
  vec3 p = position;
  #ifdef TAPIS
    p.y = uSol + 0.03 + aFeuille * 0.62;
  #endif
  #ifdef COL
    p.y = -0.1 + aFeuille * 0.17;
  #endif
  #ifdef VOILE
    // uv.y : 0 dans le col, 0.16 sur le bord, 1 au sol. Le voile roule par-dessus le bord, puis s'évase en bas.
    float haut = clamp(uv.y / 0.16, 0.0, 1.0), chute = clamp((uv.y - 0.16) / 0.84, 0.0, 1.0);
    float ecart = 0.03 + aFeuille * (0.1 + 0.2 * chute);
    float r = mix(uRayon - 0.42, uRayon + ecart, sin(haut * 1.5708)) + 0.5 * pow(chute, 5.0) * (0.4 + aFeuille);
    float y = (0.05 + 0.13 * aFeuille) * sin(haut * 2.6) + mix(0.0, uSol + 0.05, chute);
    p = vec3(position.x * r, y, position.z * r);
  #endif
  vPos = p; vUv = uv; vFeuille = aFeuille;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`;
const FRAGMENTS_NAPPE = `
uniform sampler2D uBruit;
uniform vec3 uCouleur;
uniform vec3 uOmbre;
uniform float uOpacite;
uniform float uTemps;
uniform float uRayon;
uniform float uPortee;
uniform float uJour;       // 1 : sol clair, où seules ses ombres la dessinent
varying vec3 vPos;
varying vec2 vUv;
varying float vFeuille;
// Le courant emporte le bruit ; deux copies décalées se relaient pour qu'il ne s'étire jamais.
float porte(vec2 p, vec2 v, float periode, float decalage) {
  float t = uTemps / periode + decalage, a = fract(t), b = fract(t + 0.5);
  float na = texture2D(uBruit, p - v * (a - 0.5) * periode + floor(t) * vec2(0.37, 0.61)).r;
  float nb = texture2D(uBruit, p - v * (b - 0.5) * periode + floor(t + 0.5) * vec2(0.37, 0.61) + 0.45).g;
  return mix(na, nb, abs(a * 2.0 - 1.0));
}
void main() {
  float a, corps, n, relief;
  #ifdef VOILE
    float chute = clamp((vUv.y - 0.16) / 0.84, 0.0, 1.0);
    // La vapeur accélère en tombant : ses filets s'allongent vers le bas.
    float trajet = 1.5 * sqrt(chute + 0.02) + min(vUv.y, 0.16);
    vec2 p = vec2(vUv.x * 3.0, trajet * 0.42 - uTemps * 0.17);
    vec2 pli = texture2D(uBruit, p * vec2(1.0, 0.7) + vec2(0.0, uTemps * 0.03)).rg - 0.5;
    n = texture2D(uBruit, p + pli * 0.13 + vFeuille * 0.09).r;
    float fin = texture2D(uBruit, vec2(vUv.x * 5.0, trajet * 0.8 - uTemps * 0.36) + pli * 0.2).b;
    // Elle déborde par langues, qui se déplacent lentement autour du col.
    float langue = texture2D(uBruit, vec2(vUv.x * 1.0 + uTemps * 0.006, uTemps * 0.017)).g;
    corps = n * 0.75 + fin * 0.3 + (langue - 0.5) * 0.7 + 0.32 - vFeuille * 0.5 - chute * 0.08;
    a = smoothstep(0.28, 0.85, corps) * smoothstep(0.0, 0.1, vUv.y) * (1.0 - smoothstep(0.93, 1.0, vUv.y));
    a *= smoothstep(0.0, 0.25, (uTemps - 0.35) * 0.75 - vUv.y) * 0.5;
    relief = n - texture2D(uBruit, p + pli * 0.13 + vFeuille * 0.09 + vec2(0.012, -0.02)).r;
  #else
    float r = length(vPos.xz);
    vec2 sens = vPos.xz / max(r, 0.001);
    #ifdef TAPIS
      float loin = max(0.0, r - uRayon) / uPortee;
      vec2 p = vPos.xz * 0.105;
      vec2 v = sens * 0.105 * mix(0.62, 0.16, smoothstep(0.0, 0.9, loin));
    #else
      float loin = r / uRayon;
      vec2 p = vPos.xz * 0.17;
      vec2 v = sens * 0.05 * loin + vec2(-sens.y, sens.x) * 0.02;
    #endif
    vec2 pli = vec2(porte(p * 1.3 + 0.3, v, 7.0, 0.2), porte(p * 1.3 + 0.7, v, 7.0, 0.7)) - 0.5;
    vec2 q = p + pli * 0.11;
    n = porte(q, v, 6.0, 0.0);
    float fin = porte(q * 2.7 + vFeuille * 0.05, v * 2.7, 4.0, 0.3);
    relief = n - porte(q + vec2(0.012, 0.016), v, 6.0, 0.0);
    #ifdef TAPIS
      // Épais au pied de la cuve, il s'amincit en s'éloignant et finit en volutes éparses.
      float bord = 0.62 * texture2D(uBruit, sens * 0.13 + uTemps * 0.004).r + 0.5;
      float reste = min(bord, 1.25 * (1.0 - exp(-max(0.0, uTemps - 1.1) * 0.42))) - loin;
      float epaisseur = mix(0.12, 1.0, smoothstep(0.0, 0.85, reste)) * mix(1.0, 0.75, loin);
      corps = n * 0.95 + fin * 0.35 - 0.42 + 0.5 * smoothstep(0.0, 0.7, reste) - vFeuille / epaisseur * 0.62;
      a = smoothstep(0.0, 0.5, corps) * smoothstep(0.0, 0.3, reste) * smoothstep(0.0, 0.04, r - uRayon * 0.5) * 0.34;
    #else
      corps = n * 1.05 + fin * 0.35 - 0.1 - vFeuille * 0.3 + 0.25 * loin * loin;
      a = smoothstep(0.2, 0.9, corps) * (1.0 - smoothstep(0.9, 0.99, loin)) * smoothstep(0.0, 0.8, uTemps) * 0.36;
    #endif
  #endif
  a *= uOpacite;
  if (a < 0.004) discard;
  // Éclairée d'en haut : crêtes blanches, creux et dessous gris bleuté.
  float clarte = clamp(mix(0.5, 0.38, uJour) + relief * mix(2.6, 2.3, uJour) + (n - 0.5) * mix(0.35, 0.7, uJour) + vFeuille * 0.45, 0.0, 1.0);
  gl_FragColor = vec4(mix(uOmbre, uCouleur, clarte), a);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

/** Une nappe du brouillard : TAPIS (au sol), VOILE (le long de la cuve) ou COL (à ras de l'azote). */
function nappeAzote(genre, feuilles, rayon, sol) {
  const portee = 2.1 + rayon * 0.75;
  const forme = genre === "TAPIS" ? new THREE.RingGeometry(rayon * 0.5, rayon + portee * 1.15, 72, 1)
    : genre === "COL" ? new THREE.CircleGeometry(rayon - 0.05, 48) : new THREE.CylinderGeometry(1, 1, 1, 72, 28, true);
  if (genre === "VOILE") { const uv = forme.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i)); }
  else forme.rotateX(-Math.PI / 2);
  const geometrie = new THREE.InstancedBufferGeometry();
  geometrie.index = forme.index;
  for (const nom of ["position", "uv"]) geometrie.setAttribute(nom, forme.attributes[nom]);
  geometrie.setAttribute("aFeuille", new THREE.InstancedBufferAttribute(Float32Array.from({ length: feuilles }, (_, i) => i / (feuilles - 1)), 1));
  geometrie.instanceCount = feuilles;
  const mesh = new THREE.Mesh(geometrie, new THREE.ShaderMaterial({ defines: { [genre]: 1 },
    uniforms: { uBruit: { value: textureBruit() }, uCouleur: { value: new THREE.Color("#f7fbfd") }, uOmbre: { value: new THREE.Color("#8da4b4") },
      uOpacite: { value: 0 }, uTemps: { value: 0 }, uRayon: { value: rayon }, uSol: { value: sol }, uPortee: { value: portee }, uJour: { value: 0 } },
    vertexShader: SOMMETS_NAPPE, fragmentShader: FRAGMENTS_NAPPE, transparent: true, depthWrite: false, side: THREE.DoubleSide }));
  mesh.frustumCulled = false;
  mesh.raycast = () => {};
  mesh.renderOrder = 5;
  return mesh;
}

/** Plaque de givre : un éclat mince aux bords irréguliers, à facettes ; chaque exemplaire a ses proportions. */
let formeGivre = null, matiereGivre = null;
function plaquesDeGivre(n) {
  if (!formeGivre) {
    const contour = new THREE.Shape();
    [[-0.5, -0.1], [-0.28, -0.42], [0.12, -0.36], [0.5, -0.16], [0.4, 0.2], [0.08, 0.46], [-0.3, 0.3]]
      .forEach(([x, y], i) => i ? contour.lineTo(x, y) : contour.moveTo(x, y));
    formeGivre = new THREE.ExtrudeGeometry(contour, { depth: 0.1, bevelEnabled: true, bevelSegments: 1, bevelSize: 0.05, bevelThickness: 0.05 });
    formeGivre.center();
    matiereGivre = new THREE.MeshStandardMaterial({ color: "#cfe6f3", emissive: "#5f9cc0", emissiveIntensity: 0.12,
      roughness: 0.28, metalness: 0.05, flatShading: true, transparent: true, opacity: 0.93 });
  }
  const mesh = new THREE.InstancedMesh(formeGivre, matiereGivre, n);
  mesh.frustumCulled = false;
  mesh.raycast = () => {};
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  return mesh;
}

const PAQUET = 5;   // les plaques se décrochent par paquets du même endroit
const objetGivre = new THREE.Object3D();
/** Place les plaques de givre à l'instant s : décrochage, chute freinée par l'air, petit rebond, fonte. */
function animerPlaques(effet, s, sol) {
  const { plaques, W, H, D, coffre, rack } = effet;
  for (let i = 0; i < plaques.count; i++) {
    const g = Math.floor(i / PAQUET) + 400, a = (k) => alea(i + 700, k), b = (k) => alea(g, k);
    // Un premier paquet part avec la porte, les autres se décrochent ensuite, de plus en plus rares.
    const t = s - 0.12 - 2.4 * b(1) * b(2) - 0.14 * a(3);
    const taille = 0.05 + 0.17 * a(4) * a(4);
    let x, y, z, vx = (a(5) - 0.5) * 0.7, vz;
    if (rack) {
      x = (b(3) - 0.5) * rack.largeur * 0.9; z = (b(4) - 0.5) * rack.profondeur * 0.9; y = 0; vz = (a(6) - 0.5) * 0.4;
    } else if (coffre) {
      x = (b(3) - 0.5) * W * 0.9; z = D / 2 + 0.16; y = 0.02; vz = 0.25 + a(6) * 0.5;
    } else {
      // Surtout du haut du cadre, un peu de ses montants et du bord des étages.
      const lieu = b(5);
      x = lieu < 0.6 || lieu > 0.8 ? (b(3) - 0.5) * W * 0.9 : (b(3) < 0.5 ? -0.47 : 0.47) * W;
      y = lieu < 0.6 ? H * 0.47 : (b(4) - 0.35) * H * 0.75;
      z = 0.02; vz = 0.35 + a(6) * 0.9;
    }
    x += (a(7) - 0.5) * 0.3; y += (a(8) - 0.5) * 0.08;
    if (t <= 0) { objetGivre.scale.setScalar(0); objetGivre.updateMatrix(); plaques.setMatrixAt(i, objetGivre.matrix); continue; }
    // Chute freinée : les grosses plaques tombent plus vite que les petites.
    const limite = 5 + 26 * taille, frein = limite / 15;
    const chute = (u) => limite * (u - frein * (1 - Math.exp(-u / frein)));
    const plancher = sol + taille * 0.12, hauteur = Math.max(0, y - plancher);
    let u = t, pose = 0;
    if (chute(t) >= hauteur) {
      let bas = 0, haut = t;
      for (let k = 0; k < 14; k++) { const m = (bas + haut) / 2; if (chute(m) < hauteur) bas = m; else haut = m; }
      u = haut; pose = t - haut;
    }
    const glisse = (1 - Math.exp(-5 * pose)) / 5, choc = limite * (1 - Math.exp(-u / frein));
    const rebond = pose ? Math.max(0, choc * (0.12 + 0.14 * a(9)) * pose - 7.5 * pose * pose) : 0;
    const tour = 1 - Math.exp(-3 * u), couche = lisse(pose * 5);
    objetGivre.position.set(x + vx * (u * 0.8 + 3 * glisse), pose ? plancher + rebond : y - chute(u), z + vz * (tour / 3 * 1.6 + 2 * glisse));
    // En l'air la plaque tournoie ; au sol elle s'arrête à plat.
    const vrille = u * (3 + 7 * a(10));
    objetGivre.rotation.set((a(11) * 6 + vrille) * (1 - couche) - Math.PI / 2 * couche, (a(12) * 6 + vrille * 0.6) * (1 - couche), a(13) * 6);
    const fonte = 1 - lisse((pose - 0.5 - 0.5 * a(14)) / 0.9);
    objetGivre.scale.set(taille * fonte, taille * (0.55 + 0.6 * a(15)) * fonte, taille * (0.5 + 0.6 * a(16)) * fonte);
    objetGivre.updateMatrix();
    plaques.setMatrixAt(i, objetGivre.matrix);
  }
  plaques.instanceMatrix.needsUpdate = true;
}

/**
 * Crée l'effet (caché) dans le groupe de l'appareil.
 * cadre : { x, y, z } point de sortie ; { largeur, hauteur } de l'ouverture (porte) ou { largeur, profondeur }
 * (coffre, coffre: true) ; sol : y du sol (repère du nuage) ; rayon : rayon du col pour l'azote.
 */
export function creerEffetFroid(groupe, genre, cadre) {
  if (!genre) return null;
  const nuage = new THREE.Group();
  nuage.position.set(cadre.x, cadre.y, cadre.z);
  nuage.visible = false;
  const W = cadre.largeur || 1, H = cadre.hauteur || 1, D = cadre.profondeur || 1, R = cadre.rayon || 0.5;
  const coffre = Boolean(cadre.coffre);
  // Point de départ dans l'ouverture : la porte (plan vertical) ou le dessus du coffre (plan horizontal).
  const dansOuverture = (i, bas = 0) => coffre
    ? [(alea(i, 1) - 0.5) * W * 0.8, -alea(i, 3) * 0.08, (alea(i, 2) - 0.5) * D * 0.8]
    : [(alea(i, 1) - 0.5) * W * 0.8, (bas + (1 - bas) * alea(i, 2) - 0.5) * H * 0.7, -alea(i, 3) * 0.3];
  const couches = [];
  if (genre === "neige") {
    couches.push(couche("nappe", 80, textureVolute(), "#cfe0ea", (i) => dansOuverture(i + 50, 0.15)));
    couches.push(couche("flocons", 620, textureNeige(), "#f6fbff", (i) => dansOuverture(i, 0.25)));
  } else if (genre === "vapeur") {
    couches.push(couche("volutes", 72, textureVolute(), "#d2e4ee", (i) => dansOuverture(i, 0.2)));
  } else {
    const disque = (i) => { const a = alea(i, 1) * Math.PI * 2, r = Math.sqrt(alea(i, 2)) * R * 0.85; return [Math.cos(a) * r, 0.04, Math.sin(a) * r]; };
    couches.push(couche("brouillard", 110, textureVolute(), "#f4f9fc", disque));
    couches.push(couche("panache", 34, textureVolute(), "#f7fbfd", (i) => disque(i + 300)));
  }
  const nappes = genre === "azote" ? [nappeAzote("COL", 4, R, cadre.sol), nappeAzote("TAPIS", 10, R, cadre.sol), nappeAzote("VOILE", 5, R, cadre.sol)] : [];
  for (const mesh of nappes) nuage.add(mesh);
  for (const c of couches) nuage.add(c.mesh);
  const plaques = genre === "neige" ? plaquesDeGivre(200) : null;
  if (plaques) nuage.add(plaques);
  groupe.add(nuage);
  return { genre, nuage, couches, nappes, plaques, demarre: 0, duree: DUREES[genre], sol: cadre.sol, rayon: R, coffre, W, H, D,
    origine: nuage.position.clone(), rack: null };
}

/**
 * Relance l'effet (porte qui s'ouvre, canne qu'on sort). rack : { objet, largeur, profondeur } pour
 * un rack qu'on tire : la neige tombe alors juste sous ce rack (et le suit), pas devant toute la porte.
 */
export function lancerEffetFroid(effet, rack = null) {
  if (!effet) return;
  // La cuve d'azote fume tant qu'elle est ouverte : sortir une canne ne fait pas repartir la fumée de zéro.
  if (effet.genre === "azote" && effet.demarre && effet.nuage.visible) return;
  effet.demarre = performance.now();
  effet.rack = rack && !effet.coffre && effet.genre === "neige" ? rack : null;
  if (!effet.rack) effet.nuage.position.copy(effet.origine);
  effet.nuage.visible = true;
}

/**
 * Vie d'une particule : 0 avant sa naissance et après sa fin, monte vite, s'efface doucement.
 * Renvoie [âge en s depuis la naissance, opacité relative].
 */
function vie(s, i, retard, duree) {
  const t = s - alea(i, 4) * retard;
  const vieI = duree * (0.75 + 0.25 * alea(i, 9));
  if (t <= 0 || t >= vieI) return [Math.max(0, t), 0];
  const a = t / vieI;
  return [t, lisse(a * 6) * Math.pow(1 - a, 1.4)];
}

const APAISEMENT = 2500;   // la fumée ralentit en 2,5 s au lieu de se figer d'un coup

/** Avance l'effet ; renvoie vrai tant qu'il faut encore des images.
 *  repos : depuis combien de ms (positif) plus personne ne regarde ; la fumée d'azote s'arrête alors. */
export function animerEffetFroid(effet, ouverture, temps, reduit, repos = -1) {
  if (!effet) return false;
  if (effet.genre === "azote" && effet.nuage.visible) {
    // Le temps de l'effet s'arrête avec lui : au geste suivant, la fumée reprend où elle en était.
    const pas = Math.max(0, temps - (effet.vu ?? temps));
    const vitesse = repos <= 0 ? 1 : Math.max(0, 1 - repos / APAISEMENT);
    effet.demarre += effet.arrete ? pas : pas * (1 - vitesse);
    effet.arrete = repos >= APAISEMENT;
  }
  effet.vu = temps;
  const ecoule = Math.max(0, temps - effet.demarre);
  const s = ecoule / 1000;
  const enCours = effet.genre === "azote" || ecoule < effet.duree;
  const global = ouverture;
  effet.nuage.visible = enCours && global > 0.01;
  if (!effet.nuage.visible) return false;
  if (effet.liquide) effet.liquide.position.y = -0.13 + 0.015 * Math.sin(s * 1.8);
  const { rayon, coffre, W, D, rack } = effet;
  let sol = effet.sol;
  if (rack) {
    // Sous le rack tiré : le nuage le suit pendant qu'il sort ; le sol reste celui de l'appareil.
    const o = rack.objet.position;
    effet.nuage.position.set(o.x + rack.largeur / 2, o.y - 0.06, o.z - rack.profondeur / 2);
    sol = effet.origine.y + effet.sol - effet.nuage.position.y;
  }
  if (effet.plaques) {
    effet.plaques.visible = !reduit;
    if (!reduit) animerPlaques(effet, s, sol);
  }
  const jour = window.CryoPalettes?.modeActif() === "sombre" ? 0 : 1;
  for (const { material: { uniforms: u } } of effet.nappes) {
    u.uTemps.value = reduit ? 30 : s;       // mouvement réduit : la même brume, immobile
    u.uOpacite.value = global;
    u.uJour.value = jour;
    u.uOmbre.value.set(jour ? "#80919e" : "#8da4b4");
  }
  for (const c of effet.couches) {
    const { aCentre, aForme } = c.mesh.geometry.attributes, p = aCentre.array, f = aForme.array;
    c.mesh.material.uniforms.uOpacite.value = global;
    c.mesh.material.uniforms.uSol.value = sol;
    for (let i = 0; i < c.n; i++) {
      const bx = c.bases[i * 3], by = c.bases[i * 3 + 1], bz = c.bases[i * 3 + 2];
      let x = bx, y = by, z = bz, t = 0, a = 0, d = 0.3, plat = 1;
      if (reduit) {
        // Mouvement réduit : une brume immobile et discrète.
        f.set([c.sorte === "flocons" ? 0.04 : 0.5, 0.2, i, 1], i * 4);
        continue;
      }
      if (c.sorte === "flocons") {
        // Poudre de givre : si légère qu'elle atteint aussitôt sa vitesse de chute et suit les remous de l'air.
        [t, a] = vie(s, i, 2.4, 2.8);
        const poids = 0.7 + alea(i, 6) * 1.7, remous = Math.sin(t * 2.3 + i) * 0.1 + Math.sin(t * 4.1 + i * 1.7) * 0.05;
        const chute = poids * (t - 0.25 * (1 - Math.exp(-4 * t)));
        if (rack) {
          x = (bx / (W * 0.8)) * rack.largeur * 0.95 + remous;
          z = (alea(i, 13) - 0.5) * rack.profondeur * 0.9 + remous * 0.8;
          y = -chute;
        } else if (coffre) {
          // S'élève dans le souffle froid, puis retombe dans le coffre ou devant lui.
          x = bx + remous; z = bz + (0.1 + alea(i, 5) * 0.4) * t;
          y = by + (0.5 + alea(i, 7) * 0.7) * (1 - Math.exp(-2.2 * t)) - chute * 0.6;
          if (y < by && Math.abs(z) < D * 0.45) a *= Math.max(0, 1 + (y - by) * 6);
        } else {
          // Le souffle de la porte la pousse dehors, puis elle retombe presque à la verticale.
          x = bx + remous + (alea(i, 7) - 0.5) * 0.5 * t;
          y = by - chute;
          z = bz + (0.8 + alea(i, 5) * 1.3) * (1 - Math.exp(-1.8 * t)) + remous;
        }
        if (y <= sol) { y = sol + 0.01; a *= 0.4; }
        d = 0.09 + alea(i, 8) * 0.16;
        a *= 0.62 + 0.38 * Math.sin(t * 11 + i * 2.3);   // scintillement des cristaux
      } else if (c.sorte === "nappe") {
        // Air froid, plus lourd : il glisse hors de l'appareil, tombe et s'étale au sol.
        [t, a] = vie(s, i, 1.0, 2.4);
        if (rack) {
          // Air froid qui coule du dessous du rack, à son aplomb.
          x = (bx / (W * 0.8)) * rack.largeur * 0.8 + (alea(i, 7) - 0.5) * 0.4 * t;
          z = (alea(i, 14) - 0.5) * rack.profondeur * 0.8 + 0.15 * t;
          y = -0.9 * t * t;
        } else if (coffre) {
          // Passe par-dessus le rebord avant (ou d'un côté) puis coule le long de la façade.
          const cote = alea(i, 10) < 0.7 ? "avant" : alea(i, 11) < 0.5 ? "gauche" : "droite";
          const sortie = Math.min(1, t / 0.5), chute = Math.max(0, t - 0.4);
          if (cote === "avant") { x = bx; z = bz + (D / 2 - bz + 0.12) * sortie + 0.05 * chute; }
          else { const sg = cote === "gauche" ? -1 : 1; x = bx + (sg * W / 2 - bx + sg * 0.12) * sortie + sg * 0.05 * chute; z = bz; }
          y = 0.06 * Math.sin(sortie * Math.PI) - 1.6 * chute * chute;
        } else {
          x = bx + (alea(i, 7) - 0.5) * 0.9 * t;
          z = bz + 0.7 * t + 0.2;
          y = by - 1.6 * t * t;
        }
        if (y <= sol + 0.06) {
          // Au sol : s'étale en s'éloignant.
          const etale = (sol + 0.06 - y) * 1.2;
          y = sol + 0.06; z += etale; x += (alea(i, 12) - 0.5) * etale;
        }
        d = 2.8 + t * 1.8 + alea(i, 8) * 1.0;
        a *= 0.32;
      } else if (c.sorte === "volutes") {
        // Buée tiède-froide : sort, gonfle, monte en tournoyant et se dissipe.
        [t, a] = vie(s, i, 1.1, 2.0);
        const phase = t * 1.8 + i * 0.63;
        x = bx + Math.sin(phase) * 0.25 * (1 + t);
        y = by + (0.7 + alea(i, 6) * 0.5) * t + (coffre ? 0.05 : 0);
        z = bz + (coffre ? 0 : 0.3 + 0.5 * t) + Math.cos(phase * 0.7) * 0.04;
        d = 2.0 + t * 1.6 + alea(i, 8) * 0.8;
        a *= 0.38;
      } else if (c.sorte === "brouillard") {
        // Azote : bouillonne dans le col, déborde, coule le long de la cuve et s'étale en nappe au sol.
        const cycle = 6;
        t = (s + alea(i, 20) * cycle) % cycle;
        a = lisse(t * 2.2) * lisse((cycle - t) / 2.4);
        // À l'ouverture, le brouillard met un instant à sortir : pas de nappe déjà au sol.
        a *= lisse((s - t * 0.45) * 2);
        const remous = Math.sin(t * 1.7 + i * 1.3) * 0.5 + Math.sin(t * 0.9 + i * 2.1) * 0.5;
        const ang = Math.atan2(bz, bx) + remous * 0.14, r0 = Math.hypot(bx, bz);
        const deborde = lisse(t / 1.1), chute = Math.max(0, t - 0.75 - alea(i, 22) * 0.35);
        // Freiné par l'air : accélère un peu puis tombe à vitesse constante.
        y = 0.16 * Math.sin(Math.min(1, t / 1.1) * Math.PI) - 3.4 * (chute - (1 - Math.exp(-1.6 * chute)) / 1.6);
        let r = r0 + (rayon + 0.14 - r0) * deborde + 0.07 * chute + remous * 0.05;
        const plancher = sol + 0.16 + alea(i, 23) * 0.16;
        if (y < plancher) {
          const etale = plancher - y;
          r += 2.6 * (1 - Math.exp(-etale * 0.32)) * (0.6 + 0.7 * alea(i, 24));
          y = plancher; plat = 1 - 0.5 * lisse(etale);
        }
        x = Math.cos(ang) * r; z = Math.sin(ang) * r;
        // Quelques volutes seulement : elles donnent du volume aux nappes, sur le bord et vues de côté.
        d = 1.9 + t * 0.9 + alea(i, 8) * 1.3;
        a *= 0.2;
      } else {
        // Panache : un peu de vapeur monte du col en s'enroulant puis se perd.
        [t, a] = vie((s + alea(i, 20) * 2.4) % 2.4, i, 0, 2.4);
        const ang = alea(i, 13) * Math.PI * 2 + t * 0.8;
        x = bx * 0.8 + Math.cos(ang) * 0.3 * t; z = bz * 0.8 + Math.sin(ang) * 0.3 * t;
        y = by + 0.75 * t;
        d = 1.3 + t * 1.5;
        a *= 0.22 * lisse(s * 1.5);
      }
      p[i * 3] = x; p[i * 3 + 1] = y; p[i * 3 + 2] = z;
      // Taille : même échelle qu'avant (part de la hauteur de l'image à cette distance).
      f[i * 4] = d * 0.344; f[i * 4 + 1] = a; f[i * 4 + 3] = plat;
      f[i * 4 + 2] = c.sorte === "flocons" ? 0 : i * 2.4 + t * (alea(i, 25) - 0.5) * 0.7;
    }
    aCentre.needsUpdate = aForme.needsUpdate = true;
  }
  return enCours && !reduit && !effet.arrete;
}
