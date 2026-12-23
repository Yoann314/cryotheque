"""Lecture des classeurs en valeurs seules, et écriture des onglets techniques, bien plus vite qu'openpyxl.

openpyxl construit un objet et un style par cellule. Pour lire l'inventaire, seules les valeurs comptent :
elles sont prises directement dans les fichiers XML du classeur, avec les mêmes conversions qu'openpyxl
(textes partagés ou non, dates d'après le format de la cellule, cases fusionnées vides sauf la première).
Tout ce qui sort de l'ordinaire renvoie à openpyxl (voir `valeurs`).
"""

import io
import re

from datetime import datetime, timezone
from xml.etree.ElementTree import fromstring
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.reader.excel import ExcelReader
from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format, is_timedelta_format
from openpyxl.utils.cell import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel
from openpyxl.utils.exceptions import IllegalCharacterError
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.writer.excel import ExcelWriter

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REF = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
_FEUILLE_VIDE = b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>'


class _Inattendu(Exception):
    """Classeur qu'il vaut mieux confier à openpyxl."""


class _Cellule:
    __slots__ = ("row", "column", "value")

    def __init__(self, ligne, colonne, valeur):
        self.row, self.column, self.value = ligne, colonne, valeur

    @property
    def coordinate(self):
        return f"{get_column_letter(self.column)}{self.row}"


class _Feuille:
    def __init__(self, titre, lignes, max_row, max_column):
        self.title, self._lignes, self.max_row, self.max_column = titre, lignes, max_row, max_column

    def cell(self, row, column):
        return _Cellule(row, column, self._lignes.get(row, {}).get(column))

    def __getitem__(self, cle):
        if isinstance(cle, int):
            return tuple(self.cell(cle, j) for j in range(1, self.max_column + 1))
        lettres, ligne = _REF.fullmatch(cle).groups()
        return self.cell(int(ligne), column_index_from_string(lettres))

    def iter_rows(self, min_row=1, max_row=None, min_col=1, max_col=None, values_only=True):
        if not values_only:
            raise TypeError("Ce classeur ne porte que des valeurs.")
        colonnes = range(min_col, (max_col or self.max_column) + 1)
        vide = (None,) * len(colonnes)
        for n in range(min_row, (max_row or self.max_row) + 1):
            ligne = self._lignes.get(n)
            yield tuple(map(ligne.get, colonnes)) if ligne else vide


class ClasseurRapide:
    def __init__(self, octets):
        with ZipFile(io.BytesIO(octets)) as z:
            presents = set(z.namelist())
            racine = fromstring(z.read("xl/workbook.xml"))
            liens = {r.get("Id"): (r.get("Target"), r.get("Type"))
                     for r in fromstring(z.read("xl/_rels/workbook.xml.rels"))}
            proprietes = racine.find(f"{_M}workbookPr")
            epoque = (CALENDAR_MAC_1904 if proprietes is not None and proprietes.get("date1904") in ("1", "true")
                      else CALENDAR_WINDOWS_1900)
            textes = _textes_partages(z, presents)
            dates = _formats_de_date(z, presents)
            self._feuilles = {}
            for feuille in racine.find(f"{_M}sheets"):
                cible, genre = liens[feuille.get(f"{_R}id")]
                if genre.endswith("/chartsheet"):
                    continue
                chemin = cible[1:] if cible.startswith("/") else f"xl/{cible}"
                titre = feuille.get("name")
                self._feuilles[titre] = _lire_feuille(titre, z.read(chemin), textes, dates, epoque)

    @property
    def sheetnames(self):
        return list(self._feuilles)

    @property
    def worksheets(self):
        return list(self._feuilles.values())

    def __getitem__(self, titre):
        return self._feuilles[titre]


def _texte_riche(noeud):
    """Texte simple puis morceaux mis en forme ; les annotations phonétiques sont ignorées, comme openpyxl."""
    morceaux = [noeud.findtext(f"{_M}t")] + [r.findtext(f"{_M}t") for r in noeud.findall(f"{_M}r")]
    return "".join(m for m in morceaux if m)


def _textes_partages(z, presents):
    if "xl/sharedStrings.xml" not in presents:
        return []
    return [_texte_riche(si).replace("x005F_", "") for si in fromstring(z.read("xl/sharedStrings.xml"))
            if si.tag == f"{_M}si"]


