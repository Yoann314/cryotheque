"""Serveur MCP local sur stdio, sans écriture implicite ni accès réseau, sauf vers Labguru si --labguru le permet."""

import json
import signal
import sys
import uuid

from . import actions, api, application, gestes, labguru, metier, mise_a_jour, mouvements, pistes, pont_labguru, recherche, ressources, stockage, structure, tournee, vue_excel
from .erreurs import Erreur

VERSION_MODERNE = "2026-07-28"
VERSIONS_LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
VERSIONS = (VERSION_MODERNE, *VERSIONS_LEGACY)
INFO = {"name": "cryotheque", "version": "1.0"}


def _outil(nom, description, proprietes=None, requis=(), lecture_seule=False):
    annotations = {"readOnlyHint": lecture_seule, "destructiveHint": not lecture_seule,
                   "idempotentHint": lecture_seule, "openWorldHint": False}
    return {"name": nom, "description": description,
            "inputSchema": {"type": "object", "properties": proprietes or {},
                            "required": list(requis), "additionalProperties": False},
            "annotations": annotations}


_ECRITURE = {
    "appliquer": {"type": "boolean", "default": False,
                   "description": "Laisser faux pour obtenir un aperçu ; vrai exige l'empreinte apercu."},
    "apercu": {"type": "string", "description": "Empreinte retournée par l'aperçu à appliquer."},
}
_TOUS = [
    _outil("cryo_chercher", "Cherche boîtes et tubes par texte, adresse ou tags.",
           {"q": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}},
            "sauf": {"type": "array", "items": {"type": "string"}},
            "mode": {"type": "string", "enum": ["et", "ou"]},
            "inclure_anciens": {"type": "boolean", "description": "Inclure les tubes épuisés, jetés, perdus et à la corbeille."}}, ("q",), True),
    _outil("cryo_ou", "Donne la fiche complète d'une boîte (avec ses tubes), d'un tube ou d'un objet posé, désigné par son ID, son adresse ou son nom exact.",
           {"adresse": {"type": "string"}}, ("adresse",), True),
    _outil("cryo_photo", "Renvoie au modèle d'IA la photo enregistrée d'une boîte pour lire son plan. Lecture seule.",
           {"boite": {"type": "string", "description": "ID exact de la boîte"}}, ("boite",), True),
    _outil("cryo_appareils", "Liste les appareils : nom, type, salle, température, remplissage.", lecture_seule=True),
    _outil("cryo_configuration", "Donne les réglages : formats de boîtes, modèles de racks, tags, catégories, types d'échantillons, variables, modèles de tubes, descriptions d'appareils. Sans partie, liste les parties disponibles.",
           {"partie": {"type": "string"}}, (), True),
    _outil("cryo_actions", "Liste toutes les actions de cryo_action et tous les calculs de cryo_calcul, avec leurs paramètres. À lire avant de les utiliser.",
           {"groupe": {"type": "string", "description": "Un seul groupe d'actions, par exemple « tubes »."}}, (), True),
    _outil("cryo_calcul", "Fait un calcul sans rien écrire : placement, suggestions, tri, plan d'urgence, lecture d'un fichier… (voir cryo_actions).",
           {"calcul": {"type": "string"}, "parametres": {"type": "object", "additionalProperties": True}}, ("calcul",), True),
    _outil("cryo_excel", "Montre une feuille d'un classeur telle qu'elle est dans Excel. Sans feuille, liste les classeurs et leurs feuilles.",
           {"classeur": {"type": "string", "description": "Nom d'un appareil, « accueil », « details » ou « configuration »."}, "feuille": {"type": "string"},
            "debut": {"type": "integer", "minimum": 1, "description": "Première ligne (300 lignes à la fois)."}}, (), True),
    _outil("cryo_plan", "Montre le plan et l'occupation d'un appareil.",
           {"appareil": {"type": "string"}}, ("appareil",), True),
    _outil("cryo_libres", "Liste les emplacements libres d'un appareil ou de l'inventaire.",
           {"appareil": {"type": "string"}, "limite": {"type": "integer", "minimum": 1, "maximum": 500}}, (), True),
    _outil("cryo_verifier", "Signale les conflits Excel, saisies non intégrées, verrous et demandes en attente.",
           lecture_seule=True),
    _outil("cryo_stats", "Calcule les statistiques de remplissage et d'évolution.", lecture_seule=True),
    _outil("cryo_activite", "Raconte ce qui a changé dans l'inventaire, du plus récent au plus ancien : qui, quand, quoi. Avec objet, l'histoire d'une boîte ou d'un tube.",
           {"q": {"type": "string"}, "auteur": {"type": "string"}, "objet": {"type": "string", "description": "ID d'une boîte ou d'un tube"},
            "genre": {"type": "string", "enum": ["ajouts", "deplacements", "corbeille", "sorties", "modifications", "controles"]},
            "debut": {"type": "integer", "minimum": 0}, "limite": {"type": "integer", "minimum": 1, "maximum": 200}}, (), True),
    _outil("cryo_stocks", "Boîtes suivies par une alerte de stock : tubes restants, seuil, lien du fournisseur ; celles à recommander d'abord. Le seuil se règle avec cryo_action, action modifier, paramètre stock_min.", lecture_seule=True),
    _outil("cryo_a_eliminer", "Ce dont la durée de garde est passée, boîte par boîte : tubes, dates, boîtes qui peuvent partir entières. La durée se règle avec cryo_action : modifier_duree_garde (par type d'échantillon), modifier ou modifier_tube avec garder_jusqu_au (AAAA-MM-JJ). Une fois détruit : action eliminer.",
           {"jours": {"type": "integer", "minimum": 0, "maximum": 3660, "description": "Montre aussi ce qui arrive à terme dans ce délai"},
            "personne": {"type": "string", "description": "Seulement ce qui appartient à cette personne"}}, (), True),
    _outil("cryo_faire_place", "Comment libérer des places : boîtes vides à retirer et boîtes peu remplies à réunir, tube par tube (même appareil, mêmes propriétaires). Pour enregistrer une fois les tubes déplacés : cryo_action, action regrouper_boites.",
           {"appareil": {"type": "string", "description": "Nom ou ID, pour un seul appareil"},
            "personne": {"type": "string", "description": "Seulement les boîtes de cette personne"},
            "seuil": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Remplissage maximal d'une boîte à vider, en % (50 par défaut)"},
            "souple": {"type": "boolean", "description": "Propose aussi des boîtes sans projet ni nom en commun"}}, (), True),
    _outil("cryo_controle", "Où en est le contrôle physique de l'inventaire : boîtes à revoir devant chaque appareil, dans l'ordre des emplacements, date et constat du dernier contrôle. Pour enregistrer un contrôle : cryo_action, action controler_boite.",
           {"mois": {"type": "integer", "minimum": 1, "maximum": 120, "description": "Une boîte est à revoir après ce délai (12 par défaut)"},
            "appareil": {"type": "string", "description": "Nom ou ID, pour un seul appareil"}}, (), True),
    _outil("cryo_historique", "Liste les états sauvegardés avant les écritures.", lecture_seule=True),
    _outil("cryo_historique_voir", "Consulte les boîtes et les tubes présents dans une sauvegarde.",
           {"sauvegarde": {"type": "string"}, "q": {"type": "string"}}, ("sauvegarde",), True),
    _outil("cryo_mouvements", "Liste les demandes en attente dans l'onglet Mouvements.", lecture_seule=True),
    _outil("cryo_salle_attente", "Liste les boîtes en attente d'une place de rangement.", lecture_seule=True),
    _outil("cryo_ranger", "Prépare ou enregistre le rangement d'une boîte. Écriture protégée par aperçu.",
           {"contenu": {"type": "string"}, "ou": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}}, **_ECRITURE}, ("contenu", "ou")),
    _outil("cryo_deplacer", "Prépare ou enregistre le déplacement d'une boîte. Écriture protégée par aperçu.",
           {"boite": {"type": "string"}, "vers": {"type": "string"},
            "echanger": {"type": "boolean"},
            "empiler": {"type": "boolean", "description": "Sur une étagère : poser au-dessus de ce qui est déjà à cette place"},
            "avec_dessus": {"type": "boolean", "description": "Emporter aussi ce qui est empilé sur la boîte"},
            **_ECRITURE}, ("boite", "vers")),
    _outil("cryo_taguer", "Ajoute des tags à des boîtes ou des tubes. Écriture protégée par aperçu.",
           {"objets": {"type": "array", "items": {"type": "string"}},
            "tags": {"type": "array", "items": {"type": "string"}}, **_ECRITURE}, ("objets", "tags")),
    _outil("cryo_noter", "Écrit la note d'une boîte ou d'un tube (texte vide : l'efface). Écriture protégée par aperçu.",
           {"objet": {"type": "string", "description": "ID ou adresse de la boîte ou du tube"}, "note": {"type": "string"},
            **_ECRITURE}, ("objet", "note")),
    _outil("cryo_attendre", "Ajoute des demandes de rangement à la salle d'attente.",
           {"elements": {"type": "array", "items": {"type": "object"}},
            "origine": {"type": "string"}, **_ECRITURE}, ("elements",)),
    _outil("cryo_action", "Fait n'importe quelle action de l'interface (liste et paramètres : cryo_actions), y compris annuler et retablir. Écriture protégée par aperçu.",
           {"action": {"type": "string"}, "parametres": {"type": "object", "additionalProperties": True},
            **_ECRITURE}, ("action",)),
    _outil("cryo_enchainer", "Fait plusieurs actions (cryo_actions) en un seul enregistrement : à préférer dès qu'il y en a plus d'une, un appel au lieu de dix. Toutes, ou aucune si l'une échoue. « $1 » dans les paramètres vaut l'ID créé par l'étape 1, « $2.3 » le troisième de l'étape 2 : ranger une boîte puis ajouter_tubes avec boite=« $1 ». Écriture protégée par aperçu.",
           {"actions": {"type": "array", "items": {"type": "object", "properties": {
               "action": {"type": "string"}, "parametres": {"type": "object", "additionalProperties": True}}, "required": ["action"]}},
            **_ECRITURE}, ("actions",)),
    _outil("cryo_mises_a_jour", "Choisit les mises à jour automatiques du logiciel pour toute l'équipe, à la demande de la personne : versions stables, dernières versions (essai) ou aucune. Sans choix, donne le réglage actuel. Écrit tout de suite, sans aperçu.",
           {"automatique": {"type": "string", "enum": ["stable", "essai", "non"]}}),
    _outil("cryo_tournees", "Tournées sans réseau préparées pour un téléphone : date, mouvements déjà reçus. ", {}, (), True),
    _outil("cryo_tournee_recevoir", "Refait dans l'inventaire les mouvements rapportés par un téléphone parti sans réseau (retour non chiffré). L'aperçu donne l'état de chacun : fait, conflit, impossible, deja. Écriture protégée par aperçu.",
           {"retour": {"type": "string", "description": "Texte du fichier de retour"},
            "garder": {"type": "array", "items": {"type": "string"}, "description": "uid des mouvements à refaire ; sinon tous ceux sans conflit"},
            **_ECRITURE}, ("retour",)),
    _outil("cryo_labguru_chercher", "Cherche des expériences ou des boîtes dans le Labguru relié à cet ordinateur. Donne leur numéro. Sans texte : les plus récentes.",
           {"genre": {"type": "string", "enum": ["experiences", "boites"]}, "q": {"type": "string"}}, ("genre",), True),
    _outil("cryo_labguru_boite", "Lit une boîte Labguru : nom, format, tubes et positions. N'écrit rien.",
           {"boite": {"type": "integer", "description": "Numéro donné par cryo_labguru_chercher"}}, ("boite",), True),
    _outil("cryo_labguru_importer", "Importe une boîte Labguru dans l'inventaire, à sa taille et avec ses positions. Labguru n'est pas modifié. Écriture protégée par aperçu.",
           {"boite": {"type": "integer"}, "appareil": {"type": "string", "description": "Appareil où la ranger ; sinon la première place libre."},
            **_ECRITURE}, ("boite",)),
    _outil("cryo_labguru_noter", "Ajoute à une expérience Labguru un tableau de tubes de l'inventaire. Ajout définitif, visible par l'équipe : montrer l'aperçu et obtenir l'accord de la personne.",
           {"experience": {"type": "integer"}, "tubes": {"type": "array", "items": {"type": "string"}, "description": "ID des tubes"},
            "langue": {"type": "string", "enum": ["fr", "en"]}, **_ECRITURE}, ("experience", "tubes")),
    _outil("cryo_labguru_liens", "Boîtes de l'inventaire reliées à une boîte Labguru : dernière comparaison, changements faits ici depuis. N'interroge pas Labguru.",
           {}, (), True),
    _outil("cryo_labguru_comparer", "Compare une boîte de l'inventaire à sa jumelle dans Labguru : nom, places, quantités, tubes en plus ou partis. N'écrit rien, sauf la mémoire du lien d'une boîte déjà reliée.",
           {"boite": {"type": "string", "description": "ID ou adresse de la boîte dans l'inventaire"},
            "labguru": {"type": "integer", "description": "Numéro de la boîte Labguru, pour une première comparaison"}}, ("boite",), True),
    _outil("cryo_labguru_synchroniser", "Met d'accord une boîte de l'inventaire et sa jumelle dans Labguru, dans les deux sens ; la crée dans Labguru si elle n'y est pas. Visible par l'équipe : montrer l'aperçu et obtenir l'accord de la personne.",
           {"boite": {"type": "string", "description": "ID ou adresse de la boîte dans l'inventaire"},
            "labguru": {"type": "integer", "description": "Numéro d'une boîte Labguru existante à relier"},
            "choix": {"type": "object", "additionalProperties": {"type": "string", "enum": ["ici", "la", ""]},
                      "description": "Par clé de ligne : « ici » = l'inventaire a raison, « la » = Labguru a raison, « » = ne rien faire. Sans choix : le « defaut » de la ligne."},
            "lieu": {"type": "integer", "description": "Numéro du lieu de rangement dans Labguru"},
            **_ECRITURE}, ("boite",)),
]
for _o in _TOUS:
    if _o["name"].startswith("cryo_labguru_"):
        _o["annotations"].update(openWorldHint=True, destructiveHint=False)


