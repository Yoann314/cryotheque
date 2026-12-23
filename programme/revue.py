"""Revue annuelle des objets associés à un propriétaire (cahier § 15.6)."""

import io

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from modeles.generateur.texte_securise import sans_formule

from . import classeur_recu, metier
from .erreurs import Erreur
from .lecture import normaliser, texte

VERSION = "1"
ENTETES = ("Type", "ID", "Propriétaire", "Appareil", "Adresse", "Objet",
           "Propriété directe ou héritée", "Décision", "Nouveau propriétaire")
ENTETES_EN = ("Type", "ID", "Owner", "Equipment", "Location", "Item",
              "Direct or inherited ownership", "Decision", "New owner")


def _personne(inv, nom):
    tag = metier.tag_connu(inv, nom)
    if not tag or normaliser(tag.categorie) not in ("personne", "person"):
        raise Erreur("INTROUVABLE", f"Propriétaire « {nom} » introuvable.")
    return tag


def _lignes(inv, proprietaire):
    """Objets visibles dans le rapport, avec l'origine directe ou héritée du tag."""
    source = _personne(inv, proprietaire)
    resultat = []
    for b in inv.boites:
        herites = inv.tags_herites_boite(b)
        if source.nom not in b.tags and source.nom not in herites:
            continue
        app = inv.appareil(b.appareil)
        resultat.append(dict(type="boite", id=b.id, proprietaire=source.nom,
                             appareil=app.nom, adresse=metier.adresse(inv, b), nom=b.contenu,
                             direct=source.nom in b.tags,
                             herite=source.nom in herites))
    for t in inv.tubes:
        if t.statut == "corbeille":
            continue
        herites = inv.tags_herites_tube(t)
        if source.nom not in t.tags and source.nom not in herites:
            continue
        b = metier.trouver_boite(inv, t.boite)
        resultat.append(dict(type="tube", id=t.id, proprietaire=source.nom,
                             appareil=inv.appareil(b.appareil).nom,
                             adresse=inv.adresse_tube(t), nom=t.nom,
                             direct=source.nom in t.tags,
                             herite=source.nom in herites))
    return sorted(resultat, key=lambda x: (normaliser(x["appareil"]),
                                           normaliser(x["adresse"]), x["type"], x["id"]))


def en_excel(inv, proprietaire):
    source = _personne(inv, proprietaire)
    lignes = _lignes(inv, source.nom)
    anglais = inv.langue != "fr"
    wb = Workbook()
    ws = wb.active
    ws.title = "Annual review" if anglais else "Revue annuelle"
    entetes = ENTETES_EN if anglais else ENTETES
    ws.append(entetes)
    for x in lignes:
        direct, herite = x["direct"], x["herite"]
        portee = ("Direct and inherited" if anglais else "Directe et héritée") if direct and herite else (
            "Direct" if direct else "Inherited" if anglais else "Héritée")
        ws.append(["Box" if anglais and x["type"] == "boite" else
                   "Tube" if anglais else "Boîte" if x["type"] == "boite" else "Tube",
                   x["id"], source.nom, x["appareil"], x["adresse"], x["nom"], portee, "", ""])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="245B73")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.sheet_view.showGridLines = False
    largeurs = (12, 14, 22, 22, 24, 34, 24, 18, 24)
    for i, largeur in enumerate(largeurs, 1):
        ws.column_dimensions[chr(64 + i)].width = largeur
    if lignes:
        validation = DataValidation(type="list", formula1='"Garder,Jeter,Transférer,Keep,Discard,Transfer"',
                                    allow_blank=False)
        validation.errorTitle = "Décision invalide" if not anglais else "Invalid decision"
        validation.error = ("Choisissez Garder, Jeter ou Transférer." if not anglais else
                            "Choose Keep, Discard or Transfer.")
        validation.showErrorMessage = True
        ws.add_data_validation(validation)
        validation.add(f"H2:H{len(lignes) + 1}")
    meta = wb.create_sheet("_Cryotheque")
    meta.sheet_state = "hidden"
    meta.append(["Cryotheque-Revue", VERSION])
    meta.append(["inventaire_id", inv.id])
    meta.append(["proprietaire", source.nom])
    f = io.BytesIO()
    sans_formule(wb).save(f)
    return f.getvalue()


