"""Onglet « Mouvements » de Détails.xlsx (§ 17.3) : une personne sans le logiciel (téléphone,
autre ordinateur) écrit une demande ; le logiciel la montre, puis l'applique ou la refuse,
et note le résultat sur la ligne (appliqué / refusé + motif)."""

import csv
import io
import hashlib
from datetime import date

from openpyxl import load_workbook

from modeles.generateur import schema

from . import metier
from .erreurs import Erreur
from .lecture import cle_valeur, feuille, jour, lire_tableau, normaliser, texte

STATUTS = {"sortir": "sorti", "remettre": "present", "epuiser": "epuise", "jeter": "jete"}


def lire(lot):
    """Toutes les lignes de l'onglet, avec leur numéro de ligne Excel."""
    ws = feuille(lot.classeur("details"), "mouvements")
    res = []
    for n, l in lire_tableau(ws, schema.COLS_MOUVEMENTS):
        if not texte(l.get("action")) and not texte(l.get("objet")):
            continue
        quand = jour(l.get("date"))
        res.append(dict(
            ligne=n, numero=texte(l.get("numero")), id=texte(l.get("id")),
            date=quand.isoformat() if isinstance(quand, date) else texte(quand),
            demandeur=texte(l.get("demandeur")), action=cle_valeur("action_mouvement", l.get("action"), ""),
            action_texte=texte(l.get("action")), objet=texte(l.get("objet")),
            destination=texte(l.get("destination")), valeur=texte(l.get("valeur")),
            commentaire=texte(l.get("commentaire")), etat=cle_valeur("etat_mouvement", l.get("etat"), "attente"),
            motif=texte(l.get("motif"))))
    return res


def en_attente(lot):
    return [m for m in lire(lot) if m["etat"] == "attente"]


def dans_salle_attente(lot):
    """Demandes de rangement de boîtes, y compris celles saisies directement dans Excel."""
    return [m for m in en_attente(lot) if m["action"] == "ranger"]


def ajouter_attentes(ctx, elements, origine="interface"):
    if not isinstance(elements, list) or not elements:
        raise Erreur("USAGE", "Ajoutez au moins un élément à ranger.")
    if len(elements) > 500:
        raise Erreur("USAGE", "Ajoutez au maximum 500 éléments par import.")
    ajoutes = []
    existants = lire(ctx.lot)
    ids = {x.get("id") for x in existants if x.get("id")}
    ids.update(x.get("id") for x in ctx.ajouts_mouvements if x.get("id"))
    rang = len(existants) + len(ctx.ajouts_mouvements)
    for element in elements:
        if isinstance(element, str):
            element = {"contenu": element}
        if not isinstance(element, dict):
            raise Erreur("USAGE", "Chaque élément à ranger doit avoir un contenu.")
        contenu = texte(element.get("contenu") or element.get("nom") or element.get("objet")).strip()
        if not contenu or len(contenu) > 240:
            raise Erreur("USAGE", "Chaque contenu doit comporter entre 1 et 240 caractères.")
        tags_bruts = element.get("tags") or ""
        tags = ([str(x).strip() for x in tags_bruts if str(x).strip()] if isinstance(tags_bruts, list)
                else [x.strip() for x in str(tags_bruts).replace(";", ",").split(",") if x.strip()])
        sel = 0
        def nouvel_identifiant():
            brut = "|".join((ctx.inv.id, str(ctx.lot.revision), str(ctx.auteur), str(rang + len(ajoutes)),
                             contenu, ",".join(dict.fromkeys(tags)), texte(element.get("origine") or origine), str(sel)))
            return "ATT-" + hashlib.sha256(brut.encode("utf-8")).hexdigest()[:10].upper()
        ident = nouvel_identifiant()
        while ident in ids:
            sel += 1
            ident = nouvel_identifiant()
        ids.add(ident)
        ligne = dict(numero=ident[4:], date=date.today(), demandeur=ctx.auteur,
                     action=schema.valeur("action_mouvement", "ranger", ctx.inv.langue),
                     objet=contenu, destination="", valeur=", ".join(dict.fromkeys(tags)),
                     commentaire=f"Salle d'attente · {texte(element.get('origine') or origine)[:100]}",
                     etat=schema.valeur("etat_mouvement", "attente", ctx.inv.langue),
                     traite_le="", motif="", id=ident)
        ctx.ajouts_mouvements.append(ligne)
        ajoutes.append(dict(id=ident, contenu=contenu))
    return ajoutes


