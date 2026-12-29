"""Ce que l'interface demande au socle, sans rien connaître du réseau."""

from modeles.generateur import catalogue, schema
from modeles.generateur.ecriture import mise_en_page
from modeles.generateur.modele import fiche_tiroir, rangees_tiroirs

import base64
import binascii
import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from datetime import date

from . import (activite, application, attente, controle, deplacements, emprunts, entretien, etiquettes, export, faire_place, fournisseurs, gabarits, garde, gestes_groupes, groupes_positions, historique, importation, lecture_rapide,
               metier, mouvements, pdf, objets_poses, placement, pont_labguru, profils, quantites, recherche, reprise, revue, saisie, scan_rack, statistiques, stockage,
               structure, tri, urgence, variables)
from .erreurs import Erreur
from .lecture import jour, normaliser, texte


PLACE_FACADE = re.compile(r"(photo|nom|ecran):(?:non|(\d{1,3}(?:\.\d)?);(\d{1,3}(?:\.\d)?);(\d{1,3}(?:\.\d)?))")


def _empreinte(inv):
    brut = json.dumps(metier.photo(inv), ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(brut).hexdigest()


def rendu_appareil(inv, a, couches=False):
    """Plan d'un appareil tel que l'interface le dessine (2D et 3D).

    Les lignes d'un bloc décrivent ce qui touche l'étagère ; ce qui est empilé dessus est dans « empiles »
    ({adresse, boite, couche, sur}), ou en lignes de plus avec couches=True (plans imprimés)."""
    L = inv.langue
    groupes, blocs = mise_en_page(inv, a)
    occupants = {}
    for b in inv.boites:
        if b.appareil == a.id:
            occupants.setdefault(metier.cle_place(b), b)
    formats_rack = {}
    places, rendu, empiles = 0, [], []
    for bloc in blocs:
        lignes, au_dessus = [], bloc.get("couches") or {}
        for i, (libelle, rangee) in enumerate(bloc["lignes"]):
            if i in au_dessus and not couches:
                base, couche = au_dessus[i]
                for cases, sol in zip(rangee, bloc["lignes"][base][1]):
                    for case, dessous in zip(cases, sol):
                        if case.existe:
                            places += 1
                            empiles.append(dict(adresse=metier.adresse_de(inv, a.id, case.cle), couche=couche,
                                                boite=occupants[case.cle].id if case.cle in occupants else None,
                                                sur=metier.adresse_de(inv, a.id, dessous.cle)))
                continue
            colonnes = []
            for cases in rangee:
                colonne = []
                for case in cases:
                    if not case.existe:
                        colonne.append(None)
                        continue
                    places += 1
                    b = occupants.get(case.cle)
                    maximum = metier.hauteur_max_place(inv, a, case.cle)
                    if maximum is not None and maximum not in formats_rack:
                        formats_rack[maximum] = [g["id"] for g in inv.gabarits_boites.values()
                                                 if g["id"] not in {"GB07", "GB08", "GB09", "GBF50"} and metier.compatible_rack(g, maximum, a.type == "azote")]
                    colonne.append(dict(compatibles=formats_rack.get(maximum), adresse=metier.adresse_de(inv, a.id, case.cle),
                                        boite=b.id if b else None))
                colonnes.append(colonne)
            lignes.append(dict(libelle=libelle, groupes=colonnes))
        rendu.append(dict(titre=bloc["titre"].split("\n"),
                          entetes=[bloc["entetes"].get(i, "") for i in range(len(groupes))],
                          lignes=lignes))
    prochaine = a.prochaine_maintenance
    echeances = entretien.echeances(inv, a)
    return dict(
        id=a.id, nom=a.nom, type=schema.valeur("type_appareil", a.type, L), genre=a.type,
        temperature=a.temperature, piece=a.piece, tags=a.tags, blocs=rendu, places=places, empiles=empiles,
        notation_positions=a.notation_positions, ordre_remplissage=a.ordre_remplissage,
        sauter_i=a.sauter_i, heriter_tags=a.heriter_tags,
        photo_disponible=bool(a.photo or a.photo_sha256), decor_porte=a.decor_porte, photo_version=(a.photo_sha256 or "")[:12],
        gabarit_boite=a.gabarit_boite, colonnes_tiroirs=a.colonnes_tiroirs,
        rangees_tiroirs=[[fiche_tiroir(t, l, c) for t, l, c in r]
                         for r in rangees_tiroirs(a, inv.tiroirs_de(a.id))] if a.type == "tiroirs" else None,
        marque=a.marque, modele=a.modele, numero_serie=a.numero_serie, numero_inventaire=a.numero_inventaire,
        date_achat=a.date_achat.isoformat() if isinstance(a.date_achat, date) else "",
        contrat_maintenance=a.contrat_maintenance,
        dernier_degivrage=a.dernier_degivrage.isoformat() if isinstance(a.dernier_degivrage, date) else "",
        prochaine_maintenance=prochaine.isoformat() if isinstance(prochaine, date) else "",
        echeances=echeances, rythmes=entretien.lire_rythmes(a.rythmes_entretien), panne=entretien.en_panne(inv, a), alerte_entretien=max((e["alerte"] for e in echeances), key=("", "bientot", "en_retard").index, default=""),
        contact_alarme=a.contact_alarme, emplacement_cle=a.emplacement_cle, consigne_panne=a.consigne_panne,
        allure=a.allure,
        boites=sum(1 for b in inv.boites if b.appareil == a.id),
        description=structure.decrire(inv, a),
        racks=[dict(id=r.id, nom=r.nom, adresse=inv.adresse_rack(r), etage=r.etage, position=r.position,
                    gabarit=inv.g_rack(r.gabarit)["nom"], genre=inv.g_rack(r.gabarit).get("genre") or "tiroirs", tags=r.tags, couleur=r.couleur,
                    heriter_tags=r.heriter_tags,
                    tiroirs=[t.places for t in inv.tiroirs_de(r.id)],
                    **({"noms": noms} if any(noms := [t.nom for t in inv.tiroirs_de(r.id)]) else {}),
                    boites=sum(1 for b in inv.boites if b.appareil == a.id and (b.etage, b.rack) == (r.etage, r.position)))
               for r in sorted((r for r in inv.racks if r.appareil == a.id), key=lambda r: (r.etage, r.position))],
        etages=[dict(numero=e.numero, nom=e.nom, disposition=e.disposition,
                     niveaux=inv.g_rack(a.gabarit_rack)["tiroirs"] if e.disposition == "racks" else 0,
                     boites=sum(1 for b in inv.boites if b.appareil == a.id and b.etage == e.numero))
                for e in sorted((e for e in inv.etages if e.appareil == a.id), key=lambda e: e.numero)],
        tiroirs=[dict(numero=t.numero, places=t.places, nom=t.nom, etagere=t.etagere, bac=t.bac, tags=t.tags, remarques=t.remarques,
                      boites=sum(1 for b in inv.boites if b.appareil == a.id and b.tiroir == t.numero))
                 for t in inv.tiroirs_de(a.id)] if a.type == "tiroirs" else [])


def configuration(inv):
    """Ce que l'écran Configuration et l'assistant affichent."""
    i = 0 if inv.langue == "fr" else 1
    palettes = inv.palettes or catalogue.PALETTES
    compte = {}
    for o in structure._porteurs(inv):
        for t in o.tags:
            compte[t] = compte.get(t, 0) + 1
    compteurs = _compteurs_tags(inv)
    return dict(
        langue=inv.langue, reglages_positions=dict(notation=inv.notation_positions, ordre=inv.ordre_remplissage,
                                sauter_i=inv.sauter_i),
        gabarits_racks=[dict(id=g["id"], nom=g["nom"], tiroirs=g["tiroirs"], places=g["places"],
                             largeur=g.get("largeur"), hauteur=g.get("hauteur"), profondeur=g.get("profondeur"),
                             genre=g.get("genre") or "tiroirs")
                        for g in inv.gabarits_racks.values()],
        gabarits_boites=[dict(id=g["id"], equipe=g["id"] not in {x[0] for x in catalogue.GABARITS_BOITES}, nom=g["noms"][i], noms=list(g["noms"]),
                              genre=g["genre"], capacite=g["capacite"], lignes=g["lignes"],
                              colonnes=g["colonnes"], hauteur=g.get("hauteur"),
                              types=[metier.nom_type_tube(inv, code) for code in g.get("types", [])],
                              types_codes=list(g.get("types", [])),
                              boites=sum(1 for b in inv.boites if b.gabarit == g["id"]))
                         for g in inv.gabarits_boites.values() if not g["id"].startswith("LOCAL-")],
        vues_colonnes_boites=[dict(vue) for vue in inv.vues_colonnes_boites],
        bibliotheque_variables=variables.bibliotheque(inv),
        modeles_tubes=inv.modeles_tubes,
        liens_fournisseurs=inv.liens_fournisseurs,
        types_tubes=[noms[i] for _code, noms, *_ in catalogue.TYPES_TUBES],
        types_tubes_catalogue=[dict(id=code, nom=noms[i], noms=list(noms)) for code, noms, *_ in catalogue.TYPES_TUBES],
        types=[dict({k: v for k, v in ty.items() if k != "nom_lu"},
                    champs=[{k: v for k, v in c.items() if k not in ("cle_lue", "libelle_lu")} for c in ty["champs"]]) for ty in inv.types],
        categories=[{k: v for k, v in c.items() if k != "nom_lu"} for c in inv.categories],
        glossaire=[dict(g) for g in inv.glossaire],
        tags=[dict(id=t.id, nom=t.nom, categorie=t.categorie, couleur=t.couleur, synonymes=t.synonymes,
                   description=t.description, etat=t.etat, objets=compte.get(t.nom, 0),
                   compteurs=compteurs.get(t.nom, {})) for t in inv.tags],
        sans_personne=[dict(id=b.id, adresse=metier.adresse(inv, b), contenu=b.contenu)
                       for b in structure.sans_tag(inv, "Personne" if inv.langue == "fr" else "Person")],
        palette=catalogue.COULEURS_TAGS,
        palettes=[dict(nom=nom, couleurs=[dict(nom=ligne[0 if i == 0 else 1], code=ligne[2])
                                         for ligne in couleurs])
                  for nom, couleurs in palettes.items() if nom != "Bouchons"])


def _compteurs_tags(inv):
    """Compte, héritage compris, les appareils, racks, boîtes, tubes et places d'un tag."""
    resultats = {t.nom: dict(appareils=0, racks=0, boites=0, tubes=0, places_occupees=0) for t in inv.tags}

    def ajouter(noms, champ, places=False):
        for nom in set(noms):
            compte = resultats.get(nom)
            if compte is None:
                continue
            compte[champ] += 1
            if places:
                compte["places_occupees"] += 1

    for a in inv.appareils:
        ajouter(a.tags, "appareils")
    for r in inv.racks:
        ajouter([*r.tags, *inv.tags_herites_rack(r)], "racks")
    for b in inv.boites:
        ajouter([*b.tags, *inv.tags_herites_boite(b)], "boites")
    tags_tubes_par_boite = _tags_tubes_herites_par_boite(inv)
    for tube in inv.tubes:
        tags = [*tube.tags, *(tags_tubes_par_boite.get(tube.boite, []) if tube.heriter_tags else [])]
        ajouter(tags, "tubes", tube.statut in metier.STATUTS_PRESENTS)
    return resultats


def _tags_tubes_herites_par_boite(inv):
    """Calcule une fois par boîte les tags transmis aux tubes qui héritent."""
    return {b.id: list(dict.fromkeys([*b.tags, *(inv.tags_herites_boite(b) if b.heriter_tags else [])]))
            for b in inv.boites}


def apercu_appareil(dossier, description):
    """Aperçu de l'assistant : plan, capacité et vérifications, sans rien enregistrer."""
    _lot, r = application.consulter(dossier)
    inv = r.apres
    pour = description.get("pour") or None
    d = structure.lire_description(inv, description, pour=pour)
    adresses = {b.id: metier.adresse(inv, b) for b in inv.boites if pour and b.appareil == pour}
    perdues = []
    if pour:
        existant = structure.trouver_appareil(inv, pour)
        if existant.hierarchie_libre:
            a = structure.modifier_hierarchie_appareil(inv, pour, description)
        elif not d["hierarchie_libre"]:
            a = structure.redefinir_appareil(inv, pour, description, perdues=perdues)
        else:
            # Retirer l'ancienne structure de la copie avant de construire l'aperçu :
            # sinon ses places peuvent masquer une réduction de capacité.
            inv.appareils = [x for x in inv.appareils if x.id != pour]
            inv.etages = [x for x in inv.etages if x.appareil != pour]
            inv.racks = [x for x in inv.racks if x.appareil != pour]
            inv.tiroirs = [x for x in inv.tiroirs if x.appareil != pour]
            inv.contenants = [x for x in inv.contenants if x.appareil != pour]
            a = structure.construire(inv, d)
            provisoire = a.id
            a.id = pour
            for objet in (*inv.etages, *inv.racks, *inv.tiroirs, *inv.contenants):
                if objet.appareil == provisoire:
                    objet.appareil = pour
                    if getattr(objet, "parent", None) == provisoire:
                        objet.parent = pour
    else:
        a = structure.construire(inv, d)
    # Boîtes de l'appareil modifié qui n'auraient plus de place avec cette structure.
    sans_place = {b.id for b in perdues}
    inv.boites = [b for b in inv.boites if b.id not in sans_place]
    rendu = rendu_appareil(inv, a)
    bilan = structure.bilan(inv, d)
    if pour and not a.hierarchie_libre:
        bilan["sans_place"] = [dict(adresse=adresses.get(b.id, ""), contenu=b.contenu) for b in perdues]
        bilan["places_libres"] = len(metier.places_libres(inv, pour))
    return dict(appareil=rendu, bilan=bilan)


def _parametres(p):
    """Les paramètres d'une demande, sans les caractères qu'un classeur ne peut pas garder (voir saisie.py)."""
    if not isinstance(p or {}, dict):
        raise Erreur("USAGE", "Les paramètres d'une demande se donnent par leur nom.")
    return saisie.propre(p or {})


def calcul(dossier, demande):
    """Calculs sans écriture demandés par l'interface : aperçus, suggestions, lecture de fichier."""
    nom, p = demande.get("calcul"), _parametres(demande.get("parametres"))
    if nom == "historique_liste":
        return dict(sauvegardes=historique.lister(dossier))
    if nom == "historique_apercu":
        ident = str(p.get("sauvegarde") or "")
        lot_historique = historique.lire(dossier, ident, p.get("empreinte") or None)
        _, r_courant = application.consulter(dossier)
        if lot_historique.inv.id != r_courant.apres.id:
            raise Erreur("FICHIERS_INVALIDES", "Cette sauvegarde appartient à un autre inventaire.")
        inv = lot_historique.inv
        photo = metier.photo(inv)
        elements = []
        for b in inv.boites:
            elements.append(dict(type_objet="boite", id=b.id, nom=b.contenu, adresse=metier.adresse(inv, b),
                                 details=f"Boîte · {b.etat}", tags=b.tags))
        for t in inv.tubes:
            d = photo["tubes"][t.id]
            elements.append(dict(type_objet="tube", id=t.id, nom=t.nom, adresse=d["adresse"],
                                 details=f"Tube · {t.statut} · {t.type_tube}", tags=t.tags))
        q = normaliser(str(p.get("q") or "").strip())
        if q:
            elements = [x for x in elements if q in normaliser(" ".join(
                [x["id"], x["nom"], x["adresse"], x["details"], *x["tags"]]))]
        elements.sort(key=lambda x: (normaliser(x["nom"]), x["type_objet"], x["id"]))
        debut = max(0, int(p.get("debut") or 0))
        limite = max(1, min(100, int(p.get("limite") or 50)))
        changements = metier.differences(metier.photo(r_courant.apres), photo)
        ligne = next((x for x in historique.lister(dossier) if x["id"] == ident), {})
        return dict(sauvegarde=ident, empreinte=historique.empreinte(dossier, ident),
                    date=ligne.get("date", ident), operation=ligne.get("operation", ""),
                    inventaire=inv.nom, appareils=len(inv.appareils), boites=len(inv.boites),
                    tubes=len(inv.tubes), changements=len(changements),
                    faits=activite.resumer(changements, activite.noms_connus(r_courant.apres, []) | activite.noms_connus(inv, []), depart="suppression"),
                    exemples_changements=changements[:30], total_elements=len(elements),
                    debut=debut, limite=limite, elements=elements[debut:debut + limite])
    if nom == "lire_fichier":
        contenu = _contenu_base64(p.get("contenu"))
        return dict(lignes=placement.lire_fichier(str(p.get("nom") or ""), contenu))
    if nom == "lire_import_attente":
        contenu = _contenu_base64(p.get("contenu"))
        return dict(elements=mouvements.lire_import(str(p.get("nom") or ""), contenu))
    if nom == "lire_import":
        if p.get("fichiers"):
            fichiers = [dict(nom=str(x.get("nom") or ""), contenu=_contenu_base64(x.get("contenu")))
                        for x in p["fichiers"] if isinstance(x, dict)]
            return importation.lire_fichiers(str(p.get("nom") or "dossier Cryothèque"), fichiers)
        contenu = _contenu_base64(p.get("contenu"))
        return importation.lire(str(p.get("nom") or ""), contenu, p.get("feuille"))
    if nom == "previsualiser_revue":
        contenu = _contenu_base64(p.get("contenu"))
        _lot, r = application.consulter(dossier)
        if r.conflits:
            raise Erreur("CONFLIT", f"{len(r.conflits)} point(s) Excel à trancher avant de préparer la revue.", r.conflits)
        return revue.previsualiser(r.apres, contenu, p.get("proprietaire"))
    if nom == "lire_scan_rack":
        contenu = p.get("texte") if isinstance(p.get("texte"), str) else _contenu_base64(p.get("contenu"))
        return scan_rack.previsualiser(lecture_rapide.consulter(dossier)[1].apres, p.get("boite"), str(p.get("nom") or ""), contenu)
    if nom == "types_prets":
        return profils.catalogue_types(lecture_rapide.consulter(dossier)[1].apres)
    if nom == "a_eliminer":
        return garde.a_eliminer(lecture_rapide.consulter(dossier)[1].apres, p.get("jours"), p.get("personne") or "")
    if nom == "pistes_recherche":
        from . import pistes
        lu = lecture_rapide.consulter(dossier)
        return dict(pistes=pistes.pistes(lu[1].apres, p.get("q"), "ou" if p.get("mode") == "ou" else "et", p.get("inclure_anciens") is True,
                                         lecture_rapide.memoire_de(lu)))
    if nom == "places_libres":
        inv = lecture_rapide.consulter(dossier)[1].apres
        return dict(places=[metier.adresse_de(inv, a.id, cle) for a, cle in metier.places_libres(inv, p.get("appareil") or None)])
    if nom == "faire_place":
        return faire_place.calculer(lecture_rapide.consulter(dossier)[1].apres, p.get("appareil") or "", p.get("personne") or "",
                                    p.get("seuil"), p.get("souple") is True)
    if nom == "stocks":
        return statistiques.stocks(lecture_rapide.consulter(dossier)[1].apres)
    if nom == "controle":
        return controle.bilan(lecture_rapide.consulter(dossier)[1].apres, p.get("mois"), p.get("appareil"))
    if nom == "activite":
        _lot, r = lecture_rapide.consulter(dossier)
        return activite.raconter(dossier, r.apres, _journal(dossier),
                                 **{k: p[k] for k in ("debut", "limite", "q", "auteur", "genre", "objet") if p.get(k)})
    if nom == "statistiques":
        _lot, r = lecture_rapide.consulter(dossier)
        return statistiques.calculer(r.apres, _journal(dossier))
    _lot, r = application.consulter(dossier)
    inv = r.apres
    if nom == "exporter_gabarit":
        if r.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant d'exporter un gabarit.", r.conflits)
        return gabarits.exporter(inv, str(p.get("type") or ""), str(p.get("id") or ""))
    if nom == "etiquettes":
        return etiquettes.tableau(inv, str(p.get("quoi") or "tubes"), p.get("boite"), p.get("appareil"), p.get("ids"),
                                  p.get("colonnes"), p.get("exemplaires"), bool(p.get("excel")), bool(p.get("csv")))
    if nom == "plan_placement":
        plan = placement.planifier(inv, _lignes(p), p.get("boite") or None, p.get("position") or None,
                                   bool(p.get("nouvelle_ligne")), p.get("communs") or {}, p.get("suite") or None)
        plan.pop("_plan")
        return plan
    if nom == "suggestions":
        return dict(suggestions=placement.suggerer(
            inv, int(p.get("nombre") or 1), [t for t in str(p.get("tags") or "").split(",") if t.strip()],
            str(p.get("type") or ""), [str(n) for n in p.get("noms") or []], p.get("appareil") or None,
            p.get("temperature") or None, sauf=p.get("sauf") or None))
    if nom == "plan_tri":
        if r.conflits:
            raise Erreur("CONFLIT", f"{len(r.conflits)} conflit(s) Excel à trancher avant de préparer un plan de déplacement.", r.conflits)
        return tri.calculer(inv, str(p.get("boite") or ""), str(p.get("critere") or "nom"),
                           bool(p.get("compacter")), bool(p.get("garder_groupes")))
    if nom == "apercu_format_boite":
        if r.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant de préparer un changement de format.", r.conflits)
        return metier.apercu_changement_format_boite(inv, str(p.get("boite") or ""),
                                                     str(p.get("gabarit") or ""))
    if nom == "apercu_parametrage_boite":
        if r.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant de préparer le paramétrage de la boîte.", r.conflits)
        boite = metier.trouver_boite(inv, str(p.get("boite") or ""))
        gabarit = gabarits.gabarit_parametrage_boite(inv, p.get("gabarit") or boite.gabarit, p.get("lignes"),
                                                      p.get("colonnes"), p.get("types"))
        changement = (metier.apercu_changement_format_boite(inv, boite.id, gabarit)
                      if gabarit != boite.gabarit else None)
        format_ = inv.g_boite(gabarit)
        return dict(boite=boite.id, gabarit=gabarit, empreinte=changement["empreinte"] if changement else "",
                    changement=changement,
                    ancien=inv.g_boite(boite.gabarit)["noms"][0 if inv.langue == "fr" else 1],
                    nouveau=format_["noms"][0 if inv.langue == "fr" else 1],
                    lignes=format_.get("lignes"), colonnes=format_.get("colonnes"),
                    capacite=format_.get("capacite"), types=[metier.nom_type_tube(inv, code)
                                                              for code in (format_.get("types") or
                                                                           ["TT01", "TT02", "TT03", "TT04", "TT05", "TT06"])])
    if nom == "apercu_duplication_boites":
        if r.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant de préparer la duplication.", r.conflits)
        return metier.apercu_duplication_boites(inv, str(p.get("boite") or ""), p.get("nombre"), p.get("nom"),
                                                p.get("destinations"), p.get("noms"))
    if nom == "plan_urgence":
        accepter = p.get("accepter") or []
        if isinstance(accepter, str):
            accepter = [x.strip() for x in accepter.split(",") if x.strip()]
        return dict(urgence.plan(inv, p.get("appareil"), accepter), empreinte=_empreinte(inv))
    raise Erreur("USAGE", f"Calcul inconnu : {nom}.")


def _contenu_base64(valeur):
    try:
        contenu = base64.b64decode(str(valeur or ""), validate=True)
    except (binascii.Error, ValueError):
        raise Erreur("FICHIERS_INVALIDES", "Le fichier transmis n'est pas un classeur valide.")
    if not contenu:
        raise Erreur("FICHIERS_INVALIDES", "Le fichier transmis est vide.")
    return contenu


def _lignes(p):
    """Les lignes d'une liste : déjà découpées (tableau) ou texte collé."""
    if isinstance(p.get("lignes"), list):
        return p["lignes"]
    return placement.tableau(str(p.get("texte") or ""))


def _fiches(p, cle):
    """Une liste d'objets JSON ; toute autre forme est refusée."""
    liste = p.get(cle) or []
    if not isinstance(liste, list) or not all(isinstance(x, dict) for x in liste):
        raise Erreur("USAGE", f"« {cle} » doit être une liste d'objets.")
    return liste


def consultation(dossier, unite="C"):
    """Le PDF de consultation, recréé à la demande (sans rien écrire dans le dossier)."""
    _lot, r = lecture_rapide.consulter(dossier)
    from . import pdf
    return pdf.nom_fichier(r.apres), pdf.consultation(r.apres, unite=unite), "application/pdf"


def _journal(dossier):
    """Le journal, gestes notés compris."""
    return stockage.lire_journal(dossier) + attente.lignes(dossier)


def exporter(dossier, format_, portee):
    if format_ == "archive":
        attente.vider(dossier)      # elle emporte les classeurs eux-mêmes
    _lot, r = lecture_rapide.consulter(dossier)
    if format_ == "archive":
        return export.archive(_lot)
    if format_ == "stats":
        nom = export.nom_fichier("statistiques", "xlsx")
        corps = statistiques.en_excel(r.apres, _journal(dossier))
        return nom, corps, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return export.exporter(r.apres, format_, **portee)


def etat(dossier, annulation=None):
    """Photographie complète de l'inventaire pour l'affichage. Ne modifie rien."""
    lot, r = lecture_rapide.consulter(dossier)
    return dict(_photographie(lot, r), verrou=stockage.lire_verrou(dossier),
                annulation=annulation or dict(annuler=False, retablir=False, annuler_description="",
                                              retablir_description=""),
                excel_ouvert=stockage.marques_excel(lot.chemins))


def _photographie(lot, r):
    """Ce que montre l'interface, d'après un lot et son rapprochement, sans rien lire sur le disque."""
    with r.apres.fige():
        return _photographier(lot, r)


def _photographier(lot, r):
    inv = r.apres
    photo = r.prendre_photo()
    L = inv.langue

    appareils = [rendu_appareil(inv, a) for a in inv.appareils]
    alertes = []
    for a in appareils:
        if a["places"] and a["boites"] / a["places"] > 0.9:
            alertes.append(dict(type="appareil_plein", appareil=a["id"], nom=a["nom"]))

    presents = Counter(t.boite for t in inv.tubes if t.statut in metier.STATUTS_PRESENTS)
    a_la_corbeille = Counter(t.boite for t in inv.tubes if t.statut == "corbeille")
    boites, places = {}, {}
    for b in inv.boites:
        g = inv.g_boite(b.gabarit)
        principal = inv.tag_principal(b, "Personne" if L == "fr" else "Person")
        # Les boîtes de même modèle et de mêmes règles ont les mêmes positions : une seule liste pour toutes.
        meme = (b.gabarit, metier.regles_position(inv, b))
        if meme not in places:
            places[meme] = [dict(ligne=l, colonne=c, texte=metier.texte_position(inv, b.gabarit, l, c, b))
                            for l, c in metier.positions_boite(inv, b)]
        positions = places[meme]
        emprunt = metier.emprunt_actif(inv, b.id)
        if positions and presents[b.id] / len(positions) > 0.9:
            alertes.append(dict(type="boite_pleine", boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b)))
        if not principal:
            alertes.append(dict(type="sans_proprietaire", boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b)))
        if b.stock_min and presents[b.id] <= b.stock_min:      # même règle que statistiques.stocks
            alertes.append(dict(type="stock_bas", boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), reste=presents[b.id], seuil=b.stock_min))
        boites[b.id] = dict(
            id=b.id, appareil=b.appareil, adresse=metier.adresse(inv, b), contenu=b.contenu, tags=list(b.tags),
            tags_herites=inv.tags_herites_boite(b), couleur=b.couleur or (principal.couleur if principal else None),
            heriter_tags=b.heriter_tags, notation_positions=b.notation_positions,
            ordre_remplissage=b.ordre_remplissage, sauter_i=b.sauter_i,
            remarques=b.remarques, precieuse=b.etat == "precieuse",
            verifiee_le=b.verifiee_le.isoformat() if b.verifiee_le else "", verifiee_par=b.verifiee_par, constat=b.constat,
            stock_min=b.stock_min or 0, code=b.code, garder_jusqu_au=b.garder_jusqu_au.isoformat() if isinstance(b.garder_jusqu_au, date) else "",
            risque="" if b.risque == "aucun" else schema.valeur("risque", b.risque, L),
            empruntee=bool(emprunt), emprunteur=emprunt.get("emprunteur", "") if emprunt else "",
            remplissage=inv.remplissage(b, presents[b.id]), genre=g["genre"], gabarit=b.gabarit,
            capacite=g["capacite"], lignes=g["lignes"], colonnes=g["colonnes"],
            horizontal=(g["genre"] == "libre" and g["capacite"] == 4 and
                        bool({"TT04", "TT05"} & set(g.get("types", [])))),
            # Boîte réservée aux lames de microscope : dessinée en fentes, pas en trous à tubes.
            lames=bool(g.get("types")) and set(g["types"]) <= {"TT08"},
            # Boîte à Falcon debout : « 15 » ou « 50 », dessinée avec un couvercle haut transparent.
            falcon=("15" if set(g.get("types") or []) == {"TT04"} else
                    "50" if set(g.get("types") or []) == {"TT05"} else "") if g["genre"] == "grille" else
                   # Ancien format compartimenté pour tubes de 15 et 50 mL : même dessin que la boîte à Falcon.
                   "50" if g["genre"] == "compartiments" and {"TT04", "TT05"} <= set(g.get("types") or []) else "",
            # Sac ou sachet : dessiné comme un vrai sac plastique, son contenu se lit dans le tableau.
            sachet=b.gabarit == "GB12",
            # Plaque de culture (6 à 384 puits, deep-well) : dessinée en plaque à puits, pas en boîte à tubes.
            # Falcon de 50 mL qui contient des microtubes de 0,5 mL : s'ouvre et les fait flotter.
            falcon_contenant=b.gabarit == "GBF50",
            plaque=("deep" if b.gabarit == "GB25" else "oui")
            if b.gabarit in ("GB06", "GB19", "GB20", "GB21", "GB22", "GB23", "GB24", "GB25") else "",
            positions=positions,
            groupes_positions=[{**x, "positions": list(x["positions"])} for x in b.groupes_positions],
            photo_disponible=bool(b.photo or b.photo_sha256))

    tubes = {}
    tags_tubes_par_boite = _tags_tubes_herites_par_boite(inv)
    echeances, a_jeter, ici = garde.Echeances(inv), Counter(), {b.id: b for b in inv.boites}
    aujourdhui = date.today()
    for t in inv.tubes:
        if t.boite not in boites:
            continue
        p = photo["tubes"][t.id]
        peremption_brute = t.champs.get("date_peremption", "")
        peremption = jour(peremption_brute)
        date_peremption = peremption if isinstance(peremption, date) else None
        etat_peremption = ("perime" if date_peremption and date_peremption < date.today() else
                           "bientot" if date_peremption and (date_peremption - date.today()).days <= 30 else "")
        if etat_peremption and t.statut in metier.STATUTS_PRESENTS:
            alertes.append(dict(type="peremption", tube=t.id, nom=t.nom,
                                date=date_peremption.isoformat(), etat=etat_peremption))
        tubes[t.id] = dict(id=t.id, boite=t.boite, nom=t.nom, type=t.type_echantillon,
                           type_tube=t.type_tube, statut=t.statut,
                           position=p["position"], adresse=p["adresse"], tags=list(t.tags),
                           tags_herites=tags_tubes_par_boite.get(t.boite, []) if t.heriter_tags else [], notes=t.notes,
                           heriter_tags=t.heriter_tags,
                           ligne=t.ligne, colonne=t.colonne, bouchon=t.bouchon or "",
                           quantite=t.quantite, issu_de=t.issu_de, provenance=t.provenance,
                           groupe=t.groupe, lien=t.lien, lien_b414=t.lien_b414, lien_cle=t.lien_cle,
                           precieux=bool(t.precieux),
                           risque="" if t.risque == "aucun" else schema.valeur("risque", t.risque, L),
                           cycles=t.cycles or 0,
                           congele=t.date_congelation.isoformat() if hasattr(t.date_congelation, "isoformat")
                           else (t.date_congelation or ""),
                           peremption=date_peremption.isoformat() if date_peremption else str(peremption_brute or ""),
                           alerte_peremption=etat_peremption,
                           champs={k: str(v) for k, v in t.champs.items()}, variables_modele=list(t.variables_modele), code=t.code)
        fin, selon = echeances.tube(t, ici[t.boite])
        if fin:      # absent quand personne ne s'en sert : un grand inventaire n'en porte pas le poids
            tubes[t.id].update(garde_fin=fin.isoformat(), garde_selon=selon)
            if fin < aujourdhui and t.statut in metier.STATUTS_PRESENTS:
                a_jeter[t.boite] += 1
    for b in inv.boites:
        vide_a_jeter = not presents[b.id] and isinstance(b.garder_jusqu_au, date) and b.garder_jusqu_au < aujourdhui
        if a_jeter[b.id] or vide_a_jeter:
            alertes.append(dict(type="a_eliminer", boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), tubes=a_jeter[b.id],
                                entiere=a_jeter[b.id] == presents[b.id]))

    corbeille = {}
    for l in lot.corbeille:
        if l.get("donnees"):
            try:
                donnees_corbeille = json.loads(texte(l.get("donnees")) or "{}")
            except json.JSONDecodeError:
                donnees_corbeille = {}
            if not isinstance(donnees_corbeille, dict):
                donnees_corbeille = {}
            type_brut = texte(l.get("type_objet")).casefold()
            type_objet = "boite" if type_brut in ("boîte", "boite", "box") else type_brut
            boite_data = donnees_corbeille.get("boite")
            boite_id = texte(boite_data.get("id")) if isinstance(boite_data, dict) else ""
            boite_id = boite_id or texte(l.get("objet"))
            corbeille[texte(l.get("objet"))] = dict(
                id=texte(l.get("objet")), nom=texte(l.get("nom")), origine=texte(l.get("origine")),
                type_objet=type_objet,
                tubes=a_la_corbeille[boite_id] if type_objet == "boite" else 0)

    emprunts = []
    aujourd_hui = date.today()
    tubes_par_id, boites_par_id = {t.id: t for t in inv.tubes}, {b.id: b for b in inv.boites}
    for e in inv.emprunts:
        t, b = tubes_par_id.get(e["objet"]), boites_par_id.get(e["objet"])
        objet = t or b
        en_place = t is not None and t.boite in boites_par_id   # sa boîte peut être à la corbeille
        adresse = (inv.adresse_tube(t) if en_place else metier.adresse(inv, b) if b
                   else e.get("adresse_origine") or e["objet"])
        retour_prevu = e.get("retour_prevu")
        date_retour = retour_prevu if isinstance(retour_prevu, date) else None
        if hasattr(retour_prevu, "isoformat"):
            retour_prevu = retour_prevu.isoformat()
        rendu_le = e.get("rendu_le")
        if hasattr(rendu_le, "isoformat"):
            rendu_le = rendu_le.isoformat()
        emprunts.append(dict(
            id=e["id"], objet=e["objet"], adresse=adresse, nom=e.get("nom") or getattr(objet, "nom", getattr(objet, "contenu", "")),
            emprunteur=e.get("emprunteur", ""), sorti_le=str(e.get("sorti_le") or ""), retour_prevu=retour_prevu or "",
            rendu_le=rendu_le or "", remarques=e.get("remarques", ""), actif=not bool(e.get("rendu_le")),
            adresse_origine=e.get("adresse_origine") or adresse,
            boite_origine=e.get("boite_origine") or (t.boite if t else ""),
            position_origine=e.get("position_origine") or (inv.position_texte(t) if en_place else ""),
            retard=bool(not e.get("rendu_le") and date_retour and date_retour < aujourd_hui)))

    i = 0 if L == "fr" else 1
    demandes = mouvements.en_attente(lot)
    config = configuration(inv)
    compteurs_tags = {t["nom"]: t["compteurs"] for t in config["tags"]}
    palette = {c[i]: c[2] for c in (r.apres.palettes or catalogue.PALETTES)["Bouchons"]}
    proposes = {**palette,
                **{t["bouchon"]: t["bouchon"] for t in tubes.values() if catalogue.couleur_libre(t["bouchon"])}}
    return dict(
        nom=inv.nom, revision=lot.revision, appareils=appareils, boites=boites, tubes=tubes,
        objets_poses=objets_poses.photo(inv), catalogue_objets=objets_poses.catalogue(inv),
        plateaux_objets=objets_poses.plateaux(inv),
        tags=[dict(nom=t.nom, categorie=t.categorie, couleur=t.couleur,
                   compteurs=compteurs_tags.get(t.nom, {})) for t in inv.tags if t.etat == "actif"],
        types=[ty["nom"] for ty in inv.types] or [ty[0][i] for ty in catalogue.TYPES_ECHANTILLONS],
        configuration=config,
        alertes=alertes,
        emprunts=emprunts,
        entretiens=entretien.presenter(inv),
        # Une couleur se reconnaît dans les deux langues, mais ne se propose que dans celle des classeurs.
        # Les couleurs libres déjà employées s'affichent, sans rejoindre celles qu'on propose : la palette grossirait sans fin.
        bouchons={**proposes, **{n: c for n, c in catalogue.teintes_bouchons(r.apres.palettes).items() if n not in proposes}},
        bouchons_proposes=list(palette),
        corbeille=list(corbeille.values()),
        mouvements=[m for m in demandes if m["action"] != "ranger"],
        salle_attente=[m for m in demandes if m["action"] == "ranger"],
        conflits=r.conflits, changements=r.changements,
        colonnes_a_verifier=any(g.get("colonnes_inconnues") for g in lot.grilles),
        avertissements=r.avertissements)


