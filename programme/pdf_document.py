"""Un petit générateur de PDF, sans bibliothèque : pages A4, texte cherchable, traits, liens et signets."""

import unicodedata
import zlib

from . import priorite

LARGEUR, HAUTEUR = 595, 842  # A4 portrait, en points : toutes les impressions sont en A4
MARGE = 22

# Largeur moyenne des caractères d'Helvetica (en 1/1000 de la taille), assez juste pour couper les lignes.
_LARGEURS = {**{c: 556 for c in "0123456789abcdeghnopqu"}, **{c: 500 for c in "ckszvxy"},
             **{c: 278 for c in "fijlrt .,:;!|'"}, **{c: 722 for c in "ABCDHKNRUVXY"},
             **{c: 667 for c in "EPS"}, **{c: 611 for c in "FTZ"}, **{c: 778 for c in "GOQ"},
             "m": 833, "w": 722, "M": 833, "W": 944, "I": 278, "J": 500, "L": 556, "-": 333, "/": 278,
             "(": 333, ")": 333, "×": 584, "—": 1000, "·": 278}


def largeur(texte, taille, gras=False):
    return sum(_LARGEURS.get(c) or (1000 if c > "\u2e7f" else 600 if gras else 556) for c in texte) * taille / 1000 * (1.05 if gras else 1)


def couper(texte, taille, place, lignes_max=3):
    """Coupe un texte en lignes de largeur `place` (mots coupés si besoin)."""
    mots, lignes, courant = str(texte).split(), [], ""
    for mot in mots:
        essai = f"{courant} {mot}".strip()
        if largeur(essai, taille) <= place:
            courant = essai
            continue
        if courant:
            lignes.append(courant)
        while largeur(mot, taille) > place and len(mot) > 1:
            n = max(1, int(len(mot) * place / largeur(mot, taille)))
            lignes.append(mot[:n])
            mot = mot[n:]
        courant = mot
    if courant:
        lignes.append(courant)
    if len(lignes) > lignes_max:
        lignes = lignes[:lignes_max]
        lignes[-1] = lignes[-1][:-1] + "…"
    return lignes


def _chaine(texte):
    o = str(texte).encode("cp1252", "replace")
    return b"(" + o.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


# Helvetica n'écrit que l'alphabet d'Europe de l'Ouest. Le grec et les signes viennent de la police Symbol, que tout
# lecteur de PDF possède ; le chinois, le coréen et le japonais, des polices que le lecteur choisit lui-même.
_SIMPLES = str.maketrans({"\u2212": "–", "\u2010": "-", "\u2011": "-", "\u03bc": "µ", "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u200b": "",
                          "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ı": "i", "ħ": "h", "₂": "2", "₃": "3", "₄": "4", "☐": "[ ]", "✓": "v"})
_SYMBOL = {**dict(zip("αβχδεφγηιϕκλμνοπθρστυϖωξψζς", b"abcdefghijklmnopqrstuvwxyzV")),
           **dict(zip("ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥΩΞΨΖ", b"ABCDEFGHIJKLMNOPQRSTUWXYZ")),
           "≤": 0xA3, "∞": 0xA5, "↔": 0xAB, "←": 0xAC, "↑": 0xAD, "→": 0xAE, "↓": 0xAF, "≥": 0xB3, "≠": 0xB9, "≈": 0xBB, "∅": 0xC6, "√": 0xD6,
           "′": 0xA2, "″": 0xB2}
_CYRILLIQUE = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ",
                       "a b v g d e e zh z i j k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya i yi ye g".replace("_", "").split(" ")))


def _asiatique(nom, codage, ordre):
    return (b"<< /Type /Font /Subtype /Type0 /BaseFont /%s /Encoding /%s /DescendantFonts [<< /Type /Font /Subtype /CIDFontType0 "
            b"/BaseFont /%s /CIDSystemInfo << /Registry (Adobe) /Ordering (%s) /Supplement 2 >> /DW 1000 /FontDescriptor << "
            b"/Type /FontDescriptor /FontName /%s /Flags 6 /FontBBox [-25 -254 1000 880] /ItalicAngle 0 /Ascent 880 /Descent -120 "
            b"/CapHeight 880 /StemV 93 >> >>] >>" % (nom, codage, nom, ordre, nom))


