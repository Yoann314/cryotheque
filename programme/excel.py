"""Mise à jour des classeurs existants.

On modifie les fichiers tels qu'ils sont, au lieu de les régénérer : les colonnes
ajoutées par l'utilisateur, la configuration et les mises en forme sont conservées.
Seuls les onglets entièrement calculés (plans, légende, _Cases) sont redessinés.
"""

import json
import uuid
from copy import copy
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from modeles.generateur import catalogue, schema, textes
from modeles.generateur.ecriture import (FORMAT_DATE, ecrire_tableau, feuille_legende,
                                         feuille_plan, nom_onglet_plan, police, presenter_plans, remplir,
                                         appareils_a_grilles, feuilles_tubes, niveau_grille, replier_colonnes, texte_bas_boite,
                                         tous_onglets_tubes)

from modeles.generateur.modele import Contenant, Etage, compter_tubes
from modeles.generateur.sommaire import poser
from modeles.generateur.texte_securise import ecrire_cellule, sans_formule

from . import classeur_rapide, lecture, metier
from .erreurs import Erreur
from .lecture import entetes, entier, feuille, normaliser, onglet_plan_renomme, texte
from .rapprochement import retenir_textes_plans, zones_calculees

JOURNAL_RECENT = 500
# Champs communs d'un tube dont la colonne est repliée tant que personne ne s'en sert.
COLONNES_FICHE = {"type_tube", "provenance", "bouchon", "groupe", "lien", "lien_b414", "lien_cle", "precieux",
                  "risque", "cycles", "issu_de", "variables_modele"}


def _comparable(v):
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return v.isoformat()
    return texte(v)


def _ecrire(ws, ligne, colonne, v):
    c = ws.cell(row=ligne, column=colonne)
    if _comparable(c.value) == _comparable(v):
        return
    ecrire_cellule(c, None if v == "" else v)
    if isinstance(v, (date, datetime)):
        c.number_format = FORMAT_DATE


def _lignes_remplies(ws, pos):
    res = []
    for n in range(2, ws.max_row + 1):
        if any(texte(ws.cell(row=n, column=j).value) for j in pos.values()):
            res.append(n)
    return res


def _ajouter(ws, pos, apres_ligne, valeurs):
    n = apres_ligne + 1
    for cle, v in valeurs.items():
        if cle in pos and v not in (None, ""):
            _ecrire(ws, n, pos[cle], v)
            ws.cell(row=n, column=pos[cle]).font = police()
    return n


def _ajuster_filtre(ws, derniere_ligne):
    if ws.auto_filter.ref:
        debut, fin = ws.auto_filter.ref.split(":")
        colonne = "".join(c for c in fin if c.isalpha())
        ws.auto_filter.ref = f"{debut}:{colonne}{max(2, derniere_ligne)}"


def _enregistrer(wb):
    return classeur_rapide.enregistrer(wb)


def _ecrire_technique(ws, colonnes, lignes, langue):
    """Onglet masqué, réécrit en entier à chaque enregistrement."""
    ecrire_tableau(ws, colonnes, [], langue)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(colonnes))}{max(2, len(lignes) + 1)}"
    classeur_rapide.poser_lignes(ws, colonnes, lignes)
    ws.sheet_state = "hidden"


def _synchroniser(ws, colonnes, objets, valeurs, cles_objet, cles_ligne, retires=(), apres_ecriture=None):
    """Met un onglet en accord avec une liste d'objets, ligne par ligne.

    Chaque ligne est rattachée à un objet par ses clés (l'ID d'abord, puis un repli pour
    les lignes saisies sans ID). Les lignes rattachées sont mises à jour colonne par
    colonne ; les objets sans ligne sont ajoutés en bas ; une ligne n'est effacée que si
    son ID figure dans `retires`. Les colonnes inconnues du logiciel ne sont jamais touchées.
    """
    pos = entetes(ws, colonnes)
    index = {}
    for o in objets:
        for k in cles_objet(o):
            index.setdefault(k, o)
    faits, a_effacer = set(), []
    for n in _lignes_remplies(ws, pos):
        ligne = {cle: ws.cell(row=n, column=j).value for cle, j in pos.items()}
        o = next((index[k] for k in cles_ligne(ligne) if k in index and id(index[k]) not in faits), None)
        if o is None:
            if texte(ligne.get("id")) and texte(ligne.get("id")) in retires:
                a_effacer.append(n)
            continue
        faits.add(id(o))
        for cle, v in valeurs(o).items():
            if cle in pos:
                _ecrire(ws, n, pos[cle], v)
        if apres_ecriture:
            apres_ecriture(ws, n, pos, o)
    for n in reversed(a_effacer):
        ws.delete_rows(n)
    derniere = max(_lignes_remplies(ws, pos), default=1)
    for o in objets:
        if id(o) not in faits:
            derniere = _ajouter(ws, pos, derniere, valeurs(o))
            if apres_ecriture:
                apres_ecriture(ws, derniere, pos, o)
    _ajuster_filtre(ws, derniere)
    return pos


def _completer_colonnes(ws, colonnes, cles, L):
    """Ajoute à droite les colonnes apparues dans une version plus récente (classeur déjà existant)."""
    pos = entetes(ws, colonnes)
    for col in colonnes:
        if col.cle in cles and col.cle not in pos:
            j = ws.max_column + 1
            c = ws.cell(row=1, column=j, value=col.fr if L == "fr" else col.en)
            modele = ws.cell(row=1, column=j - 1)
            if modele.has_style:
                c._style = copy(modele._style)


def _cle_id(ligne):
    i = texte(ligne.get("id"))
    return [("id", i)] if i else []


def _technique(wb, revision, auteur, nom, inventaire_id):
    ws = feuille(wb, "technique")
    nouveau = dict(inventaire_id=inventaire_id, revision=revision, enregistre_le=datetime.now().isoformat(timespec="seconds"),
                   enregistre_par=auteur)
    if nom:
        nouveau["inventaire_nom"] = nom
    for n in range(2, ws.max_row + 1):
        cle = texte(ws.cell(row=n, column=1).value)
        if cle in nouveau:
            ecrire_cellule(ws.cell(row=n, column=2), nouveau[cle])


# --- Cryothèque.xlsx (plans) ----------------------------------------------------------------

def _ligne_boite(inv, b, nombre_tubes):
    L = inv.langue
    return dict(
        adresse=metier.adresse(inv, b), appareil=metier.nom_appareil(inv, b.appareil),
        etage=b.etage, rack=b.rack, tiroir=b.tiroir, place=b.place,
        chemin=" › ".join(map(str, b.chemin)), contenu=b.contenu,
        tags=", ".join(b.tags), couleur=b.couleur, tags_herites=", ".join(inv.tags_herites_boite(b)),
        heriter_tags=_oui(b.heriter_tags, L),
        notation_positions=(schema.valeur("notation_positions", b.notation_positions, L)
                            if b.notation_positions else ""),
        ordre_remplissage=(schema.valeur("ordre_remplissage", b.ordre_remplissage, L)
                           if b.ordre_remplissage else ""),
        sauter_i=("" if b.sauter_i is None else _oui(b.sauter_i, L)),
        gabarit=inv.g_boite(b.gabarit)["noms"][0 if L == "fr" else 1],
        groupes_positions=json.dumps(b.groupes_positions, ensure_ascii=False, separators=(",", ":")),
        niveau=schema.valeur("niveau_boite", "detaillee" if b.detaillee else "simple", L),
        tubes=inv.remplissage(b, nombre_tubes), date_entree=b.date_entree,
        etat=schema.valeur("etat_boite", b.etat, L),
        risque="" if b.risque == "aucun" else schema.valeur("risque", b.risque, L),
        remarques=b.remarques, id=b.id)


