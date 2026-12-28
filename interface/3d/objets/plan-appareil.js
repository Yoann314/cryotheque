/* Lecture du plan d'un appareil (données de /api/etat) : étages, racks, tiroirs et places
 * positionnés, et disposition des canisters d'une cuve d'azote. Sans dessin. */
import * as THREE from "../../lib/three.module.min.js";
import { BOITE, PAS_PLACE, PAS_TIROIR, PAS_TIROIR_FALCON, LARGEUR_RACK, ECART_RACK, PLATEAU, ECART_ETAGE, MARGE, UNITE_CM } from "../dimensions.js";
import { GABARITS_MEUBLES } from "./meuble-appareil.js";

/** Transforme les blocs du plan en étages, racks, tiroirs et places positionnés. */
export function decrireAppareil(a) {
  const fixe = a.genre === "tiroirs" || a.type.startsWith("Congélateur à tiroirs") || a.type.startsWith("Drawer");
  const paillasse = a.genre === "paillasse" || a.type.startsWith("Paillasse") || a.type.startsWith("Bench");
  const azote = a.genre === "azote";
  // Réfrigérateur (+4 °C) : clayettes espacées comme dans un vrai frigo, et reculées pour laisser la
  // place aux balconnets de la contre-porte.
  const temp = Number.parseFloat(String(a.temperature || "").replace("−", "-").replace(",", "."));
  // Forme 3D choisie (champ « allure ») ; vide : d'après le type et la température.
  const allure = paillasse ? (GABARITS_MEUBLES[a.allure] ? a.allure : "etagere") : a.allure || "";
  const coffre = !paillasse && allure === "coffre";
  const combine = !paillasse && allure === "combine";
  const frigo = !paillasse && !azote && (allure === "frigo" || (allure !== "congelateur" && Number.isFinite(temp) && temp > 0));
  const recul = frigo ? 0.8 : 0;
  const ouvert = (bloc) => bloc.lignes.length === 1 && !bloc.lignes[0].libelle;
  // Un tiroir intégré est plus large qu'une glissière de rack. Le plan
  // conserve l'adresse de chaque place dans l'ordre avant → arrière.
  const maxPlaces=fixe?Math.max(1,...a.blocs.flatMap(b=>b.lignes.flatMap(l=>l.groupes.map(g=>g.length)))):1;
  // Frigo à tiroirs : chaque tiroir est un bac où les boîtes s'empilent sur deux couches, rangées
  // de l'avant vers le fond ; le bac est donc plus profond que large, comme un vrai tiroir de frigo.
  const couches=fixe&&maxPlaces>=4?2:1;
  const parCouche=Math.ceil(maxPlaces/couches);
  const nx=fixe?(parCouche>8?3:parCouche>4?2:1):1;
  const pasTiroir=fixe?couches*(BOITE.h+0.07)+0.16:PAS_TIROIR;
  const pasRack=nx*LARGEUR_RACK;
  // Réfrigérateur ou combiné : un étage d'un seul tiroir par rack est un bac de frigo, où les boîtes
  // s'empilent sur deux couches. Un étage « vide » est la cloison entre frigo et congélateur.
  const disposition = (k) => a.description?.etages?.[k]?.disposition;
  const bacFrigo = (bloc) => (frigo || combine) && !fixe && !ouvert(bloc) && bloc.lignes.length === 1;
  // Bac composé dans l'atelier : ses colonnes et ses rangées de boîtes sont connues. Sinon, d'après son contenu.
  const formeBac = (n, grille = {}) => {
    const colonnes = Number(grille?.colonnes_plateau) || 0, fond = colonnes * (Number(grille?.rangees_plateau) || 1);
    const couchesB = colonnes ? Math.max(1, Math.ceil(n / fond)) : n >= 4 ? 2 : 1;
    const parCoucheB = colonnes ? fond : Math.max(1, Math.ceil(n / couchesB));
    const nxB = colonnes || (parCoucheB > 8 ? 3 : parCoucheB > 4 ? 2 : 1);
    return { couches: couchesB, parCouche: parCoucheB, nx: nxB, largeur: nxB * LARGEUR_RACK + (nxB - 1) * ECART_RACK,
      hauteur: couchesB * (BOITE.h + 0.07) + 0.2 }; };
  /** Hauteur libre demandée pour un étage (cm), en unités ; 0 si elle n'est pas réglée. */
  const hauteurReglee = (k) => { const cm = Number(a.description?.etages?.[k]?.hauteur_utile);
    return Number.isFinite(cm) && cm > 0 ? Math.max(0, cm / UNITE_CM - ECART_ETAGE) : 0; };
  // Étagère : ses cases au sol, chacune suivie des boîtes empilées dessus (a.empiles).
  const empiles = new Map();
  for (const e of a.empiles || []) empiles.set(e.sur, [...(empiles.get(e.sur) || []), e]);
  const placesEtagere = (places, colonnes, decalage = 0) => places.flatMap((p, i) => {
    const col = i % colonnes, rang = Math.floor(i / colonnes);
    const ici = { x: decalage + col * PAS_PLACE, z: rang * PAS_PLACE, colonne: col + 1, rangee: rang + 1 };
    return [{ place: p, ...ici, couche: 0 }, ...(empiles.get(p.adresse) || []).map((e) =>
      ({ place: { adresse: e.adresse, boite: e.boite, compatibles: p.compatibles }, ...ici, couche: e.couche }))];
  });

  let largeur = LARGEUR_RACK, profondeur = PAS_PLACE;
  const etages = [];
  let y = 0;
  if (fixe && a.rangees_tiroirs?.length) {
    // Frigo à tiroirs dessiné : chaque tiroir a sa largeur (en boîtes) et ses couches de boîtes,
    // séparées par des plateaux. La hauteur d'une rangée suit son tiroir le plus haut.
    const parTiroir = new Map();
    for (const bloc of a.blocs) for (const l of bloc.lignes) for (const g of l.groupes) for (const p of g) {
      if (!p) continue;
      const n = Number(p.adresse.split("-").slice(-2, -1)[0]);
      if (!parTiroir.has(n)) parTiroir.set(n, []);
      parTiroir.get(n).push(p);
    }
    const etage = { numero: 1, y: 0, racks: [], titre: "" };
    const COUCHE = BOITE.h + 0.07;
    const rangees = a.rangees_tiroirs;
    // Un tiroir peut être plus haut que ses couches de boîtes : trois boîtes de haut sans plateau, pour des Falcon.
    const boitesDeHaut = (t) => Math.max(t.etagere ? 1 : t.couches || 1, Number(t.hauteur) || 0);
    const hauteurs = rangees.map((r) => Math.max(...r.map(boitesDeHaut)) * COUCHE + 0.2);
    let yRangee = hauteurs.reduce((s, h) => s + h, 0);
    // Une rangée moins fournie que les autres occupe quand même toute la façade : ses tiroirs s'élargissent.
    const naturelle = (t) => t.largeur * LARGEUR_RACK + (t.largeur - 1) * ECART_RACK;
    const somme = (r) => r.reduce((s, t) => s + naturelle(t), 0), jeux = (r) => (r.length - 1) * ECART_RACK;
    const facade = Math.max(...rangees.map((r) => somme(r) + jeux(r)));
    rangees.forEach((r, i) => {
      yRangee -= hauteurs[i];
      let x = 0;
      for (const t of r) {
        const places = parTiroir.get(t.numero) || [];
        const nbCouches = t.etagere ? 1 : t.couches || 1;
        const parCouche = Math.max(1, Math.ceil(places.length / nbCouches));
        const nx = t.etagere ? Math.max(1, Math.min(t.largeur, places.length)) : t.largeur;
        const w = naturelle(t) * (facade - jeux(r)) / somme(r);
        const decalage = (w - nx * PAS_PLACE) / 2;
        const positions = t.etagere ? placesEtagere(places, nx, decalage) : places.map((p, k) => {
          const j = k % parCouche;
          return { place: p, x: decalage + (j % nx) * PAS_PLACE, z: Math.floor(j / nx) * PAS_PLACE,
                   couche: Math.floor(k / parCouche) };
        });
        // Chaque tiroir a sa propre profondeur ; l'appareil prend celle du plus profond.
        const prof = (Math.ceil(parCouche / nx) || 1) * PAS_PLACE;
        profondeur = Math.max(profondeur, prof);
        if (t.etagere) {
          etage.racks.push({ cle: `${a.id}:1:T${t.numero}`, x, y: yRangee, ouvert: true, deTiroir: true, bac: Boolean(t.bac), plateau: t.numero,
            largeur: w, decalage, nom: t.nom || "", numero: t.numero, tags: [], grille: { colonnes: nx, rangees: prof / PAS_PLACE },
            tiroirs: [{ cle: `${a.id}:1:T${t.numero}:0`, y: 0, places: positions, libelle: "" }],
            profondeur: prof, hauteur: hauteurs[i], pasTiroir: hauteurs[i] });
          x += w + ECART_RACK;
          continue;
        }
        etage.racks.push({ cle: `${a.id}:1:T${t.numero}`, x, fixe: true, largeur: w, nom: "", tags: [],
          tiroirs: [{ cle: `${a.id}:1:T${t.numero}`, y: yRangee, places: positions, libelle: String(t.numero),
                      nom: t.nom || "", numero: t.numero, couches: nbCouches, hauteurRangee: hauteurs[i] }],
          profondeur: prof, hauteur: hauteurs[i], pasTiroir: hauteurs[i] });
        x += w + ECART_RACK;
      }
      largeur = Math.max(largeur, x - ECART_RACK);
    });
    etage.hauteur = hauteurs.reduce((s, h) => s + h, 0);
    etages.push(etage);
    y = etage.hauteur + PLATEAU + ECART_ETAGE;
  }
  // Les lignes d'un plan sont complétées à la largeur de l'étage le plus garni : on ne garde que les
  // bacs prévus à cet étage, sans quoi un tiroir unique aurait un voisin fantôme.
  const bacsPrevus = (bloc, index) => { const { groupes } = bloc.lignes[0];
    const dernier = groupes.reduce((n, g, i) => (g.some(Boolean) ? i + 1 : n), 0);
    return groupes.slice(0, Math.max(1, dernier, Math.min(groupes.length, Number(a.description?.etages?.[index]?.racks) || 0))); };
  for (const [index, bloc] of (etages.length ? [] : a.blocs).entries()) {
    if (ouvert(bloc)) {
      const places = bloc.lignes[0].groupes.flat().filter(Boolean).length;
      const grille = a.description?.etages?.[index];
      const colonnes = grille?.colonnes_plateau || places;
      largeur = Math.max(largeur, colonnes * PAS_PLACE);
      profondeur = Math.max(profondeur, Math.ceil(places / Math.max(1, colonnes)) * PAS_PLACE);
    } else if (bacFrigo(bloc)) {
      const bacs = bacsPrevus(bloc, index).map((g) => formeBac(g.filter(Boolean).length, a.description?.etages?.[index]));
      largeur = Math.max(largeur, bacs.reduce((t, f) => t + f.largeur, 0) + (bacs.length - 1) * ECART_RACK);
      bacsPrevus(bloc, index).forEach((g, i) => {
        profondeur = Math.max(profondeur, Math.ceil(bacs[i].parCouche / bacs[i].nx) * PAS_PLACE); });
    } else {
      const n = bloc.lignes[0].groupes.length;
      largeur = Math.max(largeur,n*pasRack+(n-1)*ECART_RACK);
      for (const l of bloc.lignes) for (const g of l.groupes)
        profondeur=Math.max(profondeur,Math.ceil((fixe?Math.ceil(g.length/couches):g.length)/nx)*PAS_PLACE);
    }
  }

  // Y23 : les blocs arrivent du bas vers le haut (étage 1 en bas) ; on empile dans cet ordre.
  [...(etages.length ? [] : a.blocs)].forEach((bloc, k) => {
    const numero = k + 1;
    const etage = { numero, y, racks: [], titre: bloc.titre.filter(Boolean).join(" · ") };
    if (disposition(k) === "vide") {
      // Cloison isolante du combiné (ou simple espace laissé libre).
      etage.cloison = combine;
      etage.hauteur = combine ? 0.5 : 0.3;
    } else if (bacFrigo(bloc)) {
      // Les bacs d'un niveau se partagent toute la largeur du frigo, comme de vrais bacs à légumes :
      // un seul bac occupe toute la largeur, deux bacs la moitié chacun. Les boîtes restent centrées.
      let x = 0;
      const groupes = bacsPrevus(bloc, k);
      const partage = (largeur - (groupes.length - 1) * ECART_RACK) / Math.max(1, groupes.length);
      groupes.forEach((g, j) => {
        const liste = g.filter(Boolean), f = formeBac(liste.length, a.description?.etages?.[k]);
        const w = Math.max(f.largeur, partage);
        const decalage = (w - f.nx * PAS_PLACE) / 2;
        const cle = `${a.id}:${numero}:${j}`;
        const positions = liste.map((p, i) => { const q = i % f.parCouche;
          return { place: p, x: decalage + (q % f.nx) * PAS_PLACE, z: Math.floor(q / f.nx) * PAS_PLACE, couche: Math.floor(i / f.parCouche) }; });
        f.largeur = w;
        const fiche = a.racks?.find((rack) => rack.etage === numero && rack.position === j + 1);
        if (liste.length) etage.racks.push({ cle, x, fixe: true, largeur: f.largeur, nom: "", tags: [], id: fiche?.id,
          tiroirs: [{ cle: `${cle}:0`, y: 0, places: positions, libelle: bloc.lignes[0].libelle || "", numero: j + 1,
            nom: /^(?:Rack|Tiroir|Drawer) \d+$/.test(fiche?.nom || "") ? "" : fiche?.nom || "",
            couches: f.couches, hauteurRangee: f.hauteur }],
          profondeur: Math.ceil(f.parCouche / f.nx) * PAS_PLACE, hauteur: f.hauteur, pasTiroir: f.hauteur });
        x += f.largeur + ECART_RACK;
      });
      etage.hauteur = Math.max(...etage.racks.map((r) => r.hauteur), 0.4, hauteurReglee(k));
    } else if (ouvert(bloc)) {
      const places = bloc.lignes[0].groupes.flat().filter(Boolean);
      const grille = a.description?.etages?.[k];
      const colonnes = grille?.colonnes_plateau || places.length || 1;
      const rangees = Math.ceil(places.length / colonnes);
      etage.racks.push({
        cle: `${a.id}:${numero}:etagere`, ouvert:true,x:0,nom:etage.titre,profondeur:rangees * PAS_PLACE,
        largeur: colonnes * PAS_PLACE, grille: grille?.colonnes_plateau ? { colonnes, rangees } : null,
        plateau: numero,
        tiroirs: [{ cle: `${a.id}:${numero}:etagere:0`, y: 0, libelle: "", places: placesEtagere(places, colonnes) }],
      });
      // Meubles : 35 cm entre deux plateaux, de quoi poser bouteilles et cartons comme en vrai ; 22 cm dans un
      // frigo, 25 cm dans un congélateur (mêmes valeurs que modeles/generateur/supports.py).
      etage.hauteur = hauteurReglee(k)
        || (paillasse ? 35 / UNITE_CM - ECART_ETAGE - PLATEAU : frigo || combine ? 1.6 : 25 / UNITE_CM - ECART_ETAGE);
    } else {
      const nb = bloc.lignes.length;
      bloc.lignes[0].groupes.forEach((_, g) => {
        const tiroirs = [];
        const fiche = a.racks?.find((rack) => rack.etage === numero && rack.position === g + 1);
        const pas = !fixe && ["falcon", "etagere_falcon"].includes(fiche?.genre) ? PAS_TIROIR_FALCON : pasTiroir;
        // Y23 : la ligne 0 est le tiroir 1, tout en bas du rack (ou de la canne d'azote).
        for (let t = 0; t < nb; t++) {
          const places = bloc.lignes[t].groupes[g]
            .map((p,i)=>{
              if(!p) return null;
              const k=fixe?i%parCouche:i;
              return {place:p,x:(k%nx)*PAS_PLACE,z:Math.floor(k/nx)*PAS_PLACE,couche:fixe?Math.floor(i/parCouche):0};
            }).filter(Boolean);
          // Grille de tiroirs : la rangée « T4–T6 » donne T4, T5, T6 de gauche à droite.
          const lib = bloc.lignes[t].libelle, premier = /^T(\d+)/.exec(lib || "");
          const libelle = fixe && bloc.lignes[0].groupes.length > 1 && premier ? `T${Number(premier[1]) + g}` : lib;
          if (places.length) tiroirs.push({ cle: `${a.id}:${numero}:${g}:${t}`, y: t * pas,
                                            places, libelle, numero: fixe ? undefined : t + 1, nom: fiche?.noms?.[t] || "" });
        }
        const x=g*(pasRack+ECART_RACK);
        const entete = (bloc.entetes[g] || "").split("·");
        if (tiroirs.length && fiche?.genre === "pile") {
          // Place libre : aucun métal, des boîtes posées à même l'étage. Une colonne de boîtes par rangée de fond.
          const places = tiroirs.flatMap((t, couche) => t.places.map((p) => ({ ...p, couche })));
          etage.racks.push({ cle: `${a.id}:${numero}:${g}`, x, pile: true, lateral: true, largeur: pasRack, id: fiche.id,
            genre: "pile", nom: entete[0].trim(), tags: entete.slice(1).map((t) => t.trim()).filter(Boolean),
            tiroirs: [{ cle: `${a.id}:${numero}:${g}:0`, y: 0, places, libelle: "" }], couches: tiroirs.length,
            profondeur: Math.max(...places.map((p) => p.z)) + PAS_PLACE,
            hauteur: tiroirs.length * (BOITE.h + 0.07), pasTiroir: BOITE.h + 0.07 });
        } else if (tiroirs.length) {
          etage.racks.push({
            cle: `${a.id}:${numero}:${g}`, x, fixe, tiroirs, largeur:pasRack,
            id: fiche?.id, genre: fiche?.genre || "tiroirs",
            lateral: !fixe && ["etagere", "etagere_falcon"].includes(fiche?.genre),   // sans tiroir, ouverte à gauche
            nom: fixe ? "" : entete[0].trim(), tags: entete.slice(1).map((t) => t.trim()).filter(Boolean),
            profondeur: Math.max(...tiroirs.flatMap((t) => t.places.map((p) => p.z))) + PAS_PLACE,
            hauteur: (fixe ? nb : tiroirs.length) * pas, pasTiroir: pas,
          });
        } else if (!fixe) {
          etage.vides = etage.vides || [];
          etage.vides.push({ x, position: g + 1, largeur: pasRack });
        }
      });
      // Sans aucun rack, l'étage garde la hauteur du modèle de rack de l'appareil.
      etage.hauteur = fixe ? nb * pasTiroir
        : Math.max(0, ...etage.racks.map((r) => r.hauteur)) || (a.etages?.[k]?.niveaux || 4) * pasTiroir;
    }
    etages.push(etage);
    y += etage.hauteur + PLATEAU + ECART_ETAGE;
  });
  if (azote) return decrireCuveAzote(a, etages);
  // Mesures intérieures de la configuration. Les axes non renseignés restent
  // déduits du plan. Ajuster le contenu uniformément sans étirer les boîtes.
  // En hauteur, juste un doigt au-dessus du haut des racks du dernier étage.
  const plan = [largeur + 2*MARGE, Math.max(0.9,y-ECART_ETAGE+0.04), profondeur+MARGE+recul];
  const mesures = a.description?.dimensions || a.dimensions || [];
  const [W,H0,D] = plan.map((val,i)=>{
    const cm = Number(mesures[i]);
    return Number.isFinite(cm) && cm > 0 ? Math.max([0.85,0.75,0.4][i],cm/UNITE_CM) : val;
  });
  const k = Math.min(1,W/plan[0],H0/plan[1],D/plan[2]);
  // La cuve épouse ses racks en hauteur : aucun vide au-dessus ni entre les étages. Une hauteur
  // saisie ne sert qu'à réduire l'échelle si elle est plus petite que les racks.
  let H = k*plan[1];
  etages.forEach((e)=>{ e.y = (e.y+PLATEAU+0.009)*k; });
  // Une étagère moins profonde que les autres reste contre le fond, comme en vrai ; ses voisines gardent leur place.
  if (!paillasse && !coffre) for (const e of etages) {
    const r = e.racks.length === 1 && e.racks[0].ouvert && !e.racks[0].deTiroir ? e.racks[0] : null;
    if (r && r.profondeur < profondeur) e.recul = recul * k + (profondeur - r.profondeur) * k;
  }
  if (paillasse && allure === "paillasse" && etages.length) {
    // Paillasse : le premier étage est le plan de travail (90 cm du sol), les suivants sont les
    // tablettes à réactifs de la rehausse, comme sur le modèle de la galerie.
    const g = GABARITS_MEUBLES.paillasse, sol = -g.socle - (g.socle + g.ep - 0.36);
    let yEtage = sol + 90 / UNITE_CM;
    etages.forEach((e, i) => {
      if (i) yEtage += Math.max(26 / UNITE_CM, (etages[i - 1].hauteur || 0) * k + PLATEAU + ECART_ETAGE);
      if (i === 1) yEtage = Math.max(yEtage, sol + 132 / UNITE_CM);
      e.y = yEtage;
    });
    H = Math.max(H, etages.at(-1).y + (etages.at(-1).hauteur || 0) * k + 0.1);
    // Les tablettes de la rehausse sont au fond, contre la goulotte : leurs cases y reculent.
    etages.forEach((e, i) => {
      if (!i) return;
      const prof = Math.max(...e.racks.map((r) => r.profondeur || 0), 0) * k;
      e.recul = Math.max(0, D - Math.max(prof, 26 / UNITE_CM));
    });
  }
  if (paillasse && allure === "etagere_murale" && etages.length) {
    // Étagère murale : fixée au mur, sa première tablette est à 85 cm du sol (modèle de la galerie).
    const g = GABARITS_MEUBLES.etagere_murale, sol = -g.socle - (g.socle + g.ep - 0.36);
    const decalage = Math.max(0, sol + 85 / UNITE_CM - etages[0].y);
    etages.forEach((e) => { e.y += decalage; });
    H += decalage;
  }
  // Les dimensions saisies sont utiles. On ajoute l'isolation autour de
  // la cuve, sans prendre de place aux étages ni modifier la capacité.
  const meuble=paillasse?GABARITS_MEUBLES[allure]:null;
  const ep=coffre?0.75:meuble?meuble.ep:THREE.MathUtils.clamp(Math.min(W*0.161,H*0.142,D*0.19),0.29,0.89);
  const socle=coffre?0.9:meuble?meuble.socle:frigo?0.62:THREE.MathUtils.clamp(H*0.3,1.15,2.2);
  return {id:a.id,a,nom:a.nom,etages,fixe,paillasse,coffre,combine,allure,frigo,allureFrigo:allure==="frigo",recul:recul*k,k,largeur:W,hauteur:H,profondeur:D,socle,ep,
    coqueL:W+2*ep+(coffre?3.2:0),coqueH:H+2*ep,porteP:ep*0.92,rehausse:socle+ep-0.36};
}

