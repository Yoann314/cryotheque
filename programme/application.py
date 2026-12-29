"""Déroulé commun à toutes les écritures : lire, rapprocher, simuler, enregistrer."""

import hashlib
import json
import math
import uuid
from copy import deepcopy
from datetime import date, datetime
from dataclasses import asdict, replace
from functools import cached_property

from modeles.generateur import schema

from . import accueil_differe, attente, avancement, excel, fichiers, fournisseurs, metier, pdf, saisie, stockage, structure
from .copie import copier
from .erreurs import Erreur
from .horloge import aujourdhui
from .lecture import _valider_contenants, entier, jour, lire_parametres_configuration, normaliser, retenir_disposition, texte
from .lecture_rapide import lire_lot as lire, lire_rapproche
from .rapprochement import Rapprochement, rapprocher


def _type_corbeille(ligne):
    type_objet = texte(ligne.get("type_objet")).casefold()
    return "boite" if type_objet in ("boîte", "boite", "box") else type_objet


def _ids_corbeille(ligne):
    """IDs retenus par un objet de la corbeille et les enfants de sa structure."""
    ids = {texte(ligne.get("objet"))} - {""}
    try:
        donnees = json.loads(texte(ligne.get("donnees")) or "{}")
    except (json.JSONDecodeError, TypeError):
        return ids
    if not isinstance(donnees, dict):
        return ids
    type_objet = _type_corbeille(ligne)
    cles = {"appareil": ("appareil", "etages", "racks", "tiroirs", "contenants"),
            "etage": ("etage", "racks", "tiroirs"),
            "rack": ("rack", "tiroirs"),
            "tiroir": ("tiroir",),
            "boite": ("boite",)}.get(type_objet, ())
    for cle in cles:
        objets = donnees.get(cle, [])
        if isinstance(objets, dict):
            objets = [objets]
        if isinstance(objets, list):
            ids.update(texte(o.get("id")) for o in objets
                       if isinstance(o, dict) and texte(o.get("id")))
    return ids


def _normaliser_tags(inv, objets):
    for objet in objets:
        tags = getattr(objet, "tags", [])
        if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
            raise Erreur("FICHIERS_INVALIDES", "Les tags de l'objet à restaurer sont illisibles.")
        objet.tags, _ = metier.resoudre_tags(inv, tags)


def consulter(dossier, resolutions=None):
    """Lecture seule : état courant, saisies Excel comprises. Ne modifie rien."""
    if not attente.de(dossier):
        stockage.exiger_aucune_transaction(dossier)
    return _lire_et_rapprocher(dossier, resolutions)


def _lire_et_rapprocher(dossier, resolutions):
    if not resolutions:
        return lire_rapproche(dossier)
    lot = lire(dossier)
    return lot, rapprocher(lot, resolutions)


