"""Fichier d'un lecteur de rack (tubes à code 2D) : le lire, le comparer à la boîte, puis tout enregistrer d'un coup.

Les lecteurs (Micronic, Thermo VisionMate, Ziath, FluidX…) écrivent presque tous « position ; code » ligne par ligne,
parfois une grille, avec un mot pour les places vides et un autre pour les codes illisibles.
"""

import csv
import io
import re

from . import metier
from .erreurs import Erreur
from .horloge import aujourdhui
from .lecture import normaliser

VIDES = {"", "notube", "empty", "vide", "none", "null", "nan", "notubefound", "aucuntube", "leer", "0000000000"}
ILLISIBLES = {"noread", "nocode", "error", "unreadable", "illisible", "readerror", "decodeerror", "?", "??????????", "failed"}
ENTETES_POSITION = {"position", "pos", "well", "puits", "tubeposition", "wellposition", "location", "place", "cell"}
ENTETES_CODE = {"code", "barcode", "tubeid", "tubecode", "tubebarcode", "2dcode", "2dbarcode", "codebarres", "id", "decodedid", "datamatrix"}
_PLACE = re.compile(r"([A-Z]|A[A-F])[ -]?0{0,2}([1-9]\d?)", re.I)      # A1, A01… AF48 ; « FR0001 » est un code
MAX_LIGNES = 2000


def _cle(x):
    return re.sub(r"[^a-z0-9?]", "", normaliser(x))


def _etat(code):
    c = _cle(code)
    return "vide" if c in VIDES else "illisible" if c in ILLISIBLES else "lu"


