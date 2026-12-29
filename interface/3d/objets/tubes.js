/* Tubes : cryotubes, microtubes, Falcon couchés et debout, paillettes, lames. */
import * as THREE from "../../lib/three.module.min.js";
import { RoundedBoxGeometry } from "../../lib/RoundedBoxGeometry.js";
import { couperLignes, etiquette, matiere, piece, teintesTheme, toile } from "../outils.js";

export function construireTube(t, c, gros, formes = new Map()) {
  const g = new THREE.Group();
  const r = (gros ? 0.62 : 0.34) * c / (gros ? 1.8 : 1);
  const h = gros ? 3.4 : 2.3;
  const typeNormalise = String(t.type_tube || "").normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").toLowerCase();
  if (typeNormalise.includes("lame") || typeNormalise.includes("slide")) {
    const verre = new THREE.Mesh(new THREE.BoxGeometry(c * 0.86, 0.045, c * 0.58),
      new THREE.MeshPhysicalMaterial({ color: "#dcecf2", roughness: 0.18, metalness: 0.02,
        transparent: true, opacity: 0.78, clearcoat: 0.8 }));
    verre.position.y = 0.11;
    verre.castShadow = true;
    const etiquetteLame = new THREE.Mesh(new THREE.PlaneGeometry(c * 0.62, c * 0.2),
      new THREE.MeshBasicMaterial({ map: etiquette([t.nom || ""], {
        fond: "#ffffff", largeur: 256, hauteur: 64, taille: 30 }), transparent: true, side: THREE.DoubleSide }));
    etiquetteLame.rotation.x = -Math.PI / 2;
    etiquetteLame.position.set(0, 0.135, 0);
    g.add(verre, etiquetteLame);
    return g;
  }
  const sorti = t.statut === "sorti";
  // Chaque type de tube a sa silhouette : un 2 mL à vis ne ressemble pas à un 0,5 mL à bouchon
  // à pression. Les formes sont partagées entre les tubes du même type d'une boîte.
  const m = modeleTube(typeNormalise);
  const couleur = t.couleur_vue || etat.bouchons?.[t.bouchon] || (m.cle === "sang" && couleurAdditif(typeNormalise)) || teintesTheme().tube;
  const rr = r * m.largeur, hh = h * m.hauteur;
  if (!formes.has(m.cle)) formes.set(m.cle, formesTube(m, rr, hh));
  const f = formes.get(m.cle);
  const corps = new THREE.Mesh(f.corps,
    matiere(m.paille ? "#eef6f8" : m.cristal ? "#e8f3f7" : "#d9edf5",{roughness:m.cristal?0.1:0.23, transparent:true, depthWrite:false, side:THREE.DoubleSide, opacity:sorti?0.12:m.paille?0.8:0.55}));
  corps.position.y = 0.02;
  corps.castShadow = !sorti;
  if (f.filet) { const filet = new THREE.Mesh(f.filet, corps.material); filet.position.y = 0.02; g.add(filet); }
  // Le couvercle à pression est en polypropylène teinté translucide, comme un vrai Safe-Lock.
  const matBouchon = m.bouchon === "pression"
    ? new THREE.MeshPhysicalMaterial({ color: couleur, roughness: 0.26, clearcoat: 0.7, clearcoatRoughness: 0.2,
      transparent: true, opacity: sorti ? 0.25 : 0.86 })
    : new THREE.MeshStandardMaterial({ color: couleur, roughness: m.bouchon === "vis" ? 0.45 : 0.32,
      transparent: sorti, opacity: sorti ? 0.25 : 1 });
  const bouchon = new THREE.Mesh(f.cap, matBouchon);
  bouchon.position.y = hh;
  // Ergot Safe-Lock moulé sur le tube, qui passe dans le trou de la languette.
  for (const geo of f.tube || []) { const o = new THREE.Mesh(geo, corps.material); o.position.y = hh; g.add(o); }
  bouchon.castShadow = !sorti;
  // Charnière et languette du bouchon à pression, de la couleur du bouchon.
  for (const geo of f.pieces || []) {
    const morceau = new THREE.Mesh(geo, matBouchon);
    morceau.castShadow = !sorti; bouchon.add(morceau);
  }
  if (!sorti && !m.paille) {
    // Fiche du tube, couché le bouchon à gauche : une grande étiquette blanche, écrite à l'endroit.
    const map = t.profil ? toile(`tube-profil|${t.nom || ""}`, 128, 160, (ctx) => {
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, 128, 160);
      ctx.translate(64, 80); ctx.rotate(Math.PI / 2);
      ctx.fillStyle = "#0c1a45"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      const police = (taille) => { ctx.font = `800 ${taille}px ui-rounded, "SF Pro Rounded", system-ui, sans-serif`; };
      const tient = (lignes, taille) => { police(taille); return lignes.every((l) => ctx.measureText(l).width <= 146); };
      // Sur une ligne, ou coupé en deux au plus près du milieu, selon ce qui s'écrit le plus gros.
      const nom = String(t.nom || ""), coupes = [...nom.matchAll(/[\s_\-/·]+/g)].map((m) => m.index + m[0].length).filter((i) => i < nom.length);
      const milieu = coupes.sort((a, b) => Math.abs(a - nom.length / 2) - Math.abs(b - nom.length / 2))[0] ?? Math.ceil(nom.length / 2);
      const deux = [nom.slice(0, milieu).trim(), nom.slice(milieu).trim()].filter(Boolean);
      let un = 44, duo = 34;
      while (un > 12 && !tient([nom], un)) un--;
      while (duo > 10 && !tient(deux, duo)) duo--;
      const lignes = un >= duo ? [nom] : deux, taille = Math.max(un, duo);
      police(taille);
      lignes.forEach((l, i) => ctx.fillText(l, 0, (i - (lignes.length - 1) / 2) * taille * 1.05 + 1, 150));
    }) : toile("tube|"+(t.nom || ""),128,160,ctx=>{
      ctx.fillStyle="#f5f8f6"; ctx.fillRect(0,0,128,160);
      ctx.fillStyle="#304453";
      for (let i=0;i<13;i++) ctx.fillRect(0,8+i*12,i%3?9:19,1.5);
      ctx.translate(73,80); ctx.rotate(-Math.PI/2);
      ctx.textAlign="center"; ctx.font="bold 25px system-ui";
      ctx.fillText(t.nom || "",0,6,144);
      ctx.fillRect(-68,21,136,1);
    });
    const bande = new THREE.Mesh(f.bande,new THREE.MeshStandardMaterial({map,roughness:0.74}));
    bande.position.y=hh*m.bandeY;
    g.add(bande);
  }
  g.userData.bouchon = bouchon;
  // Le texte de l'étiquette ronde s'il y en a une, sinon la place du tube.
  const dessusTube = String(t.champs?.personnel_dessus || "").trim();
  const dessus = new THREE.Mesh(f.pastille,
    new THREE.MeshStandardMaterial({ map: etiquette([dessusTube || t.position || ""], { fond: "#f6f7f2", encre: "#111827", largeur: 96, hauteur: 96, taille: dessusTube ? Math.max(15, Math.min(39, 150 / dessusTube.length)) : 39 }),roughness:0.64,transparent:sorti,opacity:sorti?0.35:1 }));
  dessus.rotation.x = -Math.PI / 2;
  dessus.position.y = hh + f.hauteurCap + 0.002;
  g.add(corps, bouchon, dessus);
  g.userData.dessus = dessus;
  if (f.pieces) g.userData.charniere = new THREE.Vector3(f.charniere ?? rr * 1.1, hh + 0.01, 0);
  g.userData.hauteur = hh;
  g.userData.descente = f.descente || 0;
  return g;
}

