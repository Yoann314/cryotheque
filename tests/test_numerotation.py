"""Y01 : le sens des niveaux doit rester explicite dans Excel et le PDF."""

import tempfile
import unittest
import zlib
import re
from pathlib import Path
from openpyxl.utils.cell import coordinate_to_tuple

from openpyxl import load_workbook

from tests import aides
from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import pdf


class Numerotation(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp(prefix="cryo-numerotation-"))
        self.inv, details = demos.inventaire_vide("fr")
        f = demos.Fabrique(self.inv)
        self.app = f.appareil_vertical(
            "NUMEROTATION", "-80 °C",
            [dict(capacite=2) for _ in range(3)], gabarit="GR04")
        for etage in range(1, 4):
            f.boite(self.app, (etage, 1, 1, 1), f"ETAGE-{etage}")
        for tiroir in range(2, 5):
            f.boite(self.app, (1, 1, tiroir, 1), f"TIROIR-{tiroir}")
        ecrire_inventaire(self.inv, self.dossier, **details)

    def test_excel_place_etage_et_tiroir_un_en_bas_et_marque_le_sens(self):
        wb = load_workbook(aides.plans(self.dossier), data_only=True)
        ws = wb["Plan"]
        cases = list(wb["_Cases"].iter_rows(min_row=2, values_only=True))
        positions = {}
        for ligne in cases:
            if ligne[3] == self.app.id and ligne[4] in (1, 2, 3) and ligne[5:8] == (1, 1, 1):
                positions[ligne[4]] = coordinate_to_tuple(ligne[1])
        self.assertEqual(set(positions), {1, 2, 3})
        self.assertGreater(positions[1][0], positions[2][0])
        self.assertGreater(positions[2][0], positions[3][0])
        position_un = next(coordinate_to_tuple(ligne[1]) for ligne in cases
                           if ligne[3] == self.app.id and ligne[4:8] == (1, 1, 1, 1))
        position_cinq = next(coordinate_to_tuple(ligne[1]) for ligne in cases
                             if ligne[3] == self.app.id and ligne[4:8] == (1, 1, 1, 5))
        self.assertLess(position_un[1], position_cinq[1])
        tiroir_deux = next(coordinate_to_tuple(ligne[1])[0] for ligne in cases
                           if ligne[3] == self.app.id and ligne[4:8] == (1, 1, 2, 1))
        self.assertGreater(position_un[0], tiroir_deux)
        rows = {coordinate_to_tuple(ligne[1])[0] for ligne in cases if ligne[3] == self.app.id}
        for row in rows:
            self.assertRegex(str(ws.cell(row=row, column=2).value), r"^Tiroir \d+$")

    def test_pdf_presente_les_etages_du_haut_vers_le_bas_avec_repere(self):
        octets = pdf.consultation(self.inv)
        flux = b"\n".join(zlib.decompress(m) for m in re.findall(
            rb"stream\n(.*?)\nendstream", octets, re.S))
        positions = [flux.find(pdf._chaine(f"Étage {n}")[1:-1]) for n in (3, 2, 1)]
        self.assertTrue(all(p >= 0 for p in positions), positions)
        self.assertEqual(positions, sorted(positions))
        self.assertIn("avant ".encode("cp1252").hex().encode(), flux)      # « avant → fond » : la flèche vient d'une autre police


if __name__ == "__main__":
    unittest.main()
