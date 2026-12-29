"""Où sont les classeurs : un dossier par pièce, un Excel par appareil.

    Cryothèque/
    ├── Cryothèque.xlsx              page d'entrée, calculée (voir accueil.py) ; jamais relue
    ├── <pièce>/<APPAREIL>.xlsx      là où l'équipe écrit ; chaque fichier se suffit à lui-même
    └── Cryothèque (logiciel)/       les lanceurs, et un seul dossier (voir installation.py)
        └── logiciel/                programme, guides
            └── inventaire/          Détails.xlsx, Configuration.xlsx, historique/

Le registre (onglet masqué « _Fichiers » de Détails.xlsx) dit quel fichier porte quel appareil, avec sa
révision et son empreinte. Un fichier renommé ou changé de dossier se retrouve grâce à l'identifiant
d'appareil inscrit dedans.
"""

import hashlib
import json
import os
import re
import sys
import threading
import unicodedata
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from threading import Lock

from modeles.generateur.schema import ONGLETS, onglet

from . import classeur_rapide
from .erreurs import Erreur

APPAREIL = "appareil:"
SANS_PIECE = ("Sans pièce", "No room")
RESERVES = {"historique", "logiciel", "cryotheque (logiciel)", "cryotheque (software)", "ouvrir cryotheque", "open cryotheque"}
DESSIN = 2             # à augmenter quand un classeur d'appareil change d'allure : tous sont refaits à l'ouverture
LONGUEUR = 60          # Excel refuse un chemin de plus de 218 caractères, dossiers du serveur compris
_registres = {}        # chemin de Détails.xlsx → (repère du fichier, registre)
_identites = {}        # chemin d'un classeur égaré → (repère, (inventaire, appareil))
_verrou = Lock()
_octets = OrderedDict()     # chemin → (repère du fichier, contenu)
MEMOIRE = 400               # fichiers gardés en mémoire
_equipe = None


def ensemble(geste, elements):
    """Le même geste sur plusieurs fichiers à la fois ; rend les résultats dans l'ordre.

    Sur le serveur de l'équipe, un aller-retour prend de 30 à 150 ms quelle que soit la taille du fichier : dix
    fichiers l'un après l'autre coûtent dix fois plus cher que dix ensemble. Une erreur n'est rendue qu'une fois
    tous les gestes finis : rien ne continue d'écrire dans le dos de l'appelant.
    """
    global _equipe
    elements = list(elements)
    if (len(elements) > 1 and sys.platform != "emscripten"
            and not threading.current_thread().name.startswith("fichiers-")):
        try:
            if _equipe is None:
                _equipe = ThreadPoolExecutor(max_workers=24, thread_name_prefix="fichiers-")
            taches = [_equipe.submit(geste, e) for e in elements]
        except RuntimeError:        # le programme se ferme, ou l'ordinateur refuse un fil de plus
            pass
        else:
            wait(taches)
            return [t.result() for t in taches]
    return [geste(e) for e in elements]


def lire_octets(chemin):
    """(repère, contenu) d'un fichier ; gardé en mémoire tant que sa date, sa taille et son numéro ne changent pas."""
    cle, marque = str(chemin), repere(chemin)
    with _verrou:
        connu = _octets.get(cle)
        if connu and connu[0] == marque:
            _octets.move_to_end(cle)
            return connu
    return _garder(cle, marque, Path(chemin).read_bytes())


def retenir_octets(chemin, contenu):
    """Ce qu'on vient d'écrire n'a pas à être relu. À appeler sous le verrou d'écriture, une fois le fichier en place."""
    try:
        marque = repere(chemin)
    except OSError:
        return
    if marque[1] == len(contenu):
        _garder(str(chemin), marque, contenu)


def existent(chemins):
    """Vrai si tous ces fichiers sont là, demandé en une seule salve."""
    return all(ensemble(os.path.exists, chemins))


def retenir_registre(details, registre):
    """Registre qu'on vient d'écrire dans Détails.xlsx."""
    try:
        marque = repere(details)
    except OSError:
        return
    with _verrou:
        _registres[str(details)] = (marque, registre)


def _garder(cle, marque, contenu):
    with _verrou:
        _octets[cle] = (marque, contenu)
        _octets.move_to_end(cle)
        while len(_octets) > MEMOIRE:
            _octets.popitem(last=False)
    return marque, contenu


def role(ident):
    return APPAREIL + ident


def est_appareil(nom_role):
    return nom_role.startswith(APPAREIL)


def ident(nom_role):
    return nom_role[len(APPAREIL):]


def plat(texte):
    """Forme de comparaison d'un nom de fichier : macOS décompose les accents, Windows ignore la casse."""
    return unicodedata.normalize("NFC", str(texte or "")).casefold()


def _sans_accent(texte):
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)).casefold()