/** Couleur conventionnelle du bouchon d'un tube de prélèvement selon l'additif. */
function couleurAdditif(t) {
  const regles = [[/edta|violet|lavande/, "#8f5fc0"], [/hepar/, "#2f9e5b"], [/citrat/, "#62b6e6"],
    [/fluor|oxalat/, "#8d949b"], [/gel|sst/, "#e2b53a"], [/sec|serum|activateur/, "#d33b3b"]];
  return regles.find(([re]) => re.test(t))?.[1];
}

/** Enveloppe convexe de points 2D (chaîne monotone), dans le sens trigonométrique. */
function enveloppe(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const x = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const bas = [], haut = [];
  for (const q of p) { while (bas.length > 1 && x(bas[bas.length - 2], bas[bas.length - 1], q) <= 0) bas.pop(); bas.push(q); }
  for (const q of p.reverse()) { while (haut.length > 1 && x(haut[haut.length - 2], haut[haut.length - 1], q) <= 0) haut.pop(); haut.push(q); }
  return bas.slice(0, -1).concat(haut.slice(0, -1));
}
const cercle = (cx, cy, r, n) => Array.from({ length: n }, (_, i) => [cx + r * Math.cos(i / n * Math.PI * 2), cy + r * Math.sin(i / n * Math.PI * 2)]);

/**
 * Silhouette selon le type de tube (texte libre du classeur, déjà normalisé sans accents).
 * largeur et hauteur sont relatives au cryotube 2 mL ; fond : « jupe » (fond conique court,
 * tient debout) ou « pointe » (cône long des microtubes) ; bouchon : « vis » ou « pression ».
 */
