"""Reprendre une sauvegarde complète dans l'inventaire ouvert : ses boîtes et ses tubes, puis son historique.

L'archive est lue sur le disque, sans passer par le navigateur : aucune limite de taille. L'état remplacé reste
dans l'historique, comme après tout enregistrement. Le journal et les états d'avant ne sont repris que s'ils parlent
bien de cet inventaire : le même, ou un inventaire encore vide. Sinon « BX12 » désignerait deux boîtes à la fois.
"""
import hashlib
import json
import re
import shutil
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import fichiers as fichiers_classeurs, historique, importation, lecture, noms_reseau, sauvegarde, stockage
from .erreurs import Erreur

ARCHIVES_MAX = 400
DATE = re.compile(r"(\d{4}-\d\d-\d\d)(?: (\d\d)h(\d\d))?")
JOINTS = ("labguru.json", "tournees.json")     # réglages gardés avec l'historique, repris s'ils manquent


def chercher(chemin):
    """Les sauvegardes d'un dossier et de ses sous-dossiers (ou ce fichier), de la plus récente à la plus ancienne."""
    chemin = noms_reseau.preparer(Path(str(chemin or "").strip().strip('"')).expanduser())
    if not chemin.is_absolute() or not chemin.exists():
        raise Erreur("INTROUVABLE", "Ce dossier n'existe pas sur cet ordinateur.")
    if chemin.is_file():
        candidats = [chemin]
    else:
        try:
            candidats = [p for motif in ("*.zip", "*/*.zip") for p in chemin.glob(motif)
                         if not p.name.startswith(".") and p.parent.name != sauvegarde.ETATS and p.is_file()]
        except OSError as e:
            raise Erreur("INTROUVABLE", "Ce dossier ne peut pas être lu.") from e
    candidats = sorted(candidats, key=lambda p: (_date(p), p.name), reverse=True)[:ARCHIVES_MAX]
    return [d for d in fichiers_classeurs.ensemble(decrire, candidats) if d]


def _date(chemin):
    trouvee = DATE.match(chemin.name)
    if trouvee:
        jour, heure, minute = trouvee.groups()
        return f"{jour}T{heure or '00'}:{minute or '00'}"
    return datetime.fromtimestamp(chemin.stat().st_mtime).strftime("%Y-%m-%dT%H:%M")


def decrire(chemin):
    """Ce qu'une archive dit d'elle-même, sans l'ouvrir en entier ; None si ce n'est pas une sauvegarde."""
    try:
        with zipfile.ZipFile(chemin) as z:
            info = z.getinfo("manifeste.json")
            if info.file_size > 16 * 1024**2:
                return None
            m = json.loads(z.read(info))
        if m.get("format") != "CryothequeSauvegarde":
            return None
        contenu = m.get("contenu") if isinstance(m.get("contenu"), dict) else {}
        return dict(chemin=str(chemin), nom=chemin.name, date=_date(chemin), taille=chemin.stat().st_size,
                    inventaire=str(contenu.get("nom") or ""), **{k: contenu.get(k) for k in ("appareils", "boites", "tubes")})
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile):
        return None


