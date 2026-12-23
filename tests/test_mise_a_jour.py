import contextlib
import hashlib
import io
import json
import os
import socket
import subprocess
import tempfile
import threading
import unittest
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from outils import construire
from outils.site_demo import inventaire
from programme import __version__, ressources
from programme import mise_a_jour as maj
from programme.erreurs import Erreur


class SansJournal(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def version(source, cible, date, invalide=False):
    with zipfile.ZipFile(source) as entree, zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as sortie:
        for nom in entree.namelist():
            contenu = entree.read(nom)
            if nom == "programme/edition.json":
                contenu = json.dumps(dict(version="test", date=date, commit=date[:10])).encode()
            if invalide and nom == "__main__.py":
                contenu = (b"raise SystemExit(1)\n" if invalide is True else
                           b"import sys\nif '--essai' not in sys.argv: raise SystemExit(1)\n" + contenu)
            sortie.writestr(nom, contenu)


class MiseAJour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        (cls.base / maj.CANAUX["stable"]).mkdir()
        (cls.base / maj.CANAUX["essai"]).mkdir()
        cls.original = construire.construire_pyz(cls.base / "original.pyz")
        cls.labo = inventaire.creer(cls.base / "labo")
        cls.serveur = ThreadingHTTPServer(("127.0.0.1", 0), partial(SansJournal, directory=str(cls.base)))
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.serveur.server_close)
        cls.addClassCleanup(cls.serveur.shutdown)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.logiciel = Path(self.temp.name)
        self.pyz = self.logiciel / maj.PROGRAMME
        version(self.original, self.pyz, "2000-01-01T00:00:00Z")
        self.suivi = maj.Suivi(self.labo)
        self.suivi.pyz = self.pyz
        self.suivi.en_marche = maj.edition(self.pyz)
        self.source = patch.dict(os.environ, CRYOTHEQUE_SOURCE_MAJ=f"http://127.0.0.1:{self.serveur.server_port}/")
        self.source.start()
        self.addCleanup(self.source.stop)

    def publier(self, date="2001-01-01T00:00:00Z", invalide=False, canal="stable"):
        publication = self.base / maj.CANAUX[canal]
        cible = publication / maj.PROGRAMME
        version(self.original, cible, date, invalide)
        contenu = cible.read_bytes()
        fiche = dict(format=1, **maj.edition(cible), taille=len(contenu), sha256=hashlib.sha256(contenu).hexdigest())
        (publication / maj.FICHE).write_text(json.dumps(fiche), encoding="utf-8")
        return fiche

    def empreintes(self):
        return {p.relative_to(self.labo): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in Path(self.labo).rglob("*") if p.is_file()}

    def test_rien_de_neuf(self):
        self.publier("2000-01-01T00:00:00Z")
        self.assertFalse(self.suivi.rechercher())
        self.assertFalse(self.suivi.etat()["nouvelle"])

    def test_installation_et_retour_sans_modifier_les_classeurs(self):
        avant = self.empreintes()
        self.publier()
        self.assertTrue(self.suivi.rechercher())
        self.suivi.installer()  # ouvre réellement le laboratoire avec le nouveau programme
        self.assertTrue(self.suivi.etat()["a_relancer"])
        self.assertEqual(maj.edition(self.pyz)["date"], "2001-01-01T00:00:00Z")
        self.suivi.revenir()
        self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")
        self.assertEqual(self.suivi.reglages()["ignorer"], "2001-01-01")
        self.assertEqual(avant, self.empreintes())

    def test_fichier_corrompu_ou_interrompu(self):
        for contenu in (b"incorrect", b""):
            with self.subTest(contenu=contenu):
                self.publier()
                (self.base / maj.CANAUX["stable"] / maj.PROGRAMME).write_bytes(contenu)
                self.suivi.rechercher()
                with self.assertRaises(Erreur):
                    self.suivi.installer()
                self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")
                self.assertFalse((self.logiciel / maj.VERROU).exists())

    def test_nouvelle_version_qui_ne_demarre_pas(self):
        self.publier(invalide=True)
        self.suivi.rechercher()
        with self.assertRaises(Erreur):
            self.suivi.installer()
        self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")

    def test_deux_postes_et_reglage(self):
        autre = maj.Suivi(self.labo)
        autre.pyz = self.pyz
        verrou = self.suivi._reserver()
        try:
            with self.assertRaises(Erreur):
                autre._reserver()
        finally:
            verrou.unlink()
        self.suivi.agir(dict(action="automatique", actif=False))
        self.assertFalse(autre.reglages()["automatique"])

    def test_relance_et_retour_si_le_demarrage_echoue(self):
        for invalide in (False, "demarrage"):
            with self.subTest(invalide=invalide):
                self.publier(invalide=invalide)
                self.suivi.rechercher()
                self.suivi.installer()
                self.suivi.regler(automatique=False)
                with socket.socket() as prise:
                    prise.bind(("127.0.0.1", 0))
                    port = prise.getsockname()[1]
                enfants = []
                lancer = subprocess.Popen

                def garder(*args, **kwargs):
                    enfant = lancer(*args, **kwargs)
                    enfants.append(enfant)
                    return enfant

                try:
                    with patch.object(maj.subprocess, "Popen", side_effect=garder):
                        self.assertTrue(self.suivi.relancer(port, False))
                    attendue = "2000-01-01T00:00:00Z" if invalide else "2001-01-01T00:00:00Z"
                    self.assertEqual(maj.edition(self.pyz)["date"], attendue)
                    self.assertEqual(self.suivi.etat()["echec"], bool(invalide))
                finally:
                    for enfant in enfants:
                        if enfant.poll() is None:
                            enfant.terminate()
                        enfant.wait(timeout=15)
                version(self.original, self.pyz, "2000-01-01T00:00:00Z")
                self.suivi = maj.Suivi(self.labo)
                self.suivi.pyz = self.pyz
                self.suivi.en_marche = maj.edition(self.pyz)
                self.suivi.regler(echec="")

    def test_chacun_ne_recoit_que_son_canal(self):
        self.publier("2000-01-01T00:00:00Z")
        self.publier("2002-01-01T00:00:00Z", canal="essai")
        self.assertFalse(self.suivi.rechercher())
        self.suivi.regler(canal="essai")
        self.assertTrue(self.suivi.rechercher())
        self.suivi.installer()
        self.assertEqual(maj.edition(self.pyz)["date"], "2002-01-01T00:00:00Z")
        self.assertEqual(self.suivi.reglages()["canal"], "essai")
        self.suivi.regler(canal="stable")  # la stable plus ancienne n'écrase pas la version d'essai
        self.assertFalse(self.suivi.rechercher())

    def test_choisir_les_dernieres_versions_les_installe_aussitot(self):
        self.publier("2002-01-01T00:00:00Z", canal="essai")
        self.publier("2001-01-01T00:00:00Z")
        with patch.object(self.suivi, "_lancer", side_effect=lambda fonction: fonction()):
            self.suivi.agir(dict(action="automatique", actif=False))
            self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")
            etat = self.suivi.agir(dict(action="automatique", actif=True, canal="essai"))
            self.assertEqual((etat["automatique"], etat["canal"], etat["a_relancer"]), (True, "essai", True))
            self.assertEqual(maj.edition(self.pyz)["date"], "2002-01-01T00:00:00Z")
            etat = self.suivi.agir(dict(action="automatique", actif=False))
        self.assertEqual((etat["automatique"], etat["canal"]), (False, "essai"))
        with self.assertRaises(Erreur):
            self.suivi.agir(dict(action="automatique", actif=True, canal="ailleurs"))

    def test_meme_choix_en_ligne_de_commande_et_par_mcp(self):
        from programme import cli, mcp
        self.publier("2002-01-01T00:00:00Z", canal="essai")
        sortie = io.StringIO()
        with patch.object(maj, "Suivi", return_value=self.suivi), contextlib.redirect_stdout(sortie):
            cli.lancer(cli.analyseur().parse_args(["-d", str(self.labo), "--json", "mises-a-jour", "--automatique", "essai", "--installer"]))
            self.assertTrue(json.loads(sortie.getvalue())["a_relancer"])
            r = mcp._appeler(self.labo, "ia", "cryo_mises_a_jour", dict(automatique="non"))
        self.assertEqual((r["automatique"], r["installee"]["date"]), ("non", "2002-01-01T00:00:00Z"))

    def test_reseau_absent_et_mode_partage(self):
        with patch.object(maj, "_ouvrir", side_effect=Erreur("MAJ_INJOIGNABLE", "GitHub ne répond pas.")):
            with self.assertRaises(Erreur):
                self.suivi.rechercher()
        from programme import serveur
        with patch.object(serveur.lecture, "lire") as lecture:
            lecture.return_value.inv.id = "test"
            httpd = serveur.creer(self.labo, "test", partager=True, securise=True)
        try:
            self.assertIsNone(httpd.maj)
        finally:
            httpd.server_close()