class Contexte:
    """Ce qu'une opération peut modifier."""

    def __init__(self, lot, rapprochement, auteur):
        self.lot, self.inv, self.auteur = lot, rapprochement.apres, auteur
        self.retraits = list(rapprochement.retraits)  # [(boîte, données)]
        self.ajouts_corbeille = []  # contenants de configuration retirés et restaurables
        self.retires_config = set()
        self.restauration = None
        self.restaures = set()
        self.supprimer_tubes = set()
        self.suppressions_definitives = set()
        self.mouvements = {}  # {n° de ligne de l'onglet Mouvements: (état, motif)}
        self.ajouts_mouvements = []  # nouvelles demandes persistantes de la salle d'attente
        self.ajouts_a_verifier = []
        self.remplacer_corbeille = None  # instantané complet, réservé à annuler/rétablir
        self.remplacer_mouvements = None
        self.remplacer_a_verifier = None
        self.remplacer_parametres = None
        self.remplacer_tubes = False
        self.source_lot = None
        self.etat_remis = False     # l'inventaire entier vient d'un état gardé (annuler, rétablir)
        self.signature_details = []

    def ids_pris(self):
        ids = [texte(l.get("objet")) for l in self.lot.corbeille]
        return ids + list((self.lot.reference or {}).get("boites", {}))

    def retirer(self, ref):
        self.retraits.append(metier.retirer(self.inv, ref))
        return self.retraits[-1][0]

    def restaurer(self, ident, vers=None, type_objet=None):
        type_objet = _type_corbeille({"type_objet": type_objet}) if type_objet else ""
        ligne = next((l for l in reversed(self.lot.corbeille)
                      if texte(l.get("objet")).casefold() == ident.casefold() and l.get("donnees")
                      and (not type_objet or _type_corbeille(l) == type_objet)), None)
        if not ligne:
            raise Erreur("INTROUVABLE", f"Pas d'objet « {ident} » restaurable dans la corbeille.")
        type_ligne = _type_corbeille(ligne)
        if type_ligne == "objet_pose":
            from . import objets_poses
            objet = objets_poses.restaurer(self.inv, ident, ligne.get("donnees"))
            self.remplacer_corbeille = [l for l in self.lot.corbeille if l is not ligne]
            return objet
        if type_ligne in ("appareil", "etage", "rack", "tiroir"):
            try:
                donnees = json.loads(texte(ligne.get("donnees")) or "{}")
            except json.JSONDecodeError as e:
                raise Erreur("FICHIERS_INVALIDES", f"Les données de « {ident} » dans la corbeille sont illisibles.") from e
            if not isinstance(donnees, dict):
                raise Erreur("FICHIERS_INVALIDES", f"Les données de « {ident} » dans la corbeille sont illisibles.")
            if type_ligne == "appareil":
                try:
                    brut_appareil = dict(donnees["appareil"])
                    for cle in ("date_achat", "dernier_degivrage", "prochaine_maintenance"):
                        valeur = jour(brut_appareil.get(cle))
                        if valeur and not isinstance(valeur, date):
                            raise ValueError(f"date invalide : {cle}")
                        brut_appareil[cle] = valeur
                    dimensions = brut_appareil.get("dimensions") or (None, None, None)
                    if not isinstance(dimensions, (list, tuple)) or len(dimensions) != 3:
                        raise ValueError("dimensions invalides")
                    dimensions = tuple(None if v in (None, "") else float(v) for v in dimensions)
                    if any(v is not None and (not math.isfinite(v) or v <= 0) for v in dimensions):
                        raise ValueError("dimensions invalides")
                    brut_appareil["dimensions"] = dimensions
                    libelles = brut_appareil.get("libelles_niveaux") or ()
                    if not isinstance(libelles, (list, tuple)) or any(not isinstance(x, str) for x in libelles):
                        raise ValueError("libellés invalides")
                    brut_appareil["libelles_niveaux"] = tuple(libelles)
                    appareil = structure.Appareil(**brut_appareil)
                    appareil.photo = self.lot.photos_appareils.get(appareil.id, "")
                    empreinte_photo = metier.empreinte_photo(appareil.photo)
                    if appareil.photo_sha256 and empreinte_photo != appareil.photo_sha256:
                        raise Erreur("FICHIERS_INVALIDES", f"La photo de l'appareil « {ident} » manque ou ne correspond plus.")
                    appareil.photo_sha256 = empreinte_photo
                    etages = [structure.Etage(**e) for e in donnees.get("etages", [])]
                    racks = [structure.Rack(**r) for r in donnees.get("racks", [])]
                    tiroirs = [structure.Tiroir(**t) for t in donnees.get("tiroirs", [])]
                    contenants = [structure.Contenant(**c) for c in donnees.get("contenants", [])]
                    self.inv.g_boite(appareil.gabarit_boite)
                    [self.inv.g_rack(r.gabarit) for r in racks]
                    if appareil.type != "tiroirs" and not appareil.hierarchie_libre:
                        self.inv.g_rack(appareil.gabarit_rack)
                except (KeyError, TypeError, ValueError, Erreur) as e:
                    raise Erreur("FICHIERS_INVALIDES", f"L'appareil « {ident} » ne peut pas être restauré avec les données de la corbeille.") from e
                if (appareil.id != texte(ligne.get("objet")) or appareil.id in {a.id for a in self.inv.appareils}
                        or any(metier.normaliser(a.nom) == metier.normaliser(appareil.nom) for a in self.inv.appareils)
                        or not isinstance(appareil.nom, str) or not appareil.nom.strip()
                        or appareil.type not in structure.TYPES
                        or not isinstance(appareil.hierarchie_libre, bool)
                        or (appareil.hierarchie_libre and appareil.type != "personnalise")
                        or (appareil.type == "personnalise" and appareil.hierarchie_libre and
                            (not 1 <= len(appareil.libelles_niveaux) <= 32 or
                             any(not x or len(x) > 40 or "›" in x for x in appareil.libelles_niveaux)))
                        or (appareil.type == "personnalise" and not appareil.hierarchie_libre and
                            (len(appareil.libelles_niveaux) != 4 or
                             any(not x or len(x) > 40 or "›" in x for x in appareil.libelles_niveaux)))
                        or (appareil.type != "personnalise" and appareil.libelles_niveaux)
                        or (appareil.type == "tiroirs" and (etages or racks or contenants))
                        or (appareil.hierarchie_libre and (etages or racks or tiroirs))
                        or (not appareil.hierarchie_libre and appareil.type != "tiroirs" and not etages)
                        or (appareil.type == "tiroirs" and not tiroirs)
                        or (contenants and not appareil.hierarchie_libre)
                        or any(e.appareil != appareil.id for e in etages)
                        or any(r.appareil != appareil.id for r in racks)
                        or any(t.appareil != appareil.id for t in tiroirs)
                        or any(c.appareil != appareil.id for c in contenants)):
                    raise Erreur("USAGE", "L'appareil existe déjà ou sa configuration a changé ; renommez l'appareil en conflit avant de le restaurer.")
                ids = [appareil.id] + [e.id for e in etages] + [r.id for r in racks] + \
                      [t.id for t in tiroirs] + [c.id for c in contenants]
                ids_actifs = ({a.id for a in self.inv.appareils} | set(self.inv.archives) | {e.id for e in self.inv.etages}
                              | {r.id for r in self.inv.racks} | {t.id for t in self.inv.tiroirs}
                              | {c.id for c in self.inv.contenants})
                ids_actifs.discard(appareil.id)
                ids_corbeille = set().union(*(_ids_corbeille(l) for l in self.lot.corbeille if l is not ligne))
                if (any(not isinstance(i, str) or not i.strip() for i in ids)
                        or len(ids) != len(set(ids)) or set(ids) & ids_actifs
                        or set(ids) & ids_corbeille):
                    raise Erreur("FICHIERS_INVALIDES", f"La structure de l'appareil « {ident} » a des IDs déjà utilisés.")
                numeros_etages = set()
                for etage in etages:
                    if (not isinstance(etage.numero, int) or isinstance(etage.numero, bool)
                            or not 1 <= etage.numero <= 40 or etage.numero in numeros_etages
                            or etage.disposition not in structure.DISPOSITIONS
                            or not isinstance(etage.capacite, int) or isinstance(etage.capacite, bool)
                            # Une étagère ouverte compte ses cases (colonnes × rangées), comme à la création.
                            or not 0 <= etage.capacite <= structure.LIMITE * (
                                structure.LIMITE if etage.disposition == "ouverte" else 1)
                            or (etage.disposition == "racks" and etage.capacite < 1)
                            or (etage.disposition == "ouverte" and etage.capacite < 1)
                            or (etage.disposition == "vide" and etage.capacite != 0)
                            or (appareil.type == "paillasse" and etage.disposition == "racks")
                            or (appareil.type == "azote" and etage.disposition != "racks")):
                        raise Erreur("FICHIERS_INVALIDES", f"Les étages de « {ident} » sont incohérents.")
                    numeros_etages.add(etage.numero)
                if len(etages) > 40 or (etages and numeros_etages != set(range(1, max(numeros_etages) + 1))):
                    raise Erreur("FICHIERS_INVALIDES", f"Les étages de « {ident} » ne forment pas une suite valide.")
                if len(racks) > 1600 or len(tiroirs) > 10000 or len(contenants) > 10000:
                    raise Erreur("FICHIERS_INVALIDES", f"La structure de l'appareil « {ident} » dépasse les limites autorisées.")
                positions = set()
                for rack in racks:
                    etage = next((e for e in etages if e.numero == rack.etage), None)
                    cle = (rack.etage, rack.position)
                    if (not etage or etage.disposition != "racks"
                            or not isinstance(rack.position, int) or isinstance(rack.position, bool)
                            or not 1 <= rack.position <= 40 or rack.position > etage.capacite
                            or cle in positions):
                        raise Erreur("FICHIERS_INVALIDES", f"Les racks de « {ident} » sont incohérents.")
                    positions.add(cle)
                    if appareil.type == "paillasse":
                        raise Erreur("FICHIERS_INVALIDES", f"Les racks de « {ident} » sont incompatibles avec une paillasse.")
                racks_ids = {r.id for r in racks}
                numeros_tiroirs = set()
                for tiroir in tiroirs:
                    parent_valide = (isinstance(tiroir.parent, str) and
                                     (tiroir.parent in racks_ids or
                                      (tiroir.parent == appareil.id and appareil.type == "tiroirs")))
                    cle = (tiroir.parent, tiroir.numero)
                    if (not parent_valide or not isinstance(tiroir.numero, int) or isinstance(tiroir.numero, bool)
                            or not 1 <= tiroir.numero <= 40 or not isinstance(tiroir.places, int)
                            or isinstance(tiroir.places, bool) or not 1 <= tiroir.places <= structure.LIMITE ** 2
                            or cle in numeros_tiroirs):
                        raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs de « {ident} » sont incohérents.")
                    numeros_tiroirs.add(cle)
                parents_tiroirs = {t.parent for t in tiroirs}
                for parent in parents_tiroirs:
                    numeros = sorted(t.numero for t in tiroirs if t.parent == parent)
                    if numeros != list(range(1, len(numeros) + 1)):
                        raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs de « {ident} » ne forment pas une suite valide.")
                for rack in racks:
                    self.inv.g_rack(rack.gabarit)
                _normaliser_tags(self.inv, [appareil, *etages, *racks, *tiroirs, *contenants])
                contenants_ids = {c.id for c in contenants}
                for contenant in contenants:
                    if (not appareil.hierarchie_libre or
                            (contenant.parent != appareil.id and contenant.parent not in contenants_ids)):
                        raise Erreur("FICHIERS_INVALIDES", f"Les contenants de « {ident} » sont incohérents.")
                self.inv.archives[:] = [i for i in self.inv.archives if i != appareil.id]
                # Il reprend sa place, qui est restée la sienne dans le classeur.
                suivants = [i for i, a in enumerate(self.inv.appareils) if _rang_appareil(a) > _rang_appareil(appareil)]
                self.inv.appareils.insert(suivants[0] if suivants else len(self.inv.appareils), appareil)
                self.inv.etages.extend(etages)
                self.inv.racks.extend(racks)
                self.inv.tiroirs.extend(tiroirs)
                self.inv.contenants.extend(contenants)
                _valider_contenants(self.inv)
                self.restaures.add(texte(ligne.get("objet")))
                self._restaurer_contenu(ligne, donnees.get("contenu"))
                return appareil
            if type_ligne == "etage":
                try:
                    etage = structure.Etage(**donnees["etage"])
                    racks = [structure.Rack(**r) for r in donnees.get("racks", [])]
                    tiroirs = [structure.Tiroir(**t) for t in donnees.get("tiroirs", [])]
                    appareil = next(a for a in self.inv.appareils if a.id == etage.appareil)
                    [self.inv.g_rack(r.gabarit) for r in racks]
                except (KeyError, StopIteration, TypeError, ValueError) as e:
                    raise Erreur("FICHIERS_INVALIDES", f"L'étage « {ident} » ne peut pas être restauré avec la configuration actuelle.") from e
                etages_appareil = [e.numero for e in self.inv.etages if e.appareil == appareil.id]
                if (etage.id != texte(ligne.get("objet")) or etage.id in {e.id for e in self.inv.etages}
                        or appareil.type == "tiroirs" or appareil.hierarchie_libre):
                    raise Erreur("USAGE", "L'appareil de cet étage a changé ; restaurez-le avant cet étage.")
                numero_origine = etage.numero
                etage.numero = max(etages_appareil, default=0) + 1
                for rack in racks:
                    rack.etage = etage.numero
                ids_racks = {r.id for r in self.inv.racks}
                ids_racks_payload = {r.id for r in racks}
                if len(ids_racks_payload) != len(racks):
                    raise Erreur("FICHIERS_INVALIDES", f"Les racks enregistrés avec l'étage « {ident} » ont des IDs répétés.")
                positions = set()
                for rack in racks:
                    cle = (rack.etage, rack.position)
                    if (rack.id in ids_racks or rack.appareil != appareil.id or rack.etage != etage.numero
                            or cle in positions or any(r.appareil == appareil.id and
                                                       (r.etage, r.position) == cle for r in self.inv.racks)):
                        raise Erreur("FICHIERS_INVALIDES", f"Les racks enregistrés avec l'étage « {ident} » sont incohérents.")
                    positions.add(cle)
                ids_tiroirs = {t.id for t in self.inv.tiroirs}
                ids_tiroirs_payload = {t.id for t in tiroirs}
                if len(ids_tiroirs_payload) != len(tiroirs):
                    raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs enregistrés avec l'étage « {ident} » ont des IDs répétés.")
                numeros_tiroirs = set()
                for tiroir in tiroirs:
                    cle = (tiroir.parent, tiroir.numero)
                    if (tiroir.id in ids_tiroirs or tiroir.appareil != appareil.id
                            or tiroir.parent not in ids_racks_payload or cle in numeros_tiroirs):
                        raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs enregistrés avec l'étage « {ident} » sont incohérents.")
                    numeros_tiroirs.add(cle)
                for rack_id in ids_racks_payload:
                    numeros = sorted(t.numero for t in tiroirs if t.parent == rack_id)
                    if numeros and numeros != list(range(1, len(numeros) + 1)):
                        raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs du rack « {rack_id} » ne forment pas une suite valide.")
                if etage.disposition != "racks" and (racks or tiroirs):
                    raise Erreur("FICHIERS_INVALIDES", f"L'étage « {ident} » contient des racks incompatibles avec son type.")
                _normaliser_tags(self.inv, [etage, *racks, *tiroirs])
                self.inv.etages.append(etage)
                self.inv.racks.extend(racks)
                self.inv.tiroirs.extend(tiroirs)
                self.restaures.add(texte(ligne.get("objet")))
                if etage.numero != numero_origine:
                    self.restauration = {"adresse": f"{appareil.nom} — étage {etage.numero}"}
                return etage
            if type_ligne == "rack":
                try:
                    rack = structure.Rack(**donnees["rack"])
                    tiroirs = [structure.Tiroir(**t) for t in donnees.get("tiroirs", [])]
                    appareil = next(a for a in self.inv.appareils if a.id == rack.appareil)
                    etage = self.inv.etage(rack.appareil, rack.etage)
                    self.inv.g_rack(rack.gabarit)
                except (KeyError, StopIteration, TypeError, ValueError) as e:
                    raise Erreur("FICHIERS_INVALIDES", f"Le rack « {ident} » ne peut pas être restauré avec la configuration actuelle.") from e
                if (rack.id != texte(ligne.get("objet")) or rack.id in {r.id for r in self.inv.racks}
                        or not etage or etage.disposition != "racks"
                        or appareil.type == "tiroirs" or appareil.hierarchie_libre):
                    raise Erreur("USAGE", "L'étage de ce rack a changé ; restaurez la structure d'origine avant de continuer.")
                position_origine = rack.position
                if any(r.appareil == rack.appareil and (r.etage, r.position) == (rack.etage, rack.position)
                       for r in self.inv.racks):
                    prises = {r.position for r in self.inv.racks
                              if r.appareil == rack.appareil and r.etage == rack.etage}
                    limite = max([etage.capacite, *prises], default=0) + 1
                    rack.position = next(p for p in range(1, limite + 1) if p not in prises)
                    etage.capacite = max(etage.capacite, rack.position)
                ids_tiroirs = {t.id for t in self.inv.tiroirs}
                numeros = set()
                ids_tiroirs_payload = {t.id for t in tiroirs}
                if len(ids_tiroirs_payload) != len(tiroirs):
                    raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs enregistrés avec le rack « {ident} » ont des IDs répétés.")
                for tiroir in tiroirs:
                    if (tiroir.id in ids_tiroirs or tiroir.parent != rack.id or tiroir.appareil != rack.appareil
                            or tiroir.numero in numeros):
                        raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs enregistrés avec le rack « {ident} » sont incohérents.")
                    numeros.add(tiroir.numero)
                if numeros and sorted(numeros) != list(range(1, len(numeros) + 1)):
                    raise Erreur("FICHIERS_INVALIDES", f"Les tiroirs du rack « {ident} » ne forment pas une suite valide.")
                _normaliser_tags(self.inv, [rack, *tiroirs])
                self.inv.racks.append(rack)
                self.inv.tiroirs.extend(tiroirs)
                self.restaures.add(texte(ligne.get("objet")))
                if rack.position != position_origine:
                    self.restauration = {"adresse": self.inv.adresse_rack(rack)}
                return rack
            try:
                tiroir = structure.Tiroir(**donnees["tiroir"])
                appareil = next(a for a in self.inv.appareils if a.id == tiroir.appareil)
            except (KeyError, StopIteration, TypeError, ValueError) as e:
                raise Erreur("FICHIERS_INVALIDES", f"Le tiroir « {ident} » ne peut pas être restauré avec la configuration actuelle.") from e
            rack_parent = next((r for r in self.inv.racks if r.id == tiroir.parent), None)
            parent_appareil = next((a for a in self.inv.appareils if a.id == tiroir.parent), None)
            if (tiroir.id != texte(ligne.get("objet")) or tiroir.id in {t.id for t in self.inv.tiroirs}
                    or tiroir.appareil != appareil.id
                    or (rack_parent and rack_parent.appareil != appareil.id)
                    or (parent_appareil and (parent_appareil.id != appareil.id or parent_appareil.type != "tiroirs"))
                    or not (rack_parent or parent_appareil)):
                raise Erreur("USAGE", "Le parent de ce tiroir a changé ; il doit exister avant la restauration.")
            tiroirs_parent = self.inv.tiroirs_de(tiroir.parent)
            _normaliser_tags(self.inv, [tiroir])
            numero_origine = tiroir.numero
            tiroir.numero = max((t.numero for t in tiroirs_parent), default=0) + 1
            self.inv.tiroirs.append(tiroir)
            self.restaures.add(texte(ligne.get("objet")))
            if tiroir.numero != numero_origine:
                origine = self.inv.adresse_rack(rack_parent) if rack_parent else appareil.nom
                self.restauration = {"adresse": f"{origine} — tiroir {tiroir.numero}"}
            return tiroir
        try:
            donnees = json.loads(ligne["donnees"])
        except (json.JSONDecodeError, TypeError) as e:
            raise Erreur("FICHIERS_INVALIDES", f"Les données de la boîte « {ident} » dans la corbeille sont illisibles.") from e
        if not isinstance(donnees, dict) or not isinstance(donnees.get("boite"), dict):
            raise Erreur("FICHIERS_INVALIDES", f"Les données de la boîte « {ident} » dans la corbeille sont illisibles.")
        b = metier.restaurer(self.inv, donnees, vers)
        b.photo = self.lot.photos_boites.get(b.id, "")
        empreinte_photo = metier.empreinte_photo(b.photo)
        if b.photo_sha256 and empreinte_photo != b.photo_sha256:
            raise Erreur("FICHIERS_INVALIDES", f"La photo de la boîte « {ident} » manque ou ne correspond plus.")
        b.photo_sha256 = empreinte_photo
        _normaliser_tags(self.inv, [b])
        self.restaures.add(texte(ligne.get("objet")))
        adresse = metier.adresse(self.inv, b)
        if adresse != texte(donnees.get("origine")):
            self.restauration = {"adresse": adresse}
        return b

    def _restaurer_contenu(self, ligne_appareil, contenu):
        """Ce qui était parti à la corbeille avec l'appareil revient avec lui, s'il y est encore."""
        rendues = [ligne_appareil]
        for type_objet, ident in contenu or []:
            ligne = next((l for l in reversed(self.lot.corbeille) if texte(l.get("objet")) == ident
                          and l.get("donnees") and _type_corbeille(l) == type_objet), None)
            if not ligne:
                continue   # déjà restauré ailleurs, ou supprimé définitivement
            try:
                self.restaurer(ident, type_objet=type_objet)
            except Erreur:
                continue   # il reste dans la corbeille, d'où l'on peut le restaurer seul
            rendues.append(ligne)
        if len(rendues) > 1:
            self.restauration = None
            self.remplacer_corbeille = [l for l in self.lot.corbeille if not any(l is r for r in rendues)]

    def retirer_rack(self, ident, avec_contenu=False):
        """Met le rack à la corbeille. Plein, il est refusé, sauf si l'on demande d'y mettre aussi ses
        boîtes : chacune garde alors sa propre ligne de corbeille et se restaure séparément."""
        rack = structure.trouver_rack(self.inv, ident)
        if avec_contenu is True:
            for boite in [b for b in self.inv.boites
                          if (b.appareil, b.etage, b.rack) == (rack.appareil, rack.etage, rack.position)]:
                self.retirer(boite.id)
        donnees = dict(rack=asdict(rack), tiroirs=[asdict(t) for t in self.inv.tiroirs_de(rack.id)])
        structure.retirer_rack(self.inv, rack.id)
        self.ajouts_corbeille.append(dict(objet=rack.id, type_objet="rack", nom=rack.nom,
                                          origine=self.inv.adresse_rack(rack), donnees=donnees))
        return rack.id

    def archiver_appareil(self, ident, avec_contenu=False):
        """Met l'appareil à la corbeille. Plein, il est refusé, sauf si l'on demande d'y mettre aussi ce qu'il
        contient : chaque boîte et chaque objet garde sa ligne, et revient avec l'appareil restauré."""
        appareil = structure.trouver_appareil(self.inv, ident)
        boites = [b.id for b in self.inv.boites if b.appareil == appareil.id]
        objets = [o.id for o in self.inv.objets_poses if o.appareil == appareil.id]
        if avec_contenu is True:
            for boite in boites:
                self.retirer(boite)
            for objet in objets:
                # Un objet empilé a pu partir avec celui qui le portait.
                if any(o.id == objet for o in self.inv.objets_poses):
                    self.retirer_objet_pose(objet)
        elif objets:
            raise Erreur("NON_VIDE", f"{appareil.nom} porte encore {len(objets)} objet(s) posé(s). "
                         "Déplacez-les d'abord, puis recommencez.")
        appareil_sans_photo = asdict(appareil)
        appareil_sans_photo.pop("photo", None)
        donnees = dict(appareil=appareil_sans_photo,
                       etages=[asdict(e) for e in self.inv.etages if e.appareil == appareil.id],
                       racks=[asdict(r) for r in self.inv.racks if r.appareil == appareil.id],
                       tiroirs=[asdict(t) for t in self.inv.tiroirs if t.appareil == appareil.id],
                       contenants=[asdict(c) for c in self.inv.contenants if c.appareil == appareil.id])
        if avec_contenu is True:
            donnees["contenu"] = [["boite", b] for b in boites] + [["objet_pose", o] for o in objets]
        structure.archiver_appareil(self.inv, appareil.id)
        self.inv.etages[:] = [e for e in self.inv.etages if e.appareil != appareil.id]
        self.inv.racks[:] = [r for r in self.inv.racks if r.appareil != appareil.id]
        self.inv.tiroirs[:] = [t for t in self.inv.tiroirs if t.appareil != appareil.id]
        self.inv.contenants[:] = [c for c in self.inv.contenants if c.appareil != appareil.id]
        self.ajouts_corbeille.append(dict(objet=appareil.id, type_objet="appareil", nom=appareil.nom,
                                          origine=appareil.nom, donnees=donnees))
        return appareil.id

    def retirer_etage(self, ident, numero=None):
        appareil = structure.trouver_appareil(self.inv, ident)
        etages = sorted((e for e in self.inv.etages if e.appareil == appareil.id), key=lambda e: e.numero)
        etage = (etages[-1] if etages else None) if numero in (None, "") else \
            next((e for e in etages if e.numero == int(numero)), None)
        if not etage:
            return structure.retirer_etage(self.inv, ident, numero).id
        racks = [r for r in self.inv.racks if r.appareil == appareil.id and r.etage == etage.numero]
        tiroirs = [t for t in self.inv.tiroirs if t.parent in {r.id for r in racks}]
        donnees = dict(etage=asdict(etage), racks=[asdict(r) for r in racks],
                       tiroirs=[asdict(t) for t in tiroirs])
        structure.retirer_etage(self.inv, ident, numero)
        self.ajouts_corbeille.append(dict(objet=etage.id, type_objet="etage",
                                          nom=str(etage.numero), origine=appareil.nom, donnees=donnees))
        return etage.id

    def retirer_objet_pose(self, ident, avec_dessus=True):
        """Met un objet posé à la corbeille, avec ce qui repose dessus ou non : chacun s'y restaure."""
        from . import objets_poses
        pile = objets_poses.retirer(self.inv, texte(ident), avec_dessus)
        for objet in pile:
            self.ajouts_corbeille.append(dict(
                objet=objet.id, type_objet="objet_pose", nom=objet.nom,
                origine=f"{self.inv.appareil(objet.appareil).nom} · P{objet.plateau}",
                # Un type créé par l'équipe voyage avec l'objet : supprimé entre-temps, il revient avec lui.
                donnees={"objet_pose": asdict(objet),
                         **({"type": self.inv.catalogue_objets[objet.type]}
                            if objet.type in self.inv.catalogue_objets else {})}))
        return pile[0].id

    def supprimer_type_objet(self, ident, avec_objets=False):
        """Retire un type d'objet créé par l'équipe ; ses objets encore posés vont à la corbeille."""
        if ident not in self.inv.catalogue_objets:
            raise Erreur("USAGE", "Seuls les types d'objets que vous avez créés peuvent être supprimés.")
        poses = [o.id for o in self.inv.objets_poses if o.type == ident]
        if poses and not avec_objets:
            raise Erreur("USAGE", f"Ce type sert encore à {len(poses)} objet(s) posé(s).")
        for objet in poses:
            # Un objet empilé a pu partir avec celui qui le portait.
            if any(o.id == objet for o in self.inv.objets_poses):
                self.retirer_objet_pose(objet)
        del self.inv.catalogue_objets[ident]
        fournisseurs.oublier(self.inv, "objet", ident)
        return ident

    def retirer_tiroir(self, ident, numero=None):
        tiroir = structure.retirer_tiroir(self.inv, ident, numero)
        rack = next((r for r in self.inv.racks if r.id == tiroir.parent), None)
        origine = self.inv.adresse_rack(rack) if rack else self.inv.appareil(tiroir.appareil).nom
        self.ajouts_corbeille.append(dict(objet=tiroir.id, type_objet="tiroir",
                                          nom=str(tiroir.numero), origine=origine,
                                          donnees={"tiroir": asdict(tiroir)}))
        return tiroir.id

    def supprimer_definitivement(self, type_objet, ident):
        ident = texte(ident)
        if type_objet == "boite":
            ligne = next((l for l in reversed(self.lot.corbeille)
                          if texte(l.get("objet")).casefold() == ident.casefold()), None)
            if not ligne:
                raise Erreur("INTROUVABLE", f"Pas de boîte « {ident} » dans la corbeille.")
            try:
                donnees = json.loads(texte(ligne.get("donnees")) or "{}")
            except json.JSONDecodeError as e:
                raise Erreur("FICHIERS_INVALIDES", f"Les données de la boîte « {ident} » dans la corbeille sont illisibles.") from e
            if not isinstance(donnees, dict):
                raise Erreur("FICHIERS_INVALIDES", f"Les données de la boîte « {ident} » dans la corbeille sont illisibles.")
            boite_data = donnees.get("boite")
            if not isinstance(boite_data, dict):
                raise Erreur("FICHIERS_INVALIDES", f"Les données de la boîte « {ident} » dans la corbeille sont illisibles.")
            boite = texte(boite_data.get("id")) or ident
            tubes = [t for t in self.inv.tubes if t.boite == boite and t.statut == "corbeille"]
            if any(metier.emprunt_actif(self.inv, t.id) for t in tubes):
                raise Erreur("USAGE", "Un tube de cette boîte a un emprunt en cours. Enregistrez son retour avant la suppression.")
            ids = {t.id for t in tubes}
            self.inv.tubes[:] = [t for t in self.inv.tubes if t.id not in ids]
            self.supprimer_tubes.update(ids)
            self.remplacer_corbeille = [l for l in self.lot.corbeille
                                        if texte(l.get("objet")).casefold() != ident.casefold()]
            self.suppressions_definitives.add(texte(ligne.get("objet")) or ident)
            self.suppressions_definitives.update(ids)
            return ident
        if type_objet == "tube":
            tube = next((t for t in self.inv.tubes if t.id.casefold() == ident.casefold()), None)
            if not tube or tube.statut != "corbeille":
                raise Erreur("INTROUVABLE", f"Pas de tube « {ident} » dans la corbeille.")
            for ligne in self.lot.corbeille:
                try:
                    donnees = json.loads(texte(ligne.get("donnees")) or "{}")
                except json.JSONDecodeError:
                    continue
                if not isinstance(donnees, dict):
                    continue
                boite_data = donnees.get("boite")
                if isinstance(boite_data, dict) and texte(boite_data.get("id")) == tube.boite:
                    raise Erreur("USAGE", "Ce tube appartient à une boîte retirée. Supprimez la boîte de la corbeille pour retirer aussi son contenu.")
            if metier.emprunt_actif(self.inv, tube.id):
                raise Erreur("USAGE", "Ce tube a un emprunt en cours. Enregistrez son retour avant la suppression.")
            self.inv.tubes.remove(tube)
            self.supprimer_tubes.add(tube.id)
            self.suppressions_definitives.add(tube.id)
            return tube.id
        if type_objet in ("rack", "tiroir", "etage", "objet_pose"):
            ligne = next((l for l in reversed(self.lot.corbeille)
                          if texte(l.get("objet")).casefold() == ident.casefold()
                          and _type_corbeille(l) == type_objet), None)
            if not ligne:
                raise Erreur("INTROUVABLE", f"Pas de {type_objet.replace('_', ' ')} « {ident} » dans la corbeille.")
            self.remplacer_corbeille = [l for l in self.lot.corbeille if l is not ligne]
            self.suppressions_definitives.add(texte(ligne.get("objet")) or ident)
            return ident
        if type_objet == "appareil":
            ligne = next((l for l in reversed(self.lot.corbeille)
                          if texte(l.get("objet")).casefold() == ident.casefold()
                          and _type_corbeille(l) == "appareil"), None)
            if not ligne:
                raise Erreur("INTROUVABLE", f"Pas d'appareil « {ident} » dans la corbeille.")
            self.inv.archives[:] = [i for i in self.inv.archives if i != texte(ligne.get("objet"))]
            self.retires_config.add(texte(ligne.get("objet")))
            self.remplacer_corbeille = [l for l in self.lot.corbeille if l is not ligne]
            self.suppressions_definitives.add(texte(ligne.get("objet")) or ident)
            return ident
        raise Erreur("USAGE", "Choisissez une boîte, un tube, un appareil, un étage, un rack, un tiroir ou un objet de la corbeille.")

    def vider_corbeille(self):
        objets = {texte(l.get("objet")) for l in self.lot.corbeille if texte(l.get("objet"))}
        tubes = [t for t in self.inv.tubes if t.statut == "corbeille"]
        if not objets and not tubes:
            raise Erreur("USAGE", "La corbeille est déjà vide.")
        if any(metier.emprunt_actif(self.inv, t.id) for t in tubes):
            raise Erreur("USAGE", "Un tube de la corbeille a un emprunt en cours. Enregistrez son retour avant de la vider.")
        self.inv.tubes[:] = [t for t in self.inv.tubes if t.statut != "corbeille"]
        self.supprimer_tubes.update(t.id for t in tubes)
        self.suppressions_definitives.update(objets)
        self.suppressions_definitives.update(t.id for t in tubes)
        for ligne in self.lot.corbeille:
            if _type_corbeille(ligne) == "appareil":
                ident = texte(ligne.get("objet"))
                self.inv.archives[:] = [i for i in self.inv.archives if i != ident]
                self.retires_config.add(ident)
        self.remplacer_corbeille = []
        return len(objets) + len(tubes)


