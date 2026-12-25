"""La commande « cryotheque », utilisée par les IA et les scripts.

Toute écriture est un essai à blanc tant que --appliquer n'est pas donné.
"""

import argparse
import base64
import getpass
import hashlib
import json
import os
import sys
from pathlib import Path

from modeles.generateur.ecriture import mise_en_page

from . import (application, export, fenetre, gabarits, historique, importation, initialisation, labguru, lecture, metier, migration, mise_a_jour, mouvements, noms_reseau, mcp, pdf,
               pistes, placement, pont_labguru, recherche, revue, sauvegarde, serveur, statistiques, stockage, structure, tournee, tri)
from .erreurs import Erreur


def _commun():
    c = argparse.ArgumentParser(add_help=False)
    c.add_argument("--dossier", "-d", default=argparse.SUPPRESS,
                   help="dossier de l'inventaire (sinon $CRYOTHEQUE_DOSSIER ou dossier courant)")
    c.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="sortie JSON")
    return c


def _ecriture():
    c = argparse.ArgumentParser(add_help=False)
    c.add_argument("--appliquer", action="store_true", help="écrire réellement (sinon essai à blanc)")
    c.add_argument("--apercu", help="empreinte de l'essai à blanc validé")
    c.add_argument("--auteur", default=os.environ.get("CRYOTHEQUE_AUTEUR") or getpass.getuser())
    c.add_argument("--garder", action="append", default=[], metavar="OBJET=CHOIX",
                   help="trancher un conflit Excel, ex. BX17=plan")
    c.add_argument("--reprendre-verrou", action="store_true", help="reprendre un verrou abandonné")
    return c


def _afficher_tournee(r):
    for x in r["resultat"]["rapport"]:
        print(f"  {x['etat']:<10} {x['uid']}  {x['quand'][:16]} {x['auteur']} · {x['action']}" + (f" · {x['raison']}" if x["raison"] else ""))
    print("Mouvements refaits." if r["applique"] else f"Rien n'a été écrit. Pour appliquer : --appliquer --apercu {r['apercu']}")


