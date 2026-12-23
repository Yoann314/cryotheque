"""Index de lecture des positions, et copie des classeurs des appareils dans un autre dossier."""
import hashlib
import json
from pathlib import Path

from . import fichiers
from .erreurs import Erreur


def indexer(inv):
    from .metier import cle_place
    appareils = {a.id: a for a in inv.appareils}
    pieces, boites, tubes = {}, {}, {}
    for a in inv.appareils:
        pieces.setdefault(a.piece or "", []).append(a.id)
    for b in inv.boites:
        cle = (b.appareil, *cle_place(b))
        if cle in boites:
            raise Erreur("CONFLIT", f"Plusieurs boîtes à la position {cle}.")
        boites[cle] = b.id
    for t in inv.tubes:
        if t.statut not in ("present", "sorti"):
            continue
        cle = (t.boite, t.ligne, t.colonne)
        if cle in tubes:
            raise Erreur("CONFLIT", f"Plusieurs tubes à la position {cle}.")
        tubes[cle] = t.id
    return dict(appareils=appareils, pieces=pieces, boites=boites, tubes=tubes)


def exporter(dossier_source, destination):
    """Un dossier par pièce, un classeur par appareil, dans leur état actuel. La destination doit être neuve."""
    from .application import consulter
    source, destination = Path(dossier_source).resolve(), Path(destination).resolve()
    if destination == source or source in destination.parents:
        raise Erreur("USAGE", "Choisissez un nouveau dossier extérieur à l'inventaire.")
    lot, rapprochement = consulter(source)
    if rapprochement.conflits:
        raise Erreur("CONFLIT", "Résolvez les conflits avant l'export.", rapprochement.conflits)
    inv, ecrits = rapprochement.apres, []
    indexer(inv)
    destination.mkdir(parents=False, exist_ok=False)
    noms = {a.id: a for a in inv.appareils}
    for role, chemin in fichiers.chemins_prevus(inv, lot.registre).items():
        a = noms[fichiers.ident(role)]
        octets, _cases, _grilles = fichiers.construire(inv, a.id, chemin, lot.revision, lot.suivi)
        (destination / chemin).parent.mkdir(exist_ok=True)
        (destination / chemin).write_bytes(octets)
        ecrits.append(dict(appareil=a.id, nom=a.nom, piece=a.piece or "", chemin=chemin,
                           sha256=hashlib.sha256(octets).hexdigest()))
    manifeste = dict(format="cryotheque-plans-controle-v2", inventaire_id=inv.id, revision_source=lot.revision,
                     fichiers=ecrits)
    (destination / "manifest.json").write_text(json.dumps(manifeste, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifeste
