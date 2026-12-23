"""Index de lecture des positions et export autonome de plans de contrôle."""
from pathlib import Path
import copy
import hashlib
import json
import re
import unicodedata

from modeles.generateur.texte_securise import sans_formule

from .erreurs import Erreur


def indexer(inv):
    from .metier import cle_place
    appareils = {a.id: a for a in inv.appareils}
    pieces, boites, tubes = {}, {}, {}
    for a in inv.appareils:
        pieces.setdefault(a.piece or "", []).append(a.id)
    for b in inv.boites:
        cle = (b.appareil, *cle_place(b))
        if cle in boites:
            raise Erreur("CONFLIT", f"Plusieurs boîtes à la position {cle}.")
        boites[cle] = b.id
    for t in inv.tubes:
        if t.statut not in ("present", "sorti"):
            continue
        cle = (t.boite, t.ligne, t.colonne)
        if cle in tubes:
            raise Erreur("CONFLIT", f"Plusieurs tubes à la position {cle}.")
        tubes[cle] = t.id
    return dict(appareils=appareils, pieces=pieces, boites=boites, tubes=tubes)


def nom_sur(nom, pris):
    nom = unicodedata.normalize("NFC", str(nom or "")).strip()
    nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", nom).strip(" .") or "Sans nom"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", nom):
        nom = "_" + nom
    nom = nom[:100].rstrip(" .")
    base, i = nom, 2
    while unicodedata.normalize("NFC", nom).casefold() in pris:
        suffixe = f" ({i})"
        nom = base[:100-len(suffixe)] + suffixe
        i += 1
    pris.add(unicodedata.normalize("NFC", nom).casefold())
    return nom


def pour_appareil(inv, ident):
    copie = copy.deepcopy(inv)
    copie.appareils = [a for a in copie.appareils if a.id == ident]
    for attr in ("etages", "racks", "tiroirs", "boites"):
        setattr(copie, attr, [o for o in getattr(copie, attr) if o.appareil == ident])
    ids = {b.id for b in copie.boites}
    copie.tubes = [t for t in copie.tubes if t.boite in ids]
    copie.objets_poses = [o for o in copie.objets_poses if o.appareil == ident]
    return copie


