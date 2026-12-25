"""Feuilles de tubes du classeur d'un appareil.

« Tubes étage N » : les boîtes vues de dessus. Une case carrée = une place, à la couleur du bouchon du tube ; ce que
contient un Falcon est dessiné sous sa boîte. « Liste des tubes » : les mêmes, un par ligne, à filtrer et à compléter.

Première ligne d'une case = nom du tube, qui se corrige dans Excel ; les petites lignes en dessous viennent du logiciel.
"""

import json

from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from . import catalogue, ecrivain, textes
from .ecriture import (BLEU, BORD, ENCRE, FOND_ENTETE, FOND_RACK, FORMAT_DATE, GRIS, POLICE, ROUGE, STATUTS_DANS_LA_BOITE,
                       details_tube, encre_sur, habiller, lier, niveau_grille, normaliser_simple, place_en_clair, police,
                       remplir, tags_texte, tous_onglets_tubes)
from .modele import CHAMP_MICROTUBES, etiquette, lettre_ligne, microtubes
from .schema import onglet, valeur
from .supports import Reperes
from .texte_securise import ecrire_cellule

COTE = 76                   # points : entre ce que Windows et le Mac affichent pour la largeur ci-dessous
LARGEUR = 13.71
PETIT_COTE, PETITE_LARGEUR, MAX_GRANDES = 51, 9.14, 12     # au-delà de douze colonnes (plaques), cases plus petites
MINIMUM = 9                 # colonnes occupées par les titres, même au-dessus d'une boîte de quatre places
SANS_COULEUR = "D5DEE8"     # tube dont la couleur du bouchon n'est pas notée
LIBRE = "FAFBFC"
LIGNE_ENTETE_LISTE = 4      # connue de la lecture : une colonne ajoutée à droite s'y reconnaît
COLONNES_LISTE = (("couleur", 4), ("nom", 30), ("boite", 28), ("position", 13), ("emplacement", 36), ("type", 22),
                  ("congele", 14), ("statut", 11), ("tags_boite", 26), ("tags", 26))

_TIRETS = Side(style="dashed", color="C3CCD6")
_CADRE = Side(style="medium", color="FFFFFF")
BORD_LIBRE = Border(left=_TIRETS, right=_TIRETS, top=_TIRETS, bottom=_TIRETS)
BORD_TUBE = Border(left=_CADRE, right=_CADRE, top=_CADRE, bottom=_CADRE)
BORD_ROUGE = Border(left=ROUGE, right=ROUGE, top=ROUGE, bottom=ROUGE)
CENTRE = Alignment(horizontal="center", vertical="center", wrap_text=True)
GAUCHE = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)


def _contamine(t):
    return any(normaliser_simple(x) == "contamine" for x in t.tags)


def _taille(nom, petite):
    """Un nom court se lit de loin ; un nom long tient encore dans la case."""
    grande = 14 if len(nom) <= 8 else 12 if len(nom) <= 12 else 11 if len(nom) <= 22 else 10 if len(nom) <= 40 else 8
    return min(grande, 8) if petite else grande


def texte_case(t, langue, contenu=0):
    """Texte complet d'une case : le nom, puis les détails tenus par le logiciel."""
    lignes = [t.nom, details_tube(t, langue)]
    if _contamine(t):
        lignes.append("⚠ contaminé" if langue == "fr" else "⚠ contaminated")
    if contenu:
        lignes.append(textes.t("falcon_dedans", langue).format(n=contenu))
    return "\n".join(x for x in lignes if x)


def _en_deux_tailles(cellule, texte, encre, petite, italique=False):
    """Nom en gras, détails en petit : dans la même cellule, sans rien changer au texte relu."""
    nom, _, suite = texte.partition("\n")
    taille = _taille(nom, petite)
    if not suite:
        ecrire_cellule(cellule, nom)
        return taille
    encre = "FF" + encre
    cellule.value = CellRichText(
        TextBlock(InlineFont(rFont=POLICE, b=True, i=italique or None, sz=taille, color=encre), nom),
        TextBlock(InlineFont(rFont=POLICE, sz=7 if petite else 8, color=encre), "\n" + suite))
    return taille


