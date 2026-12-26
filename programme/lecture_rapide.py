"""Cache mémoire des réponses de lecture, invalidé par les fichiers sources."""
from collections import OrderedDict
from pathlib import Path
from threading import RLock

from . import attente, fichiers, lecture, stockage
from .copie import Garde
from .erreurs import Erreur
from .stockage import absolu

_cache = OrderedDict()
_lots = OrderedDict()
_verrou = RLock()
_chemins, _details = {}, {}     # inventaire → ses classeurs, et le repère de Détails.xlsx quand on les a cherchés
_partage = OrderedDict()
_rapproches = {}
_memoires_partage = []          # [(rapprochement partagé, ce que les recherches en ont déjà préparé)]


def _repere(chemin):
    try:
        return str(chemin), *fichiers.repere(chemin)
    except FileNotFoundError:
        return str(chemin), None


def signature(dossier):
    """Ce qui change dès qu'un fichier de l'inventaire change. Une seule salve de questions quand rien n'a bougé."""
    dossier = Path(dossier)
    historique = dossier / "historique"
    fixes = [historique / "transaction.json", historique / "reference.json", historique / "journal.csv",
             historique / "journal-operations"]
    connus = _chemins.get(dossier, ())
    reperes = fichiers.ensemble(_repere, [*fixes, *connus])
    if reperes[0][1] is not None:
        stockage.exiger_aucune_transaction(dossier)
    classeurs = reperes[len(fixes):]
    # Détails.xlsx, le premier, dit où sont les autres. S'il a changé ou si l'un manque, on les cherche de nouveau.
    if not connus or reperes[0][1] is not None or any(r[1] is None for r in classeurs) or classeurs[0] != _details.get(dossier):
        connus = _chemins[dossier] = tuple(lecture.chemins(dossier).values())
        reperes = [reperes[0], *fichiers.ensemble(_repere, [*fixes[1:], *connus])]
        classeurs = reperes[len(fixes):]
        _details[dossier] = classeurs[0]
    return tuple(classeurs + reperes[1:len(fixes)])


def lire_lot(dossier):
    """Réutilise une lecture validée et rend une copie indépendante à chaque appel."""
    suite = attente.de(dossier)
    if suite:
        return suite.tirer()[0]
    cle = str(absolu(str(dossier)))
    with _verrou:
        avant = signature(dossier)
        entree = _lots.get(cle)
        if entree and entree[0] == avant:
            _lots.move_to_end(cle)
            return entree[1].tirer()[0]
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
                _lots[cle] = (avant, Garde(lot))
                _lots.move_to_end(cle)
                while len(_lots) > 2:
                    _lots.popitem(last=False)
                return lot
            avant = apres
        _lots.pop(cle, None)
        raise Erreur("VERROUILLE", "D'autres personnes enregistrent sans arrêt. Réessayez dans un instant.")


def lire_rapproche(dossier):
    """(lot, rapprochement) sans aucune résolution, comme `rapprocher(lire_lot(…))` : un geste sur deux porte sur
    l'inventaire que le précédent vient de laisser, déjà lu et rapproché."""
    from .rapprochement import rapprocher
    suite = attente.de(dossier)
    if suite:
        return suite.tirer()
    cle = str(absolu(str(dossier)))
    with _verrou:
        entree = _rapproches.get(cle)
        if entree and entree[0] == signature(dossier):
            return entree[1].tirer()
        lot = lire_lot(dossier)
        r = rapprocher(lot)
        _rapproches.clear()
        _rapproches[cle] = (_lots[cle][0], Garde(lot, r))
        return lot, r


def signature_lue(dossier):
    """Ce qu'étaient les fichiers quand lire_rapproche() les a lus."""
    entree = _rapproches.get(str(absolu(str(dossier))))
    return entree and entree[0]


def dernier_rapproche(dossier):
    """La même chose d'après la dernière lecture, sans rien demander au serveur ; None s'il n'y en a pas encore."""
    from .rapprochement import rapprocher
    suite = attente.de(dossier)
    if suite:
        return suite.tirer()
    cle = str(absolu(str(dossier)))
    lu, entree = _lots.get(cle), _rapproches.get(cle)
    if entree and lu and entree[0] == lu[0]:
        return entree[1].tirer()
    if not lu:
        return None
    lot = lu[1].tirer()[0]
    return lot, rapprocher(lot)


def consulter(dossier):
    """Lot et état rapproché partagés entre toutes les lectures : ne rien y modifier.
    Une opération qui écrit passe par application.consulter, qui lui donne sa propre copie."""
    from . import application
    suite = attente.de(dossier)
    if suite:
        return suite.lu
    cle = str(absolu(str(dossier)))
    with _verrou:
        avant = signature(dossier)
        entree = _partage.get(cle)
        if entree and entree[0] == avant:
            return entree[1]
        resultat = application.consulter(dossier)
        if signature(dossier) == avant:
            _partage.clear()
            _partage[cle] = (avant, resultat)
            _memoires_partage[:] = [(resultat[1], {})]
        else:
            _partage.pop(cle, None)
        return resultat


def memoire_de(lu):
    """Ce qu'une lecture partagée permet de garder d'une demande à l'autre ; oublié dès que l'inventaire change."""
    for suite in list(attente._tenus.values()):
        if suite.lu is lu:
            return suite.memoire
    return next((m for r, m in _memoires_partage if r is lu[1]), None)


def etat(dossier, annulation=None):
    from . import api, application, pdf_differe
    suite, sans = attente.de(dossier), dict(annuler=False, retablir=False, annuler_description="", retablir_description="")
    if suite:       # ni verrou d'un collègue ni PDF à jour : c'est ce programme qui tient la main
        return dict(suite.donnees(), annulation=annulation or sans, verrou=None, excel_ouvert=list(suite.marques),
                    pdf_etat=pdf_differe.statut(dossier))
    cle = str(absolu(str(dossier)))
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
    verrou = stockage.lire_verrou(dossier)
    return dict(donnees, annulation=annulation or sans,
                verrou=None if verrou and verrou.get("gestes") else verrou,     # celui-là se rend dès qu'on le demande
                 excel_ouvert=stockage.marques_excel(lecture.chemins(dossier)),
                pdf_etat=pdf_differe.rattraper(dossier, donnees["revision"], lambda: application.consulter(dossier)[1].apres))