def analyseur():
    commun, ecr = _commun(), _ecriture()
    p = argparse.ArgumentParser(prog="cryotheque", parents=[commun],
                                description="Inventaire des congélateurs du labo.")
    s = p.add_subparsers(dest="commande", required=True, metavar="commande")

    def lecture(nom, aide):
        return s.add_parser(nom, help=aide, parents=[commun])

    def ecriture(nom, aide):
        return s.add_parser(nom, help=aide, parents=[commun, ecr])

    c = lecture("chercher", "recherche dans les boîtes et les tubes")
    c.add_argument("texte", nargs="*")
    c.add_argument("--tag", action="append", default=[])
    c.add_argument("--ou", action="store_true", help="au moins un des tags (par défaut : tous)")
    c.add_argument("--sauf-tag", action="append", default=[], help="exclure les objets portant ce tag (répéter si besoin)")
    c.add_argument("--inclure-anciens", action="store_true", help="inclure les tubes épuisés, jetés, perdus et à la corbeille")
    c = lecture("ou", "décrit un emplacement et son contenu")
    c.add_argument("adresse")
    c = lecture("plan", "plan d'un appareil en texte")
    c.add_argument("appareil")
    c = lecture("libres", "places libres")
    c.add_argument("--appareil")
    c = lecture("importer-ancien", "crée un inventaire à partir d'un ancien classeur de plans (jamais modifié)")
    c.add_argument("source", help="ancien classeur, par ex. « -80°C PLANS.xlsx »")
    c.add_argument("--vers", required=True, help="dossier neuf où écrire le nouvel inventaire")
    c.add_argument("--nom", help="nom de l'inventaire")
    c = lecture("analyser-ancien", "signale les ambiguïtés d'un ancien plan sans le modifier")
    c.add_argument("source", help="ancien classeur .xlsx à examiner")
    c = lecture("initialiser", "crée un nouvel inventaire vide avec un identifiant indépendant")
    c.add_argument("--vers", required=True, help="nouveau dossier de l'inventaire")
    c.add_argument("--langue", choices=("fr", "en"), default="fr")
    c.add_argument("--nom", help="nom du laboratoire ou de l'inventaire")
    c = lecture("dupliquer", "copie un inventaire complet sous une identité indépendante")
    c.add_argument("--vers", required=True, help="nouveau dossier de la copie indépendante")
    c.add_argument("--nom", help="nom du nouvel inventaire")
    c = lecture("sauvegarder-complet", "crée une archive complète dans un nouveau fichier")
    c.add_argument("--vers", required=True, help="nouveau fichier .zip hors du dossier de travail")
    c = lecture("restaurer-copie", "restaure une sauvegarde dans un dossier neuf")
    c.add_argument("--fichier", required=True, help="archive de sauvegarde complète")
    c.add_argument("--vers", required=True, help="nouveau dossier de restauration")
    lecture("verifier", "saisies Excel en attente, conflits, verrous")
    c = lecture("stats", "remplissage, tags et évolution de l'inventaire")
    c.add_argument("--sortie", help="exporter les statistiques en Excel (.xlsx)")
    for nom, aide in (("plan-tri", "prévisualiser le tri d'une boîte et les mouvements physiques"),
                      ("trier-boite", "réordonner les tubes d'une boîte après les mouvements physiques")):
        c = ecriture(nom, aide) if nom == "trier-boite" else lecture(nom, aide)
        c.add_argument("--boite", required=True)
        c.add_argument("--critere", choices=tri.CRITERES, default="nom")
        c.add_argument("--resserrer", action="store_true", help="remplir à partir de la première position")
        c.add_argument("--garder-groupes", action="store_true", help="garder les groupes de tubes ensemble")
    c = lecture("journal", "historique des modifications")
    c.add_argument("--depuis", help="date AAAA-MM-JJ")
    c.add_argument("--objet")
    lecture("historique", "liste les états des classeurs conservés avant les écritures")
    c = ecriture("reprendre-copie", "remplacer l'inventaire ouvert par une sauvegarde, avec son historique")
    c.add_argument("--fichier", required=True, help="archive de sauvegarde complète")
    c = lecture("historique-voir", "consulte un inventaire tel qu'il était dans une sauvegarde")
    c.add_argument("sauvegarde")
    c.add_argument("--q", default="", help="filtrer sur un ID, un nom ou une adresse")
    c.add_argument("--debut", type=int, default=0)
    c.add_argument("--limite", type=int, default=50)

    c = ecriture("ranger", "ranger une nouvelle boîte")
    c.add_argument("--contenu", required=True)
    c.add_argument("--ou", required=True, help="adresse, ou premiere-libre[:APPAREIL]")
    c.add_argument("--tags", default="")
    c.add_argument("--remarques", default="")
    c = ecriture("deplacer", "déplacer une boîte")
    c.add_argument("boite")
    c.add_argument("--vers", required=True)
    c.add_argument("--echanger", action="store_true")
    for nom, aide in (("taguer", "ajouter des tags"), ("detaguer", "enlever des tags")):
        c = ecriture(nom, aide)
        c.add_argument("boites", nargs="+", help="ID, adresses ou motifs (FIFI-2-3-*)")
        c.add_argument("--tag", action="append", required=True)
    c = ecriture("modifier", "changer le contenu ou les remarques d'une boîte")
    c.add_argument("boite")
    c.add_argument("--contenu")
    c.add_argument("--remarques")
    c = ecriture("retirer", "mettre une boîte à la corbeille")
    c.add_argument("boite")
    c = ecriture("restaurer", "sortir une boîte de la corbeille")
    c.add_argument("id")
    c.add_argument("--vers")
    c = ecriture("restaurer-historique", "restaurer un objet ou tout l'inventaire depuis une sauvegarde")
    c.add_argument("sauvegarde")
    cible = c.add_mutually_exclusive_group(required=True)
    cible.add_argument("--tout", action="store_true", help="restaurer l'inventaire complet")
    cible.add_argument("--objet", help="restaurer un ID de boîte ou de tube")
    c.add_argument("--type", choices=("boite", "tube"), help="type de l'objet donné avec --objet")
    c.add_argument("--empreinte-source", help="empreinte donnée par historique-voir")
    ecriture("synchroniser", "intégrer les saisies faites dans Excel")
    c = ecriture("placer", "ranger plusieurs tubes depuis une liste (.xlsx, .csv, ou texte collé)")
    c.add_argument("--fichier", help="fichier .xlsx ou .csv (1re ligne : en-têtes, ou une colonne de noms)")
    c.add_argument("--liste", help="noms séparés par des retours à la ligne ; « ×3 » pour 3 aliquots")
    c.add_argument("--boite", help="boîte (ID ou adresse) ; sinon la meilleure suggestion")
    c.add_argument("--position", help="position de départ, ex. A1")
    c.add_argument("--type", default="", help="type d'échantillon commun")
    c.add_argument("--tags", default="", help="tags communs")
    c.add_argument("--congele", default="", help="date de congélation commune (AAAA-MM-JJ)")
    c.add_argument("--nouvelle-ligne", action="store_true", help="chaque groupe commence une rangée")
    c = lecture("suggerer", "boîtes proposées pour ranger des tubes, avec les raisons")
    c.add_argument("--nombre", type=int, default=1)
    c.add_argument("--tags", default="")
    c.add_argument("--type", default="")
    c.add_argument("--nom", action="append", default=[], help="nom d'exemple (noms proches)")
    c.add_argument("--appareil")
    c = lecture("exporter-plans-spatiaux", "créer des plans autonomes dans un dossier de contrôle neuf")
    c.add_argument("--sortie", required=True, help="nouveau dossier extérieur à l'inventaire")
    c = lecture("exporter", "exporter des tubes ou préparer une revue annuelle")
    c.add_argument("--format", choices=("xlsx", "csv", "revue", "archive"), default="xlsx")
    c.add_argument("--sortie", required=True, help="fichier à écrire")
    for x in ("appareil", "boite", "tag", "q"):
        c.add_argument(f"--{x}")
    c = lecture("gabarits", "partager des modèles d'appareils, de racks ou de boîtes")
    sg = c.add_subparsers(dest="action_gabarit", required=True)
    c = sg.add_parser("exporter", parents=[commun], help="écrire un modèle JSON partageable")
    c.add_argument("--type", choices=("appareil", "rack", "boite"), required=True)
    c.add_argument("--id", required=True)
    c.add_argument("--sortie", required=True)
    c = sg.add_parser("importer", parents=[commun, ecr], help="prévisualiser puis importer une bibliothèque JSON")
    c.add_argument("--fichier", required=True)
    lecture("pdf", "recréer « Plans (consultation).pdf » (lecture sur téléphone)")
    lecture("mouvements", "demandes en attente dans l'onglet Mouvements de Détails.xlsx")
    lecture("salle-attente", "boîtes à ranger en attente d'un emplacement")
    c = ecriture("importer", "importer un tableau ou remplacer l'inventaire depuis une archive Cryothèque")
    c.add_argument("--fichier", required=True, help="CSV, classeur Excel, archive .zip ou dossier Cryothèque")
    c.add_argument("--mode", choices=("ajouter", "remplacer"), default="ajouter")
    c.add_argument("--colonnes", default="{}", help='correspondance JSON, ex. \'{"nom":0,"boite":1}\'')
    c.add_argument("--boite", help="boîte cible par défaut pour les tubes")
    c.add_argument("--appareil", help="appareil pour les nouvelles boîtes")
    c.add_argument("--sans-creer-boites", action="store_false", dest="creer_boites",
                   help="signaler les boîtes inconnues au lieu de les créer")
    c.set_defaults(creer_boites=True)
    c = ecriture("attendre", "ajouter une ou plusieurs boîtes à la salle d'attente")
    c.add_argument("--contenu", action="append", default=[], help="contenu d'une boîte à ranger (répéter pour plusieurs)")
    c.add_argument("--fichier", help="CSV ou classeur Excel avec colonnes Contenu/Nom, Tags et Origine optionnelles")
    c.add_argument("--tags", default="", help="tags communs, séparés par des virgules")
    c.add_argument("--origine", default="commande", help="provenance de la demande")
    c = ecriture("traiter-mouvements", "appliquer (ou refuser) les demandes de l'onglet Mouvements")
    c.add_argument("--ligne", type=int, action="append", help="n° de ligne Excel à appliquer (défaut : toutes)")
    c.add_argument("--refuser", action="append", default=[], metavar="LIGNE=MOTIF")
    c = ecriture("traiter-revue-annuelle", "prévisualiser ou appliquer les décisions d'une revue annuelle")
    c.add_argument("--fichier", required=True, help="classeur rempli depuis l'export « revue »")
    c = ecriture("action", "toute action de l'interface (appareils, racks, tags, types, tubes…)")
    c.add_argument("nom", help="ex. creer_appareil, ajouter_rack, modifier_tag, fusionner_tags, ajouter_champ")
    c.add_argument("--parametres", default="{}", help='paramètres en JSON, ex. \'{"tag": "Alice", "nom": "Alice M"}\'')
    c = lecture("actions", "liste toutes les actions et leurs paramètres")
    c.add_argument("--groupe", help="un seul groupe, par exemple tubes")
    lecture("configuration", "appareils (description), gabarits, tags, catégories, types et champs, modèles")
    lecture("reparer", "achever un enregistrement interrompu")
    c = lecture("ouvrir", "ouvrir l'interface, dans le navigateur ou dans sa propre fenêtre")
    c.add_argument("--auteur", default=os.environ.get("CRYOTHEQUE_AUTEUR") or getpass.getuser())
    c.add_argument("--port", type=int, default=0)
    c.add_argument("--sans-navigateur", action="store_true")
    c.add_argument("--arret-auto", action="store_true", help="s'arrêter quand la page est fermée")
    c.add_argument("--fenetre", action="store_true",
                   help="s'ouvrir comme une application : fenêtre sans barre d'adresse, erreurs dans une boîte de dialogue")
    c.add_argument("--entretien", action="store_true",
                   help="met classeurs, lanceurs et guides à niveau, sans ouvrir l'application (après une mise à jour)")
    c.add_argument("--essai", action="store_true",
                   help="vérifier seulement que cette version sait ouvrir l'inventaire (utilisé par la mise à jour)")
    c = lecture("partager", "servir l'interface aux appareils d'un réseau privé")
    c.add_argument("--port", type=int, default=8765)
    c.add_argument("--certificat", help="certificat TLS PEM (active HTTPS, requis pour la caméra mobile)")
    c.add_argument("--cle-privee", help="clé privée TLS PEM correspondante")
    c = lecture("tournee-preparer", "copie de l'inventaire pour un téléphone qui part là où il n'y a pas de réseau (non chiffrée)")
    c.add_argument("fichier", help="nouveau fichier .txt")
    c = ecriture("tournee-recevoir", "refait les mouvements rapportés par le téléphone (retour non chiffré)")
    c.add_argument("fichier", help="fichier de retour, .txt")
    c.add_argument("--retenir", dest="retenus", action="append", metavar="UID", help="ne refaire que ces mouvements (sinon : tous ceux sans conflit)")
    c = lecture("labguru-chercher", "cherche des expériences ou des boîtes dans le Labguru relié à cet ordinateur")
    c.add_argument("genre", choices=("experiences", "boites"))
    c.add_argument("texte", nargs="*")
    c = lecture("labguru-boite", "lit les tubes d'une boîte Labguru")
    c.add_argument("numero")
    c = ecriture("labguru-importer", "importe une boîte Labguru dans l'inventaire")
    c.add_argument("numero")
    c.add_argument("--appareil", default="", help="appareil où la ranger (sinon la première place libre)")
    c = ecriture("labguru-noter", "ajoute un tableau de tubes à une expérience Labguru (ajout définitif)")
    c.add_argument("experience")
    c.add_argument("tubes", nargs="+", help="ID des tubes")
    c.add_argument("--langue", choices=("fr", "en"), default="fr")
    c = lecture("mises-a-jour", "version installée, dernière version publiée et choix des mises à jour automatiques")
    c.add_argument("--automatique", choices=("stable", "essai", "non"),
                   help="recevoir seul les versions stables, les dernières versions (essai), ou aucune ; vaut pour tout le dossier")
    c.add_argument("--installer", action="store_true", help="installer maintenant la dernière version de ce choix")
    lecture("labguru-liens", "liste les boîtes reliées à Labguru et ce qui a changé ici depuis")
    c = ecriture("labguru-synchroniser", "compare une boîte à sa jumelle dans Labguru, puis met les deux d'accord (la crée au besoin)")
    c.add_argument("boite", help="ID ou adresse")
    c.add_argument("--labguru", type=int, metavar="NUMÉRO", help="boîte Labguru existante à relier")
    c.add_argument("--lieu", type=int, metavar="NUMÉRO", help="lieu de rangement dans Labguru")
    c.add_argument("--choix", action="append", default=[], metavar="CLÉ=ici|la|",
                   help="ici : l'inventaire a raison ; la : Labguru a raison ; vide : ne rien faire")
    c = lecture("mcp", "serveur local MCP sur stdio pour les IA compatibles")
    c.add_argument("--auteur", default=os.environ.get("CRYOTHEQUE_AUTEUR") or getpass.getuser())
    c.add_argument("--autoriser-ecriture", action="store_true", help="exposer les outils d’écriture avec aperçu")
    c.add_argument("--photo", action="append", default=[], metavar="ID", help="autoriser la photo de cette boîte")
    c.add_argument("--masquer-champ", action="append", default=[], metavar="NOM", help="retirer ce champ des réponses")
    c.add_argument("--labguru", action="store_true", help="exposer aussi le Labguru relié à cet ordinateur")
    return p


