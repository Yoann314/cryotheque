"""Durée de garde : jusqu'à quand conserver une boîte ou un tube, et ce qu'il est temps d'éliminer.

Trois façons de le dire, de la plus précise à la plus générale : une date sur le tube, une date sur sa boîte,
une durée pour tout un type d'échantillon, comptée depuis la congélation (à défaut l'ajout, puis l'entrée de la boîte).
Un tube ou une boîte « précieux » échappe à la durée de son type : il ne sort que sur une date écrite pour lui.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from . import metier
from .erreurs import Erreur
from .lecture import normaliser

MOIS_MAX = 1200


def plus_mois(jour, mois):
    """Même jour, des mois plus tard (31 janvier + 1 mois = 28 ou 29 février)."""
    annee, rang = divmod(jour.year * 12 + jour.month - 1 + mois, 12)
    if annee > 9999:
        return date.max
    return date(annee, rang + 1, min(jour.day, monthrange(annee, rang + 1)[1]))


def lire_date(valeur):
    """Date saisie, ou None pour la retirer."""
    texte = str(valeur or "").strip()
    try:
        return date.fromisoformat(texte) if texte else None
    except ValueError:
        raise Erreur("USAGE", f"Date de garde invalide : « {texte} » (attendu AAAA-MM-JJ).")


def lire_mois(valeur):
    """Durée saisie en mois, ou None pour la retirer."""
    texte = str(valeur if valeur is not None else "").strip()
    try:
        mois = int(texte or 0)
    except ValueError:
        mois = -1
    if not 0 <= mois <= MOIS_MAX:
        raise Erreur("USAGE", "La durée de garde est un nombre de mois, de 1 à 1200 (0 ou vide pour la retirer).")
    return mois or None


def fixer_duree(inv, type_, mois):
    from . import structure
    ty = structure.trouver_type(inv, type_)
    mois = lire_mois(mois)
    ty.pop("garde_mois", None)
    if mois:
        ty["garde_mois"] = mois
    return ty


class Echeances:
    """Fin de garde des tubes et des boîtes d'un inventaire ; ne coûte rien quand personne ne s'en sert."""

    def __init__(self, inv):
        self.durees = {normaliser(ty["nom"]): ty["garde_mois"] for ty in inv.types if ty.get("garde_mois")}
        self.par_type = {}

    def _duree(self, type_echantillon):
        if type_echantillon not in self.par_type:
            self.par_type[type_echantillon] = self.durees.get(normaliser(type_echantillon))
        return self.par_type[type_echantillon]

    def tube(self, t, boite):
        """(date de fin, d'où elle vient : tube, boite ou type), ou (None, "")."""
        if isinstance(t.garder_jusqu_au, date):
            return t.garder_jusqu_au, "tube"
        if isinstance(boite.garder_jusqu_au, date):
            return boite.garder_jusqu_au, "boite"
        if self.durees and not t.precieux and boite.etat != "precieuse":
            mois = self._duree(t.type_echantillon)
            depart = next((d for d in (t.date_congelation, t.date_ajout, boite.date_entree) if isinstance(d, date)), None)
            if mois and depart:
                return plus_mois(depart, mois), "type"
        return None, ""

    def boite(self, b, tubes):
        """Fin de garde de la boîte entière : la plus tardive de ses tubes ; sa propre date si elle est vide."""
        if not tubes:
            return b.garder_jusqu_au if isinstance(b.garder_jusqu_au, date) else None
        fins = [self.tube(t, b)[0] for t in tubes]
        return max(fins) if all(fins) else None


def a_eliminer(inv, jours=0, personne=""):
    """Ce dont la durée de garde est passée (ou le sera dans « jours » jours), boîte par boîte, dans l'ordre des emplacements."""
    try:
        jours = int(str(jours or 0).strip())
    except ValueError:
        jours = -1
    if not 0 <= jours <= 3660:
        raise Erreur("USAGE", "Le délai est un nombre de jours, de 0 à 3660.")
    limite = date.today() + timedelta(days=jours)
    echeances, contenu = Echeances(inv), defaultdict(list)
    for t in inv.tubes:
        if t.statut in metier.STATUTS_PRESENTS:
            contenu[t.boite].append(t)
    voulue = metier.tag_connu(inv, personne) if personne else None
    if personne and not voulue:
        raise Erreur("INTROUVABLE", f"Propriétaire « {personne} » introuvable.")
    lots = []
    for b in inv.boites:
        tubes, fin = contenu.get(b.id, []), None
        depasses = [(t, *echeances.tube(t, b)) for t in tubes]
        depasses = [(t, d, d_ou) for t, d, d_ou in depasses if d and d < limite]
        if voulue:
            boite_a_elle = voulue.nom in b.tags or voulue.nom in inv.tags_herites_boite(b)
            depasses = [x for x in depasses if voulue.nom in x[0].tags or (boite_a_elle and x[0].heriter_tags)]
        fin = echeances.boite(b, tubes)
        entiere = bool(fin and fin < limite) and (len(depasses) == len(tubes)) and (bool(tubes) or not voulue or boite_a_elle)
        if not depasses and not entiere:
            continue
        lots.append(dict(boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), entiere=entiere,
                         fin=(fin if entiere else min(d for _t, d, _o in depasses)).isoformat(),
                         risque="" if b.risque == "aucun" else b.risque, pretee=bool(metier.emprunt_actif(inv, b.id)),
                         tubes=[dict(tube=t.id, nom=t.nom, position=metier.texte_position(inv, b.gabarit, t.ligne, t.colonne, b), type=t.type_echantillon,
                                     fin=d.isoformat(), selon=d_ou, risque="" if t.risque == "aucun" else t.risque,
                                     prete=bool(metier.emprunt_actif(inv, t.id))) for t, d, d_ou in depasses]))
    lots.sort(key=lambda x: (normaliser(x["adresse"]), x["boite"]))
    return dict(jusqu_au=limite.isoformat(), tubes=sum(len(x["tubes"]) for x in lots), boites_entieres=sum(x["entiere"] for x in lots),
                durees={ty["nom"]: ty["garde_mois"] for ty in inv.types if ty.get("garde_mois")}, lots=lots)


def eliminer(c, objets):
    """Note ce qui a été détruit : un tube reste dans l'inventaire comme « jeté », une boîte entière va à la corbeille avec ses tubes."""
    inv = c.inv
    if not isinstance(objets, list) or not objets:
        raise Erreur("USAGE", "Choisissez au moins une boîte ou un tube.")
    boites, tubes = {b.id: b for b in inv.boites}, {t.id: t for t in inv.tubes}
    ids = list(dict.fromkeys(str(x).strip().upper() for x in objets))
    inconnus = [x for x in ids if x not in boites and x not in tubes]
    if inconnus:
        raise Erreur("INTROUVABLE", f"« {inconnus[0]} » n'existe plus dans l'inventaire.")
    vides = {x for x in ids if x in boites}
    for t in inv.tubes:
        if t.id in ids or t.boite in vides:
            if metier.emprunt_actif(inv, t.id) or metier.emprunt_actif(inv, t.boite):
                raise Erreur("USAGE", f"Le tube {t.id} ou sa boîte est emprunté ; enregistrez son retour avant de le jeter.")
    for x in ids:
        if x in tubes and tubes[x].boite not in vides and tubes[x].statut in metier.STATUTS_PRESENTS:
            metier.modifier_tube(inv, x, statut="jete")
    for x in vides:
        c.retirer(x)
    return ids
