"""Familles de racks (tiroirs, étagère à boîtes, tiroirs Falcon) et appareils créés vides."""

import unittest

from openpyxl import load_workbook

from programme import api, gabarits, metier, structure
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base


class Racks(Base):
    VIDE = dict(nom="NEUF", type="vertical", temperature="-80 °C", gabarit_boite="GB01", allure="congelateur",
                etages=[dict(disposition="racks", racks=3, gabarit="GR04", poses=[])] * 2)

    def neuf(self):
        appliquer(self, "creer_appareil", description=self.VIDE)
        return self.appareil()

    def appareil(self, nom="NEUF"):
        return next(a for a in api.etat(self.d)["appareils"] if a["nom"] == nom)

    def test_un_appareil_neuf_est_vide_puis_se_remplit(self):
        a = self.neuf()
        self.assertEqual((a["places"], a["racks"]), (0, []))
        self.assertEqual([e["racks"] for e in a["description"]["etages"]], [3, 3])
        for position, gabarit in enumerate(("GR04", "GRE45", "GRF25"), start=1):
            appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=position, gabarit=gabarit)
        a = self.appareil()
        self.assertEqual([r["genre"] for r in a["racks"]], ["tiroirs", "etagere", "falcon"])
        self.assertEqual(a["places"], 20 + 20 + 10)
        self.assertFalse(self.etat().conflits)

    def test_garnir_l_etage_puis_tout_l_appareil(self):
        self.neuf()
        appliquer(self, "ajouter_rack", appareil="NEUF", etage=2, gabarit="GRE44", portee="etage")
        self.assertEqual({(r["etage"], r["genre"]) for r in self.appareil()["racks"]}, {(2, "etagere")})
        appliquer(self, "ajouter_rack", appareil="NEUF", gabarit="GRF24", portee="appareil")
        self.assertEqual(len(self.appareil()["racks"]), 6)
        with self.assertRaises(Erreur):
            appliquer(self, "ajouter_rack", appareil="NEUF", gabarit="GRF24", portee="appareil")

    def test_les_boites_falcon_vont_dans_leurs_tiroirs_seulement(self):
        self.neuf()
        for position, gabarit in ((1, "GR04"), (2, "GRE45"), (3, "GRF25")):
            appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=position, gabarit=gabarit)
        inv = self.etat().apres
        for gid in ("GB14", "GB15", "GBF15"):
            for position in (1, 2):
                with self.subTest(gid=gid, position=position), self.assertRaises(Erreur):
                    metier.ranger(inv, "Milieu", f"NEUF-1-{position}-1-1", gabarit=gid)
        metier.ranger(inv, "Milieu 15", "NEUF-1-3-1-1", gabarit="GB14")
        metier.ranger(inv, "Milieu 50", "NEUF-1-3-2-1", gabarit="GB15")
        metier.ranger(inv, "Cryotubes", "NEUF-1-2-1-1", gabarit="GB01")

    def test_etagere_a_falcon_meme_hauteur_que_les_tiroirs_falcon(self):
        self.neuf()
        for position, gabarit in ((1, "GRF25"), (2, "GRG25"), (3, "GRE45")):
            appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=position, gabarit=gabarit)
        racks = self.appareil()["racks"]
        self.assertEqual([r["genre"] for r in racks], ["falcon", "etagere_falcon", "etagere"])
        inv = self.etat().apres
        metier.ranger(inv, "Milieu 50", "NEUF-1-2-2-1", gabarit="GB15")
        with self.assertRaises(Erreur):
            metier.ranger(inv, "Milieu 50", "NEUF-1-3-1-1", gabarit="GB15")

    def test_modifier_l_appareil_garde_ses_racks_et_ses_vides(self):
        self.neuf()
        appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=1, gabarit="GRF25")
        appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=3, gabarit="GRE45")
        avant = self.appareil()
        appliquer(self, "redefinir_appareil", appareil=avant["id"],
                  description=dict(avant["description"], temperature="-70 °C"))
        apres = self.appareil()
        self.assertEqual([(r["id"], r["position"], r["gabarit"]) for r in avant["racks"]],
                         [(r["id"], r["position"], r["gabarit"]) for r in apres["racks"]])
        appliquer(self, "dupliquer_appareil", appareil="NEUF", nom="COPIE")
        self.assertEqual([r["position"] for r in self.appareil("COPIE")["racks"]], [1, 3])

    def test_le_type_de_rack_est_ecrit_dans_excel_et_partage(self):
        self.neuf()
        appliquer(self, "ajouter_gabarit_rack", nom="Falcon 3 × 2", tiroirs=3, places=2, genre="falcon")
        inv = self.etat().apres
        g = next(g for g in inv.gabarits_racks.values() if g["nom"] == "Falcon 3 × 2")
        self.assertEqual((g["genre"], g["hauteur_boite_max"]), ("falcon", 13))
        feuille = load_workbook(self.d / "Configuration.xlsx")["Gabarits racks"]
        entetes = [c.value for c in feuille[1]]
        colonne = entetes.index("Type de rack") + 1
        self.assertIn("Tiroirs Falcon", [feuille.cell(row=n, column=colonne).value for n in range(2, feuille.max_row + 1)])
        appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=1, gabarit=g["id"])
        appliquer(self, "ajouter_rack", appareil="NEUF", etage=1, position=2, gabarit="GR01")
        inv = self.etat().apres
        paquet = gabarits.exporter(inv, "appareil", self.appareil()["id"])["bibliotheque"]
        modele = next(m for m in paquet["modeles"] if m["type"] == "appareil")
        self.assertEqual([p["position"] for p in modele["donnees"]["etages"][0]["poses"]], [1, 2])
        with self.assertRaises(Erreur):
            structure.ajouter_gabarit_rack(inv, "X", 1, 1, genre="inconnu")


if __name__ == "__main__":
    unittest.main()
