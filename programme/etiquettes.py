"""Tableau d'étiquettes pour les imprimantes de laboratoire (Brady, Zebra, Dymo, Brother…) : leurs logiciels
lisent un classeur simple, une ligne par étiquette et le nom des champs sur la première ligne."""

import base64
import csv as csv_module
import io
import re
from datetime import date
from urllib.parse import quote

from modeles.generateur import ecrivain
from modeles.generateur.modele import CHAMP_MICROTUBES, microtubes
from modeles.generateur.texte_securise import ecrire_cellule

from . import export, lecture, metier
from .erreurs import Erreur
from .lecture import normaliser

MAX = 5000
COLONNES = {      # clé → (titre français, titre anglais)
    "nom": ("Nom", "Name"), "adresse": ("Emplacement", "Location"), "appareil": ("Appareil", "Equipment"),
    "boite": ("Boîte", "Box"), "position": ("Position", "Position"), "date": ("Date de congélation", "Freezing date"),
    "type": ("Type", "Type"), "quantite": ("Quantité", "Quantity"), "bouchon": ("Couleur du bouchon", "Cap colour"),
    "tags": ("Tags", "Tags"), "notes": ("Notes", "Notes"), "id": ("Identifiant", "ID"), "qr": ("Code QR", "QR code"),
}
DEFAUT = ["nom", "adresse", "date", "qr"]


PLACE_QR = 134      # octets : au-delà, le code a trop de carrés pour une petite étiquette


def code_qr(inv, genre, ident, nom="", adresse="", jour=""):
    """Le texte du code QR (même calcul que interface/codes.js : encoder) : nom, emplacement et date pour n'importe quel
    lecteur, puis ce que cherche Cryothèque. Trop long, il perd la date, puis l'emplacement, puis la fin du nom."""
    code = f"CRYO2:{quote(inv.id[:8], safe='!()*' + chr(39))}:{genre}:{quote(ident, safe='/!()*' + chr(39))}"
    lisible = [re.sub(r"[|\s]+", " ", str(x or "").replace("−", "-").replace("›", ">")).strip() for x in (nom, adresse, jour)]

    def tout():
        return " | ".join([*filter(None, lisible), code])
    for i in (2, 1):
        if len(tout().encode()) > PLACE_QR:
            lisible[i] = ""
    while lisible[0] and len(tout().encode()) > PLACE_QR:
        lisible[0] = lisible[0][:-1].rstrip()
    return tout()


def _date(valeur, langue):
    if not isinstance(valeur, date):
        return str(valeur or "")
    return valeur.strftime("%d/%m/%Y") if langue == "fr" else valeur.isoformat()


def _boite(inv, b):
    return dict(nom=b.contenu, adresse=metier.adresse(inv, b), appareil=metier.nom_appareil(inv, b.appareil), boite=b.contenu,
                position="", date="", type="", quantite="", bouchon="", tags=", ".join(b.tags), notes=b.remarques,
                id=b.id, qr=code_qr(inv, "boite", b.id, b.contenu, metier.adresse(inv, b)))


def _tube(inv, t, b):
    pos = metier.texte_position(inv, b.gabarit, t.ligne, t.colonne, b)
    adresse = metier.adresse(inv, b) + (f":{pos}" if pos else "")
    jour = t.date_congelation.isoformat() if isinstance(t.date_congelation, date) else str(t.date_congelation or "")
    return {**_boite(inv, b), "nom": t.nom, "adresse": adresse, "position": pos or "",
            "date": _date(t.date_congelation, inv.langue), "type": t.type_echantillon, "quantite": t.quantite, "bouchon": t.bouchon,
            "tags": ", ".join(t.tags), "notes": t.notes, "id": t.id, "qr": code_qr(inv, "tube", t.id, t.nom, adresse, jour),
            **{f"champ:{k}": v for k, v in t.champs.items() if k != CHAMP_MICROTUBES}}


def _petit(inv, t, b, m):
    ident, parent = f"{t.id}/{m.id}", _tube(inv, t, b)
    adresse = f"{parent['adresse']} > {t.nom}"
    return {**parent, "nom": m.nom, "adresse": adresse, "position": "", "date": "", "type": "",
            "quantite": "", "notes": "", "bouchon": m.bouchon, "tags": ", ".join(m.tags), "id": ident, "qr": code_qr(inv, "tube", ident, m.nom, adresse),
            **{f"champ:{k}": v for k, v in m.champs.items()}}


