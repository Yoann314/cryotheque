"use strict";

const formulaireConnexion = document.getElementById("connexion");
const erreurConnexion = document.getElementById("erreur-connexion");
formulaireConnexion.addEventListener("submit", async (event) => {
  event.preventDefault();
  const bouton = formulaireConnexion.querySelector("button[type=submit]");
  bouton.disabled = true;
  erreurConnexion.textContent = "";
  try {
    const reponse = await fetch("/api/connexion", {
      method: "POST",
      mode: "same-origin",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code: formulaireConnexion.elements.code.value,
        nom: formulaireConnexion.elements.nom.value,
      }),
    });
    const donnees = await reponse.json();
    if (!reponse.ok) throw new Error(donnees.message || "Connexion refusée.");
    window.location.replace("/");
  } catch (erreur) {
    erreurConnexion.textContent = erreur.message || "Le serveur ne répond pas.";
    bouton.disabled = false;
  }
});