export function modeleTube(type) {
  const t = type.replace(",", ".");
  const pression = /pression|snap|clic|safe.?lock/.test(t), cryo = /cryo/.test(t);
  if (/paillette|straw/.test(t)) return { cle: "paille", largeur: 0.3, hauteur: 1.3, fond: "plat", bouchon: "bouchon", bandeY: 0.6, paille: true };
  if (/0\.2\s*m?l|pcr/.test(t)) return { cle: "pcr", largeur: 0.55, hauteur: 0.42, fond: "pointe", bouchon: "pression", bandeY: 0.7, cone: 0.5 };
  // Microtube 0,5 mL : Ø 7,8 mm, 30 mm, longue pointe conique.
  if (/0\.5\s*m?l/.test(t)) return { cle: "0.5", largeur: 0.6, hauteur: 0.66, fond: "pointe", bouchon: "pression", bandeY: 0.72, cone: 0.52 };
  // Tube de prélèvement sanguin (type Vacutainer) : Ø 13 mm, 75 mm, fond rond, bouchon Hemogard strié.
  if (/prelevement|vacutainer|sang|edta|hepar|citrat|sst|fluorure/.test(t))
    return { cle: "sang", largeur: 1.0, hauteur: 1.7, fond: "rond", col: "simple", bouchon: "hemogard", bandeY: 0.5 };
  // Tube FACS / à hémolyse : Ø 12 mm, 75 mm, polystyrène, fond rond, bouchon à collerette enfoncé.
  if (/facs|cytometr|hemolyse|12\s*x\s*75/.test(t))
    return { cle: "facs", largeur: 0.92, hauteur: 1.7, fond: "rond", col: "simple", bouchon: "bouton", bandeY: 0.52, cristal: true };
  // Cryotube 4 / 4,5 / 5 mL : Ø 12,5 mm, 91 mm, pied en étoile, bouchon à vis.
  if (cryo && /(^|[^0-9.])(4(\.5)?|5)\s*m?l/.test(t))
    return { cle: "cryo45", largeur: 0.96, hauteur: 1.95, fond: "jupe", bouchon: "vis", bandeY: 0.52 };
  if (/15\s*m?l|falcon/.test(t)) return { cle: "15", largeur: 1.0, hauteur: 1.35, fond: "pointe", bouchon: "vis", bandeY: 0.6 };
  // Tube 5 mL type Eppendorf : Ø 17 mm, ~57 mm, cône court ; à vis par défaut (bouchon Ø 19 mm).
  if (/(^|[^0-9.])5\s*m?l/.test(t) && !cryo) return pression
    ? { cle: "5p", largeur: 1.31, hauteur: 1.25, fond: "cone5", bouchon: "pression", bandeY: 0.62 }
    : { cle: "5v", largeur: 1.31, hauteur: 1.28, fond: "cone5", bouchon: "vis", bandeY: 0.58, filet: true, capH: 1.2 };
  // Microtube à vis (type Sarstedt) : col fileté, bouchon strié ; 1,5 mL conique, 2 mL debout sur jupe.
  if (!cryo && /vis|screw/.test(t) && /micro|eppendorf|1\.5\s*m?l|2\s*m?l/.test(t)) return /2\s*m?l/.test(t)
    ? { cle: "microvis2", largeur: 0.83, hauteur: 0.9, fond: "jupe", bouchon: "vis", bandeY: 0.6, filet: true, capH: 0.95 }
    : { cle: "microvis", largeur: 0.83, hauteur: 0.86, fond: "pointe", bouchon: "vis", bandeY: 0.68, cone: 0.42, filet: true, capH: 0.95 };
  // Microtube 2 mL : Ø 10,8 mm, 40 mm, fond rond.
  if (!cryo && /2\s*m?l/.test(t) && (/micro|eppendorf/.test(t) || pression))
    return { cle: "micro2", largeur: 0.83, hauteur: 0.89, fond: "rond", bouchon: "pression", bandeY: 0.66 };
  // Microtube 1,5 mL : Ø 10,8 mm, 39 mm, pointe conique sur 40 % de la hauteur.
  if (!cryo && (/micro|eppendorf|1\.5\s*m?l/.test(t) || pression))
    return { cle: "micro", largeur: 0.83, hauteur: 0.86, fond: "pointe", bouchon: "pression", bandeY: 0.7, cone: 0.42 };
  if (/5\s*m?l/.test(t)) return { cle: "5", largeur: 1.0, hauteur: 1.22, fond: "jupe", bouchon: "vis", bandeY: 0.58 };
  if (/1\.2\s*m?l|1\s*m?l/.test(t)) return { cle: "1", largeur: 1.0, hauteur: 0.8, fond: "jupe", bouchon: "vis", bandeY: 0.6 };
  return { cle: "2", largeur: 1.0, hauteur: 1.0, fond: "jupe", bouchon: "vis", bandeY: 0.61 };
}

