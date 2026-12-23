"""Aides communes aux tests : retrouver le classeur d'un appareil, sa case, et partir d'un inventaire d'avant."""

import zipfile
from pathlib import Path

from openpyxl import load_workbook

from programme import application, fichiers, lecture, metier

DONNEES = Path(__file__).parent / "donnees"


def ancien(dossier, nom="FIFI"):
    """Pose un inventaire au format d'avant (tous les plans dans Cryothèque.xlsx) : FIFI ou labo."""
    with zipfile.ZipFile(DONNEES / f"ancien-{nom}.zip") as z:
        z.extractall(dossier)
    return Path(dossier)


def plans(dossier, appareil=None):
    """Classeur où l'on tape : celui de l'appareil (le premier par défaut), ou Cryothèque.xlsx dans un inventaire d'avant."""
    chemins = lecture.chemins(dossier)
    if "plans" in chemins:
        return chemins["plans"]
    if appareil is None:
        return next(c for r, c in chemins.items() if fichiers.est_appareil(r))
    inv = application.consulter(dossier)[1].apres
    return chemins[fichiers.role(metier.trouver_appareil(inv, appareil).id)]


def tous_les_plans(dossier):
    return [c for r, c in lecture.chemins(dossier).items() if r == "plans" or fichiers.est_appareil(r)]


def case(dossier, adresse):
    """(classeur, onglet, cellule) de la case du plan pour une adresse."""
    app, cle = metier.lire_adresse(application.consulter(dossier)[1].apres, adresse)
    chemin = plans(dossier, app.id)
    for l in load_workbook(chemin)["_Cases"].iter_rows(min_row=2, values_only=True):
        if l[3] == app.id and tuple(l[4:8]) == cle:
            return chemin, l[0], l[1]
    raise AssertionError(adresse)


def reference(chemin, onglet, cellule):
    """Nom d'une cellule dans les conflits et les avertissements."""
    return f"{onglet}!{cellule}" if chemin.stem in ("Cryothèque", "Cryotheque") else f"{chemin.stem} › {onglet}!{cellule}"


def octets(dossier):
    """Contenu de tous les classeurs, page d'entrée comprise, sans l'historique."""
    return {p.relative_to(dossier).as_posix(): p.read_bytes() for p in Path(dossier).rglob("*.xlsx")
            if "historique" not in p.parts}
