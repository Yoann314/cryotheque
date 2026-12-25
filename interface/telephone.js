"use strict";
// Page « Téléphone » de l'ordinateur : ouvrir l'accès des téléphones du même réseau, montrer le code à scanner.

let suiviTelephones = null;
let telephonesOccupes = false;
let reseauTelephone = "";      // adresse choisie quand l'ordinateur est sur plusieurs réseaux

const aideReseauTelephone = () => h("details", { class: "aide-telephone" },
  h("summary", {}, "Ordinateur câblé, eduroam ou Wi-Fi d'invités ?"),
  h("p", {}, "Passez par le partage de connexion du téléphone. L'ordinateur garde son câble."),
  h("ol", {},
    h("li", {}, "Sur le téléphone, activez le partage de connexion."),
    h("li", {}, "Sur l'ordinateur, rejoignez le Wi-Fi de ce téléphone. Sans Wi-Fi, une clé USB Wi-Fi suffit."),
    h("li", {}, "Autorisez les téléphones ici, puis scannez le code.")),
  h("p", {}, "Les autres téléphones rejoignent le même partage. Demandez d'abord au service informatique si un ordinateur du réseau câblé peut s'y connecter."));

function configTelephones() {
  const zone = h("section", { class: "bloc page-carte page-telephones", id: "page-telephones" });
  remplirTelephones(zone);
  suivreTelephones();
  return h("div", { class: "page" }, pageReglage("Téléphone", "Cherchez, scannez, sortez et rangez des tubes depuis un téléphone, devant le congélateur. Rien à installer : tout s'ouvre dans son navigateur.", null, configTournee(), zone));
}

/** Tant que la page est affichée : qui est connecté, et l'accès est-il toujours ouvert ? */
async function suivreTelephones() {
  clearTimeout(suivreTelephones.minuteur);
  try { suiviTelephones = await appel("/api/telephone"); } catch { /* serveur occupé : on garde le dernier état */ }
  const zone = document.getElementById("page-telephones");
  if (!zone) return;
  if (!telephonesOccupes) remplirTelephones(zone);
  if (suiviTelephones?.ouvert) suivreTelephones.minuteur = setTimeout(suivreTelephones, 5000);
}

async function agirTelephones(action) {
  if (telephonesOccupes) return;
  telephonesOccupes = true;
  const zone = document.getElementById("page-telephones");
  zone?.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try { suiviTelephones = await appel("/api/telephone", { action }); }
  catch (e) { message(e.message, true); }
  finally {
    telephonesOccupes = false;
    suivreTelephones();
  }
}

function remplirTelephones(zone) {
  const s = suiviTelephones, cle = JSON.stringify([s, langueCryo]);
  if (zone.dataset.etat === cle) return;     // rien de neuf : le code à scanner ne clignote pas
  zone.dataset.etat = cle;
  const contenu = [h("h3", {}, "En direct, sur le même réseau")];
  if (!s) contenu.push(h("p", {}, "Chargement…"));
  else if (!s.possible) contenu.push(h("p", {}, s.raison === "demo"
    ? "Cette démo s'ouvre directement sur un téléphone : visitez la même adresse avec lui."
    : "L'accès des téléphones se règle sur l'ordinateur qui fait tourner Cryothèque."));
  else if (!s.ouvert) contenu.push(
    h("ul", { class: "etapes-telephone" },
      h("li", {}, "Le téléphone et l'ordinateur doivent être sur le même réseau : un Wi-Fi commun, ou le partage de connexion du téléphone."),
      h("li", {}, "Cryothèque reste ouverte sur l'ordinateur pendant l'usage."),
      h("li", {}, "Seules les personnes qui ont le code entrent. Il change à chaque ouverture.")),
    aideReseauTelephone(),
    h("div", { class: "actions" }, h("button", { class: "principal", onclick: () => agirTelephones("ouvrir") }, "Autoriser les téléphones")));
  else {
    const adresses = s.adresses || [];
    const choisie = adresses.includes(reseauTelephone) ? reseauTelephone : adresses[0];
    if (adresses.length > 1) contenu.push(h("div", { class: "reseaux-telephone", role: "group", "aria-label": traduire("Réseau du téléphone") },
      h("span", {}, "Réseau du téléphone"),
      adresses.map((a) => h("button", { type: "button", "aria-pressed": String(a === choisie), class: a === choisie ? "actif" : null,
        onclick: () => { reseauTelephone = a; zone.dataset.etat = ""; remplirTelephones(zone); } },
        texteBrut(new URL(a).hostname), a.startsWith("https://172.20.10.") ? [" · ", h("span", {}, "partage de l'iPhone")] : null))));
    contenu.push(adresses.length
      ? h("div", { class: "telephone-ouvert" },
        CryoCodes.svg(`${choisie}#code=${s.code}`),
        h("div", {},
          h("ol", { class: "etapes-telephone" },
            h("li", {}, "Scannez ce code avec l'appareil photo du téléphone, puis ouvrez le lien."),
            h("li", {}, "Le téléphone affiche un avertissement la première fois : le certificat vient de votre ordinateur, pas d'un organisme. Choisissez de continuer."),
            h("li", {}, "Écrivez votre nom : il signera vos actions dans l'historique.")),
          h("p", {}, "Sans appareil photo, tapez cette adresse :", " ", h("code", {}, texteBrut(choisie)),
            h("br"), "Code d'accès", " : ", h("code", { class: "code-telephone" }, texteBrut(s.code)))))
      : h("p", { class: "alerte-urgence" }, "L'ordinateur n'est plus relié à un réseau privé."),
      h("p", { role: "status" }, s.connectes?.length ? h("strong", {}, `${traduire("Connectés")} : `) : "Aucun téléphone connecté pour l'instant.",
        s.connectes?.length ? texteBrut(s.connectes.join(", ")) : null),
      h("details", { class: "aide-telephone" }, h("summary", {}, "La page ne s'ouvre pas sur le téléphone ?"),
        h("ul", {},
          h("li", {}, "Si l'ordinateur demande d'accepter les connexions entrantes, acceptez."),
          adresses.length > 1 ? h("li", {}, "Choisissez l'autre réseau proposé au-dessus du code.") : null,
          h("li", {}, "Un VPN sur l'un des deux appareils peut aussi bloquer l'accès."))),
      aideReseauTelephone(),
      h("div", { class: "actions" }, h("button", { onclick: () => agirTelephones("fermer") }, "Fermer l'accès")));
  }
  zone.replaceChildren(...contenu);
}
