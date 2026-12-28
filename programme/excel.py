"""Mise à jour des classeurs.

Le classeur d'un appareil est refait à neuf dès qu'il change : une fausse manœuvre n'y survit jamais. Détails et
Configuration sont modifiés tels qu'ils sont : colonnes ajoutées et mises en forme y restent.
"""

import json
import uuid
from copy import copy
from datetime import date, datetime
from pathlib import Path

from openpyxl.utils import get_column_letter

from modeles.generateur import catalogue, schema, textes
from modeles.generateur.ecriture import (FORMAT_DATE, ecrire_tableau, feuille_fichiers, ouvrir_mouvements, police,
                                         poser_photos, proteger_classeur, proteger_feuille, remplir, remplir_lisez_moi,
                                         replier_colonnes)
from modeles.generateur.modele import CHAMP_MICROTUBES, Contenant, Etage
from modeles.generateur.texte_securise import ecrire_cellule

from . import classeur_rapide, fichiers, lecture, metier
from .erreurs import Erreur
from .horloge import aujourdhui
from .lecture import cle_champ, entetes, entier, feuille, normaliser, texte

JOURNAL_RECENT = 500
ONGLETS_ANCIENS = ("Sommaire", "Overview", "Trouver", "Find", "Légende", "Legend", "media_boites", "media_appareils")
# Champs communs d'un tube dont la colonne est repliée tant que personne ne s'en sert.
COLONNES_FICHE = {"type_tube", "provenance", "bouchon", "groupe", "lien", "lien_b414", "lien_cle", "precieux",
                  "risque", "cycles", "issu_de", "variables_modele", "code", "garder_jusqu_au"}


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
    colonnes = list(pos.values())
    return [n for n in sorted({n for n, _ in ws._cells if n > 1})
            if any(texte(ws._cells[n, j].value) for j in colonnes if (n, j) in ws._cells)]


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


def _ordonner(ws, colonne, voulu):
    """Remet les lignes dans l'ordre voulu (les autres à la fin) ; ne touche à rien si elles y sont déjà."""
    rang = {n: i for i, n in enumerate(voulu)}
    lignes = [[c.value for c in ligne] for ligne in ws.iter_rows(min_row=2)]
    rangs = [rang.get(normaliser(l[colonne - 1]), len(rang)) for l in lignes]
    if rangs == sorted(rangs):
        return
    for n, (_r, ligne) in enumerate(sorted(zip(rangs, lignes), key=lambda x: x[0]), start=2):
        for j, v in enumerate(ligne, start=1):
            _ecrire(ws, n, j, v)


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
                   enregistre_par=auteur, version_schema=schema.VERSION_SCHEMA)
    if nom:
        nouveau["inventaire_nom"] = nom
    for n in range(2, ws.max_row + 1):
        cle = texte(ws.cell(row=n, column=1).value)
        if cle in nouveau:
            ecrire_cellule(ws.cell(row=n, column=2), nouveau[cle])


# --- Un classeur par appareil ---------------------------------------------------------------

def _verifier_photos(inv):
    for b in inv.boites:
        if b.photo:
            b.photo = metier.valider_photo(b.photo)
    for a in inv.appareils:
        if not a.photo:
            a.photo_sha256 = ""
            continue
        a.photo = metier.valider_photo(a.photo)
        empreinte = metier.empreinte_photo(a.photo)
        if a.photo_sha256 and a.photo_sha256 != empreinte:
            raise Erreur("FICHIERS_INVALIDES", f"La photo de l'appareil {a.nom} ne correspond plus à son empreinte.")
        a.photo_sha256 = empreinte


