"""Durée de garde : règles, liste de ce qui est à éliminer, dates gardées dans Excel, élimination tracée."""

import unittest
from collections import Counter
from datetime import date, timedelta

from programme import api, garde
from programme.erreurs import Erreur
from .test_socle import Base

HIER, DEMAIN = (date.today() - timedelta(days=1)).isoformat(), (date.today() + timedelta(days=1)).isoformat()


class Garde(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def liste(self, **parametres):
        return api.calcul(self.d, dict(calcul="a_eliminer", parametres=parametres))

    def setUp(self):
        super().setUp()
        self.inv = self.etat().apres
        presents = [t for t in self.inv.tubes if t.statut == "present"]
        self.boite = self.inv.boite(Counter(t.boite for t in presents).most_common(1)[0][0])
        self.tubes = [t for t in presents if t.boite == self.boite.id]

    def test_plus_mois(self):
        self.assertEqual(garde.plus_mois(date(2024, 1, 31), 1), date(2024, 2, 29))
        self.assertEqual(garde.plus_mois(date(2025, 11, 30), 3), date(2026, 2, 28))
        self.assertEqual(garde.plus_mois(date(2026, 12, 5), 12), date(2027, 12, 5))

    def test_rien_sans_reglage(self):
        self.assertEqual(self.liste()["lots"], [])
        self.assertFalse(any("garde_fin" in t for t in api.etat(self.d)["tubes"].values()))

    def test_date_de_la_boite_puis_du_tube(self):
        self.agir("modifier", boite=self.boite.id, garder_jusqu_au=HIER)
        self.assertEqual(self.etat().apres.boite(self.boite.id).garder_jusqu_au.isoformat(), HIER)      # relue dans Excel
        lot, = self.liste()["lots"]
        self.assertEqual((lot["boite"], lot["entiere"], len(lot["tubes"])), (self.boite.id, True, len(self.tubes)))
        # Un tube gardé plus longtemps retient sa boîte.
        garde_un = self.tubes[0].id
        self.agir("modifier_tube", tube=garde_un, garder_jusqu_au=DEMAIN)
        self.assertEqual(next(t for t in self.etat().apres.tubes if t.id == garde_un).garder_jusqu_au.isoformat(), DEMAIN)
        lot, = self.liste()["lots"]
        self.assertEqual((lot["entiere"], len(lot["tubes"])), (False, len(self.tubes) - 1))
        self.assertTrue(self.liste(jours=30)["lots"][0]["entiere"])
        etat = api.etat(self.d)
        self.assertEqual((etat["tubes"][garde_un]["garde_fin"], etat["tubes"][garde_un]["garde_selon"]), (DEMAIN, "tube"))
        self.assertEqual([(a["boite"], a["tubes"], a["entiere"]) for a in etat["alertes"] if a["type"] == "a_eliminer"],
                         [(self.boite.id, len(self.tubes) - 1, False)])
        self.agir("modifier_lot", objets=[self.boite.id, garde_un], valeurs=dict(garder_jusqu_au=""))
        self.assertEqual(self.liste()["lots"], [])

    def test_duree_d_un_type(self):
        t = next(t for t in self.tubes if t.type_echantillon)
        self.agir("modifier_tube", tube=t.id, congele="2019-06-15")
        self.agir("modifier_duree_garde", type=t.type_echantillon, mois=60)
        ty = next(x for x in self.etat().apres.types if x["nom"] == t.type_echantillon)
        self.assertEqual(ty["garde_mois"], 60)      # relue dans Excel
        r = self.liste()
        self.assertEqual(r["durees"], {t.type_echantillon: 60})
        ligne = next(x for lot in r["lots"] for x in lot["tubes"] if x["tube"] == t.id)
        self.assertEqual((ligne["fin"], ligne["selon"]), ("2024-06-15", "type"))
        # Un tube précieux échappe à la durée de son type.
        self.agir("modifier_tube", tube=t.id, precieux=True)
        self.assertNotIn(t.id, [x["tube"] for lot in self.liste()["lots"] for x in lot["tubes"]])
        self.agir("modifier_duree_garde", type=t.type_echantillon, mois="")
        self.assertNotIn("garde_mois", next(x for x in self.etat().apres.types if x["nom"] == t.type_echantillon))

    def test_eliminer(self):
        self.agir("modifier", boite=self.boite.id, garder_jusqu_au=HIER)
        un = self.tubes[0]
        self.agir("eliminer", objets=[un.id])
        self.assertEqual(next(t for t in self.etat().apres.tubes if t.id == un.id).statut, "jete")
        self.assertNotIn(un.id, [x["tube"] for x in self.liste()["lots"][0]["tubes"]])
        prete = self.tubes[1]
        emprunt = self.agir("emprunter", objet=prete.id, emprunteur="Ben", retour_prevu="")["resultat"]
        with self.assertRaises(Erreur):
            self.agir("eliminer", objets=[self.boite.id])
        self.agir("rendre_emprunt", emprunt=emprunt)
        self.agir("eliminer", objets=[self.boite.id] + [t.id for t in self.tubes[1:]])
        apres = self.etat().apres
        self.assertFalse(any(b.id == self.boite.id for b in apres.boites))
        self.assertEqual(self.liste()["lots"], [])
        self.assertIn(self.boite.id, [x["id"] for x in api.etat(self.d)["corbeille"]])

    def test_personne(self):
        self.agir("modifier", boite=self.boite.id, garder_jusqu_au=HIER, tags="Zoé Garde")
        self.assertEqual(len(self.liste(personne="Zoé Garde")["lots"]), 1)
        self.agir("ajouter_tag", nom="Quelqu'un", categorie="Personne")
        self.assertEqual(self.liste(personne="Quelqu'un")["lots"], [])

    def test_refus(self):
        for action, parametres in (("modifier", dict(boite=self.boite.id, garder_jusqu_au="bientôt")),
                                   ("modifier_duree_garde", dict(type=self.inv.types[0]["nom"], mois="dix")),
                                   ("modifier_duree_garde", dict(type="Inconnu", mois=3)),
                                   ("eliminer", dict(objets=["BX99999"])), ("eliminer", dict(objets=[]))):
            with self.assertRaises(Erreur, msg=str(parametres)):
                self.agir(action, **parametres)
        with self.assertRaises(Erreur):
            self.liste(jours=-3)


if __name__ == "__main__":
    unittest.main()
