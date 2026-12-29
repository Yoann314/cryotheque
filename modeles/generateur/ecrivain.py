"""Enregistrement des classeurs : les mêmes fichiers qu'openpyxl, plusieurs fois plus vite.

openpyxl fabrique un objet XML par cellule, puis l'écrit morceau par morceau. Ici, les lignes d'une feuille sont
écrites directement en texte ; tout le reste (colonnes, fusions, liens, protections, styles…) passe par lui.
Une feuille qui contient autre chose que des valeurs et des formules simples lui est rendue en entier.
"""

import io
import re
from datetime import date, datetime, time, timedelta, timezone
from xml.etree.ElementTree import SubElement
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.comments.comment_sheet import CommentRecord
from openpyxl.compat import safe_string
from openpyxl.drawing.spreadsheet_drawing import SpreadsheetDrawing
from openpyxl.packaging.relationship import Relationship, RelationshipList
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_ISO8601, to_excel
from openpyxl.utils.exceptions import IllegalCharacterError
from openpyxl.utils.indexed_list import IndexedList
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.writer.excel import ExcelWriter
from openpyxl.xml.functions import tostring

ICI = "\ue000lignes\ue000"     # repère remplacé par les lignes de la feuille


MAX_LIENS = 65000               # Excel refuse un classeur qui en porte plus de 65 530 par feuille


def ceder():
    """Remplacée par programme.priorite : laisse passer plus pressé que l'écriture d'un classeur."""


VIDE = object()                 # case sans valeur, mais avec son fond et sa bordure


class _Inattendu(Exception):
    """Cellule qu'il vaut mieux confier à openpyxl."""


class _Archive(ZipFile):
    """Dernier garde-fou : openpyxl laisse passer deux caractères qui rendent un classeur illisible, pour nous comme pour Excel."""

    def writestr(self, nom, contenu, *a, **k):
        octets = contenu.encode("utf-8") if isinstance(contenu, str) else contenu
        if str(nom).endswith((".xml", ".rels")) and (b"\xef\xbf\xbe" in octets or b"\xef\xbf\xbf" in octets):
            raise IllegalCharacterError("Caractère interdit dans un classeur.")
        super().writestr(nom, octets, *a, **k)


def echapper(v):
    if "&" in v:
        v = v.replace("&", "&amp;")
    if "<" in v:
        v = v.replace("<", "&lt;")
    if ">" in v:
        v = v.replace(">", "&gt;")
    return v


def echapper_attribut(v):
    return echapper(v).replace('"', "&quot;").replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#09;")


class Rangees:
    """Grande liste écrite directement en texte : une ligne par tube, sans fabriquer les cellules une à une.

    Les styles viennent d'openpyxl (`style`), et les liens rejoignent ceux de la feuille à l'enregistrement."""

    def __init__(self, ws):
        self.ws, self.epoque, self.styles, self.lettres = ws, ws.parent.epoch, {}, {}
        ws._rangees_pretes, ws._liens_prets = {}, []

    def style(self, cle, **styles):
        """Numéro du style décrit par `styles`, calculé une seule fois par clé."""
        numero = self.styles.get(cle)
        if numero is None:
            c = Cell(self.ws, row=1, column=1)
            for nom, v in styles.items():
                setattr(c, nom, v)
            numero = self.styles[cle] = c.style_id
        return numero

    def lettre(self, j):
        return self.lettres.get(j) or self.lettres.setdefault(j, get_column_letter(j))

    def ajouter(self, n, cellules):
        """cellules : [(colonne, valeur, style, lien)], dans l'ordre ; valeur commençant par « = » et style None : formule.
        lien : (fichier ou None, onglet, cellule) ou None."""
        ceder()
        morceaux = [f'<row r="{n}">']
        for j, v, style, lien in cellules:
            if v is None or v == "":
                continue
            repere = f"{self.lettre(j)}{n}"
            s = f' s="{style}"' if style else ""
            if v is VIDE:
                morceaux.append(f'<c r="{repere}"{s} t="n" />')
            elif isinstance(v, bool):
                morceaux.append(f'<c r="{repere}"{s} t="b"><v>{safe_string(v)}</v></c>')
            elif isinstance(v, str):
                if ILLEGAL_CHARACTERS_RE.search(v):
                    raise IllegalCharacterError(f"{v} : caractère interdit dans un classeur.")
                if style is None and v[0] == "=":
                    morceaux.append(f'<c r="{repere}"><f>{echapper(v[1:])}</f><v /></c>')
                else:
                    v = v[:32767]
                    propre = v.strip()
                    garder = ' xml:space="preserve"' if propre and propre != v else ""
                    morceaux.append(f'<c r="{repere}"{s} t="inlineStr"><is><t{garder}>{echapper(v)}</t></is></c>')
            else:
                if isinstance(v, date):
                    v = to_excel(v, self.epoque)
                morceaux.append(f'<c r="{repere}"{s} t="n"><v>{safe_string(v)}</v></c>')
            if lien and len(self.ws._liens_prets) < MAX_LIENS:
                self.ws._liens_prets.append((repere, *lien))
        if len(morceaux) > 1:
            self.ws._rangees_pretes[n] = "".join(morceaux) + "</row>"


