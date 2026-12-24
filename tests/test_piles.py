"""Boîtes et objets empilés, étagères des congélateurs à tiroirs, piles libres des étages à racks."""

import json
import unittest

from modeles.generateur import supports
from programme import api, gabarits, metier, objets_poses, structure
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base as Dossier


def frigo(nom="FRIGO", etages=None):
    return dict(nom=nom, type="vertical", temperature="4 °C", allure="frigo", etages=etages or [
        dict(disposition="ouverte", places=6, colonnes_plateau=3, rangees_plateau=2, hauteur_utile=32)])


def moins20(rangees, nom="M20"):
    return dict(nom=nom, type="tiroirs", temperature="-20 °C", rangees_tiroirs=rangees)


class Base(Dossier):
    def inv(self):
        return self.etat().apres

    def boite(self, contenu):
        return next(b for b in self.inv().boites if b.contenu == contenu)

    def ou(self, contenu):
        return metier.adresse(self.inv(), self.boite(contenu))

    def ranger(self, contenu, ou, **p):
        return appliquer(self, "ranger", contenu=contenu, ou=ou, **p)["resultat"]

    def app(self, nom):
        inv = self.inv()
        return next(a for a in inv.appareils if a.nom == nom)


class Etagere(Base):
    def setUp(self):
        super().setUp()
        appliquer(self, "creer_appareil", description=frigo())
        for nom in ("Bas", "Milieu", "Haut"):
            self.ranger(nom, "FRIGO-1-2", empiler=True)

    def test_une_pile_se_relit_et_se_dessine(self):
        self.assertEqual([self.ou(n) for n in ("Bas", "Milieu", "Haut")], ["FRIGO-1-2", "FRIGO-1-8", "FRIGO-1-14"])
        inv = self.inv()
        a = next(a for a in inv.appareils if a.nom == "FRIGO")
        rendu = api.rendu_appareil(inv, a)
        self.assertEqual([(e["couche"], e["sur"]) for e in rendu["empiles"]], [(1, "FRIGO-1-2"), (2, "FRIGO-1-2")])
        self.assertEqual(len(rendu["blocs"][0]["lignes"]), 1)
        self.assertEqual(len(api.rendu_appareil(inv, a, couches=True)["blocs"][0]["lignes"]), 3)
        # Une case libre reste au sol : la pile n'ajoute pas de fausses places.
        libres = [metier.adresse_de(inv, a.id, c) for _x, c in metier.places_libres(inv, "FRIGO")]
        self.assertEqual(libres, [f"FRIGO-1-{n}" for n in (1, 3, 4, 5, 6)])

    def test_retirer_une_boite_fait_descendre_celles_du_dessus(self):
        appliquer(self, "retirer", boite=self.boite("Bas").id)
        self.assertEqual([self.ou(n) for n in ("Milieu", "Haut")], ["FRIGO-1-2", "FRIGO-1-8"])

    def test_deplacer_seule_ou_avec_ce_qu_elle_porte(self):
        appliquer(self, "deplacer", boite=self.boite("Milieu").id, vers="FRIGO-1-4")
        self.assertEqual([self.ou(n) for n in ("Bas", "Haut", "Milieu")], ["FRIGO-1-2", "FRIGO-1-8", "FRIGO-1-4"])
        appliquer(self, "deplacer", boite=self.boite("Bas").id, vers="FRIGO-1-4", empiler=True, avec_dessus=True)
        self.assertEqual([self.ou(n) for n in ("Milieu", "Bas", "Haut")], ["FRIGO-1-4", "FRIGO-1-10", "FRIGO-1-16"])

    def test_remonter_une_boite_en_haut_de_sa_pile(self):
        appliquer(self, "deplacer", boite=self.boite("Bas").id, vers="FRIGO-1-2", empiler=True)
        self.assertEqual([self.ou(n) for n in ("Milieu", "Haut", "Bas")], ["FRIGO-1-2", "FRIGO-1-8", "FRIGO-1-14"])

    def test_la_hauteur_de_l_etagere_limite_la_pile(self):
        for i in range(3):
            self.ranger(f"Encore {i}", "FRIGO-1-2", empiler=True)
        with self.assertRaises(Erreur):
            self.ranger("De trop", "FRIGO-1-2", empiler=True)

    def test_objet_sur_boite_et_boite_sur_objet(self):
        a = self.app("FRIGO")
        appliquer(self, "ajouter_objet_pose", appareil=a.id, plateau=1, colonne=2, rangee=1, type="schott",
                  nom="Milieu de culture", empiler=True)
        o = next(o for o in self.inv().objets_poses if o.nom == "Milieu de culture")
        self.assertEqual(objets_poses.niveau(o), 3)
        self.ranger("Sur le flacon", "FRIGO-1-2", empiler=True)
        self.assertEqual(self.ou("Sur le flacon"), "FRIGO-1-26")
        # L'objet retiré seul laisse descendre la boîte ; la boîte ne part jamais avec lui.
        appliquer(self, "retirer_objet_pose", id=o.id)
        self.assertEqual(self.ou("Sur le flacon"), "FRIGO-1-20")

    def test_reduire_l_etagere_ne_melange_jamais_les_couches(self):
        a = self.app("FRIGO")
        d = structure.decrire(self.inv(), a)
        d["etages"][0].update(places=2, colonnes_plateau=2, rangees_plateau=1)
        appliquer(self, "redefinir_appareil", appareil=a.id, description=d)
        self.assertEqual([self.ou(n) for n in ("Bas", "Milieu", "Haut")], ["FRIGO-1-2", "FRIGO-1-4", "FRIGO-1-6"])
        d["etages"][0].update(places=1, colonnes_plateau=1, rangees_plateau=1)
        self.assertEqual(len(api.apercu_appareil(self.d, {**d, "pour": a.id})["bilan"]["sans_place"]), 3)
        with self.assertRaises(Erreur):
            appliquer(self, "redefinir_appareil", appareil=a.id, description=d)


