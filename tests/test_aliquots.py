"""Utiliser et aliquoter un tube ; changer la taille d'un Falcon couché."""

import tempfile
import unittest
from pathlib import Path

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import lecture, metier, quantites, structure
from programme.erreurs import Erreur


class Aliquots(unittest.TestCase):
    def setUp(self):
        inv, details = demos.labo_fictif()
        with tempfile.TemporaryDirectory(prefix="cryo-aliquots-") as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            self.inv = lecture.lire(Path(dossier)).inv   # la lecture complète les gabarits
        app = structure.creer_appareil(self.inv, dict(
            nom="ESSAI", type="paillasse", temperature="ambiante", allure="placard",
            etages=[dict(disposition="ouverte", places=4)], gabarit_boite="GB01"))
        pris = {t.boite for t in self.inv.tubes}   # des boîtes à la corbeille gardent leur numéro
        self.couches = metier.ranger(self.inv, "Falcon", "ESSAI-1-1", ids_pris=pris, gabarit="GB10")
        self.grille = metier.ranger(self.inv, "Aliquots", "ESSAI-1-2", ids_pris=pris, gabarit="GB01")
        self.source = metier.ajouter_tubes(self.inv, self.couches.id, ["Milieu"], type_tube="Tube 15 mL")[0]
        self.assertEqual(app.nom, "ESSAI")

    def test_un_falcon_couche_passe_de_15_a_50(self):
        metier.modifier_tube(self.inv, self.source.id, type_tube="Tube 50 mL")
        self.assertEqual(self.source.type_tube, "Tube 50 mL")

    def test_dans_une_autre_boite_avec_une_unite_voisine(self):
        self.source.quantite = "5 mL"
        self.source.champs["personnel_microtubes"] = "[]"
        enfants = quantites.creer_aliquots(self.inv, self.source.id, 5, "200 µL", vers=self.grille.id)
        self.assertEqual({t.boite for t in enfants}, {self.grille.id})
        self.assertEqual({t.quantite for t in enfants}, {"200 µL"})
        self.assertEqual(self.source.quantite, "4 mL")
        self.assertNotIn("Tube 15 mL", {t.type_tube for t in enfants})
        self.assertTrue(all(t.issu_de == self.source.id and "personnel_microtubes" not in t.champs for t in enfants))

    def test_sans_quantite_connue_rien_n_est_decompte(self):
        enfants = quantites.creer_aliquots(self.inv, self.source.id, 2, "", vers=self.grille.id)
        self.assertEqual([t.quantite for t in enfants], ["", ""])
        self.assertFalse(self.source.quantite)

    def test_le_tube_fini_libere_sa_place(self):
        self.source.quantite = "1 mL"
        quantites.creer_aliquots(self.inv, self.source.id, 2, "0,5 mL", vers=self.grille.id, epuiser=True)
        self.assertEqual(self.source.statut, "epuise")

    def test_utiliser_en_microlitres_puis_finir(self):
        self.source.quantite = "1 mL"
        self.assertEqual(quantites.consommer(self.inv, self.source.id, "250 µL"), "0.75 mL")
        quantites.consommer(self.inv, self.source.id, "0,75 mL", epuiser=True)
        self.assertEqual(self.source.statut, "epuise")

    def test_refus_explicites(self):
        self.source.quantite = "1 mL"
        for quantite, vers in (("2 mL", self.grille.id), ("1 mg", self.grille.id), ("0,1 mL", self.couches.id)):
            with self.subTest(quantite=quantite), self.assertRaises(Erreur):
                quantites.creer_aliquots(self.inv, self.source.id, 4, quantite, vers=vers)


if __name__ == "__main__":
    unittest.main()