def _formats_de_date(z, presents):
    """{numéro de style: vrai si c'est une durée} pour les styles qui affichent une date ou une durée."""
    if "xl/styles.xml" not in presents:
        return {}
    racine = fromstring(z.read("xl/styles.xml"))
    propres = {f.get("numFmtId"): f.get("formatCode") for f in racine.iterfind(f"{_M}numFmts/{_M}numFmt")}
    res = {}
    for rang, style in enumerate(racine.iterfind(f"{_M}cellXfs/{_M}xf")):
        numero = style.get("numFmtId") or "0"
        code = propres.get(numero) or BUILTIN_FORMATS.get(int(numero))
        if code and is_date_format(code):
            res[str(rang)] = is_timedelta_format(code)
    return res


def _nombre(brut):
    if "." in brut or "E" in brut or "e" in brut:
        return float(brut)
    return int(brut)


def _lire_feuille(titre, xml, textes, dates, epoque):
    racine = fromstring(xml)
    lignes, colonnes = {}, {}
    max_row = max_column = 1
    C, V, IS, T = f"{_M}c", f"{_M}v", f"{_M}is", f"{_M}t"
    donnees = racine.find(f"{_M}sheetData")
    for rangee in donnees if donnees is not None else ():
        numero = rangee.get("r")
        if numero is None:
            raise _Inattendu("ligne sans numéro")
        numero, ligne = int(numero), {}
        for c in rangee:
            if c.tag != C:
                continue
            ref = c.get("r")
            if ref is None:
                raise _Inattendu("cellule sans repère")
            lettres = ref.rstrip("0123456789")
            colonne = colonnes.get(lettres)
            if colonne is None:
                colonne = colonnes[lettres] = column_index_from_string(lettres)
            if colonne > max_column:
                max_column = colonne
            genre = c.get("t", "n")
            if genre == "inlineStr":
                noeud = c.find(IS)
                if noeud is None:
                    continue
                valeur = noeud[0].text if len(noeud) == 1 and noeud[0].tag == T else _texte_riche(noeud)
                if valeur is None:
                    valeur = ""
            else:
                brut = c.findtext(V)
                if not brut:
                    continue
                if genre == "n":
                    valeur = _nombre(brut)
                    style = c.get("s")
                    if style in dates:
                        try:
                            valeur = from_excel(valeur, epoque, timedelta=dates[style])
                        except (OverflowError, ValueError):
                            valeur = "#VALUE!"
                elif genre == "s":
                    valeur = textes[int(brut)]
                elif genre == "b":
                    valeur = bool(int(brut))
                elif genre in ("str", "e"):
                    valeur = brut
                else:
                    raise _Inattendu(f"type de cellule {genre}")
            ligne[colonne] = valeur
        if len(rangee) and numero > max_row:
            max_row = numero
        if ligne:
            lignes[numero] = ligne
    for fusion in racine.iterfind(f"{_M}mergeCells/{_M}mergeCell"):
        c1, l1, c2, l2 = range_boundaries(fusion.get("ref"))
        max_row, max_column = max(max_row, l2), max(max_column, c2)
        for l in range(l1, l2 + 1):
            ligne = lignes.get(l)
            if ligne:
                for c in range(c1, c2 + 1):
                    if (l, c) != (l1, c1):
                        ligne.pop(c, None)
    return _Feuille(titre, lignes, max_row, max_column)


class _TextesNumerotes:
    """Tient lieu de table des textes partagés : elle n'est lue que si l'onglet demandé s'en sert."""

    def __getitem__(self, rang):
        return ("texte partagé", rang)


