"""J8 : reprise d'un ancien classeur de plans (« -80°C PLANS.xlsx », cahier § 22).

Le fichier d'origine n'est jamais modifié : il est lu en mémoire, puis un
nouvel inventaire (un classeur par appareil) est écrit dans un dossier vide.

Lecture par repérage des en-têtes, sans dépendre des positions exactes :
- « Colonne n » ou « Rack métallique n » en ligne d'en-tête → rack n ;
- « Boîte n » ou « Position n » juste dessous → place n (une case = une boîte) ;
- « ETAGE n … » en première colonne → étage n (le reste du texte donne des tags) ;
- « Rack n » ou « Etage n Rack » en libellé de ligne → tiroir n ;
- « Rack n » répété en colonnes (onglet ALASKA 02_2025) → rack n, une ligne par tiroir.

Une case qui décrit un tiroir entier est découpée (« / », grands espaces,
retours à la ligne, « ×N ») en boîtes placées 1, 2, 3… et marquées
« à vérifier ». Quand plusieurs onglets décrivent le même tiroir, le plus
récent l'emporte (« new » > année dans le nom > sans date), et à date égale
le plus détaillé. Tout ce qui est écarté ou douteux va dans « À vérifier ».
"""

import io
import re
import unicodedata
import uuid
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from modeles.generateur import catalogue, ecriture
from modeles.generateur.demos import Fabrique
from modeles.generateur.modele import Etage, Inventaire

from .erreurs import Erreur

PLACES_PAR_DEFAUT = 5

# Prénoms reconnus dans les textes (sans accents, minuscules). Liste courante, à compléter si besoin.
PRENOMS = set("""
adele adrien agathe agnes alain alexandra alexandre alexis alice aline amandine amelie anais andre anne
annie antoine arnaud arthur aurelie baptiste benjamin benoit bernard camille carole caroline catherine
cecile celine charlene charles charlotte chloe christine christophe claire clara claude clement
clemence corentin coralie damien daniel david delphine denis diane dominique eleonore elisa elise
elodie elsa emilie emma emmanuel eric estelle etienne eva fabien fabienne fanny felix flavie florence
florent florian francois frederic gabriel gaelle gaetan genevieve guillaume helene henri hugo ines
isabelle jacques jean jeanne jerome jessica julie julien juliette justine karine kevin laetitia laura
laure laurence laurent lea lea liz lisa lola louis louise lucas lucie ludovic luc maelle mailys manon
marc margaux marie marine marion martin mathieu mathilde matthieu maxime melanie michel morgane
nadia nathalie nicolas noemie oceane olivier pascal patrick paul pauline perrine philippe pierre
quentin raphael remi romain sabrine samuel sandrine sarah sebastien simon sophie stephane sylvain
sylvie thelma theo thibault thomas valentin valerie vincent virginie xavier yann yoann zoe
""".split())

VIDES = {"rien", "vide", "libre", "-", "—", "?"}
INCONNUS = {"x"}


# --- Texte ------------------------------------------------------------------------------