def _outils_autorises(profil):
    return [outil for outil in _TOUS
            if (profil.get("ecriture") or outil["annotations"]["readOnlyHint"])
            and (not outil["name"].startswith("cryo_labguru_") or profil.get("labguru"))
            and (outil["name"] != "cryo_photo" or profil.get("photos"))
            # Une feuille Excel n'a pas de champs nommés : --masquer-champ ne pourrait rien y cacher.
            and (outil["name"] != "cryo_excel" or not profil.get("masques"))]


def _filtrer_champs(valeur, masques):
    if isinstance(valeur, dict):
        return {k: _filtrer_champs(v, masques) for k, v in valeur.items() if k not in masques}
    if isinstance(valeur, list):
        return [_filtrer_champs(v, masques) for v in valeur]
    return valeur


def _resultat(donnees, erreur=False, moderne=False):
    texte = json.dumps(donnees, ensure_ascii=False, default=str)
    resultat = {"content": [{"type": "text", "text": texte}], "isError": bool(erreur)}
    if moderne:
        resultat["structuredContent"] = donnees
    if moderne:
        resultat["resultType"] = "complete"
    return resultat


def _ecrire(dossier, auteur, action, parametres, args, session=None):
    appliquer = args.get("appliquer") is True
    empreinte = args.get("apercu")
    if appliquer and not empreinte:
        raise Erreur("USAGE", "L'application exige l'empreinte apercu retournée par un appel précédent.")
    demande = {"action": action, "parametres": parametres, "appliquer": appliquer,
               "apercu": empreinte, "effets_seuls": True}
    if session and appliquer and getattr(session, "carnet", False):
        resultat = _noter(dossier, demande, auteur, session)
    else:
        resultat = (api.agir_session(dossier, demande, auteur, session, origine="MCP") if session
                    else api.agir(dossier, demande, auteur, origine="MCP"))
    if not appliquer and (resultat.get("effets") or resultat.get("resultat")):
        resultat["instruction"] = "Pour enregistrer, rappeler le même outil avec appliquer=true et cet apercu."
    return resultat


