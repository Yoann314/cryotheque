"""Textes reçus : ce qu'un classeur Excel ne peut pas garder est écarté avant d'atteindre l'inventaire.

Deux pièges venus d'un simple copier-coller rendaient un inventaire illisible : un caractère invisible que le format
des classeurs interdit (certains PDF en contiennent), et un texte plus long qu'une case, une séquence par exemple.
"""
import json
import re

from modeles.generateur.modele import CHAMP_MICROTUBES

from .erreurs import Erreur

CASE_MAX = 32_767       # signes dans une case d'Excel, un emoji en compte deux
SAUTS = re.compile("[\x0b\x0c]")            # retours à la ligne de Word et de PowerPoint
INTERDITS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def propre(valeur):
    """La même valeur, textes nettoyés, à toute profondeur. Rend l'objet reçu quand il n'y a rien à changer."""
    if isinstance(valeur, str):
        if valeur.isprintable() or not INTERDITS.search(valeur):    # le premier test suffit presque toujours, et vite
            return valeur
        return INTERDITS.sub("", SAUTS.sub(" ", valeur))
    if isinstance(valeur, dict):
        neuf = {propre(k): propre(v) for k, v in valeur.items()}
        return valeur if all(a is b and v is w for (a, v), (b, w) in zip(valeur.items(), neuf.items())) else neuf
    if isinstance(valeur, list):
        neuf = [propre(v) for v in valeur]
        return valeur if all(a is b for a, b in zip(valeur, neuf)) else neuf
    return valeur


def longueur(texte):
    """Signes comptés comme le fait Excel."""
    return len(texte) if texte.isascii() else len(texte.encode("utf-16-le", "surrogatepass")) // 2


def _refuser(nom):
    raise Erreur("USAGE", f"« {nom[:60]} » : ce texte est trop long. Une case d'Excel garde 32 767 caractères au plus. "
                          "Rien n'a été enregistré : gardez-le dans un fichier et notez ici où il se trouve.")


def exiger_place(inv, effets):
    """Refuse, avant d'écrire, un texte qu'une case d'Excel couperait. effets : ce que cette action change."""
    for e in effets:
        if longueur(e["apres"]) > CASE_MAX:
            _refuser(str(e["adresse"] or e["objet"]))
    objets = {e["objet"] for e in effets}
    for liste in (inv.appareils, inv.boites, inv.tubes, inv.objets_poses):
        for o in liste:
            if o.id not in objets:
                continue
            nom = str(getattr(o, "contenu", "") or getattr(o, "nom", "") or o.id)
            champs = getattr(o, "champs", None) or {}
            textes = [", ".join(map(str, v)) if isinstance(v, list) else v for k, v in vars(o).items() if k != "photo"]
            textes = [v for v in (*textes, *champs.values()) if isinstance(v, str)]
            if sum(map(len, textes)) < CASE_MAX // 8:       # presque toujours : rien à mesurer de plus près
                continue
            if any(longueur(v) > CASE_MAX for v in textes):
                _refuser(nom)
            # Toutes les variables d'un tube ou d'un objet tiennent aussi ensemble dans une case, que le logiciel relit.
            ensemble = {"nom": nom, "tags": ", ".join(o.tags), **{f"champ:{k}": str(v) for k, v in champs.items() if k != CHAMP_MICROTUBES}}
            if hasattr(o, "champs") and longueur(json.dumps(ensemble, ensure_ascii=False)) > CASE_MAX:
                _refuser(nom)
