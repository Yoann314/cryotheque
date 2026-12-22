"use strict";

/* Les préférences et la file hors ligne sont propres à un inventaire et à son utilisateur. */
(() => {
  const inventaire = document.querySelector('meta[name="inventaire"]')?.content || "";
  const utilisateur = document.querySelector('meta[name="contexte-utilisateur"]')?.content || "";
  const contexteValide = Boolean(inventaire && utilisateur && !inventaire.includes("__")
    && !utilisateur.includes("__"));
  const aleatoire = globalThis.crypto?.randomUUID?.()
    || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
  const prefixe = contexteValide
    ? `cryotheque@${encodeURIComponent(inventaire)}@${encodeURIComponent(utilisateur)}@`
    : `cryotheque@portee-indisponible@${aleatoire}@`;
  const prototype = Storage.prototype;
  const originaux = {};
  for (const nom of ["getItem", "setItem", "removeItem"]) {
    const original = prototype[nom];
    originaux[nom] = original;
    Object.defineProperty(prototype, nom, {
      configurable: true,
      writable: true,
      value: function (cle, valeur) {
        const cleTexte = String(cle);
        const cleScopee = this === window.localStorage && cleTexte.startsWith("cryotheque-")
          ? prefixe + cleTexte : cleTexte;
        return original.call(this, cleScopee, valeur);
      },
    });
  }
  const effacer = prototype.clear;
  Object.defineProperty(prototype, "clear", {
    configurable: true,
    writable: true,
    value: function () {
      if (this !== window.localStorage) return effacer.call(this);
      const cles = [];
      for (let i = 0; i < this.length; i++) {
        const cle = this.key(i);
        if (cle?.startsWith(prefixe)) cles.push(cle);
      }
      for (const cle of cles) originaux.removeItem.call(this, cle);
    },
  });

  const cleUnite = "cryotheque-temperature-unit";
  const unite = () => storage().getItem(cleUnite) === "F" ? "F" : "C";
  const storage = () => window.localStorage;
  // Comme Decimal.ROUND_HALF_UP côté Excel, y compris les demi-dixièmes négatifs.
  const dixieme = (n) => Math.sign(n) * Math.round(Math.abs(n) * 10 + Number.EPSILON * Math.max(1000, Math.abs(n) * 10)) / 10;
  const decimal = (n, langue) => {
    const arrondi = dixieme(n);
    const texte = Object.is(arrondi, -0) ? "0" : String(arrondi);
    return langue === "fr" ? texte.replace(".", ",") : texte;
  };
  const afficherSimple = (temperature, langue = "fr", uniteAffichee = unite()) => {
    const texte = String(temperature ?? "");
    if (uniteAffichee !== "F") return texte;
    const trouve = texte.match(/((?:[+\-−]\s*)?\d+(?:[.,]\d+)?)\s*°\s*C\b/i)
      || texte.match(/^((?:[+\-−]\s*)?\d+(?:[.,]\d+)?)(?:\s*C\b|$)/i);
    if (!trouve) return texte;
    const celsius = Number(trouve[1].replace("−", "-").replace(/\s/g, "").replace(",", "."));
    if (!Number.isFinite(celsius)) return texte;
    const fahrenheit = celsius * 9 / 5 + 32;
    const valeur = trouve[1].trim().startsWith("+") && fahrenheit >= 0
      ? `+${decimal(fahrenheit, langue)}` : decimal(fahrenheit, langue);
    return texte.replace(trouve[0], `${valeur} °F`);
  };
  const versCelsiusSimple = (saisie, uniteSaisie = unite()) => {
    const texte = String(saisie ?? "").trim();
    const trouve = texte.match(/^([+\-−]?\s*\d+(?:[.,]\d+)?)\s*((?:°\s*)?[CF]\b)?(.*)$/i);
    if (!trouve) return texte;
    const explicite = trouve[2]?.toUpperCase().replace("°", "").trim() || "";
    if (explicite === "C" || (!explicite && uniteSaisie !== "F")) return texte;
    const fahrenheit = Number(trouve[1].replace("−", "-").replace(/\s/g, "").replace(",", "."));
    if (!Number.isFinite(fahrenheit)) return texte;
    const celsius = dixieme((fahrenheit - 32) * 5 / 9);
    const valeur = trouve[1].trim().startsWith("+") && celsius >= 0 ? `+${celsius}` : String(celsius);
    return `${valeur} °C${trouve[3]}`;
  };
  const afficher = (temperature, langue = "fr", uniteAffichee = unite()) => {
    const texte = String(temperature ?? "");
    if (uniteAffichee !== "F") return texte;
    const explicite = /(?:[+\-−]\s*)?\d+(?:[.,]\d+)?\s*°\s*C\b/gi;
    return explicite.test(texte)
      ? texte.replace(explicite, (valeur) => afficherSimple(valeur, langue, uniteAffichee))
      : afficherSimple(texte, langue, uniteAffichee);
  };
  const versCelsius = (saisie, uniteSaisie = unite()) => {
    const texte = String(saisie ?? "").trim();
    const explicite = /(?:[+\-−]\s*)?\d+(?:[.,]\d+)?\s*°\s*F\b/gi;
    return explicite.test(texte)
      ? texte.replace(explicite, (valeur) => versCelsiusSimple(valeur, "F"))
      : versCelsiusSimple(texte, uniteSaisie);
  };
  window.CryoTemperature = Object.freeze({ unite, afficher, versCelsius });
})();