def photo_boite(dossier, ident):
    """Renvoie uniquement la photo demandée ; elle n'alourdit pas l'état général de l'inventaire."""
    ident = str(ident or "").strip()
    lot, r = lecture_rapide.consulter(dossier)
    if not ident or not any(b.id == ident for b in r.apres.boites):
        raise Erreur("USAGE", "Cette boîte n'existe plus dans l'inventaire.")
    return dict(photo=lot.photos_boites.get(ident, ""), revision=lot.revision)


def plan_boite_a4(dossier, ident):
    """Aperçu HTML autonome et imprimable du plan d'une boîte ou d'un portoir au format A4."""
    _lot, r = lecture_rapide.consulter(dossier)
    ident = str(ident or "").strip()
    boite = (next((o for o in r.apres.objets_poses if o.id == ident), None)
             or metier.trouver_boite(r.apres, ident))
    return pdf.html_plan_boite_a4(r.apres, boite)


def photo_appareil(dossier, ident):
    """Renvoie la photo de l'appareil demandée, sans alourdir l'état général."""
    ident = str(ident or "").strip()
    lot, r = lecture_rapide.consulter(dossier)
    if not ident or not any(a.id == ident for a in r.apres.appareils):
        raise Erreur("USAGE", "Cet appareil n'existe plus dans l'inventaire.")
    photo = lot.photos_appareils.get(ident, "")     # tout juste choisie, la nouvelle n'est peut-être pas encore écrite
    return dict(photo=photo, version=metier.empreinte_photo(photo)[:12], revision=lot.revision)


