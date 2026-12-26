/* Passage d'une boîte entre l'appareil et la vue ouverte.
 *
 * La boîte rangée et la boîte ouverte vivent dans deux scènes, à deux échelles. Une même pose est donc décrite
 * comme l'œil la voit : où elle est dans l'image, sa largeur en pixels, la face qu'elle nous montre. Traduite dans
 * chaque caméra, elle superpose les deux modèles à chaque instant, et rend exactement la pose de départ.
 */
import * as THREE from "../lib/three.module.min.js";

const DEVANT = new THREE.Vector3(0, 0, -1);
const melange = THREE.MathUtils.lerp;

/** De 0 à 1 entre `de` et `a`, sans à-coup au départ ni à l'arrivée. */
export function etape(p, de, a) {
  const t = THREE.MathUtils.clamp((p - de) / (a - de), 0, 1);
  return t * t * t * (t * (t * 6 - 15) + 10);
}

/** Volume d'un modèle dans son propre repère, sans ses textes flottants ni les pièces à `ignorer`. */
export function mesurer(racine, ignorer = new Set()) {
  racine.updateWorldMatrix(true, true);
  const versLui = racine.matrixWorld.clone().invert(), place = new THREE.Matrix4(), piece = new THREE.Box3(), tout = new THREE.Box3();
  (function visiter(o) {
    if (ignorer.has(o) || o.isSprite || (!o.visible && o !== racine)) return;
    if (o.isMesh && !o.isInstancedMesh && [o.material].flat().some((m) => m.visible)) {
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      tout.union(piece.copy(o.geometry.boundingBox).applyMatrix4(place.multiplyMatrices(versLui, o.matrixWorld)));
    }
    o.children.forEach(visiter);
  })(racine);
  return { centre: tout.getCenter(new THREE.Vector3()), cotes: tout.getSize(new THREE.Vector3()) };
}

/** Un objet de cette `largeur`, posé là, tel que la caméra le voit dans une image de l × h pixels. */
export function voir(position, orientation, largeur, camera, l, h) {
  const p = position.clone().applyMatrix4(camera.matrixWorldInverse), e = camera.projectionMatrix.elements, loin = -p.z;
  const tourne = new THREE.Quaternion().setFromRotationMatrix(camera.matrixWorldInverse).multiply(orientation);
  return { x: (e[0] * p.x / loin - e[8] + 1) * l / 2, y: (e[5] * p.y / loin - e[9] + 1) * h / 2, taille: e[0] * largeur / loin * l / 2,
    tourne: new THREE.Quaternion().setFromUnitVectors(p.normalize(), DEVANT).multiply(tourne) };
}

/** L'inverse : le repère à donner à un objet de cette `largeur` pour que la caméra le voie ainsi. */
export function placer(vue, largeur, camera, l, h) {
  const e = camera.projectionMatrix.elements, loin = e[0] * largeur * l / 2 / vue.taille;
  const p = new THREE.Vector3((2 * vue.x / l - 1 + e[8]) * loin / e[0], (2 * vue.y / h - 1 + e[9]) * loin / e[5], -loin);
  const tourne = new THREE.Quaternion().setFromUnitVectors(DEVANT, p.clone().normalize()).multiply(vue.tourne);
  return new THREE.Matrix4().compose(p, tourne, new THREE.Vector3(1, 1, 1)).premultiply(camera.matrixWorld);
}

/** Vue intermédiaire : la boîte avance droit dans l'image et grandit d'un pas régulier. */
export function entre(a, b, v) {
  return { x: melange(a.x, b.x, v), y: melange(a.y, b.y, v), taille: a.taille ** (1 - v) * b.taille ** v,
    tourne: a.tourne.clone().slerp(b.tourne, v) };
}