def _excel(dossier, args):
    if not args.get("feuille"):
        return vue_excel.classeurs(dossier)
    f = vue_excel.feuille(dossier, args.get("classeur") or "", str(args["feuille"]), args.get("debut") or 1)
    lettres = {c["n"]: c["lettre"] for c in f["colonnes"]}
    return {"classeur": f["classeur"], "feuille": f["feuille"], "debut": f["debut"], "fin": f["fin"], "total": f["total"],
            "cellules": {f"{lettres[c[0]]}{ligne['n']}": c[1] for ligne in f["lignes"] for c in ligne["cellules"]
                         if c[1] != "" and c[0] in lettres}}


def _noter(dossier, demande, auteur, session):
    """Comme l'interface : le geste est noté en une fraction de seconde, les classeurs suivent derrière, plusieurs à la fois."""
    demande = {**demande, "client_operation_id": uuid.uuid4().hex, "origine": "MCP"}
    carnet = gestes.de(dossier)
    carnet.attendre()
    fait = carnet.noter(demande, auteur, session)
    if fait is not None:
        return dict(fait)
    with carnet.directement(demande) as issue:
        fait = api.agir_session(dossier, demande, auteur, session, origine="MCP")
        issue["applique"] = fait.get("applique")
    return fait


def _executer(dossier, auteur, nom, args, etat_session):
    """Un assistant autorisé à écrire achève lui-même un enregistrement interrompu ; en lecture seule, il le signale."""
    def faire():
        return _appeler(dossier, auteur, nom, args, etat_session.get("annulation"))
    return stockage.avec_reprise(dossier, auteur, faire) if etat_session.get("ecriture") else faire()


