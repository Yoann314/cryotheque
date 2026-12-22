"""Cache mémoire des réponses de lecture, invalidé par les fichiers sources."""
from collections import OrderedDict
from copy import deepcopy
from pathlib import Path
from threading import RLock

from . import lecture, stockage
from .erreurs import Erreur

_cache = OrderedDict()
_lots = OrderedDict()
_verrou = RLock()
_recherche = OrderedDict()
_verrou_recherche = RLock()


def signature(dossier):
    dossier = Path(dossier).resolve()
    stockage.exiger_aucune_transaction(dossier)
    chemins = list(lecture.chemins(dossier).values())
    chemins += [dossier / "historique" / "reference.json", dossier / "historique" / "journal.csv",
                dossier / "historique" / "journal-operations"]
    def etat(p):
        try:
            s = p.stat()
            return str(p), s.st_mtime_ns, s.st_size, s.st_ino
        except FileNotFoundError:
            return str(p), None
    return tuple(etat(p) for p in chemins)


def lire_lot(dossier):
    """Réutilise une lecture validée et rend une copie indépendante à chaque appel."""
    cle = str(Path(dossier).resolve())
    with _verrou:
        avant = signature(dossier)
        entree = _lots.get(cle)
        if entree and entree[0] == avant:
            _lots.move_to_end(cle)
            return deepcopy(entree[1])
        for _essai in range(5):
            # Un autre poste a pu enregistrer pendant la lecture : des classeurs d'avant et d'après mélangés
            # passeraient pour des saisies faites dans Excel. On relit jusqu'à tenir un état d'un seul tenant.
            try:
                lot = lecture.lire(dossier)
            except (Erreur, OSError):
                if signature(dossier) == avant:
                    raise
                lot = None
            apres = signature(dossier)
            if lot is not None and apres == avant:
                _lots[cle] = (avant, deepcopy(lot))
                _lots.move_to_end(cle)
                while len(_lots) > 2:
                    _lots.popitem(last=False)
                return lot
            avant = apres
        _lots.pop(cle, None)
        raise Erreur("VERROUILLE", "D'autres personnes enregistrent sans arrêt. Réessayez dans un instant.")


def _inventaire_recherche(dossier):
    """État rapproché réservé aux recherches en lecture seule."""
    from . import application
    cle = str(Path(dossier).resolve())
    with _verrou_recherche:
        avant = signature(dossier)
        entree = _recherche.get(cle)
        if entree and entree[0] == avant:
            _recherche.move_to_end(cle)
            return entree[1]
        _, rapproche = application.consulter(dossier)
        if signature(dossier) == avant:
            _recherche[cle] = (avant, rapproche.apres)
            _recherche.move_to_end(cle)
            while len(_recherche) > 1:
                _recherche.popitem(last=False)
        else:
            _recherche.pop(cle, None)
        return rapproche.apres


def etat(dossier, annulation=None):
    from . import api, pdf_differe
    cle = str(Path(dossier).resolve())
    with _verrou:
        avant = signature(dossier)
        entree = _cache.get(cle)
        if not entree or entree[0] != avant:
            donnees = api.etat(dossier)
            apres = signature(dossier)
            if apres == avant:
                _cache[cle] = (avant, donnees)
                _cache.move_to_end(cle)
                while len(_cache) > 4:
                    _cache.popitem(last=False)
            else:
                _cache.pop(cle, None)
        else:
            donnees = entree[1]
            _cache.move_to_end(cle)
    return dict(donnees, annulation=annulation or dict(annuler=False, retablir=False,
                annuler_description="", retablir_description=""),
                verrou=stockage.lire_verrou(dossier), excel_ouvert=stockage.marques_excel(lecture.chemins(dossier)),
                pdf_etat=pdf_differe.statut(dossier, donnees["revision"]))
