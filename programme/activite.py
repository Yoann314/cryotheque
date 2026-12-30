"""Ce qui s'est passé dans l'inventaire, raconté à partir du journal : une entrée par enregistrement.

Le journal garde une ligne par champ modifié. Ici, chaque enregistrement devient quelques faits lisibles :
« 3 tubes ajoutés », « Boîte « PBMC » déplacée de A à B ». Les conséquences (l'adresse de cent tubes quand leur
boîte bouge, les étages d'un appareil qu'on vient de créer) ne sont pas répétées.
"""

import re
from collections import OrderedDict
from pathlib import Path

from . import etats_avant as etats
from .gabarits import normaliser
from .historique import NOM_SAUVEGARDE

GESTES = ("ajout", "suppression", "corbeille", "restauration", "elimination", "epuisement", "perte", "pret", "retour", "sortie", "rentree", "deplacement",
          "modification", "attente", "reglage", "controle", "entretien")
SUJETS = {"BX": "boite", "TU": "tube", "AP": "appareil", "ET": "etage", "RK": "rack", "TI": "tiroir", "OP": "objet",
          "CO": "contenant"}
STRUCTURE = ("etage", "rack", "tiroir", "contenant")
CONFIGURATION = ("gabarits", "tags", "glossaire", "palettes", "inventaire", "types", "champs", "modeles", "categories")
NAISSANCES = ("création", "retrait", "nouveau tube", "retrait tube", "objet posé créé", "objet posé retiré", "tag créé")
OBJETS_MONTRES = 12         # par fait ; le nombre exact reste donné
DETAILS_MONTRES = 8         # par objet
FINS = dict(jete="elimination", epuise="epuisement", perdu="perte")      # un tube qui ne reviendra pas
FILTRES = dict(ajouts=("ajout",), deplacements=("deplacement",), corbeille=("corbeille", "suppression", "restauration", "elimination"),
               sorties=("sortie", "rentree", "epuisement", "perte", "pret", "retour"), modifications=("modification", "attente", "reglage"), controles=("controle", "entretien"))


def _sujet(ident):
    m = re.fullmatch(r"([A-Z]{2})\d+", str(ident or ""))
    return SUJETS.get(m.group(1), "") if m else ""


def _lire(ligne, depart="corbeille", revenus=()):
    """(geste, sujet, objet, nom connu) d'une ligne du journal, ou None si elle ne raconte rien.

    `depart` : ce que veut dire un objet qui quitte l'inventaire. D'ordinaire il va à la corbeille ; une annulation
    ou un retour en arrière, eux, l'effacent. `revenus` : objets déjà connus, que leur « création » fait revenir.
    """
    champ, ident = str(ligne.get("champ") or ""), str(ligne.get("objet") or "")
    avant, apres = str(ligne.get("avant") or ""), str(ligne.get("apres") or "")
    sujet = _sujet(ident)
    arrivee = "restauration" if ident in revenus else "ajout"
    if champ == "création":
        return arrivee, "boite", ident, apres
    if champ == "retrait":
        return depart, "boite", ident, avant
    if champ == "nouveau tube":
        return "ajout", "tube", ident, apres
    if champ == "retrait tube":
        return "suppression", "tube", ident, avant
    if champ == "objet posé créé":
        return arrivee, "objet", ident, apres
    if champ == "objet posé retiré":
        return depart, "objet", ident, avant
    if champ in ("appareils : création", "structure : création"):
        return arrivee, sujet or "appareil", ident, apres
    if champ in ("appareils : retrait", "structure : retrait"):
        return depart, sujet or "appareil", ident, avant
    if champ in ("emprunt créé", "emprunt : rendu_le", "emprunt retiré"):
        objet = str(ligne.get("adresse") or ident)
        return ("pret" if champ == "emprunt créé" else "retour"), _sujet(objet) or "tube", objet, ""
    if champ.startswith("emprunt : "):
        return None
    if champ.startswith("entretien"):
        return "entretien", "appareil", str(ligne.get("adresse") or ident), ""
    if champ == "corbeille":
        geste = "restauration" if apres == "restaurée" else "suppression" if apres == "supprimée définitivement" else "corbeille"
        return geste, sujet or "boite", ident, ""
    if champ == "demande de mouvement":
        return "attente", "demande", ident, ""
    if champ == "À vérifier":
        return "attente", "verification", ident, ""
    if champ in ("verifiee_le", "verifiee_par", "constat"):
        return "controle", "boite", ident, ""
    if champ == "tag créé":
        return "ajout", "tag", ident, ident
    if champ == "paramètre d'inventaire" or " : " in champ and champ.split(" : ")[0] in CONFIGURATION:
        return "reglage", "reglage", ident, ""
    if champ == "statut":
        if apres == "corbeille":
            return "corbeille", "tube", ident, ""
        if avant == "corbeille":
            return "restauration", "tube", ident, ""
        return ("rentree" if apres == "present" else FINS.get(apres, "sortie")), "tube", ident, ""
    if champ in ("adresse", "objet posé : appareil", "objet posé : plateau"):
        return "deplacement", sujet or "tube", ident, ""
    if champ.startswith("statut · ") and sujet == "tube":     # petit tube rangé dans un Falcon
        petit = champ.split(" · ", 1)[1]
        return ("rentree" if apres == "present" else "sortie"), "petit", f"{ident} · {petit}", petit
    if not sujet:
        return "reglage", "reglage", ident, ""
    return "modification", sujet, ident, ""