def _charger(inv, contenu, proprietaire_attendu=None):
    if not isinstance(contenu, (bytes, bytearray)) or not contenu:
        raise Erreur("FICHIERS_INVALIDES", "Chargez le classeur de revue annuelle généré par Cryothèque.")
    if len(contenu) > 5_000_000:
        raise Erreur("FICHIERS_INVALIDES", "Le classeur de revue dépasse 5 Mo.")
    try:
        wb = classeur_recu.ouvrir(contenu)
    except Erreur:
        raise
    except Exception as e:
        raise Erreur("FICHIERS_INVALIDES", f"Classeur de revue illisible : {e}")
    try:
        if "_Cryotheque" not in wb.sheetnames:
            raise Erreur("FICHIERS_INVALIDES", "Ce classeur n'a pas été généré comme revue annuelle Cryothèque.")
        meta = wb["_Cryotheque"]
        if meta["A1"].value != "Cryotheque-Revue" or str(meta["B1"].value) != VERSION:
            raise Erreur("FICHIERS_INVALIDES", "Version de classeur de revue inconnue.")
        if str(meta["B2"].value or "") != str(inv.id):
            raise Erreur("SOURCE_MODIFIEE", "Cette revue appartient à un autre inventaire.")
        proprietaire = texte(meta["B3"].value)
        source = _personne(inv, proprietaire)
        if proprietaire_attendu and normaliser(source.nom) != normaliser(proprietaire_attendu):
            raise Erreur("FICHIERS_INVALIDES", "Le classeur ne correspond pas au propriétaire sélectionné.")
        nom_feuille = "Revue annuelle" if "Revue annuelle" in wb.sheetnames else "Annual review"
        if nom_feuille not in wb.sheetnames:
            raise Erreur("FICHIERS_INVALIDES", "Onglet de revue annuelle manquant.")
        ws = wb[nom_feuille]
        premiere_ligne = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if not premiere_ligne:
            raise Erreur("FICHIERS_INVALIDES", "L'onglet de revue est vide.")
        en_tete = [normaliser(v) for v in premiere_ligne]
        fr = [normaliser(v) for v in ENTETES]
        en = [normaliser(v) for v in ENTETES_EN]
        if en_tete not in (fr, en):
            raise Erreur("FICHIERS_INVALIDES", "Les colonnes de la revue ont été modifiées.")
        idx = {cle: en_tete.index(normaliser(lib)) for cle, lib in zip(
            ("type", "id", "proprietaire", "appareil", "adresse", "nom", "portee", "decision", "cible"),
            ENTETES if en_tete == fr else ENTETES_EN)}
        fournies = {}
        for numero, ligne in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            if not any(texte(v) for v in ligne):
                continue
            type_texte = normaliser(ligne[idx["type"]])
            type_objet = "boite" if type_texte in ("boite", "box") else "tube" if type_texte == "tube" else ""
            ident = texte(ligne[idx["id"]])
            if not type_objet or not ident:
                raise Erreur("FICHIERS_INVALIDES", f"Type ou ID manquant à la ligne {numero}.")
            cle = (type_objet, ident)
            if cle in fournies:
                raise Erreur("FICHIERS_INVALIDES", f"Objet répété à la ligne {numero} : {ident}.")
            if normaliser(ligne[idx["proprietaire"]]) != normaliser(source.nom):
                raise Erreur("FICHIERS_INVALIDES", f"Le propriétaire de la ligne {numero} a été modifié.")
            fournies[cle] = dict(type=type_objet, id=ident,
                                 decision=texte(ligne[idx["decision"]]), cible=texte(ligne[idx["cible"]]),
                                 ligne=numero)
        attendues = {(x["type"], x["id"]): x for x in _lignes(inv, source.nom)}
        if set(fournies) != set(attendues):
            manquantes = len(set(attendues) - set(fournies))
            inconnues = len(set(fournies) - set(attendues))
            raise Erreur("SOURCE_MODIFIEE", f"La liste d'objets ne correspond plus à l'inventaire "
                         f"({manquantes} manquant(s), {inconnues} inattendu(s)). Régénérez la revue.")
        plan = []
        tags_personnes = {normaliser(t.nom): t for t in inv.tags
                          if normaliser(t.categorie) in ("personne", "person") and t.etat == "actif"}
        for cle, choix in fournies.items():
            objet = attendues[cle]
            decision = normaliser(choix["decision"])
            if decision in ("garder", "keep", "conserver"):
                action = "garder"
            elif decision in ("jeter", "discard", "supprimer"):
                action = "jeter"
            elif decision in ("transferer", "transférer", "transfer", "transferir"):
                action = "transferer"
            else:
                raise Erreur("FICHIERS_INVALIDES", f"Décision manquante ou inconnue à la ligne {choix['ligne']}.")
            cible = choix["cible"]
            if action == "transferer":
                tag = tags_personnes.get(normaliser(cible))
                if not tag:
                    raise Erreur("FICHIERS_INVALIDES", f"Nouveau propriétaire invalide à la ligne {choix['ligne']}.")
                if tag.nom == source.nom:
                    raise Erreur("FICHIERS_INVALIDES", f"La ligne {choix['ligne']} transfère vers le même propriétaire.")
                if not objet["direct"] or objet["herite"]:
                    raise Erreur("USAGE", f"{objet['id']} hérite aussi de « {source.nom} » : transférez le tag du contenant parent, puis régénérez la revue.")
                cible = tag.nom
            elif cible:
                raise Erreur("FICHIERS_INVALIDES", f"Effacez le nouveau propriétaire à la ligne {choix['ligne']}.")
            plan.append(dict(type=objet["type"], id=objet["id"], decision=action,
                             cible=cible, ligne=choix["ligne"], adresse=objet["adresse"],
                             nom=objet["nom"]))
        decisions = {(x["type"], x["id"]): x["decision"] for x in plan}
        for x in plan:
            if x["type"] == "boite" and x["decision"] == "jeter":
                enfants = [t for t in inv.tubes if t.boite == x["id"] and t.statut != "corbeille"]
                if any(decisions.get(("tube", t.id)) != "jeter" for t in enfants):
                    raise Erreur("USAGE", f"Avant de jeter la boîte {x['id']}, indiquez aussi « Jeter » pour chacun de ses tubes.")
        return source.nom, plan
    finally:
        wb.close()


