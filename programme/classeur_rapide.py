"""Lecture des classeurs en valeurs seules, bien plus vite qu'openpyxl (l'écriture : modeles/generateur/ecrivain.py).

openpyxl construit un objet et un style par cellule. Pour lire l'inventaire, seules les valeurs comptent :
elles sont prises directement dans les fichiers XML du classeur, avec les mêmes conversions qu'openpyxl
(textes partagés ou non, dates d'après le format de la cellule, cases fusionnées vides sauf la première).
Tout ce qui sort de l'ordinaire renvoie à openpyxl (voir `valeurs`).
"""

import io
import re

from xml.etree.ElementTree import fromstring
from xml.sax.saxutils import unescape
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.reader.excel import ExcelReader
from openpyxl.styles.numbers import BUILTIN_FORMATS, is_date_format, is_timedelta_format
from openpyxl.utils.cell import column_index_from_string, get_column_letter, range_boundaries
from openpyxl.utils.datetime import CALENDAR_MAC_1904, CALENDAR_WINDOWS_1900, from_excel

from modeles.generateur.ecrivain import enregistrer, poser_lignes, styles_rapides     # noqa: F401 (utilisés d'ici)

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
    def __init__(self, octets, memoire=None):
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
                xml = z.read(chemin)
                lue = memoire.lire(titre, xml, dates, epoque) if memoire is not None and not textes else None
                self._feuilles[titre] = lue or _lire_feuille(titre, xml, textes, dates, epoque)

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


def valeurs(octets, memoire=None):
    """Classeur en lecture seule. Un fichier abîmé échoue ici comme il échouait avec openpyxl."""
    try:
        return ClasseurRapide(octets, memoire)
    except Exception:
        return load_workbook(io.BytesIO(octets), data_only=True)


# Ce que seul un classeur retouché dans Excel contient : ses lignes ne se recopient pas telles quelles.
_RETOUCHES = (' t="s"', "x14ac", "<mergeCells", "<hyperlinks", "<legacyDrawing", 't="shared"', 't="array"', "<!--", "<![CDATA[")
_RANGEE = re.compile(r'<row r="(\d+)"(?: [A-Za-z]+="[^"<>]*")*(?: ?/>|>.*?</row>)', re.S)
_RANGEE_BRUTE = re.compile(rb'<row r="(\d+)"(?: [A-Za-z]+="[^"<>]*")*(?: ?/>|>.*?</row>)', re.S)
_DERNIERE = re.compile(rb'.*<c r="([A-Z]{1,3})', re.S)
_TEXTE = re.compile(r"<is><t(?: [^>]*)?>([^<]*)</t></is>")


class Memoire:
    """Grands onglets d'un fichier tels qu'on les a lus la dernière fois. Une écriture n'y change que quelques lignes :
    à la lecture suivante, seules celles-là sont analysées, les autres sont reconnues à leur texte."""
    GRAND = 200_000     # octets ; un petit onglet se relit aussi vite

    def __init__(self):
        self.onglets = {}   # titre → (dates, époque, {n° de ligne: (empreinte du texte, dernière colonne, valeurs)})

    def lire(self, titre, xml, dates, epoque):
        """L'onglet, ou None quand il vaut mieux le lire comme les autres."""
        if len(xml) < self.GRAND or b"<mergeCells" in xml or b"<!--" in xml or b"<![CDATA[" in xml:
            return None
        debut, ouvre, reste = xml.partition(b"<sheetData>")
        corps, ferme, fin = reste.partition(b"</sheetData>")
        if not ouvre or not ferme:
            return None
        avant = self.onglets.get(titre)
        connues = avant[2] if avant and avant[:2] == (dates, epoque) else {}
        gardees, nouvelles, ici = {}, {}, 0
        for m in _RANGEE_BRUTE.finditer(corps):
            if m.start() != ici:
                return None
            ici, brut, numero = m.end(), m[0], int(m[1])
            marque, connue = (len(brut), hash(brut)), connues.get(numero)
            if connue and connue[0] == marque:
                gardees[numero] = connue
            else:
                nouvelles[numero] = brut
                gardees[numero] = marque
        if ici != len(corps):
            return None
        if nouvelles:
            lues = _lire_feuille(titre, debut + ouvre + b"".join(nouvelles.values()) + ferme + fin, [], dates, epoque)._lignes
            for numero, brut in nouvelles.items():
                derniere = _DERNIERE.match(brut)
                gardees[numero] = (gardees[numero], column_index_from_string(derniere[1].decode()) if derniere else 0, lues.get(numero))
        self.onglets[titre] = (dates, epoque, gardees)
        return _Feuille(titre, {n: v for n, (_, _, v) in gardees.items() if v},
                        max((n for n, (_, c, _v) in gardees.items() if c), default=1),
                        max((c for _, c, _v in gardees.values()), default=1) or 1)