def plat(s):
    """Minuscules sans accents, même longueur que le texte d'origine."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in str(s)).lower()


def propre(s):
    return re.sub(r"\s+", " ", str(s)).strip(" ,;/\t\n")


def vide(s):
    return not re.search(r"[0-9A-Za-zÀ-ÿ]", s or "")


RE_COLONNE = re.compile(r"^(?:colonne|rack\s*metal+i?que)\s*(\d+)\s*[-–:]?\s*(.*)$")
RE_PLACE = re.compile(r"^(?:boite|position|place)\s*(\d+)$")
RE_RACK = re.compile(r"^rack\s*(\d+)\s*[-–:]?\s*(.*)$")
RE_ETAGE = re.compile(r"^etage\s*(\d+)\b\s*(.*)$", re.S)
RE_TIROIR = re.compile(r"^(?:etage\s*(\d+)\s*rack|rack\s*(\d+))$")
RE_PORTEE = re.compile(r"^racks?\s*(\d+)\s*(?:a|à|-)?\s*(\d+)?$")
RE_INITIALES = re.compile(r"^\(?\s*([A-Z]{2,3}(?:\s*/\s*[A-Z]{2,3})*)\s*\)?$")


def _suffixe(texte_orig, m, groupe):
    """Fin du libellé, en gardant les grands espaces qui séparent plusieurs étiquettes."""
    return texte_orig[m.start(groupe):m.end(groupe)].strip(" -–:\t\n") if m.group(groupe) else ""


def recence(titre):
    t = plat(titre)
    if re.search(r"\bnew\b|nouveau", t):
        return 3000
    m = re.search(r"(20\d\d)", t)
    return int(m.group(1)) if m else 0


# --- Découpage d'une case « tiroir » en boîtes --------------------------------------------

def _couper_barres(ligne):
    """Coupe sur « / » hors parenthèses, sauf entre deux chiffres (AAV2/6) et dans les unités (mg/ml)."""
    morceaux, courant, prof = [], "", 0
    for i, c in enumerate(ligne):
        prof += (c == "(") - (c == ")")
        if c == "/" and prof <= 0:
            avant, apres = ligne[:i], ligne[i + 1:]
            if re.search(r"\d$", avant) and re.match(r"\d", apres):
                courant += c
                continue
            if re.search(r"(?i)\b[mµun]?g$", avant) and re.match(r"(?i)[mµu]?l\b", apres):
                courant += c
                continue
            morceaux.append(courant)
            courant = ""
        else:
            courant += c
    morceaux.append(courant)
    return morceaux


def plusieurs_boites(texte):
    """Vrai si « / » sépare vraiment des boîtes (pas « AAV2/6 » ni « 1 mg/ml »)."""
    return "/" in str(texte) and len([m for m in _couper_barres(str(texte)) if not vide(m)]) > 1


def decouper(texte):
    """[(contenu ou None pour une place notée vide, remarque)] dans l'ordre des places."""
    lignes = [l for l in str(texte).splitlines() if l.strip()]
    rubrique = ""
    if len(lignes) > 1 and lignes[0].strip().upper() == lignes[0].strip() and not re.search(r"\d", lignes[0]):
        rubrique = propre(lignes.pop(0))
    morceaux = []
    if len(lignes) > 1:  # une boîte par ligne : ne pas couper davantage
        morceaux = lignes
    else:
        for ligne in lignes:
            for m in _couper_barres(ligne):
                morceaux += re.split(r"\s{3,}", m)
    res = []
    for m in morceaux:
        m = propre(m)
        if vide(m):
            continue
        if plat(m) in VIDES or plat(m) in INCONNUS:
            res.append((None, ""))
            continue
        fois = re.match(r"^(.*?)\s*[*×]\s*(\d{1,2})$", m)
        n, nom = (int(fois.group(2)), propre(fois.group(1))) if fois else (1, m)
        res += [(nom, f"Rubrique : {rubrique}" if rubrique else "")] * max(n, 1)
    return res


# --- Tags -------------------------------------------------------------------------------------

def _mot_nom(t):
    return re.fullmatch(r"[A-ZÀ-Þ][a-zà-ÿ]+|[A-Z]\.?", t) is not None


def personnes(texte):
    """Mentions de personnes : [(prénom, nom ou '')] et initiales [« FM »]."""
    jetons = re.findall(r"[A-Za-zÀ-ÿ][\wÀ-ÿ'.&-]*", str(texte))
    res = []
    for i, j in enumerate(jetons):
        if plat(j) in PRENOMS and (j[0].isupper()):
            nom = jetons[i + 1] if i + 1 < len(jetons) and _mot_nom(jetons[i + 1]) \
                and plat(jetons[i + 1]) not in PRENOMS else ""
            res.append((j.capitalize() if j.isupper() else j, nom.rstrip(".")))
    return res, re.findall(r"\(([A-Z]{2,3})\)", str(texte))


def libelles(texte):
    """Analyse un libellé d'étage, de rack ou une note : [(nom, catégorie, portée racks ou None)]."""
    parts = [propre(p) for p in re.split(r"\s{2,}|\s\+\s|\+|\n", str(texte)) if not vide(p)]
    res, en_attente = [], []
    for p in parts:
        m = RE_PORTEE.match(plat(p))
        if m:
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            res += [(n, c, range(a, b + 1)) for n, c in en_attente]
            en_attente = []
            continue
        en_attente += _classer(p)
    return res + [(n, c, None) for n, c in en_attente]


def _classer(p):
    q = plat(p)
    if q in VIDES or q in ("divers", "autres"):
        return []
    m = RE_INITIALES.match(p)
    if m and ("(" in p or "/" in p):  # « (LG) », « FM/MD » ; « EV » seul est un nom d'équipe
        return [(i.strip(), "Personne") for i in m.group(1).split("/")]
    p = p.strip("() ")
    q = plat(p)
    if q in VIDES or q in ("divers", "autres") or vide(p):
        return []
    if re.match(r"^stocks?\s", q) or re.search(r"\bteam\b|equipe", q):
        return [(p, "Équipe")]
    if re.match(r"^axe\s", q):
        return [(p, "Projet")]
    mentions, _ = personnes(p)
    if mentions and len(p.split()) <= 2:
        return [(" ".join(x for x in mentions[0] if x), "Personne")]
    return [(re.sub(r"\s*/\s*", " / ", p), "Équipe")]


# --- Lecture d'un onglet ---------------------------------------------------------------------

def _grille(ws):
    g, debut = {}, {}
    for ligne in ws.iter_rows():
        for c in ligne:
            if c.value not in (None, ""):
                g[c.row, c.column] = str(c.value)
    for plage in ws.merged_cells.ranges:
        v = g.get((plage.min_row, plage.min_col))
        for r in range(plage.min_row, plage.max_row + 1):
            for col in range(plage.min_col, plage.max_col + 1):
                if v is not None:
                    g[r, col] = v
                debut[r, col] = (plage.min_row, plage.max_row)
    return g, debut