def nettoyer(nom, defaut):
    """Nom accepté par Windows, macOS et les liens d'Excel."""
    nom = unicodedata.normalize("NFC", str(nom or ""))
    # Un caractère sans usage connu, un emoji trop récent par exemple : le disque du Mac refuse ce nom de fichier.
    nom = "".join("-" if unicodedata.category(c) in ("Cn", "Co", "Cs") else c for c in nom)
    nom = " ".join(re.sub(r'[<>:"/\\|?*#%\x00-\x1f]', "-", nom).split()).strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", nom):
        nom = "_" + nom
    nom = nom[:LONGUEUR].rstrip(" .").lstrip("~$.")
    return nom or defaut


def piece_de(appareil, langue):
    nom = nettoyer(getattr(appareil, "piece", ""), SANS_PIECE[langue != "fr"])
    return f"{nom} ({'pièce' if langue == 'fr' else 'room'})" if _sans_accent(nom) in RESERVES else nom


def chemins_prevus(inv, registre=None, racine=None):
    """{rôle: « pièce/APPAREIL.xlsx »} : des noms uniques dans tout l'inventaire, stables d'un enregistrement à l'autre.

    racine : dossier de l'équipe ; un fichier étranger qui porte déjà ce nom n'est jamais remplacé.
    """
    registre = registre or {}
    connus = {plat(f["chemin"]) for f in registre.values()}
    pieces, pris, res = {}, set(), {}
    attente = []
    for a in inv.appareils:
        piece = piece_de(a, inv.langue)
        piece = pieces.setdefault(plat(piece), piece)
        nom = nettoyer(a.nom, "Appareil" if inv.langue == "fr" else "Device")
        ancien = registre.get(role(a.id), {}).get("chemin", "")
        dossier, _, fichier = ancien.rpartition("/")
        garde = re.fullmatch(re.escape(plat(nom)) + r"( \(\d+\))?\.xlsx", plat(fichier))
        if garde and plat(dossier) == plat(piece) and plat(fichier) not in pris:
            pris.add(plat(fichier))
            res[role(a.id)] = f"{piece}/{nom}{fichier[len(nom):]}"
        else:
            attente.append((a, piece, nom))
            res[role(a.id)] = None
    for a, piece, nom in attente:
        k = 1
        while True:
            fichier = f"{nom}{f' ({k})' if k > 1 else ''}.xlsx"
            chemin = f"{piece}/{fichier}"
            libre = plat(fichier) not in pris and (
                racine is None or plat(chemin) in connus or not (Path(racine) / chemin).exists())
            if libre:
                break
            k += 1
        pris.add(plat(fichier))
        res[role(a.id)] = chemin
    return res


def copie(dossier, nom_role):
    """Copie conservée de ce que le logiciel a écrit : elle répare un classeur perdu, abîmé ou déprotégé."""
    return Path(dossier) / "historique" / "copies" / (nom_role.replace(":", "-") + ".xlsx")


def nom_portable(lot, nom_role):
    """Nom d'un classeur dans une sauvegarde ou une archive : les pièces y sont à côté de Détails.xlsx."""
    return lot.registre[nom_role]["chemin"] if est_appareil(nom_role) else lot.chemins[nom_role].name


def octets_sains(lot, nom_role):
    """Contenu à garder d'un classeur : sa copie de contrôle quand celui du disque est perdu ou abîmé."""
    from .stockage import retrouver_octets
    if nom_role not in lot.ecarts:
        return lot.octets[nom_role]
    return retrouver_octets(lot.dossier, nom_role, lot.registre[nom_role]["empreinte"]) or lot.octets[nom_role]


def portables(lot):
    """{nom: octets} de tous les classeurs, page d'entrée comprise : un dossier complet, lisible sans le logiciel."""
    from modeles.generateur.ecriture import NOMS_FICHIERS
    res = {nom_portable(lot, r): octets_sains(lot, r) for r in lot.chemins}
    if not lot.ancien:
        page = lot.racine / NOMS_FICHIERS[lot.inv.langue][0]
        try:
            res[page.name] = page.read_bytes()
        except OSError:
            pass        # elle se refait toute seule
    return {nom: octets for nom, octets in res.items() if octets is not None}


def nom_de_classeur_sur(nom):
    """« pièce/APPAREIL.xlsx » venu d'une archive : un nom que le logiciel aurait pu écrire, et rien d'autre."""
    morceaux = nom.split("/")
    return (len(morceaux) == 2 and morceaux[0] and len(morceaux[1]) > 5 and nom.endswith(".xlsx") and _sans_accent(morceaux[0]) not in RESERVES
            and nettoyer(morceaux[0], "") == morceaux[0] and nettoyer(morceaux[1][:-5], "") == morceaux[1][:-5])


