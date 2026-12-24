"""Les lanceurs sans terminal, seuls dans leur dossier, démarrent le bon programme avec les bons arguments."""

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
from programme import cli, fenetre, initialisation, installation, noms_reseau, serveur
from programme.erreurs import Erreur

FAUX_PYTHON = '#!/bin/sh\nprintf "%s\\n" "$@" > "$TRACE_LANCEUR.tmp"\nmv "$TRACE_LANCEUR.tmp" "$TRACE_LANCEUR"\necho http://127.0.0.1:1/\n'


class Lanceurs(unittest.TestCase):
    def setUp(self):
        self.temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporaire.cleanup)
        # Un espace et un accent dans le chemin, comme sur un vrai poste.
        self.vers = Path(self.temporaire.name).resolve() / "Équipe n° 1" / "Cryothèque (logiciel)"
        construire.depannage(self.vers)
        self.dossier = installation.poser_lanceurs(self.vers.parent, self.vers, "fr")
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
        subprocess.run([str(app / "Contents" / "MacOS" / "Cryotheque")], env=self.env, check=True, timeout=20)
        self.attendu()

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_dossier_du_logiciel_renomme(self):
        nouveau = self.vers.with_name("Le logiciel")
        self.vers.rename(nouveau)
        self.vers = nouveau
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

    def test_seuls_dans_leur_dossier(self):
        self.assertEqual(self.dossier, self.vers.parent / "Ouvrir Cryothèque")
        self.assertEqual({x.name for x in self.dossier.iterdir()}, set(installation.LANCEURS.values()))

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

    def installer(self, langue):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.equipe = Path(temporaire.name).resolve() / "Serveur" / "Cryothèque"
        self.logiciel = self.equipe / construire.SOUS_DOSSIER[langue]
        self.equipe.mkdir(parents=True)
        initialisation.creer(self.logiciel, langue)
        for role, chemin in installation.lecture.chemins(self.logiciel).items():    # comme un vrai paquet
            if role.startswith("appareil:"):
                (self.equipe / chemin.parent.name).mkdir(exist_ok=True)
                chemin.rename(self.equipe / chemin.parent.name / chemin.name)
        page = next(self.logiciel.glob("Cryoth*.xlsx"))
        page.rename(self.equipe / page.name)
        (self.logiciel / "logiciel").mkdir()
        self.pyz = self.logiciel / "logiciel" / "cryotheque.pyz"
        self.pyz.write_bytes(b"")
        ancien = self.logiciel / "Cryothèque.app" / "Contents" / "MacOS" / "Cryotheque"
        ancien.parent.mkdir(parents=True)
        ancien.write_text("#!/bin/sh\n", encoding="utf-8")
        (self.logiciel / "Cryothèque (Windows).vbs").write_text("x", encoding="utf-8")
        (self.logiciel / "LISEZ-MOI.pdf").write_bytes(b"ancien guide")
        os.utime(self.logiciel / "LISEZ-MOI.pdf", (1, 1))

    def test_lanceurs_ranges_et_guides_a_jour(self):
        for langue, attendu in installation.DOSSIER.items():
            with self.subTest(langue=langue):
                self.installer(langue)
                installation.entretenir(self.pyz)
                self.assertEqual({x.name for x in (self.equipe / attendu).iterdir()},
                                 {"Cryothèque (Mac).app", "Cryothèque (Windows).vbs"})     # celui de Linux n'y était pas
                self.assertFalse((self.logiciel / "Cryothèque.app").exists())
                self.assertFalse((self.logiciel / "Cryothèque (Windows).vbs").exists())
                self.assertTrue((self.logiciel / "LISEZ-MOI.pdf").read_bytes().startswith(b"%PDF"))
                self.assertIn(construire.SOUS_DOSSIER[langue],
                              (self.equipe / attendu / "Cryothèque (Windows).vbs").read_text(encoding="utf-16"))
                avant = {p: p.stat().st_mtime_ns for p in self.equipe.rglob("*") if p.is_file()}
                with mock.patch.object(installation, "guide_pdf", side_effect=AssertionError("guide refait pour rien")):
                    installation.entretenir(self.pyz)
                self.assertEqual({p: p.stat().st_mtime_ns for p in self.equipe.rglob("*") if p.is_file()}, avant)

    def test_sans_lanceur_rien_n_est_ajoute(self):
        self.installer("fr")
        installation.shutil.rmtree(self.logiciel / "Cryothèque.app")
        (self.logiciel / "Cryothèque (Windows).vbs").unlink()
        installation.entretenir(self.pyz)
        self.assertFalse((self.equipe / "Ouvrir Cryothèque").exists())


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

    def test_erreur_montree_sans_terminal(self):
        with mock.patch.object(cli, "lancer", side_effect=Erreur("USAGE", "Dossier introuvable")), \
                mock.patch.object(fenetre, "prevenir") as prevenir, \
                mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            self.assertNotEqual(cli.main(["-d", "x", "ouvrir", "--fenetre"]), 0)
        prevenir.assert_called_once_with("Dossier introuvable")


if __name__ == "__main__":
    unittest.main()