def executer(dossier, operation=None, *, appliquer=False, auteur="inconnu", resolutions=None,
             apercu=None, reprendre_verrou=False, origine="commande", operation_id=None, pdf_en_arriere=False,
             photographier=None, effets_seuls=False):
    """Simule (par défaut) ou applique une opération.

    Renvoie un dict : applique, effets, avertissements, apercu, operation, resultat.
    photographier(lot, rapprochement) : à la simulation, décrit l'inventaire tel qu'il sera après l'écriture ;
    l'interface le montre aussitôt au lieu d'attendre les classeurs.
    effets_seuls : l'aperçu ne répond que des effets annoncés ; il vaut encore si les fichiers ont été réécrits entre-temps.
    """
    if appliquer:
        attente.vider(dossier)      # les gestes déjà notés passent avant
    if not attente.de(dossier):
        stockage.exiger_aucune_transaction(dossier)
    if not appliquer:
        return _derouler(dossier, operation, None, auteur, resolutions, apercu, origine, operation_id, pdf_en_arriere,
                         photographier, effets_seuls=effets_seuls)
    parametres = lire_parametres_configuration(dossier)
    valeur_delai = {texte(p.get("cle")): p.get("valeur") for p in parametres}.get("delai_verrou")
    delai = entier(valeur_delai)
    delai = delai if isinstance(delai, int) and delai > 0 else 15
    if origine != "migration":
        from .numerotation import convention_parametres
        if not convention_parametres(parametres):
            excel.mettre_a_niveau_numerotation(dossier)
    with stockage.Verrou(dossier, auteur, delai, reprendre_verrou) as verrou:
        return _derouler(dossier, operation, verrou, auteur, resolutions, apercu, origine, operation_id, pdf_en_arriere)


