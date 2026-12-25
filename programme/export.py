"""Exports Excel et CSV (§ 16.2) : la liste des échantillons avec leur emplacement,
et pour Excel une feuille « plan » par boîte. Aucun jeton ni donnée de session."""

import csv
import io
import re
import zipfile
from datetime import date

from modeles.generateur import catalogue, ecrivain, schema
from modeles.generateur.ecriture import date_ecrite, encre_sur
from modeles.generateur.modele import CHAMP_MICROTUBES, microtubes
from modeles.generateur.texte_securise import ecrire_cellule, proteger_csv

from . import fichiers, lecture, metier, recherche, revue, temperature as affichage_temperature
from .erreurs import Erreur
from .lecture import normaliser

STATUTS = {"present": "présent", "sorti": "sorti", "epuise": "épuisé", "jete": "jeté", "perdu": "perdu"}


def choisir(inv, appareil=None, boite=None, tag=None, q=None, tubes=None):
    """Tubes de la portée demandée (hors corbeille) et titre lisible de cette portée."""
    rangees = {b.id for b in inv.boites}
    choix = [t for t in inv.tubes if t.statut != "corbeille" and t.boite in rangees]
    titre = "Inventaire"
    if appareil:
        app = metier.trouver_appareil(inv, appareil)
        ids = {b.id for b in inv.boites if b.appareil == app.id}
        choix, titre = [t for t in choix if t.boite in ids], app.nom
    if boite:
        b = metier.trouver_boite(inv, boite)
        choix, titre = [t for t in choix if t.boite == b.id], f"{metier.adresse(inv, b)} {b.contenu}"
    if tag:
        t_off = metier.tag_connu(inv, tag)
        if not t_off:
            raise Erreur("INTROUVABLE", f"Tag « {tag} » inconnu.")
        n = t_off.nom
        choix = [t for t in choix if n in t.tags or n in inv.tags_herites_tube(t)]
        titre = f"Tag {n}"
    if q:
        _boites, trouves = recherche.chercher(inv, q)
        ids = {x["id"] for x in trouves}
        boites_ids = {x["id"] for x in _boites}
        choix = [t for t in choix if t.id in ids or t.boite in boites_ids]
        titre = f"Recherche {q}"
    if tubes:
        voulus = {normaliser(x) for x in tubes}
        choix = [t for t in choix if normaliser(t.id) in voulus]
        titre = "Sélection"
    return choix, titre


def lignes(inv, tubes, unite="C"):
    """(en-têtes, lignes) : une ligne par tube, les champs des types utilisés en colonnes."""
    libelles = {}
    for cle, libs in lecture.colonnes_champs(inv).items():
        libelles[cle] = libs[0]
    for ty in inv.types:
        for c in ty["champs"]:
            libelles[c["cle"]] = c["libelle"]
    champs = [k for k in dict.fromkeys(k for t in tubes for k in t.champs)]
    libelles[CHAMP_MICROTUBES] = "Microtubes"

    def montrer(t, cle):
        if cle != CHAMP_MICROTUBES:
            return t.champs.get(cle, "")
        return " · ".join(m.nom + (f" ({STATUTS['sorti']})" if m.statut == "sorti" else "") for m in microtubes(t))
    entetes = ["Adresse", "Appareil", "Température" if inv.langue == "fr" else "Temperature",
               "Boîte", "ID boîte", "Position", "Nom", "ID", "Type d'échantillon", "Tags",
               "Tags hérités", "Statut", "Congelé le", "Cycles", "Bouchon", "Quantité restante", "Précieux", "Notes"]
    entetes += [libelles.get(k, k) for k in champs]
    boites = {b.id: b for b in inv.boites}
    appareils = {a.id: a for a in inv.appareils}
    res = []
    for t in sorted(tubes, key=lambda t: (metier.adresse(inv, boites[t.boite]), t.ligne or 0, t.colonne or 0)):
        b = boites[t.boite]
        pos = metier.texte_position(inv, b.gabarit, t.ligne, t.colonne, b)
        appareil = appareils.get(b.appareil)
        temperature = affichage_temperature.afficher(appareil.temperature if appareil else "", unite, inv.langue)
        res.append([f"{metier.adresse(inv, b)}" + (f":{pos}" if pos else ""), metier.nom_appareil(inv, b.appareil),
                    temperature, b.contenu, b.id, pos, t.nom, t.id, t.type_echantillon, ", ".join(t.tags),
                    ", ".join(inv.tags_herites_tube(t)), STATUTS.get(t.statut, t.statut),
                    t.date_congelation.isoformat() if isinstance(t.date_congelation, date) else (t.date_congelation or ""),
                    t.cycles or 0, t.bouchon, t.quantite, "oui" if t.precieux else "", t.notes]
                   + [montrer(t, k) for k in champs])
    return entetes, res