def _maj_boites(ws, inv, modifiees, auteur, comptes_tubes):
    pos = entetes(ws, schema.COLS_BOITES)
    par_id = {b.id: b for b in inv.boites}
    par_place = {(normaliser(metier.nom_appareil(inv, b.appareil)),) + metier.cle_place(b): b
                 for b in inv.boites}
    faites, a_effacer = set(), []
    for n in _lignes_remplies(ws, pos):
        def val(cle):
            return ws.cell(row=n, column=pos[cle]).value if cle in pos else None
        ident = texte(val("id"))
        if ident:
            b = par_id.get(ident)
        else:
            app = next((a for a in inv.appareils if normaliser(a.nom) == normaliser(val("appareil"))), None)
            if app and app.hierarchie_libre:
                parties = [p.strip() for p in texte(val("chemin")).split("›")]
                cle_place = tuple(int(p) for p in parties) if parties and all(p.isdigit() for p in parties) else ()
            else:
                cle_place = tuple(entier(val(k)) for k in metier.NIVEAUX)
            cle = (normaliser(val("appareil")),) + cle_place
            b = par_place.get(cle)
        if not b or b.id in faites:
            a_effacer.append(n)
            continue
        faites.add(b.id)
        valeurs = _ligne_boite(inv, b, comptes_tubes[b.id])
        if b.id in modifiees:
            valeurs.update(modifie_le=date.today(), modifie_par=auteur)
        for cle, v in valeurs.items():
            if cle in pos:
                _ecrire(ws, n, pos[cle], v)
    for n in reversed(a_effacer):
        ws.delete_rows(n)
    derniere = max(_lignes_remplies(ws, pos), default=1)
    for b in inv.boites:
        if b.id not in faites:
            valeurs = _ligne_boite(inv, b, comptes_tubes[b.id])
            valeurs.update(modifie_le=date.today(), modifie_par=auteur)
            derniere = _ajouter(ws, pos, derniere, valeurs)
    _ajuster_filtre(ws, derniere)


def _maj_photos_boites(wb, lot, inv):
    """Stocke les data URI par morceaux, sans dépasser la taille d'une cellule Excel."""
    ws = wb["media_boites"] if "media_boites" in wb.sheetnames else wb.create_sheet("media_boites")
    ws.sheet_state = "veryHidden"
    reserves = set()
    reserves.update(texte(l.get("objet")) for l in lot.corbeille
                    if texte(l.get("type_objet")).casefold() in ("boite", "boîte", "box"))
    ids_gardes = {b.id for b in inv.boites} | reserves
    ids_gardes.update(texte(l.get("id")) for _numero, l in lot.lignes_boites if texte(l.get("id")))
    photos = {ident: photo for ident, photo in lot.photos_boites.items() if ident in ids_gardes}
    for b in inv.boites:
        if b.photo:
            photos[b.id] = metier.valider_photo(b.photo)
        else:
            photos.pop(b.id, None)

    if ws.max_row:
        ws.delete_rows(1, ws.max_row)
    for colonne, titre in enumerate(("ID boîte", "Partie", "Données image"), start=1):
        ws.cell(row=1, column=colonne, value=titre)
    ligne = 2
    for ident, photo in sorted(photos.items()):
        for partie, debut in enumerate(range(0, len(photo), 30_000)):
            ws.cell(row=ligne, column=1, value=ident)
            ws.cell(row=ligne, column=2, value=partie)
            ws.cell(row=ligne, column=3, value=photo[debut:debut + 30_000])
            ligne += 1


def _maj_photos_appareils(wb, lot, inv):
    """Stocke les photos d'appareils dans un onglet masqué de Cryothèque.xlsx."""
    ws = wb["media_appareils"] if "media_appareils" in wb.sheetnames else wb.create_sheet("media_appareils")
    ws.sheet_state = "veryHidden"
    reserves = {texte(l.get("objet")) for l in lot.corbeille
                if texte(l.get("type_objet")).casefold() in ("appareil", "device")}
    ids_gardes = {a.id for a in inv.appareils} | set(inv.archives) | reserves
    photos = {ident: photo for ident, photo in lot.photos_appareils.items() if ident in ids_gardes}
    for appareil in inv.appareils:
        if appareil.photo:
            photo = metier.valider_photo(appareil.photo)
            empreinte = metier.empreinte_photo(photo)
            if appareil.photo_sha256 and appareil.photo_sha256 != empreinte:
                raise Erreur("FICHIERS_INVALIDES", f"La photo de l'appareil {appareil.nom} ne correspond plus à son empreinte.")
            appareil.photo_sha256 = empreinte
            photos[appareil.id] = photo
        else:
            appareil.photo_sha256 = ""
            photos.pop(appareil.id, None)

    if ws.max_row:
        ws.delete_rows(1, ws.max_row)
    for colonne, titre in enumerate(("ID appareil", "Partie", "Données image"), start=1):
        ws.cell(row=1, column=colonne, value=titre)
    ligne = 2
    for ident, photo in sorted(photos.items()):
        for partie, debut in enumerate(range(0, len(photo), 30_000)):
            ws.cell(row=ligne, column=1, value=ident)
            ws.cell(row=ligne, column=2, value=partie)
            ws.cell(row=ligne, column=3, value=photo[debut:debut + 30_000])
            ligne += 1


def _maj_racks(ws, inv, retires):
    def valeurs(r):
        return dict(nom=r.nom, appareil=metier.nom_appareil(inv, r.appareil), etage=r.etage, position=r.position,
                    gabarit=inv.g_rack(r.gabarit)["nom"], tags=", ".join(r.tags),
                    tags_herites=", ".join(inv.tags_herites_rack(r)),
                    heriter_tags=_oui(r.heriter_tags, inv.langue), couleur=r.couleur, remarques=r.remarques,
                    id=r.id)

    def cles_ligne(l):
        return _cle_id(l) + [("pos", normaliser(l.get("appareil")), entier(l.get("etage")), entier(l.get("position")))]

    _synchroniser(ws, schema.COLS_RACKS, inv.racks, valeurs,
                  lambda r: [("id", r.id), ("pos", normaliser(metier.nom_appareil(inv, r.appareil)),
                                            r.etage, r.position)],
                  cles_ligne, retires)


def _placer(wb, ws, index):
    wb._sheets.remove(ws)
    wb._sheets.insert(index, ws)


