"""Les lanceurs sans terminal, dans le dossier du logiciel, démarrent le bon programme avec les bons arguments."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from outils import construire
from programme import api, cli, fenetre, initialisation, installation, noms_reseau, serveur
from programme.erreurs import Erreur

FAUX_PYTHON = '#!/bin/sh\necho $$ > "$TRACE_LANCEUR.pid"\nprintf "%s\\n" "$@" > "$TRACE_LANCEUR.tmp"\nmv "$TRACE_LANCEUR.tmp" "$TRACE_LANCEUR"\necho http://127.0.0.1:1/\n'


class Lanceurs(unittest.TestCase):
    def setUp(self):
        self.temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporaire.cleanup)
        # Un espace et un accent dans le chemin, comme sur un vrai poste.
        self.vers = Path(self.temporaire.name).resolve() / "Équipe n° 1" / "Cryothèque (logiciel)"
        construire.depannage(self.vers)
        installation.poser_lanceurs(self.vers, "fr")
        self.dossier = self.vers
        (self.vers / "logiciel" / "cryotheque.pyz").write_bytes(b"")
        self.trace = Path(self.temporaire.name).resolve() / "trace"
        self.env = dict(os.environ, TRACE_LANCEUR=str(self.trace), TMPDIR=self.temporaire.name)

    def attendu(self):
        fin = time.monotonic() + 10
        while not self.trace.exists() and time.monotonic() < fin:
            time.sleep(0.05)
        self.assertEqual(self.trace.read_text(encoding="utf-8").splitlines(),
                         ["-I", str(self.vers / "logiciel" / "cryotheque.pyz"), "-d", str(self.vers),
                          "ouvrir", "--arret-auto", "--fenetre"])

    def faux_python(self, systeme):
        for arch in ("aarch64", "x86_64"):
            chemin = self.vers / "logiciel" / "python" / f"{systeme}-{arch}" / "bin" / "python3.14"
            chemin.parent.mkdir(parents=True)
            chemin.write_text(FAUX_PYTHON, encoding="utf-8")
            chemin.chmod(0o755)

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_application_mac(self):
        self.faux_python("mac")
        app = self.dossier / "Cryothèque (Mac).app"
        subprocess.run(["/usr/bin/plutil", "-lint", str(app / "Contents" / "Info.plist")], check=True, capture_output=True)
        lanceur = subprocess.Popen([str(app / "Contents" / "MacOS" / "Cryotheque")], env=self.env)
        self.assertEqual(lanceur.wait(timeout=20), 0)
        self.attendu()
        # Même processus : macOS garde au programme le nom et l'icône du lanceur, dans le Dock.
        self.assertEqual(int(Path(f"{self.trace}.pid").read_text()), lanceur.pid)

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_dossier_du_logiciel_renomme(self):
        nouveau = self.vers.with_name("Le logiciel")
        self.vers.rename(nouveau)
        self.vers = self.dossier = nouveau
        self.faux_python("mac")
        subprocess.run([str(self.dossier / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque")],
                       env=self.env, check=True, timeout=20)
        self.attendu()

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_python_garde_sur_ce_mac(self):
        """Le Python du serveur n'est plus lancé dès que sa copie locale est complète."""
        self.faux_python("mac")
        for source in (self.vers / "logiciel" / "python").iterdir():
            python = source / "bin" / "python3.14"
            etat = python.stat()
            local = Path(self.temporaire.name).resolve() / "Library" / "Caches" / "Cryotheque" / \
                f"python-{int(etat.st_mtime)}-{etat.st_size}"
            # Archive posée sur le serveur par le premier collègue ; ce Mac n'a encore rien.
            copie = Path(self.temporaire.name) / f"copie-{source.name}"
            shutil.copytree(source, copie)
            (copie / "complet").write_text("1", encoding="utf-8")
            noms_reseau.partager_python(source, local.name.removeprefix("python-"), copie)
            python.write_text("#!/bin/sh\nexit 9\n" + "#" * (etat.st_size - 17), encoding="utf-8")
            os.utime(python, (etat.st_mtime, etat.st_mtime))
        self.env["HOME"] = str(Path(self.temporaire.name).resolve())
        subprocess.run([str(self.dossier / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque")],
                       env=self.env, check=True, timeout=20)
        self.attendu()

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_lanceur_reste_dans_l_ancien_dossier(self):
        """Un lanceur copié avant le rangement, encore dans « Ouvrir Cryothèque » à côté, trouve toujours le logiciel."""
        self.faux_python("mac")
        ancien = self.vers.parent / "Ouvrir Cryothèque"
        ancien.mkdir()
        shutil.move(str(self.vers / "Cryothèque (Mac).app"), str(ancien / "Cryothèque (Mac).app"))
        subprocess.run([str(ancien / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque")],
                       env=self.env, check=True, timeout=20)
        self.attendu()

    def test_a_cote_d_un_seul_dossier(self):
        self.assertEqual({x.name for x in self.vers.iterdir()}, {*installation.LANCEURS.values(), "logiciel"})

    @unittest.skipUnless(os.name == "posix", "Interpréteur POSIX requis")
    def test_raccourci_linux(self):
        self.faux_python("linux")
        fichier = self.dossier / "Cryothèque (Linux).desktop"
        lignes = dict(x.split("=", 1) for x in fichier.read_text(encoding="utf-8").splitlines() if "=" in x)
        self.assertEqual(lignes["Terminal"], "false")
        # Règles du format : « \\ » d'abord, puis les guillemets, lus comme ceux du shell ; %k = ce fichier.
        ligne = lignes["Exec"].replace("\\\\", "\\")
        self.assertTrue(ligne.endswith(" %k"))
        subprocess.run(["/bin/sh", "-c", ligne[:-2] + '"$K"'], env=dict(self.env, K=str(fichier)), check=True, timeout=20)
        self.attendu()

    def test_windows_sans_fenetre_noire(self):
        octets = (self.dossier / "Cryothèque (Windows).vbs").read_bytes()
        self.assertIn(octets[:2], (b"\xff\xfe", b"\xfe\xff"))
        texte = octets.decode("utf-16")
        self.assertIn("pythonw.exe", texte)
        self.assertIn("ouvrir --arret-auto --fenetre", texte)
        self.assertNotRegex(texte, r"@[A-Z]+@")
        self.assertTrue((self.vers / "logiciel" / "depannage" / "Ouvrir Cryothèque (Windows).bat").exists())


class InstallationExistante(unittest.TestCase):
    """La mise à jour ne pose que cryotheque.pyz : c'est lui qui range le reste, à l'ouverture."""

    def installer(self, langue, ancien_dossier=False):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.equipe = Path(temporaire.name).resolve() / "Serveur" / "Cryothèque"
        self.logiciel = self.equipe / construire.SOUS_DOSSIER[langue]
        self.equipe.mkdir(parents=True)
        initialisation.creer(self.logiciel, langue)
        lecture = installation.lecture
        self.agir(self.logiciel, "creer_appareil", description=dict(nom="FIFI", piece="B414", type="vertical", allure="frigo",
                                                                    etages=[dict(disposition="ouverte", places=4)]))
        for role, chemin in lecture.chemins(self.logiciel).items():    # comme un vrai paquet
            if role.startswith("appareil:"):
                (self.equipe / chemin.parent.name).mkdir(exist_ok=True)
                chemin.rename(self.equipe / chemin.parent.name / chemin.name)
                if not any(chemin.parent.iterdir()):
                    chemin.parent.rmdir()
        page = next(self.logiciel.glob("Cryoth*.xlsx"))
        page.rename(self.equipe / page.name)
        (self.logiciel / "logiciel").mkdir()
        self.pyz = self.logiciel / "logiciel" / "cryotheque.pyz"
        self.pyz.write_bytes(b"")
        lanceurs = self.equipe / ("Ouvrir Cryothèque" if langue == "fr" else "Open Cryothèque") if ancien_dossier else self.logiciel
        mac = lanceurs / ("Cryothèque (Mac).app" if ancien_dossier else "Cryothèque.app") / "Contents" / "MacOS" / "Cryotheque"
        mac.parent.mkdir(parents=True)
        mac.write_text("#!/bin/sh\n", encoding="utf-8")
        (lanceurs / "Cryothèque (Windows).vbs").write_text("x", encoding="utf-8")
        (self.logiciel / "LISEZ-MOI.pdf").write_bytes(b"ancien guide")
        os.utime(self.logiciel / "LISEZ-MOI.pdf", (1, 1))
        self.anciens = lanceurs

    def agir(self, dossier, action, **parametres):
        return api.agir(dossier, dict(action=action, parametres=parametres, appliquer=True), "a")

    def ranger(self):
        rangee = installation.ranger_inventaire(self.pyz, self.logiciel)
        installation.entretenir(self.pyz)
        return rangee

    def tubes(self):
        inventaire = installation.lecture.dossier_inventaire(self.logiciel)
        lot = installation.lecture.lire(inventaire)
        return inventaire, lot.racine, sorted(a.nom for a in lot.inv.appareils), lot.ecarts

    def test_un_dossier_par_piece_et_celui_du_logiciel(self):
        for langue, ancien in (("fr", False), ("en", False), ("fr", True), ("en", True)):
            with self.subTest(langue=langue, ancien_dossier=ancien):
                self.installer(langue, ancien)
                avant = self.tubes()
                self.assertEqual(avant[0], self.logiciel)
                (self.anciens / ".DS_Store").write_bytes(b"x")
                self.assertTrue(self.ranger())
                page = "Cryothèque.xlsx" if langue == "fr" else "Cryotheque.xlsx"
                self.assertEqual({x.name for x in self.equipe.iterdir()}, {page, "B414", self.logiciel.name})
                self.assertEqual({x.name for x in self.logiciel.iterdir()} - {".DS_Store"},       # celui de Linux n'y était pas
                                 {"Cryothèque (Mac).app", "Cryothèque (Windows).vbs", "logiciel"})
                apres = self.tubes()
                self.assertEqual(apres[0], self.logiciel / "logiciel" / "inventaire")
                self.assertEqual(apres[1:], avant[1:])
                self.assertEqual(apres[2], ["FIFI"])
                self.assertTrue((self.logiciel / "logiciel" / "LISEZ-MOI.pdf").read_bytes().startswith(b"%PDF"))
                self.assertIn(construire.SOUS_DOSSIER[langue],
                              (self.logiciel / "Cryothèque (Windows).vbs").read_text(encoding="utf-16"))
                avant = {p: p.stat().st_mtime_ns for p in self.equipe.rglob("*") if p.is_file()}
                with mock.patch.object(installation, "guide_pdf", side_effect=AssertionError("guide refait pour rien")):
                    self.assertFalse(self.ranger())
                self.assertEqual({p: p.stat().st_mtime_ns for p in self.equipe.rglob("*") if p.is_file()}, avant)

    def test_ecrire_apres_le_rangement(self):
        self.installer("fr")
        self.ranger()
        inventaire = installation.lecture.dossier_inventaire(self.equipe)       # même en désignant le dossier de l'équipe
        appareil = installation.lecture.lire(inventaire).inv.appareils[0].id
        self.agir(inventaire, "modifier_appareil", appareil=appareil, nom="LOULOU", piece="B420")
        self.assertTrue((self.equipe / "B420" / "LOULOU.xlsx").exists())
        self.assertFalse((self.equipe / "B414").exists())
        self.assertEqual({x.name for x in self.logiciel.iterdir()},
                         {"Cryothèque (Mac).app", "Cryothèque (Windows).vbs", "logiciel"})

    def test_pages_ouvertes_pendant_le_rangement(self):
        """Le serveur d'un collègue retrouve l'inventaire rangé par un autre, sans être relancé."""
        self.installer("fr")
        with mock.patch.object(serveur, "Serveur"):
            ouvert = serveur.creer(self.logiciel, "a")
        self.assertFalse(ouvert.suivre())
        self.ranger()
        self.assertTrue(ouvert.suivre())
        self.assertEqual(ouvert.copie.source, self.logiciel / "logiciel" / "inventaire")
        self.assertFalse(ouvert.suivre())

    def test_rangement_interrompu_puis_repris(self):
        self.installer("fr")
        vrai, coups = installation.stockage.remplacer, []

        def panne(de, vers):
            coups.append(de)
            if len(coups) == 2:
                raise KeyboardInterrupt      # coupure de courant : rien ne revient en arrière
            vrai(de, vers)
        with mock.patch.object(installation.stockage, "remplacer", panne), self.assertRaises(KeyboardInterrupt):
            installation.ranger_inventaire(self.pyz, self.logiciel)
        self.assertTrue(installation.ranger_inventaire(self.pyz, installation.lecture.dossier_inventaire(self.logiciel)))
        self.assertEqual(self.tubes()[2], ["FIFI"])

    def test_un_fichier_retenu_remet_tout_en_place(self):
        self.installer("fr")
        avant = self.tubes()
        vrai = installation.stockage.remplacer

        def retenu(de, vers):
            if Path(vers).name == "Détails.xlsx" and "inventaire" in Path(vers).parts[-2:]:
                raise PermissionError("tenu")
            vrai(de, vers)
        with mock.patch.object(installation.stockage, "remplacer", retenu), self.assertRaises(PermissionError):
            installation.ranger_inventaire(self.pyz, self.logiciel)
        self.assertEqual(self.tubes(), avant)
        self.assertTrue(installation.ranger_inventaire(self.pyz, self.logiciel))

    def test_paquet_neuf_decompresse_par_dessus(self):
        """L'inventaire qui a servi reste le bon ; le vide venu avec le paquet ne prend pas sa place."""
        self.installer("fr")
        initialisation.creer(self.logiciel / "logiciel" / "inventaire", "fr")
        self.assertEqual(self.tubes()[2], ["FIFI"])
        self.assertFalse(installation.ranger_inventaire(self.pyz, self.logiciel))
        self.assertEqual(self.tubes()[2], ["FIFI"])

    def test_dossier_ou_l_equipe_a_mis_autre_chose(self):
        self.installer("fr", True)
        (self.anciens / "Mes notes.txt").write_text("x", encoding="utf-8")
        self.ranger()
        self.assertEqual([x.name for x in self.anciens.iterdir()], ["Mes notes.txt"])

    def test_sans_lanceur_rien_n_est_ajoute(self):
        self.installer("fr")
        installation.shutil.rmtree(self.logiciel / "Cryothèque.app")
        (self.logiciel / "Cryothèque (Windows).vbs").unlink()
        self.ranger()
        self.assertEqual([x.name for x in self.logiciel.iterdir()], ["logiciel"])


class DejaOuverte(unittest.TestCase):
    def test_second_double_clic(self):
        """Le second double-clic montre la fenêtre déjà ouverte, sans démarrer un second programme."""
        with tempfile.TemporaryDirectory() as t, mock.patch.object(serveur, "_ouvertes", return_value=Path(t) / "o.json"):
            self.assertIsNone(serveur.deja_ouverte(t))
            serveur.noter_ouverte(Path(t) / "autre", "http://127.0.0.1:8765/")
            serveur.noter_ouverte(t, "http://127.0.0.1:8765/")
            self.assertIsNone(serveur.deja_ouverte(Path(t) / "autre"))      # ce port sert maintenant un autre inventaire
            reponse = mock.MagicMock()
            reponse.__enter__.return_value.read.return_value = "<title>Cryothèque".encode()
            with mock.patch.object(serveur.urllib.request.OpenerDirector, "open", return_value=reponse), \
                    mock.patch.object(serveur, "_montrer") as montrer, mock.patch.object(serveur, "creer") as creer:
                serveur.ouvrir(t, "a", arret_auto=True, fenetre=True)
                montrer.assert_called_once_with("http://127.0.0.1:8765/", True)
                creer.assert_not_called()


class Fenetre(unittest.TestCase):
    def test_sans_navigateur_compatible(self):
        with mock.patch.object(shutil, "which", return_value=None):
            self.assertIsNone(fenetre.commande("http://127.0.0.1:1/", "linux"))
        with mock.patch.object(shutil, "which", side_effect=lambda n: "/usr/bin/chromium" if n == "chromium" else None):
            self.assertEqual(fenetre.commande("http://127.0.0.1:1/", "linux"),
                             ["/usr/bin/chromium", "--app=http://127.0.0.1:1/"])

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_fenetre_du_mac(self):
        from programme import copies, fenetre_mac
        fenetre_mac._charger()
        self.assertEqual(str(fenetre_mac.texte("Cryothèque −80 °C")), "Cryothèque −80 °C")
        self.assertTrue(fenetre_mac.classe("WKWebView"))
        with mock.patch.object(sys, "argv", ["/x/logiciel/cryotheque.pyz"]):
            c = fenetre_mac.commande("/x", "a")
        self.assertEqual(c[1:], ["-I", "/x/logiciel/cryotheque.pyz", "-d", "/x", "ouvrir", "--arret-auto", "--sans-navigateur",
                                 "--fenetre", "--auteur", "a"])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(copies, "dossier_personnel", return_value=Path(t)), \
                mock.patch.object(fenetre_mac, "Application") as application:
            # Une fenêtre qui s'est arrêtée brutalement avant d'afficher la page : cette fois, le navigateur.
            (Path(t) / "fenetre-en-essai").touch()
            self.assertFalse(fenetre_mac.montrer("/x"))
            application.assert_not_called()
            with mock.patch("sys.stdout"):
                self.assertTrue(fenetre_mac.montrer("/x"))
            application.return_value.tourner.assert_called_once_with()
            application.side_effect = AttributeError("macOS trop ancien")
            with mock.patch("sys.stdout"):
                self.assertFalse(fenetre_mac.montrer("/x") or fenetre_mac.montrer("/x"))

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_le_mac_ouvre_sa_fenetre_puis_a_defaut_le_navigateur(self):
        from programme import fenetre_mac
        for possible in (True, False):
            with mock.patch.object(fenetre_mac, "montrer", return_value=possible) as montrer, \
                    mock.patch.object(serveur, "ouvrir") as ouvrir:
                self.assertEqual(cli.main(["-d", ".", "ouvrir", "--fenetre", "--auteur", "a"]), 0)
            montrer.assert_called_once()
            self.assertEqual(ouvrir.called, not possible)

    def test_erreur_montree_sans_terminal(self):
        with mock.patch.object(cli, "lancer", side_effect=Erreur("USAGE", "Dossier introuvable")), \
                mock.patch.object(fenetre, "prevenir") as prevenir, \
                mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            self.assertNotEqual(cli.main(["-d", "x", "ouvrir", "--fenetre"]), 0)
        prevenir.assert_called_once_with("Dossier introuvable")


if __name__ == "__main__":
    unittest.main()