def elements(inv, quoi="tubes", boite=None, appareil=None, ids=None):
    """Ce qu'on étiquette, dans l'ordre du rangement, ou dans l'ordre de `ids`."""
    boites = {b.id: b for b in inv.boites}
    tubes = [t for t in inv.tubes if t.statut in metier.STATUTS_PRESENTS and t.boite in boites]
    if ids:
        connus = {**boites, **{t.id: t for t in tubes}}
        trouves = []
        for ident in map(str, ids):
            parent, _, petit = ident.partition("/")
            x = connus.get(parent)
            m = next((m for m in microtubes(x) if m.id == petit), None) if petit and x and parent not in boites else None
            if not x or (petit and not m):
                raise Erreur("INTROUVABLE", f"Rien à étiqueter sous l'identifiant « {ident} ».")
            trouves.append(_petit(inv, x, boites[x.boite], m) if m else _boite(inv, x) if parent in boites else _tube(inv, x, boites[x.boite]))
        return trouves
    if quoi not in ("tubes", "petits", "boites"):
        raise Erreur("USAGE", "Les étiquettes sont pour des tubes, des petits tubes ou des boîtes.")
    choisies = [b for b in inv.boites]
    if appareil:
        app = metier.trouver_appareil(inv, str(appareil))
        choisies = [b for b in choisies if b.appareil == app.id]
    if boite:
        b = metier.trouver_boite(inv, str(boite))
        choisies = [x for x in choisies if x.id == b.id]
    choisies.sort(key=lambda b: metier.adresse(inv, b))
    if quoi == "boites":
        return [_boite(inv, b) for b in choisies]
    par_boite = {}
    for t in tubes:
        par_boite.setdefault(t.boite, []).append(t)
    ranges = [(t, b) for b in choisies for t in sorted(par_boite.get(b.id, []), key=lambda t: (t.ligne or 0, t.colonne or 0, normaliser(t.nom)))]
    if quoi == "petits":
        return [_petit(inv, t, b, m) for t, b in ranges for m in microtubes(t)]
    return [_tube(inv, t, b) for t, b in ranges]


def _colonnes(inv, demandees):
    libelles = {cle: libs[0] for cle, libs in lecture.colonnes_champs(inv).items()}
    choix = []
    for c in demandees or DEFAUT:
        cle, titre = (str(c.get("cle") or ""), str(c.get("titre") or "")) if isinstance(c, dict) else (str(c), "")
        if cle not in COLONNES and not cle.startswith("champ:"):
            raise Erreur("USAGE", f"Colonne d'étiquette inconnue : {cle}.")
        titre = titre or (COLONNES[cle][0 if inv.langue == "fr" else 1] if cle in COLONNES else libelles.get(cle[6:], cle[6:]))
        while titre in (t for _c, t in choix):      # deux colonnes du même nom ne se distinguent pas dans le logiciel d'étiquettes
            titre += " 2"
        choix.append((cle, titre))
    return choix


def tableau(inv, quoi="tubes", boite=None, appareil=None, ids=None, colonnes=None, exemplaires=1, excel=False, csv=False):
    """{entetes, lignes, total} ; avec excel ou csv, le fichier prêt à importer, en base64."""
    if isinstance(colonnes, str):
        colonnes = [c.strip() for c in colonnes.split(",") if c.strip()]
    if isinstance(ids, str):
        ids = [i.strip() for i in ids.split(",") if i.strip()]
    choix = _colonnes(inv, colonnes)
    try:
        fois = min(20, max(1, int(exemplaires or 1)))
    except (TypeError, ValueError):
        raise Erreur("USAGE", "Le nombre d'exemplaires n'est pas un nombre.")
    trouves = elements(inv, quoi, boite, appareil, ids)
    if len(trouves) * fois > MAX:
        raise Erreur("USAGE", f"Au plus {MAX} étiquettes à la fois.")
    lignes = [[str(e.get(cle) if e.get(cle) is not None else "") for cle, _t in choix] for e in trouves for _ in range(fois)]
    resultat = dict(entetes=[t for _c, t in choix], lignes=lignes, total=len(lignes))
    if excel:
        resultat.update(nom=export.nom_fichier("étiquettes" if inv.langue == "fr" else "labels", "xlsx"),
                        classeur=base64.b64encode(en_excel(resultat["entetes"], lignes, inv.langue)).decode())
    if csv:
        # Virgules et UTF-8 signé : Brady Workstation, comme Excel, y lit les accents.
        texte = io.StringIO()
        csv_module.writer(texte).writerows([resultat["entetes"], *lignes])
        resultat.update(nom=export.nom_fichier("étiquettes" if inv.langue == "fr" else "labels", "csv"),
                        csv=base64.b64encode(texte.getvalue().encode("utf-8-sig")).decode())
    return resultat


def en_excel(entetes, lignes, langue="fr"):
    """Une seule feuille, sans cellule fusionnée ni ligne de titre : le format que tous ces logiciels acceptent."""
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = ecrivain.classeur_neuf()
    ws = wb.active
    ws.title = "Etiquettes" if langue == "fr" else "Labels"
    for i, ligne in enumerate([entetes, *lignes], 1):
        for j, valeur in enumerate(ligne, 1):
            c = ws.cell(i, j)
            ecrire_cellule(c, valeur)
            c.number_format = "@"       # du texte, jamais un nombre ni une date : « 1E5 » reste « 1E5 »
    for j, titre in enumerate(entetes, 1):
        ws.cell(1, j).font = Font(bold=True)
        ws.column_dimensions[get_column_letter(j)].width = min(50, max([len(titre)] + [len(x[j - 1]) for x in lignes[:300]]) + 2)
    ws.freeze_panes = "A2"
    return ecrivain.enregistrer(wb)
