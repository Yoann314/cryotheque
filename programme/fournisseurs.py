"""Lien vers le fournisseur d'un modèle (format de boîte, rack, tube, objet), d'un appareil ou de ce que contient
une boîte (contenu:BX12), pour le recommander.
Rangés à part des modèles : les formats fournis avec le logiciel ont aussi leur lien."""

import re
from urllib.parse import urlsplit

from .erreurs import Erreur

LONGUEUR = 500


def _existe(inv, genre, ident):
    from modeles.generateur import catalogue
    from . import objets_poses
    connus = dict(boite=inv.gabarits_boites, rack=inv.gabarits_racks, tube=[t[0] for t in catalogue.TYPES_TUBES],
                  objet=objets_poses.catalogue(inv), modele=[m["id"] for m in inv.modeles_tubes + inv.vues_colonnes_boites],
                  appareil=[a.id for a in inv.appareils], contenu=[b.id for b in inv.boites])
    return ident in connus.get(genre, ())


def adresse(texte):
    """Une adresse web complète, ou "" ; tout autre protocole est refusé."""
    lien = str(texte or "").strip()
    if not lien:
        return ""
    if not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", lien):
        lien = "https://" + lien
    try:
        url = urlsplit(lien)
        valable = url.scheme.lower() in ("http", "https") and "." in (url.hostname or "") and not url.username
    except ValueError:
        valable = False
    if not valable or len(lien) > LONGUEUR or re.search(r"[\s\x00-\x1f<>\"]", lien):
        raise Erreur("USAGE", "Le lien du fournisseur doit être une adresse de site web, par exemple https://www.exemple.com/article.")
    return lien


def modifier(inv, quoi, lien):
    """quoi = « genre:identifiant » ; un lien vide le retire."""
    genre, _, ident = str(quoi or "").partition(":")
    if not _existe(inv, genre, ident):
        raise Erreur("INTROUVABLE", f"Aucun modèle « {quoi} » pour ce lien.")
    lien = adresse(lien)
    if lien:
        inv.liens_fournisseurs[f"{genre}:{ident}"] = lien
    else:
        inv.liens_fournisseurs.pop(f"{genre}:{ident}", None)
    return lien


def oublier(inv, genre, ident):
    """Le modèle disparaît : son identifiant pourra resservir, pas son lien."""
    inv.liens_fournisseurs.pop(f"{genre}:{ident}", None)
