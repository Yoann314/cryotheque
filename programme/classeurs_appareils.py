"""Préparation en mémoire des plans Excel autonomes par appareil."""

import hashlib
import io

from modeles.generateur.ecriture import construire_classeur_plans
from modeles.generateur.texte_securise import ecrire_cellule, sans_formule

from . import lecture, vue_spatiale
from .erreurs import Erreur


FORMAT = "plans_par_appareil_v1"


def preparer(inv, revisions):
    """Construit les fichiers et leur manifeste sans toucher au dossier d'inventaire."""
    if set(revisions) != {a.id for a in inv.appareils} or any(
            type(r) is not int or r < 0 for r in revisions.values()):
        raise ValueError("Une révision entière positive ou nulle est requise par appareil.")
    noms, fichiers, contenu = set(), [], {}
    for appareil in inv.appareils:
        nom = vue_spatiale.nom_sur(appareil.nom, noms) + ".xlsx"
        copie = vue_spatiale.pour_appareil(inv, appareil.id)
        copie.revision = revisions[appareil.id]
        wb = construire_classeur_plans(copie, detaillees_seules=True)
        technique = lecture.feuille(wb, "technique")
        for ligne in technique.iter_rows(min_row=2, max_col=2):
            if ligne[0].value == "revision":
                ecrire_cellule(ligne[1], revisions[appareil.id])
        for cle, valeur in (("variante_plans", FORMAT), ("appareil_id", appareil.id)):
            n = technique.max_row + 1
            ecrire_cellule(technique.cell(n, 1), cle)
            ecrire_cellule(technique.cell(n, 2), valeur)
        plan = wb.active
        wb.move_sheet(plan, offset=-wb.index(plan))
        # La légende demeure accessible dans les feuilles masquées.
        for ws in wb.worksheets:
            if ws != plan and not ws.title.startswith("Tubes "):
                ws.sheet_state = "hidden"
            ws.sheet_view.tabSelected = ws == plan
        wb.active = 0
        tampon = io.BytesIO()
        sans_formule(wb).save(tampon)
        octets = tampon.getvalue()
        contenu[nom] = octets
        fichiers.append(dict(appareil=appareil.id, nom=appareil.nom, chemin=nom,
                             revision=revisions[appareil.id], sha256=hashlib.sha256(octets).hexdigest()))
    return dict(format=FORMAT, inventaire_id=inv.id, fichiers=fichiers), contenu


def verifier(octets, inventaire_id, appareil_id, revision):
    """Refuse un fichier étranger ou d'une variante incompatible avant toute écriture."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(octets), read_only=True, data_only=True)
        try:
            ws = lecture.feuille(wb, "technique")
            t = {lecture.texte(k): v for k, v in ws.iter_rows(min_row=2, max_col=2, values_only=True)}
        finally:
            wb.close()
    except Exception as exc:
        raise Erreur("FICHIERS_INVALIDES", "Classeur d'appareil illisible.") from exc
    if (t.get("format") != "Cryothèque" or t.get("classeur") != "plans"
            or t.get("version_schema") != lecture.schema.VERSION_SCHEMA
            or t.get("variante_plans") != FORMAT or t.get("inventaire_id") != inventaire_id
            or t.get("appareil_id") != appareil_id or t.get("revision") != revision):
        raise Erreur("FICHIERS_INVALIDES", "Identité, format ou révision du classeur d'appareil incompatible.")
