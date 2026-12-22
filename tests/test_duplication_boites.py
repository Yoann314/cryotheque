"""Y21 : duplication guidée, destinations explicites et refus des conflits."""

from pathlib import Path

from programme import api, metier
from programme.erreurs import Erreur
from tests.test_socle import Base


class DuplicationBoites(Base):
    def libres(self, nombre):
        return [(appareil, cle, metier.adresse_de(self.etat().apres, appareil.id, cle))
                for appareil, cle in metier.places_libres(self.etat().apres)[:nombre]]

    def apercu(self, destinations=None, nombre=2, nom="Copie {n}"):
        parametres = dict(boite="BX17", nombre=nombre, nom=nom)
        if destinations is not None:
            parametres["destinations"] = destinations
        return api.calcul(self.d, dict(calcul="apercu_duplication_boites", parametres=parametres))

    def dupliquer(self, destinations, apercu, nombre=2, nom="Copie {n}"):
        return api.agir(self.d, dict(action="dupliquer_boites", parametres=dict(boite="BX17", nombre=nombre,
                        nom=nom, destinations=destinations, empreinte=apercu["empreinte"]), appliquer=True), "test")

    def test_selection_manuelle_previsualisee_puis_enregistree_aux_places_choisies(self):
        cibles = self.libres(2)
        destinations = [c[2] for c in cibles]
        nombre_avant = len(self.etat().apres.boites)
        apercu = self.apercu(destinations)
        self.assertEqual([x["adresse"] for x in apercu["boites"]], destinations)
        self.assertEqual(len(self.etat().apres.boites), nombre_avant)

        resultat = self.dupliquer(destinations, apercu)
        self.assertTrue(resultat["applique"])
        nouvelles = [b for b in self.etat().apres.boites if b.contenu.startswith("Copie ")]
        self.assertEqual([(b.contenu, metier.adresse(self.etat().apres, b)) for b in nouvelles],
                         [("Copie 1", destinations[0]), ("Copie 2", destinations[1])])
        self.coherent()

    def test_place_devenue_occupee_est_signalee_sans_ecrasement(self):
        destination = self.libres(1)[0][2]
        apercu = self.apercu([destination], nombre=1)
        self.appliquer(lambda c: metier.ranger(c.inv, "Boîte concurrente", destination,
                                               ids_pris=c.ids_pris()) and None)
        avant = self.octets()
        with self.assertRaises(Erreur) as erreur:
            self.dupliquer([destination], apercu, nombre=1)
        self.assertEqual(erreur.exception.code, "PLACE_OCCUPEE")
        self.assertIn(destination, str(erreur.exception))
        self.assertEqual(self.octets(), avant)

    def test_destinations_dupliquees_ou_mal_formees_sont_refusees(self):
        destination = self.libres(1)[0][2]
        with self.assertRaises(Erreur) as erreur:
            self.apercu([destination, destination])
        self.assertEqual(erreur.exception.code, "USAGE")
        with self.assertRaises(Erreur) as erreur:
            self.apercu(["FIFI-999-999"], nombre=1)
        self.assertEqual(erreur.exception.code, "ADRESSE_INVALIDE")

    def test_selection_vide_ne_declenche_pas_le_placement_automatique(self):
        avant = self.octets()
        with self.assertRaises(Erreur):
            self.apercu([])
        with self.assertRaises(Erreur):
            self.dupliquer([], self.apercu())
        self.assertEqual(avant, self.octets())

    def test_placement_a_la_suite_choisit_les_places_libres_qui_suivent_la_source(self):
        # Contrôle Luna : « à la suite » = juste après la boîte d'origine, dans le même appareil
        # (auparavant : premières places libres de l'appareil, parfois à un autre étage).
        apercu = self.apercu(nombre=3)
        inv = self.etat().apres
        source = self.boite("BX17")
        app = inv.appareil(source.appareil)
        ordre = metier.places_existantes(inv)[app.id]
        rang_source = ordre.index(metier.cle_place(source))
        premier = [(app.id, cle) for cle in ordre[rang_source + 1:]
                   if not metier.occupant(inv, app.id, cle)][:3]
        adresses = [metier.adresse_de(inv, appareil, cle) for appareil, cle in premier]
        self.assertEqual([x["adresse"] for x in apercu["boites"]], adresses)

    def test_chaque_copie_porte_le_nom_choisi(self):
        noms = ["Vaccin 5", "Témoin"]
        parametres = dict(boite="BX17", nombre=2, noms=noms)
        apercu = api.calcul(self.d, dict(calcul="apercu_duplication_boites", parametres=parametres))
        api.agir(self.d, dict(action="dupliquer_boites", appliquer=True, parametres=dict(
            parametres, empreinte=apercu["empreinte"],
            destinations=[x["adresse"] for x in apercu["boites"]])), "test")
        inv = self.etat().apres
        for nom, prevue in zip(noms, apercu["boites"]):
            self.assertEqual([metier.adresse(inv, b) for b in inv.boites if b.contenu == nom], [prevue["adresse"]])

    def test_un_nom_vide_ou_manquant_est_refuse(self):
        avant = self.octets()
        for noms in (["Seule"], ["Une", "  "], "ab"):
            with self.subTest(noms=noms), self.assertRaises(Erreur):
                api.calcul(self.d, dict(calcul="apercu_duplication_boites",
                                        parametres=dict(boite="BX17", nombre=2, noms=noms)))
        self.assertEqual(avant, self.octets())

    def test_interface_propose_selection_apercu_annulation_et_placement_a_la_suite(self):
        source = (Path(__file__).parents[1] / "interface" / "app.js").read_text(encoding="utf-8")
        self.assertIn('ui.duplicationBoites', source)
        panneau = source.split("function panneauDuplicationBoites(b)", 1)[1].split("\n}\n", 1)[0]
        for texte in ('"Combien de copies ?"', '"Nom de la copie"', '"Choisir les places"', '"Créer la copie"'):
            self.assertIn(texte, panneau)
        self.assertIn("function annulerDuplicationBoites(", source)
        self.assertIn("parametres.destinations = [...duplication.destinations]", source)

    def test_reponse_tardive_ne_reactive_pas_une_duplication_annulee(self):
        source = (Path(__file__).parents[1] / "interface/app.js").read_text(encoding="utf-8")
        creation = source.split("async function creerBoitesDupliquees()", 1)[1].split("function panneauDuplicationBoites", 1)[0]
        garde = "if (ui.duplicationBoites !== duplication) return;"
        self.assertIn(garde, creation.split('await agir("dupliquer_boites"', 1)[1].split("if (resultat", 1)[0])
        self.assertIn(garde, creation.split("await charger();", 1)[1].split("retirerPlacesOccupees", 1)[0])
        retrait = source.split("function retirerPlacesOccupees(d)", 1)[1].split("function placesParTiroir", 1)[0]
        self.assertIn("plateau.occupees", retrait)


if __name__ == "__main__":
    import unittest
    unittest.main()
