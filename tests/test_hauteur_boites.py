"""Une boîte trop haute (boîte à Falcon debout) n'entre pas dans un tiroir de rack."""

import unittest

from modeles.generateur import demos
from modeles.generateur.modele import gabarit_boite

from programme import metier
from programme.erreurs import Erreur


class HauteurBoites(unittest.TestCase):
    def setUp(self):
        self.inv, _ = demos.exemple_fifi()
        for g in ("GB01", "GB14", "GB15"):
            self.inv.gabarits_boites.setdefault(g, gabarit_boite(g))
        self.rack = next((a, c) for a, c in metier.places_libres(self.inv)
                         if not a.hierarchie_libre and c[1] is not None)

    def adresse(self, place):
        app, cle = place
        return metier.adresse_de(self.inv, app.id, cle)

    def test_boite_falcon_refusee_dans_un_rack(self):
        self.assertEqual(metier.hauteur_max_place(self.inv, *self.rack), 5.5)
        with self.assertRaises(Erreur) as e:
            metier.ranger(self.inv, "Falcon", self.adresse(self.rack), gabarit="GB14")
        self.assertIn("trop haute", str(e.exception))

    def test_formats_incompatibles_et_changement_sur_place(self):
        for gid in ("GB09", "GB12", "GB13", "GB16", "GB17", "GBL100", "GBF15", "GBF50"):
            with self.subTest(gid=gid):
                self.inv.gabarits_boites[gid] = gabarit_boite(gid)
                with self.assertRaises(Erreur):
                    metier.ranger(self.inv, "Essai", self.adresse(self.rack), gabarit=gid)
        b = metier.ranger(self.inv, "Grille", self.adresse(self.rack), gabarit="GB01")
        with self.assertRaises(Erreur):
            metier.apercu_changement_format_boite(self.inv, b.id, "GBL100")
        self.assertEqual(b.gabarit, "GB01")

    def test_boite_standard_acceptee_dans_un_rack(self):
        b = metier.ranger(self.inv, "Cryotubes", self.adresse(self.rack), gabarit="GB01")
        self.assertEqual(metier.cle_place(b), self.rack[1])

    def test_deplacement_vers_un_rack_refuse(self):
        haute = metier.ranger(self.inv, "Falcon", "premiere-libre", gabarit="GB01")
        haute.gabarit = "GB15"
        with self.assertRaises(Erreur):
            metier.deplacer(self.inv, haute.id, self.adresse(self.rack))

    def test_premiere_place_libre_saute_les_racks(self):
        try:
            b = metier.ranger(self.inv, "Falcon", "premiere-libre", gabarit="GB14")
        except Erreur as e:
            self.assertIn("Aucune place libre", str(e))
            return
        app = next(a for a in self.inv.appareils if a.id == b.appareil)
        self.assertIsNone(metier.hauteur_max_place(self.inv, app, metier.cle_place(b)))


if __name__ == "__main__":
    unittest.main()
