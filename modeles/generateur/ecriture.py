"""Écriture des trois classeurs à partir d'un Inventaire."""

import csv
import json
import re
from copy import copy
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.protection import SheetProtection

from . import catalogue, schema, textes
from .modele import compter_tubes, etiquette, gabarit_boite, lettre_ligne, rangees_tiroirs
from .schema import Col, onglet, valeur, valeurs
from .texte_securise import ecrire_cellule, proteger_csv, sans_formule

# --- Styles ------------------------------------------------------------------

POLICE = "Calibri"
ENCRE = "1F2937"
GRIS = "6B7280"
FOND_ENTETE = "1F3A5F"
FOND_RACK = "E5EAF0"
FOND_BOITE_SANS_TAG = "F3F4F6"
FOND_TITRE_ETAGE = "CBD5E1"
FOND_MONTANT = "94A3B8"   # montants entre les racks, comme sur la façade
GENRES_HAUTS = ("falcon", "etagere_falcon")

FIN = Side(style="thin", color="9CA3AF")
EPAIS = Side(style="medium", color="1F2937")
ROUGE = Side(style="thick", color="C00000")
BORD = Border(left=FIN, right=FIN, top=FIN, bottom=FIN)
# Une place du plan tient sur deux cellules : le nom de la boîte en haut, ses tags en bas.
BORD_HAUT, BORD_BAS = Border(left=FIN, right=FIN, top=FIN), Border(left=FIN, right=FIN, bottom=FIN)
ROUGE_HAUT, ROUGE_BAS = Border(left=ROUGE, right=ROUGE, top=ROUGE), Border(left=ROUGE, right=ROUGE, bottom=ROUGE)
CENTRE_HAUT = Alignment(wrap_text=True, vertical="center", horizontal="center")
CENTRE_BAS = Alignment(horizontal="center", vertical="top", shrink_to_fit=True)


@lru_cache(maxsize=512)
def remplir(hexa):
    return PatternFill("solid", fgColor=hexa.lstrip("#").upper())


HACHURE = PatternFill("lightUp", fgColor="9CA3AF", bgColor="E5E7EB")
FORMAT_DATE = "DD/MM/YYYY"


@lru_cache(maxsize=512)
def police(**kw):
    kw.setdefault("name", POLICE)
    kw.setdefault("color", ENCRE)
    return Font(**kw)


def habiller(cellule, modeles, cle, **styles):
    """Pose police, fond, bordure… sur une cellule neuve. Des centaines de cellules d'une feuille se
    ressemblent : le style calculé pour la première est recopié sur les suivantes (même clé)."""
    if cle in modeles:
        cellule._style = copy(modeles[cle])
        return
    for nom, style in styles.items():
        setattr(cellule, nom, style)
    modeles[cle] = cellule._style


# --- Outils communs ------------------------------------------------------------

def nom_onglet_plan(nom_appareil, langue):
    brut = f"{onglet('plan', langue)} {nom_appareil}"
    return re.sub(r"[\[\]:*?/\\]", "-", brut)[:31]


def tags_texte(tags):
    return ", ".join(tags)


def ecrire_tableau(ws, colonnes, lignes, langue, listes=None):
    """En-têtes en ligne 1, figés, filtres automatiques ; une liste de dicts par clé."""
    for j, col in enumerate(colonnes, start=1):
        c = ws.cell(row=1, column=j, value=col.libelle(langue))
        c.font = police(bold=True, color="FFFFFF")
        c.fill = remplir(FOND_ENTETE if not col.calculee else "4B5563")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = BORD
        ws.column_dimensions[get_column_letter(j)].width = col.largeur
    ws.row_dimensions[1].height = 32
    styles = {}   # (gris, date) : style déjà posé dans ce tableau, recopié au lieu d'être recalculé
    for i, ligne in enumerate(lignes, start=2):
        for j, col in enumerate(colonnes, start=1):
            v = ligne.get(col.cle)
            if v in (None, ""):
                continue
            c = ws.cell(row=i, column=j)
            ecrire_cellule(c, v)
            gris, est_date = col.cle == "id" or col.calculee, isinstance(v, (date, datetime))
            cle = (gris, est_date, c.quotePrefix, c.number_format)
            if cle not in styles:
                c.font = police(color=GRIS if gris else ENCRE)
                if est_date:
                    c.number_format = FORMAT_DATE
                styles[cle] = c._style
            else:
                c._style = copy(styles[cle])
    ws.freeze_panes = "A2"
    derniere = get_column_letter(len(colonnes))
    ws.auto_filter.ref = f"A1:{derniere}{max(2, len(lignes) + 1)}"
    if listes:
        for cle_col, plage in listes.items():
            j = next(k for k, col in enumerate(colonnes, start=1) if col.cle == cle_col)
            lettre = get_column_letter(j)
            dv = DataValidation(type="list", formula1=plage, allow_blank=True,
                                showErrorMessage=False)
            dv.add(f"{lettre}2:{lettre}5000")
            ws.add_data_validation(dv)
    return ws


def feuille_listes(wb, langue, listes):
    """Onglet masqué contenant les listes de choix ; renvoie {nom: formule de plage}."""
    ws = wb.create_sheet(onglet("listes", langue))
    plages = {}
    for j, (nom, vals) in enumerate(listes.items(), start=1):
        ws.cell(row=1, column=j, value=nom).font = police(bold=True)
        for i, v in enumerate(vals, start=2):
            ws.cell(row=i, column=j, value=v)
        lettre = get_column_letter(j)
        plages[nom] = f"'{ws.title}'!${lettre}$2:${lettre}${len(vals) + 1}"
    ws.sheet_state = "hidden"
    return plages


def feuille_technique(wb, inv, classeur, revision=0):
    ws = wb.create_sheet(onglet("technique", inv.langue))
    lignes = [
        ("format", "Cryothèque"),
        ("version_schema", schema.VERSION_SCHEMA),
        ("classeur", classeur),
        ("inventaire_id", inv.id),
        ("inventaire_nom", inv.nom),
        ("langue", inv.langue),
        ("revision", revision),
        ("enregistre_le", inv.date.isoformat()),
        ("enregistre_par", inv.auteur),
    ]
    ws.cell(row=1, column=1, value="cle").font = police(bold=True)
    ws.cell(row=1, column=2, value="valeur").font = police(bold=True)
    for i, (k, v) in enumerate(lignes, start=2):
        ecrire_cellule(ws.cell(row=i, column=1), k)
        ecrire_cellule(ws.cell(row=i, column=2), v)
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 40
    ws.sheet_state = "hidden"


def feuille_lisez_moi(wb, titre, lignes):
    ws = wb.active
    ws.title = titre[0]
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 110
    c = ws.cell(row=1, column=2, value=titre[1])
    c.font = police(bold=True, size=16)
    for i, texte in enumerate(lignes, start=3):
        c = ws.cell(row=i, column=2, value=texte)
        gras = texte.startswith("■")
        c.font = police(bold=gras, size=11)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.sheet_view.showGridLines = False
    return ws


def enregistrer(wb, chemin):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    sans_formule(wb).save(chemin)


# --- Plan d'un appareil -------------------------------------------------------------

class Case:
    __slots__ = ("existe", "cle", "boite")

    def __init__(self, existe, cle=None, boite=None):
        self.existe, self.cle, self.boite = existe, cle, boite


