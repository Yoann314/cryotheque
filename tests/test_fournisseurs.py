"""Lien du fournisseur : rangé avec les modèles de l'équipe, une adresse web et rien d'autre."""

from programme import api, metier
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base


class Fournisseurs(Base):
    def liens(self):
        return api.etat(self.d)["configuration"]["liens_fournisseurs"]

    def test_enregistrer_changer_retirer(self):
        app = api.etat(self.d)["appareils"][0]["id"]
        for quoi in ("boite:GB01", "tube:TT01", f"appareil:{app}", "modele:MT01", "objet:falcon-50"):
            if quoi.startswith("objet:"):
                quoi = "objet:" + next(iter(api.etat(self.d)["catalogue_objets"]))
            with self.subTest(quoi):
                appliquer(self, "modifier_lien_fournisseur", quoi=quoi, lien="www.exemple.com/article?ref=12")
                self.assertEqual(self.liens()[quoi], "https://www.exemple.com/article?ref=12")
        appliquer(self, "modifier_lien_fournisseur", quoi="boite:GB01", lien="")
        self.assertNotIn("boite:GB01", self.liens())
        self.assertIn("tube:TT01", self.liens())

    def test_un_modele_cree_avec_son_lien_puis_supprime(self):
        appliquer(self, "ajouter_gabarit_boite", nom_fr="Boîte test", genre="grille", lignes=5, colonnes=5, lien="https://a.exemple.com")
        etat = api.etat(self.d)
        ident = next(g["id"] for g in etat["configuration"]["gabarits_boites"] if g["nom"] == "Boîte test")
        self.assertEqual(self.liens()[f"boite:{ident}"], "https://a.exemple.com")
        appliquer(self, "supprimer_gabarit_boite", gabarit=ident)
        self.assertNotIn(f"boite:{ident}", self.liens())
        appliquer(self, "ajouter_gabarit_rack", nom="Rack test", tiroirs=2, places=3, lien="https://b.exemple.com/r")
        self.assertIn("https://b.exemple.com/r", self.liens().values())

    def test_inventaire_ecrit_avant_les_liens(self):
        """Un réglage apparu avec une mise à jour ne s'annonce pas comme une saisie faite dans Excel."""
        from programme import lecture
        apres = metier.photo_config(lecture.lire(self.d).inv)
        avant = {**apres, "inventaire": {k: v for k, v in apres["inventaire"].items() if k != "liens_fournisseurs"}}
        self.assertEqual(metier.differences_configuration(avant, apres), [])
        self.assertTrue(metier.differences_configuration({**apres, "inventaire": {**apres["inventaire"], "nom": "Autre"}}, apres))

    def test_seulement_des_adresses_web(self):
        for lien in ("javascript:alert(1)", "file:///etc/passwd", "https://moi:secret@exemple.com", "https://exemple.com/a b", "https://localhost"):
            with self.subTest(lien), self.assertRaises(Erreur):
                appliquer(self, "modifier_lien_fournisseur", quoi="boite:GB01", lien=lien)
        with self.assertRaises(Erreur):
            appliquer(self, "modifier_lien_fournisseur", quoi="boite:GB99", lien="https://exemple.com")
        self.assertEqual(self.liens(), {})