def proteger_plans_existants(chemin):
    """Applique la présentation protégée à un Cryothèque.xlsx écrit avant cette protection.

    Ne change aucune valeur : seuls la protection des cellules et l'affichage des onglets changent.
    """
    wb = load_workbook(chemin)
    tech = {texte(k): v for k, v in feuille(wb, "technique").iter_rows(min_row=2, max_col=2, values_only=True)}
    langue = texte(tech.get("langue")) or "fr"
    ws = feuille(wb, "cases")
    pos = entetes(ws, schema.COLS_CASES)
    cases = [dict(onglet=texte(ws.cell(row=n, column=pos["onglet"]).value),
                  cellule=texte(ws.cell(row=n, column=pos["cellule"]).value),
                  cellule_tags=texte(ws.cell(row=n, column=pos["cellule_tags"]).value) if "cellule_tags" in pos else "")
             for n in range(2, ws.max_row + 1) if ws.cell(row=n, column=pos["onglet"]).value]
    titres = []
    try:
        ws = feuille(wb, "titres")
        pos = entetes(ws, schema.COLS_TITRES)
        titres = [dict(onglet=texte(ws.cell(row=n, column=pos["onglet"]).value),
                       cellule=texte(ws.cell(row=n, column=pos["cellule"]).value))
                  for n in range(2, ws.max_row + 1) if ws.cell(row=n, column=pos["onglet"]).value]
    except Erreur:
        pass
    onglets = [n for n in wb.sheetnames if n in {c["onglet"] for c in cases}]
    presenter_plans(wb, onglets, cases, langue, [t for t in titres if t["onglet"] in onglets])
    Path(chemin).write_bytes(_enregistrer(wb))


def _maj_feuilles_tubes(wb, inv, anciens):
    """Recalcule les onglets « Tubes … » des cuves d'azote en gardant leur place dans le classeur.

    anciens : titres des onglets de tubes écrits la dernière fois. Un onglet nouveau se place
    juste après le plan de sa cuve (ou après ses autres onglets de tubes).
    """
    onglets = tous_onglets_tubes(inv)
    prevus = {app.id: [t for _n, t in onglets.get(app.id, [])] for app in appareils_a_grilles(inv)}
    tous = {t for ts in prevus.values() for t in ts}
    a_retirer = [n for n in wb.sheetnames if n in tous or n in anciens]
    places = {n: wb.sheetnames.index(n) for n in a_retirer}
    for n in sorted(a_retirer, key=places.get, reverse=True):
        wb.remove(wb[n])
    grilles, crees = [], []
    for app in appareils_a_grilles(inv):
        titres, cases = feuilles_tubes(wb, inv, app, onglets)
        grilles += cases
        crees += [(app, t) for t in titres]
    for app, titre in sorted((x for x in crees if x[1] in places), key=lambda x: places[x[1]]):
        _placer(wb, wb[titre], min(places[titre], len(wb.sheetnames) - 1))
    for app, titre in crees:
        if titre in places:
            continue
        voisins = [nom_onglet_plan(app.nom, inv.langue)] + [t for t in prevus[app.id] if t != titre]
        indices = [wb.sheetnames.index(n) for n in voisins if n in wb.sheetnames and
                   (n == voisins[0] or n in places or prevus[app.id].index(n) < prevus[app.id].index(titre))]
        if indices:
            _placer(wb, wb[titre], max(indices) + 1)
    return grilles


def _maj_grilles_tubes_ciblees(wb, inv, lot, boites_modifiees):
    """Redessine seulement les onglets contenant les tubes modifiés."""
    prevus = tous_onglets_tubes(inv)
    boites = {b.id: b for b in inv.boites if b.id in boites_modifiees}
    appareils = {a.id: a for a in inv.appareils}
    titres = set()
    for b in boites.values():
        a = appareils[b.appareil]
        niveau = niveau_grille(a, b)
        titres.update(t for n, t in prevus.get(a.id, []) if n == niveau)
    titres.update(texte(c.get("onglet")) for c in lot.grilles
                  if c.get("colonnes_inconnues") or texte(c.get("valeur")) != texte(c.get("texte_ecrit")))
    anciens = {texte(c.get("onglet")) for c in lot.grilles if texte(c.get("boite")) in boites_modifiees}
    if not titres <= set(wb.sheetnames) or anciens - titres:
        return _maj_feuilles_tubes(wb, inv, {texte(c.get("onglet")) for c in lot.grilles})
    places = {t: wb.sheetnames.index(t) for t in titres}
    for titre in titres:
        wb.remove(wb[titre])
    grilles = [c for c in lot.grilles if texte(c.get("onglet")) not in titres]
    selection = {a: [(n, t) for n, t in niveaux if t in titres] for a, niveaux in prevus.items()}
    for app in inv.appareils:
        if selection.get(app.id):
            _, cases = feuilles_tubes(wb, inv, app, selection)
            grilles.extend(cases)
    for titre in sorted(titres, key=places.get):
        _placer(wb, wb[titre], min(places[titre], len(wb.sheetnames) - 1))
    return grilles


