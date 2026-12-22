"use strict";
/* Plan de boîte A4 : le bouton « Imprimer » de la feuille affichée à l'écran.
   Fichier à part, car la politique de sécurité interdit les scripts écrits dans la page. */
document.querySelector("[data-imprimer]")?.addEventListener("click", () => window.print());
