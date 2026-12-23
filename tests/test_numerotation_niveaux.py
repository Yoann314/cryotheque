"""Y23 : niveaux bas-haut, conversion des inventaires et sauvegarde préalable."""

import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_to_tuple

from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire
from modeles.generateur.modele import etiquette
from programme import application, lecture, metier, pdf, stockage
from programme.erreurs import Erreur
from programme.excel import mettre_a_niveau_numerotation
from programme.lecture import entetes, feuille, texte
from programme.numerotation import convertir_ancienne_numerotation
from tests import aides


def ancien_inventaire(dossier, langue="fr"):
    inv, details = demos.inventaire_vide(langue)
    f = demos.Fabrique(inv)
    vertical = f.appareil_vertical("VERTICAL", "-80 °C", [dict(capacite=1) for _ in range(3)], gabarit="GR04")
    bas_ancien = f.boite(vertical, (1, 1, 1, 1), "Ancien haut", ident="BX-HAUT")
    haut_ancien = f.boite(vertical, (3, 1, 4, 2), "Ancien bas", ident="BX-BAS")
    tube = f.tube(bas_ancien, 1, 1, "TUBE-1", "ADN", ident="TU-1")

    cuve = f.appareil_vertical("AZOTE", "-196 °C", [dict(capacite=1, racks={1: "GR04"})], gabarit="GR04")
    cuve.type = "azote"
    canne = inv.rack_a(cuve.id, 1, 1)
    haut_canne = f.boite(cuve, (1, 1, 1, 1), "Haut de canne", ident="BX-CANNE-HAUT")
    bas_canne = f.boite(cuve, (1, 1, 4, 2), "Bas de canne", ident="BX-CANNE-BAS")
    ecrire_inventaire(inv, dossier, **details)

    # Marque ce jeu synthétique comme un classeur antérieur à Y23.
    chemin = Path(dossier) / "Configuration.xlsx"
    wb = load_workbook(chemin)
    ws = feuille(wb, "inventaire")
    pos = entetes(ws, schema.COLS_INVENTAIRE)
    for row in range(2, ws.max_row + 1):
        if texte(ws.cell(row, pos["cle"]).value) == "convention_niveaux":
            ws.delete_rows(row, 1)
            break
    wb.save(chemin)
    return inv, vertical, cuve, canne, bas_ancien, haut_ancien, tube, haut_canne, bas_canne