def _appeler(dossier, auteur, nom, args, session=None):
    if nom == "cryo_actions":
        return actions.decrire(args.get("groupe"))
    if nom == "cryo_calcul":
        return api.calcul(dossier, {"calcul": str(args["calcul"]), "parametres": args.get("parametres") or {}})
    if nom == "cryo_excel":
        return _excel(dossier, args)
    if nom == "cryo_appareils":
        etat = api.etat(dossier)
        occupees = {}
        for b in etat["boites"].values():
            occupees[b["appareil"]] = occupees.get(b["appareil"], 0) + 1
        return {"inventaire": etat["nom"], "appareils": [
            {**{k: a.get(k) for k in ("id", "nom", "genre", "type", "piece", "temperature", "tags") if k in a},
             "boites": occupees.get(a["id"], 0)} for a in etat["appareils"]]}
    if nom == "cryo_configuration":
        etat = api.etat(dossier)
        parties = {**etat["configuration"], "catalogue_objets": etat.get("catalogue_objets"),
                   "choix_appareils": {"type": structure.TYPES, "allure": structure.ALLURES,
                                       "disposition": structure.DISPOSITIONS, "genre_rack": structure.GENRES_RACK},
                   "appareils": [{"id": a["id"], **(a.get("description") or {})} for a in etat["appareils"]]}
        partie = args.get("partie")
        if not partie:
            return {"parties": sorted(parties)}
        if partie not in parties:
            raise Erreur("USAGE", f"Partie inconnue : {partie}.", sorted(parties))
        return {"partie": partie, "contenu": parties[partie]}
    if nom == "cryo_noter":
        _lot, r = application.consulter(dossier)
        ref = str(args["objet"]).strip()
        try:
            boite = metier.trouver_boite(r.apres, ref)
        except Erreur:
            boite = None
        if boite:
            return _ecrire(dossier, auteur, "modifier", {"boite": boite.id, "remarques": str(args["note"])}, args, session)
        tube = mouvements.trouver_tube(r.apres, ref)
        return _ecrire(dossier, auteur, "modifier_tube", {"tube": tube.id, "notes": str(args["note"])}, args, session)
    if nom == "cryo_chercher":
        tags = args.get("tags") or []
        if not isinstance(tags, list) or any(not isinstance(x, str) for x in tags):
            raise Erreur("USAGE", "tags doit être une liste de textes.")
        mode = args.get("mode") or "et"
        if mode not in ("et", "ou"):
            raise Erreur("USAGE", "mode doit valoir « et » ou « ou ».")
        sauf = args.get("sauf") or []
        if not isinstance(sauf, list) or any(not isinstance(x, str) for x in sauf):
            raise Erreur("USAGE", "sauf doit être une liste de textes.")
        _lot, r = application.consulter(dossier)
        boites, tubes = recherche.chercher(r.apres, str(args.get("q") or ""),
                                           tags, mode, sauf, bool(args.get("inclure_anciens")))
        parents = {t.id: t.boite for t in r.apres.tubes}
        for tube in tubes:
            tube["boite"] = parents.get(tube["id"])
        objets = [] if tags else recherche.chercher_objets(r.apres, str(args.get("q") or ""), mode, sauf)
        vide = not (boites or tubes or objets or tags or sauf)
        return dict(boites=boites, tubes=tubes, objets_poses=objets,
                    **({"pistes": pistes.pistes(r.apres, args.get("q"), mode, bool(args.get("inclure_anciens")))} if vide else {}))
    if nom == "cryo_ou":
        ref = str(args["adresse"]).strip()
        _lot, r = application.consulter(dossier)
        cle = metier.normaliser(ref)
        boites = [b for b in r.apres.boites if metier.normaliser(b.id) == cle
                  or metier.normaliser(metier.adresse(r.apres, b)) == cle
                  or metier.normaliser(b.contenu) == cle]
        if len(boites) > 1:
            raise Erreur("USAGE", f"Plusieurs boîtes portent ce contenu « {ref} » ; utilisez un ID ou une adresse.",
                         [dict(id=b.id, adresse=metier.adresse(r.apres, b)) for b in boites])
        if boites:
            boite, etat = boites[0], api.etat(dossier)
            return {"type": "boite", "id": boite.id, "adresse": metier.adresse(r.apres, boite),
                    "contenu": boite.contenu, "tags": boite.tags, "risque": boite.risque,
                    "remarques": boite.remarques, "fiche": etat["boites"].get(boite.id),
                    "tubes": [t for t in etat["tubes"].values() if t["boite"] == boite.id]}
        tubes_nom = [t for t in r.apres.tubes if metier.normaliser(t.nom) == cle]
        if len(tubes_nom) > 1:
            raise Erreur("USAGE", f"Plusieurs tubes portent ce nom « {ref} » ; utilisez un ID ou une adresse.",
                         [dict(id=t.id, adresse=r.apres.adresse_tube(t)) for t in tubes_nom])
        try:
            tube = mouvements.trouver_tube(r.apres, ref)
        except Erreur:
            tube = None
        if tube:
            return {"type": "tube", "id": tube.id, "adresse": r.apres.adresse_tube(tube),
                    "nom": tube.nom, "type_echantillon": tube.type_echantillon, "statut": tube.statut,
                    "tags": tube.tags, "risque": tube.risque, "issu_de": tube.issu_de, "notes": tube.notes,
                    "fiche": api.etat(dossier)["tubes"].get(tube.id)}
        objets = [o for o in (api.etat(dossier).get("objets_poses") or {}).values()
                  if cle in (metier.normaliser(o["id"]), metier.normaliser(o["nom"]))]
        if len(objets) == 1:
            return {"type": "objet_pose", **objets[0]}
        if objets:
            raise Erreur("USAGE", f"Plusieurs objets portent ce nom « {ref} » ; utilisez un ID.", [o["id"] for o in objets])
        raise Erreur("INTROUVABLE", f"Aucun objet ne correspond exactement à « {ref} ».")
    if nom == "cryo_photo":
        lot, r = application.consulter(dossier)
        boite = metier.trouver_boite(r.apres, str(args["boite"]).strip())
        photo = lot.photos_boites.get(boite.id, "")
        if not photo:
            raise Erreur("INTROUVABLE", f"Aucune photo n'est enregistrée pour la boîte {boite.id}.")
        entete, contenu = photo.split(",", 1)
        return {"boite": boite.id, "adresse": metier.adresse(r.apres, boite),
                "contenu": boite.contenu, "image": contenu,
                "mime_type": entete.removeprefix("data:").removesuffix(";base64")}
    if nom == "cryo_plan":
        _lot, r = application.consulter(dossier)
        appareil = metier.trouver_appareil(r.apres, str(args["appareil"]))
        return api.rendu_appareil(r.apres, appareil)
    if nom == "cryo_libres":
        _lot, r = application.consulter(dossier)
        libres = metier.places_libres(r.apres, args.get("appareil") or None)
        limite = max(1, min(500, int(args.get("limite", 100))))
        adresses = [metier.adresse_de(r.apres, a.id, cle) for a, cle in libres[:limite]]
        return {"total": len(libres), "limite": limite, "adresses": adresses}
    if nom == "cryo_verifier":
        etat = api.etat(dossier)
        return {"revision": etat["revision"], "conflits": etat["conflits"],
                "changements_excel": etat["changements"], "avertissements": etat["avertissements"],
                "verrou": etat["verrou"], "excel_ouvert": etat["excel_ouvert"],
                "mouvements_en_attente": len(etat["mouvements"]),
                "salle_attente": len(etat["salle_attente"])}
    if nom == "cryo_stats":
        return api.calcul(dossier, {"calcul": "statistiques", "parametres": {}})
    if nom == "cryo_activite":
        return api.calcul(dossier, {"calcul": "activite", "parametres": args})
    if nom == "cryo_stocks":
        return api.calcul(dossier, {"calcul": "stocks", "parametres": {}})
    if nom == "cryo_a_eliminer":
        return api.calcul(dossier, {"calcul": "a_eliminer", "parametres": args})
    if nom == "cryo_faire_place":
        return api.calcul(dossier, {"calcul": "faire_place", "parametres": args})
    if nom == "cryo_controle":
        return api.calcul(dossier, {"calcul": "controle", "parametres": args})
    if nom == "cryo_historique":
        return api.calcul(dossier, {"calcul": "historique_liste", "parametres": {}})
    if nom == "cryo_historique_voir":
        return api.calcul(dossier, {"calcul": "historique_apercu", "parametres": {
            "sauvegarde": args["sauvegarde"], "q": args.get("q") or "", "limite": 100,
        }})
    if nom == "cryo_mouvements":
        _lot, r = application.consulter(dossier)
        return mouvements.en_attente(_lot)
    if nom == "cryo_salle_attente":
        _lot, r = application.consulter(dossier)
        return mouvements.dans_salle_attente(_lot)
    if nom == "cryo_ranger":
        tags = args.get("tags") or []
        if not isinstance(tags, list) or any(not isinstance(x, str) for x in tags):
            raise Erreur("USAGE", "tags doit être une liste de textes.")
        return _ecrire(dossier, auteur, "ranger", {"contenu": args["contenu"], "ou": args["ou"],
                                                     "tags": ", ".join(tags)}, args, session)
    if nom == "cryo_deplacer":
        return _ecrire(dossier, auteur, "deplacer", {"boite": args["boite"], "vers": args["vers"],
                                                       **{k: bool(args.get(k)) for k in ("echanger", "empiler", "avec_dessus")}},
                       args, session)
    if nom == "cryo_taguer":
        if not isinstance(args["objets"], list) or not isinstance(args["tags"], list):
            raise Erreur("USAGE", "objets et tags doivent être des listes de textes.")
        if any(not isinstance(x, str) for x in args["objets"] + args["tags"]):
            raise Erreur("USAGE", "objets et tags doivent contenir uniquement du texte.")
        objets = [str(x).strip() for x in args["objets"] if str(x).strip()]
        tags = [str(x).strip() for x in args["tags"] if str(x).strip()]
        if not objets or not tags:
            raise Erreur("USAGE", "Indiquez au moins un objet et un tag.")
        inv, ids = application.consulter(dossier)[1].apres, []
        for ref in objets:
            nom_tubes = [t for t in inv.tubes if metier.normaliser(t.nom) == metier.normaliser(ref)]
            if len(nom_tubes) > 1:
                raise Erreur("USAGE", f"Plusieurs tubes portent ce nom « {ref} » ; utilisez un ID ou une adresse.",
                             [t.id for t in nom_tubes])
            try:
                t = mouvements.trouver_tube(inv, ref)
            except Erreur:
                t = None
            ids += [t.id] if t else [b.id for b in metier.trouver_boites(inv, [ref])]
        return _ecrire(dossier, auteur, "modifier_lot", {"objets": list(dict.fromkeys(ids)), "ajouter_tags": tags}, args, session)
    if nom == "cryo_attendre":
        params = {"elements": args["elements"], "origine": args.get("origine") or "MCP"}
        return _ecrire(dossier, auteur, "ajouter_attente", params, args, session)
    if nom == "cryo_mises_a_jour":
        suivi, choix = mise_a_jour.Suivi(dossier), args.get("automatique")
        if not suivi.pyz:
            raise Erreur("USAGE", "Cette copie de Cryothèque ne se met pas à jour depuis cet onglet.")
        if choix:
            suivi.choisir(None if choix == "non" else choix)
        r = suivi.reglages()
        return {"installee": suivi.installee(), "automatique": r["canal"] if r["automatique"] else "non"}
    if nom == "cryo_tournees":
        return {"tournees": tournee.etat(dossier)["tournees"]}
    if nom == "cryo_tournee_recevoir":
        return _ecrire(dossier, auteur, "recevoir_tournee",
                       {"retour": tournee.deballer(args["retour"])[0], "garder": args.get("garder")}, args, session)
    if nom.startswith("cryo_labguru_"):
        cahier = labguru.Labguru(dossier)
        if nom == "cryo_labguru_chercher":
            if args["genre"] not in ("experiences", "boites"):
                raise Erreur("USAGE", "genre doit valoir « experiences » ou « boites ».")
            return cahier.chercher("boxes" if args["genre"] == "boites" else "experiments", args.get("q"))
        if nom == "cryo_labguru_boite":
            contenu, lignes = cahier.lire_boite(args["boite"])
            return {"boite": contenu, "tubes": lignes}
        if nom == "cryo_labguru_importer":
            fait = _ecrire(dossier, auteur, "importer_donnees",
                           cahier.parametres_import(args["boite"], args.get("appareil")), args, session)
            if fait["applique"]:
                pont_labguru.relier_importee(cahier, {"labguru": args["boite"]})
            return fait
        if nom == "cryo_labguru_liens":
            return pont_labguru.suivre(cahier)
        if nom == "cryo_labguru_comparer":
            return pont_labguru.comparer(cahier, args)
        if nom == "cryo_labguru_synchroniser":
            return pont_labguru.mener(cahier, args, auteur)
        if nom == "cryo_labguru_noter":
            if not isinstance(args["tubes"], list):
                raise Erreur("USAGE", "tubes doit être une liste d'identifiants.")
            return cahier.noter({"langue": "fr", **args})
    if nom == "cryo_enchainer":
        return _ecrire(dossier, auteur, "enchainer", {"actions": args["actions"]}, args, session)
    if nom == "cryo_action":
        return _ecrire(dossier, auteur, str(args["action"]), args.get("parametres") or {}, args, session)
    raise Erreur("USAGE", f"Outil inconnu : {nom}.")


