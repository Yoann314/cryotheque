"""Ouvrir vite depuis un serveur : le logiciel copié sur le poste, le dernier état montré d'abord."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from outils.construire import PRINCIPAL
from programme import api, copies, lecture, lecture_rapide, poste, ressources, serveur, stockage
from programme.erreurs import Erreur
from tests.test_fluidite import FauxReseau
from tests.test_socle import Base


class DernierEtat(Base):
    def setUp(self):
        super().setUp()
        self.maison = TemporaryDirectory()
        self.addCleanup(self.maison.cleanup)
        for cible, nom, valeur in ((copies, "dossier_personnel", lambda: Path(self.maison.name)), (poste, "loin", lambda d: True)):
            m = mock.patch.object(cible, nom, valeur)
            m.start()
            self.addCleanup(m.stop)

    def garder(self, connue=None):
        return poste.garder_vue(self.d, "inventaire-1", lecture_rapide.etat(self.d), lecture_rapide.signature(self.d), connue)

    def test_garde_et_rend_le_meme_inventaire(self):
        self.assertIsNone(poste.derniere_vue(self.d))
        self.assertTrue(self.garder())
        vue = poste.derniere_vue(self.d)
        vrai = json.loads(json.dumps(lecture_rapide.etat(self.d), default=str))
        for cle in ("boites", "tubes", "appareils", "revision"):
            self.assertEqual(vue["etat"][cle], vrai[cle], cle)
        self.assertEqual(vue["inventaire"], "inventaire-1")
        self.assertFalse(self.garder(vue), "rien n'a changé : rien à récrire")

    def test_ne_montre_ni_verrou_ni_annulation_d_hier(self):
        etat = dict(lecture_rapide.etat(self.d), verrou=dict(auteur="Bob"), excel_ouvert=["~$A.xlsx"],
                    annulation=dict(annuler=True, retablir=True))
        poste.garder_vue(self.d, "i", etat, "s")
        vue = poste.derniere_vue(self.d)["etat"]
        self.assertIsNone(vue["verrou"])
        self.assertEqual(vue["excel_ouvert"], [])
        self.assertFalse(vue["annulation"]["annuler"])

    def test_une_vue_abimee_ou_d_une_autre_version_est_ignoree(self):
        self.garder()
        fichier = next((Path(self.maison.name) / "vues").glob("*.gz"))
        with mock.patch.object(poste, "__version__", "0.0.1"):
            self.assertIsNone(poste.derniere_vue(self.d))
        fichier.write_bytes(fichier.read_bytes()[:200])
        self.assertIsNone(poste.derniere_vue(self.d))
        fichier.write_bytes(b"")
        self.assertIsNone(poste.derniere_vue(self.d))

    def test_inventaire_absent_ou_sur_ce_poste(self):
        self.garder()
        with mock.patch.object(poste, "loin", lambda d: False):
            self.assertIsNone(poste.derniere_vue(self.d))
        lecture.chemins(self.d)["details"].unlink()
        self.assertIsNone(poste.derniere_vue(self.d), "le serveur ne répond pas : l'ouverture doit le dire")

    def test_les_inventaires_oublies_ne_restent_pas(self):
        vues = Path(self.maison.name) / "vues"
        vues.mkdir()
        vieux = vues / "autre.json.gz"
        vieux.write_bytes(b"x")
        os.utime(vieux, (time.time() - poste.GARDE - 60,) * 2)
        self.garder()
        self.assertFalse(vieux.exists())

    def ouvrir(self, page):
        """Une ouverture entière, sans port : `page` reçoit de quoi interroger le programme."""
        vus = {}

        class Faux:
            server_address, server_port, ferme = ("127.0.0.1", 8000), 8000, False

            def __init__(self, _adresse, gestionnaire):
                self.gestionnaire = gestionnaire

            def demander(self, chemin):
                demande = f"GET {chemin} HTTP/1.0\r\nHost: 127.0.0.1:8000\r\nX-Cryotheque: {self.jeton}\r\n\r\n"
                r = FauxReseau(demande.encode())
                self.gestionnaire(r, ("127.0.0.1", 1), self)
                return json.loads(r.sortie.getvalue().split(b"\r\n\r\n", 1)[1])

            def serve_forever(self):
                vus["page"] = page(self)
                for fil in [f for f in threading.enumerate() if f.name == "mise-a-niveau"]:
                    fil.join(30)

            def server_close(self):
                pass
        with mock.patch.object(serveur, "Serveur", Faux), mock.patch.object(serveur.noms_reseau, "garder_python_ensuite"), \
                mock.patch("programme.pdf_differe.demander"), mock.patch("sys.stdout"):
            serveur.ouvrir(self.d, "Ana", navigateur=False)
        return vus["page"]

    def test_la_seconde_ouverture_montre_le_dernier_etat_puis_le_vrai(self):
        premiere = self.ouvrir(lambda s: s.demander("/api/etat?premier=1"))
        self.assertNotIn("provisoire", premiere)
        boite = next(iter(premiere["boites"]))
        api.agir(self.d, dict(action="modifier", parametres=dict(boite=boite, contenu="Changée par un collègue"), appliquer=True), "Bob")

        def page(s):
            montre = s.demander("/api/etat?premier=1")
            return montre, s.demander(f"/api/etat?connu={montre['etat_id']}"), s.demander("/api/etat?premier=1")
        montre, vrai, ensuite = self.ouvrir(page)
        self.assertTrue(montre["provisoire"])
        self.assertEqual(montre["boites"][boite]["contenu"], premiere["boites"][boite]["contenu"])
        self.assertEqual(vrai["depuis"], montre["etat_id"], "seul l'écart avec ce qui est montré est envoyé")
        self.assertEqual(vrai["boites"]["change"][boite]["contenu"], "Changée par un collègue")
        self.assertNotIn("provisoire", ensuite, "une page rechargée reçoit le vrai état")
        self.assertEqual(poste.derniere_vue(self.d)["etat"]["boites"][boite]["contenu"], "Changée par un collègue")

    def test_un_inventaire_devenu_illisible_se_dit(self):
        self.ouvrir(lambda s: s.demander("/api/etat"))
        demandee = threading.Event()

        def illisible(*_a):
            demandee.wait(10)       # la lecture dure plus longtemps que l'affichage de la page
            raise Erreur("FICHIERS_INVALIDES", "Details.xlsx est illisible.")

        def page(s):
            montre = s.demander("/api/etat?premier=1")
            demandee.set()
            return montre, s.demander("/api/etat")
        with mock.patch.object(serveur.lecture_rapide, "etat", illisible):
            montre, vrai = self.ouvrir(page)
        self.assertTrue(montre["provisoire"])
        self.assertEqual(vrai["message"], "Details.xlsx est illisible.")


class LogicielSurLePoste(unittest.TestCase):
    """PRINCIPAL est le __main__ de l'archive : il se joue ici avec un programme factice et une maison provisoire."""

    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.d = Path(dossier.name)
        self.maison, self.serveur = self.d / "maison", self.d / "serveur"
        (self.serveur).mkdir()
        self.maison.mkdir()
        self.pyz = self.serveur / "cryotheque.pyz"
        self.fabriquer("1")

    def fabriquer(self, version, quand=1_700_000_000):
        import zipfile
        principal = PRINCIPAL.replace("s.st_dev == os.stat(maison).st_dev", "os.environ.get('PRES')")     # un autre disque
        self.assertNotEqual(principal, PRINCIPAL)
        with zipfile.ZipFile(self.pyz, "w") as z:
            z.writestr("__main__.py", principal)
            z.writestr("programme/__init__.py", "")
            z.writestr("programme/ressources.py", "origine = None\n")
            z.writestr("programme/cli.py", "import sys\nfrom . import ressources\n"
                                           f"def main():\n    print('{version}', __loader__.archive, sys.argv[0], ressources.origine)\n")
        os.utime(self.pyz, (quand, quand))

    def lancer(self, archive=None, **variables):
        env = dict(os.environ, HOME=str(self.maison), LOCALAPPDATA=str(self.maison), USERPROFILE=str(self.maison), **variables)
        env.pop("XDG_CACHE_HOME", None)
        p = subprocess.run([sys.executable, "-I", str(archive or self.pyz)], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.split()

    def copies(self):
        return sorted(self.maison.rglob("logiciel-*"))

    def test_se_copie_une_fois_et_garde_son_origine(self):
        version, tourne, appele, origine = self.lancer()
        copie, = self.copies()
        self.assertEqual((version, tourne, appele, origine), ("1", str(copie), str(self.pyz), str(self.pyz)))
        avant = copie.stat().st_mtime_ns
        self.assertEqual(self.lancer()[1], str(copie))
        self.assertEqual(copie.stat().st_mtime_ns, avant)
        # Le lanceur du Mac et la fenêtre prennent la copie directement.
        self.assertEqual(self.lancer(copie, CRYOTHEQUE_LOGICIEL=str(self.pyz)), ["1", str(copie), str(self.pyz), str(self.pyz)])

    def test_suit_les_mises_a_jour_et_oublie_les_vieilles_copies(self):
        self.lancer()
        ancienne, = self.copies()
        os.utime(ancienne, (time.time() - 40 * 86400,) * 2)
        self.fabriquer("2", 1_700_000_500)
        # Même demandée par l'ancienne copie, c'est la version posée sur le serveur qui s'ouvre.
        self.assertEqual(self.lancer(ancienne, CRYOTHEQUE_LOGICIEL=str(self.pyz))[0], "2")
        self.assertEqual(len(self.copies()), 1)
        self.assertNotEqual(self.copies()[0], ancienne)

    def test_sans_copie_possible_tourne_depuis_le_serveur(self):
        self.assertEqual(self.lancer(PRES="1"), ["1", str(self.pyz), str(self.pyz), "None"])
        self.assertEqual(self.copies(), [])
        cache = {"darwin": "Library", "win32": "Cryotheque"}.get(sys.platform, ".cache")
        (self.maison / cache).write_text("pas un dossier", encoding="utf-8")
        self.assertEqual(self.lancer()[1:], [str(self.pyz), str(self.pyz), "None"])

    def test_une_mise_a_jour_vise_l_archive_du_serveur(self):
        with mock.patch.object(ressources, "archive", lambda: "/copie/logiciel-1-2.pyz"):
            self.assertEqual(ressources.posee(), "/copie/logiciel-1-2.pyz")
            with mock.patch.object(ressources, "origine", "/Volumes/x/cryotheque.pyz"):
                self.assertEqual(ressources.posee(), "/Volumes/x/cryotheque.pyz")


class Historique(Base):
    def test_des_journaux_reunis_pendant_la_lecture_ne_manquent_pas(self):
        for n in range(3):
            api.agir(self.d, dict(action="renommer_inventaire", parametres=dict(nom=f"L{n}"), appliquer=True), "Ana")
        avant = stockage.lire_journal(self.d)
        stockage.oublier_journal(self.d)
        vrai, fait = stockage._octets_ou_rien, []

        def lire(chemin):
            if not fait:                # un autre poste réunit tout juste après la liste des fichiers
                fait.append(1)
                with mock.patch.object(stockage, "JOURNAL_REGROUPE", 0), mock.patch.object(stockage, "_lecture_journal", mock.MagicMock()):
                    stockage.regrouper_journal(self.d)
            return vrai(chemin)
        with mock.patch.object(stockage, "_octets_ou_rien", lire), mock.patch.object(stockage, "ensemble", lambda f, x: [f(e) for e in x]):
            self.assertEqual(sorted(map(repr, stockage.lire_journal(self.d))), sorted(map(repr, avant)))


if __name__ == "__main__":
    unittest.main()
