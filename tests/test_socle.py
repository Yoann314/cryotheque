"""Socle (J2) : opérations, relecture d'Excel, conflits, verrous, reprise.

Chaque test travaille sur un inventaire neuf dans un dossier temporaire.
"""

import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

from tests import aides
from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, metier, recherche, stockage
from programme.cli import main
from programme.erreurs import Erreur


class Base(unittest.TestCase):
    jeu = staticmethod(demos.exemple_fifi)

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="cryo-socle-"))
        inv, details = self.jeu()
        ecrire_inventaire(inv, self.d, **details)

    # --- aides ---------------------------------------------------------------
    def etat(self):
        return application.consulter(self.d)[1]

    def boite(self, ident):
        return next(b for b in self.etat().apres.boites if b.id == ident)

    def adresse(self, ident):
        r = self.etat()
        return metier.adresse(r.apres, next(b for b in r.apres.boites if b.id == ident))

    def appliquer(self, op=None, **kw):
        return application.executer(self.d, op, appliquer=True, auteur="test", **kw)

    def octets(self):
        return aides.octets(self.d)

    def plans(self, appareil=None):
        return aides.plans(self.d, appareil)

    def excel(self, nom, modification):
        """Simule une personne qui modifie un classeur dans Excel."""
        wb = load_workbook(self.d / nom)
        modification(wb)
        wb.save(self.d / nom)

    def case(self, adresse):
        """(onglet, cellule) de la case du plan pour une adresse."""
        return aides.case(self.d, adresse)[1:]

    def taper_plan(self, adresse, valeur):
        onglet, cellule = self.case(adresse)
        self.excel(self.plans(), lambda wb: wb[onglet].__setitem__(cellule, valeur))

    def taper_boites(self, ident, colonne, valeur):
        def f(wb):
            ws = wb["Boîtes"]
            titres = [c.value for c in ws[1]]
            for ligne in ws.iter_rows(min_row=2):
                if ligne[titres.index("ID")].value == ident:
                    ligne[titres.index(colonne)].value = valeur
        self.excel(self.plans(), f)

    def conflits(self):
        return [c["type"] for c in self.etat().conflits]

    def coherent(self):
        r = self.etat()
        self.assertEqual(r.conflits, [])
        self.assertEqual(r.changements, [])


