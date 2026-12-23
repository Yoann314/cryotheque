/* Page de tournée, chargé avant tous les autres scripts : quelle tournée est en poche, et le programme est-il gardé ?
 * Ce que la personne voit est dans interface/tournee.js. */
(() => {
  const FICHE = "telephone-tournee";      // en double de la poche : lu tout de suite, avant le premier dessin
  let fiche = null;
  try { fiche = JSON.parse(localStorage.getItem(FICHE)); } catch { /* illisible : comme si rien n'était en poche */ }
  const suivi = { fiche, mouvements: fiche?.mouvements || 0, faits: 0, total: 0, pret: false, panne: false, suivre: null };
  const changer = (nouveau) => { Object.assign(suivi, nouveau); suivi.suivre?.(); };
  window.CryoTournee = suivi;
  suivi.noter = (n) => { fiche.mouvements = n; localStorage.setItem(FICHE, JSON.stringify(fiche)); changer({ mouvements: n }); };
  suivi.retenir = (f) => localStorage.setItem(FICHE, JSON.stringify(f));
  suivi.oublier = () => localStorage.removeItem(FICHE);

  document.documentElement.classList.add("en-tournee");
  if (fiche) document.querySelector('meta[name="inventaire"]').content = fiche.inventaire;

  suivi.apprendre = async (cle) => {
    const cles = (await Poche.lire("cles")) || [];
    await Poche.ecrire({ cles: [cle, ...cles.filter((c) => c !== cle)].slice(0, 5) });
    changer({ cle: true });
  };
  const cle = new URLSearchParams(location.hash.slice(1)).get("c");
  if (cle) { history.replaceState(null, "", location.pathname); suivi.apprendre(cle).catch(() => changer({ panne: true })); }
  else Poche.lire("cles").then((c) => changer({ cle: Boolean(c?.length) }), () => changer({ panne: true }));

  if (!navigator.serviceWorker) { changer({ panne: true }); return; }
  navigator.storage?.persist?.().catch(() => {});
  navigator.serviceWorker.addEventListener("message", ({ data }) => { if (data?.total) changer(data); });
  navigator.serviceWorker.ready.then(() => {
    const controle = new Worker("controle.js", { type: "module" });
    const fin = (bon) => { controle.terminate(); changer(bon ? { pret: true, panne: false } : { panne: true }); };
    controle.onmessage = ({ data }) => fin(data);
    controle.onerror = () => fin(false);
  });
  navigator.serviceWorker.register("service.js", { updateViaCache: "none" }).then((r) => {
    if (r.waiting && r.active) {     // une version plus récente est arrivée la dernière fois : elle prend la place maintenant
      navigator.serviceWorker.addEventListener("controllerchange", () => location.reload(), { once: true });
      r.waiting.postMessage("prendre");
    }
    const suivreInstallation = (s) => s?.addEventListener("statechange", () => { if (s.state === "redundant" && !r.active) changer({ panne: true }); });
    suivreInstallation(r.installing);
  }).catch(() => changer({ panne: !navigator.serviceWorker.controller }));
})();
