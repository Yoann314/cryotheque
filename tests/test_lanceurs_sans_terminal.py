"""Les lanceurs sans terminal démarrent le bon programme, avec les bons arguments."""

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
from programme import cli, fenetre
from programme.erreurs import Erreur

FAUX_PYTHON = '#!/bin/sh\nprintf "%s\\n" "$@" > "$TRACE_LANCEUR.tmp"\nmv "$TRACE_LANCEUR.tmp" "$TRACE_LANCEUR"\n'


class Lanceurs(unittest.TestCase):
    def setUp(self):
        self.temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporaire.cleanup)
        # Un espace et un accent dans le chemin, comme sur un vrai poste.
        self.vers = Path(self.temporaire.name).resolve() / "Équipe n° 1" / "Cryothèque (logiciel)"
        construire.lanceurs(self.vers, "fr")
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
        app = self.vers / "Cryothèque.app"
        subprocess.run(["/usr/bin/plutil", "-lint", str(app / "Contents" / "Info.plist")], check=True, capture_output=True)
        subprocess.run([str(app / "Contents" / "MacOS" / "Cryotheque")], env=self.env, check=True, timeout=20)
        self.attendu()

    @unittest.skipUnless(os.name == "posix", "Interpréteur POSIX requis")
    def test_raccourci_linux(self):
        self.faux_python("linux")
        fichier = self.vers / "Cryothèque (Linux).desktop"
        lignes = dict(x.split("=", 1) for x in fichier.read_text(encoding="utf-8").splitlines() if "=" in x)
        self.assertEqual(lignes["Terminal"], "false")
        # Règles du format : « \\ » d'abord, puis les guillemets, lus comme ceux du shell ; %k = ce fichier.
        ligne = lignes["Exec"].replace("\\\\", "\\")
        self.assertTrue(ligne.endswith(" %k"))
        subprocess.run(["/bin/sh", "-c", ligne[:-2] + '"$K"'], env=dict(self.env, K=str(fichier)), check=True, timeout=20)
        self.attendu()

    def test_windows_sans_fenetre_noire(self):
        octets = (self.vers / "Cryothèque (Windows).vbs").read_bytes()
        self.assertIn(octets[:2], (b"\xff\xfe", b"\xfe\xff"))
        texte = octets.decode("utf-16")
        self.assertIn("pythonw.exe", texte)
        self.assertIn("ouvrir --arret-auto --fenetre", texte)
        self.assertNotRegex(texte, r"@[A-Z]+@")
        self.assertTrue((self.vers / "logiciel" / "depannage" / "Ouvrir Cryothèque (Windows).bat").exists())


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