/** Matrice d'un modèle mesuré : centré sur le repère, à son `echelle`, avec les proportions `hauteur` et `profondeur`. */
export function habiller(repere, { centre, cotes }, echelle, hauteur, profondeur) {
  return repere.multiply(new THREE.Matrix4().makeScale(echelle, echelle * hauteur * cotes.x / cotes.y, echelle * profondeur * cotes.x / cotes.z))
    .multiply(new THREE.Matrix4().makeTranslation(-centre.x, -centre.y, -centre.z));
}

/** Élargit l'image d'une caméra réglée pour `taille` : ce qu'elle montrait reste à la même place, en haut à gauche. */
export function etendre(camera, taille, l, h) {
  const v = camera.view?.enabled ? camera.view : null;
  const plein = v ? [v.fullWidth, v.fullHeight, v.offsetX, v.offsetY] : [taille.l, taille.h, 0, 0];
  camera.aspect = plein[0] / plein[1];
  camera.setViewOffset(...plein, l, h);
}

/** Une caméra au même endroit que `de`, dont la perspective glisse vers celle de `a` : à k = 1, un même objet s'y dessine pareil. */
export function accorder(oeil, de, a, k) {
  oeil.copy(de);
  const e = oeil.projectionMatrix.elements, f = a.projectionMatrix.elements;
  for (const i of [0, 5, 8, 9]) e[i] = melange(e[i], f[i], k);
  oeil.projectionMatrixInverse.copy(oeil.projectionMatrix).invert();
  return oeil;
}

/** Deux feuilles posées sur l'image : le fond de la vue ouverte, et une copie de l'image qu'on laisse s'effacer. */
export function creerFeuilles() {
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const feuille = (matiere) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), matiere);
    m.frustumCulled = false;
    return new THREE.Scene().add(m);
  };
  const fond = new THREE.MeshBasicMaterial({ depthTest: false, depthWrite: false, toneMapped: false });
  const copie = new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, toneMapped: false,
    uniforms: { image: { value: null }, opacite: { value: 1 }, etendue: { value: new THREE.Vector2(1, 1) } },
    vertexShader: "varying vec2 place; void main() { place = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: "uniform sampler2D image; uniform float opacite; uniform vec2 etendue; varying vec2 place;"
      + "void main() { gl_FragColor = vec4(texture2D(image, vec2(place.x * etendue.x, 1.0 - (1.0 - place.y) * etendue.y)).rgb, opacite); }" });
  const scenes = { fond: feuille(fond), copie: feuille(copie) }, taille = new THREE.Vector2();
  let image = null;
  return {
    /** Le fond occupe la place qu'il aura dans la vue ouverte ; au-delà, son bord se prolonge. */
    etendreFond(large, haut) {
      const uv = scenes.fond.children[0].geometry.attributes.uv;
      uv.setXY(0, 0, 1); uv.setXY(1, large, 1); uv.setXY(2, 0, 1 - haut); uv.setXY(3, large, 1 - haut);
      uv.needsUpdate = true;
    },
    voiler(rendu, texture) {
      if (fond.map !== texture) { fond.map = texture; fond.needsUpdate = true; }
      rendu.render(scenes.fond, camera);
    },
    copier(rendu) {
      rendu.getDrawingBufferSize(taille);
      if (image?.image.width !== taille.x || image.image.height !== taille.y) {
        image?.dispose();
        image = copie.uniforms.image.value = new THREE.FramebufferTexture(taille.x, taille.y);
      }
      rendu.copyFramebufferToTexture(image);
    },
    /** Repose la copie par-dessus l'image du moment, `large` et `haut` fois plus grande qu'elle, sans l'étirer. */
    effacer(rendu, opacite, large = 1, haut = 1) {
      copie.uniforms.opacite.value = opacite;
      copie.uniforms.etendue.value.set(large, haut);
      rendu.autoClear = false;
      rendu.render(scenes.copie, camera);
      rendu.autoClear = true;
    },
    liberer() { image?.dispose(); image = copie.uniforms.image.value = null; },
  };
}