def _reponse(id_, resultat=None, erreur=None, moderne=False):
    brut = {"jsonrpc": "2.0", "id": id_}
    if erreur:
        brut["error"] = erreur
    else:
        if moderne:
            resultat.setdefault("_meta", {})["io.modelcontextprotocol/serverInfo"] = INFO
        brut["result"] = resultat
    return brut


def traiter(message, dossier, auteur, etat_session):
    """Traite les cycles MCP modernes et à poignée de main sur stdio."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _reponse(message.get("id") if isinstance(message, dict) else None,
                        erreur={"code": -32600, "message": "Requête JSON-RPC invalide."})
    methode, params, ident = message["method"], message.get("params") or {}, message.get("id")
    if not isinstance(params, dict):
        return _reponse(ident, erreur={"code": -32602, "message": "params doit être un objet JSON."})
    notif = ident is None
    if notif and methode in ("initialize", "server/discover", "tools/list", "tools/call", "ping"):
        return None
    meta = params.get("_meta") or {} if isinstance(params, dict) else {}
    version_meta = meta.get("io.modelcontextprotocol/protocolVersion") if isinstance(meta, dict) else None
    moderne = etat_session.get("mode") == "moderne"
    if methode == "server/discover":
        if etat_session.get("mode") == "legacy":
            return _reponse(ident, erreur={"code": -32600, "message": "Ce processus utilise le cycle MCP à poignée de main."})
        if version_meta and version_meta != VERSION_MODERNE:
            return _reponse(ident, erreur={"code": -32022, "message": "Version MCP non prise en charge.",
                                           "data": {"supported": list(VERSIONS), "requested": version_meta}})
        return _reponse(ident, {"resultType": "complete", "supportedVersions": list(VERSIONS),
                                "capabilities": {"tools": {}},
                                "_meta": {"io.modelcontextprotocol/serverInfo": INFO},
                                "instructions": "Les lectures sont immédiates. Pour toute écriture, commencer par appliquer=false, puis fournir l'empreinte apercu avec appliquer=true. cryo_actions décrit toutes les actions possibles. Pour plusieurs actions, un seul cryo_enchainer."}, moderne=True)
    if methode == "initialize":
        if moderne:
            return _reponse(ident, erreur={"code": -32600, "message": "Ce processus utilise le cycle MCP moderne."})
        version = str(params.get("protocolVersion") or "")
        if version not in VERSIONS_LEGACY:
            return _reponse(ident, erreur={"code": -32602, "message": "Version MCP non prise en charge.",
                                           "data": {"versions": list(VERSIONS_LEGACY)}})
        etat_session["mode"], etat_session["version"] = "legacy", version
        etat_session["initialise"] = True
        return _reponse(ident, {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                                "serverInfo": INFO,
                                "instructions": "Les lectures sont immédiates. Pour toute écriture, commencer par appliquer=false, puis fournir l'empreinte apercu avec appliquer=true. cryo_actions décrit toutes les actions possibles. Pour plusieurs actions, un seul cryo_enchainer."})
    if methode in ("notifications/initialized", "notifications/cancelled", "notifications/progress"):
        return None
    if moderne:
        if not version_meta:
            return _reponse(ident, erreur={"code": -32602, "message": "Le champ _meta.io.modelcontextprotocol/protocolVersion est requis."})
        if version_meta != VERSION_MODERNE:
            return _reponse(ident, erreur={"code": -32022, "message": "Version MCP non prise en charge.",
                                           "data": {"supported": list(VERSIONS), "requested": version_meta}})
    elif version_meta == VERSION_MODERNE:
        if etat_session.get("mode") == "legacy":
            return _reponse(ident, erreur={"code": -32600, "message": "Ce processus utilise le cycle MCP à poignée de main."})
        etat_session["mode"], moderne = "moderne", True
    elif etat_session.get("mode") == "moderne":
        return _reponse(ident, erreur={"code": -32602, "message": "Chaque requête moderne doit déclarer sa version dans _meta."})
    if methode == "ping":
        return _reponse(ident, {"resultType": "complete"} if moderne else {}, moderne=moderne)
    if not moderne and not etat_session.get("initialise"):
        if notif:
            return None
        return _reponse(ident, erreur={"code": -32002, "message": "Le serveur n'est pas initialisé."})
    if methode == "tools/list":
        resultat = {"tools": _outils_autorises(etat_session)}
        if moderne:
            resultat["resultType"] = "complete"
        return _reponse(ident, resultat, moderne=moderne)
    if methode == "tools/call":
        nom, args = params.get("name"), params.get("arguments") or {}
        try:
            if not isinstance(args, dict):
                raise Erreur("USAGE", "Les arguments de l'outil doivent être un objet JSON.")
            if nom not in {outil["name"] for outil in _outils_autorises(etat_session)}:
                raise Erreur("ACCES", "Cet outil n'est pas autorisé pour ce branchement.")
            if nom == "cryo_photo" and args.get("boite") not in etat_session.get("photos", []):
                raise Erreur("ACCES", "La photo de cette boîte n'est pas autorisée.")
            if nom == "cryo_photo":
                photo = _appeler(dossier, auteur, str(nom), args)
                image = photo.pop("image")
                mime_type = photo.pop("mime_type")
                photo = _filtrer_champs(photo, set(etat_session.get("masques", [])))
                contenu = [{"type": "text", "text": json.dumps(photo, ensure_ascii=False)}]
                contenu.append({"type": "image", "data": image, "mimeType": mime_type})
                resultat = {"content": contenu, "isError": False}
                if moderne:
                    resultat["structuredContent"] = photo
                    resultat["resultType"] = "complete"
                return _reponse(ident, resultat, moderne=moderne)
            donnees = _filtrer_champs(_executer(dossier, auteur, str(nom), args, etat_session), set(etat_session.get("masques", [])))
            return _reponse(ident, _resultat(donnees, moderne=moderne),
                            moderne=moderne)
        except Erreur as e:
            details = _filtrer_champs(e.details, set(etat_session.get("masques", [])))
            return _reponse(ident, _resultat({"erreur": e.code, "message": e.message, "details": details}, True, moderne),
                            moderne=moderne)
        except (KeyError, TypeError, ValueError) as e:
            return _reponse(ident, _resultat({"erreur": "USAGE", "message": f"Arguments invalides : {e}"}, True, moderne),
                            moderne=moderne)
        except Exception as e:
            return _reponse(ident, _resultat({"erreur": "ERREUR", "message": f"Échec de l'outil : {e}"}, True, moderne),
                            moderne=moderne)
    if notif:
        return None
    return _reponse(ident, erreur={"code": -32601, "message": f"Méthode MCP inconnue : {methode}."})


def lancer(dossier, auteur, ecriture=False, photos=(), masques=(), avec_labguru=False):
    """Boucle stdio : une ligne JSON-RPC par message et aucune sortie parasite."""
    session = {"mode": None, "initialise": False, "version": None,
               "ecriture": ecriture, "photos": photos, "masques": masques, "labguru": avec_labguru,
               "annulation": application.SessionAnnulation()}
    session["annulation"].carnet = True
    if ecriture:
        gestes.de(dossier).reprendre(auteur)
        # Un client pressé coupe le programme juste après avoir fermé l'entrée : ce qui est noté finit d'abord d'entrer
        # dans les classeurs. S'il insiste, rien n'est perdu : l'ouverture suivante le reprend.
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    ressources.figer()  # une mise à jour peut remplacer le programme pendant une longue session
    try:
        _boucle(dossier, auteur, session)
    finally:
        gestes.fermer()


def _boucle(dossier, auteur, session):
    for ligne in sys.stdin.buffer:
        if len(ligne) > 8_000_000:
            sys.stdout.write(json.dumps(_reponse(None, erreur={"code": -32700, "message": "Message trop volumineux."})) + "\n")
            sys.stdout.flush()
            continue
        try:
            message = json.loads(ligne)
            reponse = traiter(message, dossier, auteur, session)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            reponse = _reponse(None, erreur={"code": -32700, "message": "JSON invalide."})
        if reponse is not None:
            texte = json.dumps(reponse, ensure_ascii=False, separators=(",", ":"), default=str)
            # Un demi-caractère venu de la demande (« \\ud800 ») repart écrit en toutes lettres, au lieu d'arrêter le branchement.
            sys.stdout.write(texte.encode("utf-8", "backslashreplace").decode("utf-8") + "\n")
            sys.stdout.flush()
