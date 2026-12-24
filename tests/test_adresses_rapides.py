import unittest
from openpyxl import Workbook

from modeles.generateur.demos import Fabrique, inventaire_vide
from modeles.generateur.ecriture import onglets_tubes_prevus, tous_onglets_tubes
from modeles.generateur.tubes import feuilles_tubes
from programme import metier, recherche


class AdressesRapides(unittest.TestCase):
    def test_noms_onglets_longueurs_et_collisions(self):
        inv, _ = inventaire_vide()
        fab = Fabrique(inv)
        for suffixe in (" A", " B"):
            appareil = fab.appareil_tiroirs("Congélateur au nom très long" + suffixe, "-20 °C", [1])
            boite = fab.boite(appareil, (None, None, 1, 1), "Essai", detaillee=True)
        noms = [titre for niveaux in tous_onglets_tubes(inv).values() for _, titre in niveaux]
        self.assertEqual(noms, ["Tubes tiroir 1"] * 2)      # un classeur par appareil
        nom = "Un étage au nom vraiment très long"
        a = fab.appareil_vertical("Vertical", "-80 °C", [dict(capacite=1, racks={1: "GR01"}) for _ in range(2)])
        for e in inv.etages:
            if e.appareil == a.id:
                e.nom = nom
                fab.boite(a, (e.numero, 1, 1, 1), "Essai", detaillee=True)
        noms = [titre for _, titre in tous_onglets_tubes(inv)[a.id]]
        self.assertEqual(len(set(n.casefold() for n in noms)), 2)
        self.assertTrue(all(len(n) <= 31 for n in noms))

    def test_le_nom_exact_arrive_en_premier(self):
        inv, _ = inventaire_vide()
        fab = Fabrique(inv)
        appareil = fab.appareil_tiroirs("Essai", "-20 °C", [6], gabarit_boite="GB03")
        noms = ["Stock du plasma 5", "Plasma 50", "Plasma 3", "Plasma 5"]
        boites = [fab.boite(appareil, (None, None, 1, n), nom) for n, nom in enumerate(noms, 1)]
        for n, nom in enumerate(["PL-5 bis", "x PL-5", "PL-5"], 1):
            fab.tube(boites[0], 1, n, nom, "Fictif")
        self.assertEqual([b["contenu"] for b in recherche.chercher(inv, "plasma 5")[0]][:3],
                         ["Plasma 5", "Plasma 50", "Stock du plasma 5"])
        self.assertEqual([t["nom"] for t in recherche.chercher(inv, "pl-5")[1]], ["PL-5", "PL-5 bis", "x PL-5"])
        self.assertEqual(recherche.chercher(inv, boites[2].id)[0][0]["id"], boites[2].id)

    def test_recherche_conserve_les_tags_herites_et_les_coupures(self):
        inv, _ = inventaire_vide()
        fab = Fabrique(inv)
        appareil = fab.appareil_tiroirs("Essai", "-20 °C", [2], gabarit_boite="GB03")
        appareil.tags = ["Projet"]
        boite = fab.boite(appareil, (None, None, 1, 1), "Essai")
        tube = fab.tube(boite, 1, 1, "Tube", "Fictif")
        self.assertIn(tube.id, {t["id"] for t in recherche.chercher(inv, tags=["Projet"])[1]})
        boite.heriter_tags = False
        self.assertNotIn(tube.id, {t["id"] for t in recherche.chercher(inv, tags=["Projet"])[1]})

    def test_tubes_dans_un_tiroir_sans_etage(self):
        inv, _ = inventaire_vide()
        fab = Fabrique(inv)
        appareil = fab.appareil_tiroirs("Essai", "-20 °C", [2], gabarit_boite="GB03")
        boite = fab.boite(appareil, (None, None, 1, 1), "Essai")
        tube = fab.tube(boite, 1, 1, "Tube", "Fictif")
        self.assertEqual(len(onglets_tubes_prevus(inv, appareil)), 1)
        titres, cases = feuilles_tubes(Workbook(), inv, appareil)
        self.assertEqual(titres, ["Tubes tiroir 1", "Liste des tubes"])
        self.assertIn(tube.id, {c["tube"] for c in cases})

    def test_numerotation_numerique_dans_tous_les_ordres(self):
        inv, _ = inventaire_vide()
        fab = Fabrique(inv)
        appareil = fab.appareil_tiroirs("Essai", "-80 °C", [1], gabarit_boite="GB03")
        boite = fab.boite(appareil, (None, None, 1, 1), "Essai")
        boite.notation_positions = "numerique"
        for ordre in ("ligne", "colonne", "serpentin"):
            boite.ordre_remplissage = ordre
            for numero, (ligne, colonne) in enumerate(metier.positions_boite(inv, boite), 1):
                self.assertEqual(metier.texte_position(inv, boite.gabarit, ligne, colonne, boite), str(numero))
            self.assertEqual(metier.texte_position(inv, boite.gabarit, 0, 1, boite), "")
            self.assertEqual(metier.texte_position(inv, boite.gabarit, 6, 1, boite), "")
