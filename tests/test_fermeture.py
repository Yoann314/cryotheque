"""Fermer Cryothèque ferme aussi son programme : rien ne continue de tourner derrière."""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from programme import serveur

RACINE = Path(__file__).resolve().parent.parent


class FenetreFermee(unittest.TestCase):
    def vie(self, derniere, fermeture, fenetre):
        t = time.monotonic()
        s = SimpleNamespace(vie=dict(derniere=derniere and t - derniere, fermeture=fermeture and t - fermeture))
        with mock.patch.dict(os.environ, {serveur.FENETRE: str(fenetre)} if fenetre else {}):
            return serveur._vie_de_la_page(s)

    @unittest.skipIf(os.name == "nt", "la fenêtre du Mac")
    def test_la_fenetre_partie_le_programme_suit(self):
        mort = subprocess.Popen([sys.executable, "-c", ""])
        mort.wait()
        self.assertTrue(self.vie(None, None, mort.pid), "fermée avant d'avoir affiché la page")
        self.assertTrue(self.vie(4, 3, mort.pid))
        self.assertFalse(self.vie(4, None, mort.pid), "une autre page parle encore")
        self.assertTrue(self.vie(75, None, mort.pid))
        self.assertFalse(self.vie(None, None, os.getpid()), "la fenêtre attend encore")
        self.assertFalse(self.vie(4, 3, os.getpid()), "la page se recharge peut-être")

    def test_sans_fenetre_rien_ne_change(self):
        self.assertFalse(self.vie(None, None, None))
        self.assertFalse(self.vie(60, None, None))
        self.assertTrue(self.vie(60, 13, None))

    def test_une_lecture_bloquee_ne_retient_pas_python(self):
        code = ("from concurrent.futures import ThreadPoolExecutor\nimport time\nfrom programme import serveur\n"
                "ThreadPoolExecutor(1).submit(time.sleep, 60)\nserveur._dernier_souffle(.5)\n")
        debut = time.monotonic()
        subprocess.run([sys.executable, "-c", code], cwd=RACINE, env={**os.environ, "PYTHONPATH": str(RACINE)}, timeout=30, check=True)
        self.assertLess(time.monotonic() - debut, 20)


    def test_un_serveur_coupe_ne_garde_pas_python_en_vie(self):
        """Onglet fermé, tout est bloqué (même l'écriture des classeurs) : le programme s'arrête quand même."""
        code = ("import time\nfrom types import SimpleNamespace\nfrom programme import serveur\n"
                "s = SimpleNamespace(relance=False, vie=dict(derniere=time.monotonic() - 99, fermeture=time.monotonic() - 50))\n"
                "import threading\nthreading.Thread(target=time.sleep, args=(60,)).start()\nserveur._couperet(s, limite=.5, pas=.1)\n")
        debut = time.monotonic()
        subprocess.run([sys.executable, "-c", code], cwd=RACINE, env={**os.environ, "PYTHONPATH": str(RACINE)}, timeout=30, check=True)
        self.assertLess(time.monotonic() - debut, 20)

    def test_une_page_rouverte_garde_le_programme(self):
        s = SimpleNamespace(relance=False)
        vies = iter([True, True, False, True])
        def vie(_):
            try:
                return next(vies)
            except StopIteration:
                s.relance = True
                return False
        # Une horloge à nous : sur une machine chargée, de vraies pauses de quelques centièmes durent trop longtemps.
        heure = [0]
        horloge = SimpleNamespace(monotonic=lambda: heure[0], sleep=lambda n: heure.__setitem__(0, heure[0] + n))
        with mock.patch.object(serveur, "_vie_de_la_page", vie), mock.patch.object(serveur, "time", horloge), \
                mock.patch.object(serveur, "_dernier_souffle") as fin:
            serveur._couperet(s, limite=5, pas=3)
        fin.assert_not_called()


if __name__ == "__main__":
    unittest.main()
