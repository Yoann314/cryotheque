"""« Plans (consultation).pdf » (§ 17.2) : recréé à chaque enregistrement, lisible sur un
téléphone sans le logiciel. Index, plan de chaque étage, boîtes par ordre alphabétique,
tubes, et liste par tag. Signets et liens pour naviguer au doigt.

Écrit sans bibliothèque : un petit générateur PDF (polices standard Helvetica, encodage
Windows, donc accents français compris ; le texte reste cherchable dans le lecteur).
"""

import os
import html
import re
import zlib
from datetime import date
from types import SimpleNamespace

from modeles.generateur import catalogue
from modeles.generateur.edition import marque
from modeles.generateur.modele import ObjetPose

from . import metier, objets_poses, stockage, temperature as affichage_temperature
from .erreurs import Erreur
from .lecture import normaliser

LARGEUR, HAUTEUR = 595, 842  # A4 portrait, en points : toutes les impressions sont en A4
MARGE = 22

# Largeur moyenne des caractères d'Helvetica (en 1/1000 de la taille), assez juste pour couper les lignes.
_LARGEURS = {**{c: 556 for c in "0123456789abcdeghnopqu"}, **{c: 500 for c in "ckszvxy"},
             **{c: 278 for c in "fijlrt .,:;!|'"}, **{c: 722 for c in "ABCDHKNRUVXY"},
             **{c: 667 for c in "EPS"}, **{c: 611 for c in "FTZ"}, **{c: 778 for c in "GOQ"},
             "m": 833, "w": 722, "M": 833, "W": 944, "I": 278, "J": 500, "L": 556, "-": 333, "/": 278,
             "(": 333, ")": 333, "×": 584, "—": 1000, "·": 278}


def largeur(texte, taille, gras=False):
    return sum(_LARGEURS.get(c, 600 if gras else 556) for c in texte) * taille / 1000 * (1.05 if gras else 1)


def couper(texte, taille, place, lignes_max=3):
    """Coupe un texte en lignes de largeur `place` (mots coupés si besoin)."""
    mots, lignes, courant = str(texte).split(), [], ""
    for mot in mots:
        essai = f"{courant} {mot}".strip()
        if largeur(essai, taille) <= place:
            courant = essai
            continue
        if courant:
            lignes.append(courant)
        while largeur(mot, taille) > place and len(mot) > 1:
            n = max(1, int(len(mot) * place / largeur(mot, taille)))
            lignes.append(mot[:n])
            mot = mot[n:]
        courant = mot
    if courant:
        lignes.append(courant)
    if len(lignes) > lignes_max:
        lignes = lignes[:lignes_max]
        lignes[-1] = lignes[-1][:-1] + "…"
    return lignes


def _chaine(texte):
    o = str(texte).encode("cp1252", "replace")
    return b"(" + o.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _rvb(couleur):
    c = (couleur or "#ffffff").lstrip("#")
    if len(c) != 6:
        return (1, 1, 1)
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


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


