"""Groupes nommés de positions, avec conservation dans Cryothèque.xlsx et le journal."""

import json

from openpyxl import load_workbook

from tests import aides
from programme import api
from programme.erreurs import Erreur
from tests.test_socle import Base


class GroupesPositions(Base):

    def faire(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "test")

    def test_creation_modification_et_persistance(self):
        resultat = self.faire("creer_groupe_positions", boite="BX17", positions=["A1", "A2"],
                              titre="PCR", couleur="#1a2b3c")
        self.assertTrue(resultat["applique"])
        self.assertTrue(any(x["champ"] == "groupes_positions" for x in resultat["effets"]))
        ident = resultat["resultat"]
        self.faire("modifier_groupe_positions", boite="BX17", groupe=ident,
                   titre="Contrôles", couleur="#D04567")

        boite = api.etat(self.d)["boites"]["BX17"]
        self.assertEqual(boite["groupes_positions"], [dict(
            id=ident, titre="Contrôles", couleur="#D04567", positions=["A1", "A2"])])
        wb = load_workbook(aides.plans(self.d), data_only=True)
        ws = wb["Boîtes"]
        titres = [c.value for c in ws[1]]
        ligne = next(row for row in ws.iter_rows(min_row=2, values_only=True)
                     if "BX17" in row)
        groupes = json.loads(ligne[titres.index("Groupes de positions")])
        self.assertEqual(groupes[0]["titre"], "Contrôles")
        self.coherent()

    def test_affecter_tube_deplace_sa_position_entre_groupes(self):
        ident = self.faire("creer_groupe_positions", boite="BX17", positions=["A1"],
                           titre="Réserve")["resultat"]
        self.faire("affecter_tube_groupe", tube="TU42", groupe=ident)
        groupe = api.etat(self.d)["boites"]["BX17"]["groupes_positions"][0]
        self.assertEqual(groupe["positions"], ["A1", "B7"])
        self.faire("affecter_tube_groupe", tube="TU42", groupe="")
        self.assertEqual(api.etat(self.d)["boites"]["BX17"]["groupes_positions"][0]["positions"], ["A1"])
        self.coherent()

    def test_ajouter_selection_a_un_groupe_et_refuser_recouvrement(self):
        groupe_a = self.faire("creer_groupe_positions", boite="BX17", positions=["A1"],
                              titre="Réserve A")["resultat"]
        groupe_b = self.faire("creer_groupe_positions", boite="BX17", positions=["A2"],
                              titre="Réserve B")["resultat"]
        self.faire("ajouter_positions_groupe", boite="BX17", groupe=groupe_a, positions=["B7"])
        boite = api.etat(self.d)["boites"]["BX17"]
        self.assertEqual(boite["groupes_positions"][0]["positions"], ["A1", "B7"])
        avant = self.octets()
        with self.assertRaises(Erreur) as erreur:
            self.faire("ajouter_positions_groupe", boite="BX17", groupe=groupe_a, positions=["A2"])
        self.assertEqual(erreur.exception.code, "USAGE")
        self.assertEqual(self.octets(), avant)
        self.coherent()

    def test_intersection_invalide_ne_modifie_rien(self):
        self.faire("creer_groupe_positions", boite="BX17", positions=["A1"], titre="A")
        avant = self.octets()
        with self.assertRaises(Erreur) as erreur:
            self.faire("creer_groupe_positions", boite="BX17", positions=["A1", "A2"], titre="B")
        self.assertEqual(erreur.exception.code, "USAGE")
        self.assertEqual(self.octets(), avant)

    def test_supprimer_une_position_et_le_groupe_vide(self):
        ident = self.faire("creer_groupe_positions", boite="BX17", positions=["A1"], titre="A")["resultat"]
        self.faire("retirer_position_groupe", boite="BX17", groupe=ident, position="A1")
        self.assertEqual(api.etat(self.d)["boites"]["BX17"]["groupes_positions"], [])
        self.coherent()
