from datetime import datetime

from programme import application, metier, stockage
from tests.test_socle import Base


class TraceOperationnelle(Base):
    def test_saisie_excel_et_validation_sont_distinguees(self):
        self.taper_plan("FIFI-2-3-1-4", "RB1 bis")
        application.executer(self.d, None, appliquer=True, auteur="Responsable", origine="interface")
        ligne = stockage.lire_journal(self.d)[-1]
        self.assertEqual(ligne["origine"], "Excel")
        self.assertEqual(ligne["auteur_saisie"], "")
        self.assertEqual(ligne["validateur"], "Responsable")
        self.assertTrue(ligne["fuseau"])

    def test_origine_et_fuseau_du_journal(self):
        application.executer(self.d, lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None,
                             appliquer=True, auteur="Nom déclaré", origine="CLI")
        lignes = stockage.lire_journal(self.d)
        self.assertTrue(lignes)
        self.assertEqual(lignes[-1]["origine"], "CLI")
        self.assertEqual(lignes[-1]["auteur"], "Nom déclaré")
        self.assertIsNotNone(datetime.fromisoformat(lignes[-1]["date"]).utcoffset())
