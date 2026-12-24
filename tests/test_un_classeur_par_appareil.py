"""Un dossier par pièce, un Excel par appareil : disposition, protection, fichiers déplacés, perdus ou abîmés."""

import re
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import demos
from modeles.generateur.ecriture import construire_classeur_appareil, ecrire_inventaire, encre_sur
from programme import api, application, fichiers, lecture, metier, recherche, vue_spatiale
from programme.erreurs import Erreur
from tests import aides


def inventaire():
    """Deux pièces, un appareil sans pièce, des noms difficiles et des homonymes."""
    inv, _ = demos.inventaire_vide()
    f = demos.Fabrique(inv)
    for nom, piece in (("FIFI", "B414 (couloir)"), ("F/01", "Salle : 2"), ("f:01", "salle : 2"), ("RIRI", "")):
        a = f.appareil_vertical(nom, "-80 °C", [dict(capacite=2, racks={1: "GR01"})])
        a.piece = piece
        f.boite(a, (1, 1, 1, 1), f"Boîte de {nom}", detaillee=nom == "FIFI")
    f.tube(inv.boites[0], 1, 1, "Sérum souris 12", "Sérum")
    return inv


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.racine = Path(self.tmp.name) / "Cryothèque"
        self.d = self.racine / "Cryothèque (logiciel)"
        ecrire_inventaire(inventaire(), self.racine)
        self.d.mkdir()
        for nom in ("Détails.xlsx", "Configuration.xlsx", "historique"):
            shutil.move(self.racine / nom, self.d / nom)

    def appliquer(self, geste, **options):
        return application.executer(self.d, geste, appliquer=True, auteur="Test", **options)

    def renommer(self, texte, ident="FIFI"):
        inv = application.consulter(self.d)[1].apres
        app = metier.trouver_appareil(inv, ident)
        boite = next(b for b in inv.boites if b.appareil == app.id)
        return self.appliquer(lambda c: metier.modifier(c.inv, boite.id, texte).id)

    def visibles(self):
        return sorted(p.relative_to(self.racine).as_posix() for p in self.racine.rglob("*.xlsx") if self.d not in p.parents)

    def noms(self):
        return {b.contenu for b in application.consulter(self.d)[1].apres.boites}


class Disposition(Base):
    def test_un_dossier_par_piece_un_fichier_par_appareil(self):
        attendu = ["B414 (couloir)/FIFI.xlsx", "Cryothèque.xlsx", "Salle - 2/F-01.xlsx", "Salle - 2/f-01 (2).xlsx",
                   "Sans pièce/RIRI.xlsx"]
        self.assertEqual(self.visibles(), attendu)
        lot = lecture.lire(self.d)
        self.assertEqual((lot.ecarts, lot.ancien, lot.racine), ({}, False, self.racine))
        self.renommer("Après")
        self.assertEqual(self.visibles(), attendu)
        self.assertEqual(lecture.dossier_inventaire(self.racine), self.d)

    def test_seul_l_appareil_change_est_reecrit(self):
        self.renommer("Premier passage")
        avant = aides.octets(self.racine)
        self.renommer("Second")
        apres = aides.octets(self.racine)
        self.assertEqual({n for n in apres if apres[n] != avant[n]},
                         {"B414 (couloir)/FIFI.xlsx", "Cryothèque.xlsx", "Cryothèque (logiciel)/Détails.xlsx"})

    def test_changer_de_piece_ou_de_nom_deplace_le_fichier(self):
        api.agir(self.d, dict(action="modifier_appareil", appliquer=True, parametres=dict(appareil="FIFI", piece="B500")), "T")
        api.agir(self.d, dict(action="modifier_appareil", appliquer=True, parametres=dict(appareil="RIRI", nom="LOULOU")), "T")
        self.assertIn("B500/FIFI.xlsx", self.visibles())
        self.assertIn("Sans pièce/LOULOU.xlsx", self.visibles())
        self.assertFalse((self.racine / "B414 (couloir)").exists())     # la pièce vidée s'en va
        self.assertNotIn("Sans pièce/RIRI.xlsx", self.visibles())
        self.assertEqual(lecture.lire(self.d).ecarts, {})

    def test_un_dossier_de_piece_ou_l_equipe_range_autre_chose_reste(self):
        (self.racine / "B414 (couloir)" / "notes.txt").write_text("à garder")
        api.agir(self.d, dict(action="modifier_appareil", appliquer=True, parametres=dict(appareil="FIFI", piece="B500")), "T")
        self.assertEqual((self.racine / "B414 (couloir)" / "notes.txt").read_text(), "à garder")

    def test_un_fichier_etranger_n_est_jamais_remplace(self):
        (self.racine / "B500").mkdir()
        (self.racine / "B500" / "FIFI.xlsx").write_bytes(b"le mien")
        api.agir(self.d, dict(action="modifier_appareil", appliquer=True, parametres=dict(appareil="FIFI", piece="B500")), "T")
        self.assertEqual((self.racine / "B500" / "FIFI.xlsx").read_bytes(), b"le mien")
        self.assertIn("B500/FIFI (2).xlsx", self.visibles())
        self.assertEqual(lecture.lire(self.d).ecarts, {})

    def test_noms_de_fichiers(self):
        self.assertEqual(fichiers.nettoyer("CON", "x"), "_CON")
        self.assertEqual(fichiers.nettoyer(" ..  ", "x"), "x")
        self.assertEqual(fichiers.nettoyer("~$FIFI", "x"), "FIFI")
        self.assertLessEqual(len(fichiers.nettoyer("é" * 200, "x")), fichiers.LONGUEUR)
        for bon in ("B414 (couloir)/FIFI.xlsx", "Sans pièce/A B.xlsx"):
            self.assertTrue(fichiers.nom_de_classeur_sur(bon), bon)
        for mauvais in ("../FIFI.xlsx", "a/b/c.xlsx", "historique/x.xlsx", "FIFI.xlsx", "a/..xlsx", "a/b.xlsm", "/a.xlsx"):
            self.assertFalse(fichiers.nom_de_classeur_sur(mauvais), mauvais)

    def test_exporter_les_classeurs(self):
        avant = aides.octets(self.racine)
        vers = Path(self.tmp.name) / "export"
        manifeste = vue_spatiale.exporter(self.d, vers)
        self.assertEqual(sorted(f["chemin"] for f in manifeste["fichiers"]),
                         [n for n in self.visibles() if "/" in n])
        self.assertTrue(all((vers / f["chemin"]).exists() for f in manifeste["fichiers"]))
        self.assertEqual(avant, aides.octets(self.racine))
        with self.assertRaises(FileExistsError):
            vue_spatiale.exporter(self.d, vers)