def mise_en_page(inv, app):
    """Calcule groupes de colonnes et blocs de lignes du plan d'un appareil.

    Renvoie (groupes, blocs). groupes = [(position de rack ou None, nb de places)].
    blocs = [dict(titre, entetes={i_groupe: texte}, lignes=[(libellé, [[Case]*places par groupe])])].
    """
    boites = {(b.chemin or (b.etage, b.rack, b.tiroir, b.place)): b
              for b in inv.boites if b.appareil == app.id}
    etages = sorted((e for e in inv.etages if e.appareil == app.id), key=lambda e: e.numero)
    racks = [r for r in inv.racks if r.appareil == app.id]
    L = inv.langue

    if app.hierarchie_libre:
        contenants = [c for c in inv.contenants if c.appareil == app.id]
        enfants = {c.parent for c in contenants}

        def chemin_contenant(c):
            morceaux, courant, vus = [], c, set()
            while courant and courant.id not in vus:
                vus.add(courant.id)
                morceaux.append(courant)
                courant = inv.contenant(courant.parent) if courant.parent != app.id else None
            return list(reversed(morceaux))

        feuilles = [c for c in contenants if c.id not in enfants and c.capacite > 0]
        feuilles.sort(key=lambda c: tuple(x.numero for x in chemin_contenant(c)))
        capacite = max((c.capacite for c in feuilles), default=1)
        lignes = []
        for feuille in feuilles:
            chemin = chemin_contenant(feuille)
            numeros = tuple(c.numero for c in chemin)
            morceaux = []
            for profondeur, contenant in enumerate(chemin):
                libelle = (app.libelles_niveaux[profondeur] if profondeur < len(app.libelles_niveaux)
                           else ("Container" if L == "en" else "Contenant"))
                morceaux.append(f"{libelle} {contenant.numero}")
            tags = list(dict.fromkeys(t for contenant in chemin for t in contenant.tags))
            if tags:
                morceaux.append(" · ".join(tags))
            cases = [Case(p <= feuille.capacite, numeros + (p,), boites.get(numeros + (p,)))
                     for p in range(1, capacite + 1)]
            lignes.append((" › ".join(morceaux), [cases]))
        titre = "Contenants" if L == "fr" else "Containers"
        return [(None, capacite)], [dict(titre=titre, entetes={}, lignes=lignes)]

    if app.type == "tiroirs":
        tiroirs = inv.tiroirs_de(app.id)
        n = max((t.places for t in tiroirs), default=1)
        colonnes = max(1, min(getattr(app, "colonnes_tiroirs", 1) or 1, len(tiroirs) or 1))

        def cases_de(t):
            if t is None:
                return [Case(False, (None, None, None, p), None) for p in range(1, n + 1)]
            return [Case(p <= t.places, (None, None, t.numero, p),
                         boites.get((None, None, t.numero, p))) for p in range(1, n + 1)]

        rangees = [[t for t, _, _ in r] for r in rangees_tiroirs(app, tiroirs)]
        colonnes = max((len(r) for r in rangees), default=1)
        if colonnes == 1:
            lignes = [(f"T{r[0].numero}", [cases_de(r[0])]) for r in rangees]
            return [(None, n)], [dict(titre="", entetes={}, lignes=lignes)]
        # Façade de tiroirs : rangées de haut en bas, tiroirs de gauche à droite.
        lignes = []
        for rangee in rangees:
            rangee = rangee + [None] * (colonnes - len(rangee))
            presents = [t for t in rangee if t]
            libelle = (f"T{presents[0].numero}" if len(presents) == 1 else
                       f"T{presents[0].numero}–T{presents[-1].numero}")
            lignes.append((libelle, [cases_de(t) for t in rangee]))
        return [(None, n)] * colonnes, [dict(titre="", entetes={}, lignes=lignes)]

    positions = sorted({r.position for r in racks} |
                       {p for e in etages if e.disposition == "racks"
                        for p in range(1, e.capacite + 1)})
    if positions:
        groupes = []
        for pos in positions:
            places = [t.places for r in racks if r.position == pos for t in inv.tiroirs_de(r.id)]
            groupes.append((pos, max(places, default=inv.g_rack(app.gabarit_rack)["places"])))
    else:
        groupes = [(None, max((e.capacite for e in etages), default=1))]
    # Un étage ouvert d'un appareil mixte peut dépasser la largeur de tous les racks.
    # Prolonger le dernier groupe conserve les autres places et leurs adresses.
    largeur_ouverte = max((e.capacite for e in etages if e.disposition == "ouverte"), default=0)
    manque = largeur_ouverte - sum(n for _, n in groupes)
    if manque > 0:
        pos, n = groupes[-1]
        groupes[-1] = (pos, n + manque)
    total = sum(n for _, n in groupes)

    blocs = []
    for e in etages:
        cle_etage = "etagere" if app.type == "paillasse" else "etage"
        titre = f"{etiquette(cle_etage, L, app.type, app.libelles_niveaux)} {e.numero}"
        if e.nom:
            titre += f" — {e.nom}"
        if e.tags:
            titre += "\n" + " · ".join(e.tags)
        if e.disposition == "racks":
            entetes, par_rack = {}, {}
            for gi, (pos, _n) in enumerate(groupes):
                r = inv.rack_a(app.id, e.numero, pos)
                if r:
                    entetes[gi] = r.nom + (f"  ·  {' · '.join(r.tags)}" if r.tags else "")
                    par_rack[gi] = r
                elif pos <= e.capacite:
                    entetes[gi] = textes.t("pas_de_rack", L)
                else:
                    entetes[gi] = "—"
            numeros = {t.numero for r in par_rack.values() for t in inv.tiroirs_de(r.id)}
            lignes = []
            for t in sorted(numeros or {1}):
                rangee = []
                for gi, (pos, n) in enumerate(groupes):
                    r = par_rack.get(gi)
                    tir = inv.tiroir(r.id, t) if r else None
                    rangee.append([
                        Case(bool(tir) and p <= tir.places, (e.numero, pos, t, p),
                             boites.get((e.numero, pos, t, p)))
                        for p in range(1, n + 1)])
                libelle_tiroir = (f"{etiquette('tiroir', L, app.type, app.libelles_niveaux)} {t}"
                                  if app.type in ("azote", "personnalise") or app.libelles_niveaux else f"T{t}")
                lignes.append((libelle_tiroir, rangee))
            blocs.append(dict(titre=titre, entetes=entetes, lignes=lignes, etage=e.numero,
                              racks={gi: r.id for gi, r in par_rack.items()}))
        else:
            # Étagère ouverte (ou étage vide) : les places se suivent sur toute la largeur.
            plat, k = [], 0
            for pos, n in groupes:
                cases = []
                for _ in range(n):
                    k += 1
                    existe = e.disposition == "ouverte" and k <= e.capacite
                    cases.append(Case(existe, (e.numero, None, None, k),
                                      boites.get((e.numero, None, None, k))))
                plat.append(cases)
            lib = valeur("disposition", e.disposition, L)
            entetes = {0: lib} if positions else {}
            blocs.append(dict(titre=titre, entetes=entetes, lignes=[("", plat)], etage=e.numero, racks={}))
    assert total >= 1
    return groupes, blocs


