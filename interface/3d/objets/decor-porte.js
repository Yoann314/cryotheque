/* La façade de la porte, au choix : la photo, le nom et l'écran de température, chacun à sa place et à sa taille.
 * d.facePorte = { groupe, x, y, l, h, z, pieces } : la face avant du battant ; pieces.nom et pieces.ecran = { groupe, cadre }. */
import * as THREE from "../../lib/three.module.min.js";

const textures = new Map();
/** Photos choisies sur cet ordinateur : { photo, avant: version remplacée, version }. Montrées sans attendre leur écriture. */
export const photosFraiches = new Map();
export const SORTES = ["photo", "nom", "ecran"];
export const PLACE_PHOTO = { x: 50, y: 71, l: 52 };      // photo jamais placée : au milieu de la porte

/** « photo:50;62;60|nom:50;12;70|ecran:non » : centre (x, et y depuis le haut) et largeur, en % de la porte ; « non » : caché. */
export function lireDecor(texte, avecPhoto = false) {
  if (!texte && avecPhoto) return { photo: { ...PLACE_PHOTO } };
  const res = {};
  for (const morceau of String(texte || "").split("|")) {
    const [sorte, place = ""] = morceau.split(":");
    if (!SORTES.includes(sorte)) continue;
    const [x, y, l] = place.split(";").map(Number);
    if (place === "non") res[sorte] = false;
    else if ([x, y, l].every(Number.isFinite) && l > 0) res[sorte] = { x, y, l };
  }
  return res;
}

/** L'inverse de lireDecor. */
export const ecrireDecor = (decor) => SORTES.filter((s) => decor[s] !== undefined)
  .map((s) => `${s}:${decor[s] ? [decor[s].x, decor[s].y, decor[s].l].join(";") : "non"}`).join("|");

/** Prépare la face avant d'un battant : le nom et l'écran y sont chacun dans leur groupe. */
export function facePorte(d, groupe, x, y, l, h, z) {
  const pieces = {};
  for (const sorte of ["nom", "ecran"]) { pieces[sorte] = { groupe: new THREE.Group(), cadre: null }; groupe.add(pieces[sorte].groupe); }
  return d.facePorte = { groupe, x, y, l, h, z, pieces };
}

/** Met le nom et l'écran à la place choisie ; sans choix, ils restent où l'appareil les porte. */
export function disposerDecor(d, decor) {
  const f = d.facePorte;
  if (!f) return;
  for (const [sorte, { groupe, cadre }] of Object.entries(f.pieces)) {
    const place = decor[sorte];
    if (place === false) { groupe.visible = false; groupe.traverse((o) => { o.raycast = () => {}; }); }
    if (!place || !cadre) continue;
    const k = f.l * place.l / 100 / cadre.l;
    groupe.scale.set(k, k, 1);
    groupe.position.set(f.x + f.l * place.x / 100 - k * cadre.x, f.y + f.h * (1 - place.y / 100) - k * cadre.y, sorte === "nom" ? 0.005 : 0);
  }
}

/** L'image d'une photo d'appareil, chargée une seule fois par version. */
export function texturePhoto(a) {
  const cle = `${a.id}:${a.photo_version || ""}`;
  if (!textures.has(cle)) {
    const ici = photosFraiches.get(a.id);
    if (ici && a.photo_version !== ici.avant) ici.version ??= a.photo_version;
    const lue = ici?.photo && ici.version === a.photo_version ? Promise.resolve({ photo: ici.photo })
      : window.appel(`/api/photo-appareil?id=${encodeURIComponent(a.id)}`);
    const pret = lue.then(async (r) => {
      // Le serveur peut encore rendre la photo d'avant : ne jamais la garder sous le nom de la nouvelle.
      if (!r.photo || (r.version && a.photo_version && r.version !== a.photo_version)) throw new Error("photo pas encore écrite");
      return new THREE.TextureLoader().loadAsync(r.photo);
    }).then((t) => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; });
    pret.catch(() => textures.delete(cle));
    textures.set(cle, pret);
  }
  return textures.get(cle);
}

/** Colle la photo sur la porte, sous le nom et l'écran. Plus grande que la porte, elle est coupée à ses bords. */
export function poserPhoto(d, texture, place) {
  const f = d.facePorte;
  if (!f || !place || !texture?.image) return null;
  const l = f.l * place.l / 100, h = l * texture.image.height / texture.image.width, bord = 0.012 * f.l;
  const gauche = f.l * place.x / 100 - l / 2, bas = f.h * (1 - place.y / 100) - h / 2;
  const x0 = Math.max(bord, gauche), x1 = Math.min(f.l - bord, gauche + l), y0 = Math.max(bord, bas), y1 = Math.min(f.h - bord, bas + h);
  if (x1 <= x0 || y1 <= y0) return null;
  const forme = new THREE.PlaneGeometry(x1 - x0, y1 - y0), uv = forme.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (x0 + uv.getX(i) * (x1 - x0) - gauche) / l, (y0 + uv.getY(i) * (y1 - y0) - bas) / h);
  const image = new THREE.Mesh(forme, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.55 }));
  image.position.set(f.x + (x0 + x1) / 2, f.y + (y0 + y1) / 2, f.z + 0.0025);
  f.groupe.add(image);
  return image;
}
