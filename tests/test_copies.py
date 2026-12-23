"""Sauvegarde automatique hors du dossier de l'inventaire."""
import base64
import io
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from outils.site_demo import inventaire
from programme import copies, importation, lecture, sauvegarde
from programme.erreurs import Erreur


class Copies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        modele = tempfile.TemporaryDirectory()
        cls.addClassCleanup(modele.cleanup)
        cls.modele = Path(inventaire.creer(Path(modele.name) / "labo"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.labo = Path(shutil.copytree(self.modele, self.base / "labo"))
        self.ailleurs = self.base / "disque"
        self.ailleurs.mkdir()
        (self.base / "maison").mkdir()
        maison = patch.object(copies.Path, "home", return_value=self.base / "maison")
        maison.start()
        self.addCleanup(maison.stop)
        self.copies = copies.Copies(self.labo)

    def agir(self, **demande):
        self.copies.agir(demande)
        self.copies.fil.join(60)
        return self.copies.etat()

    def test_copie_puis_restauration(self):
        etat = self.agir(action="dossier", dossier=str(self.ailleurs))
        self.assertIsNone(etat["erreur"])
        self.assertEqual(len(etat["copies"]), 1)
        self.assertFalse(self.copies.a_faire())
        archive = self.copies.archives()[0]
        rendue = sauvegarde.restaurer(archive, self.base / "rendue")
        self.assertEqual(lecture.lire(rendue).inv.id, lecture.lire(self.labo).inv.id)
        petite = base64.b64decode(self.copies.agir(dict(action="extraire", nom=archive.name))["contenu"])
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(petite)).namelist()), 3 + len(lecture.lire(self.labo).inv.appareils))
        self.assertEqual(importation.lire(archive.name, petite)["type"], "archive")

    def test_repart_seulement_si_un_classeur_change_meme_ouvert_dans_excel(self):
        self.agir(action="dossier", dossier=str(self.ailleurs))
        classeur = lecture.chemins(self.copies.source)["details"]
        os.utime(classeur, ns=(1, 1))
        self.assertTrue(self.copies.a_faire())
        (classeur.parent / f"~${classeur.name}").write_text("ouvert")
        self.assertIsNone(self.agir(action="copier")["erreur"])
        self.assertFalse(self.copies.a_faire())

    def test_fermeture_et_disque_absent(self):
        self.agir(action="dossier", dossier=str(self.ailleurs))
        os.utime(lecture.chemins(self.copies.source)["details"], ns=(1, 1))
        self.ailleurs.rename(self.base / "débranché")
        self.copies.a_la_fermeture()  # ne bloque pas
        etat = self.agir(action="copier")
        self.assertIn("introuvable", etat["erreur"])
        self.assertFalse(etat["alerte"])
        self.copies.regler(faite=time.time() - 4 * 86400)
        self.assertTrue(self.copies.etat()["alerte"])
        self.assertFalse(self.ailleurs.exists())  # rien n'est recréé sur le disque local à la place du disque absent
        (self.base / "débranché").rename(self.ailleurs)
        self.copies.a_la_fermeture()
        self.assertFalse(self.copies.a_faire())
        self.assertFalse(self.copies.etat()["alerte"])

    def test_dossiers_refuses(self):
        for dossier in ("", "relatif", str(self.base / "absent"), str(self.labo), str(self.copies.source / "historique")):
            with self.subTest(dossier=dossier), self.assertRaises(Erreur):
                self.copies.agir(dict(action="dossier", dossier=dossier))
        for nom in ("../x.zip", "2026-01-01 10h00.zip"):
            with self.assertRaises(Erreur):
                self.copies.agir(dict(action="extraire", nom=nom))

    def test_copie_abimee(self):
        self.agir(action="dossier", dossier=str(self.ailleurs))
        archive = self.copies.archives()[0]
        archive.write_bytes(b"abime")
        with self.assertRaises(Erreur):
            self.copies.extraire(archive.name)

    def test_rotation(self):
        noms = {f"2026-{m:02}-{j:02} {h:02}h00.zip" for m in range(1, 13) for j in range(1, 29) for h in (9, 18)}
        gardees = copies.a_garder(noms)
        self.assertEqual(len([n for n in gardees if n >= "2026-11-27"]), 30)
        self.assertTrue(all("18h00" in n for n in gardees))
        self.assertEqual({n[:7] for n in gardees}, {f"2026-{m:02}" for m in range(1, 13)})
        self.assertEqual(copies.a_garder(gardees), gardees)

    def test_les_autres_fichiers_du_dossier_restent(self):
        self.agir(action="dossier", dossier=str(self.ailleurs))
        etranger = self.copies.rangement() / "these.zip"
        etranger.write_text("x")
        for j in range(1, 29):
            for h in (8, 9):
                (self.copies.rangement() / f"2020-01-{j:02} {h:02}h00.zip").write_text("x")
        self.agir(action="copier")
        self.assertTrue(etranger.exists())
        self.assertEqual(len(self.copies.archives()), 29)

    def test_en_mode_partage_un_autre_poste_ne_choisit_pas_le_dossier(self):
        partagee = copies.Copies(self.labo, partage=True)
        self.assertFalse(partagee.etat()["possible"])
        with self.assertRaises(Erreur):
            partagee.agir(dict(action="dossier", dossier=str(self.ailleurs)))


if __name__ == "__main__":
    unittest.main()