def _cellule(r, c):
    from openpyxl.utils import get_column_letter
    return f"{get_column_letter(c)}{r}"


class Lecteur:
    def __init__(self, appareils_connus):
        self.connus = {plat(n): n for n in appareils_connus}
        self.enregistrements = []  # boîtes ou tiroirs lus
        self.libelles = []         # tags à poser sur étage / rack / tiroir
        self.formes = defaultdict(lambda: dict(racks=0, tiroirs=0, places=0))  # (app, étage) → tailles
        self.places_app = defaultdict(int)
        self.remarques = []        # (gravité, onglet, cellule, problème, valeur, proposition)

    def appareil_du_titre(self, titre, g):
        for mot in re.findall(r"[A-Za-zÀ-ÿ]+", titre):
            if plat(mot) in self.connus:
                return self.connus[plat(mot)]
        for v in g.values():
            m = re.search(r"cong[ée]lateur.*-\s*([A-Za-z]+)\s*$", v, re.I)
            if m and plat(m.group(1)) in self.connus:
                return self.connus[plat(m.group(1))]
        return None

    def lire(self, ws):
        g, debut = _grille(ws)
        titre, rec = ws.title, recence(ws.title)
        app = self.appareil_du_titre(titre, g)
        lignes = sorted({r for r, _ in g})
        racks_col, places_col, mode = {}, {}, None
        etage, tiroir_auto, entete, etiquettes_bloc = None, 0, 0, []
        vus = set()

        def noter(niveau, a, e, rk, ti, pl, texte, cel):
            self.enregistrements.append(dict(niveau=niveau, app=a, etage=e, rack=rk, tiroir=ti, place=pl,
                                             texte=texte, onglet=titre, cellule=cel, recence=rec,
                                             etiquettes=list(etiquettes_bloc)))

        for r in lignes:
            cases = {c: v for (rr, c), v in g.items() if rr == r}
            plats = {c: plat(v).strip() for c, v in cases.items()}
            colonnes = {c: RE_COLONNE.match(p) for c, p in plats.items() if RE_COLONNE.match(p)}
            rangs = {c: RE_RACK.match(p) for c, p in plats.items() if c > 1 and RE_RACK.match(p)}
            places = {c: int(RE_PLACE.match(p).group(1)) for c, p in plats.items() if RE_PLACE.match(p)}

            if len(colonnes) >= 2 or len({m.group(1) for m in rangs.values()}) >= 2:
                # Nouvelle ligne d'en-tête de racks.
                entetes = colonnes if len(colonnes) >= 2 else rangs
                mode = "colonnes" if entetes is colonnes else "rangs"
                numeros = sorted({int(m.group(1)) for m in entetes.values()})
                renum = {n: i for i, n in enumerate(numeros, start=1)}
                if numeros != list(range(1, len(numeros) + 1)):
                    self.remarques.append(("info", titre, _cellule(r, min(entetes)),
                                           f"Racks numérotés {numeros} : lus comme 1 à {len(numeros)}.",
                                           ", ".join(map(str, numeros)), "Vérifier la correspondance des racks."))
                racks_col = {c: renum[int(m.group(1))] for c, m in entetes.items()}
                places_col, tiroir_auto, entete, etage = {}, 0, r, None
                etiquettes_bloc = []
                for c, v in cases.items():
                    if c in entetes:
                        suffixe = _suffixe(v, entetes[c], 2)
                        if suffixe and (r, racks_col[c], suffixe) not in vus:
                            vus.add((r, racks_col[c], suffixe))
                            for nom, cat, _ in libelles(suffixe):
                                self.libelles.append(dict(app=None, etage=None, rack=racks_col[c], tiroir=None,
                                                          nom=nom, categorie=cat, onglet=titre, bloc=r))
                    elif c < min(entetes):
                        if plat(v) in self.connus:
                            app = self.connus[plat(v)]
                        elif not RE_ETAGE.match(plats[c]) and v not in etiquettes_bloc:
                            etiquettes_bloc.append(v)
                if mode == "rangs" and 1 in cases and RE_ETAGE.match(plats[1]):
                    etage = self._etage(app, cases[1], titre, r, vus)
                    self._bloc(app, etage, etiquettes_bloc, titre)
                continue
            if len(places) >= 2 and racks_col:
                places_col = places
                continue
            if not racks_col or app is None:
                continue

            # Ligne de données.
            if 1 in cases and RE_ETAGE.match(plats[1]):
                nouvel = self._etage(app, cases[1], titre, r, vus)
                if nouvel != etage:
                    etage = nouvel
                    self._bloc(app, etage, etiquettes_bloc, titre)
            if etage is None:
                continue
            forme = self.formes[app, etage]
            forme["racks"] = max(forme["racks"], max(racks_col.values()))
            if places_col:
                forme["places"] = max(forme["places"], max(places_col.values()))
                self.places_app[app] = max(self.places_app[app], max(places_col.values()))
            contenu = {c: v for c, v in cases.items() if c > 1 and not RE_ETAGE.match(plats[c])
                       and not RE_TIROIR.match(plats[c]) and not vide(v)}

            if mode == "rangs":
                dans = {c: v for c, v in contenu.items() if c in racks_col}
                if dans and all(re.match(r"^stocks?\s", plats[c]) for c in dans):
                    for c, v in dans.items():
                        for nom, cat, _ in libelles(v):
                            self.libelles.append(dict(app=app, etage=etage, rack=racks_col[c], tiroir=None,
                                                      nom=nom, categorie=cat, onglet=titre))
                    continue
                tiroir_auto += 1
                tiroir = tiroir_auto
                ligne_debut = None
            else:
                tiroir, ligne_debut = None, None
                for c in sorted(cases):
                    m = RE_TIROIR.match(plats[c]) if c > 1 else None
                    if m:
                        tiroir = int(m.group(1) or m.group(2))
                        ligne_debut = debut.get((r, c), (r, r))
                        break
            if tiroir is not None:
                forme["tiroirs"] = max(forme["tiroirs"], tiroir)
            derniere = max(racks_col) if racks_col else 0
            for c, v in contenu.items():
                cel = _cellule(r, c)
                if c in racks_col and tiroir is not None:
                    rk = racks_col[c]
                    if places_col.get(c):
                        noter("boite", app, etage, rk, tiroir, places_col[c], v, cel)
                    elif ligne_debut and ligne_debut[1] > ligne_debut[0]:
                        pl = r - ligne_debut[0] + 1
                        forme["places"] = max(forme["places"], pl)
                        noter("boite", app, etage, rk, tiroir, pl, v, cel)
                    else:
                        noter("tiroir", app, etage, rk, tiroir, None, v, cel)
                elif c in racks_col and tiroir is None:
                    # Note sous un rack (ex. « Charlène ») : propriétaire du rack.
                    self._note(app, etage, racks_col[c], None, v, titre, cel)
                elif c > derniere and tiroir is not None:
                    # Note à droite du dernier rack : propriétaire du tiroir de ce rack.
                    self._note(app, etage, racks_col[derniere], tiroir, v, titre, cel)
        return self

    def _etage(self, app, texte, titre, r, vus):
        m = RE_ETAGE.match(plat(texte).strip())
        numero = int(m.group(1))
        reste = _suffixe(texte.strip(), m, 2)
        if reste and (app, numero, reste) not in vus:
            vus.add((app, numero, reste))
            for nom, cat, portee in libelles(reste):
                for rk in (portee or [None]):
                    self.libelles.append(dict(app=app, etage=numero, rack=rk, tiroir=None, nom=nom,
                                              categorie=cat, onglet=titre))
        self.formes[app, numero]  # l'étage existe même vide
        return numero

    def _bloc(self, app, etage, etiquettes, titre):
        # Les étiquettes du bloc (« Neuro », « EV ») vont sur ses boîtes : voir noter().
        # Les suffixes d'en-têtes de racks (« Rack 2 - Axe YBX1 ») attendaient leur étage.
        for l in self.libelles:
            if l["app"] is None and l.get("bloc") is not None:
                l["app"], l["etage"] = app, etage
                l.pop("bloc")

    def _note(self, app, etage, rack, tiroir, texte, titre, cel):
        trouves = [(n, c) for n, c, _ in libelles(texte) if c == "Personne"]
        if not trouves:
            self.remarques.append(("info", titre, cel, "Texte hors case ignoré.", texte,
                                   "Le reporter à la main s'il a un sens."))
        for nom, cat in trouves:
            self.libelles.append(dict(app=app, etage=etage, rack=rack, tiroir=tiroir, nom=nom,
                                      categorie=cat, onglet=titre))