class Operations(Base):

    def test_inventaire_neuf_coherent(self):
        self.coherent()

    def test_essai_a_blanc_ne_modifie_rien(self):
        avant = self.octets()
        r = application.executer(self.d, lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None)
        self.assertFalse(r["applique"])
        self.assertTrue(r["effets"])
        self.assertEqual(self.octets(), avant)
        self.assertFalse((self.d / stockage.NOM_VERROU).exists())

    def test_deplacement_du_cas_commun(self):
        """Architecture : BX17 passe de FIFI-2-3-1-4 à FIFI-2-4-1-2, B7 reste B7."""
        r = self.appliquer(lambda c: metier.deplacer(c.inv, "FIFI-2-3-1-4", "FIFI-2-4-1-2") and None)
        self.assertTrue(r["applique"])
        self.coherent()
        self.assertEqual(self.adresse("BX17"), "FIFI-2-4-1-2")
        inv = self.etat().apres
        self.assertEqual(inv.tags_herites_boite(self.boite("BX17")), ["Équipe B"])
        det = load_workbook(self.d / "Détails.xlsx")["Tubes"]
        titres = [c.value for c in det[1]]
        tube = next(dict(zip(titres, l)) for l in det.iter_rows(min_row=2, values_only=True)
                    if "TU42" in l)
        self.assertEqual(tube["Adresse"], "FIFI-2-4-1-2:B7")
        self.assertEqual(tube["Tags hérités"], "Équipe B, LEC2")
        onglet, cellule = self.case("FIFI-2-4-1-2")
        self.assertEqual(load_workbook(self.plans())[onglet][cellule].value, "RB1")
        journal = stockage.lire_journal(self.d)
        self.assertTrue(any(l["objet"] == "TU42" and l["apres"] == "FIFI-2-4-1-2:B7" for l in journal))
        self.assertEqual(len(list((self.d / "historique" / "sauvegardes").glob("*_OP-*"))), 1)

    def test_ranger_taguer_chercher(self):
        self.appliquer(lambda c: metier.ranger(c.inv, "Cerveaux PFA", "FIFI-1-3-1-1", ["alice"],
                                               c.ids_pris()) and None)
        self.appliquer(lambda c: metier.taguer(c.inv, ["FIFI-1-3-1-1"], ["Cohorte 3"]) and None)
        self.coherent()
        inv = self.etat().apres
        boites, _ = recherche.chercher(inv, "cervaux @Alice")  # faute de frappe et tag
        self.assertEqual([b["contenu"] for b in boites], ["Cerveaux PFA"])
        self.assertEqual(boites[0]["tags"], ["Alice", "Cohorte 3"])
        self.assertIsNotNone(metier.tag_connu(inv, "cohorte 3"))

    def test_place_occupee_et_adresse_impossible(self):
        for op, code in ((lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-3-1-5"), "PLACE_OCCUPEE"),
                         (lambda c: metier.deplacer(c.inv, "BX17", "FIFI-9-1-1-1"), "ADRESSE_INVALIDE"),
                         (lambda c: metier.deplacer(c.inv, "BX999", "FIFI-1-1-1-3"), "INTROUVABLE")):
            with self.assertRaises(Erreur) as e:
                self.appliquer(op)
            self.assertEqual(e.exception.code, code)

    def test_echange(self):
        self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-3-1-5", echanger=True) and None)
        self.coherent()
        self.assertEqual(self.adresse("BX17"), "FIFI-2-3-1-5")

    def test_corbeille_et_restauration(self):
        self.appliquer(lambda c: c.retirer("BX17") and None)
        self.coherent()
        inv = self.etat().apres
        self.assertNotIn("BX17", [b.id for b in inv.boites])
        self.assertEqual({t.statut for t in inv.tubes}, {"corbeille"})
        # Un nouvel ID ne réutilise jamais celui d'une boîte retirée.
        r = self.appliquer(lambda c: metier.ranger(c.inv, "X", "premiere-libre", ids_pris=c.ids_pris()).id)
        self.assertNotEqual(r["resultat"], "BX17")
        self.appliquer(lambda c: c.restaurer("BX17") and None)
        self.coherent()
        self.assertEqual(self.adresse("BX17"), "FIFI-2-3-1-4")
        self.assertEqual({t.statut for t in self.etat().apres.tubes}, {"present"})

    def test_colonne_ajoutee_par_l_utilisateur_conservee(self):
        def ajouter(wb):
            ws = wb["Boîtes"]
            col = ws.max_column + 1
            ws.cell(row=1, column=col, value="Ma colonne")
            ids = [c.value for c in ws[1]].index("ID")
            for ligne in ws.iter_rows(min_row=2):
                if ligne[ids].value == "BX17":
                    ws.cell(row=ligne[0].row, column=col, value="note perso")
            wb.create_sheet("Calculs")["A1"] = 3
        self.d = aides.ancien(tempfile.mkdtemp(prefix="cryo-ancien-"))
        self.excel(self.plans(), ajouter)
        self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None)
        lignes = application.consulter(self.d)[0].a_verifier
        self.assertEqual([(l["objet"], l["valeur"]) for l in lignes[-2:]], [("BX17", "Ma colonne : note perso"), (None, "Calculs")])


