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
const CryoSaisies = { debutAction() {}, relever: () => null, remettre() {} };
// Réponses telles que le serveur les envoie (programme/serveur.py, _api).
const refus = (erreur, details = []) => ({ erreur, message: erreur, details });
const jeton = "", clearTimeout = () => {}, vues = [], cache = { clear() {} };
const photosBoitesCache = cache, photosAppareilsCache = cache, dessiner = () => vues.push(etat.nom);
let etat = { nom: "avant", boites: {}, tubes: {}, revision: "r1" }, prevu;
class AbortController { abort() {} }
let reponses = [];
async function fetch(url, { body }) {
  const corps = JSON.parse(body);
  appels.push(corps.appliquer ? "ecrire" : "essai");
  const r = !corps.appliquer ? null : reponses.length > 1 ? reponses.shift() : reponses[0];
  const lu = r || (corps.appliquer ? { applique: true, valide: corps.apercu } : { effets: [], apercu: String(appels.length), etat: prevu });
  return { ok: !r, status: r ? 409 : 200, json: async () => lu };
}
"""


@unittest.skipUnless(MOTEUR, "aucun moteur JavaScript sur ce poste")
class EcrituresCroisees(unittest.TestCase):
    def jouer(self, reponses, action="renommer", apercu="undefined", prevu="undefined"):
        source = APP.read_text(encoding="utf-8")
        agir = re.search(r"const ESSAIS_ECRITURE.*?\nasync function executerAction.*?\n}\n", source, re.S)[0]
        appel = re.search(r"async function appel\(.*?\n}\n", source, re.S)[0]
        etats = re.search(r"const etatsRecus.*?\nconst etatConnu.*?\n", source, re.S)[0]
        script = (DECOR + etats + appel + agir + f"reponses = {reponses}; prevu = {prevu}; agir('{action}', {{}}, undefined, {apercu})"
                  ".then((r) => dire(JSON.stringify({ r, appels, messages, vues, etat })));")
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

    def test_conflit_sur_le_meme_tube_toujours_montre(self):
        vu = self.jouer("[refus('SOURCE_MODIFIEE', [{ tube: 'TU1' }])]")
        self.assertEqual(vu["appels"], ["essai", "ecrire"])
        self.assertTrue(vu["messages"][0][1])

    def test_abandon_apres_quelques_essais(self):
        vu = self.jouer("[refus('VERROUILLE')]")
        self.assertEqual(vu["appels"].count("ecrire"), 8)
        self.assertEqual(vu["messages"], [["VERROUILLE", True]])

    def test_jamais_seul_pour_annuler_ou_un_apercu_valide(self):
        for options in (dict(action="annuler"), dict(apercu="'1'")):
            with self.subTest(options):
                self.assertEqual(self.jouer("[refus('SOURCE_MODIFIEE')]", **options)["appels"], ["essai", "ecrire"])


if __name__ == "__main__":
    unittest.main()
