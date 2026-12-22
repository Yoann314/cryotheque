"""Bibliothèque, modèles et conservation des variables des tubes."""
from programme import api, variables
from programme.erreurs import Erreur
from modeles.generateur.modele import ObjetPose
from pathlib import Path
from tests.test_socle import Base


class VariablesModeles(Base):
    def test_libelle_standard_remplace_un_identifiant_sans_libelle(self):
        inv = self.etat().apres
        inv.tubes[0].champs["date_congelation"] = "2026-01-01"
        for ty in inv.types:
            for champ in ty.get("champs", []):
                if champ.get("cle") == "date_congelation":
                    champ["libelle"] = "date_congelation"
        self.assertEqual(variables.bibliotheque(inv)["date_congelation"]["libelle"], "Date de congélation")

    def agir(self, action, **p):
        return api.agir(self.d, dict(action=action, parametres=p, appliquer=True), "test")["resultat"]

    def test_variable_numerique_et_texte(self):
        cle = self.agir("enregistrer_variable", libelle="Mesure essai", genre="nombre")
        tube = self.etat().apres.tubes[0].id
        for valeur in ("12", "12,5", "12.5"):
            self.agir("modifier_tube", tube=tube, champs={cle: valeur})
        with self.assertRaises(Erreur):
            self.agir("modifier_tube", tube=tube, champs={cle: "12a"})
        self.agir("enregistrer_variable", cle=cle, libelle="Mesure essai", genre="texte")
        self.agir("modifier_tube", tube=tube, champs={cle: "12a"})

    def test_selecteur_de_variables_multiple(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        selecteur = (interface / "modeles-tubes.js").read_text(encoding="utf-8")
        self.assertIn('type: "checkbox"', selecteur)
        self.assertIn("selectionner([...choisies])", selecteur)
        self.assertIn("choisies.add(v.cle)", selecteur)
        self.assertIn("for (const c of cles)", selecteur)

    def test_ajouter_variables_a_un_tube_sans_perdre_ses_valeurs(self):
        tube = self.etat().apres.tubes[0].id
        self.agir("modifier_tube", tube=tube, champs={"volume": "0"})
        self.agir("ajouter_variables_tube", tube=tube, variables=["volume", "concentration"])
        self.agir("ajouter_variables_tube", tube=tube, variables=["concentration"])
        t = api.etat(self.d)["tubes"][tube]
        self.assertEqual(t["champs"]["volume"], "0")
        self.assertEqual(t["variables_modele"], ["volume", "concentration"])
        with self.assertRaises(Erreur):
            self.agir("ajouter_variables_tube", tube=tube, variables=["date_extraction", "inconnue"])
        self.assertNotIn("date_extraction", api.etat(self.d)["tubes"][tube]["variables_modele"])

    def test_creation_en_serie_avec_variables(self):
        boite = self.agir("ranger", contenu="Essai variables", ou="premiere-libre", gabarit="GB01")
        ids = self.agir("ajouter_tubes", boite=boite, noms="A\nB", variables={"volume": "0", "concentration": "12"})
        for ident in ids:
            tube = api.etat(self.d)["tubes"][ident]
            self.assertEqual(tube["champs"]["volume"], "0")
            self.assertEqual(tube["variables_modele"], ["volume", "concentration"])
        with self.assertRaises(Erreur):
            self.agir("ajouter_tubes", boite=boite, noms="C", variables={"inconnue": "1"})
        self.assertFalse(any(t["nom"] == "C" and t["boite"] == boite for t in api.etat(self.d)["tubes"].values()))

    def test_copier_coller_de_tubes(self):
        boite = self.agir("ranger", contenu="Essai copie", ou="premiere-libre", gabarit="GB01")
        a, b = self.agir("ajouter_tubes", boite=boite, noms="A\nB", bouchon="Rouge", variables={"volume": "40"})
        autre = self.agir("ranger", contenu="Essai collage", ou="premiere-libre", gabarit="GB01")
        # Dans une autre boîte, à partir d'une position choisie.
        copies = self.agir("coller_tubes", boite=autre, tubes=[a, b], position="B3")
        etat = api.etat(self.d)
        self.assertEqual([etat["tubes"][i]["position"] for i in copies], ["B3", "B4"])
        self.assertEqual(etat["tubes"][copies[0]]["nom"], "A")
        self.assertEqual(etat["tubes"][copies[0]]["bouchon"], "Rouge")
        self.assertEqual(etat["tubes"][copies[1]]["champs"]["volume"], "40")
        # Dans la même boîte : la première place libre.
        [copie] = self.agir("coller_tubes", boite=boite, tubes=[a])
        self.assertEqual(api.etat(self.d)["tubes"][copie]["position"], "A3")
        with self.assertRaises(Erreur):
            self.agir("coller_tubes", boite=autre, tubes=[a], position="B3")

    def test_aide_de_variable_conservee_et_effacable(self):
        cle = self.agir("enregistrer_variable", libelle="Mesure", genre="nombre", aide="Lire au ménisque")
        self.agir("enregistrer_variable", cle=cle, libelle="Mesure locale", genre="nombre")
        self.assertEqual(api.etat(self.d)["configuration"]["bibliotheque_variables"][cle]["aide"], "Lire au ménisque")
        self.agir("enregistrer_variable", cle=cle, libelle="Mesure locale", genre="nombre", aide="")
        self.assertEqual(api.etat(self.d)["configuration"]["bibliotheque_variables"][cle]["aide"], "")

    def test_modele_sur_cinq_tubes_et_suppression(self):
        inv = self.etat().apres
        self.assertIn("concentration", variables.bibliotheque(inv))
        cle = self.agir("enregistrer_variable", libelle="Mesure locale", genre="nombre", unite="µL")
        modele = self.agir("enregistrer_modele_tubes", nom="Essai", colonnes=["nom", cle, "volume", "date_extraction"])
        boite = self.agir("ranger", contenu="Essai modèle", ou="premiere-libre", gabarit="GB01")
        ids = self.agir("ajouter_tubes", boite=boite, noms="A\nB\nC\nD\nE", modele=modele)
        self.agir("modifier_tube", tube=ids[0], champs={cle: "12"})
        self.agir("supprimer_modele_tubes", id=modele)
        etat = api.etat(self.d)
        self.assertEqual(etat["tubes"][ids[0]]["champs"][cle], "12")
        for ident in ids:
            self.assertEqual(etat["tubes"][ident]["variables_modele"], [cle, "volume", "date_extraction"])

    def test_fusion_refuse_valeurs_differentes(self):
        inv = self.etat().apres
        a = variables.enregistrer(inv, dict(libelle="Champ A"))
        b = variables.enregistrer(inv, dict(libelle="Champ B"))
        t = inv.tubes[0]
        t.champs.update({a: "1", b: "2"})
        with self.assertRaises(Erreur):
            variables.fusionner(inv, a, b)
        self.assertEqual(t.champs[b], "2")
        t.champs[b] = "1"
        variables.fusionner(inv, a, b)
        self.assertNotIn(b, t.champs)

    def test_fusion_conserve_la_valeur_si_le_champ_cible_est_vide(self):
        inv = self.etat().apres
        a = variables.enregistrer(inv, dict(libelle="Champ cible"))
        b = variables.enregistrer(inv, dict(libelle="Champ source"))
        t = inv.tubes[0]
        t.champs.update({a: "", b: "0"})
        variables.fusionner(inv, a, b)
        self.assertEqual(t.champs[a], "0")
        self.assertNotIn(b, t.champs)

    def test_fusion_variables_des_objets_posees_sans_perte(self):
        inv = self.etat().apres
        a = variables.enregistrer(inv, dict(libelle="Mesure cible"))
        b = variables.enregistrer(inv, dict(libelle="Mesure source"))
        objet = ObjetPose("OP99", "bouteille", "test", 1, 1, 1, 1, 1, 1, "Objet", champs={a: "1", b: "2"})
        inv.objets_poses.append(objet)
        with self.assertRaises(Erreur):
            variables.fusionner(inv, a, b)
        self.assertEqual(objet.champs[b], "2")
        objet.champs[a] = ""
        variables.fusionner(inv, a, b)
        self.assertEqual(objet.champs, {a: "2"})
