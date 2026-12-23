"""P11 : copie indépendante, restauration du même inventaire et IDs d'étiquettes."""

import tempfile
import unittest
from pathlib import Path

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from openpyxl import load_workbook

from programme import api, application, historique, initialisation, lecture, metier, stockage
from programme.cli import main
from programme.erreurs import Erreur
from tests import aides


class CopieIndependante(unittest.TestCase):
    def setUp(self):
        self.racine = Path(tempfile.mkdtemp(prefix="cryo-copie-independante-"))
        self.source = self.racine / "alpha"
        self.copie = self.racine / "beta"
        inv, details = demos.exemple_fifi()
        ecrire_inventaire(inv, self.source, **details)

    def deplacer_bx17(self):
        application.executer(
            self.source,
            lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None,
            appliquer=True,
            auteur="test",
        )

    def test_copie_garde_les_objets_et_l_historique_avec_une_nouvelle_identite(self):
        self.deplacer_bx17()
        source = lecture.lire(self.source)
        inventaire_source = application.consulter(self.source)[1].apres
        identite_source = source.inv.id
        identifiants_boites = {b.id for b in inventaire_source.boites}
        identifiants_tubes = {t.id for t in inventaire_source.tubes}
        (self.source / "historique" / "operations-client").mkdir()
        (self.source / "historique" / "operations-client" / "ancien.json").write_text("{}", encoding="utf-8")
        octets_source = {chemin.relative_to(self.source).as_posix(): chemin.read_bytes()
                         for chemin in self.source.rglob("*") if chemin.is_file()}

        initialisation.dupliquer(self.source, self.copie, nom="Bêta")

        copie = lecture.lire(self.copie)
        self.assertNotEqual(copie.inv.id, identite_source)
        self.assertEqual(copie.inv.nom, "Bêta")
        self.assertEqual(next(p["valeur"] for p in copie.parametres if p["cle"] == "nom"), "Bêta")
        copie_courante = application.consulter(self.copie)[1].apres
        self.assertEqual({b.id for b in copie_courante.boites}, identifiants_boites)
        self.assertEqual({t.id for t in copie_courante.tubes}, identifiants_tubes)
        self.assertFalse((self.copie / "historique" / "operations-client").exists())
        self.assertEqual(copie.reference["inventaire_id"], copie.inv.id)
        self.assertEqual(copie.reference["revision"], copie.revision)

        for role, chemin in copie.chemins.items():
            wb = load_workbook(chemin, data_only=True)
            metadata = {r[0]: r[1] for r in wb["_Cryotheque"].iter_rows(
                min_row=2, max_col=2, values_only=True)}
            self.assertEqual(metadata["inventaire_id"], copie.inv.id)
            self.assertEqual(metadata["inventaire_nom"], "Bêta")
            self.assertEqual(metadata["revision"], copie.revision)
            self.assertEqual(metadata["classeur"], role.partition(":")[0])
        self.assertTrue(any(l["champ"] == "copie indépendante" for l in stockage.lire_journal(self.copie)))
        self.assertEqual(lecture.lire(self.source).inv.id, identite_source)
        self.assertEqual({chemin.relative_to(self.source).as_posix(): chemin.read_bytes()
                          for chemin in self.source.rglob("*") if chemin.is_file()}, octets_source)

    def test_restaurer_la_copie_garde_son_identite_et_les_ids_des_codes(self):
        self.deplacer_bx17()
        sauvegarde = historique.lister(self.source)[0]["id"]
        initialisation.dupliquer(self.source, self.copie)
        identite_copie = lecture.lire(self.copie).inv.id

        self.assertEqual(historique.lire(self.copie, sauvegarde).inv.id, identite_copie)
        api.agir(self.copie, {
            "action": "restaurer_historique",
            "parametres": {"sauvegarde": sauvegarde, "tout": True},
            "appliquer": True,
        }, auteur="test")

        restauree_lot = lecture.lire(self.copie)
        restauree = application.consulter(self.copie)[1].apres
        self.assertEqual(restauree_lot.inv.id, identite_copie)
        source_courante = application.consulter(self.source)[1].apres
        self.assertEqual({b.id for b in restauree.boites}, {b.id for b in source_courante.boites})
        self.assertEqual({t.id for t in restauree.tubes}, {t.id for t in source_courante.tubes})
        bx17 = next(b for b in restauree.boites if b.id == "BX17")
        self.assertEqual(metier.adresse(restauree, bx17), "FIFI-2-3-1-4")

    def test_refuse_un_dossier_cible_existant_sans_le_modifier(self):
        self.copie.mkdir()
        marqueur = self.copie / "garder.txt"
        marqueur.write_text("présent", encoding="utf-8")

        with self.assertRaises(Erreur):
            initialisation.dupliquer(self.source, self.copie)

        self.assertEqual(marqueur.read_text(encoding="utf-8"), "présent")

    def test_commande_cli_dupliquer(self):
        self.assertEqual(main(["dupliquer", "--dossier", str(self.source), "--vers", str(self.copie)]), 0)
        self.assertNotEqual(lecture.lire(self.copie).inv.id, lecture.lire(self.source).inv.id)

    def test_copie_les_pieces_placees_dans_le_dossier_parent(self):
        for nom in ("Cryothèque.xlsx", "Sans pièce"):
            (self.source / nom).rename(self.racine / nom)

        initialisation.dupliquer(self.source, self.copie)

        self.assertTrue((self.copie / "Cryothèque.xlsx").is_file())
        self.assertTrue((self.copie / "Sans pièce" / "FIFI.xlsx").is_file())
        self.assertEqual(len(application.consulter(self.copie)[1].apres.boites), 8)

    def test_commande_cli_restaure_l_historique_du_dossier_selectionne(self):
        self.deplacer_bx17()
        sauvegarde = historique.lister(self.source)[0]["id"]
        initialisation.dupliquer(self.source, self.copie)
        identite = lecture.lire(self.copie).inv.id

        self.assertEqual(main(["restaurer-historique", sauvegarde, "--tout", "--dossier",
                               str(self.copie), "--appliquer"]), 0)

        lot = lecture.lire(self.copie)
        self.assertEqual(lot.inv.id, identite)
        restauree = application.consulter(self.copie)[1].apres
        bx17 = next(b for b in restauree.boites if b.id == "BX17")
        self.assertEqual(metier.adresse(restauree, bx17), "FIFI-2-3-1-4")

    def test_refuse_une_saisie_excel_non_synchronisee(self):
        chemin = aides.plans(self.source)
        wb = load_workbook(chemin)
        ws = wb["Boîtes"]
        entetes = [cell.value for cell in ws[1]]
        colonne_id = entetes.index("ID") + 1
        colonne_contenu = entetes.index("Contenu") + 1
        ligne = next(row for row in range(2, ws.max_row + 1)
                     if ws.cell(row, colonne_id).value == "BX17")
        ws.cell(ligne, colonne_contenu, "Saisie en attente")
        wb.save(chemin)

        with self.assertRaises(Erreur) as erreur:
            initialisation.dupliquer(self.source, self.copie)

        self.assertIn(erreur.exception.code, ("CONFLIT", "SOURCE_MODIFIEE"))
        self.assertFalse(self.copie.exists())


if __name__ == "__main__":
    unittest.main()