def mettre_a_niveau_plans(dossier):
    """Cryothèque.xlsx écrit par une version précédente : onglets libérés, titres renommables.

    Retire le verrou de structure (l'équipe peut réordonner les onglets) et ajoute l'onglet
    masqué _Titres avec les titres d'étage et les en-têtes de rack, déverrouillés. Aucune valeur
    ne change ; un titre dont le texte ne correspond pas au plan recalculé est laissé de côté.
    Renvoie True si le fichier a été modifié.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Protection
    from . import stockage

    def etat_mise_a_niveau(wb):
        verrouille = bool(wb.security and wb.security.lockStructure)
        try:
            feuille(wb, "titres")
            sans_titres = False
        except Erreur:
            sans_titres = True
        try:
            feuille(wb, "tubes_grilles")
            sans_grilles = False
        except Erreur:
            sans_grilles = True
        return verrouille, sans_titres, sans_grilles

    stockage.exiger_aucune_transaction(dossier)
    lot = lecture.lire(dossier)
    if not any(etat_mise_a_niveau(lot.classeur("plans"))):
        return False

    with stockage.Verrou(dossier, "Cryothèque · mise à niveau", lot.delai_verrou, True) as verrou:
        stockage.exiger_aucune_transaction(dossier)
        lot = lecture.lire(dossier)
        stockage.exiger_excel_ferme(lot.chemins)
        wb = lot.classeur("plans")
        verrouille, sans_titres, sans_grilles = etat_mise_a_niveau(wb)
        if not verrouille and not sans_titres and not sans_grilles:
            return False

        from .application import consulter
        inv = consulter(dossier)[1].apres
        if sans_grilles:
            grilles = _maj_feuilles_tubes(wb, inv, set())
            ws = wb.create_sheet(schema.ONGLETS["tubes_grilles"][0 if inv.langue == "fr" else 1])
            ecrire_tableau(ws, schema.COLS_TUBES_GRILLES, grilles, inv.langue)
            ws.sheet_state = "hidden"
        if sans_titres:
            titres = []
            for app in inv.appareils:
                calcules = []
                feuille_plan(Workbook(), inv, app, titres=calcules)
                for t in calcules:
                    ws_plan = wb[t["onglet"]] if t["onglet"] in wb.sheetnames else None
                    if ws_plan is not None and texte(ws_plan[t["cellule"]].value) == texte(t["texte_ecrit"]):
                        ws_plan[t["cellule"]].protection = Protection(locked=False)
                        titres.append(t)
            ws = wb.create_sheet(schema.ONGLETS["titres"][0 if inv.langue == "fr" else 1])
            ecrire_tableau(ws, schema.COLS_TITRES, titres, inv.langue)
            ws.sheet_state = "hidden"
        wb.security = None

        nouveaux = dict(lot.octets)
        nouveaux["plans"] = _enregistrer(wb)
        operation = f"OP-MISE-A-NIVEAU-{uuid.uuid4().hex[:12]}"
        journal = [dict(date=datetime.now().isoformat(timespec="seconds"), auteur="Cryothèque",
                        origine="logiciel", operation=operation, effet=1, objet=inv.id,
                        adresse="", champ="mise à niveau du plan", avant="ancien format",
                        apres="format courant")]
        stockage.publier(lot, nouveaux, lot.reference, journal, operation, verrou)
    return True


def mettre_a_niveau_numerotation(dossier):
    """Convertit une seule fois les coordonnées historiques en numérotation bas-vers-haut.

    Le marqueur est écrit avec les trois classeurs par la publication transactionnelle
    commune. Elle refuse un classeur Excel ouvert et sauvegarde les originaux avant
    le premier remplacement.
    """
    from . import application
    from .numerotation import VERSION_NIVEAUX, convention_lot, convertir_ancienne_numerotation

    if convention_lot(lecture.lire(dossier)):
        return False

    def convertir(ctx):
        # Une autre instance a pu finir la mise à niveau pendant l'attente du verrou.
        if convention_lot(ctx.lot):
            return 0
        mouvements = [dict(ligne) for ligne in ctx.lot.mouvements]
        corbeille = [dict(ligne) for ligne in ctx.lot.corbeille]
        nb_changements = len(convertir_ancienne_numerotation(ctx.inv, mouvements, corbeille))
        if mouvements != ctx.lot.mouvements:
            ctx.remplacer_mouvements = mouvements
        if corbeille != ctx.lot.corbeille:
            ctx.remplacer_corbeille = corbeille
        parametres = [dict(ligne) for ligne in ctx.lot.parametres]
        marqueur = next((ligne for ligne in parametres
                         if texte(ligne.get("cle")) == "convention_niveaux"), None)
        if marqueur is None:
            marqueur = next(dict(ligne) for ligne in textes.parametres(ctx.inv, ctx.inv.langue)
                            if ligne["cle"] == "convention_niveaux")
            parametres.append(marqueur)
        else:
            marqueur["valeur"] = VERSION_NIVEAUX
        ctx.remplacer_parametres = parametres
        return nb_changements

    resultat = application.executer(
        dossier, convertir, appliquer=True, auteur="Cryothèque", origine="migration",
        operation_id=f"OP-NUMEROTATION-BAS-HAUT-{uuid.uuid4().hex[:12]}")
    return bool(resultat.get("applique"))


def _marquer_plans(wb, inv, revision, cases):
    from modeles.generateur.edition import marquer_feuille
    noms = {nom_onglet_plan(a.nom, inv.langue) for a in inv.appareils}
    noms.update(texte(c.get("onglet")) for c in cases)
    for nom in noms.intersection(wb.sheetnames):
        marquer_feuille(wb[nom], revision)


def construire_plans(lot, inv, modifiees, revision, auteur, retires=(), conserver_plans=False,
                     boites_tubes_modifies=()):
    """Renvoie (octets de Cryothèque.xlsx, texte des zones calculées des plans)."""
    wb = lot.classeur("plans", sans=("cases", "titres", "tubes_grilles") if not conserver_plans else ("tubes_grilles",))
    if conserver_plans:
        cases = {texte(c.get("boite")): c for c in lot.cases if texte(c.get("boite")) in boites_tubes_modifies}
        if (set(cases) != set(boites_tubes_modifies)
                or any(c.get("onglet") not in wb.sheetnames or not c.get("cellule_tags") for c in cases.values())):
            conserver_plans = False
    if conserver_plans:
        comptes = compter_tubes(inv)
        boites = {b.id: b for b in inv.boites}
        ws_boites = feuille(wb, "boites")
        colonnes = entetes(ws_boites, schema.COLS_BOITES)
        lignes_boites = {texte(ws_boites.cell(n, colonnes["id"]).value): n
                         for n in range(2, ws_boites.max_row + 1)}
        if not set(cases) <= set(lignes_boites):
            raise Erreur("FICHIERS_INVALIDES", "Une boîte du plan manque dans l'onglet Boîtes.")
        zones = {onglet: dict(cellules) for onglet, cellules in lot.reference["zones_plans"].items()}
        for ident, case in cases.items():
            b = boites[ident]
            bas = texte_bas_boite(inv, b, comptes[ident])
            ecrire_cellule(wb[case["onglet"]][case["cellule_tags"]], bas)
            cellules = zones.setdefault(case["onglet"], {})
            if bas:
                cellules[case["cellule_tags"]] = bas
            else:
                cellules.pop(case["cellule_tags"], None)
            _ecrire(ws_boites, lignes_boites[ident], colonnes["tubes"], inv.remplissage(b, comptes[ident]))
        grilles = _maj_grilles_tubes_ciblees(wb, inv, lot, set(boites_tubes_modifies))
        ancien = feuille(wb, "tubes_grilles")
        index, titre = wb.index(ancien), ancien.title
        wb.remove(ancien)
        ws = wb.create_sheet(titre, index)
        _ecrire_technique(ws, schema.COLS_TUBES_GRILLES, grilles, inv.langue)
        poser(wb, inv, [c for c in lot.cases if c.get("onglet")], grilles, comptes)
        _noter_retours(wb, inv, zones)
        _marquer_plans(wb, inv, revision, lot.cases)
        _technique(wb, revision, auteur, inv.nom, inv.id)
        return _plans_ecrits(wb, zones)
    comptes_tubes = compter_tubes(inv)
    _maj_boites(feuille(wb, "boites"), inv, modifiees, auteur, comptes_tubes)
    _maj_photos_boites(wb, lot, inv)
    _maj_photos_appareils(wb, lot, inv)
    _maj_racks(feuille(wb, "racks"), inv, retires)

    onglets_plans = {texte(c.get("onglet")) for c in lot.cases}
    # Un plan dont l'équipe a renommé l'onglet reprend son nom (le logiciel le retrouve par son titre).
    for app in inv.appareils:
        titre = nom_onglet_plan(app.nom, inv.langue)
        if titre not in wb.sheetnames:
            ws = onglet_plan_renomme(wb, app.nom, onglets_plans | {titre})
            if ws is not None:
                onglets_plans.discard(ws.title)
                ws.title = titre
                onglets_plans.add(titre)
    # Plans d'un appareil renommé ou archivé : l'ancien onglet disparaît (il est recalculé).
    actuels = {nom_onglet_plan(a.nom, inv.langue) for a in inv.appareils}
    for titre in onglets_plans - actuels:
        if titre in wb.sheetnames:
            wb.remove(wb[titre])
    onglets_plans &= actuels
    cases, zones, cases_titres, titres = [], {}, set(), []
    for app in inv.appareils:
        titre = nom_onglet_plan(app.nom, inv.langue)
        if titre in wb.sheetnames:
            index = wb.sheetnames.index(titre)
            wb.remove(wb[titre])
        else:
            # Juste après le dernier plan existant, même si l'équipe a réordonné les onglets.
            places = [i for i, n in enumerate(wb.sheetnames) if n in onglets_plans or n in cases_titres]
            index = 1 + max(places) if places else 1
        nouvelles = feuille_plan(wb, inv, app, "Personne" if inv.langue == "fr" else "Person", titres, comptes_tubes)
        cases_titres.add(titre)
        ws = wb[titre]
        _placer(wb, ws, index)
        cases += nouvelles
        zones[titre] = zones_calculees(ws, {c["cellule"] for c in nouvelles})

    grilles = _maj_feuilles_tubes(wb, inv, {texte(c.get("onglet")) for c in lot.grilles})
    tableaux = {"cases": (schema.COLS_CASES, cases), "titres": (schema.COLS_TITRES, titres),
                "tubes_grilles": (schema.COLS_TUBES_GRILLES, grilles)}
    for cle, construire in (("legende", lambda: feuille_legende(wb, inv)), ("cases", None), ("titres", None),
                            ("tubes_grilles", None)):
        try:
            ancien = feuille(wb, cle)
        except Erreur:  # classeur écrit avant l'onglet _Titres
            ancien = None
        if ancien is not None:
            index, titre = wb.sheetnames.index(ancien.title), ancien.title
            wb.remove(ancien)
        else:
            index, titre = len(wb.sheetnames), schema.ONGLETS[cle][0 if inv.langue == "fr" else 1]
        if construire:
            construire()
        else:
            ws = wb.create_sheet(titre)
            _ecrire_technique(ws, *tableaux[cle], inv.langue)
        _placer(wb, wb[titre], index)

    poser(wb, inv, cases, grilles, comptes_tubes)
    # Seuls les onglets fabriqués ici : ceux de l'équipe gardent leurs formules.
    sans_formule(wb, cases_titres | {g["onglet"] for g in grilles}
                 | {schema.ONGLETS[cle][0 if inv.langue == "fr" else 1] for cle in ("sommaire", "trouver", "legende")})
    _noter_retours(wb, inv, zones)
    presenter_plans(wb, [nom_onglet_plan(a.nom, inv.langue) for a in inv.appareils], cases, inv.langue, titres)
    _marquer_plans(wb, inv, revision, cases)
    _technique(wb, revision, auteur, inv.nom, inv.id)
    return _plans_ecrits(wb, zones)


def _noter_retours(wb, inv, zones):
    """Le lien « Sommaire » de chaque plan est posé en dernier : il fait partie des textes du logiciel."""
    for app in inv.appareils:
        titre = nom_onglet_plan(app.nom, inv.langue)
        if titre in wb.sheetnames:
            zones.setdefault(titre, {})["A3"] = texte(wb[titre]["A3"].value)


def _plans_ecrits(wb, zones):
    octets = _enregistrer(wb)
    retenir_textes_plans(octets, wb, zones)
    return octets, zones


# --- Détails.xlsx --------------------------------------------------------------

def _migrer_cellules(ws, colonnes, anciennes, nouvelles):
    """Met à jour les adresses sans déplacer les lignes ni toucher aux colonnes libres."""
    pos = entetes(ws, colonnes)
    numeros = [n for n, _ in lecture.lire_tableau(ws, colonnes)]
    if not len(numeros) == len(anciennes) == len(nouvelles):
        raise Erreur("FICHIERS_INVALIDES", f"Les lignes de {ws.title} ne correspondent plus à la migration.")
    for n, avant, apres in zip(numeros, anciennes, nouvelles):
        for cle, valeur in apres.items():
            if valeur != avant.get(cle):
                _ecrire(ws, n, pos[cle], valeur)


def construire_details(lot, inv, photo, modifies, retraits, restaures, journal, revision, auteur,
                       mouvements=None, ajouts_mouvements=None, remplacer_corbeille=None,
                       remplacer_mouvements=None, ajouts_a_verifier=None, remplacer_a_verifier=None,
                       remplacer_tubes=False, supprimer_tubes=(), migration=False):
    wb = lot.classeur("details")
    L = inv.langue

    try:
        ws_objets = feuille(wb, "objets_poses")
    except Erreur:
        ws_objets = wb.create_sheet(schema.onglet("objets_poses", L))
        ecrire_tableau(ws_objets, schema.COLS_OBJETS_POSES, [], L)
    pos_objets = entetes(ws_objets, schema.COLS_OBJETS_POSES)
    objets = {o.id: o for o in inv.objets_poses}
    presents = set()
    for n in reversed(_lignes_remplies(ws_objets, pos_objets)):
        ident = texte(ws_objets.cell(n, pos_objets["id"]).value)
        if not ident:
            ident = next((o.id for o in objets.values() if getattr(o, "_ligne_excel", None) == n), "")
        if ident not in objets:
            ws_objets.delete_rows(n)
            continue
        presents.add(ident)
        o = objets[ident]
        valeurs = dict(vars(o), tags=", ".join(o.tags), champs=json.dumps(o.champs, ensure_ascii=False, sort_keys=True))
        for cle, valeur in valeurs.items():
            if cle in pos_objets:
                _ecrire(ws_objets, n, pos_objets[cle], valeur)
    derniere_objet = max(_lignes_remplies(ws_objets, pos_objets), default=1)
    for ident, o in objets.items():
        if ident not in presents:
            derniere_objet = _ajouter(ws_objets, pos_objets, derniere_objet,
                                      dict(vars(o), tags=", ".join(o.tags),
                                           champs=json.dumps(o.champs, ensure_ascii=False, sort_keys=True),
                                           modifie_le=date.today(), modifie_par=auteur))
    _ajuster_filtre(ws_objets, derniere_objet)

    ws = feuille(wb, "tubes")
    if remplacer_tubes and ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    champs = lecture.colonnes_champs(inv, ws)
    cols_champs = [schema.Col(cle, lib, lib) for cle, libs in champs.items() for lib in libs]
    pos = entetes(ws, schema.COLS_TUBES_COMMUNES + [schema.Col("id", "ID", "ID")] + schema.SUIVI + cols_champs)
    ids_a_supprimer = set(supprimer_tubes or ())
    if ids_a_supprimer:
        for n in reversed(_lignes_remplies(ws, pos)):
            if texte(ws.cell(row=n, column=pos["id"]).value) in ids_a_supprimer:
                ws.delete_rows(n)
    # Un champ ajouté dans l'éditeur des types reçoit sa colonne, en bout de tableau.
    utilises = {k for t in inv.tubes if t.id in modifies for k in t.champs}
    for cle in sorted(utilises - set(pos)):
        j = ws.max_column + 1
        libelle = champs.get(cle, [cle])[0]
        ws.cell(row=1, column=j, value=libelle).font = police(bold=True)
        pos[cle] = j
    replies = [j for cle, j in pos.items() if ws.column_dimensions[get_column_letter(j)].outlineLevel == 1
               or cle in utilises | COLONNES_FICHE]
    communes = {c for c in COLONNES_FICHE for t in inv.tubes if t.id in modifies
                and getattr(t, c, None) not in (None, "", False, "aucun")}
    a_ouvrir = [pos[c] for c in utilises | communes if c in pos and pos[c] in replies]
    if a_ouvrir:
        replier_colonnes(ws, a_ouvrir, False)
    tubes = {t.id: t for t in inv.tubes}
    boites = {b.id: b for b in inv.boites}
    chaines_boites = {}

    def valeurs_tube(t, complet):
        v = {}
        if t.boite in boites:
            if t.boite not in chaines_boites:
                b = boites[t.boite]
                chaines_boites[t.boite] = inv.chaine_boite(b) + [(b, b.contenu)]
            v["adresse"] = photo["tubes"][t.id]["adresse"]
            v["tags_herites"] = ", ".join(inv._herites(chaines_boites[t.boite], t.tags, t.heriter_tags))
        if complet:
            v.update(boite=t.boite, position=photo["tubes"][t.id]["position"], ligne=t.ligne,
                     colonne=t.colonne, nom=t.nom, tags=", ".join(t.tags),
                     heriter_tags=_oui(t.heriter_tags, L), notes=t.notes,
                     statut=schema.valeur("statut_tube", t.statut, L), type_echantillon=t.type_echantillon,
                     type_tube=t.type_tube, provenance=t.provenance, groupe=t.groupe,
                     bouchon=t.bouchon, date_congelation=t.date_congelation, quantite=t.quantite,
                     lien=t.lien, lien_b414=t.lien_b414, lien_cle=t.lien_cle,
                     risque="" if t.risque == "aucun" else schema.valeur("risque", t.risque, L),
                     cycles=t.cycles or 0, issu_de=t.issu_de,
                     precieux=schema.valeur("oui_non", "oui", L) if t.precieux else "",
                     variables_modele=json.dumps(t.variables_modele, ensure_ascii=False) if t.variables_modele else "",
                     modifie_le=date.today(), modifie_par=auteur)
            for cle in champs:
                if cle in pos and cle not in v:
                    v[cle] = t.champs.get(cle, "")
        return v

    presents = set()
    for n in _lignes_remplies(ws, pos):
        t = tubes.get(texte(ws.cell(row=n, column=pos["id"]).value))
        if not t:
            continue
        presents.add(t.id)
        for cle, v in valeurs_tube(t, t.id in modifies).items():
            if cle in pos:
                _ecrire(ws, n, pos[cle], v)
    derniere = max(_lignes_remplies(ws, pos), default=1)
    for t in inv.tubes:
        if t.id in modifies and t.id not in presents:
            valeurs = valeurs_tube(t, True)
            valeurs.update(id=t.id, type_echantillon=t.type_echantillon, type_tube=t.type_tube,
                           date_ajout=t.date_ajout)
            derniere = _ajouter(ws, pos, derniere, valeurs)
    _ajuster_filtre(ws, derniere)

    ws = feuille(wb, "corbeille")
    pos = entetes(ws, schema.COLS_CORBEILLE)
    if migration and remplacer_corbeille is not None:
        _migrer_cellules(ws, schema.COLS_CORBEILLE, lot.corbeille, remplacer_corbeille)
        remplacer_corbeille = None
    if remplacer_corbeille is not None:
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        derniere = 1
        for ligne in remplacer_corbeille:
            derniere = _ajouter(ws, pos, derniere, ligne)
        for ligne in retraits:
            derniere = _ajouter(ws, pos, derniere, ligne)
    else:
        for n in reversed(_lignes_remplies(ws, pos)):
            if texte(ws.cell(row=n, column=pos["objet"]).value) in restaures:
                ws.delete_rows(n)
        derniere = max(_lignes_remplies(ws, pos), default=1)
        for ligne in retraits:
            derniere = _ajouter(ws, pos, derniere, ligne)
    _ajuster_filtre(ws, derniere)

    ws = feuille(wb, "emprunts")
    if remplacer_tubes and ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)

    def cle_emprunt(e):
        return ([ ("id", texte(e.get("id"))) ] if e.get("id") else []) + [
            ("objet-date", normaliser(e.get("objet")), _comparable(e.get("sorti_le")))]

    def valeurs_emprunt(e):
        return {k: e.get(k) for k in ("objet", "nom", "emprunteur", "sorti_le", "retour_prevu",
                                       "rendu_le", "remarques", "id", "adresse_origine",
                                       "boite_origine", "position_origine")}

    def cles_emprunt_ligne(l):
        return ([ ("id", texte(l.get("id"))) ] if texte(l.get("id")) else []) + [
            ("objet-date", normaliser(l.get("objet")), _comparable(l.get("sorti_le")))]

    _synchroniser(ws, schema.COLS_EMPRUNTS, inv.emprunts, valeurs_emprunt,
                  cle_emprunt, cles_emprunt_ligne)

    if migration and remplacer_mouvements is not None:
        _migrer_cellules(feuille(wb, "mouvements"), schema.COLS_MOUVEMENTS, lot.mouvements, remplacer_mouvements)
    elif remplacer_mouvements is not None:
        ws = feuille(wb, "mouvements")
        pos = entetes(ws, schema.COLS_MOUVEMENTS)
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        derniere = 1
        for ligne in remplacer_mouvements:
            derniere = _ajouter(ws, pos, derniere, ligne)
        _ajuster_filtre(ws, derniere)
    elif mouvements:
        ws = feuille(wb, "mouvements")
        pos = entetes(ws, schema.COLS_MOUVEMENTS)
        for n, (etat_m, motif) in mouvements.items():
            for cle, v in (("etat", schema.valeur("etat_mouvement", etat_m, L)), ("traite_le", date.today()),
                           ("motif", motif)):
                if cle in pos:
                    _ecrire(ws, n, pos[cle], v)

    if ajouts_mouvements:
        ws = feuille(wb, "mouvements")
        pos = entetes(ws, schema.COLS_MOUVEMENTS)
        derniere = max(_lignes_remplies(ws, pos), default=1)
        for ligne in ajouts_mouvements:
            derniere = _ajouter(ws, pos, derniere, ligne)
        _ajuster_filtre(ws, derniere)

    try:
        ws = feuille(wb, "a_verifier")
    except Erreur:
        titre = schema.ONGLETS["a_verifier"][0 if L == "fr" else 1]
        ws = wb.create_sheet(titre)
    pos = entetes(ws, schema.COLS_A_VERIFIER)
    if remplacer_a_verifier is not None:
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        derniere = 1
        for ligne in remplacer_a_verifier:
            derniere = _ajouter(ws, pos, derniere, ligne)
    else:
        derniere = max(_lignes_remplies(ws, pos), default=1)
    for ligne in ajouts_a_verifier or ():
        derniere = _ajouter(ws, pos, derniere, ligne)
    _ajuster_filtre(ws, derniere)

    ws = feuille(wb, "journal")
    pos = entetes(ws, schema.COLS_JOURNAL)
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    derniere = 1
    for ligne in journal[-JOURNAL_RECENT:]:
        derniere = _ajouter(ws, pos, derniere, ligne)
    _ajuster_filtre(ws, derniere)

    _technique(wb, revision, auteur, inv.nom, inv.id)
    return _enregistrer(wb)


# --- Configuration.xlsx ---------------------------------------------------------

def _oui(v, L):
    return schema.valeur("oui_non", "oui" if v else "non", L)


def _feuille_ou_rien(wb, cle):
    try:
        return feuille(wb, cle)
    except Exception:
        return None


def construire_configuration(lot, inv, revision, auteur, retires=(), remplacer_parametres=None):
    wb = lot.classeur("configuration")
    L = inv.langue
    i = 0 if L == "fr" else 1

    ws = feuille(wb, "inventaire")
    pos = entetes(ws, schema.COLS_INVENTAIRE)
    if remplacer_parametres is not None:
        remplacer_parametres = list(remplacer_parametres)
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        derniere = 1
        for ligne in remplacer_parametres:
            derniere = _ajouter(ws, pos, derniere, ligne)
        presentes = {texte(l.get("cle")) for l in remplacer_parametres}
    else:
        presentes = {texte(ws.cell(row=n, column=pos["cle"]).value)
                     for n in _lignes_remplies(ws, pos)}
        derniere = max(_lignes_remplies(ws, pos), default=1)
    # Les paramètres ajoutés dans une version récente sont migrés sans modifier
    # les valeurs des lignes déjà présentes dans le classeur.
    for ligne in textes.parametres(inv, L):
        cle = ligne.get("cle")
        if cle in {"notation", "ordre_remplissage", "sauter_i", "nom"}:
            if cle in presentes:
                for n in _lignes_remplies(ws, pos):
                    if texte(ws.cell(row=n, column=pos["cle"]).value) == cle:
                        _ecrire(ws, n, pos["valeur"], ligne["valeur"])
                        break
            else:
                derniere = _ajouter(ws, pos, derniere, ligne)
        elif cle in {"sauvegardes_journalieres_jours", "sauvegardes_hebdomadaires_semaines"} \
                and cle not in presentes:
            derniere = _ajouter(ws, pos, derniere, ligne)
        elif cle in {"vues_colonnes_boites", "convention_niveaux", "catalogue_objets", "bibliotheque_variables", "variables_fusionnees", "modeles_tubes"}:
            if len(ligne["valeur"].encode("utf-16-le")) > 2 * 32767:
                raise Erreur("USAGE", "Les vues partagées dépassent la taille d’une cellule Excel. "
                             "Réduisez le nombre de colonnes ou de vues.")
            if cle in presentes:
                for n in _lignes_remplies(ws, pos):
                    if texte(ws.cell(row=n, column=pos["cle"]).value) == cle:
                        _ecrire(ws, n, pos["valeur"], ligne["valeur"])
                        break
            else:
                derniere = _ajouter(ws, pos, derniere, ligne)
    _ajuster_filtre(ws, derniere)

    # Appareils (un appareil archivé garde sa ligne, marquée « Archivé »).
    def val_appareil(a):
        etages = [e for e in inv.etages if e.appareil == a.id]
        return dict(nom=a.nom, type=schema.valeur("type_appareil", a.type, L), temperature=a.temperature,
                    piece=a.piece, couleur=a.couleur, etages=len(etages) or "",
                    racks_par_etage=max((e.capacite for e in etages if e.disposition == "racks"), default=""),
                    colonnes_tiroirs=a.colonnes_tiroirs if a.type == "tiroirs" and a.colonnes_tiroirs > 1 else "",
                    facade_tiroirs=a.facade_tiroirs if a.type == "tiroirs" else "",
                    libelles_niveaux=" › ".join(a.libelles_niveaux),
                    hierarchie_libre=_oui(a.hierarchie_libre, L),
                    gabarit_rack=inv.g_rack(a.gabarit_rack)["nom"] if a.type in ("vertical", "azote", "personnalise") else "",
                    gabarit_boite=inv.g_boite(a.gabarit_boite)["noms"][i],
                    notation_positions=(schema.valeur("notation_positions", a.notation_positions, L)
                                        if a.notation_positions else ""),
                    ordre_remplissage=(schema.valeur("ordre_remplissage", a.ordre_remplissage, L)
                                       if a.ordre_remplissage else ""),
                    sauter_i=("" if a.sauter_i is None else _oui(a.sauter_i, L)),
                    heriter_tags=_oui(a.heriter_tags, L),
                    largeur=a.dimensions[0] or "", hauteur=a.dimensions[1] or "", profondeur=a.dimensions[2] or "",
                    tags=", ".join(a.tags), remarques=a.remarques, marque=a.marque, modele=a.modele,
                    numero_serie=a.numero_serie, numero_inventaire=a.numero_inventaire, date_achat=a.date_achat,
                    contrat_maintenance=a.contrat_maintenance, dernier_degivrage=a.dernier_degivrage,
                    prochaine_maintenance=a.prochaine_maintenance, contact_alarme=a.contact_alarme,
                    emplacement_cle=a.emplacement_cle, consigne_panne=a.consigne_panne, allure=a.allure,
                    archive=_oui(False, L), id=a.id)

    ws = feuille(wb, "appareils")
    # Colonne apparue avec les frigos à tiroirs en grille : ajoutée en fin d'onglet au premier besoin,
    # pour ne pas décaler les colonnes d'un classeur déjà rempli.
    for cle, besoin in (("colonnes_tiroirs", lambda a: a.colonnes_tiroirs > 1),
                        ("facade_tiroirs", lambda a: bool(a.facade_tiroirs)),
                        ("allure", lambda a: bool(a.allure))):
        if any((a.type == "tiroirs" or cle == "allure") and besoin(a) for a in inv.appareils) and \
                cle not in entetes(ws, schema.COLS_APPAREILS):
            col = next(c for c in schema.COLS_APPAREILS if c.cle == cle)
            derniere_col = max((c.column for c in ws[1] if c.value not in (None, "")), default=0)
            ws.cell(row=1, column=derniere_col + 1, value=col.en if L == "en" else col.fr)
    pos = _synchroniser(ws, schema.COLS_APPAREILS, inv.appareils, val_appareil,
                        lambda a: [("id", a.id), ("nom", normaliser(getattr(a, "nom_lu", a.nom)))],
                        lambda l: _cle_id(l) + [("nom", normaliser(l.get("nom")))], retires)
    if "archive" in pos and "id" in pos:
        for n in _lignes_remplies(ws, pos):
            if texte(ws.cell(row=n, column=pos["id"]).value) in inv.archives:
                _ecrire(ws, n, pos["archive"], _oui(True, L))

    # Structure : étages et tiroirs.
    def val_structure(o):
        if isinstance(o, Etage):
            return dict(niveau=schema.valeur("niveau_structure", "etage", L),
                        appareil=metier.nom_appareil(inv, o.appareil), parent=o.appareil, numero=o.numero,
                        nom=o.nom, capacite=o.capacite, disposition=schema.valeur("disposition", o.disposition, L),
                        tags=", ".join(o.tags), heriter_tags=_oui(o.heriter_tags, L),
                        remarques=o.remarques, id=o.id, colonnes_plateau=o.colonnes_plateau or "",
                        rangees_plateau=o.rangees_plateau or "", hauteur_utile=o.hauteur_utile or "",
                        taille_carreau_cm=o.taille_carreau_cm or "")
        if isinstance(o, Contenant):
            return dict(niveau=schema.valeur("niveau_structure", "contenant", L),
                        appareil=metier.nom_appareil(inv, o.appareil), parent=o.parent, numero=o.numero,
                        capacite=o.capacite, disposition="", tags=", ".join(o.tags),
                        heriter_tags=_oui(o.heriter_tags, L), remarques=o.remarques, id=o.id)
        return dict(niveau=schema.valeur("niveau_structure", "tiroir", L),
                    appareil=metier.nom_appareil(inv, o.appareil), parent=o.parent, numero=o.numero,
                    capacite=o.places, disposition="", tags=", ".join(o.tags),
                    heriter_tags=_oui(o.heriter_tags, L), remarques=o.remarques, id=o.id)

    def cles_structure(o):
        parent = o.appareil if isinstance(o, Etage) else o.parent
        niveau = ("etage" if isinstance(o, Etage) else
                  "contenant" if isinstance(o, Contenant) else "tiroir")
        return [("id", o.id)] if o.id else [("pos", niveau, parent, o.numero)]

    def lignes_structure(l):
        return _cle_id(l) + [("pos", lecture.cle_valeur("niveau_structure", l.get("niveau"), ""), texte(l.get("parent")),
                              entier(l.get("numero")))]

    objets = sorted(inv.etages, key=lambda e: (e.appareil, e.numero)) + \
        sorted(inv.tiroirs, key=lambda t: (t.appareil, t.parent, t.numero)) + \
        sorted(inv.contenants, key=lambda c: (c.appareil, c.parent, c.numero))
    ws_structure = feuille(wb, "structure")
    _completer_colonnes(ws_structure, schema.COLS_STRUCTURE,
                        ["nom", "colonnes_plateau", "rangees_plateau", "hauteur_utile", "taille_carreau_cm"], L)
    _synchroniser(ws_structure, schema.COLS_STRUCTURE, objets, val_structure, cles_structure,
                  lignes_structure, retires)

    # Gabarits de racks.
    def val_gabarit(g):
        return dict(nom=g["nom"], tiroirs=g["tiroirs"], places=g["places"], largeur=g.get("largeur") or "",
                    hauteur=g.get("hauteur") or "", profondeur=g.get("profondeur") or "",
                    hauteur_boite_max=g.get("hauteur_boite_max") or "", remarques=g.get("remarques", ""), id=g["id"],
                    genre=schema.valeur("genre_rack", g.get("genre") or "tiroirs", L))

    ws = _feuille_ou_rien(wb, "gabarits_racks")
    if ws is not None:
        _completer_colonnes(ws, schema.COLS_GABARITS_RACKS, ["genre"], L)
        _synchroniser(ws, schema.COLS_GABARITS_RACKS, list(inv.gabarits_racks.values()), val_gabarit,
                      lambda g: [("id", g["id"]), ("nom", normaliser(g["nom"]))],
                      lambda l: _cle_id(l) + [("nom", normaliser(l.get("nom")))], retires)

    # Gabarits de boîtes et types de tubes du catalogue, y compris les ajouts aux anciens classeurs.
    def val_gabarit_boite(g):
        return dict(nom=g["noms"][i], nom_fr=g["noms"][0], nom_en=g["noms"][1],
                    genre=schema.valeur("genre_boite", g["genre"], L),
                    lignes=g.get("lignes") or "", colonnes=g.get("colonnes") or "",
                    capacite=g.get("capacite") or "",
                    types_tubes=", ".join(metier.nom_type_tube(inv, code) for code in g.get("types", [])),
                    hauteur=g.get("hauteur") or "", id=g["id"])

    ws = _feuille_ou_rien(wb, "gabarits_boites")
    if ws is not None:
        _synchroniser(ws, schema.COLS_GABARITS_BOITES, list(inv.gabarits_boites.values()), val_gabarit_boite,
                      lambda g: [("id", g["id"]), ("nom", normaliser(g["noms"][i]))],
                      lambda l: _cle_id(l) + [("nom", normaliser(l.get("nom")))], retires)

    types_tubes = [dict(id=ident, nom=noms[i], volume=volume if volume is not None else "",
                        hauteur=hauteur if hauteur is not None else "")
                   for ident, noms, volume, hauteur in catalogue.TYPES_TUBES]
    ws = _feuille_ou_rien(wb, "types_tubes")
    if ws is not None:
        _synchroniser(ws, schema.COLS_TYPES_TUBES, types_tubes,
                      lambda t: dict(nom=t["nom"], volume=t["volume"], hauteur=t["hauteur"], id=t["id"]),
                      lambda t: [("id", t["id"])],
                      lambda l: _cle_id(l) + [("nom", normaliser(l.get("nom")))])

    # Tags.
    def val_tag(t):
        return dict(nom=t.nom, categorie=t.categorie, couleur=t.couleur, synonymes=t.synonymes,
                    description=t.description, etat=schema.valeur("etat_tag", t.etat, L), id=t.id)

    def colorer(ws, n, pos, t):
        if "couleur" in pos:
            ws.cell(row=n, column=pos["couleur"]).fill = remplir(t.couleur)

    _synchroniser(feuille(wb, "tags"), schema.COLS_TAGS, inv.tags, val_tag,
                  lambda t: ([("id", t.id)] if t.id else []) + [("nom", normaliser(getattr(t, "nom_lu", t.nom)))],
                  lambda l: _cle_id(l) + [("nom", normaliser(l.get("nom")))], retires, colorer)

    # Catégories de tags.
    ws = _feuille_ou_rien(wb, "categories_tags")
    if ws is not None and inv.categories:
        _synchroniser(ws, schema.COLS_CATEGORIES_TAGS, inv.categories,
                      lambda c: dict(nom=c["nom"], icone=c["icone"], un_seul=_oui(c["un_seul"], L),
                                     obligatoire=_oui(c["obligatoire"], L), description=c["description"]),
                      lambda c: [("nom", normaliser(c.get("nom_lu") or c["nom"]))],
                      lambda l: [("nom", normaliser(l.get("nom")))])

    # Types d'échantillons : une ligne par champ, une ligne seule pour un type sans champ.
    ws = _feuille_ou_rien(wb, "types_echantillons")
    if ws is not None and inv.types:
        if "seuil_cycles" not in entetes(ws, schema.COLS_TYPES_ECHANTILLONS):
            j = ws.max_column + 1
            entete = ws.cell(row=1, column=j, value=schema.COLS_TYPES_ECHANTILLONS[-1].libelle(L))
            if j > 1:
                entete._style = copy(ws.cell(row=1, column=j - 1)._style)
            ws.column_dimensions[get_column_letter(j)].width = schema.COLS_TYPES_ECHANTILLONS[-1].largeur
            if ws.auto_filter.ref:
                debut = ws.auto_filter.ref.split(":")[0]
                ws.auto_filter.ref = f"{debut}:{get_column_letter(j)}{max(2, ws.max_row)}"
        objets = [(ty, c) for ty in inv.types for c in (ty["champs"] or [None])]

        def val_type(o):
            ty, c = o
            if c is None:
                return dict(type=ty["nom"], seuil_cycles="" if ty.get("seuil_cycles") is None else ty["seuil_cycles"])
            return dict(type=ty["nom"], ordre=c.get("ordre") or ty["champs"].index(c) + 1, libelle=c["libelle"],
                        genre=schema.valeur("genre_champ", c["genre"], L), unite=c["unite"], choix=c["choix"],
                        obligatoire=_oui(c["obligatoire"], L), defaut=c["defaut"], aide=c["aide"],
                        visible=_oui(c["visible"], L), cle=c["cle"],
                        seuil_cycles="" if ty.get("seuil_cycles") is None else ty["seuil_cycles"])

        def cles_type(o):
            ty, c = o
            t = normaliser(ty.get("nom_lu", ty["nom"]))
            if c is None:
                return [("vide", t)]
            res = [("cle", t, c["cle_lue"])] if c.get("cle_lue") else []
            return res + ([("lib", t, normaliser(c["libelle_lu"]))] if c.get("libelle_lu") else [])

        def lignes_type(l):
            t = normaliser(l.get("type"))
            if not texte(l.get("libelle")):
                return [("vide", t)]
            return ([("cle", t, texte(l.get("cle")))] if texte(l.get("cle")) else []) + \
                [("lib", t, normaliser(l.get("libelle")))]

        _synchroniser(ws, schema.COLS_TYPES_ECHANTILLONS, objets, val_type, cles_type, lignes_type)

    # Glossaire : les lignes fournies peuvent être désactivées, les lignes du labo supprimées.
    ws = _feuille_ou_rien(wb, "glossaire")
    if ws is not None:
        _synchroniser(
            ws, schema.COLS_GLOSSAIRE, inv.glossaire,
            lambda g: dict(groupe=g["groupe"], termes=g["termes"], actif=_oui(g["actif"], L),
                           fourni=_oui(g["fourni"], L), id=g["id"]),
            lambda g: [("id", g["id"]), ("groupe", normaliser(g["groupe"]))],
            lambda l: _cle_id(l) + [("groupe", normaliser(l.get("groupe")))], retires)

    _technique(wb, revision, auteur, inv.nom, inv.id)
    return _enregistrer(wb)