class _Relations(RelationshipList):
    """Relations d'une feuille, plus celles de ses liens déjà prêts."""
    prets = ()

    def __bool__(self):
        return len(self) > 0 or bool(self.prets)

    def to_tree(self):
        arbre = super().to_tree()
        if self.prets:
            modele = dict(Relationship(type="hyperlink", TargetMode="External", Target="x", Id="x").to_tree().attrib)
            for ident, cible in self.prets:
                SubElement(arbre, "Relationship", {**modele, "Target": cible, "Id": ident})
        return arbre


class _Styles(IndexedList):
    """Collection de styles d'un classeur : un même objet posé sur mille cellules n'est comparé qu'une fois."""

    def __init__(self, styles):
        super().__init__(styles)
        self._vus = {}

    def add(self, style):
        connu = self._vus.get(id(style))
        if connu is not None:
            return connu[0]
        rang = super().add(style)
        if len(self._vus) < 5000:
            self._vus[id(style)] = (rang, style)        # tenir l'objet garde son identifiant à lui seul
        return rang


def styles_rapides(wb):
    for nom in ("_fonts", "_fills", "_borders", "_alignments", "_protections"):
        setattr(wb, nom, _Styles(getattr(wb, nom)))
    return wb


def classeur_neuf():
    return styles_rapides(Workbook())


def _xml_riche(v, polices):
    """Texte à plusieurs mises en forme : « nom en gras, détails en petit » dans la même case."""
    morceaux = []
    for bloc in v:
        habit, texte = "", bloc
        if isinstance(bloc, TextBlock):
            texte = bloc.text
            connue = polices.get(id(bloc.font))
            if connue is None:
                connue = polices[id(bloc.font)] = (tostring(bloc.font.to_tree(tagname="rPr")).decode("utf-8"), bloc.font)
            habit = connue[0]
        if not isinstance(texte, str):
            raise _Inattendu("texte riche")
        propre = texte.strip()
        garder = ' xml:space="preserve"' if propre and propre != texte else ""
        morceaux.append(f"<r>{habit}<t{garder}>{echapper(texte)}</t></r>")
    return "".join(morceaux)


def _valeur_date(v, wb):
    if getattr(v, "tzinfo", None) is not None:
        raise _Inattendu("date avec fuseau")
    if wb.iso_dates and not isinstance(v, timedelta):
        return "d", to_ISO8601(v)
    return "n", safe_string(to_excel(v, wb.epoch))


