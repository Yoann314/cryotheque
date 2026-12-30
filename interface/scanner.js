"use strict";
// Lire une étiquette avec l'appareil photo : ouvrir l'objet, ou sortir et remettre des tubes à la chaîne.

/** Ce que désigne un code scanné ou un ID tapé : { boite } ou { tube, petit }. Null si rien ne correspond. */
function objetDuCode(valeur) {
  let identifiant = String(valeur || "").trim();
  try {
    const url = new URL(identifiant);
    if (url.origin === location.origin) identifiant = url.searchParams.get("id") || url.searchParams.get("q") || identifiant;
  } catch { /* l'étiquette Cryothèque contient directement son ID */ }
  let code;
  try { code = CryoCodes.decoder(identifiant); }
  catch { throw new Error("Code QR invalide."); }
  if (code && code.inventaire !== document.querySelector('meta[name="inventaire"]')?.content)
    throw new Error("Ce code QR appartient à un autre inventaire.");
  const retrouver = (objets, id) => objets[id] || Object.values(objets).find((x) => x.id.toLocaleLowerCase() === id.toLocaleLowerCase());
  const [porteur, petit] = (code ? code.id : identifiant).split("/");      // « Falcon/petit tube »
  const boite = code?.type !== "tube" && retrouver(etat.boites, porteur), tube = code?.type !== "boite" && retrouver(etat.tubes, porteur);
  if (boite) return { boite, sur: Boolean(code), identifiant };
  if (tube && etat.boites[tube.boite]) return { tube, petit: petit || null, sur: Boolean(code), identifiant };
  if (code) throw new Error("Objet introuvable dans cet inventaire.");
  // Un code-barres du fabricant ou du laboratoire, associé à un tube ou à une boîte.
  const cle = identifiant.replace(/\s+/g, " ").toLocaleLowerCase(), porte = (x) => x.code && x.code.toLocaleLowerCase() === cle;
  const sien = Object.values(etat.tubes).find((t) => porte(t) && etat.boites[t.boite]), sienne = sien ? null : Object.values(etat.boites).find(porte);
  if (sien) return { tube: sien, petit: null, sur: true, identifiant };
  return sienne ? { boite: sienne, sur: true, identifiant } : null;
}

async function ouvrirCodeScanne(valeur) {
  if (await recevoirCleTournee(String(valeur || "").trim())) return;
  let o;
  try { o = objetDuCode(valeur); }
  catch (e) { return message(e.message, true); }
  if (!o) {
    $("recherche").value = String(valeur).trim();
    return chercher($("recherche").value);
  }
  if (!o.sur && !(await confirmer("Ancien code sans inventaire", [
    texteBrut(o.identifiant), "Vérifiez que l’étiquette appartient à cet inventaire avant de continuer."
  ], "Ouvrir l'objet"))) return;
  if (o.petit) PetitsTubes.retenir([{ id: o.tube.id, microtubes: [{ id: o.petit }] }]);
  if (ui.controle) return allerControle((o.boite || etat.boites[o.tube.boite]).id);
  fermerPages();          // comme la recherche : la boîte remplace la page où l'on était
  if (o.boite) ouvrirBoite(o.boite.id); else ouvrirBoite(o.tube.boite, o.tube.id);
}

/** Lit une étiquette dans une image : le lecteur du navigateur s'il en a un (QR, Data Matrix, codes à barres), sinon le nôtre (QR seulement). */
const FORMATS_CODES = ["qr_code", "data_matrix", "code_128", "code_39", "code_93", "ean_13", "ean_8", "itf", "codabar", "upc_a", "upc_e", "aztec", "pdf417"];
let detecteurQR;
async function lireEtiquette(source, cote) {
  if (detecteurQR === undefined) detecteurQR = window.BarcodeDetector
    ? await window.BarcodeDetector.getSupportedFormats().then((f) => f.includes("qr_code")
      ? new window.BarcodeDetector({ formats: FORMATS_CODES.filter((x) => f.includes(x)) }) : null).catch(() => null) : null;
  const vu = detecteurQR && await detecteurQR.detect(source).catch(() => []);
  return vu?.[0]?.rawValue || CryoLecteurQR.lireImage(source, cote);
}

