"""Une modification isolée ne recalcule pas l'héritage des autres tubes."""

from pathlib import Path
from io import BytesIO
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from openpyxl import load_workbook
from modeles.generateur import schema
from modeles.generateur.ecriture import ecrire_inventaire
from programme import excel, lecture, metier, rapprochement
from outils.mesurer_inventaire import construire


class DetailsTubesCibles(unittest.TestCase):
    def test_chaine_calculee_une_fois_par_boite(self):
        inv = construire(20)
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier))
            lot = lecture.lire(dossier)
            inv = rapprochement.rapprocher(lot).apres
            tube = inv.tubes[0]
            metier.modifier_tube(inv, tube.id, nom="Témoin")
            original = type(inv).chaine_boite
            with mock.patch.object(type(inv), "chaine_boite", autospec=True, side_effect=original) as calcul:
                excel.construire_details(lot, inv, metier.photo(inv), {tube.id}, [], set(), [], 1, "test")
            self.assertEqual(calcul.call_count, 1)

    def test_tags_herites_identiques_avec_et_sans_heritage(self):
        inv = construire(20)
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier))
            lot = lecture.lire(dossier)
            inv = rapprochement.rapprocher(lot).apres
            inv.appareils[0].tags = ["Équipe"]
            inv.boites[0].tags = ["Projet"]
            inv.tubes[0].tags = ["Projet"]
            inv.tubes[1].heriter_tags = False
            attendus = {t.id: ", ".join(inv.tags_herites_tube(t)) for t in inv.tubes}
            octets = excel.construire_details(lot, inv, metier.photo(inv), set(attendus), [], set(), [], 1, "test")
            wb = load_workbook(BytesIO(octets), data_only=True)
            colonnes = list(schema.COLS_TUBES_COMMUNES) + [schema.Col("id", "ID", "ID")]
            lignes = dict(lecture.lire_tableau(lecture.feuille(wb, "tubes"), colonnes))
            self.assertEqual({l["id"]: l["tags_herites"] or "" for l in lignes.values()}, attendus)
            wb.close()