class SaisiesExcel(Base):

    def test_modification_dans_le_plan(self):
        self.taper_plan("FIFI-2-3-1-4", "RB1 bis")
        self.assertEqual([e["champ"] for e in self.etat().changements], ["contenu"])
        self.appliquer()
        self.coherent()
        self.assertEqual(self.boite("BX17").contenu, "RB1 bis")
        self.assertEqual(stockage.lire_journal(self.d)[-1]["origine"], "Excel")

    def test_modification_dans_l_onglet_boites(self):
        self.taper_boites("BX17", "Contenu", "RB1 ter")
        self.taper_boites("BX17", "Tags", "LEC2, Bruno")
        onglet, cellule = self.case("FIFI-2-3-1-4")
        dessous = cellule.rstrip("0123456789") + str(int(cellule.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) + 1)
        # Sans témoin de la dernière écriture, un ancien inventaire ne sait pas lequel des deux a changé.
        ref = aides.reference(self.plans(), onglet, dessous)
        self.appliquer(resolutions={ref: "tableau"} if self.conflits() else None)
        self.coherent()
        self.assertEqual(self.boite("BX17").contenu, "RB1 ter")
        self.assertEqual(self.boite("BX17").tags, ["LEC2", "Bruno"])
        onglet, cellule = self.case("FIFI-2-3-1-4")
        self.assertEqual(load_workbook(self.plans())[onglet][cellule].value, "RB1 ter")

    def test_conflit_jamais_tranche_seul(self):
        self.taper_plan("FIFI-2-3-1-4", "RB2")
        self.taper_boites("BX17", "Contenu", "RB3")
        self.assertEqual(self.conflits(), ["CONTENU"])
        avant = self.octets()
        with self.assertRaises(Erreur) as e:
            self.appliquer(lambda c: metier.taguer(c.inv, ["BX17"], ["Alice"]) and None)
        self.assertEqual(e.exception.code, "CONFLIT")
        self.assertEqual(self.octets(), avant)
        self.appliquer(resolutions={"BX17": "plan"})
        self.coherent()
        self.assertEqual(self.boite("BX17").contenu, "RB2")

    def test_case_videe_ne_supprime_pas(self):
        self.taper_plan("FIFI-2-3-1-4", None)
        self.assertEqual(self.conflits(), ["CASE_VIDEE"])
        self.appliquer(resolutions={"FIFI-2-3-1-4": "restaurer"})
        self.coherent()
        self.assertEqual(self.boite("BX17").contenu, "RB1")

    def test_ligne_disparue(self):
        def supprimer(wb):
            ws = wb["Boîtes"]
            ids = [c.value for c in ws[1]].index("ID")
            n = next(l[0].row for l in ws.iter_rows(min_row=2) if l[ids].value == "BX17")
            ws.delete_rows(n)
        self.excel(self.plans(), supprimer)
        self.assertEqual(self.conflits(), ["LIGNE_DISPARUE"])
        self.appliquer(resolutions={"BX17": "retirer"})
        self.coherent()
        self.appliquer(lambda c: c.restaurer("BX17") and None)
        self.assertEqual(self.adresse("BX17"), "FIFI-2-3-1-4")

    def test_nouvelle_case_et_nouvelle_ligne(self):
        self.taper_plan("FIFI-1-4-1-1", "Boîte notée au plan")

        def ligne(wb):
            ws = wb["Boîtes"]
            titres = [c.value for c in ws[1]]
            n = ws.max_row + 1
            for k, v in dict(Appareil="fifi", Étage=1, Rack=4, Tiroir=2, Place=1,
                             Contenu="Boîte notée au tableau", Tags="Zoé").items():
                ws.cell(row=n, column=titres.index(k) + 1, value=v)
        self.excel(self.plans(), ligne)
        r = self.etat()
        self.assertEqual(r.conflits, [])
        self.assertTrue(any("Zoé" in a for a in r.avertissements))
        self.appliquer()
        self.coherent()
        contenus = [b.contenu for b in self.etat().apres.boites]
        self.assertIn("Boîte notée au plan", contenus)
        self.assertEqual(contenus.count("Boîte notée au tableau"), 1)
        ws = load_workbook(self.plans())["Boîtes"]
        self.assertEqual(sum("Boîte notée au tableau" in l for l in ws.iter_rows(values_only=True)), 1)

    def test_deux_boites_a_la_meme_place(self):
        self.taper_boites("BX17", "Place", 5)
        self.assertIn("PLACE_OCCUPEE", self.conflits())

    def test_tags_saisis_sous_la_boite_sur_le_plan(self):
        self.appliquer(lambda c: metier.taguer(c.inv, ["BX17"], ["Alice"]) and None)
        onglet, cellule = self.case("FIFI-2-3-1-4")
        dessous = cellule.rstrip("0123456789") + str(int(cellule.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) + 1)
        wb = load_workbook(self.plans())
        self.assertFalse(wb[onglet][dessous].protection.locked)
        self.excel(self.plans(), lambda wb: wb[onglet].__setitem__(dessous, "Alice · Projet bleu"))
        self.assertEqual(self.conflits(), [])
        self.appliquer()
        self.coherent()
        self.assertEqual(self.boite("BX17").tags, ["Alice", "Projet bleu"])

    def test_tags_plan_et_tableau_modifies_en_meme_temps(self):
        self.appliquer(lambda c: metier.taguer(c.inv, ["BX17"], ["Alice"]) and None)
        onglet, cellule = self.case("FIFI-2-3-1-4")
        dessous = cellule.rstrip("0123456789") + str(int(cellule.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) + 1)
        self.excel(self.plans(), lambda wb: wb[onglet].__setitem__(dessous, "Alice · Plan"))
        self.taper_boites("BX17", "Tags", "Alice, Tableau")
        self.assertIn("TAGS_PLAN", self.conflits())
        self.appliquer(resolutions={aides.reference(self.plans(), onglet, dessous): "plan"})
        self.coherent()
        self.assertEqual(self.boite("BX17").tags, ["Alice", "Plan"])


class SaisiesAncienFormat(SaisiesExcel):
    """Les mêmes saisies dans un inventaire d'avant : elles sont intégrées, puis les classeurs sont convertis."""

    def setUp(self):
        self.d = aides.ancien(tempfile.mkdtemp(prefix="cryo-ancien-"))