def previsualiser(inv, contenu, proprietaire_attendu=None):
    proprietaire, plan = _charger(inv, contenu, proprietaire_attendu)
    comptes = {x: sum(1 for p in plan if p["decision"] == x) for x in ("garder", "jeter", "transferer")}
    return dict(proprietaire=proprietaire, total=len(plan), garder=comptes["garder"],
                jeter=comptes["jeter"], transferer=comptes["transferer"],
                decisions=[{k: p[k] for k in ("type", "id", "decision", "cible", "adresse", "nom")} for p in plan])


def appliquer(ctx, contenu, proprietaire_attendu=None):
    proprietaire, plan = _charger(ctx.inv, contenu, proprietaire_attendu)
    resultat = []
    # Traiter les tubes avant les boîtes : une boîte jetée met ensuite tous ses tubes en corbeille.
    for p in [x for x in plan if x["type"] == "tube"]:
        if p["decision"] == "jeter":
            if metier.emprunt_actif(ctx.inv, p["id"]) or metier.emprunt_actif(
                    ctx.inv, metier.trouver_tube(ctx.inv, p["id"]).boite):
                raise Erreur("USAGE", f"Le tube {p['id']} ou sa boîte est emprunté ; enregistrez son retour avant de le jeter.")
            metier.modifier_tube(ctx.inv, p["id"], statut="jete")
        elif p["decision"] == "transferer":
            t = metier.trouver_tube(ctx.inv, p["id"])
            t.tags = list(dict.fromkeys(p["cible"] if x == proprietaire else x for x in t.tags))
        resultat.append(dict(id=p["id"], decision=p["decision"], cible=p["cible"]))
    for p in [x for x in plan if x["type"] == "boite"]:
        if p["decision"] == "jeter":
            ctx.retirer(p["id"])
        elif p["decision"] == "transferer":
            b = metier.trouver_boite(ctx.inv, p["id"])
            b.tags = list(dict.fromkeys(p["cible"] if x == proprietaire else x for x in b.tags))
        resultat.append(dict(id=p["id"], decision=p["decision"], cible=p["cible"]))
    return resultat