/** Dispose les canisters et leurs portoirs autour du col de la cuve. */
export function decrireCuveAzote(a, etages) {
  const racks = etages.flatMap((e) => e.racks);
  const rayonPortoir = Math.max(0.7, ...racks.map((r) => Math.hypot(r.largeur || 1, r.profondeur || 1) / 2));
  // Un bloc d'inventaire correspond à un canister, et ses racks sont ses cannes.
  // Deux couronnes distinctes gardent visibles les liens entre les deux niveaux.
  for (const e of etages) {
    const n = e.racks.length;
    e.orbitePortoirs = n > 1 ? (rayonPortoir + 0.12) / Math.sin(Math.PI / n) : 0;
    e.rayonCanister = e.orbitePortoirs + rayonPortoir + 0.15;
  }
  const rayonCanister = Math.max(0.85, ...etages.map((e) => e.rayonCanister));
  const nbCanisters = etages.length;
  const orbiteCanisters = nbCanisters > 1 ? (rayonCanister + 0.13) / Math.sin(Math.PI / nbCanisters) : 0;
  const rayon = Math.max(1.35, orbiteCanisters + rayonCanister + 0.3);
  const W = rayon * 2, H = Math.max(2.4, ...racks.map((r) => (r.hauteur || 1) + 0.65));
  etages.forEach((e, i) => {
    const angleCanister = nbCanisters > 1 ? 2 * Math.PI * i / nbCanisters - Math.PI / 2 : 0;
    e.centreX = W / 2 + orbiteCanisters * Math.cos(angleCanister);
    e.centreZ = -W / 2 + orbiteCanisters * Math.sin(angleCanister);
    e.y = 0.22;
    e.racks.forEach((r, j) => {
      const angle = e.racks.length > 1 ? 2 * Math.PI * j / e.racks.length - Math.PI / 2 : 0;
      r.x = e.centreX + e.orbitePortoirs * Math.cos(angle) - (r.largeur || 1) / 2;
      r.z = e.centreZ + e.orbitePortoirs * Math.sin(angle) + (r.profondeur || 1) / 2;
      r.nom = r.nom || `Canister ${e.numero} · portoir ${j + 1}`;
    });
  });
  return { id: a.id, a, nom: a.nom, etages, azote: true, fixe: false, paillasse: false, k: 1,
    largeur: W, hauteur: H, profondeur: W, socle: 0.3, ep: 0.16, coqueL: W + 0.32,
    coqueH: H + 0.32, porteP: 0.18, rehausse: -0.08 };
}
