"""J4 : assistant « Décris ton appareil », structure, gabarits, tags, types et champs."""

from openpyxl import load_workbook

from tests import aides
from programme import api, metier, stockage, structure
from programme.erreurs import Erreur

from .test_socle import Base


def appliquer(test, action, **parametres):
    return api.agir(test.d, dict(action=action, parametres=parametres, appliquer=True), "test")


class Assistant(Base):
    DESCRIPTION = dict(nom="ALASKA", type="vertical", temperature="-80 °C", piece="Salle 1",
                       etages=[dict(disposition="racks", racks=3, gabarit="GR03"),
                               dict(disposition="ouverte", places=4)],
                       dimensions=[60, 120, 75])

    def test_supprimer_salle_conserve_appareil_et_boites(self):
        appliquer(self, "creer_appareil", description=self.DESCRIPTION)
        appliquer(self, "ranger", contenu="Essai salle", ou="ALASKA-1-1-1-1")
        avant = {b.id for b in self.etat().apres.boites}
        appliquer(self, "supprimer_salle", ancien="Salle 1")
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ALASKA")
        self.assertEqual(app.piece, "")
        self.assertEqual({b.id for b in inv.boites}, avant)

    def test_creer_cuve_azote_et_ranger_un_portoir(self):
        description = dict(nom="AZOTE TEST", type="azote", temperature="-196 °C (azote)",
                           gabarit_boite="GB09", dimensions=[None, None, None],
                           etages=[dict(disposition="racks", racks=2, gabarit="GR08", tiroirs=2, places_tiroir=1)])
        ident = appliquer(self, "creer_appareil", description=description)["resultat"]
        etat = api.etat(self.d)
        cuve = next(a for a in etat["appareils"] if a["id"] == ident)
        self.assertEqual(cuve["genre"], "azote")
        self.assertEqual(len(cuve["racks"]), 1)
        self.assertEqual(cuve["places"], 2)
        appliquer(self, "ranger", contenu="Portoir A", ou="AZOTE TEST-1-1-1-1", gabarit="GB09")
        self.assertEqual(next(a for a in api.etat(self.d)["appareils"] if a["id"] == ident)["boites"], 1)

    def test_supprimer_gabarit_equipe(self):
        appliquer(self, "creer_appareil", description=self.DESCRIPTION)
        boite = appliquer(self, "ranger", contenu="Essai", ou="ALASKA-1-1-1-1",
                          format=dict(modele="Equipe", genre="grille", lignes=3, colonnes=5))["resultat"]
        ident = api.etat(self.d)["boites"][boite]["gabarit"]
        appliquer(self, "supprimer_gabarit_boite", gabarit=ident)
        etat = api.etat(self.d)
        self.assertNotIn(ident, [g["id"] for g in etat["configuration"]["gabarits_boites"]])
        self.assertEqual(len(etat["boites"][boite]["positions"]), 15)
        with self.assertRaises(Erreur):
            appliquer(self, "supprimer_gabarit_boite", gabarit="GB01")

    def test_portoir_personnalise_et_falcon_seul(self):
        inv = self.etat().apres
        with self.assertRaisesRegex(Erreur, "boîte"):
            api._gabarit_boite_demande(inv, dict(gabarit="GBF50"))
        ident = api._gabarit_boite_demande(inv, dict(format=dict(portoir=True, lignes=3, colonnes=5)))
        g = inv.g_boite(ident)
        self.assertEqual((g["lignes"], g["colonnes"], g["capacite"]), (3, 5, 15))
        self.assertEqual(set(g["types"]), set(inv.g_boite("GB16")["types"]))

    def test_canister_propose_des_boites_et_non_des_portoirs(self):
        description = dict(nom="Cuve de test", type="azote", temperature="-196 °C (azote)",
                           etages=[dict(disposition="racks", racks=1, gabarit="GR08", tiroirs=2, places_tiroir=1)])
        ident = appliquer(self, "creer_appareil", description=description)["resultat"]
        cuve = next(a for a in api.etat(self.d)["appareils"] if a["id"] == ident)
        self.assertEqual(cuve["gabarit_boite"], "GB01")
        case = cuve["blocs"][0]["lignes"][0]["groupes"][0][0]
        self.assertIn("GB01", case["compatibles"])
        self.assertFalse({"GB07", "GB08", "GB09", "GB16", "GBF50"} & set(case["compatibles"]))

    def test_creer_appareil_ecrit_son_classeur(self):
        r = appliquer(self, "creer_appareil", description=self.DESCRIPTION)
        self.assertTrue(r["applique"])
        inv = self.etat().apres
        app = next(a for a in inv.appareils if a.nom == "ALASKA")
        self.assertEqual(len([r for r in inv.racks if r.appareil == app.id]), 3)
        # 3 racks × 4 tiroirs × 4 places + 4 places ouvertes
        self.assertEqual(len(metier.places_existantes(inv)[app.id]), 3 * 16 + 4)
        self.assertEqual(aides.plans(self.d, "ALASKA").name, "ALASKA.xlsx")
        wb = load_workbook(aides.plans(self.d, "ALASKA"))
        self.assertEqual(wb["Plan"]["A1"].value.split()[0], "ALASKA")
        racks = [l for l in wb["Racks"].iter_rows(min_row=2, values_only=True) if l[1] == "ALASKA"]
        self.assertEqual(len(racks), 3)
        conf = load_workbook(self.d / "Configuration.xlsx")
        self.assertIn("ALASKA", [l[0] for l in conf["Appareils"].iter_rows(min_row=2, values_only=True)])
        # On peut ranger tout de suite dans le nouvel appareil, y compris sur l'étagère ouverte.
        appliquer(self, "ranger", contenu="Essai", ou="ALASKA-1-2-3-4")
        appliquer(self, "ranger", contenu="Sur l'étagère", ou="ALASKA-2-3")
        self.assertEqual(len([b for b in self.etat().apres.boites if b.appareil == app.id]), 2)
        self.assertTrue(any(l["champ"] == "appareils : création" for l in stockage.lire_journal(self.d)))

    def test_nom_en_double_ou_ambigu_refuse(self):
        for nom in ("fifi", "RIRI-2", "A:B"):
            with self.assertRaises(Erreur):
                appliquer(self, "creer_appareil", description=dict(self.DESCRIPTION, nom=nom))

    def test_apercu_ne_modifie_rien_et_verifie_les_dimensions(self):
        avant = self.octets()
        r = api.apercu_appareil(self.d, dict(self.DESCRIPTION, dimensions=[40, 60, 50]))
        self.assertEqual(self.octets(), avant)
        self.assertEqual(r["appareil"]["places"], 52)
        self.assertTrue(any("profondeur" in a for a in r["bilan"]["avertissements"]))
        self.assertTrue(any("largeur" in a for a in r["bilan"]["avertissements"]))
        self.assertIn("3 × 3", r["bilan"]["compatibles"])

    def test_dupliquer_puis_renommer(self):
        appliquer(self, "dupliquer_appareil", appareil="FIFI", nom="FIFI bis")
        inv = self.etat().apres
        a, b = (next(x for x in inv.appareils if x.nom == n) for n in ("FIFI", "FIFI bis"))
        self.assertEqual(len(metier.places_existantes(inv)[a.id]), len(metier.places_existantes(inv)[b.id]))
        self.assertFalse([x for x in inv.boites if x.appareil == b.id])
        appliquer(self, "modifier_appareil", appareil="FIFI bis", nom="RIRI")
        self.assertEqual({c.name for c in aides.tous_les_plans(self.d)}, {"FIFI.xlsx", "RIRI.xlsx"})
        self.assertFalse(list(self.d.glob("*/FIFI bis.xlsx")))
        self.assertFalse(self.etat().conflits)

    def test_renommer_un_appareil_garde_ses_boites(self):
        avant = {b.id for b in self.etat().apres.boites}
        appliquer(self, "modifier_appareil", appareil="FIFI", nom="FIFI 80")
        r = self.etat()
        self.assertFalse(r.conflits)
        self.assertEqual({b.id for b in r.apres.boites}, avant)
        self.assertTrue(self.adresse("BX17").startswith("FIFI 80-"))
        # Une saisie Excel après le renommage est toujours relue.
        self.taper_boites("BX17", "Contenu", "Relu après renommage")
        self.assertEqual(self.boite("BX17").contenu, "Relu après renommage")


