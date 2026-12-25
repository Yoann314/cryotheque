"""Alerte de stock d'une boîte : seuil, liste à recommander, lien du fournisseur."""

import unittest
from collections import Counter

from programme import api
from programme.erreurs import Erreur
from .test_socle import Base


class Stocks(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def setUp(self):
        super().setUp()
        inv = self.etat().apres
        restes = Counter(t.boite for t in inv.tubes if t.statut in ("present", "sorti"))
        ident, self.n = restes.most_common(1)[0]
        self.b = inv.boite(ident)

    def stocks(self):
        return api.calcul(self.d, dict(calcul="stocks", parametres={}))

    def alertes(self):
        return [a for a in api.etat(self.d)["alertes"] if a["type"] == "stock_bas"]

    def test_seuil_alerte_et_retour(self):
        self.assertEqual(self.stocks(), dict(a_commander=0, boites=[]))
        self.agir("modifier", boite=self.b.id, stock_min=self.n - 1)
        self.assertEqual(self.etat().apres.boite(self.b.id).stock_min, self.n - 1)      # relu dans Excel
        self.assertEqual((self.stocks()["a_commander"], self.alertes()), (0, []))
        t = next(t for t in self.etat().apres.tubes if t.boite == self.b.id and t.statut == "present")
        self.agir("modifier_tube", tube=t.id, statut="epuise")
        self.assertEqual([(a["boite"], a["reste"], a["seuil"]) for a in self.alertes()], [(self.b.id, self.n - 1, self.n - 1)])
        self.agir("modifier_lien_fournisseur", quoi=f"contenu:{self.b.id}", lien="www.exemple.com/fbs")
        ligne = self.stocks()["boites"][0]
        self.assertEqual((ligne["a_commander"], ligne["lien"]), (True, "https://www.exemple.com/fbs"))
        self.agir("modifier", boite=self.b.id, stock_min=0)
        self.assertEqual(self.stocks()["boites"], [])

    def test_refus(self):
        for v in ("beaucoup", -2, 100000):
            with self.assertRaises(Erreur, msg=str(v)):
                self.agir("modifier", boite=self.b.id, stock_min=v)
        with self.assertRaises(Erreur):
            self.agir("modifier_lien_fournisseur", quoi="contenu:BX99999", lien="www.exemple.com")


if __name__ == "__main__":
    unittest.main()
