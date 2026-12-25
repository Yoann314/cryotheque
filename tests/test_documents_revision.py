import os
import tempfile
import time
import unittest
from pathlib import Path

from modeles.generateur.demos import labo_fictif
from modeles.generateur.ecriture import construire_classeur_appareil
from programme import pdf, pdf_differe
from .test_socle import Base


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


class PdfEnRetard(Base):
    def test_le_pdf_laisse_en_retard_par_un_autre_poste_se_refait_seul(self):
        from programme import application, lecture_rapide
        self.addCleanup(setattr, pdf_differe, "CALME", pdf_differe.CALME)
        pdf_differe.CALME = 0
        pdf_differe._rattrapes.clear()
        inv = application.consulter(self.d)[1].apres
        chemin = pdf.ecrire(self.d, inv)
        autre = next(self.d / n for n in pdf_differe.NOMS if n != chemin.name)
        vieux = chemin.read_bytes().replace(f"Revision: {inv.revision}\n".encode(), b"Revision: 99999\n", 1)
        chemin.write_bytes(vieux)
        autre.write_bytes(vieux)
        journal = self.d / "historique" / "journal.csv"
        journal.touch()
        self.assertFalse(lecture_rapide.etat(self.d)["pdf_etat"]["en_cours"], "le poste qui vient d'enregistrer s'en charge")
        os.utime(journal, (time.time() - 300,) * 2)
        self.assertTrue(lecture_rapide.etat(self.d)["pdf_etat"]["en_cours"])
        fin = time.time() + 20
        while lecture_rapide.etat(self.d)["pdf_etat"]["en_cours"] and time.time() < fin:
            time.sleep(0.05)
        self.assertEqual(lecture_rapide.etat(self.d)["pdf_etat"].get("a_actualiser"), False)
        self.assertEqual(pdf_differe._revision_ecrite(chemin), inv.revision)
        self.assertFalse(autre.exists(), "le PDF de l'ancienne langue serait resté faux pour toujours")