class NumerotationNiveaux(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp(prefix="cryo-y23-"))
        self.inv, self.vertical, self.cuve, self.canne, self.boite_haut, self.boite_bas, self.tube, \
            self.canne_haut, self.canne_bas = ancien_inventaire(self.dossier)
        self.chemins = lecture.chemins(self.dossier)

    def test_un_trou_de_numerotation_ne_masque_pas_un_tiroir(self):
        from programme import api
        inv = self.inv
        inv.tiroirs.remove(inv.tiroir(self.canne.id, 2))
        rendu = api.rendu_appareil(inv, self.cuve)
        self.assertIn("AZOTE-1-1-4-2", [p["adresse"] for b in rendu["blocs"] for l in b["lignes"]
                                       for g in l["groupes"] for p in g if p])

    def test_inversion_conserve_les_numeros_manquants(self):
        self.inv.etages = [e for e in self.inv.etages
                           if not (e.appareil == self.vertical.id and e.numero == 2)]
        convertir_ancienne_numerotation(self.inv)
        etages = sorted(e.numero for e in self.inv.etages if e.appareil == self.vertical.id)
        self.assertEqual(etages, [1, 3])
        self.assertEqual(self.inv.boite("BX-HAUT").etage, 3)
        self.assertEqual(self.inv.boite("BX-BAS").etage, 1)

    def test_migration_remappe_les_adresses_et_sauvegarde_les_trois_classeurs(self):
        avant = {role: chemin.read_bytes() for role, chemin in self.chemins.items()}
        self.assertTrue(mettre_a_niveau_numerotation(self.dossier))

        inv = application.consulter(self.dossier)[1].apres
        self.assertEqual(inv.adresse_boite(inv.boite("BX-HAUT")), "VERTICAL-3-1-4-1")
        self.assertEqual(inv.adresse_boite(inv.boite("BX-BAS")), "VERTICAL-1-1-1-2")
        self.assertEqual(inv.adresse_tube(inv.tubes[0]), "VERTICAL-3-1-4-1:A1")
        self.assertEqual(inv.adresse_boite(inv.boite("BX-CANNE-HAUT")), "AZOTE-1-1-4-1")
        self.assertEqual(inv.adresse_boite(inv.boite("BX-CANNE-BAS")), "AZOTE-1-1-1-2")
        self.assertEqual(inv.rack_a(self.cuve.id, 1, 1).id, self.canne.id)

        params = {texte(l.get("cle")): texte(l.get("valeur")) for l in lecture.lire(self.dossier).parametres}
        self.assertEqual(params["convention_niveaux"], "bas_haut_v1")
        evenements = stockage.lire_journal(self.dossier)
        self.assertTrue(any(e.get("champ") == "structure : numero" for e in evenements))
        self.assertTrue(any(e.get("champ") == "adresse" for e in evenements))

        sauvegardes = [p for p in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if p.is_dir() and not p.name.startswith(".")]
        self.assertEqual(len(sauvegardes), 1)
        for role, chemin in self.chemins.items():
            self.assertEqual((sauvegardes[0] / chemin.relative_to(self.dossier)).read_bytes(), avant[role])
        self.assertFalse(mettre_a_niveau_numerotation(self.dossier))
        self.assertEqual(len([p for p in (self.dossier / "historique" / "sauvegardes").iterdir()
                             if p.is_dir() and not p.name.startswith(".")]), 1)

    def test_restaurer_avant_migration_conserve_le_sens_physique(self):
        from programme import api, historique
        mettre_a_niveau_numerotation(self.dossier)
        ident = historique.lister(self.dossier)[0]["id"]
        empreinte = historique.empreinte(self.dossier, ident)
        for parametres in (dict(type_objet="boite", objet="BX-HAUT"), dict(tout=True)):
            api.agir(self.dossier, dict(action="restaurer_historique", appliquer=True,
                     parametres=dict(sauvegarde=ident, **parametres)), "test")
            inv = application.consulter(self.dossier)[1].apres
            self.assertEqual(metier.adresse(inv, inv.boite("BX-HAUT")), "VERTICAL-3-1-4-1")
            self.assertEqual(historique.empreinte(self.dossier, ident), empreinte)

    def test_archive_ancienne_conserve_ses_boites_et_identite_cible(self):
        from programme import export, importation, initialisation
        cible = self.dossier / "nouveau"
        initialisation.creer(cible)
        identite = lecture.lire(cible).inv.id
        nom, contenu, _ = export.archive(lecture.lire(self.dossier))
        demande = dict(mode="remplacer", nom=nom, contenu=contenu)
        application.executer(cible, lambda c: importation.appliquer(c, demande), appliquer=True)
        lot, r = application.consulter(cible)
        self.assertEqual(lot.inv.id, identite)
        self.assertEqual(len(r.apres.boites), 4)
        self.assertEqual(metier.adresse(r.apres, r.apres.boite("BX-HAUT")), "VERTICAL-3-1-4-1")
        self.assertFalse(r.conflits)

    def test_migration_adresses_en_attente_et_corbeille(self):
        import json
        chemin = self.chemins["details"]
        wb = load_workbook(chemin)
        ws = feuille(wb, "mouvements")
        pos = entetes(ws, schema.COLS_MOUVEMENTS)
        ws["AZ2"] = "Annotation hors tableau"
        ws.cell(2, pos["action"], "sortir")
        ws.cell(2, pos["objet"], "VERTICAL-1-1-1-1:A1")
        ws = feuille(wb, "corbeille")
        pos = entetes(ws, schema.COLS_CORBEILLE)
        donnees = metier.photo_boite(self.inv, self.boite_haut)
        donnees.update(id="BX-RET", place=3, adresse="VERTICAL-1-1-1-3")
        ws.cell(2, pos["objet"], "BX-RET")
        ws.cell(2, pos["type_objet"], "boîte")
        ws.cell(2, pos["origine"], donnees["adresse"])
        ws.cell(2, pos["donnees"], json.dumps(dict(boite=donnees, origine=donnees["adresse"])))
        wb.save(chemin)
        mettre_a_niveau_numerotation(self.dossier)
        lot = lecture.lire(self.dossier)
        self.assertEqual(feuille(lot.classeur("details"), "mouvements")["AZ2"].value, "Annotation hors tableau")
        self.assertEqual(lot.mouvements[0]["objet"], "VERTICAL-3-1-4-1:A1")
        self.assertEqual(lot.corbeille[0]["origine"], "VERTICAL-3-1-4-3")
        ancienne = json.loads(lot.corbeille[0]["donnees"])
        self.assertEqual(ancienne["origine"], "VERTICAL-3-1-4-3")
        self.assertEqual(ancienne["boite"]["tiroir"], 4)

    def test_refuse_un_classeur_ouvert_sans_ecriture_ni_sauvegarde(self):
        avant = {role: chemin.read_bytes() for role, chemin in self.chemins.items()}
        ouvert = aides.plans(self.dossier)
        marque = ouvert.with_name(f"~${ouvert.name}")
        marque.write_text("test", encoding="utf-8")
        with self.assertRaises(Erreur) as erreur:
            mettre_a_niveau_numerotation(self.dossier)
        self.assertEqual(erreur.exception.code, "EXCEL_OUVERT")
        self.assertEqual(avant, {role: chemin.read_bytes() for role, chemin in self.chemins.items()})
        sauvegardes = [p for p in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if p.is_dir() and not p.name.startswith(".")]
        self.assertEqual(sauvegardes, [])

    def test_refuse_une_convention_inconnue_sans_ecriture(self):
        chemin = self.chemins["configuration"]
        wb = load_workbook(chemin)
        ws = feuille(wb, "inventaire")
        pos = entetes(ws, schema.COLS_INVENTAIRE)
        present = False
        for row in range(2, ws.max_row + 1):
            if texte(ws.cell(row, pos["cle"]).value) == "convention_niveaux":
                ws.cell(row, pos["valeur"]).value = "future_version"
                present = True
                break
        if not present:
            row = ws.max_row + 1
            ws.cell(row, pos["cle"]).value = "convention_niveaux"
            ws.cell(row, pos["valeur"]).value = "future_version"
        wb.save(chemin)
        avant = {role: path.read_bytes() for role, path in self.chemins.items()}
        with self.assertRaises(Erreur) as erreur:
            mettre_a_niveau_numerotation(self.dossier)
        self.assertEqual(erreur.exception.code, "FICHIERS_INVALIDES")
        self.assertEqual(avant, {role: path.read_bytes() for role, path in self.chemins.items()})
        sauvegardes = [p for p in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if p.is_dir() and not p.name.startswith(".")]
        self.assertEqual(sauvegardes, [])

    def test_premiere_ecriture_migre_avant_la_modification_demandee(self):
        resultat = application.executer(
            self.dossier,
            lambda ctx: metier.modifier(ctx.inv, "BX-HAUT", contenu="Modifié après migration"),
            appliquer=True, auteur="test")
        self.assertTrue(resultat["applique"])
        inv = application.consulter(self.dossier)[1].apres
        boite = inv.boite("BX-HAUT")
        self.assertEqual(inv.adresse_boite(boite), "VERTICAL-3-1-4-1")
        self.assertEqual(boite.contenu, "Modifié après migration")
        sauvegardes = [p for p in (self.dossier / "historique" / "sauvegardes").iterdir()
                       if p.is_dir() and not p.name.startswith(".")]
        self.assertEqual(len(sauvegardes), 2)

    def test_pdf_et_excel_affichent_le_bas_au_dessus_dans_les_cannes(self):
        mettre_a_niveau_numerotation(self.dossier)
        inv = application.consulter(self.dossier)[1].apres
        flux = pdf.consultation(inv)
        import re
        import zlib
        texte_pdf = b"\n".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", flux, re.S))
        niveau_haut = pdf._chaine(f"{etiquette('tiroir', 'fr', 'azote')} 4")[1:-1]
        niveau_bas = pdf._chaine(f"{etiquette('tiroir', 'fr', 'azote')} 1")[1:-1]
        position_haute, position_basse = texte_pdf.find(niveau_haut), texte_pdf.find(niveau_bas)
        self.assertGreaterEqual(position_haute, 0)
        self.assertGreaterEqual(position_basse, 0)
        self.assertLess(position_haute, position_basse)

        wb = load_workbook(aides.plans(self.dossier, "AZOTE"), data_only=True)
        cases = list(wb["_Cases"].iter_rows(min_row=2, values_only=True))
        haut = next(l for l in cases if l[9] == "BX-CANNE-HAUT")
        bas = next(l for l in cases if l[9] == "BX-CANNE-BAS")
        self.assertEqual(haut[6], 4)
        self.assertEqual(bas[6], 1)
        plan = wb["Plan"]
        self.assertLess(coordinate_to_tuple(haut[1])[0], coordinate_to_tuple(bas[1])[0])

    def test_conversion_bilingue(self):
        for langue in ("fr", "en"):
            with self.subTest(langue=langue):
                dossier = self.dossier / langue
                dossier.mkdir()
                inv, *_ = ancien_inventaire(dossier, langue)
                self.assertTrue(mettre_a_niveau_numerotation(dossier))
                lot = lecture.lire(dossier)
                self.assertEqual(lot.inv.langue, langue)
                self.assertIn("bas_haut_v1", {texte(l.get("valeur")) for l in lot.parametres})

    def test_un_nouvel_inventaire_est_marque_et_ne_subit_pas_la_migration(self):
        dossier = self.dossier / "neuf"
        inv, details = demos.inventaire_vide("fr")
        ecrire_inventaire(inv, dossier, **details)
        lot = lecture.lire(dossier)
        self.assertIn("bas_haut_v1", {texte(l.get("valeur")) for l in lot.parametres})
        self.assertFalse(mettre_a_niveau_numerotation(dossier))

    def test_pdf_bilingue_etiquette_les_niveaux_de_canne(self):
        import re
        import zlib
        for langue in ("fr", "en"):
            with self.subTest(langue=langue):
                dossier = self.dossier / f"pdf-{langue}"
                dossier.mkdir()
                ancien_inventaire(dossier, langue)
                mettre_a_niveau_numerotation(dossier)
                inv = application.consulter(dossier)[1].apres
                octets = pdf.consultation(inv)
                texte_pdf = b"\n".join(zlib.decompress(m) for m in re.findall(
                    rb"stream\n(.*?)\nendstream", octets, re.S))
                niveau = etiquette("tiroir", langue, "azote")
                haut, bas = (pdf._chaine(f"{niveau} {n}")[1:-1] for n in (4, 1))
                position_haute, position_basse = texte_pdf.find(haut), texte_pdf.find(bas)
                self.assertGreaterEqual(position_haute, 0)
                self.assertGreaterEqual(position_basse, 0)
                self.assertLess(position_haute, position_basse)


if __name__ == "__main__":
    unittest.main()