def chercher(dossier, q, mode="et", sauf=(), inclure_anciens=False):
    lu = lecture_rapide.consulter(dossier)
    return _chercher(lu[1].apres, q, mode, sauf, inclure_anciens, lecture_rapide.memoire_de(lu))


def chercher_prevu(dossier, q, mode, inclure_anciens, auteur, lu, precedentes):
    """La même recherche pendant que des gestes s'enregistrent : ils comptent déjà (voir enchainement.py)."""
    if not precedentes:
        return _chercher(lu[1].apres, q, mode, (), inclure_anciens)
    trouve = {}
    application.prevoir(dossier, lu, precedentes[:-1], precedentes[-1], auteur,
                        lambda _lot, r: trouve.update(_chercher(r.apres, q, mode, (), inclure_anciens)) or {})
    return trouve or None       # None : ce geste ne se prévoit pas, la recherche attendra son tour


def _chercher(inv, q, mode, sauf, inclure_anciens, memoire=None):
    boites, tubes = recherche.chercher(inv, q, mode=mode, sauf=sauf,
                                       inclure_anciens=bool(inclure_anciens), memoire=memoire)
    par_id = {t.id: t.boite for t in inv.tubes}
    for t in tubes:
        t["boite"] = par_id[t["id"]]
    return deepcopy(dict(boites=boites, tubes=tubes, objets_poses=recherche.chercher_objets(inv, q, mode, sauf)))