def feuille_plan(wb, inv, app, coloration="Personne", titres=None, comptes_tubes=None):
    """Dessine le plan d'un appareil ; renvoie les cases de places.

    Si titres est une liste, on y ajoute les cases de titre d'étage et d'en-tête de rack,
    que l'équipe peut réécrire dans Excel pour renommer l'étage ou le rack.
    """
    L = inv.langue
    if comptes_tubes is None:
        comptes_tubes = compter_tubes(inv)
    titres = [] if titres is None else titres
    ws = wb.create_sheet(nom_onglet_plan(app.nom, L))
    groupes, blocs = mise_en_page(inv, app)

    # Colonnes : A étage, B tiroir, puis groupes de places séparés par une colonne étroite.
    ws.column_dimensions["A"].width = 11
    ws.column_dimensions["B"].width = 14
    col_groupe, montants, j = [], [], 3
    for gi, (_pos, n) in enumerate(groupes):
        if gi > 0:
            ws.column_dimensions[get_column_letter(j)].width = 1.5
            montants.append(j)
            j += 1
        col_groupe.append(j)
        for k in range(n):
            ws.column_dimensions[get_column_letter(j + k)].width = 13
        j += n
    derniere_col = j - 1

    type_txt = valeur("type_appareil", app.type, L)
    ws.cell(row=1, column=1, value=f"{app.nom} — {type_txt}, {app.temperature}").font = police(bold=True, size=16)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(derniere_col - 4, 2))
    info = textes.t("maj", L).format(date=inv.date.strftime("%d/%m/%Y"), auteur=inv.auteur)
    c = ws.cell(row=1, column=derniere_col, value=info)
    c.font = police(italic=True, color=GRIS)
    c.alignment = Alignment(horizontal="right")
    ligne_regle = textes.t("regle_plan", L)
    if app.tags:
        ligne_regle = f"Tags : {' · '.join(app.tags)}.   " + ligne_regle
    c = ws.cell(row=2, column=1, value=ligne_regle)
    c.font = police(size=9, color=GRIS)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=derniere_col)

    # Ligne 4 : en-têtes des places.
    r = 4
    entete_a = {"paillasse": etiquette("etagere", L), "tiroirs": None}.get(
        app.type, etiquette("etage", L, app.type, app.libelles_niveaux))
    if app.hierarchie_libre:
        entete_a = "Contenant" if L == "fr" else "Container"
    ws.cell(row=r, column=1, value=entete_a)
    ws.cell(row=r, column=2, value=None if app.type == "paillasse" or app.hierarchie_libre else
            etiquette("tiroir", L, app.type, app.libelles_niveaux))
    for gi, (pos, n) in enumerate(groupes):
        for p in range(1, n + 1):
            nom_place = (("Place" if L == "fr" else "Slot") if app.hierarchie_libre else
                         etiquette("place", L, app.type, app.libelles_niveaux)
                         if app.type == "personnalise" or app.libelles_niveaux else "P")
            c = ws.cell(row=r, column=col_groupe[gi] + p - 1,
                        value=f"{nom_place} {p}" if app.type == "personnalise" or app.libelles_niveaux else f"P{p}")
            c.font = police(bold=True, color="FFFFFF")
            c.fill = remplir(FOND_ENTETE)
            c.alignment = Alignment(horizontal="center")
    for cc in (1, 2):
        ws.cell(row=r, column=cc).fill = remplir(FOND_ENTETE)
        ws.cell(row=r, column=cc).font = police(bold=True, color="FFFFFF")

    cases_tech = []
    genres = {}
    for rack in inv.racks:
        if rack.appareil == app.id:
            genres[rack.id] = inv.g_rack(rack.gabarit).get("genre")
    r = 5
    # La feuille se lit comme l'appareil : les niveaux hauts sont en haut,
    # donc l'étage 1 est dessiné en dernier, en bas de la feuille.
    for bloc in reversed(blocs):
        debut = r
        if bloc["entetes"]:
            for gi, texte in bloc["entetes"].items():
                c0 = col_groupe[gi]
                c1 = c0 + groupes[gi][1] - 1
                c = ws.cell(row=r, column=c0, value=texte)
                c.font = police(bold=True, size=10)
                c.alignment = Alignment(horizontal="center")
                for cc in range(c0, c1 + 1):
                    ws.cell(row=r, column=cc).fill = remplir(FOND_RACK)
                if c1 > c0:
                    ws.merge_cells(start_row=r, start_column=c0, end_row=r, end_column=c1)
                rack_id = bloc.get("racks", {}).get(gi)
                if rack_id:
                    genre = genres.get(rack_id)
                    precisions = [textes.t(cle, L) for cle, ceux in (
                        ("rack_falcon", GENRES_HAUTS), ("rack_etagere", ("etagere", "etagere_falcon"))) if genre in ceux]
                    if precisions:
                        texte = "  ·  ".join([texte, *precisions])
                        c.value = texte
                    titres.append(dict(onglet=ws.title, cellule=f"{get_column_letter(c0)}{r}", genre="rack",
                                       appareil=app.id, etage=bloc.get("etage"), rack=rack_id,
                                       texte_ecrit=texte))
            r += 1
        lignes = list(bloc["lignes"] if app.type == "tiroirs" else reversed(bloc["lignes"]))
        hauts = {gi for gi, ident in bloc.get("racks", {}).items() if genres.get(ident) in GENRES_HAUTS}
        # À côté de tiroirs ordinaires, un niveau à Falcon prend la hauteur de deux tiroirs (cellules fusionnées).
        fusionnes = {gi for gi in hauts if len(lignes) > 1 and len(lignes) >= 2 * sum(
            any(c.existe for c in rangee[gi]) for _l, rangee in lignes)}
        for rang, (libelle, rangee) in enumerate(lignes):
            numero = len(lignes) - rang
            sens = textes.t("sens_avant_fond", L)
            ws.cell(row=r, column=2, value=f"{libelle}\n{sens}" if libelle else sens).font = police(
                bold=True, size=8)
            ws.cell(row=r, column=2).alignment = Alignment(
                vertical="center", horizontal="center", wrap_text=True)
            # Un tiroir vide reste modifiable mais tient en une ligne fine : une boîte seule dans un
            # appareil de 300 places se voit d'un coup d'œil, sans faire défiler la feuille.
            occupe = any(c.boite for gi, cases in enumerate(rangee) if gi not in fusionnes for c in cases) or any(
                c.boite for gi in fusionnes for c in lignes[len(lignes) - (numero + 1) // 2][1][gi]
                if (numero + 1) // 2 <= len(lignes))
            haut_seul = bool(hauts - fusionnes)
            ws.row_dimensions[r].height = (60 if haut_seul else 30) if occupe else (34 if haut_seul else 17)
            ws.row_dimensions[r + 1].height = 13 if occupe else 7
            for cc in montants:
                for rr in (r, r + 1):
                    ws.cell(row=rr, column=cc).fill = remplir(FOND_MONTANT)
            for gi, cases in enumerate(rangee):
                bas = r + 1
                if gi in fusionnes:
                    if numero % 2:
                        if numero == len(lignes):   # nombre impair de tiroirs : rien au-dessus du dernier niveau haut
                            for k in range(len(cases)):
                                ws.cell(row=r, column=col_groupe[gi] + k).fill = HACHURE
                                ws.cell(row=r + 1, column=col_groupe[gi] + k).fill = HACHURE
                        continue
                    cases, bas = lignes[len(lignes) - numero // 2][1][gi], r + 3
                for k, case in enumerate(cases):
                    col = col_groupe[gi] + k
                    _dessiner_case(ws, inv, case, r, col, coloration, comptes_tubes, bas)
                    if case.existe:
                        if app.hierarchie_libre:
                            et = rk = ti = pl = None
                            chemin = " › ".join(map(str, case.cle))
                        else:
                            et, rk, ti, pl = case.cle
                            chemin = ""
                        cases_tech.append(dict(
                            onglet=ws.title, cellule=f"{get_column_letter(col)}{r}",
                            cellule_tags=f"{get_column_letter(col)}{bas}",
                            appareil=app.id, etage=et, rack=rk, tiroir=ti, place=pl,
                            chemin=chemin,
                            boite=case.boite.id if case.boite else None,
                            contenu_ecrit=case.boite.contenu if case.boite else None))
            r += 2
        # Titre de l'étage (fusion verticale : zone de titre, pas de données).
        if bloc["titre"]:
            c = ws.cell(row=debut, column=1, value=bloc["titre"])
            c.font = police(bold=True)
            c.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
            for rr in range(debut, r):
                ws.cell(row=rr, column=1).fill = remplir(FOND_TITRE_ETAGE)
            if r - 1 > debut:
                ws.merge_cells(start_row=debut, start_column=1, end_row=r - 1, end_column=1)
            if bloc.get("etage"):
                titres.append(dict(onglet=ws.title, cellule=f"A{debut}", genre="etage", appareil=app.id,
                                   etage=bloc["etage"], rack=None, texte_ecrit=bloc["titre"]))
        for cc in range(1, derniere_col + 1):
            c = ws.cell(row=r - 1, column=cc)
            c.border = Border(left=c.border.left, right=c.border.right, top=c.border.top, bottom=EPAIS)

    ws.freeze_panes = "C5"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "4:4"
    ws.sheet_view.zoomScale = 90
    from .edition import marquer_feuille
    marquer_feuille(ws, inv.revision)
    return cases_tech


def _dessiner_case(ws, inv, case, r, col, coloration, comptes_tubes, ligne_bas=None):
    ligne_bas = ligne_bas or r + 1
    haut, bas = ws.cell(row=r, column=col), ws.cell(row=ligne_bas, column=col)
    if ligne_bas > r + 1:
        for rr in range(r + 1, ligne_bas):
            ws.cell(row=rr, column=col).border = Border(left=FIN, right=FIN)
        ws.merge_cells(start_row=r, start_column=col, end_row=ligne_bas - 1, end_column=col)
    if not case.existe:
        haut.fill = bas.fill = HACHURE
        return
    haut.border, bas.border = BORD_HAUT, BORD_BAS
    haut.alignment, bas.alignment = CENTRE_HAUT, CENTRE_BAS
    b = case.boite
    if not b:
        return
    ecrire_cellule(haut, b.contenu)
    haut.font = police(bold=True, size=10)
    tag = inv.tag_principal(b, coloration)
    fond = remplir(tag.couleur) if tag else remplir(FOND_BOITE_SANS_TAG)
    haut.fill = bas.fill = fond
    bas.value = texte_bas_boite(inv, b, comptes_tubes[b.id])
    bas.font = police(size=8, italic=True, color="374151")
    if b.etat == "precieuse":
        haut.border, bas.border = ROUGE_HAUT, ROUGE_BAS


def texte_bas_boite(inv, b, nombre_tubes):
    morceaux = []
    if b.risque != "aucun":
        morceaux.append("⚠ " + valeur("risque", b.risque, inv.langue))
    if b.detaillee:
        morceaux.append(inv.remplissage(b, nombre_tubes))
    morceaux += b.tags
    return " · ".join(morceaux) or None


# --- Grilles de tubes des cuves d'azote -----------------------------------------------------
# Comme les anciens classeurs « Azote storage » : un onglet par canister, chaque boîte en grille,
# un tube par case. La première ligne d'une case est le nom du tube (modifiable dans Excel) ; la
# ligne de détails (passage, date, cellules, initiales) vient du logiciel.

STATUTS_DANS_LA_BOITE = ("present", "sorti")
INTERDITS_ONGLET = re.compile(r"[\[\]:*?/\\]")


def appareils_a_grilles(inv, detaillees_seules=False):
    avec_detail = {b.appareil for b in inv.boites if b.detaillee}
    return [a for a in inv.appareils if (not detaillees_seules and a.type == "azote" and not a.hierarchie_libre)
            or a.id in avec_detail]


def niveau_grille(appareil, boite):
    if appareil.hierarchie_libre:
        return boite.chemin[0] if boite.chemin else None
    return boite.tiroir if appareil.type == "tiroirs" else boite.etage


RE_TEXTE_ORIGINE = re.compile(r"Texte d'origine : « (.*?) »")


def details_tube(t):
    """Ligne de détails : celle de l'ancien fichier si le tube en vient, sinon les champs connus."""
    m = RE_TEXTE_ORIGINE.search(t.notes or "")
    if m:
        morceaux = [x.strip() for x in m.group(1).split(" · ") if x.strip() and x.strip() != t.nom]
        if t.statut == "sorti":
            morceaux.append("(sorti)")
        return " · ".join(morceaux)
    morceaux = []
    for cle in ("passage", "nombre_cellules"):
        if t.champs.get(cle):
            morceaux.append(str(t.champs[cle]))
    if t.date_congelation:
        morceaux.append(t.date_congelation.strftime("%d/%m/%Y"))
    if t.provenance:
        morceaux.append(t.provenance)
    if t.statut == "sorti":
        morceaux.append("(sorti)")
    return " · ".join(morceaux)


def texte_tube(t):
    details = details_tube(t)
    return f"{t.nom}\n{details}" if details else t.nom


def onglets_tubes_prevus(inv, app):
    return tous_onglets_tubes(inv).get(app.id, [])


def tous_onglets_tubes(inv, detaillees_seules=False):
    """Un onglet par étage ou tiroir contenant des boîtes détaillées."""
    res, pris, par_appareil = {}, set(), {}
    for b in inv.boites:
        par_appareil.setdefault(b.appareil, []).append(b)
    # Excel compare les noms sans tenir compte de la casse et les limite à 31 caractères.
    for appareil in inv.appareils:
        numeros = sorted({niveau_grille(appareil, b)
                          for b in par_appareil.get(appareil.id, []) if ((not detaillees_seules and appareil.type == "azote" and not appareil.hierarchie_libre) or b.detaillee)
                          and niveau_grille(appareil, b) is not None})
        for n in numeros:
            e = inv.etage(appareil.id, n) if appareil.type != "tiroirs" and not appareil.hierarchie_libre else None
            suite = (f"{'Contenant' if inv.langue == 'fr' else 'Container'} {n}" if appareil.hierarchie_libre else e.nom if e and e.nom else
                     f"T{n}" if appareil.type == "tiroirs" else f"C{n}")
            base = INTERDITS_ONGLET.sub("-", f"Tubes {appareil.nom} {suite}")[:31].strip()
            titre, k = base, 2
            while titre.casefold() in pris:
                suffixe = f" {k}"
                titre = base[:31-len(suffixe)] + suffixe
                k += 1
            pris.add(titre.casefold())
            res.setdefault(appareil.id, []).append((n, titre))
    return res


def feuilles_tubes(wb, inv, app, prevus=None, detaillees_seules=False):
    """Crée en fin de classeur les onglets de tubes d'une cuve ; renvoie (titres, cases techniques)."""
    from programme import metier, variables
    bibliotheque = variables.bibliotheque(inv)
    tubes_par_boite = {}
    for tube in inv.tubes:
        if tube.statut in STATUTS_DANS_LA_BOITE:
            tubes_par_boite.setdefault(tube.boite, {})[tube.ligne, tube.colonne] = tube
    L = inv.langue
    titres, cases, modeles = [], [], {}
    for numero, titre in (prevus if prevus is not None else tous_onglets_tubes(inv)).get(app.id, []):
        ws = wb.create_sheet(titre)
        titres.append(titre)
        boites = sorted((b for b in inv.boites if b.appareil == app.id
                         and niveau_grille(app, b) == numero
                         and ((not detaillees_seules and app.type == "azote" and not app.hierarchie_libre) or b.detaillee)),
                        key=lambda b: b.chemin if app.hierarchie_libre else
                        (b.rack or 0, b.tiroir or 0, b.place or 0))
        largeur = max((inv.g_boite(b.gabarit)["colonnes"] or 1 for b in boites), default=9)
        ws.column_dimensions["A"].width = 5
        for j in range(2, largeur + 2):
            ws.column_dimensions[get_column_letter(j)].width = 17
        e = inv.etage(app.id, numero) if not app.hierarchie_libre else None
        niveau_nom = ("Contenant" if L == "fr" else "Container") if app.hierarchie_libre else etiquette(
            'etage', L, app.type, app.libelles_niveaux)
        nom_canister = f"{niveau_nom} {numero}"
        if e and e.nom:
            nom_canister += f" — {e.nom}"
        c = ws.cell(row=1, column=1, value=f"{app.nom} · {nom_canister} : " + (
            "tubes, boîte par boîte" if L == "fr" else "tubes, box by box"))
        c.font = police(bold=True, size=14)
        for haut in (1, 3):
            ws.merge_cells(start_row=haut, start_column=1, end_row=haut, end_column=largeur + 1)
        c = ws.cell(row=2, column=1, value=textes.t("regle_tubes", L))
        c.font = police(size=9, color=GRIS)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=largeur + 1)
        ws.row_dimensions[2].height = 30
        r = 4
        for b in boites:
            g = inv.g_boite(b.gabarit)
            adresse = inv.adresse_boite(b)
            niveau = f"{etiquette('tiroir', L, app.type, app.libelles_niveaux)} {b.tiroir}" if b.tiroir else ""
            c = ws.cell(row=r, column=1, value=f"{niveau} — {b.contenu}   ({adresse})".strip(" —"))
            c.font = police(bold=True, size=12, color="FFFFFF")
            for j in range(1, largeur + 2):
                ws.cell(row=r, column=j).fill = remplir(FOND_ENTETE)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=largeur + 1)
            r += 1
            if b.remarques:
                c = ws.cell(row=r, column=1, value=b.remarques)
                c.font = police(size=8, italic=True, color=GRIS)
                c.alignment = Alignment(wrap_text=True, vertical="top")
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=largeur + 1)
                ws.row_dimensions[r].height = 24
                r += 1
            if g["genre"] != "grille" or not g["lignes"] or not g["colonnes"]:
                ws.cell(row=r, column=1, value="Boîte sans grille : voir le logiciel." if L == "fr" else "Box without a grid: see the software.").font = police(italic=True)
                r += 2
                continue
            appareil = inv.appareil(b.appareil)
            notation = b.notation_positions or appareil.notation_positions or inv.notation_positions
            sauter_i = b.sauter_i if b.sauter_i is not None else (
                appareil.sauter_i if appareil.sauter_i is not None else inv.sauter_i)
            for k in range(1, g["colonnes"] + 1):
                c = ws.cell(row=r, column=k + 1, value=k)
                c.font = police(bold=True)
                c.alignment = Alignment(horizontal="center")
                c.fill = remplir(FOND_RACK)
            ws.cell(row=r, column=1).fill = remplir(FOND_RACK)
            r += 1
            par_position = tubes_par_boite.get(b.id, {})
            cols = list(dict.fromkeys(k for t in par_position.values() for k in [*t.variables_modele, *t.champs]))
            cols = [k for k in cols if k in bibliotheque]
            debut_col = largeur + 3
            entetes_tableau = ["Position", "Nom" if L == "fr" else "Name",
                               "Propriétaire / Projet" if L == "fr" else "Owner / Project"]
            entetes_tableau += [bibliotheque[k]["libelle"] + (f" ({bibliotheque[k]['unite']})"
                                  if bibliotheque[k].get("unite") else "") for k in cols]
            for j, titre_col in enumerate(entetes_tableau, debut_col):
                c = ws.cell(row=r-1, column=j, value=titre_col)
                c.font = police(bold=True)
                c.fill = remplir(FOND_RACK)
                ws.column_dimensions[get_column_letter(j)].width = 22
            debut_tableau = r
            entrees = {}
            for li in range(1, g["lignes"] + 1):
                etiquette_ligne = (lettre_ligne(li, sauter_i) if notation != "numerique"
                                   else (li - 1) * g["colonnes"] + 1)
                c = ws.cell(row=r, column=1, value=etiquette_ligne)
                c.font = police(bold=True)
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.fill = remplir(FOND_RACK)
                ws.row_dimensions[r].height = 42
                for co in range(1, g["colonnes"] + 1):
                    t = par_position.get((li, co))
                    c = ws.cell(row=r, column=co + 1, value=texte_tube(t) if t else None)
                    rouge = bool(t) and any(normaliser_simple(x) == "contamine" for x in t.tags)
                    sorti = bool(t) and t.statut == "sorti"
                    habiller(c, modeles, ("case", bool(t), rouge, sorti), border=BORD,
                             alignment=Alignment(wrap_text=True, vertical="top"),
                             protection=Protection(locked=False),
                             font=police(size=9, color="C00000" if rouge else ENCRE, italic=sorti) if t
                             else police(size=9))
                    entree = dict(onglet=titre, cellule=f"{get_column_letter(co + 1)}{r}", boite=b.id,
                                  ligne=li, colonne=co, tube=t.id if t else None,
                                  texte_ecrit=texte_tube(t) if t else None)
                    cases.append(entree)
                    entrees[li, co] = entree
                r += 1
            r += 1
            # Le tableau ne liste que les tubes rangés : les boîtes se suivent sans dizaines de lignes vides.
            # Une place libre se remplit dans la grille, à gauche.
            occupees = sorted(p for p in par_position if p in entrees)
            for index, (li, co) in enumerate(occupees):
                t = par_position[li, co]
                ligne_tableau = debut_tableau + index
                ws.cell(row=ligne_tableau, column=debut_col,
                        value=metier.texte_position(inv, b.gabarit, li, co, b))
                valeurs = {"nom": t.nom if t else "", "tags": ", ".join(t.tags) if t else ""}
                valeurs.update({"champ:" + k: t.champs.get(k, "") if t else "" for k in cols})
                cellules = {}
                for decalage, (cle, valeur_) in enumerate(valeurs.items(), 1):
                    c = ws.cell(row=ligne_tableau, column=debut_col + decalage, value=valeur_ or None)
                    habiller(c, modeles, "tableau", protection=Protection(locked=False), border=BORD)
                    cellules[cle] = c.coordinate
                entree = entrees[li, co]
                entree["tableau"] = json.dumps(cellules, ensure_ascii=False)
                entree["valeurs_tableau"] = json.dumps(valeurs, ensure_ascii=False)
            r = max(r, debut_tableau + len(occupees) + 1)
        ws.freeze_panes = "B4"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.sheet_view.zoomScale = 90
        ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False)
    return titres, cases


