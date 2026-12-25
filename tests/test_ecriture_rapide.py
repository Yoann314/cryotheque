"""Les raccourcis de lecture et d'écriture donnent exactement ce que donnait le chemin complet."""
import io
import re
import threading
import time
from datetime import date, datetime
import unittest
from unittest import mock
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.hyperlink import Hyperlink

from modeles.generateur import ecrivain
from programme import api, application, classeur_rapide, copie, lecture, lecture_rapide, metier, priorite, rapprochement
from . import aides
from .test_socle import Base


def parties(octets):
    """Contenu de chaque fichier du classeur, sans l'heure d'écriture ; une ligne vide s'écrit de deux façons égales,
    et openpyxl met des fins de ligne de Windows sous Windows."""
    with ZipFile(io.BytesIO(octets)) as z:
        return {n: re.sub(rb"(<row [^>]*[^/ ])></row>", rb"\1 />", re.sub(rb"<dcterms:.*?</dcterms:\w+>", b"", z.read(n))).decode().replace("\r\n", "\n")
                for n in z.namelist()}


class Ecrivain(unittest.TestCase):
    def classeur(self):
        wb = Workbook()
        ws = wb.active
        for i, v in enumerate(("Texte & <balises>", "  espaces  ", "é\nà", 12, 3.5, True, date(2026, 12, 25), datetime(2026, 1, 2, 3, 4),
                               "=SUM(D1:E1)", None, "", CellRichText(TextBlock(InlineFont(b=True, sz=9), "gras"), " puis simple")), 1):
            c = ws.cell(1 + i % 3, i, v)
            c.font, c.fill = Font(bold=i % 2 == 0, size=8 + i), PatternFill("solid", fgColor="AABBCC")
            c.alignment, c.protection = Alignment(wrap_text=True), Protection(locked=i % 3 == 0)
        ws["F9"].hyperlink = Hyperlink(ref="F9", location="'Autre'!A1")
        ws["F9"].value = "lien"
        ws["G9"].hyperlink = "https://exemple.org/a b"
        ws.row_dimensions[12].height = 40
        ws.merge_cells("A5:C6")
        ws.freeze_panes = "B2"
        wb.create_sheet("Autre")["A1"] = "deux"
        wb.create_sheet("Notée")["B2"].comment = Comment("à revoir", "Ana")
        return wb

    def test_memes_fichiers_qu_openpyxl(self):
        attendu = io.BytesIO()
        self.classeur().save(attendu)
        obtenu, attendu = parties(ecrivain.enregistrer(self.classeur())), parties(attendu.getvalue())
        self.assertEqual(obtenu.keys(), attendu.keys())
        for nom in attendu:
            self.assertEqual(obtenu[nom], attendu[nom], nom)

    def test_grande_liste_ecrite_sans_cellules(self):
        wb = ecrivain.classeur_neuf()
        ws = wb.active
        ws["A1"] = "Nom"
        rangees = ecrivain.Rangees(ws)
        gras = rangees.style("gras", font=Font(bold=True))
        jour = rangees.style("jour", number_format="dd/mm/yyyy")
        for n in range(2, 6):
            rangees.ajouter(n, [(1, f"=Tube & <{n}>", gras, ("Salle 1/C80 1.xlsx", "L'onglet", f"B{n}")), (2, date(2026, 12, n), jour, None),
                                (3, n / 2, 0, None), (4, True, 0, None), (5, ecrivain.VIDE, gras, None), (6, f"=C{n}*2", None, None),
                                (7, None, 0, None), (8, "ici", 0, (None, "Sheet", f"A{n}"))])
        relu = load_workbook(io.BytesIO(ecrivain.enregistrer(wb))).active
        self.assertEqual([c.value for c in relu[3]], ["=Tube & <3>", datetime(2026, 12, 3), 1.5, True, None, "=C3*2", None, "ici"])
        self.assertEqual((relu["A3"].data_type, relu["A3"].font.b, relu["E3"].font.b, relu["F3"].data_type), ("s", True, True, "f"))
        self.assertEqual((relu["A3"].hyperlink.target, relu["A3"].hyperlink.location), ("Salle%201/C80%201.xlsx", "'L''onglet'!B3"))
        self.assertEqual((relu["H3"].hyperlink.target, relu["H3"].hyperlink.location), (None, "'Sheet'!A3"))
        self.assertEqual(relu.dimensions, "A1:H5")

    def test_jamais_plus_de_liens_qu_excel_n_en_accepte(self):
        wb = ecrivain.classeur_neuf()
        rangees = ecrivain.Rangees(wb.active)
        with mock.patch.object(ecrivain, "MAX_LIENS", 3):
            for n in range(1, 9):
                rangees.ajouter(n, [(1, f"T{n}", 0, ("a.xlsx", "Plan", "A1"))])
        relu = load_workbook(io.BytesIO(ecrivain.enregistrer(wb))).active
        self.assertEqual(sum(1 for l in relu.iter_rows() for c in l if c.hyperlink), 3)
        self.assertEqual(relu["A8"].value, "T8")


