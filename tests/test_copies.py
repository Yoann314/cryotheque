"""Sauvegarde automatique hors du dossier de l'inventaire."""
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from outils.site_demo import inventaire
from programme import api, application, copies, historique, initialisation, lecture, metier, reprise, sauvegarde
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
        self.assertEqual(self.copies.designee(etat["copies"][0]["id"]), archive)

    def test_les_etats_d_avant_ne_partent_qu_une_fois(self):
        def ecrire(nom):
            application.executer(self.labo, lambda c: metier.modifier(c.inv, boite, nom) and None, appliquer=True, auteur="Ada")
        boite = application.consulter(self.labo)[1].apres.boites[0].id
        for nom in ("Un", "Deux", "Trois"):
            ecrire(nom)
        etat = self.agir(action="dossier", dossier=str(self.ailleurs))
        self.assertIsNone(etat["erreur"])
        voisins = self.copies.rangement() / sauvegarde.ETATS
        premiers = {p.name: p.stat().st_mtime_ns for p in voisins.iterdir()}
        self.assertEqual({n[:-4] for n in premiers}, {x["id"] for x in historique.lister(self.labo)})
        with zipfile.ZipFile(self.copies.archives()[0]) as z:
            self.assertFalse([n for n in z.namelist() if n.startswith("historique/sauvegardes/")])

        ecrire("Quatre")
        time.sleep(0.01)
        self.agir(action="copier")
        apres = {p.name: p.stat().st_mtime_ns for p in voisins.iterdir()}
        self.assertEqual(len(apres), len(premiers) + 1)
        self.assertEqual({n: apres[n] for n in premiers}, premiers)

        # Un dossier neuf et un inventaire vide retrouvent chaque état, relisible en entier.
        archive = self.copies.archives()[0]
        rendue = sauvegarde.restaurer(archive, self.base / "rendue")
        neuf = initialisation.creer(self.base / "neuf")
        api.agir(neuf, dict(action="reprendre_sauvegarde", parametres=dict(fichier=str(archive)), appliquer=True), "Ada")
        for dossier in (rendue, neuf):
            lus = {b.contenu for x in historique.lister(dossier) for b in historique.lire(dossier, x["id"]).inv.boites if b.id == boite}
            self.assertLessEqual({"Un", "Deux", "Trois"}, lus)
        self.assertEqual([Path(x["chemin"]).name for x in reprise.chercher(self.copies.rangement())], [p.name for p in self.copies.archives()])

        # Retiré par la rotation, un état part aussi d'ici ; perdu par accident, il y reste.
        premier, second = sorted(x["id"] for x in historique.lister(self.labo))[:2]
        (self.labo / "historique" / "sauvegardes" / f"{premier}.zip").unlink()
        ecrire("Cinq")
        self.agir(action="copier")
        self.assertTrue((voisins / f"{premier}.zip").exists())
        (self.labo / "historique" / "rotations.csv").write_text(f"date;sauvegarde;état\n2026;{premier};supprimée\n", encoding="utf-8")
        ecrire("Six")
        self.agir(action="copier")
        self.assertFalse((voisins / f"{premier}.zip").exists())
        self.assertTrue((voisins / f"{second}.zip").exists())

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

    def test_copie_abimee(self):
        self.agir(action="dossier", dossier=str(self.ailleurs))
        archive = self.copies.archives()[0]
        archive.write_bytes(b"abime")
        with self.assertRaises(Erreur), reprise.ouvrir(archive):
            pass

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