def normaliser_simple(txt):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(txt).casefold()) if unicodedata.category(c) != "Mn")


# --- Cryothèque.xlsx (plans) ---------------------------------------------------------------

def construire_classeur_plans(inv, detaillees_seules=False):
    L = inv.langue
    comptes_tubes = compter_tubes(inv)
    wb = Workbook()
    feuille_lisez_moi(wb, (onglet("lisez_moi", L), textes.t("titre_plans", L)), textes.lisez_moi("plans", L))

    cases, titres, grilles = [], [], []
    prevus = tous_onglets_tubes(inv, detaillees_seules)
    avec_grilles = {a.id for a in appareils_a_grilles(inv, detaillees_seules)}
    for app in inv.appareils:
        cases += feuille_plan(wb, inv, app, titres=titres, comptes_tubes=comptes_tubes)
        if app.id in avec_grilles:
            grilles += feuilles_tubes(wb, inv, app, prevus, detaillees_seules)[1]

    listes = feuille_listes(wb, L, {
        "etat": valeurs("etat_boite", L),
        "risque": valeurs("risque", L),
        "niveau": valeurs("niveau_boite", L),
        "oui_non": valeurs("oui_non", L),
        "notation": [valeur("notation_positions", k, L) for k in ("alphanumerique", "numerique")],
        "ordre_positions": [valeur("ordre_remplissage", k, L) for k in ("ligne", "colonne", "serpentin")],
        "gabarit": [g[1][0 if L == "fr" else 1] for g in catalogue.GABARITS_BOITES],
        "appareil": [a.nom for a in inv.appareils] or ["—"],
        "gabarit_rack": list(dict.fromkeys([g["nom"] for g in catalogue.racks_fournis(L)]
                                           + [g["nom"] for g in inv.gabarits_racks.values()])),
    })

    lignes = []
    for b in sorted(inv.boites, key=lambda b: (inv.appareils.index(inv.appareil(b.appareil)),
                                               b.chemin or tuple(n or 0 for n in
                                                                 (b.etage, b.rack, b.tiroir, b.place)))):
        g = gabarit_boite(b.gabarit)
        lignes.append(dict(
            adresse=inv.adresse_boite(b), appareil=inv.appareil(b.appareil).nom,
            etage=b.etage, rack=b.rack, tiroir=b.tiroir, place=b.place, contenu=b.contenu,
            chemin=" › ".join(map(str, b.chemin)),
            tags=tags_texte(b.tags), tags_herites=tags_texte(inv.tags_herites_boite(b)),
            heriter_tags=valeur("oui_non", "oui" if b.heriter_tags else "non", L),
            notation_positions=valeur("notation_positions", b.notation_positions, L) if b.notation_positions else None,
            ordre_remplissage=valeur("ordre_remplissage", b.ordre_remplissage, L) if b.ordre_remplissage else None,
            sauter_i=(None if b.sauter_i is None else valeur("oui_non", "oui" if b.sauter_i else "non", L)),
            gabarit=g["noms"][0 if L == "fr" else 1],
            niveau=valeur("niveau_boite", "detaillee" if b.detaillee else "simple", L),
            tubes=inv.remplissage(b, comptes_tubes[b.id]) or None, date_entree=b.date_entree,
            etat=valeur("etat_boite", b.etat, L),
            risque=None if b.risque == "aucun" else valeur("risque", b.risque, L),
            remarques=b.remarques, modifie_le=inv.date, modifie_par=inv.auteur, id=b.id))
    ws = wb.create_sheet(onglet("boites", L))
    ecrire_tableau(ws, schema.COLS_BOITES, lignes, L, listes={
        "etat": listes["etat"], "risque": listes["risque"], "niveau": listes["niveau"],
        "gabarit": listes["gabarit"], "appareil": listes["appareil"],
        "heriter_tags": listes["oui_non"], "notation_positions": listes["notation"],
        "ordre_remplissage": listes["ordre_positions"], "sauter_i": listes["oui_non"]})

    lignes = []
    for rk in sorted(inv.racks, key=lambda r: (inv.appareils.index(inv.appareil(r.appareil)), r.etage, r.position)):
        lignes.append(dict(
            nom=rk.nom, appareil=inv.appareil(rk.appareil).nom, etage=rk.etage, position=rk.position,
            gabarit=inv.g_rack(rk.gabarit)["nom"], tags=tags_texte(rk.tags),
            tags_herites=tags_texte(inv.tags_herites_rack(rk)),
            heriter_tags=valeur("oui_non", "oui" if rk.heriter_tags else "non", L), couleur=rk.couleur,
            remarques=rk.remarques, modifie_le=inv.date, modifie_par=inv.auteur, id=rk.id))
    ws = wb.create_sheet(onglet("racks", L))
    ecrire_tableau(ws, schema.COLS_RACKS, lignes, L,
                   listes={"appareil": listes["appareil"], "gabarit": listes["gabarit_rack"],
                           "heriter_tags": listes["oui_non"]})

    feuille_legende(wb, inv)
    feuille_technique(wb, inv, "plans")
    ws = wb.create_sheet(onglet("cases", L))
    ecrire_tableau(ws, schema.COLS_CASES, cases, L)
    ws.sheet_state = "hidden"
    ws = wb.create_sheet(onglet("titres", L))
    ecrire_tableau(ws, schema.COLS_TITRES, titres, L)
    ws.sheet_state = "hidden"
    ws = wb.create_sheet(onglet("tubes_grilles", L))
    ecrire_tableau(ws, schema.COLS_TUBES_GRILLES, grilles, L)
    ws.sheet_state = "hidden"
    if not detaillees_seules:   # un fichier par appareil n'a ni sommaire ni liste : tout tient sur son plan
        from .sommaire import poser
        poser(wb, inv, cases, grilles, comptes_tubes)
    presenter_plans(wb, [nom_onglet_plan(a.nom, L) for a in inv.appareils], cases, L, titres)
    return wb