def construire_appareils(lot, base, inv, modifiees, revision, auteur):
    """Refait à neuf les classeurs des appareils touchés, et eux seuls.

    Un classeur est touché si ce qu'il montre a changé, si quelqu'un l'a modifié dans Excel, s'il est perdu ou
    abîmé, ou s'il doit changer de nom ou de pièce. Renvoie (nouveaux {rôle: (chemin relatif, octets)}, registre,
    cases, grilles) ; ces deux dernières décrivent tous les appareils, pour la page d'entrée.
    """
    _verifier_photos(inv)
    racine = lot.racine or lot.dossier
    suivi, jour = dict(base.suivi), aujourdhui()
    for o in [*inv.boites, *inv.racks]:
        if o.id in modifiees or o.id not in suivi:
            suivi[o.id] = (jour, auteur)
    contenus = fichiers.contenus(inv)
    cases_lues, grilles_lues = {}, {}
    for lues, lignes in ((cases_lues, lot.cases), (grilles_lues, lot.grilles)):
        for ligne in lignes:
            lues.setdefault(ligne["role"], []).append(ligne)
    nouveaux, registre, cases, grilles = {}, {}, [], []
    for role, chemin in fichiers.chemins_prevus(inv, lot.registre, racine).items():
        ident, ancien = fichiers.ident(role), lot.registre.get(role)
        if (ancien and ancien["contenu"] == contenus[ident] and lot.empreintes.get(role) == ancien["empreinte"]
                and role not in lot.ecarts and fichiers.plat(chemin) == fichiers.plat(ancien["chemin"])
                and fichiers.plat(lot.chemins[role].relative_to(racine).as_posix()) == fichiers.plat(chemin)):
            registre[role] = ancien
            cases += cases_lues.get(role, ())
            grilles += grilles_lues.get(role, ())
            continue
        octets, cases_app, grilles_app = fichiers.construire(inv, ident, chemin, revision, suivi)
        nouveaux[role] = (chemin, octets)
        registre[role] = fichiers.fiche(chemin, revision, octets, contenus[ident])
        cases += cases_app
        grilles += grilles_app
    return nouveaux, registre, cases, grilles


def _photos_en_reserve(lot, inv, partis=()):
    """Photos de boîtes et d'appareils partis à la corbeille ou archivés : elles attendent dans Détails.xlsx."""
    boites, appareils = {b.id for b in inv.boites}, {a.id for a in inv.appareils}
    corbeille = {texte(l.get("objet")) for l in [*lot.corbeille, *partis]}
    connues = corbeille | {texte(l.get("id")) for _n, l in lot.lignes_boites}
    return ({i: p for i, p in lot.photos_boites.items() if i in connues and i not in boites},
            {i: p for i, p in lot.photos_appareils.items()
             if i not in appareils and i in corbeille | set(inv.archives)})


def _finir(wb, classeur, langue, ancien):
    """Aide à jour, cellules et onglets protégés. Seules les demandes de mouvement s'écrivent à la main."""
    if ancien:
        noms = [n for n in schema.ONGLETS["lisez_moi"] if n in wb.sheetnames]
        for ws in [wb[n] for n in noms]:
            wb.remove(ws)
            neuve = wb.create_sheet(schema.onglet("lisez_moi", langue), 0)
            remplir_lisez_moi(neuve, textes.t("titre_" + dict(details="details", configuration="config")[classeur], langue),
                              textes.lisez_moi(classeur, langue))
        wb.active = 0
    for ws in wb.worksheets:
        proteger_feuille(ws, autoFilter=False)
    if classeur == "details":
        ouvrir_mouvements(feuille(wb, "mouvements"))
    proteger_classeur(wb)


def ajouts_anciens(lot):
    """Colonnes et onglets que l'équipe avait ajoutés dans l'ancien Cryothèque.xlsx : lignes pour « À vérifier »."""
    wb, chemin, res = classeur_rapide.valeurs(lot.octets["plans"]), lot.chemins["plans"], []
    onglets = {n for noms in schema.ONGLETS.values() for n in noms} | set(ONGLETS_ANCIENS)
    onglets |= {texte(x.get("onglet")) for x in [*lot.cases, *lot.grilles]}
    plans = {f"{p} {a.nom}"[:31] for a in lot.inv.appareils for p in schema.ONGLETS["plan"]}
    commun = dict(gravite="info", fichier=chemin.name, detecte_le=aujourdhui(), resolu="non")
    for ws in wb.worksheets:
        lignes = list(ws.iter_rows(values_only=True))
        if ws.title in schema.ONGLETS["boites"] and lignes:
            connues = set(entetes(ws, schema.COLS_BOITES).values())
            ident = entetes(ws, schema.COLS_BOITES).get("id")
            for n, ligne in enumerate(lignes[1:], start=2):
                for j, v in enumerate(ligne, start=1):
                    if j not in connues and texte(v) and j <= len(lignes[0]) and texte(lignes[0][j - 1]):
                        res.append(dict(commun, onglet=ws.title, cellule=f"{get_column_letter(j)}{n}",
                                        objet=texte(ligne[ident - 1]) if ident else "",
                                        probleme="Colonne ajoutée à l'onglet Boîtes", valeur=f"{texte(lignes[0][j - 1])} : {texte(v)}",
                                        proposition="Reporter la valeur dans les remarques de la boîte"))
        elif ws.title not in onglets | plans and any(texte(v) for ligne in lignes for v in ligne):
            res.append(dict(commun, onglet=ws.title, cellule="A1", objet="", probleme="Onglet ajouté par l'équipe",
                            valeur=ws.title, proposition="Le recopier dans un classeur à part : l'original est dans "
                                                         "historique/sauvegardes"))
    return res


