"""Tableau d'étiquettes pour les imprimantes de laboratoire : une ligne par étiquette, champs en première ligne."""

import base64
import csv
import io
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import openpyxl

from programme import api
from programme.erreurs import Erreur

from .test_socle import Base


class EtiquettesExcel(Base):
    def calcul(self, **p):
        return api.calcul(self.d, dict(calcul="etiquettes", parametres=p))

    def test_une_ligne_par_tube_et_par_exemplaire(self):
        etat = api.etat(self.d)
        boite = next(b for b in etat["boites"].values() if any(t["boite"] == b["id"] for t in etat["tubes"].values()))
        tubes = [t for t in etat["tubes"].values() if t["boite"] == boite["id"] and t["statut"] in ("present", "sorti")]
        r = self.calcul(boite=boite["id"], colonnes="nom,adresse,position,id,qr", exemplaires=2)
        self.assertEqual(r["entetes"], ["Nom", "Emplacement", "Position", "Identifiant", "Code QR"])
        self.assertEqual(r["total"], 2 * len(tubes))
        self.assertEqual(r["lignes"][0], r["lignes"][1])
        self.assertEqual({l[3] for l in r["lignes"]}, {t["id"] for t in tubes})
        for nom, adresse, _pos, ident, qr in r["lignes"]:
            self.assertEqual((nom, adresse), (etat["tubes"][ident]["nom"], etat["tubes"][ident]["adresse"]))
            self.assertTrue(qr.startswith(f"{nom} | "), qr)       # lisible sans Cryothèque
            self.assertTrue(qr.endswith(f":tube:{ident}"), qr)

    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_meme_code_qr_que_l_interface(self):
        """Le code du fichier (Brady, Zebra…) et celui que dessine la page sont le même texte."""
        from types import SimpleNamespace

        from programme.etiquettes import code_qr
        cas = [["tube", "TU1", "PBMC", "Freezer −80-1-2:A1", "2024-03-01"], ["tube", "TU1/m2", "a|b\n c", "X › Y", ""], ["boite", "BO:é 1", "", "", ""],
               ["tube", "TU9", "é" * 90, "A-1", "2024-03-01"], ["tube", "TU9", "Un nom assez long pour un tube", "Congélateur au nom vraiment très long du couloir-4-3-2-1:H12", "2024-03-01"]]
        js = ("global.window={};" + (Path(__file__).resolve().parents[1] / "interface/codes.js").read_text(encoding="utf-8")
              + ";console.log(JSON.stringify(" + json.dumps(cas) + ".map(([g,i,nom,adresse,date])=>window.CryoCodes.encoder('3f2c9a70-5b1e',g,i,{nom,adresse,date}))))")
        lus = json.loads(subprocess.run([shutil.which("node")], input=js.encode(), capture_output=True, check=True).stdout)
        self.assertEqual(lus, [code_qr(SimpleNamespace(id="3f2c9a70-5b1e"), *c) for c in cas])

    def test_classeur_simple_tout_en_texte(self):
        etat = api.etat(self.d)
        t = next(t for t in etat["tubes"].values() if t["statut"] == "present")
        r = self.calcul(ids=[t["id"], t["boite"]], colonnes=[{"cle": "nom", "titre": "Ligne 1"}, {"cle": "date", "titre": "Ligne 1"}], excel=True)
        ws = openpyxl.load_workbook(io.BytesIO(base64.b64decode(r["classeur"]))).worksheets
        self.assertEqual(len(ws), 1)
        self.assertEqual([c.value for c in ws[0][1]], ["Ligne 1", "Ligne 1 2"])
        self.assertEqual([ws[0].cell(2, 1).value, ws[0].cell(3, 1).value], [t["nom"], etat["boites"][t["boite"]]["contenu"]])
        self.assertFalse(ws[0].merged_cells.ranges)
        self.assertEqual({c.number_format for ligne in ws[0].iter_rows() for c in ligne}, {"@"})
        self.assertTrue(r["nom"].endswith(".xlsx"))

    def test_csv_pour_brady(self):
        """Virgules, UTF-8 signé, champs en première ligne ; un texte avec une virgule reste une seule colonne."""
        etat = api.etat(self.d)
        t = next(t for t in etat["tubes"].values() if t["statut"] == "present")
        r = self.calcul(ids=[t["id"]], colonnes=[{"cle": "nom", "titre": "Échantillon, nom"}, {"cle": "id"}], csv=True)
        brut = base64.b64decode(r["csv"])
        self.assertTrue(brut.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(list(csv.reader(io.StringIO(brut.decode("utf-8-sig")))), [["Échantillon, nom", "Identifiant"], [t["nom"], t["id"]]])
        self.assertTrue(r["nom"].endswith(".csv"))
        self.assertNotIn("classeur", r)

    def test_refus(self):
        for p in (dict(colonnes="inconnue"), dict(ids=["X999"]), dict(quoi="racks"), dict(exemplaires="deux")):
            with self.subTest(p), self.assertRaises(Erreur):
                self.calcul(**p)
        self.assertGreater(self.calcul(quoi="boites")["total"], 0)