def _lieu(adresse, noms):
    """Adresse à montrer : un objet posé est noté « AP1 · 3 » dans le journal, un emprunt « TU12 »."""
    ident = adresse.split(" · ")[0]
    return (noms.get(ident) or "") if _sujet(ident) == "appareil" else "" if _sujet(ident) else adresse


PARTIS = ("suppression", "corbeille")
ARRIVES = ("ajout", "restauration")


def resumer(lignes, noms, depart="corbeille", revenus=()):
    """Les faits d'un ensemble de changements, du plus marquant au plus discret."""
    lus = [(l, lu) for l in lignes if (lu := _lire(l, depart, revenus))]
    # Une boîte déplacée emmène ses tubes ; renommer ou réorganiser un appareil change toutes les adresses.
    boites = [(str(l.get("avant") or ""), str(l.get("apres") or "")) for l, (geste, sujet, _i, _n) in lus
              if geste == "deplacement" and sujet == "boite"]
    appareil_neuf = any(geste in ARRIVES and sujet == "appareil" for _l, (geste, sujet, _i, _n) in lus)
    appareil_parti = any(geste in PARTIS and sujet == "appareil" for _l, (geste, sujet, _i, _n) in lus)
    adresses = any(str(l.get("champ")).startswith(("appareils : ", "structure : ")) for l, _lu in lus)
    boites_bougees = {g: {str(l.get("adresse") or "") for l, (geste, sujet, _i, _n) in lus if sujet == "boite" and geste == g}
                      for g in PARTIS + ("restauration",)}
    objets = OrderedDict()
    for ligne, (geste, sujet, ident, nom) in lus:
        avant, apres = str(ligne.get("avant") or ""), str(ligne.get("apres") or "")
        if geste == "deplacement" and ligne.get("champ") == "adresse":
            if sujet == "boite" and adresses:
                continue
            if sujet == "tube" and (adresses or any(a and b and avant.startswith(a + ":") and apres.startswith(b + ":")
                                                    for a, b in boites)):
                continue
        if sujet in STRUCTURE and ((appareil_neuf and geste in ARRIVES) or (appareil_parti and geste in PARTIS)):
            continue
        cle = (sujet, ident)
        o = objets.setdefault(cle, dict(geste=geste, nom=nom, adresse="", changements=[]))
        # Un tube ajouté porte aussi des tags, une position : c'est l'ajout qu'on raconte.
        if GESTES.index(geste) < GESTES.index(o["geste"]):
            o["geste"] = geste
        o["nom"] = o["nom"] or nom
        o["adresse"] = str(ligne.get("adresse") or "") or o["adresse"]
        o["changements"].append([str(ligne.get("champ") or ""), avant, apres])
    # Les tubes d'une boîte partent et reviennent avec elle : seuls les autres se racontent à part.
    for cle in [c for c, o in objets.items() if c[0] == "tube" and o["adresse"].split(":")[0] in boites_bougees.get(o["geste"], ())]:
        del objets[cle]
    faits = OrderedDict()
    for (sujet, ident), o in objets.items():
        f = faits.setdefault((o["geste"], sujet), dict(geste=o["geste"], sujet=sujet, nombre=0, objets=[]))
        f["nombre"] += 1
        if len(f["objets"]) < OBJETS_MONTRES:
            utiles = [c for c in o["changements"] if not c[0].endswith(NAISSANCES)]
            f["objets"].append(dict(id=ident, nom=o["nom"] or noms.get(ident, "") or ident,
                                    adresse=_lieu(o["adresse"], noms),
                                    changements=[[c, a[:160], b[:160]] for c, a, b in utiles[:DETAILS_MONTRES]],
                                    autres=max(0, len(utiles) - DETAILS_MONTRES)))
    ordre = {"boite": 0, "tube": 1, "objet": 2, "appareil": -1}
    return sorted(faits.values(), key=lambda f: (GESTES.index(f["geste"]), ordre.get(f["sujet"], 3)))


