"""Lien avec Labguru, contre un serveur de papier : jeton gardé sur le poste, tableau ajouté, boîte importée."""
import base64
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from programme import api, cli, importation, labguru, lecture_rapide, mcp
from programme.erreurs import Erreur
from tests.faux_labguru import JETON, FauxLabguru
from tests.test_socle import Base

SERVEUR = "https://cle.inserm.fr"


class AvecLabguru(Base):
    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.maison = Path(temp.name)
        self.faux = FauxLabguru()

        class Ouvreur:
            def open(_, demande, timeout):
                self.assertTrue(demande.full_url.startswith(SERVEUR + "/api/v1/"))
                statut, objet = self.faux.repondre(demande.get_method(), demande.full_url, demande.data)
                corps = io.BytesIO(json.dumps(objet).encode())
                if statut >= 300:
                    raise urllib.error.HTTPError(demande.full_url, statut, "refus", {}, corps)
                return corps
        for quoi in (patch.object(labguru.Path, "home", return_value=self.maison),
                     patch.object(labguru.urllib.request, "build_opener", lambda *_: Ouvreur())):
            quoi.start()
            self.addCleanup(quoi.stop)
        self.cahier = labguru.Labguru(self.d)

    def relier(self):
        return self.cahier.agir(dict(action="relier", serveur="cle.inserm.fr/", jeton=f" {JETON} "))

    def test_jeton_garde_sur_ce_poste_et_jamais_rendu(self):
        self.assertFalse(self.cahier.etat()["relie"])
        etat = self.relier()
        self.assertEqual((etat["relie"], etat["serveur"]), (True, SERVEUR))
        self.assertNotIn(JETON, json.dumps(etat))
        fichier = self.maison / ".cryotheque" / "labguru.json"
        self.assertEqual(json.loads(fichier.read_text())["jeton"], JETON)
        if sys.platform != "win32":
            self.assertEqual(stat.S_IMODE(os.stat(fichier).st_mode), 0o600)
        self.assertFalse(any(JETON.encode() in f.read_bytes() for f in Path(self.d).rglob("*") if f.is_file()))
        self.assertFalse(self.cahier.agir(dict(action="oublier"))["relie"])
        self.assertNotIn(JETON, fichier.read_text())

    def test_jeton_refuse_ou_serveur_douteux(self):
        with self.assertRaises(Erreur) as refus:
            self.cahier.agir(dict(action="relier", serveur=SERVEUR, jeton="mauvais-jeton"))
        self.assertEqual(refus.exception.code, "LABGURU_REFUSE")
        self.assertFalse(self.cahier.etat()["relie"])
        for adresse in ("http://cle.inserm.fr", "https://moi:mdp@cle.inserm.fr", "ftp://x.fr", "", "https://localhost",
                        "http://127.0.0.1:80", "https://x.fr:port"):
            with self.subTest(adresse), self.assertRaises(Erreur):
                labguru.adresse_serveur(adresse)
        self.assertEqual(labguru.adresse_serveur("https://labo.labguru.com/knowledge/projects?x=1"), "https://labo.labguru.com")
        self.assertFalse(labguru.Labguru(self.d, partage=True).etat()["possible"])
        with self.assertRaises(Erreur):
            labguru.Labguru(self.d, partage=True).agir(dict(action="experiences"))

    def test_une_panne_ne_montre_pas_le_jeton(self):
        self.relier()
        class EnPanne:
            def open(_, demande, timeout):
                raise urllib.error.URLError(f"introuvable : {demande.full_url}")
        with patch.object(labguru.urllib.request, "build_opener", lambda *_: EnPanne()), self.assertRaises(Erreur) as refus:
            self.cahier.agir(dict(action="experiences"))
        self.assertEqual(refus.exception.code, "LABGURU_INJOIGNABLE")
        self.assertNotIn(JETON, str(refus.exception.details) + refus.exception.message)

    def test_recherche_sur_toutes_les_pages_sans_accents(self):
        self.faux.moderne = False
        self.relier()
        r = self.cahier.agir(dict(action="experiences", cherche="HIPPO cohorte congelation"))
        self.assertEqual([x["id"] for x in r["elements"]], [7])
        self.assertEqual(r["elements"][0]["lien"], SERVEUR + "/knowledge/experiments/7")
        self.assertEqual(r["elements"][0]["auteur"], "Alice")
        avant = len(self.faux.demandes)
        toutes = self.cahier.agir(dict(action="experiences", cherche=""))
        self.assertEqual((toutes["total"], toutes["complete"]), (35, True))
        self.assertEqual(toutes["elements"][0]["date"], max(x["created_at"] for x in self.faux.experiences.values())[:10])
        self.assertLessEqual(len(self.faux.demandes), avant + 1)   # un essai de filtre ; la liste déjà lue ressert

    def test_labguru_cherche_lui_meme(self):
        self.relier()
        self.cahier.lister = lambda genre: self.fail("la liste entière n'est pas utile")
        avant = len(self.faux.demandes)
        r = self.cahier.agir(dict(action="experiences", cherche="hippocampes COHORTE"))
        self.assertEqual(([x["id"] for x in r["elements"]], r["total"]), ([7], 1))
        self.assertLessEqual(len(self.faux.demandes) - avant, 3)
        self.assertEqual(self.cahier.agir(dict(action="experiences", cherche=""))["total"], 35)
        self.assertIn(12, [x["id"] for x in self.cahier.agir(dict(action="experiences", cherche="12"))["elements"]])
        self.assertEqual(self.cahier.agir(dict(action="experiences", cherche="introuvable"))["elements"], [])

    def test_apercu_puis_ajout_sans_doublon(self):
        self.relier()
        tubes = [t.id for t in self.etat().apres.tubes[:2]]
        api.agir(self.d, dict(action="modifier_tube", parametres=dict(tube=tubes[0], nom="<b>Tube & co</b>"),
                              appliquer=True), "test")
        demande = dict(experience=7, tubes=tubes, langue="fr")
        avant = len([d for d in self.faux.demandes if d[0] == "POST"])
        plan = self.cahier.agir(dict(demande, action="preparer"))
        self.assertEqual(len([d for d in self.faux.demandes if d[0] == "POST"]), avant)   # un aperçu n'écrit rien
        self.assertEqual([l[0] for l in plan["lignes"]], tubes)
        with self.assertRaises(Erreur):
            self.cahier.agir(dict(demande, action="ecrire", empreinte="autre"))
        fait = self.cahier.agir(dict(demande, action="ecrire", empreinte=plan["empreinte"]))
        self.assertTrue(fait["ecrit"])
        sections = [p["experiment_procedure"] for p in self.faux.experiences[7]["experiment_procedures"]]
        self.assertEqual([s["name"] for s in sections], ["Results", "Échantillons (Cryothèque)"])
        self.assertIn("&lt;b&gt;Tube &amp; co&lt;/b&gt;", sections[1]["elements"][0]["data"])
        self.assertEqual(sections[0]["elements"], [])
        encore = self.cahier.agir(dict(demande, action="preparer"))
        self.assertTrue(encore["deja_note"])
        self.assertFalse(self.cahier.agir(dict(demande, action="ecrire", empreinte=encore["empreinte"]))["ecrit"])
        # D'autres tubes vont dans la même section, à la suite.
        autre = dict(demande, tubes=[self.etat().apres.tubes[3].id])
        plan = self.cahier.agir(dict(autre, action="preparer"))
        self.cahier.agir(dict(autre, action="ecrire", empreinte=plan["empreinte"]))
        self.assertEqual(len(sections[1]["elements"]), 2)
        self.assertEqual(len(self.faux.experiences[7]["experiment_procedures"]), 2)

    def test_lien_garde_dans_la_fiche(self):
        t = self.etat().apres.tubes[0]
        lien = SERVEUR + "/knowledge/experiments/7"
        api.agir(self.d, dict(action="modifier_tubes", parametres=dict(modifications=[dict(tube=t.id, lien_cle=lien)]),
                              appliquer=True), "test")
        self.assertEqual(lecture_rapide.etat(self.d)["tubes"][t.id]["lien_cle"], lien)

    def test_boite_importee_par_la_page_habituelle(self):
        self.relier()
        r = self.cahier.agir(dict(action="extraire_boite", boite=3))
        self.assertTrue(r["nom"].startswith("Labguru - Plasmides Cas9") and r["nom"].endswith(".csv"))
        source = importation.lire(r["nom"], base64.b64decode(r["contenu"]))
        self.assertEqual(source["type"], "tableau")
        c = source["correspondance"]
        lignes = [{k: l[int(i)] for k, i in c.items()} for l in source["lignes"]]
        self.assertEqual([(l["nom"], l["position"]) for l in lignes],
                         [("pX330", "A1"), ("=SOMME(A1)", "B2"), ("lentiCRISPR v2", "C3"), ("Hors grille", "")])
        self.assertEqual(lignes[0]["quantite"], "20 µL")
        self.assertEqual(lignes[0]["notes"], "pX330-U6 · Lot A")
        self.assertEqual({l["boite"] for l in lignes}, {"Plasmides Cas9 =2+2"})
        demande = dict(action="importer_donnees", appliquer=True, parametres=dict(
            mode="ajouter", nom=r["nom"], lignes=lignes, boite="", appareil="", creer_boites=True))
        bilan = api.agir(self.d, demande, "test")["resultat"]
        self.assertEqual((bilan["boites_creees"], bilan["erreurs"]), (1, []))
        inv = self.etat().apres
        boite = next(b for b in inv.boites if b.contenu == "Plasmides Cas9 =2+2")
        tubes = {t.nom: t for t in inv.tubes if t.boite == boite.id}
        self.assertEqual(len(tubes), 4)
        g = inv.gabarits_boites[boite.gabarit]
        self.assertEqual((g["lignes"], g["colonnes"]), (4, 4), "la taille de la boîte Labguru")
        self.assertEqual((tubes["pX330"].ligne, tubes["pX330"].colonne), (1, 1))
        self.assertTrue(tubes["pX330"].lien_cle.startswith(SERVEUR))
        self.assertEqual(tubes["=SOMME(A1)"].lien_cle, SERVEUR + "/storage/stocks/32", "le tube lui-même")
        with self.assertRaises(Erreur):
            self.cahier.agir(dict(action="extraire_boite", boite=4))
        with self.assertRaises(Erreur) as refus:
            self.cahier.agir(dict(action="extraire_boite", boite=99))
        self.assertEqual(refus.exception.code, "INTROUVABLE")

    def _outil(self, nom, **arguments):
        profil = {"mode": "legacy", "initialise": True, "ecriture": True, "labguru": True}
        r = mcp.traiter({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": arguments}},
                        self.d, "test", profil)["result"]
        self.assertFalse(r["isError"], r)
        return json.loads(r["content"][0]["text"])

    def test_assistant_relie_a_labguru(self):
        self.relier()
        noms = lambda **profil: {o["name"] for o in mcp._outils_autorises(profil) if "labguru" in o["name"]}
        self.assertEqual(noms(ecriture=True), set(), "rien sans --labguru")
        self.assertEqual(noms(labguru=True), {"cryo_labguru_chercher", "cryo_labguru_boite"})
        self.assertEqual(len(noms(labguru=True, ecriture=True)), 5)
        self.assertEqual(self._outil("cryo_labguru_chercher", genre="boites", q="plasmides")["elements"][0]["id"], 3)
        self.assertEqual(self._outil("cryo_labguru_boite", boite=3)["tubes"][0]["position"], "A1")
        # Importer : aperçu, puis la même demande avec son empreinte.
        apercu = self._outil("cryo_labguru_importer", boite=3)
        self.assertFalse(apercu["applique"])
        self.assertTrue(self._outil("cryo_labguru_importer", boite=3, appliquer=True, apercu=apercu["apercu"])["applique"])
        tubes = [t.id for t in self.etat().apres.tubes if t.nom == "pX330"]
        self.assertEqual(len(tubes), 1)
        # Noter : rien ne part avant l'accord.
        posts = lambda: len([d for d in self.faux.demandes if d[0] == "POST"])
        plan = self._outil("cryo_labguru_noter", experience=7, tubes=tubes)
        self.assertEqual((plan["ecrit"], posts()), (False, 0))
        with self.assertRaises(Erreur):
            self.cahier.noter(dict(experience=7, tubes=tubes, appliquer=True))
        self.assertTrue(self._outil("cryo_labguru_noter", experience=7, tubes=tubes, appliquer=True, apercu=plan["apercu"])["ecrit"])
        self.assertEqual(posts(), 2)

    def test_labguru_en_ligne_de_commande(self):
        self.relier()

        def lancer(*arguments):
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie):
                self.assertEqual(cli.main(["--json", "-d", str(self.d), *arguments]), 0)
            return json.loads(sortie.getvalue())
        self.assertEqual(lancer("labguru-chercher", "experiences", "hippocampes")["elements"][0]["id"], 7)
        self.assertEqual(len(lancer("labguru-boite", "3")["tubes"]), 4)
        apercu = lancer("labguru-importer", "3")
        self.assertTrue(lancer("labguru-importer", "3", "--appliquer", "--apercu", apercu["apercu"])["applique"])
        tube = self.etat().apres.tubes[0].id
        plan = lancer("labguru-noter", "7", tube)
        self.assertFalse(plan["ecrit"])
        self.assertTrue(lancer("labguru-noter", "7", tube, "--appliquer", "--apercu", plan["apercu"])["ecrit"])

    def test_boite_envoyee_puis_completee_sans_doublon(self):
        self.relier()
        photo = labguru.metier.photo(self.etat().apres)
        ident = max((b for b in photo["boites"] if self._grille(b)), key=lambda b: sum(
            t["boite"] == b and t["statut"] == "present" for t in photo["tubes"].values()))
        tubes = {i: t for i, t in photo["tubes"].items() if t["boite"] == ident and t["statut"] == "present" and t["position"]}
        self.assertGreater(len(tubes), 2)
        plan = self._outil("cryo_labguru_envoyer", boite=ident)
        self.assertEqual((plan["ecrit"], plan["labguru"], len(plan["tubes"])), (False, None, len(tubes)))
        self.assertFalse([d for d in self.faux.demandes if d[0] == "POST"], "l'aperçu n'envoie rien")
        with self.assertRaises(Erreur):
            self.cahier.transmettre(dict(boite=ident, appliquer=True))
        # Une panne au milieu, puis une relance : une seule boîte, une seule fiche, aucun tube en double.
        self.faux.panne_apres = 2
        with self.assertRaisesRegex(Erreur, "Relancez"):
            self.cahier.envoyer(dict(boite=ident, empreinte=plan["empreinte"]))
        self.faux.panne_apres = None
        reprise = self.cahier.preparer_envoi(dict(boite=ident))
        self.assertEqual((reprise["deja"], len(reprise["tubes"])), (2, len(tubes) - 2))
        fini = self.cahier.envoyer(dict(boite=ident, empreinte=reprise["empreinte"]))
        self.assertEqual((fini["ecrit"], fini["envoyes"]), (True, len(tubes) - 2))
        creees = [b for b in self.faux.boites.values() if b.get("barcode")]
        self.assertEqual((len(creees), len(self.faux.consommables)), (1, 2))
        la = {labguru.position(s, creees[0]): s["name"] for s in creees[0]["stocks"]}
        self.assertEqual(la, {t["position"]: t["nom"] or i for i, t in tubes.items()})
        encore = self.cahier.preparer_envoi(dict(boite=ident))
        self.assertFalse(self.cahier.envoyer(dict(boite=ident, empreinte=encore["empreinte"]))["ecrit"])
        # Une place prise par autre chose dans Labguru n'est jamais remplacée.
        creees[0]["stocks"][0]["name"] = "Autre"
        plan = self.cahier.preparer_envoi(dict(boite=ident))
        self.assertEqual((len(plan["occupees"]), plan["tubes"]), (1, []))

    def _grille(self, ident):
        inv = self.etat().apres
        g = inv.g_boite(next(b.gabarit for b in inv.boites if b.id == ident))
        return g["genre"] == "grille" and g.get("lignes")

    def test_position_dans_la_grille(self):
        boite = dict(rows=8, cols=12)
        for rang, attendu in ((1, "A1"), (12, "A12"), (13, "B1"), ("96", "H12"), (97, ""), (0, ""), ("b 4", "B4"), ("tiroir", "")):
            self.assertEqual(labguru.position(dict(location_in_box=rang), boite), attendu)


if __name__ == "__main__":
    unittest.main()