def _attente_ligne(ctx, ligne, ident=None):
    try:
        numero = int(ligne)
    except (TypeError, ValueError):
        raise Erreur("USAGE", "Numéro de ligne de salle d'attente invalide.")
    item = next((x for x in dans_salle_attente(ctx.lot) if x["ligne"] == numero), None)
    if not item or (ident and item["id"] != ident):
        raise Erreur("SOURCE_MODIFIEE", "Cet élément n'est plus dans la salle d'attente. Actualisez la liste.")
    return item


def placer_attente(ctx, ligne, ident, destination, contenu=None, tags=None, risque="aucun", gabarit=None):
    item = _attente_ligne(ctx, ligne, ident)
    cible = texte(destination).strip()
    if not cible:
        raise Erreur("USAGE", "Choisissez une place de rangement.")
    nom = texte(contenu).strip() or item["objet"]
    etiquette = tags if tags is not None else item["valeur"]
    resultat = metier.ranger(ctx.inv, nom, cible,
                             [x.strip() for x in str(etiquette).replace(";", ",").split(",") if x.strip()],
                             ctx.ids_pris(), risque=risque or "aucun", gabarit=gabarit)
    ctx.mouvements[item["ligne"]] = ("applique", "")
    return resultat.id


def retirer_attente(ctx, ligne, ident=None):
    item = _attente_ligne(ctx, ligne, ident)
    ctx.mouvements[item["ligne"]] = ("refuse", "Retiré de la salle d'attente.")
    return item["id"] or item["ligne"]


def lire_import(nom, contenu):
    """Lit un CSV ou classeur avec colonnes Contenu/Nom, Tags et Origine optionnelles."""
    extension = str(nom or "").lower().rsplit(".", 1)[-1]
    if extension not in ("csv", "xlsx", "xlsm"):
        raise Erreur("FICHIERS_INVALIDES", "Importe un fichier CSV ou Excel (.xlsx).")
    try:
        if extension == "csv":
            texte_fichier = contenu.decode("utf-8-sig")
            try:
                delimiter = csv.Sniffer().sniff(texte_fichier[:8192], delimiters=";,\t").delimiter
            except csv.Error:
                delimiter = ";" if texte_fichier.count(";") > texte_fichier.count(",") else ","
            tableau = list(csv.reader(io.StringIO(texte_fichier), delimiter=delimiter))
        else:
            wb = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
            ws = wb.active
            tableau = list(ws.iter_rows(values_only=True))
            wb.close()
    except Exception as e:
        raise Erreur("FICHIERS_INVALIDES", f"Fichier d'attente illisible : {e}")
    lignes = [[texte(v).strip() for v in ligne] for ligne in tableau if any(texte(v).strip() for v in ligne)]
    if not lignes:
        raise Erreur("FICHIERS_INVALIDES", "Le fichier d'attente ne contient aucune ligne.")
    normaliser_entete = lambda x: normaliser(x).replace(" ", "_")
    entetes = [normaliser_entete(x) for x in lignes[0]]
    champs_contenu = ("contenu", "content", "contents", "box_contents", "content_name", "nom", "name",
                      "nom_de_boite", "box_name", "boite", "box", "sample_name", "echantillon", "sample",
                      "description", "objet", "object")
    index = next((i for i, x in enumerate(entetes) if x in champs_contenu), None)
    if index is None:
        return [dict(contenu=ligne[0], origine="import") for ligne in lignes if ligne[0]]
    itags = next((i for i, x in enumerate(entetes) if x in ("tags", "tag", "tags_communs")), None)
    iorigine = next((i for i, x in enumerate(entetes) if x in ("origine", "source", "origin", "provenance")), None)
    resultat = []
    for ligne in lignes[1:]:
        contenu_ligne = ligne[index] if index < len(ligne) else ""
        if contenu_ligne:
            resultat.append(dict(contenu=contenu_ligne,
                                 tags=ligne[itags] if itags is not None and itags < len(ligne) else "",
                                 origine=ligne[iorigine] if iorigine is not None and iorigine < len(ligne) else "import"))
    if not resultat:
        raise Erreur("FICHIERS_INVALIDES", "Le fichier ne contient aucune valeur sous la colonne Contenu/Nom.")
    return resultat