def noms_connus(inv, journal):
    """Nom de chaque objet, y compris ceux qui n'existent plus."""
    noms = {}
    for l in journal:
        champ = l.get("champ")
        if champ in ("création", "nouveau tube", "objet posé créé", "appareils : création", "structure : création"):
            noms[l.get("objet")] = l.get("apres")
        elif champ in ("contenu", "nom", "objet posé : nom", "appareils : nom", "structure : nom"):
            noms[l.get("objet")] = l.get("apres")
        elif champ in ("retrait", "retrait tube", "objet posé retiré", "appareils : retrait", "structure : retrait"):
            noms[l.get("objet")] = l.get("avant")
    if inv is not None:
        noms.update({a.id: a.nom for a in inv.appareils})
        noms.update({b.id: b.contenu for b in inv.boites})
        noms.update({t.id: t.nom for t in inv.tubes})
        noms.update({o.id: o.nom for o in inv.objets_poses})
    return {k: v for k, v in noms.items() if v}


def _sauvegardes(dossier):
    """{opération : sauvegarde faite juste avant elle}, d'après les seuls noms de dossiers."""
    try:
        noms = [n for n in etats.noms(dossier) if NOM_SAUVEGARDE.fullmatch(n)]
    except OSError:         # serveur coupé un instant : l'activité s'affiche quand même, sans ses liens
        return {}
    return {n.split("_", 2)[2]: n for n in noms}


def raconter(dossier, inv, journal, debut=0, limite=40, q="", auteur="", genre="", objet=""):
    """Les enregistrements du plus récent au plus ancien, filtrés."""
    groupes = OrderedDict()
    for l in journal:
        groupes.setdefault(l.get("operation") or l.get("date"), []).append(l)
    for operation, lignes in groupes.items():      # une mise à jour du catalogue faite au passage ne se raconte pas
        groupes[operation] = [l for l in lignes if l.get("origine") != "catalogue"] or lignes
    noms = noms_connus(inv, journal)
    auteurs = sorted({l.get("auteur") for l in journal if l.get("auteur")}, key=normaliser)
    cherche, debut = normaliser(q).strip(), max(0, int(debut or 0))
    limite = max(1, min(200, int(limite or 40)))
    voulus = FILTRES.get(genre)
    dans_boite = {t.id for t in inv.tubes if t.boite == objet} if inv is not None and _sujet(objet) == "boite" else set()
    trouves, total, contexte = [], 0, {}
    connus = set()
    for operation, lignes in groupes.items():      # dans l'ordre du temps : qui existait déjà avant chaque enregistrement ?
        nes = {l.get("objet") for l in lignes if str(l.get("champ")).endswith(("création", "posé créé"))}
        annule = lignes[0].get("origine") in ("annulation", "rétablissement")
        contexte[operation] = dict(depart="suppression" if annule else "corbeille", revenus=nes & connus)
        connus |= nes
    for operation, lignes in reversed(groupes.items()):
        if auteur and lignes[0].get("auteur") != auteur:
            continue
        if objet:
            # L'histoire d'une boîte comprend celle des tubes qu'elle contient.
            lignes = [l for l in lignes if l.get("objet") in dans_boite or objet in (l.get("objet"), l.get("adresse"))]
            if not lignes:
                continue
        if cherche and not any(cherche in normaliser(" ".join(str(x or "") for x in (
                l.get("objet"), noms.get(l.get("objet")), l.get("adresse"), l.get("avant"), l.get("apres")))) for l in lignes):
            continue
        faits = None
        if voulus:
            faits = [f for f in resumer(lignes, noms, **contexte[operation]) if f["geste"] in voulus]
            if not faits:
                continue
        total += 1
        if total <= debut or len(trouves) >= limite:
            continue
        faits = faits if faits is not None else resumer(lignes, noms, **contexte[operation])
        trouves.append(dict(operation=operation, date=lignes[0].get("date") or "", auteur=lignes[0].get("auteur") or "",
                            origine=lignes[0].get("origine") or "", lignes=len(lignes), faits=faits))
    sauvegardes = _sauvegardes(dossier)
    for x in trouves:
        x["sauvegarde"] = sauvegardes.get(x["operation"], "")
    return dict(entrees=trouves, total=total, debut=debut, auteurs=auteurs, genres=list(FILTRES))
