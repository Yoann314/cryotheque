"""Copie du dépôt destinée à GitHub : le programme, ses essais et ses guides, sans les documents de travail.

    .venv/bin/python -m outils.depot_public DOSSIER

DOSSIER garde son propre historique git : relancer la commande le met à jour, puis on relit et on enregistre.
Les fichiers disparus d'ici sont signalés, jamais supprimés.
"""
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
INTERNES = ("ARCHITECTURE.md", "CAHIER_DES_CHARGES.md", "LIRE_MOI.md", "Ouvrir la démo.command", "docs/PERIMETRE_PILOTE.md", "docs/PLAN_PUBLICATION_ET_EXCEL.md", "docs/RAPPORT_AVANCEMENT.md",
            "docs/RECETTE_EXCEL_SPATIALE.md", "docs/decisions.md")


def lister(dossier):
    sortie = subprocess.run(["git", "-C", str(dossier), "ls-files", "-z"], capture_output=True, check=True).stdout
    return [n for n in sortie.decode("utf-8").split("\0") if n]


def copier(vers):
    vers = Path(vers).resolve()
    noms = [n for n in lister(RACINE) if not n.startswith(INTERNES)]
    for nom in noms:
        (vers / nom).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RACINE / nom, vers / nom)
    if (vers / ".git" / "HEAD").exists():
        for nom in sorted(set(lister(vers)) - set(noms)):
            print("n'existe plus dans le projet :", nom)
    return len(noms)


if __name__ == "__main__":
    print(copier(sys.argv[1]), "fichiers copiés")
