"""Ranger plusieurs tubes d'un coup (§ 11.2 à 11.4) : lire une liste collée depuis Excel,
suggérer des boîtes, calculer le plan de placement, puis créer les tubes.

Le plan est calculé de la même façon pour l'aperçu et pour l'enregistrement : ce que l'on
imprime avant de ranger est exactement ce qui sera écrit.
"""

import csv
import io
import re
from datetime import date

from modeles.generateur import schema
from modeles.generateur.modele import Tube

from . import classeur_recu, lecture, metier
from .erreurs import Erreur
from .lecture import normaliser, texte

# Colonnes reconnues en plus de celles des classeurs (titres courants dans les fichiers des labos).
SYNONYMES = {
    "nom": ("nom", "name", "nom du tube", "echantillon", "sample", "sample name", "identifiant", "tube"),
    "type_echantillon": ("type", "type d'echantillon", "sample type"),
    "boite": ("boite", "box", "id boite", "box id", "boite id"),
    "adresse": ("adresse", "address", "emplacement", "location"),
    "position": ("position", "pos", "puits", "well"),
    "date_congelation": ("congele le", "date de congelation", "freezing date", "date congelation", "frozen on"),
    "nombre": ("nombre", "nb", "n tubes", "aliquots", "copies", "nombre de tubes", "number of tubes"),
    "precieux": ("precieux", "precious"),
}
COMMUNES = ("nom", "type_echantillon", "tags", "notes", "boite", "position", "date_congelation", "bouchon",
            "quantite", "groupe", "precieux", "provenance", "lien", "issu_de")
FOIS = re.compile(r"(?:\s+[xX]\s?|\s*[×✕]\s*)(\d{1,3})\s*$")


def _titres(inv):
    """{titre normalisé: clé} pour toutes les colonnes qu'une liste peut contenir."""
    res = {}
    for col in schema.COLS_TUBES_COMMUNES:
        if col.cle in COMMUNES:
            res[normaliser(col.fr)] = col.cle
            res[normaliser(col.en)] = col.cle
    for cle, libs in lecture.colonnes_champs(inv).items():
        for lib in libs:
            res.setdefault(normaliser(lib), "champ:" + cle)
    for cle, noms in SYNONYMES.items():
        for n in noms:
            res[n] = cle  # les synonymes l'emportent (« Type » = type d'échantillon)
    return res