class _Feuilles:
    def __init__(self, wb, inv, app, places, reperes):
        self.wb, self.inv, self.app, self.L = wb, inv, app, inv.langue
        self.places, self.reperes, self.reperes_places = places, reperes, Reperes(inv, app.id)
        self.modeles, self.grilles, self.titres = {}, [], []
        self.teintes = catalogue.teintes_bouchons(inv.palettes)
        self.cellule_du_tube = {}       # tube → (onglet, cellule), pour la liste
        self.entrees = {}               # tube → sa ligne de l'onglet technique
        self.dedans = {}
        for t in inv.tubes:
            if t.statut in STATUTS_DANS_LA_BOITE:
                self.dedans.setdefault(t.boite, {})[(t.ligne, t.colonne) if t.ligne else t.id] = t

    def teinte(self, bouchon):
        return (self.teintes.get(bouchon) or (bouchon if catalogue.couleur_libre(bouchon) else "")
                or SANS_COULEUR).lstrip("#").upper()

    # --- Une case carrée

    def case(self, c, t, ouverte, petite, contenu=0):
        """Dessine la place d'un tube (ou une place libre) et renvoie le texte écrit."""
        if t is None:
            habiller(c, self.modeles, ("libre", ouverte), border=BORD_LIBRE, alignment=CENTRE, fill=remplir(LIBRE),
                     font=police(size=8 if petite else 11, bold=True), protection=Protection(locked=not ouverte))
            return None
        texte = texte_case(t, self.L, contenu)
        fond, sorti, rouge = self.teinte(t.bouchon), t.statut == "sorti", _contamine(t)
        encre = ENCRE if sorti else encre_sur(fond)
        taille = _en_deux_tailles(c, texte, encre, petite, sorti)
        # Un tube sorti garde sa place : hachures à la couleur de son bouchon, sur fond blanc.
        rayure = "9CA3AF" if encre_sur(fond) == ENCRE and fond in ("FFFFFF", SANS_COULEUR) else fond
        habiller(c, self.modeles, ("tube", fond, sorti, rouge, taille, ouverte),
                 border=BORD_ROUGE if rouge else BORD if fond == "FFFFFF" or sorti else BORD_TUBE, alignment=CENTRE,
                 fill=PatternFill("lightUp", fgColor=rayure, bgColor="FFFFFF") if sorti else remplir(fond),
                 font=police(size=taille, bold=True, italic=sorti, color=encre), protection=Protection(locked=not ouverte))
        return texte

    def bandeau(self, ws, r, texte, fond, encre, taille, hauteur, fin, gras=True):
        c = ws.cell(row=r, column=1)
        ecrire_cellule(c, texte)
        for j in range(1, fin + 1):
            ws.cell(row=r, column=j).fill = remplir(fond)
        c.font, c.alignment = police(bold=gras, size=taille, color=encre), Alignment(vertical="center", indent=1)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=fin)
        ws.row_dimensions[r].height = hauteur
        return c

    # --- Une feuille : un étage, un tiroir ou un canister

    def feuille(self, numero, titre, boites):
        inv, L, app = self.inv, self.L, self.app
        ws = self.wb.create_sheet(titre)
        self.titres.append(titre)
        largeur = max((inv.g_boite(b.gabarit)["colonnes"] or 1 for b in boites), default=9)
        petite = largeur > MAX_GRANDES
        fin = max(largeur, MINIMUM) + 1
        ws.column_dimensions["A"].width = 6
        for j in range(2, fin + 1):
            ws.column_dimensions[get_column_letter(j)].width = PETITE_LARGEUR if petite else LARGEUR
        e = inv.etage(app.id, numero) if not app.hierarchie_libre else None
        niveau = (("Contenant" if L == "fr" else "Container") if app.hierarchie_libre else
                  etiquette("etage", L, app.type, app.libelles_niveaux))
        nom = f"{niveau} {numero}" + (f" — {e.nom}" if e and e.nom else "")
        ecrire_cellule(ws.cell(row=1, column=1), f"{app.nom} · {nom}{' :' if L == 'fr' else ':'} {textes.t('titre_tubes', L)}")
        ws.cell(row=1, column=1).font = police(bold=True, size=16)
        ws.row_dimensions[1].height = 24
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=fin)
        c = ws.cell(row=2, column=1, value=textes.t("regle_tubes", L))
        c.font, c.alignment = police(size=10, color=GRIS), Alignment(wrap_text=True, vertical="center")
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=fin)
        ws.row_dimensions[2].height = 30
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=3)       # lien vers le plan
        self.legende(ws, 3, 4)
        ws.row_dimensions[3].height = 24
        r = 5
        sommaire, r = self.sommaire(ws, r, boites, fin) if len(boites) > 1 else ({}, r)
        for i, b in enumerate(boites):
            if i:
                ws.row_breaks.append(Break(id=r - 1))       # à l'impression, une boîte par page
            debut = r
            r = self.boite(ws, titre, r, b, fin, petite)
            # Toute la hauteur de la boîte : Excel la montre alors depuis son titre, pas seulement sa première ligne.
            self.reperes[b.id] = (titre, f"A{debut}:A{r - 2}")
            if b.id in sommaire:
                lier(ws[sommaire[b.id]], *self.reperes[b.id], bold=True, size=10)
        ws.freeze_panes = "B4"
        ws.page_setup.orientation, ws.page_setup.paperSize = "portrait", ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:1"
        ws.sheet_view.showGridLines = False

    def legende(self, ws, r, colonne):
        """Ce que disent les cases, montré sur de vraies cases."""
        for cle, fond, bord in (("leg_bouchon", remplir("2459C4"), BORD_TUBE), ("leg_sans_bouchon", remplir(SANS_COULEUR), BORD_TUBE),
                                ("leg_place_libre", remplir(LIBRE), BORD_LIBRE),
                                ("leg_sorti", PatternFill("lightUp", fgColor="2459C4", bgColor="FFFFFF"), BORD),
                                ("leg_contamine", remplir("FFFFFF"), BORD_ROUGE)):
            c = ws.cell(row=r, column=colonne, value=textes.t(cle, self.L))
            c.fill, c.border, c.alignment = fond, bord, CENTRE
            c.font = police(size=8, bold=True, color="FFFFFF" if cle == "leg_bouchon" else ENCRE)
            colonne += 1

    def sommaire(self, ws, r, boites, fin):
        """Les boîtes de la feuille en étiquettes : un clic y descend."""
        L, cellules, par_rangee = self.L, {}, max(3, (fin - 1) // 3)
        c = self.bandeau(ws, r, textes.t("sommaire_boites", L).format(n=len(boites)), "FFFFFF", GRIS, 10, 18, fin)
        c.alignment = Alignment(vertical="center")
        r += 1
        for i, b in enumerate(boites):
            rang, co = r + i // par_rangee, 2 + 3 * (i % par_rangee)
            c = ws.cell(row=rang, column=co)
            ecrire_cellule(c, f"{b.contenu}  ·  {self.inv.remplissage(b, len(self.dedans.get(b.id, ())))}")
            for j in range(co, co + 3):
                ws.cell(row=rang, column=j).fill = remplir("EAF1F8")
                ws.cell(row=rang, column=j).border = Border(top=_CADRE, bottom=_CADRE, left=_CADRE if j == co else None,
                                                            right=_CADRE if j == co + 2 else None)
            c.alignment = Alignment(vertical="center", indent=1, shrink_to_fit=True)
            ws.merge_cells(start_row=rang, start_column=co, end_row=rang, end_column=co + 2)
            ws.row_dimensions[rang].height = 21
            cellules[b.id] = c.coordinate
        return cellules, r + (len(boites) - 1) // par_rangee + 2

    def boite(self, ws, titre, r, b, fin, petite):
        inv, L, app = self.inv, self.L, self.app
        g, dedans = inv.g_boite(b.gabarit), self.dedans.get(b.id, {})
        cote = PETIT_COTE if petite else COTE
        c = self.bandeau(ws, r, b.contenu, FOND_ENTETE, "FFFFFF", 16, 30, fin)
        if b.id in self.places:
            lier(c, *self.places[b.id], style=False)
        r += 1
        self.bandeau(ws, r, " · ".join(x for x in (place_en_clair(app, b, L, self.reperes_places(app.id, b.cle)), inv.adresse_boite(b),
                     textes.t("tubes_ranges", L).format(n=inv.remplissage(b, len(dedans)))) if x),
                     "D6E2EF", ENCRE, 11, 20, fin, gras=False)
        r += 1
        if b.remarques:
            c = self.bandeau(ws, r, b.remarques, "FFFFFF", GRIS, 9, 26, fin, gras=False)
            c.alignment = Alignment(wrap_text=True, vertical="center", indent=1)
            r += 1
        if g["genre"] != "grille" or not g["lignes"] or not g["colonnes"]:
            # Rangement libre (Falcon couchés, sachets…) : les tubes se suivent, sans position à respecter.
            self.bandeau(ws, r, textes.t("boite_libre", L), "FFFFFF", GRIS, 9, 18, fin, gras=False)
            r += 1
            rangees = sorted(dedans.values(), key=lambda t: t.nom)
            for debut in range(0, len(rangees), fin - 1):
                for co, t in enumerate(rangees[debut:debut + fin - 1], 2):
                    c = ws.cell(row=r, column=co)
                    self.case(c, t, False, petite, len(microtubes(t)))
                    self.cellule_du_tube[t.id] = (titre, c.coordinate)
                ws.row_dimensions[r].height = cote
                r += 1
        else:
            rangees = [dedans[p] for p in sorted((p for p in dedans if isinstance(p, tuple)))]
            r = self.grille(ws, titre, r, b, g, dedans, petite, cote)
        r = self.contenus(ws, titre, r, b, [t for t in rangees if microtubes(t)], fin, petite, cote)
        return r + 1

    def grille(self, ws, titre, r, b, g, dedans, petite, cote):
        inv, app = self.inv, self.app
        notation = b.notation_positions or app.notation_positions or inv.notation_positions
        sauter_i = b.sauter_i if b.sauter_i is not None else app.sauter_i if app.sauter_i is not None else inv.sauter_i
        for k in range(0, g["colonnes"] + 1):
            c = ws.cell(row=r, column=k + 1, value=k or None)
            habiller(c, self.modeles, "numero", font=police(bold=True, size=12), alignment=CENTRE, fill=remplir(FOND_RACK))
        ws.row_dimensions[r].height = 20
        r += 1
        for li in range(1, g["lignes"] + 1):
            ecrivain.ceder()
            c = ws.cell(row=r, column=1, value=(lettre_ligne(li, sauter_i) if notation != "numerique"
                                                else (li - 1) * g["colonnes"] + 1))
            habiller(c, self.modeles, "numero", font=police(bold=True, size=12), alignment=CENTRE, fill=remplir(FOND_RACK))
            ws.row_dimensions[r].height = cote
            for co in range(1, g["colonnes"] + 1):
                t = dedans.get((li, co))
                c = ws.cell(row=r, column=co + 1)
                ecrit = self.case(c, t, True, petite, len(microtubes(t)) if t else 0)
                entree = dict(onglet=titre, cellule=c.coordinate, boite=b.id, ligne=li, colonne=co,
                              tube=t.id if t else None, texte_ecrit=ecrit)
                self.grilles.append(entree)
                if t:
                    self.entrees[t.id] = entree
                    self.cellule_du_tube[t.id] = (titre, c.coordinate)
            r += 1
        return r

    def contenus(self, ws, titre, r, b, pleins, fin, petite, cote):
        """Les petits tubes rangés dans les Falcon de la boîte : un bandeau par Falcon, puis ses tubes en carrés."""
        L = self.L
        for t in pleins:
            petits, fond = microtubes(t), self.teinte(t.bouchon)
            position = self.position(b, t)
            r += 1
            c = self.bandeau(ws, r, textes.t("dans_falcon", L).format(
                nom=t.nom, position=f" ({position})" if position else "", n=len(petits)), "E8EDF3", ENCRE, 12, 24, fin)
            pastille = Side(style="thick", color=fond if fond != "FFFFFF" else "9CA3AF")
            for j in range(1, fin + 1):
                ws.cell(row=r, column=j).border = Border(left=pastille if j == 1 else None, bottom=pastille)
            lier(c, *self.cellule_du_tube[t.id], style=False)
            r += 1
            for debut in range(0, len(petits), fin - 1):
                c = ws.cell(row=r, column=1, value=debut + 1)
                habiller(c, self.modeles, "rang", font=police(size=9, color=GRIS), alignment=CENTRE)
                for co, m in enumerate(petits[debut:debut + fin - 1], 2):
                    c = ws.cell(row=r, column=co)
                    self.case(c, m, False, petite)
                    self.cellule_du_tube[t.id, m.id] = (titre, c.coordinate)
                ws.row_dimensions[r].height = cote
                r += 1
            if t.id in self.entrees:        # la page d'entrée mène ainsi droit au petit tube cherché
                self.entrees[t.id]["cellules_contenu"] = json.dumps(
                    {m.id: self.cellule_du_tube[t.id, m.id][1] for m in petits}, ensure_ascii=False)
        return r

    def position(self, b, t):
        from programme import metier
        return metier.texte_position(self.inv, b.gabarit, t.ligne, t.colonne, b)

    # --- La liste : un tube par ligne

    def liste(self, boites):
        """Tous les tubes de l'appareil, à filtrer. Nom, tags et variables s'y corrigent."""
        from programme import metier, variables
        inv, L = self.inv, self.L
        bibliotheque = variables.bibliotheque(inv)
        par_boite, cles = {}, {}
        for b in boites:
            siennes = dict.fromkeys(k for t in self.dedans[b.id].values() for k in [*t.variables_modele, *t.champs]
                                    if k in bibliotheque and k != CHAMP_MICROTUBES)
            par_boite[b.id] = set(siennes)
            cles.update(siennes)
        cles = list(cles)
        titre = onglet("liste_tubes", L)
        ws = self.wb.create_sheet(titre)
        derniere = len(COLONNES_LISTE) + len(cles)
        ecrire_cellule(ws.cell(row=1, column=1), f"{self.app.nom}{' :' if L == 'fr' else ':'} {textes.t('titre_liste_tubes', L)}")
        ws.cell(row=1, column=1).font = police(bold=True, size=16)
        c = ws.cell(row=2, column=1, value=textes.t("regle_liste_tubes", L))
        c.font = police(size=10, color=GRIS)
        ws.row_dimensions[1].height, ws.row_dimensions[2].height = 24, 18
        entetes = [(textes.t("liste_" + cle, L), largeur) for cle, largeur in COLONNES_LISTE]
        entetes += [(bibliotheque[k]["libelle"] + (f" ({bibliotheque[k]['unite']})" if bibliotheque[k].get("unite") else ""), 18)
                    for k in cles]
        for j, (texte, largeur) in enumerate(entetes, 1):
            c = ws.cell(row=LIGNE_ENTETE_LISTE, column=j)
            ecrire_cellule(c, texte or None)
            c.font, c.fill, c.alignment = police(bold=True, color="FFFFFF"), remplir(FOND_ENTETE), GAUCHE
            ws.column_dimensions[get_column_letter(j)].width = largeur
        ws.row_dimensions[LIGNE_ENTETE_LISTE].height = 32
        r = LIGNE_ENTETE_LISTE + 1
        rangs = {cle: j for j, (cle, _) in enumerate(COLONNES_LISTE, 1)}
        rangees = ecrivain.Rangees(ws)

        def ligne(t, valeurs, ouvertes, cible, italique=False):
            fond, cellules, connus = self.teinte(t.bouchon), [], rangees.styles
            for j in range(1, derniere + 1):
                v, ouverte = valeurs.get(j), j in ouvertes
                cle = fond if j == 1 else (ouverte, j == 2, italique, j == rangs["congele"], j == rangs["position"])
                numero = connus.get(cle)
                if numero is None:
                    numero = rangees.style(cle, fill=remplir(fond), border=BORD) if j == 1 else rangees.style(
                        cle, border=BORD, alignment=GAUCHE,
                        font=(police(underline="single", size=11, bold=True, color=BLEU) if j == rangs["position"] else
                              police(size=11, bold=j == 2 and not italique, color=ENCRE if ouverte or j == 2 else "4B5563")),
                        fill=remplir("FFFFFF" if ouverte else "F6F8FA"), protection=Protection(locked=not ouverte),
                        **({"number_format": FORMAT_DATE} if j == rangs["congele"] else {}))
                cellules.append((j, v if v not in ("", None) else ecrivain.VIDE, numero, (None, *cible) if j == rangs["position"] else None))
            rangees.ajouter(r, cellules)

        for b in boites:
            ou = place_en_clair(self.app, b, L, self.reperes_places(self.app.id, b.cle))
            de_la_boite = tags_texte(dict.fromkeys([*b.tags, *inv.tags_herites_boite(b)]))
            siennes = {k: len(COLONNES_LISTE) + 1 + i for i, k in enumerate(cles) if k in par_boite[b.id]}
            ranges = self.dedans[b.id].values()
            for t in sorted(ranges, key=lambda t: (t.ligne or 0, t.colonne or 0, t.nom)):
                place = self.position(b, t) or "—"
                valeurs = {rangs["nom"]: t.nom, rangs["boite"]: b.contenu, rangs["position"]: place, rangs["emplacement"]: ou,
                           rangs["type"]: t.type_echantillon or metier.nom_type_tube(inv, t.type_tube),
                           rangs["congele"]: t.date_congelation, rangs["statut"]: valeur("statut_tube", t.statut, L),
                           rangs["tags_boite"]: de_la_boite, rangs["tags"]: tags_texte(t.tags), **{j: t.champs.get(k) for k, j in siennes.items()}}
                ligne(t, valeurs, {rangs["nom"], rangs["tags"], *siennes.values()}, self.cellule_du_tube[t.id])
                refs = {"nom": rangs["nom"], "tags": rangs["tags"], **{"champ:" + k: j for k, j in siennes.items()}}
                entree = self.entrees.get(t.id)
                if entree is None:      # rangement libre : le tube ne s'écrit que dans la liste
                    entree = dict(onglet=titre, cellule=f"{get_column_letter(refs.pop('nom'))}{r}", boite=b.id, tube=t.id,
                                  texte_ecrit=t.nom)
                    self.grilles.append(entree)
                entree.update(onglet_liste=titre,
                              cellules_liste=json.dumps({k: f"{get_column_letter(j)}{r}" for k, j in refs.items()}, ensure_ascii=False),
                              valeurs_liste=json.dumps({k: str(valeurs[j]) for k, j in refs.items()
                                                        if valeurs[j] not in ("", None)}, ensure_ascii=False))
                r += 1
                for i, m in enumerate(microtubes(t), 1):
                    ligne(m, {rangs["nom"]: f"↳ {m.nom}", rangs["boite"]: textes.t("liste_dans", L).format(nom=t.nom, boite=b.contenu),
                              rangs["position"]: f"{place} · {i}", rangs["emplacement"]: ou, rangs["type"]: textes.t("liste_microtube", L),
                              rangs["statut"]: valeur("statut_tube", m.statut, L), rangs["tags_boite"]: de_la_boite, rangs["tags"]: tags_texte(m.tags),
                              **{len(COLONNES_LISTE) + 1 + n: m.champs.get(k) for n, k in enumerate(cles)}},
                          (), self.cellule_du_tube[t.id, m.id], True)
                    r += 1
        ws.auto_filter.ref = f"A{LIGNE_ENTETE_LISTE}:{get_column_letter(derniere)}{r - 1}"
        ws.freeze_panes = f"C{LIGNE_ENTETE_LISTE + 1}"
        ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = f"{LIGNE_ENTETE_LISTE}:{LIGNE_ENTETE_LISTE}"
        ws.sheet_view.showGridLines = False
        self.titres.append(titre)


def feuilles_tubes(wb, inv, app, places=None, reperes=None):
    """Ajoute au classeur les feuilles de tubes d'un appareil ; renvoie (titres, cases techniques).

    places : {boîte: (onglet, cellule)} sur le plan ; le titre de chaque boîte y ramène d'un clic.
    reperes : reçoit {boîte: (onglet, cellule)}, où chaque boîte commence ici."""
    f = _Feuilles(wb, inv, app, places or {}, {} if reperes is None else reperes)
    toutes = []
    for numero, titre in tous_onglets_tubes(inv).get(app.id, []):
        boites = sorted((b for b in inv.boites if b.appareil == app.id and niveau_grille(app, b) == numero
                         and ((app.type == "azote" and not app.hierarchie_libre) or b.detaillee)),
                        key=lambda b: b.chemin if app.hierarchie_libre else (b.rack or 0, b.tiroir or 0, b.place or 0))
        f.feuille(numero, titre, boites)
        toutes += [b for b in boites if f.dedans.get(b.id)]
    if toutes:
        f.liste(toutes)
    return f.titres, f.grilles
