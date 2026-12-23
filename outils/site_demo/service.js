/* Page de tournée sans réseau : tous les fichiers de la page et le moteur Python sont gardés dans le téléphone.
 * construire.py écrit ici la version, la liste des fichiers et l'empreinte de chaque fichier du moteur. */
const VERSION = "__VERSION__";
const FICHIERS = "__FICHIERS__";
const MOTEUR = "__MOTEUR__";       // [adresse, empreinte]
const PAGE = `cryotheque-tournee-${VERSION}`, ENGIN = `cryotheque-moteur-${MOTEUR[0][1].slice(-12)}`;

async function garder() {
  const [page, engin] = await Promise.all([caches.open(PAGE), caches.open(ENGIN)]);
  const reste = [...FICHIERS.map((f) => [page, new Request(f, { cache: "no-cache" })]),
    ...MOTEUR.map(([adresse, integrity]) => [engin, new Request(adresse, { integrity, mode: "cors", credentials: "omit" })])];
  const total = reste.length;
  let faits = 0;
  const dire = async () => { for (const c of await self.clients.matchAll({ includeUncontrolled: true })) c.postMessage({ faits, total }); };
  // Six à la fois ; un réseau de téléphone lâche souvent une demande, on la refait.
  const ouvrier = async () => {
    for (let suivant; (suivant = reste.shift());) {
      const [cache, demande] = suivant;
      if (!(await cache.match(demande.url))) for (let essai = 1; ; essai++) {
        try {
          const r = await fetch(demande.clone());
          if (!r.ok) throw new Error(`${demande.url} : ${r.status}`);
          await cache.put(demande.url, r);
          break;
        } catch (e) { if (essai === 4) throw e; await new Promise((s) => setTimeout(s, 800 * essai)); }
      }
      faits++;
      dire();
    }
  };
  await Promise.all(Array.from({ length: 6 }, ouvrier));
}

self.addEventListener("install", (e) => e.waitUntil(garder()));
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const nom of await caches.keys()) if (/^cryotheque-(tournee|moteur)-/.test(nom) && ![PAGE, ENGIN].includes(nom)) await caches.delete(nom);
  await self.clients.claim();
})()));
self.addEventListener("message", (e) => { if (e.data === "prendre") self.skipWaiting(); });

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  const url = new URL(e.request.url);
  if (url.pathname.endsWith("/controle-hors-ligne")) return e.respondWith(new Response("oui"));
  if (url.pathname.endsWith("/")) url.pathname += "index.html";
  e.respondWith((async () => (await (await caches.open(PAGE)).match(url, { ignoreSearch: true }))
    || (await (await caches.open(ENGIN)).match(url)) || fetch(e.request))());
});
