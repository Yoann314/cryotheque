"""Forme 3D des appareils (Y11, intégration des meubles) et création d'un tube avec un tag (Y06)."""

import tempfile
import unittest
from pathlib import Path

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import api, lecture, metier, structure
from programme.erreurs import Erreur


class FormeTroisD(unittest.TestCase):
    def setUp(self):
        self.inv, self.details = demos.labo_fictif()
        self.paillasse = next(a for a in self.inv.appareils if a.type == "paillasse")

    def test_modifier_la_forme_et_la_relire_dans_excel(self):
        structure.modifier_appareil(self.inv, self.paillasse.id, allure="incubateur")
        self.assertEqual(self.paillasse.allure, "incubateur")
        dossier = Path(tempfile.mkdtemp(prefix="cryo-forme-"))
        ecrire_inventaire(self.inv, dossier, **self.details)
        relu = lecture.lire(dossier).inv
        self.assertEqual(next(a for a in relu.appareils if a.id == self.paillasse.id).allure, "incubateur")
        self.assertEqual(api.rendu_appareil(relu, next(a for a in relu.appareils
                                                        if a.id == self.paillasse.id))["allure"], "incubateur")

    def test_forme_inconnue_refusee(self):
        with self.assertRaises(Erreur):
            structure.modifier_appareil(self.inv, self.paillasse.id, allure="soucoupe")
        self.assertEqual(self.paillasse.allure, "")

    def test_creation_avec_forme_et_description_conservee(self):
        app = structure.creer_appareil(self.inv, dict(
            nom="PLACARD 1", type="paillasse", temperature="ambiante", allure="placard",
            etages=[dict(disposition="ouverte", places=6)] * 4, gabarit_boite="GB08"))
        self.assertEqual(app.allure, "placard")
        self.assertEqual(structure.decrire(self.inv, app)["allure"], "placard")
        copie = structure.dupliquer_appareil(self.inv, app.id, "PLACARD 2")
        self.assertEqual(copie.allure, "placard")

    def test_la_forme_ne_change_pas_les_adresses(self):
        avant = api.rendu_appareil(self.inv, self.paillasse)["blocs"]
        structure.modifier_appareil(self.inv, self.paillasse.id, allure="armoire")
        self.assertEqual(api.rendu_appareil(self.inv, self.paillasse)["blocs"], avant)

    def test_generateur_conserve_un_rack_sur_mesure(self):
        app = structure.creer_appareil(self.inv, dict(
            nom="TEST ETAGES", type="vertical", temperature="-80 °C", allure="congelateur",
            etages=[dict(disposition="racks", racks=2, gabarit="GR04", tiroirs=2, places_tiroir=3)],
            gabarit_boite="GB01"))
        with tempfile.TemporaryDirectory(prefix="cryo-etages-") as dossier:
            ecrire_inventaire(self.inv, Path(dossier), **self.details)
            relu = lecture.lire(Path(dossier)).inv
            rack = next(r for r in relu.racks if r.appareil == app.id)
            gabarit = relu.g_rack(rack.gabarit)
            self.assertEqual((gabarit["tiroirs"], gabarit["places"]), (2, 3))


class TubeAvecTag(unittest.TestCase):
    def setUp(self):
        self.inv, _ = demos.labo_fictif()

    def boite(self, avec_tags):
        """Une boîte qui a des places libres ; ses tags (et leur héritage) sont réglés pour le test."""
        b = next(b for b in self.inv.boites if metier.positions_boite(self.inv, b) and any(
            not metier.tube_en(self.inv, b.id, p) for p in metier.positions_boite(self.inv, b)))
        tag = self.premier_tag()
        b.tags = [tag] if avec_tags else []
        b.heriter_tags = avec_tags
        return b

    def premier_tag(self):
        t = self.inv.tags[0]
        return t["nom"] if isinstance(t, dict) else t.nom

    def test_sans_tag_refuse_avec_message_simple(self):
        b = self.boite(avec_tags=False)
        avant = len(self.inv.tubes)
        with self.assertRaises(Erreur) as e:
            metier.ajouter_tubes(self.inv, b.id, ["Nouveau"], exiger_tag=True)
        self.assertIn("au moins un tag", e.exception.message)
        self.assertEqual(len(self.inv.tubes), avant)

    def test_nom_et_tag_acceptes(self):
        b = self.boite(avec_tags=False)
        tag = self.premier_tag()
        (t,) = metier.ajouter_tubes(self.inv, b.id, ["Nouveau"], tags=[tag], exiger_tag=True)
        self.assertEqual(t.tags, [tag])

    def test_le_tag_de_la_boite_suffit(self):
        b = self.boite(avec_tags=True)
        (t,) = metier.ajouter_tubes(self.inv, b.id, ["Nouveau"], exiger_tag=True)
        self.assertEqual(t.nom, "Nouveau")


if __name__ == "__main__":
    unittest.main()
