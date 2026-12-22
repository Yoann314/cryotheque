"""X01 : fixtures spatiales fictives pour le plan et les grilles Excel."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire
from programme.metier import places_existantes


class GeometrieSpatiale(unittest.TestCase):
    def test_frigo_500_places_et_cuve_48_grilles(self):
        inv, details = demos.geometrie_spatiale()
        frigo = next(a for a in inv.appareils if a.nom == "FRIGO-SPATIAL")
        cuve = next(a for a in inv.appareils if a.nom == "CUVE-SPATIALE")
        self.assertEqual(len(places_existantes(inv)[frigo.id]), 500)

        rack_mixte = [b for b in inv.boites if b.appareil == frigo.id and
                      (b.etage, b.rack) == (1, 1)]
        self.assertEqual(len(rack_mixte), 20)
        self.assertEqual(sum(b.detaillee for b in rack_mixte), 2)
        self.assertEqual(sum(t.boite in {b.id for b in rack_mixte} for t in inv.tubes), 2)

        canister_boxes = [b for b in inv.boites if b.appareil == cuve.id]
        self.assertEqual(len(canister_boxes), 48)
        self.assertTrue(all(b.detaillee and inv.g_boite(b.gabarit)["capacite"] == 81
                            for b in canister_boxes))

        dossier = Path(tempfile.mkdtemp(prefix="cryo-spatial-"))
        ecrire_inventaire(inv, dossier, **details)
        wb = load_workbook(dossier / "Cryothèque.xlsx", read_only=True, data_only=True)
        cases = wb[schema.ONGLETS["cases"][0]]
        app_index = schema.COLS_CASES.index(next(c for c in schema.COLS_CASES if c.cle == "appareil"))
        self.assertEqual(sum(l[app_index] == frigo.id for l in
                             cases.iter_rows(min_row=2, values_only=True)), 500)
        onglets = [n for n in wb.sheetnames if n.startswith("Tubes CUVE-SPATIALE")]
        self.assertEqual(len(onglets), 6)
        grille = wb[schema.ONGLETS["tubes_grilles"][0]]
        colonnes = [c.value for c in grille[1]]
        i_boite = colonnes.index(schema.COLS_TUBES_GRILLES[2].fr)
        comptes = Counter(l[i_boite] for l in grille.iter_rows(min_row=2, values_only=True))
        for b in canister_boxes:
            self.assertEqual(comptes[b.id], 81)
        for b in rack_mixte:
            self.assertEqual(comptes[b.id], 81 if b.detaillee else 0)
        onglets_frigo = [n for n in wb.sheetnames if n.startswith("Tubes FRIGO-SPATIAL")]
        self.assertEqual(len(onglets_frigo), 1)
        self.assertTrue(all(b.detaillee or b.appareil == cuve.id for b in inv.boites
                            if b.id in comptes))


if __name__ == "__main__":
    unittest.main()
