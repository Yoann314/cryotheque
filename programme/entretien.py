"""Carnet d'entretien des appareils : ce qui a été fait, ce qui revient régulièrement, ce qui est en panne.

Une ligne du carnet dit un geste (dégivrage, plein d'azote, relevé, panne…). Le rythme d'un appareil dit combien de
temps peut passer entre deux gestes du même genre : l'échéance se compte depuis le dernier. Une visite de maintenance
peut aussi avoir une date fixée (`prochaine_maintenance`), qui passe avant son rythme.
"""

import calendar
import re
from datetime import date, timedelta

from . import metier
from .erreurs import Erreur
from .horloge import aujourdhui

GENRES = ("degivrage", "nettoyage", "maintenance", "azote", "temperature", "panne", "autre")
RYTHMES = GENRES[:5]                    # une panne ne se prévoit pas


def ajouter_duree(jour, duree):
    """« 3m » après une date ; le 31 janvier et un mois donnent le dernier jour de février."""
    n, unite = int(duree[:-1]), duree[-1]
    if unite in "js":
        return jour + timedelta(days=n * (7 if unite == "s" else 1))
    mois = jour.month - 1 + n * (12 if unite == "a" else 1)
    an, mois = jour.year + mois // 12, mois % 12 + 1
    return date(an, mois, min(jour.day, calendar.monthrange(an, mois)[1]))


def lire_duree(valeur):
    """« 10 jours », « 2 semaines », « 18 mois », 30 (jours) → « 10j », « 2s », « 18m », « 30j » ; vide : pas de rythme."""
    brut = metier.normaliser(str(valeur or "")).replace(" ", "")
    if brut in ("", "0", "non", "no"):
        return ""
    m = re.fullmatch(r"(\d{1,4})(j|jours?|d|days?|s|semaines?|w|weeks?|m|mois|months?|a|ans?|annees?|y|years?)?", brut)
    if not m or not int(m.group(1)):
        raise Erreur("USAGE", f"Rythme « {valeur} » non compris : écrivez par exemple 7 jours, 2 semaines, 12 mois ou 1 an.")
    unite = {"d": "j", "w": "s", "y": "a"}.get((m.group(2) or "j")[0], (m.group(2) or "j")[0])
    n = int(m.group(1))
    if n * {"j": 1, "s": 7, "m": 30, "a": 365}[unite] > 3650:
        raise Erreur("USAGE", "Un rythme d'entretien ne dépasse pas dix ans.")
    if unite == "j" and n % 7 == 0 and n <= 28:
        n, unite = n // 7, "s"
    if unite == "m" and n % 12 == 0:
        n, unite = n // 12, "a"
    return f"{n}{unite}"


def lire_rythmes(texte):
    """« degivrage=1a; azote=1s » → dictionnaire. Ce qui n'est pas compris est ignoré : c'est un réglage."""
    res = {}
    for morceau in str(texte or "").split(";"):
        genre, _, duree = (x.strip() for x in morceau.partition("="))
        if genre in RYTHMES:
            try:
                duree = lire_duree(duree)
            except Erreur:
                continue
            if duree:
                res[genre] = duree
    return res


def ecrire_rythmes(rythmes):
    return "; ".join(f"{g}={rythmes[g]}" for g in RYTHMES if rythmes.get(g))


def _genre(valeur):
    from .lecture import cle_valeur
    genre = cle_valeur("entretien", valeur, "")
    if genre not in GENRES:
        raise Erreur("USAGE", f"Genre d'entretien « {valeur} » inconnu.", list(GENRES))
    return genre


def _date(valeur, futur=False):
    texte = str(valeur or "").strip()
    try:
        d = date.fromisoformat(texte) if texte else None
    except ValueError:
        raise Erreur("USAGE", "Date d'entretien invalide (attendu AAAA-MM-JJ).")
    if d and not futur and d > aujourdhui():
        raise Erreur("USAGE", "Un entretien se note une fois fait : cette date est à venir.")
    return d


def _entree(inv, ident):
    e = next((e for e in inv.entretiens if metier.normaliser(e["id"]) == metier.normaliser(ident)), None)
    if e is None:
        raise Erreur("INTROUVABLE", f"Aucune ligne « {ident} » dans le carnet d'entretien.")
    return e


def _degivrage(inv, ident, avant=None):
    """La fiche de l'appareil garde la date de son dernier dégivrage, d'où qu'elle vienne."""
    app = next((a for a in inv.appareils if a.id == ident), None)
    if app is None:
        return
    notes = [e["date"] for e in inv.entretiens if e["appareil"] == ident and e["genre"] == "degivrage" and e["date"]]
    connue = app.dernier_degivrage if isinstance(app.dernier_degivrage, date) and app.dernier_degivrage != avant else None
    app.dernier_degivrage = max([*notes, *([connue] if connue else [])], default=None)