export function formesTube(m, r, h) {
  // Corps tourné : fond conique (court sur pied, ou longue pointe), paroi droite, collerette.
  // Col : fileté (bouchon à vis), lèvre (bouchon à pression) ou simple rebord (tubes à essai).
  const col = m.filet
    ? [[r * 0.93, h * 0.905], [r * 0.93, h * 0.92], [r * 0.86, h * 0.925], [r * 0.86, h], [r * 0.76, h], [r * 0.74, h * 0.94]]
    : m.col === "simple"
      ? [[r * 0.9, h * 0.985], [r * 0.95, h * 0.99], [r * 0.95, h], [r * 0.84, h], [r * 0.83, h * 0.96]]
      : [[r * 0.92, h * 0.935], [r * 1.02, h * 0.95], [r * 1.04, h * 0.985], [r * 1.0, h], [r * 0.87, h], [r * 0.85, h * 0.94]];
  let corps;
  if (m.fond === "pointe") {
    // Pointe conique arrondie, paroi presque droite, puis la lèvre où se clipse le bouchon.
    const c = m.cone || 0.42;
    corps = [[0, 0], [r * 0.12, h * 0.004], [r * 0.24, h * 0.025], [r * 0.78, h * c], [r * 0.86, h * (c + 0.05)],
      [r * 0.9, h * 0.9], ...col];
  } else if (m.fond === "rond") {
    corps = [[0, 0]];
    for (let i = 1; i <= 8; i++) { const a = (i / 8) * Math.PI / 2; corps.push([r * 0.88 * Math.sin(a), r * 0.88 * (1 - Math.cos(a))]); }
    corps.push([r * 0.9, h * 0.9], ...col);
  } else if (m.fond === "cone5") {
    // 5 mL : cône court à 60°, petite pointe plate, épaulement, col fileté (vis) ou lèvre (pression).
    corps = [[0, 0], [r * 0.16, 0], [r * 0.24, h * 0.012], [r * 0.84, h * 0.21], [r * 0.9, h * 0.25], [r * 0.9, h * 0.9]];
    corps.push(...col);
  } else if (m.fond === "plat") corps = [[0, 0], [r * 0.9, 0], [r * 0.9, h], [0, h]];
  else {
    // Fond court sur jupe : sa hauteur ne grandit pas avec le tube (cryotube 4,5 mL).
    const hb = Math.min(h, 2.3);
    corps = [[0, 0], [r * 0.35, 0.02], [r * 0.82, hb * 0.16], [r * 0.9, hb * 0.3]];
    corps.push(...(m.filet ? [[r * 0.9, h * 0.9], ...col] : [[r * 0.9, h * 0.94], [r * 1.0, h * 0.96], [r * 1.0, h], [0, h]]));
  }
  const f = { corps: new THREE.LatheGeometry(corps.map(([x, y]) => new THREE.Vector2(x, y)), 40) };
  if (m.bouchon === "vis") {
    const points = [[0,0],[1.04,0],[1.11,0.024],[1.11,0.065],[1.05,0.077],
      [1.05,0.09],[1.05,0.374],[1.065,0.386],[1.065,0.414],[1,0.44],
      [0.83,0.44],[0.77,0.416],[0,0.416]];
    const ky = m.capH || Math.min(1, m.hauteur + 0.1);
    const cap = new THREE.LatheGeometry(points.map(([x,y])=>new THREE.Vector2(x*r,y*ky)),64);
    const pos = cap.attributes.position;
    // Stries de préhension du bouchon à vis.
    for (let i=1;i<64;i+=2) for (const j of [5,6]) {
      const k = i*points.length+j;
      pos.setXYZ(k,pos.getX(k)*1.064,pos.getY(k),pos.getZ(k)*1.064);
    }
    cap.computeVertexNormals();
    // Sur un col fileté, le bouchon descend jusqu'à l'épaulement et cache le filet.
    f.descente = m.filet ? h * 0.075 : 0;
    cap.translate(0, -f.descente, 0);
    f.cap = cap;
    f.hauteurCap = 0.416 * ky - f.descente;
  } else if (m.bouchon === "pression") {
    // Couvercle Safe-Lock vu de dessus : plaque en œil, large côté charnière (+x) et effilée côté
    // languette (−x) ; fente rectangulaire de verrouillage bordée d'un rebord, deux picots de part et
    // d'autre, anneau en relief autour de la zone d'écriture, charnière à deux barillets et deux bras.
    const e = Math.max(0.08, r * 0.5), ep = e * 0.34, bt = ep * 0.25, dessusCap = ep + 2 * bt;
    const xf = -r * 1.24, lf = r * 0.42, hf = r * 0.72;
    const rect = (cx, l, h, rc, chemin) => {
      const x0 = cx - l / 2, z0 = -h / 2;
      chemin.moveTo(x0 + rc, z0); chemin.lineTo(x0 + l - rc, z0); chemin.quadraticCurveTo(x0 + l, z0, x0 + l, z0 + rc);
      chemin.lineTo(x0 + l, z0 + h - rc); chemin.quadraticCurveTo(x0 + l, z0 + h, x0 + l - rc, z0 + h);
      chemin.lineTo(x0 + rc, z0 + h); chemin.quadraticCurveTo(x0, z0 + h, x0, z0 + h - rc);
      chemin.lineTo(x0, z0 + rc); chemin.quadraticCurveTo(x0, z0, x0 + rc, z0);
      return chemin;
    };
    const plaqueEn = (forme, epaisseur, biseau) => {
      const g = new THREE.ExtrudeGeometry(forme, { depth: epaisseur, bevelEnabled: biseau > 0, bevelThickness: biseau,
        bevelSize: biseau, bevelSegments: 2, curveSegments: 24 });
      g.rotateX(-Math.PI / 2); return g;
    };
    const forme = new THREE.Shape(enveloppe([...cercle(r * 0.3, 0, r * 1.08, 64), ...cercle(-r * 1.22, 0, r * 0.5, 32)])
      .map(([x, y]) => new THREE.Vector2(x, y)));
    forme.holes.push(rect(xf, lf, hf, r * 0.12, new THREE.Path()));
    const plaque = plaqueEn(forme, ep, bt); plaque.translate(0, bt, 0); plaque.computeVertexNormals();
    f.cap = plaque;
    // Rebord en relief autour de la fente.
    const cadre = rect(xf, lf + r * 0.16, hf + r * 0.16, r * 0.18, new THREE.Shape());
    cadre.holes.push(rect(xf, lf, hf, r * 0.12, new THREE.Path()));
    const rebord = plaqueEn(cadre, bt * 1.4, 0); rebord.translate(0, dessusCap - bt * 0.2, 0);
    // Deux picots de part et d'autre de la fente.
    const picots = [-1, 1].map((cote) => {
      const p = new THREE.SphereGeometry(r * 0.1, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2);
      p.scale(1, 0.55, 1); p.translate(-r * 0.98, dessusCap - bt * 0.2, cote * r * 0.58); return p;
    });
    // Anneau en relief autour de la zone d'écriture, légèrement en creux au centre.
    const anneauHaut = new THREE.LatheGeometry([[0.6, -0.002], [0.62, 1.3], [0.67, 1.6], [0.78, 1.6], [0.84, 1.1], [0.87, -0.002]]
      .map(([x, y]) => new THREE.Vector2(x * r, dessusCap + y * bt)), 56);
    // Anneau d'étanchéité qui entre dans le tube.
    const joint = new THREE.LatheGeometry([[0.86, 0.01], [0.86, -e * 0.12], [0.84, -e * 0.5], [0.8, -e * 0.55],
      [0.77, -e * 0.5], [0.77, 0.01]].map(([x, y]) => new THREE.Vector2(x * r, y)), 40);
    // Charnière : bloc à deux barillets au bord du tube, deux bras posés sur le couvercle.
    const bloc = new RoundedBoxGeometry(r * 0.36, e * 0.5, r * 0.74, 2, r * 0.05);
    bloc.translate(r * 1.5, dessusCap * 0.5 - e * 0.08, 0);
    const barillets = [r * 1.41, r * 1.6].map((x) => {
      const c = new THREE.CylinderGeometry(e * 0.2, e * 0.2, r * 0.76, 14);
      c.rotateX(Math.PI / 2); c.translate(x, dessusCap * 0.5, 0); return c;
    });
    const bras = [-1, 1].map((cote) => {
      const b = new RoundedBoxGeometry(r * 0.56, bt * 1.6, r * 0.12, 1, bt * 0.5);
      b.translate(r * 1.18, dessusCap + bt * 0.4, cote * r * 0.31); return b;
    });
    f.pieces = [rebord, ...picots, anneauHaut, joint, bloc, ...barillets, ...bras];
    f.charniere = r * 1.5;
    // Côté charnière, le tube porte un talon moulé sous la lèvre qui rejoint la charnière du couvercle.
    const yBloc = dessusCap * 0.5 - e * 0.33;
    const talon = new RoundedBoxGeometry(r * 0.72, e * 0.62, r * 0.6, 2, r * 0.05);
    talon.translate(r * 1.28, yBloc - e * 0.27, 0);
    const pattes = [-1, 1].map((cote) => {
      const b = new RoundedBoxGeometry(r * 0.3, e * 0.45, r * 0.12, 1, r * 0.03);
      b.translate(r * 1.5, yBloc + e * 0.02, cote * r * 0.31); return b;
    });
    f.tube = [talon, ...pattes];
    f.hauteurCap = dessusCap;
  } else if (m.bouchon === "bouton") {
    // Bouchon de tube FACS / à hémolyse : bouchon enfoncé dans le tube, collerette, bouton de préhension.
    const points = [[0, -0.95], [0.8, -0.95], [0.84, -0.88], [0.84, -0.05], [0.88, 0], [1.05, 0], [1.1, 0.06], [1.1, 0.26],
      [1.04, 0.32], [0.72, 0.32], [0.66, 0.42], [0.62, 0.62], [0.56, 0.68], [0, 0.68]];
    f.cap = new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x * r, y * r)), 48);
    f.hauteurCap = 0.68 * r;
  } else if (m.bouchon === "hemogard") {
    // Bouchon de tube de prélèvement : capuchon strié qui coiffe le haut du tube, centre en creux.
    const points = [[0, 0.02], [0.93, 0.02], [0.93, -1.0], [1.16, -1.0], [1.21, -0.94], [1.21, 0.82], [1.18, 0.98],
      [1.08, 1.06], [0.56, 1.06], [0.5, 0.98], [0.42, 0.9], [0, 0.9]];
    const cap = new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x * r, y * r)), 60);
    const pos = cap.attributes.position;
    for (let i = 1; i < 60; i += 2) for (const j of [4, 5]) {
      const k = i * points.length + j;
      pos.setXYZ(k, pos.getX(k) * 1.045, pos.getY(k), pos.getZ(k) * 1.045);
    }
    cap.computeVertexNormals();
    f.cap = cap;
    f.hauteurCap = 1.06 * r;
  } else {
    // Paillette : simple bouchon coloré.
    f.cap = new THREE.CylinderGeometry(r * 0.92, r * 0.92, 0.18, 16);
    f.cap.translate(0, 0.09, 0);
    f.hauteurCap = 0.18;
  }
  if (m.filet) {
    // Filet extérieur du col : hélice de deux tours et quart.
    const pts = [];
    for (let i = 0; i <= 90; i++) {
      const u = i / 90, a = u * Math.PI * 2 * 2.25;
      pts.push(new THREE.Vector3(Math.cos(a) * r * 0.865, h * (0.935 + 0.05 * u), Math.sin(a) * r * 0.865));
    }
    f.filet = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 160, r * 0.035, 6);
  }
  f.pastille = new THREE.CircleGeometry(r * ({ vis: 0.75, pression: 0.6, bouton: 0.54, hemogard: 0.5 }[m.bouchon] ?? 0.82), 32);
  f.bande = new THREE.CylinderGeometry(r*0.907,r*0.907,h*(m.fond === "pointe" ? 0.36 : m.fond === "cone5" ? 0.5 : 0.45),20,1,true,-1.23,2.46);
  return f;
}