class Imprevisible(Exception):
    """L'aperçu de ce geste doit attendre la fin des écritures en route. Jamais montré à personne."""


def prevoir(dossier, lu, precedentes, operation, auteur, photographier=None):
    """lu : (lot, rapprochement). Aperçu d'une opération sur l'inventaire tel qu'il sera une fois les précédentes écrites. Ne lit ni n'écrit rien."""
    return _derouler(dossier, operation, None, auteur, None, None, "interface", photographier=photographier,
                     lu=lu, precedentes=precedentes)


def enchainer(lu, operation, auteur, origine, operation_id, apercu=None, quand=None):
    """Applique une opération en mémoire seulement, sur un (lot, rapprochement) à soi.

    Rend (réponse, (lot, rapprochement) que rendrait une lecture une fois ce geste écrit, lignes du journal), ou lève
    Imprevisible si seule l'écriture des classeurs peut le dire. Rien n'est lu ni écrit.
    """
    vu = {}
    reponse = _derouler(None, operation, None, auteur, None, apercu, origine, operation_id, lu=lu, garder=vu)
    if not reponse["effets"]:
        return reponse, None, []
    ctx, r, apres_op, inv = vu["ctx"], lu[1], vu["apres"], lu[1].apres
    if (ctx.mouvements or ctx.ajouts_mouvements or ctx.source_lot or ctx.remplacer_parametres is not None
            or len(ctx.ajouts_a_verifier) > vu["trouvees"]):
        raise Imprevisible()
    lot, revision = ctx.lot, ctx.lot.revision + 1
    inv.revision, inv.date, inv.auteur = revision, aujourdhui(), auteur
    photos = dict(lot.photos_boites), dict(lot.photos_appareils)
    for objets, gardees in zip((inv.boites, inv.appareils), photos):
        for o in objets:
            if o.photo:
                gardees[o.id] = o.photo
            elif not o.photo_sha256:
                gardees.pop(o.id, None)
    suivant = replace(
        lot, corbeille=[_comme_relue(l, schema.COLS_CORBEILLE) for l in _corbeille_prevue(ctx, auteur, operation_id)],
        revision=revision, attente=lot.attente + 1,
        mouvements=lot.mouvements if ctx.remplacer_mouvements is None else ctx.remplacer_mouvements,
        a_verifier=lot.a_verifier if ctx.remplacer_a_verifier is None else ctx.remplacer_a_verifier,
        reference=reference_de(inv, revision, apres_op), photos_boites=photos[0], photos_appareils=photos[1],
        # Les colonnes ajoutées à la main sont signalées par ce geste : le suivant n'a pas à le refaire.
        grilles=[dict(g, colonnes_inconnues=[]) if g.get("colonnes_inconnues") else g for g in lot.grilles])
    reponse.update(applique=True, operation=operation_id, revision=revision)
    lignes = [dict(date=quand or datetime.now().astimezone().isoformat(timespec="seconds"), auteur=auteur,
                   operation=operation_id, effet=k, **e) for k, e in enumerate(reponse["effets"], start=1)]
    return reponse, (suivant, Rapprochement(None, inv, avertissements=r.avertissements, photo=apres_op)), lignes