def xml_rangees(ws, pretes=None):
    """Les lignes d'une feuille openpyxl, exactement comme il les aurait écrites. Relève au passage liens et commentaires.
    pretes : {numéro: xml} des lignes déjà écrites, à glisser à leur rang."""
    wb, hauteurs = ws.parent, ws.row_dimensions
    par_ligne = {}
    for (n, j), cellule in ws._cells.items():
        par_ligne.setdefault(n, []).append((j, cellule))
    for n in hauteurs.keys() - par_ligne.keys():
        par_ligne[n] = []
    if pretes:
        if any(c._value is not None for n in pretes.keys() & par_ligne.keys() for _, c in par_ligne[n]):
            raise ValueError(f"{ws.title} : une ligne recopiée a aussi été modifiée.")
        par_ligne.update(dict.fromkeys(pretes))
    lettres, styles, polices, morceaux = {}, {}, {}, []
    ecrire = morceaux.append
    for n in sorted(par_ligne):
        if par_ligne[n] is None:
            ecrire(pretes[n])
            continue
        ceder()
        dimension = hauteurs.get(n)
        attributs = {"r": str(n), **(dict(dimension) if dimension is not None else {})}
        rangee = "".join(f' {k}="{v}"' for k, v in attributs.items())
        cellules = par_ligne[n]
        if not cellules:
            ecrire(f"<row{rangee} />")
            continue
        ecrire(f"<row{rangee}>")
        cellules.sort(key=lambda c: c[0])
        ecrites = 0
        for j, c in cellules:
            v, a_un_style = c._value, c.has_style
            if c._comment is not None:
                ws._comments.append(CommentRecord.from_cell(c))
            elif v is None and not a_un_style:
                continue
            ecrites += 1
            lettre = lettres.get(j)
            if lettre is None:
                lettre = lettres[j] = get_column_letter(j)
            if a_un_style:
                cle = c._style.tobytes()
                s = styles.get(cle)
                if s is None:
                    s = styles[cle] = f' s="{c.style_id}"'
            else:
                s = ""
            genre = c.data_type
            if c.hyperlink:
                ws._hyperlinks.append(c.hyperlink)
            if genre == "s" and isinstance(v, str):
                if v == "":
                    ecrire(f'<c r="{lettre}{n}"{s} t="inlineStr" />')
                    continue
                propre = v.strip()
                garder = ' xml:space="preserve"' if propre and propre != v else ""
                ecrire(f'<c r="{lettre}{n}"{s} t="inlineStr"><is><t{garder}>{echapper(v)}</t></is></c>')
            elif genre == "s" and isinstance(v, CellRichText):
                ecrire(f'<c r="{lettre}{n}"{s} t="inlineStr"><is>{_xml_riche(v, polices)}</is></c>')
            elif genre == "f" and isinstance(v, str):
                ecrire(f'<c r="{lettre}{n}"{s}><f>{echapper(v[1:])}</f><v /></c>')
            elif v is None:
                ecrire(f'<c r="{lettre}{n}"{s} t="{genre}" />' if genre != "f" else f'<c r="{lettre}{n}"{s} />')
            elif genre == "n" and isinstance(v, (int, float)):
                ecrire(f'<c r="{lettre}{n}"{s} t="n"><v>{safe_string(v)}</v></c>')
            elif genre == "d" and isinstance(v, (date, datetime, time, timedelta)):
                t, v = _valeur_date(v, wb)
                ecrire(f'<c r="{lettre}{n}"{s} t="{t}"><v>{v}</v></c>')
            elif genre in ("b", "e"):
                ecrire(f'<c r="{lettre}{n}"{s} t="{genre}"><v>{echapper(safe_string(v))}</v></c>')
            else:
                raise _Inattendu(f"{type(v).__name__} ({genre})")
        if not ecrites:
            morceaux[-1] = f"<row{rangee} />"
        else:
            ecrire("</row>")
    return "".join(morceaux)


class _Feuille(WorksheetWriter):
    def __init__(self, ws, sortie):
        super().__init__(ws, sortie)
        self._rels, self.liens = _Relations(), ""

    def write_hyperlinks(self):
        """Les liens déjà prêts prennent la forme exacte de celui qu'openpyxl écrit pour le modèle glissé à la fin."""
        prets = getattr(self.ws, "_liens_prets", None)
        if not prets:
            return super().write_hyperlinks()
        self.ws._hyperlinks.append(Hyperlink(ref=ICI, location="\ue001", id="\ue002"))
        super().write_hyperlinks()
        self.ws._hyperlinks.pop()
        self._rels.prets, self.liens = [], []
        for repere, fichier, feuille, cellule in prets:
            ident = None
            if fichier:         # sans fichier, le lien reste dans ce classeur
                ident = f"rId{len(self._rels) + len(self._rels.prets) + 1}"
                self._rels.prets.append((ident, fichier.replace(" ", "%20")))
            self.liens.append((repere, f"'{feuille.replace(chr(39), chr(39) * 2)}'!{cellule}", ident))

    def poser_liens(self, texte):
        if not self.liens:
            return texte
        m = re.search(f'<hyperlink [^>]*{ICI}[^>]*>', texte)
        avant, apres = m[0].split(ICI)
        milieu, _, fin = apres.partition("\ue001")
        entre, _, fin = fin.partition("\ue002")
        # Un lien interne n'a ni relation, ni l'espace de noms qui va avec : « " r:id=" » et « xmlns:r » en partent.
        interne = re.sub(r' xmlns:r="[^"]*"', "", avant)
        return texte[:m.start()] + "".join(
            f"{avant}{repere}{milieu}{echapper_attribut(lieu)}{entre}{ident}{fin}" if ident else
            f"{interne}{repere}{milieu}{echapper_attribut(lieu)}{fin}" for repere, lieu, ident in self.liens) + texte[m.end():]

    def write_rows(self):
        directes = getattr(self.ws, "_lignes_directes", None)
        if directes:        # onglet technique réécrit en entier : la première ligne vient de la feuille
            self.rangees = xml_rangees(self.ws) + xml_lignes(directes, 2)
        else:
            self.rangees = xml_rangees(self.ws, getattr(self.ws, "_rangees_pretes", None))
        flux = self.xf.send(True)
        with flux.element("sheetData"):
            flux.write(ICI)
        self.xf.send(None)


