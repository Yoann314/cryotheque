"""Contrôle physique : tout est là, manquants, tubes retrouvés ou en plus, boîte introuvable."""

import unittest
from datetime import date

from programme import api
from programme.erreurs import Erreur
from .test_socle import Base


class Controle(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def setUp(self):
        super().setUp()
        inv = self.etat().apres
        self.b = next(b for b in inv.boites if sum(t.boite == b.id and t.statut == "present" for t in inv.tubes) > 2)
        self.tubes = [t for t in inv.tubes if t.boite == self.b.id and t.statut == "present"]
        self.autre = next(b for b in inv.boites if b.id != self.b.id and b.appareil == self.b.appareil)

    def boite_lue(self):
        return self.etat().apres.boite(self.b.id)

    def tube(self, ident):
        return next(t for t in self.etat().apres.tubes if t.id == ident)

    def bilan(self, **p):
        return api.calcul(self.d, dict(calcul="controle", parametres=p))

    def test_tout_est_la(self):
        avant = self.bilan()
        self.agir("controler_boite", boite=self.b.id)
        b = self.boite_lue()          # relu depuis le classeur Excel de l'appareil
        self.assertEqual((b.verifiee_le, b.verifiee_par, b.constat), (date.today(), "Ada", "conforme"))
        apres = self.bilan()
        self.assertEqual(apres["a_controler"], avant["a_controler"] - 1)
        self.assertEqual(apres["boites"], avant["boites"])
        faits = api.calcul(self.d, dict(calcul="activite", parametres={}))["entrees"][0]["faits"]
        self.assertEqual([(f["geste"], f["nombre"]) for f in faits], [("controle", 1)])
        self.assertFalse(self.coherent() if callable(getattr(self, "coherent", None)) else None)

    def test_ecarts(self):
        manquant, sorti = self.tubes[0], self.tubes[1]
        place = self.etat().apres.position_texte(manquant)
        self.agir("modifier_tube", tube=sorti.id, statut="sorti")
        self.agir("controler_boite", boite=self.b.id, manquants=[manquant.id], retrouves=[sorti.id],
                  trouves=[dict(position=place, nom="Inconnu 1")])
        inv = self.etat().apres
        self.assertEqual(self.tube(manquant.id).statut, "perdu")
        self.assertEqual(self.tube(sorti.id).statut, "present")
        nouveau = next(t for t in inv.tubes if t.nom == "Inconnu 1")
        self.assertEqual((nouveau.boite, inv.position_texte(nouveau)), (self.b.id, place))
        self.assertEqual(self.boite_lue().constat, "ecarts")
        # Le tube perdu réapparaît plus tard, dans la même boîte.
        self.agir("modifier_tube", tube=nouveau.id, statut="jete")
        self.agir("controler_boite", boite=self.b.id, trouves=[dict(position=place, tube=manquant.id)])
        self.assertEqual((self.tube(manquant.id).statut, self.etat().apres.position_texte(self.tube(manquant.id))), ("present", place))

    def test_boite_introuvable_puis_retrouvee(self):
        self.agir("controler_boite", boite=self.b.id, introuvable=True)
        self.assertEqual(self.boite_lue().constat, "introuvable")
        self.assertEqual(self.bilan(appareil=self.b.appareil)["introuvables"], 1)
        self.agir("controler_boite", boite=self.b.id)
        self.assertEqual(self.bilan()["introuvables"], 0)

    def test_un_pret_n_est_pas_un_manque(self):
        t = self.tubes[0]
        self.agir("emprunter", objet=t.id, emprunteur="Boris")
        with self.assertRaises(Erreur):
            self.agir("controler_boite", boite=self.b.id, manquants=[t.id])
        self.agir("controler_boite", boite=self.b.id, retrouves=[t.id])
        inv = self.etat().apres
        self.assertFalse([e for e in inv.emprunts if not e["rendu_le"]])
        self.assertEqual(self.tube(t.id).statut, "present")

    def test_refus(self):
        for p in (dict(boite="BX999"), dict(boite=self.b.id, manquants=["TU99999"]), dict(boite=self.autre.id, manquants=[self.tubes[0].id]),
                  dict(boite=self.b.id, manquants="TU1"), dict(boite=self.b.id, introuvable=True, manquants=[self.tubes[0].id])):
            with self.assertRaises(Erreur, msg=str(p)):
                self.agir("controler_boite", **p)

    def test_corbeille_et_retour_gardent_le_controle(self):
        self.agir("controler_boite", boite=self.b.id)
        self.agir("retirer", boite=self.b.id)
        self.agir("restaurer", id=self.b.id, type_objet="boite")
        self.assertEqual((self.boite_lue().verifiee_le, self.boite_lue().constat), (date.today(), "conforme"))


if __name__ == "__main__":
    unittest.main()
