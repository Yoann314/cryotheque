"""Grands appareils : 500 places, 48 grilles de tubes, façade et canisters dans leur classeur."""

import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire
from modeles.generateur.modele import Etage
from programme import application, lecture, metier, vue_spatiale
from programme.erreurs import Erreur
from tests import aides


def tableau(wb, cle):
    return [l for _, l in lecture.lire_tableau(wb[schema.ONGLETS[cle][0]], getattr(schema, "COLS_" + cle.upper()))]


class GeometrieSpatiale(unittest.TestCase):
    def test_frigo_500_places_et_cuve_48_grilles(self):
        inv, details = demos.geometrie_spatiale()
        frigo = next(a for a in inv.appareils if a.nom == "FRIGO-SPATIAL")
        cuve = next(a for a in inv.appareils if a.nom == "CUVE-SPATIALE")
        self.assertEqual(len(metier.places_existantes(inv)[frigo.id]), 500)
        rack_mixte = [b for b in inv.boites if (b.appareil, b.etage, b.rack) == (frigo.id, 1, 1)]
        canister = [b for b in inv.boites if b.appareil == cuve.id]
        self.assertEqual((len(rack_mixte), sum(b.detaillee for b in rack_mixte), len(canister)), (20, 2, 48))
        with tempfile.TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            lot, r = application.consulter(dossier)
            self.assertEqual((lot.ecarts, r.conflits, metier.photo(r.apres)["boites"].keys()), ({}, [], {b.id: 0 for b in inv.boites}.keys()))
            wb = load_workbook(aides.plans(dossier, "FRIGO-SPATIAL"))
            self.assertEqual(len(tableau(wb, "cases")), 500)
            self.assertEqual(len([n for n in wb.sheetnames if n.startswith("Tubes ")]), 1)
            comptes = Counter(g["boite"] for g in tableau(wb, "tubes_grilles"))
            self.assertEqual({b.id: comptes[b.id] for b in rack_mixte}, {b.id: 81 if b.detaillee else 0 for b in rack_mixte})
            wb = load_workbook(aides.plans(dossier, "CUVE-SPATIALE"))
            self.assertEqual(len([n for n in wb.sheetnames if n.startswith("Tubes ")]), 6)
            comptes = Counter(g["boite"] for g in tableau(wb, "tubes_grilles"))
            self.assertEqual(comptes, {b.id: 81 for b in canister})

    def test_facade_mixte_conserve_les_places_ouvertes(self):
        inv, _ = demos.labo_fictif()
        app = next(a for a in inv.appareils if a.type == "vertical")
        numero = max(e.numero for e in inv.etages if e.appareil == app.id) + 1
        inv.etages.append(Etage("ET-TEST", app.id, numero, 3, "ouverte"))
        boite = deepcopy(inv.boites[0])
        boite.id, boite.appareil, boite.etage, boite.rack, boite.tiroir, boite.place = "BX-TEST", app.id, numero, None, None, 1
        inv.boites.append(boite)
        with tempfile.TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier))
            wb = load_workbook(aides.plans(dossier, app.id))
            cases = tableau(wb, "cases")
            self.assertEqual(len({c["cellule"] for c in cases}), len(cases))
            for b in (b for b in inv.boites if b.appareil == app.id):
                c, = [c for c in cases if c["boite"] == b.id]
                self.assertEqual((wb["Plan"][c["cellule"]].value, c["rack"]), (b.contenu, b.rack))

    def test_deux_boites_au_meme_endroit_sont_refusees(self):
        inv, _ = demos.exemple_fifi()
        index = vue_spatiale.indexer(inv)
        b = inv.boites[0]
        self.assertEqual(index["boites"][(b.appareil, *metier.cle_place(b))], b.id)
        autre = deepcopy(b)
        autre.id = "BX-TEST"
        inv.boites.append(autre)
        with self.assertRaises(Erreur):
            vue_spatiale.indexer(inv)


if __name__ == "__main__":
    unittest.main()
