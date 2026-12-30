"""Le Python livré se met à jour à côté de l'ancien : vérifié, essayé, et l'ancien reste prêt à servir."""
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from outils import construire
from programme import installation, python_portable as pp
from programme import mise_a_jour as maj
from programme.erreurs import Erreur
from tests.test_lanceurs_sans_terminal import FAUX_PYTHON

NOUVEAU = "3.14.99-20270101"


def archive_unix(contenu):
    tampon = io.BytesIO()
    with tarfile.open(fileobj=tampon, mode="w:gz") as t:
        for nom, octets, mode in (("python/bin/python3.14", contenu.encode(), 0o755), ("python/bin/pip3", b"x", 0o755),
                                  ("python/lib/python3.14/os.py", b"# os\n", 0o644),
                                  ("python/lib/python3.14/test/gros.py", b"x" * 1000, 0o644)):
            m = tarfile.TarInfo(nom)
            m.size, m.mode = len(octets), mode
            t.addfile(m, io.BytesIO(octets))
        lien = tarfile.TarInfo("python/lib/lien.py")
        lien.type, lien.linkname = tarfile.SYMTYPE, "python3.14/os.py"
        t.addfile(lien)
    return tampon.getvalue()


def archive_windows():
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, octets in (("python.exe", b"MZ"), ("pythonw.exe", b"MZw"), ("python314._pth", b"python314.zip\n.\n"),
                            ("python314.zip", b"zip")):
            z.writestr(nom, octets)
    return tampon.getvalue()


class Reponse(io.BytesIO):
    headers = {}