class Saisies(Base):
    def test_ce_qui_est_tape_dans_un_plan_est_lu(self):
        inv = application.consulter(self.d)[1].apres
        chemin, onglet, cellule = aides.case(self.d, metier.adresse_de(inv, inv.appareils[0].id, (1, 1, 1, 2)))
        wb = load_workbook(chemin)
        wb[onglet][cellule] = "Tapée dans Excel"
        wb.save(chemin)
        self.assertIn("Tapée dans Excel", self.noms())
        self.renommer("Autre")
        self.assertIn("Tapée dans Excel", self.noms())
        self.assertEqual(application.consulter(self.d)[1].conflits, [])

    def test_titres_d_etage_et_de_rack(self):
        chemin = aides.plans(self.d, "FIFI")
        wb = load_workbook(chemin)
        titres = [t for _, t in lecture.lire_tableau(wb["_Titres"], lecture.schema.COLS_TITRES)]
        for genre, texte in (("etage", "Étage 1 — Anticorps"), ("rack", "Rack de Florent")):
            t = next(t for t in titres if t["genre"] == genre)
            self.assertFalse(wb["Plan"][t["cellule"]].protection.locked)
            wb["Plan"][t["cellule"]] = texte
        wb.save(chemin)
        for _ in range(2):
            inv = application.consulter(self.d)[1].apres
            a = inv.appareils[0]
            self.assertEqual(inv.etage(a.id, 1).nom, "Anticorps")
            self.assertEqual(inv.rack_a(a.id, 1, 1).nom, "Rack de Florent")
            self.renommer("Autre")

    def test_seuls_les_classeurs_concernes_doivent_etre_fermes(self):
        self.renommer("Premier passage")
        chemin = aides.plans(self.d, "RIRI")
        marque = chemin.with_name("~$" + chemin.name)
        marque.write_text("x")
        self.renommer("FIFI bouge")
        with self.assertRaises(Erreur) as refus:
            self.renommer("RIRI bouge", "RIRI")
        self.assertEqual(refus.exception.code, "EXCEL_OUVERT")
        self.assertIn("RIRI", str(refus.exception))
        marque.unlink()
        self.renommer("RIRI bouge", "RIRI")
        self.assertLessEqual({"FIFI bouge", "RIRI bouge"}, self.noms())


