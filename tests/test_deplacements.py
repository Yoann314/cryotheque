"""Déplacer ou échanger racks, tiroirs, étages et canisters ; ranger les appareils dans l'ordre voulu."""
from programme import api
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base

RACKS = dict(disposition="racks", racks=3, gabarit="GR04")


class Deplacements(Base):
    def creer(self, nom, **d):
        return appliquer(self, "creer_appareil", description=dict(dict(nom=nom, type="vertical", allure="congelateur",
                                                                       temperature="-80 °C", gabarit_boite="GB01"), **d))["resultat"]

    def appareil(self, nom):
        return next(a for a in api.etat(self.d)["appareils"] if a["nom"] == nom)

    def ranger(self, contenu, ou):
        self.assertTrue(appliquer(self, "ranger", contenu=contenu, ou=ou)["applique"])

    def ou(self, contenu):
        return next(b["adresse"] for b in api.etat(self.d)["boites"].values() if b["contenu"] == contenu)

    def refuse(self, motif, action, **p):
        avant = self.octets()
        with self.assertRaisesRegex(Erreur, motif):
            appliquer(self, action, **p)
        self.assertEqual(self.octets(), avant)

    def racks(self, nom):
        return {(r["etage"], r["position"]): r for r in self.appareil(nom)["racks"]}

    def test_un_rack_va_dans_une_place_libre_ou_echange(self):
        self.creer("AAA", etages=[dict(RACKS, poses=[dict(position=1), dict(position=2)]), RACKS])
        self.creer("BBB", etages=[RACKS])
        self.ranger("Un", "AAA-1-1-2-3")
        self.ranger("Deux", "BBB-1-3-1-1")
        rack = self.racks("AAA")[(1, 1)]["id"]
        appliquer(self, "deplacer_rack", rack=rack, vers="AAA-1-3")
        self.assertEqual(self.ou("Un"), "AAA-1-3-2-3")
        r = self.racks("AAA")
        self.assertNotIn((1, 1), r)
        self.assertEqual((r[(1, 3)]["id"], r[(1, 3)]["nom"]), (rack, "Rack 3"))   # son nom d'office suit sa place
        # Vers un autre appareil, où la place est prise : les deux racks s'échangent.
        appliquer(self, "modifier_rack", rack=rack, nom="Lignées")
        appliquer(self, "deplacer_rack", rack=rack, vers="BBB-1-3")
        self.assertEqual((self.ou("Un"), self.ou("Deux")), ("BBB-1-3-2-3", "AAA-1-3-1-1"))
        self.assertEqual(self.racks("BBB")[(1, 3)]["nom"], "Lignées")
        self.assertEqual({t.appareil for t in self.etat().apres.tiroirs if t.parent == rack}, {self.appareil("BBB")["id"]})
        self.refuse("déjà à cette place", "deplacer_rack", rack=rack, vers="BBB-1-3")
        self.refuse("inconnu", "deplacer_rack", rack=rack, vers="BBB-1-9")

    def test_une_canne_d_azote_ne_va_pas_dans_un_congelateur(self):
        self.creer("AAA", etages=[RACKS])
        self.creer("CUVE", type="azote", allure="", temperature="-196 °C (azote)",
                   etages=[dict(disposition="racks", racks=1, gabarit="GR04")] * 3)
        self.refuse("deux sortes", "deplacer_rack", rack=self.racks("CUVE")[(1, 1)]["id"], vers="AAA-1-1")

    def test_deux_canisters_s_echangent_meme_entre_deux_cuves(self):
        cuve = dict(type="azote", allure="", temperature="-196 °C (azote)")
        canister = dict(disposition="racks", racks=1, genre="tiroirs", tiroirs=5, places_tiroir=1)
        self.creer("CUVE", etages=[canister] * 6, **cuve)
        self.creer("CUVE B", etages=[canister] * 2, **cuve)
        self.ranger("Un", "CUVE-1-1-5-1")
        self.ranger("Six", "CUVE-6-1-2-1")
        self.ranger("Autre", "CUVE B-2-1-1-1")
        appliquer(self, "modifier_etage", appareil=self.appareil("CUVE")["id"], etage=1, nom="Alice")
        appliquer(self, "echanger_etages", etage="CUVE-1", avec="CUVE-6")
        self.assertEqual((self.ou("Un"), self.ou("Six")), ("CUVE-6-1-5-1", "CUVE-1-1-2-1"))
        self.assertEqual({e["numero"]: e["nom"] for e in self.appareil("CUVE")["etages"]}[6], "Alice")
        appliquer(self, "echanger_etages", etage="CUVE-6", avec="CUVE B-2")
        self.assertEqual((self.ou("Un"), self.ou("Autre")), ("CUVE B-2-1-5-1", "CUVE-6-1-1-1"))

    def test_une_etagere_emporte_ses_boites_empilees_et_ses_objets(self):
        clayette = dict(disposition="ouverte", places=8, colonnes_plateau=4, rangees_plateau=2)
        ident = self.creer("FROID", allure="frigo", temperature="+4 °C", etages=[clayette] * 3)
        self.ranger("Bas", "FROID-1-2")
        self.ranger("Haut", "FROID-1-10")
        objet = appliquer(self, "ajouter_objet_pose", type="schott-500", appareil=ident, plateau=3, colonne=4, rangee=1, nom="PBS")["resultat"]
        appliquer(self, "echanger_etages", etage="FROID-1", avec="FROID-3")
        self.assertEqual((self.ou("Bas"), self.ou("Haut")), ("FROID-3-2", "FROID-3-10"))
        self.assertEqual(next(o.plateau for o in self.etat().apres.objets_poses if o.id == objet), 1)

    def test_les_tiroirs_d_une_facade_s_echangent(self):
        # De haut en bas : 4 en largeur 4 ; 2 et 3 côte à côte ; 1 en largeur 4.
        facade = [[dict(numero=4, places=8, largeur=4, couches=1, hauteur=3, etagere=True, nom="Vrac")],
                  [dict(numero=2, places=12, largeur=2, couches=3, nom="Anticorps"), dict(numero=3, places=4, largeur=2, couches=1, hauteur=3)],
                  [dict(numero=1, places=16, largeur=4, couches=2)]]
        ident = self.creer("M20", type="tiroirs", allure="", temperature="-20 °C", rangees_tiroirs=facade)
        self.ranger("AC", "M20-2-7")
        self.ranger("Vrac haut", "M20-4-3")
        self.ranger("Vrac pose", "M20-4-11")
        objet = appliquer(self, "ajouter_objet_pose", type="schott-500", appareil=ident, plateau=4, colonne=1, rangee=1, nom="PBS")["resultat"]
        dessin = lambda: [[(t["numero"], t["places"], t["largeur"], t["couches"], t["nom"]) for t in r] for r in self.appareil("M20")["rangees_tiroirs"]]
        # Même largeur : un pour un, les numéros restent aux places.
        appliquer(self, "echanger_tiroirs", tiroir="M20-4", avec="M20-1")
        self.assertEqual(dessin(), [[(4, 16, 4, 2, "")], [(2, 12, 2, 3, "Anticorps"), (3, 4, 2, 1, "")], [(1, 8, 4, 1, "Vrac")]])
        self.assertEqual((self.ou("Vrac haut"), self.ou("Vrac pose"), self.ou("AC")), ("M20-1-3", "M20-1-11", "M20-2-7"))
        self.assertEqual(next(o.plateau for o in self.etat().apres.objets_poses if o.id == objet), 1)
        # Voisins : ils se croisent.
        appliquer(self, "echanger_tiroirs", tiroir="M20-2", avec="M20-3")
        self.assertEqual(self.ou("AC"), "M20-3-7")
        # Largeurs différentes : ce sont les rangées entières ; tout reste numéroté du bas vers le haut.
        appliquer(self, "echanger_tiroirs", tiroir="M20-1", avec="M20-3")
        self.assertEqual(dessin(), [[(4, 16, 4, 2, "")], [(3, 8, 4, 1, "Vrac")], [(1, 4, 2, 1, ""), (2, 12, 2, 3, "Anticorps")]])
        self.assertEqual((self.ou("Vrac pose"), self.ou("AC")), ("M20-3-11", "M20-2-7"))

    def test_les_tiroirs_de_deux_racks_s_echangent(self):
        self.creer("AAA", etages=[RACKS])
        self.ranger("Un", "AAA-1-1-2-3")
        appliquer(self, "echanger_tiroirs", tiroir="AAA-1-1-2", avec="AAA-1-3-4")
        self.assertEqual(self.ou("Un"), "AAA-1-3-4-3")
        self.refuse("différents", "echanger_tiroirs", tiroir="AAA-1-1-2", avec="AAA-1-1-2")

    def test_les_appareils_se_rangent_dans_l_ordre_voulu(self):
        for nom in ("AAA", "BBB", "CCC"):
            self.creer(nom, etages=[RACKS])
        noms = lambda: [a["nom"] for a in api.etat(self.d)["appareils"]]
        avant = noms()
        ids = {n: self.appareil(n)["id"] for n in avant}
        classeurs = {p: p.read_bytes() for p in self.d.rglob("AAA.xlsx")}
        appliquer(self, "ordonner_appareils", ordre=[ids["CCC"], ids["AAA"], ids["BBB"]])
        self.assertEqual(noms(), avant[:-3] + ["CCC", "AAA", "BBB"])
        self.assertEqual({p: p.read_bytes() for p in classeurs}, classeurs)       # aucun classeur d'appareil n'est réécrit
        self.creer("DDD", etages=[RACKS])
        self.assertEqual(noms()[-1], "DDD")
        # Un seul de la salle bouge : les autres gardent leur rang.
        appliquer(self, "ordonner_appareils", ordre=[ids["BBB"], ids["CCC"]])
        self.assertEqual(noms(), avant[:-3] + ["BBB", "AAA", "CCC", "DDD"])
        self.refuse("au moins deux", "ordonner_appareils", ordre=[ids["AAA"]])
