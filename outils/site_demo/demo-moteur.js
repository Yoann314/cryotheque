/* Le programme Python de Cryothèque, exécuté dans le navigateur par Pyodide (https://pyodide.org). */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.3/full/";
let repondre;

async function demarrer() {
  postMessage({ etape: "moteur" });
  const [{ loadPyodide }, programme, inventaire, amorce] = await Promise.all([
    import(`${PYODIDE}pyodide.mjs`),
    ...["programme.zip", "inventaire.zip", "demo.py"].map(async (nom) => {
      const r = await fetch(nom);
      if (!r.ok) throw new Error(`${nom} : ${r.status}`);
      return new Uint8Array(await r.arrayBuffer());
    }),
  ]);
  const py = await loadPyodide({ indexURL: PYODIDE });
  postMessage({ etape: "inventaire" });
  py.FS.writeFile("/programme.zip", programme);
  py.unpackArchive(inventaire, "zip", { extractDir: "/labo" });
  py.runPython(new TextDecoder().decode(amorce));
  repondre = py.globals.get("repondre");
}

const pret = demarrer();
pret.catch((e) => postMessage({ etape: "echec", detail: String(e) }));

onmessage = async ({ data }) => {
  try { await pret; } catch { return; }
  let r;
  try { r = repondre(data.methode, data.chemin, JSON.stringify(data.entetes), data.corps); }
  catch (e) { return postMessage({ etape: "echec", detail: String(e) }); }
  const [statut, entetes, corps] = r.toJs();
  r.destroy();
  postMessage({ id: data.id, statut, entetes: JSON.parse(entetes), corps }, [corps.buffer]);
};
