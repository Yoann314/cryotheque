"""Frigo à tiroirs dessiné : tiroirs de tailles différentes, couches de boîtes, nom du labo, salles.

La façade (« 1=2x3, 2=1x2 / 3=1x1 ») survit à l'aller-retour par Configuration.xlsx ; redessiner un
frigo garde chaque boîte dans son tiroir et refuse de retirer un tiroir occupé.
"""

from modeles.generateur.modele import lire_facade, rangees_tiroirs
from programme import api
from programme.erreurs import Erreur

from .test_socle import Base


def appliquer(test, action, **parametres):
    return api.agir(test.d, dict(action=action, parametres=parametres, appliquer=True), "test")


FACADE = [[dict(places=6, largeur=2, couches=3)],
          [dict(places=4, largeur=1, couches=2), dict(places=4, largeur=1, couches=2)]]


class FacadeTiroirs(Base):
    def creer(self):
        r = appliquer(self, "creer_appareil", description=dict(
            nom="DESSIN", type="tiroirs", temperature="+4 °C", rangees_tiroirs=FACADE))
        self.assertTrue(r["applique"])
        inv = self.etat().apres
        return inv, next(a for a in inv.appareils if a.nom == "DESSIN")

    def test_creation_et_relecture(self):
        inv, app = self.creer()
        self.assertEqual(lire_facade(app.facade_tiroirs), [[(3, 2, 3)], [(1, 1, 2), (2, 1, 2)]])
        self.assertEqual([t.places for t in inv.tiroirs_de(app.id)], [4, 4, 6])
        rangees = rangees_tiroirs(app, inv.tiroirs_de(app.id))
        self.assertEqual([[(t.numero, l, c) for t, l, c in r] for r in rangees], [[(3, 2, 3)], [(1, 1, 2), (2, 1, 2)]])

    def test_façade_inchangée_garde_les_numéros(self):
        inv, app = self.creer()
        avant = [(t.id, t.numero) for t in inv.tiroirs_de(app.id)]
        facade = api.rendu_appareil(inv, app)["rangees_tiroirs"]
        appliquer(self, "remodeler_tiroirs", appareil=app.id, rangees=facade)
        self.assertEqual([(t.id, t.numero) for t in self.etat().apres.tiroirs_de(app.id)], avant)

    def test_redessiner_garde_les_boites(self):
        inv, app = self.creer()
        r = appliquer(self, "ranger", contenu="Anticorps", ou="DESSIN-2-1")
        self.assertTrue(r["applique"], r)
        # T2 passe en haut, élargi ; un nouveau tiroir apparaît ; T3 (vide) disparaît.
        r = appliquer(self, "remodeler_tiroirs", appareil=app.id, rangees=[
            [dict(numero=2, places=8, largeur=3, couches=2)],
            [dict(numero=1, places=6, largeur=1, couches=3), dict(places=2, largeur=1, couches=1)]])
        self.assertTrue(r["applique"], r)
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "DESSIN")
        self.assertEqual(sorted((t.numero, t.places) for t in inv.tiroirs_de(app.id)), [(1, 6), (2, 2), (3, 8)])
        boite = next(b for b in inv.boites if b.contenu == "Anticorps")
        self.assertEqual((boite.tiroir, boite.place), (3, 1))
        # Retirer le tiroir qui contient la boîte est refusé.
        with self.assertRaises(Erreur):
            appliquer(self, "remodeler_tiroirs", appareil=app.id, rangees=[[dict(numero=1, places=6)]])

    def test_nom_du_labo_et_salles(self):
        self.assertTrue(appliquer(self, "renommer_inventaire", nom="Labo B414")["applique"])
        inv, app = self.creer()
        self.assertEqual(inv.nom, "Labo B414")
        self.assertTrue(appliquer(self, "modifier_appareil", appareil=app.id, piece="Salle froide")["applique"])
        self.assertTrue(appliquer(self, "renommer_salle", ancien="Salle froide", nom="Salle 204")["applique"])
        inv = self.etat().apres
        self.assertEqual(next(a for a in inv.appareils if a.nom == "DESSIN").piece, "Salle 204")