POLICES = {
    1: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    2: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Symbol >>",
    4: _asiatique(b"STSong-Light", b"UniGB-UCS2-H", b"GB1"),
    5: _asiatique(b"HYSMyeongJo-Medium", b"UniKS-UCS2-H", b"Korea1"),
    6: _asiatique(b"HeiseiKakuGo-W5", b"UniJIS-UCS2-H", b"Japan1"),
}


def _morceaux(texte, police):
    """[(numéro de police, chaîne PDF)] : le texte découpé selon la police qui sait l'écrire."""
    texte = str(texte).translate(_SIMPLES)
    if any("\u0400" <= c <= "\u04ff" for c in texte):      # aucune police sûre pour le cyrillique : on le translittère
        texte = "".join(_CYRILLIQUE.get(c, _CYRILLIQUE.get(c.lower(), c).capitalize() if c.lower() in _CYRILLIQUE else c) for c in texte)
    try:
        texte.encode("cp1252")
        return [(police, _chaine(texte))]
    except UnicodeEncodeError:
        pass
    japonais = any("\u3040" <= c <= "\u30ff" for c in texte)
    bouts = []
    for c in unicodedata.normalize("NFC", texte):
        try:
            numero, code = police, c.encode("cp1252")
        except UnicodeEncodeError:
            base = unicodedata.normalize("NFKD", c)[:1]
            if c in _SYMBOL:
                numero, code = 3, bytes([_SYMBOL[c]])
            elif "\u1100" <= c <= "\u11ff" or "\u3130" <= c <= "\u318f" or "\uac00" <= c <= "\ud7a3":
                numero, code = 5, c.encode("utf-16-be")
            elif "\u2e80" <= c <= "\uffef":
                numero, code = 6 if japonais else 4, c.encode("utf-16-be")
            else:                                   # « ő » s'écrit au moins « o »
                numero, code = police, base.encode("cp1252", "replace")
        if bouts and bouts[-1][0] == numero:
            bouts[-1][1] += code
        else:
            bouts.append([numero, bytearray(code)])
    return [(n, b"<" + bytes(code).hex().encode() + b">") for n, code in bouts]


def _rvb(couleur):
    c = (couleur or "#ffffff").lstrip("#")
    if len(c) != 6:
        return (1, 1, 1)
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


