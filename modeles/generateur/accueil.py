"""Cryothèque.xlsx : la page d'entrée de l'inventaire, entièrement calculée.

Chercher : une case où écrire un mot, les réponses dessous. Pièces : chaque appareil dessiné de face, à côté
de ses voisins. Puis trois listes à filtrer : appareils, boîtes, tubes. Tout se clique et ouvre le classeur
de l'appareil au bon endroit ; on n'écrit que là-bas.
"""

import json
import re
import unicodedata
from datetime import date
from functools import lru_cache

from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, Protection, Side
from openpyxl.utils import get_column_letter, quote_sheetname

from . import ecrivain, textes
from .ecriture import (BLEU, BORD, ENCRE, FIN, FOND_BOITE_SANS_TAG, FOND_ENTETE, FOND_RACK, FORMAT_DATE, GRIS, HACHURE,
                       STATUTS_DANS_LA_BOITE, compter_tubes, encre_sur, feuille_technique, lier, lignes_fondues, mise_en_page,
                       nom_de_tiroir, place_en_clair, police, proteger_classeur, proteger_feuille, remplir)
from .modele import CHAMP_MICROTUBES, etiquette, microtubes
from .schema import onglet, valeur
from .supports import Reperes
from .texte_securise import ecrire_cellule

CADRE = Side(style="medium", color="475569")
# Du vide au plein : cinq teintes assez claires pour que le texte noir reste lisible.
PALIERS = ((0, "FFFFFF"), (0.34, "E3F0FA"), (0.67, "C3DDF2"), (0.999, "93C1E6"), (2, "F6C98B"))
REPONSES, PREMIERE_REPONSE = 60, 8
COLONNES_PIECE = 28     # largeur d'une rangée d'appareils avant de passer à la ligne
CENTRE = Alignment(horizontal="center", vertical="center")
RETOUR = Alignment(wrap_text=True, vertical="top")
SANS_ACCENT = (("é", "e"), ("è", "e"), ("ê", "e"), ("ë", "e"), ("à", "a"), ("â", "a"), ("î", "i"), ("ï", "i"),
               ("ô", "o"), ("ö", "o"), ("ù", "u"), ("û", "u"), ("ü", "u"), ("ç", "c"))


def _teinte(pris, total):
    part = pris / total if total else 0
    return remplir(next(c for seuil, c in PALIERS if part <= seuil))


def _zones(blocs, type_appareil):
    """Lignes de la façade, de haut en bas : [(libellé, {colonne: (titre, cases)})]."""
    if len(blocs) == 1 and not blocs[0]["entetes"]:
        lignes = [(lib, {g: ("", c) for g, c in enumerate(rangee)}) for lib, rangee in lignes_fondues(blocs[0])]
        # Les tiroirs arrivent déjà de haut en bas ; ailleurs le premier niveau est en bas.
        return lignes if type_appareil == "tiroirs" else lignes[::-1]
    res = []
    for bloc in reversed(blocs):
        colonnes = {}
        for _lib, rangee in lignes_fondues(bloc):
            for g, cases in enumerate(rangee):
                colonnes.setdefault(g, []).extend(cases)
        if bloc.get("racks"):
            zones = {g: (bloc["entetes"].get(g, "").split("  ·  ")[0], c) for g, c in colonnes.items()
                     if g in bloc["racks"]}
        else:   # étagère ouverte : une seule surface
            zones = {0: ("", [c for cs in colonnes.values() for c in cs])}
        res.append((bloc["titre"].splitlines()[0], zones))
    return res


def _cle(app, case):
    """Position d'une case, telle que l'onglet masqué _Cases l'écrit."""
    if app.hierarchie_libre:
        return (app.id, " › ".join(map(str, case.cle)))
    return (app.id,) + tuple(case.cle)


def _cle_ligne(c):
    chemin = str(c.get("chemin") or "")
    if chemin:
        return (c["appareil"], chemin)
    return (c["appareil"],) + tuple(int(c[k]) if c.get(k) not in (None, "") else None
                                    for k in ("etage", "rack", "tiroir", "place"))


@lru_cache(maxsize=100000)
def _sans_accent(texte):
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)).lower()