def ecrire_plans(inv, chemin):
    enregistrer(construire_classeur_plans(inv), chemin)


def presenter_plans(wb, onglets_plans, cases, langue, titres=()):
    """Cryothèque.xlsx tel que l'équipe le voit : les plans et la légende, rien d'autre.

    Restent modifiables : les cases de contenu des places existantes, les titres d'étage et les
    en-têtes de rack (pour les renommer). Insérer ou supprimer une ligne ou une colonne est
    impossible, ce qui décalerait toutes les adresses. Les onglets techniques (LISEZ-MOI, Boîtes,
    Racks…) sont masqués. La structure du classeur n'est pas verrouillée : l'équipe peut
    réordonner les onglets à sa guise, le logiciel les retrouve par leur nom et garde l'ordre.
    """
    libres = {}
    for c in cases:
        libres.setdefault(c["onglet"], []).append(c["cellule"])
        if c.get("cellule_tags"):
            libres[c["onglet"]].append(c["cellule_tags"])
    for t in titres:
        libres.setdefault(t["onglet"], []).append(t["cellule"])
    legende = onglet("legende", langue)
    accueil = set(schema.ONGLETS["sommaire"] + schema.ONGLETS["trouver"])
    visibles = set(onglets_plans) | {legende} | accueil | {ws.title for ws in wb.worksheets if ws.title.startswith("Tubes ")}
    for ws in wb.worksheets:
        if ws.title in onglets_plans:
            for ref in libres.get(ws.title, ()):
                ws[ref].protection = Protection(locked=False)
            ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False,
                                            selectLockedCells=False, selectUnlockedCells=False)
        elif ws.title == legende:
            ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False)
        if ws.title not in visibles and ws.sheet_state == "visible":
            ws.sheet_state = "hidden"
        ws.sheet_view.tabSelected = False
    premier = next((i for i, ws in enumerate(wb.worksheets) if ws.title in schema.ONGLETS["sommaire"]
                    or ws.title in onglets_plans),
                   next(i for i, ws in enumerate(wb.worksheets) if ws.sheet_state == "visible"))
    wb.active = premier
    wb.worksheets[premier].sheet_view.tabSelected = True
    wb.security = None


