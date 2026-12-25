"""PDF de consultation : langue, alphabets, un appareil par page, index complet, liens vers les plans."""
import re
import unittest
import zlib
from copy import deepcopy

from modeles.generateur.demos import labo_fictif
from programme import pdf, pdf_document


def lire(octets):
    """(texte de toutes les pages, nombre de pages, [(page, page visée)] des liens)."""
    flux = b"\n".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", octets, re.S))
    morceaux = []
    for clair, code in re.findall(rb"(\((?:[^()\\]|\\.)*\)|<([0-9a-f]+)>) Tj", flux):
        brut = bytes.fromhex(code.decode()) if code else re.sub(rb"\\(.)", rb"\1", clair[1:-1])
        morceaux.append(brut.decode("cp1252", "replace"))
    return "\n".join(morceaux), octets.count(b"/Type /Page /Parent"), octets.count(b"/Subtype /Link")


class PdfConsultation(unittest.TestCase):
    def setUp(self):
        self.inv = deepcopy(labo_fictif()[0])

    def test_chaque_boite_est_dessinee_et_chaque_appareil_est_dans_l_index(self):
        texte, pages, liens = lire(pdf.consultation(self.inv))
        self.assertIn("Boîtes de A à Z", texte)
        self.assertGreater(liens, len(self.inv.appareils) * 2)
        modele = next(a for a in self.inv.appareils if a.type == "vertical")
        etages = [e for e in self.inv.etages if e.appareil == modele.id]
        for n in range(120):            # un grand institut : l'index prend plusieurs pages, sans rien oublier
            a = deepcopy(modele)
            a.id, a.nom = f"APX{n}", f"Congélo {n}"
            self.inv.appareils.append(a)
            for e in etages:
                copie = deepcopy(e)
                copie.id, copie.appareil = f"{e.id}-{n}", a.id
                self.inv.etages.append(copie)
        texte, plus_de_pages, _ = lire(pdf.consultation(self.inv))
        for n in range(120):            # dans l'index, et en titre de sa page
            self.assertGreaterEqual(len(re.findall(rf"^Congélo {n}$", texte, re.M)), 2, n)
        self.assertLessEqual(plus_de_pages - pages, 120 * 2 + 3)

    def test_la_place_reservee_a_l_index_suffit_toujours(self):
        modele = deepcopy(self.inv.appareils[0])
        for total in (43, 44, 45, 100, 101, 156, 157):
            while len(self.inv.appareils) < total:
                a = deepcopy(modele)
                a.id, a.nom = f"APY{len(self.inv.appareils)}", f"Vide {len(self.inv.appareils)}"
                self.inv.appareils.append(a)
            texte, _, _ = lire(pdf.consultation(self.inv))
            self.assertIn(f"Vide {total - 1}\n", texte)

    def test_un_congelateur_tient_sur_une_page(self):
        a = next(a for a in self.inv.appareils if a.type == "vertical")
        doc, page_de = pdf.Document("x"), {}
        from programme.api import rendu_appareil
        pdf._plans(doc, self.inv, a, rendu_appareil(self.inv, a, couches=True), pdf._dire(self.inv), "C", page_de)
        self.assertEqual(len(doc.pages), 1)
        self.assertEqual(set(page_de), {b.id for b in self.inv.boites if b.appareil == a.id})

    def test_l_anglais_n_a_plus_de_francais(self):
        self.inv.langue = "en"
        for b in self.inv.boites:
            b.contenu = "Box"
        texte, _, _ = lire(pdf.consultation(self.inv))
        self.assertIn("Boxes from A to Z", texte)
        for mot in ("Boîte", "Touchez", "Couleur", "Dans une", "mis à jour", "Pour ", "propriétaire"):
            self.assertNotIn(mot, texte)

    def test_tous_les_alphabets(self):
        self.assertEqual(pdf_document._morceaux("Foie 1", 1), [(1, b"(Foie 1)")])
        self.assertEqual([p for p, _ in pdf_document._morceaux("TNFα / IFN-γ", 2)], [2, 3, 2, 3])
        self.assertEqual(pdf_document._morceaux("α", 1), [(3, b"<61>")])
        self.assertEqual([p for p, _ in pdf_document._morceaux("小鼠 12", 1)], [4, 1])
        self.assertEqual([p for p, _ in pdf_document._morceaux("쥐", 1)], [5])
        self.assertEqual([p for p, _ in pdf_document._morceaux("マウス 肝臓", 1)], [6, 1, 6])
        self.assertEqual(pdf_document._morceaux("−80 °C", 1), [(1, "(–80 °C)".encode("cp1252"))])
        self.assertEqual(pdf_document._morceaux("Łódź ş", 1)[0][1], b"<" + "Lódz s".encode("cp1252").hex().encode() + b">")
        self.assertEqual(pdf_document._morceaux("Мышь", 1), [(1, b"(Mysh)")])
        self.inv.boites[0].contenu = "β-actine 小鼠"
        octets = pdf.consultation(self.inv)
        self.assertIn(b"/BaseFont /Symbol", octets)
        self.assertIn(b"/BaseFont /STSong-Light", octets)
        self.assertNotIn(b"/BaseFont /HYSMyeongJo-Medium", octets)      # seulement les polices utiles


class ExcelAnglais(unittest.TestCase):
    def test_tube_sorti_et_dates(self):
        from datetime import date
        from modeles.generateur.tubes import texte_case
        inv = deepcopy(labo_fictif()[0])
        t = inv.tubes[0]
        t.nom, t.statut, t.date_congelation, t.notes, t.champs, t.provenance = "T1", "sorti", date(2026, 4, 3), "", {}, ""
        self.assertIn("2026-04-03 · (taken out)", texte_case(t, "en"))
        self.assertIn("03/04/2026 · (sorti)", texte_case(t, "fr"))

    def test_plan_exporte_lisible_et_traduit(self):
        import io
        from openpyxl import load_workbook
        from programme import export
        inv = deepcopy(labo_fictif()[0])
        inv.langue = "en"
        b = next(b for b in inv.boites if inv.g_boite(b.gabarit)["genre"] == "grille" and any(t.boite == b.id for t in inv.tubes))
        tubes = [t for t in inv.tubes if t.boite == b.id and t.statut == "present"]
        for t in tubes:
            t.bouchon = "#1F2A5A"
        wb = load_workbook(io.BytesIO(export.en_excel(inv, tubes)))
        feuille = wb.worksheets[1]
        self.assertIn("exported 20", feuille["A2"].value)
        case = next(c for ligne in feuille.iter_rows(min_row=5) for c in ligne if c.value == tubes[0].nom)
        self.assertEqual(case.font.color.rgb[-6:], "FFFFFF")        # blanc sur un bouchon bleu nuit
