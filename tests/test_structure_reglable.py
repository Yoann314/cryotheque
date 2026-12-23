"""Fenêtre « Nouvel appareil » : frigo à tiroirs en grille et racks −80 sur mesure.

Les tiroirs d'un frigo se rangent en rangées de N tiroirs côte à côte ; le réglage survit à
l'aller-retour par Configuration.xlsx sans changer les adresses. Un rack « T tiroirs × B boîtes »
réutilise un gabarit identique ou en crée un.
"""

from tests import aides
from modeles.generateur.ecriture import mise_en_page
from programme import api, metier

from .test_socle import Base


def appliquer(test, action, **parametres):
    return api.agir(test.d, dict(action=action, parametres=parametres, appliquer=True), "test")


class StructureReglable(Base):
    def test_grille_tubes_hierarchie_libre_relaue_depuis_excel(self):
        from openpyxl import load_workbook
        from modeles.generateur import schema
        from programme import lecture

        appliquer(self, "creer_appareil", description=dict(
            nom="CONTENANTS TEST", type="personnalise", hierarchie_libre=True,
            libelles_niveaux=["Niveau"], contenants=[dict(chemin=[1], capacite=3)]))
        boite = appliquer(self, "ranger", contenu="Boîte test", ou="CONTENANTS TEST-1-1")["resultat"]
        tube = appliquer(self, "ajouter_tubes", boite=boite, noms="Tube test", position="A1")["resultat"][0]
        chemin = aides.plans(self.d, "CONTENANTS TEST")
        wb = load_workbook(chemin)
        grille = lecture.feuille(wb, "tubes_grilles")
        entree = next(c for _, c in lecture.lire_tableau(grille, schema.COLS_TUBES_GRILLES)
                      if c["boite"] == boite and c["tube"] == tube)
        wb[entree["onglet"]][entree["cellule"]] = "Tube corrigé"
        wb.save(chemin)
        wb.close()
        self.assertEqual(next(t for t in self.etat().apres.tubes if t.id == tube).nom, "Tube corrigé")

    def test_reduction_grille_occupee_annonce_et_refuse_sans_ecriture(self):
        from programme import structure
        from programme.erreurs import Erreur
        description = dict(nom="GRILLE OCCUPEE", type="paillasse", temperature="ambiante", allure="etagere",
                           etages=[dict(disposition="ouverte", places=18, colonnes_plateau=6, rangees_plateau=3)])
        resultat = appliquer(self, "creer_appareil", description=description)
        self.assertTrue(resultat["applique"])
        appliquer(self, "ranger", contenu="Échantillon test", ou="GRILLE OCCUPEE-1-18")
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "GRILLE OCCUPEE")
        nouvelle = structure.decrire(inv, app)
        nouvelle["etages"][0].update(places=9, colonnes_plateau=3, rangees_plateau=3)
        avant = self.octets()
        apercu = api.apercu_appareil(self.d, {**nouvelle, "pour": app.id})
        self.assertEqual(len(apercu["bilan"]["sans_place"]), 1)
        self.assertIn("GRILLE OCCUPEE-1-18", apercu["bilan"]["sans_place"][0]["adresse"])
        self.assertEqual(self.octets(), avant)
        with self.assertRaises(Erreur):
            appliquer(self, "redefinir_appareil", appareil=app.id, description=nouvelle)
        self.assertEqual(self.octets(), avant)

    def test_apercu_conserve_identite_appareil_ancien(self):
        from programme import structure
        appliquer(self, "creer_appareil", description=dict(
            nom="AUTRE APPAREIL", type="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=4)]))
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "FIFI")
        avant = self.octets()
        apercu = api.apercu_appareil(self.d, {**structure.decrire(inv, app), "pour": app.id})
        self.assertEqual(apercu["appareil"]["id"], app.id)
        self.assertEqual(apercu["bilan"]["sans_place"], [])
        self.assertTrue(any(case and case.get("boite") for bloc in apercu["appareil"]["blocs"]
                            for ligne in bloc["lignes"] for groupe in ligne["groupes"] for case in groupe))
        self.assertEqual(self.octets(), avant)

    def test_apercu_conversion_hierarchie_libre_sans_ecriture(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="APPAREIL VIDE", type="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=4)]))
        appliquer(self, "creer_appareil", description=dict(
            nom="AUTRE VIDE", type="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=4)]))
        avant = self.octets()
        description = dict(nom="APPAREIL VIDE", type="personnalise", hierarchie_libre=True,
                           libelles_niveaux=["Niveau"], contenants=[dict(chemin=[1], capacite=3)],
                           pour=resultat["resultat"])
        apercu = api.apercu_appareil(self.d, description)
        self.assertEqual(apercu["appareil"]["id"], resultat["resultat"])
        self.assertEqual(apercu["appareil"]["places"], 3)
        self.assertEqual(self.octets(), avant)

    def test_creation_hierarchie_libre_conserve_ses_places(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="HIERARCHIE TEST", type="personnalise", hierarchie_libre=True,
            libelles_niveaux=["Niveau"], contenants=[dict(chemin=[1], capacite=3)]))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "HIERARCHIE TEST")
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 3)
        self.assertEqual(api.rendu_appareil(inv, app)["places"], 3)

    def test_grille_60_cases_et_appareil_mixte(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="GRILLE 60", type="vertical", temperature="+4 °C", allure="frigo",
            etages=[dict(disposition="racks", racks=1, tiroirs=1, places_tiroir=4, gabarit="GR04"),
                    dict(disposition="ouverte", places=60, colonnes_plateau=10, rangees_plateau=6)]))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "GRILLE 60")
        groupes, blocs = mise_en_page(inv, app)
        self.assertGreaterEqual(sum(n for _, n in groupes), 60)
        cases = [c for _, groupes_ligne in blocs[1]["lignes"] for groupe in groupes_ligne for c in groupe if c.existe]
        self.assertEqual(len(cases), 60)
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 64)
        self.assertEqual(api.rendu_appareil(inv, app)["description"]["etages"][1]["colonnes_plateau"], 10)
        from openpyxl import load_workbook
        wb = load_workbook(aides.plans(self.d, "GRILLE 60"))
        cases_excel = [ligne for ligne in wb["_Cases"].iter_rows(min_row=2, values_only=True)
                       if ligne[3] == app.id and ligne[4] == 2]
        self.assertEqual(len(cases_excel), 60)
        wb.close()
        from programme import structure
        description = structure.decrire(inv, app)
        description["temperature"] = "+5 °C"
        for etage in description["etages"]:
            etage.pop("colonnes_plateau", None)
            etage.pop("rangees_plateau", None)
        self.assertTrue(appliquer(self, "redefinir_appareil", appareil=app.id, description=description)["applique"])
        relu = self.etat().apres
        self.assertEqual(len(metier.places_existantes(relu)[app.id]), 64)
        self.assertEqual(api.rendu_appareil(relu, next(a for a in relu.appareils if a.id == app.id))
                         ["description"]["etages"][1]["colonnes_plateau"], 10)

    def test_cinq_etages_quatre_racks_quatre_boites(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="MOINS80 TEST", type="vertical", temperature="-80 °C", allure="congelateur",
            etages=[dict(disposition="racks", racks=4, tiroirs=1, places_tiroir=4, gabarit="GR04")] * 5))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "MOINS80 TEST")
        self.assertEqual(len([e for e in inv.etages if e.appareil == app.id]), 5)
        self.assertEqual(len([r for r in inv.racks if r.appareil == app.id]), 20)
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 80)

    def test_combine_conserve_ses_deux_structures(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="COMBINE TEST", type="vertical", temperature="-20 °C", allure="combine",
            etages=[dict(disposition="racks", racks=2, tiroirs=2, places_tiroir=3, gabarit="GR04"),
                    dict(disposition="ouverte", places=4)]))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "COMBINE TEST")
        from programme import structure
        self.assertEqual(app.allure, "combine")
        self.assertEqual([e["disposition"] for e in structure.decrire(inv, app)["etages"]], ["racks", "ouverte"])
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 16)

    def test_coffre_conserve_forme_et_places_apres_relecture(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="COFFRE TEST", type="vertical", temperature="-80 °C", allure="coffre",
            etages=[dict(disposition="racks", racks=4, tiroirs=4, places_tiroir=5, gabarit="GR04")]))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "COFFRE TEST")
        self.assertEqual(app.allure, "coffre")
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 80)
        self.assertEqual(api.rendu_appareil(inv, app)["allure"], "coffre")

    def test_ancien_classeur_garde_colonne_personnelle(self):
        from openpyxl import load_workbook
        def ancien_format(wb):
            ws = wb["Structure"]
            titres = [c.value for c in ws[1]]
            for titre in ("Colonnes du plateau", "Rangées du plateau", "Hauteur utile (cm)"):
                ws.delete_cols(titres.index(titre) + 1)
                titres.remove(titre)
            j = ws.max_column + 1
            ws.cell(1, j, "Note personnelle")
            ws.cell(2, j, "à préserver")
        self.excel("Configuration.xlsx", ancien_format)
        self.assertTrue(appliquer(self, "creer_appareil", description=dict(
            nom="ETAGERE MIGRATION", type="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=18, colonnes_plateau=6, rangees_plateau=3)]))["applique"])
        wb = load_workbook(self.d / "Configuration.xlsx")
        ws = wb["Structure"]
        titres = [c.value for c in ws[1]]
        self.assertEqual(ws.cell(2, titres.index("Note personnelle") + 1).value, "à préserver")
        self.assertIn("Colonnes du plateau", titres)
        self.assertIn("Rangées du plateau", titres)
        self.assertIn("Hauteur utile (cm)", titres)

    def test_grille_plateau_relue_et_incoherence_refusee(self):
        from programme import structure
        from programme.erreurs import Erreur
        description = dict(nom="ETAGERE TEST", type="paillasse", temperature="ambiante", allure="etagere",
                           etages=[dict(disposition="ouverte", places=18, colonnes_plateau=6,
                                        rangees_plateau=3, hauteur_utile=25)] * 4)
        resultat = appliquer(self, "creer_appareil", description=description)
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ETAGERE TEST")
        etages = structure.decrire(inv, app)["etages"]
        self.assertEqual([(e["colonnes_plateau"], e["rangees_plateau"], e["hauteur_utile"]) for e in etages],
                         [(6, 3, 25)] * 4)
        etages[0].update(places=12, colonnes_plateau=4, rangees_plateau=3, hauteur_utile=30)
        description_modifiee = structure.decrire(inv, app)
        description_modifiee["etages"] = etages
        self.assertTrue(appliquer(self, "redefinir_appareil", appareil=app.id,
                                  description=description_modifiee)["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ETAGERE TEST")
        premier = structure.decrire(inv, app)["etages"][0]
        self.assertEqual((premier["places"], premier["colonnes_plateau"], premier["rangees_plateau"],
                          premier["hauteur_utile"]), (12, 4, 3, 30))
        # Un client ancien qui ne connaît pas ces colonnes ne doit pas les effacer.
        ancienne_description = structure.decrire(inv, app)
        ancienne_description["temperature"] = "+4 °C"
        for etage in ancienne_description["etages"]:
            for cle in ("colonnes_plateau", "rangees_plateau", "hauteur_utile"):
                etage.pop(cle, None)
        self.assertTrue(appliquer(self, "redefinir_appareil", appareil=app.id,
                                  description=ancienne_description)["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ETAGERE TEST")
        premier = structure.decrire(inv, app)["etages"][0]
        self.assertEqual((premier["colonnes_plateau"], premier["rangees_plateau"], premier["hauteur_utile"]),
                         (4, 3, 30))
        ancienne_description["etages"][0]["places"] = 11
        avant = self.octets()
        with self.assertRaises(Erreur):
            appliquer(self, "redefinir_appareil", appareil=app.id, description=ancienne_description)
        self.assertEqual(self.octets(), avant)
        description["nom"] = "INVALIDE"
        description["etages"] = [dict(disposition="ouverte", places=17, colonnes_plateau=6, rangees_plateau=3)]
        with self.assertRaises(Erreur):
            appliquer(self, "creer_appareil", description=description)
        self.assertFalse(any(a.nom == "INVALIDE" for a in self.etat().apres.appareils))

    def test_etages_de_dimensions_differentes_relus(self):
        resultat = appliquer(self, "creer_appareil", description=dict(
            nom="ETAGES TEST", type="vertical", temperature="-80 °C", allure="congelateur",
            etages=[dict(disposition="racks", racks=2, gabarit="GR04", tiroirs=2, places_tiroir=3),
                    dict(disposition="racks", racks=3, gabarit="GR04", tiroirs=4, places_tiroir=2)]))
        self.assertTrue(resultat["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ETAGES TEST")
        etages = sorted((e for e in inv.etages if e.appareil == app.id), key=lambda e: e.numero)
        self.assertEqual([e.capacite for e in etages], [2, 3])
        for etage, attendu in zip(etages, [(2, 3), (4, 2)]):
            rack = next(r for r in inv.racks if r.appareil == app.id and r.etage == etage.numero)
            gabarit = inv.g_rack(rack.gabarit)
            self.assertEqual((gabarit["tiroirs"], gabarit["places"]), attendu)

    def test_frigo_a_tiroirs_en_grille(self):
        r = appliquer(self, "creer_appareil", description=dict(
            nom="GRILLE", type="tiroirs", temperature="-20 °C", tiroirs=[6] * 7, colonnes_tiroirs=3))
        self.assertTrue(r["applique"])
        inv = self.etat().apres  # relu depuis les classeurs
        app = next(a for a in inv.appareils if a.nom == "GRILLE")
        self.assertEqual(app.colonnes_tiroirs, 3)
        groupes, blocs = mise_en_page(inv, app)
        self.assertEqual(len(groupes), 3)
        self.assertEqual([l for l, _ in blocs[0]["lignes"]], ["T7–T5", "T4–T2", "T1"])
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 42)
        # Les adresses ne dépendent pas de la grille : tiroir 5, place 2.
        self.assertIn("GRILLE-5-2", {metier.adresse_de(inv, app.id, c.cle)
                                     for _, rangee in blocs[0]["lignes"] for cases in rangee
                                     for c in cases if c.existe})

    def test_changer_les_tiroirs_par_rangee(self):
        appliquer(self, "creer_appareil", description=dict(
            nom="GRILLE", type="tiroirs", temperature="-20 °C", tiroirs=[4] * 6))
        app = next(a for a in self.etat().apres.appareils if a.nom == "GRILLE")
        self.assertEqual(app.colonnes_tiroirs, 1)
        self.assertTrue(appliquer(self, "modifier_appareil", appareil=app.id, colonnes_tiroirs=2)["applique"])
        app = next(a for a in self.etat().apres.appareils if a.nom == "GRILLE")
        self.assertEqual(app.colonnes_tiroirs, 2)

    def test_rack_sur_mesure(self):
        etage = dict(disposition="racks", racks=5, tiroirs=6, places_tiroir=4)
        r = appliquer(self, "creer_appareil", description=dict(
            nom="MOINS80", type="vertical", temperature="-80 °C", etages=[etage] * 3))
        self.assertTrue(r["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "MOINS80")
        racks = [x for x in inv.racks if x.appareil == app.id]
        self.assertEqual(len(racks), 15)
        self.assertEqual(len({x.gabarit for x in racks}), 1)
        g = inv.g_rack(racks[0].gabarit)
        self.assertEqual((g["tiroirs"], g["places"]), (6, 4))
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 3 * 5 * 6 * 4)

    def test_rack_identique_a_un_gabarit_existant(self):
        inv = self.etat().apres
        g = next(iter(inv.gabarits_racks.values()))
        n = len(inv.gabarits_racks)
        appliquer(self, "creer_appareil", description=dict(
            nom="MEME", type="vertical", temperature="-80 °C",
            etages=[dict(disposition="racks", racks=2, tiroirs=g["tiroirs"], places_tiroir=g["places"])]))
        inv = self.etat().apres
        self.assertEqual(len(inv.gabarits_racks), n)

    def test_apercu_sans_ecriture(self):
        avant = self.octets()
        r = api.apercu_appareil(self.d, dict(nom="ESSAI", type="vertical", temperature="-80 °C",
                                             etages=[dict(disposition="racks", racks=2, tiroirs=3, places_tiroir=7)]))
        self.assertEqual(self.octets(), avant)
        self.assertEqual(r["bilan"]["places"], 2 * 3 * 7)