# --- Affichage --------------------------------------------------------------------

def _decrire_effet(e):
    ou = f" ({e['adresse']})" if e["adresse"] and e["adresse"] != e["objet"] else ""
    if e["champ"] == "création":
        texte = f"nouvelle boîte « {e['apres']} »"
    elif e["champ"] == "retrait":
        texte = f"« {e['avant']} » mise à la corbeille"
    elif e["champ"] == "tag créé":
        return f"  nouveau tag « {e['apres']} »  [{e['origine']}]"
    elif e["champ"].endswith(" : création"):
        texte = f"ajout ({e['champ'].split(' : ')[0]}) « {e['apres']} »"
    elif e["champ"].endswith(" : retrait"):
        texte = f"retrait ({e['champ'].split(' : ')[0]}) « {e['avant']} »"
    else:
        texte = f"{e['champ']} : « {e['avant']} » → « {e['apres']} »"
    return f"  {e['objet']}{ou} : {texte}  [{e['origine']}]"


def _decrire_conflit(c):
    lignes = [f"  [{c['type']}] {c['message']}"]
    if c["choix"]:
        lignes.append("     → " + "  ou  ".join(f'--garder "{c["objet"]}={x}"' for x in c["choix"]))
    return "\n".join(lignes)


def _afficher_ecriture(r):
    if not r["effets"] and not r.get("resultat"):
        print("Aucun changement.")
    elif r["effets"]:
        print("Enregistré :" if r["applique"] else "Essai à blanc — voici ce qui changerait :")
        for e in r["effets"]:
            print(_decrire_effet(e))
    if r.get("resultat") and not r["effets"]:
        donnees = r["resultat"] if isinstance(r["resultat"], list) else [r["resultat"]]
        print(("Enregistré dans la salle d'attente :" if r["applique"]
               else "Essai à blanc — demandes qui seraient ajoutées :"))
        for item in donnees:
            print(f"  {item.get('id', '')} · {item.get('contenu', '')}" if isinstance(item, dict)
                  else f"  {item}")
    for a in r["avertissements"]:
        print(f"  ⚠ {a}")
    if r["applique"]:
        print(f"Opération {r['operation']}.")
    elif r["effets"] or r.get("resultat"):
        print(f"Rien n'a été écrit. Pour appliquer : même commande avec --appliquer --apercu {r['apercu']}")