class Tiroirs(Base):
    def setUp(self):
        super().setUp()
        appliquer(self, "creer_appareil", description=moins20([
            [dict(numero=3, places=12, largeur=4, couches=3, nom="Anticorps")],
            [dict(numero=2, places=6, largeur=3, couches=1, hauteur=3)],
            [dict(numero=1, places=8, largeur=4, couches=1, etagere=True, hauteur=4)]]))

    def test_formes_et_noms_se_relisent(self):
        inv = self.inv()
        a = next(a for a in inv.appareils if a.nom == "M20")
        fiches = {f["numero"]: f for r in api.rendu_appareil(inv, a)["rangees_tiroirs"] for f in r}
        self.assertEqual((fiches[3]["couches"], fiches[3]["hauteur"], fiches[3]["nom"]), (3, 3, "Anticorps"))
        self.assertEqual((fiches[2]["couches"], fiches[2]["hauteur"], fiches[2]["etagere"]), (1, 3, False))
        self.assertEqual((fiches[1]["etagere"], fiches[1]["hauteur"], fiches[1]["places"]), (True, 4, 8))
        self.assertEqual(supports.surface(inv, a.id, 1).niveaux, 4)
        self.assertIsNone(supports.surface(inv, a.id, 2))
        appliquer(self, "modifier_tiroir", parent=a.id, tiroir=2, nom="Falcon", tags="ELS")
        t = self.inv().tiroir(a.id, 2)
        self.assertEqual((t.nom, t.tags), ("Falcon", ["ELS"]))

    def test_un_tiroir_haut_recoit_des_boites_a_falcon(self):
        self.ranger("Falcon 50", "M20-2-1", gabarit="GB15")
        with self.assertRaises(Erreur):
            self.ranger("Falcon 50 bis", "M20-3-1", gabarit="GB15")

    def test_objets_et_piles_sur_une_etagere_de_moins_20(self):
        a = self.app("M20")
        self.ranger("Boîte A", "M20-1-1")
        self.ranger("Boîte B", "M20-1-1", empiler=True)
        self.assertEqual(self.ou("Boîte B"), "M20-1-9")
        appliquer(self, "ajouter_objet_pose", appareil=a.id, plateau=1, colonne=3, rangee=1, type="schott", nom="Tampon")
        with self.assertRaises(Erreur):
            appliquer(self, "ajouter_objet_pose", appareil=a.id, plateau=3, colonne=1, rangee=1, type="schott", nom="Non")
        # L'étagère ne disparaît pas tant qu'un objet y est posé.
        rangees = structure.decrire(self.inv(), a)["rangees"]
        with self.assertRaises(Erreur):
            appliquer(self, "remodeler_tiroirs", appareil=a.id, rangees=rangees[:2])

    def test_une_etagere_devient_tiroir_sans_melanger_les_boites(self):
        a = self.app("M20")
        for nom in ("Fond", "Dessus"):
            self.ranger(nom, "M20-1-6", empiler=True)
        rangees = structure.decrire(self.inv(), a)["rangees"]
        rangees[2][0].update(etagere=False, couches=2, places=16, hauteur=2)
        appliquer(self, "remodeler_tiroirs", appareil=a.id, rangees=rangees)
        self.assertEqual([self.ou(n) for n in ("Fond", "Dessus")], ["M20-1-6", "M20-1-14"])
        self.assertFalse(self.inv().tiroir(a.id, 1).etagere)

    def test_le_modele_exporte_garde_la_facade(self):
        a = self.app("M20")
        modele = gabarits.lire(json.dumps(gabarits.exporter(self.inv(), "appareil", a.id)["bibliotheque"]).encode())
        inv = self.inv()
        rapport = gabarits.appliquer(inv, modele)
        copie = next(x for x in inv.appareils if x.id == rapport["appareils"][0])
        self.assertEqual([[(f["largeur"], f["couches"], f["hauteur"], f["etagere"]) for f in r]
                          for r in structure.decrire(inv, copie)["rangees"]],
                         [[(4, 3, 3, False)], [(3, 1, 3, False)], [(4, 1, 4, True)]])