def _gabarit_boite_demande(inv, p):
    """Résout le format et son éventuelle sauvegarde dans la même opération."""
    if p.get("gabarit") == "GBF50":
        raise Erreur("USAGE", "Placez le Falcon dans une boîte.")
    format_ = p.get("format")
    if format_:
        if not isinstance(format_, dict):
            raise Erreur("USAGE", "Le format de boîte est invalide.")
        if format_.get("modele"):
            return gabarits.enregistrer_gabarit_boite(inv, {
                **format_, "nom_fr": format_["modele"], "nom_en": format_["modele"],
                "types": [p["type_tube"]] if p.get("type_tube") else [],
            })["id"]
        if format_.get("portoir"):
            return gabarits.gabarit_parametrage_boite(inv, "GB16", format_.get("lignes"), format_.get("colonnes"),
                                                      types=[p["type_tube"]] if p.get("type_tube") else None)
        ident = gabarits.gabarit_sur_mesure(inv, format_)
    else:
        ident = p.get("gabarit")
    if p.get("type_tube"):
        if not ident:
            raise Erreur("USAGE", "Choisissez un format de boîte.")
        return gabarits.gabarit_parametrage_boite(inv, ident, types=[p["type_tube"]])
    return ident


def _verifier_modele(existant, demande):
    if existant and "attendu" in demande and demande["attendu"] != existant:
        raise Erreur("SOURCE_MODIFIEE", "Ce modèle a été modifié entre-temps.",
                     [dict(modele=existant["id"], actuel=existant)])


def _noms(valeur):
    """Un nom par ligne, ou une liste de noms (une IA envoie volontiers une liste)."""
    return [str(x) for x in valeur] if isinstance(valeur, (list, tuple)) else str(valeur or "").splitlines()


_RENVOI = re.compile(r"\$(\d+)(?:\.(\d+))?")


def _identifiant(resultat, rang=None):
    """L'identifiant de ce qu'une étape vient de faire ; d'une liste, le premier, ou celui de ce rang (1, 2…)."""
    if isinstance(resultat, (list, tuple)):
        rang = int(rang or 1)
        if not 1 <= rang <= len(resultat):
            raise Erreur("USAGE", "Cette étape n'a pas donné autant de résultats.")
        return _identifiant(resultat[rang - 1])
    if isinstance(resultat, dict):
        resultat = resultat.get("id")
    return getattr(resultat, "id", resultat)