def feuille_legende(wb, inv):
    L = inv.langue
    ws = wb.create_sheet(onglet("legende", L))
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 60
    ws.cell(row=1, column=1, value=textes.t("legende_titre", L)).font = police(bold=True, size=14)
    r = 3
    ws.cell(row=r, column=1, value=textes.t("legende_cases", L)).font = police(bold=True)
    r += 1
    exemples = [
        (HACHURE, "", textes.t("leg_inexistante", L), None),
        (remplir("FFFFFF"), "", textes.t("leg_libre", L), BORD),
        (remplir(FOND_BOITE_SANS_TAG), "RB1", textes.t("leg_sans_tag", L), BORD),
        (remplir(catalogue.COULEURS_TAGS[0]), "RB1", textes.t("leg_precieuse", L),
         Border(left=ROUGE, right=ROUGE, top=ROUGE, bottom=ROUGE)),
        (remplir(FOND_BOITE_SANS_TAG), "⚠ OGM", textes.t("leg_risque", L), BORD),
        (remplir(FOND_BOITE_SANS_TAG), "14 / 81", textes.t("leg_remplissage", L), BORD),
    ]
    for fond, texte, explication, bord in exemples:
        c = ws.cell(row=r, column=2, value=texte or None)
        c.fill = fond
        c.alignment = Alignment(horizontal="center")
        if bord:
            c.border = bord
        ws.cell(row=r, column=3, value=explication)
        r += 1
    r += 1
    ws.cell(row=r, column=1, value=textes.t("legende_tags", L)).font = police(bold=True)
    r += 1
    for t in sorted(inv.tags, key=lambda t: (t.categorie, t.nom)):
        ws.cell(row=r, column=1, value=t.categorie).font = police(color=GRIS)
        c = ws.cell(row=r, column=2, value=t.nom)
        c.fill = remplir(t.couleur)
        c.border = BORD
        ws.cell(row=r, column=3, value=t.description or None)
        r += 1
    if not inv.tags:
        ws.cell(row=r, column=2, value=textes.t("aucun_tag", L)).font = police(italic=True, color=GRIS)
    ws.sheet_view.showGridLines = False


# --- Détails.xlsx -------------------------------------------------------------

# Une centaine de variables existent ; un labo en utilise dix. Les colonnes vides sont repliées sous le
# bouton « + » d'Excel, et réapparaissent dès qu'une valeur y est enregistrée.
COLONNES_TOUJOURS_VISIBLES = {"adresse", "boite", "position", "ligne", "colonne", "nom", "type_echantillon",
                              "tags", "statut", "date_congelation", "quantite", "notes", "id"}


def _une_dimension_par_colonne(ws):
    """Excel décrit d'un bloc des colonnes voisines semblables : on les sépare avant d'en changer une."""
    for dim in list(ws.column_dimensions.values()):
        premiere, derniere = dim.min or 0, dim.max or 0
        if derniere > premiere:
            for j in range(premiere, min(derniere, ws.max_column) + 1):
                d = ws.column_dimensions[get_column_letter(j)]
                d.width, d.hidden, d.outlineLevel = dim.width, dim.hidden, dim.outlineLevel
                d.min = d.max = j


def replier_colonnes(ws, numeros, replier=True):
    _une_dimension_par_colonne(ws)
    for j in numeros:
        d = ws.column_dimensions[get_column_letter(j)]
        d.hidden, d.outlineLevel = replier, 1 if replier else 0