def _afficher_import(r):
    resultat = r.get("resultat") or {}
    if resultat.get("mode") == "remplacer":
        compte = resultat.get("cree", {})
        print(f"{resultat.get('inventaire', 'Inventaire')} : {compte.get('appareils', 0)} appareil(s), "
              f"{compte.get('boites', 0)} boîte(s), {compte.get('tubes', 0)} tube(s).")
    else:
        print(f"{len(resultat.get('cree', []))} ligne(s) créée(s), "
              f"{resultat.get('boites_creees', 0)} boîte(s), {resultat.get('tubes_crees', 0)} tube(s), "
              f"{len(resultat.get('ignores', []))} ignorée(s), {len(resultat.get('erreurs', []))} erreur(s), "
              f"{resultat.get('a_verifier', 0)} À vérifier.")
        for erreur in resultat.get("erreurs", [])[:20]:
            print(f"  Ligne {erreur['ligne']} : {erreur['motif']}")
    if r.get("applique"):
        print(f"Enregistré — opération {r['operation']}.")
    elif r.get("effets"):
        print(f"Rien n'a été écrit. Pour appliquer : même commande avec --appliquer --apercu {r['apercu']}")
    else:
        print("Aucun changement à enregistrer.")


def _afficher_gabarits(r):
    resultat = r.get("resultat") or {}
    print(f"{resultat.get('crees', 0)} création(s), {resultat.get('reutilises', 0)} réutilisation(s).")
    for modele in resultat.get("modeles", []):
        suffixe = f" · renommé depuis {modele['nom_source']}" if modele.get("nom_source") else ""
        print(f"  {modele.get('type')} · {modele.get('nom')} : {modele.get('action')}{suffixe}")
    if r.get("applique"):
        print(f"Enregistré — opération {r['operation']}.")
    elif r.get("effets"):
        print(f"Rien n'a été écrit. Pour appliquer : même commande avec --appliquer --apercu {r['apercu']}")
    else:
        print("Aucun changement à enregistrer.")


# --- Commandes -----------------------------------------------------------------------

def _resolutions(liste):
    res = {}
    for item in liste:
        cle, sep, choix = item.rpartition("=")
        if not sep or not cle:
            raise Erreur("USAGE", f"--garder attend OBJET=CHOIX, reçu « {item} ».")
        res[cle] = choix.strip().casefold()
    return res


def _operation(a, dossier=None):
    """Fonction à appliquer au contexte pour la commande d'écriture demandée."""
    def decrire(ctx, b):
        return dict(id=b.id, adresse=metier.adresse(ctx.inv, b))

    if a.commande == "ranger":
        return lambda ctx: decrire(ctx, metier.ranger(
            ctx.inv, a.contenu, a.ou, a.tags.split(","), ctx.ids_pris(), remarques=a.remarques))
    if a.commande == "deplacer":
        return lambda ctx: decrire(ctx, metier.deplacer(ctx.inv, a.boite, a.vers, a.echanger))
    if a.commande in ("taguer", "detaguer"):
        tags = [t for x in a.tag for t in x.split(",")]
        return lambda ctx: [decrire(ctx, b) for b in
                            metier.taguer(ctx.inv, a.boites, tags, a.commande == "detaguer")]
    if a.commande == "modifier":
        return lambda ctx: decrire(ctx, metier.modifier(ctx.inv, a.boite, a.contenu, remarques=a.remarques))
    if a.commande == "retirer":
        def retirer(ctx):
            b = ctx.retirer(a.boite)
            return dict(id=b.id)
        return retirer
    if a.commande == "restaurer":
        return lambda ctx: decrire(ctx, ctx.restaurer(a.id, a.vers))
    if a.commande == "restaurer-historique":
        from . import api
        return api._operation("restaurer_historique", dict(
            sauvegarde=a.sauvegarde, tout=a.tout, objet=a.objet, type_objet=a.type,
            empreinte=a.empreinte_source), dossier=dossier)
    if a.commande == "tournee-recevoir":
        from . import api
        retour = tournee.deballer(Path(a.fichier).read_text(encoding="utf-8"))[0]
        return api._operation("recevoir_tournee", dict(retour=retour, garder=a.retenus), dossier=dossier)
    if a.commande == "labguru-importer":
        parametres = labguru.Labguru(dossier).parametres_import(a.numero, a.appareil)
        return lambda ctx: importation.appliquer(ctx, parametres)
    if a.commande == "importer":
        chemin = Path(a.fichier)
        parametres = dict(mode=a.mode, nom=chemin.name, boite=a.boite or "", appareil=a.appareil or "",
                          creer_boites=a.creer_boites)
        if a.mode == "remplacer":
            if chemin.is_dir():
                try:
                    parametres["fichiers"] = [dict(nom=nom, contenu=(chemin / nom).read_bytes())
                                              for nom in importation.classeurs_du_dossier(chemin)]
                except OSError as e:
                    raise Erreur("FICHIERS_INVALIDES", f"Dossier Cryothèque illisible : {e}")
            else:
                try:
                    parametres["contenu"] = chemin.read_bytes()
                except OSError as e:
                    raise Erreur("FICHIERS_INVALIDES", f"Fichier d'import illisible : {e}")
            return lambda ctx: importation.appliquer(ctx, parametres)
        if chemin.is_dir():
            raise Erreur("USAGE", "Pour ajouter des éléments, choisissez un fichier CSV ou Excel.")
        try:
            brut = importation.lire(chemin.name, chemin.read_bytes())
        except OSError as e:
            raise Erreur("FICHIERS_INVALIDES", f"Fichier d'import illisible : {e}")
        if brut["type"] != "tableau":
            raise Erreur("USAGE", "Une archive Cryothèque complète doit être importée avec --mode remplacer.")
        try:
            correspondance = {**brut["correspondance"], **json.loads(a.colonnes)}
        except (json.JSONDecodeError, TypeError):
            raise Erreur("USAGE", "--colonnes doit être un objet JSON avec les clés de colonnes et leurs numéros.")
        parametres["lignes"] = importation.canoniser(brut["lignes"], correspondance)
        return lambda ctx: importation.appliquer(ctx, parametres)
    if a.commande == "gabarits" and a.action_gabarit == "importer":
        try:
            contenu = Path(a.fichier).read_bytes()
        except OSError as e:
            raise Erreur("FICHIERS_INVALIDES", f"Fichier de gabarits illisible : {e}")
        bibliotheque = gabarits.lire(contenu)
        def importer_gabarits(ctx):
            ctx.signature_details.append(dict(gabarits=hashlib.sha256(contenu).hexdigest()))
            return gabarits.appliquer(ctx.inv, bibliotheque)
        return importer_gabarits
    if a.commande == "placer":
        if bool(a.fichier) == bool(a.liste):
            raise Erreur("USAGE", "Donnez --fichier ou --liste.")
        lignes = (placement.lire_fichier(a.fichier, Path(a.fichier).read_bytes()) if a.fichier
                  else placement.tableau(a.liste.replace("\\n", "\n")))
        communs = dict(type=a.type, tags=a.tags, congele=a.congele)
        return lambda ctx: [dict(id=t.id, nom=t.nom, adresse=ctx.inv.adresse_tube(t)) for t in placement.placer(
            ctx.inv, lignes, a.boite, a.position, a.nouvelle_ligne, communs)]
    if a.commande == "traiter-mouvements":
        refus = dict(x.split("=", 1) if "=" in x else (x, "") for x in a.refuser)
        return lambda ctx: mouvements.traiter(ctx, a.ligne, refus)
    if a.commande == "attendre":
        elements = []
        if a.fichier:
            try:
                elements.extend(mouvements.lire_import(a.fichier, Path(a.fichier).read_bytes()))
            except OSError as e:
                raise Erreur("FICHIERS_INVALIDES", f"Fichier d'attente illisible : {e}")
        elements.extend(dict(contenu=x, tags=a.tags, origine=a.origine) for x in a.contenu)
        if not elements:
            raise Erreur("USAGE", "Donnez --contenu ou --fichier.")
        return lambda ctx: mouvements.ajouter_attentes(ctx, elements, a.origine)
    if a.commande == "traiter-revue-annuelle":
        try:
            contenu = Path(a.fichier).read_bytes()
        except OSError as e:
            raise Erreur("FICHIERS_INVALIDES", f"Fichier de revue illisible : {e}")
        return lambda ctx: revue.appliquer(ctx, contenu)
    if a.commande == "trier-boite":
        def trier(ctx):
            plan = tri.calculer(ctx.inv, a.boite, a.critere, a.resserrer, a.garder_groupes)
            if not plan["mouvements"]:
                return []
            return metier.modifier_tubes(ctx.inv, plan["modifications"])
        return trier
    if a.commande == "action":
        from . import api
        try:
            parametres = json.loads(a.parametres)
        except ValueError as e:
            raise Erreur("USAGE", f"--parametres n'est pas du JSON valide : {e}")
        return api._operation(a.nom, parametres)
    return None  # synchroniser