def _renvoyer(valeur, resultats):
    """« $1 » vaut le résultat de l'étape 1 ; « $2.3 », le troisième de l'étape 2 ; aussi au début d'une adresse."""
    if isinstance(valeur, dict):
        return {k: _renvoyer(v, resultats) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [_renvoyer(v, resultats) for v in valeur]
    trouve = _RENVOI.fullmatch(valeur) if isinstance(valeur, str) else None
    if not trouve:
        return valeur
    n = int(trouve[1])
    if not 1 <= n <= len(resultats):
        raise Erreur("USAGE", f"« {valeur} » renvoie à une étape qui n'est pas encore faite.")
    return _identifiant(resultats[n - 1], trouve[2])


def _enchainer(etapes, dossier):
    """Plusieurs actions en un seul enregistrement : toutes, ou aucune si l'une échoue."""
    if not isinstance(etapes, list) or not 1 <= len(etapes) <= 500:
        raise Erreur("USAGE", "actions : une liste de 1 à 500 étapes {action, parametres}.")
    for n, e in enumerate(etapes, 1):
        if not isinstance(e, dict) or not isinstance(e.get("parametres") or {}, dict):
            raise Erreur("USAGE", f"Étape {n} : attendu {{action, parametres}}.")
        if e.get("action") in SEULES or e.get("action") == "enchainer":
            raise Erreur("USAGE", f"Étape {n} : « {e.get('action')} » se fait à part.")

    def faire(c):
        resultats = []
        for n, e in enumerate(etapes, 1):
            try:
                resultats.append(_operation(str(e.get("action")), _renvoyer(e.get("parametres") or {}, resultats), dossier=dossier)(c))
            except Erreur as x:
                raise Erreur(x.code, f"Étape {n} ({e.get('action')}) : {x.message}", x.details)
        return resultats
    return faire


def _operation(nom, p, dossier=None):
    p = _parametres(p)
    if nom == "enchainer":
        return _enchainer(p.get("actions"), dossier)
    if nom == "enregistrer_variable":
        return lambda c: variables.enregistrer(c.inv, p)
    if nom == "fusionner_variables":
        return lambda c: variables.fusionner(c.inv, p.get("garder"), p.get("absorber"))
    if nom in ("enregistrer_modele_tubes", "supprimer_modele_tubes"):
        def modele_tubes(c):
            from .metier import nouvel_id
            modeles = c.inv.modeles_tubes
            ident = str(p.get("id") or "")
            existant = next((m for m in modeles if m["id"] == ident), None)
            if ident and not existant:
                raise Erreur("INTROUVABLE", "Modèle introuvable.")
            _verifier_modele(existant, p)
            if nom == "supprimer_modele_tubes":
                if not existant:
                    raise Erreur("INTROUVABLE", "Modèle introuvable.")
                modeles.remove(existant)
                fournisseurs.oublier(c.inv, "modele", ident)
                return ident
            titre = str(p.get("nom") or "").strip()
            cols = p.get("colonnes") or []
            if not titre or len(titre) > 80 or any(variables.normaliser(m["nom"]) == variables.normaliser(titre)
                  and m is not existant for m in modeles):
                raise Erreur("USAGE", "Le nom du modèle est vide ou déjà utilisé.")
            disponibles = set(variables.bibliotheque(c.inv)) | {"nom"}
            if not isinstance(cols, list) or not cols or cols[0] != "nom" or len(cols) > 64 or len(set(cols)) != len(cols) or not set(cols) <= disponibles:
                raise Erreur("USAGE", "Les colonnes du modèle sont invalides.")
            ident = ident or nouvel_id("MT", [m["id"] for m in modeles])
            valeur = dict(id=ident, nom=titre, colonnes=cols, ordre=cols, definitions=[])
            if existant:
                modeles[modeles.index(existant)] = valeur
            else:
                modeles.append(valeur)
            return ident
        return modele_tubes
    def avec_lien(genre, creer):
        """Un modèle créé avec le lien de son fournisseur, en une seule écriture."""
        def faire(c):
            ident = creer(c)
            if "lien" in p:
                fournisseurs.modifier(c.inv, f"{genre}:{ident}", p["lien"])
            return ident
        return faire
    if nom == "modifier_lien_fournisseur":
        return lambda c: fournisseurs.modifier(c.inv, p.get("quoi"), p.get("lien"))
    if nom == "enregistrer_type_objet":
        return avec_lien("objet", lambda c: objets_poses.enregistrer_type(c.inv, p))
    if nom == "supprimer_type_objet":
        return lambda c: c.supprimer_type_objet(p.get("id"), p.get("avec_objets") is True)
    if nom == "modifier_objet_pose":
        return lambda c: objets_poses.modifier(c.inv, p)
    if nom == "retirer_objet_pose":
        return lambda c: c.retirer_objet_pose(p.get("id"), p.get("avec_dessus") is not False)
    if nom in ("ajouter_objet_pose", "deplacer_objet_pose"):
        return lambda c: (objets_poses.ajouter(c.inv, p) if nom == "ajouter_objet_pose"
                          else objets_poses.deplacer(c.inv, p))
    def liste(cle):
        v = p.get(cle)
        return None if v is None else [x.strip() for x in (map(str, v) if isinstance(v, (list, tuple)) else str(v).split(",")) if x.strip()]

    def exiger(cle):
        v = str(p.get(cle) or "").strip()
        if not v:
            raise Erreur("USAGE", f"Champ « {cle} » manquant.")
        return v

    if nom == "synchroniser":
        return None
    if nom == "ajouter_attente":
        elements = p.get("elements")
        if not isinstance(elements, list):
            elements = [dict(contenu=p.get("contenu"), tags=p.get("tags", ""), origine=p.get("origine", "IA"))]
        return lambda c: mouvements.ajouter_attentes(c, elements, str(p.get("origine") or "IA"))
    if nom == "importer_donnees":
        parametres = dict(p)
        parametres["contenu"] = _contenu_base64(p.get("contenu")) if p.get("contenu") else b""
        if p.get("fichiers"):
            parametres["fichiers"] = [dict(nom=str(x.get("nom") or ""),
                                            contenu=_contenu_base64(x.get("contenu")))
                                      for x in p["fichiers"] if isinstance(x, dict)]
        return lambda c: importation.appliquer(c, parametres)
    if nom == "importer_gabarits":
        contenu = _contenu_base64(p.get("contenu"))
        bibliotheque = gabarits.lire(contenu)
        def importer_gabarits(ctx):
            ctx.signature_details.append(dict(gabarits=hashlib.sha256(contenu).hexdigest()))
            return gabarits.appliquer(ctx.inv, bibliotheque)
        return importer_gabarits
    if nom == "placer_attente":
        return lambda c: mouvements.placer_attente(c, p.get("ligne"), p.get("id"), p.get("vers"))
    if nom == "ajouter_boite_attente":
        def ajouter_boite_attente(c):
            gabarit = _gabarit_boite_demande(c.inv, p)
            return mouvements.placer_attente(c, p.get("ligne"), p.get("id"), p.get("vers"),
                                             p.get("contenu"), p.get("tags"), p.get("risque"), gabarit)
        return ajouter_boite_attente
    if nom == "retirer_attente":
        return lambda c: mouvements.retirer_attente(c, p.get("ligne"), p.get("id"))
    if nom == "ranger":
        def ranger(c):
            gabarit = _gabarit_boite_demande(c.inv, p)
            return metier.ranger(c.inv, exiger("contenu"), exiger("ou"), liste("tags") or [],
                                 c.ids_pris(), risque=str(p.get("risque") or "aucun"),
                                 gabarit=gabarit, empiler=p.get("empiler") is True).id
        return ranger
    if nom == "deplacer":
        return lambda c: metier.deplacer(c.inv, exiger("boite"), exiger("vers"), bool(p.get("echanger")),
                                         empiler=p.get("empiler") is True,
                                         avec_dessus=p.get("avec_dessus") is True).id
    if nom == "transfert_urgence":
        def transfert_urgence(c):
            if not p.get("empreinte") or p["empreinte"] != _empreinte(c.inv):
                raise Erreur("SOURCE_MODIFIEE", "L'inventaire a changé depuis la préparation du plan d'urgence. Recalculez-le.")
            deplacements = p.get("deplacements")
            if not isinstance(deplacements, list) or not deplacements:
                raise Erreur("USAGE", "Le plan d'urgence ne contient aucun transfert.")
            deplaces = []
            for d in deplacements:
                if not isinstance(d, dict) or not d.get("boite") or not d.get("vers"):
                    raise Erreur("USAGE", "Un transfert du plan d'urgence est incomplet.")
                deplaces.append(metier.deplacer(c.inv, str(d["boite"]), str(d["vers"])).id)
            return deplaces
        return transfert_urgence
    if nom == "traiter_revue_annuelle":
        contenu = _contenu_base64(p.get("contenu"))
        return lambda c: revue.appliquer(c, contenu, p.get("proprietaire"))
    if nom == "trier_boite":
        def trier_boite(c):
            empreinte = str(p.get("empreinte") or "")
            if not empreinte or empreinte != tri.empreinte(c.inv):
                raise Erreur("SOURCE_MODIFIEE", "L'inventaire a changé depuis l'aperçu du tri. Recalculez-le.")
            plan = tri.calculer(c.inv, str(p.get("boite") or ""), str(p.get("critere") or "nom"),
                                bool(p.get("compacter")), bool(p.get("garder_groupes")))
            if not plan["mouvements"]:
                return []
            return metier.modifier_tubes(c.inv, plan["modifications"])
        return trier_boite
    if nom == "modifier":
        return lambda c: metier.modifier(c.inv, exiger("boite"), p.get("contenu"),
                                         remarques=p.get("remarques"), risque=p.get("risque"),
                                         tags=liste("tags"), couleur=p.get("couleur"),
                                         heriter_tags=p.get("heriter_tags"),
                                         notation_positions=p.get("notation_positions"),
                                         ordre_remplissage=p.get("ordre_remplissage"),
                                         sauter_i=p.get("sauter_i"), stock_min=p.get("stock_min"), code=p.get("code"),
                                         garder_jusqu_au=p.get("garder_jusqu_au")).id
    if nom == "parametrer_boite":
        def parametrer_boite(c):
            ident = exiger("boite")
            boite = metier.trouver_boite(c.inv, ident)
            gabarit = gabarits.gabarit_parametrage_boite(c.inv, p.get("gabarit") or boite.gabarit,
                                                          p.get("lignes"), p.get("colonnes"), p.get("types"))
            if gabarit != boite.gabarit:
                empreinte = exiger("empreinte")
                metier.changer_format_boite(c.inv, ident, gabarit, empreinte)
            return metier.modifier(c.inv, ident, exiger("contenu"),
                                   remarques=p.get("remarques"), risque=p.get("risque"),
                                   tags=liste("tags"), couleur=p.get("couleur"),
                                   heriter_tags=p.get("heriter_tags"),
                                   notation_positions=p.get("notation_positions"),
                                   ordre_remplissage=p.get("ordre_remplissage"),
                                   sauter_i=p.get("sauter_i")).id
        return parametrer_boite
    if nom == "changer_format_boite":
        return lambda c: metier.changer_format_boite(c.inv, exiger("boite"), exiger("gabarit"),
                                                     str(p.get("empreinte") or "")).id
    if nom == "dupliquer_boites":
        return lambda c: [b.id for b in metier.dupliquer_boites(
            c.inv, exiger("boite"), p.get("nombre"), p.get("nom"), c.ids_pris(), str(p.get("empreinte") or ""),
            p.get("destinations"), p.get("noms"))]
    if nom == "enregistrer_vue_colonnes_boite":
        def enregistrer_vue(c):
            nom_vue = str(p.get("nom") or "").strip()
            colonnes = p.get("colonnes")
            ordre = p.get("ordre")
            definitions = p.get("definitions") or []
            if not nom_vue or len(nom_vue) > 80:
                raise Erreur("USAGE", "Donnez un nom de 1 à 80 caractères à la vue.")
            if (not isinstance(colonnes, list) or not isinstance(ordre, list)
                    or any(not isinstance(x, str) or not x or len(x) > 100 for x in colonnes + ordre)
                    or len(colonnes) > 64 or len(ordre) > 64
                    or len(set(colonnes)) != len(colonnes) or len(set(ordre)) != len(ordre)
                    or "nom" not in colonnes or "nom" not in ordre
                    or not set(ordre).issubset(colonnes)):
                raise Erreur("USAGE", "La vue doit conserver la colonne Nom et un ordre valide.")
            if (not isinstance(definitions, list) or len(definitions) > 32
                    or any(not isinstance(d, dict) or not isinstance(d.get("key"), str)
                           or not isinstance(d.get("label"), str) or not d["key"]
                           or not d["label"].strip() or len(d["key"]) > 80 or len(d["label"]) > 80
                           for d in definitions)):
                raise Erreur("USAGE", "Les colonnes personnelles de la vue sont invalides.")
            vue_id = str(p.get("id") or "").strip()
            existante = next((v for v in c.inv.vues_colonnes_boites if v.get("id") == vue_id), None)
            if vue_id and not existante:
                raise Erreur("INTROUVABLE", "Cette vue de colonnes n'existe plus.")
            _verifier_modele(existante, p)
            if not vue_id:
                identifiants = [v.get("id", "") for v in c.inv.vues_colonnes_boites]
                vue_id = metier.nouvel_id("VC", identifiants)
            if any(v is not existante and metier.normaliser(v.get("nom")) == metier.normaliser(nom_vue)
                   for v in c.inv.vues_colonnes_boites):
                raise Erreur("USAGE", "Une vue porte déjà ce nom.")
            valeur = dict(id=vue_id, nom=nom_vue, colonnes=list(colonnes), ordre=list(ordre),
                          definitions=[dict(key=d["key"], label=d["label"].strip(),
                                            **({"numerique": True} if d.get("numerique") is True else {})) for d in definitions])
            if existante:
                c.inv.vues_colonnes_boites[c.inv.vues_colonnes_boites.index(existante)] = valeur
            else:
                c.inv.vues_colonnes_boites.append(valeur)
            c.signature_details.append(dict(vue_colonnes_boite=vue_id, nom=nom_vue))
            return vue_id
        return enregistrer_vue
    if nom == "supprimer_vue_colonnes_boite":
        def supprimer_vue(c):
            ident = exiger("id")
            vues = c.inv.vues_colonnes_boites
            vue = next((v for v in vues if v.get("id") == ident), None)
            if not vue:
                raise Erreur("INTROUVABLE", "Cette vue de colonnes n'existe plus.")
            _verifier_modele(vue, p)
            vues.remove(vue)
            c.signature_details.append(dict(vue_colonnes_boite_supprimee=ident))
            return ident
        return supprimer_vue
    if nom == "modifier_photo_boite":
        def modifier_photo_boite(c):
            boite = metier.modifier_photo_boite(c.inv, exiger("boite"), p.get("photo"))
            c.signature_details.append(dict(photo_boite=boite.id, sha256=boite.photo_sha256))
            return boite.id
        return modifier_photo_boite
    if nom == "modifier_photo_appareil":
        def modifier_photo_appareil(c):
            appareil = structure.trouver_appareil(c.inv, exiger("appareil"))
            photo, porte = p.get("photo"), p.get("porte")
            if photo is None and porte is None:
                raise Erreur("USAGE", "Fournissez une image ou une valeur vide pour retirer la photo.")
            if porte is not None:
                sortes = [m[1] if (m := PLACE_FACADE.fullmatch(x)) and (m[2] is None or float(m[2]) <= 100 and float(m[3]) <= 100
                                                                        and 3 <= float(m[4]) <= 400) else "" for x in str(porte).split("|")]
                if porte and (not all(sortes) or len(set(sortes)) != len(sortes)):
                    raise Erreur("USAGE", "La façade de l'appareil est illisible.")
                appareil.decor_porte = str(porte)
            if photo is None:
                return appareil.id
            if not photo:
                appareil.decor_porte = "|".join(x for x in appareil.decor_porte.split("|") if not x.startswith("photo:"))
            appareil.photo = metier.valider_photo(photo)
            appareil.photo_sha256 = metier.empreinte_photo(appareil.photo)
            c.signature_details.append(dict(photo_appareil=appareil.id, sha256=appareil.photo_sha256))
            return appareil.id
        return modifier_photo_appareil
    if nom == "creer_groupe_positions":
        return lambda c: groupes_positions.creer(c.inv, exiger("boite"), p.get("positions"),
                                                  exiger("titre"), p.get("couleur"))
    if nom == "ajouter_positions_groupe":
        return lambda c: groupes_positions.ajouter_positions(
            c.inv, exiger("boite"), exiger("groupe"), p.get("positions"))
    if nom == "modifier_groupe_positions":
        return lambda c: groupes_positions.modifier(c.inv, exiger("boite"), exiger("groupe"),
                                                     p.get("titre"), p.get("couleur"))
    if nom == "supprimer_groupe_positions":
        return lambda c: groupes_positions.supprimer(c.inv, exiger("boite"), exiger("groupe"))
    if nom == "retirer_position_groupe":
        return lambda c: groupes_positions.retirer_une_position(
            c.inv, exiger("boite"), exiger("groupe"), exiger("position"))
    if nom == "affecter_tube_groupe":
        return lambda c: groupes_positions.affecter_tube(c.inv, exiger("tube"), p.get("groupe") or "")
    if nom == "retirer":
        return lambda c: c.retirer(exiger("boite")).id
    if nom == "restaurer":
        return lambda c: c.restaurer(exiger("id"), p.get("vers") or None, p.get("type_objet") or None).id
    if nom == "supprimer_definitivement":
        return lambda c: c.supprimer_definitivement(exiger("type_objet"), exiger("objet"))
    if nom == "vider_corbeille":
        return lambda c: c.vider_corbeille()
    if nom == "restaurer_historique":
        if dossier is None:
            raise Erreur("USAGE", "Le dossier de l'inventaire est requis pour une restauration historique.")
        sauvegarde = exiger("sauvegarde")
        source_hash = str(p.get("empreinte") or "")
        mode = "tout" if p.get("tout") else str(p.get("type_objet") or "")
        ident_objet = str(p.get("objet") or "").strip()
        if mode not in ("tout", "boite", "tube"):
            raise Erreur("USAGE", "Choisissez une restauration d'objet (boîte ou tube) ou de tout l'inventaire.")
        if mode != "tout" and not ident_objet:
            raise Erreur("USAGE", "Identifiant de l'objet manquant.")

        def restaurer_historique(c):
            lot_historique = historique.lire(dossier, sauvegarde, source_hash or None)
            from .numerotation import convertir_source
            convertir_source(lot_historique)
            ancien, courant = lot_historique.inv, c.inv
            if ancien.id != courant.id:
                raise Erreur("FICHIERS_INVALIDES", "Cette sauvegarde appartient à un autre inventaire.")
            if metier.differences(metier.photo(c.lot.inv), metier.photo(c.inv)):
                raise Erreur("SOURCE_MODIFIEE", "Des changements Excel attendent d'être intégrés. Synchronisez-les, puis recommencez.")
            if mode == "tout":
                ids_boites_historique = {b.id for b in ancien.boites}
                for b in list(courant.boites):
                    if b.id not in ids_boites_historique:
                        if metier.emprunt_actif(courant, b.id):
                            raise Erreur("USAGE", f"La boîte {b.id} a un emprunt en cours. Enregistrez son retour avant la restauration.")
                        metier.retirer(courant, b.id)
                ids_tubes_historique = {t.id for t in ancien.tubes}
                tubes_posterieurs = [deepcopy(t) for t in courant.tubes if t.id not in ids_tubes_historique]
                if any(metier.emprunt_actif(courant, t.id) for t in tubes_posterieurs):
                    raise Erreur("USAGE", "Un tube apparu après cette sauvegarde a un emprunt en cours. Enregistrez son retour avant la restauration.")
                restaure = deepcopy(ancien)
                for tube in tubes_posterieurs:
                    tube.statut = "corbeille"
                    restaure.tubes.append(tube)
                courant.__dict__.clear()
                courant.__dict__.update(restaure.__dict__)
                c.remplacer_corbeille = deepcopy(lot_historique.corbeille)
                c.remplacer_mouvements = deepcopy(lot_historique.mouvements)
                c.remplacer_a_verifier = deepcopy(lot_historique.a_verifier)
                c.remplacer_parametres = deepcopy(lot_historique.parametres)
                c.source_lot = lot_historique
                c.remplacer_tubes = True
                return f"inventaire complet depuis {sauvegarde}"

            if mode == "boite":
                source = next((b for b in ancien.boites if normaliser(b.id) == normaliser(ident_objet)), None)
                if source is None:
                    raise Erreur("INTROUVABLE", f"La boîte « {ident_objet} » n'existait pas dans cette sauvegarde.")
                if source.appareil not in {a.id for a in courant.appareils}:
                    raise Erreur("ADRESSE_INVALIDE", "L'appareil de l'ancienne adresse n'existe plus.")
                place = (source.etage, source.rack, source.tiroir, source.place)
                if place not in metier.places_existantes(courant).get(source.appareil, []):
                    raise Erreur("ADRESSE_INVALIDE", "L'ancienne place n'existe plus dans la structure actuelle.")
                autre = metier.occupant(courant, source.appareil, place)
                if autre and autre.id != source.id:
                    raise Erreur("PLACE_OCCUPEE", f"L'ancienne adresse est occupée par {autre.id} « {autre.contenu} ».")
                boite = deepcopy(source)
                gabarit = ancien.gabarits_boites.get(source.gabarit)
                if gabarit and source.gabarit not in courant.gabarits_boites:
                    courant.gabarits_boites[source.gabarit] = deepcopy(gabarit)
                positions = set(metier.positions_boite(courant, boite))
                for t in courant.tubes:
                    if t.boite == source.id and t.statut in metier.STATUTS_PRESENTS and t.colonne:
                        if (t.ligne, t.colonne) not in positions:
                            raise Erreur("NON_VIDE", f"Le gabarit historique ne contient plus la position de {t.id}.")
                        if t.type_tube:
                            try:
                                type_code = metier.ident_type_tube(courant, t.type_tube)
                            except Erreur:
                                type_code = None
                            if type_code and type_code not in metier.types_acceptes_boite(courant, boite):
                                raise Erreur("USAGE", f"Le gabarit historique n'accepte plus le tube {t.id}.")
                for nom_tag in source.tags:
                    if not metier.tag_connu(courant, nom_tag):
                        tag = next((t for t in ancien.tags if normaliser(t.nom) == normaliser(nom_tag)), None)
                        if tag:
                            courant.tags.append(deepcopy(tag))
                existante = next((i for i, b in enumerate(courant.boites) if b.id == source.id), None)
                if existante is None:
                    courant.boites.append(boite)
                else:
                    courant.boites[existante] = boite
                c.restaures.add(source.id)
                return source.id

            source = next((t for t in ancien.tubes if normaliser(t.id) == normaliser(ident_objet)), None)
            if source is None:
                raise Erreur("INTROUVABLE", f"Le tube « {ident_objet} » n'existait pas dans cette sauvegarde.")
            boite = next((b for b in courant.boites if b.id == source.boite), None)
            if not boite:
                raise Erreur("INTROUVABLE", f"La boîte historique {source.boite} n'existe plus. Restaurez-la d'abord.")
            tube = deepcopy(source)
            if tube.statut in metier.STATUTS_PRESENTS and tube.colonne:
                if (tube.ligne, tube.colonne) not in metier.positions_boite(courant, boite):
                    raise Erreur("ADRESSE_INVALIDE", f"La position historique du tube {source.id} n'existe plus.")
                metier._exiger_position_libre(courant, boite, (tube.ligne, tube.colonne),
                                               sauf=next((x for x in courant.tubes if x.id == source.id), None))
                if tube.type_tube:
                    try:
                        type_code = metier.ident_type_tube(courant, tube.type_tube)
                    except Erreur:
                        type_code = None
                    if type_code and type_code not in metier.types_acceptes_boite(courant, boite):
                        raise Erreur("USAGE", f"Le gabarit actuel n'accepte pas le type de tube de {source.id}.")
            for nom_tag in source.tags:
                if not metier.tag_connu(courant, nom_tag):
                    tag = next((t for t in ancien.tags if normaliser(t.nom) == normaliser(nom_tag)), None)
                    if tag:
                        courant.tags.append(deepcopy(tag))
            existant = next((i for i, t in enumerate(courant.tubes) if t.id == source.id), None)
            if existant is None:
                courant.tubes.append(tube)
            else:
                courant.tubes[existant] = tube
            return source.id

        return restaurer_historique
    if nom == "ajouter_tubes":
        def ajouter_tubes_modele(c):
            ident = p.get("modele")
            modele = next((m for m in c.inv.modeles_tubes + c.inv.vues_colonnes_boites if m["id"] == ident), None)
            if ident and not modele:
                raise Erreur("INTROUVABLE", "Modèle de tubes introuvable.")
            valeurs = p.get("variables") or {}
            disponibles = variables.bibliotheque(c.inv)
            if not isinstance(valeurs, dict) or any(k not in disponibles for k in valeurs):
                raise Erreur("USAGE", "Variable inconnue.")
            tubes = metier.ajouter_tubes(
                c.inv, exiger("boite"), _noms(p.get("noms")), p.get("position") or None,
                str(p.get("type") or ""), liste("tags") or [], str(p.get("notes") or ""),
                type_tube=p.get("type_tube") or None, bouchon=p.get("bouchon"), exiger_tag=bool(p.get("exiger_tag")))
            if modele:
                for t in tubes:
                    t.variables_modele = [k for k in modele["ordre"] if k not in ("nom", "position") and not k.startswith("perso:")]
                    for d in modele.get("definitions", []):
                        if isinstance(d, dict) and d.get("key"):
                            t.variables_modele.append(d["key"])
            for t in tubes:
                t.variables_modele = list(dict.fromkeys(t.variables_modele + list(valeurs)))
                t.champs.update({k: str(v).strip() for k, v in valeurs.items() if v is not None and str(v).strip()})
            return [t.id for t in tubes]
        return ajouter_tubes_modele
    if nom == "coller_tubes":
        def coller_tubes(c):
            sources = p.get("tubes")
            if not isinstance(sources, list) or not sources or not all(isinstance(x, str) for x in sources):
                raise Erreur("USAGE", "Donnez la liste des tubes à coller.")
            return [t.id for t in metier.coller_tubes(c.inv, exiger("boite"), sources, p.get("position") or None)]
        return coller_tubes
    if nom == "ajouter_variables_tube":
        def ajouter_variables_tube(c):
            tube = metier.trouver_tube(c.inv, exiger("tube"))
            cles = p.get("variables")
            disponibles = variables.bibliotheque(c.inv)
            if not isinstance(cles, list) or not cles or any(not isinstance(k, str) or k not in disponibles for k in cles):
                raise Erreur("USAGE", "Variable inconnue.")
            tube.variables_modele = list(dict.fromkeys(tube.variables_modele + cles))
            return tube.id
        return ajouter_variables_tube
    if nom == "modifier_tube":
        return lambda c: metier.modifier_tube(
            c.inv, exiger("tube"), p.get("nom"), p.get("notes"), liste("tags"), p.get("statut"),
            p.get("type"), p.get("champs") if isinstance(p.get("champs"), dict) else None, p.get("bouchon"),
            p.get("congele"), p.get("quantite"), p.get("precieux"), p.get("risque"), p.get("cycles"),
            p.get("issu_de"), type_tube=p.get("type_tube"),
            lien_b414=p.get("lien_b414"), lien_cle=p.get("lien_cle"),
            heriter_tags=p.get("heriter_tags"), code=p.get("code"), garder_jusqu_au=p.get("garder_jusqu_au")).id
    if nom == "consommer":
        return lambda c: quantites.consommer(c.inv, exiger("tube"), exiger("quantite"), p.get("epuiser") is True)
    if nom == "creer_aliquots":
        return lambda c: [t.id for t in quantites.creer_aliquots(
            c.inv, exiger("tube"), p.get("nombre"), p.get("quantite") or "", p.get("nom") or "",
            p.get("vers") or "", p.get("type_tube") or "", p.get("epuiser") is True)]
    if nom == "emprunter":
        emprunteur, prevu, objets = exiger("emprunteur"), p.get("retour_prevu"), p.get("objets") or p.get("objet")
        return lambda c: emprunts.emprunter(c.inv, objets, emprunteur, prevu, p.get("remarques"))
    if nom == "rendre_emprunt":
        return lambda c: emprunts.rendre(c.inv, p.get("emprunts") or p.get("emprunt"))
    if nom == "noter_entretien":
        ref, genre = exiger("appareil"), exiger("genre")
        return lambda c: entretien.noter(c.inv, ref, genre, c.auteur, p.get("date"), p.get("mesure"), p.get("par"),
                                         p.get("remarques"), p.get("termine_le"), p.get("prochaine"))
    if nom == "modifier_entretien":
        ref = exiger("entretien")
        return lambda c: entretien.modifier(c.inv, ref, genre=p.get("genre"), jour=p.get("date"), mesure=p.get("mesure"),
                                            par=p.get("par"), remarques=p.get("remarques"), termine_le=p.get("termine_le"))
    if nom == "retirer_entretien":
        ref = exiger("entretien")
        return lambda c: entretien.retirer(c.inv, ref)
    if nom == "regler_entretien":
        ref, genre = exiger("appareil"), exiger("genre")
        return lambda c: entretien.regler(c.inv, ref, genre, p.get("tous_les"))
    if nom == "controler_boite":
        ref, vus = exiger("boite"), {k: p.get(k) for k in ("manquants", "retrouves", "trouves")}
        return lambda c: controle.controler(c.inv, ref, c.auteur, introuvable=p.get("introuvable") is True, **vus)
    if nom == "ranger_scan_rack":
        ref = exiger("boite")
        exiger("lectures")
        return lambda c: scan_rack.ranger(c.inv, ref, p["lectures"], c.auteur, p.get("manquants") or "perdu")
    if nom == "traiter_mouvements":
        return lambda c: mouvements.traiter(c, p.get("appliquer"), p.get("refuser") or {})
    if nom == "placer_tubes":
        return lambda c: [t.id for t in placement.placer(
            c.inv, _lignes(p), p.get("boite") or None, p.get("position") or None, bool(p.get("nouvelle_ligne")),
            p.get("communs") or {}, p.get("exiger_tag") is True, p.get("suite") or None)]
    if nom == "modifier_tubes":
        return lambda c: metier.modifier_tubes(c.inv, p.get("modifications") or [])
    if nom == "modifier_lot":
        return lambda c: gestes_groupes.appliquer(c, p.get("objets"), p.get("ajouter_tags"), p.get("retirer_tags"),
                                                  _reglages_lot(p.get("valeurs")), p.get("corbeille") is True)
    if nom == "modifier_microtubes":
        ajouts = _fiches(p, "ajouts") + [dict(nom=n.strip(), bouchon=str(p.get("bouchon") or ""))
                                         for n in re.split(r"[\n;]", "\n".join(_noms(p.get("noms")))) if n.strip()]
        return lambda c: metier.modifier_microtubes(c.inv, exiger("tube"), _fiches(p, "modifications"), ajouts).id
    if nom == "recevoir_tournee":
        from . import tournee
        return lambda c: tournee.rejouer(c, dossier, p)
    if nom == "recevoir_labguru":
        return lambda c: pont_labguru.recevoir(c.inv, p)
    if nom == "deplacer_tube":
        return lambda c: metier.deplacer_tube(c.inv, exiger("tube"), exiger("boite"),
                                              p.get("position") or None).id

    if nom == "deplacer_tubes":      # plusieurs tubes d'un coup : les premières places libres, dans l'ordre donné
        tubes = p.get("tubes")
        if not isinstance(tubes, list) or not tubes:
            raise Erreur("USAGE", "Donnez la liste des tubes à déplacer.")
        def deplacer_tubes(c):
            boite = metier.trouver_boite(c.inv, exiger("boite")).id
            choisis = [metier.trouver_tube(c.inv, t) for t in tubes]
            return [t.id if t.boite == boite else metier.deplacer_tube(c.inv, t.id, boite).id for t in choisis]
        return deplacer_tubes

    # --- Configuration (J4) ---
    s = structure
    if nom == "creer_appareil":
        return lambda c: s.creer_appareil(c.inv, p.get("description") or {}).id
    if nom == "modifier_hierarchie_appareil":
        return lambda c: s.modifier_hierarchie_appareil(c.inv, exiger("appareil"), p.get("description") or {}).id
    if nom == "redefinir_appareil":
        return lambda c: s.redefinir_appareil(c.inv, exiger("appareil"), p.get("description") or {},
                                                  ranger=bool(p.get("ranger"))).id
    if nom == "modifier_etage":
        return lambda c: s.modifier_etage(c.inv, exiger("appareil"), exiger("etage"), p.get("nom"),
                                          liste("tags"), p.get("remarques")).id
    if nom == "dupliquer_appareil":
        return lambda c: s.dupliquer_appareil(c.inv, exiger("appareil"), exiger("nom")).id
    if nom == "modifier_appareil":
        return lambda c: s.modifier_appareil(c.inv, exiger("appareil"), p.get("nom"), p.get("temperature"),
                                             p.get("piece"), liste("tags"), p.get("dimensions"),
                                             p.get("marque"), p.get("modele"), p.get("numero_serie"),
                                             p.get("numero_inventaire"), p.get("date_achat"),
                                             p.get("contrat_maintenance"), p.get("dernier_degivrage"),
                                             p.get("prochaine_maintenance"), p.get("contact_alarme"),
                                             p.get("emplacement_cle"), p.get("consigne_panne"),
                                             p.get("libelles_niveaux"), p.get("notation_positions"),
                                             p.get("ordre_remplissage"), p.get("sauter_i"),
                                             p.get("heriter_tags"), p.get("colonnes_tiroirs"),
                                             p.get("allure")).id
    if nom == "modifier_regles_positions":
        return lambda c: metier.modifier_regles_positions(
            c.inv, str(p.get("portee") or ""), str(p.get("cible") or ""),
            p.get("notation"), p.get("ordre"), p.get("sauter_i"))
    if nom == "archiver_appareil":
        return lambda c: c.archiver_appareil(exiger("appareil"), p.get("avec_contenu") is True)
    if nom == "modifier_tiroir":
        return lambda c: s.modifier_tiroir(c.inv, exiger("parent"), exiger("tiroir"), p.get("nom"),
                                           liste("tags"), p.get("remarques"), p.get("heriter_tags")).id
    if nom == "remodeler_tiroirs":
        return lambda c: s.remodeler_tiroirs(c.inv, exiger("appareil"), p.get("rangees") or []).id
    if nom == "renommer_inventaire":
        def renommer(c):
            nouveau = str(exiger("nom")).strip()
            if not nouveau or len(nouveau) > 80:
                raise Erreur("USAGE", "Le nom du labo fait entre 1 et 80 caractères.")
            c.inv.nom = nouveau
            return nouveau
        return renommer
    if nom == "renommer_salle":
        def renommer_salle(c):
            ancien, nouveau = str(p.get("ancien") or "").strip(), str(exiger("nom")).strip()
            for a in c.inv.appareils:
                if a.piece.strip() == ancien:
                    a.piece = nouveau
            return nouveau
        return renommer_salle
    if nom == "supprimer_salle":
        def supprimer_salle(c):
            ancien = str(exiger("ancien")).strip()
            if not ancien:
                raise Erreur("USAGE", "Choisissez une salle nommée.")
            for a in c.inv.appareils:
                if a.piece.strip() == ancien:
                    a.piece = ""
            return ancien
        return supprimer_salle
    if nom == "ajouter_etage":
        return lambda c: s.ajouter_etage(c.inv, exiger("appareil"), p.get("disposition") or "racks",
                                         p.get("racks"), p.get("gabarit"), p.get("places")).id
    if nom == "retirer_etage":
        return lambda c: c.retirer_etage(exiger("appareil"), p.get("etage"))
    if nom == "ajouter_rack":
        if p.get("portee") in ("etage", "appareil"):
            return lambda c: s.garnir_racks(c.inv, exiger("appareil"), p.get("gabarit") or None,
                                            exiger("etage") if p["portee"] == "etage" else None)[0].id
        return lambda c: s.ajouter_rack(c.inv, exiger("appareil"), exiger("etage"), p.get("position") or None,
                                        p.get("gabarit")).id
    if nom == "modifier_rack":
        return lambda c: s.modifier_rack(c.inv, exiger("rack"), p.get("nom"), liste("tags"),
                                         p.get("couleur"), p.get("heriter_tags")).id
    if nom == "retirer_rack":
        return lambda c: c.retirer_rack(exiger("rack"), p.get("avec_contenu") is True)
    if nom == "deplacer_rack":
        return lambda c: deplacements.deplacer_rack(c.inv, exiger("rack"), exiger("vers")).id
    if nom == "echanger_etages":
        return lambda c: deplacements.echanger_etages(c.inv, exiger("etage"), exiger("avec")).id
    if nom == "echanger_tiroirs":
        return lambda c: deplacements.echanger_tiroirs(c.inv, exiger("tiroir"), exiger("avec")).id
    if nom == "ordonner_appareils":
        return lambda c: deplacements.ordonner_appareils(
            c.inv, p["ordre"] if isinstance(p.get("ordre"), list) else liste("ordre")).id
    if nom == "ajouter_tiroir":
        return lambda c: s.ajouter_tiroir(c.inv, exiger("parent"), p.get("places")).id
    if nom == "retirer_tiroir":
        return lambda c: c.retirer_tiroir(exiger("parent"), p.get("tiroir"))
    if nom == "changer_places":
        return lambda c: s.changer_places(c.inv, exiger("parent"), exiger("tiroir"), exiger("places")).id
    if nom == "ajouter_gabarit_rack":
        return avec_lien("rack", lambda c: s.ajouter_gabarit_rack(
            c.inv, p.get("nom"), exiger("tiroirs"), exiger("places"), p.get("largeur"), p.get("hauteur"), p.get("profondeur"),
            p.get("genre"))["id"])
    if nom == "supprimer_gabarit_boite":
        return lambda c: gabarits.supprimer_gabarit_boite(c.inv, exiger("gabarit"))
    if nom in ("ajouter_gabarit_boite", "modifier_gabarit_boite"):
        donnees = dict(p)
        if nom == "modifier_gabarit_boite":
            donnees["id"] = str(p.get("gabarit") or p.get("id") or "").strip()
            if not donnees["id"]:
                raise Erreur("USAGE", "Champ « gabarit » manquant.")
        return avec_lien("boite", lambda c: gabarits.enregistrer_gabarit_boite(c.inv, donnees)["id"])
    if nom == "ajouter_tag":
        return lambda c: s.ajouter_tag(c.inv, exiger("nom"), p.get("categorie"), p.get("couleur"),
                                       p.get("synonymes"), p.get("description")).nom
    if nom == "modifier_tag":
        return lambda c: s.modifier_tag(c.inv, exiger("tag"), p.get("nom"), p.get("categorie"), p.get("couleur"),
                                        p.get("synonymes"), p.get("description"), p.get("etat")).nom
    if nom == "appliquer_palette":
        return lambda c: metier.appliquer_palette(c.inv, exiger("palette"))
    if nom == "fusionner_tags":
        return lambda c: s.fusionner_tags(c.inv, exiger("garder"), exiger("absorber"))[0].nom
    if nom == "reattribuer_proprietaire":
        return lambda c: s.reattribuer_proprietaire(c.inv, exiger("ancien"), exiger("nouveau"))
    if nom == "ajouter_categorie":
        return lambda c: s.ajouter_categorie(c.inv, exiger("nom"), p.get("icone") or "",
                                             bool(p.get("un_seul")), bool(p.get("obligatoire")),
                                             str(p.get("description") or ""))["nom"]
    if nom == "ajouter_type":
        return lambda c: s.ajouter_type(c.inv, exiger("nom"))["nom"]
    if nom == "installer_types":
        return lambda c: profils.installer(c.inv, liste("types"))
    if nom == "renommer_type":
        return lambda c: profils.renommer_type(c.inv, exiger("type"), exiger("nom"))
    if nom == "supprimer_type":
        return lambda c: profils.supprimer_type(c.inv, exiger("type"))
    if nom == "premiers_pas":
        return lambda c: profils.premiers_pas(c.inv, p.get("nom"), liste("personnes"), liste("profils"))
    if nom == "ajouter_champ":
        return lambda c: s.ajouter_champ(c.inv, exiger("type"), exiger("libelle"), p.get("genre") or "texte",
                                         p.get("unite") or "", p.get("choix") or "", bool(p.get("obligatoire")),
                                         p.get("aide") or "")["cle"]
    if nom == "modifier_champ":
        return lambda c: s.modifier_champ(c.inv, exiger("type"), exiger("cle"), p.get("libelle"),
                                          p.get("visible"), p.get("choix"), p.get("aide"), p.get("unite"))["cle"]
    if nom == "modifier_seuil_cycles":
        return lambda c: s.modifier_seuil_cycles(c.inv, exiger("type"), p.get("seuil_cycles"))["nom"]
    if nom == "modifier_duree_garde":
        return lambda c: garde.fixer_duree(c.inv, exiger("type"), p.get("mois"))["nom"]
    if nom == "eliminer":
        return lambda c: garde.eliminer(c, p.get("objets"))
    if nom == "regrouper_boites":
        return lambda c: faire_place.regrouper(c, p.get("regroupements"), p.get("vides"))
    if nom == "ajouter_glossaire":
        return lambda c: s.ajouter_glossaire(c.inv, exiger("termes"), p.get("groupe"))["id"]
    if nom == "modifier_glossaire":
        return lambda c: s.modifier_glossaire(c.inv, exiger("id"), p.get("groupe"), p.get("termes"),
                                               p.get("actif"))["id"]
    if nom == "retirer_glossaire":
        return lambda c: s.retirer_glossaire(c.inv, exiger("id"))
    raise Erreur("USAGE", f"Action inconnue : {nom}.")


def agir(dossier, demande, auteur, origine="interface", pdf_en_arriere=False):
    """Simule ou applique une action demandée par l'interface."""
    if demande.get("action") == "recevoir_tournee":
        from . import tournee
        auteur = tournee.signature(demande.get("parametres") or {}, auteur)
    if demande.get("action") == "reprendre_sauvegarde":
        with reprise.ouvrir((demande.get("parametres") or {}).get("fichier")) as copie:
            fait = _executer(dossier, demande, lambda c: copie.remplacer(dossier, c), auteur, origine, pdf_en_arriere)
            if demande.get("appliquer"):        # même contenu, mais un journal perdu peut revenir
                copie.rendre_historique(dossier)
            return fait
    return _executer(dossier, demande, _operation(demande.get("action"), demande.get("parametres") or {}, dossier=dossier),
                     auteur, origine, pdf_en_arriere)


def _executer(dossier, demande, operation, auteur, origine, pdf_en_arriere):
    client_id = demande.get("client_operation_id") if demande.get("appliquer") else None
    try:
        fait = application.executer(
            dossier, operation,
            appliquer=bool(demande.get("appliquer")), auteur=auteur, apercu=demande.get("apercu"),
            resolutions=demande.get("resolutions") or None,
            reprendre_verrou=True, origine=origine,
            operation_id=f"OP-CLIENT-{client_id}" if client_id else None, pdf_en_arriere=pdf_en_arriere,
            photographier=_photographie if demande.get("etat") else None,
            effets_seuls=bool(demande.get("etat") or demande.get("effets_seuls")) and demande.get("action") not in SEULES and not demande.get("resolutions"))
        if fait["applique"] and demande.get("action") == "recevoir_tournee":
            from . import tournee
            tournee.noter_recue(dossier, fait["resultat"])
        return fait
    except Erreur as e:
        if e.code == "SOURCE_MODIFIEE" and e.details and isinstance(e.details[0], dict) and e.details[0].get("tube"):
            ident = e.details[0]["tube"]
            ligne = next((l for l in reversed(stockage.lire_journal(dossier)) if l.get("objet") == ident), {})
            e.details[0]["auteur"] = ligne.get("auteur") or "inconnu"
        raise


def prevoir(dossier, demande, auteur, lu, precedentes):
    """Aperçu d'une action pendant que d'autres s'enregistrent (voir enchainement.py)."""
    return application.prevoir(dossier, lu, precedentes, operation_de(dossier, demande), auteur,
                               _photographie if demande.get("etat") else None)


SEULES = ("annuler", "retablir", "restaurer_historique", "importer_donnees", "reprendre_sauvegarde", "synchroniser", "recevoir_tournee")


def _reglages_lot(valeurs):
    if valeurs is not None and not isinstance(valeurs, dict):
        raise Erreur("USAGE", "Les valeurs communes doivent être décrites champ par champ.")
    return valeurs


def operation_de(dossier, demande):
    """Opération d'une demande de l'interface, à rejouer autant de fois qu'il faut."""
    if demande.get("action") in SEULES or demande.get("resolutions"):
        raise application.Imprevisible(demande.get("action"))
    return _operation(demande.get("action"), demande.get("parametres") or {}, dossier=dossier)


def _instantane_session(dossier, resolutions=None, conserver_classeurs=False):
    lot, r = application.consulter(dossier, resolutions) if resolutions else lecture_rapide.consulter(dossier)
    return application.InstantaneSession(r.apres, lot.corbeille, lot.mouvements, lot.a_verifier,
                                         lot, conserver_classeurs)


def identifiant_client(v):
    return isinstance(v, str) and 1 <= len(v) <= 80 and all(c.isalnum() or c in "-_" for c in v)


def agir_session(dossier, demande, auteur, session, pdf_en_arriere=False, origine="interface", ecrit=None):
    """Écrit une action et garde ses états avant/après pour Annuler/Rétablir.
    ecrit(révision) : prévenu dès que l'écriture est faite, avant la relecture."""
    action = demande.get("action")
    if demande.get("appliquer"):
        attente.vider(dossier)      # les gestes déjà notés passent avant
    if demande.get("recu"):     # la réponse s'est perdue : cette demande a-t-elle été écrite ?
        return dict(applique=any(l.get("operation") == f"OP-CLIENT-{demande['recu']}" for l in attente.lignes(dossier))
                    or stockage.lire_operation_client(dossier, demande["recu"]) is not None)
    client_id = demande.get("client_operation_id") if demande.get("appliquer") else None
    if client_id is not None:
        if not identifiant_client(client_id):
            raise Erreur("USAGE", "Identifiant d'opération client invalide.")
        stockage.exiger_aucune_transaction(dossier)
        resultat_deja_obtenu = session.resultat_client(client_id)
        if resultat_deja_obtenu is not None:
            return resultat_deja_obtenu
        resultat_durable = stockage.lire_operation_client(dossier, client_id)
        if resultat_durable is not None:
            operation_durable = resultat_durable["operation"]
            return dict(applique=True, effets=[], avertissements=[], apercu="",
                        operation=operation_durable, resultat=None, restauration=None)
    if action in ("annuler", "retablir"):
        entree = session.prochain(action)
        cible = entree["avant"] if action == "annuler" else entree["apres"]

        def restaurer(ctx):
            # L’annulation restaure un instantané complet. Une écriture externe
            # depuis cet instantané serait perdue, même si elle vise un autre tube.
            attendu = entree["apres"] if action == "annuler" else entree["avant"]
            empreinte = application.InstantaneSession.calculer_empreinte
            actuel = empreinte(ctx.inv, ctx.lot.corbeille, ctx.lot.mouvements, ctx.lot.a_verifier)
            reference = (empreinte(attendu.inv, attendu.corbeille, attendu.mouvements, attendu.a_verifier)
                         if attendu.source_lot else attendu.empreinte)
            if actuel != reference:
                raise Erreur("SOURCE_MODIFIEE", "Une autre modification a eu lieu. "
                             "Impossible d’annuler ou de rétablir sans écraser des données.")
            application.restaurer(ctx, cible)
            if cible.source_lot is not None:
                ctx.source_lot = deepcopy(cible.source_lot)
                ctx.remplacer_parametres = deepcopy(cible.source_lot.parametres)
                ctx.remplacer_tubes = True
            return entree["description"]

        resultat = application.executer(
            dossier, restaurer, appliquer=bool(demande.get("appliquer")), auteur=auteur,
            apercu=demande.get("apercu"), resolutions=demande.get("resolutions") or None,
            reprendre_verrou=True, origine="annulation" if action == "annuler" else "rétablissement",
            operation_id=f"OP-CLIENT-{client_id}" if client_id else None, pdf_en_arriere=pdf_en_arriere,
            photographier=_photographie if demande.get("etat") else None)
        if resultat["applique"]:
            session.confirmer(action)
            if client_id:
                session.noter_resultat_client(client_id, resultat)
        return resultat

    remplacement = action == "reprendre_sauvegarde" or (
        action == "importer_donnees" and (demande.get("parametres") or {}).get("mode") == "remplacer")
    avant = _instantane_session(dossier, demande.get("resolutions"), remplacement) if demande.get("appliquer") else None
    resultat = agir(dossier, demande, auteur, origine=origine, pdf_en_arriere=pdf_en_arriere)
    if resultat["applique"]:
        if ecrit:
            ecrit(resultat["revision"])
        if client_id:
            session.noter_resultat_client(client_id, resultat)
        try:
            apres = _instantane_session(dossier, conserver_classeurs=remplacement)
        except Exception as e:      # tout est écrit : une relecture gênée par le réseau n'est pas un échec
            print(f"Relecture après enregistrement : {e}", flush=True)
            return resultat         # seul le bouton Annuler ne proposera pas ce geste
        champs = [str(e.get("champ") or "modification") for e in resultat["effets"][:2]]
        resume = ", ".join(champs) if champs else action.replace("_", " ")
        session.enregistrer(avant, apres, f"{action.replace('_', ' ')} — {resume}")
    return resultat