def _texte(nom, contenu):
    if isinstance(contenu, str):
        return contenu
    if contenu[:2] == b"PK":
        from openpyxl import load_workbook
        try:
            ws = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True).worksheets[0]
            return "\n".join("\t".join("" if v is None else str(v).strip() for v in l) for l in ws.iter_rows(values_only=True, max_row=MAX_LIGNES))
        except Exception:
            raise Erreur("FICHIERS_INVALIDES", "Ce fichier Excel n'a pas pu être lu.") from None
    for codage in (("utf-16",) if contenu[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252")):
        try:
            return contenu.decode(codage)
        except UnicodeError:
            pass
    raise Erreur("FICHIERS_INVALIDES", "Ce fichier n'est pas un texte lisible.")


def lire(nom, contenu):
    """→ [(position ou "", code, état)] : « lu », « vide » ou « illisible ». Sans aucune position, l'ordre des lignes compte."""
    lignes = [l.strip(" \r\n") for l in _texte(nom, contenu).splitlines()][:MAX_LIGNES]      # une tabulation de tête compte : case vide
    lignes = [l for l in lignes if l]
    if not lignes:
        raise Erreur("USAGE", "Ce fichier est vide.")
    separateur = max(";\t,|", key=lambda s: sum(s in l for l in lignes))
    cellules = [[c.strip() for c in l] for l in csv.reader(lignes, delimiter=separateur)]
    # Une ligne d'en-têtes nomme les colonnes ; sinon la position se reconnaît à sa forme (A1, B12).
    col_place = col_code = None
    for i, l in enumerate(cellules[:30]):
        noms = [_cle(c) for c in l]
        p = next((j for j, n in enumerate(noms) if n in ENTETES_POSITION), None)
        c = next((j for j, n in enumerate(noms) if n in ENTETES_CODE and j != p), None)
        if c is not None and (p is not None or len(l) == 1):
            col_place, col_code, cellules = p, c, cellules[i + 1:]
            break
    lus = []
    for l in cellules:
        if col_code is not None:
            if len(l) > col_code or (col_place is not None and len(l) > col_place):
                lus.append((l[col_place] if col_place is not None else "", l[col_code] if len(l) > col_code else ""))
            continue
        pleines = [c for c in l if c]
        j = next((j for j, c in enumerate(l) if len(l) > 1 and _PLACE.fullmatch(c)), None)
        if j is not None:
            lus.append((l[j], next((c for c in l[j + 1:] + l[:j] if c), "")))
        elif len(l) == 2 and re.fullmatch(r"\d{1,3}", l[0]):       # places numérotées 1, 2, 3…
            lus.append((l[0], l[1]))
        elif len(pleines) == 1 and " " not in pleines[0]:
            lus.append(("", pleines[0]))
    larges = [l for l in cellules if len(l) > 3]
    if not any(p for p, _c in lus) and len(larges) > 1:
        # Une grille. Les lettres écrites devant les rangées font foi ; sinon la première rangée est A.
        corps = [(l[0], l[1:]) for l in cellules if re.fullmatch(r"[A-Z]|A[A-F]", l[0], re.I)]
        if not corps:
            debut = cellules.index(larges[0])
            numeros = [c for c in larges[0] if c]
            debut += bool(numeros) and numeros == [str(n + 1) for n in range(len(numeros))]      # la ligne 1, 2, 3…
            corps = [(_lettre(i), l) for i, l in enumerate(cellules[debut:])]
        lus = [(f"{lettre}{j + 1}", c) for lettre, l in corps for j, c in enumerate(l)]
    lus = [(p.upper().replace(" ", "").replace("-", ""), " ".join(c.split()), _etat(c)) for p, c in lus]
    if any(p for p, _c, _e in lus):
        lus = [x for x in lus if x[0]]
    if not any(e == "lu" for _p, _c, e in lus):
        raise Erreur("USAGE", "Aucun code-barres trouvé dans ce fichier. Il faut une ligne par tube : sa position puis son code.")
    return lus


def _lettre(i):
    return chr(65 + i) if i < 26 else chr(64 + i // 26) + chr(65 + i % 26)


def _placer(inv, boite, lus):
    """Chaque lecture reçoit sa place (ligne, colonne) dans la boîte."""
    places = metier.positions_boite(inv, boite)
    if not places:
        raise Erreur("USAGE", "Cette boîte n'a pas de places numérotées : un scan de rack ne peut pas s'y ranger.")
    presents = {(t.ligne, t.colonne) for t in inv.tubes if t.boite == boite.id and t.statut in metier.STATUTS_PRESENTS}
    ordre = [p for p in places if p in presents] or places
    connues, resultat, vues = set(places), [], set()
    for n, (position, code, etat) in enumerate(lus):
        if position:
            m = _PLACE.fullmatch(position)
            if m:
                rang = 0
                for lettre in m[1].upper():
                    rang = rang * 26 + ord(lettre) - 64
                place = (rang, int(m[2]))
            else:
                place = metier.lire_position(inv, boite, position)
            if place not in connues:
                if etat == "vide":
                    continue            # un lecteur de 96 places lit aussi à côté d'une boîte plus petite
                raise Erreur("USAGE", f"La position « {position} » n'existe pas dans cette boîte. Vérifiez que c'est le bon fichier.")
        elif n < len(ordre):
            place = ordre[n]
        else:
            raise Erreur("USAGE", f"Ce fichier contient {len(lus)} codes pour {len(ordre)} places.")
        if place in vues:
            raise Erreur("USAGE", f"La position « {metier.texte_position(inv, boite.gabarit, *place, boite)} » apparaît deux fois dans ce fichier.")
        vues.add(place)
        resultat.append((place, code, etat))
    codes = [c.casefold() for _p, c, e in resultat if e == "lu"]
    double = next((c for c in codes if codes.count(c) > 1), None)
    if double:
        raise Erreur("USAGE", f"Le code « {double} » apparaît deux fois dans ce fichier.")
    return resultat


def comparer(inv, ref_boite, lus):
    """Ce que le scan change : une ligne par place concernée. constat : ok, associe, deplace, arrive, nouveau, illisible, manque."""
    boite = metier.trouver_boite(inv, ref_boite)
    places = _placer(inv, boite, [(str(x.get("position") or ""), str(x.get("code") or ""), x.get("etat") or _etat(x.get("code")))
                                  if isinstance(x, dict) else tuple(x) for x in lus])
    ici = {(t.ligne, t.colonne): t for t in inv.tubes if t.boite == boite.id and t.statut in metier.STATUTS_PRESENTS}
    par_code = {t.code.casefold(): t for t in inv.tubes if t.code}
    lignes, retrouves = [], set()
    for place, code, etat in places:
        t, connu = ici.get(place), par_code.get(code.casefold()) if etat == "lu" else None
        if etat == "vide":
            continue
        if etat == "illisible":
            constat, sujet = "illisible", t
        elif connu is not None:
            sujet = connu
            constat = ("ok" if connu is t else "deplace" if connu.boite == boite.id and connu.statut in metier.STATUTS_PRESENTS else "arrive")
        elif metier.porteur_du_code(inv, code):
            raise Erreur("USAGE", f"Le code « {code} » est celui d'une boîte, pas d'un tube.")
        elif t is not None and not t.code:
            constat, sujet = "associe", t
        else:
            constat, sujet = "nouveau", None
        if sujet is not None:
            retrouves.add(sujet.id)
        lignes.append(dict(place=place, constat=constat, code=code if etat == "lu" else "", tube=sujet.id if sujet else "", nom=sujet.nom if sujet else ""))
    lues = {p for p, _c, _e in places}
    for place, t in sorted(ici.items()):
        # Une place absente du fichier n'a pas été lue : on n'en dit rien, sauf si le fichier décrit toute la boîte.
        if t.id not in retrouves and (place in lues or len(lues) >= len(ici)):
            pret = metier.emprunt_actif(inv, t.id)
            lignes.append(dict(place=place, constat="sorti" if t.statut == "sorti" or pret else "manque", code=t.code, tube=t.id, nom=t.nom))
    for l in lignes:
        l["position"] = metier.texte_position(inv, boite.gabarit, *l["place"], boite)
    compte = {}
    for l in lignes:
        compte[l["constat"]] = compte.get(l["constat"], 0) + 1
    return dict(boite=boite.id, nom=boite.contenu, lignes=[{k: v for k, v in l.items() if k != "place"} for l in lignes], compte=compte,
                _places={id(l): l["place"] for l in lignes}, _lignes=lignes)


def previsualiser(inv, ref_boite, nom, contenu):
    lus = lire(nom, contenu)
    vu = comparer(inv, ref_boite, lus)
    return dict({k: v for k, v in vu.items() if not k.startswith("_")},
                lectures=[dict(position=p, code=c, etat=e) for p, c, e in lus])


def ranger(inv, ref_boite, lectures, auteur, manquants="perdu"):
    """Met la boîte d'accord avec le scan, en une fois ; compte comme un contrôle de la boîte."""
    if not isinstance(lectures, list) or not lectures:
        raise Erreur("USAGE", "Indiquez les lectures du scan : [{position, code}].")
    if manquants not in ("perdu", "laisser"):
        raise Erreur("USAGE", "manquants doit valoir « perdu » ou « laisser ».")
    boite = metier.trouver_boite(inv, ref_boite)
    vu = comparer(inv, boite.id, lectures)
    lignes, reste = vu["_lignes"], []
    for l in lignes:
        if l["constat"] == "manque" and manquants == "perdu":
            metier.modifier_tube(inv, l["tube"], statut="perdu")
    # Les tubes qui bougent quittent d'abord leur place : deux tubes échangés ne se gênent pas.
    mobiles = [(l, metier.trouver_tube(inv, l["tube"])) for l in lignes if l["constat"] in ("deplace", "arrive")]
    arrivees = {l["place"] for l in lignes if l["constat"] in ("deplace", "arrive", "nouveau")}
    for l, t in mobiles:
        pret = metier.emprunt_actif(inv, t.id)
        if pret:
            pret["rendu_le"] = aujourdhui()
        t.boite, t.ligne, t.colonne, t.statut = boite.id, None, None, "present"
    for t in inv.tubes:
        if t.boite == boite.id and t.statut in metier.STATUTS_PRESENTS and (t.ligne, t.colonne) in arrivees:
            reste.append(t.nom)
    if reste:
        raise Erreur("PLACE_OCCUPEE", f"Des tubes notés à d'autres places gênent : {', '.join(reste[:5])}. Choisissez de noter les manquants comme perdus.")
    for l, t in mobiles:
        t.ligne, t.colonne = l["place"]
    for l in lignes:
        if l["constat"] == "nouveau":
            t = metier.ajouter_tubes(inv, boite.id, [l["code"]], l["position"])[0]
            t.code = metier.code_externe(inv, l["code"], t.id)
        elif l["constat"] == "associe":
            metier.modifier_tube(inv, l["tube"], code=l["code"])
        elif l["constat"] == "ok" and metier.trouver_tube(inv, l["tube"]).statut == "sorti":
            metier.modifier_tube(inv, l["tube"], statut="present")
    boite.detaillee = True
    boite.verifiee_le, boite.verifiee_par = aujourdhui(), str(auteur or "").strip()
    boite.constat = "ecarts" if any(l["constat"] in ("deplace", "arrive", "nouveau", "manque") for l in lignes) else "conforme"
    return dict(boite=boite.id, compte=vu["compte"])
