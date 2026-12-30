"""Consultation et chargement isolé des états conservés dans les sauvegardes.

Une sauvegarde ne garde que les classeurs que l'enregistrement a remplacés. Les autres se retrouvent, d'après leur
empreinte, dans les sauvegardes suivantes ou dans les copies de contrôle. Les anciennes sauvegardes, complètes, se
lisent comme avant.
"""

import hashlib
import json
import re
import tempfile
from pathlib import Path

from . import etats_avant as etats, lecture, stockage
from .erreurs import Erreur
from .fichiers import ensemble
from .rapprochement import rapprocher


NOM_SAUVEGARDE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}_.+$")
ORIGINES = "origines.json"      # identités d'avant d'un inventaire dupliqué : ses anciennes sauvegardes restent les siennes


def _etat(dossier, ident):
    """(état, {rôle: (nom, empreinte ou None, nom dans l'état ou None s'il est gardé ailleurs)})."""
    ident = str(ident or "")
    if not ident or Path(ident).name != ident or ident in (".", ".."):
        raise Erreur("USAGE", "Identifiant de sauvegarde invalide.")
    racine = etats.racine(dossier)
    etat = next((e for e in (etats.Etat(racine / f"{ident}.zip"), etats.Etat(racine / ident)) if e.existe()), None)
    if etat is None:
        raise Erreur("INTROUVABLE", f"Sauvegarde « {ident} » introuvable.")
    manifeste = stockage.lire_manifeste(etat)
    if manifeste is None:
        try:
            fichiers = {role: (c.name, None, c.name) for role, c in lecture.chemins(etat.chemin).items()}
        except Erreur:
            raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » est incomplète.")
        if set(fichiers) != set(lecture.ROLES):
            raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » est incomplète.")
    else:
        fichiers = {role: (f["chemin"], f["empreinte"], f["chemin"] if f.get("ici") else None)
                    for role, f in manifeste.items()}
    # Un état en un seul fichier a été écrit d'un coup, avec sa somme de contrôle : inutile de l'ouvrir pour le lister.
    if not etat.reuni and (any(n is not None and not etat.contient(n) for _nom, _empreinte, n in fichiers.values())
                           or (etat.chemin / etats.REFERENCE).is_symlink()):
        raise Erreur("FICHIERS_INVALIDES", f"La sauvegarde « {ident} » est incomplète ou contient un lien vers "
                     "un fichier externe.")
    return etat, fichiers


def _reference(etat):
    try:
        return etat.lire(etats.REFERENCE)
    except (OSError, ValueError):
        return None


def empreinte(dossier, ident):
    """Empreinte des classeurs : elle lie l'aperçu à sa source précise."""
    return _empreinte(*_etat(dossier, ident))


def _empreinte(etat, fichiers):
    h = hashlib.sha256()
    for role in sorted(fichiers):
        nom, connue, dedans = fichiers[role]
        h.update(f"{role}:{nom}:{connue or lecture.empreinte(etat.lire(dedans))}\0".encode("utf-8"))
    reference = _reference(etat)
    h.update(f"reference:{None if reference is None else lecture.empreinte(reference)}".encode("utf-8"))
    return h.hexdigest()


def lister(dossier):
    """Liste les sauvegardes lisibles, de la plus récente à la plus ancienne."""
    def decrire(etat):
        try:
            _etat(dossier, etat.nom)
            date_texte, heure, operation = etat.nom.split("_", 2)
            return dict(id=etat.nom, date=f"{date_texte} {heure[:2]}:{heure[2:4]}:{heure[4:6]}",
                        operation=operation, modifie_le=etat.chemin.stat().st_mtime)
        except (Erreur, OSError):
            return None
    lignes = [l for l in ensemble(decrire, etats.dates(dossier)) if l]
    return sorted(lignes, key=lambda x: (x["date"], x["id"]), reverse=True)


def lire(dossier, ident, empreinte_attendue=None):
    """Charge les classeurs de sauvegarde sans modifier l'inventaire courant."""
    etat, fichiers = _etat(dossier, ident)
    actuelle = _empreinte(etat, fichiers)
    if empreinte_attendue and actuelle != empreinte_attendue:
        raise Erreur("SOURCE_MODIFIEE", "La sauvegarde a changé depuis l'aperçu. Recommencez.")
    contenus = {}
    for role, (nom, connue, dedans) in fichiers.items():
        try:
            octets = etat.lire(dedans) if dedans else None
        except (OSError, ValueError):
            octets = None
        if connue and (octets is None or lecture.empreinte(octets) != connue):
            octets = stockage.retrouver_octets(dossier, role, connue)
        if octets is None:
            raise Erreur("FICHIERS_INVALIDES", f"« {nom} » de cette sauvegarde n'existe plus. Choisissez-en une autre.")
        contenus[nom] = octets
    with tempfile.TemporaryDirectory(prefix="cryotheque-historique-") as temporaire:
        cible = Path(temporaire)
        for nom, octets in contenus.items():
            (cible / nom).parent.mkdir(exist_ok=True)
            (cible / nom).write_bytes(octets)
        reference = _reference(etat)
        if reference is not None:
            (cible / "historique").mkdir()
            (cible / "historique" / "reference.json").write_bytes(reference)
        lot = lecture.lire(cible)
        r = rapprocher(lot)
        if r.conflits:
            raise Erreur("FICHIERS_INVALIDES", "La sauvegarde contient des conflits et ne peut pas être restaurée.",
                         r.conflits)
        lot.inv = r.apres
        lot.inv.id = _identite(dossier, lot.inv.id)
        return lot


def _identite(dossier, ident):
    """Identité actuelle d'une sauvegarde faite avant la duplication de l'inventaire."""
    try:
        origines = json.loads((Path(dossier) / "historique" / ORIGINES).read_text(encoding="utf-8"))
        return origines["identite"] if ident in origines["avant"] else ident
    except (OSError, ValueError, KeyError, TypeError):
        return ident


def _anciennes(dossier):
    try:
        lues = json.loads((Path(dossier) / "historique" / ORIGINES).read_text(encoding="utf-8"))["avant"]
        return [i for i in lues if isinstance(i, str)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def meme_origine(dossier, actuelle, autre):
    """Cette identité est-elle une ancienne identité de cet inventaire ?"""
    return _identite(dossier, autre) == actuelle


def noter_origine(dossier, *avant, apres):
    fichier = Path(dossier) / "historique" / ORIGINES
    toutes = list(dict.fromkeys(i for i in (*_anciennes(dossier), *avant) if i != apres))
    if toutes:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(json.dumps(dict(identite=apres, avant=toutes), indent=1), encoding="utf-8")


def reprendre_origines(dossier, source, identite, apres):
    """L'historique d'un autre dossier vient d'être repris : ses états portent encore ses identités."""
    noter_origine(dossier, *_anciennes(source), identite, apres=apres)
