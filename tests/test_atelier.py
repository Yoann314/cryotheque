"""Atelier 3D : ce qu'on déplace, retire ou redimensionne garde ses boîtes, ses objets et ses adresses.

L'atelier envoie, pour chaque étage et chaque rack, l'endroit où il se trouvait (`depuis`). Le serveur
suit alors les pièces au lieu de se fier aux numéros.
"""

import unittest

from programme import api
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base


def clayette(depuis=None, colonnes=4, rangees=3, **plus):
    e = dict(disposition="ouverte", places=colonnes * rangees, colonnes_plateau=colonnes, rangees_plateau=rangees, **plus)
    return e if depuis is None else dict(e, depuis=depuis)


def bacs(*boites, depuis=None, origine=None, **plus):
    """Une rangée de tiroirs côte à côte : un « rack » d'un seul tiroir par bac, comme l'envoie l'atelier."""
    e = dict(disposition="racks", racks=len(boites), gabarit="GR04", tiroirs=1, places_tiroir=boites[0], **plus)
    e["poses"] = [dict(position=i, tiroirs=1, places_tiroir=n, genre="tiroirs",
                       **(dict(depuis=[origine, i]) if origine else {})) for i, n in enumerate(boites, start=1)]
    return e if depuis is None else dict(e, depuis=depuis)


