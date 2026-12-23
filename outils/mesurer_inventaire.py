"""Mesure en mémoire sur des tubes entièrement fictifs, sans accès à un inventaire."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from modeles.generateur.demos import Fabrique, inventaire_vide
from programme import metier, recherche, vue_spatiale


def construire(nombre):
    inv, _ = inventaire_vide()
    fab = Fabrique(inv)
    for i in range((nombre + 4999) // 5000):
        appareil = fab.appareil_tiroirs(f"Banc {i + 1}", "-80 °C", [5] * 10, gabarit_boite="GB02")
        for tiroir in range(1, 11):
            for place in range(1, 6):
                restant = nombre - len(inv.tubes)
                if restant <= 0:
                    return inv
                boite = fab.boite(appareil, (None, None, tiroir, place), f"Boîte {len(inv.boites) + 1}")
                for n in range(min(100, restant)):
                    fab.tube(boite, n // 10 + 1, n % 10 + 1, f"Tube {len(inv.tubes) + 1}", "Fictif")
    return inv


def mesurer(nombre, excel=False):
    inv = construire(nombre)
    mesures = {"tubes": len(inv.tubes), "boites": len(inv.boites)}
    for nom, action in (("index_spatial", lambda: vue_spatiale.indexer(inv)),
                        ("photo", lambda: metier.photo(inv)),
                        ("recherche", lambda: recherche.chercher(inv, "Tube 1"))):
        debut = perf_counter()
        action()
        mesures[nom + "_secondes"] = round(perf_counter() - debut, 4)
    if excel:
        from openpyxl import load_workbook
        from modeles.generateur.ecriture import ecrire_inventaire
        with TemporaryDirectory(prefix="cryo-mesure-") as dossier:
            debut = perf_counter()
            ecrire_inventaire(inv, dossier)
            mesures["creation_excel_secondes"] = round(perf_counter() - debut, 4)
            chemins = [p for motif in ("*.xlsx", "*/*.xlsx") for p in Path(dossier).glob(motif)]
            mesures["excel_octets"] = sum(p.stat().st_size for p in chemins)
            debut = perf_counter()
            for chemin in chemins:
                wb = load_workbook(chemin, read_only=True, data_only=True)
                wb.close()
            mesures["ouverture_entetes_secondes"] = round(perf_counter() - debut, 4)
            plans = max(chemins, key=lambda p: p.stat().st_size)
            debut = perf_counter()
            wb = load_workbook(plans)
            mesures["lecture_classeur_secondes"] = round(perf_counter() - debut, 4)
            debut = perf_counter()
            wb.save(Path(dossier) / "copie-mesure.xlsx")
            wb.close()
            mesures["sauvegarde_classeur_secondes"] = round(perf_counter() - debut, 4)
    return mesures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nombres", nargs="*", type=int, default=[1000, 50000])
    parser.add_argument("--excel", action="store_true", help="générer les classeurs fictifs dans un dossier temporaire")
    args = parser.parse_args()
    if any(n < 1 for n in args.nombres):
        parser.error("Les nombres doivent être positifs.")
    for n in args.nombres:
        print(json.dumps(mesurer(n, args.excel), ensure_ascii=False), flush=True)