def _comme_relue(ligne, colonnes):
    """Une ligne telle qu'elle se lira dans le classeur : toutes ses colonnes, et des dates d'Excel."""
    return {k: datetime(v.year, v.month, v.day) if type(v) is date else v
            for k, v in ((cle, ligne.get(cle)) for cle in dict.fromkeys([*(c.cle for c in colonnes), *ligne]))}


def _relier(inv, disque):
    """Types, variables et catégories se reconnaissent dans Configuration.xlsx au nom qu'ils y portent en ce moment :
    un état gardé d'avant un changement de nom ne le connaît pas."""
    ecrits = {normaliser(ty["nom"]): ty for ty in disque.types}
    for ty in inv.types:
        la = ecrits.get(normaliser(ty["nom"]))
        if la:
            ty["nom_lu"], champs = la.get("nom_lu", la["nom"]), {c["cle"]: c for c in la["champs"]}
            for c in ty["champs"]:
                if c["cle"] in champs:
                    c.update({k: champs[c["cle"]].get(k) for k in ("cle_lue", "libelle_lu")})
    noms = {normaliser(c["nom"]): c for c in disque.categories}
    for c in inv.categories:
        if normaliser(c["nom"]) in noms:
            c["nom_lu"] = noms[normaliser(c["nom"])].get("nom_lu")