class Nouveautes(unittest.TestCase):
    def test_la_version_en_cours_est_decrite_dans_toutes_les_langues(self):
        liste = json.loads(ressources.lire(maj.NOUVEAUTES))
        numerotees = [e["version"] for e in liste if e["version"]]
        self.assertEqual(numerotees[0], __version__)
        self.assertEqual(len(numerotees), len(set(numerotees)))
        for entree in liste:
            for note in entree["notes"]:
                self.assertEqual(set(note), set(maj.LANGUES), note)
        self.assertEqual(liste, maj.nouveautes())

    def test_seul_l_inedit_est_annonce(self):
        a, b = dict(fr="a", en="a"), dict(fr="b", en="b")
        self.assertEqual(maj.inedites([dict(version="2", notes=[a, b]), dict(version="1", notes=[a])],
                                      [dict(version="", notes=[a])]), [dict(version="2", notes=[b])])

    def test_une_fiche_douteuse_ne_passe_pas(self):
        self.assertEqual(maj.nettoyer_nouveautes("x"), [])
        self.assertEqual(maj.nettoyer_nouveautes([3, dict(version="1", notes=[4, dict(fr=5), dict(fr="ok", xx="non")])]),
                         [dict(version="1", notes=[dict(fr="ok")])])


if __name__ == "__main__":
    unittest.main()
