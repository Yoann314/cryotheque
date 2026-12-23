"""La lecture rapide rend exactement les valeurs d'openpyxl, y compris pour un classeur enregistré par Excel."""
import io
import re
import unittest
from datetime import date, datetime, time, timedelta
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook, load_workbook

from modeles.generateur import schema
from modeles.generateur.demos import labo_fictif
from modeles.generateur.ecriture import construire_classeur_appareil
from programme import classeur_rapide


def octets(wb):
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def comme_excel(donnees):
    """Excel range les textes dans une table commune, avec parfois des morceaux mis en forme et de la phonétique."""
    textes, sortie = [], io.BytesIO()
    with ZipFile(io.BytesIO(donnees)) as z, ZipFile(sortie, "w", ZIP_DEFLATED) as s:
        for nom in z.namelist():
            xml = z.read(nom).decode("utf-8") if nom.endswith((".xml", ".rels")) else z.read(nom)
            if nom.startswith("xl/worksheets/sheet"):
                def partager(m):
                    textes.append(m[2])
                    return f'<c{m[1]}t="s"><v>{len(textes) - 1}</v></c>'
                xml = re.sub(r'<c([^>]*?)t="inlineStr"\s*><is><t[^>]*>(.*?)</t></is></c>', partager, xml, flags=re.S)
            elif nom == "[Content_Types].xml":
                xml = xml.replace("</Types>", '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.'
                                  'openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
            s.writestr(nom, xml)
        si = [f'<si><r><rPr><b/></rPr><t xml:space="preserve">{t[:2]}</t></r><r><t xml:space="preserve">{t[2:]}</t></r>'
              f'<rPh sb="0" eb="1"><t>ignoré</t></rPh></si>' if i % 3 == 0 and "&" not in t
              else f'<si><t xml:space="preserve">{t}</t></si>' for i, t in enumerate(textes)]
        s.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   + "".join(si) + "</sst>")
    return sortie.getvalue()


class ClasseurRapide(unittest.TestCase):
    def comparer(self, donnees):
        rapide = classeur_rapide.ClasseurRapide(donnees)
        reference = load_workbook(io.BytesIO(donnees), data_only=True)
        self.assertEqual(rapide.sheetnames, reference.sheetnames)
        for ws in reference.worksheets:
            f = rapide[ws.title]
            self.assertEqual(f.max_column, ws.max_column)
            for n, (a, b) in enumerate(zip(f.iter_rows(max_row=ws.max_row), ws.iter_rows(values_only=True)), 1):
                self.assertEqual([(type(x), x) for x in a], [(type(x), x) for x in b], f"{ws.title} ligne {n}")
        return rapide

    def test_types_dates_fusions_et_reperes(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["  espaces  ", "a\nb", 3, 2.5, 1e-7, True, "=1+1", "", None, "#N/A", "é & <x>"])
        ws.append([date(2026, 12, 23), datetime(2026, 1, 2, 3, 4, 5), time(8, 30), timedelta(hours=30), 41000])
        ws["E2"].number_format = "dd/mm/yyyy"
        ws["B5"], ws["E5"] = "fusion", "à droite"
        ws.merge_cells("B5:D6")
        ws["AB9"] = "loin"
        wb.create_sheet("Vide")
        donnees = octets(wb)
        for cas in (donnees, comme_excel(donnees)):
            f = self.comparer(cas)["Sheet"]
            self.assertEqual(f["AB9"].value, "loin")
            self.assertEqual((f["AB9"].row, f["AB9"].column, f.cell(9, 28).coordinate), (9, 28, "AB9"))
            self.assertIsNone(f["C5"].value)

    def test_labo_fictif(self):
        inv, _ = labo_fictif()
        donnees = octets(construire_classeur_appareil(inv, inv.appareils[0].id)[0])
        self.comparer(donnees)
        self.comparer(comme_excel(donnees))

    def test_onglets_techniques_vides_a_l_ouverture_et_ecrits_directement(self):
        inv, _ = labo_fictif()
        donnees = octets(construire_classeur_appareil(inv, inv.appareils[0].id)[0])
        titre = schema.ONGLETS["cases"][0]
        wb = classeur_rapide.modifiable(donnees, {titre})
        self.assertIsNone(wb[titre]["A1"].value)
        self.assertGreater(sum(ws.max_row for ws in wb.worksheets), 50)
        lignes = [dict(onglet="=1+1", cellule=" A1 ", boite="é & <x>\nsuite"), dict(onglet=2, cellule=None, boite="")]
        ws = wb[titre]
        for j, col in enumerate(schema.COLS_CASES, start=1):
            ws.cell(1, j, col.fr)
        classeur_rapide.poser_lignes(ws, schema.COLS_CASES, lignes)
        relu = classeur_rapide.enregistrer(wb)
        self.comparer(relu)
        cles = [c.cle for c in schema.COLS_CASES]
        rangees = [dict(zip(cles, l)) for l in load_workbook(io.BytesIO(relu))[titre].iter_rows(min_row=2, values_only=True)]
        self.assertEqual([(r["onglet"], r["cellule"], r["boite"]) for r in rangees],
                         [("=1+1", " A1 ", "é & <x>\nsuite"), (2, None, None)])


if __name__ == "__main__":
    unittest.main()