def convertir_ancien(dossier, auteur="Cryothèque"):
    """Passe un inventaire d'avant à un dossier par pièce et un classeur par appareil, une seule fois.

    L'enregistrement ordinaire fait tout : il vérifie qu'aucun classeur n'est ouvert, garde les anciens dans
    historique/sauvegardes, puis publie les nouveaux d'un seul tenant. Renvoie vrai si la conversion a eu lieu."""
    from . import application
    if fichiers.lire_registre(lecture._chercher(Path(dossier), "details")) is not None:
        return False
    resultat = application.executer(dossier, lambda ctx: None, appliquer=True, auteur=auteur, origine="logiciel",
                                    operation_id=f"OP-PIECES-{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}")
    return bool(resultat.get("applique"))


def redessiner(dossier, auteur="Cryothèque"):
    """Donne aux classeurs d'une version précédente leur allure d'aujourd'hui. Renvoie vrai si c'est fait.

    Des saisies faites dans Excel attendent encore d'être acceptées : on n'y touche pas, l'enregistrement qui les
    acceptera redessinera tout."""
    from . import application
    from .rapprochement import rapprocher
    if not fichiers.a_redessiner(fichiers.lire_registre(lecture._chercher(Path(dossier), "details"))):
        return False
    r = rapprocher(lecture.lire(dossier))
    if r.changements or r.conflits:
        return False
    return bool(application.executer(dossier, lambda ctx: None, appliquer=True, auteur=auteur, origine="logiciel",
                                     operation_id=f"OP-DESSIN-{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}").get("applique"))


def mettre_a_niveau_numerotation(dossier):
    """Convertit une seule fois les coordonnées historiques en numérotation bas-vers-haut.

    Le marqueur est écrit avec les classeurs par la publication transactionnelle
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


def _tubes_a_relire(brutes, inv, modifies, suivi):
    """Lignes de l'onglet des tubes à rouvrir (en-tête, tubes modifiés ou dont l'adresse a changé) et tubes des autres
    lignes ; None quand il faut relire tout l'onglet."""
    entete = brutes.entetes()
    pos = entetes(entete, schema.COLS_TUBES_COMMUNES + [schema.Col("id", "ID", "ID")] + schema.SUIVI)
    if not {"id", "adresse", "tags_herites"} <= pos.keys():
        return None
    ident, adresse, herites = (get_column_letter(pos[c]) for c in ("id", "adresse", "tags_herites"))
    tubes, connues = {t.id: t for t in inv.tubes}, {get_column_letter(j) for j in range(1, entete.max_column + 1)}
    a_relire, presents, lire = {1}, set(), brutes.lire
    for n, xml in brutes.rangees.items():
        derniere = xml.rfind('<c r="')
        if n == 1:
            continue
        if derniere < 0 or ("<v>" not in xml and "<t" not in xml):
            a_relire.add(n)
            continue
        if xml[derniere + 6:xml.index('"', derniere + 6)].rstrip("0123456789") not in connues:
            return None
        i = lire(xml, f"{ident}{n}")
        t = tubes.get(texte(i))
        if i is None or t and (t.id in modifies or [lire(xml, f"{adresse}{n}"), lire(xml, f"{herites}{n}")] != suivi(t)):
            a_relire.add(n)
        elif t:
            presents.add(t.id)
    return a_relire, presents


