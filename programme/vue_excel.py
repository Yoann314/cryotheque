"""Lecture des classeurs feuille par feuille, avec leur mise en forme, pour les montrer comme dans Excel."""

import io
import os
from collections import OrderedDict
from urllib.parse import unquote
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

from datetime import date, datetime

from openpyxl import load_workbook
from openpyxl.cell.rich_text import CellRichText
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

from modeles.generateur.ecriture import NOMS_FICHIERS
from modeles.generateur.schema import ONGLETS

from . import fichiers, lecture
from .erreurs import Erreur

LIGNES_MAX = 300      # lignes envoyées à la fois
COLONNES_MAX = 200
# Couleurs du thème Office, pour les cellules coloriées à la main dans Excel.
THEME = ("FFFFFF", "000000", "E7E6E6", "44546A", "4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47")
OUVERTS = 6           # classeurs gardés en mémoire : on passe souvent de l'un à l'autre
ACCUEIL = "accueil"   # page d'entrée Cryothèque.xlsx
_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_memoire = OrderedDict()   # chemin -> (date et taille du fichier, classeur, styles déjà traduits)
_onglets = {}              # chemin -> (date et taille, [(nom, masqué)])


def _classeur(chemin):
    infos = chemin.stat()
    marque = (infos.st_mtime_ns, infos.st_size)
    connu = _memoire.get(chemin)
    if not connu or connu[0] != marque:
        try:
            connu = (marque, load_workbook(chemin, data_only=True, rich_text=True), {})
        except Exception as e:
            raise Erreur("FICHIERS_INVALIDES", f"« {chemin.name} » ne peut pas être lu.") from e
        _memoire[chemin] = connu
        while len(_memoire) > OUVERTS:
            _memoire.popitem(last=False)
    _memoire.move_to_end(chemin)
    return connu[1], connu[2]


def _feuilles(classeur):
    # « Chercher » n'est que formules, calculées par Excel seul : ici, la recherche du logiciel fait mieux.
    return [f for f in classeur.worksheets if f.sheet_state != "veryHidden" and f.title not in ONGLETS["chercher"]]


def _noms_des_feuilles(chemin):
    """[(nom, masquée)] sans ouvrir les feuilles : la liste de cinquante classeurs reste immédiate."""
    infos = chemin.stat()
    marque = (infos.st_mtime_ns, infos.st_size)
    connu = _onglets.get(chemin)
    if not connu or connu[0] != marque:
        with ZipFile(io.BytesIO(chemin.read_bytes())) as z:
            feuilles = fromstring(z.read("xl/workbook.xml")).find(f"{_M}sheets")
        connu = _onglets[chemin] = (marque, [(f.get("name"), f.get("state", "visible") != "visible") for f in feuilles
                                             if f.get("state") != "veryHidden" and f.get("name") not in ONGLETS["chercher"]])
    return connu[1]


def _chemins(dossier):
    """{identifiant: chemin} : la page d'entrée, les appareils dans l'ordre des pièces, Détails, Configuration."""
    trouves, registre, racine = lecture.disposition(dossier)
    if not registre:
        return trouves
    page = next((racine / noms[0] for noms in NOMS_FICHIERS.values() if (racine / noms[0]).exists()), None)
    appareils = sorted((r for r in trouves if fichiers.est_appareil(r)), key=lambda r: fichiers.plat(registre[r]["chemin"]))
    return {**({ACCUEIL: page} if page else {}), **{r: trouves[r] for r in appareils},
            "details": trouves["details"], "configuration": trouves["configuration"]}


def classeurs(dossier):
    """Les classeurs de l'inventaire et leurs feuilles, dans l'ordre d'Excel."""
    reponse = []
    for role, chemin in _chemins(dossier).items():
        try:
            noms = _noms_des_feuilles(chemin)
        except Exception:       # absent ou abîmé : le logiciel le dit ailleurs et le refait
            continue
        fiche = dict(id=role, nom=chemin.name, feuilles=[dict(nom=n, masquee=m) for n, m in noms])
        if fichiers.est_appareil(role):
            fiche.update(appareil=fichiers.ident(role), piece=chemin.parent.name)
        reponse.append(fiche)
    return dict(classeurs=reponse)


def _trouver(dossier, demande):
    """Identifiant, nom de fichier ou nom d'appareil → (identifiant, chemin, tous les chemins)."""
    tous = _chemins(dossier)
    if demande in ("", None, "plans", ACCUEIL):
        demande = ACCUEIL if ACCUEIL in tous else "plans" if "plans" in tous else "details"
    voulu = fichiers.plat(demande)
    trouves = [r for r, c in tous.items() if voulu in (fichiers.plat(r), fichiers.plat(fichiers.ident(r)) if
               fichiers.est_appareil(r) else "", fichiers.plat(c.name), fichiers.plat(c.stem))]
    if len(trouves) != 1:
        raise Erreur("USAGE", "Ce classeur n'existe pas.")
    return trouves[0], tous[trouves[0]], tous


def _couleur(c):
    if c is None:
        return ""
    if c.type == "rgb" and isinstance(c.rgb, str):
        return "#" + c.rgb[-6:]
    if c.type == "theme" and c.theme < len(THEME):
        return "#" + THEME[c.theme]
    return ""