class PythonPortable(unittest.TestCase):
    def setUp(self):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name).resolve() / "Équipe n° 1"
        self.vers = self.racine / "Cryothèque (logiciel)"
        self.pythons = self.vers / "logiciel" / "python"
        construire.depannage(self.vers)
        installation.poser_lanceurs(self.vers, "fr")
        self.pyz = self.vers / "logiciel" / "cryotheque.pyz"
        self.pyz.write_bytes(b"programme")
        version, _, edition = NOUVEAU.partition("-")
        for nom, valeur in (("VERSION", version), ("EDITION", edition)):
            p = patch.object(pp, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.essais = []

    def origine(self, sys_, contenu=FAUX_PYTHON):
        python = self.pythons / sys_ / "bin" / "python3.14"
        python.parent.mkdir(parents=True)
        python.write_text(contenu, encoding="utf-8")
        python.chmod(0o755)

    def poser(self, sys_, octets, empreinte=None, essayer=None):
        table = {sys_: ("https://exemple.invalid/python", empreinte or hashlib.sha256(octets).hexdigest())}
        with patch.dict(pp.ARCHIVES, table):
            pp.installer(self.pyz, sys_, lambda _adresse: Reponse(octets), essayer or (lambda *a: self.essais.append(a)))

    def reste(self):
        return sorted(p.name for p in self.pythons.iterdir())

    def test_version_actuelle(self):
        self.assertIsNone(pp.installee(self.pythons, "mac-aarch64"))        # Python de l'ordinateur : rien à mettre à jour
        self.assertFalse(pp.a_poser(self.pythons, "mac-aarch64"))
        self.origine("mac-aarch64")
        self.assertEqual(pp.installee(self.pythons, "mac-aarch64"), pp.PREMIERE)
        self.assertTrue(pp.a_poser(self.pythons, "mac-aarch64"))
        (self.pythons / "mac-aarch64" / pp.SON_NOM).write_text("3.14.100-20270201\n")
        self.assertFalse(pp.a_poser(self.pythons, "mac-aarch64"))            # jamais en arrière
        (self.pythons / "mac-aarch64.txt").write_text("3.15.0-20280101\n")   # désigne un Python qui n'est pas là
        self.assertEqual(pp.installee(self.pythons, "mac-aarch64"), "3.14.100-20270201")

    def test_un_seul_fichier_sur_mac_et_linux(self):
        self.origine("mac-aarch64")
        self.poser("mac-aarch64", archive_unix("#!/bin/sh\n"))
        self.assertEqual(self.reste(), ["mac-aarch64", "mac-aarch64.txt", f"nouveau-mac-aarch64-{NOUVEAU}.tgz"])
        self.assertEqual(pp.installee(self.pythons, "mac-aarch64"), NOUVEAU)
        with tarfile.open(self.pythons / f"nouveau-mac-aarch64-{NOUVEAU}.tgz") as t:
            noms = {m.name: m for m in t.getmembers()}
        self.assertTrue(noms["./lib/lien.py"].isfile())
        if os.name == "posix":          # Windows n'a pas ce droit, et n'y prépare jamais que son propre Python
            self.assertTrue(noms["./bin/python3.14"].mode & 0o100)
        self.assertIn("./complet", noms)
        self.assertFalse([n for n in noms if "pip3" in n or "/test/" in n])
        self.assertEqual(len(self.essais), 1)

    def test_un_dossier_a_cote_sur_windows(self):
        self.origine("windows-amd64")
        self.poser("windows-amd64", archive_windows())
        neuf = self.pythons / f"nouveau-windows-amd64-{NOUVEAU}"
        self.assertEqual((neuf / "pythonw.exe").read_bytes(), b"MZw")
        self.assertTrue((neuf / "python314._pth").read_text().startswith("..\\..\\cryotheque.pyz"))
        self.assertEqual(self.essais[0][1].name, "python.exe")
        self.assertTrue((self.pythons / "windows-amd64").is_dir())

    def test_refuse_un_fichier_inattendu_ou_un_python_qui_n_ouvre_pas(self):
        self.origine("mac-aarch64")

        def rate(*_a):
            raise Erreur("MAJ_REFUSEE", "non")
        for options in (dict(empreinte="0" * 64), dict(essayer=rate)):
            with self.subTest(options=options), self.assertRaises(Erreur):
                self.poser("mac-aarch64", archive_unix("#!/bin/sh\n"), **options)
            self.assertEqual(self.reste(), ["mac-aarch64"])

    def test_garde_celui_d_avant_et_celui_d_origine(self):
        self.origine("mac-aarch64")
        for nom in ("3.14.12-20270101", "3.14.13-20270101", "3.14.9-20260101"):
            (self.pythons / f"nouveau-mac-aarch64-{nom}.tgz").write_bytes(b"")
        self.poser("mac-aarch64", archive_unix("#!/bin/sh\n"))
        self.assertEqual(self.reste(), ["mac-aarch64", "mac-aarch64.txt", "nouveau-mac-aarch64-3.14.13-20270101.tgz",
                                        f"nouveau-mac-aarch64-{NOUVEAU}.tgz"])

    # --- Les lanceurs

    def lancer(self, commande, systeme):
        trace, maison = self.racine / "trace", self.racine / "maison"
        trace.unlink(missing_ok=True)
        maison.mkdir(exist_ok=True)
        env = dict(os.environ, HOME=str(maison), TRACE_LANCEUR=str(trace), TMPDIR=str(self.racine))
        env.pop("XDG_CACHE_HOME", None)
        subprocess.run(commande, env=env, check=True, timeout=20, stdin=subprocess.DEVNULL)
        fin = time.monotonic() + 10
        while not trace.exists() and time.monotonic() < fin:
            time.sleep(.05)
        return trace.read_text(encoding="utf-8").splitlines()[0]

    @staticmethod
    def python_qui_dit(nom):
        """Répond à l'essai du lanceur, puis note qui a été lancé."""
        return FAUX_PYTHON.replace("#!/bin/sh\n", '#!/bin/sh\n[ "$2" = -c ] && exit 0\n').replace('"$@"', nom)

    def essayer_lanceur(self, commande, systeme):
        arches = [f"{systeme}-aarch64", f"{systeme}-x86_64"]
        for sys_ in arches:
            self.origine(sys_, self.python_qui_dit("ancien"))
        self.assertEqual(self.lancer(commande, systeme), "ancien")
        for sys_ in arches:
            self.poser(sys_, archive_unix(self.python_qui_dit("nouveau")))
        self.assertEqual(self.lancer(commande, systeme), "nouveau")
        for p in self.pythons.glob("nouveau-*"):        # déjà déplié sur cet ordinateur : le serveur n'est plus relu
            p.write_bytes(b"abime")
        self.assertEqual(self.lancer(commande, systeme), "nouveau")
        for p in self.racine.glob("maison/**/portable-*/bin/python3.14"):
            p.write_text("#!/bin/sh\nexit 1\n")         # refusé par cet ordinateur : retour à celui d'origine
        self.assertEqual(self.lancer(commande, systeme), "ancien")
        for sys_ in arches:
            (self.pythons / f"{sys_}.txt").write_text('$(touch piege)"; exit 1\n')
        self.assertEqual(self.lancer(commande, systeme), "ancien")

    @unittest.skipUnless(sys.platform == "darwin", "macOS requis")
    def test_lanceur_mac(self):
        self.essayer_lanceur([str(self.vers / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque")], "mac")

    @unittest.skipUnless(os.name == "posix", "Interpréteur POSIX requis")
    def test_lanceur_linux(self):
        self.essayer_lanceur(["/bin/sh", str(self.vers / "logiciel" / "depannage" / "Ouvrir Cryothèque (Linux).sh")], "linux")

    def test_lanceur_windows_dit_ou_chercher(self):
        texte = (self.vers / "Cryothèque (Windows).vbs").read_bytes().decode("utf-16")
        self.assertIn('"nouveau-" & systeme & "-" & nom & "\\pythonw.exe"', texte)
        self.assertLess(texte.index("If neuf <>"), texte.index("If Not fait And fso.FileExists(py)"))

    def test_installation_existante_recoit_les_lanceurs_de_depannage(self):
        script = self.vers / "logiciel" / "depannage" / "Ouvrir Cryothèque (Linux).sh"
        attendu = script.read_bytes()
        script.write_bytes(b"ancien")
        installation.ranger_lanceurs(self.racine, self.vers, "fr")
        self.assertEqual(script.read_bytes(), attendu)

    def test_programme_construit_sous_windows(self):
        """Ses modèles ont des fins de ligne Windows ; les lanceurs de Mac et de Linux n'en gardent aucune."""
        vrai = installation.ressources.lire
        depannage = [self.vers / "logiciel" / "depannage" / f"Ouvrir Cryothèque ({s}" for s in ("Mac).command", "Linux).sh")]
        for p in depannage:
            p.write_bytes(b"ancien")
        with patch.object(installation.ressources, "lire", lambda nom: vrai(nom) if nom.endswith(".icns")
                          else vrai(nom).replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")):
            installation.ranger_lanceurs(self.racine, self.vers, "fr")
        mac = self.vers / "Cryothèque (Mac).app" / "Contents" / "MacOS" / "Cryotheque"
        for p in (*depannage, mac, self.vers / installation.LANCEURS["Linux"]):
            self.assertNotIn(b"\r", p.read_bytes(), p.name)
        texte = (self.vers / "Cryothèque (Windows).vbs").read_bytes().decode("utf-16")
        self.assertNotIn("\r\r", texte)
        self.assertEqual(texte.count("\n"), texte.count("\r\n"))

    # --- Dans le suivi des mises à jour

    def suivi(self):
        with patch.object(maj.ressources, "posee", return_value=str(self.pyz)), \
                patch.object(maj, "edition", return_value=dict(version="1", date="2027", commit="c")):
            s = maj.Suivi(self.vers)
        s.installee = lambda: s.en_marche
        return s

    def test_un_essai_manque_n_est_pas_recommence_chaque_jour(self):
        self.origine("mac-aarch64")
        octets, s = archive_unix("#!/bin/sh\n"), self.suivi()
        table = {"mac-aarch64": ("https://exemple.invalid/python", hashlib.sha256(octets).hexdigest())}
        with patch.dict(pp.ARCHIVES, table), patch.object(pp, "systeme", return_value="mac-aarch64"), \
                patch.object(maj, "_ouvrir_adresse", side_effect=lambda _a: Reponse(octets)) as ouvrir:
            with patch.object(maj, "essayer", side_effect=Erreur("MAJ_REFUSEE", "non")), self.assertRaises(Erreur):
                s.poser_python()
            self.assertFalse(s.poser_python())
            self.assertEqual(ouvrir.call_count, 1)
            s.regler(python_echec="")
            with patch.object(maj, "essayer"):
                self.assertTrue(s.poser_python())
                self.assertFalse(s.poser_python())
        self.assertFalse((s.base / maj.VERROU).exists())
        self.assertEqual(pp.installee(self.pythons, "mac-aarch64"), NOUVEAU)

    def test_python_deplie_puis_oublie(self):
        cache = self.racine / "cache"
        for nom, age in (("portable-3.14.12-20270101", 100), ("portable-3.14.13-20270101", 10)):
            (cache / nom).mkdir(parents=True)
            (cache / nom / "complet").write_text("oui")
            quand = time.time() - age * 86400
            os.utime(cache / nom / "complet", (quand, quand))
        pp.ranger_cet_ordinateur(cache)
        self.assertEqual([p.name for p in cache.iterdir()], ["portable-3.14.13-20270101"])


if __name__ == "__main__":
    unittest.main()