def construire(inv, identifiant, chemin, revision, suivi=None):
    """Classeur d'un appareil : (octets, cases du plan, cases de tubes)."""
    from modeles.generateur import ecrivain, ecriture
    from modeles.generateur.texte_securise import sans_formule
    wb, cases, grilles = ecriture.construire_classeur_appareil(
        inv, identifiant, Path(chemin).stem, revision, suivi,
        "../" + ecriture.NOMS_FICHIERS[inv.langue][0], onglet("chercher", inv.langue))
    return ecrivain.enregistrer(sans_formule(wb)), cases, grilles


def contenu_configuration(inv, parametres):
    """Empreinte de ce que Configuration.xlsx enregistre : inchangée, le classeur n'est pas réécrit."""
    def champs(o):
        d = o if isinstance(o, dict) else vars(o)
        return {k: v for k, v in d.items() if not k.endswith(("_lu", "_lue")) and k != "photo"}
    parts = [inv.id, inv.nom, inv.langue, inv.labo, inv.notation_positions, inv.ordre_remplissage, inv.sauter_i,
             inv.vues_colonnes_boites, inv.bibliotheque_variables, inv.variables_fusionnees, inv.modeles_tubes,
             inv.catalogue_objets, inv.liens_fournisseurs, inv.palettes, inv.archives, list(parametres)]
    for genre in ("appareils", "etages", "tiroirs", "contenants", "tags", "categories", "glossaire"):
        parts.append([champs(o) for o in getattr(inv, genre)])
    parts.append([dict(ty, champs=[champs(c) for c in ty["champs"]]) for ty in inv.types])
    parts += [list(inv.gabarits_racks.values()), list(inv.gabarits_boites.values())]
    texte = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:32]


APPARUS = ("verifiee_le", "verifiee_par", "constat", "stock_min", "code", "garder_jusqu_au")


HORS_CLASSEUR = ("ordre", "rythmes_entretien", "decor_porte")


def contenus(inv):
    """{identifiant d'appareil: empreinte de tout ce que montre son classeur}."""
    communs = [inv.palettes, inv.id, inv.nom, inv.langue, inv.notation_positions, inv.ordre_remplissage, inv.sauter_i,
               inv.bibliotheque_variables]
    tags = {t.nom: (t.categorie, t.couleur) for t in inv.tags}
    hotes = {b.id: b.appareil for b in inv.boites}
    # Le rang d'un appareil et ses rythmes d'entretien ne se voient pas dans son classeur : les changer n'en réécrit aucun.
    parts = {a.id: [{k: v for k, v in vars(a).items() if k not in HORS_CLASSEUR}] for a in inv.appareils}
    utiles = {a.id: set(a.tags) for a in inv.appareils}
    gabarits = {a.id: set() for a in inv.appareils}
    for genre in ("etages", "racks", "tiroirs", "contenants", "boites", "objets_poses", "tubes"):
        for o in getattr(inv, genre):
            hote = hotes.get(o.boite) if genre == "tubes" else o.appareil
            if hote in parts:
                # Ce qui est apparu depuis et ne sert pas encore ne fait réécrire aucun classeur.
                parts[hote].append({k: v for k, v in vars(o).items() if v or k not in APPARUS})
                utiles[hote].update(o.tags)
                if genre in ("racks", "boites"):
                    gabarits[hote].add(o.gabarit)
    res = {}
    for ident_app, morceaux in parts.items():
        reglages = [inv.gabarits_racks.get(g) or inv.gabarits_boites.get(g) for g in sorted(gabarits[ident_app])]
        texte = json.dumps([communs, morceaux, reglages, [(n, tags.get(n)) for n in sorted(utiles[ident_app])]],
                           ensure_ascii=False, sort_keys=True, default=str)
        res[ident_app] = f"{DESSIN}-" + hashlib.sha256(texte.encode("utf-8")).hexdigest()[:32]
    return res


def a_redessiner(registre):
    """Un classeur d'appareil a encore l'allure d'une version précédente."""
    return any(est_appareil(r) and not f["contenu"].startswith(f"{DESSIN}-") for r, f in (registre or {}).items())


def fiche(chemin, revision, octets, contenu):
    return dict(chemin=chemin, revision=revision, empreinte=hashlib.sha256(octets).hexdigest(), contenu=contenu)


def repere(chemin):
    s = os.stat(chemin)
    return s.st_mtime_ns, s.st_size, s.st_ino


