"use strict";

/* QR Model 2, octets, correction L (versions 1 à 6) : étiquettes et liens, hors ligne. */
(() => {
  const CAPACITES = [0, 19, 34, 55, 80, 108, 136];
  const CORRECTION = [0, 7, 10, 15, 20, 26, 18];     // par bloc
  const BLOCS = [0, 1, 1, 1, 1, 1, 2];

  function gfMul(a, b) {
    let produit = 0;
    for (let i = 0; i < 8; i += 1) {
      if (b & 1) produit ^= a;
      b >>>= 1;
      a <<= 1;
      if (a & 0x100) a ^= 0x11d;
    }
    return produit;
  }

  function bits(valeur, longueur, sortie) {
    for (let i = longueur - 1; i >= 0; i -= 1) sortie.push((valeur >>> i) & 1);
  }

  function pariteReedSolomon(donnees, longueur) {
    let generateur = [1];
    let racine = 1;
    for (let i = 0; i < longueur; i += 1) {
      const suivant = Array(generateur.length + 1).fill(0);
      for (let j = 0; j < generateur.length; j += 1) {
        suivant[j] ^= generateur[j];
        suivant[j + 1] ^= gfMul(generateur[j], racine);
      }
      generateur = suivant;
      racine = gfMul(racine, 2);
    }
    const reste = Array(longueur).fill(0);
    for (const octet of donnees) {
      const facteur = octet ^ reste[0];
      reste.copyWithin(0, 1);
      reste[longueur - 1] = 0;
      for (let i = 0; i < longueur; i += 1) reste[i] ^= gfMul(generateur[i + 1], facteur);
    }
    return reste;
  }

  function creerMatrice(identifiant) {
    const texte = String(identifiant ?? "").trim();
    const octets = Array.from(new TextEncoder().encode(texte));
    if (!octets.length) throw new Error("Un code QR ne peut pas être vide.");
    let version = 1;
    while (version < CAPACITES.length && 12 + octets.length * 8 > CAPACITES[version] * 8) version += 1;
    if (version >= CAPACITES.length) throw new Error("Cet identifiant est trop long pour un code QR compact.");

    const flux = [];
    bits(0b0100, 4, flux); // mode octets
    bits(octets.length, 8, flux); // versions 1 à 9
    for (const octet of octets) bits(octet, 8, flux);
    const limite = CAPACITES[version] * 8;
    for (let i = 0; i < Math.min(4, limite - flux.length); i += 1) flux.push(0);
    while (flux.length % 8) flux.push(0);
    const donnees = [];
    for (let i = 0; i < flux.length; i += 8)
      donnees.push(flux.slice(i, i + 8).reduce((n, bit) => (n << 1) | bit, 0));
    for (let pad = 0; donnees.length < CAPACITES[version]; pad += 1)
      donnees.push(pad % 2 ? 0x11 : 0xec);
    // Version 6 : deux blocs de données, dont les octets alternent, puis ceux de leurs corrections.
    const long = donnees.length / BLOCS[version];
    const blocs = Array.from({ length: BLOCS[version] }, (_, i) => donnees.slice(i * long, (i + 1) * long));
    const alterner = (listes) => listes[0].flatMap((_, i) => listes.map((liste) => liste[i]));
    const codewords = [...alterner(blocs), ...alterner(blocs.map((bloc) => pariteReedSolomon(bloc, CORRECTION[version])))];
    const donneesBits = [];
    for (const mot of codewords) bits(mot, 8, donneesBits);

    const taille = version * 4 + 17;
    const matrice = Array.from({ length: taille }, () => Array(taille).fill(false));
    const fonction = Array.from({ length: taille }, () => Array(taille).fill(false));
    const fixer = (x, y, sombre) => {
      if (x >= 0 && y >= 0 && x < taille && y < taille) {
        matrice[y][x] = Boolean(sombre);
        fonction[y][x] = true;
      }
    };

    const repere = (gauche, haut) => {
      for (let dy = -1; dy <= 7; dy += 1) for (let dx = -1; dx <= 7; dx += 1) {
        const x = gauche + dx;
        const y = haut + dy;
        const dans = dx >= 0 && dx <= 6 && dy >= 0 && dy <= 6;
        const sombre = dans && (dx === 0 || dx === 6 || dy === 0 || dy === 6
          || (dx >= 2 && dx <= 4 && dy >= 2 && dy <= 4));
        fixer(x, y, sombre);
      }
    };
    repere(0, 0);
    repere(taille - 7, 0);
    repere(0, taille - 7);

    for (let i = 8; i < taille - 8; i += 1) {
      fixer(6, i, i % 2 === 0);
      fixer(i, 6, i % 2 === 0);
    }
    if (version > 1) {
      const centre = taille - 7;
      for (let dy = -2; dy <= 2; dy += 1) for (let dx = -2; dx <= 2; dx += 1)
        fixer(centre + dx, centre + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
    }

    const format = (masque) => {
      const valeur = (0b01 << 3) | masque; // niveau L
      let reste = valeur << 10;
      for (let i = 14; i >= 10; i -= 1) if ((reste >>> i) & 1) reste ^= 0x537 << (i - 10);
      const mot = ((valeur << 10) | reste) ^ 0x5412;
      const bit = (i) => ((mot >>> i) & 1) !== 0;
      for (let i = 0; i <= 5; i += 1) fixer(8, i, bit(i));
      fixer(8, 7, bit(6));
      fixer(8, 8, bit(7));
      fixer(7, 8, bit(8));
      for (let i = 9; i < 15; i += 1) fixer(14 - i, 8, bit(i));
      for (let i = 0; i < 8; i += 1) fixer(taille - 1 - i, 8, bit(i));
      for (let i = 8; i < 15; i += 1) fixer(8, taille - 15 + i, bit(i));
      fixer(8, taille - 8, true);
    };
    format(0); // réserve les modules de format avant le placement des données

    let numeroBit = 0;
    for (let droite = taille - 1; droite >= 1; droite -= 2) {
      if (droite === 6) droite = 5;
      const versLeHaut = ((droite + 1) & 2) === 0;
      for (let pas = 0; pas < taille; pas += 1) {
        const y = versLeHaut ? taille - 1 - pas : pas;
        for (let cote = 0; cote < 2; cote += 1) {
          const x = droite - cote;
          if (fonction[y][x]) continue;
          const bit = numeroBit < donneesBits.length ? donneesBits[numeroBit] : 0;
          numeroBit += 1;
          matrice[y][x] = Boolean(bit ^ (((x + y) % 2) === 0 ? 1 : 0)); // masque 0
        }
      }
    }
    format(0);
    return matrice;
  }

  function svg(identifiant, marge = 4) {
    const matrice = creerMatrice(identifiant);
    const namespace = "http://www.w3.org/2000/svg";
    const taille = matrice.length + marge * 2;
    const element = document.createElementNS(namespace, "svg");
    element.setAttribute("viewBox", `0 0 ${taille} ${taille}`);
    element.setAttribute("role", "img");
    element.setAttribute("aria-label", `Code QR pour ${String(identifiant)}`);
    element.setAttribute("shape-rendering", "crispEdges");
    element.classList.add("code-qr");
    const titre = document.createElementNS(namespace, "title");
    titre.textContent = `Code QR ${String(identifiant)}`;
    element.append(titre);
    const fond = document.createElementNS(namespace, "rect");
    fond.setAttribute("width", String(taille));
    fond.setAttribute("height", String(taille));
    fond.setAttribute("fill", "#fff");
    element.append(fond);
    let chemin = "";
    for (let y = 0; y < matrice.length; y += 1) for (let x = 0; x < matrice.length; x += 1) {
      if (matrice[y][x]) chemin += `M${x + marge} ${y + marge}h1v1h-1z`;
    }
    const modules = document.createElementNS(namespace, "path");
    modules.setAttribute("d", chemin);
    modules.setAttribute("fill", "#000");
    element.append(modules);
    return element;
  }

  const COURT = 8;                      // début de l'identifiant de l'inventaire : assez pour ne pas confondre deux laboratoires
  const PLACE = 134;                    // octets que contient le plus grand de ces codes
  const octets = (texte) => new TextEncoder().encode(texte).length;
  const propre = (texte) => String(texte ?? "").replaceAll("−", "-").replaceAll("›", ">").replace(/[|\s]+/g, " ").trim();

  /**
   * Texte du code d'une étiquette, sur une ligne : « PBMC-01 | Freezer -80-1-2-3-4:A1 | 2024-03-01 | CRYO2:3f2c9a70:tube:TU315 ».
   * N'importe quel lecteur montre donc ce qu'est le tube ; la fin est ce que cherche Cryothèque. Au-delà de `place`
   * octets, la date puis l'emplacement s'effacent, puis le nom est coupé. Même calcul : programme/etiquettes.py.
   */
  function encoder(inventaire, type, id, { nom = "", adresse = "", date = "" } = {}, place = PLACE) {
    if (!inventaire || String(inventaire).includes("__") || !["boite", "tube"].includes(type) || !id)
      throw new Error("Identité du code QR invalide.");
    const code = `CRYO2:${encodeURIComponent(String(inventaire).slice(0, COURT)).replaceAll(":", "%3A")}:${type}:${encodeURIComponent(id).replaceAll("%2F", "/")}`;
    const lisible = [nom, adresse, date].map(propre);
    const tout = () => [...lisible.filter(Boolean), code].join(" | ");
    for (const i of [2, 1]) if (octets(tout()) > place) lisible[i] = "";
    const lettres = [...lisible[0]];
    while (lettres.length && octets(tout()) > place) { lettres.pop(); lisible[0] = lettres.join("").trimEnd(); }
    return tout();
  }

  /** Inventaire, type et identifiant d'un code de Cryothèque, ancien ou nouveau ; null pour tout autre texte. */
  function decoder(valeur) {
    const texte = String(valeur || "").trim(), fin = /(?:^|\| )CRYO2:([^:\s|]+):([^:\s|]+):(\S+)$/.exec(texte);
    if (fin) {
      if (!["boite", "tube"].includes(fin[2])) throw new Error("Code QR invalide.");
      const court = decodeURIComponent(fin[1]), ici = globalThis.document?.querySelector('meta[name="inventaire"]')?.content || "";
      return { inventaire: ici.slice(0, COURT) === court ? ici : court, type: fin[2], id: decodeURIComponent(fin[3]) };
    }
    if (!texte.startsWith("CRYO1|")) return null;
    const morceaux = texte.split("|");
    if (morceaux.length !== 4 || !["boite", "tube"].includes(morceaux[2])) throw new Error("Code QR invalide.");
    const inventaire = decodeURIComponent(morceaux[1]);
    const id = decodeURIComponent(morceaux[3]);
    if (!inventaire || !id) throw new Error("Code QR invalide.");
    return { inventaire, type: morceaux[2], id };
  }

  window.CryoCodes = Object.freeze({ creerMatrice, svg, encoder, decoder, places: CAPACITES.map((n) => n - 2) });
})();
