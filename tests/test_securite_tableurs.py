import csv
import io

from openpyxl import Workbook, load_workbook

from modeles.generateur.texte_securise import lire_csv, proteger_csv
from programme import api, export, importation, lecture, stockage
from programme.erreurs import Erreur
from tests.test_socle import Base


class TableursSurs(Base):
    def test_texte_formulaire_reste_texte_et_journal_fidele(self):
        inv = self.etat().apres
        boites = {b.id for b in inv.boites}
        tube = next(t.id for t in inv.tubes if t.boite in boites)
        api.agir(self.d, dict(action="modifier_tube", appliquer=True, parametres=dict(tube=tube, nom="=1+1")), "test")
        lot = lecture.lire(self.d)
        wb = load_workbook(lot.chemins["details"])
        ws = wb["Tubes"]
        cellule = next(c for ligne in ws for c in ligne if c.value == "=1+1")
        self.assertEqual(cellule.data_type, "s")
        journal = stockage.lire_journal(self.d)
        self.assertTrue(any(l["apres"] == "=1+1" for l in journal))
        brut = "\n".join(p.read_text(encoding="utf-8-sig")
                         for p in (self.d / "historique" / "journal-operations").glob("*.csv"))
        self.assertIn("=1+1", brut)
        self.assertNotIn(";=1+1", brut)
        inventaire = self.etat().apres
        tube_lu = next(t for t in inventaire.tubes if t.id == tube)
        donnees = export.en_csv(inventaire, [tube_lu]).decode("utf-8-sig")
        lignes = list(csv.reader(io.StringIO(donnees), delimiter=";"))
        self.assertIn("=1+1", [lire_csv(v) for v in lignes[1]])
        self.assertNotIn("=1+1", lignes[1])
        excel = load_workbook(io.BytesIO(export.en_excel(inventaire, [tube_lu])))
        cellule = next(c for ligne in excel.worksheets[0] for c in ligne if c.value == "=1+1")
        self.assertEqual(cellule.data_type, "s")

    def test_formule_importee_signalee_et_texte_preserve(self):
        wb = Workbook()
        wb.active.append(["Nom", "Valeur"])
        wb.active.append(["A", "=1+1"])
        tampon = io.BytesIO()
        wb.save(tampon)
        with self.assertRaises(Erreur) as e:
            importation._tableau("test.xlsx", tampon.getvalue())
        self.assertIn("B2", str(e.exception))
        for valeur in ("=1+1", "  @test", "\ttexte", "'\u200b=texte", "normal"):
            self.assertEqual(lire_csv(proteger_csv(valeur)), valeur)
