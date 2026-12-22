"""Placement, compatibilité et relecture des objets sur les plateaux."""

from openpyxl import load_workbook

from programme import api, application, objets_poses, stockage
from programme.erreurs import Erreur
from tests.test_socle import Base


class ObjetsPoses(Base):
    def agir(self, action, **p):
        return api.agir(self.d, dict(action=action, parametres=p, appliquer=True), "test")["resultat"]

    def setUp(self):
        super().setUp()
        self.app = self.agir("creer_appareil", description=dict(
            nom="PLATEAUX", type="paillasse", allure="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=12, colonnes_plateau=4, rangees_plateau=3)
                    for _ in range(2)]))

    def poser(self, type_, colonne, rangee, plateau=1, **kw):
        return self.agir("ajouter_objet_pose", type=type_, appareil=self.app, plateau=plateau,
                         colonne=colonne, rangee=rangee, nom=type_, **kw)

    def test_depots_interdits(self):
        for type_ in ("falcon-15", "falcon-50"):
            with self.assertRaisesRegex(Erreur, "boîte"):
                self.poser(type_, 1, 1)
        with self.assertRaisesRegex(Erreur, "26"):
            self.poser("portoir-ouvert", 1, 1, champs=dict(nx=27, nz=3))

    def test_portoir_redimensionne_conserve_les_tubes(self):
        ident = self.poser("portoir-ouvert", 1, 1, champs=dict(nx=4, nz=6))
        support = next(o for o in self.etat().apres.objets_poses if o.id == ident)
        self.assertEqual((support.champs["nx"], support.champs["nz"]), (4, 6))
        champs = dict(nx=3, nz=6, puits={"F3": "Test"})
        self.agir("modifier_objet_pose", id=ident, nom="Support", champs=champs)
        with self.assertRaises(Erreur):
            self.agir("modifier_objet_pose", id=ident, nom="Support", champs=dict(champs, nz=5))
        inv = self.etat().apres
        support = next(o for o in inv.objets_poses if o.id == ident)
        self.assertEqual(len(objets_poses.positions_objet(inv, support.type, support.champs)), 18)
        self.assertEqual(support.champs["puits"], {"F3": "Test"})

    def test_plan_a4_d_un_portoir(self):
        ident = self.poser("portoir-ouvert", 1, 1, champs=dict(nx=4, nz=3, puits={"B2": "Lysat <7>"},
                                                               puits_details={"B2": {"couleur": "#c62828"}}))
        page = api.plan_boite_a4(self.d, ident)
        self.assertIn("Lysat &lt;7&gt;", page)
        self.assertIn("--colonnes:4;--rangees:3", page)
        self.assertIn("--bouchon:#c62828", page)
        self.assertIn("1 tube / 12", page)
        self.assertEqual(page.count('class="place '), 12)

    def test_compatibilite_et_emprise(self):
        inv = self.etat().apres
        cat = objets_poses.catalogue(inv)
        self.assertTrue(objets_poses.compatible("rack-tiroirs", "boite-grille", cat))
        for d in (35, 60, 90, 150):
            self.assertTrue(objets_poses.compatible("frigo-4", f"petri-{d}", cat))
        self.assertFalse(objets_poses.compatible("rack-tiroirs", "classeur", cat))
        self.assertFalse(objets_poses.compatible("rack-tiroirs", "boite-kit", cat))
        self.assertTrue(objets_poses.compatible("tiroir", "sachet", cat))
        bidon = self.poser("bidon", 1, 1)
        self.poser("classeur", 3, 1)
        self.poser("carton", 1, 3)
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.poser("bidon", 3, 3)  # dépasse
        with self.assertRaises(Erreur):
            self.poser("schott", 2, 2)  # chevauche le bidon
        self.assertEqual(self.octets(), avant)
        self.agir("deplacer_objet_pose", id=bidon, appareil=self.app, plateau=2, colonne=1, rangee=1)
        self.assertEqual(api.etat(self.d)["objets_poses"][bidon]["plateau"], 2)

    def test_excel_renommage_effacement_et_journal(self):
        ident = self.poser("schott", 1, 1, tags=["Alice"], quantite=3)
        chemin = self.d / "Détails.xlsx"
        wb = load_workbook(chemin)
        ws = wb["Objets posés"]
        from programme.lecture import entetes
        from modeles.generateur.schema import COLS_OBJETS_POSES
        p = entetes(ws, COLS_OBJETS_POSES)
        ws.cell(2, p["nom"], "PBS")
        wb.save(chemin)
        self.assertEqual(api.etat(self.d)["objets_poses"][ident]["nom"], "PBS")
        self.agir("deplacer_objet_pose", id=ident, appareil=self.app, plateau=2, colonne=2, rangee=1)
        wb = load_workbook(chemin)
        wb["Objets posés"].delete_rows(2)
        wb.save(chemin)
        etat = api.etat(self.d)
        self.assertEqual(etat["objets_poses"][ident]["nom"], "PBS")
        self.assertTrue(any("effacé" in a for a in etat["avertissements"]))
        self.agir("ajouter_objet_pose", type="flasques", appareil=self.app, plateau=1,
                  colonne=1, rangee=1, nom="T75")
        self.assertTrue(any("objet posé" in l["champ"] for l in stockage.lire_journal(self.d)))

    def test_catalogue_personnel_et_refus_redimensionnement(self):
        ident = self.agir("enregistrer_type_objet", nom="Bidon labo", modele="bidon",
                         largeur=2, profondeur=2, hauteur=1)
        objet = self.poser(ident, 3, 2)
        self.assertIn(ident, api.etat(self.d)["catalogue_objets"])
        inv = self.etat().apres
        from programme import structure
        app = next(a for a in inv.appareils if a.id == self.app)
        desc = structure.decrire(inv, app)
        desc["etages"][0].update(places=4, colonnes_plateau=2, rangees_plateau=2)
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.agir("redefinir_appareil", appareil=self.app, description=desc)
        self.assertEqual(avant, self.octets())
        self.assertIn(objet, api.etat(self.d)["objets_poses"])

    def test_type_generique_garde_forme_couleur_et_dimensions(self):
        ident = self.agir("enregistrer_type_objet", nom="Bac à glace", modele="objet-generique", forme="bac",
                          couleur="#12ab9f", largeur=2, profondeur=1, hauteur=1)
        type_ = api.etat(self.d)["catalogue_objets"][ident]
        self.assertEqual(type_["modele"], "objet-generique")
        self.assertEqual(type_["options"], dict(forme="bac", couleur="#12ab9f", largeur=2, profondeur=1, hauteur=1))
        self.poser(ident, 1, 1)
        for refus in (dict(forme="sphère"), dict(couleur="rouge"), dict(famille="Inconnue")):
            with self.assertRaises(Erreur):
                self.agir("enregistrer_type_objet", **{**dict(nom="Autre", modele="objet-generique", largeur=1,
                                                             profondeur=1, hauteur=1), **refus})

    def test_supprimer_un_appareil_et_ses_objets(self):
        a, b = self.poser("schott-500", 1, 1), self.poser("schott-250", 2, 1, plateau=2)
        avant = {o: api.etat(self.d)["objets_poses"][o] for o in (a, b)}
        with self.assertRaisesRegex(Erreur, "objet"):
            self.agir("archiver_appareil", appareil=self.app)
        self.agir("archiver_appareil", appareil=self.app, avec_contenu=True)
        self.assertFalse({a, b} & set(api.etat(self.d)["objets_poses"]))
        self.agir("restaurer", id=self.app, type_objet="appareil")
        etat = api.etat(self.d)
        self.assertEqual({o: etat["objets_poses"][o] for o in (a, b)}, avant)
        self.assertFalse({l["objet"] for l in etat["corbeille"]} & {a, b, self.app})

    def test_supprimer_un_type_cree(self):
        creer = lambda nom, **k: self.agir("enregistrer_type_objet", **{**dict(nom=nom, modele="objet-generique",
            forme="bac", largeur=1, profondeur=1, hauteur=1), **k})
        libre, utilise = creer("Libre"), creer("Utilisé")
        self.agir("supprimer_type_objet", id=libre)
        self.assertNotIn(libre, api.etat(self.d)["catalogue_objets"])
        objet = self.poser(utilise, 1, 1)
        avant = self.octets()
        for refus in (dict(id=utilise), dict(id="schott-500"), dict(id="CO99")):
            with self.assertRaises(Erreur):
                self.agir("supprimer_type_objet", **refus)
        self.assertEqual(avant, self.octets())
        self.agir("supprimer_type_objet", id=utilise, avec_objets=True)
        etat = api.etat(self.d)
        self.assertNotIn(utilise, etat["catalogue_objets"])
        self.assertNotIn(objet, etat["objets_poses"])
        # L'identifiant a resservi : l'objet restauré retrouve quand même son propre type.
        creer("Autre", forme="pot")
        self.agir("restaurer", id=objet, type_objet="objet_pose")
        etat = api.etat(self.d)
        self.assertEqual(etat["catalogue_objets"][etat["objets_poses"][objet]["type"]]["nom"], "Utilisé")

    def test_corbeille_des_objets_poses(self):
        bas = self.poser("carton", 1, 1, tags=["Alice"], champs={"contenu": "Gants"})
        haut = self.poser("schott", 1, 1, champs={"niveau": 1})
        self.agir("retirer_objet_pose", id=bas)
        etat = api.etat(self.d)
        self.assertEqual(etat["objets_poses"], {})
        self.assertEqual({c["id"] for c in etat["corbeille"] if c["type_objet"] == "objet_pose"}, {bas, haut})
        # Un identifiant encore dans la corbeille n'est pas réattribué.
        nouveau = self.poser("bidon", 1, 1)
        self.assertNotIn(nouveau, (bas, haut))
        self.agir("restaurer", id=bas, type_objet="objet_pose")
        etat = api.etat(self.d)
        repose = etat["objets_poses"][bas]
        self.assertEqual((repose["champs"], repose["tags"]), ({"contenu": "Gants"}, ["Alice"]))
        self.assertNotEqual((repose["colonne"], repose["rangee"]), (1, 1))  # place prise entre-temps
        self.agir("supprimer_definitivement", type_objet="objet_pose", objet=haut)
        self.assertEqual(api.etat(self.d)["corbeille"], [])

    def test_reference_des_objets_apres_restauration_export(self):
        import tempfile
        from pathlib import Path
        from programme import export, lecture, sauvegarde

        ident = self.poser("schott", 1, 1)
        _, contenu, _ = export.archive(lecture.lire(self.d))
        with tempfile.TemporaryDirectory() as temporaire:
            archive = Path(temporaire) / "export.zip"
            archive.write_bytes(contenu)
            copie = sauvegarde.restaurer(archive, Path(temporaire) / "copie")
            reference = lecture.lire(copie).reference
            self.assertIn(ident, reference["objets_poses"])

    def test_ligne_excel_ajoutee_recoit_premiere_place(self):
        self.poser("bidon", 1, 1)
        chemin = self.d / "Détails.xlsx"
        wb = load_workbook(chemin)
        ws = wb["Objets posés"]
        from programme.lecture import entetes
        from modeles.generateur.schema import COLS_OBJETS_POSES
        p = entetes(ws, COLS_OBJETS_POSES)
        for k, v in dict(appareil=self.app, plateau=1, type="schott", nom="Eau").items():
            ws.cell(3, p[k], v)
        wb.save(chemin)
        etat = api.etat(self.d)
        eau = next(o for o in etat["objets_poses"].values() if o["nom"] == "Eau")
        self.assertEqual((eau["colonne"], eau["rangee"]), (3, 1))
        self.agir("deplacer_objet_pose", id=eau["id"], appareil=self.app, plateau=2, colonne=1, rangee=1)

    def test_variables_des_objets_et_puits_survivent_a_la_relecture(self):
        variable = self.agir("enregistrer_variable", libelle="Mesure plateau", genre="nombre", unite="µL")
        ident = self.poser("plaque-24", 1, 1)
        self.agir("modifier_objet_pose", id=ident, nom="Plaque A", quantite=1, tags=["Alice"],
                  champs={variable: "0", "puits": {"A1": "Échantillon"}})
        self.agir("deplacer_objet_pose", id=ident, appareil=self.app, plateau=2, colonne=1, rangee=1)
        objet = api.etat(self.d)["objets_poses"][ident]
        self.assertEqual(objet["champs"][variable], "0")
        self.assertEqual(objet["champs"]["puits"], {"A1": "Échantillon"})

    def test_taille_des_carreaux_persiste_et_reste_positive(self):
        from programme import structure
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.id == self.app)
        self.assertEqual(inv.etage(self.app, 1).taille_carreau_cm, 10)
        description = structure.decrire(inv, app)
        description["etages"][0]["taille_carreau_cm"] = 12.5
        self.agir("redefinir_appareil", appareil=self.app, description=description)
        inv = self.etat().apres
        self.assertEqual(inv.etage(self.app, 1).taille_carreau_cm, 12.5)
        self.assertEqual(objets_poses.plateaux(inv)[f"{self.app}:1"]["taille_carreau_cm"], 12.5)
        description["etages"][0]["taille_carreau_cm"] = -1
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.agir("redefinir_appareil", appareil=self.app, description=description)
        self.assertEqual(self.octets(), avant)

    def test_indication_glisse_dans_le_dialogue_modal(self):
        from pathlib import Path
        racine = Path(__file__).resolve().parents[1]
        app = (racine / "interface/app.js").read_text()
        style = (racine / "interface/style.css").read_text()
        ajout = app.split("function ouvrirAjoutObjet(", 1)[1].split("function nouveauTypeObjet(", 1)[0]
        self.assertIn("d.append(indication)", ajout)
        self.assertNotIn("document.body.append(indication)", ajout)
        self.assertIn("> :not(.indication-glisse-objet) { opacity: 0; }", style)
        self.assertIn(".dialogue-objet-pose.objet-en-glisse::backdrop", style)

    def test_boite_ne_peut_pas_recouvrir_un_objet_pose(self):
        from programme import metier
        self.poser("bidon", 1, 1)
        inv = self.etat().apres
        adresse = metier.adresse_de(inv, self.app, (1, None, None, 2))
        self.assertNotIn((self.app, (1, None, None, 2)),
                         [(a.id, c) for a, c in metier.places_libres(inv)])
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.agir("ranger", contenu="Boîte", ou=adresse)
        self.assertEqual(self.octets(), avant)

        depart = metier.adresse_de(inv, self.app, (2, None, None, 1))
        boite = self.agir("ranger", contenu="Boîte", ou=depart)
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.agir("deplacer", boite=boite, vers=adresse, echanger=True)
        with self.assertRaises(Erreur):
            api.calcul(self.d, dict(calcul="apercu_duplication_boites", parametres=dict(
                boite=boite, nombre=1, nom="Copie", destinations=[adresse])))
        self.assertEqual(self.octets(), avant)

    def test_quantite_cree_des_objets_individuels_ou_aucun(self):
        ident = self.poser("schott", 1, 1, quantite=3)
        objets = api.etat(self.d)["objets_poses"]
        flacons = [o for o in objets.values() if o["nom"] == "schott"]
        self.assertEqual(len(flacons), 3)
        self.assertIn(ident, {o["id"] for o in flacons})
        self.assertEqual({(o["colonne"], o["rangee"], o["quantite"]) for o in flacons},
                         {(1, 1, 1), (2, 1, 1), (3, 1, 1)})
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.poser("bidon", 4, 3, quantite=2, tags=["Nouveau tag"])
        with self.assertRaises(Erreur):
            self.poser("bidon", 1, 2, quantite=4, tags=["Nouveau tag"])
        with self.assertRaises(Erreur):
            self.poser("schott", 4, 1, quantite=0)
        with self.assertRaises(Erreur):
            self.agir("modifier_objet_pose", id=ident, nom="schott", quantite=2)
        self.assertEqual(self.octets(), avant)

    def test_formats_catalogue_et_puits(self):
        cat = objets_poses.catalogue(self.etat().apres)
        self.assertEqual((cat["bidon"]["encombrement"]["largeur"],
                          cat["bidon"]["encombrement"]["profondeur"]), (2, 2))
        puits = objets_poses.positions_puits(cat["plaque-24"]["options"]["puits"])
        self.assertEqual((len(puits), puits[0], puits[-1]), (24, "A1", "D6"))
        # Un portoir se range comme une boîte : 5 × 16 trous, 8 × 12 pour le PCR.
        trous = objets_poses.positions_objet(self.etat().apres, "portoir-ouvert")
        self.assertEqual((len(trous), trous[0], trous[-1]), (80, "A1", "E16"))
        self.assertEqual(len(objets_poses.positions_objet(self.etat().apres, "portoir-pcr")), 96)

    def test_portoir_pose_vide_et_rangement_des_tubes(self):
        ident = self.poser("portoir-ouvert", 1, 1)
        self.assertEqual(api.etat(self.d)["objets_poses"][ident]["champs"], {})
        self.agir("modifier_objet_pose", id=ident, nom="Portoir", quantite=1, champs={"puits": {"A1": "ARN J3", "E16": "ADN"}})
        self.assertEqual(api.etat(self.d)["objets_poses"][ident]["champs"]["puits"]["E16"], "ADN")
        with self.assertRaises(Erreur):
            self.agir("modifier_objet_pose", id=ident, nom="Portoir", quantite=1, champs={"puits": {"F1": "hors grille"}})


class Empilement(ObjetsPoses):
    def test_empiler_sur_un_objet(self):
        dessous = self.poser("carton", 1, 1)
        self.assertGreater(api.etat(self.d)["plateaux_objets"][f"{self.app}:1"]["niveaux"], 1)
        with self.assertRaises(Erreur):
            self.poser("carton", 3, 3, niveau=1)  # rien dessous : suspendu dans le vide
        dessus = self.poser("carton", 1, 1, niveau=1)
        self.assertEqual(api.etat(self.d)["objets_poses"][dessus]["champs"]["niveau"], 1)
        # Déplacer le dessous emporte ce qui repose dessus : la pile part entière.
        self.agir("deplacer_objet_pose", id=dessous, appareil=self.app, plateau=2, colonne=1, rangee=1)
        poses = api.etat(self.d)["objets_poses"]
        self.assertEqual((poses[dessus]["plateau"], poses[dessus]["colonne"], poses[dessus]["champs"]["niveau"]), (2, 1, 1))
        self.agir("deplacer_objet_pose", id=dessus, appareil=self.app, plateau=1, colonne=3, rangee=1)
        self.assertNotIn("niveau", api.etat(self.d)["objets_poses"][dessus]["champs"])