def suivre_les_noms(inv, ecrit):
    """L'état `ecrit` vient d'entrer dans les classeurs : ce qu'un état plus récent croyait y lire porte ces noms-là."""
    def cle(x):
        return normaliser(x.get("nom_lu") or x["nom"])
    types = {cle(ty): ty for ty in ecrit.types}
    for ty in inv.types:
        la = types.get(cle(ty))
        if la:
            champs = {c.get("cle_lue") or c["cle"]: c for c in la["champs"]}
            for c in ty["champs"]:
                ecrite = champs.get(c.get("cle_lue") or c["cle"])
                if ecrite:
                    c.update(cle_lue=ecrite["cle"], libelle_lu=ecrite["libelle"])
            ty["nom_lu"] = la["nom"]
    categories = {cle(c): c for c in ecrit.categories}
    for c in inv.categories:
        if cle(c) in categories:
            c["nom_lu"] = categories[cle(c)]["nom"]


def restaurer(ctx, cible, tout=True):
    """Remet l'inventaire, la corbeille et les demandes dans un état gardé (InstantaneSession).
    tout : récrit aussi les onglets qui n'ont pas changé."""
    ctx.etat_remis = True
    avant, neuf = ctx.inv, copier(cible.inv)
    _relier(neuf, avant)
    ctx.supprimer_tubes.update({t.id for t in avant.tubes} - {t.id for t in neuf.tubes})
    ctx.retires_config.update(set(avant.archives) - set(neuf.archives) - {a.id for a in neuf.appareils})
    ctx.inv.__dict__.clear()
    ctx.inv.__dict__.update(neuf.__dict__)
    for nom in ("corbeille", "mouvements", "a_verifier"):
        voulues = getattr(cible, nom)
        if tout or voulues != getattr(ctx.lot, nom):
            setattr(ctx, "remplacer_" + nom, copier(voulues))


def ecrire_ensemble(dossier, verrou, lu, cible, lignes, auteur, operation, revision, photos):
    """Met les classeurs dans l'état laissé par plusieurs gestes déjà notés, d'un seul coup.

    cible : InstantaneSession du dernier ; lignes : celles que chacun laisse au journal, sous son nom et à son heure ;
    photos : (des boîtes, des appareils) après le dernier, y compris de ce qui est parti à la corbeille ou aux archives.
    """
    lu = replace(lu[0], photos_boites=photos[0], photos_appareils=photos[1]), lu[1]

    def poser(ctx):
        restaurer(ctx, cible, tout=False)
        ctx.retraits = []           # déjà dans la corbeille de l'état à écrire
    return _derouler(dossier, poser, verrou, auteur, None, None, "interface", operation, True, lu=lu,
                     ensemble=dict(lignes=lignes, revision=revision))


def _lignes_retirees(ctx, auteur, operation):
    """Lignes que l'opération ajoute à la corbeille."""
    commun = dict(retire_le=aujourdhui(), retire_par=auteur, operation=operation)
    return ([dict(commun, objet=b.id, type_objet="boîte" if ctx.inv.langue == "fr" else "box", nom=b.contenu,
                  origine=d["origine"], donnees=json.dumps(d, ensure_ascii=False)) for b, d in ctx.retraits]
            + [dict(commun, objet=x["objet"], type_objet=x["type_objet"], nom=x["nom"], origine=x["origine"],
                    donnees=json.dumps(x["donnees"], ensure_ascii=False, default=str))
               for x in ctx.ajouts_corbeille])


def _rang_appareil(a):
    numero = "".join(x for x in a.id if x.isdigit())
    return not a.ordre, a.ordre or 0, int(numero or 0)


def _champs_de(inv):
    """{(type tel qu'il est écrit, clé de la variable)} : ce qui en disparaît perd sa ligne dans Configuration.xlsx."""
    return {(normaliser(ty.get("nom_lu", ty["nom"])), c["cle"]) for ty in inv.types for c in ty["champs"]}


def _corbeille_prevue(ctx, auteur, operation=""):
    base = ctx.remplacer_corbeille
    if base is None:
        base = [l for l in ctx.lot.corbeille if texte(l.get("objet")) not in ctx.restaures]
    return base + _lignes_retirees(ctx, auteur, operation)


def reference_de(inv, revision, photo=None):
    """Témoin de ce que le logiciel vient d'écrire : les saisies faites ensuite dans Excel s'y comparent."""
    photo = photo or metier.photo(inv)
    return dict(inventaire_id=inv.id, revision=revision, boites=photo["boites"], objets_poses=photo["objets_poses"],
                tags=photo["tags"], configuration=photo["config"])