/** Tube Falcon couché (axe le long de x), pointe à gauche, bouchon à droite, nom sur la tranche. */
export const echelleMicro = (n, petit) => Math.min(1, 3 / Math.ceil(n / (petit ? 3 : 7)));
export function placeMicro(i, petit, total = 1) {
  const parNiveau = petit ? 3 : 7;
  const rang = i % parNiveau, niveau = Math.floor(i / parNiveau);
  const angle = rang * Math.PI * 2 / (petit ? 3 : 6) + niveau * 0.35;
  const r = petit ? 0.145 : rang === 6 ? 0 : 0.26;
  return new THREE.Vector3(r * Math.cos(angle), 0.45 + niveau * 0.84 * echelleMicro(total, petit), r * Math.sin(angle));
}

export function construireFalcon(t, forcePetit) {
  const g = new THREE.Group();
  const petit = forcePetit ?? /15\s*m[lL]/i.test(t.type_tube || "");
  const r = petit ? 0.29 : 0.43, axe = petit?0.35:0.51, debut = -1.66;
  const sorti = t.statut === "sorti";
  const couleur = new THREE.Color(t.couleur_vue || etat.bouchons?.[t.bouchon] || teintesTheme().tube);
  const voile = (o) => (sorti ? Math.min(o, 0.25) : o);
  // Le long de l'axe (x local), depuis la pointe : cône, paroi droite, collerette, filetage caché par le bouchon.
  const CONE = 0.68, COLLERETTE = 2.92, FIN = 3.21;
  const tourner = (points, segments = 48) => {
    const forme = new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x, y)), segments);
    forme.rotateZ(-Math.PI / 2);
    return forme;
  };

  // Paroi en polypropylène transparent, légèrement bleutée et brillante.
  // Cône tronqué uniquement à son extrémité. Le petit méplat et le raccord
  // arrondi sont reproduits aussi sur le contenu visible par transparence.
  const bout = r*0.218;
  const corps = new THREE.Mesh(tourner([[0,0],[bout,0],[bout+0.009,0.003],[bout+0.016,0.013],
    [r*0.982,CONE-0.032],[r*0.997,CONE-0.013],[r,CONE],[r,COLLERETTE],
    [r * 1.05, COLLERETTE + 0.02], [r * 1.05, COLLERETTE + 0.08], [r * 0.95, COLLERETTE + 0.1], [r * 0.95, FIN], [0, FIN]]),
  new THREE.MeshPhysicalMaterial({ color: "#cde1ea", roughness: 0.21, clearcoat: 0.85, clearcoatRoughness: 0.095,
    transparent: true, opacity: voile(0.4), depthWrite: false, side: THREE.DoubleSide }));
  corps.position.set(debut, axe, 0);
  corps.renderOrder = 2;

  // Contenu congelé, opaque et givré, aux deux tiers du tube.
  const plein = 2.15;
  const contenu = new THREE.Mesh(tourner([[0,0.035],[bout-0.009,0.035],[bout,0.043],
    [r-0.04,CONE-0.01],[r-0.035,CONE+0.015],[r-0.035,plein],
    [r-0.04,plein+0.022],[r-0.064,plein],[0,plein-0.014]],36),
    new THREE.MeshStandardMaterial({ color: "#f2dbaf", roughness: 0.83, transparent: sorti, opacity: voile(1) }));
  contenu.position.copy(corps.position);
  contenu.castShadow = !sorti;
  const micros = window.CryoTableauBoite?.microtubes(t) || [];
  contenu.visible = !micros.length;
  if (micros.length) {      // même en mode économie : un Falcon plein ne doit jamais paraître vide
    // Même échelle dans la boîte et à l’ouverture. Le Falcon mesure 3,32 unités.
    const n = micros.length, rayon = 0.108, longueur = 0.76;
    const corpsMicro = new THREE.InstancedMesh(new THREE.CylinderGeometry(rayon, rayon * 0.55, longueur, 10),
      new THREE.MeshStandardMaterial({ color: "#e5f2f6" }), n);
    const caps = new THREE.InstancedMesh(new THREE.CylinderGeometry(rayon * 1.13, rayon * 1.13, rayon, 12),
      new THREE.MeshStandardMaterial(), n);
    micros.forEach((m, i) => {
      const pos = placeMicro(i, petit, n);
      const mat = new THREE.Matrix4().makeRotationZ(-Math.PI / 2);
      const k = echelleMicro(n, petit);
      mat.scale(new THREE.Vector3(1,k,1));
      mat.setPosition(debut + pos.y + k * longueur / 2, axe - pos.x, pos.z);
      corpsMicro.setMatrixAt(i, mat);
      mat.elements[12] += k * longueur / 2;
      caps.setMatrixAt(i, mat);
      caps.setColorAt(i, new THREE.Color(etat.bouchons?.[m.bouchon] || "#f28c28"));
    });
    g.add(corpsMicro, caps);
  }

  // Bouchon à vis : jupe, cylindre à nervures, dessus légèrement en creux.
  const xBouchon = debut + COLLERETTE + 0.06;
  const longueurBouchon = 0.34, rb = r * 1.09;
  const matBouchon = new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.45, transparent: sorti, opacity: voile(1) });
  const cylindre = (rayon, longueur, mat, x) => {
    const forme = new THREE.CylinderGeometry(rayon, rayon, longueur, 48);
    forme.rotateZ(-Math.PI / 2);
    const m = new THREE.Mesh(forme, mat);
    m.position.set(x, axe, 0);
    return m;
  };
  const bouchon = new THREE.Mesh(tourner([[0,0],[rb*0.96,0],[rb,0.015],[rb,longueurBouchon-0.02],
    [rb-0.006,longueurBouchon-0.007],[rb-0.023,longueurBouchon],[rb*0.9,longueurBouchon],
    [rb*0.86,longueurBouchon-0.012],[0,longueurBouchon-0.012]]),matBouchon);
  bouchon.position.set(xBouchon,axe,0);
  bouchon.castShadow = !sorti;
  const plastique={roughness:0.34,transparent:sorti,opacity:voile(1)};
  const jupe = cylindre(rb*1.03,0.044,matiere(`#${couleur.clone().multiplyScalar(0.8).getHexString()}`,plastique),xBouchon+0.022);
  const dessus = cylindre(rb*0.834,0.009,matiere(`#${couleur.clone().lerp(new THREE.Color("#ffffff"),0.065).getHexString()}`,plastique),
    xBouchon+longueurBouchon-0.011);
  const nombre = 52;
  const nervures = new THREE.InstancedMesh(new THREE.BoxGeometry(longueurBouchon-0.087,0.029,0.021),
    matiere(`#${couleur.clone().multiplyScalar(0.72).getHexString()}`,plastique), nombre);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(1, 1, 1);
  for (let i = 0; i < nombre; i++) {
    const a = (i / nombre) * Math.PI * 2;
    q.setFromAxisAngle(new THREE.Vector3(1, 0, 0), a);
    m4.compose(new THREE.Vector3(xBouchon+longueurBouchon/2+0.011,axe+Math.cos(a)*rb,Math.sin(a)*rb),q,s);
    nervures.setMatrixAt(i, m4);
  }
  for (const o of [jupe, dessus, nervures]) { o.raycast = () => {}; o.userData.inerte = true; }

  // Sur la tranche tournée vers l'observateur : la zone d'écriture dépolie avec le nom, et au-dessus les graduations.
  const phi = t.profil ? Math.PI / 2 : 0.72;
  const centre = Math.atan2(-Math.cos(phi), Math.sin(phi));
  const secteur = (largeurAngle, angle, debutAxe, longueur, texture) => {
    const forme = new THREE.CylinderGeometry(r * 1.01, r * 1.01, longueur, 32, 1, true, angle - largeurAngle / 2, largeurAngle);
    forme.rotateZ(-Math.PI / 2);
    const m = new THREE.Mesh(forme, new THREE.MeshBasicMaterial({ map: texture, toneMapped: false, transparent: true,
      opacity: voile(1), depthWrite: false }));
    m.position.set(debut + debutAxe + longueur / 2, axe, 0);
    m.renderOrder = 3;
    m.raycast = () => {};
    m.userData.inerte = true;
    return m;
  };
  const longueurZone = 1.7, ouverture = 1.25;
  const L = 520, H = Math.round(L * (r * ouverture) / longueurZone);
  const zone = toile(`falcon-zone|${!!t.profil}|${t.nom}|${t.congele || ""}|${petit}`, H, L, (c) => {
    c.translate(0, L); c.rotate(-Math.PI / 2);
    if (t.profil) { c.translate(L, H); c.rotate(Math.PI); }
    c.clearRect(0, 0, L, H);
    c.fillStyle = "rgba(255,255,255,0.96)";
    c.beginPath(); c.roundRect(4, 4, L - 8, H - 8, 18); c.fill();
    c.strokeStyle = "#cbd5e1"; c.lineWidth = 3; c.stroke();
    c.fillStyle="#144453";c.fillRect(22,17,9,H-34);
    c.fillStyle = "#142f41"; c.textAlign = "left"; c.textBaseline = "middle";
    let taille = 66;
    c.font = `800 ${taille}px system-ui, sans-serif`;
    while (taille > 22 && c.measureText(t.nom || "").width > L - 40) { taille -= 2; c.font = `800 ${taille}px system-ui, sans-serif`; }
    c.fillText(t.nom || "", 48, t.congele ? H * 0.36 : H * 0.5, L - 202);
    c.font="700 32px system-ui";c.fillStyle="#216779";c.fillText(petit?"15 mL":"50 mL",L-128,H*0.5,111);
    if (t.congele) {
      c.fillStyle = "#334155"; c.font = "600 26px system-ui, sans-serif";
      c.fillText(window.formaterDateLocale?.(t.congele) || t.congele, 48, H * 0.76, L - 192);
    }
  });
  const LG = 560, HG = 64;
  const echelle = toile("falcon-graduations"+petit, HG, LG, (c) => {
    c.translate(0, LG); c.rotate(-Math.PI / 2);
    c.clearRect(0, 0, LG, HG);
    c.strokeStyle = "#111827"; c.fillStyle = "#111827"; c.lineWidth = 2;
    c.font = "700 20px system-ui, sans-serif"; c.textAlign = "center"; c.textBaseline = "top";
    // 5 à 50 mL le long de la paroi droite, un trait tous les 2,5 mL.
    const n=petit?14:18;
    for (let k = 0; k <= n; k++) {
      const x = 18 + k * ((LG - 36) / n);
      const grand = k % 2 === 0;
      c.beginPath(); c.moveTo(x, 0); c.lineTo(x, grand ? 26 : 14); c.stroke();
      if (grand) c.fillText(String(petit?1+k:5+k*2.5),x,30);
    }
  });
  const etiquetteZone = secteur(ouverture, centre, 0.95, longueurZone, zone);
  const graduations = secteur(0.56, centre - ouverture / 2 - 0.305, CONE + 0.05, COLLERETTE - CONE - 0.15, echelle);

  g.add(contenu, corps, etiquetteZone, graduations, jupe, bouchon, nervures, dessus);
  g.userData.hauteur = 0.5;
  g.userData.bouchon = bouchon;
  // Toutes les pièces du bouchon (pour le dévisser d'un bloc) et le contenu congelé (pour le vider).
  g.userData.piecesBouchon = [bouchon, jupe, nervures, dessus];
  g.userData.contenu = contenu;
  // Pour le redresser : la pointe est en (debut, axe), l'axe du tube suit x.
  g.userData.debut = debut;
  g.userData.axe = axe;
  g.userData.longueur = COLLERETTE + 0.06 + longueurBouchon;
  return g;
}

