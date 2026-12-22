"""Produit les classeurs modèles et les jeux de démonstration.

    .venv/bin/python -m modeles.generateur [dossier racine du projet]

Sorties :
    modeles/vide-fr/         inventaire vide, en-têtes en français
    modeles/vide-en/         inventaire vide, en-têtes en anglais
    demo/exemple-FIFI/       FIFI et le cas de test commun (BX17, TU42)
    demo/labo-fictif/        trois appareils, ~60 boîtes, ~100 tubes fictifs
"""

import sys
from pathlib import Path

from . import demos
from .ecriture import ecrire_inventaire


def main(racine):
    racine = Path(racine)
    sorties = [
        (racine / "modeles" / "vide-fr", demos.inventaire_vide("fr")),
        (racine / "modeles" / "vide-en", demos.inventaire_vide("en")),
        (racine / "demo" / "exemple-FIFI", demos.exemple_fifi()),
        (racine / "demo" / "labo-fictif", demos.labo_fictif()),
    ]
    for dossier, (inv, details) in sorties:
        ecrire_inventaire(inv, dossier, **details)
        print(f"{dossier.relative_to(racine)} : {len(inv.appareils)} appareil(s), "
              f"{len(inv.boites)} boîte(s), {len(inv.tubes)} tube(s)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2])
