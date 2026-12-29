"""Pont entre une boîte de Cryothèque et sa jumelle dans Labguru : comparer, puis synchroniser dans les deux sens.

Le dernier état commun est gardé à côté de l'inventaire (historique/labguru.json) : il dit de quel côté chaque
différence est née. Ce qui n'a changé que d'un côté se propose tout seul ; ce qui a changé des deux côtés se tranche.
Dans toutes les lignes, « ici » veut dire que Cryothèque a raison (on écrit dans Labguru), « la » que Labguru a raison.
"""
import hashlib
import json
import os
import re
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import lecture_rapide, metier, stockage
from .erreurs import Erreur

FICHIER = "labguru.json"
BOITE = "System::Storage::Box"
FICHE_COMMUNE = "Échantillons (Cryothèque)"
COLLECTIONS = ("antibodies", "plasmids", "viruses", "cell_lines", "bacteria", "proteins", "tissues", "materials")
DISPARUS = ("parti_la", "parti_ici")        # la disparition d'un tube se confirme toujours
_MESURE = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*([a-zA-Zµμ]+)\s*")
_UNITES = {"l": ("volume", 6, 1), "ml": ("volume", 7, "1e-3"), "µl": ("volume", 8, "1e-6"),   # numéros de la documentation
           "kg": ("weight", 1, 1000), "g": ("weight", 2, 1), "mg": ("weight", 3, "1e-3"), "µg": ("weight", 4, "1e-6"),
           "ng": ("weight", 5, "1e-9")}
_verrou = threading.Lock()


# --- Liens gardés avec l'inventaire : partagés par l'équipe, sans jeton

def _chemin(dossier):
    return Path(dossier) / "historique" / FICHIER