class Structure(Base):
    def test_retirer_un_rack_occupe_est_refuse(self):
        inv = self.etat().apres
        b = inv.boites[0]
        rack = inv.rack_a(b.appareil, b.etage, b.rack)
        with self.assertRaises(Erreur) as e:
            appliquer(self, "retirer_rack", rack=rack.id)
        self.assertEqual(e.exception.code, "NON_VIDE")

    def test_retirer_un_rack_avec_ses_boites_puis_tout_restaurer(self):
        inv = self.etat().apres
        modele = next(b for b in inv.boites if b.rack)
        rack = inv.rack_a(modele.appareil, modele.etage, modele.rack)
        dedans = {b.id: metier.adresse(inv, b) for b in inv.boites
                  if (b.appareil, b.etage, b.rack) == (rack.appareil, rack.etage, rack.position)}
        presents = {t.id for t in inv.tubes if t.boite in dedans and t.statut == "present"}
        autres = {b.id for b in inv.boites} - set(dedans)
        appliquer(self, "retirer_rack", rack=rack.id, avec_contenu=True)
        inv = self.etat().apres
        self.assertNotIn(rack.id, [r.id for r in inv.racks])
        self.assertEqual({b.id for b in inv.boites}, autres)
        self.assertTrue(all(t.statut == "corbeille" for t in inv.tubes if t.id in presents))
        appliquer(self, "restaurer", id=rack.id, type_objet="rack")
        for ident in dedans:
            appliquer(self, "restaurer", id=ident, type_objet="boite")
        inv = self.etat().apres
        self.assertEqual({b.id: metier.adresse(inv, b) for b in inv.boites if b.id in dedans}, dedans)
        self.assertTrue(all(t.statut == "present" for t in inv.tubes if t.id in presents))

    def test_ajouter_puis_retirer_un_rack_vide(self):
        app = self.etat().apres.appareils[0]
        r = appliquer(self, "ajouter_rack", appareil=app.nom, etage=1, gabarit="GR01")
        rack = r["resultat"]
        inv = self.etat().apres
        self.assertIn(rack, [x.id for x in inv.racks])
        appliquer(self, "retirer_rack", rack=rack)
        inv = self.etat().apres
        self.assertNotIn(rack, [x.id for x in inv.racks])
        wb = load_workbook(aides.plans(self.d))
        self.assertNotIn(rack, [l[-1] for l in wb["Racks"].iter_rows(min_row=2, values_only=True)])
        conf = load_workbook(self.d / "Configuration.xlsx")
        self.assertNotIn(rack, [l[2] for l in conf["Structure"].iter_rows(min_row=2, values_only=True)])

    def test_supprimer_un_appareil_plein_puis_le_restaurer(self):
        inv = self.etat().apres
        app = next(a for a in inv.appareils if any(b.appareil == a.id for b in inv.boites))
        boites = {b.id: metier.adresse(inv, b) for b in inv.boites if b.appareil == app.id}
        tubes = {t.id: t.statut for t in inv.tubes if t.boite in boites}
        self.assertTrue(boites and tubes)
        with self.assertRaises(Erreur):
            appliquer(self, "archiver_appareil", appareil=app.id)
        appliquer(self, "archiver_appareil", appareil=app.id, avec_contenu=True)
        inv = self.etat().apres
        self.assertNotIn(app.id, [a.id for a in inv.appareils])
        self.assertFalse([b for b in inv.boites if b.id in boites])
        self.assertTrue(all(t.statut == "corbeille" for t in inv.tubes if t.id in tubes))
        appliquer(self, "restaurer", id=app.id, type_objet="appareil")
        inv = self.etat().apres
        self.assertEqual({b.id: metier.adresse(inv, b) for b in inv.boites if b.id in boites}, boites)
        self.assertEqual({t.id: t.statut for t in inv.tubes if t.id in tubes}, tubes)
        self.assertFalse({l["objet"] for l in api.etat(self.d)["corbeille"]} & {app.id, *boites})

    def test_restaurer_une_paillasse_de_plus_de_quarante_cases(self):
        ident = appliquer(self, "creer_appareil", description=dict(
            nom="GRANDE", type="paillasse", allure="paillasse", temperature="ambiante",
            etages=[dict(disposition="ouverte", places=133, colonnes_plateau=19, rangees_plateau=7)]))["resultat"]
        appliquer(self, "archiver_appareil", appareil=ident)
        appliquer(self, "restaurer", id=ident, type_objet="appareil")
        self.assertEqual([e.capacite for e in self.etat().apres.etages if e.appareil == ident], [133])

    def test_le_labo_reste_lisible_quand_un_tube_prete_part_avec_son_appareil(self):
        inv = self.etat().apres
        tube = next(t for t in inv.tubes if t.statut == "present" and not metier.emprunt_actif(inv, t.id))
        adresse = inv.adresse_tube(tube)
        pret = appliquer(self, "emprunter", objet=tube.id, emprunteur="Alice Martin")["resultat"]
        for app in list(self.etat().apres.appareils):
            appliquer(self, "archiver_appareil", appareil=app.id, avec_contenu=True)
        etat = api.etat(self.d)
        self.assertEqual((etat["appareils"], etat["boites"]), ([], {}))
        self.assertEqual(next(e["adresse"] for e in etat["emprunts"] if e["id"] == pret), adresse)

    def test_une_ancienne_boite_vide_prend_un_format_a_grille(self):
        inv = self.etat().apres
        boite = metier.trouver_boite(inv, next(t.boite for t in inv.tubes if t.boite))
        boite.gabarit = "GB08"
        with self.assertRaises(Erreur):   # ses tubes n'ont pas de coordonnées dans une grille
            metier.apercu_changement_format_boite(inv, boite.id, "GB01")
        inv.tubes = [t for t in inv.tubes if t.boite != boite.id]
        self.assertTrue(metier.apercu_changement_format_boite(inv, boite.id, "GB01")["empreinte"])

    def test_ajouter_un_rack_a_une_place_vide(self):
        inv = self.etat().apres
        vide = next(r for r in inv.racks if not any((b.appareil, b.etage, b.rack) == (r.appareil, r.etage, r.position) for b in inv.boites)
                    and any(v is not r and (v.appareil, v.etage) == (r.appareil, r.etage) for v in inv.racks))
        appliquer(self, "retirer_rack", rack=vide.id)
        nouveau = appliquer(self, "ajouter_rack", appareil=vide.appareil, etage=vide.etage, position=vide.position)["resultat"]
        inv = self.etat().apres
        rack = next(r for r in inv.racks if r.id == nouveau)
        voisins = [r for r in inv.racks if (r.appareil, r.etage) == (vide.appareil, vide.etage) and r is not rack]
        self.assertEqual((rack.etage, rack.position), (vide.etage, vide.position))
        self.assertEqual(rack.gabarit, min(voisins, key=lambda r: abs(r.position - rack.position)).gabarit)
        with self.assertRaises(Erreur):
            appliquer(self, "ajouter_rack", appareil=vide.appareil, etage=vide.etage, position=vide.position)

    def test_retrecir_un_tiroir_ne_perd_aucune_boite(self):
        inv = self.etat().apres
        b = next(b for b in inv.boites if b.rack and b.place > 1)
        rack = inv.rack_a(b.appareil, b.etage, b.rack)
        with self.assertRaises(Erreur):
            appliquer(self, "changer_places", parent=rack.id, tiroir=b.tiroir, places=b.place - 1)
        appliquer(self, "changer_places", parent=rack.id, tiroir=b.tiroir, places=b.place + 1)
        self.assertEqual(self.boite(b.id).place, b.place)

    def test_gabarit_personnalise(self):
        g = appliquer(self, "ajouter_gabarit_rack", nom="6 × 2 maison", tiroirs=6, places=2, profondeur=30)["resultat"]
        inv = self.etat().apres
        self.assertEqual(inv.gabarits_racks[g]["tiroirs"], 6)
        self.assertEqual(inv.gabarits_racks[g]["profondeur"], 30)


