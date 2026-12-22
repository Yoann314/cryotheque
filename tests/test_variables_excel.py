import json

from openpyxl import load_workbook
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
        chemin = self.d / "Cryothèque.xlsx"
        wb = load_workbook(chemin)
        lignes = list(wb["_Tubes"].iter_rows(min_row=2, values_only=True))
        ligne = next(l for l in lignes if l[5] == tube)
        cellules = json.loads(ligne[7])
        wb[ligne[0]][cellules["champ:concentration"]] = "15"
        wb.save(chemin)
        self.assertEqual(api.etat(self.d)["tubes"][tube]["champs"]["concentration"], "15")
        self.agir("synchroniser")
        self.assertEqual(api.etat(self.d)["tubes"][tube]["champs"]["concentration"], "15")

    def test_onglet_de_tubes_absent_bloque_la_lecture(self):
        chemin = self.d / "Cryothèque.xlsx"
        wb = load_workbook(chemin)
        nom = next(w.title for w in wb if w.title.startswith("Tubes "))
        wb[nom].title = "Renommé"
        wb.save(chemin)
        with self.assertRaises(Erreur) as refus:
            api.etat(self.d)
        self.assertIn(nom, str(refus.exception))
