/* Démonstration en ligne : les demandes que l'interface adresse d'ordinaire au programme partent ici vers
 * un « worker » du navigateur, où tourne le même programme. Rien ne quitte le poste du visiteur.
 * La page de tournée (tournee-poche.js) s'en sert aussi, avec l'inventaire que le téléphone a en poche.
 * Chargé avant tous les autres scripts de la page.
 */
(() => {
  const anglais = !(navigator.language || "fr").toLowerCase().startsWith("fr");
  const dire = (fr, en) => (anglais ? en : fr);
  const ACCUEIL = 2000;   // le logo d'accueil reste au moins deux secondes, même si tout est prêt avant
  const tournee = window.CryoTournee;
  // Rien en poche : la page montre comment recevoir une tournée, et ses demandes attendent.
  const moteur = tournee && !tournee.fiche ? { postMessage() {} } : new Worker(tournee ? "tournee-moteur.js" : "demo-moteur.js", { type: "module" });
  const attentes = new Map(), interrompus = tournee?.fiche ? tournee.gestes() : [];
  if (interrompus.length) moteur.postMessage({ refaire: interrompus });
  let numero = 0, pret = false, voile, message, derniere = { etape: "moteur" };

  moteur.onmessage = ({ data }) => {
    if (data.etape) return avancer(data);
    if ("mouvements" in data) return tournee.noter(data.mouvements);
    if (data.refaits) return tournee.reprendre(data);
    const suite = attentes.get(data.id);
    attentes.delete(data.id);
    if (!pret) { pret = true; leverVoile(); }
    if (data.panne) console.error("Démonstration :", data.panne);
    suite?.(new Response([204, 304].includes(data.statut) ? null : data.corps, { status: data.statut, headers: data.entetes }), data.garde);
  };
  moteur.onerror = () => avancer({ etape: "echec" });
  const leverVoile = () => setTimeout(() => voile?.remove(), Math.max(0, ACCUEIL - performance.now()));

  function avancer({ etape, detail }) {
    derniere = { etape, detail };   // la page n'est peut-être pas encore dessinée
    const textes = {
      moteur: dire("Chargement du programme (une dizaine de Mo la première fois)…", "Loading the program (about 10 MB the first time)…"),
      inventaire: tournee ? dire("Ouverture de votre inventaire…", "Opening your inventory…") : dire("Ouverture du laboratoire de démonstration…", "Opening the demo lab…"),
      echec: tournee ? dire("La tournée n'a pas pu s'ouvrir. Vos mouvements sont gardés dans ce téléphone.", "The round could not open. Your movements are kept on this phone.") : dire("La démonstration n'a pas pu démarrer. Vérifiez la connexion, ou essayez avec un navigateur récent ou un ordinateur.",
        "The demo could not start. Check your connection, or try a recent browser or a computer."),
    };
    if (message) message.textContent = textes[etape];
    if (etape !== "echec") return;
    console.error("Démonstration :", detail || "");
    if (!voile || voile.classList.contains("echec")) return;
    voile.classList.add("echec");
    voile.append(Object.assign(document.createElement("button"), { type: "button", textContent: dire("Réessayer", "Try again"),
      onclick: () => location.reload() }));
    if (tournee?.mouvements) voile.append(Object.assign(document.createElement("button"), { type: "button",
      textContent: dire("Rapporter les mouvements", "Send the movements back"), onclick: () => window.rapporterTournee() }));
  }

  /** Deux collègues inventés, pour montrer qui regarde ou modifie quoi. Personne d'autre n'est dans cette page. */
  function collegues() {
    if (typeof etat === "undefined" || !etat || tournee) return [];
    const boites = Object.values(etat.boites).filter((b) => b.adresse), froid = etat.appareils.find((a) => /80/.test(`${a.nom}${a.temperature}`));
    const b = boites.filter((x) => x.appareil === froid?.id)[2], autre = etat.appareils.find((a) => a !== froid);
    return [b && { nom: "Alice Martin", appareil: b.appareil, boite: b.id, modifie: true },
      autre && { nom: "Bruno", appareil: autre.id, boite: "", modifie: false }].filter(Boolean);
  }

  const reseau = window.fetch.bind(window);
  window.fetch = async (cible, options = {}) => {
    const url = new URL(cible instanceof Request ? cible.url : cible, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/")) return reseau(cible, options);
    if (url.pathname === "/api/battement") return new Response(JSON.stringify({ autres: collegues() }), { headers: { "Content-Type": "application/json" } });
    const corps = options.body ?? "", geste = tournee && url.pathname === "/api/action" && JSON.parse(corps).appliquer;
    if (geste) tournee.commencer(corps);
    // Le délai limite de l'interface (options.signal) est ignoré : ici, un calcul long n'est pas une panne.
    return new Promise((resoudre) => {
      attentes.set(++numero, (reponse, garde) => { if (geste && garde) tournee.finir(corps); resoudre(reponse); });
      moteur.postMessage({ id: numero, methode: options.method || "GET", chemin: url.pathname + url.search,
        entetes: Object.fromEntries(new Headers(options.headers || {})), corps });
    });
  };
  navigator.sendBeacon = () => true;

  // Le plan A4 s'ouvre dans un onglet : on l'ouvre au clic, puis on y écrit la page une fois prête.
  const ouvrir = window.open.bind(window);
  window.open = (url, ...reste) => {
    if (!String(url).startsWith("/api/")) return ouvrir(url, ...reste);
    const onglet = ouvrir("", "_blank");
    window.fetch(url).then((r) => r.text()).then((page) => { onglet?.document.write(page); onglet?.document.close(); });
    return onglet;
  };

  document.addEventListener("DOMContentLoaded", () => {
    if (tournee && !tournee.fiche) return;
    const style = document.createElement("style");
    style.textContent = `
      #demo-voile { position: fixed; inset: 0; z-index: 100000; display: grid; place-content: center; justify-items: center;
        gap: 18px; padding: 24px; text-align: center; background: #eef3f8; color: #1d3550; font: 16px/1.45 system-ui, sans-serif; }
      #demo-voile img { width: 112px; height: 112px; }
      #demo-voile strong { font-size: 26px; }
      #demo-voile p { margin: 0; max-width: 46ch; }
      #demo-voile i { width: 180px; height: 4px; border-radius: 2px; overflow: hidden; background: #cddaE7; }
      #demo-voile i::after { content: ""; display: block; width: 40%; height: 100%; background: #2f74b5; animation: demo-attente 1.4s ease-in-out infinite alternate; }
      #demo-voile.echec i { display: none; }
      #demo-voile button { font: inherit; font-weight: 600; padding: 10px 20px; border: 0; border-radius: 12px; background: #1d5c96; color: #fff; }
      @keyframes demo-attente { to { transform: translateX(150%); } }
      @media (prefers-reduced-motion: reduce) { #demo-voile i::after { animation: none; width: 100%; } }
      @media print { #demo-voile { display: none; } }`;
    document.head.append(style);
    {
      voile = document.createElement("div");
      voile.id = "demo-voile";
      voile.setAttribute("role", "status");
      const logo = Object.assign(new Image(), { src: "logo.png", alt: "" });
      const titre = Object.assign(document.createElement("strong"), { textContent: tournee ? tournee.fiche.nom : dire("Cryothèque, démonstration", "Cryothèque demo") });
      message = document.createElement("p");
      voile.append(logo, titre, document.createElement("i"), message);
      document.body.append(voile);
      avancer(derniere);
      if (pret) leverVoile();   // le programme, déjà gardé par le navigateur, a répondu avant que la page soit construite
    }
  });
})();
