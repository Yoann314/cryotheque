/* Le moteur tourne dans un « worker » : ses demandes passent-elles bien par le service hors ligne (service.js) ?
 * Un vieux navigateur garde les fichiers mais ne les lui donne pas ; mieux vaut le savoir avant de partir. */
fetch("controle-hors-ligne").then((r) => r.text()).then((t) => postMessage(t === "oui"), () => postMessage(false));
