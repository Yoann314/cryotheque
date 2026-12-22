"""Y19 : conversions d'affichage sans changement des températures canoniques."""

import re
import unittest
import zlib

from openpyxl import load_workbook
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from modeles.generateur import demos
from programme import export, pdf, temperature
from programme import application, lecture, rapprochement, structure
from modeles.generateur import schema
from modeles.generateur.ecriture import ecrire_inventaire


class TemperatureAffichage(unittest.TestCase):
    def test_saisie_fahrenheit_dans_la_configuration_metier(self):
        inv, _details = demos.exemple_fifi()
        app = inv.appareils[0]
        description = structure.decrire(inv, app)
        description["temperature"] = "−320,8 °F (azote)"
        self.assertEqual(structure.lire_description(inv, description, pour=app.id)["temperature"], "-196 °C (azote)")
        structure.modifier_appareil(inv, app.id, temperature="-112 °F")
        self.assertEqual(app.temperature, "-80 °C")

    def test_saisie_excel_fahrenheit_est_lue_en_celsius(self):
        inv, details = demos.exemple_fifi()
        with TemporaryDirectory() as dossier:
            ecrire_inventaire(inv, Path(dossier), **details)
            chemin = lecture.chemins(dossier)["configuration"]
            wb = load_workbook(chemin)
            ws = lecture.feuille(wb, "appareils")
            colonnes = lecture.entetes(ws, schema.COLS_APPAREILS)
            ws.cell(2, colonnes["temperature"]).value = "-112 °F"
            wb.save(chemin)
            lot = lecture.lire(dossier)
            self.assertEqual(rapprochement.rapprocher(lot).apres.appareils[0].temperature, "-80 °C")
            application.executer(dossier, lambda c: None, appliquer=True, auteur="test")
            wb = load_workbook(chemin)
            ws = lecture.feuille(wb, "appareils")
            self.assertEqual(ws.cell(2, colonnes["temperature"]).value, "-80 °C")
            wb.close()

    def test_arrondis_et_format_francais_anglais(self):
        self.assertEqual(temperature.afficher("-80 °C", "F", "fr"), "-112 °F")
        self.assertEqual(temperature.afficher("-196 °C (azote)", "F", "fr"), "-320,8 °F (azote)")
        self.assertEqual(temperature.afficher("-196 °C (nitrogen)", "F", "en"), "-320.8 °F (nitrogen)")
        self.assertEqual(temperature.afficher("ambiante", "F", "fr"), "ambiante")

    def test_valeurs_limites_et_temperature_sans_unite(self):
        self.assertEqual(temperature.afficher("+2,25 °C", "F", "fr"), "+36,1 °F")
        self.assertEqual(temperature.afficher("-80", "F", "en"), "-112 °F")
        self.assertEqual(temperature.afficher("Zone 4 °C", "F", "en"), "Zone 39.2 °F")
        self.assertEqual(temperature.vers_celsius("32 F"), "0 °C")
        self.assertEqual(temperature.afficher(0, "F", "en"), "32 °F")
        self.assertEqual(temperature.afficher(temperature.vers_celsius("-80 C", "F"), "F", "fr"), "-112 °F")
        self.assertEqual(temperature.afficher("Zone 4", "F", "en"), "Zone 4")

    def test_saisie_fahrenheit_redevient_celsius_et_garde_les_donnees(self):
        self.assertEqual(temperature.vers_celsius("-112 °F", "F"), "-80 °C")
        self.assertEqual(temperature.vers_celsius("−320,8 °F (azote)", "F"), "-196 °C (azote)")
        self.assertEqual(temperature.vers_celsius("-80 °C", "F"), "-80 °C")
        self.assertEqual(temperature.vers_celsius("+4", "C"), "+4")

    def test_plage_de_temperatures_explicitement_unitees(self):
        self.assertEqual(temperature.afficher("-80 °C à -70 °C", "F", "fr"), "-112 °F à -94 °F")
        self.assertEqual(temperature.vers_celsius("-112 °F to -94 °F", "F"), "-80 °C to -70 °C")
        self.assertEqual(temperature.vers_celsius("Zone −320,8 °F", "C"), "Zone -196 °C")

    def test_excel_exporte_la_temperature_dans_l_unite_choisie_sans_modifier_l_inventaire(self):
        inv, _details = demos.exemple_fifi()
        tube = next(t for t in inv.tubes if t.id == "TU42")
        entetes, lignes = export.lignes(inv, [tube], "F")
        colonne = entetes.index("Température")
        self.assertEqual(lignes[0][colonne], "-112 °F")
        self.assertEqual(inv.appareils[0].temperature, "-80 °C")

        classeur = load_workbook(BytesIO(export.en_excel(inv, [tube], unite="F")), data_only=True)
        ws = classeur["Échantillons"]
        self.assertEqual(ws.cell(2, colonne + 1).value, "-112 °F")
        inv.langue = "en"
        entetes_en, lignes_en = export.lignes(inv, [tube], "F")
        self.assertIn("Temperature", entetes_en)
        self.assertEqual(lignes_en[0][entetes_en.index("Temperature")], "-112 °F")

    def test_pdf_affiche_fahrenheit_en_francais_et_en_anglais(self):
        inv, _details = demos.exemple_fifi()
        flux = b"\n".join(zlib.decompress(m) for m in re.findall(
            rb"stream\n(.*?)\nendstream", pdf.consultation(inv, "F"), re.S))
        self.assertIn(pdf._chaine("-112 °F")[1:-1], flux)
        inv.appareils[0].temperature = "-196 °C"
        inv.langue = "en"
        flux_en = b"\n".join(zlib.decompress(m) for m in re.findall(
            rb"stream\n(.*?)\nendstream", pdf.consultation(inv, "F"), re.S))
        self.assertIn(pdf._chaine("-320.8 °F")[1:-1], flux_en)


if __name__ == "__main__":
    unittest.main()