class _Page:
    """Matière commune aux cinq onglets."""

    def __init__(self, inv, registre, cases, grilles):
        from programme import objets_poses
        self.inv, self.L = inv, inv.langue
        self.supports_de = Reperes(inv)
        self.wb = ecrivain.classeur_neuf()
        self.wb.remove(self.wb.active)
        self.chemins = {r.partition(":")[2]: f["chemin"] for r, f in registre.items() if r.startswith("appareil:")}
        self.apps = {a.id: a for a in inv.appareils}
        self.rang = {a.id: i for i, a in enumerate(inv.appareils)}
        self.ou = {_cle_ligne(c): (c.get("feuille") or c["onglet"], c["cellule"]) for c in cases}
        self.places, self.tubes_ou, self.position_ou = {}, {}, {}
        for c in cases:
            self.places[c["appareil"]] = self.places.get(c["appareil"], 0) + 1
        hauteurs = {}
        for g in grilles:
            lieu, boite = (g.get("feuille") or g["onglet"], g["cellule"]), str(g["boite"])
            self.tubes_ou.setdefault(boite, lieu)
            if g.get("ligne"):
                rang = int(re.sub(r"\D", "", g["cellule"]))
                haut, bas = hauteurs.get(boite, (rang, rang))
                hauteurs[boite] = min(haut, rang), max(bas, rang)
            if g.get("tube"):
                self.position_ou[str(g["tube"])] = lieu
                for m, cellule in json.loads(g.get("cellules_contenu") or "{}").items():
                    self.position_ou[str(g["tube"]), m] = (lieu[0], cellule)
        # Une boîte s'ouvre depuis son titre, trois lignes au-dessus de sa première rangée (voir tubes.py).
        for boite, (haut, bas) in hauteurs.items():
            self.tubes_ou[boite] = (self.tubes_ou[boite][0], f"A{haut - 3}:A{bas}")
        self.comptes = compter_tubes(inv)
        self.par_app = {}
        for b in inv.boites:
            self.par_app.setdefault(b.appareil, []).append(b)
        self.objets, self.sous_objets, self.etage_ou = {}, {}, {}
        for o in inv.objets_poses:
            self.objets.setdefault(o.appareil, []).append(o)
        for app, cle in objets_poses.places_boites_occupees(inv):
            if self.supports_de(app, cle)[1] == 0:      # seul le sol compte : une case libre est toujours au sol
                self.sous_objets[app] = self.sous_objets.get(app, 0) + 1
        for c in cases:     # la première case de chaque étage : un objet posé y mène
            niveau = next((c[k] for k in ("etage", "tiroir") if c.get(k) not in (None, "")), None)
            if niveau is not None:
                self.etage_ou.setdefault((c["appareil"], int(niveau)), (c.get("feuille") or c["onglet"], c["cellule"]))
        vide = "Sans pièce" if self.L == "fr" else "No room"
        self.pieces = {}
        for a in inv.appareils:
            self.pieces.setdefault((a.piece or "").strip() or vide, []).append(a)
        self.piece_de = {a.id: p for p, apps in self.pieces.items() for a in apps}
        self.police10 = police(size=10)

    def t(self, cle):
        return textes.t(cle, self.L)

    def libres(self, app):
        """Places où l'on peut encore poser une boîte : ni boîte, ni objet dessus."""
        return max(0, self.places.get(app, 0) - len(self.par_app.get(app, ())) - self.sous_objets.get(app, 0))

    def nom(self, cle):
        return onglet(cle, self.L)

    def feuille(self, cle, titre, regle, large):
        ws = self.wb.create_sheet(self.nom(cle))
        ws.sheet_view.showGridLines = False
        ecrire_cellule(ws["A1"], titre)
        ws["A1"].font = police(bold=True, size=18)
        ws["A2"] = regle
        ws["A2"].font, ws["A2"].alignment = police(size=11, color=GRIS), RETOUR
        for haut in (1, 2):
            ws.merge_cells(start_row=haut, start_column=1, end_row=haut, end_column=large)
        ws.row_dimensions[2].height = 32
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        return ws

    def entetes(self, ws, r, colonnes):
        for j, (cle, large) in enumerate(colonnes, 1):
            c = ws.cell(r, j, self.t("col_" + cle))
            c.font, c.fill, c.border = police(bold=True, color="FFFFFF"), remplir(FOND_ENTETE), BORD
            c.alignment = Alignment(vertical="center")
            ws.column_dimensions[get_column_letter(j)].width = large
        ws.row_dimensions[r].height = 24

    # --- Chercher

    def chercher(self):
        ws = self.feuille("chercher", self.inv.nom or "Cryothèque", self.t("regle_chercher"), 8)
        colonnes = [("quoi", 32), ("nature", 10), ("piece", 26), ("appareil", 18), ("ou", 40), ("dans", 34),
                    ("tags", 26), ("notes", 40)]
        case = ws["A4"]
        ws.merge_cells("A4:D4")
        ws.row_dimensions[4].height = 34
        case.font, case.fill = Font(name="Calibri", size=18, bold=True, color=ENCRE), remplir("FFF7CC")
        case.alignment = Alignment(vertical="center", indent=1)
        for j in range(1, 5):
            ws.cell(4, j).border = Border(top=CADRE, bottom=CADRE, left=CADRE if j == 1 else None,
                                          right=CADRE if j == 4 else None)
        case.protection = Protection(locked=False)
        case.number_format = "@"
        for j, cle in ((1, "pieces"), (3, "appareils"), (4, "toutes_boites"), (5, "tous_tubes")):
            lier(ws.cell(5, j, "→ " + self.nom(cle)), self.nom(cle), "A1", size=11)
        ws.row_dimensions[5].height = 22
        self.entetes(ws, PREMIERE_REPONSE - 1, colonnes)
        # Colonne masquée : les mots cherchés, sans accents ni majuscules, un par cellule.
        propre = "LOWER(TRIM($A$4))"
        for accent, lettre in SANS_ACCENT:
            propre = f'SUBSTITUTE({propre},"{accent}","{lettre}")'
        ws["J1"] = f'=IF($A$4="","§§§",{propre})'
        for k in range(4):
            ws[f"J{k + 2}"] = f'=TRIM(MID(SUBSTITUTE($J$1," ",REPT(" ",99)),{k * 99 + 1},99))'
        listes = (self.boites_, self.tubes_)
        # Position des colonnes utiles, dans l'ordre des réponses, pour les boîtes puis pour les tubes.
        rangs = []
        for liste, nature in zip(listes, ("boite", "tube")):
            nom = quote_sheetname(liste.title)
            fin = max(liste.max_row, 5, *liste._rangees_pretes)
            plage = lambda lettre, nom=nom, fin=fin: f"{nom}!${lettre}$5:${lettre}${fin}"
            rangs.append(dict(plage=plage, **self.reperes[nature]))
        # K6 et K7 : la ligne dont le nom est exactement ce qu'on cherche, sinon commence ainsi, sinon contient ces mots de suite.
        # K2 et K3 : 1 quand c'est bien son nom. J6 et J7 : nombre de réponses. K1 : 1 si un tube passe devant les boîtes.
        for k, r in enumerate(rangs):
            texte = r["plage"](r["texte"])
            essais = [f'MATCH({motif},{texte},0)' for motif in ('$J$1&" *"', '$J$1&"*"', '"*"&$J$1&"*"')]
            ws[f"K{6 + k}"] = f'=IF($A$4="",0,IFERROR({essais[0]},IFERROR({essais[1]},IFERROR({essais[2]},0))))'
            ws[f"K{2 + k}"] = f'=IF($K${6 + k}>0,IF(LEFT(INDEX({texte},$K${6 + k}),LEN($J$1))=$J$1,1,0),0)'
            ws[f"J{6 + k}"] = f"=MAX({r['plage'](r['compte'])})+IF($K${6 + k}>0,1,0)"
        ws["K1"] = "=IF($K$3>$K$2,1,0)"
        ws["E4"] = (f'=IF($A$4="","{self.t("chercher_exemple")}",IF($J$6+$J$7=0,"{self.t("chercher_rien")}",'
                    f'$J$6+$J$7&" {self.t("chercher_nombre")}"&IF($J$6+$J$7>{REPONSES}," {self.t("chercher_trop")}","")))')
        ws["E4"].font = police(size=12, italic=True, color=GRIS)
        ws["E4"].alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        ws.merge_cells("E4:H4")
        for n in range(1, REPONSES + 1):
            r = PREMIERE_REPONSE + n - 1
            # Numéro de ligne dans la liste des boîtes, sinon dans celle des tubes ; le nom exact d'abord.
            boites, tubes = (rang["plage"](rang["compte"]) for rang in rangs)
            ws[f"J{r}"] = (f"=IF(OR({n}<=$K$1,{n}>$K$1+$J$6),0,IF(AND($K$6>0,{n}-$K$1=1),$K$6,"
                           f"MATCH({n}-$K$1-IF($K$6>0,1,0),{boites},0)))")
            premier = "$K$7" if n == 1 else "0"
            ws[f"K{r}"] = (f"=IF({n}<=$K$1,{premier},IF(OR({n}<=$K$1+$J$6,{n}>$J$6+$J$7),0,"
                           f"IF(AND($K$7>0,{n}-$J$6=1),$K$7,MATCH({n}-$J$6-IF($K$7>0,1,0),{tubes},0))))")
            for j, champ in enumerate(("quoi", "nature", "piece", "appareil", "ou", "dans", "tags", "notes"), 1):
                morceaux = []
                for lettre, rang in zip("JK", rangs):
                    if champ == "quoi":
                        morceaux.append(f"HYPERLINK(INDEX({rang['plage'](rang['lien'])},${lettre}{r}),"
                                        f"INDEX({rang['plage'](rang['quoi'])},${lettre}{r}))")
                    else:
                        morceaux.append(f"INDEX({rang['plage'](rang[champ])},${lettre}{r})&\"\"")
                c = ws.cell(r, j, f'=IF($J{r}>0,{morceaux[0]},IF($K{r}>0,{morceaux[1]},""))')
                c.font = police(size=11, bold=True, color=BLEU, underline="single") if j == 1 else police(size=11)
                c.alignment = Alignment(vertical="center")
            ws.row_dimensions[r].height = 19
        fin = PREMIERE_REPONSE + REPONSES - 1
        ws.conditional_formatting.add(f"A{PREMIERE_REPONSE}:H{fin}", FormulaRule(
            formula=[f'$A{PREMIERE_REPONSE}<>""'], border=Border(bottom=FIN), fill=remplir("F8FAFC")))
        for lettre in "JK":
            ws.column_dimensions[lettre].hidden = True
        ws.freeze_panes = f"A{PREMIERE_REPONSE}"
        for choix in ws.sheet_view.selection:
            choix.activeCell = choix.sqref = "A4"
        ws.print_area = f"A1:H{fin}"
        proteger_feuille(ws)

    # --- Pièces

    def pieces_(self):
        ws = self.feuille("pieces", self.t("titre_pieces"), self.t("regle_pieces"), 22)
        ws.sheet_view.zoomScale = 90
        lier(ws.cell(3, 1, self.t("lien_chercher")), self.nom("chercher"), "A4", size=11)
        for j in range(1, COLONNES_PIECE + 12):
            ws.column_dimensions[get_column_letter(j)].width = 9
        r, large = 5, COLONNES_PIECE
        for piece, apps in self.pieces.items():
            c = ws.cell(r, 1)
            ecrire_cellule(c, piece)
            for j in range(1, large + 1):
                ws.cell(r, j).fill = remplir(FOND_ENTETE)
            c.font = police(bold=True, size=14, color="FFFFFF")
            c.alignment = Alignment(vertical="center")
            ws.row_dimensions[r].height = 24
            r += 2
            vues, col = [], 1
            for a in apps:
                groupes, blocs = mise_en_page(self.inv.de_appareil(a.id), a)
                zones = _zones(blocs, a.type)
                n = len(groupes) if any(len(cs) > 1 for _l, cs in zones) else 1
                n = max(4, n) if n != 3 else 6
                if col > 1 and col + n > large:
                    r, vues, col = self._rangee(ws, r, vues), [], 1
                vues.append((col, n, a, zones))
                col += n + 2
            r = self._rangee(ws, r, vues)
        if not self.apps:
            ws.cell(r, 1, self.t("sommaire_vide")).font = police(italic=True, color=GRIS)
        ws.freeze_panes = "A4"
        proteger_feuille(ws)

    def _rangee(self, ws, r, vues):
        """Une rangée d'appareils posés sur le même sol ; renvoie la première ligne libre."""
        haut = max((len(zones) for *_x, zones in vues), default=0)
        for c0, n, a, zones in vues:
            chemin = self.chemins[a.id]
            c = ws.cell(r, c0)
            ecrire_cellule(c, a.nom)
            lier(c, onglet("plan", self.L), "A1", chemin, bold=True, size=13)
            fiche = [textes.temperature(a, self.L), self.t("places_libres").format(n=self.libres(a.id))]
            poses = {}
            for o in self.objets.get(a.id, ()):
                poses[o.plateau] = poses.get(o.plateau, 0) + 1
            if self.objets.get(a.id):
                n_objets = len(self.objets[a.id])
                fiche.append(self.t("compte_objets" if n_objets > 1 else "compte_objet").format(n=n_objets))
            ecrire_cellule(ws.cell(r + 1, c0), " · ".join(x for x in fiche if x))
            ws.cell(r + 1, c0).font = police(size=9, color=GRIS)
            premiere = rr = r + 2 + haut - len(zones)
            for libelle, cs in zones:
                c = ws.cell(rr, c0)
                ecrire_cellule(c, nom_de_tiroir(libelle, a, self.L, self.inv.tiroirs_de(a.id)).replace("\n", " — ")
                               if a.type == "tiroirs" else libelle)
                c.font, c.fill = police(size=9, bold=True), remplir(FOND_RACK)
                c.alignment = Alignment(vertical="center", shrink_to_fit=True)
                # Deux racks larges plutôt que deux petits et du vide.
                pas = n // len(cs) if cs and n % len(cs) == 0 and set(cs) == set(range(len(cs))) else 1
                for g in range(n // pas):
                    c = ws.cell(rr, c0 + 1 + g * pas)
                    if pas > 1:
                        ws.merge_cells(start_row=rr, start_column=c.column, end_row=rr, end_column=c.column + pas - 1)
                    c.border, c.alignment = BORD, CENTRE
                    cases = [x for x in cs.get(g, ("", ()))[1] if x.existe]
                    if not cases:
                        c.fill = HACHURE
                        continue
                    m = sum(1 for x in cases if x.boite)
                    # Une étagère se partage entre boîtes et objets posés ; elle est seule sur sa ligne.
                    k = 0 if a.hierarchie_libre or cases[0].cle[1] is not None else poses.get(cases[0].cle[0] or cases[0].cle[2], 0)
                    objets = self.t("compte_objets" if k > 1 else "compte_objet").format(n=k)
                    c.value = " · ".join(x for x in (f"{m} / {len(cases)}" if m or not k else "", objets if k else "") if x)
                    c.fill = _teinte(min(m + k, len(cases)), len(cases))
                    lieu = self.ou.get(_cle(a, next((x for x in cases if x.boite), cases[0])))
                    if lieu:
                        lier(c, *lieu, chemin, size=9, bold=bool(m or k), color=ENCRE if m or k else GRIS)
                ws.row_dimensions[rr].height = 20
                rr += 1
            for x in range(premiere, rr):       # la carrosserie
                for j in range(c0, c0 + n + 1):
                    c = ws.cell(x, j)
                    c.border = Border(left=CADRE if j == c0 else FIN, right=CADRE if j == c0 + n else FIN,
                                      top=CADRE if x == premiere else FIN, bottom=CADRE if x == rr - 1 else FIN)
        return r + haut + 4

    # --- Listes

    def appareils(self):
        colonnes = [("appareil", 24), ("type", 26), ("temperature", 19), ("boites", 9), ("libres", 13),
                    ("remplissage", 22), ("tubes_notes", 13), ("surtout", 34)]
        ws = self.feuille("appareils", self.t("titre_appareils"), self.t("regle_appareils"), len(colonnes))
        lier(ws.cell(3, 1, self.t("lien_chercher")), self.nom("chercher"), "A4", size=11)
        self.entetes(ws, 4, colonnes)
        personnes = {t.nom for t in self.inv.tags if t.categorie in ("Personne", "Person")}
        r = 5
        for piece, apps in self.pieces.items():
            ecrire_cellule(ws.cell(r, 1), piece)
            ws.cell(r, 1).font = police(bold=True, size=12)
            for j in range(1, len(colonnes) + 1):
                ws.cell(r, j).fill = remplir(FOND_RACK)
            ws.row_dimensions[r].height = 22
            r += 1
            for a in apps:
                boites, total, gens = self.par_app.get(a.id, []), self.places.get(a.id, 0), {}
                for b in boites:
                    for t in b.tags:
                        if t in personnes:
                            gens[t] = gens.get(t, 0) + 1
                notes = sum(self.comptes[b.id] for b in boites)
                valeurs = [a.nom, valeur("type_appareil", a.type, self.L), textes.temperature(a, self.L), len(boites),
                           self.libres(a.id), 1 - self.libres(a.id) / total if total else 0, notes or None,
                           ", ".join(sorted(gens, key=lambda n: (-gens[n], n))[:3])]
                for j, v in enumerate(valeurs, 1):
                    c = ws.cell(r, j)
                    if v not in (None, ""):
                        ecrire_cellule(c, v)
                    c.font, c.border, c.alignment = police(size=11), BORD, Alignment(vertical="center")
                ws.cell(r, 6).number_format = "0%"
                ws.row_dimensions[r].height = 19
                lier(ws.cell(r, 1), onglet("plan", self.L), "A1", self.chemins[a.id], bold=True, size=11)
                r += 1
        ws.conditional_formatting.add(f"F5:F{max(5, r)}", DataBarRule("num", 0, "num", 1, color="93C1E6"))
        ws.freeze_panes = "B5"
        ws.print_title_rows = "4:4"
        proteger_feuille(ws)

    def _liste(self, cle, colonnes):
        ws = self.feuille(cle, self.nom(cle), self.t("regle_" + cle), 6)
        lier(ws.cell(3, 1, self.t("lien_chercher")), self.nom("chercher"), "A4", size=11)
        self.entetes(ws, 4, colonnes)
        self.colonnes = len(colonnes)
        self.rangees = ecrivain.Rangees(ws)
        ws._derniere_colonne = self.colonnes + 3
        self.corps = self.rangees.style("corps", font=self.police10)
        self.jour = self.rangees.style("jour", font=self.police10, number_format=FORMAT_DATE)
        self.mots = quote_sheetname(self.nom("chercher"))
        n = self.colonnes
        self.lettre, self.compte = get_column_letter(n + 1), get_column_letter(n + 2)
        return ws

    def style_lien(self, taille=10, gras=False, encre=BLEU, fond=None):
        return self.rangees.style((taille, gras, encre, fond), font=police(underline="single", size=taille, color=encre, **({"bold": True} if gras else {})),
                                  **({"fill": remplir(fond)} if fond else {}))

    def _ligne(self, ws, r, valeurs, lien, texte, liens):
        """Une réponse possible : ses colonnes visibles, puis le texte où chercher, le compteur et l'adresse du lien.
        liens : {colonne: (style, lien)} des colonnes cliquables."""
        n, mots, lettre, compte = self.colonnes, self.mots, self.lettre, self.compte
        cellules = [(j, v, *(liens.get(j) or (self.jour if isinstance(v, date) else self.corps, None))) for j, v in enumerate(valeurs, 1)]
        cellules.append((n + 1, " ".join(_sans_accent(str(x)) for x in texte if x)[:2000], 0, None))
        trouve = "*".join(f"SEARCH({mots}!$J${k},{lettre}{r})" for k in range(2, 6))
        # La meilleure réponse, déjà placée en tête de la page Chercher, n'est pas comptée une seconde fois.
        meilleure = f"{mots}!$K${6 if self.boites_ is ws else 7}"
        cellules.append((n + 2, f"={f'{compte}{r - 1}+' if r > 5 else '0+'}ISNUMBER({trouve}/(ROW()-4<>{meilleure}))", None, None))
        fichier, feuille, cellule = lien
        cellules.append((n + 3, f"{fichier}#{quote_sheetname(feuille)}!{cellule}", 0, None))
        self.rangees.ajouter(r, cellules)

    def _finir(self, ws, r):
        n = self.colonnes
        for j in range(n + 1, n + 4):
            ws.column_dimensions[get_column_letter(j)].hidden = True
        ws.auto_filter.ref = f"A4:{get_column_letter(n)}{max(5, r - 1)}"
        ws.freeze_panes = "B5"
        ws.print_title_rows = "4:4"
        # Filtrer et chercher restent permis.
        proteger_feuille(ws, autoFilter=False)

    def boites(self):
        colonnes = [("quoi", 30), ("piece", 26), ("appareil", 16), ("ou", 40), ("adresse", 20), ("tubes", 11),
                    ("tags", 28), ("alerte", 18), ("date", 12), ("notes", 44), ("nature", 9)]
        ws = self.boites_ = self._liste("toutes_boites", colonnes)
        L, inv = self.L, self.inv
        dedans = {}
        for tube in inv.tubes:      # chercher « sérum » ou une personne trouve aussi les boîtes qui en contiennent
            if tube.statut in STATUTS_DANS_LA_BOITE:
                dedans.setdefault(tube.boite, set()).update((tube.type_echantillon, *tube.tags))
        r = 5
        for b in sorted((b for b in inv.boites if b.appareil in self.apps), key=lambda b: (
                self.rang[b.appareil], b.chemin or tuple(n or 0 for n in (b.etage, b.rack, b.tiroir, b.place)))):
            a = self.apps[b.appareil]
            tag = inv.tag_principal(b, "Personne" if L == "fr" else "Person") or inv.tag_principal(b)
            alertes = [valeur("etat_boite", "precieuse", L)] if b.etat == "precieuse" else []
            if b.risque != "aucun":
                alertes.append("⚠ " + valeur("risque", b.risque, L))
            piece, adresse, tags = self.piece_de[a.id], inv.adresse_boite(b), b.tags + inv.tags_herites_boite(b)
            cle = (a.id, " › ".join(map(str, b.chemin))) if b.chemin else (a.id, b.etage, b.rack, b.tiroir, b.place)
            lieu, chemin = self.ou.get(cle, (onglet("plan", L), "A1")), self.chemins[a.id]
            couleur = tag.couleur if tag else FOND_BOITE_SANS_TAG
            liens = {1: (self.style_lien(gras=True, encre=encre_sur(couleur), fond=couleur), (chemin, *lieu))}
            if b.detaillee and b.id in self.tubes_ou:
                liens[6] = (self.style_lien(), (chemin, *self.tubes_ou[b.id]))
            self._ligne(ws, r, [b.contenu, piece, a.nom, place_en_clair(a, b, L, self.supports_de(a.id, b.cle)), adresse,
                                inv.remplissage(b, self.comptes[b.id]) or None, ", ".join(dict.fromkeys(tags)) or None,
                                " · ".join(alertes) or None, b.date_entree, b.remarques or None, self.t("nature_boite")],
                        (chemin, *lieu), (b.contenu, piece, a.nom, adresse, *tags, *alertes, b.remarques, inv.format_cherchable(b),
                                           *sorted(filter(None, dedans.get(b.id, ())))), liens)
            r += 1
        etage = "etage"
        for o in sorted((o for o in inv.objets_poses if o.appareil in self.apps),
                        key=lambda o: (self.rang[o.appareil], o.plateau, o.rangee, o.colonne)):
            a = self.apps[o.appareil]
            nom, piece = o.nom + (f" × {o.quantite}" if (o.quantite or 1) > 1 else ""), self.piece_de[a.id]
            ou = f"{etiquette(etage if a.type not in ('paillasse', 'tiroirs') else 'etagere', L, a.type, a.libelles_niveaux)} {o.plateau}"
            lieu = self.etage_ou.get((a.id, o.plateau), (onglet("plan", L), "A1"))
            self._ligne(ws, r, [nom, piece, a.nom, ou, None, None, ", ".join(o.tags) or None, None, None,
                                self.t("objet_pose").format(rang=o.rangee, col=o.colonne), self.t("nature_objet")],
                        (self.chemins[a.id], *lieu), (nom, piece, a.nom, *o.tags),
                        {1: (self.style_lien(gras=True, encre=ENCRE), (self.chemins[a.id], *lieu))})
            r += 1
        self._finir(ws, r)

    def tubes(self):
        from programme import metier
        colonnes = [("tube", 26), ("boite", 28), ("position", 10), ("piece", 26), ("appareil", 16), ("ou", 40),
                    ("type", 20), ("tags", 24), ("congele", 12), ("notes", 40), ("nature", 9), ("dans", 34)]
        ws = self.tubes_ = self._liste("tous_tubes", colonnes)
        L, inv = self.L, self.inv
        boites = {b.id: (b, self.apps[b.appareil]) for b in inv.boites if b.appareil in self.apps}
        r, connus, gras = 5, {}, self.style_lien(gras=True, encre=ENCRE)
        presents = [t for t in inv.tubes if t.boite in boites and t.statut in STATUTS_DANS_LA_BOITE]
        for t in sorted(presents, key=lambda t: (self.rang[boites[t.boite][1].id], boites[t.boite][0].chemin or tuple(
                getattr(boites[t.boite][0], k) or 0 for k in ("etage", "rack", "tiroir", "place")), t.boite,
                t.ligne or 0, t.colonne or 0)):
            b, a = boites[t.boite]
            if b.id not in connus:
                connus[b.id] = (self.piece_de[a.id], place_en_clair(a, b, L, self.supports_de(a.id, b.cle)), inv.adresse_boite(b), inv.tags_herites_boite(b))
            piece, ou, adresse, herites = connus[b.id]
            tags = list(dict.fromkeys([*t.tags, *b.tags, *herites]))     # à qui est ce tube : souvent, la boîte le dit
            position = metier.texte_position(inv, b.gabarit, t.ligne, t.colonne, b)
            place = (a.id, " › ".join(map(str, b.chemin))) if b.chemin else (a.id, b.etage, b.rack, b.tiroir, b.place)
            lieu = self.position_ou.get(t.id) or self.tubes_ou.get(b.id) or self.ou.get(place) or (onglet("plan", L), "A1")
            note = " · ".join(x for x in (valeur("statut_tube", "sorti", L) if t.statut == "sorti" else "", t.notes) if x)
            dans = self.t("dans_boite").format(boite=b.contenu, position=position or "—")
            self._ligne(ws, r, [t.nom, b.contenu, position, piece, a.nom, ou, t.type_echantillon, ", ".join(tags) or None,
                                t.date_congelation, note or None, self.t("nature_tube"), dans],
                        (self.chemins[a.id], *lieu),
                        (t.nom, b.contenu, adresse, piece, a.nom, t.type_echantillon, *tags, t.notes,
                         *(str(v) for k, v in t.champs.items() if k != CHAMP_MICROTUBES)), {1: (gras, (self.chemins[a.id], *lieu))})
            r += 1
            for i, m in enumerate(microtubes(t), 1):    # rangés dans ce Falcon : ils se cherchent comme les autres
                vise = self.position_ou.get((t.id, m.id), lieu)
                rang, dedans = f"{position or t.nom} · {i}", self.t("liste_dans").format(nom=t.nom, boite=b.contenu)
                self._ligne(ws, r, [m.nom, dedans, rang, piece, a.nom, ou, self.t("liste_microtube"),
                                    ", ".join(dict.fromkeys([*m.tags, *tags])) or None, None,
                                    valeur("statut_tube", "sorti", L) if m.statut == "sorti" else None, self.t("nature_tube"),
                                    self.t("dans_boite").format(boite=dedans, position=rang)],
                            (self.chemins[a.id], *vise),
                            (m.nom, t.nom, b.contenu, adresse, piece, a.nom, *m.tags, *tags, *map(str, m.champs.values())),
                            {1: (gras, (self.chemins[a.id], *vise))})
                r += 1
        self._finir(ws, r)
        ws.column_dimensions["K"].hidden = ws.column_dimensions["L"].hidden = True

    def octets(self):
        self.reperes = dict(
            boite=dict(quoi="A", nature="K", piece="B", appareil="C", ou="D", dans="E", tags="G", notes="J",
                       texte="L", compte="M", lien="N"),
            tube=dict(quoi="A", nature="K", piece="D", appareil="E", ou="F", dans="L", tags="H", notes="J",
                      texte="M", compte="N", lien="O"))
        self.boites()
        self.tubes()
        self.chercher()
        self.pieces_()
        self.appareils()
        self.wb._sheets = [self.wb[self.nom(c)] for c in ("chercher", "pieces", "appareils", "toutes_boites", "tous_tubes")]
        for i, ws in enumerate(self.wb.worksheets):
            ws.sheet_view.tabSelected = i == 0
        self.wb.active = 0
        self.boites_.column_dimensions["K"].hidden = True
        self.wb.calculation.fullCalcOnLoad = True
        # Une version d'avant affiche ce rôle quand elle refuse le classeur : il dit quoi faire à qui l'a encore ouverte.
        feuille_technique(self.wb, self.inv, self.t("role_accueil"), self.inv.revision)
        proteger_feuille(self.wb.worksheets[-1])
        proteger_classeur(self.wb)
        return ecrivain.enregistrer(self.wb)


def construire(inv, registre, cases, grilles):
    """Octets de la page d'entrée, d'après les classeurs d'appareil tels qu'ils viennent d'être écrits."""
    with inv.fige():
        return _Page(inv, registre, cases, grilles).octets()
