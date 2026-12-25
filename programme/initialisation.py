"""Création d'un inventaire vide avec une identité propre à ce laboratoire."""

import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire

from . import application, fichiers, historique, lecture, stockage
from .erreurs import Erreur


def creer(destination, langue="fr", nom=None):
    """Écrit un inventaire neuf, puis publie sa référence de départ.

    La construction se fait dans un dossier temporaire voisin et n'est renommée
    qu'une fois les classeurs et la référence prêts. Le chemin cible doit
    être neuf : aucun fichier existant n'est remplacé.
    """
    destination = Path(destination).expanduser().absolute()
    if langue not in ("fr", "en"):
        raise Erreur("USAGE", "La langue d'initialisation doit être fr ou en.")
    if destination.exists() or destination.is_symlink():
        raise Erreur("USAGE", f"Le chemin « {destination} » existe déjà. Choisissez un nouveau dossier.")

    inv, details = demos.inventaire_vide(langue)
    inv.id = str(uuid.uuid4())
    if nom is not None:
        nouveau_nom = " ".join(str(nom).split())
        if not nouveau_nom or len(nouveau_nom) > 80:
            raise Erreur("USAGE", "Le nom de l'inventaire fait entre 1 et 80 caractères.")
        inv.nom = nouveau_nom

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{destination.name}.initialisation-",
                                     dir=destination.parent) as preparation:
        temporaire = Path(preparation) / "inventaire"
        ecrire_inventaire(inv, temporaire, **details)
        lot = lecture.lire(temporaire)
        (temporaire / "historique" / "reference.json").write_text(
            json.dumps(application.reference_de(lot.inv, lot.revision), ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")

        if destination.exists() or destination.is_symlink():
            raise Erreur("USAGE", f"Le chemin « {destination} » a été créé entre-temps. Aucun fichier ne l'a remplacé.")
        try:
            stockage.insister(lambda: os.rename(temporaire, destination))
        except OSError as e:
            raise Erreur("FICHIERS_INVALIDES", f"Impossible de finaliser l'inventaire dans {destination} : {e}") from e
    return destination


def _nom_independant(nom, inventaire):
    if nom is None:
        suffixe = " (copie)" if inventaire.langue == "fr" else " (copy)"
        nom = f"{inventaire.nom[:80 - len(suffixe)]}{suffixe}"
    nom = " ".join(str(nom).split())
    if not nom or len(nom) > 80:
        raise Erreur("USAGE", "Le nom de l'inventaire fait entre 1 et 80 caractères.")
    return nom


def _sans_liens(dossier):
    if dossier.is_symlink():
        raise Erreur("FICHIERS_INVALIDES", f"Le dossier source « {dossier} » est un lien symbolique.")
    for chemin in dossier.rglob("*"):
        if chemin.is_symlink():
            raise Erreur("FICHIERS_INVALIDES", f"La copie ne suit pas le lien symbolique « {chemin} ».")


def _ignorer_transitoires(dossier, noms):
    ignore = set()
    relatif = Path(dossier)
    if relatif.name == "historique":
        ignore.update({"transaction.json", "temporaire", "operations-client"})
    if relatif.name == "" or relatif == Path("."):
        ignore.add(stockage.NOM_VERROU)
    # copytree appelle la fonction avec des chemins absolus ; le verrou est à la racine.
    if any(nom == stockage.NOM_VERROU for nom in noms):
        ignore.add(stockage.NOM_VERROU)
    ignore.add(f"{stockage.NOM_VERROU}.repris")
    return ignore


def dupliquer(source, destination, nom=None):
    """Crée une copie complète dans un autre dossier avec une nouvelle identité.

    Les IDs d'objets, les classeurs historiques et le journal sont conservés. Les reçus
    de session locale sont omis pour qu'aucune demande navigateur ne soit rejouée.
    """
    source = lecture.dossier_inventaire(Path(source).expanduser().absolute())
    destination = Path(destination).expanduser().absolute()
    source_resolu, destination_resolue = source.resolve(), destination.resolve()
    if source_resolu == destination_resolue or source_resolu in destination_resolue.parents:
        raise Erreur("USAGE", "La copie doit être créée à l'extérieur du dossier source.")
    if not source.is_dir():
        raise Erreur("FICHIERS_INVALIDES", f"Dossier source introuvable : {source}.")
    if destination.exists() or destination.is_symlink():
        raise Erreur("USAGE", f"Le chemin « {destination} » existe déjà. Choisissez un nouveau dossier.")

    stockage.exiger_aucune_transaction(source)
    lot = lecture.lire(source)
    with stockage.Verrou(source, "Cryothèque · copie indépendante", lot.delai_verrou, True) as verrou:
        stockage.exiger_aucune_transaction(source)
        lot, rapprochement = application.consulter(source)
        stockage.exiger_excel_ferme(lot.chemins)
        if rapprochement.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant de créer une copie indépendante.",
                         rapprochement.conflits)
        if rapprochement.changements:
            raise Erreur("SOURCE_MODIFIEE", "Synchronisez les saisies Excel avant de créer une copie indépendante.",
                         rapprochement.changements)

        nom_copie = _nom_independant(nom, lot.inv)
        identite = str(uuid.uuid4())
        _sans_liens(source)
        if any(c.is_symlink() for c in lot.chemins.values()):
            raise Erreur("FICHIERS_INVALIDES", "Un des classeurs est un lien symbolique.")

        destination.parent.mkdir(parents=True, exist_ok=True)
        staging_parent = Path(tempfile.mkdtemp(prefix=f".{destination.name}.copie-",
                                               dir=destination.parent))
        staging = staging_parent / "inventaire"
        try:
            shutil.copytree(source, staging, ignore=_ignorer_transitoires)
            # Les classeurs des pièces peuvent être dans le dossier de l'équipe, à côté de celui du logiciel.
            for role, chemin in lot.chemins.items():
                cible = staging / fichiers.nom_portable(lot, role)
                cible.parent.mkdir(exist_ok=True)
                if source in chemin.parents and staging / chemin.relative_to(source) != cible:
                    (staging / chemin.relative_to(source)).unlink()     # renommé par l'équipe : il reprend son nom
                if not cible.exists():
                    octets = fichiers.octets_sains(lot, role)
                    if octets is None:
                        raise Erreur("FICHIERS_INVALIDES", f"« {chemin.name} » est introuvable.")
                    cible.write_bytes(octets)
            historique.noter_origine(staging, lot.inv.id, apres=identite)

            def renommer(ctx):
                ctx.inv.id, ctx.inv.nom = identite, nom_copie

            # L'enregistrement ordinaire réécrit chaque classeur avec la nouvelle identité.
            application.executer(staging, renommer, appliquer=True, auteur="Cryothèque", origine="logiciel",
                                 operation_id=f"OP-COPIE-{uuid.uuid4().hex[:12]}")
            stockage.ajouter_journal(staging, [dict(
                date=datetime.now().isoformat(timespec="seconds"), auteur="Cryothèque", origine="logiciel",
                operation=f"OP-COPIE-{identite[:8]}", effet=1, objet=identite, adresse="",
                champ="copie indépendante", avant=lot.inv.id, apres=identite)])

            verrou.verifier()
            stockage.exiger_excel_ferme(lot.chemins)
            if any(stockage.empreinte_fichier(chemin) != lot.empreintes.get(role)
                   for role, chemin in lot.chemins.items()):
                raise Erreur("SOURCE_MODIFIEE", "L'inventaire source a changé pendant la copie. Recommencez.")
            if destination.exists() or destination.is_symlink():
                raise Erreur("USAGE", f"Le chemin « {destination} » a été créé entre-temps. Aucun fichier ne l'a remplacé.")
            stockage.insister(lambda: os.rename(staging, destination))
        finally:
            shutil.rmtree(staging_parent, ignore_errors=True)
    return destination