class Protection(Base):
    def test_seules_les_cases_prevues_s_ecrivent(self):
        for nom in self.visibles() + ["Cryothèque (logiciel)/Détails.xlsx", "Cryothèque (logiciel)/Configuration.xlsx"]:
            wb = load_workbook(self.racine / nom)
            self.assertTrue(wb.security.lockStructure, nom)     # aucun onglet renommé, supprimé ni ajouté
            for ws in wb.worksheets:
                self.assertTrue(ws.protection.sheet, (nom, ws.title))
                self.assertTrue(ws.protection.insertRows and ws.protection.deleteRows and ws.protection.formatCells)

    def test_cases_ouvertes_d_un_appareil(self):
        wb = load_workbook(aides.plans(self.d, "FIFI"))
        self.assertEqual([ws.title for ws in wb.worksheets if ws.sheet_state == "visible"], ["Plan", "Tubes étage 1", "Liste des tubes", "Aide"])
        cases = [c for _, c in lecture.lire_tableau(wb["_Cases"], lecture.schema.COLS_CASES)]
        ouvertes = {c[k] for c in cases for k in ("cellule", "cellule_tags")}
        ouvertes |= {t["cellule"] for _, t in lecture.lire_tableau(wb["_Titres"], lecture.schema.COLS_TITRES)}
        fusions = {c.coordinate for z in wb["Plan"].merged_cells.ranges for l in wb["Plan"][str(z)] for c in l[1:] or ()
                   if z.start_cell.coordinate in ouvertes}
        fusions |= {c.coordinate for z in wb["Plan"].merged_cells.ranges if z.start_cell.coordinate in ouvertes
                    for l in wb["Plan"][str(z)] for c in l}
        libres = {c.coordinate for l in wb["Plan"].iter_rows() for c in l if not c.protection.locked}
        self.assertEqual((libres - fusions - ouvertes, ouvertes - libres), (set(), set()))
        self.assertTrue(all(c.protection.locked for l in wb["Aide"].iter_rows() for c in l))

    def test_se_reperer_dans_le_classeur_d_un_appareil(self):
        inv = inventaire()
        app = inv.appareils[0]
        boite = next(b for b in inv.boites if b.appareil == app.id)
        libre = replace(boite, id="BX999", place=2, gabarit="GB10", contenu="Falcon en vrac")
        inv.boites.append(libre)
        self.assertEqual([b["id"] for b in recherche.chercher(inv, "falcon")[0]], ["BX999"])
        self.assertEqual((inv.format_cherchable(boite), inv.format_cherchable(libre)), ("", "4 Falcon horizontaux"))
        inv.tubes.append(replace(inv.tubes[0], id="TU999", boite=libre.id, ligne=None, colonne=None, nom="PBS stérile"))
        wb, _cases, grilles = construire_classeur_appareil(inv, app.id)
        plan, tubes = wb.worksheets[0], wb.worksheets[1]
        textes = [str(c.value) for ligne in plan.iter_rows() for c in ligne if c.value]
        self.assertTrue(any(t.startswith("P1 · devant") for t in textes) and any(t.endswith("· au fond") for t in textes))
        self.assertTrue(any(re.fullmatch(r"Tiroir \d+", t) for t in textes))
        self.assertFalse(any("->" in t for t in textes))
        textes = [str(c.value) for ligne in tubes.iter_rows() for c in ligne if c.value]
        rang = textes.index("Boîte de FIFI")
        self.assertRegex(textes[rang + 1], r"^Étage 1 · Rack 1 · Tiroir 1 · Place 1 · FIFI-1-1-1-1 · 1 / \d+ tubes$")
        self.assertIn("PBS stérile", " ".join(textes))      # sans position : dans sa boîte, et corrigeable dans la liste
        self.assertEqual({g["onglet"] for g in grilles if g["boite"] == "BX999"}, {"Liste des tubes"})
        self.assertEqual((encre_sur("1E3A8A"), encre_sur("FDE68A")), ("FFFFFF", encre_sur("FFFFFF")))

    def test_page_d_entree_en_lecture_seule_sauf_la_recherche(self):
        wb = load_workbook(self.racine / "Cryothèque.xlsx")
        self.assertEqual([ws.title for ws in wb.worksheets if ws.sheet_state == "visible"],
                         ["Chercher", "Pièces", "Appareils", "Toutes les boîtes", "Tous les tubes"])
        ouvertes = [(ws.title, c.coordinate) for ws in wb.worksheets for l in ws.iter_rows() for c in l if not c.protection.locked]
        self.assertEqual(ouvertes, [("Chercher", c + "4") for c in "ABCD"])     # une seule case, fusionnée
        # Le nom exact passe devant : sa ligne (K6, K7) sert la première réponse et n'est pas recomptée dans les listes.
        chercher = wb["Chercher"]
        self.assertIn('MATCH($J$1&" *"', chercher["K6"].value)
        self.assertIn("$K$6", chercher["J8"].value)
        self.assertIn("$K$7", chercher["K8"].value)
        self.assertIn("$K$6", wb["Toutes les boîtes"]["M5"].value)
        self.assertIn("$K$7", wb["Tous les tubes"]["N5"].value)


