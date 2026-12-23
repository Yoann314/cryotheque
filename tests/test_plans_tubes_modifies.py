"""Une correction de tube sans changement de remplissage conserve les plans."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from openpyxl import load_workbook
from modeles.generateur import demos
from modeles.generateur import ecriture, schema
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, fichiers, lecture, metier
from tests import aides


@contextmanager
def seuls_refaits(*noms):
    """Seuls les classeurs de ces appareils sont refaits."""
    reel, refaits = fichiers.construire, []

    def construire(inv, ident, *a, **k):
        refaits.append(inv.appareil(ident).nom)
        return reel(inv, ident, *a, **k)
    with mock.patch.object(fichiers, "construire", side_effect=construire):
        yield
    assert sorted(refaits) == sorted(noms), refaits


class PlansTubesModifies(unittest.TestCase):
    def test_deplacement_actualise_les_deux_boites(self):
        inv, details = demos.exemple_fifi()
        inv.boites[1].detaillee = True
        inv.boites[1].gabarit = inv.boites[0].gabarit
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Premier"),
                                 appliquer=True, auteur="test")
            _, r = application.consulter(dossier)
            source = metier.trouver_tube(r.apres, "TU40").boite
            destination = next(b.id for b in r.apres.boites if b.detaillee and b.id != source)
            with seuls_refaits("FIFI"):
                application.executer(dossier, lambda c: metier.deplacer_tube(c.inv, "TU40", destination),
                                     appliquer=True, auteur="test")
            lot, r = application.consulter(dossier)
            self.assertFalse(r.conflits)
            self.assertEqual(metier.trouver_tube(r.apres, "TU40").boite, destination)
            wb = load_workbook(aides.plans(dossier))
            for ident in (source, destination):
                b = metier.trouver_boite(r.apres, ident)
                case = next(c for c in lot.cases if c.get("boite") == ident)
                self.assertEqual(wb[case["feuille"]][case["cellule_tags"]].value, ecriture.texte_bas_boite(r.apres, b,
                                 sum(t.boite == ident and t.statut in metier.STATUTS_PRESENTS for t in r.apres.tubes)))
            wb.close()

    def test_creation_met_a_jour_le_remplissage_sans_redessiner_le_plan(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Premier"),
                                 appliquer=True, auteur="test")
            _, r = application.consulter(dossier)
            tube = metier.trouver_tube(r.apres, "TU40")
            boite = metier.trouver_boite(r.apres, tube.boite)
            with seuls_refaits("FIFI"):
                application.executer(dossier, lambda c: metier.ajouter_tubes(c.inv, boite.id, ["Ajout"]),
                                     appliquer=True, auteur="test")
            lot, r = application.consulter(dossier)
            self.assertFalse(r.conflits)
            case = next(c for c in lot.cases if c.get("boite") == boite.id)
            wb = load_workbook(aides.plans(dossier))
            self.assertEqual(wb[case["feuille"]][case["cellule_tags"]].value,
                             ecriture.texte_bas_boite(r.apres, metier.trouver_boite(r.apres, boite.id),
                                                   len([t for t in r.apres.tubes if t.boite == boite.id
                                                        and t.statut in metier.STATUTS_PRESENTS])))
            wb.close()
            self.assertTrue(any(t.nom == "Ajout" and t.boite == boite.id for t in r.apres.tubes))

    def test_renommage_conserve_les_plans_et_relit_le_tube(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Premier"),
                                 appliquer=True, auteur="test")
            with seuls_refaits("FIFI"):
                application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Second"),
                                     appliquer=True, auteur="test")
            lot, resultat = application.consulter(dossier)
            self.assertFalse(resultat.conflits)
            self.assertEqual(metier.trouver_tube(resultat.apres, "TU40").nom, "Second")
            grille = next(g for g in lot.grilles if g.get("tube") == "TU40")
            self.assertEqual(grille["texte_ecrit"].splitlines()[0], "Second")
            self.assertEqual(grille["valeur"].splitlines()[0], "Second")

    def test_changement_excel_de_palette_redessine_les_plans(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Premier"),
                                 appliquer=True, auteur="test")
            chemin = lecture.chemins(dossier)["configuration"]
            wb = load_workbook(chemin)
            ws = lecture.feuille(wb, "tags")
            colonnes = lecture.entetes(ws, schema.COLS_TAGS)
            ws.cell(2, colonnes["couleur"]).value = "#123456"
            wb.save(chemin)
            avant = aides.octets(dossier)
            application.executer(dossier, lambda c: metier.modifier_tube(c.inv, "TU40", nom="Second"),
                                 appliquer=True, auteur="test")
            apres = aides.octets(dossier)
            self.assertNotEqual(avant["Sans pièce/FIFI.xlsx"], apres["Sans pièce/FIFI.xlsx"])
            self.assertIn("FF123456", {c.fill.fgColor.rgb.replace("00", "FF", 1) for l in load_workbook(
                aides.plans(dossier))["Aide"].iter_rows() for c in l if c.fill.fill_type})
