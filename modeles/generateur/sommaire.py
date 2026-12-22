"""Les deux premières pages de Cryothèque.xlsx : « Sommaire » et « Trouver ».

Sommaire : la façade de chaque appareil en miniature (niveau 1 en bas, rack 1 à gauche), avec le
remplissage de chaque rack ; un clic ouvre l'endroit sur le plan. Trouver : une ligne par boîte et par
objet posé, avec filtres. Les deux pages sont calculées : on écrit toujours au même endroit, sur le plan.
"""

import re
from datetime import date

from openpyxl.styles import Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.protection import SheetProtection

from . import textes
from .ecriture import (BORD, CENTRE_HAUT, ENCRE, FOND_BOITE_SANS_TAG, FOND_ENTETE, FOND_RACK, FORMAT_DATE, GRIS,
                       HACHURE, compter_tubes, mise_en_page, nom_onglet_plan, police, remplir)
from .modele import etiquette
from .schema import ONGLETS, onglet, valeur
from .texte_securise import ecrire_cellule

BLEU = "0B5394"
LARGE = 7   # colonnes occupées par les titres du sommaire
CADRE = Side(style="medium", color="475569")
# Du vide au plein : cinq bleus assez clairs pour que le texte noir reste lisible.
PALIERS = ((0, "FFFFFF"), (0.34, "E3F0FA"), (0.67, "C3DDF2"), (0.999, "93C1E6"), (2, "F6C98B"))


def _lier(cellule, onglet_, reference, **style):
    cellule.hyperlink = Hyperlink(ref=cellule.coordinate,
                                  location=f"'{onglet_.replace(chr(39), chr(39) * 2)}'!{reference}")
    style.setdefault("color", BLEU)
    cellule.font = police(underline="single", **style)


def _teinte(pris, total):
    part = pris / total if total else 0
    return remplir(next(c for seuil, c in PALIERS if part <= seuil))


def _zones(blocs, type_appareil):
    """Lignes de la façade miniature, de haut en bas : [(libellé, {colonne: (titre, cases)})]."""
    if len(blocs) == 1 and not blocs[0]["entetes"]:
        lignes = [(lib, {g: ("", c) for g, c in enumerate(rangee)}) for lib, rangee in blocs[0]["lignes"]]
        # Les tiroirs arrivent déjà de haut en bas ; ailleurs le premier niveau est en bas.
        return lignes if type_appareil == "tiroirs" else lignes[::-1]
    res = []
    for bloc in reversed(blocs):
        colonnes = {}
        for _lib, rangee in bloc["lignes"]:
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


def _feuille(wb, cle, langue, index):
    """Repart d'une page neuve, à la place choisie par l'équipe."""
    nom = onglet(cle, langue)
    for ancien in ONGLETS[cle]:
        if ancien in wb.sheetnames:
            index = wb.sheetnames.index(ancien)
            wb.remove(wb[ancien])
    ws = wb.create_sheet(nom, index)
    ws.sheet_view.showGridLines = False
    return ws


