"""Particularités de Windows, simulées ici pour être vérifiées sur tous les systèmes."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from modeles.generateur.demos import labo_fictif
from modeles.generateur.ecriture import ecrire_inventaire
from programme import stockage

RACINE = Path(__file__).resolve().parents[1]


def refus(code):
    e = PermissionError(13, "Access is denied")
    e.winerror = code
    return e


class FichierTenu(unittest.TestCase):
    def test_un_fichier_tenu_un_instant_finit_par_etre_remplace(self):
        with tempfile.TemporaryDirectory() as t:
            source, cible = Path(t) / "a", Path(t) / "b"
            source.write_text("neuf")
            cible.write_text("ancien")
            vrai, refus_restants = os.replace, [refus(5), refus(32), refus(5)]

            def capricieux(a, b):
                if refus_restants:
                    raise refus_restants.pop()
                vrai(a, b)

            with mock.patch("programme.stockage.os.replace", capricieux):
                stockage.remplacer(source, cible)
            self.assertEqual(cible.read_text(), "neuf")

    def test_un_vrai_refus_remonte(self):
        with mock.patch("programme.stockage.os.replace", side_effect=PermissionError(13, "refusé")) as r:
            with self.assertRaises(PermissionError):
                stockage.remplacer("a", "b")
            self.assertEqual(r.call_count, 1)
        with self.assertRaises(PermissionError):
            stockage.insister(mock.Mock(side_effect=refus(5)), delai=0.05)


class SortieLisible(unittest.TestCase):
    def test_les_accents_sortent_en_utf8_quel_que_soit_le_codage_du_poste(self):
        with tempfile.TemporaryDirectory() as t:
            inv, _ = labo_fictif()
            ecrire_inventaire(inv, Path(t))
            env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(RACINE)}
            base = [sys.executable, "-P", "-m", "programme", "-d", t]
            r = subprocess.run([*base, "--json", "actions"], env=env, capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Crée une boîte", json.dumps(json.loads(r.stdout.decode("utf-8")), ensure_ascii=False))
            demande = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
            r = subprocess.run([*base, "mcp"], env=env, input=demande.encode() + b"\n", capture_output=True, timeout=60)
            self.assertIn("écriture", r.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
