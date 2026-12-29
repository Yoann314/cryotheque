"""Fichiers envoyés par quelqu'un (listes, imports, revues, lecteurs) : bornés avant et pendant la lecture."""

import io
import zipfile

from openpyxl import load_workbook

from .erreurs import Erreur

LIGNES_MAX = 20_000
COLONNES_MAX = 100
DECOMPRESSE_MAX = 100_000_000
LIGNES_EXCEL = 1_048_576


def verifier_taille(contenu):
    """Un petit fichier peut contenir des centaines de Mo une fois décompressé."""
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        if sum(i.file_size for i in archive.infolist()) > DECOMPRESSE_MAX:
            raise Erreur("FICHIERS_INVALIDES", "Le classeur décompressé dépasse 100 Mo.")


def texte_recu(contenu):
    """Texte d'un fichier .csv ou .txt. Un Excel français sous Windows écrit ses accents en cp1252, un lecteur en UTF-16."""
    for codage in (("utf-16",) if contenu[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252")):
        try:
            return contenu.decode(codage)
        except UnicodeError:
            pass
    raise Erreur("FICHIERS_INVALIDES", "Fichier texte illisible (ni UTF-8 ni Windows).")


def ouvrir(contenu, data_only=True):
    verifier_taille(contenu)
    return load_workbook(io.BytesIO(contenu), read_only=True, data_only=data_only)


def lignes(ws):
    """Cellules de chaque ligne, sans les cases vides de fin.

    L'étendue annoncée dans le fichier est ignorée : certains logiciels ne l'écrivent pas, et une colonne
    mise en forme jusqu'en bas suffit à l'étendre à un million de lignes vides.
    """
    ws.reset_dimensions()
    pleines = 0
    for n, ligne in enumerate(ws.iter_rows(), 1):
        largeur = max((i for i, c in enumerate(ligne, 1) if c.value not in (None, "")), default=0)
        pleines += bool(largeur)
        if n > LIGNES_EXCEL or pleines > LIGNES_MAX + 1 or largeur > COLONNES_MAX:
            raise Erreur("FICHIERS_INVALIDES", "Le tableau dépasse 20 000 lignes ou 100 colonnes.")
        yield ligne[:largeur]