def ecrire_details(inv, chemin, mouvements=(), a_verifier=(), emprunts=(), corbeille=(), journal=()):
    L = inv.langue
    wb = Workbook()
    palettes = inv.palettes or catalogue.PALETTES
    feuille_lisez_moi(wb, (onglet("lisez_moi", L), textes.t("titre_details", L)), textes.lisez_moi("details", L))

    noms_types = [ty[0][0 if L == "fr" else 1] for ty in catalogue.TYPES_ECHANTILLONS]
    listes = feuille_listes(wb, L, {
        "statut": valeurs("statut_tube", L),
        "type_echantillon": noms_types,
        "type_tube": [tt[1][0 if L == "fr" else 1] for tt in catalogue.TYPES_TUBES],
        "risque": valeurs("risque", L),
        "oui_non": valeurs("oui_non", L),
        "bouchon": [c[0 if L == "fr" else 1] for c in palettes["Bouchons"]],
        "action": valeurs("action_mouvement", L),
    })

    champs = catalogue.colonnes_champs(L)
    colonnes = (schema.COLS_TUBES_COMMUNES + [Col(k, lib, lib, 14) for k, lib in champs]
                + schema.SUIVI + [Col("id", "ID", "ID", 8)])
    types_tubes = {tt[0]: tt[1][0 if L == "fr" else 1] for tt in catalogue.TYPES_TUBES}
    lignes = []
    for tu in sorted(inv.tubes, key=lambda t: (inv.adresse_boite(inv.boite(t.boite)), t.ligne or 0, t.colonne or 0)):
        d = dict(
            adresse=inv.adresse_tube(tu), boite=tu.boite, position=inv.position_texte(tu) or None,
            ligne=tu.ligne, colonne=tu.colonne, nom=tu.nom, type_echantillon=tu.type_echantillon,
            type_tube=types_tubes[tu.type_tube], tags=tags_texte(tu.tags),
            tags_herites=tags_texte(inv.tags_herites_tube(tu)),
            heriter_tags=valeur("oui_non", "oui" if tu.heriter_tags else "non", L),
            statut=valeur("statut_tube", tu.statut, L), date_congelation=tu.date_congelation,
            provenance=tu.provenance, bouchon=tu.bouchon, groupe=tu.groupe, notes=tu.notes,
            lien=tu.lien, lien_b414=tu.lien_b414, lien_cle=tu.lien_cle,
            precieux=valeur("oui_non", "oui", L) if tu.precieux else None,
            risque=None if tu.risque == "aucun" else valeur("risque", tu.risque, L),
            cycles=tu.cycles, quantite=tu.quantite, issu_de=tu.issu_de, date_ajout=tu.date_ajout,
            modifie_le=inv.date, modifie_par=inv.auteur, id=tu.id)
        d.update(tu.champs)
        lignes.append(d)
    ecrire_tableau(wb.create_sheet(onglet("tubes", L)), colonnes, lignes, L, listes={
        "statut": listes["statut"], "type_echantillon": listes["type_echantillon"],
        "type_tube": listes["type_tube"], "risque": listes["risque"],
        "precieux": listes["oui_non"], "heriter_tags": listes["oui_non"], "bouchon": listes["bouchon"]})
    ws_tubes = wb[onglet("tubes", L)]
    ws_tubes.freeze_panes = "G2"   # le nom du tube reste visible quand on va vers la droite
    remplies = {cle for ligne in lignes for cle, v in ligne.items() if v not in (None, "")}
    replier_colonnes(ws_tubes, [j for j, col in enumerate(colonnes, 1)
                                if col.cle not in remplies | COLONNES_TOUJOURS_VISIBLES])
    from dataclasses import asdict
    objets = [dict(asdict(o), tags=tags_texte(o.tags), champs=json.dumps(o.champs, ensure_ascii=False))
              for o in sorted(inv.objets_poses, key=lambda o: (o.appareil, o.plateau, o.rangee, o.colonne))]
    ecrire_tableau(wb.create_sheet(onglet("objets_poses", L)), schema.COLS_OBJETS_POSES, objets, L)
    ecrire_tableau(wb.create_sheet(onglet("mouvements", L)), schema.COLS_MOUVEMENTS, list(mouvements), L,
                   listes={"action": listes["action"]})
    ecrire_tableau(wb.create_sheet(onglet("a_verifier", L)), schema.COLS_A_VERIFIER, list(a_verifier), L)
    ecrire_tableau(wb.create_sheet(onglet("emprunts", L)), schema.COLS_EMPRUNTS, list(emprunts), L)
    ecrire_tableau(wb.create_sheet(onglet("corbeille", L)), schema.COLS_CORBEILLE, list(corbeille), L)
    ecrire_tableau(wb.create_sheet(onglet("journal", L)), schema.COLS_JOURNAL, list(journal)[-500:], L)
    feuille_technique(wb, inv, "details")
    enregistrer(wb, chemin)


# --- Configuration.xlsx ---------------------------------------------------------

