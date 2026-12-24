import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from outils import construire
from outils.site_demo import inventaire
from programme import __version__, ressources
from programme import mise_a_jour as maj
from programme.erreurs import Erreur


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

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.logiciel = Path(self.temp.name)
        self.pyz = self.logiciel / maj.PROGRAMME
        version(self.original, self.pyz, "2000-01-01T00:00:00Z")
        self.suivi = maj.Suivi(self.labo)
        self.suivi.pyz = self.pyz
        self.suivi.en_marche = maj.edition(self.pyz)
        self.lectures = []
        source = patch.object(maj, "_ouvrir", side_effect=self.ouvrir)
        source.start()
        self.addCleanup(source.stop)

    def ouvrir(self, nom, canal="stable"):
        self.lectures.append(nom)
        return open(self.base / maj.CANAUX[canal] / nom, "rb")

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

    def test_essayee_sur_ce_poste_avant_d_entrer_dans_le_dossier_partage(self):
        """Le dossier de l'équipe ne reçoit qu'un programme éprouvé, et rien ne traîne ensuite."""
        self.publier()
        self.suivi.rechercher()
        vus, reel = [], maj.essayer
        with patch.object(maj, "essayer", side_effect=lambda pyz, d: (vus.append((Path(pyz), sorted(
                p.name for p in self.logiciel.iterdir()))), reel(pyz, d))):
            self.suivi.installer()
        (essaye, presents), = vus
        self.assertNotIn(self.logiciel, essaye.parents)
        self.assertEqual(presents, sorted([maj.PROGRAMME, maj.VERROU]))
        self.assertFalse(essaye.exists())
        self.assertEqual(sorted(p.name for p in self.logiciel.iterdir()), sorted([maj.PROGRAMME, maj.PRECEDENT, maj.REGLAGES]))

    def test_copie_tronquee_par_le_reseau(self):
        self.publier()
        self.suivi.rechercher()
        with patch.object(maj.shutil, "copyfile", side_effect=lambda s, c: Path(c).write_bytes(Path(s).read_bytes()[:1000])):
            with self.assertRaises(Erreur):
                self.suivi.installer()
        self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")
        self.assertEqual([p.name for p in self.logiciel.iterdir()], [maj.PROGRAMME])

    def test_un_collegue_l_a_deja_installee(self):
        self.publier()
        self.suivi.rechercher()
        version(self.original, self.pyz, "2001-01-01T00:00:00Z")
        self.suivi.installer()
        self.assertEqual(self.lectures, [maj.FICHE])        # rien n'est téléchargé une seconde fois
        self.assertTrue(self.suivi.etat()["a_relancer"])

    def test_ne_revient_pas_a_une_version_qui_ne_lit_plus_les_classeurs(self):
        version(self.original, self.logiciel / maj.PRECEDENT, "1999-01-01T00:00:00Z", invalide=True)
        with self.assertRaises(Erreur) as refus:
            self.suivi.revenir()
        self.assertIn("précédente ne sait pas lire", refus.exception.message)
        self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")
        self.assertFalse((self.logiciel / maj.VERROU).exists())
        with patch.object(self.suivi, "_demarrer", return_value=False), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(self.suivi.relancer(1, False))
        self.assertEqual(maj.edition(self.pyz)["date"], "2000-01-01T00:00:00Z")

    def test_programme_deja_compile(self):
        with zipfile.ZipFile(self.original) as z:
            noms = set(z.namelist())
        self.assertLessEqual({n + "c" for n in noms if n.endswith(".py") and n != "__main__.py"}, noms)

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

    def test_a_la_fermeture_la_derniere_version_est_posee_puis_prepare_les_fichiers(self):
        self.publier()
        avec = []
        with patch.object(maj.subprocess, "Popen", side_effect=lambda c, **k: avec.append(c)):
            with patch.object(maj, "essayer"):
                self.suivi.a_la_fermeture()
            self.assertEqual(maj.edition(self.pyz)["date"], "2001-01-01T00:00:00Z")
            self.assertEqual(avec, [maj.commande(self.pyz, self.labo, "--entretien")])
            self.assertFalse((self.logiciel / maj.VERROU).exists())

            # Réglage « aucune » : rien n'est cherché ni installé.
            self.lectures.clear(); avec.clear()
            version(self.original, self.pyz, "2000-01-01T00:00:00Z")
            self.suivi.regler(automatique=False)
            self.suivi.a_la_fermeture()
            self.assertEqual((self.lectures, avec), ([], []))

            # Sans réseau, le programme s'arrête sans rien dire de grave et sans rien changer.
            self.suivi.regler(automatique=True)
            with patch.object(maj, "_ouvrir", side_effect=Erreur("MAJ_INJOIGNABLE", "GitHub ne répond pas.")):
                self.suivi.a_la_fermeture()
            self.assertEqual((maj.edition(self.pyz)["date"], avec), ("2000-01-01T00:00:00Z", []))

    def test_entretien_sans_ouvrir_l_application(self):
        copie = self.logiciel / "labo"
        shutil.copytree(self.labo, copie)
        (copie / "logiciel").mkdir()
        shutil.copy2(self.original, copie / "logiciel" / maj.PROGRAMME)
        (copie / "Cryothèque (Windows).vbs").write_text("ancien", encoding="utf-8")
        fait = subprocess.run(maj.commande(copie / "logiciel" / maj.PROGRAMME, copie, "--entretien"),
                              capture_output=True, timeout=120)
        self.assertEqual(fait.returncode, 0, fait.stdout + fait.stderr)
        self.assertNotEqual((copie / "Cryothèque (Windows).vbs").read_bytes(), b"ancien")
        self.assertTrue((copie / "logiciel" / "READ-ME.pdf").read_bytes().startswith(b"%PDF"))
        self.assertTrue((copie / "logiciel" / "inventaire" / "Configuration.xlsx").exists())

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