/** `recevoir(code)` : lit un seul code et le rend, sans ouvrir l'objet. */
async function ouvrirScanner(recevoir = null) {
  if (document.querySelector("#scanner-plein")) return;
  if (typeof recevoir !== "function") recevoir = null;      // appelé par un clic
  let mode = "ouvrir", flux = null, termine = false, occupe = false, dernier = { valeur: "", quand: 0 };
  const video = h("video", { autoplay: true, muted: true, playsinline: true });
  const statut = h("p", { class: "scanner-statut", role: "status", "aria-live": "polite" }, "Ouverture de la caméra…");
  const faits = h("ul", { class: "scanner-faits" });
  const cadre = h("div", { class: "scanner-cadre", "aria-hidden": "true" });
  const dire = (texte) => { statut.textContent = traduire(texte); };
  const consigne = () => dire(recevoir ? "Visez le code-barres à associer." : mode === "ouvrir" ? "Visez l'étiquette d'une boîte ou d'un tube."
    : mode === "sorti" ? "Scannez les tubes que vous sortez, l'un après l'autre." : "Scannez les tubes que vous remettez, l'un après l'autre.");

  /** À la chaîne : chaque tube scanné est sorti ou remis, la caméra reste ouverte. */
  async function poser(valeur, tape) {
    const o = objetDuCode(valeur);
    if (!o) return dire("Rien trouvé.");
    if (!o.tube) return dire("C'est l'étiquette d'une boîte. Choisissez « Ouvrir » pour la voir.");
    if (!o.sur && !tape) return dire("Ancien code sans inventaire");
    const t = o.tube, m = o.petit && CryoTableauBoite.microtubes(t).find((x) => x.id === o.petit), objet = m || t;
    const mot = traduire(mode === "sorti" ? "sorti" : "remis à sa place");
    if ((objet.statut === "sorti") !== (mode === "sorti")) {
      const r = m ? await PetitsTubes.poser(t, [m.id], mode) : await agir("modifier_tube", { tube: t.id, statut: mode });
      if (!r) return dire("Ce geste n'a pas été enregistré.");
    }
    navigator.vibrate?.(30);
    dire("");
    faits.prepend(h("li", { class: mode === "sorti" ? "sorti" : "remis" }, h("i", { style: `--couleur-tube:${(m ? teinteBouchon(m.bouchon) : couleurTube(t)) || "#cbd5e1"}` }),
      h("strong", {}, texteBrut(objet.nom)), h("span", {}, texteBrut(`${mot} · ${t.adresse}`))));
    while (faits.childElementCount > 4) faits.lastElementChild.remove();
  }

  async function recu(valeur, tape = false) {
    if (occupe || termine) return;
    const maintenant = performance.now(), encore = !tape && valeur === dernier.valeur && maintenant - dernier.quand < 2500;
    dernier = { valeur, quand: maintenant };      // la même étiquette restée devant la caméra ne compte qu'une fois
    if (encore) return;
    cadre.classList.add("vu");
    setTimeout(() => cadre.classList.remove("vu"), 450);
    if (mode === "ouvrir") { navigator.vibrate?.(30); d.close(); return recevoir ? recevoir(String(valeur).trim()) : ouvrirCodeScanne(valeur); }
    occupe = true;
    try { await poser(valeur, tape); } catch (e) { dire(e.message); }
    occupe = false;
  }

  // Sans caméra en direct (HTTP, autorisation refusée), une photo de l'étiquette suffit.
  const photo = h("input", { type: "file", accept: "image/*", capture: "environment", hidden: true, onchange: async (e) => {
    const fichier = e.target.files?.[0];
    e.target.value = "";
    if (!fichier) return;
    try {
      const image = await createImageBitmap(fichier);
      const code = await lireEtiquette(image, 1400) || CryoLecteurQR.lireImage(image, 700);
      if (code) recu(code, true); else dire("Aucun code QR lisible sur cette photo. Rapprochez-vous et recommencez.");
    } catch { dire("Cette image n'a pas pu être lue."); }
  } });
  const champId = h("input", { name: "id", required: true, autocomplete: "off", autocapitalize: "characters", placeholder: "BX17 ou TU42", "aria-label": "ID de boîte ou de tube" });
  const saisie = formulaire((v) => { recu(v.id, true); champId.value = ""; }, champId, h("button", { class: "principal" }, "Valider"));
  saisie.classList.add("scanner-saisie");
  const modes = h("div", { class: "segments scanner-modes", hidden: Boolean(recevoir), role: "group", "aria-label": "Que faire du tube scanné ?" },
    [["ouvrir", "Ouvrir"], ["sorti", "Sortir"], ["present", "Remettre"]].map(([v, nom]) => h("button", { type: "button", "data-mode": v,
      "aria-pressed": String(v === mode), onclick: (e) => {
        mode = v;
        dernier.valeur = "";
        modes.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === e.currentTarget)));
        consigne();
      } }, nom)));
  const lampe = h("button", { type: "button", hidden: true, "aria-pressed": "false", onclick: async () => {
    const allumer = lampe.getAttribute("aria-pressed") !== "true";
    try { await flux.getVideoTracks()[0].applyConstraints({ advanced: [{ torch: allumer }] }); lampe.setAttribute("aria-pressed", String(allumer)); }
    catch { lampe.hidden = true; }
  } }, iconeInterface("💡"), h("span", {}, "Lampe"));
  const d = h("dialog", { id: "scanner-plein", "aria-label": "Scanner un code QR" },
    h("div", { class: "scanner-image" }, video, cadre,
      h("button", { type: "button", class: "scanner-photo", onclick: () => photo.click() }, iconeInterface("📷"), h("span", {}, "Prendre une photo de l'étiquette")),
      h("button", { type: "button", class: "scanner-fermer", "aria-label": "Fermer", onclick: () => d.close() }, "✕")),
    h("div", { class: "scanner-bas" }, modes, statut, faits,
      h("div", { class: "scanner-autres" }, photo, h("button", { type: "button", onclick: () => photo.click() }, iconeInterface("📷"), h("span", {}, "Photo")), lampe, saisie)));
  d.addEventListener("close", () => {
    termine = true;
    flux?.getTracks().forEach((piste) => piste.stop());
    d.remove();
  }, { once: true });
  document.body.append(d);
  d.showModal();
  if (!enTelephone()) champId.focus();   // sur téléphone, le clavier cacherait l'image

  const sansCamera = () => {
    d.classList.add("sans-camera");
    dire("La caméra en direct n'est pas disponible ici. Prenez une photo de l'étiquette ou saisissez l'ID.");
  };
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) return sansCamera();
  try {
    const ouvert = await navigator.mediaDevices.getUserMedia({ audio: false,
      video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } } });
    if (termine) return ouvert.getTracks().forEach((piste) => piste.stop());
    flux = ouvert;
    video.srcObject = flux;
    await video.play();
    lampe.hidden = !flux.getVideoTracks()[0].getCapabilities?.().torch;
    consigne();
    while (!termine) {
      try {
        const code = await lireEtiquette(video);
        if (code) await recu(code);
      } catch { /* l'image peut être temporairement illisible pendant le mouvement */ }
      await new Promise((suite) => setTimeout(suite, 150));
    }
  } catch { if (!termine) sansCamera(); }
}