def tableau(texte_colle):
    """Texte collé (tabulations d'Excel, ou CSV « ; » / « , ») → lignes de cellules."""
    t = (texte_colle or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not t.strip():
        return []
    premiere = t.split("\n", 1)[0]
    lignes = [l for l in t.split("\n") if l.strip()]
    # La virgule ne sépare des colonnes que si toutes les lignes en ont autant (« Cerveau, PFA » reste un nom).
    virgule = len(lignes) > 1 and premiere.count(",") >= 1 and len({l.count(",") for l in lignes}) == 1
    sep = "\t" if "\t" in premiere else ";" if ";" in premiere else "," if virgule else None
    if sep is None:
        return [[l] for l in t.split("\n")]
    return [list(l) for l in csv.reader(io.StringIO(t), delimiter=sep)]


def lire_fichier(nom, contenu):
    """Fichier .xlsx ou .csv (octets) → lignes de cellules (textes)."""
    if nom.lower().endswith((".xlsx", ".xlsm")):
        try:
            wb = classeur_recu.ouvrir(contenu)
            brutes = [[c.value for c in ligne] for ligne in classeur_recu.lignes(wb.worksheets[0])]
            wb.close()
        except Erreur:
            raise
        except Exception as e:
            raise Erreur("FICHIERS_INVALIDES", f"Classeur illisible : {e}")
        lignes = []
        for row in brutes:
            cellules = ["" if v is None else (v.date().isoformat() if hasattr(v, "date") and hasattr(v, "hour")
                                              else v.isoformat() if isinstance(v, date) else texte(v))
                        for v in row]
            while cellules and not cellules[-1]:
                cellules.pop()
            lignes.append(cellules)
        while lignes and not any(lignes[-1]):
            lignes.pop()
        return lignes
    for codage in ("utf-8-sig", "cp1252"):
        try:
            return tableau(contenu.decode(codage))
        except UnicodeDecodeError:
            pass
    raise Erreur("FICHIERS_INVALIDES", "Fichier texte illisible (ni UTF-8 ni Windows).")


def _date(v):
    if not v:
        return ""
    d = lecture.jour(v)
    return d.isoformat() if isinstance(d, date) else None


def lire_liste(inv, lignes):
    """Lignes de cellules → (tubes demandés, colonnes reconnues, erreurs).

    Avec en-tête, chaque colonne est rattachée par son titre ; sans en-tête, la 1re colonne
    est le nom. « ×3 » à la fin d'un nom (ou une colonne Nombre) demande 3 tubes identiques.
    """
    lignes = [[texte(c) for c in l] for l in lignes if any(texte(c) for c in l)]
    if not lignes:
        return [], [], []
    titres = _titres(inv)
    premiere = [titres.get(normaliser(c)) for c in lignes[0]]
    entete = "nom" in premiere or sum(1 for c in premiere if c) >= 2
    if entete:
        colonnes, lignes, debut = premiere, lignes[1:], 2
    else:
        colonnes, debut = ["nom"] + [None] * (max(len(l) for l in lignes) - 1), 1
    if "nom" not in colonnes:
        raise Erreur("USAGE", "Aucune colonne « Nom » trouvée dans l'en-tête.")
    demandes, erreurs = [], []
    for i, l in enumerate(lignes):
        d = dict(ligne=i + debut, champs={})
        for cle, v in zip(colonnes, l):
            if not cle or not v:
                continue
            if cle.startswith("champ:"):
                d["champs"][cle[6:]] = v
            else:
                d[cle] = v
        nom = d.get("nom", "")
        m = FOIS.search(nom)
        nombre = d.pop("nombre", "") or (m.group(1) if m else "1")
        if m:
            nom = nom[:m.start()].strip()
        d["nom"] = nom
        try:
            d["nombre"] = int(float(str(nombre).replace(",", ".")))
        except ValueError:
            d["nombre"] = 1
            erreurs.append(dict(ligne=d["ligne"], message=f"Nombre de tubes illisible : « {nombre} »."))
        if not nom:
            erreurs.append(dict(ligne=d["ligne"], message="Nom manquant."))
            continue
        if not 1 <= d["nombre"] <= 200:
            erreurs.append(dict(ligne=d["ligne"], message=f"{d['nombre']} tubes demandés pour « {nom} » (1 à 200)."))
            continue
        if "date_congelation" in d:
            iso = _date(d["date_congelation"])
            if iso is None:
                erreurs.append(dict(ligne=d["ligne"], message=f"Date illisible : « {d['date_congelation']} »."))
            d["date_congelation"] = iso or ""
        if "adresse" in d:
            boite, _, pos = d.pop("adresse").partition(":")
            d.setdefault("boite", boite.strip())
            if pos.strip():
                d.setdefault("position", pos.strip())
        demandes.append(d)
    noms_colonnes = sorted({c for c in colonnes if c})
    return demandes, noms_colonnes, erreurs


# --- Suggestions --------------------------------------------------------------------

def _prefixe(a, b):
    n = 0
    for x, y in zip(normaliser(a), normaliser(b)):
        if x != y:
            break
        n += 1
    return n


def _temperature(inv, b):
    app = inv.appareil(b.appareil)
    return app.temperature if app else ""


def suggerer(inv, nombre=1, tags=(), type_echantillon="", noms=(), appareil=None, temperature=None,
             reserve=None, limite=6):
    """Boîtes proposées, avec les raisons expliquées à l'utilisateur (§ 11.2).

    Seules les boîtes « détaillées » (dont les tubes sont listés) sont proposées : une boîte
    « simple » peut être pleine sans que le logiciel le sache.
    """
    reserve = reserve or {}
    voulus = {normaliser(t) for t in tags}
    type_n = normaliser(type_echantillon)
    app_id = metier.trouver_appareil(inv, appareil).id if appareil else None
    res = []
    for b in inv.boites:
        if not b.detaillee or not inv.appareil(b.appareil) or (app_id and b.appareil != app_id):
            continue
        if temperature and normaliser(temperature) not in normaliser(_temperature(inv, b)):
            continue
        libres = [p for p in metier.positions_libres(inv, b) if p not in reserve.get(b.id, ())]
        if not libres:
            continue
        tubes = [t for t in inv.tubes if t.boite == b.id and t.statut in metier.STATUTS_PRESENTS]
        score, raisons = 0, []
        communs = [t for t in b.tags + inv.tags_herites_boite(b) if normaliser(t) in voulus]
        if communs:
            score += 4 * len(set(communs))
            raisons.append("même tag : " + ", ".join(dict.fromkeys(communs)))
        if type_n and any(normaliser(t.type_echantillon) == type_n for t in tubes):
            score += 2
            raisons.append(f"contient déjà du « {type_echantillon} »")
        proche = max((_prefixe(n, x) for n in noms[:20] for x in [t.nom for t in tubes] + [b.contenu]), default=0)
        if proche >= 3:
            score += 2
            raisons.append("noms proches")
        if tubes:
            score += 1
            raisons.append("boîte déjà entamée")
        if len(libres) >= nombre:
            score += 2
            raisons.append(f"place pour les {nombre} tube(s) ensemble")
        else:
            raisons.append(f"{len(libres)} place(s) seulement")
        res.append(dict(boite=b.id, adresse=metier.adresse(inv, b), contenu=b.contenu, libres=len(libres),
                        position=metier.texte_position(inv, b.gabarit, *libres[0], b),
                        temperature=_temperature(inv, b), score=score, raisons=raisons))
    # À score égal : la boîte la plus remplie qui suffit (on reste groupés, on garde les boîtes vides).
    res.sort(key=lambda s: (-s["score"], s["libres"] < nombre, s["libres"]))
    return res[:limite]


# --- Plan de placement --------------------------------------------------------------

def _boite(inv, ref):
    try:
        return metier.trouver_boite(inv, ref)
    except Erreur:
        n = normaliser(ref)
        trouvees = [b for b in inv.boites if normaliser(b.contenu) == n]
        if len(trouvees) == 1:
            return trouvees[0]
        raise Erreur("INTROUVABLE", f"Boîte « {ref} » introuvable (ID, adresse ou contenu exact)."
                     + (" Plusieurs boîtes portent ce contenu." if trouvees else ""))


def planifier(inv, lignes, boite=None, position=None, nouvelle_ligne=False, communs=None):
    """Calcule où va chaque tube. Ne modifie rien.

    Renvoie dict(tubes=[…], boites={id: …}, erreurs=[…], colonnes=[…]).
    """
    communs = communs or {}
    demandes, colonnes, erreurs = lire_liste(inv, lignes)
    pris = {}  # {boîte: {positions réservées par ce plan}}
    plan = []

    def libres(b, depuis=None):
        toutes = metier.positions_boite(inv, b)
        if depuis:
            toutes = toutes[toutes.index(depuis):]
        return [p for p in toutes if not metier.tube_en(inv, b.id, p) and p not in pris.get(b.id, set())]

    def poser(d, b, p):
        pris.setdefault(b.id, set()).add(p)
        plan.append(dict(d, boite=b.id, position=metier.texte_position(inv, b.gabarit, *p, b), _cle=p))

    # 1. Les lignes qui disent elles-mêmes où aller.
    reste = []
    for d in demandes:
        if not d.get("boite"):
            reste.append(d)
            continue
        try:
            b = _boite(inv, d["boite"])
            if not metier.positions_boite(inv, b):
                raise Erreur("USAGE", f"La boîte {metier.adresse(inv, b)} n'a pas de positions numérotées.")
            depart = metier.lire_position(inv, b, d["position"]) if d.get("position") else None
            if depart and (metier.tube_en(inv, b.id, depart) or depart in pris.get(b.id, set())):
                raise Erreur("PLACE_OCCUPEE", f"{d['position']} est déjà occupée dans {metier.adresse(inv, b)}.")
            places = libres(b, depart)[:d["nombre"]] if not depart or d["nombre"] > 1 else [depart]
            if len(places) < d["nombre"]:
                raise Erreur("PLACE_OCCUPEE", f"Pas assez de place dans {metier.adresse(inv, b)}.")
            for p in places:
                poser(d, b, p)
        except Erreur as e:
            erreurs.append(dict(ligne=d["ligne"], message=e.message))

    # 2. Les autres : la boîte choisie, sinon les suggestions, l'une après l'autre.
    total = sum(d["nombre"] for d in reste)
    sugg = []
    if reste:
        if boite:
            b = _boite(inv, boite)
            file = [(b, metier.lire_position(inv, b, position) if position else None)]
        else:
            tags = [t.strip() for t in str(communs.get("tags") or "").split(",") if t.strip()]
            tags += [t.strip() for d in reste for t in str(d.get("tags") or "").split(",") if t.strip()]
            sugg = suggerer(inv, total, tags, communs.get("type") or next(
                (d.get("type_echantillon") for d in reste if d.get("type_echantillon")), ""),
                [d["nom"] for d in reste], communs.get("appareil") or None, communs.get("temperature") or None,
                reserve=pris, limite=50)
            file = [(metier.trouver_boite(inv, s["boite"]), None) for s in sugg]
        curseur = []  # positions encore libres de la boîte en cours
        groupe_prec = None
        for i, d in enumerate(reste):
            groupe = d.get("groupe") or (f"#{i}" if d["nombre"] > 1 else None)
            for _ in range(d["nombre"]):
                while not curseur and file:
                    b, depart = file.pop(0)
                    curseur = [(b, p) for p in libres(b, depart)]
                if not curseur:
                    erreurs.append(dict(ligne=d["ligne"], message=f"Plus de place pour « {d['nom']} »"
                                        + (" dans la boîte choisie." if boite else " dans les boîtes détaillées.")))
                    break
                b = curseur[0][0]
                g = inv.g_boite(b.gabarit)
                if (nouvelle_ligne and g["genre"] == "grille" and groupe != groupe_prec and plan
                        and plan[-1]["boite"] == b.id):
                    # Le groupe commence au début d'une rangée (si la boîte en a encore une libre).
                    debut = [x for x in curseur if x[1][1] == 1]
                    if debut:
                        curseur = curseur[curseur.index(debut[0]):]
                groupe_prec = groupe
                b, p = curseur.pop(0)
                poser(d, b, p)

    boites = {}
    for x in plan:
        b = metier.trouver_boite(inv, x["boite"])
        if b.id not in boites:
            boites[b.id] = dict(id=b.id, adresse=metier.adresse(inv, b), contenu=b.contenu, positions=[])
        boites[b.id]["positions"].append(x["position"])
    tubes = [{k: v for k, v in x.items() if not k.startswith("_")} for x in plan]
    for x in tubes:
        x["adresse"] = f"{boites[x['boite']]['adresse']}:{x['position']}"
    erreurs.sort(key=lambda e: e["ligne"])
    return dict(tubes=tubes, boites=boites, erreurs=erreurs, colonnes=colonnes,
                demandes=sum(d["nombre"] for d in demandes), suggestions=sugg[:6], _plan=plan)


def placer(inv, lignes, boite=None, position=None, nouvelle_ligne=False, communs=None):
    """Crée les tubes du plan. Refuse tout si une seule ligne pose problème."""
    communs = communs or {}
    p = planifier(inv, lignes, boite, position, nouvelle_ligne, communs)
    if p["erreurs"]:
        raise Erreur("USAGE", f"{len(p['erreurs'])} ligne(s) à corriger avant de ranger : "
                     + " ; ".join(f"ligne {e['ligne']} : {e['message']}" for e in p["erreurs"][:5]),
                     p["erreurs"])
    if not p["_plan"]:
        raise Erreur("USAGE", "Aucun tube à ranger.")
    congele = _date(communs.get("congele") or "")
    crees = []
    for x in p["_plan"]:
        b = metier.trouver_boite(inv, x["boite"])
        acceptes = metier.types_acceptes_boite(inv, b)
        type_saisi = x.get("type_tube") or communs.get("type_tube")
        ident_type = metier.ident_type_tube(inv, type_saisi) if type_saisi else (acceptes[0] if acceptes else "TT01")
        if ident_type not in acceptes:
            raise Erreur("USAGE", f"Le type « {metier.nom_type_tube(inv, ident_type)} » n'est pas accepté par "
                         f"le gabarit « {inv.g_boite(b.gabarit)['noms'][0]} ».")
        tags = [t for t in str(x.get("tags") or "").split(",")] + [t for t in str(communs.get("tags") or "").split(",")]
        noms_tags, _ = metier.resoudre_tags(inv, tags)
        jour_congele = x.get("date_congelation") or congele
        champs = dict(communs.get("champs") or {})
        champs.update(x.get("champs") or {})
        t = Tube(metier.nouvel_id("TU", [y.id for y in inv.tubes]), b.id, *x["_cle"], x["nom"],
                 x.get("type_echantillon") or communs.get("type") or "",
                 type_tube=metier.nom_type_tube(inv, ident_type),
                 tags=noms_tags, notes=x.get("notes") or communs.get("notes") or "",
                 date_congelation=date.fromisoformat(jour_congele) if jour_congele else None,
                 bouchon=x.get("bouchon") or communs.get("bouchon") or "",
                 quantite=x.get("quantite") or "", groupe=x.get("groupe") or "",
                 provenance=x.get("provenance") or "", lien=x.get("lien") or "", issu_de=x.get("issu_de") or "",
                 precieux=normaliser(x.get("precieux")) in ("oui", "yes", "x", "1", "vrai", "true"),
                 date_ajout=date.today(), champs={k: v for k, v in champs.items() if str(v).strip()})
        inv.tubes.append(t)
        b.detaillee = True
        crees.append(t)
    return crees