class RangeesBrutes:
    """Onglet dont les lignes sont tenues telles qu'elles sont écrites dans le fichier : celles qui ne changent pas
    n'ont pas à être relues puis réécrites cellule par cellule."""

    def __init__(self, titre, debut, rangees, fin):
        self.titre, self.debut, self.rangees, self.fin = titre, debut, rangees, fin

    def xml(self, numeros):
        """La feuille réduite à ces lignes."""
        return (self.debut + "<sheetData>" + "".join(self.rangees[n] for n in sorted(numeros) if n in self.rangees)
                + self.fin).encode("utf-8")

    def entetes(self):
        return _lire_feuille(self.titre, self.xml([1]), [], {}, CALENDAR_WINDOWS_1900)

    @staticmethod
    def lire(xml, repere):
        """Texte d'une cellule d'une ligne ; None quand il vaut mieux relire la ligne."""
        debut = xml.find(f'<c r="{repere}"')
        if debut < 0:
            return ""
        fin = xml.find("<c ", debut + 3)
        cellule = xml[debut:fin if fin > 0 else len(xml)]
        texte = _TEXTE.search(cellule)
        if texte:
            return unescape(texte[1])
        return "" if "<is>" not in cellule and "<v>" not in cellule and "<f>" not in cellule else None


def rangees_brutes(octets, noms):
    """RangeesBrutes d'un onglet, ou None quand le classeur a été enregistré par Excel ou sort de l'ordinaire."""
    with ZipFile(io.BytesIO(octets)) as z:
        racine = fromstring(z.read("xl/workbook.xml"))
        liens = {r.get("Id"): r.get("Target") for r in fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        titre, cible = next(((f.get("name"), liens[f.get(f"{_R}id")]) for f in racine.find(f"{_M}sheets")
                             if f.get("name") in noms), (None, None))
        if cible is None:
            return None
        chemin = cible[1:] if cible.startswith("/") else f"xl/{cible}"
        dossier, _, nom = chemin.rpartition("/")
        if f"{dossier}/_rels/{nom}.rels" in z.namelist():
            return None
        xml = z.read(chemin).decode("utf-8")
    if any(x in xml for x in _RETOUCHES):
        return None
    debut, ouvre, reste = xml.partition("<sheetData>")
    corps, ferme, fin = reste.partition("</sheetData>")
    if not ouvre or not ferme:
        return None
    rangees, ici = {}, 0
    for m in _RANGEE.finditer(corps):
        if m.start() != ici:
            return None
        rangees[int(m[1])] = m[0]
        ici = m.end()
    return RangeesBrutes(titre, debut, rangees, ferme + fin) if ici == len(corps) and 1 in rangees else None


def modifiable(octets, sans=(), remplacees=None):
    """Classeur openpyxl complet ; les onglets `sans` y sont vides : ils vont être réécrits en entier,
    et les relire cellule par cellule est ce qui coûte le plus cher dans une modification.
    remplacees : {titre: xml} des onglets à lire autrement (réduits aux seules lignes à modifier)."""
    lecteur = ExcelReader(io.BytesIO(octets))
    if sans or remplacees:
        ouvrir, autres = lecteur.archive.open, {}
        lire_feuilles = lecteur.read_worksheets

        def feuilles():
            for feuille, lien in lecteur.parser.find_sheets():
                if feuille.name in sans:
                    autres[lien.target] = _FEUILLE_VIDE
                elif feuille.name in (remplacees or {}):
                    autres[lien.target] = remplacees[feuille.name]
            lire_feuilles()

        lecteur.archive.open = lambda nom, *a, **k: (io.BytesIO(autres[nom]) if nom in autres
                                                     else ouvrir(nom, *a, **k))
        lecteur.read_worksheets = feuilles
    lecteur.read()
    return styles_rapides(lecteur.wb)