class Ecrivain(ExcelWriter):
    def write_worksheet(self, ws):
        # Tel que le fait openpyxl, sans passer par un fichier temporaire.
        ws._drawing = SpreadsheetDrawing()
        ws._drawing.charts, ws._drawing.images = ws._charts, ws._images
        sortie = io.BytesIO()
        ecrivain = _Feuille(ws, sortie)
        try:
            ecrivain.write()
        except _Inattendu:
            if getattr(ws, "_lignes_directes", None) or getattr(ws, "_rangees_pretes", None):
                raise
            return super().write_worksheet(ws)
        debut, fin = sortie.getvalue().decode("utf-8").split(ICI, 1)
        fin = ecrivain.poser_liens(fin)
        if ecrivain.rangees:
            texte = f"{debut}{ecrivain.rangees}{fin}"
        else:
            texte = (debut + fin).replace("<sheetData></sheetData>", "<sheetData />")
        derniere = max([len(getattr(ws, "_lignes_directes", None) or ()) + 1, *getattr(ws, "_rangees_pretes", ())])
        if derniere > 1:
            derniere = max(derniere, ws.max_row)
            large = max(ws.max_column, getattr(ws, "_derniere_colonne", 1))
            texte = re.sub(r'<dimension ref="[^"]*"', f'<dimension ref="A1:{get_column_letter(large)}{derniere}"', texte, count=1)
        ws._rels = ecrivain._rels
        self._archive.writestr(ws.path[1:], texte.encode("utf-8"))
        self.manifest.append(ws)


# --- Onglets techniques ---------------------------------------------------------------------------

def poser_lignes(ws, colonnes, lignes):
    """Confie à `enregistrer` les lignes d'un onglet masqué que le logiciel réécrit en entier (textes et nombres
    seulement, sans mise en forme). Passer par des cellules openpyxl prenait dix fois plus de temps."""
    ws._lignes_directes = [[ligne.get(col.cle) for col in colonnes] for ligne in lignes]


def xml_lignes(lignes, premiere, styles=()):
    """Lignes de textes et de nombres. styles : numéro de style de chaque colonne, si elles en ont un."""
    n_colonnes = max(map(len, lignes), default=0)
    lettres = [get_column_letter(j) for j in range(1, n_colonnes + 1)]
    habits = [f' s="{s}"' if s else "" for s in styles] or [""] * n_colonnes
    morceaux = []
    for n, valeurs_ligne in enumerate(lignes, start=premiere):
        morceaux.append(f'<row r="{n}">')
        for lettre, habit, v in zip(lettres, habits, valeurs_ligne):
            if v is None or v == "":
                continue
            if isinstance(v, bool) or not isinstance(v, (str, int, float)):
                raise TypeError(f"Valeur inattendue dans un onglet technique : {type(v).__name__}")
            if isinstance(v, str):
                v = v[:32767]
                garder = ' xml:space="preserve"' if v != v.strip() or "\n" in v else ""
                morceaux.append(f'<c r="{lettre}{n}"{habit} t="inlineStr"><is><t{garder}>{echapper(v)}</t></is></c>')
            else:
                morceaux.append(f'<c r="{lettre}{n}"{habit}><v>{v}</v></c>')
        morceaux.append("</row>")
    texte = "".join(morceaux)
    if ILLEGAL_CHARACTERS_RE.search(texte):
        raise IllegalCharacterError("Caractère interdit dans un onglet technique.")
    return texte


def enregistrer(wb, destination=None):
    """Octets du classeur, ou écriture dans `destination` (chemin ou fichier ouvert)."""
    tampon = io.BytesIO() if destination is None else destination
    archive = _Archive(tampon, "w", ZIP_DEFLATED, allowZip64=True)
    wb.properties.modified = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    Ecrivain(wb, archive).save()
    return tampon.getvalue() if destination is None else None