def lancer(a):
    dossier = lecture.dossier_inventaire(
        Path(getattr(a, "dossier", None) or os.environ.get("CRYOTHEQUE_DOSSIER") or "."))
    en_json = getattr(a, "json", False)

    def sortir(donnees, afficher):
        if en_json:
            print(json.dumps(donnees, ensure_ascii=False, indent=1, default=str))
        else:
            afficher()

    if a.commande == "actions":
        from . import actions
        liste = actions.decrire(a.groupe)
        sortir(liste, lambda: print("\n".join(
            f"{x['nom']} — {x['description']}\n    " + ", ".join([p + "*" for p in x["obligatoires"]] + x["facultatifs"])
            for x in liste["actions"])))
        return
    if a.commande == "initialiser":
        chemin = initialisation.creer(a.vers, a.langue, a.nom)
        sortir(dict(dossier=str(chemin)), lambda: print(f"Inventaire initialisé dans : {chemin}"))
        return 0

    if a.commande == "dupliquer":
        chemin = initialisation.dupliquer(dossier, a.vers, a.nom)
        sortir(dict(dossier=str(chemin)), lambda: print(f"Copie indépendante créée dans : {chemin}"))
        return 0

    if a.commande == "sauvegarder-complet":
        chemin = sauvegarde.creer(dossier, a.vers)
        sortir(dict(archive=str(chemin)), lambda: print(f"Sauvegarde créée : {chemin}"))
        return 0

    if a.commande == "restaurer-copie":
        chemin = sauvegarde.restaurer(a.fichier, a.vers)
        sortir(dict(dossier=str(chemin)), lambda: print(f"Copie restaurée : {chemin}"))
        return 0

    if a.commande == "reparer":
        op = stockage.reparer(dossier)
        sortir(dict(operation=op), lambda: print(
            f"Enregistrement {op} achevé." if op else "Rien à réparer."))
        return 0

    if a.commande == "ouvrir":
        if a.entretien:
            serveur.entretenir(dossier, a.auteur)
            return 0
        if a.fenetre and sys.platform == "darwin" and not (a.sans_navigateur or a.port or a.essai):
            from . import fenetre_mac
            if fenetre_mac.montrer(dossier, a.auteur):
                return 0
        serveur.ouvrir(dossier, a.auteur, a.port, not a.sans_navigateur, a.arret_auto, a.fenetre, a.essai)
        return 0

    if a.commande == "partager":
        serveur.partager(dossier, a.port, a.certificat, a.cle_privee)
        return 0

    if a.commande == "tournee-preparer":
        cible = Path(a.fichier)
        if cible.exists():
            raise Erreur("NON_VIDE", "Ce fichier existe déjà : choisissez un autre nom.")
        t = tournee.preparer(dossier)
        contenu = base64.b64decode(t.pop("contenu"))
        cible.write_text(tournee.emballer(t, contenu), encoding="utf-8")
        sortir(dict(t, fichier=str(cible), adresse=tournee.ADRESSE), lambda: print(
            f"Écrit : {cible}. Ouvrez {tournee.ADRESSE} sur le téléphone, puis choisissez ce fichier."))
        return 0

    if a.commande in ("labguru-chercher", "labguru-boite", "labguru-noter", "labguru-liens", "labguru-synchroniser"):
        cahier = labguru.Labguru(dossier)
        if a.commande == "labguru-chercher":
            res = cahier.chercher("boxes" if a.genre == "boites" else "experiments", " ".join(a.texte))
            sortir(res, lambda: print("\n".join(f"{x['id']:<8} {x['date']}  {x['titre']} — {x['auteur']}" for x in res["elements"])
                                      + f"\n{len(res['elements'])} sur {res['total']}."))
        elif a.commande == "labguru-boite":
            nom, lignes = cahier.lire_boite(a.numero)
            sortir(dict(boite=nom, tubes=lignes), lambda: print("\n".join(
                [nom] + [f"  {x['position']:<5} {x['nom']}" for x in lignes])))
        elif a.commande == "labguru-liens":
            res = pont_labguru.suivre(cahier)
            sortir(res, lambda: print("\n".join(
                f"{b:<7} {x['lien']}  vu le {x['vu'][:10]}, {x['changes']} changement(s) ici, {x['reste']} différence(s) laissée(s)"
                for b, x in res["boites"].items()) or "Aucune boîte reliée."))
        elif a.commande == "labguru-synchroniser":
            choix = dict(x.rpartition("=")[::2] for x in a.choix)
            res = pont_labguru.mener(cahier, dict(boite=a.boite, labguru=a.labguru, lieu=a.lieu, choix=choix,
                                                  appliquer=a.appliquer, apercu=a.apercu), a.auteur)
            sens = {"ici": "→ Labguru", "la": "← Labguru", "": "à décider"}
            lignes = res["reste"] if res["applique"] else res["lignes"]
            sortir(res, lambda: print("\n".join(
                [f"  {sens[x['defaut']]:<10} {x['cle']:<18} {x['genre']} {x['place']} {x['nom']} : {x['ici']} | {x['la']}" for x in lignes]
                + [f"Fait : {res['envoyes']} vers Labguru, {res['recus']} vers l'inventaire. {res['lien']}" if res["applique"]
                   else f"Rien n'a été écrit. Pour appliquer : même commande avec --appliquer --apercu {res['apercu']}"])))
        else:
            res = cahier.noter(dict(experience=a.experience, tubes=a.tubes, langue=a.langue,
                                    appliquer=a.appliquer, apercu=a.apercu))
            sortir(res, lambda: print("\n".join(
                [f"{res['titre']} › {res['section']}"] + ["  " + " | ".join(map(str, l)) for l in res["lignes"]]
                + ["Ajouté à l'expérience." if res["ecrit"] else "Ces tubes y étaient déjà notés aujourd'hui." if res["deja_note"]
                   else f"Rien n'a été envoyé. Pour ajouter : même commande avec --appliquer --apercu {res['empreinte']}"])))
        return 0

    if a.commande == "mises-a-jour":
        suivi = mise_a_jour.Suivi(dossier)
        if not suivi.pyz:
            raise Erreur("USAGE", "Cette copie de Cryothèque ne se met pas à jour depuis cet onglet.")
        if a.automatique:
            suivi.choisir(None if a.automatique == "non" else a.automatique)
        if suivi.rechercher() and a.installer:
            suivi.installer()
        e = suivi.etat()
        sortir({k: e[k] for k in ("version", "installee", "publiee", "canal", "automatique", "nouvelle", "a_relancer")}, lambda: print(
            f"Installée : {e['installee']['version']} du {e['installee']['date']}\n"
            f"Publiée ({e['canal']}) : {e['publiee']['version']} du {e['publiee']['date']}\n"
            f"Mises à jour automatiques : {e['canal'] if e['automatique'] else 'non'}"
            + ("\nRelancez Cryothèque pour utiliser la version installée." if e["a_relancer"] else
               "\nPlus récente que celle installée : ajoutez --installer." if e["nouvelle"] else "")))
        return 0

    if a.commande == "mcp":
        mcp.lancer(dossier, a.auteur, a.autoriser_ecriture, a.photo, a.masquer_champ, a.labguru)
        return 0

    if a.commande == "analyser-ancien":
        rapport = migration.analyser_geometrie(a.source)
        sortir(rapport, lambda: print("\n".join(
            [f"Analyse à blanc de {rapport['source']}"] +
            [f"{o['onglet']} {o['cellule']} · {o['detail']}" for o in rapport["observations"]] +
            [rapport["limite"]])))
        return 0

    if a.commande == "importer-ancien":
        rapport = migration.ecrire(a.source, a.vers, a.nom)
        sortir(rapport, lambda: print(migration.texte_rapport(rapport)
                                      + f"\n\nInventaire écrit dans : {a.vers}"))
        return 0

    if a.commande == "gabarits" and a.action_gabarit == "exporter":
        lot, rapprochement = application.consulter(dossier)
        if rapprochement.conflits:
            raise Erreur("CONFLIT", "Résolvez les saisies Excel avant d'exporter un gabarit.", rapprochement.conflits)
        modele = gabarits.exporter(rapprochement.apres, a.type, a.id)
        try:
            Path(a.sortie).write_text(json.dumps(modele["bibliotheque"], ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
        except OSError as e:
            raise Erreur("FICHIERS_INVALIDES", f"Impossible d'écrire le gabarit : {e}")
        sortir(dict(fichier=a.sortie, modele=modele["nom"]), lambda: print(f"Gabarit écrit : {a.sortie}"))
        return 0

    if a.commande == "reprendre-copie":
        from . import api
        r = api.agir(dossier, dict(action="reprendre_sauvegarde", parametres=dict(fichier=str(Path(a.fichier).absolute())),
                                   appliquer=a.appliquer, apercu=a.apercu), a.auteur, origine="CLI")
        cree, operations = r["resultat"]["cree"], r["resultat"]["operations"]
        sortir(r, lambda: print("\n".join(
            [f"{r['resultat']['inventaire']} : {cree['appareils']} appareil(s), {cree['boites']} boîte(s), {cree['tubes']} tube(s), "
             f"{operations} opération(s) d'historique."]
            + (["Cette sauvegarde vient d'un autre inventaire : son historique n'est pas repris."] if r["resultat"]["autre"] else [])
            + ["Sauvegarde reprise." if r["applique"] else
               f"Rien n'a été écrit. Pour appliquer : même commande avec --appliquer --apercu {r['apercu']}"])))
        return 0

    if hasattr(a, "appliquer"):
        r = application.executer(dossier, _operation(a, dossier), appliquer=a.appliquer, auteur=a.auteur,
                                 resolutions=_resolutions(a.garder), apercu=a.apercu,
                                 reprendre_verrou=a.reprendre_verrou, origine="CLI")
        if a.commande == "tournee-recevoir" and r["applique"]:
            tournee.noter_recue(dossier, r["resultat"])
        if a.commande == "labguru-importer" and r["applique"]:
            pont_labguru.relier_importee(labguru.Labguru(dossier), dict(labguru=a.numero))
        afficher = (_afficher_tournee if a.commande == "tournee-recevoir" else
                    _afficher_import if a.commande in ("importer", "labguru-importer") else
                    _afficher_gabarits if a.commande == "gabarits" else _afficher_ecriture)
        sortir(r, lambda: afficher(r))
        return 0

    if a.commande == "journal":
        lignes = stockage.lire_journal(dossier)
        if a.depuis:
            lignes = [l for l in lignes if l["date"][:10] >= a.depuis]
        if a.objet:
            lignes = [l for l in lignes if a.objet in (l["objet"], l["adresse"])]
        sortir(lignes, lambda: [print(f"{l['date']}  [{l['origine']}] {l['objet']:<6} {l['champ']} : "
                                      f"{l['avant']} → {l['apres']} · "
                                      f"saisie : {l['auteur_saisie'] or 'inconnue'}"
                                      + (f" · validation : {l['validateur']}" if l["validateur"] else ""))
                                 for l in lignes]
               or print(f"{len(lignes)} ligne(s)."))
        return 0

    if a.commande == "historique":
        lignes = historique.lister(dossier)
        sortir(lignes, lambda: [print(f"{x['id']}  {x['date']}  après {x['operation']}") for x in lignes]
               or print("Aucune sauvegarde disponible."))
        return 0

    if a.commande == "historique-voir":
        from . import api
        res = api.calcul(dossier, dict(calcul="historique_apercu", parametres=dict(
            sauvegarde=a.sauvegarde, q=a.q, debut=a.debut, limite=a.limite)))
        def afficher_historique():
            print(f"{res['inventaire']} — {res['date']} — après {res['operation']}")
            print(f"{res['appareils']} appareil(s), {res['boites']} boîte(s), {res['tubes']} tube(s) ; "
                  f"{res['changements']} différence(s) avec l'état courant.")
            print(f"Empreinte source : {res['empreinte']}")
            for x in res["elements"]:
                print(f"{x['type_objet']:<6} {x['id']:<8} {x['adresse']:<24} {x['nom']} — {x['details']}")
            if res["total_elements"] > res["debut"] + len(res["elements"]):
                print(f"Affichés {res['debut'] + 1}–{res['debut'] + len(res['elements'])} / {res['total_elements']} ; "
                      f"poursuivre avec --debut {res['debut'] + len(res['elements'])}.")
        sortir(res, afficher_historique)
        return 0

    lot, r = application.consulter(dossier)
    inv = r.apres

    if a.commande == "verifier":
        etat = dict(conflits=r.conflits, changements_excel=r.changements, avertissements=r.avertissements,
                    verrou=stockage.lire_verrou(dossier), excel_ouvert=stockage.marques_excel(lot.chemins))

        def afficher():
            if etat["verrou"]:
                print(f"Verrou : modification en cours par {etat['verrou']['auteur']}.")
            if etat["excel_ouvert"]:
                print(f"Ouvert dans un tableur : {', '.join(etat['excel_ouvert'])}")
            if r.conflits:
                print(f"{len(r.conflits)} conflit(s) à trancher :")
                for c in r.conflits:
                    print(_decrire_conflit(c))
            if r.changements:
                print("Saisies Excel pas encore intégrées (« synchroniser ») :")
                for e in r.changements:
                    print(_decrire_effet(dict(e, origine="Excel")))
            for x in r.avertissements:
                print(f"  ⚠ {x}")
            if not (r.conflits or r.changements or r.avertissements):
                print("Tout est cohérent.")

        sortir(etat, afficher)
        return 9 if r.conflits else 0

    # Les autres lectures signalent qu'Excel contient des points non réglés.
    if r.conflits and not en_json:
        print(f"⚠ {len(r.conflits)} conflit(s) Excel non réglé(s) : voir « cryotheque verifier ».",
              file=sys.stderr)

    if a.commande == "chercher":
        boites, tubes = recherche.chercher(inv, " ".join(a.texte), a.tag,
                                           "ou" if a.ou else "et", a.sauf_tag, a.inclure_anciens)
        voisines = [] if boites or tubes or a.tag or a.sauf_tag else pistes.pistes(inv, " ".join(a.texte), "ou" if a.ou else "et", a.inclure_anciens)

        def afficher():
            for b in boites:
                tags = ", ".join(b["tags"] + b["tags_herites"])
                print(f"{b['adresse']:<18} {b['id']:<6} {b['contenu']}" + (f"  [{tags}]" if tags else ""))
            for t in tubes:
                print(f"{t['adresse']:<18} {t['id']:<6} {t['nom']} ({t['type']})")
            print(f"{len(boites)} boîte(s), {len(tubes)} tube(s).")
            for p in voisines:
                print(f"  Essayez « {p['demande']} »{' avec --inclure-anciens' if p['raison'] == 'anciens' else ''} : "
                      f"{p['boites']} boîte(s), {p['tubes']} tube(s).")

        sortir(dict(boites=boites, tubes=tubes, conflits=r.conflits, **({"pistes": voisines} if voisines else {})), afficher)
    elif a.commande == "ou":
        base = a.adresse.split(":")[0]
        try:
            b = metier.trouver_boite(inv, base)
        except Erreur as e:
            app, cle = metier.lire_adresse(inv, base)  # relève l'erreur si l'adresse n'existe pas
            if metier.occupant(inv, app.id, cle):
                raise e
            adr = metier.adresse_de(inv, app.id, cle)
            sortir(dict(adresse=adr, libre=True), lambda: print(f"{adr} : place libre."))
            return 0
        photo = metier.photo(inv)
        d = photo["boites"][b.id]
        d["tags_herites"] = inv.tags_herites_boite(b)
        d["tubes"] = [dict(id=i, **t) for i, t in photo["tubes"].items()
                      if t["boite"] == b.id and t["statut"] != "corbeille"]

        def afficher():
            print(f"{d['adresse']} — {b.id} « {b.contenu} »")
            if b.tags or d["tags_herites"]:
                print(f"  Tags : {', '.join(b.tags) or '—'}   hérités : {', '.join(d['tags_herites']) or '—'}")
            if b.remarques:
                print(f"  Remarques : {b.remarques}")
            for t in d["tubes"]:
                print(f"  {t['adresse']:<18} {t['id']:<6} {t['nom']}  ({t['statut']})")

        sortir(d, afficher)
    elif a.commande == "pdf":
        chemin = pdf.ecrire(dossier, inv)
        sortir(dict(fichier=str(chemin)), lambda: print(f"Écrit : {chemin}"))
    elif a.commande == "mouvements":
        res = mouvements.en_attente(lot)
        sortir(res, lambda: [print(f"ligne {m['ligne']:<4} {m['date']:<10} {m['demandeur']:<14} {m['action_texte']:<9} "
                                   f"{m['objet']} → {m['destination'] or m['valeur']}  {m['commentaire']}") for m in res]
               or print(f"{len(res)} mouvement(s) en attente."))
    elif a.commande == "suggerer":
        res = placement.suggerer(inv, a.nombre, [t for t in a.tags.split(",") if t.strip()], a.type, a.nom,
                                 a.appareil)
        sortir(res, lambda: [print(f"{s['adresse']:<18} {s['boite']:<6} {s['contenu']}  — {s['libres']} libre(s) "
                                   f"dès {s['position']} : {', '.join(s['raisons'])}") for s in res]
               or print(f"{len(res)} suggestion(s)."))
    elif a.commande == "exporter-plans-spatiaux":
        from .vue_spatiale import exporter
        resultat = exporter(dossier, a.sortie)
        sortir(resultat, lambda: print(f"{len(resultat['fichiers'])} plan(s) écrit(s) dans {a.sortie}"))
    elif a.commande == "exporter":
        nom, corps, _ = (export.archive(lot) if a.format == "archive" else
                         export.exporter(inv, a.format, appareil=a.appareil, boite=a.boite, tag=a.tag, q=a.q))
        Path(a.sortie).write_bytes(corps)
        sortir(dict(fichier=a.sortie, octets=len(corps)), lambda: print(f"Écrit : {a.sortie}"))
    elif a.commande == "configuration":
        from . import api
        conf = api.configuration(inv)
        conf["appareils"] = [dict(id=x.id, **structure.decrire(inv, x)) for x in inv.appareils]
        sortir(conf, lambda: print(json.dumps(conf, ensure_ascii=False, indent=1, default=str)))
    elif a.commande == "libres":
        libres = [metier.adresse_de(inv, app.id, cle) for app, cle in metier.places_libres(inv, a.appareil)]
        sortir(libres, lambda: print("\n".join(libres) + f"\n{len(libres)} place(s) libre(s)."))
    elif a.commande == "stats":
        res = statistiques.calculer(inv, stockage.lire_journal(dossier))
        if a.sortie:
            Path(a.sortie).write_bytes(statistiques.en_excel(inv, stockage.lire_journal(dossier)))
            sortir(dict(fichier=a.sortie, appareils=len(res["appareils"]), tags=len(res["tags"])),
                   lambda: print(f"Écrit : {a.sortie}"))
        else:
            def afficher_stats():
                print("Appareils :")
                for x in res["appareils"]:
                    estimation = (" — déjà plein" if x["estimation"] == "déjà plein" else
                                  f" — plein dans {x['estimation']}" if x["estimation"] else "")
                    print(f"  {x['appareil']:<18} {x['boites']:>4} / {x['places']:<4} places "
                          f"({x['remplissage_pct'] or 0} %){estimation}")
                print(f"Étages : {len(res['etages'])} · racks : {len(res['racks'])} · tags : {len(res['tags'])}")
                print(f"Évolution depuis le journal : {res['evenements_6_mois']} création(s) ou retrait(s) "
                      "sur les six derniers mois.")
            sortir(res, afficher_stats)
    elif a.commande == "salle-attente":
        res = mouvements.dans_salle_attente(lot)
        def afficher_attente():
            if not res:
                print("La salle d'attente est vide.")
            for x in res:
                print(f"Ligne {x['ligne']} · {x['id'] or x['numero']} · {x['objet']}"
                      + (f" · tags : {x['valeur']}" if x['valeur'] else "")
                      + (f" · {x['commentaire']}" if x['commentaire'] else ""))
            print(f"{len(res)} boîte(s) à ranger.")
        sortir(res, afficher_attente)
    elif a.commande == "plan-tri":
        if r.conflits:
            raise Erreur("CONFLIT", f"{len(r.conflits)} conflit(s) Excel à trancher avant de préparer un plan de déplacement.", r.conflits)
        res = tri.calculer(inv, a.boite, a.critere, a.resserrer, a.garder_groupes)
        def afficher_tri():
            if not res["mouvements"]:
                print("Aucun déplacement nécessaire.")
            for i, m in enumerate(res["mouvements"], 1):
                marque = " (temporaire)" if m["temporaire"] else ""
                print(f"{i:>3}. {m['tube']} {m['nom']} : {m['de']} → {m['vers']}{marque}")
            print(f"{len(res['mouvements'])} mouvement(s) physique(s).")
            print("Après les mouvements : trier-boite --boite " + a.boite
                  + " --critere " + a.critere + (" --resserrer" if a.resserrer else "")
                  + (" --garder-groupes" if a.garder_groupes else ""))
        sortir(res, afficher_tri)
    elif a.commande == "plan":
        app = metier.trouver_appareil(inv, a.appareil)
        _groupes, blocs = mise_en_page(inv, app)
        res = []
        for bloc in blocs:
            for _lib, rangee in bloc["lignes"]:
                for cases in rangee:
                    for case in cases:
                        if case.existe:
                            b = metier.occupant(inv, app.id, case.cle)
                            res.append(dict(adresse=metier.adresse_de(inv, app.id, case.cle),
                                            id=b.id if b else None, contenu=b.contenu if b else None))
        occupees = [x for x in res if x["id"]]
        sortir(res, lambda: print("\n".join(f"{x['adresse']:<18} {x['id']:<6} {x['contenu']}" for x in occupees)
                                  + f"\n{len(occupees)} boîte(s), {len(res) - len(occupees)} place(s) libre(s)."))
    return 0


def main(argv=None):
    # Lancé sans terminal (pythonw sous Windows), Python n'a ni sortie ni sortie d'erreur.
    for flux in ("stdout", "stderr"):
        if getattr(sys, flux) is None:
            setattr(sys, flux, open(os.devnull, "w", encoding="utf-8"))
        elif hasattr(getattr(sys, flux), "reconfigure"):
            # Windows écrit sinon les accents dans un autre codage quand un script ou une IA lit la sortie.
            getattr(sys, flux).reconfigure(encoding="utf-8")
    a = analyseur().parse_args(argv)
    if hasattr(a, "dossier"):
        a.dossier = noms_reseau.preparer(a.dossier, sys.argv[0])
    else:
        noms_reseau.preparer(os.environ.get("CRYOTHEQUE_DOSSIER") or ".", sys.argv[0])
    try:
        return lancer(a)
    except Exception as e:
        if getattr(a, "fenetre", False):
            fenetre.prevenir(getattr(e, "message", None) or f"{type(e).__name__} : {e}")
        if not isinstance(e, Erreur):
            raise
        if getattr(a, "json", False):
            print(json.dumps(dict(erreur=e.code, message=e.message, details=e.details),
                             ensure_ascii=False, indent=1))
        else:
            print(f"Erreur {e.code} : {e.message}", file=sys.stderr)
            if e.code == "CONFLIT":
                for c in e.details:
                    print(_decrire_conflit(c), file=sys.stderr)
        return e.code_retour