def _ecrire_entretiens(wb, inv, L, retires, tout=False):
    """Le carnet d'entretien : son onglet apparaît à la première ligne d'un inventaire plus ancien que lui."""
    try:
        ws = feuille(wb, "entretiens")
    except Erreur:
        if not inv.entretiens:
            return
        ws = wb.create_sheet(schema.onglet("entretiens", L))
        ecrire_tableau(ws, schema.COLS_ENTRETIENS, [], L)
    if tout and ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    noms = {a.id: a.nom for a in inv.appareils}
    _synchroniser(ws, schema.COLS_ENTRETIENS, inv.entretiens,
                  lambda e: dict(e, nom=noms.get(e["appareil"]) or e["nom"], genre=schema.valeur("entretien", e["genre"], L)),
                  lambda e: [("id", e["id"])], lambda l: [("id", texte(l.get("id")))], retires)


def construire_details(lot, inv, photo, modifies, retraits, restaures, journal, revision, auteur,
                       mouvements=None, ajouts_mouvements=None, remplacer_corbeille=None,
                       remplacer_mouvements=None, ajouts_a_verifier=None, remplacer_a_verifier=None,
                       remplacer_tubes=False, supprimer_tubes=(), emprunts_retires=(), entretiens_retires=(), migration=False, registre=None):
    L = inv.langue
    boites, chaines_boites = {b.id: b for b in inv.boites}, {}

    def suivi_tube(t):
        """Ce que le logiciel tient à jour sur la ligne d'un tube : son adresse et les tags de ses contenants."""
        if t.boite not in boites:
            return ["", ""]
        if t.boite not in chaines_boites:
            b = boites[t.boite]
            chaines_boites[t.boite] = inv.chaine_boite(b) + [(b, b.contenu)]
        return [photo["tubes"][t.id]["adresse"], ", ".join(inv._herites(chaines_boites[t.boite], t.tags, t.heriter_tags))]

    # Un inventaire compte des milliers de tubes et un geste n'en change que quelques-uns.
    brutes = tri = None
    if not (remplacer_tubes or supprimer_tubes or lot.ancien):
        brutes = classeur_rapide.rangees_brutes(lot.octets["details"], schema.ONGLETS["tubes"])
        tri = brutes and _tubes_a_relire(brutes, inv, modifies, suivi_tube)
    wb = lot.classeur("details", remplacees={brutes.titre: brutes.xml(tri[0])} if tri else None)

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
                                           modifie_le=aujourdhui(), modifie_par=auteur))
    _ajuster_filtre(ws_objets, derniere_objet)

    ws = feuille(wb, "tubes")
    if tri:
        ws._rangees_pretes = {n: xml for n, xml in brutes.rangees.items() if n not in tri[0]}
    if remplacer_tubes and ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    # Un inventaire créé avant les codes-barres reçoit leur colonne au premier code.
    _completer_colonnes(ws, schema.COLS_TUBES_COMMUNES, {c for c in ("code", "garder_jusqu_au") if any(getattr(t, c) for t in inv.tubes)}, L)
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
        c = ws.cell(row=1, column=j)
        ecrire_cellule(c, libelle)      # une variable nommée « =1+1 » n'est pas une formule
        c.font = police(bold=True)
        pos[cle] = j
    if CHAMP_MICROTUBES in pos:      # lu par le logiciel seulement
        replier_colonnes(ws, [pos[CHAMP_MICROTUBES]])
    replies = [j for cle, j in pos.items() if ws.column_dimensions[get_column_letter(j)].outlineLevel == 1
               or cle in utilises | COLONNES_FICHE]
    communes = {c for c in COLONNES_FICHE for t in inv.tubes if t.id in modifies
                and getattr(t, c, None) not in (None, "", False, "aucun")}
    a_ouvrir = [pos[c] for c in (utilises | communes) - {CHAMP_MICROTUBES} if c in pos and pos[c] in replies]
    if a_ouvrir:
        replier_colonnes(ws, a_ouvrir, False)
    tubes = {t.id: t for t in inv.tubes}

    def valeurs_tube(t, complet):
        v = dict(zip(("adresse", "tags_herites"), suivi_tube(t))) if t.boite in boites else {}
        if complet:
            v.update(boite=t.boite, position=photo["tubes"][t.id]["position"], ligne=t.ligne,
                     colonne=t.colonne, nom=t.nom, tags=", ".join(t.tags),
                     heriter_tags=_oui(t.heriter_tags, L), notes=t.notes,
                     statut=schema.valeur("statut_tube", t.statut, L), type_echantillon=t.type_echantillon,
                     type_tube=t.type_tube, provenance=t.provenance, groupe=t.groupe,
                     bouchon=t.bouchon, date_congelation=t.date_congelation, quantite=t.quantite,
                     lien=t.lien, lien_b414=t.lien_b414, lien_cle=t.lien_cle,
                     risque="" if t.risque == "aucun" else schema.valeur("risque", t.risque, L),
                     cycles=t.cycles or 0, issu_de=t.issu_de, code=t.code, garder_jusqu_au=t.garder_jusqu_au,
                     precieux=schema.valeur("oui_non", "oui", L) if t.precieux else "",
                     variables_modele=json.dumps(t.variables_modele, ensure_ascii=False) if t.variables_modele else "",
                     modifie_le=aujourdhui(), modifie_par=auteur)
            for cle in champs:
                if cle in pos and cle not in v:
                    v[cle] = t.champs.get(cle, "")
        return v

    presents = set(tri[1]) if tri else set()
    for n in _lignes_remplies(ws, pos):
        t = tubes.get(texte(ws.cell(row=n, column=pos["id"]).value))
        if not t:
            continue
        presents.add(t.id)
        for cle, v in valeurs_tube(t, t.id in modifies).items():
            if cle in pos:
                _ecrire(ws, n, pos[cle], v)
    derniere = max([1, *_lignes_remplies(ws, pos), *getattr(ws, "_rangees_pretes", ())])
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
                  cle_emprunt, cles_emprunt_ligne, emprunts_retires)
    _ecrire_entretiens(wb, inv, L, entretiens_retires, tout=remplacer_tubes)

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
            for cle, v in (("etat", schema.valeur("etat_mouvement", etat_m, L)), ("traite_le", aujourdhui()),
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

    for nom, photos in zip(("media_boites", "media_appareils"), _photos_en_reserve(lot, inv, remplacer_corbeille or ())):
        if nom in wb.sheetnames:
            wb.remove(wb[nom])
        poser_photos(wb, nom, photos)
        if photos:
            wb[nom].sheet_state = "veryHidden"
    feuille_fichiers(wb, registre or {}, L)
    _technique(wb, revision, auteur, inv.nom, inv.id)
    _finir(wb, "details", L, lot.ancien)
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
        elif cle in {"vues_colonnes_boites", "convention_niveaux", "catalogue_objets", "bibliotheque_variables", "variables_fusionnees", "modeles_tubes",
                     "liens_fournisseurs"}:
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
                    rythmes_entretien=a.rythmes_entretien, decor_porte=a.decor_porte, ordre=a.ordre or "", archive=_oui(False, L), id=a.id)

    ws = feuille(wb, "appareils")
    # Colonne apparue avec les frigos à tiroirs en grille : ajoutée en fin d'onglet au premier besoin,
    # pour ne pas décaler les colonnes d'un classeur déjà rempli.
    for cle, besoin in (("colonnes_tiroirs", lambda a: a.colonnes_tiroirs > 1),
                        ("facade_tiroirs", lambda a: bool(a.facade_tiroirs)),
                        ("allure", lambda a: bool(a.allure)), ("ordre", lambda a: bool(a.ordre)),
                        ("rythmes_entretien", lambda a: bool(a.rythmes_entretien)),
                        ("decor_porte", lambda a: bool(a.decor_porte))):
        if any((a.type == "tiroirs" or cle in ("allure", "ordre", "rythmes_entretien", "decor_porte")) and besoin(a) for a in inv.appareils) and \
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
                    appareil=metier.nom_appareil(inv, o.appareil), parent=o.parent, numero=o.numero, nom=o.nom,
                    capacite=o.places, disposition=schema.valeur("disposition", o.disposition, L) if o.etagere else "",
                    tags=", ".join(o.tags), heriter_tags=_oui(o.heriter_tags, L), remarques=o.remarques, id=o.id,
                    hauteur_utile=o.hauteur_utile or "")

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
        parties = {r[10:] for r in retires if r.startswith("categorie:")}
        if parties:
            j = entetes(ws, schema.COLS_CATEGORIES_TAGS)["nom"]
            for n in range(ws.max_row, 1, -1):
                if normaliser(ws.cell(row=n, column=j).value) in parties:
                    ws.delete_rows(n)
        _synchroniser(ws, schema.COLS_CATEGORIES_TAGS, inv.categories,
                      lambda c: dict(nom=c["nom"], icone=c["icone"], un_seul=_oui(c["un_seul"], L),
                                     obligatoire=_oui(c["obligatoire"], L), description=c["description"]),
                      lambda c: [("nom", normaliser(c.get("nom_lu") or c["nom"]))],
                      lambda l: [("nom", normaliser(l.get("nom")))])

    # Types d'échantillons : une ligne par champ, une ligne seule pour un type sans champ.
    ws = _feuille_ou_rien(wb, "types_echantillons")
    if ws is not None and inv.types:
        for col in schema.COLS_TYPES_ECHANTILLONS:
            if col.cle not in ("seuil_cycles", "garde_mois") or col.cle in entetes(ws, schema.COLS_TYPES_ECHANTILLONS):
                continue
            j = ws.max_column + 1
            entete = ws.cell(row=1, column=j, value=col.libelle(L))
            if j > 1:
                entete._style = copy(ws.cell(row=1, column=j - 1)._style)
            ws.column_dimensions[get_column_letter(j)].width = col.largeur
            if ws.auto_filter.ref:
                debut = ws.auto_filter.ref.split(":")[0]
                ws.auto_filter.ref = f"{debut}:{get_column_letter(j)}{max(2, ws.max_row)}"
        objets = [(ty, c) for ty in inv.types for c in (ty["champs"] or [None])]

        def val_type(o):
            ty, c = o
            communs = {k: "" if ty.get(k) is None else ty[k] for k in ("seuil_cycles", "garde_mois")}
            if c is None:
                return dict(type=ty["nom"], **communs)
            return dict(type=ty["nom"], ordre=c.get("ordre") or ty["champs"].index(c) + 1, libelle=c["libelle"],
                        genre=schema.valeur("genre_champ", c["genre"], L), unite=c["unite"], choix=c["choix"],
                        obligatoire=_oui(c["obligatoire"], L), defaut=c["defaut"], aide=c["aide"],
                        visible=_oui(c["visible"], L), cle=c["cle"],
                        **communs)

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

        partis = {r[5:] for r in retires if r.startswith("type:")}
        champs_partis = {r for r in retires if r.startswith("champ:")}
        if partis or champs_partis:
            place = entetes(ws, schema.COLS_TYPES_ECHANTILLONS)
            for n in range(ws.max_row, 1, -1):
                ty, libelle, cle = (texte(ws.cell(row=n, column=place[k]).value) if k in place else "" for k in ("type", "libelle", "cle"))
                if normaliser(ty) in partis or libelle and f"champ:{normaliser(ty)}:{cle or cle_champ(libelle)}" in champs_partis:
                    ws.delete_rows(n)
        # La ligne seule d'un type encore vide n'a plus lieu d'être quand il reçoit ses champs :
        # laissée là, elle ferait revenir l'ancien nom d'un type renommé.
        place = entetes(ws, schema.COLS_TYPES_ECHANTILLONS)
        garnis = {normaliser(ty.get("nom_lu", ty["nom"])): ty["nom"] for ty in inv.types if ty["champs"]}
        for n in range(ws.max_row, 1, -1):
            nom = garnis.get(normaliser(ws.cell(row=n, column=place["type"]).value)) if "type" in place else None
            if nom is None or "libelle" in place and texte(ws.cell(row=n, column=place["libelle"]).value):
                continue
            if any(texte(c.value) for c in ws[n] if c.column not in place.values()):
                _ecrire(ws, n, place["type"], nom)      # une note du labo dans une colonne à lui : on garde sa ligne
            else:
                ws.delete_rows(n)
        pos = _synchroniser(ws, schema.COLS_TYPES_ECHANTILLONS, objets, val_type, cles_type, lignes_type)
        _ordonner(ws, pos["type"], [normaliser(ty["nom"]) for ty in inv.types])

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
    _finir(wb, "configuration", L, lot.ancien)
    return _enregistrer(wb)