/** Dimensions d'une boîte à Falcon debout, à l'échelle des tubes de construireFalcon. */
export const FALCON_DEBOUT = { longueur: 3.32, paroi: 1.9, capot: 1.6 };

/**
 * Tube Falcon debout dans sa case : le même modèle que le Falcon couché, redressé
 * pointe en bas, bouchon en haut, la zone d'écriture tournée vers l'avant de la boîte.
 */
export function construireFalconDebout(t, petit) {
  const couche = construireFalcon(t, petit);
  const { debut, axe, longueur } = couche.userData;
  // Rotation d'un quart de tour autour de z : x devient y. La pointe (debut, axe) arrive en (0, 0).
  couche.rotation.z = Math.PI / 2;
  couche.position.set(axe, -debut, 0);
  const g = new THREE.Group();
  const pivot = new THREE.Group();
  pivot.add(couche);
  // L'étiquette du tube couché regarde l'observateur au-dessus de la boîte : on la tourne vers l'avant.
  pivot.rotation.y = FALCON_DEBOUT.orientation ?? 0;
  g.add(pivot);
  g.userData.hauteur = longueur;
  g.userData.bouchon = couche.userData.bouchon;
  g.userData.piecesBouchon = couche.userData.piecesBouchon;
  g.userData.contenu = couche.userData.contenu;
  return g;
}

