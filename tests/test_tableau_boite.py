"""Y22 : vues du mini-tableur, édition légère et aperçu de plan A4."""

from pathlib import Path
import shutil
import subprocess
import unittest

from openpyxl import load_workbook

from programme import api, metier, pdf
from programme.erreurs import Erreur
from programme.serveur import FICHIERS
from .test_socle import Base


class TableauBoite(Base):
    def action(self, nom, parametres):
        return api.agir(self.d, dict(action=nom, parametres=parametres, appliquer=True), "test")

    def test_creation_depuis_la_ligne_verte_avec_le_code_du_gabarit(self):
        etat = api.etat(self.d)
        boite = etat["boites"]["BX17"]
        prises = {t["position"] for t in etat["tubes"].values() if t["boite"] == boite["id"]}
        place = next(p["texte"] for p in boite["positions"] if p["texte"] not in prises)
        format_ = next(g for g in etat["configuration"]["gabarits_boites"] if g["id"] == boite["gabarit"])
        resultat = self.action("ajouter_tubes", dict(boite=boite["id"], noms="Nouveau tube", position=place,
                                                      type_tube=format_["types_codes"][0]))
        tube = api.etat(self.d)["tubes"][resultat["resultat"][0]]
        self.assertEqual((tube["nom"], tube["position"]), ("Nouveau tube", place))

    def test_colonne_personnelle_survit_aux_relectures_et_a_la_suppression_de_vue(self):
        cle = "personnel_abc123"
        def modifier(valeur):
            self.action("modifier_tubes", dict(modifications=[dict(tube="TU42", champs={cle: valeur})]))
            tube = next(t for t in self.etat().apres.tubes if t.id == "TU42")
            self.assertEqual(tube.champs.get(cle, ""), valeur)
        modifier("Équipe B")
        vue = self.action("enregistrer_vue_colonnes_boite", dict(
            nom="Essai", colonnes=["nom", "perso:abc123"], ordre=["perso:abc123", "nom"],
            definitions=[dict(key=cle, label="Équipe")]))
        self.action("supprimer_vue_colonnes_boite", dict(id=vue["resultat"]))
        self.assertEqual(next(t for t in self.etat().apres.tubes if t.id == "TU42").champs[cle], "Équipe B")
        modifier("Équipe C")
        modifier("")
        ws = load_workbook(self.d / "Détails.xlsx")["Tubes"]
        self.assertEqual([c.value for c in ws[1]].count(cle), 1)

    def test_refus_edition_concurrente(self):
        self.action("modifier_tube", dict(tube="TU42", nom="Déjà corrigé"))
        avant = self.octets()
        with self.assertRaises(Erreur) as refus:
            self.action("modifier_tubes", dict(modifications=[
                dict(tube="TU42", nom="Ancien écran", attendu=dict(nom="Ancien nom"))]))
        self.assertEqual(refus.exception.code, "SOURCE_MODIFIEE")
        self.assertEqual(avant, self.octets())

    def test_refus_couleur_de_bouchon_perimee(self):
        tube = api.etat(self.d)["tubes"]["TU42"]
        self.action("modifier_tube", dict(tube="TU42", bouchon="Rouge"))
        avant = self.octets()
        with self.assertRaises(Erreur) as refus:
            self.action("modifier_tubes", dict(modifications=[dict(
                tube="TU42", bouchon="Vert", attendu=dict(bouchon=tube["bouchon"]))]))
        self.assertEqual(refus.exception.code, "SOURCE_MODIFIEE")
        self.assertEqual(avant, self.octets())

    def test_vue_partagee_est_enregistree_dans_la_configuration_et_rechargee(self):
        demande = dict(nom="Vue congélateur", colonnes=["position", "nom", "souche"],
                       ordre=["nom", "position", "souche"],
                       definitions=[dict(key="personnel_colonne", label="Équipe")])
        resultat = self.action("enregistrer_vue_colonnes_boite", demande)
        self.assertTrue(resultat["applique"])
        vue_id = resultat["resultat"]
        inv = self.etat().apres
        self.assertEqual(inv.vues_colonnes_boites[0], dict(
            id=vue_id, nom="Vue congélateur", colonnes=["position", "nom", "souche"],
            ordre=["nom", "position", "souche"], definitions=[dict(key="personnel_colonne", label="Équipe")]))
        classeur = load_workbook(self.d / "Configuration.xlsx", data_only=True)
        cellules = [cell.value for feuille in classeur.worksheets for ligne in feuille.iter_rows() for cell in ligne]
        self.assertIn("vues_colonnes_boites", cellules)
        self.assertTrue(any("Vue congélateur" in str(valeur) for valeur in cellules))

        self.action("supprimer_vue_colonnes_boite", dict(id=vue_id))
        self.assertEqual(self.etat().apres.vues_colonnes_boites, [])

    def test_vue_invalide_ou_sans_nom_est_refusee_sans_ecriture(self):
        avant = self.octets()
        with self.assertRaises(Erreur) as erreur:
            self.action("enregistrer_vue_colonnes_boite", dict(
                nom="Vue invalide", colonnes=["position"], ordre=["position"]))
        self.assertEqual(erreur.exception.code, "USAGE")
        self.assertEqual(self.octets(), avant)

    def test_plan_physique_independant_de_l_ordre_de_saisie(self):
        inv = self.etat().apres
        boite = inv.boite("BX17")
        inv.langue = "en"
        boite.ordre_remplissage = "colonne"
        next(t for t in inv.tubes if t.id == "TU42").statut = "sorti"
        html = pdf.html_plan_boite_a4(inv, boite)
        self.assertLess(html.index(">A2<"), html.index(">B1<"))
        self.assertIn(">Taken out<", html)

    def test_vue_refusee_avant_troncature_excel(self):
        avant = self.octets()
        def ajouter(c):
            c.inv.vues_colonnes_boites = [dict(id=str(n), nom=str(n), ordre=["nom"],
                                               colonnes=["nom"], definitions=[dict(
                                                   key="personnel_a", label="x" * 80)])
                                           for n in range(220)]
        with self.assertRaises(Erreur):
            self.appliquer(ajouter)
        self.assertEqual(self.octets(), avant)

    def test_plan_a4_est_autonome_bilingue_et_echappe_les_donnees(self):
        inv = self.etat().apres
        boite = metier.trouver_boite(inv, "BX17")
        tube = next(t for t in inv.tubes if t.id == "TU42")
        boite.contenu = "<Boîte & plan>"
        tube.nom = "<Tube & test>"
        html = pdf.html_plan_boite_a4(inv, boite)
        self.assertIn("@page{size:A4 portrait;", html)
        self.assertIn("&lt;Boîte &amp; plan&gt;", html)
        self.assertIn("&lt;Tube &amp; test&gt;", html)
        self.assertIn("A1", html)
        self.assertNotIn("<Tube & test>", html)

        inv.langue = "en"
        english = pdf.html_plan_boite_a4(inv, boite)
        self.assertIn('<html lang="en">', english)
        self.assertIn("Box plan", english)
        self.assertNotIn("https://", english)

    def test_route_et_tableau_sont_exposes_sans_modifier_la_scene_3d(self):
        racine = Path(__file__).parents[1]
        source = (racine / "interface" / "tableau-boite.js").read_text(encoding="utf-8")
        app = (racine / "interface" / "app.js").read_text(encoding="utf-8")
        index = (racine / "interface" / "index.html").read_text(encoding="utf-8")
        self.assertIn("/tableau-boite.js", FICHIERS)
        self.assertIn('window.CryoTableauBoite = { selection, garder, estFalcon, microtubes, nouvelIdMicro, typesPossibles, dessiner, ouvrirPlanA4, copier, coller, presse, dupliquer, replacer: () => replacer() }', source)
        self.assertIn("/api/plan-boite-a4?id=", source)
        # Contrôle Luna (point 14) : le tableau des tubes s'affiche aussi en 2D, comme sur les photos ;
        # il n'est donc plus conditionné à ui.en3d.
        self.assertIn('window.CryoTableauBoite\n      ? window.CryoTableauBoite.dessiner(b, tubes)', app)
        self.assertIn('src="tableau-boite.js"', index)
        # On écrit directement dans les cases (plus de barre de saisie à part).
        self.assertIn('class: "tableau-boite-saisie"', source)
        self.assertNotIn("tableau-boite-editeur", source)
        # Les microtubes d'un Falcon sont gardés dans un champ que Détails.xlsx conserve.
        self.assertIn('const CHAMP_MICROTUBES = "personnel_microtubes";', source)
        self.assertIn('config.personnelles = config.personnelles.filter', source)
        langues = (racine / "interface" / "langues.js").read_text(encoding="utf-8")
        for texte in ("Nouveau tube…", "Colonnes", "Nom seul", "Vue partagée", "Plan A4"):
            self.assertRegex(langues, rf'"{texte}":\s*"[^"]+"')


class TableauBoiteNavigateur(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_interactions_du_tableau(self):
        racine = Path(__file__).resolve().parents[1]
        source = (racine / "tests" / "test_tableau_boite.cjs").read_bytes()
        resultat = subprocess.run([shutil.which("node")], input=source, cwd=racine, capture_output=True)
        self.assertEqual(resultat.returncode, 0, resultat.stderr.decode())


if __name__ == "__main__":
    unittest.main()
