"use strict";

/* Lecture des étiquettes QR de Cryothèque sans le concours du navigateur : Safari (iPhone) ne sait pas les lire.
 * Même format que codes.js : Model 2, octets, correction L, versions 1 à 6. */
(() => {
  const DONNEES = [0, 19, 34, 55, 80, 108, 136];
  const CORRECTION = [0, 7, 10, 15, 20, 26, 18];     // par bloc
  const BLOCS = [0, 1, 1, 1, 1, 1, 2];
  const EXP = new Uint8Array(512), LOG = new Uint8Array(256);
  for (let i = 0, x = 1; i < 255; i += 1) {
    EXP[i] = EXP[i + 255] = x;
    LOG[x] = i;
    x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
  }
  const fois = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);
  const inverse = (a) => EXP[255 - LOG[a]];

  /** 1 = sombre. Seuil local : chaque pixel est comparé à la moyenne de son voisinage (ombre, reflet, givre). */
  function binariser(gris, l, h) {
    const somme = new Float64Array((l + 1) * (h + 1));
    for (let y = 0; y < h; y += 1) for (let x = 0, ligne = 0; x < l; x += 1) {
      ligne += gris[y * l + x];
      somme[(y + 1) * (l + 1) + x + 1] = somme[y * (l + 1) + x + 1] + ligne;
    }
    const r = Math.max(8, Math.round(Math.min(l, h) / 10)), noir = new Uint8Array(l * h);
    for (let y = 0; y < h; y += 1) {
      const y0 = Math.max(0, y - r), y1 = Math.min(h, y + r + 1);
      for (let x = 0; x < l; x += 1) {
        const x0 = Math.max(0, x - r), x1 = Math.min(l, x + r + 1);
        const moyenne = (somme[y1 * (l + 1) + x1] - somme[y0 * (l + 1) + x1] - somme[y1 * (l + 1) + x0] + somme[y0 * (l + 1) + x0])
          / ((x1 - x0) * (y1 - y0));
        noir[y * l + x] = gris[y * l + x] < moyenne - 7 ? 1 : 0;
      }
    }
    return noir;
  }

  /** Cinq bandes sombre, clair, sombre, clair, sombre dans les proportions 1:1:3:1:1. Rend la taille d'un module. */
  function proportions(n) {
    const module = (n[0] + n[1] + n[2] + n[3] + n[4]) / 7;
    if (module < 1) return 0;
    const ecart = module * 0.72;
    return Math.abs(n[0] - module) < ecart && Math.abs(n[1] - module) < ecart && Math.abs(n[2] - 3 * module) < 2.2 * ecart
      && Math.abs(n[3] - module) < ecart && Math.abs(n[4] - module) < ecart ? module : 0;
  }

  /** Depuis (x, y), au cœur supposé d'un repère, mesure les cinq bandes le long de (dx, dy), un axe de l'image.
   *  Rend le milieu exact de la bande centrale ; un pixel i couvre de i à i + 1. */
  function traverser(noir, l, h, x, y, dx, dy, longueur) {
    const x0 = Math.floor(x), y0 = Math.floor(y);
    const vu = (i) => {
      const px = x0 + dx * i, py = y0 + dy * i;
      return px < 0 || py < 0 || px >= l || py >= h ? -1 : noir[py * l + px];
    };
    if (vu(0) !== 1) return null;
    const cote = (sens) => {
      const n = [0, 0, 0];
      let i = sens > 0 ? 1 : 0;
      for (let bande = 0; bande < 3; bande += 1) {
        const attendu = bande === 1 ? 0 : 1;
        while (vu(i * sens) === attendu && n[bande] <= longueur) { n[bande] += 1; i += 1; }
        if (!n[bande] && !(bande === 0 && sens > 0)) return null;
      }
      return n;
    };
    const avant = cote(-1), apres = cote(1);
    if (!avant || !apres) return null;
    const module = proportions([avant[2], avant[1], avant[0] + apres[0], apres[1], apres[2]]);
    return module ? { module, milieu: (dx ? x0 : y0) + (apres[0] - avant[0]) / 2 + 1 } : null;
  }

  function reperes(noir, l, h) {
    const trouves = [];
    for (let y = 0; y < h; y += 1) {
      let n = [0, 0, 0, 0, 0], bande = 0;
      for (let x = 0; x <= l; x += 1) {
        const v = x < l ? noir[y * l + x] : -1;
        if (v === (bande % 2 ? 0 : 1)) { n[bande] += 1; continue; }
        if (bande === 0 && !n[0]) continue;
        if (bande < 4) { bande += 1; n[bande] = 1; continue; }
        const module = proportions(n);
        if (module) {
          let cx = x - n[4] - n[3] - n[2] / 2, cy = y + 0.5;
          const vertical = traverser(noir, l, h, cx, cy, 0, 1, module * 6);
          if (vertical) {
            cy = vertical.milieu;
            const horizontal = traverser(noir, l, h, cx, cy, 1, 0, module * 6);
            if (horizontal) {
              cx = horizontal.milieu;
              const taille = (vertical.module + horizontal.module) / 2;
              const meme = trouves.find((t) => Math.hypot(t.x - cx, t.y - cy) < 2.5 * Math.max(t.module, taille));
              if (meme) {
                meme.x = (meme.x * meme.vus + cx) / (meme.vus + 1);
                meme.y = (meme.y * meme.vus + cy) / (meme.vus + 1);
                meme.module = (meme.module * meme.vus + taille) / (meme.vus + 1);
                meme.vus += 1;
              } else trouves.push({ x: cx, y: cy, module: taille, vus: 1 });
            }
          }
        }
        n = [n[2], n[3], n[4], 1, 0]; bande = 3;
      }
    }
    return trouves.sort((a, b) => b.vus - a.vus).slice(0, 8);
  }

  /** Les trois coins d'un même code, dans l'ordre haut-gauche, haut-droite, bas-gauche. */
  function triplets(points) {
    const sortie = [];
    for (let i = 0; i < points.length; i += 1) for (let j = i + 1; j < points.length; j += 1) for (let k = j + 1; k < points.length; k += 1) {
      const t = [points[i], points[j], points[k]];
      const modules = t.map((p) => p.module);
      if (Math.max(...modules) > 1.9 * Math.min(...modules)) continue;
      const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
      const cotes = [[t[1], t[2], t[0]], [t[0], t[2], t[1]], [t[0], t[1], t[2]]].sort((a, b) => d(b[0], b[1]) - d(a[0], a[1]));
      let [a, b, coin] = cotes[0];
      const da = d(coin, a), db = d(coin, b), long = d(a, b);
      if (Math.max(da, db) > 1.7 * Math.min(da, db)) continue;
      const angle = Math.abs((da * da + db * db - long * long) / (2 * da * db));
      if (angle > 0.55) continue;
      if ((a.x - coin.x) * (b.y - coin.y) - (a.y - coin.y) * (b.x - coin.x) < 0) [a, b] = [b, a];
      sortie.push({ points: [coin, a, b], note: angle + Math.abs(da - db) / Math.max(da, db) - 0.01 * (a.vus + b.vus + coin.vus) });
    }
    return sortie.sort((a, b) => a.note - b.note).slice(0, 6).map((x) => x.points);
  }

  /** Transformation plane qui envoie quatre points du code sur quatre points de l'image. */
  function projection(de, vers) {
    const m = [];
    for (let i = 0; i < 4; i += 1) {
      const [x, y] = de[i], [u, v] = vers[i];
      m.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]);
    }
    for (let c = 0; c < 8; c += 1) {
      let pivot = c;
      for (let i = c + 1; i < 8; i += 1) if (Math.abs(m[i][c]) > Math.abs(m[pivot][c])) pivot = i;
      if (Math.abs(m[pivot][c]) < 1e-9) return null;
      [m[c], m[pivot]] = [m[pivot], m[c]];
      for (let i = 0; i < 8; i += 1) if (i !== c) {
        const f = m[i][c] / m[c][c];
        for (let j = c; j < 9; j += 1) m[i][j] -= f * m[c][j];
      }
    }
    const p = m.map((ligne, i) => ligne[8] / ligne[i]);
    return (x, y) => {
      const w = p[6] * x + p[7] * y + 1;
      return [(p[0] * x + p[1] * y + p[2]) / w, (p[3] * x + p[4] * y + p[5]) / w];
    };
  }

  /** Petit repère du quatrième coin (versions 2 à 6) : les places où ses 25 modules se voient le mieux, la meilleure
   *  d'abord. Vu de biais, le code en montre parfois de fausses : la correction d'erreurs tranche ensuite. */
  function alignement(noir, l, h, vers, taille, module) {
    const centre = taille - 6.5, rayon = Math.max(3, Math.round(module * taille / 5)), pas = Math.max(1, Math.round(module / 3));
    const motif = [];
    for (let dy = -2; dy <= 2; dy += 1) for (let dx = -2; dx <= 2; dx += 1) {
      const [x, y] = vers(centre + dx, centre + dy);
      motif.push([x, y, Math.max(Math.abs(dx), Math.abs(dy)) === 1 ? 0 : 1]);
    }
    const [x0, y0] = vers(centre, centre), groupes = [];
    for (let oy = -rayon; oy <= rayon; oy += pas) for (let ox = -rayon; ox <= rayon; ox += pas) {
      let note = 0;
      for (const [x, y, attendu] of motif) {
        const px = Math.floor(x + ox), py = Math.floor(y + oy);
        if (px >= 0 && py >= 0 && px < l && py < h && noir[py * l + px] === attendu) note += 1;
      }
      if (note < 20) continue;
      const x = x0 + ox, y = y0 + oy, proche = groupes.find((g) => Math.hypot(g.x - x, g.y - y) < 1.5 * module);
      if (!proche) groupes.push({ x, y, note, vus: 1 });
      else if (note > proche.note) Object.assign(proche, { x, y, note, vus: 1 });
      else if (note === proche.note) {
        proche.vus += 1;
        proche.x += (x - proche.x) / proche.vus;
        proche.y += (y - proche.y) / proche.vus;
      }
    }
    return groupes.sort((a, b) => b.note - a.note).slice(0, 8).map((g) => [g.x, g.y]);
  }

  /** Corrige les octets abîmés (Reed-Solomon) ; null si le code est trop abîmé. */
  function corriger(mots, nombre) {
    const syndromes = [];
    for (let i = 0; i < nombre; i += 1) syndromes.push(mots.reduce((s, m) => fois(s, EXP[i]) ^ m, 0));
    if (syndromes.every((s) => !s)) return mots;
    let lieu = [1], ancien = [1], degre = 0, m = 1, b = 1;
    for (let n = 0; n < nombre; n += 1) {
      let ecart = syndromes[n];
      for (let i = 1; i <= degre; i += 1) ecart ^= fois(lieu[i] || 0, syndromes[n - i]);
      if (!ecart) { m += 1; continue; }
      const copie = lieu.slice(), facteur = fois(ecart, inverse(b));
      for (let i = 0; i < ancien.length; i += 1) lieu[i + m] = (lieu[i + m] || 0) ^ fois(facteur, ancien[i]);
      for (let i = 0; i < lieu.length; i += 1) lieu[i] ||= 0;
      if (2 * degre <= n) { degre = n + 1 - degre; ancien = copie; b = ecart; m = 1; } else m += 1;
    }
    if (degre * 2 > nombre) return null;
    const evaluer = (poly, x) => poly.reduceRight((s, c) => fois(s, x) ^ c, 0);
    const produit = Array(nombre).fill(0);
    for (let i = 0; i < nombre; i += 1) for (let j = 0; j <= i; j += 1) produit[i] ^= fois(syndromes[i - j], lieu[j] || 0);
    const derivee = lieu.map((c, i) => (i % 2 ? c : 0)).slice(1);
    const repare = mots.slice();
    let trouves = 0;
    for (let i = 0; i < mots.length; i += 1) {
      const puissance = mots.length - 1 - i, x = EXP[(255 - puissance) % 255];
      if (evaluer(lieu, x)) continue;
      const bas = evaluer(derivee, x);
      if (!bas) return null;
      repare[i] ^= fois(EXP[puissance], fois(evaluer(produit, x), inverse(bas)));
      trouves += 1;
    }
    if (trouves !== degre) return null;
    for (let i = 0; i < nombre; i += 1) if (repare.reduce((s, mot) => fois(s, EXP[i]) ^ mot, 0)) return null;
    return repare;
  }

  const MASQUES = [(x, y) => (x + y) % 2, (x, y) => y % 2, (x) => x % 3, (x, y) => (x + y) % 3,
    (x, y) => (Math.floor(y / 2) + Math.floor(x / 3)) % 2, (x, y) => ((x * y) % 2) + ((x * y) % 3),
    (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2, (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2];
  const FORMATS = MASQUES.map((_, masque) => {
    const valeur = 0b01000 | masque;
    let reste = valeur << 10;
    for (let i = 14; i >= 10; i -= 1) if ((reste >>> i) & 1) reste ^= 0x537 << (i - 10);
    return ((valeur << 10) | reste) ^ 0x5412;
  });

  function dechiffrer(module, taille) {
    const version = (taille - 17) / 4, bout = taille - 1;
    const premier = [], second = [];
    for (let i = 0; i <= 5; i += 1) premier.push([8, i]);
    premier.push([8, 7], [8, 8], [7, 8]);
    for (let i = 9; i < 15; i += 1) premier.push([14 - i, 8]);
    for (let i = 0; i < 8; i += 1) second.push([bout - i, 8]);
    for (let i = 8; i < 15; i += 1) second.push([8, taille - 15 + i]);
    let masque = -1, meilleur = 5;
    for (const places of [premier, second]) FORMATS.forEach((format, i) => {
      const ecart = places.reduce((s, [x, y], b) => s + (module(x, y) !== ((format >>> b) & 1) ? 1 : 0), 0);
      if (ecart < meilleur) { meilleur = ecart; masque = i; }
    });
    if (masque < 0) return null;
    const reserve = (x, y) => (x < 9 && y < 9) || (x >= taille - 8 && y < 9) || (x < 9 && y >= taille - 8) || x === 6 || y === 6
      || (version > 1 && Math.abs(x - taille + 7) <= 2 && Math.abs(y - taille + 7) <= 2);
    const bits = [];
    for (let droite = bout; droite >= 1; droite -= 2) {
      if (droite === 6) droite = 5;
      const monte = ((droite + 1) & 2) === 0;
      for (let pas = 0; pas < taille; pas += 1) {
        const y = monte ? bout - pas : pas;
        for (const x of [droite, droite - 1]) if (!reserve(x, y)) bits.push(module(x, y) ^ (MASQUES[masque](x, y) === 0 ? 1 : 0));
      }
    }
    const lire = (source, debut, n) => { let v = 0; for (let i = 0; i < n; i += 1) v = (v << 1) | (source[debut + i] || 0); return v; };
    // Les octets des blocs alternent (version 6) : chacun est rassemblé, puis corrigé seul.
    const n = BLOCS[version], total = DONNEES[version] + n * CORRECTION[version], blocs = Array.from({ length: n }, () => []);
    for (let i = 0; i < total; i += 1) blocs[i % n].push(lire(bits, i * 8, 8));
    const justes = blocs.map((bloc) => corriger(bloc, CORRECTION[version]));
    if (justes.some((x) => !x)) return null;
    const flux = justes.flatMap((bloc) => [...bloc.slice(0, DONNEES[version] / n)]).flatMap((mot) => Array.from({ length: 8 }, (_, i) => (mot >>> (7 - i)) & 1));
    if (lire(flux, 0, 4) !== 0b0100) return null;
    const longueur = lire(flux, 4, 8);
    if (!longueur || longueur > DONNEES[version] - 2) return null;
    return new TextDecoder().decode(Uint8Array.from({ length: longueur }, (_, i) => lire(flux, 12 + i * 8, 8)));
  }

  const ECARTS = [0, 0.7, -0.7, 1.4, -1.4, 2.1, -2.1, 2.8, -2.8];
  /** gris : luminance (0 à 255) de l × h pixels. Rend le texte de l'étiquette, ou null. */
  function lire(gris, l, h) {
    const noir = binariser(gris, l, h);
    for (const [hg, hd, bg] of triplets(reperes(noir, l, h))) {
      const module = (hg.module + hd.module + bg.module) / 3;
      const cote = (Math.hypot(hd.x - hg.x, hd.y - hg.y) + Math.hypot(bg.x - hg.x, bg.y - hg.y)) / 2 / module + 7;
      const proche = Math.round((cote - 17) / 4);
      for (const version of [proche, proche + 1, proche - 1]) {
        if (version < 1 || version > 6) continue;
        const taille = version * 4 + 17, trois = [[3.5, 3.5], [taille - 3.5, 3.5], [3.5, taille - 3.5]];
        const vus = [[hg.x, hg.y], [hd.x, hd.y], [bg.x, bg.y]];
        const plat = projection([...trois, [taille - 3.5, taille - 3.5]], [...vus, [hd.x + bg.x - hg.x, hd.y + bg.y - hg.y]]);
        if (!plat) continue;
        const place = version > 1 ? taille - 6.5 : taille - 3.5;
        const coins = version > 1 ? alignement(noir, l, h, plat, taille, module) : [];
        // Version 1, sans petit repère : on essaie les quatrièmes coins voisins de celui d'une vue de face.
        if (version === 1) for (const d of ECARTS) for (const e of ECARTS) coins.push(plat(place + d, place + e));
        const essais = [...coins.map((coin) => projection([...trois, [place, place]], [...vus, coin])), plat].filter(Boolean);
        for (const vers of essais) {
          const texte = dechiffrer((x, y) => {
            const [px, py] = vers(x + 0.5, y + 0.5);
            const ix = Math.floor(px), iy = Math.floor(py);
            return ix < 0 || iy < 0 || ix >= l || iy >= h ? 0 : noir[iy * l + ix];
          }, taille);
          if (texte) return texte;
        }
      }
    }
    return null;
  }

  let toile = null;
  /** Lit une vidéo, une photo ou un canevas. `cote` : plus grand côté de l'image examinée. */
  function lireImage(source, cote = 720) {
    const L = source.videoWidth || source.naturalWidth || source.width, H = source.videoHeight || source.naturalHeight || source.height;
    if (!L || !H) return null;
    const k = Math.min(1, cote / Math.max(L, H)), l = Math.round(L * k), h = Math.round(H * k);
    toile ||= document.createElement("canvas");
    if (toile.width !== l || toile.height !== h) { toile.width = l; toile.height = h; }
    const g = toile.getContext("2d", { willReadFrequently: true });
    g.drawImage(source, 0, 0, l, h);
    const { data } = g.getImageData(0, 0, l, h), gris = new Uint8Array(l * h);
    for (let i = 0; i < gris.length; i += 1) gris[i] = (data[i * 4] * 77 + data[i * 4 + 1] * 150 + data[i * 4 + 2] * 29) >> 8;
    return lire(gris, l, h);
  }

  globalThis.CryoLecteurQR = Object.freeze({ lire, lireImage });
})();
