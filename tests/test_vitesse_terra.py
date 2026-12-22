from unittest.mock import patch
from openpyxl import load_workbook

from programme import api, lecture_rapide
from programme.erreurs import Erreur
from tests.test_socle import Base


class LectureRapide(Base):
    def test_pdf_differe_uniquement_pour_le_serveur(self):
        t = self.etat().apres.tubes[0]
        demande = dict(action="modifier_tube", parametres=dict(tube=t.id, nom="Terra"), appliquer=True)
        with patch("programme.pdf_differe.demander") as differer, patch("programme.pdf.ecrire") as synchrone:
            api.agir(self.d, demande, "test", pdf_en_arriere=True)
            differer.assert_called_once()
            synchrone.assert_not_called()

    def test_cache_invalide_sur_excel_et_verrous(self):
        with patch("programme.api.etat", wraps=api.etat) as lire:
            premier = lecture_rapide.etat(self.d)
            lecture_rapide.etat(self.d)
            self.assertEqual(lire.call_count, 1)
            chemin = self.d / "Configuration.xlsx"
            wb = load_workbook(chemin)
            ws = next(w for w in wb if w.sheet_state == "visible")
            ws["Z100"] = "Modification externe"
            wb.save(chemin)
            lecture_rapide.etat(self.d)
            self.assertEqual(lire.call_count, 2)
            self.assertIn("revision", premier)

    def test_conflit_indique_valeur_et_auteur(self):
        t = self.etat().apres.tubes[0]
        api.agir(self.d, dict(action="modifier_tube", parametres=dict(tube=t.id, nom="Nouveau"),
                              appliquer=True), "Alice")
        with self.assertRaises(Erreur) as refus:
            api.agir(self.d, dict(action="modifier_tubes", parametres=dict(modifications=[
                dict(tube=t.id, nom="Autre", attendu=dict(nom=t.nom))]), appliquer=True), "Bob")
        self.assertEqual(refus.exception.details[0]["actuel"]["nom"], "Nouveau")
        self.assertEqual(refus.exception.details[0]["auteur"], "Alice")
