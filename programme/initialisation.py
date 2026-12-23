"""Création d'un inventaire vide avec une identité propre à ce laboratoire."""

import json
import os
import shutil
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from modeles.generateur import demos, schema
from modeles.generateur.ecriture import ecrire_inventaire
from modeles.generateur.texte_securise import ecrire_cellule

from . import application, excel, historique, lecture, metier, stockage
from .erreurs import Erreur


def creer(destination, langue="fr", nom=None):
    """Écrit un inventaire neuf, puis publie sa référence de départ.

    La construction se fait dans un dossier temporaire voisin et n'est renommée
    qu'une fois les trois classeurs et la référence prêts. Le chemin cible doit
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
        photo = metier.photo(lot.inv)
        _, zones = excel.construire_plans(lot, lot.inv, set(), lot.revision, lot.inv.auteur)
        reference = dict(inventaire_id=lot.inv.id, revision=lot.revision,
                         boites=photo["boites"], objets_poses=photo["objets_poses"], tags=photo["tags"],
                         configuration=photo["config"], zones_plans=zones)
        (temporaire / "historique" / "reference.json").write_text(
            json.dumps(reference, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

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


def _changer_identite_classeur(chemin, identite, nom, revision=None, date=None):
    from openpyxl import load_workbook

    wb = load_workbook(chemin)
    if "_Cryotheque" not in wb.sheetnames:
        raise Erreur("FICHIERS_INVALIDES", f"Métadonnées absentes dans « {chemin.name} ».")
    ws = wb["_Cryotheque"]
    valeurs = {"inventaire_id": identite, "inventaire_nom": nom}
    if revision is not None:
        valeurs.update(revision=revision, enregistre_le=date, enregistre_par="Cryothèque")
    trouvees = set()
    for ligne in range(2, ws.max_row + 1):
        cle = str(ws.cell(ligne, 1).value or "")
        if cle in valeurs:
            ecrire_cellule(ws.cell(ligne, 2), valeurs[cle])
            trouvees.add(cle)
    if trouvees != set(valeurs):
        raise Erreur("FICHIERS_INVALIDES", f"Métadonnées incomplètes dans « {chemin.name} ».")
    if any(lecture.texte(cle) == "classeur" and role == "configuration"
           for cle, role in ws.iter_rows(min_row=2, max_col=2, values_only=True)):
        parametres = lecture.feuille(wb, "inventaire")
        colonnes = lecture.entetes(parametres, schema.COLS_INVENTAIRE)
        for n, ligne in lecture.lire_tableau(parametres, schema.COLS_INVENTAIRE):
            if lecture.texte(ligne.get("cle")) == "nom":
                ecrire_cellule(parametres.cell(n, colonnes["valeur"]), nom)
    wb.save(chemin)


def _changer_reference(chemin, identite, revision=None):
    if not chemin.is_file():
        return
    try:
        reference = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Erreur("FICHIERS_INVALIDES", f"Référence illisible dans « {chemin} » : {e}.") from e
    if not isinstance(reference, dict):
        raise Erreur("FICHIERS_INVALIDES", f"Référence illisible dans « {chemin} ».")
    reference["inventaire_id"] = identite
    if revision is not None:
        reference["revision"] = revision
    chemin.write_text(json.dumps(reference, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def dupliquer(source, destination, nom=None):
    """Crée une copie complète dans un autre dossier avec une nouvelle identité.

    Les IDs d'objets, les classeurs historiques et le journal sont conservés. Les
    références historiques sont rattachées à la nouvelle identité et les reçus de
    session locale sont omis pour qu'aucune demande navigateur ne soit rejouée.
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
        revision = lot.revision + 1
        date_publication = datetime.now().isoformat(timespec="seconds")
        _sans_liens(source)
        if lot.chemins["plans"].is_symlink():
            raise Erreur("FICHIERS_INVALIDES", "Le classeur des plans est un lien symbolique.")

        destination.parent.mkdir(parents=True, exist_ok=True)
        staging_parent = Path(tempfile.mkdtemp(prefix=f".{destination.name}.copie-",
                                               dir=destination.parent))
        staging = staging_parent / "inventaire"
        try:
            shutil.copytree(source, staging, ignore=_ignorer_transitoires)
            try:
                lot.chemins["plans"].resolve().relative_to(source.resolve())
                plans_dans_source = True
            except ValueError:
                plans_dans_source = False
            if not plans_dans_source:
                shutil.copy2(lot.chemins["plans"], staging / lot.chemins["plans"].name)

            plans_copie = lecture.chemins(staging)
            for role, chemin in plans_copie.items():
                _changer_identite_classeur(chemin, identite, nom_copie, revision, date_publication)

            sauvegardes = {ligne["id"] for ligne in historique.lister(source)}
            for identifiant_sauvegarde in sorted(sauvegardes):
                dossier_sauvegarde = staging / "historique" / "sauvegardes" / identifiant_sauvegarde
                ancienne = historique.lire(staging, identifiant_sauvegarde)
                if ancienne.inv.id != lot.inv.id:
                    raise Erreur("FICHIERS_INVALIDES",
                                 f"La sauvegarde « {identifiant_sauvegarde} » appartient à un autre inventaire.")
                fichiers = lecture.chemins(dossier_sauvegarde)
                for chemin in fichiers.values():
                    _changer_identite_classeur(chemin, identite, nom_copie)
                _changer_reference(dossier_sauvegarde / "reference.json", identite)

            nouveau_lot = lecture.lire(staging)
            inventaire_copie = rapprochement.apres
            inventaire_copie.id = identite
            inventaire_copie.nom = nom_copie
            _, zones = excel.construire_plans(nouveau_lot, inventaire_copie, set(), revision, "Cryothèque")
            photo = metier.photo(inventaire_copie)
            reference = dict(inventaire_id=identite, revision=revision,
                             boites=photo["boites"], objets_poses=photo["objets_poses"], tags=photo["tags"],
                             configuration=photo["config"], zones_plans=zones)
            chemin_reference = staging / "historique" / "reference.json"
            chemin_reference.parent.mkdir(parents=True, exist_ok=True)
            chemin_reference.write_text(json.dumps(reference, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")

            operation = f"OP-COPIE-{uuid.uuid4().hex[:12]}"
            stockage.ajouter_journal(staging, [dict(
                date=date_publication, auteur="Cryothèque", origine="logiciel", operation=operation,
                effet=1, objet=identite, adresse="", champ="copie indépendante",
                avant=lot.inv.id, apres=identite,
            )])

            verrou.verifier()
            stockage.exiger_excel_ferme(lot.chemins)
            if any(stockage.empreinte_fichier(chemin) != lot.empreintes[role]
                   for role, chemin in lot.chemins.items()):
                raise Erreur("SOURCE_MODIFIEE", "L'inventaire source a changé pendant la copie. Recommencez.")
            if destination.exists() or destination.is_symlink():
                raise Erreur("USAGE", f"Le chemin « {destination} » a été créé entre-temps. Aucun fichier ne l'a remplacé.")
            stockage.insister(lambda: os.rename(staging, destination))
        finally:
            shutil.rmtree(staging_parent, ignore_errors=True)
    return destination