def lire(dossier):
    try:
        lus = json.loads(_chemin(dossier).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lus = {}
    lus = lus if isinstance(lus, dict) else {}
    return {cle: lus[cle] if isinstance(lus.get(cle), dict) else {} for cle in ("boites", "lieux", "experiences")}


def _garder(dossier, changer):
    """Relit, change et remplace d'un coup : deux personnes qui relient deux boîtes ne s'effacent pas."""
    with _verrou:
        liens = lire(dossier)
        changer(liens)
        chemin = _chemin(dossier)
        chemin.parent.mkdir(exist_ok=True)
        provisoire = chemin.with_name(f".{FICHIER}.{os.getpid()}.tmp")
        provisoire.write_text(json.dumps(liens, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        stockage.remplacer(provisoire, chemin)


def _lien(liens, serveur, boite):
    lien = liens["boites"].get(boite)
    return lien if isinstance(lien, dict) and lien.get("serveur") == serveur and lien.get("id") else None


def noter_experience(dossier, plan, tubes):
    def changer(liens):
        for t in tubes:
            autres = [x for x in liens["experiences"].get(t, []) if x.get("lien") != plan["lien"]]
            liens["experiences"][t] = [*autres, dict(titre=plan["titre"], lien=plan["lien"], date=f"{datetime.now():%Y-%m-%d}")]
    _garder(dossier, changer)


# --- Petites conversions

def _entier(valeur):
    try:
        return int(float(valeur))
    except (TypeError, ValueError, OverflowError):
        return None


def _rang(valeur, colonnes):
    """Labguru donne un rang (« 11 ») ; d'anciennes boîtes, une place (« C3 »)."""
    place = re.fullmatch(r"\s*([A-Za-z])\s?(\d{1,2})\s*", str(valeur or ""))
    return (ord(place[1].upper()) - 65) * (colonnes or 0) + int(place[2]) if place else _entier(valeur)


def _mesure(texte):
    """« 1,5 mL » → ("volume", 0.0015) ; None si Labguru ne saurait pas l'écrire."""
    lu = _MESURE.fullmatch(str(texte or ""))
    unite = _UNITES.get(lu[2].replace("μ", "µ").lower().replace("ug", "µg").replace("ul", "µl")) if lu else None
    return (unite[0], Decimal(lu[1].replace(",", ".")) * Decimal(unite[2])) if unite else None


def _champs_quantite(texte):
    if not str(texte or "").strip():
        return dict(volume="", weight="")
    lu = _MESURE.fullmatch(texte)
    genre, numero, _ = _UNITES[lu[2].replace("μ", "µ").lower().replace("ug", "µg").replace("ul", "µl")]
    return {genre: lu[1].replace(",", "."), f"{genre}_unit_id": numero}


def _meme(champ, a, b):
    if champ == "quantite":
        return (_mesure(a) or str(a or "").strip()) == (_mesure(b) or str(b or "").strip())
    return a == b if champ == "rang" else " ".join(str(a or "").split()) == " ".join(str(b or "").split())


class Boite:
    """Une boîte de l'inventaire et sa grille ; Labguru compte les places de gauche à droite, puis vers le bas."""

    def __init__(self, inv, ref):
        self.inv, self.b = inv, metier.trouver_boite(inv, str(ref or "").strip())
        g = inv.g_boite(self.b.gabarit)
        if g["genre"] != "grille" or not (g.get("lignes") and g.get("colonnes")):
            raise Erreur("USAGE", "Seules les boîtes à grille peuvent être reliées à Labguru.")
        self.lignes, self.colonnes = g["lignes"], g["colonnes"]
        self.id, self.nom = self.b.id, self.b.contenu

    def rang(self, t):
        return (t.ligne - 1) * self.colonnes + t.colonne

    def place(self, rang):
        if not rang or not 1 <= rang <= self.lignes * self.colonnes:
            return ""
        return metier.texte_position(self.inv, self.b.gabarit, (rang - 1) // self.colonnes + 1,
                                     (rang - 1) % self.colonnes + 1, self.b)

    def tubes(self):
        return {t.id: dict(id=t.id, nom=t.nom or t.id, rang=self.rang(t), quantite=t.quantite or "", type=t.type_echantillon,
                           notes=t.notes or "", lien=t.lien_cle or "")
                for t in self.inv.tubes if t.boite == self.id and t.statut in metier.STATUTS_PRESENTS and t.ligne and t.colonne}


def _code(inv, boite):
    return f"CRYO-{hashlib.sha256(str(inv.id).encode()).hexdigest()[:8]}-{boite}"


def _stocks(cahier, distante):
    """Les tubes de la boîte Labguru, quantités comprises, en une demande quand le serveur sait filtrer."""
    from .labguru import _nom, _objet, _quantite, _texte
    taille = max(100, (_entier(distante.get("rows")) or 10) * (_entier(distante.get("cols")) or 10))
    bruts, numero = [], 1
    while page := cahier._demander_page("stocks", numero, taille, [("storage_id", "eq", str(distante["id"]))]):
        bruts += page[0]
        if len(bruts) >= page[1] or not page[0]:
            break
        numero += 1
    if page:        # le même numéro peut aussi désigner un lieu, d'un autre genre
        bruts = [s for s in bruts if s.get("storage_type") in (None, BOITE)]
    else:
        with ThreadPoolExecutor(4) as fils:
            bruts = list(fils.map(lambda s: _objet(cahier._demander(f"stocks/{_objet(s)['id']}")), distante.get("stocks") or []))
    tubes, places = {}, range(1, (_entier(distante.get("rows")) or 0) * (_entier(distante.get("cols")) or 0) + 1)
    for s in bruts:
        fiche = s.get("stockable") if isinstance(s.get("stockable"), dict) else {}
        fiche = _nom(fiche) or _texte(s.get("content_name"))
        if s.get("id") is None or s.get("archived_at") or s.get("deleted_at"):
            continue
        rang = _rang(s.get("location_in_box"), _entier(distante.get("cols")))
        tubes[int(s["id"])] = dict(id=int(s["id"]), nom=_nom(s) or fiche or f"Stock {s['id']}", rang=rang if rang in places else None,
                                   quantite=_quantite(s), notes=_texte(s.get("description")),
                                   fiche="" if fiche == FICHE_COMMUNE else fiche, lien=cahier.lien("stocks", s))
    return tubes


# --- Comparer

def _apparier(ici, la, base):
    """Qui est qui : d'après la dernière fois, puis le lien gardé dans la fiche, puis la place et le nom."""
    paires, libres = {}, dict(la)

    def unir(tube, stock):
        if tube in ici and tube not in paires and stock in libres:
            paires[tube] = libres.pop(stock)
    for tube, x in base.items():
        unir(tube, x["stock"])
    for tube, t in ici.items():
        numero = re.search(r"/stocks/(\d+)$", t["lien"])
        if numero:
            unir(tube, int(numero[1]))
    pareil = lambda t, s: _meme("nom", t["nom"].casefold(), s["nom"].casefold())
    for tube, t in ici.items():
        unir(tube, next((n for n, s in libres.items() if s["rang"] == t["rang"] and pareil(t, s)), None))
    for tube, t in ici.items():
        trouves = [n for n, s in libres.items() if pareil(t, s)]
        if len(trouves) == 1 and sum(pareil(x, libres[trouves[0]]) for i, x in ici.items() if i not in paires) == 1:
            unir(tube, trouves[0])
    # Même place, autre nom : sans doute le même tube, à confirmer. Un tube déjà connu n'entre pas dans ce doute.
    connus, douteux = {x["stock"] for x in base.values()}, set()
    for tube, t in ici.items():
        voisin = next((n for n, s in libres.items() if s["rang"] == t["rang"] and n not in connus), None)
        if tube not in paires and tube not in base and voisin:
            unir(tube, voisin)
            douteux.add(tube)
    return paires, libres, douteux


def relier_importee(cahier, p):
    """Après l'import d'une boîte Labguru : la reconnaître à ses tubes, et garder le lien."""
    from .labguru import _numero, _objet
    distante = _objet(cahier._demander(f"boxes/{_numero(p.get('labguru'))}"))
    adresses = {s["lien"] for s in _stocks(cahier, distante).values()}
    inv = lecture_rapide.consulter(cahier.dossier)[1].apres
    compte = Counter(t.boite for t in inv.tubes if t.lien_cle in adresses and t.statut in metier.STATUTS_PRESENTS)
    if not compte:
        raise Erreur("INTROUVABLE", "Aucun tube de cette boîte Labguru n'est dans l'inventaire.")
    return comparer(cahier, dict(boite=compte.most_common(1)[0][0], labguru=distante["id"], relier=True))


def comparer(cahier, p):
    """Ce qui diffère entre les deux boîtes, sans rien écrire dans l'inventaire ni dans Labguru."""
    from .labguru import _norme
    plan = _comparer(cahier, p)
    nouveaux = [x for x in plan["lignes"] if x["genre"] == "nouveau_ici"]
    index = _fiches(cahier) if nouveaux else {}
    for x in nouveaux:      # sous quelle fiche de Labguru le tube sera rangé ; vide : la fiche commune
        x["fiche"] = (index.get(_norme(x["nom"])) or {}).get("nom", "")
    return {k: v for k, v in plan.items() if not k.startswith("_")}


def _comparer(cahier, p):
    from .labguru import _nom, _norme, _numero, _objet
    inv = lecture_rapide.consulter(cahier.dossier)[1].apres
    boite, liens, serveur = Boite(inv, p.get("boite")), lire(cahier.dossier), cahier.reglages().get("serveur")
    lien, perdue, distante = _lien(liens, serveur, boite.id), False, None
    if p.get("labguru"):
        voulue = _numero(p["labguru"])
        autre = next((b for b in liens["boites"] if b != boite.id and (_lien(liens, serveur, b) or {}).get("id") == voulue
                      and any(x.id == b for x in inv.boites)), None)
        if autre:
            raise Erreur("USAGE", f"Cette boîte Labguru est déjà reliée à {autre}.")
        distante = _objet(cahier._demander(f"boxes/{voulue}"))
        lien = lien if lien and lien["id"] == voulue else None
    elif lien:
        try:
            distante = _objet(cahier._demander(f"boxes/{lien['id']}"))
        except Erreur as e:
            if e.code != "INTROUVABLE":
                raise
            lien, perdue = None, True
    if not distante and not perdue:
        distante = cahier._boite_envoyee(_code(inv, boite.id))
    if distante and (_entier(distante.get("rows")), _entier(distante.get("cols"))) != (boite.lignes, boite.colonnes):
        raise Erreur("USAGE", "Les deux boîtes n'ont pas la même taille.",
                     [f"Cryothèque : {boite.lignes} × {boite.colonnes}", f"Labguru : {distante.get('rows')} × {distante.get('cols')}"])

    base = (lien or {}).get("tubes") or {}
    ici, la = boite.tubes(), _stocks(cahier, distante) if distante else {}
    paires, seuls, douteux = _apparier(ici, la, base)
    lignes, commun = [], {}
    ajouter = lambda cle, genre, **k: lignes.append(dict(dict(cle=cle, genre=genre, tube="", stock=None, nom="", place="", champ="",
                                                              ici="", la="", defaut="", choix=[], etat=""), **k))

    def ecart(cle, genre, champ, a, b, avant, connu, **k):
        """Une valeur différente : qui a changé depuis la dernière fois ?"""
        if connu:
            defaut = "ici" if _meme(champ, b, avant) else "la" if _meme(champ, a, avant) else ""
        else:       # première comparaison : seul un vide se complète sans demander
            defaut = "la" if a in ("", None) else "ici" if b in ("", None) else ""
        ajouter(cle, genre, champ=champ, defaut=defaut, choix=["ici", "la"], **k,
                ici=boite.place(a) if champ == "rang" else a, la=boite.place(b) if champ == "rang" else b)

    if distante and not _meme("nom", boite.nom, _nom(distante)):
        ecart("boite:nom", "boite", "nom", boite.nom, _nom(distante), (lien or {}).get("nom"), bool(lien and lien.get("nom")))
    for tube, s in paires.items():
        t, avant = ici[tube], base.get(tube)
        if tube in douteux:
            ajouter(f"{tube}:nom", "champ", champ="nom", etat="meme_place", choix=["ici", "la"], ici=t["nom"], la=s["nom"],
                    tube=tube, stock=s["id"], nom=t["nom"], place=boite.place(t["rang"]))
            continue
        reste = {}
        for champ in ("nom", "rang", "quantite"):
            if _meme(champ, t[champ], s[champ]):
                reste[champ] = t[champ]
            elif champ == "quantite" and t["quantite"].strip() and not _mesure(t["quantite"]):
                reste[champ] = t[champ]       # « 3 paillettes » : Labguru n'a pas de case pour cela
            else:
                reste[champ] = avant[champ] if avant else None
                ecart(f"{tube}:{champ}", "champ", champ, t[champ], s[champ], avant and avant[champ], bool(avant),
                      tube=tube, stock=s["id"], nom=t["nom"], place=boite.place(t["rang"]))
        if avant or None not in reste.values():
            commun[tube] = dict(reste, stock=s["id"])

    # Les tubes connus d'une autre boîte reliée se déplacent ; ils ne se recréent pas.
    ailleurs = {}
    for b in liens["boites"]:
        x = _lien(liens, serveur, b)
        if x and b != boite.id:
            ailleurs.update({tube: (v["stock"], b) for tube, v in (x.get("tubes") or {}).items()})
    stocks_ailleurs = {stock: tube for tube, (stock, _) in ailleurs.items()}
    tous = {t.id: t for t in inv.tubes}
    noms_boites = {b.id: b.contenu for b in inv.boites}
    reliees = {_lien(liens, serveur, b)["id"]: b for b in liens["boites"] if _lien(liens, serveur, b) and b in noms_boites}

    for tube, t in ici.items():
        if tube in paires:
            continue
        commune = dict(tube=tube, nom=t["nom"], place=boite.place(t["rang"]))
        if tube in base:
            try:
                s = _objet(cahier._demander(f"stocks/{base[tube]['stock']}"))
            except Erreur as e:
                if e.code != "INTROUVABLE":
                    raise
                s = {}
            commune.update(stock=base[tube]["stock"])
            commun[tube] = base[tube]
            cible = reliees.get(_entier(s.get("storage_id"))) if s.get("storage_type") == BOITE else None
            if not s or s.get("deleted_at"):
                ajouter(f"{tube}:parti", "parti_la", etat="supprime", choix=["ici", "la"], **commune)
            elif s.get("archived_at"):
                ajouter(f"{tube}:parti", "parti_la", etat="consomme", defaut="la", choix=["la", "ici"], **commune)
            elif cible:
                autre = Boite(inv, cible)
                ajouter(f"{tube}:parti", "deplace_la", etat=noms_boites[cible], defaut="la", choix=["la", "ici"],
                        vers=cible, la=autre.place(_entier(s.get("location_in_box"))), **commune)
            else:
                lieu = s.get("storage") if isinstance(s.get("storage"), dict) else {}
                ajouter(f"{tube}:parti", "parti_la", etat="ailleurs", la=_nom(lieu), choix=["ici"], **commune)
            continue
        connu = ailleurs.get(tube)
        ajouter(f"{tube}:nouveau", "deplace_ici" if connu else "nouveau_ici", stock=connu[0] if connu else None, ici=t["quantite"],
                defaut="ici", choix=["ici"], type=t["type"], **commune)
    par_stock = {x["stock"]: tube for tube, x in base.items()}
    for numero, s in seuls.items():
        commune = dict(stock=numero, nom=s["nom"], place=boite.place(s["rang"]), la=s["quantite"], fiche=s["fiche"], lien=s["lien"])
        tube = par_stock.get(numero)
        t = tous.get(tube)
        if tube and tube not in ici:
            commun[tube] = base[tube]
            commune.update(tube=tube)
            if t and t.statut in metier.STATUTS_PRESENTS:       # rangé dans une autre boîte de Cryothèque
                cible = _lien(liens, serveur, t.boite)
                ajouter(f"{tube}:parti", "deplace_ici", etat=noms_boites.get(t.boite, ""), vers=t.boite,
                        defaut="ici" if cible else "", choix=["ici"] if cible else [], **commune)
            else:
                statut = t.statut if t else "supprime"
                ajouter(f"{tube}:parti", "parti_ici", etat=statut, defaut="ici" if statut in ("epuise", "jete") else "",
                        choix=["ici", "la"] if not t else ["ici"], **commune)
            continue
        voisin = stocks_ailleurs.get(numero)
        voisin = voisin if voisin in tous and tous[voisin].statut in metier.STATUTS_PRESENTS else None
        ajouter(f"s{numero}:nouveau", "deplace_la" if voisin else "nouveau_la", tube=voisin or "",
                etat="" if commune["place"] else "sans_place", vers=boite.id if voisin else "",
                defaut="la" if commune["place"] else "", choix=["la"], **commune)

    lignes.sort(key=lambda x: (x["genre"] != "boite", ["ici", "la", ""].index(x["defaut"]), x["place"].rjust(5), x["cle"]))
    lieu = _entier((distante or {}).get("storage_id")) if distante else liens["lieux"].get(boite.b.appareil)
    plan = dict(boite=boite.id, nom=boite.nom, format=f"{boite.lignes} × {boite.colonnes}", tubes=len(ici),
                labguru=distante["id"] if distante else None, lien=cahier.lien("boxes", distante) if distante else "",
                nom_labguru=_nom(distante) if distante else "", reliee=bool(lien), perdue=perdue, lieu=lieu,
                a_creer=not distante, lignes=lignes, pareils=len(paires) - len({x["tube"] for x in lignes if x["genre"] == "champ"}))
    if not distante:
        memes = cahier.chercher("boxes", boite.nom)["elements"]
        plan["homonymes"] = [dict(id=x["id"], lien=x["lien"]) for x in memes if _norme(x["titre"]) == _norme(boite.nom)][:3]
    plan["empreinte"] = hashlib.sha256(json.dumps([
        plan["labguru"], plan["nom_labguru"], boite.id, boite.nom, plan["format"], ici, list(la.values())],
        sort_keys=True, default=str).encode()).hexdigest()
    if lien or (distante and (p.get("relier") or distante.get("barcode") == _code(inv, boite.id))):
        _noter(cahier, boite, distante, commun, lignes)
        plan["reliee"] = True
    plan.update(_boite=boite, _distante=distante, _la=la, _commun=commun, _inv=inv)
    return plan


def _noter(cahier, boite, distante, commun, lignes):
    """Garde l'état commun : c'est la mémoire du pont, relue à la prochaine comparaison."""
    from .labguru import _nom
    ancien = next((x for x in lignes if x["cle"] == "boite:nom"), None)
    a_decider = [x for x in lignes if not x["defaut"] or x["genre"] in DISPARUS]
    cles = lambda choisies: sorted({x["tube"] or x["cle"] for x in choisies})

    def changer(liens):
        avant = liens["boites"].get(boite.id) or {}
        liens["boites"][boite.id] = dict(
            serveur=cahier.reglages().get("serveur"), id=distante["id"], lien=cahier.lien("boxes", distante),
            nom=avant.get("nom", "") if ancien else _nom(distante), tubes=commun, reste=len(a_decider),
            attente=cles(a_decider), recus=cles(x for x in lignes if x["defaut"] == "la" and x not in a_decider),
            vu=datetime.now().astimezone().isoformat(timespec="seconds"))
    _garder(cahier.dossier, changer)


def suivre(cahier):
    """Sans réseau : les boîtes reliées, ce qui y attend une synchronisation et ce qui attend une décision."""
    liens, serveur = lire(cahier.dossier), cahier.reglages().get("serveur")
    if not liens["boites"] and not liens["experiences"]:
        return dict(boites={}, experiences={})
    inv = lecture_rapide.consulter(cahier.dossier)[1].apres
    boites = {}
    for b in inv.boites:
        lien = _lien(liens, serveur, b.id)
        if not lien:
            continue
        try:
            boite = Boite(inv, b.id)
        except Erreur:      # la boîte a changé de forme depuis
            continue
        ici, base = boite.tubes(), lien.get("tubes") or {}
        changes = {t for t in set(ici) | set(base) if t not in ici or t not in base
                   or any(not _meme(c, ici[t][c], base[t][c]) for c in ("nom", "rang", "quantite"))}
        if not _meme("nom", b.contenu, lien.get("nom")):
            changes.add("boite:nom")
        boites[b.id] = dict(id=lien["id"], lien=lien.get("lien", ""), vu=lien.get("vu", ""), reste=lien.get("reste", 0),
                            changes=len((changes | set(lien.get("recus") or [])) - set(lien.get("attente") or [])))
    connus = {t.id for t in inv.tubes}
    return dict(boites=boites, experiences={t: x for t, x in liens["experiences"].items() if t in connus})


def separer(cahier, p):
    _garder(cahier.dossier, lambda liens: liens["boites"].pop(str(p.get("boite") or ""), None))
    return suivre(cahier)


# --- Fiches et lieux de Labguru

def lieux(cahier):
    page = cahier._demander_page("storages", 1, 500, [])
    elements = page[0] if page else cahier.lister("storages")[0]
    return sorted((dict(id=x["id"], nom=str(x.get("name_with_hierarchy") or x.get("name") or x["id"]))
                   for x in elements if not x.get("archived") and not x.get("deleted_at")), key=lambda x: x["nom"].casefold())


def _fiches(cahier):
    """Les fiches de l'inventaire Labguru (anticorps, plasmides, consommables…) : un tube du même nom s'y rattache."""
    from .labguru import _nom, _norme
    garde = cahier.listes.get("fiches")
    if garde and (datetime.now() - garde[0]).total_seconds() < 300:
        return garde[1]

    def une(genre):
        try:
            page = cahier._demander_page(genre, 1, 500, [])
            return page[0] if page else cahier.lister(genre)[0]
        except Erreur as e:
            if e.code == "LABGURU_REFUSE":
                raise
            return []        # toutes les installations n'ont pas toutes les collections
    index = {}
    with ThreadPoolExecutor(4) as fils:
        for lot in fils.map(une, COLLECTIONS):
            for x in lot:
                if x.get("class_name") and _nom(x) and not x.get("deleted_at"):
                    index.setdefault(_norme(_nom(x)), dict(type=x["class_name"], id=x["id"], nom=_nom(x)))
    cahier.listes["fiches"] = (datetime.now(), index)
    return index


def fiches(cahier, _=None):
    return [x for _, x in sorted(_fiches(cahier).items())]


def _fiche_commune(cahier):
    from .labguru import _norme, _objet
    connue = _fiches(cahier).get(_norme(FICHE_COMMUNE))
    if connue:
        return connue
    cree = _objet(cahier._demander("materials", corps=dict(
        name=FICHE_COMMUNE, produce_by="Cryothèque",
        description="Fiche commune des tubes envoyés par Cryothèque. Le nom de chaque tube est sur le tube.")))
    fiche = dict(type="Catalog::Material", id=_confirme(cree), nom=FICHE_COMMUNE)
    _fiches(cahier)[_norme(FICHE_COMMUNE)] = fiche
    return fiche


def _confirme(cree):
    if not cree.get("id"):
        raise Erreur("LABGURU_INJOIGNABLE", "Labguru n'a pas confirmé l'envoi. Relancez : ce qui est déjà envoyé ne sera pas doublé.")
    return cree["id"]


# --- Synchroniser

def _ordonner(occupation, voulus, total):
    """Déplacements sans jamais poser un tube sur une place prise : CLÉ répond « erreur », mais superpose les deux
    (vérifié le 23/12/2026). Un échange passe par une place libre. Rend les étapes, puis ce qui est impossible."""
    occupation, etapes, refus = dict(occupation), [], []
    reste = {i: r for i, r in voulus.items() if occupation.get(r) != i}
    while reste:
        libre = next((i for i, r in reste.items() if r not in occupation), None)
        if libre is None:
            bloque = next((i for i, r in reste.items() if occupation[r] not in reste), None)
            if bloque is not None:
                refus.append(bloque)
                del reste[bloque]
                continue
            etape = next((r for r in range(1, total + 1) if r not in occupation), None)
            if etape is None:
                refus.extend(reste)
                break
            libre, arrivee = next(iter(reste)), etape
        else:
            arrivee = reste.pop(libre)
        occupation = {r: i for r, i in occupation.items() if i != libre}
        occupation[arrivee] = libre
        etapes.append((libre, arrivee))
    return etapes, refus


def synchroniser(cahier, p):
    """Écrit dans Labguru ce que la personne a retenu ; rend dans « recevoir » ce qui reste à écrire dans l'inventaire."""
    from .labguru import _nom, _norme, _objet
    auto = p.get("auto") is True
    plan = _comparer(cahier, p)
    if not auto and plan["empreinte"] != p.get("empreinte"):
        raise Erreur("SOURCE_MODIFIEE", "Une des deux boîtes a changé depuis la comparaison. Vérifiez de nouveau.")
    if auto and not plan["reliee"]:
        raise Erreur("USAGE", "Cette boîte n'est pas encore reliée à Labguru.")
    choix = p.get("choix") if isinstance(p.get("choix"), dict) else {}
    boite, distante, la, commun = plan["_boite"], plan["_distante"], plan["_la"], plan["_commun"]
    ici, retenus, refus = boite.tubes(), {"ici": [], "la": []}, []
    for x in plan["lignes"]:
        voulu = x["defaut"] if auto else choix.get(x["cle"], x["defaut"])
        if auto and x["genre"] in DISPARUS:
            voulu = ""
        if voulu in x["choix"]:
            retenus[voulu].append(x)

    lieu = _entier(p.get("lieu"))
    if not distante:
        corps = dict(name=boite.nom, rows=boite.lignes, cols=boite.colonnes, barcode=_code(plan["_inv"], boite.id), shared=True)
        distante = _objet(cahier._demander("boxes", corps=dict(corps, **(dict(storage_id=lieu) if lieu else {}))))
        distante = dict(distante, id=_confirme(distante), name=boite.nom, rows=boite.lignes, cols=boite.colonnes)
    if lieu and _entier(distante.get("storage_id")) != lieu:    # champ absent de la documentation, accepté par CLÉ
        distante = dict(distante, **{k: v for k, v in _objet(cahier._demander(
            f"boxes/{distante['id']}", corps=dict(storage_id=lieu), methode="PUT")).items() if k in ("storage_id", "url")})
    ident = distante["id"]
    _noter(cahier, boite, distante, commun, plan["lignes"])      # reliées dès maintenant : une coupure se reprend
    if lieu:
        _garder(cahier.dossier, lambda liens: liens["lieux"].update({boite.b.appareil: lieu}))

    pannes = []
    modifier = lambda stock, **corps: cahier._demander(f"stocks/{stock}", corps=corps, methode="PUT")

    def tenter(x, action):
        try:
            action()
            return True
        except Erreur as e:
            pannes.append((x, e))
            return False
    vers_la = retenus["ici"]
    for x in vers_la:
        if x["genre"] == "boite" and tenter(x, lambda: cahier._demander(f"boxes/{ident}", corps=dict(name=boite.nom), methode="PUT")):
            distante["name"] = distante["title"] = boite.nom
    occupation = {s["rang"]: n for n, s in la.items() if s["rang"]}
    for x in vers_la:
        if x["genre"] == "parti_ici" and tenter(x, lambda: cahier._demander(f"stocks/{x['stock']}/mark_as_consumed", corps={}, methode="POST")):
            commun.pop(x["tube"], None)
            occupation = {r: n for r, n in occupation.items() if n != x["stock"]}
        if x["genre"] == "deplace_ici" and x.get("vers"):       # vers une autre boîte reliée
            lien = _lien(lire(cahier.dossier), cahier.reglages().get("serveur"), x["vers"])
            autre, t = Boite(plan["_inv"], x["vers"]), next(t for t in plan["_inv"].tubes if t.id == x["tube"])
            rang = autre.rang(t)
            if any(s["rang"] == rang for s in _stocks(cahier, dict(id=lien["id"], rows=autre.lignes, cols=autre.colonnes)).values()):
                refus.append(x["cle"])
            elif tenter(x, lambda: modifier(x["stock"], storage_id=lien["id"], storage_type=BOITE, location_in_box=rang)):
                commun.pop(x["tube"], None)
                occupation = {r: n for r, n in occupation.items() if n != x["stock"]}
                neuf = dict(stock=x["stock"], nom=t.nom or t.id, rang=rang, quantite=t.quantite or "")
                _garder(cahier.dossier, lambda liens: liens["boites"][x["vers"]].setdefault("tubes", {}).update({x["tube"]: neuf}))

    # Places : ce qui bouge dans la boîte, ce qui y entre, puis ce qui se crée.
    arrivees = [x for x in vers_la if (x["genre"] == "deplace_ici" and not x.get("vers")) or (x["genre"] in ("parti_la", "deplace_la"))]
    creations = [x for x in vers_la if x["genre"] == "nouveau_ici"]
    bouge = {x["stock"]: x for x in vers_la if x["genre"] == "champ" and x["champ"] == "rang"}
    voulus = {n: ici[x["tube"]]["rang"] for n, x in bouge.items()}
    etapes, impossibles = _ordonner(occupation, voulus, boite.lignes * boite.colonnes)
    refus += [bouge[n]["cle"] for n in impossibles]
    for n, rang in etapes:
        if not tenter(bouge[n], lambda: modifier(n, location_in_box=rang)):
            break
        occupation = {r: i for r, i in occupation.items() if i != n}
        occupation[rang] = n
        if rang == voulus[n] and bouge[n]["tube"] in commun:
            commun[bouge[n]["tube"]]["rang"] = rang
    prets = []
    for x in arrivees + creations:
        rang = ici[x["tube"]]["rang"]
        if rang in occupation:
            refus.append(x["cle"])
            continue
        occupation[rang] = x["tube"]
        prets.append(x)
    une_fiche = threading.Lock()     # la fiche commune ne se crée qu'une fois
    fixee = p.get("fiche") if isinstance(p.get("fiche"), dict) and p["fiche"].get("id") and p["fiche"].get("type") else None

    def creer(t):
        with une_fiche:
            fiche = _fiches(cahier).get(_norme(t["nom"])) or fixee or _fiche_commune(cahier)
        details = [f"Cryothèque {t['id']}", t["type"], "" if _mesure(t["quantite"]) else t["quantite"], t["notes"]]
        return _confirme(_objet(cahier._demander("stocks", corps=dict(
            name=t["nom"], storage_id=ident, storage_type=BOITE, location_in_box=t["rang"], stockable_type=fiche["type"],
            stockable_id=fiche["id"], description=" · ".join(v for v in details if v),
            **(_champs_quantite(t["quantite"]) if _mesure(t["quantite"]) else {})))))

    def ranger(x):
        t = ici[x["tube"]]
        if x["stock"] and x["etat"] != "supprime":
            try:
                modifier(x["stock"], storage_id=ident, storage_type=BOITE, location_in_box=t["rang"], archived_at=None,
                         name=t["nom"], **(_champs_quantite(t["quantite"]) if _mesure(t["quantite"]) else {}))
                return x["stock"]
            except Erreur as e:
                if e.code != "INTROUVABLE":
                    raise
        return creer(t)

    def valeurs(x):
        t = ici[x["tube"]]
        modifier(x["stock"], **(dict(name=t["nom"]) if x["champ"] == "nom" else _champs_quantite(t["quantite"])))
        return x["stock"]
    simples = [x for x in vers_la if x["genre"] == "champ" and x["champ"] != "rang"]
    liens_tubes = {}
    with ThreadPoolExecutor(4) as fils:
        for x, tache in [(x, fils.submit(ranger, x)) for x in prets] + [(x, fils.submit(valeurs, x)) for x in simples]:
            try:
                numero = tache.result()
            except Erreur as e:
                pannes.append((x, e))
                continue
            t = ici[x["tube"]]
            if x["genre"] == "champ":
                if x["tube"] in commun:
                    commun[x["tube"]][x["champ"]] = t[x["champ"]]
            else:
                commun[x["tube"]] = dict(stock=numero, nom=t["nom"], rang=t["rang"], quantite=t["quantite"])
                if not t["lien"]:
                    liens_tubes[x["tube"]] = cahier.lien("stocks", dict(id=numero, url=f"/storage/stocks/{numero}"))
    for x in arrivees:      # quittés par une autre boîte reliée : elle n'en est plus la mémoire
        if x["genre"] == "deplace_ici" and x["tube"] in commun:
            _garder(cahier.dossier, lambda liens: [b.get("tubes", {}).pop(x["tube"], None)
                                                   for i, b in liens["boites"].items() if i != boite.id])
    _noter(cahier, boite, distante, commun, [x for x in plan["lignes"] if x not in vers_la or x["cle"] in refus])
    if pannes:
        premiere = pannes[0][1]
        raise Erreur(premiere.code, "La synchronisation s'est arrêtée en route. Relancez : ce qui est fait ne sera pas refait.",
                     [f"{len(pannes)} × {premiere.message}", *(premiere.details or [])])
    recevoir = _a_recevoir(boite, retenus["la"], la, liens_tubes, distante)
    return dict(boite=boite.id, labguru=ident, lien=cahier.lien("boxes", distante), envoyes=len(vers_la) - len(refus),
                recus=len(retenus["la"]), refus=refus, lieu=_entier(distante.get("storage_id")), recevoir=recevoir)


def _a_recevoir(boite, retenus, la, liens_tubes, distante):
    """Paramètres de l'action « recevoir_labguru » : une seule écriture dans l'inventaire, donc une seule à annuler."""
    from .labguru import _nom
    recu = dict(boite=boite.id, nom=None, modifications=[], deplaces=[], ajouts=[])
    par_tube = {tube: dict(tube=tube, lien_cle=lien) for tube, lien in liens_tubes.items()}
    for x in retenus:
        s = la.get(x["stock"]) or {}
        m = par_tube.setdefault(x["tube"], dict(tube=x["tube"])) if x["tube"] else None
        if x["genre"] == "boite":
            recu["nom"] = _nom(distante)
        elif x["genre"] == "champ":
            m["position" if x["champ"] == "rang" else x["champ"]] = x["la"]
        elif x["genre"] == "parti_la":
            m["statut"] = "epuise"
        elif x["genre"] == "deplace_la":
            recu["deplaces"].append(dict(tube=x["tube"], boite=x["vers"], position=x["place"] if x["vers"] == boite.id else x["la"]))
        elif x["genre"] in ("nouveau_la", "parti_ici"):
            notes = " · ".join(v for v in (s.get("fiche") if s.get("fiche") != s.get("nom") else "", s.get("notes")) if v)
            recu["ajouts"].append(dict(nom=s["nom"], position=x["place"], quantite=s["quantite"], notes=notes, lien_cle=s["lien"]))
    recu["modifications"] = [m for m in par_tube.values() if len(m) > 1]
    return recu if recu["nom"] or recu["modifications"] or recu["deplaces"] or recu["ajouts"] else None


def recevoir(inv, p):
    """Écrit dans l'inventaire ce qui vient de Labguru : les départs d'abord, pour libérer les places."""
    boite = metier.trouver_boite(inv, str(p.get("boite") or ""))
    if p.get("nom"):
        boite.contenu = str(p["nom"]).strip()
    modifications = [{k: str(v) for k, v in m.items() if k in ("tube", "nom", "quantite", "position", "statut", "lien_cle")}
                     for m in p.get("modifications") or [] if isinstance(m, dict)]
    departs = [m for m in modifications if m.get("statut")]
    metier.modifier_tubes(inv, departs)
    metier.modifier_tubes(inv, [m for m in modifications if m not in departs])
    for d in p.get("deplaces") or []:
        metier.deplacer_tube(inv, str(d.get("tube")), str(d.get("boite")), str(d.get("position") or "") or None)
    nouveaux = []
    for a in sorted(p.get("ajouts") or [], key=lambda a: not a.get("position")):
        tube = metier.ajouter_tubes(inv, boite.id, [str(a.get("nom") or "")], str(a.get("position") or "") or None,
                                    notes=str(a.get("notes") or ""))[0]
        metier.modifier_tube(inv, tube.id, quantite=str(a.get("quantite") or ""), lien_cle=str(a.get("lien_cle") or ""))
        nouveaux.append(tube.id)
    return nouveaux


def mener(cahier, p, auteur):
    """Comparer, puis synchroniser les deux côtés d'un coup : pour un assistant ou un script."""
    from . import api
    if p.get("appliquer") is not True:
        plan = comparer(cahier, p)
        return dict(plan, applique=False, apercu=plan["empreinte"], instruction=(
            "Rien n'a été écrit. Montrez ces différences à la personne ; pour les appliquer, rappeler avec appliquer=true, "
            "cet apercu et, pour chaque ligne sans « defaut », choix={cle: \"ici\" (Cryothèque a raison) ou \"la\" (Labguru a raison)}."))
    fait = synchroniser(cahier, dict(p, empreinte=p.get("apercu")))
    if fait["recevoir"]:
        demande = dict(action="recevoir_labguru", parametres=fait["recevoir"])
        vu = api.agir(cahier.dossier, demande, auteur, origine="labguru")
        api.agir(cahier.dossier, dict(demande, appliquer=True, apercu=vu["apercu"]), auteur, origine="labguru")
    apres = comparer(cahier, dict(boite=fait["boite"]))
    return dict(fait, applique=True, reste=apres["lignes"])
