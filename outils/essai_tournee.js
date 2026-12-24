/* Joué par outils/essai_tournee.py dans un vrai navigateur, à la place de la personne : une tournée entière, le site
 * coupé dès que la copie est en poche. L'étape survit aux rechargements de la page. */
(async () => {
  const ETAPE = "essai-etape", etape = Number(localStorage.getItem(ETAPE) || 0), souvenir = JSON.parse(localStorage.getItem("essai-souvenir") || "{}");
  const dire = (quoi, corps = "") => fetch(`/essai/${quoi}`, { method: "POST", body: typeof corps === "string" ? corps : JSON.stringify(corps) });
  const pause = (ms) => new Promise((s) => setTimeout(s, ms));
  const exiger = (vrai, quoi) => { if (!vrai) throw new Error(quoi); };
  let detail = "";
  const attendre = async (condition, quoi, secondes = 150) => {
    for (const fin = Date.now() + secondes * 1000; Date.now() < fin; await pause(200)) if (await condition()) return;
    throw new Error(`${quoi}${detail} : rien après ${secondes} s. ${document.querySelector("#demo-voile")?.innerText || ""}`);
  };
  const suivante = (garder = {}) => {
    localStorage.setItem(ETAPE, etape + 1);
    localStorage.setItem("essai-souvenir", JSON.stringify({ ...souvenir, ...garder }));
  };
  const ouverte = () => attendre(() => etat && !document.querySelector("#demo-voile"), "ouverture de la tournée");
  const nomme = (nom) => Object.values(etat.tubes).find((t) => t.nom === nom);
  addEventListener("unhandledrejection", (e) => dire("dire", `promesse refusée : ${e.reason?.message || e.reason}`));

  const etapes = [
    async function garderLeProgramme() {
      await attendre(() => CryoTournee.pret || CryoTournee.panne, "programme gardé dans le téléphone");
      if (CryoTournee.panne) exiger(false, `programme non gardé : ${await navigator.serviceWorker?.register("service.js").then(() => "service accepté", (e) => e.message)}`);
      await attendre(() => CryoTournee.cle && document.querySelector("#depart-tournee"), "clé reçue");
      const cles = await Poche.lire("cles"), { fiche, contenu } = await deballerTournee(await (await fetch("/essai/depart")).text(), []);
      const envoi = await emballerTournee(fiche, contenu, cles[0]), depart = document.querySelector("#depart-tournee");
      const nom = depart.querySelector("input[type=text]"), choix = depart.querySelector("input[type=file]"), glisse = new DataTransfer();
      nom.value = "Alice";
      nom.dispatchEvent(new Event("input"));
      exiger(!depart.querySelector("button.principal").disabled, "« Ouvrir le fichier de tournée » reste grisé");
      glisse.items.add(new File([envoi], "tournee.txt", { type: "text/plain" }));
      choix.files = glisse.files;
      suivante({ garde: Math.round(performance.now()) });
      const depose = performance.now();
      choix.dispatchEvent(new Event("change"));
      // La page se recharge d'elle-même, ce qui arrête cette attente. Un simulateur d'iPhone y met parfois plus de 30 s.
      await attendre(async () => {
        const p = depart.querySelector("[role=alert]");
        exiger(p.hidden, p.textContent);
        if (!detail && await Poche.lire("tournee")) detail = `, déposée en ${Math.round(performance.now() - depose)} ms`;
        return false;
      }, "page rechargée avec la copie");
    },
    async function couperLeSite() {
      await ouverte();
      await dire("couper");
      suivante();
      location.reload();
    },
    async function travaillerSansReseau() {
      await ouverte();
      const ouverture = Math.round(performance.now());
      exiger(await fetch(`/ailleurs-${Date.now()}`).then(() => false, () => true), "le site répond encore");
      const tube = Object.values(etat.tubes).find((t) => t.statut === "present" && etat.boites[t.boite]), debut = performance.now();
      exiger(await agir("modifier_tube", { tube: tube.id, statut: "sorti" }), "sortie refusée");
      const geste = Math.round(performance.now() - debut);
      exiger(await agir("ajouter_tubes", { boite: tube.boite, noms: "Tube de tournée" }), "ajout refusé");
      suivante({ ouverture, geste, tube: tube.id });
      location.reload();
    },
    async function rapporter() {
      await ouverte();
      exiger(etat.tubes[souvenir.tube].statut === "sorti" && nomme("Tube de tournée"), "un mouvement a disparu au rechargement");
      exiger(CryoTournee.mouvements === 2, `${CryoTournee.mouvements} mouvement(s) en poche au lieu de 2`);
      let texte;
      Object.defineProperty(navigator, "clipboard", { value: { writeText: async (t) => { texte = t; } }, configurable: true });
      await rapporterTournee();
      [...document.querySelectorAll("#dialogue button")].find((b) => b.textContent === traduire("Copier le texte")).click();
      await attendre(() => texte, "texte du retour");
      const { fiche } = await deballerTournee(texte, await Poche.lire("cles"));
      suivante();
      await dire("retour", { ...souvenir, chiffre: texte, fiche, partage: Boolean(navigator.canShare?.({ files: [new File(["x"], "x.txt", { type: "text/plain" })] })) });
      document.querySelector(".fin-tournee button").click();
      await pause(500);
      document.querySelector("#dialogue button.principal").click();
    },
    async function toutEstEfface() {
      await attendre(() => document.querySelector("#depart-tournee"), "écran de départ");
      exiger(!(await Poche.lire("tournee")), "la copie est encore dans le téléphone");
      suivante();
      await dire("fini");
    },
  ];
  if (!etapes[etape]) return;
  await dire("dire", `étape ${etape} : ${etapes[etape].name}`);
  try { await etapes[etape](); } catch (e) { await dire("echec", `${etapes[etape].name} : ${e.message}`); }
})();
