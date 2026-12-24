import json

from openpyxl import load_workbook
from tests import aides
from programme import api
from programme.erreurs import Erreur
from tests.test_socle import Base


class VariablesExcel(Base):
    def agir(self, action, **p):
        return api.agir(self.d, dict(action=action, parametres=p, appliquer=True), "test")["resultat"]

    def test_variable_modifiee_dans_grille(self):
        boite = self.agir("ranger", contenu="Essai", ou="premiere-libre", gabarit="GB01")
        tube = self.agir("ajouter_tubes", boite=boite, noms="Tube", tags="Test")[0]
        self.agir("modifier_tube", tube=tube, champs={"concentration": "12"})
        chemin = aides.plans(self.d)
        wb = load_workbook(chemin)
        lignes = list(wb["_Tubes"].iter_rows(min_row=2, values_only=True))
        ligne = next(l for l in lignes if l[5] == tube)
        cellules = json.loads(ligne[10])
        wb[ligne[9]][cellules["champ:concentration"]] = "15"
        wb.save(chemin)
        self.assertEqual(api.etat(self.d)["tubes"][tube]["champs"]["concentration"], "15")
        self.agir("synchroniser")
        self.assertEqual(api.etat(self.d)["tubes"][tube]["champs"]["concentration"], "15")

    def test_onglet_de_tubes_absent_se_repare(self):
        chemin = aides.plans(self.d)
        wb = load_workbook(chemin)
        nom = next(w.title for w in wb if w.title.startswith("Tubes "))
        wb[nom].title = "Renommé"
        wb.save(chemin)
        etat = api.etat(self.d)
        self.assertEqual([(c["type"], c["choix"]) for c in etat["conflits"]], [("CLASSEUR_ABIME", ["reparer"])])
        self.assertIn("renommés", etat["conflits"][0]["message"])
        self.assertTrue(etat["tubes"])      # ce que le logiciel avait écrit reste affiché
        with self.assertRaises(Erreur):
            self.agir("ranger", contenu="Essai", ou="premiere-libre", gabarit="GB01")
        api.agir(self.d, dict(action="synchroniser", parametres={}, appliquer=True,
                              resolutions={etat["conflits"][0]["objet"]: "reparer"}), "test")
        self.assertIn(nom, load_workbook(chemin).sheetnames)
        self.assertEqual(api.etat(self.d)["conflits"], [])
