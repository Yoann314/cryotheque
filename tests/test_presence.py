"""Qui regarde ou modifie quoi : deux ordinateurs, un même dossier, et rien qui ralentisse ou bloque."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from programme import presence


class DeuxOrdinateurs(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory(prefix="cryo-presence-")
        self.addCleanup(dossier.cleanup)
        self.d = Path(dossier.name)
        (self.d / "historique").mkdir()
        self.ana, self.bob = self.ordinateur(), self.ordinateur()

    def ordinateur(self, loin=True):
        p = presence.Presence(self.d)
        p.loin = loin
        p.passage = time.monotonic()        # aucun fil : le test fait les passages lui-même
        p.pause = 10 ** 6
        return p

    def dire(self, p, nom, **ou):
        with patch.object(presence, "APRES_UN_GESTE", 10 ** 6):
            return p.signaler("page", nom, **ou)

    def fichiers(self):
        return sorted(p.name for p in (self.d / "historique" / "presence").glob("*"))

    def test_chacun_voit_l_autre_et_pas_soi(self):
        self.dire(self.ana, "Ana", appareil="AP1", boite="BX1", modifie=True)
        self.ana.passer()
        self.dire(self.bob, "Bob", appareil="AP1")
        self.bob.passer()
        self.assertEqual(self.dire(self.bob, "Bob", appareil="AP1"), [dict(nom="Ana", appareil="AP1", boite="BX1", modifie=True)])
        self.assertEqual(self.dire(self.bob, "ana"), [])
        self.ana.passer()
        self.assertEqual([p["nom"] for p in self.dire(self.ana, "Ana")], ["Bob"])

    def test_programme_ferme_disparait(self):
        self.dire(self.ana, "Ana", appareil="AP1")
        self.ana.passer()
        self.bob.passer()
        self.ana.fermer()
        self.assertEqual(self.fichiers(), [])
        self.bob.passer()
        self.assertEqual(self.dire(self.bob, "Bob"), [])

    def test_ordinateur_eteint_oublie_meme_si_les_horloges_different(self):
        self.dire(self.ana, "Ana", appareil="AP1")
        self.ana.passer()
        fichier = self.d / "historique" / "presence" / self.ana.nom
        os.utime(fichier, (time.time() - 3600,) * 2)        # son horloge retarde d'une heure
        self.bob.passer()
        self.assertEqual(self.dire(self.bob, "Bob"), [])
        os.utime(fichier, (time.time() - 3560,) * 2)        # mais son fichier bouge : la personne est bien là
        self.bob.passer()
        self.assertEqual(len(self.dire(self.bob, "Bob")), 1)
        plus_tard = time.monotonic() + presence.MUET + 1
        with patch.object(presence.time, "monotonic", return_value=plus_tard):
            self.bob.passer()
            self.assertEqual(self.dire(self.bob, "Bob"), [])

    def test_discret_n_ecrit_rien_et_voit_quand_meme(self):
        self.dire(self.ana, "Ana", appareil="AP1")
        self.ana.passer()
        self.dire(self.bob, "Bob", appareil="AP1", discret=True)
        self.bob.passer()
        self.assertEqual(self.fichiers(), [self.ana.nom])
        self.assertEqual(len(self.dire(self.bob, "Bob", discret=True)), 1)
        self.dire(self.ana, "Ana", discret=True)
        self.ana.passer()
        self.assertEqual(self.fichiers(), [])

    def test_dossier_de_l_ordinateur_reste_intact_tant_qu_on_y_est_seul(self):
        seul = self.ordinateur(loin=False)
        self.dire(seul, "Ana", appareil="AP1")
        seul.passer()
        self.assertFalse((self.d / "historique" / "presence").exists())
        self.dire(self.bob, "Bob", appareil="AP1")
        self.bob.passer()
        seul.passer()
        self.assertEqual(len(self.fichiers()), 2)

    def test_inchange_n_est_pas_reecrit(self):
        self.dire(self.ana, "Ana", appareil="AP1")
        self.ana.passer()
        with patch.object(Path, "write_bytes", side_effect=AssertionError("réécrit pour rien")):
            self.ana.passer()

    def test_fichier_coupe_ou_piege(self):
        self.dire(self.ana, "Ana", appareil="AP1")
        self.ana.passer()
        self.bob.passer()
        fichier = self.d / "historique" / "presence" / self.ana.nom
        fichier.write_bytes(b'{"version": 1, "pers')
        self.bob.passer()
        self.assertEqual(len(self.dire(self.bob, "Bob")), 1)        # on garde ce qu'on savait
        fichier.write_bytes(json.dumps(dict(personnes=[dict(nom=["x"]), 3, dict(nom="A\x00\n" + "a" * 500, boite=dict(), modifie="oui", autre=1)])).encode())
        self.bob.passer()
        self.assertEqual(self.dire(self.bob, "Bob"), [dict(nom="A" + "a" * 59, appareil="", boite="", modifie=False)])

    def test_ne_jamais_attendre_un_serveur_qui_ne_repond_pas(self):
        lent = presence.Presence(self.d)
        lent.loin = True
        with patch.object(presence.Presence, "passer", side_effect=lambda: time.sleep(.5)):
            debut = time.monotonic()
            lent.signaler("page", "Ana", appareil="AP1")
            lent.signaler("page", "Ana", appareil="AP2")
            self.assertLess(time.monotonic() - debut, .2)
            lent.fil.join()
        self.assertGreaterEqual(lent.pause, 5)

    def test_dossier_introuvable_sans_erreur(self):
        p = presence.Presence(self.d / "absent" / "encore")
        p.loin = True
        with patch.object(Path, "mkdir", side_effect=PermissionError):
            p.signaler("page", "Ana", appareil="AP1")
            if p.fil:
                p.fil.join()
        self.assertEqual(p.signaler("page", "Ana"), [])


if __name__ == "__main__":
    unittest.main()