def en_csv(inv, tubes, unite="C"):
    """CSV « ; » en UTF-8 avec BOM : Excel l'ouvre directement avec les accents."""
    entetes, res = lignes(inv, tubes, unite)
    f = io.StringIO()
    w = csv.writer(f, delimiter=";", lineterminator="\r\n")
    w.writerow([proteger_csv(v) for v in entetes])
    w.writerows([proteger_csv(v) for v in ligne] for ligne in res)
    return ("﻿" + f.getvalue()).encode("utf-8")


def _nom_feuille(texte, pris):
    base = re.sub(r"[\[\]:*?/\\]", "-", texte)[:28] or "Boîte"
    nom, i = base, 2
    while nom.lower() in pris:
        nom, i = f"{base[:25]} {i}", i + 1
    pris.add(nom.lower())
    return nom


def en_excel(inv, tubes, titre="Inventaire", unite="C"):
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = ecrivain.classeur_neuf()
    ws = wb.active
    ws.title = "Échantillons" if inv.langue == "fr" else "Samples"
    entetes, res = lignes(inv, tubes, unite)
    for j, valeur in enumerate(entetes, 1):
        ecrire_cellule(ws.cell(1, j), valeur)
    for i, ligne in enumerate(res, 2):
        for j, valeur in enumerate(ligne, 1):
            ecrire_cellule(ws.cell(i, j), valeur)
    gras = Font(bold=True)
    for c in ws[1]:
        c.font = gras
        c.fill = PatternFill("solid", fgColor="DCE6F1")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for i, e in enumerate(entetes, 1):
        largeur = max([len(str(e))] + [len(str(l[i - 1])) for l in res[:300]])
        ws.column_dimensions[get_column_letter(i)].width = min(40, max(8, largeur + 2))

    # Une feuille par boîte : le plan vu de dessus, comme sur le couvercle.
    trait = Side(style="thin", color="999999")
    bord = Border(left=trait, right=trait, top=trait, bottom=trait)
    couleurs = catalogue.teintes_bouchons(inv.palettes)
    pris = {ws.title.lower()}
    par_boite = {}
    for t in tubes:
        par_boite.setdefault(t.boite, []).append(t)
    for b in sorted((x for x in inv.boites if x.id in par_boite), key=lambda x: metier.adresse(inv, x)):
        g = inv.g_boite(b.gabarit)
        if g["genre"] != "grille":
            continue
        p = wb.create_sheet(_nom_feuille(f"{metier.adresse(inv, b)}", pris))
        ecrire_cellule(p["A1"], f"{metier.adresse(inv, b)} — {b.contenu}")
        p["A1"].font = Font(bold=True, size=13)
        p["A2"] = f"{b.id} · {'exporté le' if inv.langue == 'fr' else 'exported'} {date_ecrite(date.today(), inv.langue)}"
        lettres = metier.lettres_lignes(inv)
        for c in range(1, g["colonnes"] + 1):
            x = p.cell(4, c + 1, c)
            x.font, x.alignment = gras, Alignment(horizontal="center")
            p.column_dimensions[get_column_letter(c + 1)].width = 12
        tous = {(t.ligne, t.colonne): t for t in inv.tubes
                if t.boite == b.id and t.statut in metier.STATUTS_PRESENTS}
        for l in range(1, g["lignes"] + 1):
            x = p.cell(4 + l, 1, lettres[l - 1])
            x.font = gras
            p.row_dimensions[4 + l].height = 30
            for c in range(1, g["colonnes"] + 1):
                t = tous.get((l, c))
                x = p.cell(4 + l, c + 1)
                ecrire_cellule(x, t.nom if t else "")
                x.border = bord
                x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                x.font = Font(size=8)
                teinte = t and (couleurs.get(t.bouchon) or (t.bouchon if catalogue.couleur_libre(t.bouchon) else ""))
                if teinte:
                    x.fill = PatternFill("solid", fgColor=teinte.lstrip("#"))
                    x.font = Font(size=8, color=encre_sur(teinte.lstrip("#")))
    return ecrivain.enregistrer(wb)


def nom_fichier(titre, extension):
    propre = re.sub(r"[^\w.-]+", "_", normaliser(titre)).strip("_")[:50] or "inventaire"
    return f"Cryotheque_{propre}_{date.today().isoformat()}.{extension}"