class PileLibre(Base):
    def setUp(self):
        super().setUp()
        pile = appliquer(self, "ajouter_gabarit_rack", nom="Pile libre", tiroirs=5, places=4, genre="pile")["resultat"]
        appliquer(self, "creer_appareil", description=dict(
            nom="M80", type="vertical", temperature="-80 °C",
            etages=[dict(disposition="racks", racks=2, gabarit="GR04",
                         poses=[dict(position=1, gabarit="GR04"), dict(position=2, gabarit=pile)])]))

    def test_les_boites_s_empilent_sans_rack(self):
        self.ranger("Une", "M80-1-2-1-3")
        self.ranger("Deux", "M80-1-2-1-3", empiler=True)
        self.assertEqual(self.ou("Deux"), "M80-1-2-2-3")
        self.ranger("Trois", "M80-1-2-5-3")     # visée trop haut : elle descend sur la pile
        self.assertEqual(self.ou("Trois"), "M80-1-2-3-3")
        appliquer(self, "retirer", boite=self.boite("Une").id)
        self.assertEqual([self.ou(n) for n in ("Deux", "Trois")], ["M80-1-2-1-3", "M80-1-2-2-3"])
        libres = {metier.adresse_de(self.inv(), a.id, c) for a, c in metier.places_libres(self.inv(), "M80")}
        self.assertIn("M80-1-2-3-3", libres)
        self.assertNotIn("M80-1-2-4-3", libres)

    def test_une_pile_passe_d_un_support_a_un_autre(self):
        appliquer(self, "creer_appareil", description=frigo())
        for nom in ("Une", "Deux"):
            self.ranger(nom, "M80-1-2-1-1", empiler=True)
        appliquer(self, "deplacer", boite=self.boite("Une").id, vers="FRIGO-1-5", avec_dessus=True)
        self.assertEqual([self.ou(n) for n in ("Une", "Deux")], ["FRIGO-1-5", "FRIGO-1-11"])


if __name__ == "__main__":
    unittest.main()