def lire_registre(details):
    """Registre de Détails.xlsx, ou None pour un inventaire d'avant la disposition par appareil."""
    try:
        marque = repere(details)
    except OSError:
        return None
    cle = str(details)
    with _verrou:
        connu = _registres.get(cle)
    if connu and connu[0] == marque:
        return connu[1]
    try:
        lignes = classeur_rapide.lignes_d_un_onglet(lire_octets(details)[1], ONGLETS["fichiers"])
    except Exception:
        return None     # classeur illisible : la lecture complète dira pourquoi
    registre = None if lignes is None else registre_depuis_lignes(lignes)
    with _verrou:
        _registres[cle] = (marque, registre)
        while len(_registres) > 16:
            _registres.pop(next(iter(_registres)))
    return registre


def registre_depuis_lignes(lignes):
    registre = {}
    for ligne in lignes:
        nom_role, chemin, revision, empreinte, contenu = (list(ligne) + [None] * 5)[:5]
        if not nom_role:
            continue
        chemin = str(chemin or "")
        morceaux = chemin.split("/")
        if (not chemin.endswith(".xlsx") or "\\" in chemin or len(morceaux) > 2
                or any(m in ("", ".", "..") for m in morceaux)):
            raise Erreur("FICHIERS_INVALIDES", "Le registre des fichiers de Détails.xlsx est illisible.")
        registre[str(nom_role)] = dict(chemin=chemin, revision=int(revision or 0), empreinte=str(empreinte or ""),
                                       contenu=str(contenu or ""))
    return registre


def racine_equipe(inventaire, dossier, registre, noms_accueil, noms_sous_dossier):
    """Dossier qui contient les pièces : celui du logiciel (`dossier`), ou son parent quand le logiciel est à part."""
    inventaire, dossier = Path(inventaire), Path(dossier)
    a_part = dossier != inventaire or plat(dossier.name) in {plat(n) for n in noms_sous_dossier}
    for base in ((dossier.parent, dossier) if a_part else (dossier, dossier.parent)):
        if any(est_appareil(r) and (base / f["chemin"]).exists() for r, f in registre.items()):
            return base
    for base in (dossier, dossier.parent):
        if any((base / n).exists() for n in noms_accueil):
            return base
    return dossier.parent if a_part else dossier


def _identite(chemin):
    """(inventaire, appareil) inscrits dans un classeur, ou None."""
    try:
        marque = repere(chemin)
        connu = _identites.get(str(chemin))
        if not connu or connu[0] != marque:
            lignes = classeur_rapide.lignes_d_un_onglet(Path(chemin).read_bytes(), ONGLETS["technique"]) or []
            t = {str(l[0]): l[1] for l in lignes if len(l) > 1 and l[0]}
            connu = _identites[str(chemin)] = (marque, (str(t.get("inventaire_id") or ""), str(t.get("appareil_id") or "")))
        return connu[1]
    except Exception:
        return None


def retrouver(racine, registre, manquants, inventaire_id=None):
    """Fichiers renommés ou déplacés par l'équipe : {rôle: chemin}, reconnus à l'identifiant écrit dedans."""
    attendus = {plat(f["chemin"]) for f in registre.values()}
    trouves, candidats = {}, []
    try:
        dossiers = [Path(racine)] + [Path(e.path) for e in os.scandir(racine)
                                     if e.is_dir(follow_symlinks=False) and _sans_accent(e.name) not in RESERVES
                                     and not e.name.startswith(".")]
        for d in dossiers[:200]:
            for e in os.scandir(d):
                if e.name.lower().endswith(".xlsx") and not e.name.startswith(("~$", ".")) and e.is_file(follow_symlinks=False):
                    relatif = plat(Path(e.path).relative_to(racine).as_posix())
                    if relatif not in attendus:
                        candidats.append(Path(e.path))
    except OSError:
        pass
    for chemin in candidats[:500]:
        lu = _identite(chemin)
        if lu and lu[1] and role(lu[1]) in manquants and (inventaire_id is None or lu[0] == inventaire_id):
            trouves.setdefault(role(lu[1]), chemin)
    return trouves


def localiser(racine, registre):
    """{rôle: chemin sur le disque} des classeurs d'appareil ; un absent garde son chemin attendu."""
    racine, res = Path(racine), {}

    def contenu(piece):
        try:
            return {plat(n): n for n in os.listdir(racine / piece)}
        except OSError:
            return {}
    pieces = list(dict.fromkeys(f["chemin"].split("/")[0] for r, f in registre.items() if est_appareil(r)))
    contenus = dict(zip(pieces, ensemble(contenu, pieces)))
    for nom_role, f in registre.items():
        if not est_appareil(nom_role):
            continue
        piece, fichier = f["chemin"].split("/")
        reel = contenus[piece].get(plat(fichier))
        res[nom_role] = racine / piece / (reel or fichier)
        if not reel:
            res[nom_role] = None
    manquants = {r for r, c in res.items() if c is None}
    if manquants:
        trouves = retrouver(racine, registre, manquants)
        for r in manquants:
            res[r] = trouves.get(r) or racine / registre[r]["chemin"]
    return res
