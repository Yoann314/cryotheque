"""Un serveur ouvert depuis un Mac ne retrouve que les noms aux accents décomposés : tout doit marcher quand même."""
import builtins
import errno
import io
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from programme import api, application, installation, lecture, noms_reseau, serveur
from tests import aides

nfd = lambda t: unicodedata.normalize("NFD", t)


@unittest.skipIf(os.name == "nt" or sys.version_info < (3, 11), "Python du paquet, sur un partage ouvert depuis un Mac")
class ServeurStrict(unittest.TestCase):
    """Imite ce serveur : liste en NFD, et « introuvable » pour tout nom en NFC."""

    def setUp(self):
        temporaire = tempfile.TemporaryDirectory()
        self.racine = Path(temporaire.name).resolve() / "partage"
        self.racine.mkdir()
        self.addCleanup(temporaire.cleanup)
        base = str(self.racine)

        def strict(f, combien):
            def appel(*a, **k):
                for chemin in a[:combien]:
                    texte = os.fspath(chemin) if isinstance(chemin, (str, os.PathLike)) else ""
                    if isinstance(texte, str) and texte != nfd(texte) and (texte.startswith(base) or not texte.startswith("/")):
                        raise FileNotFoundError(errno.ENOENT, "nom non décomposé", texte)
                return f(*a, **k)
            return appel
        noms = [(os, n, 1) for n in noms_reseau.UN_CHEMIN if hasattr(os, n)] + \
            [(os, n, 2) for n in noms_reseau.DEUX_CHEMINS] + [(os, "listdir", 1), (os, "scandir", 1),
                                                           (builtins, "open", 1), (io, "open", 1)]
        for module, nom, combien in noms:
            f = getattr(module, nom)
            neuf = strict(f, combien)
            for e in (os.supports_dir_fd, os.supports_fd, os.supports_follow_symlinks):
                if f in e:
                    e.add(neuf)
                    self.addCleanup(e.discard, neuf)
            remplacement = mock.patch.object(module, nom, neuf)
            remplacement.start()
            self.addCleanup(remplacement.stop)

    def activer(self):
        self.addCleanup(noms_reseau.activer(self.racine))

    def installation_d_avant(self):
        logiciel = self.racine / nfd("Équipe") / nfd("Cryothèque (software)")
        (logiciel / "logiciel").mkdir(parents=True)
        with zipfile.ZipFile(aides.DONNEES / "ancien-labo.zip") as z:
            for nom in (n for n in z.namelist() if not n.endswith("/")):
                # Comme dans un vrai paquet : les plans sont à côté du dossier du logiciel.
                cible = (logiciel.parent if nom in ("Cryothèque.xlsx", "Cryotheque.xlsx", "Plans.xlsx") else logiciel) / nfd(nom)
                cible.parent.mkdir(parents=True, exist_ok=True)
                cible.write_bytes(z.read(nom))
        app = logiciel / nfd("Cryothèque.app") / "Contents" / "MacOS"
        app.mkdir(parents=True)
        (app / "Cryotheque").write_text("#!/bin/sh\n", encoding="utf-8")
        (logiciel / "logiciel" / "cryotheque.pyz").write_bytes(b"")
        return logiciel

    def test_l_imitation_refuse_bien(self):
        (self.racine / nfd("é.txt")).write_text("x", encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            (self.racine / "é.txt").read_text(encoding="utf-8")
        self.activer()
        self.assertEqual((self.racine / "é.txt").read_text(encoding="utf-8"), "x")
        self.assertEqual([f.name for f in self.racine.iterdir()], ["é.txt"])
        self.assertEqual([f.name for f in self.racine.glob("é*")], ["é.txt"])

    def test_installation_mise_a_jour_puis_modifiee(self):
        logiciel = self.installation_d_avant()
        self.activer()
        logiciel = noms_reseau.lisible(logiciel)
        avant = {t.id: str(t) for t in application.consulter(logiciel)[1].apres.tubes}
        serveur.mettre_a_niveau(logiciel)
        pyz = logiciel / "logiciel" / "cryotheque.pyz"
        self.assertTrue(installation.ranger_inventaire(pyz, logiciel))
        installation.entretenir(pyz)
        inventaire = lecture.dossier_inventaire(logiciel)
        self.assertEqual(inventaire, logiciel / "logiciel" / "inventaire")
        apres = {t.id: str(t) for t in application.consulter(inventaire)[1].apres.tubes}
        self.assertTrue(avant)
        self.assertEqual(avant, apres)
        self.assertFalse((logiciel / "Cryothèque.app").exists())
        lanceurs = list(logiciel.parent.glob("*/Cryothèque (Mac).app/Contents/MacOS/Cryotheque"))
        self.assertEqual(len(lanceurs), 1, [str(p.relative_to(self.racine)) for p in logiciel.parent.rglob("*Mac*")])
        classeurs = [c for r, c in lecture.chemins(inventaire).items() if r.startswith("appareil:")]
        self.assertTrue(classeurs and all(c.exists() for c in classeurs))
        self.assertTrue(api.etat(inventaire))
        # Rien en double : un même nom écrit des deux façons ferait deux fichiers sur un disque Linux.
        noms = [str(p) for p in self.racine.rglob("*")]
        self.assertEqual(len(noms), len({unicodedata.normalize("NFC", n) for n in noms}))
        avant = {p: p.stat().st_mtime_ns for p in logiciel.parent.rglob("*.xlsx")}
        serveur.mettre_a_niveau(logiciel)
        self.assertEqual({p: p.stat().st_mtime_ns for p in logiciel.parent.rglob("*.xlsx")}, avant)


class PythonLocal(unittest.TestCase):
    def test_copie_complete_puis_reprise(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t) / "logiciel" / "python" / "mac-aarch64"
            (base / "bin").mkdir(parents=True)
            (base / "lib" / "python3.14").mkdir(parents=True)
            python = base / "bin" / "python3.14"
            python.write_text("x", encoding="utf-8")
            python.chmod(0o755)
            (base / "lib" / "python3.14" / "os.py").write_text("y", encoding="utf-8")
            cible = noms_reseau.garder_python(python, Path(t) / "cache")
            self.assertTrue((cible / "complet").exists() and (cible / "lib" / "python3.14" / "os.py").exists())
            if os.name == "posix":
                self.assertTrue(os.access(cible / "bin" / "python3.14", os.X_OK))
            self.assertEqual(noms_reseau.garder_python(python, Path(t) / "cache"), cible)
            python.write_text("nouveau", encoding="utf-8")
            neuve = noms_reseau.garder_python(python, Path(t) / "cache")
            self.assertEqual([x for x in (Path(t) / "cache").iterdir()], [neuve])

    def test_ailleurs_que_dans_le_paquet(self):
        self.assertIsNone(noms_reseau.garder_python("/usr/bin/env" if os.name == "posix" else sys.executable))


@unittest.skipIf(os.name == "nt", "Chemins d'un Mac")
class Montages(unittest.TestCase):
    def test_partage_reconnu(self):
        sortie = ("/dev/disk3s1 on / (apfs, local, journaled)\n"
                  "//p@s.lan/A/B on /Volumes/Équipe (smbfs, nodev, nosuid, mounted by p)\n")
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout=nfd(sortie))):
            self.assertEqual(noms_reseau.montage("/Volumes/Équipe/x"), ("/Volumes/Équipe", "smbfs"))
            self.assertEqual(noms_reseau.montage("/Users/p"), ("/", "apfs"))


if __name__ == "__main__":
    unittest.main()
