"""Données fictives de la galerie 3D : interface/3d/exemples.json.

Construit dans un dossier temporaire la démo FIFI, une cuve d'azote et quelques boîtes de
chaque format, puis garde de l'état de l'API ce qu'il faut pour dessiner les objets
(appareils, boîtes, tubes, couleurs de bouchons). À relancer quand un format change :

    PYTHONPATH=. .venv/bin/python -P outils/exemples_3d.py
"""
import json
import tempfile
from pathlib import Path

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import api

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "interface" / "3d" / "exemples.json"


def construire(d):
    inv, details = demos.exemple_fifi()
    ecrire_inventaire(inv, d, **details)

    def faire(action, **p):
        return api.agir(d, dict(action=action, parametres=p, appliquer=True), "galerie")["resultat"]

    boites = {}
    boites["falcon15"] = faire("ranger", contenu="Milieux 15 mL", ou="FIFI-1-4-1-1", gabarit="GB14")
    for i, pos in enumerate([f"{l}{c}" for l in "ABCDE" for c in range(1, 6)][:13]):
        faire("ajouter_tubes", boite=boites["falcon15"], noms=f"DMEM {i + 1}", position=pos)
    boites["falcon50"] = faire("ranger", contenu="Sérums 50 mL", ou="FIFI-1-4-1-2", gabarit="GB15")
    for i, pos in enumerate([f"{l}{c}" for l in "ABCD" for c in range(1, 5)][:7]):
        faire("ajouter_tubes", boite=boites["falcon50"], noms=f"SVF lot {i + 1}", position=pos)
    boites["lames25"] = faire("ranger", contenu="Coupes cerveau", ou="FIFI-1-4-1-3", gabarit="GB11")
    faire("ajouter_tubes", boite=boites["lames25"], noms="Coupe 1\nCoupe 2\nCoupe 3", position="A1")
    boites["falcon4"] = faire("ranger", contenu="Falcon couchés", ou="FIFI-1-4-1-4", gabarit="GB10")
    faire("ajouter_tubes", boite=boites["falcon4"], noms="Surnageant\nCulot")
    boites["grille10"] = faire("ranger", contenu="Microtubes", ou="FIFI-1-4-1-5", gabarit="GB02")
    faire("ajouter_tubes", boite=boites["grille10"], noms="ARN 1\nARN 2\nARN 3\nARN 4", position="A1")
    boites["compartiments"] = faire("ranger", contenu="Gros tubes", ou="FIFI-1-4-2-1", gabarit="GB07")
    faire("ajouter_tubes", boite=boites["compartiments"], noms="Tampon A\nTampon B", position="1")
    boites["libre"] = faire("ranger", contenu="Sachet", ou="FIFI-1-4-2-2", gabarit="GB12")
    faire("ajouter_tubes", boite=boites["libre"], noms="Aliquote 1\nAliquote 2\nAliquote 3")
    cuve = dict(nom="CUVE 1", type="azote", temperature="-196 °C (azote)", gabarit_boite="GB01",
                dimensions=[None, None, None],
                etages=[dict(disposition="racks", racks=4, gabarit="GR08", tiroirs=6, places_tiroir=1)])
    faire("creer_appareil", description=cuve)
    boites["azote"] = faire("ranger", contenu="Lignées HEK", ou="CUVE 1-1-1-1-1", gabarit="GB01")
    faire("ajouter_tubes", boite=boites["azote"], noms="HEK 293T\nHEK 293T\nHeLa")
    return boites


def main():
    with tempfile.TemporaryDirectory(prefix="cryo-galerie-") as t:
        d = Path(t)
        boites = construire(d)
        e = api.etat(d)
    gardees = set(boites.values()) | {"BX17"}
    exemples = dict(
        boites_galerie={k: v for k, v in boites.items()} | {"grille9": "BX17"},
        appareils=e["appareils"],
        boites=e["boites"],
        tubes={k: v for k, v in e["tubes"].items() if v["boite"] in gardees},
        bouchons=e["bouchons"],
    )
    SORTIE.write_text(json.dumps(exemples, ensure_ascii=False, indent=1, default=str))
    print(SORTIE, SORTIE.stat().st_size, "octets")


if __name__ == "__main__":
    main()