def navigation(chemin, inv, facades=None):
    """Ajoute des liens internes au seul classeur de contrôle créé par l'export."""
    from openpyxl import load_workbook
    from openpyxl.styles import Font
    from openpyxl.utils.cell import coordinate_from_string, get_column_letter
    from openpyxl.worksheet.hyperlink import Hyperlink
    from modeles.generateur import schema
    from .lecture import entetes, feuille, lire_tableau
    wb = load_workbook(chemin)
    cases = feuille(wb, "cases")
    cols = entetes(cases, schema.COLS_CASES)
    grilles = feuille(wb, "tubes_grilles")
    cg = entetes(grilles, schema.COLS_TUBES_GRILLES)
    nav = wb.create_sheet("Navigation", 0)
    nav.append(["Appareil / Equipment", "Position", "Plan", "Tubes"])
    def lien(cellule, feuille_, reference, libelle):
        cellule.value = libelle
        cellule.hyperlink = Hyperlink(ref=cellule.coordinate, location=f"'{feuille_.replace(chr(39), chr(39)*2)}'!{reference}")
        cellule.font = Font(color="0563C1", underline="single")
    grille_par_boite = {}
    boites = {b.id: b for b in inv.boites}
    appareils = {a.id: a for a in inv.appareils}
    for ligne in grilles.iter_rows(min_row=2, values_only=True):
        if ligne[cg["boite"]-1]:
            grille_par_boite.setdefault(ligne[cg["boite"]-1], (ligne[cg["onglet"]-1], ligne[cg["cellule"]-1]))
    # Les titres techniques donnent la cellule du rack sans interpréter son nom modifiable.
    titres = feuille(wb, "titres")
    racks = {r.id: r for r in inv.racks}
    blocs = []
    for _, titre in lire_tableau(titres, schema.COLS_TITRES):
        rack = racks.get(titre.get("rack"))
        if titre.get("genre") == "rack" and rack:
            blocs.append((rack, titre["onglet"], titre["cellule"]))
    grille_par_rack = {}
    for b in inv.boites:
        if b.id in grille_par_boite:
            grille_par_rack.setdefault((b.appareil, b.etage, b.rack), grille_par_boite[b.id])
    nav.cell(1, 5, "Bloc suivant / Next block")
    if facades:
        nav.cell(1, 6, "Façade / Front view")
        for nom in facades.values():
            lien(wb[nom]["A2"], "Navigation", "A1", "Navigation")
    colonnes_navigation = {onglet: wb[onglet].max_column + 2 for _, onglet, _ in blocs}
    for onglet, colonne in colonnes_navigation.items():
        ws = wb[onglet]
        ws.print_area = f"A1:{get_column_letter(colonne - 2)}{ws.max_row}"
    liens_par_ligne = {}

    def lien_plan(onglet, cellule, destination, reference, libelle):
        ws = wb[onglet]
        if onglet not in colonnes_navigation:
            colonnes_navigation[onglet] = ws.max_column + 2
            ws.print_area = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
        _, ligne = coordinate_from_string(cellule)
        cle_ligne = (onglet, ligne)
        decalage = liens_par_ligne.get(cle_ligne, 0)
        liens_par_ligne[cle_ligne] = decalage + 1
        colonne = colonnes_navigation[onglet] + decalage
        ws.column_dimensions[get_column_letter(colonne)].width = 18
        lien(ws.cell(ligne, colonne), destination, reference, libelle)

    for i, (rack, onglet, cellule) in enumerate(blocs):
        n = nav.max_row + 1
        nav.cell(n, 1, appareils[rack.appareil].nom)
        nav.cell(n, 2, f"{rack.nom} · {rack.etage}")
        lien(nav.cell(n, 3), onglet, cellule, "Rack")
        if facades and rack.appareil in facades:
            lien(nav.cell(n, 6), facades[rack.appareil], "A1", "Façade" if inv.langue == "fr" else "Front view")
        grille = grille_par_rack.get((rack.appareil, rack.etage, rack.position))
        if grille:
            g, ref = grille
            lien(nav.cell(n, 4), g, ref, "Tubes")
            lien_plan(onglet, cellule, g, ref, "Tubes")
        else:
            lien_plan(onglet, cellule, "Navigation", f"A{n}", "Navigation")
        if i + 1 < len(blocs):
            _, suivant, titre = blocs[i + 1]
            lien_plan(onglet, cellule, suivant, titre, "Suivant / Next")
    for ligne in cases.iter_rows(min_row=2, values_only=True):
        ident = ligne[cols["boite"]-1]
        if not ident:
            continue
        onglet, cellule = ligne[cols["onglet"]-1], ligne[cols["cellule"]-1]
        b = boites.get(ident)
        if not b:
            continue
        n = nav.max_row + 1
        nav.cell(n, 1, appareils[b.appareil].nom)
        nav.cell(n, 2, inv.adresse_boite(b))
        lien(nav.cell(n, 3), onglet, cellule, "Plan")
        if ident in grille_par_boite:
            g, ref = grille_par_boite[ident]
            lien(nav.cell(n, 4), g, ref, "Tubes")
            if appareils[b.appareil].type == "azote":
                lien_plan(onglet, cellule, g, ref, f"Tubes · {b.place or ''}")
    onglets = {g for g, _ in grille_par_boite.values()}
    onglets.update(l[cols["onglet"]-1] for l in cases.iter_rows(min_row=2, values_only=True)
                  if l[cols["onglet"]-1])
    for onglet in onglets:
        lien(wb[onglet]["A3"], "Navigation", "A1", "Navigation")
    for n in range(2, nav.max_row):
        lien(nav.cell(n, 5), "Navigation", f"A{n + 1}", "Suivant / Next")

    # Chaque bloc de tubes conserve son titre fixe. Le lien occupe la marge.
    blocs_tubes = {}
    for ligne in grilles.iter_rows(min_row=2, values_only=True):
        onglet, boite, cellule = (ligne[cg[k]-1] for k in ("onglet", "boite", "cellule"))
        if onglet and boite and cellule:
            _, rang = coordinate_from_string(cellule)
            cle = (onglet, boite)
            blocs_tubes[cle] = min(blocs_tubes.get(cle, rang - 1), rang - 1)
    ordre = {nom: i for i, nom in enumerate(wb.sheetnames)}
    blocs_tubes = sorted(((onglet, rang) for (onglet, _), rang in blocs_tubes.items()),
                         key=lambda b: (ordre[b[0]], b[1]))
    marges = {}
    for (onglet, rang), (suivant, rang_suivant) in zip(blocs_tubes, blocs_tubes[1:]):
        ws = wb[onglet]
        if onglet not in marges:
            largeur = ws.max_column
            ws.print_area = f"A1:{get_column_letter(largeur)}{ws.max_row}"
            marges[onglet] = largeur + 2
        colonne = marges[onglet]
        ws.column_dimensions[get_column_letter(colonne)].width = 22
        lien(ws.cell(rang, colonne), suivant, f"A{rang_suivant}", "Suivant / Next")
    nav.column_dimensions["A"].width = 28
    nav.column_dimensions["B"].width = 28
    nav.column_dimensions["E"].width = 22
    nav.freeze_panes = "C2"
    wb.active = 0
    sans_formule(wb).save(chemin)