def _style(cellule):
    police, fond, cadre, place = cellule.font, cellule.fill, cellule.border, cellule.alignment
    style = {}
    if fond and fond.fill_type == "solid" and _couleur(fond.fgColor):
        style["fond"] = _couleur(fond.fgColor)
    elif fond and fond.fill_type == "lightUp":
        style["hachures"] = _couleur(fond.fgColor)
    if police:
        if _couleur(police.color) not in ("", "#000000"):
            style["encre"] = _couleur(police.color)
        if police.b:
            style["gras"] = True
        if police.i:
            style["italique"] = True
        if police.sz and police.sz != 11:
            style["taille"] = police.sz
    if any(getattr(cadre, cote) and getattr(cadre, cote).style for cote in ("left", "right", "top", "bottom")):
        style["cadre"] = True
        cotes = {(c.style, _couleur(c.color)) for c in (cadre.left, cadre.right, cadre.top, cadre.bottom) if c}
        if len(cotes) == 1 and next(iter(cotes))[0] in ("medium", "thick"):
            trait, couleur = next(iter(cotes))
            style["anneau"] = [2 if trait == "medium" else 3, couleur or "#000000"]
    if place:
        if place.horizontal in ("center", "right", "left"):
            style["align"] = place.horizontal
        if place.vertical in ("center", "top"):
            style["vertical"] = place.vertical
        if place.wrap_text:
            style["retour"] = True
    return style


def _valeur(v):
    if isinstance(v, datetime):
        return v.isoformat(sep=" ", timespec="minutes") if v.time().isoformat() != "00:00:00" else v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return "VRAI" if v else "FAUX"
    return v if isinstance(v, (int, float)) else str(v)


def _lien(lien, chemin, tous):
    """Lien d'une cellule : feuille du classeur, autre classeur de l'inventaire ou adresse web, rien d'autre."""
    if not isinstance(lien, Hyperlink):
        return None
    if lien.target and not lien.target.startswith(("https://", "http://")):
        cible, _, reste = unquote(lien.target).partition("#")
        voulu = fichiers.plat(os.path.normpath(chemin.parent / cible))
        role = next((r for r, c in tous.items() if fichiers.plat(os.path.normpath(c)) == voulu), None)
        nom, _, cellule = (lien.location or reste).rpartition("!")
        return role and dict(classeur=role, feuille=nom.strip("#'").replace("''", "'"), cellule=cellule)
    if lien.location:
        nom, _, cellule = lien.location.rpartition("!")
        return dict(feuille=nom.strip("#'").replace("''", "'"), cellule=cellule)
    return dict(url=lien.target) if lien.target else None


def feuille(dossier, classeur_id, nom, debut=1):
    """Une feuille, à partir de la ligne « debut » : cellules, styles, largeurs, fusions et volets figés."""
    classeur_id, chemin, tous = _trouver(dossier, classeur_id)
    try:
        classeur, connus = _classeur(chemin)
    except FileNotFoundError:
        raise Erreur("INTROUVABLE", f"« {chemin.name} » a disparu : il sera refait au prochain enregistrement.")
    f = next((x for x in _feuilles(classeur) if x.title == nom), None)
    if f is None:
        raise Erreur("USAGE", "Cette feuille n'existe plus dans le classeur.")
    try:
        debut = max(1, min(int(debut or 1), f.max_row))
    except (TypeError, ValueError):
        debut = 1
    fin, colonnes = min(f.max_row, debut + LIGNES_MAX - 1), min(f.max_column, COLONNES_MAX)
    # Excel décrit d'un coup plusieurs colonnes voisines de même largeur.
    largeurs, cachees = {}, set()
    for dimension in f.column_dimensions.values():
        premiere, derniere = dimension.min or 0, dimension.max or 0
        for c in range(premiere, min(derniere, colonnes) + 1):
            if dimension.hidden:
                cachees.add(c)
            elif dimension.width:
                largeurs[c] = round(dimension.width, 1)
    styles, rangs, lignes = [], {}, []
    for rangee in f.iter_rows(min_row=debut, max_row=fin, max_col=colonnes):
        cellules = []
        for c in rangee:
            valeur = getattr(c, "value", None)
            if valeur is None and not c.has_style:
                continue
            cle = c.style_id if c.has_style else None
            if cle is not None and cle not in connus:
                connus[cle] = _style(c)
            style = connus[cle] if cle is not None else {}
            if valeur is None and not style:
                continue
            if cle not in rangs:
                rangs[cle] = len(styles)
                styles.append(style)
            fiche = [c.column, "" if valeur is None else _valeur(valeur), rangs[cle]]
            lien = _lien(getattr(c, "hyperlink", None), chemin, tous)
            if lien or isinstance(valeur, CellRichText):
                fiche.append(lien)
            if isinstance(valeur, CellRichText):    # morceaux de tailles différentes : [longueur, taille, gras]
                fiche.append([[len(str(m)), getattr(getattr(m, "font", None), "sz", None),
                               bool(getattr(getattr(m, "font", None), "b", None))] for m in valeur])
            cellules.append(fiche)
        numero = rangee[0].row
        dimension = f.row_dimensions[numero] if numero in f.row_dimensions else None
        if dimension is not None and dimension.hidden:
            continue
        lignes.append(dict(n=numero, hauteur=dimension.height if dimension is not None else None, cellules=cellules))
    figees = f[f.freeze_panes] if f.freeze_panes else None
    return dict(classeur=classeur_id, feuille=nom, debut=debut, fin=fin, total=f.max_row,
                colonnes=[dict(n=c, lettre=get_column_letter(c), largeur=largeurs.get(c, 10.7))
                          for c in range(1, colonnes + 1) if c not in cachees],
                figees=[figees.row - 1, figees.column - 1] if figees else [0, 0],
                fusions=[[x.min_row, x.min_col, x.max_row, x.max_col] for x in f.merged_cells.ranges
                         if x.max_row >= debut and x.min_row <= fin],
                styles=styles, lignes=lignes, quadrillage=f.sheet_view.showGridLines is not False)