class Document:
    def __init__(self, titre):
        self.titre = titre
        self.revision = None
        self.marque = ""
        self.pages = []      # [[commandes]]
        self.liens = []      # [[(rect, n° de page cible)]]
        self.signets = []    # [(titre, n° de page)]

    def page(self):
        self.pages.append([])
        self.liens.append([])
        return len(self.pages) - 1

    def _cmd(self, c):
        self.pages[-1].append(c)

    def texte(self, x, y, texte, taille=10, gras=False, couleur="#000000"):
        r, v, b = _rvb(couleur)
        self._cmd(b"BT /F%d %.1f Tf %.3f %.3f %.3f rg %.1f %.1f Td " % (2 if gras else 1, taille, r, v, b, x, HAUTEUR - y)
                  + _chaine(texte) + b" Tj ET")

    def rect(self, x, y, l, h, fond=None, trait="#888888", epaisseur=0.5):
        c = b"%.2f w " % epaisseur
        if fond:
            c += b"%.3f %.3f %.3f rg " % _rvb(fond)
        if trait:
            c += b"%.3f %.3f %.3f RG " % _rvb(trait)
        c += b"%.1f %.1f %.1f %.1f re " % (x, HAUTEUR - y - h, l, h)
        c += b"B" if fond and trait else b"f" if fond else b"S"
        self._cmd(c)

    def ligne(self, x1, y1, x2, y2, couleur="#999999", epaisseur=0.5):
        self._cmd(b"%.2f w %.3f %.3f %.3f RG %.1f %.1f m %.1f %.1f l S" % ((epaisseur,) + _rvb(couleur)
                  + (x1, HAUTEUR - y1, x2, HAUTEUR - y2)))

    def lien(self, x, y, l, h, page):
        self.liens[-1].append(((x, HAUTEUR - y - h, x + l, HAUTEUR - y), page))

    def octets(self):
        objets = []

        def ajouter(corps):
            objets.append(corps)
            return len(objets)

        catalogue = ajouter(None)
        pages_obj = ajouter(None)
        f1 = ajouter(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = ajouter(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        ids_pages = [ajouter(None) for _ in self.pages]
        for i, cmds in enumerate(self.pages):
            flux = zlib.compress(b"\n".join(cmds))
            contenu = ajouter(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(flux) + flux + b"\nendstream")
            annots = [ajouter(b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.1f %.1f %.1f %.1f] "
                              b"/Dest [%d 0 R /XYZ null null null] >>" % (r + (ids_pages[cible],)))
                      for r, cible in self.liens[i] if 0 <= cible < len(ids_pages)]
            objets[ids_pages[i] - 1] = (
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
                b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >>" % (pages_obj, LARGEUR, HAUTEUR, contenu, f1, f2)
                + (b" /Annots [" + b" ".join(b"%d 0 R" % a for a in annots) + b"]" if annots else b"") + b" >>")
        objets[pages_obj - 1] = (b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % p for p in ids_pages)
                                 + b"] /Count %d >>" % len(ids_pages))
        signets = [(t, p) for t, p in self.signets if 0 <= p < len(ids_pages)]
        racine_signets = ajouter(None) if signets else None
        if signets:
            ids = [ajouter(None) for _ in signets]
            for k, (t, p) in enumerate(signets):
                corps = b"<< /Title " + _chaine_unicode(t) + b" /Parent %d 0 R /Dest [%d 0 R /Fit]" % (racine_signets, ids_pages[p])
                if k:
                    corps += b" /Prev %d 0 R" % ids[k - 1]
                if k < len(ids) - 1:
                    corps += b" /Next %d 0 R" % ids[k + 1]
                objets[ids[k] - 1] = corps + b" >>"
            objets[racine_signets - 1] = b"<< /Type /Outlines /First %d 0 R /Last %d 0 R /Count %d >>" % (
                ids[0], ids[-1], len(ids))
        objets[catalogue - 1] = (b"<< /Type /Catalog /Pages %d 0 R" % pages_obj
                                 + (b" /Outlines %d 0 R /PageMode /UseOutlines" % racine_signets if signets else b"")
                                 + b" >>")
        infos = ajouter(b"<< /Title " + _chaine_unicode(self.titre) + b" /Producer (Cryotheque) >>")

        sortie = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        if self.revision is not None:
            sortie += f"%Cryotheque-Revision: {self.revision}\n".encode("ascii")
        positions = []
        for i, corps in enumerate(objets, start=1):
            positions.append(len(sortie))
            sortie += b"%d 0 obj\n" % i + corps + b"\nendobj\n"
        xref = len(sortie)
        sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
        sortie += b"".join(b"%010d 00000 n \n" % p for p in positions)
        sortie += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objets) + 1, catalogue, infos, xref)
        return bytes(sortie)


def _chaine_unicode(texte):
    """Chaîne UTF-16 (titres de signets et métadonnées : tous les caractères)."""
    return b"<FEFF" + str(texte).encode("utf-16-be").hex().upper().encode() + b">"


