"""Façade et pages de racks des seuls exports spatiaux de contrôle."""

from copy import copy

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, Protection
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.protection import SheetProtection

from modeles.generateur import schema
from modeles.generateur.ecriture import ecrire_tableau, feuille_plan
from modeles.generateur.modele import etiquette
from modeles.generateur.texte_securise import sans_formule
from . import lecture


def facades_racks(chemin, inv):
    """Sépare les racks et les niveaux ouverts dans les exports de contrôle."""
    facades = {}
    wb = load_workbook(chemin)
    cases_ws = lecture.feuille(wb, "cases")
    titres_ws = lecture.feuille(wb, "titres")
    cases = [c for _, c in lecture.lire_tableau(cases_ws, schema.COLS_CASES)]
    titres = [t for _, t in lecture.lire_tableau(titres_ws, schema.COLS_TITRES)]
    for app in inv.appareils:
        etages = [e for e in inv.etages if e.appareil == app.id]
        racks = [r for r in inv.racks if r.appareil == app.id]
        if (app.hierarchie_libre or app.type == "azote" or not etages or not racks
                or any(e.disposition not in ("racks", "ouverte") for e in etages)):
            continue
        ancien = next((c["onglet"] for c in cases if c["appareil"] == app.id), None)
        if ancien not in wb.sheetnames:
            continue
        index = wb.sheetnames.index(ancien)
        wb.remove(wb[ancien])
        cases = [c for c in cases if c["appareil"] != app.id]
        titres = [t for t in titres if t["appareil"] != app.id]
        facade = wb.create_sheet(ancien, index)
        facades[app.id] = facade.title
        facade["A1"] = f"{app.nom} · {'Façade' if inv.langue == 'fr' else 'Front view'}"
        facade["A1"].font = Font(bold=True, size=16)
        facade["A3"] = etiquette("etage", inv.langue, app.type, app.libelles_niveaux)
        facade.column_dimensions["A"].width = 16
        niveaux = sorted(e.numero for e in etages)
        par_numero = {e.numero: e for e in etages}
        for i, niveau in enumerate(reversed(niveaux), 4):
            nom = par_numero[niveau].nom
            facade.cell(i, 1, f"{niveau} · {nom}" if nom else str(niveau)).font = Font(bold=True)
            facade.row_dimensions[i].height = 30
        lignes = {n: 4 + len(niveaux) - 1 - i for i, n in enumerate(niveaux)}
        for rack in sorted(racks, key=lambda r: (r.etage, r.position)):
            # La copie ne sert qu'au dessin. Les coordonnées techniques gardent le numéro réel.
            sous = copy(inv)
            appareil = copy(app)
            appareil.nom = f"R{rack.etage}-{rack.position}"
            niveau, r = copy(next(e for e in etages if e.numero == rack.etage)), copy(rack)
            niveau.capacite, r.position = 1, 1
            sous.appareils, sous.etages, sous.racks = [appareil], [niveau], [r]
            sous.tiroirs = [t for t in inv.tiroirs if t.parent == rack.id]
            sous.boites = [copy(b) for b in inv.boites if b.appareil == app.id
                           and b.etage == rack.etage and b.rack == rack.position]
            for boite in sous.boites:
                boite.rack = 1
            titres_rack = []
            cases_rack = feuille_plan(wb, sous, appareil, titres=titres_rack)
            ws = wb.worksheets[-1]
            ws["A1"] = f"{app.nom} · {rack.nom}"
            ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False,
                                            selectLockedCells=False, selectUnlockedCells=False)
            for c in cases_rack:
                c["rack"] = rack.position
                for cle in ("cellule", "cellule_tags"):
                    ws[c[cle]].protection = Protection(locked=False)
            titres_rack = [t for t in titres_rack if t["genre"] == "rack"]
            for t in titres_rack:
                ws[t["cellule"]].protection = Protection(locked=False)
            cases.extend(cases_rack)
            titres.extend(titres_rack)
            cellule = facade.cell(lignes[rack.etage], rack.position + 1)
            nombre = len(sous.boites)
            cellule.value = f"{rack.nom} · {nombre}"
            cellule.hyperlink = Hyperlink(ref=cellule.coordinate, location=f"'{ws.title}'!A1")
            cellule.font = Font(color="0563C1", underline="single")
            cellule.alignment = Alignment(horizontal="center", vertical="center")
            facade.column_dimensions[get_column_letter(rack.position + 1)].width = 24
        for niveau in (e for e in etages if e.disposition == "ouverte"):
            sous = copy(inv)
            appareil = copy(app)
            appareil.nom = f"E{niveau.numero}"
            sous.appareils, sous.etages, sous.racks, sous.tiroirs = [appareil], [niveau], [], []
            sous.boites = [b for b in inv.boites if b.appareil == app.id and b.etage == niveau.numero]
            titres_niveau = []
            cases.extend(feuille_plan(wb, sous, appareil, titres=titres_niveau))
            ws = wb.worksheets[-1]
            ws["A1"] = f"{app.nom} · {niveau.nom or niveau.numero}"
            ws.protection = SheetProtection(sheet=True, formatColumns=False, formatRows=False,
                                            selectLockedCells=False, selectUnlockedCells=False)
            for c in cases:
                if c["onglet"] == ws.title:
                    for cle in ("cellule", "cellule_tags"):
                        ws[c[cle]].protection = Protection(locked=False)
            for t in titres_niveau:
                ws[t["cellule"]].protection = Protection(locked=False)
            titres.extend(titres_niveau)
            cellule = facade.cell(lignes[niveau.numero], 2)
            cellule.value = f"{niveau.nom or niveau.numero} · {len(sous.boites)}"
            cellule.hyperlink = Hyperlink(ref=cellule.coordinate, location=f"'{ws.title}'!A1")
            cellule.font = Font(color="0563C1", underline="single")
            cellule.alignment = Alignment(horizontal="center", vertical="center")
            facade.column_dimensions["B"].width = 24
        facade.freeze_panes = "B4"
        facade.page_setup.orientation = "landscape"
        facade.page_setup.fitToWidth = 1
        facade.sheet_properties.pageSetUpPr.fitToPage = True
    if facades:
        for ws, colonnes, lignes in ((cases_ws, schema.COLS_CASES, cases),
                                      (titres_ws, schema.COLS_TITRES, titres)):
            nom, position = ws.title, wb.index(ws)
            wb.remove(ws)
            nouveau = wb.create_sheet(nom, position)
            ecrire_tableau(nouveau, colonnes, lignes, inv.langue)
            nouveau.sheet_state = "hidden"
        sans_formule(wb).save(chemin)
    wb.close()
    return facades