def lignes_d_un_onglet(octets, noms):
    """Valeurs d'un seul onglet technique, ligne 2 et suivantes, sans lire le reste du classeur ; None s'il manque."""
    with ZipFile(io.BytesIO(octets)) as z:
        racine = fromstring(z.read("xl/workbook.xml"))
        liens = {r.get("Id"): r.get("Target") for r in fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        cible = next((liens[f.get(f"{_R}id")] for f in racine.find(f"{_M}sheets") if f.get("name") in noms), None)
        if cible is None:
            return None
        feuille = _lire_feuille("", z.read(cible[1:] if cible.startswith("/") else f"xl/{cible}"),
                                _TextesNumerotes(), {}, CALENDAR_WINDOWS_1900)
        lignes = list(feuille.iter_rows(min_row=2))
        if any(isinstance(v, tuple) for ligne in lignes for v in ligne):
            textes = _textes_partages(z, set(z.namelist()))
            lignes = [tuple(textes[v[1]] if isinstance(v, tuple) else v for v in ligne) for ligne in lignes]
        return lignes


def valeurs(octets):
    """Classeur en lecture seule. Un fichier abîmé échoue ici comme il échouait avec openpyxl."""
    try:
        return ClasseurRapide(octets)
    except Exception:
        return load_workbook(io.BytesIO(octets), data_only=True)


def modifiable(octets, sans=()):
    """Classeur openpyxl complet ; les onglets `sans` y sont vides : ils vont être réécrits en entier,
    et les relire cellule par cellule est ce qui coûte le plus cher dans une modification."""
    lecteur = ExcelReader(io.BytesIO(octets))
    if sans:
        ouvrir, vides = lecteur.archive.open, set()
        lire_feuilles = lecteur.read_worksheets

        def feuilles():
            vides.update(lien.target for feuille, lien in lecteur.parser.find_sheets() if feuille.name in sans)
            lire_feuilles()

        lecteur.archive.open = lambda nom, *a, **k: (io.BytesIO(_FEUILLE_VIDE) if nom in vides
                                                     else ouvrir(nom, *a, **k))
        lecteur.read_worksheets = feuilles
    lecteur.read()
    return lecteur.wb


# --- Écriture des onglets techniques ------------------------------------------------------------

def poser_lignes(ws, colonnes, lignes):
    """Confie à `enregistrer` les lignes d'un onglet masqué que le logiciel réécrit en entier (textes et nombres
    seulement, sans mise en forme). Passer par des cellules openpyxl prenait dix fois plus de temps."""
    ws._lignes_directes = [[ligne.get(col.cle) for col in colonnes] for ligne in lignes]


class _Ecrivain(ExcelWriter):
    def write_worksheet(self, ws):
        lignes = getattr(ws, "_lignes_directes", None)
        if not lignes:
            return super().write_worksheet(ws)
        ecrivain = WorksheetWriter(ws)
        ecrivain.write()
        ws._rels = ecrivain._rels
        with open(ecrivain.out, "rb") as f:
            debut, fin = f.read().decode("utf-8").split("</sheetData>")
        ecrivain.cleanup()
        rangees = _xml_lignes(lignes, 2)
        debut = re.sub(r'<dimension ref="[^"]*"', f'<dimension ref="A1:{get_column_letter(ws.max_column)}'
                       f'{len(lignes) + 1}"', debut)
        self._archive.writestr(ws.path[1:], f"{debut}{rangees}</sheetData>{fin}".encode("utf-8"))
        self.manifest.append(ws)


def _xml_lignes(lignes, premiere):
    lettres = [get_column_letter(j) for j in range(1, max(map(len, lignes)) + 1)]
    morceaux = []
    for n, valeurs_ligne in enumerate(lignes, start=premiere):
        morceaux.append(f'<row r="{n}">')
        for lettre, v in zip(lettres, valeurs_ligne):
            if v is None or v == "":
                continue
            if isinstance(v, bool) or not isinstance(v, (str, int, float)):
                raise TypeError(f"Valeur inattendue dans un onglet technique : {type(v).__name__}")
            if isinstance(v, str):
                v = v[:32767]
                garder = ' xml:space="preserve"' if v != v.strip() or "\n" in v else ""
                morceaux.append(f'<c r="{lettre}{n}" t="inlineStr"><is><t{garder}>{escape(v)}</t></is></c>')
            else:
                morceaux.append(f'<c r="{lettre}{n}"><v>{v}</v></c>')
        morceaux.append("</row>")
    texte = "".join(morceaux)
    if ILLEGAL_CHARACTERS_RE.search(texte):
        raise IllegalCharacterError("Caractère interdit dans un onglet technique.")
    return texte


def enregistrer(wb):
    tampon = io.BytesIO()
    archive = ZipFile(tampon, "w", ZIP_DEFLATED, allowZip64=True)
    wb.properties.modified = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    _Ecrivain(wb, archive).save()
    return tampon.getvalue()
