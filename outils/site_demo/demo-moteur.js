/* Le programme Python de Cryothèque, exécuté dans le navigateur par Pyodide (https://pyodide.org). */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.3/full/";
const EN_TOURNEE = Boolean(self.Poche);      // voir tournee-moteur.js
let repondre, aGarder;

/** Un réseau de téléphone lâche souvent une demande : on la refait avant de renoncer. */
async function insister(demande, essais = 3) {
  for (let n = 1; ; n++) {
    try { return await demande(); }
    catch (e) { if (n === essais) throw e; await new Promise((suite) => setTimeout(suite, 700 * n)); }
  }
}

async function demarrer() {
  postMessage({ etape: "moteur" });
  const [{ loadPyodide }, enPoche, programme, amorce, inventaire] = await Promise.all([
    insister(() => import(`${PYODIDE}pyodide.mjs`)),
    EN_TOURNEE ? self.Poche.lire("tournee") : null,
    ...["programme.zip", "demo.py", ...(EN_TOURNEE ? [] : ["inventaire.zip"])].map((nom) => insister(async () => {
      const r = await fetch(nom);
      if (!r.ok) throw new Error(`${nom} : ${r.status}`);
      return new Uint8Array(await r.arrayBuffer());
    })),
  ]);
  const py = await insister(() => loadPyodide({ indexURL: PYODIDE }));
  postMessage({ etape: "inventaire" });
  py.FS.writeFile("/programme.zip", programme);
  py.unpackArchive(enPoche ? enPoche.archive : inventaire, "zip", { extractDir: "/labo" });
  py.globals.set("AUTEUR", enPoche?.auteur || "Visitor");
  py.runPython(new TextDecoder().decode(amorce));
  if (EN_TOURNEE) {
    py.globals.get("partir")(enPoche.mouvements);
    aGarder = py.globals.get("a_garder");
  }
  repondre = py.globals.get("repondre");
}

const pret = demarrer();
pret.catch((e) => postMessage({ etape: "echec", detail: String(e) }));

onmessage = async ({ data }) => {
  try { await pret; } catch { return; }
  let r;
  try { r = repondre(data.methode, data.chemin, JSON.stringify(data.entetes), data.corps); }
  catch (e) {   // une demande qui échoue ne doit pas laisser l'interface attendre sans fin
    return postMessage({ id: data.id, statut: 500, entetes: { "Content-Type": "application/json" }, panne: String(e),
      corps: JSON.stringify({ erreur: "INTERNE", message: "The demo could not do this." }) });
  }
  const [statut, entetes, corps] = r.toJs();
  r.destroy();
  const neuf = aGarder?.();
  if (neuf) {
    const [archive, mouvements, nombre] = neuf.toJs();
    neuf.destroy();
    await self.Poche.ecrire({ tournee: { ...(await self.Poche.lire("tournee")), archive, mouvements } });
    postMessage({ mouvements: nombre });
  }
  postMessage({ id: data.id, statut, entetes: JSON.parse(entetes), corps }, [corps.buffer]);
};