def archive(lot):
    """Archive portable de tous les classeurs, rangés comme sur le disque, sans session ni historique."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for nom, octets in fichiers.portables(lot).items():
            z.writestr(nom, octets)
    return nom_fichier(lot.inv.nom, "zip"), tampon.getvalue(), "application/zip"


def registre_biosecurite(inv):
    """Registre CSV des boîtes et tubes portant un risque déclaré."""
    anglais = inv.langue != "fr"
    entetes = (["Object type", "ID", "Location", "Equipment", "Sample", "Declared hazards",
                "Quantity", "Responsible person", "Tags", "Status"] if anglais else
               ["Type d'objet", "ID", "Localisation", "Appareil", "Échantillon", "Risques déclarés",
                "Quantité", "Responsable", "Tags", "État"])
    tags = {t.nom: t for t in inv.tags}
    personne = "person" if anglais else "personne"

    def responsable(noms):
        return ", ".join(n for n in noms if n in tags and normaliser(tags[n].categorie) == personne)

    def risques(texte):
        morceaux = [x.strip() for x in str(texte or "").replace(";", ",").split(",") if x.strip()]
        codes = [lecture.cle_valeur("risque", x, x) for x in morceaux]
        return ", ".join(schema.valeur("risque", x, inv.langue) for x in codes)

    lignes_csv = []
    for b in sorted(inv.boites, key=lambda x: metier.adresse(inv, x)):
        adresse = metier.adresse(inv, b)
        app = metier.nom_appareil(inv, b.appareil)
        if b.risque != "aucun":
            tubes_boite = [t for t in inv.tubes if t.boite == b.id and t.statut not in ("corbeille", "jete", "perdu", "epuise")]
            nombre = len(tubes_boite)
            quantite = (f"{nombre} tube" if nombre == 1 else f"{nombre} tubes") if anglais else (
                f"{nombre} tube" if nombre == 1 else f"{nombre} tubes")
            lignes_csv.append(["box" if anglais else "boîte", b.id, adresse, app, b.contenu, risques(b.risque),
                               quantite, responsable(b.tags), ", ".join(b.tags),
                               schema.valeur("etat_boite", b.etat, inv.langue)])
        for t in sorted((x for x in inv.tubes if x.boite == b.id and x.risque != "aucun"
                         and x.statut in metier.STATUTS_PRESENTS),
                        key=lambda x: (x.ligne or 0, x.colonne or 0)):
            tous_tags = list(dict.fromkeys(t.tags + inv.tags_herites_tube(t)))
            quantite = t.quantite or ("1 tube" if anglais else "1 tube")
            lignes_csv.append(["tube", t.id, inv.adresse_tube(t), app, t.nom, risques(t.risque),
                               quantite, responsable(tous_tags), ", ".join(tous_tags),
                               schema.valeur("statut_tube", t.statut, inv.langue)])
    f = io.StringIO()
    w = csv.writer(f, delimiter=";", lineterminator="\r\n")
    w.writerow([proteger_csv(v) for v in entetes])
    w.writerows([proteger_csv(v) for v in ligne] for ligne in lignes_csv)
    return nom_fichier("registre_biosecurite", "csv"), ("\ufeff" + f.getvalue()).encode("utf-8"), "text/csv"


def exporter(inv, format_, **portee):
    unite = "F" if str(portee.get("unite") or "C").upper() == "F" else "C"
    if format_ == "biosafety":
        return registre_biosecurite(inv)
    if format_ == "revue":
        tag = portee.get("tag")
        if not tag:
            raise Erreur("USAGE", "Une revue annuelle doit être créée pour un propriétaire (--tag).")
        nom = metier.tag_connu(inv, tag)
        if not nom:
            raise Erreur("INTROUVABLE", f"Tag « {tag} » inconnu.")
        contenu = revue.en_excel(inv, nom.nom)
        fichier = nom_fichier(f"revue_{nom.nom}", "xlsx")
        return fichier, contenu, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    tubes, titre = choisir(inv, **{k: v for k, v in portee.items() if k != "unite" and v})
    if format_ == "csv":
        return nom_fichier(titre, "csv"), en_csv(inv, tubes, unite), "text/csv"
    if format_ == "xlsx":
        return (nom_fichier(titre, "xlsx"), en_excel(inv, tubes, titre, unite),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    raise Erreur("USAGE", f"Format inconnu : {format_} (csv ou xlsx).")
