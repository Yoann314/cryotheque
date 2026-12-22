"""P10 : l'initialisation réelle sépare les identités des modèles vides."""

import json
import tempfile
import unittest
import uuid
from pathlib import Path

from openpyxl import load_workbook

from programme import api, initialisation, lecture
from programme.cli import main
from programme.erreurs import Erreur


class Initialisation(unittest.TestCase):
    def test_deux_creations_depuis_le_meme_modele_ont_des_uuids_distincts(self):
        racine = Path(tempfile.mkdtemp(prefix="cryo-initialisation-"))
        dossiers = [racine / "alpha", racine / "beta"]
        for dossier, nom in zip(dossiers, ("Alpha", "Beta")):
            initialisation.creer(dossier, langue="fr", nom=nom)

        identites = []
        for dossier in dossiers:
            lot = lecture.lire(dossier)
            identites.append(lot.inv.id)
            for role, chemin in lot.chemins.items():
                wb = load_workbook(chemin, read_only=True, data_only=True)
                meta = {r[0]: r[1] for r in wb["_Cryotheque"].iter_rows(min_row=2, max_col=2, values_only=True)}
                self.assertEqual(meta["classeur"], role)
                self.assertEqual(meta["inventaire_id"], lot.inv.id)
                uuid.UUID(meta["inventaire_id"])
            reference = json.loads((dossier / "historique" / "reference.json").read_text(encoding="utf-8"))
            self.assertEqual(reference["inventaire_id"], lot.inv.id)

        self.assertNotEqual(*identites)

        api.agir(dossiers[0], {"action": "renommer_inventaire", "parametres": {"nom": "Alpha renommé"},
                                "appliquer": True}, "test")
        lot = lecture.lire(dossiers[0])
        self.assertEqual(lot.inv.id, identites[0])
        self.assertEqual(json.loads((dossiers[0] / "historique" / "reference.json").read_text(
            encoding="utf-8"))["inventaire_id"], identites[0])

    def test_refuse_d_initialiser_un_dossier_non_vide(self):
        dossier = Path(tempfile.mkdtemp(prefix="cryo-initialisation-"))
        marqueur = dossier / "garder.txt"
        marqueur.write_text("présent", encoding="utf-8")
        with self.assertRaises(Erreur):
            initialisation.creer(dossier, langue="fr")
        self.assertEqual(marqueur.read_text(encoding="utf-8"), "présent")

    def test_un_nom_invalide_ne_laisse_pas_de_dossier_temporaire(self):
        parent = Path(tempfile.mkdtemp(prefix="cryo-initialisation-"))
        with self.assertRaises(Erreur):
            initialisation.creer(parent / "beta", nom="   ")
        self.assertEqual(list(parent.iterdir()), [])

    def test_commande_cli_initialiser(self):
        destination = Path(tempfile.mkdtemp(prefix="cryo-initialisation-")) / "nouveau"
        self.assertEqual(main(["initialiser", "--vers", str(destination), "--langue", "en"]), 0)
        self.assertEqual(lecture.lire(destination).inv.langue, "en")


if __name__ == "__main__":
    unittest.main()
