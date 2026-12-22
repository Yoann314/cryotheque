"""Lecture des trois classeurs feuille par feuille, avec leur mise en forme, pour les montrer comme dans Excel."""

from datetime import date, datetime

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

from . import lecture
from .erreurs import Erreur

LIGNES_MAX = 300      # lignes envoyées à la fois
COLONNES_MAX = 200
# Couleurs du thème Office, pour les cellules coloriées à la main dans Excel.
THEME = ("FFFFFF", "000000", "E7E6E6", "44546A", "4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47")
_memoire = {}         # chemin -> (date et taille du fichier, classeur, styles déjà traduits)


def _classeur(chemin):
    infos = chemin.stat()
    marque = (infos.st_mtime_ns, infos.st_size)
    connu = _memoire.get(chemin)
    if not connu or connu[0] != marque:
        try:
            connu = (marque, load_workbook(chemin, data_only=True), {})
        except Exception as e:
            raise Erreur("FICHIERS_INVALIDES", f"« {chemin.name} » ne peut pas être lu.") from e
        _memoire[chemin] = connu
    return connu[1], connu[2]


def _feuilles(classeur):
    return [f for f in classeur.worksheets if f.sheet_state != "veryHidden"]


def classeurs(dossier):
    """Les classeurs de l'inventaire et leurs feuilles, dans l'ordre d'Excel."""
    reponse = []
    for role, chemin in lecture.chemins(dossier).items():
        classeur, _styles = _classeur(chemin)
        reponse.append(dict(id=role, nom=chemin.name, feuilles=[
            dict(nom=f.title, masquee=f.sheet_state != "visible", lignes=f.max_row, colonnes=f.max_column)
            for f in _feuilles(classeur)]))
    return dict(classeurs=reponse)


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


def _lien(lien):
    """Lien d'une cellule : « feuille interne » ou adresse web, rien d'autre."""
    if not isinstance(lien, Hyperlink):
        return None
    if lien.location:
        nom, _, cellule = lien.location.rpartition("!")
        return dict(feuille=nom.strip("#'").replace("''", "'"), cellule=cellule)
    if lien.target and lien.target.startswith(("https://", "http://")):
        return dict(url=lien.target)
    return None


def feuille(dossier, classeur_id, nom, debut=1):
    """Une feuille, à partir de la ligne « debut » : cellules, styles, largeurs, fusions et volets figés."""
    chemin = lecture.chemins(dossier).get(classeur_id)
    if chemin is None:
        raise Erreur("USAGE", "Ce classeur n'existe pas.")
    classeur, connus = _classeur(chemin)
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
            lien = _lien(getattr(c, "hyperlink", None))
            if lien:
                fiche.append(lien)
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
                styles=styles, lignes=lignes)