class Document:
    def __init__(self, titre):
        self.titre = titre
        self.revision = None
        self.marque = ""
        self.pages = []      # [[commandes]]
        self.formats = []    # [(largeur, hauteur)] : une page peut être en paysage
        self.l, self.h = LARGEUR, HAUTEUR
        self.polices = set()
        self.liens = []      # [[(rect, n° de page cible)]]
        self.signets = []    # [(titre, n° de page)]

    def page(self, paysage=False):
        priorite.ceder()
        self.l, self.h = (HAUTEUR, LARGEUR) if paysage else (LARGEUR, HAUTEUR)
        self.formats.append((self.l, self.h))
        self.pages.append([])
        self.liens.append([])
        return len(self.pages) - 1

    def _cmd(self, c):
        self.pages[-1].append(c)

    def texte(self, x, y, texte, taille=10, gras=False, couleur="#000000"):
        bouts = _morceaux(texte, 2 if gras else 1)
        self.polices.update(police for police, _ in bouts)
        self._cmd(b"BT %.3f %.3f %.3f rg %.1f %.1f Td " % (*_rvb(couleur), x, self.h - y)
                  + b" ".join(b"/F%d %.1f Tf " % (police, taille) + chaine + b" Tj" for police, chaine in bouts) + b" ET")

    def rect(self, x, y, l, h, fond=None, trait="#888888", epaisseur=0.5):
        c = b"%.2f w " % epaisseur
        if fond:
            c += b"%.3f %.3f %.3f rg " % _rvb(fond)
        if trait:
            c += b"%.3f %.3f %.3f RG " % _rvb(trait)
        c += b"%.1f %.1f %.1f %.1f re " % (x, self.h - y - h, l, h)
        c += b"B" if fond and trait else b"f" if fond else b"S"
        self._cmd(c)

    def ligne(self, x1, y1, x2, y2, couleur="#999999", epaisseur=0.5):
        self._cmd(b"%.2f w %.3f %.3f %.3f RG %.1f %.1f m %.1f %.1f l S" % ((epaisseur,) + _rvb(couleur)
                  + (x1, self.h - y1, x2, self.h - y2)))

    def lien(self, x, y, l, h, page):
        # Deux lignes qui se suivent et mènent à la même page font un seul lien : le fichier reste léger.
        if self.liens[-1]:
            (x1, bas, x2, haut), cible = self.liens[-1][-1]
            if cible == page and x1 == x and x2 == x + l and abs(bas - (self.h - y)) < 0.6:
                self.liens[-1][-1] = ((x1, self.h - y - h, x2, haut), page)
                return
        self.liens[-1].append(((x, self.h - y - h, x + l, self.h - y), page))

    def octets(self):
        objets = []

        def ajouter(corps):
            objets.append(corps)
            return len(objets)

        catalogue = ajouter(None)
        pages_obj = ajouter(None)
        polices = b" ".join(b"/F%d %d 0 R" % (n, ajouter(POLICES[n])) for n in sorted({1, 2} | self.polices))
        ids_pages = [ajouter(None) for _ in self.pages]
        for i, cmds in enumerate(self.pages):
            flux = zlib.compress(b"\n".join(cmds))
            contenu = ajouter(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(flux) + flux + b"\nendstream")
            annots = [ajouter(b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.1f %.1f %.1f %.1f] "
                              b"/Dest [%d 0 R /XYZ null null null] >>" % (r + (ids_pages[cible],)))
                      for r, cible in self.liens[i] if 0 <= cible < len(ids_pages)]
            objets[ids_pages[i] - 1] = (
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
                b"/Resources << /Font << " % (pages_obj, *self.formats[i], contenu) + polices + b" >> >>"
                + (b" /Annots [" + b" ".join(b"%d 0 R" % a for a in annots) + b"]" if annots else b"") + b" >>")
        objets[pages_obj - 1] = (b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % p for p in ids_pages)
                                 + b"] /Count %d >>" % len(ids_pages))
        signets = [(t, p) for t, p in self.signets if 0 <= p < len(ids_pages)]
        racine_signets = ajouter(None) if signets else None
        if signets:
            ids = [ajouter(None) for _ in signets]
            for k, (t, p) in enumerate(signets):
                corps = b"<< /Title " + _chaine_unicode(t) + b" /Parent %d 0 R /Dest [%d 0 R /Fit]" % (racine_signets, ids_pages[p])
                if k:
                    corps += b" /Prev %d 0 R" % ids[k - 1]
                if k < len(ids) - 1:
                    corps += b" /Next %d 0 R" % ids[k + 1]
                objets[ids[k] - 1] = corps + b" >>"
            objets[racine_signets - 1] = b"<< /Type /Outlines /First %d 0 R /Last %d 0 R /Count %d >>" % (
                ids[0], ids[-1], len(ids))
        objets[catalogue - 1] = (b"<< /Type /Catalog /Pages %d 0 R" % pages_obj
                                 + (b" /Outlines %d 0 R /PageMode /UseOutlines" % racine_signets if signets else b"")
                                 + b" >>")
        infos = ajouter(b"<< /Title " + _chaine_unicode(self.titre) + b" /Producer (Cryotheque) >>")

        sortie = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        if self.revision is not None:
            sortie += f"%Cryotheque-Revision: {self.revision}\n".encode("ascii")
        positions = []
        for i, corps in enumerate(objets, start=1):
            positions.append(len(sortie))
            sortie += b"%d 0 obj\n" % i + corps + b"\nendobj\n"
        xref = len(sortie)
        sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
        sortie += b"".join(b"%010d 00000 n \n" % p for p in positions)
        sortie += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objets) + 1, catalogue, infos, xref)
        return bytes(sortie)


def _chaine_unicode(texte):
    """Chaîne UTF-16 (titres de signets et métadonnées : tous les caractères)."""
    return b"<FEFF" + str(texte).encode("utf-16-be").hex().upper().encode() + b">"