def noter(inv, appareil, genre, auteur, jour=None, mesure="", par=None, remarques="", termine_le=None, prochaine=None):
    """Ajoute une ligne au carnet d'un appareil."""
    app, genre = metier.trouver_appareil(inv, appareil), _genre(genre)
    jour = _date(jour) or aujourdhui()
    fin = _date(termine_le) if genre == "panne" else None
    if fin and fin < jour:
        raise Erreur("USAGE", "Une panne ne peut pas finir avant d'avoir commencé.")
    pris = {e["id"] for e in inv.entretiens}
    numero = 1 + max((int(i[2:]) for i in pris if re.fullmatch(r"EN\d+", i)), default=0)
    entree = dict(id=f"EN{numero:04d}", appareil=app.id, nom=app.nom, genre=genre, date=jour, mesure=str(mesure or "").strip(),
                  par=str(auteur if par is None else par).strip(), remarques=str(remarques or "").strip(), termine_le=fin)
    inv.entretiens.append(entree)
    if genre == "degivrage":
        _degivrage(inv, app.id)
    if genre == "maintenance":
        prevue = app.prochaine_maintenance if isinstance(app.prochaine_maintenance, date) else None
        if prochaine not in (None, ""):
            app.prochaine_maintenance = _date(prochaine, futur=True)
        elif prevue and prevue <= jour + timedelta(days=31):      # la visite attendue vient d'avoir lieu
            app.prochaine_maintenance = None
    return entree["id"]


def modifier(inv, ident, **valeurs):
    """Corrige une ligne, ou clôt une panne (termine_le). Un champ absent ne change pas."""
    e = _entree(inv, ident)
    ancien_genre, ancien_jour = e["genre"], e["date"]
    if valeurs.get("genre") not in (None, ""):
        e["genre"] = _genre(valeurs["genre"])
    if valeurs.get("jour") not in (None, ""):
        e["date"] = _date(valeurs["jour"])
    for cle in ("mesure", "par", "remarques"):
        if valeurs.get(cle) is not None:
            e[cle] = str(valeurs[cle]).strip()
    if valeurs.get("termine_le") is not None:
        e["termine_le"] = _date(valeurs["termine_le"])
    if e["genre"] != "panne":
        e["termine_le"] = None
    if e["termine_le"] and e["date"] and e["termine_le"] < e["date"]:
        raise Erreur("USAGE", "Une panne ne peut pas finir avant d'avoir commencé.")
    if "degivrage" in (ancien_genre, e["genre"]):
        _degivrage(inv, e["appareil"], ancien_jour if ancien_genre == "degivrage" else None)
    return e["id"]


def retirer(inv, ident):
    e = _entree(inv, ident)
    inv.entretiens.remove(e)
    if e["genre"] == "degivrage":
        _degivrage(inv, e["appareil"], e["date"])
    return e["id"]


def regler(inv, appareil, genre, tous_les):
    """Fixe ou retire le rythme d'un genre d'entretien pour un appareil."""
    app, genre = metier.trouver_appareil(inv, appareil), _genre(genre)
    if genre not in RYTHMES:
        raise Erreur("USAGE", "Ce genre d'entretien n'a pas de rythme.", list(RYTHMES))
    rythmes = lire_rythmes(app.rythmes_entretien)
    rythmes[genre] = lire_duree(tous_les)
    app.rythmes_entretien = ecrire_rythmes(rythmes)
    return app.id


def echeances(inv, app, aujourd_hui=None):
    """Ce qui revient pour cet appareil, le plus pressé d'abord : genre, rythme, dernier, prochain, jours, alerte."""
    aujourd_hui = aujourd_hui or aujourdhui()
    derniers = {}
    for e in inv.entretiens:
        if e["appareil"] == app.id and e["date"]:
            derniers[e["genre"]] = max(e["date"], derniers.get(e["genre"], e["date"]))
    if isinstance(app.dernier_degivrage, date):
        derniers["degivrage"] = max(app.dernier_degivrage, derniers.get("degivrage", app.dernier_degivrage))
    rythmes, res = lire_rythmes(app.rythmes_entretien), []
    for genre in RYTHMES:
        duree, dernier = rythmes.get(genre, ""), derniers.get(genre)
        fixe = app.prochaine_maintenance if genre == "maintenance" and isinstance(app.prochaine_maintenance, date) else None
        if not duree and not fixe:
            continue
        # Jamais noté : c'est à faire aujourd'hui, sans être « en retard ».
        prochain = fixe or (ajouter_duree(dernier, duree) if dernier else aujourd_hui)
        jours = (prochain - aujourd_hui).days
        periode = (prochain - dernier).days if dernier and duree and not fixe else 120
        alerte = "en_retard" if jours < 0 else "bientot" if jours <= min(30, max(0, periode // 7)) else ""
        res.append(dict(genre=genre, tous_les=duree, dernier=dernier.isoformat() if dernier else "",
                        prochain=prochain.isoformat(), jours=jours, alerte=alerte))
    return sorted(res, key=lambda x: x["jours"])


def en_panne(inv, app):
    return any(e["appareil"] == app.id and e["genre"] == "panne" and not e["termine_le"] for e in inv.entretiens)


def presenter(inv):
    """Le carnet, du plus récent au plus ancien, prêt pour l'écran."""
    noms = {a.id: a.nom for a in inv.appareils}
    iso = lambda d: d.isoformat() if isinstance(d, date) else ""    # noqa: E731
    return [dict(id=e["id"], appareil=e["appareil"], nom=noms.get(e["appareil"]) or e["nom"], parti=e["appareil"] not in noms,
                 genre=e["genre"], date=iso(e["date"]), mesure=e["mesure"], par=e["par"], remarques=e["remarques"],
                 termine_le=iso(e["termine_le"]), en_cours=e["genre"] == "panne" and not e["termine_le"])
            for e in sorted(inv.entretiens, key=lambda e: (iso(e["date"]), e["id"]), reverse=True)]
