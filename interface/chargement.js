/* Garde du chargement : si un fichier de la page n'arrive pas (réseau coupé, serveur occupé), la page se recharge
 * d'elle-même, deux fois au plus, puis le dit. Sans elle, l'écran restait vide ou attendait sans fin.
 * Chargé avant tous les autres scripts : rien d'autre n'est encore disponible ici. */
(() => {
  const CLE = "rechargements-de-page", ESSAIS = 2;
  const compte = (valeur) => { try { return valeur === undefined ? Number(sessionStorage.getItem(CLE)) || 0 : sessionStorage.setItem(CLE, valeur); } catch { return ESSAIS; } };
  const TEXTES = {
    fr: ["La page n'est pas arrivée en entier. Vérifiez la connexion.", "Réessayer"],
    en: ["The page did not load completely. Check the connection.", "Try again"],
    de: ["Die Seite wurde nicht vollständig geladen. Prüfen Sie die Verbindung.", "Erneut versuchen"],
    es: ["La página no se ha cargado por completo. Compruebe la conexión.", "Reintentar"],
    zh: ["页面未能完整加载。请检查网络连接。", "重试"],
    ko: ["페이지를 모두 불러오지 못했습니다. 연결을 확인하세요.", "다시 시도"],
  };
  const manquants = [];
  addEventListener("error", ({ target: x }) => {
    if (x instanceof HTMLScriptElement || (x instanceof HTMLLinkElement && x.rel === "stylesheet")) manquants.push(x.src || x.href);
  }, true);
  addEventListener("load", () => {
    if (!manquants.length) return compte(0);
    console.error("Fichiers non reçus :", manquants.join(", "));
    const n = compte();
    if (n < ESSAIS) { compte(n + 1); return setTimeout(() => location.reload(), 600 * (n + 1)); }
    const [texte, bouton] = TEXTES[(navigator.language || "en").slice(0, 2)] || TEXTES.en;
    const panneau = document.createElement("div"), geste = document.createElement("button");
    panneau.setAttribute("role", "alert");
    panneau.style.cssText = "position:fixed;inset:0;z-index:100001;display:grid;place-content:center;justify-items:center;gap:18px;"
      + "padding:24px;text-align:center;background:#eef3f8;color:#1d3550;font:16px/1.45 system-ui,sans-serif";
    geste.type = "button";
    geste.textContent = bouton;
    geste.style.cssText = "font:inherit;font-weight:600;padding:10px 20px;border:0;border-radius:12px;background:#1d5c96;color:#fff;cursor:pointer";
    geste.onclick = () => { compte(0); location.reload(); };
    panneau.append(texte, geste);
    document.body.append(panneau);
  });
})();