def exporter(dossier_source, destination):
    """Produit un dossier neuf de contrôle. Aucun fichier source n'est publié."""
    from .application import consulter
    from . import classeurs_appareils
    source = Path(dossier_source).resolve()
    destination = Path(destination).resolve()
    if destination == source or source in destination.parents:
        raise Erreur("USAGE", "Choisissez un nouveau dossier extérieur à l'inventaire.")
    lot, rapprochement = consulter(source)
    if rapprochement.conflits:
        raise Erreur("CONFLIT", "Résolvez les conflits avant l'export.", rapprochement.conflits)
    inv = rapprochement.apres
    index = indexer(inv)
    plans, contenu = classeurs_appareils.preparer(inv, {a.id: lot.revision for a in inv.appareils})
    par_appareil = {f["appareil"]: f for f in plans["fichiers"]}
    destination.mkdir(parents=False, exist_ok=False)
    noms_pieces, noms_appareils, fichiers = set(), {}, []
    dossiers = {p: nom_sur(p or "Sans salle", noms_pieces) for p in index["pieces"]}
    for a in inv.appareils:
        salle = a.piece or ""
        rep = destination / dossiers[salle]
        rep.mkdir(exist_ok=True)
        noms = noms_appareils.setdefault(salle, set())
        chemin = rep / (nom_sur(a.nom, noms) + ".xlsx")
        copie = pour_appareil(inv, a.id)
        chemin.write_bytes(contenu[par_appareil[a.id]["chemin"]])
        from .excel_spatial import facades_racks
        facades = facades_racks(chemin, copie)
        navigation(chemin, copie, facades)
        fichiers.append(dict(appareil=a.id, nom=a.nom, piece=salle,
                             chemin=chemin.relative_to(destination).as_posix(),
                             sha256=hashlib.sha256(chemin.read_bytes()).hexdigest()))
    manifeste = dict(format="cryotheque-plans-controle-v1", inventaire_id=inv.id,
                     revision_source=lot.revision, fichiers=fichiers)
    (destination / "manifest.json").write_text(json.dumps(manifeste, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifeste
