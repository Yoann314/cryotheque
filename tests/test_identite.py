"""P12 : identité, rôle, langue et révision cohérents avant lecture métier."""

import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import lecture
from programme.erreurs import Erreur


class CoherenceIdentite(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp(prefix="cryo-identite-"))
        inv, details = demos.exemple_fifi()
        ecrire_inventaire(inv, self.dossier, **details)

    def modifier_meta(self, role, cle, valeur):
        chemin = lecture.chemins(self.dossier)[role]
        wb = load_workbook(chemin)
        ws = wb["_Cryotheque"]
        for ligne in range(2, ws.max_row + 1):
            if ws.cell(ligne, 1).value == cle:
                ws.cell(ligne, 2).value = valeur
                break
        else:
            raise AssertionError(f"Métadonnée absente : {cle}")
        wb.save(chemin)

    def refuser_sans_ecriture(self, fragment):
        chemins = lecture.chemins(self.dossier)
        avant = {role: path.read_bytes() for role, path in chemins.items()}
        with self.assertRaises(Erreur) as erreur:
            lecture.lire(self.dossier)
        self.assertEqual(erreur.exception.code, "FICHIERS_INVALIDES")
        self.assertIn(fragment, erreur.exception.message)
        self.assertEqual(avant, {role: path.read_bytes() for role, path in chemins.items()})

    def test_refuse_un_role_de_classeur_incorrect(self):
        self.modifier_meta("configuration", "classeur", "details")
        self.refuser_sans_ecriture("Configuration.xlsx")

    def test_refuse_un_identifiant_vide(self):
        self.modifier_meta("details", "inventaire_id", "")
        self.refuser_sans_ecriture("Détails.xlsx")

    def test_refuse_une_langue_differente(self):
        self.modifier_meta("details", "langue", "en")
        self.refuser_sans_ecriture("Détails.xlsx")

    def test_une_configuration_inchangee_garde_sa_revision(self):
        """Chaque fichier garde la révision de sa dernière écriture ; Détails.xlsx dit laquelle est attendue."""
        self.modifier_meta("details", "revision", 4)
        self.assertEqual(lecture.lire(self.dossier).revision, 4)

    def test_refuse_les_versions_fractionnaires(self):
        self.modifier_meta("details", "version_schema", 1.5)
        self.refuser_sans_ecriture("version de format")

    def test_refuse_les_revisions_fractionnaires(self):
        self.modifier_meta("details", "revision", lecture.lire(self.dossier).revision + 0.5)
        self.refuser_sans_ecriture("révision")

    def test_refuse_un_melange_d_identites(self):
        self.modifier_meta("configuration", "inventaire_id", "autre-inventaire")
        self.refuser_sans_ecriture("Configuration.xlsx")


if __name__ == "__main__":
    unittest.main()
