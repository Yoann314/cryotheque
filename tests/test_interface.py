"""J3 : opérations sur les tubes et échanges entre l'interface et le socle."""

import unittest

from openpyxl import load_workbook

from tests import aides
from modeles.generateur import demos
from programme import api
from programme import application
from programme import stockage
from programme.erreurs import Erreur

from tests.test_socle import Base


class Interface(Base):

    def faire(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "test")

    def refus(self, code, action, **parametres):
        avant = self.octets()
        with self.assertRaises(Erreur) as e:
            self.faire(action, **parametres)
        self.assertEqual(e.exception.code, code)
        self.assertEqual(self.octets(), avant)

    def test_cinq_boites_et_vingt_tubes(self):
        """Le critère de J3, passé par les mêmes appels que l'interface."""
        boites = [self.faire("ranger", contenu=f"Boîte {i}", ou=f"FIFI-1-4-1-{i}")["resultat"]
                  for i in range(1, 6)]
        noms = "\n".join(f"S{i:02d}" for i in range(1, 21))
        tubes = self.faire("ajouter_tubes", boite=boites[0], noms=noms, type="Tissu animal")["resultat"]
        self.assertEqual(len(tubes), 20)
        self.coherent()
        e = api.etat(self.d)
        self.assertEqual(e["boites"][boites[0]]["remplissage"], "20 / 81")
        self.assertEqual(e["tubes"][tubes[0]]["adresse"], "FIFI-1-4-1-1:A1")
        self.assertEqual(e["tubes"][tubes[-1]]["position"], "C2")
        ws = load_workbook(self.d / "Détails.xlsx")["Tubes"]
        self.assertEqual(sum(1 for l in ws.iter_rows(values_only=True) if "Tissu animal" in l and "S20" in l), 1)
        self.assertEqual([b["contenu"] for b in api.chercher(self.d, "S20")["boites"]], [])
        self.assertEqual(api.chercher(self.d, "S20")["tubes"][0]["boite"], boites[0])

    def test_couleur_de_bouchon_automatique_et_comme_precedent(self):
        couleurs = list(api.etat(self.d)["bouchons"])
        deja = sum(1 for t in api.etat(self.d)["tubes"].values() if t["boite"] == "BX17")
        ids = self.faire("ajouter_tubes", boite="BX17", noms="Auto 1\nAuto 2", bouchon="auto")["resultat"]
        tubes = api.etat(self.d)["tubes"]
        attendues = [couleurs[(deja + i) % len(couleurs)] for i in range(2)]
        self.assertEqual([tubes[i]["bouchon"] for i in ids], attendues)
        meme = self.faire("ajouter_tubes", boite="BX17", noms="Même couleur", bouchon="@precedent")["resultat"][0]
        self.assertEqual(api.etat(self.d)["tubes"][meme]["bouchon"], attendues[-1])
        self.coherent()

    def test_couleur_precedente_refusee_sans_reference(self):
        self.refus("USAGE", "ajouter_tubes", boite="BX17", noms="Aucun précédent", bouchon="@precedent")

    def test_couleur_boite_personnalisable_et_persistante(self):
        resultat = self.faire("modifier", boite="BX17", couleur="#1A2b3C")
        self.assertTrue(resultat["applique"])
        self.assertEqual(api.etat(self.d)["boites"]["BX17"]["couleur"], "#1A2B3C")
        ws = load_workbook(aides.plans(self.d))["Boîtes"]
        titres = [c.value for c in ws[1]]
        cellule = next(l[titres.index("Couleur de boîte")].value for l in ws.iter_rows(min_row=2)
                       if l[titres.index("ID")].value == "BX17")
        self.assertEqual(cellule, "#1A2B3C")

    def test_application_palette_avec_apercu_et_annulation(self):
        def couleurs():
            e = api.etat(self.d)
            return dict(
                boites={k: v["couleur"] for k, v in e["boites"].items()},
                tags={t["nom"]: t["couleur"] for t in e["tags"]},
                racks={r["id"]: r["couleur"] for a in e["appareils"] for r in a["racks"]},
                tubes={k: v["bouchon"] for k, v in e["tubes"].items()},
            )

        avant = couleurs()
        octets = self.octets()
        session = application.SessionAnnulation()
        demande = dict(action="appliquer_palette", parametres={"palette": "Sobre"})
        essai = api.agir_session(self.d, demande, "test", session)
        self.assertFalse(essai["applique"])
        self.assertTrue(essai["effets"])
        self.assertEqual(self.octets(), octets)

        resultat = api.agir_session(self.d, {**demande, "appliquer": True, "apercu": essai["apercu"]},
                                    "test", session)
        self.assertTrue(resultat["applique"])
        palette = {c["code"] for c in next(
            p for p in api.etat(self.d)["configuration"]["palettes"] if p["nom"] == "Sobre")["couleurs"]}
        applique = couleurs()
        self.assertTrue(set(applique["boites"].values()) <= palette)
        self.assertTrue(set(applique["tags"].values()) <= palette)
        self.assertTrue(set(applique["racks"].values()) <= palette)

        retour = api.agir_session(self.d, {"action": "annuler"}, "test", session)
        self.assertTrue(retour["effets"])
        retabli = api.agir_session(self.d, {"action": "annuler", "appliquer": True, "apercu": retour["apercu"]},
                                   "test", session)
        self.assertTrue(retabli["applique"])
        self.assertEqual(couleurs(), avant)

    def test_teintes_d_usine_rafraichies_sans_saisie_excel(self):
        """Un inventaire écrit avant la palette Cryotech ne demande pas de confirmer une « saisie Excel »."""
        from modeles.generateur import catalogue
        from programme import metier
        actuelle = {"palettes": {nom: dict(nom=nom, couleurs=[dict(fr=c[0], en=c[1], code=c[2]) for c in couleurs])
                                 for nom, couleurs in catalogue.PALETTES.items()}}
        ancienne = {"palettes": {nom: dict(p) for nom, p in actuelle["palettes"].items() if nom != "Cryotech"}}
        ancienne["palettes"]["Bouchons"]["couleurs"] = [
            {**c, "code": catalogue.ANCIENS_BOUCHONS.get(c["fr"], c["code"])}
            for c in ancienne["palettes"]["Bouchons"]["couleurs"]]
        self.assertEqual(metier.differences_configuration(ancienne, actuelle), [])
        ancienne["palettes"]["Bouchons"]["couleurs"][0]["code"] = "#654321"
        self.assertEqual([e["objet"] for e in metier.differences_configuration(ancienne, actuelle)], ["Bouchons"])

    def test_palettes_personnalisees_lues_et_conservees(self):
        initial = self.faire("ajouter_tubes", boite="BX17", noms="Tube de référence", bouchon="auto")["resultat"][0]

        def modifier(wb):
            ws = wb["Palettes"]
            for ligne in ws.iter_rows(min_row=2):
                if ligne[0].value == "Okabe-Ito" and ligne[1].value == 1:
                    ligne[2].value = "Ambre labo"
                    ligne[3].value = "#123456"
                elif ligne[0].value == "Bouchons" and ligne[1].value == 1:
                    ligne[2].value = "Ambre labo"
                    ligne[3].value = "#654321"
        self.excel("Configuration.xlsx", modifier)

        etat = api.etat(self.d)
        palettes = {p["nom"]: p["couleurs"] for p in etat["configuration"]["palettes"]}
        self.assertEqual(palettes["Okabe-Ito"][0], dict(nom="Ambre labo", code="#123456"))
        self.assertEqual(etat["bouchons"]["Ambre labo"], "#654321")

        effets = self.faire("modifier_tube", tube=initial, notes="Journaliser la palette")["effets"]
        self.assertTrue(any(e["objet"] == "Okabe-Ito" and e["champ"] == "palettes : couleurs" for e in effets))

        etat = api.etat(self.d)
        couleurs_bouchons = list(etat["bouchons"])
        nombre_tubes = sum(1 for t in etat["tubes"].values() if t["boite"] == "BX17")
        nb_tags = len(etat["configuration"]["tags"])
        nb_racks = sum(len(a["racks"]) for a in etat["appareils"])
        tube = self.faire("ajouter_tubes", boite="BX17", noms="Cap personnalisé", tags="Tag palette",
                          bouchon="auto")["resultat"][0]
        self.assertEqual(api.etat(self.d)["tubes"][tube]["bouchon"],
                         couleurs_bouchons[nombre_tubes % len(couleurs_bouchons)])
        etat = api.etat(self.d)
        couleur_visuelle = etat["configuration"]["palettes"][0]["couleurs"][nb_tags % len(palettes["Cryotech"])]
        self.assertEqual(next(t["couleur"] for t in etat["tags"] if t["nom"] == "Tag palette"),
                         couleur_visuelle["code"])
        rack = self.faire("ajouter_rack", appareil="FIFI", etage=1)["resultat"]
        rack_cree = next(r for r in api.etat(self.d)["appareils"][0]["racks"] if r["id"] == rack)
        self.assertEqual(rack_cree["couleur"], etat["configuration"]["palettes"][0]["couleurs"]
                         [nb_racks % len(etat["configuration"]["palettes"][0]["couleurs"])]
                         ["code"])
        self.faire("modifier_tube", tube=tube, notes="Conservation de la palette")
        etat = api.etat(self.d)
        palettes = {p["nom"]: p["couleurs"] for p in etat["configuration"]["palettes"]}
        self.assertEqual(palettes["Okabe-Ito"][0], dict(nom="Ambre labo", code="#123456"))
        self.assertEqual(etat["bouchons"]["Ambre labo"], "#654321")

    def test_modifier_deplacer_retirer_un_tube(self):
        self.faire("deplacer_tube", tube="TU42", boite="BX17", position="C3")
        self.faire("modifier_tube", tube="TU42", nom="Nouveau nom", notes="n", tags="Alice")
        self.coherent()
        t = api.etat(self.d)["tubes"]["TU42"]
        self.assertEqual((t["position"], t["nom"], t["notes"], t["tags"]), ("C3", "Nouveau nom", "n", ["Alice"]))
        self.faire("modifier_tube", tube="TU42", statut="corbeille")
        self.faire("ajouter_tubes", boite="BX17", noms="Remplaçant", position="C3")
        self.refus("PLACE_OCCUPEE", "modifier_tube", tube="TU42", statut="present")

    def test_positions_refusees(self):
        self.refus("PLACE_OCCUPEE", "ajouter_tubes", boite="BX17", noms="x", position="B7")
        self.refus("ADRESSE_INVALIDE", "ajouter_tubes", boite="BX17", noms="x", position="Z1")
        self.refus("PLACE_OCCUPEE", "deplacer_tube", tube="TU40", boite="BX17", position="B7")
        self.refus("PLACE_OCCUPEE", "ajouter_tubes", boite="BX17", noms="\n".join("x" * 90))

    def test_boite_sur_mesure_cree_puis_reutilise_son_format(self):
        format_ = dict(genre="grille", lignes=6, colonnes=8)
        premiere = self.faire("ranger", contenu="Sur mesure 1", ou="FIFI-1-4-1-1", format=format_)["resultat"]
        seconde = self.faire("ranger", contenu="Sur mesure 2", ou="FIFI-1-4-1-2", format=format_)["resultat"]
        e = api.etat(self.d)
        gabarit = e["boites"][premiere]["gabarit"]
        self.assertEqual(e["boites"][seconde]["gabarit"], gabarit)
        self.assertEqual(len(e["boites"][premiere]["positions"]), 48)
        noms = [g["nom"] for g in e["configuration"]["gabarits_boites"] if g["id"] == gabarit]
        self.assertEqual(noms, ["Grille 6×8 sur mesure"])
        libre = self.faire("ranger", contenu="Vrac", ou="FIFI-1-4-1-3",
                           format=dict(genre="libre", capacite=10))["resultat"]
        self.assertEqual(api.etat(self.d)["boites"][libre]["genre"], "libre")
        self.coherent()
        self.refus("FICHIERS_INVALIDES", "ranger", contenu="Trop grande", ou="FIFI-1-4-1-4",
                   format=dict(genre="grille", lignes=27, colonnes=2))

    def test_assistant_enregistre_un_gabarit_nommes_et_type(self):
        format_ = dict(genre="grille", lignes=6, colonnes=7, modele="Grille équipe")
        boite = self.faire("ranger", contenu="Échantillons", ou="FIFI-1-4-1-1",
                           format=format_, type_tube="TT02")["resultat"]
        etat = api.etat(self.d)
        ident = etat["boites"][boite]["gabarit"]
        modele = next(g for g in etat["configuration"]["gabarits_boites"] if g["id"] == ident)
        self.assertEqual((modele["nom"], modele["types_codes"]), ("Grille équipe", ["TT02"]))
        self.assertEqual(len(etat["boites"][boite]["positions"]), 42)
        self.refus("FICHIERS_INVALIDES", "ranger", contenu="Autre", ou="FIFI-1-4-1-2",
                   format=dict(genre="grille", lignes=2, colonnes=2, modele="Autre modèle"), type_tube="INCONNU")
        self.coherent()

    def etagere_ouverte(self):
        """Une boîte de Falcon (12 cm) n'entre pas dans un tiroir de rack : on la pose sur un étage ouvert."""
        self.faire("ajouter_etage", appareil="FIFI", disposition="ouverte", places=4)

    def test_assistant_restreint_un_format_existant(self):
        self.etagere_ouverte()
        boite = self.faire("ranger", contenu="Falcon", ou="premiere-libre",
                           gabarit="GB14", type_tube="TT04")["resultat"]
        etat = api.etat(self.d)
        self.assertEqual(etat["boites"][boite]["gabarit"], "GB14")
        self.refus("FICHIERS_INVALIDES", "ranger", contenu="Invalide", ou="FIFI-1-4-1-2",
                   gabarit="GB01", type_tube="INCONNU")

    def test_boites_a_lames_et_a_falcon_reconnues(self):
        """L'interface dessine ces boîtes à part : fentes pour les lames, berceaux pour les Falcon."""
        lames = self.faire("ranger", contenu="Coupes", ou="FIFI-1-4-1-1", gabarit="GB11")["resultat"]
        falcon = self.faire("ranger", contenu="Falcon", ou="FIFI-1-4-1-2", gabarit="GB10")["resultat"]
        self.etagere_ouverte()
        cinquante = self.faire("ranger", contenu="Coupes 50", ou="premiere-libre", gabarit="GB13")["resultat"]
        e = api.etat(self.d)["boites"]
        self.assertTrue(e[lames]["lames"])
        self.assertFalse(e[lames]["horizontal"])
        self.assertTrue(e[falcon]["horizontal"])
        self.assertFalse(e[falcon]["lames"])
        self.assertFalse(e["BX17"]["lames"])
        self.assertTrue(e[cinquante]["lames"])
        self.assertEqual(len(e[cinquante]["positions"]), 50)
        self.coherent()

    def test_boites_a_falcon_debout(self):
        """Falcon 15 mL en 5 × 5 et 50 mL en 4 × 4 : grilles repérées, signalées à la 3D."""
        self.etagere_ouverte()
        quinze = self.faire("ranger", contenu="Falcon 15", ou="premiere-libre", gabarit="GB14")["resultat"]
        cinquante = self.faire("ranger", contenu="Falcon 50", ou="premiere-libre", gabarit="GB15")["resultat"]
        self.faire("ajouter_tubes", boite=quinze, noms="Milieu A\nMilieu B", position="A1")
        e = api.etat(self.d)["boites"]
        self.assertEqual((e[quinze]["falcon"], len(e[quinze]["positions"])), ("15", 25))
        self.assertEqual((e[cinquante]["falcon"], len(e[cinquante]["positions"])), ("50", 16))
        self.assertFalse(e[quinze]["horizontal"])
        self.assertEqual(e["BX17"]["falcon"], "")
        self.assertEqual(sorted(t["position"] for t in api.etat(self.d)["tubes"].values() if t["boite"] == quinze),
                         ["A1", "A2"])
        self.coherent()

    def test_tube_deplace_dans_sa_boite_meme_si_le_format_ne_declare_pas_son_type(self):
        """Un tube d'un type non déclaré par le format change de position dans sa propre boîte."""
        def modifier(wb):
            ws = wb["Tubes"]
            titres = [c.value for c in ws[1]]
            for ligne in ws.iter_rows(min_row=2):
                if ligne[titres.index("ID")].value == "TU42":
                    ligne[titres.index("Type de tube")].value = "Tube 50 mL"
        self.excel("Détails.xlsx", modifier)
        self.assertEqual(api.etat(self.d)["tubes"]["TU42"]["type_tube"], "Tube 50 mL")
        self.refus("USAGE", "deplacer_tube", tube="TU42", boite="BX3", position="I9")
        self.faire("deplacer_tube", tube="TU42", boite="BX17", position="C3")
        self.assertEqual(api.etat(self.d)["tubes"]["TU42"]["position"], "C3")
        self.coherent()

    def test_types_avec_virgule_conserves_par_les_gabarits(self):
        """« Microtube 1,5 mL » contient une virgule : il ne doit pas disparaître des gabarits."""
        avant = next(g for g in api.etat(self.d)["configuration"]["gabarits_boites"] if g["id"] == "GB12")
        self.assertIn("Microtube 1,5 mL", avant["types"])
        self.assertIn("Tube 0,5 mL", avant["types"])
        self.faire("deplacer_tube", tube="TU42", boite="BX17", position="C3")
        apres = next(g for g in api.etat(self.d)["configuration"]["gabarits_boites"] if g["id"] == "GB12")
        self.assertEqual(apres["types"], avant["types"])

    def test_corbeille_de_boite(self):
        self.faire("retirer", boite="BX17")
        self.assertEqual([c["id"] for c in api.etat(self.d)["corbeille"]], ["BX17"])
        self.faire("restaurer", id="BX17")
        self.assertEqual(api.etat(self.d)["corbeille"], [])

    def test_suppression_definitive_boite_et_tubes_journalisee(self):
        avant = api.etat(self.d)
        tubes = {i for i, t in avant["tubes"].items() if t["boite"] == "BX17"}
        self.faire("retirer", boite="BX17")
        self.assertEqual(api.etat(self.d)["corbeille"][0]["tubes"], len(tubes))
        self.faire("supprimer_definitivement", type_objet="boite", objet="BX17")
        self.assertEqual(api.etat(self.d)["corbeille"], [])
        ws = load_workbook(self.d / "Détails.xlsx", data_only=True)["Tubes"]
        headers = [c.value for c in ws[1]]
        ids = {row[headers.index("ID")] for row in ws.iter_rows(min_row=2, values_only=True)}
        self.assertFalse(tubes & ids)
        self.assertTrue(any(l["objet"] == "BX17" and "supprimée définitivement" in l["apres"]
                            for l in stockage.lire_journal(self.d)))

    def test_suppression_definitive_tube_et_vidage_en_base(self):
        self.faire("modifier_tube", tube="TU42", statut="corbeille")
        self.faire("supprimer_definitivement", type_objet="tube", objet="TU42")
        self.assertNotIn("TU42", api.etat(self.d)["tubes"])
        ws = load_workbook(self.d / "Détails.xlsx", data_only=True)["Tubes"]
        headers = [c.value for c in ws[1]]
        self.assertNotIn("TU42", {row[headers.index("ID")] for row in ws.iter_rows(min_row=2, values_only=True)})

        self.faire("modifier_tube", tube="TU40", statut="corbeille")
        self.faire("retirer", boite="BX17")
        self.faire("vider_corbeille")
        etat = api.etat(self.d)
        self.assertEqual(etat["corbeille"], [])
        self.assertFalse(any(t["statut"] == "corbeille" for t in etat["tubes"].values()))

    def test_suppression_definitive_annulable_et_retablissable(self):
        session = application.SessionAnnulation()

        def action(nom, parametres):
            demande = {"action": nom, "parametres": parametres}
            essai = api.agir_session(self.d, demande, "test", session)
            return api.agir_session(self.d, {**demande, "appliquer": True, "apercu": essai["apercu"]},
                                    "test", session)

        action("retirer", {"boite": "BX17"})
        tubes = {i for i, t in api.etat(self.d)["tubes"].items() if t["boite"] == "BX17"}
        action("supprimer_definitivement", {"type_objet": "boite", "objet": "BX17"})
        self.assertFalse(tubes & set(api.etat(self.d)["tubes"]))

        retour = api.agir_session(self.d, {"action": "annuler"}, "test", session)
        api.agir_session(self.d, {"action": "annuler", "appliquer": True, "apercu": retour["apercu"]},
                         "test", session)
        self.assertIn("BX17", {x["id"] for x in api.etat(self.d)["corbeille"]})
        ws = load_workbook(self.d / "Détails.xlsx", data_only=True)["Tubes"]
        headers = [c.value for c in ws[1]]
        ids = {row[headers.index("ID")] for row in ws.iter_rows(min_row=2, values_only=True)}
        self.assertTrue(tubes <= ids)

        retablir = api.agir_session(self.d, {"action": "retablir"}, "test", session)
        api.agir_session(self.d, {"action": "retablir", "appliquer": True, "apercu": retablir["apercu"]},
                         "test", session)
        ws = load_workbook(self.d / "Détails.xlsx", data_only=True)["Tubes"]
        ids = {row[headers.index("ID")] for row in ws.iter_rows(min_row=2, values_only=True)}
        self.assertFalse(tubes & ids)

    def test_essai_sans_ecriture(self):
        avant = self.octets()
        r = api.agir(self.d, dict(action="ranger", parametres=dict(contenu="x", ou="FIFI-1-4-1-1")), "test")
        self.assertFalse(r["applique"])
        self.assertEqual(self.octets(), avant)


class EtatComplet(Base):
    jeu = staticmethod(demos.labo_fictif)

    def test_etat_de_tous_les_appareils(self):
        e = api.etat(self.d)
        self.assertEqual([a["nom"] for a in e["appareils"]], ["AURORE", "BORÉAL", "Paillasse B2"])
        palettes = {p["nom"]: p["couleurs"] for p in e["configuration"]["palettes"]}
        self.assertIn("Okabe-Ito", palettes)
        self.assertEqual(len(palettes["Okabe-Ito"]), 8)
        self.assertEqual(len(e["bouchons_proposes"]), 12)
        self.assertLessEqual(set(e["bouchons_proposes"]), set(e["bouchons"]))    # les autres : mêmes teintes, noms anglais
        placees = {p["boite"] for a in e["appareils"] for bloc in a["blocs"] for l in bloc["lignes"]
                   for g in l["groupes"] for p in g if p and p["boite"]}
        self.assertEqual(placees, set(e["boites"]))


del Base  # évite de rejouer ses tests ici

if __name__ == "__main__":
    unittest.main()