class Relecture(Base):
    def test_memoire_des_lignes_identique_a_une_lecture_complete(self):
        chemin = lecture.lire(self.d).chemins["details"]
        with mock.patch.object(classeur_rapide.Memoire, "GRAND", 0):
            memoire = classeur_rapide.Memoire()
            for tour in range(3):
                octets = chemin.read_bytes()
                complete, rapide = classeur_rapide.valeurs(octets), classeur_rapide.valeurs(octets, memoire)
                for nom in complete.sheetnames:
                    a, b = complete[nom], rapide[nom]
                    self.assertEqual((a.max_row, a.max_column, a._lignes), (b.max_row, b.max_column, b._lignes), nom)
                self.assertTrue(memoire.onglets)
                self.appliquer(lambda c: metier.modifier_tube(c.inv, c.inv.tubes[tour].id, nom=f"Tour {tour}", notes="x" * tour))

    def test_inventaire_garde_et_copies_independantes(self):
        lot, r = lecture_rapide.lire_rapproche(self.d)
        attendu = metier.photo(rapprochement.rapprocher(lecture.lire(self.d)).apres)
        lot.inv.tubes[0].nom, r.apres.boites[0].contenu = "Abîmé", "Abîmée"
        self.assertIs(lot.inv, r.apres)
        encore = lecture_rapide.lire_rapproche(self.d)[1]
        self.assertEqual(metier.photo(encore.apres), attendu)
        self.assertEqual(encore.photo, attendu)
        self.assertEqual(metier.photo(copie.copier(encore.apres)), attendu)

    def test_inventaire_fige_repond_comme_un_parcours(self):
        inv = self.etat().apres
        libre = metier.photo(inv), [inv.tags_herites_boite(b) for b in inv.boites], [inv.adresse_tube(t) for t in inv.tubes]
        with inv.fige():
            self.assertNotIn("_index", copie.copier(inv).__dict__)
            self.assertEqual((metier.photo(inv), [inv.tags_herites_boite(b) for b in inv.boites], [inv.adresse_tube(t) for t in inv.tubes]), libre)
            self.assertIsNone(inv.tag("inconnu"))
            with self.assertRaises(StopIteration):
                inv.boite("inconnue")
        self.assertNotIn("_index", inv.__dict__)

    def test_un_geste_passe_avant_les_travaux_de_fond(self):
        ordre, pret = [], threading.Event()

        def fond():
            with priorite.niveau(priorite.ARRIERE):
                pret.wait(5)
                priorite.ceder()
                ordre.append("fond")
        fil = threading.Thread(target=fond)
        fil.start()
        with priorite.niveau(priorite.ECRAN):
            pret.set()
            time.sleep(0.05)
            priorite.ceder()        # le plus pressé n'attend personne
            ordre.append("écran")
        fil.join(5)
        self.assertEqual(ordre, ["écran", "fond"])
        self.assertEqual(priorite._en_cours, [0, 0, 0])

    def test_saisie_dans_excel_vue_malgre_la_memoire(self):
        self.etat()
        plan = aides.plans(self.d, "FIFI")
        wb = load_workbook(plan)
        case = next(c for c in lecture_rapide.lire_lot(self.d).cases if c.get("boite"))
        wb[case["feuille"]][case["cellule"]] = "Renommée dans Excel"
        wb.save(plan)
        self.assertIn("Renommée dans Excel", [b.contenu for b in self.etat().apres.boites])
        fait = application.executer(self.d, lambda c: None)
        self.assertEqual([e["champ"] for e in fait["effets"]], ["contenu"])

    def test_annuler_apres_plusieurs_gestes(self):
        session = application.SessionAnnulation()
        tube = self.etat().apres.tubes[0]
        for nom in ("Un", "Deux"):
            demande = dict(action="modifier_tube", parametres=dict(tube=tube.id, nom=nom), appliquer=True)
            api.agir_session(self.d, demande, "Ana", session)
        self.assertIs(session.annulations[0]["apres"], session.annulations[1]["avant"])
        for attendu in ("Un", tube.nom):
            api.agir_session(self.d, dict(action="annuler", appliquer=True), "Ana", session)
            self.assertEqual(next(t.nom for t in self.etat().apres.tubes if t.id == tube.id), attendu)
        api.agir_session(self.d, dict(action="retablir", appliquer=True), "Ana", session)
        self.assertEqual(next(t.nom for t in self.etat().apres.tubes if t.id == tube.id), "Un")


if __name__ == "__main__":
    unittest.main()
