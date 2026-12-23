"""Onglets « Tubes … » des cuves d'azote : chaque boîte en grille, un tube par case, saisie dans Excel."""

import json

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from tests import aides
from programme import api, application, rapprochement

from .test_socle import Base


def appliquer(test, action, **parametres):
    return api.agir(test.d, dict(action=action, parametres=parametres, appliquer=True), "test")


class GrillesAzote(Base):
    def setUp(self):
        super().setUp()
        description = dict(nom="CUVE T", type="azote", temperature="-196 °C (azote)", gabarit_boite="GB01",
                           dimensions=[None, None, None],
                           etages=[dict(disposition="racks", racks=1, gabarit="GR08", tiroirs=2, places_tiroir=1)])
        appliquer(self, "creer_appareil", description=description)
        appliquer(self, "ranger", contenu="Lignées HEK", ou="CUVE T-1-1-1-1", gabarit="GB01")
        self.boite = next(b for b in self.etat().apres.boites if b.contenu == "Lignées HEK")
        appliquer(self, "ajouter_tubes", boite=self.boite.id, noms="HEK 293T\nHEK 293T")

    def grilles(self):
        wb = load_workbook(aides.plans(self.d, "CUVE T"))
        lignes = [dict(zip(["onglet", "cellule", "boite", "ligne", "colonne", "tube", "texte_ecrit"], r))
                  for r in wb["_Tubes"].iter_rows(min_row=2, values_only=True)
                  if r[0] == "Tubes canister 1"]
        return wb, lignes

    def test_onglet_de_tubes_apres_le_plan_de_la_cuve(self):
        wb, lignes = self.grilles()
        noms = wb.sheetnames
        self.assertIn("Tubes canister 1", noms)
        self.assertEqual(noms.index("Tubes canister 1"), noms.index("Plan") + 1)
        self.assertEqual(len(lignes), 81)  # grille 9 × 9
        plein = [l for l in lignes if l["tube"]]
        self.assertEqual(len(plein), 2)
        cellule = wb["Tubes canister 1"][plein[0]["cellule"]]
        self.assertEqual(cellule.value, "HEK 293T")
        self.assertFalse(cellule.protection.locked)

    def test_saisies_reprises_et_case_videe_restauree(self):
        wb, lignes = self.grilles()
        ws = wb["Tubes canister 1"]
        plein = [l for l in lignes if l["tube"]]
        vide = next(l for l in lignes if not l["tube"])
        ws[plein[0]["cellule"]] = "HEK 293T clone 4"
        ws[plein[1]["cellule"]] = None
        ws[vide["cellule"]] = "Nouvelle lignée\nP2 · 15/12/2026"
        wb.save(aides.plans(self.d, "CUVE T"))
        r = self.etat()
        self.assertTrue(any(c["type"] == "CASE_TUBE_VIDEE" for c in r.conflits))
        api.agir(self.d, dict(action="synchroniser", parametres={},
                              resolutions={plein[1]["tube"]: "restaurer"}, appliquer=True), "test")
        tubes = {t.nom: t for t in self.etat().apres.tubes if t.boite == self.boite.id}
        self.assertIn("HEK 293T clone 4", tubes)
        self.assertIn("HEK 293T", tubes)  # la case vidée ne sort pas le tube
        nouveau = tubes["Nouvelle lignée"]
        self.assertEqual((nouveau.ligne, nouveau.colonne), (vide["ligne"], vide["colonne"]))
        wb, _ = self.grilles()
        self.assertEqual(wb["Tubes canister 1"][vide["cellule"]].value, "Nouvelle lignée\nP2 · 15/12/2026")

    def test_retrait_confirme_conserve_la_position_et_actualise_le_compteur(self):
        wb, lignes = self.grilles()
        cible = next(l for l in lignes if l["tube"])
        wb["Tubes canister 1"][cible["cellule"]] = None
        wb.save(aides.plans(self.d, "CUVE T"))
        demande = dict(action="synchroniser", parametres={}, resolutions={cible["tube"]: "retirer"})
        avant = (aides.plans(self.d, "CUVE T")).read_bytes()
        api.agir(self.d, demande, "test")
        self.assertEqual((aides.plans(self.d, "CUVE T")).read_bytes(), avant)
        api.agir(self.d, dict(demande, appliquer=True), "test")
        inv = self.etat().apres
        tube = next(t for t in inv.tubes if t.id == cible["tube"])
        self.assertEqual(tube.statut, "corbeille")
        self.assertEqual(inv.remplissage(next(b for b in inv.boites if b.id == self.boite.id)), "1 / 81")
        wb, lignes = self.grilles()
        position = next(l for l in lignes if l["cellule"] == cible["cellule"])
        self.assertEqual((position["ligne"], position["colonne"]), (cible["ligne"], cible["colonne"]))
        self.assertIsNone(wb["Tubes canister 1"][cible["cellule"]].value)

    def test_trente_septieme_position_d_un_format_neuf_par_neuf(self):
        _, lignes = self.grilles()
        self.assertEqual((lignes[36]["ligne"], lignes[36]["colonne"]), (5, 1))

    def test_effacement_ne_retire_pas_un_tube_deplace_depuis_la_publication(self):
        lot, _ = application.consulter(self.d)
        grille = next(g for g in lot.grilles if g.get("tube"))
        tube = next(t for t in lot.inv.tubes if t.id == grille["tube"])
        tube.colonne += 1
        grille["valeur"] = ""
        conflits = []
        rapprochement._reprendre_grilles(lot, lot.inv, [], lambda *args: conflits.append(args),
                                         {tube.id: "retirer"})
        self.assertEqual(tube.statut, "present")
        self.assertTrue(any("changé de position" in c[3] for c in conflits))

    def test_colonne_ajoutee_conservee_dans_a_verifier(self):
        lot, _ = application.consulter(self.d)
        grille = next(g for g in lot.grilles if g.get("tube") and g["boite"] == self.boite.id)
        wb = load_workbook(aides.plans(self.d, "CUVE T"))
        ws = wb[grille["feuille"]]
        refs = json.loads(grille["tableau"])
        colonne = max(ws[ref].column for ref in refs.values()) + 1
        ligne = ws[refs["nom"]].row
        entete = min(ws[json.loads(g["tableau"])["nom"]].row for g in lot.grilles
                     if g["onglet"] == grille["onglet"] and g["boite"] == grille["boite"] and g.get("tableau")) - 1
        ws.cell(entete, colonne, "Dilution libre")
        ws.cell(ligne, colonne, "1/20")
        wb.save(aides.plans(self.d, "CUVE T"))
        r = self.etat()
        self.assertTrue(any("colonne ajoutée" in a for a in r.avertissements))
        self.assertTrue(api.etat(self.d)["colonnes_a_verifier"])
        appliquer(self, "synchroniser")
        lot, _ = application.consulter(self.d)
        self.assertTrue(any(a["cellule"] == f"{get_column_letter(colonne)}{ligne}"
                            and a["valeur"] == "Dilution libre : 1/20" for a in lot.a_verifier))
        self.assertFalse(api.etat(self.d)["colonnes_a_verifier"])