class VerrousEtReprise(Base):

    def deplacer(self, **kw):
        return self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None, **kw)

    def refus(self, code, **kw):
        avant = self.octets()
        with self.assertRaises(Erreur) as e:
            self.deplacer(**kw)
        self.assertEqual(e.exception.code, code)
        self.assertEqual(self.octets(), avant)

    def test_excel_ouvert(self):
        plan = self.plans()
        for marque in (plan.with_name(f"~${plan.name}"), self.d / ".~lock.Détails.xlsx#"):
            marque.write_text("")
            self.refus("EXCEL_OUVERT")
            marque.unlink()
        self.deplacer()

    def test_page_d_entree_ouverte_ne_bloque_rien(self):
        temoin = self.d / "~$Cryothèque.xlsx"
        temoin.write_text("")
        avant = (self.d / "Cryothèque.xlsx").read_bytes()
        r = self.deplacer()
        self.assertTrue(r["applique"])
        self.assertTrue(any("Cryothèque.xlsx" in a for a in r["avertissements"]))
        self.assertEqual((self.d / "Cryothèque.xlsx").read_bytes(), avant)

    def test_verrou_d_un_autre(self):
        with stockage.Verrou(self.d, "Alice"):
            self.refus("VERROUILLE")
            self.refus("VERROUILLE", reprendre_verrou=True)  # encore actif
        self.deplacer()

    def test_verrou_abandonne(self):
        verrou = self.d / stockage.NOM_VERROU
        verrou.write_text(json.dumps(dict(auteur="Alice", poste="pc", heure="hier", session="x")))
        vieux = time.time() - 3600
        os.utime(verrou, (vieux, vieux))
        self.refus("VERROUILLE")
        self.deplacer(reprendre_verrou=True)
        self.assertFalse(verrou.exists())

    def test_coupure_pendant_la_publication(self):
        vrai = os.replace
        appels = []

        def coupe(source, cible):
            if str(cible).endswith(".xlsx"):
                appels.append(cible)
                if len(appels) == 2:
                    raise OSError("serveur injoignable")
            return vrai(source, cible)

        with mock.patch("programme.stockage.os.replace", coupe), self.assertRaises(OSError):
            self.deplacer()
        with self.assertRaises(Erreur) as e:
            self.etat()
        self.assertEqual(e.exception.code, "REPRISE_REQUISE")
        self.assertIsNotNone(stockage.reparer(self.d))
        self.coherent()
        self.assertEqual(self.adresse("BX17"), "FIFI-2-4-1-2")
        cles = [(l["operation"], l["effet"]) for l in stockage.lire_journal(self.d)]
        self.assertEqual(len(cles), len(set(cles)))

    def test_apercu_perime(self):
        op = lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None
        apercu = application.executer(self.d, op)["apercu"]
        self.taper_plan("FIFI-1-1-1-1", "Sérums modifiés")
        self.refus("SOURCE_MODIFIEE", apercu=apercu)


class LaboComplet(Base):
    jeu = staticmethod(demos.labo_fictif)

    def test_trois_types_d_appareils(self):
        self.coherent()
        for appareil in ("AURORE", "BORÉAL", "Paillasse B2"):
            self.appliquer(lambda c, a=appareil: metier.ranger(
                c.inv, f"Nouvelle {a}", f"premiere-libre:{a}", ids_pris=c.ids_pris()) and None)
        self.coherent()
        self.assertEqual(len(recherche.chercher(self.etat().apres, "nouvelle")[0]), 3)


class Commande(Base):

    def lancer(self, *args):
        sortie, erreur = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur):
            code = main(["-d", str(self.d), *args])
        return code, sortie.getvalue(), erreur.getvalue()

    def test_parcours_complet(self):
        for args in (("chercher", "RB1"), ("ou", "FIFI-2-3-1-4"), ("ou", "FIFI-1-4-1-1"), ("plan", "fifi"),
                     ("libres", "--appareil", "FIFI"), ("stats",), ("verifier",), ("journal",)):
            code, sortie, erreur = self.lancer(*args)
            self.assertEqual(code, 0, f"{args} : {erreur}")
            self.assertTrue(sortie)
        code, sortie, _ = self.lancer("deplacer", "BX17", "--vers", "FIFI-2-4-1-2", "--json")
        apercu = json.loads(sortie)["apercu"]
        code, sortie, erreur = self.lancer("deplacer", "BX17", "--vers", "FIFI-2-4-1-2", "--appliquer",
                                           "--apercu", apercu, "--auteur", "claude")
        self.assertEqual(code, 0, erreur)
        for args in (("taguer", "FIFI-2-4-*", "--tag", "Alice"), ("detaguer", "BX17", "--tag", "alice"),
                     ("modifier", "BX17", "--contenu", "RB1 v2"), ("retirer", "BX17"),
                     ("restaurer", "BX17"), ("ranger", "--contenu", "Neuve", "--ou", "premiere-libre")):
            code, _, erreur = self.lancer(*args, "--appliquer")
            self.assertEqual(code, 0, f"{args} : {erreur}")
        self.coherent()

    def test_code_d_erreur(self):
        code, _, erreur = self.lancer("deplacer", "BX17", "--vers", "FIFI-2-3-1-5")
        self.assertEqual(code, 5)
        self.assertIn("PLACE_OCCUPEE", erreur)


if __name__ == "__main__":
    unittest.main()
