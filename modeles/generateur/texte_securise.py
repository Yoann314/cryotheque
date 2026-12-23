"""Écriture de texte libre dans les classeurs et CSV."""

MARQUE_CSV = "'\u200b"


def proteger_csv(v):
    if not isinstance(v, str):
        return v
    debut = v.lstrip()
    if v.startswith(MARQUE_CSV) or v.startswith(("\t", "\r", "\n")) or debut.startswith(("=", "+", "-", "@")):
        return MARQUE_CSV + v
    return v


def lire_csv(v):
    return v[len(MARQUE_CSV):] if isinstance(v, str) and v.startswith(MARQUE_CSV) else v


def ecrire_cellule(cellule, valeur):
    cellule.value = valeur
    if isinstance(valeur, str) and cellule.data_type == "f":
        cellule.data_type = "s"


def sans_formule(wb, onglets=None):
    """Onglets fabriqués par Cryothèque (tous par défaut) : un nom qui commence par « = » y reste un texte."""
    for ws in wb.worksheets if onglets is None else [wb[x] for x in onglets if x in wb.sheetnames]:
        for cellule in ws._cells.values():
            if cellule.data_type == "f":
                cellule.data_type = "s"
    return wb