def _derouler(dossier, operation, verrou, auteur, resolutions, apercu, origine, operation_id=None, pdf_en_arriere=False,
              photographier=None, lu=None, precedentes=(), effets_seuls=False, garder=None, ensemble=None):
    """garder : dictionnaire où laisser le contexte de la simulation ; ensemble : gestes déjà notés, à écrire tels quels."""
    lot, r = lu or _lire_et_rapprocher(dossier, resolutions)
    if verrou:
        if origine != "migration":
            from .numerotation import convention_lot
            if not convention_lot(lot):
                raise Erreur("FICHIERS_INVALIDES", "La numérotation des niveaux doit être mise à niveau avant toute écriture.")
        # Seuls les classeurs que l'écriture va toucher doivent être fermés : publier() le vérifie. Ici, ceux de toujours.
        stockage.exiger_excel_ferme({role: c for role, c in lot.chemins.items() if not fichiers.est_appareil(role)})
    if r.conflits:
        raise Erreur("CONFLIT", f"{len(r.conflits)} point(s) à trancher avant de pouvoir écrire. "
                     "Rien n'a été modifié.", r.conflits)

    ctx = Contexte(lot, r, auteur)
    for grille in lot.grilles:
        for cellule in grille.get("colonnes_inconnues", []):
            ctx.ajouts_a_verifier.append(dict(
                gravite="info", fichier=lot.chemins[grille["role"]].name, onglet=grille["onglet_inconnues"],
                cellule=cellule["cellule"], objet=cellule.get("objet") or "",
                probleme="Colonne ajoutée au tableau de tubes", valeur=cellule["valeur"],
                proposition="Créer une variable dans la bibliothèque et reporter la valeur",
                detecte_le=aujourdhui(), resolu="non"))
    if lot.ancien:
        ctx.ajouts_a_verifier += excel.ajouts_anciens(lot)
    if garder is not None:
        garder["trouvees"] = len(ctx.ajouts_a_verifier)
    inv = ctx.inv
    avant_op = r.prendre_photo()
    depuis_excel = metier.differences(metier.photo(r.avant), avant_op) if r.retraits else list(r.changements)
    if lot.reference and isinstance(lot.reference.get("configuration"), dict):
        depuis_excel.extend(metier.differences_configuration(
            lot.reference["configuration"], metier.photo_config(inv)))
    for precedente in precedentes:
        precedente(ctx)
    if precedentes:
        if (ctx.ajouts_a_verifier or ctx.mouvements or ctx.ajouts_mouvements or ctx.source_lot
                or any(x is not None for x in (ctx.remplacer_mouvements, ctx.remplacer_corbeille,
                                               ctx.remplacer_a_verifier, ctx.remplacer_parametres))):
            raise Imprevisible()
        depuis_excel = []       # l'écriture en route les emporte
        avant_op = metier.photo(inv)
    from . import groupes_positions, objets_poses, piles
    champs_avant, reperes = _champs_de(inv), groupes_positions.reperes(inv) if operation else {}
    resultat = operation(ctx) if operation else None
    piles.tout_tasser(inv)      # rien ne flotte : ce qui était dessus descend
    if operation:
        groupes_positions.suivre(inv, {} if ctx.etat_remis or ctx.source_lot else reperes)
    if operation:
        cat = objets_poses.catalogue(inv)
        for objet in inv.objets_poses:
            objets_poses.verifier(inv, objet, cat)
    apres_op = metier.photo(inv)
    par_commande = metier.differences(avant_op, apres_op)
    if operation:
        saisie.exiger_place(inv, par_commande)

    champs_partis = champs_avant - _champs_de(inv)

    du_catalogue = getattr(lot.inv, "gabarits_du_catalogue", set())
    effets = ([dict(e, origine="catalogue" if e["objet"] in du_catalogue else "Excel") for e in depuis_excel]
              + [dict(e, origine=origine) for e in par_commande])
    if ctx.remplacer_mouvements is not None:
        effets.extend(dict(e, origine=origine) for e in _effets_lignes_session(
            "mouvement", lot.mouvements, ctx.remplacer_mouvements))
    if ctx.remplacer_corbeille is not None:
        effets.extend(dict(e, origine=origine) for e in _effets_lignes_session(
            "corbeille", lot.corbeille, ctx.remplacer_corbeille, ctx.suppressions_definitives))
    if ctx.remplacer_a_verifier is not None:
        effets.extend(dict(e, origine=origine) for e in _effets_lignes_session(
            "a_verifier", lot.a_verifier, ctx.remplacer_a_verifier))
    effets.extend(dict(objet=x.get("objet") or x.get("cellule") or "import",
                       adresse=x.get("adresse", ""), champ="À vérifier", avant="",
                       apres=x.get("probleme", "ligne à vérifier"), origine=origine)
                   for x in ctx.ajouts_a_verifier)
    if ctx.remplacer_parametres is not None:
        parametres_avant = {texte(x.get("cle")): texte(x.get("valeur")) for x in lot.parametres}
        effets.extend(dict(objet=x.get("cle", "configuration"), adresse="Configuration.xlsx",
                           champ="paramètre d'inventaire",
                           avant=parametres_avant.get(texte(x.get("cle")), ""),
                           apres=texte(x.get("valeur")), origine=origine)
                       for x in ctx.remplacer_parametres
                       if parametres_avant.get(texte(x.get("cle")), "") != texte(x.get("valeur")))
    empreintes_source = ({role: hashlib.sha256(octets).hexdigest()
                          for role, octets in ctx.source_lot.octets.items()}
                         if ctx.source_lot else {})
    signature = hashlib.sha256(json.dumps([lot.empreintes, effets, ctx.ajouts_corbeille,
                                           ctx.restauration,
                                           ctx.remplacer_mouvements,
                                           ctx.remplacer_corbeille, ctx.remplacer_a_verifier,
                                           ctx.remplacer_parametres, ctx.remplacer_tubes, empreintes_source,
                                           ctx.signature_details], sort_keys=True,
                                          default=str).encode()).hexdigest()[:12]
    if ctx.mouvements or ctx.ajouts_mouvements:
        # Les refus ne changent rien à l'inventaire mais doivent être notés dans l'onglet.
        signature = hashlib.sha256((signature + json.dumps(
            [sorted(ctx.mouvements.items()), ctx.ajouts_mouvements], sort_keys=True, default=str)).encode()).hexdigest()[:12]
    # Un aperçu calculé pendant une autre écriture ne connaît pas les fichiers tels qu'ils seront : il répond des
    # seuls effets annoncés, qui doivent être exactement ceux de l'écriture.
    if precedentes or (apercu or "").startswith("suite:") or not apercu and (effets_seuls or lot.attente):
        signature = "suite:" + hashlib.sha256(json.dumps([effets, resultat, ctx.restauration], sort_keys=True,
                                                         default=str).encode()).hexdigest()[:24]
    reponse = dict(applique=False, effets=effets, avertissements=r.avertissements,
                   apercu=signature, operation=None, resultat=resultat,
                   restauration=ctx.restauration)
    if garder is not None:
        garder.update(ctx=ctx, apres=apres_op)
    if apercu and apercu != signature:
        raise Erreur("SOURCE_MODIFIEE", "L'inventaire ou la demande a changé depuis l'aperçu validé. "
                     "Refaites la simulation.")
    if not verrou:
        # Une demande de mouvement ne change que ses lignes dans Excel : elle se montre une fois écrite.
        if photographier and effets and not (ctx.mouvements or ctx.ajouts_mouvements
                                             or ctx.remplacer_mouvements not in (None, lot.mouvements)):
            # Les saisies faites dans Excel sont enregistrées par la même écriture : plus aucune en attente.
            r.photo = apres_op
            reponse["etat"] = dict(photographier(replace(lot, corbeille=_corbeille_prevue(ctx, auteur)), r),
                                   changements=[])
        return reponse
    # Classeurs à convertir, à réparer ou à redessiner, même sans rien changer.
    a_refaire = lot.ancien or lot.ecarts or fichiers.a_redessiner(lot.registre)
    if (not effets and not ensemble and not resolutions and lot.reference and not a_refaire
            and not ctx.mouvements and not ctx.ajouts_mouvements
            and not ctx.ajouts_a_verifier and ctx.remplacer_mouvements is None
            and ctx.remplacer_corbeille is None and ctx.remplacer_a_verifier is None
            and ctx.remplacer_parametres is None and not ctx.remplacer_tubes):
        return reponse

    op = operation_id or f"OP-{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}"
    maintenant = datetime.now().astimezone().isoformat(timespec="seconds")
    journal = ensemble["lignes"] if ensemble else [dict(date=maintenant, auteur=auteur, operation=op, effet=k, **e)
                                                   for k, e in enumerate(effets, start=1)]

    avancement.passer("calcul")
    inv.date, inv.auteur = aujourdhui(), auteur
    revision = ensemble["revision"] if ensemble else lot.revision + 1
    inv.revision = revision
    modifiees = {e["objet"] for e in effets}
    # Déplacé, puis sa boîte échangée avec la première : la même adresse qu'au départ, mais plus la même boîte.
    modifiees |= {i for i, t in apres_op["tubes"].items() if t["boite"] != avant_op["tubes"].get(i, t)["boite"]}
    retraits_lignes = _lignes_retirees(ctx, auteur, op)

    # Objets de configuration retirés par l'opération (rack vide, tag fusionné, création annulée…) : leur ligne part.
    # Un appareil archivé garde la sienne, marquée « archivé ».
    retires = {i for section in ("structure", "tags", "gabarits", "glossaire", "appareils")
               for i in avant_op["config"][section] if i not in apres_op["config"][section]} - set(inv.archives)
    retires.update(ctx.retires_config)
    # Un type n'a pas d'identifiant : ses lignes se reconnaissent à son nom. Renommé, il garde les siennes.
    gardes = {normaliser(ty.get("nom_lu", ty["nom"])) for ty in inv.types}
    retires.update(f"type:{n}" for n in map(normaliser, avant_op["config"]["types"]) if n not in gardes)
    retires.update(f"champ:{ty}:{cle}" for ty, cle in champs_partis if ty in gardes)
    gardees = {normaliser(c.get("nom_lu") or c["nom"]) for c in inv.categories}
    retires.update(f"categorie:{n}" for n in map(normaliser, avant_op["config"]["categories"]) if n not in gardees)
    base = ctx.source_lot or lot
    racine = lot.racine or lot.dossier
    classeurs, registre, cases, grilles = excel.construire_appareils(lot, base, inv, modifiees, revision, auteur)
    nouveaux = {role: (racine / chemin, octets) for role, (chemin, octets) in classeurs.items()}
    # Un classeur qui change de nom ou de pièce laisse l'ancien derrière lui ; celui d'un appareil archivé disparaît.
    retraits = {}
    for role, chemin in lot.chemins.items():
        if role == "plans" or fichiers.est_appareil(role):
            voulu = racine / registre[role]["chemin"] if role in registre else None
            if voulu and fichiers.plat(voulu) == fichiers.plat(chemin):
                if role in nouveaux:
                    nouveaux[role] = (chemin, nouveaux[role][1])
            else:
                retraits[role] = chemin
    # La migration ajoute son marqueur sans reconstruire l’onglet.
    parametres = None if origine == "migration" else ctx.remplacer_parametres
    contenu = fichiers.contenu_configuration(inv, parametres or base.parametres)
    connue = lot.registre.get("configuration")
    if (connue and connue["contenu"] == contenu and connue["empreinte"] == lot.empreintes["configuration"]
            and ctx.source_lot is None and not retires):
        registre["configuration"] = connue
    else:
        octets = excel.construire_configuration(base, inv, revision, auteur, retires, remplacer_parametres=parametres)
        registre["configuration"] = fichiers.fiche(lot.chemins["configuration"].name, revision, octets, contenu)
        nouveaux["configuration"] = (lot.chemins["configuration"], octets)
    nouveaux["details"] = (lot.chemins["details"], excel.construire_details(
        base, inv, apres_op, modifiees, retraits_lignes, ctx.restaures,
        (base.journal if ctx.source_lot else stockage.lire_journal(dossier)) + journal, revision, auteur,
        mouvements=ctx.mouvements, ajouts_mouvements=ctx.ajouts_mouvements,
        remplacer_corbeille=ctx.remplacer_corbeille, remplacer_mouvements=ctx.remplacer_mouvements,
        ajouts_a_verifier=ctx.ajouts_a_verifier, remplacer_a_verifier=ctx.remplacer_a_verifier,
        remplacer_tubes=ctx.remplacer_tubes and ctx.source_lot is None, supprimer_tubes=ctx.supprimer_tubes,
        emprunts_retires=set(avant_op["emprunts"]) - set(apres_op["emprunts"]),
        entretiens_retires=set(avant_op.get("entretiens") or ()) - set(apres_op["entretiens"]), migration=origine == "migration", registre=registre))
    _, avertissements_rotation = stockage.publier(lot, nouveaux, retraits, reference_de(inv, revision, apres_op),
                                                  journal, op, verrou, bool(ensemble))
    # Où sont les classeurs, on le sait : inutile de fouiller les dossiers du serveur à la prochaine lecture.
    en_place = {role: nouveaux[role][0] if role in nouveaux else lot.chemins.get(role) for role in ["details", *registre]}
    if all(en_place.values()):
        fichiers.retenir_registre(en_place["details"], registre)
        retenir_disposition(dossier, en_place, registre, racine)
    reponse["avertissements"] = list(reponse["avertissements"]) + accueil_differe.demander(
        dossier, racine, inv, registre, cases, grilles, pdf_en_arriere)
    reponse.update(applique=True, operation=op, revision=revision)
    reponse["avertissements"].extend(avertissements_rotation)
    try:
        if pdf_en_arriere:
            from . import pdf_differe
            pdf_differe.demander(dossier, inv)
        else:
            pdf.ecrire(dossier, inv)  # PDF de consultation pour les téléphones (§ 17.2)
    except Exception as e:  # les classeurs sont déjà enregistrés : on prévient sans annuler
        reponse["avertissements"] = list(reponse["avertissements"]) + [f"PDF de consultation non recréé : {e}"]
    return reponse