def feuille_sommaire(wb, inv, ou, comptes_boites, index=0):
    L, fr = inv.langue, inv.langue == "fr"
    ws = _feuille(wb, "sommaire", L, index)
    ws.column_dimensions["A"].width = 26
    ws["A1"] = inv.nom or "Cryothèque"
    ws["A1"].font = police(bold=True, size=18)
    ws["A2"] = textes.t("regle_sommaire", L)
    ws["A2"].font = police(size=10, color=GRIS)
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 42
    for haut in (1, 2):
        ws.merge_cells(start_row=haut, start_column=1, end_row=haut, end_column=LARGE)
    _lier(ws.cell(row=3, column=1, value=textes.t("lien_trouver", L)), onglet("trouver", L), "A1", bold=True)
    r, largeur = 5, 1
    for app in inv.appareils:
        plan = nom_onglet_plan(app.nom, L)
        groupes, blocs = mise_en_page(inv, app)
        zones = _zones(blocs, app.type)
        total = sum(1 for _l, cs in zones for _t, cases in cs.values() for c in cases if c.existe)
        pris = comptes_boites.get(app.id, 0)
        c = ws.cell(row=r, column=1, value=app.nom)
        _lier(c, plan, "A1", bold=True, size=14)
        fiche = [valeur("type_appareil", app.type, L), app.temperature, app.piece,
                 textes.t("compte_boites", L).format(n=pris, total=total)]
        objets = sum(1 for o in inv.objets_poses if o.appareil == app.id)
        if objets:
            fiche.append(textes.t("compte_objets", L).format(n=objets))
        ecrire_cellule(ws.cell(row=r, column=2), " · ".join(str(x) for x in fiche if x))
        ws.cell(row=r, column=2).font = police(size=11, color=GRIS)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=LARGE)
        ws.row_dimensions[r].height = 22
        r += 1
        if not zones:
            r += 1
            continue
        racks = [pos for pos, _n in groupes if pos is not None]
        colonnes = len(groupes)
        largeur = max(largeur, colonnes)
        if racks:
            for g, pos in enumerate(racks):
                c = ws.cell(row=r, column=g + 2, value=f"{etiquette('rack', L, app.type, app.libelles_niveaux)} {pos}")
                c.font, c.alignment = police(size=9, color=GRIS), Alignment(horizontal="center")
            r += 1
        debut = r
        for libelle, cs in zones:
            c = ws.cell(row=r, column=1, value=libelle)
            c.font, c.fill = police(bold=True), remplir(FOND_RACK)
            c.alignment = Alignment(vertical="center", wrap_text=True)
            for g in range(colonnes):
                c = ws.cell(row=r, column=g + 2)
                c.alignment, c.border = CENTRE_HAUT, BORD
                titre, cases = cs.get(g, ("", ()))
                existantes = [x for x in cases if x.existe]
                if not existantes:
                    if not (racks and len(cs) == 1 and 0 in cs and not cs[0][0]):
                        c.fill = HACHURE
                    continue
                n = sum(1 for x in existantes if x.boite)
                # Un rack rebaptisé garde son nom ; « Rack 2 » est déjà dit par la colonne.
                nom = "" if re.fullmatch(r"\D*\d+", titre or "1") else titre + "\n"
                ecrire_cellule(c, f"{nom}{n} / {len(existantes)}")
                c.fill = _teinte(n, len(existantes))
                place = ou.get(_cle(app, next((x for x in existantes if x.boite), existantes[0])))
                if place:
                    _lier(c, *place, size=10, bold=bool(n), color=ENCRE if n else GRIS)
            if len(cs) == 1 and colonnes > 1 and 0 in cs:
                ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=colonnes + 1)
            ws.row_dimensions[r].height = 26 if len(zones) <= 12 else 18
            r += 1
        for rr in range(debut, r):   # la carrosserie de l'appareil
            for cc in (1, colonnes + 1):
                c = ws.cell(row=rr, column=cc)
                b = c.border
                c.border = Border(left=CADRE if cc == 1 else b.left, right=CADRE if cc > 1 else b.right,
                                  top=b.top, bottom=b.bottom)
        for cc in range(1, colonnes + 2):
            for rr, cote in ((debut, "top"), (r - 1, "bottom")):
                c = ws.cell(row=rr, column=cc)
                b = c.border
                cotes = dict(left=b.left, right=b.right, top=b.top, bottom=b.bottom)
                cotes[cote] = CADRE
                c.border = Border(**cotes)
        r += 2
    for j in range(2, max(largeur + 1, LARGE) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 15
    if not inv.appareils:
        ws.cell(row=r, column=1, value=textes.t("sommaire_vide", L)).font = police(italic=True, color=GRIS)
    ws.freeze_panes = "A4"
    _page(ws, None)
    ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False)
    return ws


COLONNES = (("quoi", 30), ("adresse", 24), ("appareil", 18), ("etage", 10), ("rack", 10), ("tiroir", 10),
            ("place", 9), ("tubes", 12), ("tags", 30), ("alerte", 18), ("date", 13), ("notes", 44))