class Atelier(Base):
    FRIGO = dict(nom="ATELIER", type="vertical", allure="frigo", temperature="+4 °C", gabarit_boite="GB01")

    def creer(self, etages, **plus):
        appliquer(self, "creer_appareil", description=dict(self.FRIGO, etages=etages, **plus))
        return self.appareil()

    def appareil(self):
        return next(a for a in api.etat(self.d)["appareils"] if a["nom"] == "ATELIER")

    def ranger(self, contenu, ou):
        self.assertTrue(appliquer(self, "ranger", contenu=contenu, ou=f"ATELIER-{ou}")["applique"])

    def ou(self, contenu):
        b = next(b for b in self.etat().apres.boites if b.contenu == contenu)
        return tuple(x for x in (b.etage, b.rack, b.tiroir, b.place) if x is not None)

    def redefinir(self, etages, **plus):
        a = self.appareil()
        return appliquer(self, "redefinir_appareil", appareil=a["id"],
                         description=dict(a["description"], etages=etages), **plus)

    def test_les_bacs_sur_mesure_gardent_leur_forme_apres_relecture(self):
        a = self.creer([bacs(12, 12, colonnes_plateau=2, rangees_plateau=3, hauteur_utile=20), clayette(hauteur_utile=30)])
        e = a["description"]["etages"][0]
        self.assertEqual((e["racks"], e["colonnes_plateau"], e["rangees_plateau"], e["hauteur_utile"]), (2, 2, 3, 20))
        self.assertEqual(a["places"], 24 + 12)
        # Renvoyée telle quelle, la description ne change rien.
        appliquer(self, "redefinir_appareil", appareil=a["id"], description=a["description"])
        self.assertEqual(self.appareil()["description"], a["description"])

    def test_les_noms_donnes_dans_l_atelier(self):
        """Un nom absent de la description reste celui d'avant ; vide, le rack reprend son nom de départ."""
        etages = [clayette(nom="Milieux"), bacs(4, 4)]
        etages[1]["poses"][1]["nom"] = "Anticorps II"
        a = self.creer(etages)
        self.assertEqual(a["etages"][0]["nom"], "Milieux")
        noms = lambda x: [r["nom"] for r in x["racks"] if r["etage"] == 2]
        depart, donne = noms(a)
        self.assertEqual(donne, "Anticorps II")
        refaire = lambda *e: appliquer(self, "redefinir_appareil", appareil=a["id"], description=dict(self.FRIGO, etages=list(e)))
        refaire(clayette(depuis=1), bacs(4, 4, depuis=2, origine=2))
        self.assertEqual((self.appareil()["etages"][0]["nom"], noms(self.appareil())), ("Milieux", [depart, "Anticorps II"]))
        vide = bacs(4, 4, depuis=2, origine=2)
        vide["poses"][1]["nom"] = ""
        refaire(clayette(depuis=1, nom=""), vide)
        self.assertFalse(self.appareil()["etages"][0]["nom"])
        self.assertNotIn(noms(self.appareil())[1], ("", "Anticorps II"))
        with self.assertRaises(Erreur):
            refaire(clayette(depuis=1, nom="x" * 41), bacs(4, 4, depuis=2, origine=2))

    def test_un_etage_deplace_emporte_ses_boites_et_ses_objets(self):
        a = self.creer([bacs(6, 6), clayette(), clayette()])
        self.ranger("Tiroir", "1-2-1-3")
        self.ranger("Clayette", "2-5")
        objet = appliquer(self, "ajouter_objet_pose", type="schott-500", appareil=a["id"], plateau=2,
                          colonne=4, rangee=1, nom="PBS")["resultat"]
        appliquer(self, "modifier_etage", appareil=a["id"], etage=2, nom="Anticorps")
        ids = {e.numero: e.id for e in self.etat().apres.etages if e.appareil == a["id"]}
        # La clayette 2 monte tout en haut, un étage neuf se glisse en dessous d'elle.
        self.redefinir([bacs(6, 6, depuis=1, origine=1), clayette(3), clayette(0), clayette(2)])
        etat = self.etat().apres
        self.assertEqual((self.ou("Tiroir"), self.ou("Clayette")), ((1, 2, 1, 3), (4, 5)))
        self.assertEqual(next(o.plateau for o in etat.objets_poses if o.id == objet), 4)
        apres = {e.numero: (e.id, e.nom) for e in etat.etages if e.appareil == a["id"]}
        self.assertEqual((apres[4], apres[2][0]), ((ids[2], "Anticorps"), ids[3]))
        self.assertNotIn(apres[3][0], ids.values())

    def test_un_rack_deplace_garde_son_identite_et_son_contenu(self):
        rack = dict(disposition="racks", racks=3, gabarit="GR04", poses=[dict(position=1), dict(position=2)])
        a = self.creer([rack, dict(rack, poses=[])], allure="congelateur", temperature="-80 °C")
        self.ranger("Lignée", "1-2-3-4")
        ident = next(r["id"] for r in a["racks"] if (r["etage"], r["position"]) == (1, 2))
        self.redefinir([dict(rack, depuis=1, poses=[dict(position=1, depuis=[1, 1])]),
                        dict(rack, depuis=2, poses=[dict(position=3, gabarit="GR04", depuis=[1, 2]),
                                                    dict(position=1, genre="etagere", tiroirs=4, places_tiroir=5)])])
        self.assertEqual(self.ou("Lignée"), (2, 3, 3, 4))
        racks = {(r["etage"], r["position"]): r for r in self.appareil()["racks"]}
        self.assertEqual(racks[(2, 3)]["id"], ident)
        self.assertEqual((racks[(2, 1)]["genre"], racks[(2, 1)]["gabarit"]), ("etagere", "Étagère à boîtes 4 × 5"))

    def test_agrandir_une_clayette_garde_la_colonne_et_la_rangee(self):
        self.creer([clayette(), clayette()])
        self.ranger("Milieu", "1-6")          # colonne 2, rangée 2 sur 4 colonnes
        self.redefinir([clayette(1, colonnes=6), clayette(2, colonnes=6)])
        self.assertEqual(self.ou("Milieu"), (1, 8))
        # Trop étroite, la clayette n'a plus de place pour elle : refus, sauf si on demande de ranger.
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.redefinir([clayette(1, colonnes=1), clayette(2, colonnes=1)])
        self.assertEqual(self.octets(), avant)
        self.redefinir([clayette(1, colonnes=1), clayette(2, colonnes=1)], ranger=True)
        self.assertEqual(self.ou("Milieu"), (1, 1))

    def test_retirer_un_etage_occupe_est_refuse(self):
        a = self.creer([clayette(), clayette()])
        appliquer(self, "ajouter_objet_pose", type="schott-500", appareil=a["id"], plateau=2, colonne=1, rangee=1, nom="PBS")
        with self.assertRaisesRegex(Erreur, "PBS"):
            self.redefinir([clayette(1)])
        self.redefinir([clayette(2)])
        self.assertEqual([o.plateau for o in self.etat().apres.objets_poses if o.appareil == a["id"]], [1])

    def test_une_piece_citee_deux_fois_est_refusee(self):
        self.creer([clayette(), clayette()])
        for depuis in ((1, 1), (1, 7)):
            with self.subTest(depuis=depuis), self.assertRaisesRegex(Erreur, "Description illisible"):
                self.redefinir([clayette(n) for n in depuis])

    def test_une_cuve_d_azote_perd_un_canister_sans_melanger_les_autres(self):
        canister = dict(disposition="racks", racks=1, gabarit="GR04", genre="tiroirs", tiroirs=5, places_tiroir=1)
        a = self.creer([canister] * 3, type="azote", allure="", temperature="-196 °C (azote)")
        self.assertEqual(a["places"], 15)
        self.ranger("Souche", "3-1-5-1")
        suivi = [dict(canister, depuis=n, poses=[dict(position=1, genre="tiroirs", tiroirs=5, places_tiroir=1, depuis=[n, 1])])
                 for n in (1, 3)]
        self.redefinir(suivi)
        self.assertEqual(self.ou("Souche"), (2, 1, 5, 1))
        self.assertEqual(self.appareil()["places"], 10)

    def test_retirer_un_tiroir_du_milieu_garde_les_autres_numeros(self):
        facade = [[dict(places=6, largeur=2, couches=3)], [dict(places=4, largeur=1, couches=2), dict(places=4, largeur=1, couches=2)]]
        appliquer(self, "creer_appareil", description=dict(self.FRIGO, allure="", type="tiroirs", rangees_tiroirs=facade))
        self.ranger("Anticorps", "3-2")
        a = self.appareil()
        reste = [[dict(numero=3, places=6, largeur=2, couches=3)], [dict(numero=1, places=8, largeur=2, couches=2)]]
        description = {k: v for k, v in a["description"].items() if k not in ("tiroirs", "facade_tiroirs", "colonnes_tiroirs", "rangees")}
        appliquer(self, "redefinir_appareil", appareil=a["id"], description=dict(description, rangees_tiroirs=reste))
        self.assertEqual(self.ou("Anticorps"), (3, 2))
        a = self.appareil()
        self.assertEqual([[t["numero"] for t in r] for r in a["rangees_tiroirs"]], [[3], [1]])
        # Relire puis renvoyer la même façade ne renumérote rien ; la copie garde le même dessin.
        appliquer(self, "redefinir_appareil", appareil=a["id"], description=a["description"])
        self.assertEqual((self.ou("Anticorps"), self.appareil()["description"]), ((3, 2), a["description"]))
        appliquer(self, "dupliquer_appareil", appareil="ATELIER", nom="COPIE")
        copie = next(x for x in api.etat(self.d)["appareils"] if x["nom"] == "COPIE")
        self.assertEqual(copie["rangees_tiroirs"], a["rangees_tiroirs"])
        self.assertFalse(self.etat().conflits)


if __name__ == "__main__":
    unittest.main()