# --- Contenu ------------------------------------------------------------------------

def _entete(doc, titre, sous_titre=""):
    doc.rect(0, 0, LARGEUR, 44, fond="#1f5f99", trait=None)
    doc.texte(MARGE, 22, titre, 14, True, "#ffffff")
    if sous_titre:
        doc.texte(MARGE, 36, sous_titre, 8, False, "#dce6f1")
    doc.texte(LARGEUR - MARGE - 44, 36, "‹ index", 8, False, "#ffffff")
    doc.lien(LARGEUR - MARGE - 50, 26, 56, 16, 0)


def _pied(doc, inv, numero):
    doc.texte(MARGE, HAUTEUR - 12, doc.marque, 6, False, "#888888")
    doc.texte(LARGEUR - MARGE - 20, HAUTEUR - 12, str(numero + 1), 7, False, "#888888")


def _plans(doc, inv, a, rendu, unite="C"):
    """Une page par étage (ou plus, si l'étage est large ou haut)."""
    boites = {b.id: b for b in inv.boites}
    objets = objets_poses.noms_par_adresse(inv, a)
    premiere = None
    # Les étages hauts apparaissent d'abord dans le PDF ; l'étage 1 se lit
    # ainsi au bas du document, comme sur le meuble.
    for bloc in reversed(rendu["blocs"]):
        groupes = len(bloc["lignes"][0]["groupes"]) if bloc["lignes"] else 0
        largeurs = [len(g) for g in bloc["lignes"][0]["groupes"]] if groupes else []
        # Découper les racks en paquets pour garder des cases lisibles (≥ 33 pt).
        utile = LARGEUR - 2 * MARGE - 26
        paquets, courant = [], []
        for i, n in enumerate(largeurs):
            if courant and (sum(largeurs[j] for j in courant) + n) * 33 > utile:
                paquets.append(courant)
                courant = []
            courant.append(i)
        if courant:
            paquets.append(courant)
        for paquet in paquets or [[]]:
            colonnes = sum(largeurs[j] for j in paquet) or 1
            cote = min(70, (utile - 4 * (len(paquet) - 1)) / colonnes)
            haut = max(30, min(46, cote * 0.75))
            lignes = (bloc["lignes"] if a.type == "tiroirs"
                      else list(reversed(bloc["lignes"])))
            par_page = int((HAUTEUR - 44 - 40 - 30) // (haut + 2))
            for debut in range(0, max(1, len(lignes)), max(1, par_page)):
                n = doc.page()
                premiere = n if premiere is None else premiere
                titre = " · ".join(t for t in bloc["titre"] if t) or a.nom
                suite = ("" if len(paquets) == 1 else f" (rack {paquet[0] + 1})" if len(paquet) == 1
                         else f" (racks {paquet[0] + 1}-{paquet[-1] + 1})")
                temperature = affichage_temperature.afficher(a.temperature, unite, inv.langue)
                _entete(doc, f"{a.nom} — {titre}{suite}", f"{rendu['type']} · {temperature} · {a.piece}".strip(" ·"))
                y = 58
                x0 = MARGE + 26
                x = x0
                for j in paquet:
                    if bloc["entetes"][j]:
                        doc.texte(x + 1, y + 6, bloc["entetes"][j], 7.5, True, "#333333")
                    x += largeurs[j] * cote + 4
                y += 14
                for ligne in lignes[debut:debut + par_page]:
                    doc.texte(MARGE, y + haut / 2 - 1, ligne["libelle"], 7, True, "#555555")
                    sens = "Avant -> fond" if inv.langue == "fr" else "Front -> back"
                    doc.texte(MARGE, y + haut / 2 + 8, sens, 5.2, False, "#666666")
                    x = x0
                    for j in paquet:
                        for place in ligne["groupes"][j]:
                            if place is None:
                                doc.rect(x, y, cote - 2, haut, fond="#eeeeee", trait=None)
                            else:
                                b = boites.get(place["boite"])
                                principal = b and inv.tag_principal(b, "Personne" if inv.langue == "fr" else "Person")
                                doc.rect(x, y, cote - 2, haut, fond=(principal.couleur if principal else "#e5e7eb") if b
                                         else "#e5e7eb" if place["adresse"] in objets else "#ffffff",
                                         trait="#777777" if b else "#bbbbbb")
                                doc.texte(x + 2, y + 7, place["adresse"].split("-")[-1], 5.5, False, "#666666")
                                contenu = b.contenu if b else objets.get(place["adresse"])
                                if contenu:
                                    taille = 7 if cote > 50 else 6
                                    lignes_max = max(1, int((haut - 9) // (taille + 1)))
                                    for k, l in enumerate(couper(contenu, taille, cote - 6, lignes_max)):
                                        doc.texte(x + 2, y + 15 + k * (taille + 1), l, taille, k == 0)
                            x += cote
                        x += 4
                    y += haut + 2
                doc.texte(MARGE, HAUTEUR - 26, "Couleur : propriétaire (tag Personne). Blanc : place libre. Gris : pas de place.",
                          6.5, False, "#666666")
                _pied(doc, inv, n)
    return premiere


def _liste(doc, inv, titre, lignes, sous_titre=""):
    """Liste sur plusieurs pages : lignes = [(texte gauche, texte droit, gras?)]."""
    premiere, y = None, None
    for gauche, droite, gras in lignes:
        if y is None or y > HAUTEUR - (60 if gras else 34):  # pas de titre seul en bas de page
            n = doc.page()
            premiere = n if premiere is None else premiere
            _entete(doc, titre + (" (suite)" if n != premiere else ""), sous_titre)
            _pied(doc, inv, n)
            y = 62
        if gras:
            y += 4
            doc.texte(MARGE, y, gauche, 10, True, "#1f5f99")
            doc.texte(LARGEUR - MARGE - largeur(droite, 8), y, droite, 8, False, "#666666")
            y += 14
            continue
        doc.texte(MARGE, y, couper(gauche, 8.5, 230, 1)[0] if gauche else "", 8.5)
        doc.texte(MARGE + 238, y, droite, 8.5, True)
        doc.ligne(MARGE, y + 3.5, LARGEUR - MARGE, y + 3.5, "#e5e7eb")
        y += 12.5
    if premiere is None:
        premiere = doc.page()
        _entete(doc, titre, sous_titre)
        doc.texte(MARGE, 70, "(rien)", 9, False, "#888888")
        _pied(doc, inv, premiere)
    return premiere


def consultation(inv, unite="C"):
    from .api import rendu_appareil  # import local : api dépend de ce module par l'application

    doc = Document(f"Plans (consultation) — {inv.nom}")
    doc.revision = inv.revision
    doc.marque = marque(inv.revision)
    doc.page()  # l'index, rempli à la fin quand les numéros de pages sont connus
    pages_app = []
    for a in inv.appareils:
        rendu = rendu_appareil(inv, a, couches=True)
        p = _plans(doc, inv, a, rendu, unite)
        if p is not None:
            pages_app.append((a, rendu, p))
            doc.signets.append((a.nom, p))

    adresse = {b.id: metier.adresse(inv, b) for b in inv.boites}
    boites = sorted(inv.boites, key=lambda b: normaliser(b.contenu))
    lignes, lettre = [], None
    for b in boites:
        l = (normaliser(b.contenu)[:1] or "#").upper()
        if l != lettre:
            lettre = l
            lignes.append((l, "", True))
        lignes.append((b.contenu, adresse[b.id], False))
    p_boites = _liste(doc, inv, "Boîtes de A à Z", lignes, "Contenu, puis adresse (appareil-étage-rack-tiroir-place)")
    doc.signets.append(("Boîtes de A à Z", p_boites))

    tubes = sorted((t for t in inv.tubes if t.boite in adresse and t.statut in metier.STATUTS_PRESENTS),
                   key=lambda t: normaliser(t.nom))
    p_tubes = None
    if tubes:
        p_tubes = _liste(doc, inv, "Tubes de A à Z", [(t.nom + (" (sorti)" if t.statut == "sorti" else ""),
                                                       inv.adresse_tube(t), False) for t in tubes],
                         "Nom, puis adresse de la boîte : position")
        doc.signets.append(("Tubes de A à Z", p_tubes))

    lignes = []
    for t in sorted((t for t in inv.tags if t.etat == "actif"), key=lambda t: (t.categorie, normaliser(t.nom))):
        porteurs = [b for b in boites if t.nom in b.tags or t.nom in inv.tags_herites_boite(b)]
        if not porteurs:
            continue
        lignes.append((t.nom, f"{t.categorie} · {len(porteurs)} boîte(s)", True))
        lignes += [(b.contenu, adresse[b.id], False) for b in porteurs]
    p_tags = _liste(doc, inv, "Par tag", lignes, "Propriétaires, projets, équipes")
    doc.signets.append(("Par tag", p_tags))

    # Index (page 1), avec liens.
    doc.pages[0], doc.liens[0] = [], []
    sauve = doc.pages, doc.liens
    doc.pages, doc.liens = [doc.pages[0]], [doc.liens[0]]
    _entete(doc, f"{inv.nom}", f"Plans de consultation · mis à jour le {date.today().strftime('%d/%m/%Y')}")
    y = 66
    doc.texte(MARGE, y, "Pour retrouver une boîte, touchez une ligne :", 9, False, "#555555")
    y += 18
    entrees = [("Boîtes de A à Z", f"{len(inv.boites)} boîtes", p_boites)]
    if p_tubes is not None:
        entrees.append(("Tubes de A à Z", f"{len(tubes)} tubes", p_tubes))
    entrees.append(("Par tag (propriétaire, projet…)", "", p_tags))
    for a, rendu, p in pages_app:
        temperature = affichage_temperature.afficher(a.temperature, unite, inv.langue)
        entrees.append((f"Plan {a.nom}", f"{rendu['type']} · {temperature} · {rendu['boites']} boîte(s)", p))
    for titre, detail, p in entrees:
        doc.rect(MARGE, y - 12, LARGEUR - 2 * MARGE, 28, fond="#f4f6f9", trait="#cbd5e1")
        doc.texte(MARGE + 8, y + 2, titre, 11, True, "#1f2937")
        if detail:
            doc.texte(MARGE + 8, y + 12, detail, 7.5, False, "#6b7280")
        doc.texte(LARGEUR - MARGE - 34, y + 4, f"p. {p + 1}", 9, False, "#1f5f99")
        doc.lien(MARGE, y - 12, LARGEUR - 2 * MARGE, 28, p)
        y += 34
        if y > HAUTEUR - 60:
            break
    doc.texte(MARGE, HAUTEUR - 40, "Ce fichier se lit seulement : il est recréé à chaque enregistrement.", 7, False, "#888888")
    doc.texte(MARGE, HAUTEUR - 30, "Pour demander un changement : Détails.xlsx, onglet Mouvements.", 7, False, "#888888")
    _pied(doc, inv, 0)
    index, liens_index = doc.pages[0], doc.liens[0]
    doc.pages, doc.liens = sauve
    doc.pages[0], doc.liens[0] = index, liens_index
    doc.signets.insert(0, ("Index", 0))
    return doc.octets()


def nom_fichier(inv):
    return "Plans (consultation).pdf" if inv.langue == "fr" else "Plans (view only).pdf"


def ecrire(dossier, inv):
    """Écrit le PDF à côté des classeurs (remplacement atomique)."""
    chemin = dossier / nom_fichier(inv)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_bytes(consultation(inv))
    stockage.remplacer(temporaire, chemin)
    return chemin