/** Lame de microscope debout dans sa fente : verre, partie dépolie devant avec le nom des deux côtés. */
export function construireLame(t, longueur) {
  const g = new THREE.Group();
  const haut = 0.95, sorti = t.statut === "sorti";
  const couleur = t.couleur_vue || etat.bouchons?.[t.bouchon] || "#ffffff";
  const verre = new THREE.Mesh(new RoundedBoxGeometry(0.035,haut,longueur,1,0.009),
    matiere("#b4dedf",{roughness:0.14,metalness:0.08,transparent:true,opacity:sorti?0.085:0.32,depthWrite:false}));
  verre.position.set(0, haut / 2 + 0.058, 0);
  const arete=matiere("#81babe",{metalness:0.27,roughness:0.18,transparent:sorti,opacity:sorti?0.12:1});
  const liseret=piece(g,arete,0.033,0.017,longueur,0,haut+0.053,0,0.006);
  liseret.userData.inerte=true;
  // Lamelle claire, sans inventer de motif histologique sur une lame réelle.
  const lamelle=piece(g,matiere("#eaffff",{transparent:true,opacity:sorti?0.06:0.38,depthWrite:false,roughness:0.11}),
    0.009,0.75,longueur*0.52,0.022,haut/2+0.059,-0.36,0);
  lamelle.userData.inerte=true;
  const depoli = 0.8;
  const bout = new THREE.Mesh(new THREE.BoxGeometry(0.04, haut, depoli),
    new THREE.MeshStandardMaterial({ color: couleur, roughness: 0.9, transparent: sorti, opacity: sorti ? 0.25 : 1 }));
  bout.position.set(0, haut / 2 + 0.058, longueur / 2 - depoli / 2);
  // Le nom occupe la moitié haute de la partie dépolie, celle qui dépasse du rebord de la boîte.
  const texture = toile(`lame|${t.nom}`, 280, 160, (c) => {
    c.fillStyle = "#ffffff"; c.fillRect(0, 0, 280, 160);
    c.fillStyle = "#000000"; c.textAlign = "center"; c.textBaseline = "middle";
    let taille = 52, lignes;
    do {
      c.font = `800 ${taille}px system-ui, sans-serif`;
      lignes = couperLignes(c, t.nom || "", 262, 2);
      taille -= 2;
    } while (taille > 20 && (lignes.some((l) => c.measureText(l).width > 266) || lignes.length * (taille + 6) > 150));
    lignes.forEach((l, i) => c.fillText(l, 140, 80 + (i - (lignes.length - 1) / 2) * (taille + 6), 268));
  });
  for (const cote of [-1, 1]) {
    const face = new THREE.Mesh(new THREE.PlaneGeometry(depoli * 0.94, haut * 0.44),
      new THREE.MeshBasicMaterial({ map: texture, toneMapped: false, transparent: sorti, opacity: sorti ? 0.3 : 1 }));
    face.rotation.y = cote * Math.PI / 2;
    face.position.set(cote * 0.021, haut * 0.74 + 0.03, longueur / 2 - depoli / 2);
    g.add(face);
  }
  verre.castShadow = false; bout.castShadow = !sorti;
  g.add(verre, bout);
  g.userData.hauteur = 0.6;
  g.userData.bouchon = bout;
  return g;
}
