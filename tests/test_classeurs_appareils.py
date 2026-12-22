import hashlib
import io
import unittest
from copy import deepcopy

from openpyxl import load_workbook

from modeles.generateur.demos import labo_fictif
from programme import classeurs_appareils
from programme.erreurs import Erreur


class ClasseursAppareils(unittest.TestCase):
    def test_plans_autonomes_et_revisions(self):
        inv, _ = labo_fictif()
        avant = deepcopy(inv)
        premier, second, dernier = inv.appareils
        premier.nom, second.nom = "F/01", "f:01"
        for b in inv.boites:
            if b.appareil == premier.id:
                b.detaillee = True
            elif b.appareil == second.id:
                b.detaillee = False
        revisions = {a.id: n for n, a in enumerate(inv.appareils)}
        manifeste, fichiers = classeurs_appareils.preparer(inv, revisions)
        self.assertEqual(len(fichiers), 3)
        self.assertNotEqual(manifeste["fichiers"][0]["chemin"], manifeste["fichiers"][1]["chemin"])
        for fiche in manifeste["fichiers"]:
            octets = fichiers[fiche["chemin"]]
            self.assertEqual(hashlib.sha256(octets).hexdigest(), fiche["sha256"])
            classeurs_appareils.verifier(octets, inv.id, fiche["appareil"], fiche["revision"])
            wb = load_workbook(io.BytesIO(octets))
            self.assertFalse(wb._external_links)
            self.assertEqual(wb.active, wb.worksheets[0])
            visibles = [ws for ws in wb if ws.sheet_state == "visible"]
            if fiche["appareil"] == second.id:
                self.assertEqual(len(visibles), 1)
            if fiche["appareil"] == premier.id:
                niveaux = {b.etage for b in inv.boites if b.appareil == premier.id and b.etage}
                self.assertEqual(len(visibles), 1 + len(niveaux))
            wb.close()
            with self.assertRaises(Erreur):
                classeurs_appareils.verifier(octets, "autre", fiche["appareil"], fiche["revision"])
        # La préparation ne modifie aucun objet de l'inventaire.
        self.assertEqual(inv.tubes, avant.tubes)
        self.assertEqual([b.id for b in inv.boites], [b.id for b in avant.boites])

    def test_revisions_invalides_et_fichier_invalide(self):
        inv, _ = labo_fictif()
        with self.assertRaises(ValueError):
            classeurs_appareils.preparer(inv, {})
        with self.assertRaises(Erreur):
            classeurs_appareils.verifier(b"illisible", inv.id, "AP1", 0)
