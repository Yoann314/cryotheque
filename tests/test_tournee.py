"""Une tournée sans réseau : le téléphone travaille sur sa copie, l'ordinateur refait ses mouvements au retour."""
import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from modeles.generateur.modele import microtubes
from programme import api, application, lecture_rapide, metier, sauvegarde, tournee
from programme.erreurs import Erreur
from tests import aides
from tests.test_labguru import AvecLabguru
from tests.test_socle import Base


class Tournee(Base):
    def setUp(self):
        super().setUp()
        self.partir()
        presents = [t for t in self.etat().apres.tubes if t.statut == "present" and t.ligne]
        self.a, self.b, self.c = (t.id for t in presents[:3])

    def partir(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.poche = Path(temp.name) / "poche"
        self.poche.mkdir()
        self.depart = tournee.preparer(self.d)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(self.depart["contenu"]))) as z:
            z.extractall(self.poche)
        self.fiche = self.depart
        self.journal, self.session = tournee.Journal(self.poche), application.SessionAnnulation()

    def la(self, action, **parametres):
        """Un geste sur le téléphone, noté comme le fait la page."""
        demande, avant = dict(action=action, parametres=parametres, appliquer=True), self.journal.photo()
        r = api.agir_session(self.poche, demande, "Alice", self.session)
        self.journal.noter(demande, avant, "Alice")
        return r

    def ici(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Bob")["resultat"]

    def retour(self):
        return json.loads(json.dumps(dict(id=self.fiche["id"], auteur="Alice", mouvements=self.journal.actions)))

    def recevoir(self, garder=None, appliquer=True):
        return api.agir(self.d, dict(action="recevoir_tournee", appliquer=appliquer,
                                     parametres=dict(retour=self.retour(), garder=garder)), "Bob")

    def tube(self, ident, dossier=None):
        return metier.photo(lecture_rapide.consulter(dossier or self.d)[1].apres)["tubes"][ident]

    def etats(self, r):
        return [x["etat"] for x in r["resultat"]["rapport"]]

    def test_les_mouvements_reviennent_une_seule_fois(self):
        self.la("modifier_tube", tube=self.a, statut="sorti")
        self.la("modifier_tube", tube=self.b, notes="Vu au congélateur")
        avant = self.tube(self.a)
        apercu = self.recevoir(appliquer=False)
        self.assertEqual((self.etats(apercu), self.tube(self.a)), (["fait", "fait"], avant), "un aperçu n'écrit rien")
        r = self.recevoir()
        self.assertEqual((self.tube(self.a)["statut"], self.tube(self.b)["notes"]), ("sorti", "Vu au congélateur"))
        self.assertEqual({e["objet"] for e in r["effets"]}, {self.a, self.b})
        # Le même téléphone continue, puis renvoie tout : seul le nouveau est refait.
        self.la("modifier_tube", tube=self.a, statut="present")
        self.assertEqual(self.etats(self.recevoir()), ["deja", "deja", "fait"])
        self.assertEqual(self.tube(self.a)["statut"], "present")
        self.assertEqual(tournee.etat(self.d)["tournees"][0]["recus"], 3)

    def test_un_tube_cree_la_bas_change_de_numero_ici(self):
        boite = self.tube(self.a)["boite"]
        nouveau = self.la("ajouter_tubes", boite=boite, noms="Créé au congélateur")["resultat"][0]
        self.la("modifier_tube", tube=nouveau, notes="La suite le suit")
        ailleurs = next(b.id for b in self.etat().apres.boites if b.id != boite and b.gabarit == next(x.gabarit for x in self.etat().apres.boites if x.id == boite))
        autre = self.ici("ajouter_tubes", boite=ailleurs, noms="Créé au bureau")[0]
        self.assertEqual(autre, nouveau, "les deux ont reçu le même numéro")
        r = self.recevoir()
        self.assertEqual(self.etats(r), ["fait", "fait"])
        reel = r["resultat"]["ids"][nouveau]
        self.assertNotEqual(reel, nouveau)
        self.assertEqual((self.tube(reel)["nom"], self.tube(reel)["notes"]), ("Créé au congélateur", "La suite le suit"))
        self.assertEqual((self.tube(autre)["nom"], self.tube(autre)["notes"] or ""), ("Créé au bureau", ""))
        # Et encore après un premier retour.
        self.la("modifier_tube", tube=nouveau, notes="Encore")
        self.recevoir()
        self.assertEqual(self.tube(reel)["notes"], "Encore")

    def test_plusieurs_tubes_et_petits_tubes_d_un_falcon(self):
        self.d = self.poche / "autre inventaire"
        with zipfile.ZipFile(aides.DONNEES / "feuilles-v1.zip") as z:
            z.extractall(self.d)
        self.partir()
        inv = lecture_rapide.consulter(self.d)[1].apres
        falcon = next(t for t in inv.tubes if t.nom == "ALQ-01")
        depart = next(b for b in inv.boites if b.id == next(t.boite for t in inv.tubes if t.nom == "Souris 12"))
        vers = next(b.id for b in inv.boites if b.id != depart.id and b.gabarit == depart.gabarit)
        choisis = [t.id for t in inv.tubes if t.boite == depart.id][:3]
        self.la("modifier_microtubes", tube=falcon.id, modifications=[dict(microtube="ALQ-01.02", statut="sorti")])
        self.la("deplacer_tubes", tubes=choisis, boite=vers)
        self.assertEqual(self.etats(self.recevoir()), ["fait", "fait"])
        self.assertEqual({self.tube(t)["boite"] for t in choisis}, {vers})
        recu = next(t for t in lecture_rapide.consulter(self.d)[1].apres.tubes if t.id == falcon.id)
        self.assertEqual([m.nom for m in microtubes(recu) if m.statut == "sorti"], ["ALQ-01.02"])

    def test_change_entre_temps_a_decider(self):
        self.la("modifier_tube", tube=self.a, notes="du congélateur")
        self.la("modifier_tube", tube=self.b, statut="sorti")
        self.la("modifier_tube", tube=self.c, statut="sorti")
        self.ici("modifier_tube", tube=self.a, notes="du bureau")
        self.ici("modifier_tube", tube=self.b, notes="autre champ")      # pas un conflit : le statut n'a pas bougé ici
        apercu = self.recevoir(appliquer=False)
        self.assertEqual(self.etats(apercu), ["conflit", "fait", "fait"])
        self.recevoir()
        self.assertEqual((self.tube(self.a)["notes"], self.tube(self.b)["statut"], self.tube(self.b)["notes"]),
                         ("du bureau", "sorti", "autre champ"))
        apercu = self.recevoir(appliquer=False)
        self.assertEqual(self.etats(apercu), ["conflit", "deja", "deja"], "ce qui a été laissé reste proposé")
        self.recevoir([apercu["resultat"]["rapport"][0]["uid"]])
        self.assertEqual(self.tube(self.a)["notes"], "du congélateur")

    def test_un_mouvement_impossible_n_arrete_pas_les_autres(self):
        place = self.la("ajouter_tubes", boite=self.tube(self.a)["boite"], noms="Bloqué")["resultat"][0]
        self.la("modifier_tube", tube=place, notes="dépend du précédent")
        self.la("modifier_tube", tube=self.c, statut="sorti")
        position = self.tube(place, self.poche)["position"]
        self.journal.actions[0]["parametres"]["position"] = position
        self.ici("ajouter_tubes", boite=self.tube(self.a)["boite"], noms="Arrivé avant", position=position)
        r = self.recevoir()
        self.assertEqual(self.etats(r), ["impossible", "impossible", "fait"])
        self.assertIn(position, r["resultat"]["rapport"][0]["raison"])
        self.assertFalse([t for t in self.etat().apres.tubes if t.nom == "Bloqué"])
        self.assertEqual(self.tube(self.c)["statut"], "sorti")

    def test_place_prise_entre_temps(self):
        boite = self.tube(self.a)["boite"]
        nouveau = self.la("ajouter_tubes", boite=boite, noms="Posé au congélateur")["resultat"][0]
        self.la("modifier_tube", tube=self.b, statut="sorti")
        place = self.tube(nouveau, self.poche)["position"]
        self.assertEqual(self.tube(self.ici("ajouter_tubes", boite=boite, noms="Arrivé avant")[0])["position"], place)
        r = self.recevoir(appliquer=False)
        premier = r["resultat"]["rapport"][0]
        self.assertEqual((self.etats(r), premier["ecarts"][0]["attendu"]), (["conflit", "fait"], [boite, place]))
        self.recevoir()
        self.assertFalse([t for t in self.etat().apres.tubes if t.nom == "Posé au congélateur"], "jamais posé ailleurs sans le dire")
        self.recevoir([premier["uid"]])
        pose = next(t.id for t in self.etat().apres.tubes if t.nom == "Posé au congélateur")
        self.assertEqual([boite, self.tube(pose)["position"]], premier["ecarts"][0]["actuel"])

    def test_annuler_sur_le_telephone(self):
        self.la("modifier_tube", tube=self.a, statut="sorti")
        self.la("modifier_tube", tube=self.b, statut="sorti")
        self.la("annuler")
        self.assertEqual(len(self.journal.actions), 1)
        self.la("retablir")
        self.la("annuler")
        self.la("modifier_tube", tube=self.c, statut="sorti")
        self.recevoir()
        self.assertEqual([self.tube(t)["statut"] for t in (self.a, self.b, self.c)], ["sorti", "present", "sorti"])

    def test_rouvrir_la_page_garde_tout(self):
        self.la("modifier_tube", tube=self.a, statut="sorti")
        with tempfile.TemporaryDirectory() as t:
            with zipfile.ZipFile(io.BytesIO(tournee.reprendre(self.poche))) as z:
                self.assertFalse([n for n in z.namelist() if "sauvegardes" in n])
                z.extractall(t)
            self.assertEqual(self.tube(self.a, t)["statut"], "sorti")
            api.agir(t, dict(action="modifier_tube", parametres=dict(tube=self.a, statut="present"), appliquer=True), "Alice")

    def test_retour_qui_n_est_qu_un_texte(self):
        for retour in ("CRYOTOURNEE1", ["x"], None):
            with self.subTest(retour), self.assertRaisesRegex(Erreur, "pas un retour"):
                api.agir(self.d, dict(action="recevoir_tournee", parametres=dict(retour=retour)), "Bob")

    def test_retour_etranger_ou_abime(self):
        for retour in (None, {}, dict(id="x", mouvements=[]), dict(id=self.fiche["id"], mouvements=[{}]), dict(id=self.fiche["id"])):
            with self.subTest(retour), self.assertRaises(Erreur):
                api.agir(self.d, dict(action="recevoir_tournee", parametres=dict(retour=retour)), "Bob")
        self.la("modifier_tube", tube=self.a, statut="sorti")
        self.journal.actions[0]["action"] = "restaurer_historique"
        self.assertEqual(self.etats(self.recevoir(appliquer=False)), ["impossible"])
        for texte in ("", "bonjour", 'CRYOTOURNEE1 {"id":"x"}\npas du base64', 'CRYOTOURNEE1 {"id":"x","iv":"abc"}\nAAAA'):
            with self.subTest(texte), self.assertRaises(Erreur):
                tournee.deballer(texte)

    def test_carnet_garde_dans_les_sauvegardes(self):
        cle = tournee.etat(self.d)["cle"]
        self.assertGreaterEqual(len(cle), 43)
        self.assertEqual(tournee.etat(self.d)["cle"], cle, "la même clé : le téléphone ne la scanne qu'une fois")
        self.assertLessEqual(len(f"{tournee.ADRESSE}#c={cle}"), 106, "le code QR reste assez petit")
        contenu = sauvegarde.rassembler(self.d)[0]
        self.assertIn("historique/tournees.json", contenu)


class TourneeEnLigneDeCommande(AvecLabguru):
    def test_preparer_puis_recevoir(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            fait = self.lancer("tournee-preparer", str(t / "depart.txt"))
            fiche, contenu = tournee.deballer((t / "depart.txt").read_text(encoding="utf-8"))
            self.assertEqual(fiche["id"], fait["id"])
            with zipfile.ZipFile(io.BytesIO(contenu)) as z:
                z.extractall(t / "poche")
            journal, tube = tournee.Journal(t / "poche"), next(x.id for x in self.etat().apres.tubes if x.statut == "present")
            demande, avant = dict(action="modifier_tube", parametres=dict(tube=tube, statut="sorti"), appliquer=True), journal.photo()
            api.agir(t / "poche", demande, "Alice")
            journal.noter(demande, avant, "Alice")
            texte = "Bonjour,\r\n" + tournee.emballer(dict(id=fait["id"], auteur="Alice", mouvements=journal.actions)).replace("\n", "\r\n")
            (t / "retour.txt").write_text(texte, encoding="utf-8")
            apercu = self._outil("cryo_tournee_recevoir", retour=texte)
            self.assertEqual((apercu["applique"], apercu["resultat"]["rapport"][0]["etat"]), (False, "fait"))
            apercu = self.lancer("tournee-recevoir", str(t / "retour.txt"))
            self.assertTrue(self.lancer("tournee-recevoir", str(t / "retour.txt"), "--appliquer", "--apercu", apercu["apercu"])["applique"])
            self.assertEqual(next(x.statut for x in self.etat().apres.tubes if x.id == tube), "sorti")
            self.assertEqual(self._outil("cryo_tournees")["tournees"][0]["recus"], 1)
            self.assertNotIn("cle", self._outil("cryo_tournees"))


if __name__ == "__main__":
    unittest.main()
