"""« Plans (consultation).pdf » (§ 17.2) : recréé à chaque enregistrement, lisible sur un
téléphone sans le logiciel. Index, plan de chaque appareil, boîtes et tubes par ordre alphabétique,
et liste par tag. Signets et liens pour naviguer au doigt. Et le plan A4 d'une boîte.
"""

import html
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from modeles.generateur import catalogue
from modeles.generateur.edition import marque
from modeles.generateur.modele import ObjetPose

from . import metier, objets_poses, stockage, temperature as affichage_temperature
from .erreurs import Erreur
from .lecture import normaliser
from .pdf_document import HAUTEUR, LARGEUR, MARGE, Document, _chaine, _rvb, couper, largeur


def _contenu_objet_pose(inv, objet):
    """Un portoir (ou une plaque) décrit comme une boîte : format, places et tubes."""
    noms, details = objet.champs.get("puits") or {}, objet.champs.get("puits_details") or {}
    lire = lambda texte: (ord(texte[0]) - 64, int(texte[1:]))
    positions = [lire(p) for p in objets_poses.positions_objet(inv, objet.type, objet.champs)]
    if not positions:
        raise Erreur("USAGE", "Cet objet n'a pas de places à imprimer.")
    tubes = []
    for texte, nom in noms.items():
        if str(nom or "").strip():
            ligne, colonne = lire(texte)
            tubes.append(SimpleNamespace(nom=str(nom).strip(), ligne=ligne, colonne=colonne, statut="present",
                                         bouchon=(details.get(texte) or {}).get("couleur") or ""))
    nom_type = objets_poses.catalogue(inv)[objet.type]["nom"]
    appareil = next((a.nom for a in inv.appareils if a.id == objet.appareil), objet.appareil)
    gabarit = dict(genre="grille", lignes=max(l for l, _ in positions), colonnes=max(c for _, c in positions),
                   noms=[nom_type, nom_type])
    return gabarit, tubes, positions, f"{appareil} · P{objet.plateau} · {objet.colonne},{objet.rangee} · {objet.id}"