class Tags(Base):
    def test_renommer_un_tag_partout(self):
        inv = self.etat().apres
        tag = next(t for t in inv.tags if any(t.nom in b.tags for b in inv.boites))
        porteuses = {b.id for b in inv.boites if tag.nom in b.tags}
        appliquer(self, "modifier_tag", tag=tag.nom, nom="Nouveau nom", couleur="#abcdef")
        inv = self.etat().apres
        self.assertEqual({b.id for b in inv.boites if "Nouveau nom" in b.tags}, porteuses)
        self.assertFalse([b for b in inv.boites if tag.nom in b.tags])
        self.assertEqual(metier.tag_connu(inv, "Nouveau nom").couleur, "#ABCDEF")
        self.assertFalse(self.etat().conflits)

    def test_preparer_un_tag_avant_de_le_poser(self):
        appliquer(self, "ajouter_tag", nom="LOULOU", categorie="Personne", couleur="#123456", synonymes="LOU")
        tag = metier.tag_connu(self.etat().apres, "LOULOU")
        self.assertEqual(("Personne", "#123456", "LOU"), (tag.categorie, tag.couleur, tag.synonymes))
        # Ni doublon, même par un synonyme, ni virgule : la virgule sépare les tags dans Excel.
        for nom in ("loulou", "LOU", "un, deux", " "):
            with self.assertRaises(Erreur):
                appliquer(self, "ajouter_tag", nom=nom)

    def test_fusionner_deux_tags(self):
        inv = self.etat().apres
        a, b = inv.tags[0].nom, inv.tags[1].nom
        appliquer(self, "fusionner_tags", garder=a, absorber=b)
        inv = self.etat().apres
        self.assertIsNone(next((t for t in inv.tags if t.nom == b), None))
        self.assertIs(metier.tag_connu(inv, b), metier.tag_connu(inv, a))  # devenu synonyme
        conf = load_workbook(self.d / "Configuration.xlsx")
        self.assertNotIn(b, [l[0] for l in conf["Tags"].iter_rows(min_row=2, values_only=True)])

    def test_archiver_et_categorie(self):
        nom = self.etat().apres.tags[0].nom
        appliquer(self, "ajouter_categorie", nom="Cohorte", icone="🐭")
        appliquer(self, "modifier_tag", tag=nom, categorie="Cohorte", etat="archive")
        inv = self.etat().apres
        t = metier.tag_connu(inv, nom)
        self.assertEqual((t.categorie, t.etat), ("Cohorte", "archive"))
        self.assertIn("Cohorte", [c["nom"] for c in inv.categories])