def feuille_trouver(wb, inv, ou, grilles, comptes_tubes, index=1):
    L = inv.langue
    ws = _feuille(wb, "trouver", L, index)
    ws["A1"] = textes.t("titre_trouver", L)
    ws["A1"].font = police(bold=True, size=16)
    ws["A2"] = textes.t("regle_trouver", L)
    ws["A2"].font = police(size=10, color=GRIS)
    ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 28
    for haut in (1, 2):
        ws.merge_cells(start_row=haut, start_column=1, end_row=haut, end_column=9)
    _lier(ws.cell(row=1, column=10, value=textes.t("lien_sommaire", L)), onglet("sommaire", L), "A1")
    for j, (cle, large) in enumerate(COLONNES, 1):
        c = ws.cell(row=3, column=j, value=textes.t("col_" + cle, L))
        c.font, c.fill, c.border = police(bold=True, color="FFFFFF"), remplir(FOND_ENTETE), BORD
        c.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = large
    ws.row_dimensions[3].height = 24
    appareils = {a.id: (i, a) for i, a in enumerate(inv.appareils)}
    boites = sorted((b for b in inv.boites if b.appareil in appareils), key=lambda b: (
        appareils[b.appareil][0], b.chemin or tuple(n or 0 for n in (b.etage, b.rack, b.tiroir, b.place))))
    par_boite = {}
    for g in grilles:
        if g.get("boite"):
            par_boite.setdefault(str(g["boite"]), (g["onglet"], g["cellule"]))
    r = 4
    for b in boites:
        app = appareils[b.appareil][1]
        tag = inv.tag_principal(b, "Personne" if L == "fr" else "Person") or inv.tag_principal(b)
        alertes = [valeur("etat_boite", "precieuse", L)] if b.etat == "precieuse" else []
        if b.risque != "aucun":
            alertes.append("⚠ " + valeur("risque", b.risque, L))
        chemin = list(b.chemin) if app.hierarchie_libre else [b.etage, b.rack, b.tiroir, b.place]
        if app.hierarchie_libre:
            chemin = ([" › ".join(map(str, chemin[:-1])), None, None] + chemin[-1:]) if chemin else [None] * 4
        valeurs = [b.contenu, inv.adresse_boite(b), app.nom, *chemin,
                   inv.remplissage(b, comptes_tubes[b.id]) or None, ", ".join(b.tags) or None,
                   " · ".join(alertes) or None, b.date_entree, b.remarques or None]
        for j, v in enumerate(valeurs, 1):
            if v in (None, ""):
                continue
            c = ws.cell(row=r, column=j)
            ecrire_cellule(c, v)
            c.font = police(size=10)
            if isinstance(v, date):
                c.number_format = FORMAT_DATE
        c = ws.cell(row=r, column=1)
        c.fill = remplir(tag.couleur) if tag else remplir(FOND_BOITE_SANS_TAG)
        cle = (app.id, " › ".join(map(str, b.chemin))) if app.hierarchie_libre else (
            app.id, b.etage, b.rack, b.tiroir, b.place)
        if cle in ou:
            _lier(c, *ou[cle], bold=True, size=10, color=ENCRE)
        if b.id in par_boite and b.detaillee:
            _lier(ws.cell(row=r, column=8), *par_boite[b.id], size=10)
        r += 1
    for o in sorted((o for o in inv.objets_poses if o.appareil in appareils),
                    key=lambda o: (appareils[o.appareil][0], o.plateau, o.rangee, o.colonne)):
        app = appareils[o.appareil][1]
        nom = o.nom + (f" × {o.quantite}" if o.quantite and o.quantite > 1 else "")
        for j, v in ((1, nom), (2, f"{app.nom}-{o.plateau}"), (3, app.nom), (4, o.plateau),
                     (9, ", ".join(o.tags)), (12, textes.t("objet_pose", L).format(rang=o.rangee, col=o.colonne))):
            if v not in (None, ""):
                ecrire_cellule(ws.cell(row=r, column=j), v)
                ws.cell(row=r, column=j).font = police(size=10)
        _lier(ws.cell(row=r, column=1), nom_onglet_plan(app.nom, L), "A1", bold=True, size=10, color=ENCRE)
        r += 1
    ws.auto_filter.ref = f"A3:{get_column_letter(len(COLONNES))}{max(4, r - 1)}"
    ws.freeze_panes = "B4"
    _page(ws, "3:3")
    # Filtrer et chercher restent permis ; on n'écrit pas ici, la saisie serait perdue au prochain enregistrement.
    ws.protection = SheetProtection(sheet=True, autoFilter=False, formatColumns=False, formatRows=False)
    return ws


def _page(ws, entete):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    if entete:
        ws.print_title_rows = entete


def poser(wb, inv, cases, grilles, comptes_tubes=None):
    """Écrit les deux pages et les liens plan ↔ tubes, à partir des repères déjà connus du classeur."""
    comptes_tubes = compter_tubes(inv) if comptes_tubes is None else comptes_tubes
    L = inv.langue
    ou = {_cle_ligne(c): (c["onglet"], c["cellule"]) for c in cases if c["onglet"] in wb.sheetnames}
    comptes = {}
    for b in inv.boites:
        comptes[b.appareil] = comptes.get(b.appareil, 0) + 1
    feuille_sommaire(wb, inv, ou, comptes)
    feuille_trouver(wb, inv, ou, grilles, comptes_tubes)
    premiere = {}
    for g in grilles:
        if g.get("boite") and g["onglet"] in wb.sheetnames:
            premiere.setdefault(str(g["boite"]), (g["onglet"], g["cellule"]))
    detaillees = {b.id for b in inv.boites if b.detaillee}
    for c in cases:
        if c["onglet"] not in wb.sheetnames or not c.get("cellule_tags"):
            continue
        bas = wb[c["onglet"]][c["cellule_tags"]]
        cible = premiere.get(str(c.get("boite") or ""))
        if cible and str(c["boite"]) in detaillees and bas.value:
            _lier(bas, *cible, size=8, italic=True)
    # Retour au sommaire, en ligne 3 : au-dessus des volets figés, donc toujours visible.
    plans = {nom_onglet_plan(a.nom, L): a for a in inv.appareils}
    onglets_tubes = {}
    for g in grilles:
        onglets_tubes.setdefault(g["onglet"], g.get("boite"))
    for nom in plans:
        if nom in wb.sheetnames:
            _lier(wb[nom].cell(row=3, column=1, value=textes.t("lien_sommaire", L)), onglet("sommaire", L), "A1", size=9)
    par_id = {b.id: b for b in inv.boites}
    noms = {a.id: a.nom for a in inv.appareils}
    for nom, ident in onglets_tubes.items():
        b = par_id.get(str(ident))
        if b and nom in wb.sheetnames and nom_onglet_plan(noms[b.appareil], L) in wb.sheetnames:
            _lier(wb[nom].cell(row=3, column=1, value=textes.t("lien_plan", L).format(nom=noms[b.appareil])),
                  nom_onglet_plan(noms[b.appareil], L), "A1", size=9)