def html_plan_boite_a4(inv, boite):
    """Construit un plan A4 imprimable d'une boîte ou d'un portoir, autonome et sans ressource externe."""
    fr = inv.langue == "fr"
    echapper = lambda valeur: html.escape(str(valeur or ""), quote=True)
    est_objet = isinstance(boite, ObjetPose)
    if est_objet:
        gabarit, tubes, positions, sous_titre = _contenu_objet_pose(inv, boite)
        nom = boite.nom
    else:
        gabarit = inv.g_boite(boite.gabarit)
        tubes = [t for t in inv.tubes if t.boite == boite.id and t.statut in metier.STATUTS_PRESENTS]
        positions = metier.positions_boite(inv, boite)
        sous_titre = f'{metier.adresse(inv, boite)} · {boite.id}'
        nom = boite.contenu
    par_position = {(t.ligne, t.colonne): t for t in tubes}
    palette = (inv.palettes or catalogue.PALETTES).get("Bouchons", [])
    couleurs = {c[0 if fr else 1]: c[2] for c in palette if len(c) >= 3}
    grille = ""
    if positions:
        cellules = []
        for ligne, colonne in sorted(positions):
            texte_position = (f"{chr(64 + ligne)}{colonne}" if est_objet
                              else metier.texte_position(inv, boite.gabarit, ligne, colonne, boite))
            tube = par_position.get((ligne, colonne))
            couleur = couleurs.get(tube.bouchon, tube.bouchon) if tube else ""
            couleur = couleur if re.fullmatch(r"#[0-9a-fA-F]{6}", couleur or "") else ""
            bouchon = (f'<i style="--bouchon:{couleur}" title="{echapper(tube.bouchon)}"></i>'
                       if tube and couleur else "")
            sortie = ("Sorti" if fr else "Taken out") if tube and tube.statut == "sorti" else ""
            cellules.append(
                f'<div class="place {"pleine" if tube else "libre"}">'
                f'<span class="position">{echapper(texte_position)}</span>{bouchon}'
                f'<strong>{echapper(tube.nom if tube else "")}</strong>'
                f'<small>{sortie}</small></div>')
        colonnes = gabarit.get("colonnes") or 1
        if gabarit.get("genre") == "compartiments":
            colonnes = min(len(positions), 12)
        rangees = gabarit.get("lignes") or max(1, (len(positions) + colonnes - 1) // colonnes)
    else:
        colonnes = rangees = 1
    # La feuille tient toujours sur UNE page A4 en portrait. Zone utile (marges de 10 mm ôtées),
    # moins l'en-tête et le pied ; ce qui reste sous la grille sert à écrire des notes.
    # 2 mm de sécurité sur chaque côté de la zone imprimable : un arrondi ne crée jamais de page vide.
    largeur_mm, hauteur_mm = 188, 274
    zone_h = hauteur_mm - 30
    case = max(3.0, min(largeur_mm / colonnes, zone_h / rangees) - 1)
    # Taille du texte d'après la taille de la case : lisible sans jamais déborder (3 lignes au plus).
    taille_nom = round(max(4.0, min(11.0, case * 0.42)), 1)
    taille_pos = round(max(3.5, min(8.0, case * 0.26)), 1)
    if positions:
        grille = (f'<div class="plan-grid" style="--colonnes:{colonnes};--rangees:{rangees};--case:{case:.2f}mm;'
                  f'--nom:{taille_nom}pt;--pos:{taille_pos}pt">' + "".join(cellules) + "</div>")
    else:
        grille = '<p class="sans-positions">' + ("Boîte sans positions individuelles" if fr else
                                                   "Box without individual positions") + "</p>"
        entetes = (["Nom", "Type d’échantillon", "Type de tube", "Statut"] if fr else
                   ["Name", "Sample type", "Tube type", "Status"])
        titres = "".join(f"<th>{x}</th>" for x in entetes)
        lignes = []
        # Une seule page : au-delà de ce que la feuille peut montrer, on l'indique au lieu de déborder.
        tries = sorted(tubes, key=lambda t: t.nom.casefold())
        place = 80
        if len(tries) > place:
            reste = len(tries) - place + 1
            tries = tries[:place - 1]
        else:
            reste = 0
        for tube in tries:
            statut = (("Présent" if fr else "Present") if tube.statut == "present"
                      else ("Sorti" if fr else "Taken out"))
            valeurs = (tube.nom, tube.type_echantillon, tube.type_tube, statut)
            lignes.append("<tr>" + "".join(f"<td>{echapper(v)}</td>" for v in valeurs) + "</tr>")
        if reste:
            lignes.append(f'<tr><td colspan="4" class="reste">… {reste} '
                          + ("autres tubes : voir le tableur" if fr else "more tubes: see the spreadsheet") + "</td></tr>")
        if lignes:
            grille += f'<table><thead><tr>{titres}</tr></thead><tbody>{"".join(lignes)}</tbody></table>'
    titre = ("Plan" if est_objet else "Plan de boîte") if fr else ("Plan" if est_objet else "Box plan")
    nombre = "tube" if len(tubes) == 1 else "tubes"
    places = len(positions) if positions else 0
    resume = f"{len(tubes)} {nombre}" + (f" / {places}" if places else "")
    imprimer = "Imprimer" if fr else "Print"
    aide = "Une feuille A4, format portrait." if fr else "One A4 sheet, portrait."
    notes = ""
    if positions and zone_h - rangees * (case + 1) > 20:
        remarques = "" if est_objet else boite.remarques
        notes = f'<section class="notes"><b>Notes</b> {echapper(remarques)}</section>'
    return f'''<!doctype html>
<html lang="{'fr' if fr else 'en'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{echapper(titre)} · {echapper(nom)}</title>
<style>
@page{{size:A4 portrait;margin:10mm}}*{{box-sizing:border-box}}
body{{font:10pt system-ui,-apple-system,sans-serif;color:#172033;margin:0;background:#dfe5ec}}
/* À l'écran : la feuille posée sur un fond gris, à sa taille réelle, avec le bouton d'impression. */
.barre{{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:12px;justify-content:center;padding:10px;background:#172033;color:#e2e8f0;font-size:10pt}}
.barre button{{font:700 11pt system-ui,sans-serif;padding:8px 18px;border:0;border-radius:999px;background:#8be9ff;color:#07111d;cursor:pointer}}
.feuille{{width:{largeur_mm}mm;height:{hauteur_mm}mm;margin:12mm auto;padding:0;background:#fff;overflow:hidden;
  box-shadow:0 0 0 10mm #fff,0 18px 50px rgba(0,0,0,.25);display:flex;flex-direction:column}}
header{{flex:none;height:18mm;display:flex;align-items:flex-end;justify-content:space-between;gap:6mm;border-bottom:0.6mm solid #26364f;padding:0 0 2.5mm;margin-bottom:4mm}}
h1{{font-size:17pt;line-height:1.1;margin:0 0 1mm;max-height:10mm;overflow:hidden}}.adresse{{color:#53627a;font-size:9pt}}
.resume{{flex:none;text-align:right;color:#53627a;font-size:9pt}}.resume strong{{display:block;font-size:15pt;color:#172033}}
main{{flex:0 1 auto;min-height:0;display:flex;align-items:flex-start;justify-content:center;overflow:hidden}}
.plan-grid{{display:grid;grid-template-columns:repeat(var(--colonnes),var(--case));grid-auto-rows:var(--case);gap:1mm}}
.place{{min-width:0;border:0.35mm solid #9aa6b2;border-radius:1mm;padding:0.5mm 0.7mm;position:relative;overflow:hidden;background:#fff}}
.place.pleine{{background:#f1f5f9;border-color:#64748b}}
.position{{display:block;font-size:var(--pos);line-height:1;color:#53627a}}
.place i{{position:absolute;right:0.7mm;top:0.7mm;width:calc(var(--case) * .16);height:calc(var(--case) * .16);max-width:3mm;max-height:3mm;border-radius:50%;background:var(--bouchon);border:0.2mm solid #334155}}
.place strong{{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;margin-top:0.4mm;font-size:var(--nom);overflow-wrap:anywhere;line-height:1.05}}
.place small{{display:block;font-size:var(--pos);color:#9a3412;line-height:1}}
.sans-positions{{padding:4mm 6mm;margin:0 0 3mm;background:#f1f5f9}}
main.liste{{flex:1;flex-direction:column;align-items:stretch}}
table{{width:100%;border-collapse:collapse;font-size:7.5pt}}th,td{{padding:0.8mm 2mm;border-bottom:0.25mm solid #d5dbe3;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:70mm}}th{{background:#eef2f7}}
td.reste{{color:#53627a;font-style:italic}}
.notes{{flex:1;min-height:0;overflow:hidden;margin-top:5mm;font-size:9.5pt;line-height:7mm;white-space:pre-wrap;color:#26364f;background:repeating-linear-gradient(transparent 0 6.8mm,#ccd4de 6.8mm 7mm)}}
.notes b{{color:#53627a;font-weight:600;margin-right:2mm}}
footer{{flex:none;margin-top:auto;height:6mm;padding-top:2mm;font-size:7pt;color:#53627a}}
@media print{{body{{background:#fff}}.barre{{display:none}}.feuille{{margin:0;box-shadow:none;break-inside:avoid;page-break-after:avoid}}}}
</style></head><body>
<div class="barre"><button type="button" data-imprimer>🖨 {imprimer}</button><span>{echapper(aide)}</span></div>
<div class="feuille">
<header><div><h1>{echapper(titre)} · {echapper(nom)}</h1><div class="adresse">{echapper(sous_titre)}</div></div>
<div class="resume"><strong>{echapper(resume)}</strong>{echapper(gabarit.get("noms", [""])[0 if fr else 1])}</div></header>
<main class="{'grille' if positions else 'liste'}">{grille}</main>
{notes}<footer>{echapper(marque(inv.revision))}</footer>
</div>
<script src="/plan-a4.js" defer></script>
</body></html>'''


# --- Contenu ------------------------------------------------------------------------

BLEU, GRIS = "#1f5f99", "#5b6770"
# Français, puis anglais : le PDF suit la langue des classeurs.
MOTS = {
    "titre": ("Plans (consultation)", "Plans (view only)"),
    "jour": ("Plans de consultation · mis à jour le {}", "Plans to consult · updated {}"),
    "aide": ("Touchez une lettre, une ligne ou un appareil pour y aller.", "Tap a letter, a line or a piece of equipment to go there."),
    "boites": ("Boîtes de A à Z", "Boxes from A to Z"),
    "tubes": ("Tubes de A à Z", "Tubes from A to Z"),
    "tags": ("Par tag", "By tag"),
    "tags_aide": ("Propriétaires, projets, équipes", "Owners, projects, teams"),
    "boites_aide": ("Contenu et adresse. Touchez une ligne pour voir la boîte sur le plan.", "Contents and address. Tap a line to see the box on the map."),
    "tubes_aide": ("Nom, puis adresse de la boîte et position.", "Name, then address of the box and position."),
    "appareils": ("Appareils", "Equipment"),
    "boite": ("boîte", "box"), "boites_n": ("boîtes", "boxes"), "tube": ("tube", "tube"), "tubes_n": ("tubes", "tubes"),
    "sorti": (" (sorti)", " (taken out)"),
    "suite": (" (suite)", " (continued)"),
    "rien": ("(rien)", "(nothing)"),
    "libre": ("place libre", "free place"),
    "sens": ("Dans une rangée : avant → fond.", "In a row: front → back."),
    "couleur": ("Couleur : propriétaire de la boîte.", "Colour: owner of the box."),
    "lecture": ("Ce fichier se lit seulement : il est recréé à chaque enregistrement.", "This file is view only: it is created again each time the inventory is saved."),
    "demande": ("Pour demander un changement : Détails.xlsx, onglet Mouvements.", "To ask for a change: Details.xlsx, Movements sheet."),
}


def _dire(inv):
    rang = 0 if inv.langue == "fr" else 1
    return lambda cle: MOTS[cle][rang]


def _nombre(dit, n, cle):
    return f"{n} {dit(cle + 's_n' if n > 1 else cle)}"


def _temperature(inv, a, unite):
    texte = affichage_temperature.afficher(a.temperature, unite, inv.langue)
    return texte if inv.langue == "fr" else texte.replace("(azote)", "(nitrogen)").replace("ambiante", "room temperature")


def _naturel(texte):
    """« HeLa 2 » avant « HeLa 10 »."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", normaliser(texte)) if x]


def _clair(couleur, part=0.24):
    return "#" + "".join(f"{round(255 - (255 - 255 * c) * part):02x}" for c in _rvb(couleur))


def _entete(doc, titre, sous_titre=""):
    doc.rect(0, 0, doc.l, 44, fond=BLEU, trait=None)
    doc.texte(MARGE, 22, couper(titre, 14, doc.l - 2 * MARGE - 60, 1)[0] if titre else "", 14, True, "#ffffff")
    if sous_titre:
        doc.texte(MARGE, 36, sous_titre, 8, False, "#dce6f1")
    if len(doc.pages) > 1:
        doc.texte(doc.l - MARGE - 44, 36, "‹ index", 9, False, "#ffffff")
        doc.lien(doc.l - MARGE - 60, 14, 72, 30, 0)


def _pied(doc, inv, numero):
    doc.texte(MARGE, doc.h - 12, doc.marque, 6, False, "#888888")
    doc.texte(doc.l - MARGE - 20, doc.h - 12, str(numero + 1), 7, False, "#888888")


CASE_MIN, ECART_RACK, TITRE_BLOC = 25, 6, 25


def _paquets(largeurs, colonnes_max):
    """Les racks d'un étage trop large se répartissent en plusieurs rangées de racks."""
    paquets, courant = [], []
    for i, n in enumerate(largeurs):
        if courant and sum(largeurs[j] for j in courant) + n > colonnes_max:
            paquets.append(courant)
            courant = []
        courant.append(i)
    return paquets + ([courant] if courant else [])


def _plans(doc, inv, a, rendu, dit, unite, page_de):
    """Un appareil par page quand il tient, l'étage du haut en premier, comme sur le meuble. Renvoie sa première page."""
    boites = {b.id: b for b in inv.boites}
    objets = objets_poses.noms_par_adresse(inv, a)
    blocs = [b for b in reversed(rendu["blocs"]) if b["lignes"]]
    groupes = [[len(g) for g in b["lignes"][0]["groupes"]] for b in blocs]
    etiquette = max([14, *(largeur(l["libelle"], 7, True) + 6 for b in blocs for l in b["lignes"])])

    def colonnes_max(utile, racks):
        return int((utile - etiquette - ECART_RACK * (racks - 1)) // CASE_MIN)

    racks = max([1, *(len(g) for g in groupes)])
    plus_large = max([1, *(sum(g) for g in groupes)])
    paysage = plus_large > colonnes_max(LARGEUR - 2 * MARGE, racks) and plus_large > 12
    utile = (HAUTEUR if paysage else LARGEUR) - 2 * MARGE
    haut_page = LARGEUR if paysage else HAUTEUR
    limite = max(1, colonnes_max(utile, racks))
    sections = []           # [(titre, entêtes, lignes, racks montrés)]
    for bloc, largeurs in zip(blocs, groupes):
        titre = " · ".join(t for t in bloc["titre"] if t) or a.nom
        lignes = bloc["lignes"] if a.type == "tiroirs" else list(reversed(bloc["lignes"]))
        sections += [(titre, bloc["entetes"], lignes, paquet, largeurs) for paquet in _paquets(largeurs, limite)]
    plus_large = max([1, *(sum(s[4][j] for j in s[3]) for s in sections)])
    plus_de_racks = max([1, *(len(s[3]) for s in sections)])

    # Les canisters d'une cuve se rangent côte à côte ; les étages d'un congélateur restent l'un sur l'autre.
    cote, de_front = min(64, (utile - etiquette - ECART_RACK * (plus_de_racks - 1)) / plus_large), 1
    if a.type == "azote":
        for n in range(len(sections), 1, -1):
            essai = ((utile - 10 * (n - 1)) / n - etiquette - ECART_RACK * (plus_de_racks - 1)) / plus_large
            if essai >= 40:
                cote, de_front = min(64, essai), n
                sections.reverse()          # de gauche à droite : 1, 2, 3…
                break
    etages = [sections[i:i + de_front] for i in range(0, len(sections), de_front)]
    rangees = [max(len(s[2]) for s in etage) for etage in etages]
    debut_y, fin_y = 70, haut_page - 34
    ideal = min(46, max(40, cote * 0.8))
    serre = ((fin_y - debut_y) - TITRE_BLOC * len(etages)) / max(1, sum(rangees)) - 2
    haut = min(ideal, serre) if serre >= 21 else 30

    proprietaires, premiere, y = {}, None, None
    personne = "Personne" if inv.langue == "fr" else "Person"
    for b in boites.values():
        if b.appareil == a.id and (tag := inv.tag_principal(b, personne)):
            proprietaires.setdefault(tag.nom, tag.couleur)
    temperature = _temperature(inv, a, unite)

    def nouvelle_page():
        nonlocal premiere
        n = doc.page(paysage)
        _entete(doc, a.nom + ("" if premiere is None else dit("suite")),
                " · ".join(x for x in (rendu["type"], temperature, a.piece, _nombre(dit, rendu["boites"], "boite")) if x))
        premiere = n if premiere is None else premiere
        x = MARGE
        for nom, couleur in sorted(proprietaires.items(), key=lambda p: _naturel(p[0])):
            place = largeur(nom, 7) + 20
            if x + place > doc.l - MARGE - 60:
                doc.texte(x, 58, "…", 7, False, GRIS)
                break
            doc.rect(x, 52, 7, 7, fond=couleur or "#9aa7b0", trait=None)
            doc.texte(x + 10, 58, nom, 7, False, GRIS)
            x += place
        doc.texte(MARGE, doc.h - 22, f"{dit('couleur')} {dit('sens') if plus_large > 1 else ''}", 6.5, False, GRIS)
        _pied(doc, inv, n)
        return n

    def case(x, y, place):
        if place is None:
            return
        b = boites.get(place["boite"])
        contenu = b.contenu if b else objets.get(place["adresse"])
        if b:
            principal = inv.tag_principal(b, personne)
            couleur = (principal and principal.couleur) or "#9aa7b0"
            doc.rect(x, y, cote - 2, haut, fond=_clair(couleur), trait="#8b98a1", epaisseur=0.4)
            doc.rect(x, y, 2.6, haut, fond=couleur, trait=None)
            page_de[b.id] = len(doc.pages) - 1
        else:
            doc.rect(x, y, cote - 2, haut, fond="#eef1f3" if contenu else None, trait="#d3dade", epaisseur=0.4)
        numero = place["adresse"].split("-")[-1]
        doc.texte(x + cote - 4 - largeur(numero, 5), y + haut - 2.5, numero, 5, False, "#7d8a92")
        if contenu:
            # Un mot long rapetisse plutôt que d'être coupé ; le bas de la case reste au numéro de la place.
            mot = max(largeur(m, 1) for m in contenu.split()) if contenu.split() else 1
            taille = max(4.2, min(7 if cote > 50 else 6 if cote > 36 else 5.6, (cote - 8) / mot))
            while taille > 4.6 and len(couper(contenu, taille, cote - 7.8, 99)) > (haut - 7) // (taille + 0.7):
                taille -= 0.4
            for k, l in enumerate(couper(contenu, taille, cote - 7.8, max(1, int((haut - 7) // (taille + 0.7))))):
                doc.texte(x + 4.2, y + taille + 1 + k * (taille + 0.7), l, taille, False, "#111820")

    for etage, n_rangees in zip(etages, rangees):
        par_page = max(1, int((fin_y - debut_y - TITRE_BLOC) // (haut + 2)))
        for debut in range(0, n_rangees, par_page):
            reste = min(par_page, n_rangees - debut)
            if y is None or y + TITRE_BLOC + reste * (haut + 2) > fin_y + 1:
                nouvelle_page()
                y = debut_y
            for k, (titre, entetes, lignes, paquet, largeurs) in enumerate(etage):
                x0 = MARGE + k * ((utile + 10) / de_front)
                doc.texte(x0, y + 7, titre + (dit("suite") if debut else ""), 9, True, BLEU)
                x = x0 + etiquette
                for j in paquet:
                    if entetes[j]:
                        doc.texte(x + 1, y + 18, couper(entetes[j], 6.5, max(20, largeurs[j] * cote), 1)[0], 6.5, True, GRIS)
                    x += largeurs[j] * cote + ECART_RACK
                for i, ligne in enumerate(lignes[debut:debut + par_page]):
                    haut_ligne = y + 21 + i * (haut + 2)
                    doc.texte(x0, haut_ligne + haut / 2 + 2.5, ligne["libelle"], 7, True, GRIS)
                    x = x0 + etiquette
                    for j in paquet:
                        for place in ligne["groupes"][j]:
                            case(x, haut_ligne, place)
                            x += cote
                        x += ECART_RACK
            y += TITRE_BLOC + reste * (haut + 2)
    return premiere


COLONNES, ENTRE_COLONNES, INTERLIGNE = 2, 18, 11.5


def _liste(doc, inv, dit, titre, lignes, sous_titre="", reperes=None):
    """Liste en deux colonnes : lignes = [(texte, à droite, titre ?, page liée ou None)]. Remplit reperes : [(titre, page)]."""
    premiere, colonne, y = None, 0, None
    place = (LARGEUR - 2 * MARGE - ENTRE_COLONNES * (COLONNES - 1)) / COLONNES
    for gauche, droite, gras, page in lignes:
        if y is not None and y > HAUTEUR - (62 if gras else 32):  # pas de titre seul en bas de colonne
            colonne, y = colonne + 1, 62
        if y is None or colonne == COLONNES:
            n = doc.page()
            premiere = n if premiere is None else premiere
            _entete(doc, titre + (dit("suite") if n != premiere else ""), sous_titre)
            _pied(doc, inv, n)
            colonne, y = 0, 62
        x = MARGE + colonne * (place + ENTRE_COLONNES)
        if gras:
            y += 5
            doc.texte(x, y, gauche, 10, True, BLEU)
            if droite:
                doc.texte(x + place - largeur(droite, 7.5), y, droite, 7.5, False, GRIS)
            if reperes is not None:
                reperes.append((gauche, len(doc.pages) - 1))
            y += 13
            continue
        a_droite = largeur(droite, 7.5, True)
        doc.texte(x, y, (couper(gauche, 8, max(60, place - a_droite - 8), 1) or [""])[0], 8)
        doc.texte(x + place - a_droite, y, droite, 7.5, True)
        doc.ligne(x, y + 3.2, x + place, y + 3.2, "#e5e7eb")
        if page is not None:
            doc.lien(x, y - 8.3, place, INTERLIGNE, page)
        y += INTERLIGNE
    if premiere is None:
        premiere = doc.page()
        _entete(doc, titre, sous_titre)
        doc.texte(MARGE, 70, dit("rien"), 9, False, "#888888")
        _pied(doc, inv, premiere)
    return premiere


def consultation(inv, unite="C"):
    with inv.fige():
        return _consultation(inv, unite)


def _par_lettre(elements, nom):
    """Trie par nom, avec un titre à chaque nouvelle initiale (les chiffres et les signes ensemble)."""
    lettre = None
    for x in sorted(elements, key=lambda x: _naturel(nom(x))):
        l = normaliser(nom(x))[:1].upper()
        l = l if l.isalpha() else "0-9"
        if l != lettre:
            lettre = l
            yield l, None
        yield None, x


LIENS_TUBES = 5000          # au-delà, un lien par tube pèserait plus lourd que le reste du fichier


def _consultation(inv, unite):
    from .api import rendu_appareil  # import local : api dépend de ce module par l'application

    dit = _dire(inv)
    doc = Document(f"{dit('titre')} — {inv.nom}")
    doc.revision = inv.revision
    doc.marque = marque(inv.revision)
    # L'index se remplit à la fin, quand les numéros de pages sont connus : ses pages sont réservées.
    n_index = 1 + max(0, -(-(len(inv.appareils) - 44) // 56))       # 44 appareils sous les listes, 56 par page ensuite
    for _ in range(n_index):
        doc.page()

    pages_app, page_de = [], {}
    for a in inv.appareils:
        rendu = rendu_appareil(inv, a, couches=True)
        p = _plans(doc, inv, a, rendu, dit, unite, page_de)
        pages_app.append((a, rendu, p))

    adresse = {b.id: metier.adresse(inv, b) for b in inv.boites}
    lettres_boites, lettres_tubes = [], []
    p_boites = _liste(doc, inv, dit, dit("boites"), [
        (l, "", True, None) if b is None else (b.contenu, adresse[b.id], False, page_de.get(b.id))
        for l, b in _par_lettre(inv.boites, lambda b: b.contenu)], dit("boites_aide"), lettres_boites)
    tubes = [t for t in inv.tubes if t.boite in adresse and t.statut in metier.STATUTS_PRESENTS]
    p_tubes = None
    if tubes:
        lies = len(tubes) <= LIENS_TUBES
        p_tubes = _liste(doc, inv, dit, dit("tubes"), [
            (l, "", True, None) if t is None else (t.nom + (dit("sorti") if t.statut == "sorti" else ""), inv.adresse_tube(t), False,
                                                   page_de.get(t.boite) if lies else None)
            for l, t in _par_lettre(tubes, lambda t: t.nom)], dit("tubes_aide"), lettres_tubes)

    lignes, triees = [], sorted(inv.boites, key=lambda b: _naturel(b.contenu))
    for t in sorted((t for t in inv.tags if t.etat == "actif"), key=lambda t: (t.categorie, normaliser(t.nom))):
        porteurs = [b for b in triees if t.nom in b.tags or t.nom in inv.tags_herites_boite(b)]
        if porteurs:
            lignes.append((t.nom, f"{t.categorie} · {_nombre(dit, len(porteurs), 'boite')}", True, None))
            lignes += [(b.contenu, adresse[b.id], False, page_de.get(b.id)) for b in porteurs]
    p_tags = _liste(doc, inv, dit, dit("tags"), lignes, dit("tags_aide"))

    doc.signets = [("Index", 0), *((a.nom, p) for a, _r, p in pages_app if p is not None), (dit("boites"), p_boites),
                   *([(dit("tubes"), p_tubes)] if tubes else []), (dit("tags"), p_tags)]
    listes = [(dit("boites"), _nombre(dit, len(inv.boites), "boite"), p_boites, lettres_boites),
              *([(dit("tubes"), _nombre(dit, len(tubes), "tube"), p_tubes, lettres_tubes)] if tubes else []),
              (dit("tags"), dit("tags_aide"), p_tags, [])]
    _index(doc, inv, dit, unite, n_index, listes, pages_app)
    return doc.octets()


def _index(doc, inv, dit, unite, n_index, listes, pages_app):
    """La première page, écrite en dernier : les listes et leurs lettres, puis les appareils."""
    suite = doc.pages[n_index:], doc.liens[n_index:], doc.formats[n_index:]
    doc.pages, doc.liens, doc.formats = [], [], []
    jour = date.today()

    def page():
        n = doc.page()
        _entete(doc, inv.nom, dit("jour").format(jour.strftime("%d/%m/%Y") if inv.langue == "fr" else jour.isoformat()))
        doc.texte(MARGE, HAUTEUR - 34, dit("lecture"), 7, False, "#888888")
        doc.texte(MARGE, HAUTEUR - 25, dit("demande"), 7, False, "#888888")
        _pied(doc, inv, n)

    def bouton(x, y, l, titre, detail, cible):
        doc.rect(x, y, l, 22, fond="#f4f6f9", trait="#cbd5e1")
        numero = "" if cible is None else f"p. {cible + 1}"        # un appareil sans étage n'a pas de plan
        place = l - largeur(numero, 8) - 20
        doc.texte(x + 7, y + (9.5 if detail else 14), couper(titre, 9.5, place, 1)[0], 9.5, True, "#1f2937")
        if detail:
            doc.texte(x + 7, y + 18, couper(detail, 6.5, place, 1)[0], 6.5, False, GRIS)
        doc.texte(x + l - 7 - largeur(numero, 8), y + 14, numero, 8, False, BLEU)
        if cible is not None:
            doc.lien(x, y, l, 22, cible)

    page()
    doc.texte(MARGE, 60, dit("aide"), 8.5, False, GRIS)
    y, utile = 70, LARGEUR - 2 * MARGE
    for titre, detail, cible, lettres in listes:
        bouton(MARGE, y, utile, titre, detail, cible)
        y += 25
        x = MARGE
        for lettre, p in lettres[:40]:
            l = 26 if len(lettre) > 1 else 18
            if x + l > LARGEUR - MARGE:
                break
            doc.rect(x, y, l - 2, 17, fond=None, trait="#cbd5e1")
            doc.texte(x + (l - 2 - largeur(lettre, 8, True)) / 2, y + 11.5, lettre, 8, True, BLEU)
            doc.lien(x, y, l, 17, p)
            x += l
        y += 24 if lettres else 4
    y += 10
    doc.texte(MARGE, y, dit("appareils"), 10, True, BLEU)
    y += 6
    moitie, colonne = (utile - 10) / 2, 0
    for a, rendu, cible in pages_app:
        if y + 24 > HAUTEUR - 42:
            page()
            y, colonne = 60, 0
        detail = " · ".join(x for x in (rendu["type"], _temperature(inv, a, unite), a.piece,
                                        _nombre(dit, rendu["boites"], "boite")) if x)
        bouton(MARGE + colonne * (moitie + 10), y, moitie, a.nom, detail, cible)
        colonne = 1 - colonne
        y += 0 if colonne else 26
    while len(doc.pages) < n_index:
        page()
    if len(doc.pages) != n_index:
        raise ValueError("index du PDF trop long")
    doc.pages, doc.liens, doc.formats = doc.pages + suite[0], doc.liens + suite[1], doc.formats + suite[2]


def nom_fichier(inv):
    return "Plans (consultation).pdf" if inv.langue == "fr" else "Plans (view only).pdf"


def ecrire(dossier, inv):
    """Écrit le PDF à côté des classeurs (remplacement atomique)."""
    chemin = Path(dossier) / nom_fichier(inv)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_bytes(consultation(inv))
    stockage.remplacer(temporaire, chemin)
    return chemin
