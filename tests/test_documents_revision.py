import tempfile
import unittest
from pathlib import Path

from modeles.generateur.demos import labo_fictif
from modeles.generateur.ecriture import construire_classeur_appareil
from programme import pdf, pdf_differe


class DocumentsRevision(unittest.TestCase):
    def test_plans_et_pdf_portent_la_revision(self):
        inv, _ = labo_fictif()
        inv.revision = 42
        wb = construire_classeur_appareil(inv, inv.appareils[0].id, revision=42)[0]
        ws = wb["Plan"]
        pied = ws.oddFooter.left.text
        self.assertIn("42", pied)
        self.assertIn("Cryothèque", pied)
        self.assertRegex(pied, r"[+-]\d\d:\d\d")
        wb.close()
        self.assertIn("Cryothèque", pdf.html_plan_boite_a4(inv, inv.boites[0]))
        with tempfile.TemporaryDirectory() as dossier:
            chemin = pdf.ecrire(Path(dossier), inv)
            self.assertFalse(pdf_differe.statut(dossier, 42).get("a_actualiser", False))
            self.assertTrue(pdf_differe.statut(dossier, 43)["a_actualiser"])
            chemin.write_bytes(b"%PDF-1.4\nancien")
            self.assertTrue(pdf_differe.statut(dossier, 42)["a_actualiser"])