def appareils_connus(wb):
    noms = []
    for ws in wb.worksheets:
        for ligne in ws.iter_rows():
            for c in ligne:
                m = re.search(r"cong[ée]lateur.*-\s*([A-Za-z]+)\s*$", str(c.value or ""), re.I)
                if m and m.group(1).upper() not in noms:
                    noms.append(m.group(1).upper())
    return noms


# --- Choix entre onglets ----------------------------------------------------------------------

def choisir(enregistrements):
    """Pour chaque tiroir, garde la version la plus récente (et la plus détaillée à date égale).

    Renvoie (boîtes [(enreg, place)], tiroirs à découper [enreg], écartés [(enreg, raison)]).
    """
    par_tiroir = defaultdict(list)
    for e in enregistrements:
        par_tiroir[e["app"], e["etage"], e["rack"], e["tiroir"]].append(e)
    boites, decoupes, ecartes = [], [], []
    for _cle, es in sorted(par_tiroir.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        fins = [e for e in es if e["niveau"] == "boite"]
        gros = [e for e in es if e["niveau"] == "tiroir"]
        r_fin = max((e["recence"] for e in fins), default=-1)
        r_gros = max((e["recence"] for e in gros), default=-1)
        if fins and r_fin >= r_gros:
            garder = {}
            for e in sorted(fins, key=lambda e: -e["recence"]):
                if e["recence"] < r_gros:
                    ecartes.append((e, "version plus ancienne que l'onglet par rack"))
                elif e["place"] in garder:
                    if plat(propre(e["texte"])) != plat(propre(garder[e["place"]]["texte"])):
                        ecartes.append((e, f"même place décrite dans « {garder[e['place']]['onglet']} »"))
                else:
                    garder[e["place"]] = e
            boites += sorted(garder.values(), key=lambda e: e["place"])
            ecartes += [(e, "décrit boîte par boîte ailleurs") for e in gros
                        if not _meme_contenu(e, garder.values())]
        else:
            gros.sort(key=lambda e: -e["recence"])
            decoupes.append(gros[0])
            ecartes += [(e, f"remplacé par « {gros[0]['onglet']} », plus récent") for e in gros[1:]
                        if plat(propre(e["texte"])) != plat(propre(gros[0]["texte"]))]
            ecartes += [(e, f"remplacé par « {gros[0]['onglet']} », plus récent") for e in fins]
    return boites, decoupes, ecartes


def _meme_contenu(e, fins):
    morceaux = {plat(m) for m, _ in decouper(e["texte"]) if m}
    textes = " ".join(plat(f["texte"]) for f in fins)
    return all(m in textes for m in morceaux)


def analyser_geometrie(source):
    """Repère les ambiguïtés d'un ancien plan sans écrire ni choisir une version."""
    source = Path(source)
    if source.suffix.lower() != ".xlsx":
        raise Erreur("USAGE", "Le plan à analyser doit être un fichier .xlsx.")
    wb = load_workbook(io.BytesIO(source.read_bytes()))
    try:
        lecteur = Lecteur(appareils_connus(wb))
        observations = []

        def signaler(type_, onglet, cellule, detail):
            observations.append(dict(type=type_, onglet=onglet, cellule=cellule, detail=detail))

        etages = defaultdict(list)
        for ws in wb.worksheets:
            lecteur.lire(ws)
            app = lecteur.appareil_du_titre(ws.title, _grille(ws)[0]) or ws.title
            cannes = []
            for ligne in ws:
                for c in ligne:
                    valeur = str(c.value or "").strip()
                    m = re.fullmatch(r"(?:C|canister\s*|canne\s*)(\d+)", valeur, re.I)
                    if m:
                        cannes.append((int(m.group(1)), c.row, c.column, c.coordinate))
                    m = RE_ETAGE.match(plat(valeur))
                    if m and m.group(2).strip():
                        etages[app, int(m.group(1))].append((ws.title, c.coordinate, valeur))
            if not cannes:
                continue
            for numero in (7, 8):
                if not any(n == numero for n, *_ in cannes):
                    signaler("CANNE_ABSENTE", ws.title, "", f"C{numero} non renseigné.")
            for numero, debut, colonne, cellule in cannes:
                fin = min((r for _, r, col, _ in cannes if col == colonne and r > debut),
                          default=ws.max_row + 1)
                positions = defaultdict(list)
                for r in range(debut + 1, fin):
                    c = ws.cell(r, colonne)
                    m = RE_PLACE.fullmatch(plat(str(c.value or "").strip()))
                    if m:
                        positions[int(m.group(1))].append(c.coordinate)
                if not positions:
                    signaler("CANNE_SANS_POSITIONS", ws.title, cellule, f"C{numero} sans position explicite.")
                for place, cellules in positions.items():
                    if len(cellules) > 1:
                        signaler("POSITION_DOUBLE", ws.title, ", ".join(cellules),
                                 f"C{numero} : boîte {place} décrite plusieurs fois.")
        for (app, niveau), descriptions in etages.items():
            if len({plat(v) for _, _, v in descriptions}) > 1:
                for onglet, cellule, valeur in descriptions:
                    signaler("ETAGE_DIFFERENT", onglet, cellule,
                             f"{app} · étage {niveau} : {valeur}. Comparer les descriptions.")
        positions = defaultdict(list)
        for e in lecteur.enregistrements:
            if e["niveau"] == "boite":
                positions[tuple(e[k] for k in ("app", "etage", "rack", "tiroir", "place"))].append(e)
        for adresse, versions in positions.items():
            if len(versions) > 1:
                for e in versions:
                    signaler("POSITION_PARTAGEE", e["onglet"], e["cellule"],
                             f"{adresse} : {len(versions)} descriptions, à rapprocher.")
        return dict(source=source.name, observations=observations,
                    limite="Repérage des libellés explicites uniquement. Aucune géométrie ni couronne déduite.")
    finally:
        wb.close()


# --- Construction de l'inventaire ------------------------------------------------------------

class Personnes:
    """Regroupe les mentions d'une même personne (« Mathilde », « Mathilde P », « Mathilde Periou »)."""

    def __init__(self):
        self.mentions = defaultdict(set)  # prénom plat → {nom}
        self.prenoms = {}
        self.initiales = set()

    def ajouter(self, prenom, nom=""):
        self.mentions[plat(prenom)].add(nom)
        self.prenoms.setdefault(plat(prenom), prenom)

    def canonique(self, prenom, nom=""):
        """Nom du tag pour une mention, ou None si ambigu."""
        p = plat(prenom)
        complets = sorted({n for n in self.mentions[p] if len(n) > 1}, key=len, reverse=True)
        par_initiale = defaultdict(list)
        for n in complets:
            par_initiale[n[0].upper()].append(n)
        if nom:
            choix = par_initiale.get(nom[0].upper())
            return f"{self.prenoms[p]} {choix[0] if choix else nom}"
        if len(par_initiale) > 1:
            return None
        if complets:
            return f"{self.prenoms[p]} {complets[0]}"
        initiales = {n for n in self.mentions[p] if len(n) == 1}
        return f"{self.prenoms[p]} {initiales.pop()}" if len(initiales) == 1 else self.prenoms[p]

    def synonymes(self, canon):
        prenom = canon.split()[0]
        p = plat(prenom)
        res = {prenom} if canon != prenom else set()
        res |= {f"{prenom} {n}" for n in self.mentions[p] if n and f"{prenom} {n}" != canon
                and self.canonique(prenom, n) == canon}
        sigle = "".join(w[0].upper() for w in canon.split()[:2])
        if len(canon.split()) > 1 and len(canon.split()[1]) > 1 and sigle in self.initiales:
            res.add(sigle)
        return sorted(res)

    def pour_initiales(self, sigle):
        for p, noms in self.mentions.items():
            for n in noms:
                if len(n) > 1 and (self.prenoms[p][0] + n[0]).upper() == sigle:
                    return self.canonique(self.prenoms[p], n)
        return sigle


def _gabarit(tiroirs, places):
    exact = [g for g in catalogue.GABARITS_RACKS if g[2] == tiroirs and g[3] == places]
    if exact:
        return exact[0][0], None
    assez = sorted((g for g in catalogue.GABARITS_RACKS if g[2] >= tiroirs and g[3] >= places),
                   key=lambda g: (g[2] * g[3]))
    g = assez[0] if assez else catalogue.GABARITS_RACKS[-1]
    return g[0], {t: places for t in range(1, g[2] + 1)}


def importer(source, nom_inventaire=None, auteur="Import"):
    """Lit l'ancien classeur (jamais modifié) ; renvoie (inventaire, détails, rapport)."""
    source = Path(source)
    wb = load_workbook(io.BytesIO(source.read_bytes()))  # lu en mémoire : l'original reste intact
    connus = appareils_connus(wb)
    lect = Lecteur(connus)
    for ws in wb.worksheets:
        lect.lire(ws)
    if not lect.enregistrements:
        raise Erreur("ERREUR", "Aucun plan reconnu dans ce classeur (en-têtes « ETAGE », « Colonne », « Rack »…).")

    aujourdhui = date.today()
    inv = Inventaire(id=str(uuid.uuid4()), nom=nom_inventaire or "Congélateurs -80 °C",
                     date=aujourdhui, auteur=auteur)
    f = Fabrique(inv)
    a_verifier = []

    def verifier(gravite, onglet, cellule, probleme, valeur="", proposition="", objet=""):
        a_verifier.append(dict(gravite=gravite, fichier=source.name, onglet=onglet, cellule=cellule,
                               objet=objet, probleme=probleme, valeur=valeur, proposition=proposition,
                               detecte_le=aujourdhui, resolu="non"))

    for gravite, onglet, cel, pb, val, prop in lect.remarques:
        verifier(gravite, onglet, cel, pb, val, prop)

    boites, decoupes, ecartes = choisir(lect.enregistrements)

    # Personnes : on rassemble toutes les mentions avant de nommer les tags.
    pers = Personnes()
    for l in lect.libelles:
        if l["categorie"] == "Personne":
            if re.fullmatch(r"[A-Z]{2,3}", l["nom"]):
                pers.initiales.add(l["nom"])
            else:
                mots = l["nom"].split()
                pers.ajouter(mots[0], " ".join(mots[1:]))
    textes = [e["texte"] for e in boites] + [m for e in decoupes for m, _ in decouper(e["texte"]) if m]
    for t in textes:
        mentions, sigles = personnes(t)
        for p, n in mentions:
            pers.ajouter(p, n)
        pers.initiales |= set(sigles)

    tags = {}

    def tag(nom, categorie):
        if categorie == "Personne":
            if re.fullmatch(r"[A-Z]{2,3}", nom):
                nom = pers.pour_initiales(nom)
            else:
                mots = nom.split()
                nom = pers.canonique(mots[0], " ".join(mots[1:])) or mots[0]
        cle = plat(nom)
        if cle not in tags:
            t = f.tag(nom, categorie, "Repris de l'ancien fichier de plans")
            if categorie == "Personne":
                t.synonymes = ", ".join(pers.synonymes(nom))
            tags[cle] = t
        return tags[cle].nom

    def tags_texte(texte, onglet, cellule):
        res = []
        mentions, sigles = personnes(texte)
        for p, n in mentions:
            canon = pers.canonique(p, n)
            if canon is None:
                verifier("info", onglet, cellule, f"« {p} » : plusieurs personnes possibles.", texte,
                         "Ajouter le bon tag Personne à la boîte.")
                continue
            res.append(tag(canon, "Personne"))
        mots = set(re.findall(r"\b[A-Z]{2,3}\b", texte))
        for s in set(sigles) | (mots & pers.initiales):
            res.append(tag(s, "Personne"))
        return list(dict.fromkeys(res))

    # Appareils : formes déduites des plans (provisoires).
    appareils = {}
    for app in sorted({a for a, _ in lect.formes}, key=lambda a: connus.index(a) if a in connus else 99):
        etages = sorted(e for a, e in lect.formes if a == app)
        places = lect.places_app.get(app) or PLACES_PAR_DEFAUT
        tiroirs_defaut = max([lect.formes[app, e]["tiroirs"] for e in etages] + [4])
        racks_defaut = max(lect.formes[app, e]["racks"] for e in etages) or 4
        tiroirs_max = max(lect.formes[app, e]["tiroirs"] or tiroirs_defaut for e in etages)
        gab, _ = _gabarit(tiroirs_max, places)
        a = f.appareil_vertical(app, "-80 °C", [], gabarit=gab,
                                remarques=f"Repris de « {source.name} » le {aujourdhui:%d/%m/%Y}. "
                                          "Dimensions déduites des plans : à confirmer.")
        for numero in range(1, max(etages) + 1):
            forme = lect.formes.get((app, numero), {})
            nracks = forme.get("racks") or racks_defaut
            ntiroirs = forme.get("tiroirs") or tiroirs_defaut
            inv.etages.append(Etage(f.id("ET"), a.id, numero, nracks, "racks"))
            g, places_tiroirs = _gabarit(ntiroirs, places)
            for pos in range(1, nracks + 1):
                f.rack(a, numero, pos, g, places_tiroirs=places_tiroirs)
        appareils[app] = a
        verifier("info", "", "", f"{app} : {len(etages) and max(etages)} étage(s), dimensions déduites des plans "
                 f"({places} places par tiroir{'' if lect.places_app.get(app) else ', valeur par défaut'}).",
                 "", "Comparer avec l'appareil réel puis corriger dans Configuration.")

    def rack_de(app, etage, rack):
        return inv.rack_a(appareils[app].id, etage, rack)

    # Tags d'étage, de rack et de tiroir.
    for l in lect.libelles:
        if l["app"] not in appareils or l["etage"] is None:
            continue
        nom = tag(l["nom"], l["categorie"])
        a = appareils[l["app"]]
        cible = inv.etage(a.id, l["etage"])
        if l["rack"] is not None:
            cible = rack_de(l["app"], l["etage"], l["rack"])
            if cible and l["tiroir"] is not None:
                cible = inv.tiroir(cible.id, l["tiroir"])
        if cible is not None and nom not in cible.tags:
            cible.tags.append(nom)

    occupe = set()
    nb_decoupees = 0

    def poser(e, contenu, place, etat, remarques=""):
        a = appareils[e["app"]]
        rk = rack_de(e["app"], e["etage"], e["rack"])
        ti = inv.tiroir(rk.id, e["tiroir"]) if rk else None
        cle = (a.id, e["etage"], e["rack"], e["tiroir"], place)
        if ti is None or place > ti.places or cle in occupe:
            verifier("attention", e["onglet"], e["cellule"],
                     f"Pas de place pour « {contenu} » en {a.nom}-{e['etage']}-{e['rack']}-{e['tiroir']}.",
                     e["texte"], "Placer cette boîte à la main.")
            return None
        occupe.add(cle)
        etiquettes = [tag(n, c) for lab in e["etiquettes"] for n, c, _ in libelles(lab)]
        return f.boite(a, (e["etage"], e["rack"], e["tiroir"], place), contenu, date_entree=None, etat=etat,
                       tags=list(dict.fromkeys(tags_texte(contenu, e["onglet"], e["cellule"]) + etiquettes)),
                       remarques=remarques or f"Repris de « {e['onglet']} » ({e['cellule']}).")

    for e in boites:
        contenu = propre(e["texte"])
        if plat(contenu) in VIDES:
            continue
        if plat(contenu) in INCONNUS:
            verifier("attention", e["onglet"], e["cellule"],
                     f"Case notée « {contenu} » en {e['app']}-{e['etage']}-{e['rack']}-{e['tiroir']}-{e['place']}.",
                     contenu, "Ouvrir le congélateur : boîte inconnue ou place inutilisable ?")
            continue
        poser(e, contenu, e["place"], "occupee")

    for e in decoupes:
        morceaux = decouper(e["texte"])
        crees = []
        for place, (contenu, remarque) in enumerate(morceaux, start=1):
            if contenu is None:
                continue
            b = poser(e, contenu, place, "a_verifier",
                      (remarque + " · " if remarque else "") + f"Découpé depuis « {e['onglet']} » ({e['cellule']}) : "
                      "place supposée d'après l'ordre du texte.")
            if b:
                crees.append(b)
        if crees:
            nb_decoupees += len(crees)
            verifier("attention", e["onglet"], e["cellule"],
                     f"Case décrivant un tiroir entier, découpée en {len(crees)} boîte(s) : places supposées "
                     f"1 à {len(morceaux)} dans l'ordre du texte." if len(morceaux) > 1 else
                     "Case décrivant un tiroir entier : reprise comme une boîte, place 1 supposée.",
                     propre(e["texte"]), "Vérifier l'ordre réel dans le tiroir puis passer les boîtes à « occupée ».",
                     objet=crees[0].id)

    for e, raison in ecartes:
        verifier("info", e["onglet"], e["cellule"], f"Non repris ({raison}) : "
                 f"{e['app']}-{e['etage']}-{e['rack']}-{e['tiroir']}" + (f"-{e['place']}" if e["place"] else "") + ".",
                 propre(e["texte"]), "Comparer avec la version reprise ; corriger si elle est plus juste.")

    # Les anciens plans lisent les niveaux du haut vers le bas. Le nouvel
    # inventaire garde chaque objet physique, mais reçoit les coordonnées bas-haut.
    from .numerotation import convertir_ancienne_numerotation
    convertir_ancienne_numerotation(inv)

    # Doublons de contenu (même texte à deux adresses).
    vus = defaultdict(list)
    for b in inv.boites:
        vus[plat(b.contenu)].append(b)
    doublons = {k: v for k, v in vus.items() if len(v) > 1}

    t0 = datetime.now().replace(microsecond=0)
    journal = [dict(date=t0, auteur=auteur, origine="import", operation="OP-IMPORT-1", effet=k, objet=b.id,
                    adresse=inv.adresse_boite(b), champ="création", apres=b.contenu)
               for k, b in enumerate(inv.boites, start=1)]
    rapport = dict(
        source=source.name, onglets=[ws.title for ws in wb.worksheets],
        appareils=[dict(nom=a.nom, etages=len([e for e in inv.etages if e.appareil == a.id]),
                        boites=sum(1 for b in inv.boites if b.appareil == a.id)) for a in appareils.values()],
        boites=len(inv.boites), decoupees=nb_decoupees,
        doublons=sum(len(v) for v in doublons.values()), tags=[(t.nom, t.categorie) for t in inv.tags],
        a_verifier=len(a_verifier), ecartes=len(ecartes),
    )
    return inv, dict(a_verifier=a_verifier, journal=journal), rapport


def texte_rapport(r):
    lignes = [f"Import de « {r['source']} » ({len(r['onglets'])} onglets : {', '.join(r['onglets'])})", ""]
    for a in r["appareils"]:
        lignes.append(f"- {a['nom']} : {a['etages']} étage(s), {a['boites']} boîte(s)")
    lignes += ["", f"{r['boites']} boîte(s) créée(s), dont {r['decoupees']} découpée(s) depuis une case de tiroir "
               "(état « à vérifier »).",
               f"{r['doublons']} boîte(s) au contenu identique à une autre (normal pour des séries, à vérifier sinon).",
               f"{r['ecartes']} case(s) d'anciens onglets non reprises (listées dans À vérifier).",
               f"{r['a_verifier']} ligne(s) dans Détails.xlsx › À vérifier.", "",
               f"Tags ({len(r['tags'])}) :"]
    par = defaultdict(list)
    for nom, cat in r["tags"]:
        par[cat].append(nom)
    lignes += [f"- {cat} : {', '.join(noms)}" for cat, noms in par.items()]
    return "\n".join(lignes)


def ecrire(source, dossier, nom_inventaire=None):
    """Crée un nouvel inventaire dans un dossier vide ; renvoie le rapport."""
    dossier = Path(dossier)
    if dossier.exists() and any(dossier.iterdir()):
        raise Erreur("ERREUR", f"Le dossier « {dossier} » n'est pas vide : choisissez un dossier neuf.")
    if Path(source).resolve().parent == dossier.resolve():
        raise Erreur("ERREUR", "Écrivez l'inventaire dans un autre dossier que celui de l'ancien fichier.")
    inv, details, rapport = importer(source, nom_inventaire)
    dossier.mkdir(parents=True, exist_ok=True)
    ecriture.ecrire_inventaire(inv, dossier, **details)
    (dossier / "historique" / "rapport-import.txt").write_text(texte_rapport(rapport), encoding="utf-8")
    return rapport