def _effets_lignes_session(type_, avant, apres, suppressions_definitives=()):
    """Décrit les changements de lignes Excel restaurées par annuler/rétablir."""
    cle = "id" if type_ == "mouvement" else "objet"
    avant = {texte(l.get(cle)) or f"ligne-{i}": l for i, l in enumerate(avant, start=1)}
    apres = {texte(l.get(cle)) or f"ligne-{i}": l for i, l in enumerate(apres, start=1)}
    res = []
    for ident in dict.fromkeys([*avant, *apres]):
        ancien, nouveau = avant.get(ident), apres.get(ident)
        if ancien == nouveau:
            continue
        if type_ == "mouvement":
            lieu = texte((nouveau or ancien).get("objet"))
            label = lambda ligne: ("absente" if ligne is None else
                                   f"{texte(ligne.get('action'))} — {texte(ligne.get('etat')) or 'en attente'}")
            champ = "demande de mouvement"
        elif type_ == "corbeille":
            lieu = texte((nouveau or ancien).get("origine"))
            label = lambda ligne: ("supprimée définitivement" if ident in suppressions_definitives
                                   else "restaurée") if ligne is None else "dans la corbeille"
            champ = "corbeille"
        else:
            lieu = texte((nouveau or ancien).get("cellule"))
            label = lambda ligne: "absente" if ligne is None else texte(ligne.get("probleme")) or "à vérifier"
            champ = "À vérifier"
        res.append(dict(objet=ident, adresse=lieu, champ=champ,
                        avant=label(ancien), apres=label(nouveau)))
    return res


class InstantaneSession:
    """État métier et lignes de travail nécessaires pour annuler une écriture."""

    def __init__(self, inv, corbeille, mouvements, a_verifier=(), lot=None, conserver_classeurs=False):
        # L'état vient de la lecture partagée, que personne ne modifie : inutile d'en faire une copie de plus.
        self.inv, self.corbeille, self.mouvements, self.a_verifier = inv, corbeille, mouvements, a_verifier
        self.source_lot = lot if conserver_classeurs else None

    @cached_property
    def empreinte(self):
        """Calculée seulement si on en a besoin : elle parcourt tout l'inventaire."""
        return self.calculer_empreinte(self.inv, self.corbeille, self.mouvements, self.a_verifier,
                                       {cle: hashlib.sha256(o).hexdigest() for cle, o in self.source_lot.octets.items()}
                                       if self.source_lot is not None else {})

    def identique(self, autre):
        return self.inv is autre.inv and self.source_lot is autre.source_lot or self.empreinte == autre.empreinte

    @staticmethod
    def calculer_empreinte(inv, corbeille, mouvements, a_verifier, empreintes_lot=None):
        photo = metier.photo(inv)
        photo["tags"] = sorted(photo["tags"])       # un tag rendu par une annulation revient en bas de l'onglet
        brut = json.dumps([inv.id, photo, corbeille, mouvements, a_verifier, empreintes_lot or {}],
                          ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        return hashlib.sha256(brut).hexdigest()


class SessionAnnulation:
    """Pile en mémoire propre à un serveur d'interface, détruite à sa fermeture."""

    def __init__(self):
        self.annulations = []
        self.retablissements = []
        self.courant = None
        self.operations_client = {}

    def resultat_client(self, identifiant):
        resultat = self.operations_client.get(identifiant)
        return deepcopy(resultat) if resultat is not None else None

    def noter_resultat_client(self, identifiant, resultat):
        self.operations_client[identifiant] = deepcopy(resultat)
        while len(self.operations_client) > 128:
            self.operations_client.pop(next(iter(self.operations_client)))

    def enregistrer(self, avant, apres, description, geste=None):
        """geste : son numéro, s'il est noté dans le carnet (gestes.py)."""
        if self.courant and self.courant.identique(avant):
            avant = self.courant
        self.annulations.append(dict(avant=avant, apres=apres, description=description, geste=geste))
        self.retablissements.clear()
        self.courant = apres

    def prochain(self, action):
        pile = self.annulations if action == "annuler" else self.retablissements
        if not pile:
            nom = "annuler" if action == "annuler" else "rétablir"
            raise Erreur("INTROUVABLE", f"Aucune action à {nom} dans cette session.")
        return pile[-1]

    def confirmer(self, action):
        if action == "annuler":
            entree = self.annulations.pop()
            self.retablissements.append(entree)
            self.courant = entree["avant"]
        else:
            entree = self.retablissements.pop()
            self.annulations.append(entree)
            self.courant = entree["apres"]

    def remplacer(self, vieux, neuf):
        """Le même état, tel qu'il se relit dans les classeurs."""
        for entree in (*self.annulations, *self.retablissements):
            entree.update({k: neuf for k in ("avant", "apres") if entree[k] is vieux})
        if self.courant is vieux:
            self.courant = neuf

    def etat(self):
        return dict(annuler=bool(self.annulations), retablir=bool(self.retablissements),
                    annuler_description=self.annulations[-1]["description"] if self.annulations else "",
                    retablir_description=self.retablissements[-1]["description"] if self.retablissements else "")
