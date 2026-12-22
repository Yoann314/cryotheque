"""Journal par opération, reprise et compatibilité avec le CSV historique."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from programme import stockage
from programme.erreurs import Erreur


class JournalOperations(unittest.TestCase):
    def test_legacy_reprise_ordre_et_protection(self):
        with TemporaryDirectory() as dossier:
            historique = Path(dossier) / "historique"
            historique.mkdir()
            ancien = historique / "journal.csv"
            ancien.write_text("operation;effet;champ\nancienne;1;avant\n", encoding="utf-8-sig")
            original = ancien.read_bytes()
            premiere = [dict(operation="première", effet=1, champ="=texte")]
            seconde = [dict(operation="seconde", effet=1, champ="après")]
            stockage.ajouter_journal(dossier, premiere)
            stockage.ajouter_journal(dossier, seconde)
            stockage.ajouter_journal(dossier, premiere)
            self.assertEqual(ancien.read_bytes(), original)
            self.assertEqual([l["operation"] for l in stockage.lire_journal(dossier)],
                             ["ancienne", "première", "seconde"])
            self.assertEqual(stockage.lire_journal(dossier)[1]["champ"], "=texte")
            self.assertEqual(len(list((historique / "journal-operations").glob("*.csv"))), 2)
            with self.assertRaises(Erreur):
                stockage.ajouter_journal(dossier, [dict(operation="première", effet=1, champ="autre")])
