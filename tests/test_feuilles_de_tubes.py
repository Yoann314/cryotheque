"""Feuilles de tubes : cases carrées à la couleur du bouchon, contenu des Falcon, liste, et classeurs d'avant redessinés."""

import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur.modele import microtubes
from modeles.generateur.tubes import COTE, SANS_COULEUR
from programme import api, application, excel, export, fichiers, metier, recherche, serveur
from programme.erreurs import Erreur
from tests import aides


class Base(unittest.TestCase):
    """Inventaire écrit par la version précédente : liste à droite des grilles, tubes des Falcon en données brutes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name) / "Cryothèque"
        with zipfile.ZipFile(aides.DONNEES / "feuilles-v1.zip") as z:
            z.extractall(self.d)
        self.chemin = self.d / "B414" / "FIFI.xlsx"

    def inv(self):
        return application.consulter(self.d)[1].apres

    def tube(self, nom):
        return next(t for t in self.inv().tubes if t.nom == nom)

    def agir(self, action, resolutions=None, **p):
        return api.agir(self.d, dict(action=action, parametres=p, resolutions=resolutions or {}, appliquer=True), "Test")

    def lignes(self, wb):
        entetes, *lignes = wb["_Tubes"].iter_rows(values_only=True)
        return [dict(zip(entetes, l)) for l in lignes]


class ClasseursDAvant(Base):
    def test_refaits_a_l_ouverture_sans_rien_changer_a_l_inventaire(self):
        avant, ancien = metier.photo(self.inv()), self.chemin.read_bytes()
        self.assertTrue(fichiers.a_redessiner(fichiers.lire_registre(self.d / "Détails.xlsx")))
        serveur.mettre_a_niveau(self.d)
        self.assertIn("Liste des tubes", load_workbook(self.chemin).sheetnames)
        self.assertEqual(metier.photo(self.inv()), avant)
        self.assertFalse(api.etat(self.d)["changements"])
        gardes = [p.read_bytes() for p in (self.d / "historique").rglob("*.xlsx")]
        self.assertIn(ancien, gardes)               # l'original attend dans historique
        refait = self.chemin.read_bytes()
        self.assertFalse(excel.redessiner(self.d))  # une seule fois
        self.assertEqual(self.chemin.read_bytes(), refait)

    def test_saisie_en_attente_jamais_acceptee_a_la_place_de_l_equipe(self):
        wb = load_workbook(self.chemin)
        ligne = next(l for l in self.lignes(wb) if l["Tube (ID)"] == self.tube("Souris 12").id)
        cellule = json.loads(ligne["Cellules tableau"])["champ:concentration"]
        wb[ligne["Onglet"]][cellule] = "15"
        wb.save(self.chemin)
        self.assertFalse(excel.redessiner(self.d))
        self.assertEqual(self.tube("Souris 12").champs["concentration"], "15")      # lue dans l'ancienne présentation
        self.agir("synchroniser")
        self.assertIn("Liste des tubes", load_workbook(self.chemin).sheetnames)
        self.assertEqual(self.tube("Souris 12").champs["concentration"], "15")


class Cases(Base):
    def setUp(self):
        super().setUp()
        excel.redessiner(self.d)
        self.wb = load_workbook(self.chemin)
        self.ws = self.wb["Tubes étage 1"]

    def case(self, nom):
        return next(c for l in self.ws.iter_rows() for c in l if str(c.value or "").split("\n")[0] == nom and c.column > 1)

    def test_carres_a_la_couleur_du_bouchon(self):
        vert = self.case("Souris 12")
        self.assertEqual(vert.fill.fgColor.rgb[-6:], "35A98C")
        self.assertEqual(self.ws.row_dimensions[vert.row].height, COTE)
        largeur = self.ws.column_dimensions["B"].width * 7      # pixels sous Windows
        self.assertLess(abs(largeur - COTE * 4 / 3), 8)
        self.assertEqual(self.case("PBS stérile").fill.fgColor.rgb[-6:], SANS_COULEUR)
        self.assertFalse(vert.protection.locked)

    def test_contenu_d_un_falcon_en_clair(self):
        falcon = self.case("ALQ-01")
        self.assertIn("12 tubes dedans", falcon.value)
        petits = [self.case(f"ALQ-01.{k:02d}") for k in range(1, 13)]
        self.assertEqual({c.fill.fgColor.rgb[-6:] for c in petits}, {"F5A66B", "D9466F"})
        self.assertTrue(all(c.protection.locked for c in petits))
        self.assertGreater(petits[0].row, falcon.row)
        for ws in self.wb.worksheets:       # jamais de données brutes sous les yeux
            if ws.sheet_state == "visible":
                self.assertFalse(any("personnel_microtubes" in str(c.value) or '"nom"' in str(c.value) for l in ws.iter_rows() for c in l))

    def test_tube_sorti_ou_contamine_se_reconnait(self):
        self.agir("modifier_tubes", modifications=[dict(tube=self.tube("Souris 12").id, statut="sorti")])
        self.agir("modifier_tube", tube=self.tube("Souris 13").id, tags="contaminé")
        self.ws = load_workbook(self.chemin)["Tubes étage 1"]
        self.assertEqual(self.case("Souris 12").fill.fill_type, "lightUp")
        self.assertEqual(self.case("Souris 13").border.left.style, "thick")
        self.assertIn("contaminé", self.case("Souris 13").value)
        self.assertFalse(api.etat(self.d)["changements"])       # rien de tout cela n'est pris pour une saisie

    def test_liens_vers_toute_la_boite(self):
        liens = [c.hyperlink.location for l in self.ws.iter_rows() for c in l if c.hyperlink]
        zones = [re.fullmatch(r"'Tubes étage 1'!A(\d+):A(\d+)", x) for x in liens]
        self.assertEqual([self.ws.cell(int(z[1]), 1).value for z in zones if z], ["Sérums", "Aliquotes", "Falcon en vrac"])


class Liste(Base):
    def setUp(self):
        super().setUp()
        excel.redessiner(self.d)

    def ecrire(self, nom, cle, texte):
        wb = load_workbook(self.chemin)
        ligne = next(l for l in self.lignes(wb) if l["Tube (ID)"] == self.tube(nom).id)
        refs = json.loads(ligne["Cellules de la liste"])
        wb["Liste des tubes"][refs.get(cle) or ligne["Cellule"]] = texte
        wb.save(self.chemin)

    def test_un_tube_par_ligne_petits_tubes_compris(self):
        ws = load_workbook(self.chemin)["Liste des tubes"]
        noms = [ws.cell(r, 2).value for r in range(5, ws.max_row + 1)]
        self.assertEqual(noms[:3], ["Souris 12", "Souris 13", "ALQ-01"])
        self.assertEqual((noms[3], len(noms)), ("↳ ALQ-01.01", 2 + 1 + 12 + 1))
        self.assertTrue(ws.auto_filter.ref and not ws.protection.autoFilter)
        for r in range(5, ws.max_row + 1):      # la position mène à la case du tube
            onglet, _, cellule = ws.cell(r, 4).hyperlink.location.rpartition("!")
            vise = str(load_workbook(self.chemin)[onglet.strip("'")][cellule].value) if r in (5, 8, ws.max_row) else ""
            self.assertTrue(not vise or vise.startswith(ws.cell(r, 2).value.replace("↳ ", "")))

    def test_nom_tags_et_variables_se_corrigent(self):
        self.ecrire("Souris 12", "champ:concentration", "18")
        self.ecrire("Souris 13", "nom", "Souris 14")
        self.assertEqual({t.nom for t in self.inv().tubes}, {"Souris 12", "Souris 14", "ALQ-01", "PBS stérile"})
        self.agir("synchroniser")
        self.ecrire("PBS stérile", "nom", "PBS filtré")     # rangement libre : sans position, mais corrigeable
        self.agir("synchroniser")
        self.assertEqual(self.tube("PBS filtré").ligne, None)
        self.assertEqual(self.tube("Souris 12").champs["concentration"], "18")

    def test_nom_efface_demande_confirmation(self):
        ident = self.tube("PBS stérile").id
        self.ecrire("PBS stérile", "nom", None)
        self.assertEqual([c["type"] for c in api.etat(self.d)["conflits"]], ["CASE_TUBE_VIDEE"])
        self.agir("synchroniser", {ident: "restaurer"})
        self.assertEqual(self.tube("PBS stérile").statut, "present")

    def test_petits_tubes_dans_la_recherche_excel(self):
        page = load_workbook(self.d / "Cryothèque.xlsx")["Tous les tubes"]
        self.assertEqual(page["A5"].value, "Souris 12")
        ligne = next(r for r in range(5, page.max_row + 1) if page.cell(r, 1).value == "ALQ-01.07")
        self.assertEqual(page.cell(ligne, 2).value, "ALQ-01, dans Aliquotes")
        onglet, _, cellule = page.cell(ligne, 1).hyperlink.location.rpartition("!")
        self.assertEqual(load_workbook(self.chemin)[onglet.strip("'")][cellule].value, "ALQ-01.07")


class PlusieursTubes(Base):
    def test_deplaces_aux_premieres_places_libres(self):
        inv = self.inv()
        depart = next(t for t in inv.tubes if t.nom == "Souris 12").boite
        ids = [t.id for t in inv.tubes if t.boite == depart][:3]
        vers = next(b for b in inv.boites if b.id != depart and b.gabarit == next(x for x in inv.boites if x.id == depart).gabarit)
        self.assertEqual(self.agir("deplacer_tubes", tubes=ids, boite=vers.id)["resultat"], ids)
        places = {t.id: (t.boite, t.ligne, t.colonne) for t in self.inv().tubes}
        self.assertEqual({places[i][0] for i in ids}, {vers.id})
        self.assertEqual(len({p for p in places.values() if p[0] == vers.id}), sum(p[0] == vers.id for p in places.values()))
        self.assertFalse(self.agir("deplacer_tubes", tubes=ids, boite=vers.id).get("ecrits"))    # déjà là : rien ne bouge
        self.assertEqual({t.id: (t.boite, t.ligne, t.colonne) for t in self.inv().tubes}, places)
        for tubes in ("TU1", []):
            with self.assertRaises(Erreur):
                self.agir("deplacer_tubes", tubes=tubes, boite=vers.id)


class Microtubes(Base):
    def test_liste_abimee_sans_consequence(self):
        t = self.tube("ALQ-01")
        self.assertEqual(len(microtubes(t)), 12)
        for brut in ("{", "3", '{"a": 1}', '[1, null, "x"]', None):
            t.champs["personnel_microtubes"] = brut
            self.assertEqual(microtubes(t), [])

    def test_prendre_remettre_corriger_ajouter_retirer(self):
        def etats():
            return {m.nom: m.statut for m in microtubes(self.tube("ALQ-01"))}
        falcon = self.tube("ALQ-01").id
        r = self.agir("modifier_microtubes", tube=falcon, modifications=[
            dict(microtube="ALQ-01.02", statut="sorti"), dict(microtube="m3", nom="ALQ-01.03 bis", bouchon="vert", champs={"concentration": "5"})])
        self.assertEqual({(e["champ"], e["avant"], e["apres"]) for e in r["effets"]} & {
            ("statut · ALQ-01.02", "present", "sorti"), ("nom", "ALQ-01.03", "ALQ-01.03 bis")},
            {("statut · ALQ-01.02", "present", "sorti"), ("nom", "ALQ-01.03", "ALQ-01.03 bis")})
        self.assertNotIn("personnel_microtubes", json.dumps(r["effets"], ensure_ascii=False))
        self.assertEqual((etats()["ALQ-01.02"], etats()["ALQ-01.03 bis"], len(etats())), ("sorti", "present", 12))
        self.assertEqual(self.tube("ALQ-01").statut, "present")
        ws = load_workbook(self.chemin)["Tubes étage 1"]
        pris = next(c for l in ws.iter_rows() for c in l if str(c.value or "").startswith("ALQ-01.02"))
        self.assertEqual(pris.fill.fill_type, "lightUp")        # hachuré dans Excel aussi
        self.agir("modifier_microtubes", tube=falcon, modifications=[dict(microtube="alq-01.02", statut="present"),
                                                                    dict(microtube="m4", retirer=True)], noms="Neuf\nDix", bouchon="bleu")
        self.assertEqual((etats()["ALQ-01.02"], len(etats()), "ALQ-01.04" in etats()), ("present", 13, False))
        self.assertEqual([m.bouchon for m in microtubes(self.tube("ALQ-01"))][-2:], ["bleu", "bleu"])

    def test_detail_technique_replie_dans_les_tableaux(self):
        self.agir("modifier_microtubes", tube=self.tube("ALQ-01").id, modifications=[dict(microtube="ALQ-01.02", statut="sorti")])
        colonnes = 0
        for chemin in self.d.rglob("*.xlsx"):
            if "historique" in chemin.parts:
                continue
            for ws in load_workbook(chemin).worksheets:
                for c in ws[1]:
                    if str(c.value) == "personnel_microtubes" and ws.sheet_state == "visible":
                        colonnes += 1
                        self.assertTrue(ws.column_dimensions[c.column_letter].hidden, (chemin.name, ws.title))
        self.assertTrue(colonnes)

    def test_demandes_refusees(self):
        falcon, cryotube = self.tube("ALQ-01").id, self.tube("Souris 12").id
        for p in (dict(tube=falcon, modifications=[dict(microtube="inconnu", statut="sorti")]),
                  dict(tube=falcon, modifications=[dict(microtube="m1", statut="perdu")]),
                  dict(tube=falcon, modifications=[dict(microtube="m1", nom=" ")]),
                  dict(tube=falcon, modifications="m1"), dict(tube=falcon, ajouts=[dict(bouchon="vert")]),
                  dict(tube=cryotube, noms="Essai")):
            with self.assertRaises(Erreur):
                self.agir("modifier_microtubes", **p)

    def test_recherche_du_petit_tube(self):
        trouves = recherche.chercher(self.inv(), "ALQ-01.07")[1]
        self.assertEqual([(t["nom"], [m["nom"] for m in t["microtubes"]]) for t in trouves], [("ALQ-01", ["ALQ-01.07"])])
        self.assertEqual(recherche.chercher(self.inv(), "bouchon")[1], [])      # jamais dans la donnée brute
        self.assertNotIn("microtubes", recherche.chercher(self.inv(), "ALQ-01")[1][0])

    def test_exports_en_clair(self):
        entetes, lignes = export.lignes(self.inv(), self.inv().tubes)
        colonne = entetes.index("Microtubes")
        self.assertTrue(any(l[colonne].startswith("ALQ-01.01 · ALQ-01.02") for l in lignes))
