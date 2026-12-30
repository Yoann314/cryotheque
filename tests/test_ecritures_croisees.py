"""Deux personnes qui enregistrent au même instant : la demande repart seule, sauf conflit réel."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

APP = Path(__file__).resolve().parents[1] / "interface" / "app.js"
JSC = Path("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc")
MOTEUR = shutil.which("node") or (str(JSC) if JSC.exists() else None)

DECOR = """
const actionsEnAttente = [], ui = {}, window = { location: { replace() {} } }, appels = [], messages = [];
const dire = typeof print === "function" ? print : console.log;
const setTimeout = (suite, delai) => { if (delai < 15000) suite(); };
const nouveauIdOperationClient = () => "id", traduire = (t) => t, decrire = () => "";
const message = (texte, erreur) => messages.push([texte, !!erreur]), charger = async () => {}, confirmer = async () => false;
const mettreEnAttente = () => {}, enregistrerFileEnAttente = () => {};
const CryoSaisies = { debutAction() {}, relever: () => null, remettre() {}, geste: () => bouton };
const fleche = { disabled: true }, $ = () => fleche; let surTelephone = false; const enTelephone = () => surTelephone;
const temoin = {}, performance = { now: () => Date.now() };
const CryoEcritures = { partie() {
  Object.assign(temoin, { className: "en-cours", textContent: "" });
  return (faite) => Object.assign(temoin, { className: "", textContent: faite ? "Enregistré" : "" });
} };
const bouton = { disabled: false, closest: () => bouton, setAttribute() {}, removeAttribute() {} };
// Réponses telles que le serveur les envoie (programme/serveur.py, _api).
const refus = (erreur, details = []) => ({ erreur, message: erreur, details });
const jeton = "", clearTimeout = () => {}, vues = [], cache = { clear() {} };
const photosBoitesCache = cache, photosAppareilsCache = cache, dessiner = () => vues.push(etat.nom);
const avecGestesMontres = (e) => e;
let etat = { nom: "avant", boites: {}, tubes: {}, revision: "r1" }, prevu;
class AbortController { abort() {} }
let reponses = [], recu = false, retenue = null;
async function fetch(url, { body }) {
  const corps = JSON.parse(body);
  if (corps.recu) return { ok: true, status: 200, json: async () => ({ applique: recu }) };
  if (corps.appliquer && retenue) await retenue;
  appels.push(corps.appliquer ? "ecrire" : "essai");
  const r = !corps.appliquer ? null : reponses.length > 1 ? reponses.shift() : reponses[0];
  const lu = r || (corps.appliquer ? { applique: true, valide: corps.apercu } : { effets: [], apercu: String(appels.length), etat: prevu });
  return { ok: !r, status: r ? 409 : 200, json: async () => lu };
}
"""


@unittest.skipUnless(MOTEUR, "aucun moteur JavaScript sur ce poste")
class EcrituresCroisees(unittest.TestCase):
    def jouer(self, reponses, action="renommer", apercu="undefined", prevu="undefined", avant=""):
        source = APP.read_text(encoding="utf-8")
        agir = re.search(r"const ESSAIS_ECRITURE.*?\nasync function dejaEnregistree.*?\n}\n", source, re.S)[0]
        appel = re.search(r"async function appel\(.*?\n}\n", source, re.S)[0]
        etats = re.search(r"const etatsRecus.*?\nconst etatConnu.*?\n", source, re.S)[0]
        script = (DECOR + "let lacher; " + etats + appel + agir + f"reponses = {reponses}; prevu = {prevu}; {avant}; agir('{action}', {{}}, undefined, {apercu})"
                  ".then(async (r) => { const main = { ferme: temoin.className, gris: bouton.disabled, fleche: fleche.disabled }; lacher?.();"
                  " while (actionsEnCours) await null; Object.assign(main, { fin: temoin.textContent }); return [r, main]; })"
                  ".then(([r, main]) => dire(JSON.stringify({ r, main, appels, messages, vues, etat })));")
        p = subprocess.run([MOTEUR, "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return json.loads(p.stdout)

    def test_repart_de_l_etat_a_jour(self):
        vu = self.jouer("[refus('SOURCE_MODIFIEE'), refus('VERROUILLE'), null]")
        self.assertEqual(vu["appels"], ["essai", "ecrire"] * 3)
        self.assertEqual(vu["r"]["valide"], "5")  # l'aperçu du dernier essai, pas celui du premier
        self.assertEqual([m for m in vu["messages"] if m[1]], [])

    def test_resultat_montre_avant_l_ecriture_et_repris_en_cas_d_echec(self):
        prevu = "{ nom: 'après', boites: {}, tubes: {}, revision: 'aperçu' }"
        vu = self.jouer("[null]", prevu=prevu)
        self.assertEqual(vu["vues"], ["après"])
        self.assertEqual(vu["etat"]["revision"], "r1")   # celle du poste, jusqu'à la relecture
        vu = self.jouer("[refus('SOURCE_MODIFIEE'), null]", prevu=prevu)
        self.assertEqual(vu["vues"], ["après", "avant", "après"])

    def test_rend_la_main_avant_la_fin_de_l_ecriture(self):
        prevu = "{ nom: 'après', boites: {}, tubes: {}, revision: 'aperçu' }"
        vu = self.jouer("[null]", prevu=prevu, avant="retenue = new Promise((s) => { lacher = s; })")
        self.assertEqual(vu["main"]["ferme"], "en-cours")   # la fenêtre peut se fermer, l'écriture n'est pas finie
        self.assertFalse(vu["main"]["gris"])
        self.assertTrue(vu["r"]["applique"])
        self.assertEqual(vu["appels"], ["essai", "ecrire"])

    def test_la_fleche_annuler_s_allume_des_le_geste(self):
        vu = self.jouer("[null]", prevu="{ nom: 'après', boites: {}, tubes: {} }",
                        avant="fleche.disabled = true; retenue = new Promise((s) => { lacher = s; })")
        self.assertFalse(vu["main"]["fleche"])          # l'écriture n'est pas finie, on peut déjà revenir en arrière

    def test_au_telephone_un_retour_visible_se_passe_de_phrase(self):
        prevu = "{ nom: 'après', boites: { B1: { id: 'B1', appareil: 'AP1' } }, tubes: {} }"
        for telephone, objet, phrase in ((True, "B1", False), (True, "B9", True), (False, "B1", True)):
            with self.subTest(telephone=telephone, objet=objet):
                avant = f"surTelephone = {json.dumps(telephone)}; ui.appareil = 'AP1'; etat.boites = {{ B1: {{ id: 'B1', appareil: 'AP1' }} }};" \
                    f"const vrai = fetch; fetch = async (u, o) => {{ const r = await vrai(u, o); const j = await r.json(); return {{ ...r, json: async () => ({{ ...j, effets: [{{ objet: '{objet}' }}] }}) }}; }}"
                vu = self.jouer("[null]", action="annuler", prevu=prevu, avant=avant)
                self.assertEqual(any("annulée" in m[0] for m in vu["messages"]), phrase)

    def test_deja_ecrit_malgre_une_reponse_perdue(self):
        vu = self.jouer("[refus('VERROUILLE')]", avant="recu = true")
        self.assertEqual(vu["appels"], ["essai", "ecrire"])     # jamais envoyé deux fois
        self.assertTrue(vu["r"]["applique"])
        self.assertEqual([m for m in vu["messages"] if m[1]], [])

    def test_conflit_sur_le_meme_tube_toujours_montre(self):
        vu = self.jouer("[refus('SOURCE_MODIFIEE', [{ tube: 'TU1' }])]")
        self.assertEqual(vu["appels"], ["essai", "ecrire"])
        self.assertTrue(vu["messages"][0][1])

    def test_abandon_apres_quelques_essais(self):
        vu = self.jouer("[refus('VERROUILLE')]")
        self.assertEqual(vu["appels"].count("ecrire"), 8)
        self.assertEqual(vu["messages"], [["VERROUILLE", True]])

    def test_annuler_attend_que_le_geste_vise_soit_accepte(self):
        avant = ("let libre; retenue = new Promise((s) => { libre = s; }); agir('renommer', {});"
                 " (async () => { for (let k = 0; k < 200; k++) await null; appels.push('accepté'); retenue = null; libre(); })()")
        r = self.jouer("[null]", action="annuler", prevu="{ nom: 'après', boites: {}, tubes: {}, revision: 'r2' }", avant=avant)
        self.assertEqual(r["appels"], ["essai", "accepté", "ecrire", "essai", "ecrire"])

    def test_jamais_seul_pour_annuler_ou_un_apercu_valide(self):
        for options in (dict(action="annuler"), dict(apercu="'1'")):
            with self.subTest(options):
                self.assertEqual(self.jouer("[refus('SOURCE_MODIFIEE')]", **options)["appels"], ["essai", "ecrire"])


if __name__ == "__main__":
    unittest.main()
