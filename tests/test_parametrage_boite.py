"""Y20 : les réglages de boîte restent une seule écriture validée."""

from pathlib import Path
import re

from programme import api
from programme.erreurs import Erreur

from .test_socle import Base


class ParametrageBoite(Base):
    def format_demande(self, gabarit="GB01", lignes=9, colonnes=9, types=("TT01", "TT02", "TT03", "TT06")):
        return dict(boite="BX17", gabarit=gabarit, lignes=lignes, colonnes=colonnes, types=list(types))

    def apercu_format(self, **parametres):
        return api.calcul(self.d, dict(calcul="apercu_parametrage_boite",
                                       parametres=self.format_demande(**parametres)))

    def parametrer(self, **parametres):
        return api.agir(self.d, dict(action="parametrer_boite", parametres=parametres,
                                     appliquer=True), "test")

    def test_nom_couleur_et_format_sont_enregistres_ensemble(self):
        parametres = self.format_demande(lignes=8, colonnes=12, types=("TT01", "TT06"))
        apercu = api.calcul(self.d, dict(calcul="apercu_parametrage_boite", parametres=parametres))
        positions = {t.id: (t.ligne, t.colonne) for t in self.etat().apres.tubes if t.boite == "BX17"}
        resultat = self.parametrer(**(parametres | dict(contenu="RB1 réglée", couleur="#336699",
                                                       empreinte=apercu["empreinte"])))
        self.assertTrue(resultat["applique"])
        boite = self.boite("BX17")
        self.assertEqual((boite.contenu, boite.couleur), ("RB1 réglée", "#336699"))
        gabarit = self.etat().apres.g_boite(boite.gabarit)
        self.assertEqual((gabarit["lignes"], gabarit["colonnes"], set(gabarit["types"])),
                         (8, 12, {"TT01", "TT06"}))
        self.assertEqual({t.id: (t.ligne, t.colonne) for t in self.etat().apres.tubes if t.boite == "BX17"}, positions)

    def test_numerotation_et_heritage_d_une_boite_vide_sont_enregistres(self):
        """Sans tube à renommer, ces réglages étaient perdus sans message."""
        inv = self.etat().apres
        b = next(b for b in inv.boites if inv.g_boite(b.gabarit)["id"] == "GB01"
                 and not any(t.boite == b.id for t in inv.tubes))
        commun = dict(boite=b.id, contenu=b.contenu, gabarit="GB01", lignes=9, colonnes=9,
                      types=["TT01", "TT02", "TT03", "TT06"], empreinte="")
        for champ, valeur, attendu in (("notation_positions", "numerique", "numerique"),
                                       ("ordre_remplissage", "colonne", "colonne"),
                                       ("sauter_i", "oui", True), ("heriter_tags", "non", False)):
            with self.subTest(champ=champ):
                self.assertTrue(self.parametrer(**commun, **{champ: valeur})["applique"])
                self.assertEqual(getattr(self.boite(b.id), champ), attendu)

    def test_empreinte_perimee_ne_change_ni_nom_ni_couleur_ni_format(self):
        parametres = self.format_demande(lignes=8, colonnes=12, types=("TT01", "TT06"))
        with self.assertRaises(Erreur) as erreur:
            self.parametrer(**(parametres | dict(contenu="RB1 intacte", couleur="#123456",
                                                 empreinte="aperçu périmé")))
        self.assertEqual(erreur.exception.code, "SOURCE_MODIFIEE")
        self.assertEqual((self.boite("BX17").contenu, self.boite("BX17").couleur,
                          self.boite("BX17").gabarit), ("RB1", "", "GB01"))

    def test_nom_et_couleur_peuvent_etre_modifies_sans_changer_le_format(self):
        resultat = self.parametrer(**(self.format_demande() | dict(contenu="RB1 nommée", couleur="#663399")))
        self.assertTrue(resultat["applique"])
        boite = self.boite("BX17")
        self.assertEqual((boite.contenu, boite.couleur, boite.gabarit), ("RB1 nommée", "#663399", "GB01"))

    def test_nom_seul_et_dimensions_vides_conservent_le_format(self):
        for donnees in ({}, {"lignes": "", "colonnes": ""}):
            parametres = dict(boite="BX17", contenu="Nouvelle boîte", **donnees)
            apercu = api.calcul(self.d, dict(calcul="apercu_parametrage_boite", parametres=parametres))
            self.assertFalse(apercu["empreinte"])
            self.parametrer(**parametres)
            boite = self.boite("BX17")
            self.assertEqual((boite.contenu, boite.gabarit, boite.couleur), ("Nouvelle boîte", "GB01", ""))

    def test_type_incompatible_refuse_l_apercu(self):
        with self.assertRaises(Erreur) as erreur:
            self.apercu_format(lignes=8, colonnes=12, types=("TT02",))
        self.assertEqual(erreur.exception.code, "FORMAT_INCOMPATIBLE")


class PanneauParametrageBoite(Base):
    def test_panneau_regroupe_les_reglages_sans_anciens_blocs(self):
        source = (Path(__file__).parents[1] / "interface" / "app.js").read_text(encoding="utf-8")
        fiche = source.split("function ficheBoite(b) {", 1)[1].split("/** Rubrique repliable", 1)[0]
        # Refonte du panneau (contrôle Luna) : le paramétrage est l'onglet « Réglages » (reglagesBoite),
        # la duplication une carte ouverte par le bouton « Dupliquer ».
        self.assertIn("reglages: () => reglagesBoite(b)", fiche)
        self.assertIn('traduire("Dupliquer cette boîte")', fiche)
        for ancien in ("Remplir ou réorganiser", "Groupes de positions", "Emprunter cette boîte",
                       "Imprimer et exporter", "Changer le format de la boîte", "Modifier la boîte"):
            self.assertNotIn(ancien, fiche)
        parametres = fiche.split("function reglagesBoite(b) {", 1)[1]
        self.assertNotIn("Apercu", parametres)   # la boîte ouverte est déjà sous les yeux
        self.assertIn('h("details", { class: "parametrage-avance" }', parametres)   # le facultatif est replié

    def test_libelles_du_parametrage_sont_traduits_en_anglais(self):
        langues = (Path(__file__).parents[1] / "interface" / "langues.js").read_text(encoding="utf-8")
        for libelle in ("Paramétrage de la boîte", "Ajouter des boîtes identiques", "Lignes", "Colonnes",
                        "Types de tubes", "Enregistrer les réglages"):
            self.assertRegex(langues, rf'"{re.escape(libelle)}":\s*"[^"]+"')


if __name__ == "__main__":
    import unittest
    unittest.main()
