"""Lecture des trois classeurs d'un inventaire vers le modèle en mémoire.

Les colonnes sont reconnues par leur libellé (toutes langues, casse et accents
tolérés). Rien n'est écrit ici.
"""

from __future__ import annotations  # « X | None » avec Python 3.9

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import catalogue, schema
from modeles.generateur.ecriture import NOMS_ANCIENS, NOMS_FICHIERS
from modeles.generateur.modele import (Appareil, Boite, Contenant, Etage, Inventaire, ObjetPose, Rack, Tag, Tiroir,
                                       Tube)

from . import classeur_rapide
from .erreurs import Erreur

ROLES = ("plans", "details", "configuration")


def normaliser(texte):
    """Minuscules, sans accents ni espaces superflus."""
    t = unicodedata.normalize("NFKD", str(texte or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.casefold().split())


def texte(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def entier(v):
    t = texte(v)
    if not t:
        return None
    try:
        return int(float(t.replace(",", ".")))
    except ValueError:
        return t  # valeur impossible : signalée par la validation des adresses


def jour(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = texte(v)
    for forme in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(t, forme).date()
        except ValueError:
            pass
    return t or None


def liste_tags(v):
    res, vus = [], set()
    for morceau in texte(v).replace(";", ",").split(","):
        m = morceau.strip()
        if m and normaliser(m) not in vus:
            vus.add(normaliser(m))
            res.append(m)
    return res


def cle_valeur(liste, v, defaut):
    """Libellé d'une liste de choix (toutes langues) → clé interne."""
    n = normaliser(v)
    if not n:
        return defaut
    for cle, libelles in schema.LISTES[liste].items():
        if n == normaliser(cle) or n in (normaliser(x) for x in libelles):
            return cle
    if liste == "risque":
        # Le registre de risques peut contenir plusieurs mentions définies par le labo.
        return texte(v).strip() or defaut
    return defaut


def entetes(ws, colonnes):
    """{clé de colonne: numéro de colonne} d'après la ligne 1."""
    # Un même libellé peut désigner plusieurs clés (deux champs « Lignée ») : la 1re colonne
    # qui porte ce libellé va à la 1re clé, la 2e à la suivante, dans l'ordre des colonnes.
    connus = {}
    for col in colonnes:
        for lib in (col.fr, col.en):
            cles = connus.setdefault(normaliser(lib), [])
            if col.cle not in cles:
                cles.append(col.cle)
    res = {}
    for cellule in ws[1]:
        cle = next((c for c in connus.get(normaliser(cellule.value), []) if c not in res), None)
        if cle:
            res[cle] = cellule.column
    return res


def lire_tableau(ws, colonnes):
    """[(numéro de ligne, {clé: valeur})], lignes vides ignorées."""
    pos = entetes(ws, colonnes)
    res = []
    for n, valeurs in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        ligne = {cle: (valeurs[j - 1] if j <= len(valeurs) else None) for cle, j in pos.items()}
        if any(texte(v) for v in ligne.values()):
            res.append((n, ligne))
    return res


def feuille(wb, cle):
    for nom in schema.ONGLETS[cle]:
        if nom in wb.sheetnames:
            return wb[nom]
    raise Erreur("FICHIERS_INVALIDES", f"Onglet « {schema.ONGLETS[cle][0]} » introuvable.")


def onglet_plan_renomme(wb, nom_appareil, exclus=()):
    """Onglet de plan renommé par l'équipe : retrouvé par son titre « Nom — type, température » en A1."""
    techniques = {n for noms in schema.ONGLETS.values() for n in noms}
    debut = f"{nom_appareil} — "
    for ws in wb.worksheets:
        if ws.title in exclus or ws.title in techniques:
            continue
        if texte(ws["A1"].value).startswith(debut):
            return ws
    return None


def nom_depuis_titre(ecrit, saisi, genre):
    """Nom d'étage ou de rack tiré du titre réécrit dans le plan ; None = rien à reprendre.

    Étage : « Étage 3 — Anticorps » ou simplement « Anticorps » ; « Étage 3 » ou une case
    vide effacent le nom. Rack : le texte avant « · » (les tags restent ceux du logiciel).
    """
    ecrit, saisi = texte(ecrit), texte(saisi)
    if saisi == ecrit:
        return None
    premiere = saisi.splitlines()[0].strip() if saisi else ""
    if genre == "rack":
        nom = premiere.split("·")[0].strip()
        return nom[:40] or None
    prefixe = ecrit.splitlines()[0].split(" — ")[0].strip() if ecrit else ""
    if prefixe and normaliser(premiere).startswith(normaliser(prefixe)):
        premiere = premiere[len(prefixe):]
    return premiere.strip(" —–-:·\t")[:40]


def lire_photos_boites(wb):
    """Lit les photos de boîtes stockées dans l'onglet masqué de Cryothèque.xlsx."""
    return lire_photos_objets(wb, "media_boites")


def lire_photos_appareils(wb):
    """Lit les photos d'appareils stockées dans l'onglet masqué de Cryothèque.xlsx."""
    return lire_photos_objets(wb, "media_appareils")


def lire_photos_objets(wb, nom_onglet):
    """Lit et valide les images par morceaux dans un onglet média masqué."""
    if nom_onglet not in wb.sheetnames:
        return {}
    ws = wb[nom_onglet]
    from . import metier
    taille_max = metier.TAILLE_MAX_PHOTO * 4 // 3 + 128
    morceaux = {}
    for numero, (ident, partie, contenu) in enumerate(
            ws.iter_rows(min_row=2, min_col=1, max_col=3, values_only=True), start=2):
        ident, contenu = texte(ident), texte(contenu)
        if not ident and not contenu:
            continue
        if (not ident or not isinstance(partie, int) or partie < 0 or not contenu
                or len(contenu) > 30_000):
            raise Erreur("FICHIERS_INVALIDES", f"Photo illisible dans Cryothèque.xlsx, onglet masqué, ligne {numero}.")
        parties = morceaux.setdefault(ident, {})
        if partie in parties:
            raise Erreur("FICHIERS_INVALIDES", f"Photo {ident} présente deux fois dans Cryothèque.xlsx.")
        parties[partie] = contenu
    from . import metier
    photos = {}
    for ident, parties in morceaux.items():
        if set(parties) != set(range(len(parties))):
            raise Erreur("FICHIERS_INVALIDES", f"Photo {ident} incomplète dans Cryothèque.xlsx.")
        if sum(map(len, parties.values())) > taille_max:
            raise Erreur("FICHIERS_INVALIDES", f"Photo {ident} trop volumineuse dans Cryothèque.xlsx.")
        try:
            photos[ident] = metier.valider_photo("".join(parties[i] for i in range(len(parties))))
        except Erreur as e:
            raise Erreur("FICHIERS_INVALIDES", f"Photo {ident} invalide dans Cryothèque.xlsx : {e.message}")
    return photos


def empreinte(donnees):
    return hashlib.sha256(donnees).hexdigest()


def empreinte_fichier(chemin):
    try:
        return empreinte(Path(chemin).read_bytes())
    except FileNotFoundError:
        return None


def noms_acceptes():
    """Tous les noms de classeur reconnus (actuels et anciens), normalisés."""
    return {normaliser(n) for L in ("fr", "en") for n in NOMS_FICHIERS[L]} | \
        {normaliser(n) for noms in NOMS_ANCIENS.values() for n in noms}


def _candidats(dossier, i):
    candidats = [dossier / NOMS_FICHIERS[L][i] for L in ("fr", "en")]
    candidats += [dossier / n for n in NOMS_ANCIENS.get(i, ())]
    # macOS peut stocker « é » sous forme décomposée.
    return candidats + [dossier / unicodedata.normalize("NFD", c.name) for c in candidats]


def dossier_inventaire(dossier):
    """Dossier du logiciel, même quand on désigne le dossier de l'équipe qui ne contient que Cryothèque.xlsx.

    Disposition « plans à part » : l'équipe voit Cryothèque.xlsx ; Détails.xlsx, Configuration.xlsx,
    l'historique et le programme sont dans un seul sous-dossier.
    """
    dossier = Path(dossier)
    if any(c.exists() for c in _candidats(dossier, ROLES.index("configuration"))):
        return dossier
    try:
        sous = [d for d in dossier.iterdir() if d.is_dir() and not d.name.startswith(".")
                and any(c.exists() for c in _candidats(d, ROLES.index("configuration")))]
    except OSError:
        return dossier
    return sous[0] if len(sous) == 1 else dossier


def chemins(dossier):
    """Chemins des trois classeurs, en français ou en anglais.

    Cryothèque.xlsx peut se trouver dans le dossier parent (disposition « plans à part ») ;
    les deux autres classeurs restent toujours dans le dossier du logiciel.
    """
    dossier = Path(dossier)
    res = {}
    for i, role in enumerate(ROLES):
        candidats = _candidats(dossier, i)
        if role == "plans":
            candidats += _candidats(dossier.parent, i)
        trouve = next((c for c in candidats if c.exists()), None)
        if not trouve:
            raise Erreur("FICHIERS_INVALIDES",
                         f"« {NOMS_FICHIERS['fr'][i]} » introuvable dans {dossier}.")
        res[role] = trouve
    return res


def lire_parametres_configuration(dossier):
    """Lit les réglages nécessaires au verrou sans ouvrir les plans ni les tubes."""
    chemin = chemins(dossier)["configuration"]
    try:
        wb = load_workbook(chemin, read_only=True, data_only=True)
    except Exception as e:
        raise Erreur("FICHIERS_INVALIDES", f"{chemin.name} est illisible : {e}") from e
    try:
        return [ligne for _, ligne in lire_tableau(feuille(wb, "inventaire"), schema.COLS_INVENTAIRE)]
    finally:
        wb.close()


@dataclass
class Lot:
    """Tout ce qui a été lu d'un dossier d'inventaire, à un instant donné."""
    dossier: Path
    chemins: dict
    empreintes: dict
    octets: dict
    inv: Inventaire
    revision: int
    lignes_boites: list = field(default_factory=list)  # [(n° de ligne, dict brut)]
    cases: list = field(default_factory=list)          # dicts de _Cases + valeur_plan
    grilles: list = field(default_factory=list)        # dicts de _Tubes + valeur (onglets « Tubes … »)
    corbeille: list = field(default_factory=list)
    mouvements: list = field(default_factory=list)
    rangs_mouvements: list = field(default_factory=list)  # n° de ligne Excel de chaque mouvement
    a_verifier: list = field(default_factory=list)
    parametres: list = field(default_factory=list)
    journal: list = field(default_factory=list)
    reference: dict | None = None
    photos_boites: dict = field(default_factory=dict)  # {ID boîte: data URI}
    photos_appareils: dict = field(default_factory=dict)  # {ID appareil: data URI}
    delai_verrou: int = 15

    def classeur(self, role, sans=()):
        """Classeur openpyxl complet, rouvert depuis les octets lus. Les onglets `sans` (clés de schema.ONGLETS)
        y sont vides : ceux que l'appelant va remplacer en entier."""
        return classeur_rapide.modifiable(self.octets[role], {n for cle in sans for n in schema.ONGLETS[cle]})


def _version_entiere(valeur):
    """Les numéros de publication ne se tronquent pas comme des dimensions."""
    chiffre = texte(valeur)
    return int(chiffre) if re.fullmatch(r"[0-9]{1,20}", chiffre) else None


def lire(dossier):
    dossier = Path(dossier)
    p = chemins(dossier)
    octets = {role: chemin.read_bytes() for role, chemin in p.items()}
    try:
        wb = {role: classeur_rapide.valeurs(o) for role, o in octets.items()}
    except Exception as e:  # fichier tronqué ou illisible
        raise Erreur("FICHIERS_INVALIDES", f"Un classeur est illisible : {e}")

    tech = {}
    for role, w in wb.items():
        t = {texte(k): v for k, v in feuille(w, "technique").iter_rows(min_row=2, max_col=2, values_only=True)}
        if t.get("format") != "Cryothèque":
            raise Erreur("FICHIERS_INVALIDES", f"{p[role].name} n'est pas un classeur Cryothèque.")
        role_declare = normaliser(t.get("classeur"))
        if role_declare != role:
            raise Erreur("FICHIERS_INVALIDES", f"{p[role].name} : rôle déclaré « {texte(t.get('classeur')) or 'vide'} » "
                         f"au lieu de « {role} ». Choisissez les trois classeurs du même inventaire.")
        if _version_entiere(t.get("version_schema")) != schema.VERSION_SCHEMA:
            raise Erreur("FICHIERS_INVALIDES",
                         f"{p[role].name} : version de format {t.get('version_schema')} inconnue.")
        tech[role] = t

    identites = {role: texte(t.get("inventaire_id")) for role, t in tech.items()}
    absent = next((role for role, ident in identites.items() if not ident), None)
    if absent:
        raise Erreur("FICHIERS_INVALIDES", f"{p[absent].name} : identifiant d'inventaire vide. "
                     "Aucune écriture n'est permise avant réparation du jeu de fichiers.")
    identite_plans = identites["plans"]
    differents = [role for role, ident in identites.items() if ident != identite_plans]
    if differents:
        noms = ", ".join(p[role].name for role in differents)
        raise Erreur("FICHIERS_INVALIDES", f"{noms} ne porte(nt) pas le même identifiant que {p['plans'].name}. "
                     "Choisissez les trois classeurs du même inventaire.")

    langues = {role: normaliser(t.get("langue")) for role, t in tech.items()}
    langue_plans = langues["plans"]
    if langue_plans not in ("fr", "en"):
        raise Erreur("FICHIERS_INVALIDES", f"{p['plans'].name} : langue inconnue « {texte(tech['plans'].get('langue'))} ».")
    langues_differentes = [role for role, langue in langues.items() if langue != langue_plans]
    if langues_differentes:
        noms = ", ".join(p[role].name for role in langues_differentes)
        raise Erreur("FICHIERS_INVALIDES", f"{noms} n'a/ont pas la même langue que {p['plans'].name}.")

    revisions = {role: _version_entiere(t.get("revision")) for role, t in tech.items()}
    revision_invalide = next((role for role, revision in revisions.items()
                              if not isinstance(revision, int) or revision < 0), None)
    if revision_invalide:
        raise Erreur("FICHIERS_INVALIDES", f"{p[revision_invalide].name} : révision de publication invalide.")
    revision_plans = revisions["plans"]
    revisions_differentes = [role for role, revision in revisions.items() if revision != revision_plans]
    if revisions_differentes:
        noms = ", ".join(p[role].name for role in revisions_differentes)
        raise Erreur("FICHIERS_INVALIDES", f"La révision de {noms} ne correspond pas à {p['plans'].name}. "
                     "Les classeurs ne forment pas une publication complète.")

    t = tech["plans"]
    revision_publication = revision_plans
    inv = Inventaire(id=texte(t.get("inventaire_id")), nom=texte(t.get("inventaire_nom")),
                     langue=langue_plans, revision=revision_publication)

    conf = wb["configuration"]
    parametres = [l for _, l in lire_tableau(feuille(conf, "inventaire"), schema.COLS_INVENTAIRE)]
    params = {texte(l.get("cle")): l.get("valeur") for l in parametres}
    inv.labo = texte(params.get("labo"))
    inv.sauter_i = cle_valeur("oui_non", params.get("sauter_i"), "non") == "oui"
    inv.notation_positions = cle_valeur("notation_positions", params.get("notation"), "alphanumerique")
    inv.ordre_remplissage = cle_valeur("ordre_remplissage", params.get("ordre_remplissage"), "ligne")
    vues = params.get("vues_colonnes_boites")
    if vues not in (None, ""):
        try:
            vues = json.loads(texte(vues))
        except (TypeError, ValueError) as e:
            raise Erreur("FICHIERS_INVALIDES", "Les vues de colonnes des boîtes ne sont pas un JSON valide.") from e
        if not isinstance(vues, list) or any(not isinstance(v, dict) for v in vues):
            raise Erreur("FICHIERS_INVALIDES", "Les vues de colonnes des boîtes doivent être une liste d'objets.")
        for vue in vues:
            if (not isinstance(vue.get("id"), str) or not vue["id"]
                    or not isinstance(vue.get("nom"), str) or not vue["nom"].strip()
                    or not isinstance(vue.get("colonnes"), list)
                    or not isinstance(vue.get("ordre"), list)
                    or any(not isinstance(x, str) for x in vue["colonnes"] + vue["ordre"])
                    or "nom" not in vue["colonnes"] or "nom" not in vue["ordre"]
                    or not isinstance(vue.get("definitions", []), list)
                    or any(not isinstance(d, dict) or not isinstance(d.get("key"), str)
                           or not isinstance(d.get("label"), str) or not d["label"].strip()
                           for d in vue.get("definitions", []))):
                raise Erreur("FICHIERS_INVALIDES", "Une vue de colonnes des boîtes contient des champs invalides.")
    else:
        vues = []
    inv.vues_colonnes_boites = vues
    for cle, type_attendu in (("bibliotheque_variables", dict), ("variables_fusionnees", list), ("modeles_tubes", list)):
        if cle not in params:
            continue
        try:
            valeur = json.loads(texte(params[cle]))
            if not isinstance(valeur, type_attendu):
                raise ValueError()
            setattr(inv, cle, valeur)
        except (ValueError, TypeError):
            raise Erreur("FICHIERS_INVALIDES", f"Le paramètre {cle} est illisible.")
    try:
        inv.catalogue_objets = json.loads(texte(params.get("catalogue_objets")) or "{}")
        if not isinstance(inv.catalogue_objets, dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise Erreur("FICHIERS_INVALIDES", "Le catalogue des objets est illisible.")
    delai = entier(params.get("delai_verrou"))

    _lire_gabarits(conf, inv)
    _lire_appareils(conf, inv)
    _lire_tags(conf, inv)
    _lire_types(conf, inv)
    _lire_glossaire(conf, inv)
    _lire_palettes(conf, inv)

    plans = wb["plans"]
    photos_boites = lire_photos_boites(plans)
    photos_appareils = lire_photos_appareils(plans)
    appareils = {normaliser(a.nom): a.id for a in inv.appareils}
    for _, l in lire_tableau(feuille(plans, "racks"), schema.COLS_RACKS):
        app = appareils.get(normaliser(l.get("appareil")))
        if not app:
            continue
        gab = next((g["id"] for g in inv.gabarits_racks.values()
                    if normaliser(g["nom"]) == normaliser(l.get("gabarit"))), "GR04")
        inv.racks.append(Rack(texte(l.get("id")), texte(l.get("nom")), app, entier(l.get("etage")),
                              entier(l.get("position")), gab, tags=liste_tags(l.get("tags")),
                              heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
                              couleur=texte(l.get("couleur")), remarques=texte(l.get("remarques"))))

    lignes_boites = lire_tableau(feuille(plans, "boites"), schema.COLS_BOITES)

    lignes_cases = [c for _, c in lire_tableau(feuille(plans, "cases"), schema.COLS_CASES)]
    try:
        lignes_titres = [t for _, t in lire_tableau(feuille(plans, "titres"), schema.COLS_TITRES)]
    except Erreur:  # classeur écrit avant l'onglet _Titres
        lignes_titres = []
    # Onglets de plan renommés par l'équipe : on lit le plan sous son nouveau nom.
    connus = {texte(c.get("onglet")) for c in lignes_cases}
    reels = {}
    for c in lignes_cases:
        onglet = texte(c.get("onglet"))
        if onglet in reels or onglet in plans.sheetnames:
            continue
        app = inv.appareil(texte(c.get("appareil")))
        ws = onglet_plan_renomme(plans, app.nom, connus | set(reels.values())) if app else None
        if ws is not None:
            reels[onglet] = ws.title

    def onglet_reel(nom):
        nom = texte(nom)
        return reels.get(nom, nom if nom in plans.sheetnames else None)

    cases = []
    for c in lignes_cases:
        reel, cellule = onglet_reel(c.get("onglet")), texte(c.get("cellule"))
        c["onglet_present"] = reel is not None
        c["valeur_plan"] = texte(plans[reel][cellule].value) if reel else None
        cellule_tags = texte(c.get("cellule_tags"))
        c["valeur_tags"] = texte(plans[reel][cellule_tags].value) if reel and cellule_tags else None
        cases.append(c)

    # Grilles de tubes des cuves d'azote : la valeur actuelle de chaque case.
    try:
        lignes_grilles = [g for _, g in lire_tableau(feuille(plans, "tubes_grilles"), schema.COLS_TUBES_GRILLES)]
    except Erreur:  # classeur écrit avant les onglets de tubes
        lignes_grilles = []
    grilles = []
    tableaux_grilles = {}
    for g in lignes_grilles:
        onglet = texte(g.get("onglet"))
        g["onglet_present"] = onglet in plans.sheetnames
        if not g["onglet_present"]:
            raise Erreur("FICHIERS_INVALIDES", f"Onglet de tubes absent : {onglet}. Restaurez son nom avant de continuer.")
        cellule = texte(g.get("cellule"))
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", cellule):
            raise Erreur("FICHIERS_INVALIDES", f"Repère de tube invalide : {onglet}.")
        g["valeur"] = texte(plans[onglet][cellule].value)
        g["saisies_tableau"] = {}
        if g["onglet_present"] and texte(g.get("tableau")):
            try:
                refs = json.loads(texte(g["tableau"]))
                if not isinstance(refs, dict) or any(
                        not isinstance(k, str) or not (k in ("nom", "tags") or k.startswith("champ:"))
                        or not isinstance(ref, str) or not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", ref)
                        for k, ref in refs.items()):
                    raise ValueError("Repères invalides")
                g["saisies_tableau"] = {k: texte(plans[onglet][ref].value) for k, ref in refs.items()}
                if refs:
                    cle_tableau = (onglet, texte(g.get("boite")))
                    tableau = tableaux_grilles.setdefault(cle_tableau, dict(colonnes=0, lignes=[]))
                    tableau["colonnes"] = max(tableau["colonnes"], *(plans[onglet][ref].column for ref in refs.values()))
                    tableau["lignes"].append((g, plans[onglet][next(iter(refs.values()))].row))
            except (ValueError, TypeError, KeyError) as e:
                raise Erreur("FICHIERS_INVALIDES", f"Repères de tableau invalides : {onglet}.") from e
        grilles.append(g)

    # Une colonne ajoutée à droite d'un tableau ne doit pas disparaître à la publication.
    largeurs = {onglet: plans[onglet].max_column for onglet in {cle[0] for cle in tableaux_grilles}}
    for (onglet, _), tableau in tableaux_grilles.items():
        ws = plans[onglet]
        entete = min(rang for _, rang in tableau["lignes"]) - 1
        colonne = tableau["colonnes"] + 1
        trouves = []
        while colonne <= largeurs[onglet] and texte(ws.cell(entete, colonne).value):
            nom = texte(ws.cell(entete, colonne).value)
            valeurs = [(ws.cell(rang, colonne).coordinate, texte(ws.cell(rang, colonne).value), g.get("tube"))
                       for g, rang in tableau["lignes"] if texte(ws.cell(rang, colonne).value)]
            trouves.extend(dict(cellule=ref, valeur=f"{nom} : {val}", objet=ident) for ref, val, ident in valeurs)
            if not valeurs:
                trouves.append(dict(cellule=ws.cell(entete, colonne).coordinate, valeur=nom))
            colonne += 1
        if trouves:
            tableau["lignes"][0][0]["colonnes_inconnues"] = trouves

    # Titres d'étage et en-têtes de rack réécrits dans le plan : renomment l'étage ou le rack.
    for t in lignes_titres:
        reel = onglet_reel(t.get("onglet"))
        if not reel:
            continue
        genre = texte(t.get("genre"))
        nom = nom_depuis_titre(t.get("texte_ecrit"), plans[reel][texte(t.get("cellule"))].value, genre)
        if nom is None:
            continue
        if genre == "rack":
            rack = next((r for r in inv.racks if r.id == texte(t.get("rack"))), None)
            if rack:
                rack.nom = nom
        elif genre == "etage":
            etage = inv.etage(texte(t.get("appareil")), entier(t.get("etage")))
            if etage:
                etage.nom = nom

    _lire_tubes(wb["details"], inv)
    _lire_objets_poses(wb["details"], inv)
    _lire_emprunts(wb["details"], inv)
    corbeille = [l for _, l in lire_tableau(feuille(wb["details"], "corbeille"), schema.COLS_CORBEILLE)]
    ids_reserves = {texte(l.get("objet")) for l in corbeille if texte(l.get("objet"))}
    for ligne in corbeille:
        type_objet = texte(ligne.get("type_objet")).casefold()
        if type_objet not in ("appareil", "rack", "tiroir", "etage"):
            continue
        try:
            donnees = json.loads(texte(ligne.get("donnees")) or "{}")
        except json.JSONDecodeError:
            continue
        if not isinstance(donnees, dict):
            continue
        if type_objet == "rack":
            tiroirs = donnees.get("tiroirs", [])
            if not isinstance(tiroirs, list):
                tiroirs = []
            ids_reserves.update(texte(x.get("id")) for x in tiroirs
                                if isinstance(x, dict) and texte(x.get("id")))
        if type_objet == "etage":
            for cle in ("racks", "tiroirs"):
                objets = donnees.get(cle, [])
                if not isinstance(objets, list):
                    continue
                ids_reserves.update(texte(x.get("id")) for x in objets
                                    if isinstance(x, dict) and texte(x.get("id")))
        if type_objet == "appareil":
            for cle in ("etages", "racks", "tiroirs", "contenants"):
                objets = donnees.get(cle, [])
                if not isinstance(objets, list):
                    continue
                ids_reserves.update(texte(x.get("id")) for x in objets
                                    if isinstance(x, dict) and texte(x.get("id")))
        tiroir = donnees.get("tiroir") or {}
        if isinstance(tiroir, dict) and texte(tiroir.get("id")):
            ids_reserves.add(texte(tiroir.get("id")))
    inv.ids_reserves = sorted(ids_reserves)
    lignes_mouvements = lire_tableau(feuille(wb["details"], "mouvements"), schema.COLS_MOUVEMENTS)
    mouvements = [l for _, l in lignes_mouvements]
    try:
        a_verifier = [l for _, l in lire_tableau(feuille(wb["details"], "a_verifier"), schema.COLS_A_VERIFIER)]
    except Erreur:
        a_verifier = []
    try:
        journal = [l for _, l in lire_tableau(feuille(wb["details"], "journal"), schema.COLS_JOURNAL)]
    except Erreur:
        journal = []

    reference = None
    fichier_ref = dossier / "historique" / "reference.json"
    if fichier_ref.exists():
        try:
            reference = json.loads(fichier_ref.read_text(encoding="utf-8"))
        except ValueError:
            reference = None
        if reference and reference.get("inventaire_id") != inv.id:
            reference = None

    if reference:
        for ident, photo in reference.get("boites", {}).items():
            attendue = photo.get("photo_sha256") if isinstance(photo, dict) else None
            if attendue:
                from . import metier
                actuelle = metier.empreinte_photo(photos_boites.get(ident, ""))
                if actuelle != attendue:
                    raise Erreur("FICHIERS_INVALIDES", f"La photo de la boîte {ident} manque ou a été modifiée dans Cryothèque.xlsx.")
    configuration_reference = (reference or {}).get("configuration", {})
    appareils_reference = configuration_reference.get("appareils", {}) if isinstance(configuration_reference, dict) else {}
    from . import metier
    for appareil in inv.appareils:
        sauvegarde = appareils_reference.get(appareil.id, {})
        attendue = sauvegarde.get("photo_sha256") if isinstance(sauvegarde, dict) else ""
        actuelle = metier.empreinte_photo(photos_appareils.get(appareil.id, ""))
        if attendue and actuelle != attendue:
            raise Erreur("FICHIERS_INVALIDES", f"La photo de l'appareil {appareil.nom} manque ou a été modifiée dans Cryothèque.xlsx.")
        appareil.photo = photos_appareils.get(appareil.id, "")
        appareil.photo_sha256 = attendue or actuelle
    for ligne in corbeille:
        type_objet = texte(ligne.get("type_objet")).casefold()
        if type_objet not in ("boite", "boîte", "box", "appareil", "device"):
            continue
        try:
            donnees = json.loads(texte(ligne.get("donnees")) or "{}")
        except (TypeError, ValueError):
            continue
        cle_objet = "appareil" if type_objet in ("appareil", "device") else "boite"
        photo = donnees.get(cle_objet) if isinstance(donnees, dict) else None
        attendue = photo.get("photo_sha256") if isinstance(photo, dict) else None
        ident = texte(ligne.get("objet"))
        if attendue:
            source = photos_appareils if cle_objet == "appareil" else photos_boites
            if metier.empreinte_photo(source.get(ident, "")) != attendue:
                libelle = "l'appareil" if cle_objet == "appareil" else "la boîte"
                raise Erreur("FICHIERS_INVALIDES", f"La photo de {libelle} {ident} manque ou a été modifiée dans Cryothèque.xlsx.")

    return Lot(dossier=dossier, chemins=p, empreintes={r: empreinte(o) for r, o in octets.items()},
               octets=octets, inv=inv, revision=revision_publication,
               lignes_boites=lignes_boites, cases=cases, grilles=grilles, corbeille=corbeille, mouvements=mouvements,
               rangs_mouvements=[n for n, _ in lignes_mouvements],
               a_verifier=a_verifier, parametres=parametres, journal=journal, reference=reference,
               photos_boites=photos_boites, photos_appareils=photos_appareils,
               delai_verrou=delai if isinstance(delai, int) and delai > 0 else 15)


def nombre(v):
    """Nombre décimal (virgule acceptée) ou None."""
    t = texte(v).replace(",", ".")
    try:
        return float(t) if t else None
    except ValueError:
        return None


def _types_de_liste(txt):
    """Codes des types de tubes d'une liste « a, b, c ».

    Certains noms contiennent eux-mêmes une virgule (« Microtube 1,5 mL ») : on recolle les morceaux
    voisins en essayant d'abord le nom le plus long, sinon ces types disparaissaient à chaque relecture.
    """
    connus = {normaliser(n): ident for ident, labels, *_ in catalogue.TYPES_TUBES for n in labels}
    morceaux = [m.strip() for m in txt.split(",")]
    types, i = [], 0
    while i < len(morceaux):
        for j in range(len(morceaux), i, -1):
            ident = connus.get(normaliser(",".join(morceaux[i:j])))
            if ident:
                if ident not in types:
                    types.append(ident)
                i = j
                break
        else:
            i += 1
    return types


def _lire_gabarits(conf, inv):
    for _, l in lire_tableau(feuille(conf, "gabarits_racks"), schema.COLS_GABARITS_RACKS):
        gid = texte(l.get("id")) or texte(l.get("nom"))
        inv.gabarits_racks[gid] = dict(
            id=gid, nom=texte(l.get("nom")), tiroirs=entier(l.get("tiroirs")), places=entier(l.get("places")),
            largeur=nombre(l.get("largeur")), hauteur=nombre(l.get("hauteur")),
            profondeur=nombre(l.get("profondeur")), hauteur_boite_max=nombre(l.get("hauteur_boite_max")),
            genre=cle_valeur("genre_rack", l.get("genre"), "tiroirs"), remarques=texte(l.get("remarques")))
    for _, l in lire_tableau(feuille(conf, "gabarits_boites"), schema.COLS_GABARITS_BOITES):
        gid = texte(l.get("id")) or texte(l.get("nom"))
        connu = next((g for g in catalogue.GABARITS_BOITES if g[0] == gid), None)
        nom = texte(l.get("nom"))
        noms = (texte(l.get("nom_fr")) or (connu[1][0] if connu else nom),
                texte(l.get("nom_en")) or (connu[1][1] if connu else nom))
        types_txt = texte(l.get("types_tubes"))
        types = _types_de_liste(types_txt) if types_txt else list(connu[6]) if connu else []
        inv.gabarits_boites[gid] = dict(
            id=gid, noms=noms, tous_noms=list(dict.fromkeys([nom, *noms] + (list(connu[1]) if connu else []))),
            genre=cle_valeur("genre_boite", l.get("genre"), "grille"),
            lignes=entier(l.get("lignes")), colonnes=entier(l.get("colonnes")),
            capacite=entier(l.get("capacite")), types=types, hauteur=nombre(l.get("hauteur")))
    # Les anciens inventaires n'ont pas toujours les dernières lignes du catalogue.
    # Elles sont ajoutées en mémoire puis écrites à la prochaine sauvegarde. Les mesures passent
    # par nombre(), comme à la relecture : sinon « 3 » du catalogue et « 3.0 » relu d'Excel
    # apparaîtraient comme une modification faite dans Excel.
    # Ils viennent du logiciel, pas d'une saisie : l'interface ne demande pas de les confirmer.
    inv.gabarits_du_catalogue = ({g["id"] for g in catalogue.racks_fournis()} - set(inv.gabarits_racks)
                                 | {g[0] for g in catalogue.GABARITS_BOITES} - set(inv.gabarits_boites))
    for g in catalogue.racks_fournis(inv.langue):
        mesures = {k: nombre(g[k]) for k in ("largeur", "hauteur", "profondeur", "hauteur_boite_max")}
        inv.gabarits_racks.setdefault(g["id"], dict(g, **mesures, remarques=""))
    for gid, noms, genre, lignes, colonnes, capacite, types, hauteur in catalogue.GABARITS_BOITES:
        inv.gabarits_boites.setdefault(gid, dict(
            id=gid, noms=noms, tous_noms=list(noms), genre=genre, lignes=lignes, colonnes=colonnes,
            capacite=capacite, types=list(types), hauteur=nombre(hauteur)))


def _lire_appareils(conf, inv):
    def gab_rack(nom):
        return next((g["id"] for g in inv.gabarits_racks.values()
                     if normaliser(g["nom"]) == normaliser(nom)), "GR04")

    def gab_boite(nom):
        return next((g["id"] for g in inv.gabarits_boites.values()
                     if normaliser(nom) in (normaliser(x) for x in g["tous_noms"])), "GB01")

    def date_appareil(l, cle):
        valeur = jour(l.get(cle))
        if valeur is not None and not isinstance(valeur, date):
            raise Erreur("FICHIERS_INVALIDES", f"Date invalide dans Appareils, colonne « {cle} » : {valeur}.")
        return valeur

    for _, l in lire_tableau(feuille(conf, "appareils"), schema.COLS_APPAREILS):
        if cle_valeur("oui_non", l.get("archive"), "non") == "oui":
            inv.archives.append(texte(l.get("id")))
            continue
        type_appareil = cle_valeur("type_appareil", l.get("type"), "vertical")
        libelles_niveaux = [part.strip() for part in texte(l.get("libelles_niveaux")).split(" › ") if part.strip()]
        hierarchie_libre = (type_appareil == "personnalise" and
                            cle_valeur("oui_non", l.get("hierarchie_libre"), "non") == "oui")
        if type_appareil == "personnalise":
            if not libelles_niveaux and not hierarchie_libre:
                libelles_niveaux = (["Shelf", "Rack", "Drawer", "Box position"] if inv.langue == "en"
                                    else ["Étage", "Rack", "Tiroir", "Place"])
            if ((not hierarchie_libre and len(libelles_niveaux) != 4) or
                    (hierarchie_libre and not 1 <= len(libelles_niveaux) <= 32) or
                    any(not x or len(x) > 40 or "›" in x for x in libelles_niveaux)):
                raise Erreur("FICHIERS_INVALIDES", "Appareils : libellés personnalisés invalides.")
        else:
            libelles_niveaux = []
        inv.appareils.append(Appareil(
            texte(l.get("id")), texte(l.get("nom")), type_appareil,
            texte(l.get("temperature")), piece=texte(l.get("piece")), couleur=texte(l.get("couleur")),
            libelles_niveaux=tuple(libelles_niveaux),
            hierarchie_libre=hierarchie_libre,
            gabarit_rack=gab_rack(l.get("gabarit_rack")), gabarit_boite=gab_boite(l.get("gabarit_boite")),
            colonnes_tiroirs=max(1, entier(l.get("colonnes_tiroirs")) or 1),
            facade_tiroirs=texte(l.get("facade_tiroirs")),
            notation_positions=cle_valeur("notation_positions", l.get("notation_positions"), ""),
            ordre_remplissage=cle_valeur("ordre_remplissage", l.get("ordre_remplissage"), ""),
            sauter_i=(None if not texte(l.get("sauter_i")) else
                      cle_valeur("oui_non", l.get("sauter_i"), "non") == "oui"),
            heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
            dimensions=(nombre(l.get("largeur")), nombre(l.get("hauteur")), nombre(l.get("profondeur"))),
            tags=liste_tags(l.get("tags")), remarques=texte(l.get("remarques")),
            marque=texte(l.get("marque")), modele=texte(l.get("modele")),
            numero_serie=texte(l.get("numero_serie")), numero_inventaire=texte(l.get("numero_inventaire")),
            date_achat=date_appareil(l, "date_achat"), contrat_maintenance=texte(l.get("contrat_maintenance")),
            dernier_degivrage=date_appareil(l, "dernier_degivrage"),
            prochaine_maintenance=date_appareil(l, "prochaine_maintenance"),
            contact_alarme=texte(l.get("contact_alarme")), emplacement_cle=texte(l.get("emplacement_cle")),
            consigne_panne=texte(l.get("consigne_panne")), allure=texte(l.get("allure"))))

    for _, l in lire_tableau(feuille(conf, "structure"), schema.COLS_STRUCTURE):
        niveau = cle_valeur("niveau_structure", l.get("niveau"), "")
        parent, ident = texte(l.get("parent")), texte(l.get("id"))
        app = next((a.id for a in inv.appareils if normaliser(a.nom) == normaliser(l.get("appareil"))), None)
        if not app:
            continue
        if niveau == "etage":
            inv.etages.append(Etage(ident, app, entier(l.get("numero")), entier(l.get("capacite")) or 0,
                                    cle_valeur("disposition", l.get("disposition"), "racks"),
                                    tags=liste_tags(l.get("tags")),
                                    heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
                                    remarques=texte(l.get("remarques")), nom=texte(l.get("nom")),
                                    colonnes_plateau=entier(l.get("colonnes_plateau")) or 0,
                                    rangees_plateau=entier(l.get("rangees_plateau")) or 0,
                                    hauteur_utile=nombre(l.get("hauteur_utile")) or 0,
                                    taille_carreau_cm=nombre(l.get("taille_carreau_cm")) or 0))
        elif niveau == "tiroir":
            inv.tiroirs.append(Tiroir(ident, parent, app, entier(l.get("numero")),
                                      entier(l.get("capacite")) or 0, tags=liste_tags(l.get("tags")),
                                      heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui"))
        elif niveau == "contenant":
            appareil_obj = next(a for a in inv.appareils if a.id == app)
            if not appareil_obj.hierarchie_libre:
                raise Erreur("FICHIERS_INVALIDES", f"Contenant {ident} : l'appareil « {appareil_obj.nom} » n'utilise pas une hiérarchie libre.")
            inv.contenants.append(Contenant(ident, app, parent, entier(l.get("numero")),
                                            entier(l.get("capacite")) or 0,
                                            tags=liste_tags(l.get("tags")),
                                            heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
                                            remarques=texte(l.get("remarques"))))

    _valider_contenants(inv)


def _valider_contenants(inv):
    """Refuse une hiérarchie importée incohérente, cyclique ou trop profonde."""
    if len(inv.contenants) > 10000:
        raise Erreur("FICHIERS_INVALIDES", "Structure : une hiérarchie libre ne peut dépasser 10 000 contenants.")
    par_id = {c.id: c for c in inv.contenants}
    if len(par_id) != len(inv.contenants) or any(not c.id for c in inv.contenants):
        raise Erreur("FICHIERS_INVALIDES", "Structure : identifiant de contenant absent ou dupliqué.")
    enfants = {}
    freres = set()
    for c in inv.contenants:
        app = next((a for a in inv.appareils if a.id == c.appareil), None)
        if not app or not app.hierarchie_libre:
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : appareil à hiérarchie libre inconnu.")
        parent = par_id.get(c.parent)
        if c.parent != app.id and (not parent or parent.appareil != app.id):
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : parent absent ou rattaché à un autre appareil.")
        if not isinstance(c.numero, int) or not 1 <= c.numero <= 40:
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : numéro attendu entre 1 et 40.")
        if not isinstance(c.capacite, int) or not 0 <= c.capacite <= 40:
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : capacité attendue entre 0 et 40.")
        cle = (c.parent, c.numero)
        if cle in freres:
            raise Erreur("FICHIERS_INVALIDES", f"Structure : le numéro {c.numero} apparaît deux fois sous « {c.parent} ».")
        freres.add(cle)
        enfants.setdefault(c.parent, []).append(c)

    profondeur_max = {}
    def profondeur(c, pile=()):
        if c.id in pile:
            raise Erreur("FICHIERS_INVALIDES", f"Structure : cycle détecté dans le contenant {c.id}.")
        if c.id in profondeur_max:
            return profondeur_max[c.id]
        parent = par_id.get(c.parent)
        n = 1 + profondeur(parent, pile + (c.id,)) if parent else 1
        if n > 32:
            raise Erreur("FICHIERS_INVALIDES", "Structure : la hiérarchie dépasse 32 niveaux.")
        profondeur_max[c.id] = n
        return n

    for c in inv.contenants:
        sous = enfants.get(c.id, [])
        if sous and c.capacite != 0:
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : un parent avec sous-contenants ne peut pas avoir de places.")
        if not sous and c.capacite < 1:
            raise Erreur("FICHIERS_INVALIDES", f"Contenant {c.id} : une feuille doit avoir au moins une place.")
        profondeur(c)

    for app in (a for a in inv.appareils if a.hierarchie_libre):
        noeuds = [c for c in inv.contenants if c.appareil == app.id]
        if not noeuds:
            raise Erreur("FICHIERS_INVALIDES", f"{app.nom} : hiérarchie libre sans contenant.")
        max_profondeur = max(profondeur_max[c.id] for c in noeuds)
        if len(app.libelles_niveaux) < max_profondeur:
            raise Erreur("FICHIERS_INVALIDES", f"{app.nom} : il manque des libellés de niveau.")


def _lire_tags(conf, inv):
    for _, l in lire_tableau(feuille(conf, "tags"), schema.COLS_TAGS):
        if not texte(l.get("nom")):
            continue
        t = Tag(texte(l.get("id")), texte(l.get("nom")), texte(l.get("categorie")) or "Autre",
                texte(l.get("couleur")) or "#D6D6D6", synonymes=texte(l.get("synonymes")),
                description=texte(l.get("description")), etat=cle_valeur("etat_tag", l.get("etat"), "actif"))
        t.nom_lu = t.nom  # pour retrouver sa ligne s'il est renommé
        inv.tags.append(t)
    try:
        ws = feuille(conf, "categories_tags")
    except Erreur:
        ws = None
    for _, l in (lire_tableau(ws, schema.COLS_CATEGORIES_TAGS) if ws else []):
        if texte(l.get("nom")):
            inv.categories.append(dict(
                nom=texte(l.get("nom")), nom_lu=texte(l.get("nom")), icone=texte(l.get("icone")),
                un_seul=cle_valeur("oui_non", l.get("un_seul"), "non") == "oui",
                obligatoire=cle_valeur("oui_non", l.get("obligatoire"), "non") == "oui",
                description=texte(l.get("description"))))


def cle_champ(libelle):
    """Clé interne tirée d'un libellé : « Date de sacrifice » → date_de_sacrifice."""
    n = normaliser(libelle)
    return "".join(c if c.isalnum() else "_" for c in n).strip("_") or "champ"


def _lire_types(conf, inv):
    """Types d'échantillons et leurs champs (une ligne par champ), dans l'ordre du classeur."""
    try:
        ws = feuille(conf, "types_echantillons")
    except Erreur:
        return
    par_nom = {}
    for _, l in lire_tableau(ws, schema.COLS_TYPES_ECHANTILLONS):
        nom = texte(l.get("type"))
        if not nom:
            continue
        ty = par_nom.get(normaliser(nom))
        if not ty:
            ty = par_nom[normaliser(nom)] = dict(nom=nom, champs=[])
            inv.types.append(ty)
        seuil = texte(l.get("seuil_cycles"))
        if seuil:
            try:
                ty["seuil_cycles"] = int(seuil)
            except ValueError:
                raise Erreur("FICHIERS_INVALIDES", f"Seuil de cycles invalide pour le type « {nom} » : « {seuil} ».")
            if ty["seuil_cycles"] < 0:
                raise Erreur("FICHIERS_INVALIDES", f"Le seuil de cycles du type « {nom} » ne peut pas être négatif.")
        libelle = texte(l.get("libelle"))
        if not libelle:
            continue
        cle = texte(l.get("cle")) or cle_champ(libelle)
        ty["champs"].append(dict(
            cle=cle, cle_lue=texte(l.get("cle")), libelle=libelle, libelle_lu=libelle,
            genre=cle_valeur("genre_champ", l.get("genre"), "texte"), unite=texte(l.get("unite")),
            choix=texte(l.get("choix")), obligatoire=cle_valeur("oui_non", l.get("obligatoire"), "non") == "oui",
            defaut=texte(l.get("defaut")), aide=texte(l.get("aide")),
            visible=cle_valeur("oui_non", l.get("visible"), "oui") == "oui", ordre=entier(l.get("ordre"))))


def _lire_glossaire(conf, inv):
    """Lit les équivalences actives dans Configuration.xlsx, ou garde le catalogue si absent."""
    try:
        ws = feuille(conf, "glossaire")
    except Erreur:
        return
    par_nom = {normaliser(g): f"GL{i:04d}" for i, (g, _t) in enumerate(catalogue.GLOSSAIRE, start=1)}
    fournis = {f"GL{i:04d}": (g, t) for i, (g, t) in enumerate(catalogue.GLOSSAIRE, start=1)}

    def equivalents(valeur):
        return sorted(normaliser(x) for x in str(valeur).replace(";", "=").replace(",", "=").split("=")
                      if normaliser(x))

    ids_fournis = set(fournis)
    inv.glossaire = []
    vus_ids, vus_noms = set(), set()
    for numero, l in lire_tableau(ws, schema.COLS_GLOSSAIRE):
        groupe, termes = texte(l.get("groupe")), texte(l.get("termes"))
        if not groupe and not termes:
            continue
        if not groupe or not termes:
            raise Erreur("FICHIERS_INVALIDES", f"Glossaire ligne {numero} : donnez un groupe et ses termes équivalents.")
        cle = normaliser(groupe)
        ident = texte(l.get("id")) or par_nom.get(cle) or (
            "GL" + hashlib.sha256(cle.encode("utf-8")).hexdigest()[:10].upper())
        if cle in par_nom and ident != par_nom[cle]:
            raise Erreur("FICHIERS_INVALIDES", f"Glossaire ligne {numero} : l'identifiant du groupe fourni est invalide.")
        if ident in vus_ids or cle in vus_noms:
            raise Erreur("FICHIERS_INVALIDES", f"Glossaire ligne {numero} : identifiant ou groupe en double.")
        vus_ids.add(ident)
        vus_noms.add(cle)
        fourni = ident in ids_fournis
        if fourni:
            nom_defaut, termes_defaut = fournis[ident]
            if cle != normaliser(nom_defaut) or equivalents(termes) != equivalents(termes_defaut):
                raise Erreur("FICHIERS_INVALIDES", f"Glossaire ligne {numero} : un groupe fourni ne peut pas être renommé ni modifié.")
        actif = cle_valeur("oui_non", l.get("actif"), "oui") == "oui"
        inv.glossaire.append(dict(id=ident, groupe=groupe, termes=termes, actif=actif, fourni=fourni))
    ids_lus = {g["id"] for g in inv.glossaire}
    noms_lus = {normaliser(g["groupe"]) for g in inv.glossaire}
    for i, (groupe, termes) in enumerate(catalogue.GLOSSAIRE, start=1):
        ident = f"GL{i:04d}"
        if ident not in ids_lus and normaliser(groupe) not in noms_lus:
            inv.glossaire.append(dict(id=ident, groupe=groupe, termes=termes, actif=True, fourni=True))


def _lire_palettes(conf, inv):
    """Lit les palettes éditées dans Configuration.xlsx, avec repli ancien format."""
    try:
        ws = feuille(conf, "palettes")
    except Erreur:
        inv.palettes = {nom: list(couleurs) for nom, couleurs in catalogue.PALETTES.items()}
        return

    def code_valide(code):
        code = texte(code)
        return len(code) == 7 and code[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in code[1:])

    par_defaut = {nom: couleurs for nom, couleurs in catalogue.PALETTES.items()}
    par_code = {(nom, couleur[2].casefold()): couleur for nom, couleurs in par_defaut.items()
                for couleur in couleurs}
    # Teinte d'usine d'une version précédente : même nom, ancien code (voir catalogue.ANCIENS_BOUCHONS).
    par_code.update({("Bouchons", catalogue.ANCIENS_BOUCHONS[c[0]].casefold()): c
                     for c in par_defaut["Bouchons"] if c[0] in catalogue.ANCIENS_BOUCHONS})
    lues, ordres, noms = {}, {}, {}
    for numero, ligne in lire_tableau(ws, schema.COLS_PALETTES):
        palette = texte(ligne.get("palette"))
        nom = texte(ligne.get("nom"))
        code = texte(ligne.get("code")).upper()
        ordre = entier(ligne.get("ordre"))
        if not palette and not nom and not code and ordre is None:
            continue
        if not palette or not nom or not code_valide(code) or not isinstance(ordre, int) or ordre < 1:
            raise Erreur("FICHIERS_INVALIDES", f"Palettes ligne {numero} : renseignez palette, ordre, nom et code #RRGGBB.")
        cle = normaliser(palette)
        if cle not in lues:
            lues[cle] = [palette, {}]
            ordres[cle], noms[cle] = set(), set()
        if ordre in ordres[cle] or normaliser(nom) in noms[cle]:
            raise Erreur("FICHIERS_INVALIDES", f"Palettes ligne {numero} : ordre ou nom de couleur en double dans « {palette} ».")
        ordres[cle].add(ordre)
        noms[cle].add(normaliser(nom))
        lues[cle][1][ordre] = (nom, code, cle)

    if not lues:
        inv.palettes = {nom: list(couleurs) for nom, couleurs in catalogue.PALETTES.items()}
        return

    resultats = {nom: list(couleurs) for nom, couleurs in catalogue.PALETTES.items()}
    for cle, (nom_palette, couleurs) in lues.items():
        lignes = []
        for ordre, (nom, code, _cle) in sorted(couleurs.items()):
            fourni = par_code.get((nom_palette, code.casefold()))
            if fourni and normaliser(nom) in (normaliser(fourni[0]), normaliser(fourni[1])):
                lignes.append(fourni)
            else:
                lignes.append((nom, nom, code))
        existant = next((nom for nom in resultats if normaliser(nom) == cle), None)
        resultats[existant or nom_palette] = lignes
    inv.palettes = resultats


def colonnes_champs(inv, feuille_tubes=None):
    """{clé de champ: [libellés de colonne possibles]} : catalogue (deux langues) et types du classeur."""
    res = {}
    for L in ("fr", "en"):
        for cle, lib in catalogue.colonnes_champs(L):
            res.setdefault(cle, []).append(lib)
    for ty in inv.types:
        for c in ty["champs"]:
            libs = res.setdefault(c["cle"], [])
            for lib in (c["libelle"], f"{c['libelle']} ({c['unite']})" if c["unite"] else None):
                if lib and lib not in libs:
                    libs.append(lib)
    from . import variables
    for cle, definition in variables.bibliotheque(inv).items():
        lib = definition["libelle"]
        libs = res.setdefault(cle, [])
        for nom in (lib, f"{lib} ({definition['unite']})" if definition.get("unite") else None):
            if nom and nom not in libs:
                libs.append(nom)
    # La clé stable reste dans Détails même si la vue partagée est retirée.
    personnelles = {cle for t in inv.tubes for cle in t.champs}
    if feuille_tubes is not None:
        personnelles.update(texte(c.value) for c in feuille_tubes[1])
    for cle in sorted(personnelles):
        if re.fullmatch(r"personnel_[a-z0-9_]{1,69}", cle):
            res.setdefault(cle, [cle])
    return res


def _lire_objets_poses(details, inv):
    try:
        ws = feuille(details, "objets_poses")
    except Erreur:
        return  # Ancien inventaire.
    lignes = lire_tableau(ws, schema.COLS_OBJETS_POSES)
    ids = {texte(l.get("id")) for _, l in lignes} - {""}
    for n, l in lignes:
        ident = texte(l.get("id"))
        if not ident:
            from .metier import nouvel_id
            ident = nouvel_id("OP", ids)
            ids.add(ident)
        if any(o.id == ident for o in inv.objets_poses):
            raise Erreur("FICHIERS_INVALIDES", f"Objet posé en double : {ident}.")
        try:
            champs = json.loads(texte(l.get("champs")) or "{}")
            if not isinstance(champs, dict):
                raise ValueError()
            o = ObjetPose(ident, texte(l.get("type")), texte(l.get("appareil")),
                          entier(l.get("plateau")) or 1, entier(l.get("colonne")) or 0,
                          entier(l.get("rangee")) or 0, entier(l.get("largeur")) or 0,
                          entier(l.get("profondeur")) or 0, entier(l.get("hauteur")) or 0,
                          texte(l.get("nom")), liste_tags(l.get("tags")), entier(l.get("quantite")) or 1, champs)
        except (ValueError, TypeError):
            raise Erreur("FICHIERS_INVALIDES", f"Objet posé, ligne {n} : variables invalides.")
        o._ligne_excel = n
        inv.objets_poses.append(o)


def _variables_modele(valeur):
    try:
        cols = json.loads(texte(valeur) or "[]")
        if not isinstance(cols, list) or any(not isinstance(c, str) for c in cols):
            raise ValueError()
        return cols
    except (TypeError, ValueError):
        raise Erreur("FICHIERS_INVALIDES", "Les variables du modèle de tube sont illisibles.")


def _lire_tubes(details, inv):
    ws = feuille(details, "tubes")
    champs = colonnes_champs(inv, ws)
    colonnes = list(schema.COLS_TUBES_COMMUNES) + [schema.Col("id", "ID", "ID")]
    colonnes += [schema.Col(cle, lib, lib) for cle, libs in champs.items() for lib in libs
                 if cle not in {c.cle for c in schema.COLS_TUBES_COMMUNES}]
    for _, l in lire_tableau(ws, colonnes):
        if not texte(l.get("id")):
            continue
        champs_tube = {}
        for k in champs:
            v = l.get(k)
            if isinstance(v, datetime):
                v = v.date()
            if texte(v):
                champs_tube[k] = v.isoformat() if isinstance(v, date) else texte(v)
        inv.tubes.append(Tube(
            texte(l.get("id")), texte(l.get("boite")), entier(l.get("ligne")), entier(l.get("colonne")),
            texte(l.get("nom")), texte(l.get("type_echantillon")), type_tube=texte(l.get("type_tube")),
            tags=liste_tags(l.get("tags")),
            heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
            statut=cle_valeur("statut_tube", l.get("statut"), "present"),
            date_congelation=jour(l.get("date_congelation")), bouchon=texte(l.get("bouchon")),
            notes=texte(l.get("notes")), provenance=texte(l.get("provenance")),
            quantite=texte(l.get("quantite")), cycles=entier(l.get("cycles")),
            precieux=cle_valeur("oui_non", l.get("precieux"), "non") == "oui",
            issu_de=texte(l.get("issu_de")), groupe=texte(l.get("groupe")), lien=texte(l.get("lien")),
            lien_b414=texte(l.get("lien_b414")), lien_cle=texte(l.get("lien_cle")),
            date_ajout=jour(l.get("date_ajout")), champs=champs_tube,
            variables_modele=_variables_modele(l.get("variables_modele"))))


def _lire_emprunts(details, inv):
    try:
        ws = feuille(details, "emprunts")
    except Erreur:
        return
    deja = set()
    actifs = set()
    prochain = 1
    boites_presentes = {b.id for b in inv.boites}
    for _, l in lire_tableau(ws, schema.COLS_EMPRUNTS):
        objet = texte(l.get("objet"))
        if not objet:
            continue
        tube = next((t for t in inv.tubes if normaliser(t.id) == normaliser(objet)
                     or (t.boite in boites_presentes
                         and normaliser(inv.adresse_tube(t)) == normaliser(objet))), None)
        boite = next((b for b in inv.boites if normaliser(b.id) == normaliser(objet)
                      or normaliser(inv.adresse_boite(b)) == normaliser(objet)), None)
        if tube:
            objet = tube.id
        elif boite:
            objet = boite.id
        ident = texte(l.get("id"))
        if not ident:
            while f"EM{prochain:04d}" in deja:
                prochain += 1
            ident = f"EM{prochain:04d}"
            prochain += 1
        if ident in deja:
            raise Erreur("FICHIERS_INVALIDES", f"Identifiant d'emprunt dupliqué : {ident}.")
        deja.add(ident)
        sorti_le = jour(l.get("sorti_le"))
        retour_prevu = jour(l.get("retour_prevu"))
        rendu_le = jour(l.get("rendu_le"))
        if any(v is not None and not isinstance(v, date) for v in (sorti_le, retour_prevu, rendu_le)):
            raise Erreur("FICHIERS_INVALIDES", f"Une date de l'emprunt « {ident} » est invalide.")
        if not rendu_le:
            if objet in actifs:
                raise Erreur("FICHIERS_INVALIDES", f"L'objet « {objet} » a plusieurs emprunts actifs.")
            if not tube and not boite:
                raise Erreur("FICHIERS_INVALIDES", f"L'objet de l'emprunt actif « {objet} » est introuvable.")
            actifs.add(objet)
        adresse_origine = texte(l.get("adresse_origine"))
        boite_origine = texte(l.get("boite_origine"))
        position_origine = texte(l.get("position_origine"))
        if not adresse_origine:
            if tube and tube.boite in boites_presentes:
                adresse_origine = inv.adresse_tube(tube)
                boite_origine = boite_origine or tube.boite
                position_origine = position_origine or inv.position_texte(tube)
            elif boite:
                adresse_origine = inv.adresse_boite(boite)
        inv.emprunts.append(dict(
            id=ident, objet=objet, nom=texte(l.get("nom")), emprunteur=texte(l.get("emprunteur")),
            sorti_le=sorti_le, retour_prevu=retour_prevu,
            rendu_le=rendu_le, remarques=texte(l.get("remarques")), adresse_origine=adresse_origine,
            boite_origine=boite_origine, position_origine=position_origine))


def boite_depuis_ligne(inv, l, ident):
    """Une ligne de l'onglet Boîtes → Boite (l'appareil reste son nom s'il est inconnu)."""
    appareil = next((a for a in inv.appareils if normaliser(a.nom) == normaliser(l.get("appareil"))), None)
    app = appareil.id if appareil else texte(l.get("appareil"))
    gab_defaut = next((a.gabarit_boite for a in inv.appareils if a.id == app), "GB01")
    gabarit = next((g["id"] for g in inv.gabarits_boites.values()
                    if normaliser(l.get("gabarit")) in (normaliser(x) for x in g["tous_noms"])), gab_defaut)
    couleur = texte(l.get("couleur"))
    if couleur and not re.fullmatch(r"#[0-9a-fA-F]{6}", couleur):
        raise Erreur("FICHIERS_INVALIDES", f"Boîte {ident} : couleur invalide (« {couleur} »), attendu #RRGGBB.")
    chemin = ()
    if appareil and appareil.hierarchie_libre:
        texte_chemin = texte(l.get("chemin"))
        parties = [p.strip() for p in texte_chemin.split("›")]
        if not 2 <= len(parties) <= 33 or not all(p.isdigit() for p in parties):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {ident} : chemin hiérarchique invalide (« {texte_chemin} »).")
        chemin = tuple(int(p) for p in parties)
        parent, feuille = appareil.id, None
        for numero in chemin[:-1]:
            feuille = next((c for c in inv.contenants if c.appareil == appareil.id and c.parent == parent
                            and c.numero == numero), None)
            if not feuille:
                raise Erreur("FICHIERS_INVALIDES", f"Boîte {ident} : contenant {numero} absent du chemin « {texte_chemin} ».")
            parent = feuille.id
        if (any(c.parent == feuille.id for c in inv.contenants) or
                chemin[-1] > feuille.capacite):
            raise Erreur("FICHIERS_INVALIDES", f"Boîte {ident} : la dernière position du chemin « {texte_chemin} » n'existe pas.")
    groupes_bruts = texte(l.get("groupes_positions"))
    try:
        groupes = json.loads(groupes_bruts) if groupes_bruts else []
    except (TypeError, ValueError):
        raise Erreur("FICHIERS_INVALIDES", f"Boîte {ident} : groupes de positions illisibles.")
    boite = Boite(
        ident, app, (None if chemin else entier(l.get("etage"))),
        (None if chemin else entier(l.get("rack"))), (None if chemin else entier(l.get("tiroir"))),
        (chemin[-1] if chemin else entier(l.get("place"))), texte(l.get("contenu")),
        tags=liste_tags(l.get("tags")), gabarit=gabarit, chemin=chemin,
        heriter_tags=cle_valeur("oui_non", l.get("heriter_tags"), "oui") == "oui",
        notation_positions=cle_valeur("notation_positions", l.get("notation_positions"), ""),
        ordre_remplissage=cle_valeur("ordre_remplissage", l.get("ordre_remplissage"), ""),
        sauter_i=(None if not texte(l.get("sauter_i")) else
                  cle_valeur("oui_non", l.get("sauter_i"), "non") == "oui"),
        couleur=couleur.upper(),
        detaillee=cle_valeur("niveau_boite", l.get("niveau"), "simple") == "detaillee",
        date_entree=jour(l.get("date_entree")), etat=cle_valeur("etat_boite", l.get("etat"), "occupee"),
        risque=cle_valeur("risque", l.get("risque"), "aucun"), remarques=texte(l.get("remarques")),
        groupes_positions=groupes)
    if groupes:
        from . import groupes_positions as groupes_boite
        groupes_boite.valider(inv, boite)
    return boite
