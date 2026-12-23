/* Ce que la tournée garde dans le téléphone (IndexedDB) : la copie de l'inventaire, les mouvements et les clés.
 * Lu par la page et par le moteur, qui enregistre avant de répondre : une page fermée d'un coup ne perd rien. */
self.Poche = (() => {
  const ouvrir = () => new Promise((resoudre, refuser) => {
    const d = indexedDB.open("cryotheque-tournee", 1);
    d.onupgradeneeded = () => d.result.createObjectStore("poche");
    d.onsuccess = () => resoudre(d.result);
    d.onerror = () => refuser(d.error);
  });
  const operer = async (mode, geste) => {
    const base = await ouvrir();
    try {
      return await new Promise((resoudre, refuser) => {
        const t = base.transaction("poche", mode), demande = geste(t.objectStore("poche"));
        t.oncomplete = () => resoudre(demande?.result);
        t.onerror = t.onabort = () => refuser(t.error);
      });
    } finally { base.close(); }
  };
  return {
    lire: (nom) => operer("readonly", (s) => s.get(nom)),
    ecrire: (objets) => operer("readwrite", (s) => { for (const [nom, valeur] of Object.entries(objets)) s.put(valeur, nom); }),
    effacer: (...noms) => operer("readwrite", (s) => { noms.forEach((nom) => s.delete(nom)); }),
  };
})();
