// Étiquettes fabriquées par codes.js, « photographiées » de biais, floues et bruitées, puis relues.
"use strict";
const fs = require("fs"), vm = require("vm"), path = require("path");
globalThis.window = globalThis;
for (const nom of ["codes.js", "lecteur-qr.js"]) vm.runInThisContext(fs.readFileSync(path.join(process.argv[2], nom), "utf8"), nom);

let graine = 7;
const hasard = () => (graine = (graine * 16807) % 2147483647) / 2147483647;

function photo(matrice, { module, angle = 0, fuite = 0, flou = 0, bruit = 0, ombre = 0, tache = 0, miroir = false }) {
  const n = matrice.length + 8, cote = n * module, l = Math.round(cote * 1.9), h = Math.round(cote * 1.9);
  const c = Math.cos(angle), s = Math.sin(angle), gris = new Float32Array(l * h);
  for (let y = 0; y < h; y += 1) for (let x = 0; x < l; x += 1) {
    let v = 0;
    for (const [ox, oy] of [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75], [0.75, 0.75]]) {
      const dx = x + ox - l / 2, dy = y + oy - h / 2, w = 1 + fuite * (dx + dy) / cote;
      let u = (dx * c + dy * s) / w / module + n / 2 - 4;
      const t = (-dx * s + dy * c) / w / module + n / 2 - 4;
      if (miroir) u = matrice.length - u;
      const dedans = u >= -4 && t >= -4 && u < n - 4 && t < n - 4;
      v += !dedans ? 120 : matrice[Math.floor(t)]?.[Math.floor(u)] ? 35 : 225;
    }
    gris[y * l + x] = v / 4 * (1 - ombre * x / l);
  }
  let image = gris;
  for (let passe = 0; passe < flou; passe += 1) {
    const suite = image.slice();
    for (let y = 1; y < h - 1; y += 1) for (let x = 1; x < l - 1; x += 1) {
      let v = 0;
      for (let j = -1; j <= 1; j += 1) for (let i = -1; i <= 1; i += 1) v += image[(y + j) * l + x + i];
      suite[y * l + x] = v / 9;
    }
    image = suite;
  }
  const r = tache * module;
  return { l, h, gris: Uint8Array.from(image, (v, i) => {
    const x = i % l - l / 2, y = Math.floor(i / l) - h / 2;
    if (r && Math.hypot(x, y) < r) v = 210;
    return Math.max(0, Math.min(255, v + (hasard() - 0.5) * 2 * bruit));
  }) };
}

const textes = ["BX1", "CRYO1|a1b2c3d4|tube|TU2097", "CRYO1|3f2c9a70-5b1e-4d53-9d0e-2f6a9c1b7e44|boite|BX17",
  "CRYO1|3f2c9a70-5b1e-4d53-9d0e-2f6a9c1b7e44|tube|TU12345-un-identifiant-plus-long-encore-ici-99",
  "PBMC-01 | Freezer -80-1-2-3-4:A1 | 2024-03-01 | CRYO2:3f2c9a70:tube:TU315",
  "Échantillon du donneur n° 42, congelée | Congélateur -80 °C-4-3-2-1:H12 | 2024-03-01 | CRYO2:3f2c9a70:tube:TU12345"];
const cas = { droit: { module: 4 }, penche: { module: 4, angle: 0.4 }, retourne: { module: 3.3, angle: 2.7 }, petit: { module: 2.4, angle: 0.1 },
  perspective: { module: 5, angle: -0.3, fuite: 0.18 }, flou: { module: 5, angle: 0.2, flou: 2, bruit: 12 },
  ombre: { module: 4, angle: 1.2, ombre: 0.65, bruit: 8 }, tache: { module: 4, angle: 0.15, tache: 1.6 } };
const rates = [];
let lent = 0;
for (const texte of textes) for (const [nom, reglage] of Object.entries(cas)) {
  const { gris, l, h } = photo(window.CryoCodes.creerMatrice(texte), reglage);
  const debut = performance.now(), lu = CryoLecteurQR.lire(gris, l, h);
  lent = Math.max(lent, performance.now() - debut);
  if (lu !== texte) rates.push(`${nom} (${texte.length} caractères) → ${lu}`);
}
// Sans étiquette, rien n'est inventé.
for (let i = 0; i < 6; i += 1) {
  const l = 300, h = 220, gris = Uint8Array.from({ length: l * h }, (_, k) => 128 + 100 * Math.sin(k / (3 + i)) * hasard());
  const lu = CryoLecteurQR.lire(gris, l, h);
  if (lu) rates.push(`bruit → ${lu}`);
}
console.log(JSON.stringify({ rates, lent: Math.round(lent) }));