def ecrire_configuration(inv, chemin):
    L = inv.langue
    i = 0 if L == "fr" else 1
    palettes = inv.palettes or catalogue.PALETTES
    wb = Workbook()
    feuille_lisez_moi(wb, (onglet("lisez_moi", L), textes.t("titre_config", L)), textes.lisez_moi("configuration", L))

    listes = feuille_listes(wb, L, {
        "type_appareil": valeurs("type_appareil", L),
        "disposition": valeurs("disposition", L),
        "niveau": valeurs("niveau_structure", L),
        "genre_boite": valeurs("genre_boite", L),
        "genre_champ": valeurs("genre_champ", L),
        "oui_non": valeurs("oui_non", L),
        "etat_tag": valeurs("etat_tag", L),
        "categorie": [c[0][i] for c in catalogue.CATEGORIES_TAGS],
        "palette": list(palettes),
        "notation": [valeur("notation_positions", k, L) for k in ("alphanumerique", "numerique")],
        "ordre_positions": [valeur("ordre_remplissage", k, L) for k in ("ligne", "colonne", "serpentin")],
    })

    params = textes.parametres(inv, L)
    ecrire_tableau(wb.create_sheet(onglet("inventaire", L)), schema.COLS_INVENTAIRE, params, L)

    lignes = []
    for a in inv.appareils:
        etages = [e for e in inv.etages if e.appareil == a.id]
        lignes.append(dict(
            nom=a.nom, type=valeur("type_appareil", a.type, L), temperature=a.temperature, piece=a.piece,
            libelles_niveaux=" › ".join(a.libelles_niveaux),
            hierarchie_libre=valeur("oui_non", "oui" if a.hierarchie_libre else "non", L),
            couleur=a.couleur, etages=len(etages) or None,
            racks_par_etage=max((e.capacite for e in etages if e.disposition == "racks"), default=None),
            colonnes_tiroirs=a.colonnes_tiroirs if a.type == "tiroirs" and a.colonnes_tiroirs > 1 else None,
            facade_tiroirs=a.facade_tiroirs if a.type == "tiroirs" and a.facade_tiroirs else None,
            gabarit_rack=inv.g_rack(a.gabarit_rack)["nom"] if a.type in ("vertical", "azote", "personnalise") else None,
            gabarit_boite=gabarit_boite(a.gabarit_boite)["noms"][i],
            largeur=a.dimensions[0], hauteur=a.dimensions[1], profondeur=a.dimensions[2],
            notation_positions=valeur("notation_positions", a.notation_positions, L) if a.notation_positions else None,
            ordre_remplissage=valeur("ordre_remplissage", a.ordre_remplissage, L) if a.ordre_remplissage else None,
            sauter_i=(None if a.sauter_i is None else valeur("oui_non", "oui" if a.sauter_i else "non", L)),
            heriter_tags=valeur("oui_non", "oui" if a.heriter_tags else "non", L),
            tags=tags_texte(a.tags), remarques=a.remarques, marque=a.marque, modele=a.modele,
            numero_serie=a.numero_serie, numero_inventaire=a.numero_inventaire, date_achat=a.date_achat,
            contrat_maintenance=a.contrat_maintenance, dernier_degivrage=a.dernier_degivrage,
            prochaine_maintenance=a.prochaine_maintenance, contact_alarme=a.contact_alarme,
            emplacement_cle=a.emplacement_cle, consigne_panne=a.consigne_panne, allure=a.allure,
            archive=valeur("oui_non", "non", L), modifie_le=inv.date, modifie_par=inv.auteur, id=a.id))
    ecrire_tableau(wb.create_sheet(onglet("appareils", L)), schema.COLS_APPAREILS, lignes, L,
                   listes={"type": listes["type_appareil"], "archive": listes["oui_non"],
                           "heriter_tags": listes["oui_non"], "sauter_i": listes["oui_non"],
                           "notation_positions": listes["notation"],
                           "ordre_remplissage": listes["ordre_positions"]})

    lignes = []
    for e in sorted(inv.etages, key=lambda e: (e.appareil, e.numero)):
        lignes.append(dict(niveau=valeur("niveau_structure", "etage", L), appareil=inv.appareil(e.appareil).nom,
                           parent=e.appareil, numero=e.numero, nom=e.nom, capacite=e.capacite,
                           disposition=valeur("disposition", e.disposition, L), tags=tags_texte(e.tags),
                           heriter_tags=valeur("oui_non", "oui" if e.heriter_tags else "non", L),
                           remarques=e.remarques, modifie_le=inv.date, modifie_par=inv.auteur, id=e.id,
                           colonnes_plateau=e.colonnes_plateau or None, rangees_plateau=e.rangees_plateau or None,
                           hauteur_utile=e.hauteur_utile or None, taille_carreau_cm=e.taille_carreau_cm or None))
    for t in sorted(inv.tiroirs, key=lambda t: (t.appareil, t.parent, t.numero)):
        lignes.append(dict(niveau=valeur("niveau_structure", "tiroir", L), appareil=inv.appareil(t.appareil).nom,
                           parent=t.parent, numero=t.numero, capacite=t.places, tags=tags_texte(t.tags),
                           heriter_tags=valeur("oui_non", "oui" if t.heriter_tags else "non", L),
                           remarques=t.remarques, modifie_le=inv.date, modifie_par=inv.auteur, id=t.id))
    for c in sorted(inv.contenants, key=lambda c: (c.appareil, c.parent, c.numero)):
        lignes.append(dict(niveau=valeur("niveau_structure", "contenant", L), appareil=inv.appareil(c.appareil).nom,
                           parent=c.parent, numero=c.numero, capacite=c.capacite, tags=tags_texte(c.tags),
                           heriter_tags=valeur("oui_non", "oui" if c.heriter_tags else "non", L),
                           remarques=c.remarques, modifie_le=inv.date, modifie_par=inv.auteur, id=c.id))
    ecrire_tableau(wb.create_sheet(onglet("structure", L)), schema.COLS_STRUCTURE, lignes, L,
                   listes={"niveau": listes["niveau"], "disposition": listes["disposition"],
                           "heriter_tags": listes["oui_non"]})

    par_id = {g["id"]: g for g in catalogue.racks_fournis(L)}
    par_id.update(inv.gabarits_racks)
    lignes = [dict(g, genre=valeur("genre_rack", g.get("genre") or "tiroirs", L)) for g in par_id.values()]
    ecrire_tableau(wb.create_sheet(onglet("gabarits_racks", L)), schema.COLS_GABARITS_RACKS, lignes, L)

    noms_tt = {tt[0]: tt[1][i] for tt in catalogue.TYPES_TUBES}
    lignes = [dict(id=g[0], nom=g[1][i], nom_fr=g[1][0], nom_en=g[1][1],
                   genre=valeur("genre_boite", g[2], L), lignes=g[3], colonnes=g[4],
                   capacite=g[5], types_tubes=", ".join(noms_tt[x] for x in g[6]), hauteur=g[7])
              for g in catalogue.GABARITS_BOITES]
    ecrire_tableau(wb.create_sheet(onglet("gabarits_boites", L)), schema.COLS_GABARITS_BOITES, lignes, L,
                   listes={"genre": listes["genre_boite"]})

    lignes = [dict(id=tt[0], nom=tt[1][i], volume=tt[2], hauteur=tt[3]) for tt in catalogue.TYPES_TUBES]
    ecrire_tableau(wb.create_sheet(onglet("types_tubes", L)), schema.COLS_TYPES_TUBES, lignes, L)

    lignes = []
    for noms, champs in catalogue.TYPES_ECHANTILLONS:
        if not champs:
            lignes.append(dict(type=noms[i], aide=textes.t("type_libre", L)))
        for k, (cle, lib, genre, unite, choix) in enumerate(champs, start=1):
            lignes.append(dict(type=noms[i], ordre=k, libelle=lib[i], genre=valeur("genre_champ", genre, L),
                               unite=unite, choix=catalogue.choix_en_langue(choix, L), obligatoire=valeur("oui_non", "non", L),
                               visible=valeur("oui_non", "oui", L), cle=cle))
    ecrire_tableau(wb.create_sheet(onglet("types_echantillons", L)), schema.COLS_TYPES_ECHANTILLONS, lignes, L,
                   listes={"genre": listes["genre_champ"], "obligatoire": listes["oui_non"],
                           "visible": listes["oui_non"]})

    lignes = [dict(id=t.id, nom=t.nom, categorie=t.categorie, couleur=t.couleur, synonymes=t.synonymes,
                   description=t.description, etat=valeur("etat_tag", t.etat, L)) for t in inv.tags]
    ws = wb.create_sheet(onglet("tags", L))
    ecrire_tableau(ws, schema.COLS_TAGS, lignes, L,
                   listes={"categorie": listes["categorie"], "etat": listes["etat_tag"]})
    for k, t in enumerate(inv.tags, start=2):
        ws.cell(row=k, column=3).fill = remplir(t.couleur)

    lignes = [dict(nom=c[0][i], icone=c[1], un_seul=valeur("oui_non", c[2], L),
                   obligatoire=valeur("oui_non", c[3], L), description=c[4][i])
              for c in catalogue.CATEGORIES_TAGS]
    ecrire_tableau(wb.create_sheet(onglet("categories_tags", L)), schema.COLS_CATEGORIES_TAGS, lignes, L,
                   listes={"un_seul": listes["oui_non"], "obligatoire": listes["oui_non"]})

    lignes = [dict(id=g["id"], groupe=g["groupe"], termes=g["termes"],
                   actif=valeur("oui_non", "oui" if g["actif"] else "non", L),
                   fourni=valeur("oui_non", "oui" if g["fourni"] else "non", L))
              for g in inv.glossaire]
    ecrire_tableau(wb.create_sheet(onglet("glossaire", L)), schema.COLS_GLOSSAIRE, lignes, L,
                   listes={"actif": listes["oui_non"]})

    lignes = []
    for nom, couleurs in palettes.items():
        for k, (fr, en, code) in enumerate(couleurs, start=1):
            lignes.append(dict(palette=nom, ordre=k, nom=fr if L == "fr" else en, code=code))
    ws = wb.create_sheet(onglet("palettes", L))
    ecrire_tableau(ws, schema.COLS_PALETTES, lignes, L)
    for k, d in enumerate(lignes, start=2):
        ws.cell(row=k, column=4).fill = remplir(d["code"])
        if d["code"] in ("#000000", "#111111", "#0072B2", "#1D4ED8", "#7E3FBF", "#911EB4", "#8B5A2B"):
            ws.cell(row=k, column=4).font = police(color="FFFFFF")

    feuille_technique(wb, inv, "configuration")
    enregistrer(wb, chemin)


# --- Inventaire complet --------------------------------------------------------

NOMS_FICHIERS = {
    "fr": ("Cryothèque.xlsx", "Détails.xlsx", "Configuration.xlsx"),
    "en": ("Cryotheque.xlsx", "Details.xlsx", "Configuration.xlsx"),
}
# Ancien nom du classeur des plans : toujours lu, pour les inventaires créés avant le changement.
NOMS_ANCIENS = {0: ("Plans.xlsx",)}

ENTETE_JOURNAL = ["date", "auteur", "origine", "operation", "effet", "objet", "adresse", "champ", "avant", "apres"]


def ecrire_inventaire(inv, dossier, **details):
    dossier = Path(dossier)
    plans, det, conf = NOMS_FICHIERS[inv.langue]
    ecrire_configuration(inv, dossier / conf)
    ecrire_plans(inv, dossier / plans)
    ecrire_details(inv, dossier / det, **details)
    hist = dossier / "historique"
    (hist / "sauvegardes").mkdir(parents=True, exist_ok=True)
    (hist / "sauvegardes" / ".gardez-moi").write_text("")
    with open(hist / "journal.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(ENTETE_JOURNAL)
        for e in details.get("journal", ()):
            w.writerow([proteger_csv(_csv(e.get(k))) for k in ENTETE_JOURNAL])


def _csv(v):
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return "" if v is None else v
