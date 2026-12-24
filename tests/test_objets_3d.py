"""Objets 3D rangés dans interface/3d/ : catalogue de la galerie et service des modules."""
import json
import re
import unittest
from pathlib import Path

from programme.serveur import lire_interface

TROIS_D = Path(__file__).resolve().parents[1] / "interface" / "3d"


class Objets3D(unittest.TestCase):
    def test_cible_case_au_sommet_et_non_au_fond(self):
        source = (TROIS_D / "objets" / "boite.js").read_text()
        self.assertIn('trou.position.y = 0.01', source)
        self.assertNotIn('cliquable(trou, { type: "position"', source)
        self.assertIn('cliquable(cibleCase, { type: "position"', source)
        self.assertIn('new THREE.PlaneGeometry(pasX, pasZ)', source)
        self.assertIn('cibleCase.position.y = plan.horizontal ? 0.46 : plan.lames ? 0.39', source)
        self.assertIn('visible: false, side: THREE.DoubleSide', source)

    def test_vignettes_partagent_le_moteur_et_isolent_les_cibles(self):
        source = (TROIS_D / "vignettes.js").read_text()
        self.assertEqual(source.count("new THREE.WebGLRenderer("), 1)
        self.assertIn("sansCibles(() => fabrique", source)
        self.assertIn("requestIdleCallback", source)
        self.assertIn("window.CryoPalettes?.fond3d?.()", source)
        outils = (TROIS_D / "outils.js").read_text()
        self.assertIn("finally { cibles = precedent; }", outils)

    def test_choix_appareil_associe_forme_et_vignette(self):
        """Le salon montre chaque appareil par sa vraie forme ; le frigo et le combiné ont leur allure."""
        salon = (TROIS_D / "atelier" / "salon.js").read_text(encoding="utf-8")
        for genre, allure in (("vertical", "congelateur"), ("vertical", "coffre"), ("vertical", "frigo"),
                              ("vertical", "combine"), ("tiroirs", ""), ("azote", ""),
                              ("paillasse", "etagere_murale"), ("paillasse", "armoire"), ("paillasse", "incubateur")):
            self.assertRegex(salon, rf'\["{genre}", "[^"]+", "[^"]+", "{allure}", "[^"]+"\]')

    def test_incubateur_buee_a_l_ouverture_de_la_vitre(self):
        meuble = (TROIS_D / "objets" / "meuble-appareil.js").read_text(encoding="utf-8")
        self.assertIn('d.buee = creerEffetFroid(groupe, "vapeur"', meuble)
        vue = (TROIS_D.parent / "vue3d.js").read_text(encoding="utf-8")
        self.assertIn("if (but && !modeEconomie) lancerEffetFroid(appareils3d.get(c.id)?.buee);", vue)

    def test_plan_2d_montre_les_tiroirs(self):
        app = (TROIS_D.parent / "app.js").read_text(encoding="utf-8")
        plan = app[app.index("function dessinerPlan("):app.index("function planPlateau(")]
        self.assertIn("planTiroirs(", plan)
        self.assertIn("planPlateau(", plan)

    def test_plan_plateau_utilise_la_grille_en_trois_dimensions(self):
        plan = (TROIS_D / "objets" / "plan-appareil.js").read_text()
        dessin = (TROIS_D / "objets" / "appareil.js").read_text()
        self.assertIn('grille?.colonnes_plateau', plan)
        self.assertIn('const col = i % colonnes, rang = Math.floor(i / colonnes);', plan)
        self.assertIn('x: decalage + col * PAS_PLACE, z: rang * PAS_PLACE', plan)
        self.assertIn('new THREE.LineSegments(geometrie', dessin)

    def test_coffre_sans_contenu_fictif_expose_son_interieur(self):
        source = (TROIS_D / "objets" / "electromenager.js").read_text()
        self.assertIn('contenuFictif = true', source)
        self.assertIn('contenuFictif ? boitesConnues() : []', source)
        self.assertIn('contenuFictif && c < compartiments', source)
        self.assertIn('interieur: { x: ep, y: g.position.y, z: -ep', source)
        self.assertIn('dimensionsInterieures.largeur', source)
        self.assertIn('dimensionsInterieures.profondeur', source)
        self.assertIn('dimensionsInterieures.hauteur', source)
        self.assertIn('statistiques?.places', source)
        vue = (TROIS_D.parent / "vue3d.js").read_text()
        self.assertIn('d.azote || d.coffre', vue)
        self.assertIn('r.groupe.position.y = e.y + leve * (d.hauteur + 0.3 - e.y)', vue)
        self.assertIn('d.coffre ? avance * d.k * (r.profondeur + 0.4)', vue)
        appareil = (TROIS_D / "objets" / "appareil.js").read_text()
        self.assertIn('contenuFictif: false', appareil)
        self.assertIn('places: d.a.places, boites: d.a.boites', appareil)

    def test_combine_deux_portes_utilise_le_plan_reel(self):
        appareil = (TROIS_D / "objets" / "appareil.js").read_text()
        self.assertIn('d.etages.find((e) => e.racks.some((r) => r.ouvert))', appareil)
        self.assertIn('d.portes.push(porte.pivot)', appareil)
        vue = (TROIS_D.parent / "vue3d.js").read_text()
        self.assertIn('for (const porte of d.portes) porte.rotation.y', vue)

    def test_catalogue_de_la_galerie(self):
        catalogue = json.loads(lire_interface("3d/catalogue.json"))
        ids = [o["id"] for o in catalogue["objets"]]
        self.assertEqual(len(ids), len(set(ids)), "identifiants en double")
        for o in catalogue["objets"]:
            self.assertIn(o["famille"], catalogue["familles"], o["id"])
            self.assertIn(o["statut"], ("fait", "a-refaire", "a-faire"), o["id"])
        apercus = (TROIS_D / "apercus.js").read_text()
        declares = set(re.findall(r'^\s+"([a-z0-9-]+)": ', apercus, re.M))
        self.assertLessEqual(declares, set(ids), "aperçu sans objet au catalogue")
        sans_apercu = {o["id"] for o in catalogue["objets"] if o["statut"] == "fait" and not o.get("module")} - declares
        self.assertLessEqual(sans_apercu, {"salle"})

    def test_imports_entre_modules(self):
        # Chaque import relatif d'un module 3D pointe vers un fichier qui existe.
        for f in [*TROIS_D.rglob("*.js"), TROIS_D.parent / "vue3d.js"]:
            for chemin in re.findall(r'from "(\.[^"]+)"', f.read_text()):
                self.assertTrue((f.parent / chemin).resolve().is_file(), f"{f.name} → {chemin}")


if __name__ == "__main__":
    unittest.main()