class PageDEntree(Base):
    def test_chaque_lien_mene_au_bon_fichier_et_a_la_bonne_case(self):
        self.renommer("Boîte témoin")
        page = load_workbook(self.racine / "Cryothèque.xlsx")
        ws, ouverts = page["Toutes les boîtes"], {}
        lignes = [n for n in range(5, ws.max_row + 1) if ws.cell(n, 1).value]
        self.assertEqual({ws.cell(n, 1).value for n in lignes}, self.noms())
        for feuille, total in ((ws, len(lignes)), (page["Tous les tubes"], 1)):
            for n in range(5, 5 + total):
                lien = feuille.cell(n, 1).hyperlink
                chemin = self.racine / lien.target.replace("%20", " ")
                wb = ouverts.setdefault(chemin, None) or load_workbook(chemin)
                onglet, _, cellule = lien.location.rpartition("!")
                self.assertTrue(str(wb[onglet.strip("'")][cellule].value).startswith(feuille.cell(n, 1).value))

    def test_refaite_a_l_ouverture_si_elle_manque(self):
        from programme import accueil_differe
        page = self.racine / "Cryothèque.xlsx"
        self.assertFalse(accueil_differe.verifier(self.d))
        page.unlink()
        self.assertTrue(accueil_differe.verifier(self.d))
        for _ in range(100):
            if not accueil_differe.en_attente():
                break
            __import__("time").sleep(0.05)
        self.assertTrue(page.exists())


class FichiersAbimes(Base):
    """Ce que le logiciel avait écrit reste affiché ; « reparer » refait le fichier et garde l'original abîmé."""

    def reparer(self):
        etat = api.etat(self.d)
        self.assertEqual([c["choix"] for c in etat["conflits"]], [["reparer"]])
        with self.assertRaises(Erreur):
            self.renommer("Refusé")
        api.agir(self.d, dict(action="synchroniser", parametres={}, appliquer=True,
                              resolutions={etat["conflits"][0]["objet"]: "reparer"}), "T")
        self.assertEqual(api.etat(self.d)["conflits"], [])
        self.assertEqual(lecture.lire(self.d).ecarts, {})
        self.renommer("Repris")

    def test_deplace_ou_renomme_par_quelqu_un(self):
        ailleurs = self.racine / "Mon coin"
        ailleurs.mkdir()
        shutil.move(aides.plans(self.d, "FIFI"), ailleurs / "congélateur de Zoé.xlsx")
        self.assertIn("Boîte de FIFI", self.noms())
        self.assertEqual(application.consulter(self.d)[1].conflits, [])
        self.renommer("Retrouvée")
        self.assertIn("B414 (couloir)/FIFI.xlsx", self.visibles())
        self.assertFalse((ailleurs / "congélateur de Zoé.xlsx").exists())

    def test_supprime(self):
        aides.plans(self.d, "FIFI").unlink()
        self.assertIn("Boîte de FIFI", self.noms())
        self.renommer("Refaite")
        self.assertIn("B414 (couloir)/FIFI.xlsx", self.visibles())
        self.assertIn("Refaite", self.noms())

    def test_illisible(self):
        aides.plans(self.d, "FIFI").write_bytes(b"coupure au milieu")
        self.assertIn("Boîte de FIFI", self.noms())
        self.reparer()
        abimes = [p for p in (self.d / "historique" / "sauvegardes").rglob("*") if p.is_file() and p.read_bytes() == b"coupure au milieu"]
        self.assertEqual(len(abimes), 1)

    def test_remplace_par_le_classeur_d_un_autre(self):
        shutil.copy(aides.plans(self.d, "RIRI"), aides.plans(self.d, "FIFI"))
        self.assertIn("Boîte de FIFI", self.noms())
        self.reparer()

    def test_copie_a_cote_ignoree(self):
        chemin = aides.plans(self.d, "FIFI")
        shutil.copy(chemin, chemin.with_name("FIFI - copie.xlsx"))
        self.assertEqual(lecture.lire(self.d).chemins["appareil:" + application.consulter(self.d)[1].apres.appareils[0].id], chemin)
        self.renommer("Normal")
        self.assertTrue(chemin.with_name("FIFI - copie.xlsx").exists())


if __name__ == "__main__":
    unittest.main()