def trouver_tube(inv, ref):
    """Tube désigné par son ID, son adresse (FIFI-2-3-1-4:B7) ou son nom s'il est unique."""
    try:
        return metier.trouver_tube(inv, ref)
    except Erreur:
        pass
    if ":" in ref:
        boite, _, pos = ref.rpartition(":")
        b = metier.trouver_boite(inv, boite.strip())
        t = metier.tube_en(inv, b.id, metier.lire_position(inv, b, pos.strip()))
        if not t:
            raise Erreur("INTROUVABLE", f"Pas de tube en {ref}.")
        return t
    n = normaliser(ref)
    trouves = [t for t in inv.tubes if normaliser(t.nom) == n and t.statut != "corbeille"]
    if len(trouves) == 1:
        return trouves[0]
    raise Erreur("INTROUVABLE", f"Tube « {ref} » introuvable" + (" (plusieurs portent ce nom)." if trouves else "."))


def _est_tube(inv, ref):
    try:
        trouver_tube(inv, ref)
        return True
    except Erreur:
        return False


def executer(ctx, m):
    """Applique une demande au contexte. Lève Erreur (le motif du refus) si impossible."""
    inv, a, objet, dest, val = ctx.inv, m["action"], m["objet"], m["destination"], m["valeur"]
    if not a:
        raise Erreur("USAGE", f"Action inconnue : « {m['action_texte']} ».")
    if not objet:
        raise Erreur("USAGE", "Objet manquant (adresse ou ID).")
    if a == "ranger":
        return metier.ranger(inv, objet, dest or "premiere-libre", [t for t in val.split(",") if t.strip()],
                             ctx.ids_pris()).id
    tube = _est_tube(inv, objet)
    if a == "deplacer":
        if not dest:
            raise Erreur("USAGE", "Destination manquante.")
        if tube:
            boite, _, pos = dest.partition(":")
            return metier.deplacer_tube(inv, trouver_tube(inv, objet).id, boite.strip(), pos.strip() or None).id
        return metier.deplacer(inv, objet, dest).id
    if a in STATUTS:
        if tube:
            return metier.modifier_tube(inv, trouver_tube(inv, objet).id, statut=STATUTS[a]).id
        if a == "jeter":
            return ctx.retirer(objet).id
        raise Erreur("USAGE", "Une boîte se déplace ou se jette ; « sortir », « remettre » et « épuiser » "
                     "concernent un tube.")
    if a == "taguer":
        tags = [t for t in val.split(",") if t.strip()]
        if not tags:
            raise Erreur("USAGE", "Indiquez les tags dans la colonne Valeur.")
        if tube:
            t = trouver_tube(inv, objet)
            return metier.modifier_tube(inv, t.id, tags=t.tags + tags).id
        return [b.id for b in metier.taguer(inv, [objet], tags)]
    if a == "noter":
        if not val:
            raise Erreur("USAGE", "Indiquez la note dans la colonne Valeur.")
        if tube:
            t = trouver_tube(inv, objet)
            return metier.modifier_tube(inv, t.id, notes=f"{t.notes} ; {val}".strip(" ;")).id
        b = metier.trouver_boite(inv, objet)
        return metier.modifier(inv, b.id, remarques=f"{b.remarques} ; {val}".strip(" ;")).id
    raise Erreur("USAGE", f"Action « {a} » non prise en charge.")


def traiter(ctx, appliquer=None, refuser=None):
    """Applique les lignes demandées (toutes les lignes en attente si appliquer est None),
    refuse celles de `refuser` ({ligne: motif}). Le résultat est noté dans ctx.mouvements."""
    refuser = {int(k): v for k, v in (refuser or {}).items()}
    voulues = None if appliquer is None else {int(x) for x in appliquer}
    bilan = []
    for m in en_attente(ctx.lot):
        if m["ligne"] in refuser:
            ctx.mouvements[m["ligne"]] = ("refuse", refuser[m["ligne"]] or "refusé à la validation")
            bilan.append(dict(ligne=m["ligne"], etat="refuse", motif=ctx.mouvements[m["ligne"]][1]))
            continue
        if voulues is not None and m["ligne"] not in voulues:
            continue
        try:
            executer(ctx, m)
            ctx.mouvements[m["ligne"]] = ("applique", "")
            bilan.append(dict(ligne=m["ligne"], etat="applique", motif=""))
        except Erreur as e:
            ctx.mouvements[m["ligne"]] = ("refuse", e.message)
            bilan.append(dict(ligne=m["ligne"], etat="refuse", motif=e.message))
    if not bilan:
        raise Erreur("USAGE", "Aucun mouvement en attente à traiter.")
    return bilan
