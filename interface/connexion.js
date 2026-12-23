"use strict";

// Page seule, avant toute connexion : ses quelques textes suivent la langue du téléphone.
const TEXTES_CONNEXION = {
  "Connexion · Cryothèque": ["Sign in · Cryothèque", "Anmeldung · Cryothèque", "Conexión · Cryothèque", "登录 · Cryothèque", "접속 · Cryothèque"],
  "Demandez le code d’accès à la personne qui a ouvert Cryothèque.": ["Ask the person who opened Cryothèque for the access code.", "Fragen Sie die Person, die Cryothèque geöffnet hat, nach dem Zugangscode.", "Pida el código de acceso a la persona que abrió Cryothèque.", "请向打开 Cryothèque 的人索取访问码。", "Cryothèque를 연 사람에게 접속 코드를 물어보세요."],
  "Code d’accès": ["Access code", "Zugangscode", "Código de acceso", "访问码", "접속 코드"],
  "Votre nom": ["Your name", "Ihr Name", "Su nombre", "您的姓名", "이름"],
  "Ouvrir l’inventaire": ["Open the inventory", "Inventar öffnen", "Abrir el inventario", "打开库存", "인벤토리 열기"],
  "Votre nom signe vos actions dans l’historique. Ce n’est pas un compte vérifié.": ["Your name signs your actions in the history. It is not a verified account.", "Ihr Name steht im Verlauf bei Ihren Aktionen. Es ist kein geprüftes Konto.", "Su nombre firma sus acciones en el historial. No es una cuenta verificada.", "您的姓名会在历史记录中标注您的操作，但并非经过验证的账户。", "이름은 기록에서 작업자로 표시되며, 확인된 계정은 아닙니다."],
  "Code ou nom invalide.": ["Invalid code or name.", "Code oder Name ungültig.", "Código o nombre no válido.", "访问码或姓名无效。", "코드 또는 이름이 올바르지 않습니다."],
  "Trop d'essais. Attendez cinq minutes.": ["Too many attempts. Wait five minutes.", "Zu viele Versuche. Warten Sie fünf Minuten.", "Demasiados intentos. Espere cinco minutos.", "尝试次数过多。请等待五分钟。", "시도 횟수가 너무 많습니다. 5분 동안 기다리세요."],
  "Connexion refusée.": ["Connection refused.", "Verbindung abgelehnt.", "Conexión rechazada.", "连接被拒绝。", "접속이 거부되었습니다."],
  "L’ordinateur ne répond pas. Cryothèque y est-elle encore ouverte ?": ["The computer is not responding. Is Cryothèque still open on it?", "Der Computer antwortet nicht. Ist Cryothèque dort noch geöffnet?", "El ordenador no responde. ¿Sigue Cryothèque abierta en él?", "电脑没有响应。Cryothèque 是否仍在该电脑上打开？", "컴퓨터가 응답하지 않습니다. 그 컴퓨터에서 Cryothèque가 열려 있나요?"],
};
let langueConnexion = navigator.language || "";
try { langueConnexion = localStorage.getItem("cryotheque-langue") || langueConnexion; } catch { /* stockage refusé */ }
langueConnexion = langueConnexion.slice(0, 2).toLowerCase();
const rangLangue = langueConnexion === "fr" ? -1 : Math.max(0, ["en", "de", "es", "zh", "ko"].indexOf(langueConnexion));
const texteConnexion = (source) => TEXTES_CONNEXION[source]?.[rangLangue] || source;
document.documentElement.lang = rangLangue < 0 ? "fr" : ["en", "de", "es", "zh", "ko"][rangLangue];
document.title = texteConnexion(document.title);
for (const element of document.querySelectorAll("[data-texte]")) element.textContent = texteConnexion(element.textContent);

const formulaireConnexion = document.getElementById("connexion");
const erreurConnexion = document.getElementById("erreur-connexion");

// Ouvert depuis le code QR de l'ordinateur : le code d'accès est après le # (jamais envoyé au serveur dans
// l'adresse). Il remplit le champ, puis disparaît de la barre d'adresse et de l'historique.
const codeRecu = new URLSearchParams(location.hash.slice(1)).get("code");
if (codeRecu) {
  formulaireConnexion.elements.code.value = codeRecu;
  document.getElementById("demander-code").hidden = true;
  history.replaceState(null, "", location.pathname);
}
try { formulaireConnexion.elements.nom.value ||= localStorage.getItem("cryotheque-nom-telephone") || ""; } catch { /* stockage refusé */ }
(codeRecu ? formulaireConnexion.elements.nom : formulaireConnexion.elements.code).focus();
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
    if (!reponse.ok) throw Object.assign(new Error(donnees.message || "Connexion refusée."), { recu: true });
    try { localStorage.setItem("cryotheque-nom-telephone", formulaireConnexion.elements.nom.value); } catch { /* stockage refusé */ }
    window.location.replace("/");
  } catch (erreur) {
    erreurConnexion.textContent = texteConnexion(erreur.recu ? erreur.message : "L’ordinateur ne répond pas. Cryothèque y est-elle encore ouverte ?");
    bouton.disabled = false;
  }
});
