"""Groupes nommés de positions, avec conservation dans Cryothèque.xlsx et le journal."""

import json
from unittest import mock

from openpyxl import load_workbook

from tests import aides
from programme import api, application, groupes_positions, lecture_rapide, metier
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

    def positions(self, boite="BX17"):
        return api.etat(self.d)["boites"][boite]["groupes_positions"][0]["positions"]

    def test_le_groupe_reste_sur_ses_cases_quand_les_positions_changent_de_nom(self):
        self.faire("creer_groupe_positions", boite="BX17", positions=["A2", "B1"], titre="PCR")
        colonnes = lecture_rapide.consulter(self.d)[1].apres.g_boite(
            next(b.gabarit for b in lecture_rapide.consulter(self.d)[1].apres.boites if b.id == "BX17"))["colonnes"]
        self.faire("modifier", boite="BX17", notation_positions="numerique")
        self.assertEqual(self.positions(), ["2", str(colonnes + 1)])
        self.faire("modifier_regles_positions", portee="inventaire", ordre="colonne")
        self.assertEqual(self.positions(), ["2", str(colonnes + 1)], "B1 porte maintenant le 2, A2 le premier de la 2e colonne")
        self.faire("modifier", boite="BX17", notation_positions="")
        self.assertEqual(sorted(self.positions()), ["A2", "B1"])
        self.faire("modifier_regles_positions", portee="inventaire", notation="numerique")
        self.faire("modifier_regles_positions", portee="inventaire", notation="alphanumerique", ordre="ligne")
        self.assertEqual(self.positions(), ["A2", "B1"])
        self.coherent()

    def test_annuler_un_changement_de_notation(self):
        self.faire("creer_groupe_positions", boite="BX17", positions=["B2"], titre="PCR")
        session = application.SessionAnnulation()
        for action, parametres in (("modifier", dict(boite="BX17", notation_positions="numerique")), ("annuler", {})):
            essai = api.agir_session(self.d, dict(action=action, parametres=parametres), "test", session)
            api.agir_session(self.d, dict(action=action, parametres=parametres, appliquer=True, apercu=essai["apercu"]), "test", session)
        self.assertEqual(self.positions(), ["B2"])

    def test_un_format_trop_petit_pour_un_groupe_se_refuse(self):
        """Avant la version 0.6, l'inventaire entier devenait illisible."""
        inv = lecture_rapide.consulter(self.d)[1].apres
        pleines = {t.boite for t in inv.tubes}
        boite = next(b for b in inv.boites if b.id not in pleines and inv.g_boite(b.gabarit)["genre"] == "grille")
        g = inv.g_boite(boite.gabarit)
        derniere = metier.texte_position(inv, boite.gabarit, g["lignes"], g["colonnes"], boite)
        self.faire("creer_groupe_positions", boite=boite.id, positions=[derniere], titre="Coin")
        refuses = 0
        for gabarit in list(inv.gabarits_boites):
            try:
                self.faire("changer_format_boite", boite=boite.id, gabarit=gabarit)
            except Erreur as e:
                refuses += "« Coin »" in e.message
            self.assertTrue(self.positions(boite.id))
        self.assertTrue(refuses)

    def test_un_inventaire_abime_par_une_version_precedente_se_relit(self):
        self.faire("creer_groupe_positions", boite="BX17", positions=["B2"], titre="PCR")
        with mock.patch.object(groupes_positions, "suivre", lambda *_a: None):      # comme avant la version 0.6
            self.faire("modifier", boite="BX17", notation_positions="numerique")
        attendu = lecture_rapide.consulter(self.d)[1].apres
        boite = next(b for b in attendu.boites if b.id == "BX17")
        self.assertEqual(boite.groupes_positions[0]["positions"],
                         [metier.texte_position(attendu, boite.gabarit, 2, 2, boite)])
        self.faire("modifier", boite="BX17", remarques="Suite")
        self.assertEqual(api.etat(self.d)["boites"]["BX17"]["remarques"], "Suite")
        self.coherent()

    def test_supprimer_une_position_et_le_groupe_vide(self):
        ident = self.faire("creer_groupe_positions", boite="BX17", positions=["A1"], titre="A")["resultat"]
        self.faire("retirer_position_groupe", boite="BX17", groupe=ident, position="A1")
        self.assertEqual(api.etat(self.d)["boites"]["BX17"]["groupes_positions"], [])
        self.coherent()
