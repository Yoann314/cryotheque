/* Palettes d'interface de Cryothèque : couleurs de l'interface 2D, fond de la 3D et jeu de
 * couleurs de bouchons conseillé. Chaque palette respecte le contraste WCAG AA (4,5:1) pour le
 * texte courant, le texte secondaire et les boutons ; la page palettes.html le recalcule.
 *
 * Le thème (Clair / Sombre / Système) règle la luminosité ; la palette ne règle que les couleurs :
 * chacune existe donc dans les deux modes. « Cryotech », tirée du logo, est l'apparence de départ ; le thème de départ suit l'ordinateur.
 */
(function () {
  "use strict";
  const CLE = "cryotheque-palette-interface", CLE_THEME = "cryotheque-theme", CLE_CRYOTECH = "cryotheque-palette-cryotech";

  // Couleurs de bouchons : mêmes valeurs que les palettes visuelles de Configuration.xlsx.
  const BOUCHONS = {
    "Cryotech": ["#4A9BEF", "#A9D6FB", "#2459C4", "#A89DF5", "#35B5C4", "#182C7A", "#6F52CC", "#E79CCB"],
    "Okabe-Ito": ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000"],
    "Sobre": ["#8DA0B3", "#A3B899", "#D8C9A3", "#D2A6A6", "#B3A8C9", "#B0B0B0"],
    "Vive": ["#E6194B", "#3CB44B", "#FFE119", "#4363D8", "#F58231", "#911EB4", "#42D4F4", "#F032E6"],
  };

  const PALETTES = [
    { id: "cryotech", nom: "Cryotech", recommandee: true, verre: true, bouchons: "Cryotech",
      description: "Les bleus du logo : glace claire le jour, nuit bleue le soir.",
      modes: {
        clair: { "--fond": "#eef5fd", "--carte": "#ffffff", "--encre": "#0c1a45", "--gris": "#4c5d88",
          "--trait": "#bfd2ee", "--accent": "#2459c4", "--accent-encre": "#ffffff", "--libre": "#ffffff",
          "--boite": "#dbe8fb", "--alerte": "#fff3d1", "--danger": "#b42318", "--surbrillance": "#d97706",
          fond3d: ["#f7fbfe", "#e0ecfb", "#bcd3f4"] },
        sombre: { "--fond": "#030b31", "--carte": "#0b1a4c", "--encre": "#eaf2ff", "--gris": "#a4b7e2",
          "--trait": "#29407f", "--accent": "#8ac3f7", "--accent-encre": "#030b31", "--libre": "#0b1a4c",
          "--boite": "#c7daf8", "--alerte": "#3a3014", "--danger": "#fca5a5", "--surbrillance": "#fbbf24",
          fond3d: ["#1f3a86", "#030b31"] },
      } },
    { id: "givre", nom: "Chambre froide", verre: true, bouchons: "Okabe-Ito",
      description: "Verre givré et reflets de glace : l'ambiance d'une chambre froide.",
      modes: {
        clair: { "--fond": "#eaf3f8", "--carte": "#ffffff", "--encre": "#0f2433", "--gris": "#4f6575",
          "--trait": "#bfd3df", "--accent": "#0b6a85", "--accent-encre": "#ffffff", "--libre": "#ffffff",
          "--boite": "#dfeaf1", "--alerte": "#fff3d1", "--danger": "#b42318", "--surbrillance": "#d97706",
          fond3d: ["#f8fcff", "#dfecf4", "#bfd6e3"] },
        sombre: { "--fond": "#07111d", "--carte": "#0f1e2e", "--encre": "#e9f4fb", "--gris": "#9db2c2",
          "--trait": "#24405a", "--accent": "#8be9ff", "--accent-encre": "#07111d", "--libre": "#0f1e2e",
          "--boite": "#c9dbe6", "--alerte": "#3a3014", "--danger": "#fca5a5", "--surbrillance": "#fbbf24",
          fond3d: ["#23425c", "#07111d"] },
      } },
    { id: "laboratoire", nom: "Laboratoire", bouchons: "Okabe-Ito",
      description: "Bleu-vert de paillasse, fonds neutres légèrement froids.",
      modes: {
        clair: { "--fond": "#eef3f4", "--carte": "#ffffff", "--encre": "#17252e", "--gris": "#52626b",
          "--trait": "#c3d0d5", "--accent": "#0f6e73", "--accent-encre": "#ffffff", "--libre": "#ffffff",
          "--boite": "#e3eaec", "--alerte": "#fff3d1", "--danger": "#b42318", "--surbrillance": "#d97706",
          fond3d: ["#f7fbfb", "#e1ecee", "#c6d7db"] },
        sombre: { "--fond": "#0e1a1f", "--carte": "#16252b", "--encre": "#e4eef0", "--gris": "#98aab1",
          "--trait": "#2c4148", "--accent": "#4fc3c0", "--accent-encre": "#062024", "--libre": "#16252b",
          "--boite": "#c9d6da", "--alerte": "#3b3214", "--danger": "#f97066", "--surbrillance": "#f5a524",
          fond3d: ["#34525a", "#0c181c"] },
      } },
    { id: "contraste", nom: "Contrasté", bouchons: "Vive",
      description: "Noir et blanc, traits marqués : pour la basse vision ou un écran en plein soleil.",
      modes: {
        clair: { "--fond": "#ffffff", "--carte": "#ffffff", "--encre": "#000000", "--gris": "#3d3d3d",
          "--trait": "#1a1a1a", "--accent": "#0040a8", "--accent-encre": "#ffffff", "--libre": "#ffffff",
          "--boite": "#e6e6e6", "--alerte": "#fff1a8", "--danger": "#a00000", "--surbrillance": "#b35900",
          fond3d: ["#ffffff", "#f0f0f0", "#d6d6d6"] },
        sombre: { "--fond": "#000000", "--carte": "#0b0b0b", "--encre": "#ffffff", "--gris": "#d0d0d0",
          "--trait": "#d8d8d8", "--accent": "#ffd400", "--accent-encre": "#000000", "--libre": "#0b0b0b",
          "--boite": "#f0f0f0", "--alerte": "#3d3300", "--danger": "#ff9a9a", "--surbrillance": "#ffd400",
          fond3d: ["#3a3a3a", "#000000"] },
      } },
    { id: "pastel", nom: "Pastel", bouchons: "Sobre",
      description: "Lavande et tons doux ; bouchons sobres pour un plan calme.",
      modes: {
        clair: { "--fond": "#f7f4fb", "--carte": "#fffdfd", "--encre": "#2e2a3a", "--gris": "#625c70",
          "--trait": "#ddd3ea", "--accent": "#6b4fa3", "--accent-encre": "#ffffff", "--libre": "#ffffff",
          "--boite": "#ece6f4", "--alerte": "#fdf1d8", "--danger": "#b4364a", "--surbrillance": "#d48a1e",
          fond3d: ["#fdfbff", "#ece4f6", "#d6cbe6"] },
        sombre: { "--fond": "#1a1622", "--carte": "#251f30", "--encre": "#efe9f7", "--gris": "#b3a9c4",
          "--trait": "#41384f", "--accent": "#c3a6f2", "--accent-encre": "#1d1230", "--libre": "#251f30",
          "--boite": "#d8cfe6", "--alerte": "#3b3018", "--danger": "#ff9aa8", "--surbrillance": "#f0b45a",
          fond3d: ["#4a3f5e", "#15111c"] },
      } },
    { id: "nuit", nom: "Ambre", bouchons: "Okabe-Ito",
      description: "Tons chauds, peu de bleu : reposant, surtout la nuit en thème sombre.",
      modes: {
        clair: { "--fond": "#faf5ec", "--carte": "#fffdf8", "--encre": "#33281a", "--gris": "#6b5c47",
          "--trait": "#e0d3bd", "--accent": "#8a5a12", "--accent-encre": "#ffffff", "--libre": "#fffdf8",
          "--boite": "#efe6d5", "--alerte": "#fdebc4", "--danger": "#a8321f", "--surbrillance": "#c77700",
          fond3d: ["#fffaf0", "#f0e6d3", "#d9c9ad"] },
        sombre: { "--fond": "#17140f", "--carte": "#221d16", "--encre": "#f1e6d4", "--gris": "#b5a68f",
          "--trait": "#3d3427", "--accent": "#e0a85a", "--accent-encre": "#1b1307", "--libre": "#221d16",
          "--boite": "#d9cbb2", "--alerte": "#3d3015", "--danger": "#ff8a7a", "--surbrillance": "#ffb547",
          fond3d: ["#4a3d2c", "#14110c"] },
      } },
  ];
  const DEFAUT = "cryotech";
  const VARIABLES = ["--fond", "--carte", "--encre", "--gris", "--trait", "--accent", "--accent-encre", "--libre",
    "--boite", "--alerte", "--danger", "--surbrillance"];

  function luminance(hex) {
    const v = hex.replace("#", "");
    return [0, 2, 4].map((i) => parseInt(v.slice(i, i + 2), 16) / 255)
      .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
      .reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
  }
  /** Rapport de contraste WCAG 2 entre deux couleurs #rrggbb (1 à 21). */
  function contraste(a, b) {
    const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  }

  function lire() {
    try { return localStorage.getItem(CLE) || DEFAUT; } catch { return DEFAUT; }
  }
  function palette(id = lire()) { return PALETTES.find((p) => p.id === id) || PALETTES.find((p) => p.id === DEFAUT); }

  // « Clair » et « Sombre » ont été des palettes : ce sont des thèmes. On garde le choix de la personne.
  try {
    const ancien = localStorage.getItem(CLE);
    if (ancien === "clair" || ancien === "sombre") {
      localStorage.setItem(CLE, "laboratoire");
      localStorage.setItem(CLE_THEME, ancien);
    }
    // « Chambre froide » était la palette par défaut : elle laisse une seule fois la place à Cryotech.
    if (!localStorage.getItem(CLE_CRYOTECH)) {
      if (ancien === "givre") localStorage.setItem(CLE, DEFAUT);
      localStorage.setItem(CLE_CRYOTECH, "1");
    }
  } catch { /* stockage indisponible */ }

  /** Luminosité demandée par le thème (Clair / Sombre / Système) : elle vaut pour toutes les palettes. */
  function modeActif() {
    let t = document.documentElement.dataset.themeChoisi;
    try { t ||= localStorage.getItem(CLE_THEME); } catch { /* stockage indisponible */ }
    if (t === "clair" || t === "sombre") return t;
    return matchMedia("(prefers-color-scheme: dark)").matches ? "sombre" : "clair";      // sans choix : comme l'ordinateur
  }
  function couleurs(p = palette(), mode = modeActif()) { return p.modes[mode]; }

  /** Le logo a deux versions : flocon bleu profond sur fond clair, flocon de glace sur fond sombre. */
  function logo(mode = modeActif()) {
    for (const img of document.querySelectorAll("img.logo")) img.src = mode === "sombre" ? "logo-sombre.png" : "logo.png";
  }

  /** Pose les variables CSS de la palette, dans la luminosité du thème. */
  function appliquer() {
    const p = palette(), mode = modeActif(), c = couleurs(p, mode);
    const racine = document.documentElement;
    racine.dataset.palette = p.id;
    racine.toggleAttribute("data-verre", Boolean(p.verre));   // habillage de verre givré (style.css)
    logo(mode);
    racine.dataset.theme = mode;
    for (const cible of [racine, document.body].filter(Boolean))
      for (const v of VARIABLES) cible.style.setProperty(v, c[v]);
    racine.style.colorScheme = mode === "sombre" ? "dark" : "light";
    return p;
  }

  function choisir(id) {
    try { localStorage.setItem(CLE, palette(id).id); } catch { /* stockage indisponible */ }
    window.dispatchEvent(new CustomEvent("cryo-palette", { detail: appliquer() }));
  }

  /** Le thème a changé, pas la palette : la 3D et les vignettes se redessinent, les bouchons ne bougent pas. */
  function changerTheme() {
    appliquer();
    window.dispatchEvent(new CustomEvent("cryo-palette", { detail: {} }));
  }

  window.CryoPalettes = {
    liste: PALETTES, bouchons: BOUCHONS, defaut: DEFAUT, variables: VARIABLES,
    actuelle: () => palette(), modeActif, couleurs, contraste, appliquer, choisir, changerTheme,
    /** Dégradé du fond de la 3D pour la palette et le mode actifs. */
    fond3d: () => couleurs().fond3d,
  };
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", changerTheme);
  appliquer();
})();
