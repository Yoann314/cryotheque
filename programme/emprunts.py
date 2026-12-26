"""Prêts : ce qui sort chez quelqu'un, et son retour à sa place d'origine."""

from datetime import date

from . import metier
from .erreurs import Erreur
from .horloge import aujourdhui


def _liste(valeur, manque):
    ids = [str(x).strip() for x in (valeur if isinstance(valeur, list) else [valeur]) if str(x or "").strip()]
    if not ids:
        raise Erreur("USAGE", manque)
    return list(dict.fromkeys(ids))


def _un(ids, demande):
    """Une demande pour un seul objet répond par un seul numéro ; une liste, par une liste."""
    return ids if isinstance(demande, list) else ids[0]


def emprunter(inv, objets, emprunteur, retour_prevu=None, remarques=""):
    """Note un prêt par objet (boîte ou tube) ; un tube prêté est sorti, sa place lui reste réservée."""
    texte = str(retour_prevu or "").strip()
    try:
        prevu = date.fromisoformat(texte) if texte else None
    except ValueError:
        raise Erreur("USAGE", "Date de retour invalide (attendu AAAA-MM-JJ).")
    if prevu and prevu < aujourdhui():
        raise Erreur("USAGE", "La date de retour prévue ne peut pas être passée.")
    crees = []
    for objet in _liste(objets, "Indiquez la boîte ou le tube à prêter."):
        tube = next((t for t in inv.tubes if metier.normaliser(t.id) == metier.normaliser(objet)), None)
        boite = None if tube else metier.trouver_boite(inv, objet)
        if metier.emprunt_actif(inv, (tube or boite).id):
            raise Erreur("USAGE", "Cet objet a déjà un emprunt en cours.")
        if tube:
            if tube.statut != "present":
                raise Erreur("USAGE", "Seul un tube présent peut être emprunté.")
            metier.modifier_tube(inv, tube.id, statut="sorti")
            origine = dict(adresse_origine=inv.adresse_tube(tube), boite_origine=tube.boite,
                           position_origine=inv.position_texte(tube))
        else:
            origine = dict(adresse_origine=metier.adresse(inv, boite), boite_origine="", position_origine="")
        pris = {e["id"] for e in inv.emprunts}
        numero = 1
        while f"EM{numero:04d}" in pris:
            numero += 1
        inv.emprunts.append(dict(id=f"EM{numero:04d}", objet=(tube or boite).id, nom=tube.nom if tube else boite.contenu,
                                 emprunteur=str(emprunteur).strip(), sorti_le=aujourdhui(), retour_prevu=prevu, rendu_le=None,
                                 remarques=str(remarques or "").strip(), **origine))
        crees.append(inv.emprunts[-1]["id"])
    return _un(crees, objets)


def rendre(inv, demandes):
    """Enregistre le retour : l'objet retrouve sa place d'origine."""
    rendus = []
    for ident in _liste(demandes, "Indiquez l'emprunt à rendre."):
        emprunt = next((e for e in inv.emprunts if e["id"] == ident), None)
        if not emprunt or emprunt.get("rendu_le"):
            raise Erreur("INTROUVABLE", f"Aucun emprunt en cours « {ident} ».")
        tube = next((t for t in inv.tubes if t.id == emprunt["objet"]), None)
        boite = next((b for b in inv.boites if b.id == emprunt["objet"]), None)
        if tube:
            if tube.statut not in ("present", "sorti"):
                raise Erreur("USAGE", "Le tube n'est plus dans un état compatible avec un retour d'emprunt.")
            boite_origine = emprunt.get("boite_origine") or tube.boite
            position_origine = emprunt.get("position_origine") or None
            if tube.boite != boite_origine or inv.position_texte(tube) != (position_origine or ""):
                metier.deplacer_tube(inv, tube.id, boite_origine, position_origine, retour_emprunt=emprunt["id"])
            if tube.statut == "sorti":
                metier.modifier_tube(inv, tube.id, statut="present")   # clôt aussi l'emprunt
            else:
                emprunt["rendu_le"] = aujourdhui()
        else:
            origine = emprunt.get("adresse_origine")
            if boite and origine and metier.normaliser(metier.adresse(inv, boite)) != metier.normaliser(origine):
                metier.deplacer(inv, boite.id, origine, retour_emprunt=emprunt["id"])
            emprunt["rendu_le"] = aujourdhui()   # objet effacé depuis : le prêt se clôt quand même
        rendus.append(ident)
    return _un(rendus, demandes)
