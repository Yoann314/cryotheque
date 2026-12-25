"""Types d'échantillons tout prêts, premiers pas d'un inventaire neuf, types renommés ou retirés."""

import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from programme import api, profils
from programme.erreurs import Erreur
from programme.lecture import normaliser
from .test_socle import Base

RACINE = Path(__file__).resolve().parent.parent


class Neuf(unittest.TestCase):
    modele = "vide-fr"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name) / "inventaire"
        shutil.copytree(RACINE / "modeles" / self.modele, self.d)

    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def etat(self):
        return api.etat(self.d)

    def noms(self):
        return [ty["nom"] for ty in self.etat()["configuration"]["types"]]

    def lignes(self):
        """Les types tels qu'ils sont écrits dans Configuration.xlsx."""
        wb = load_workbook(next(self.d.rglob("Configuration.xlsx")), read_only=True)
        ws = next(ws for ws in wb.worksheets if str(ws["A1"].value).startswith(("Type", "Sample")) and ws.max_row > 5)
        lignes = [str(l[0]) for l in ws.iter_rows(min_row=2, values_only=True) if l[0]]
        wb.close()      # Windows ne supprime pas un classeur resté ouvert
        return lignes


class PremiersPas(Neuf):
    def test_un_seul_geste(self):
        self.agir("premiers_pas", nom="Labo Lovelace", personnes=["Ada", "Alan"], profils=["microbiologie"])
        e = self.etat()
        self.assertEqual(e["nom"], "Labo Lovelace")
        self.assertEqual([(t["nom"], t["categorie"]) for t in e["configuration"]["tags"]], [("Ada", "Personne"), ("Alan", "Personne")])
        self.assertEqual(self.noms(), ["Souche microbienne", "Plasmide / souche bactérienne", "ADN / ARN / ADNc", "Enzyme / réactif / produit", "Libre"])
        self.assertEqual(sorted(set(self.lignes())), sorted(self.noms()))
        modeles = [m["nom"] for m in e["configuration"]["modeles_tubes"]]
        self.assertEqual(modeles, ["ADN / ARN", "Plasmide", "Souche microbienne"])
        self.assertIn("num_collection", e["configuration"]["bibliotheque_variables"])

    def test_annuler_rend_tout(self):
        from programme import application
        session, avant = application.SessionAnnulation(), self.noms()
        api.agir_session(self.d, dict(action="premiers_pas", parametres=dict(profils=["terrain"]), appliquer=True), "Ada", session)
        self.assertNotIn("Anticorps", self.noms())
        api.agir_session(self.d, dict(action="annuler", appliquer=True), "Ada", session)
        self.assertEqual(self.noms(), avant)

    def test_sans_rien_choisir_rien_ne_part(self):
        avant = self.noms()
        self.agir("premiers_pas", nom="", personnes="Ada, Ada", profils=[])
        self.assertEqual(self.noms(), avant)
        self.assertEqual([t["nom"] for t in self.etat()["configuration"]["tags"]], ["Ada"])
        with self.assertRaises(Erreur):
            self.agir("premiers_pas", profils=["astronomie"])

    def test_chaque_profil_existe_vraiment(self):
        for p in profils.PROFILS:
            self.assertTrue(set(p["types"]) <= set(profils.TYPES), p["id"])
        dans = {t for p in profils.PROFILS for t in p["types"]}
        self.assertEqual(dans, set(profils.TYPES) - {"libre"})


class PremiersPasAnglais(Neuf):
    modele = "vide-en"

    def test_types_en_anglais(self):
        self.agir("premiers_pas", personnes="Ada", profils=["clinique"])
        self.assertEqual(self.noms(), ["Patient sample (coded)", "Serum / plasma / fluid", "DNA / RNA / cDNA", "Cell line / pellet", "Free"])
        patient = self.etat()["configuration"]["types"][0]
        self.assertEqual(patient["champs"][0]["aide"], "The study code, never the name or date of birth.")
        self.assertEqual(patient["champs"][3]["choix"].split(", ")[0], "Whole blood")
        self.assertEqual(self.etat()["configuration"]["tags"][0]["categorie"], "Person")


class Types(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def noms(self):
        return [ty["nom"] for ty in api.etat(self.d)["configuration"]["types"]]

    def test_installer_ajoute_sans_rien_retirer(self):
        avant = self.noms()
        prets = {t["id"]: t["present"] for t in api.calcul(self.d, dict(calcul="types_prets"))["types"]}
        self.assertTrue(prets["tissu"])
        self.assertFalse(prets["plante"])
        self.agir("installer_types", types=["plante", "tissu"])
        self.assertEqual(self.noms(), avant + ["Plante / graines"])
        t = self.etat().apres.tubes[0]
        self.agir("modifier_tube", tube=t.id, type="Plante / graines", champs=dict(ecotype="Col-0"))
        self.assertEqual(next(x for x in self.etat().apres.tubes if x.id == t.id).champs["ecotype"], "Col-0")
        with self.assertRaises(Erreur):
            self.agir("installer_types", types=["licorne"])

    def test_renommer_deux_fois_puis_supprimer(self):
        t = self.etat().apres.tubes[0]
        ancien, avant = t.type_echantillon, self.noms()
        pareils = [x.id for x in self.etat().apres.tubes if x.type_echantillon == ancien]
        for nom in ("Tissu de souris", "Tissu"):
            self.agir("renommer_type", type=self.etat().apres.tubes[0].type_echantillon, nom=nom)
        self.assertEqual({x.type_echantillon for x in self.etat().apres.tubes if x.id in pareils}, {"Tissu"})
        self.assertEqual(self.noms(), ["Tissu" if normaliser(n) == normaliser(ancien) else n for n in avant])
        for nom in ("", "Anticorps"):
            with self.assertRaises(Erreur):
                self.agir("renommer_type", type="Tissu", nom=nom)
        with self.assertRaises(Erreur):
            self.agir("supprimer_type", type="Tissu")
        libre = next(n for n in self.noms() if not any(x.type_echantillon == n for x in self.etat().apres.tubes))
        self.agir("supprimer_type", type=libre)
        self.assertNotIn(libre, self.noms())
        self.agir("premiers_pas", nom="Trop tard") if not self.etat().apres.tubes else None
        with self.assertRaises(Erreur):
            self.agir("premiers_pas", nom="Trop tard")