class Copie:
    """Une sauvegarde vérifiée et dépliée dans un dossier provisoire."""

    def __init__(self, archive, dossier):
        self.archive, self.dossier = Path(archive), dossier
        with zipfile.ZipFile(archive) as z:
            infos = [i for i in z.infolist() if i.filename == "manifeste.json"]
            self.voisins = sauvegarde.etats_voisins(archive, json.loads(z.read(infos[0]))) if infos else {}
        self.faite = datetime(*infos[0].date_time) if infos else None
        self.identite = lecture.lire(dossier).inv.id
        self.lot = importation.lire_dossier(dossier)
        self.empreinte = stockage.empreinte_fichier(archive)
        self.avec_historique = False

    def remplacer(self, dossier, ctx):
        """L'opération : l'inventaire de l'archive prend la place de celui qui est ouvert."""
        meme = ctx.inv.id == self.identite or historique.meme_origine(dossier, ctx.inv.id, self.identite)
        vide = not (ctx.inv.appareils or ctx.inv.boites or ctx.inv.tubes or ctx.inv.objets_poses)
        self.avec_historique = bool(self.faite) and (meme or vide)
        operations = {l["operation"] for l in stockage.lire_journal(self.dossier)} if self.avec_historique else ()
        return dict(importation.remplacer(ctx, self.lot, self.empreinte), operations=len(operations),
                    autre=bool(self.faite) and not self.avec_historique)

    def rendre_historique(self, dossier):
        """Le journal et les états d'avant rejoignent ceux de l'inventaire. Sans effet s'ils y sont déjà."""
        if not self.avec_historique:
            return
        dossier = Path(dossier)
        actuel, ancien = dossier / "historique", self.dossier / "historique"
        with stockage.Verrou(dossier, "sauvegarde", reprendre=True):
            nouveau = stockage.joindre_journal(dossier, self.dossier)
            connues = {p.name for p in (actuel / "sauvegardes").iterdir()} if (actuel / "sauvegardes").is_dir() else set()
            if (ancien / "sauvegardes").is_dir():
                for etat in sorted((ancien / "sauvegardes").iterdir()):
                    if etat.name not in connues:
                        nouveau = True
                        _poser(actuel / "sauvegardes" / etat.name, lambda cible, etat=etat: shutil.copytree(etat, cible))
            for nom, archive in self.voisins.items():
                if nom not in connues:
                    nouveau = True
                    try:
                        _poser(actuel / "sauvegardes" / nom, lambda cible, archive=archive: sauvegarde.deballer_etat(archive, cible))
                    except (ValueError, zipfile.BadZipFile):       # un état abîmé ne prive pas des autres
                        continue
            if not nouveau:
                return
            # Les états d'avant ne gardent que les classeurs qui ont changé ensuite : celui-ci leur rend les autres.
            instant = f"{self.faite:%Y-%m-%d_%H%M%S}_copie-{self.empreinte[:12]}"
            if instant not in connues:
                _poser(actuel / "sauvegardes" / instant, self._ecrire_etat)
            for nom in JOINTS:
                if (ancien / nom).is_file() and not (actuel / nom).exists():
                    shutil.copyfile(ancien / nom, actuel / nom)
            historique.reprendre_origines(dossier, self.dossier, self.identite, lecture.lire(dossier).inv.id)

    def _ecrire_etat(self, cible):
        lot = lecture.lire(self.dossier)
        gardes = {}
        for role in lot.chemins:
            nom, octets = fichiers_classeurs.nom_portable(lot, role), fichiers_classeurs.octets_sains(lot, role)
            if octets is None:
                continue
            (cible / nom).parent.mkdir(parents=True, exist_ok=True)
            (cible / nom).write_bytes(octets)
            gardes[role] = dict(chemin=nom, empreinte=lecture.empreinte(octets), ici=True)
        if lot.octets_reference is not None:
            (cible / "reference.json").write_bytes(lot.octets_reference)
        if not lot.ancien:
            (cible / stockage.MANIFESTE_SAUVEGARDE).write_text(json.dumps(
                dict(format=1, inventaire=lot.inv.id, fichiers=gardes), ensure_ascii=False, indent=1), encoding="utf-8")


def _poser(cible, ecrire):
    """Un dossier entier ou rien : interrompu, il ne laisse pas un état à moitié copié."""
    cible.parent.mkdir(parents=True, exist_ok=True)
    provisoire = cible.with_name(f".{uuid.uuid4().hex}")
    try:
        ecrire(provisoire)
        stockage.insister(lambda: provisoire.rename(cible))
    finally:
        shutil.rmtree(provisoire, ignore_errors=True)


@contextmanager
def ouvrir(fichier):
    archive = noms_reseau.preparer(Path(str(fichier or "")).expanduser())
    if not archive.is_absolute() or not archive.is_file():
        raise Erreur("INTROUVABLE", "Cette sauvegarde n'existe plus.")
    with tempfile.TemporaryDirectory(prefix="cryo-reprise-") as provisoire:
        try:
            yield Copie(archive, sauvegarde.restaurer(archive, Path(provisoire) / "copie", etats=False))
        finally:
            stockage.oublier_journal(provisoire)


def identifiant(chemin):
    """Ce que la page envoie à la place d'un chemin : elle ne peut désigner que ce qu'on lui a montré."""
    return hashlib.sha256(str(chemin).encode("utf-8", "surrogatepass")).hexdigest()[:16]