class Types(Base):
    def test_ajouter_un_type_et_un_champ_puis_le_remplir(self):
        appliquer(self, "ajouter_type", nom="Organoïde")
        cle = appliquer(self, "ajouter_champ", type="Organoïde", libelle="Jour de culture", genre="nombre")["resultat"]
        inv = self.etat().apres
        tube = next(t for t in inv.tubes if t.statut == "present")
        appliquer(self, "modifier_tube", tube=tube.id, type="Organoïde", champs={cle: "12"})
        inv = self.etat().apres
        t = metier.trouver_tube(inv, tube.id)
        self.assertEqual((t.type_echantillon, t.champs.get(cle)), ("Organoïde", "12"))
        entetes = [c.value for c in load_workbook(self.d / "Détails.xlsx")["Tubes"][1]]
        self.assertIn("Jour de culture", entetes)

    def test_masquer_un_champ_garde_les_valeurs(self):
        inv = self.etat().apres
        ty = next(t for t in inv.types if t["champs"])
        cle = ty["champs"][0]["cle"]
        appliquer(self, "modifier_champ", type=ty["nom"], cle=cle, visible=False)
        inv = self.etat().apres
        c = next(c for c in structure.trouver_type(inv, ty["nom"])["champs"] if c["cle"] == cle)
        self.assertFalse(c["visible"])
        self.assertEqual(len(structure.trouver_type(inv, ty["nom"])["champs"]), len(ty["champs"]))

    def test_deux_colonnes_de_meme_libelle_restent_distinctes(self):
        # Ancien format : « Lignée » (tissu animal) et « Lignée » (lignée cellulaire).
        def renommer(wb):
            ws = wb["Tubes"]
            for c in ws[1]:
                if c.value == "Lignée cellulaire":
                    c.value = "Lignée"
        self.excel("Détails.xlsx", renommer)
        tube = next(t for t in self.etat().apres.tubes if t.statut == "present")
        appliquer(self, "modifier_tube", tube=tube.id, champs={"lignee": "ELS 381"})
        t = metier.trouver_tube(self.etat().apres, tube.id)
        self.assertEqual(t.champs.get("lignee"), "ELS 381")
        self.assertNotIn("lignee_cellulaire", t.champs)

    def test_un_champ_nomme_comme_une_colonne_commune(self):
        appliquer(self, "ajouter_type", nom="Divers")
        cle = appliquer(self, "ajouter_champ", type="Divers", libelle="Notes")["resultat"]
        self.assertEqual(cle, "champ_notes")
