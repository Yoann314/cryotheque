"""Bibliothèque de libellés et modèles de colonnes partagés."""
import unicodedata
from copy import deepcopy

from modeles.generateur import schema

from .erreurs import Erreur


def normaliser(s):
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)).casefold() if not unicodedata.combining(c) and c.isalnum())


# Variables des modèles de départ absentes du catalogue des types d'échantillons.
LIBELLES_EN = {"ratio_260_230": "A260/230", "date_extraction": "Extraction date", "nom_plasmide": "Plasmid name",
               "clonalite": "Clonality", "date_congelation": "Freezing date", "animal": "Animal",
               "hemolyse": "Hemolysis"}


def modeles_depart(avec_definitions=False):
    lignes = [
        ("ADN / ARN", [("concentration", "Concentration", "ng/µL"), ("ratio_260_280", "A260/280"), ("ratio_260_230", "A260/230"), ("volume", "Volume", "µL"), ("date_extraction", "Date d'extraction", "date"), ("methode_extraction", "Méthode d'extraction")]),
        ("Plasmide", [("nom_plasmide", "Nom du plasmide"), ("resistance", "Résistance", "Amp, Kan, Cm, Spec, Tet"), ("souche", "Souche bactérienne"), ("sequence_verifiee", "Séquence vérifiée", "oui_non"), ("concentration", "Concentration", "ng/µL")]),
        ("Tissu animal", [("espece", "Espèce"), ("lignee", "Lignée"), ("sexe", "Sexe", "M, F, ?"), ("age", "Âge", "semaines"), ("organe", "Organe"), ("conditionnement", "Conditionnement", "sec, RNAlater, PFA, OCT"), ("date_prelevement", "Date de prélèvement", "date")]),
        ("Anticorps", [("cible", "Cible"), ("hote", "Hôte"), ("clonalite", "Clonalité", "Monoclonal, Polyclonal"), ("conjugue", "Conjugué"), ("dilution", "Dilution"), ("fournisseur", "Fournisseur"), ("reference", "Référence"), ("lot", "Lot")]),
        ("Cellules", [("lignee", "Lignée cellulaire"), ("passage", "Passage"), ("nombre_cellules", "Nombre de cellules"), ("milieu_congelation", "Milieu de congélation"), ("date_congelation", "Date de congélation", "date")]),
        ("Sérum / plasma", [("animal", "Animal"), ("date_prelevement", "Date de prélèvement", "date"), ("anticoagulant", "Anticoagulant", "EDTA, Héparine, Citrate"), ("volume", "Volume", "µL"), ("hemolyse", "Hémolyse", "oui_non")]),
    ]
    return [dict(id=f"MT{i:02}", nom=nom, colonnes=["nom"] + [c[0] for c in cols],
                 ordre=["nom"] + [c[0] for c in cols], definitions=[list(c) for c in cols] if avec_definitions else [])
            for i, (nom, cols) in enumerate(lignes, 1)]


def bibliotheque(inv):
    from modeles.generateur import catalogue
    L = inv.langue
    i = 0 if L == "fr" else 1
    # L'étiquette ronde du bouchon, à côté du nom écrit sur le flanc du tube.
    resultat = {"personnel_dessus": dict(cle="personnel_dessus", libelle=("Dessus du tube", "Tube top")[i],
                                         genre="texte", unite="", choix="", aide="")}
    for _, champs in catalogue.TYPES_ECHANTILLONS:
        for cle, libelles, genre, unite, choix in champs:
            resultat.setdefault(cle, dict(cle=cle, libelle=libelles[i], genre=genre or "texte",
                                          unite=unite or "", choix=catalogue.choix_en_langue(choix, L) or "", aide=""))
    for ty in inv.types:
        for c in ty.get("champs", []):
            resultat.setdefault(c["cle"], {k: c.get(k) or "" for k in ("cle", "libelle", "genre", "unite", "choix", "aide")})
    for t in inv.tubes:
        for cle in t.champs:
            resultat.setdefault(cle, dict(cle=cle, libelle=cle, genre="texte", unite="", choix="", aide=""))
    # Les libellés des modèles livrés complètent les anciens champs du laboratoire.
    for modele in modeles_depart(True):
        for cle, libelle, *options in modele["definitions"]:
            if i:
                libelle = LIBELLES_EN.get(cle, libelle)
                options = [{"semaines": "weeks"}.get(o, catalogue.choix_en_langue(o, L)) for o in options]
            if cle not in resultat:
                resultat[cle] = dict(cle=cle, libelle=libelle, genre="texte", unite="", choix="", aide="")
            elif resultat[cle].get("libelle") == cle:
                resultat[cle]["libelle"] = libelle
            if options and not resultat[cle].get("unite") and not resultat[cle].get("choix"):
                opt = options[0]
                if opt in ("date", "oui_non"):
                    resultat[cle]["genre"] = opt
                elif "," in opt:
                    resultat[cle].update(genre="liste", choix=opt)
                else:
                    resultat[cle].update(genre="nombre", unite=opt)
    for cle in inv.variables_fusionnees:
        resultat.pop(cle, None)
    resultat.update(deepcopy(inv.bibliotheque_variables))
    return resultat


def enregistrer(inv, p):
    b = bibliotheque(inv)
    cle = str(p.get("cle") or "").strip()
    lib = str(p.get("libelle") or "").strip()
    genre = str(p.get("genre") or "texte")
    if cle and cle not in b:
        raise Erreur("INTROUVABLE", "Variable introuvable.")
    if not lib or len(lib) > 80 or genre not in ("texte", "nombre", "date", "liste", "oui_non", "lien", "personne"):
        raise Erreur("USAGE", "Le nom ou le genre de la variable est invalide.")
    if any(k != cle and normaliser(v["libelle"]) == normaliser(lib) for k, v in b.items()):
        raise Erreur("USAGE", "Une variable porte déjà ce nom.")
    if not cle:
        from .lecture import cle_champ
        from .metier import nouvel_id
        cle = cle_champ(lib)
        if cle in {c.cle for c in schema.COLS_TUBES_COMMUNES + schema.SUIVI} | {"id"}:
            cle = f"champ_{cle}"        # « Notes », « Quantité »… ont déjà leur colonne : la leur serait effacée
        if cle in b:
            cle = nouvel_id("variable", b)
    inv.bibliotheque_variables[cle] = dict(cle=cle, libelle=lib, genre=genre,
        unite=str(p.get("unite") or ""), choix=str(p.get("choix") or ""),
        aide=str(p.get("aide", b.get(cle, {}).get("aide", "")) or ""))
    return cle


def fusionner(inv, garder, absorber):
    b = bibliotheque(inv)
    if garder == absorber or garder not in b or absorber not in b:
        raise Erreur("USAGE", "Choisissez deux variables différentes.")
    for t in inv.tubes + inv.objets_poses:
        if t.champs.get(garder) and t.champs.get(absorber) and t.champs[garder] != t.champs[absorber]:
            raise Erreur("CONFLIT", f"L’objet {t.id} contient deux valeurs différentes.")
    for t in inv.tubes + inv.objets_poses:
        if absorber in t.champs:
            valeur = t.champs.pop(absorber)
            if not t.champs.get(garder):
                t.champs[garder] = valeur
    for t in inv.tubes:
        t.variables_modele = list(dict.fromkeys(garder if k == absorber else k for k in t.variables_modele))
    for ty in inv.types:
        champs = ty["champs"]
        existe = any(c["cle"] == garder for c in champs)
        ty["champs"] = [c for c in champs if not (existe and c["cle"] == absorber)]
        for c in ty["champs"]:
            if c["cle"] == absorber:
                c.update(cle=garder, libelle=b[garder]["libelle"])
    for m in inv.modeles_tubes + inv.vues_colonnes_boites:
        for champ in ("colonnes", "ordre"):
            m[champ] = list(dict.fromkeys(garder if k == absorber else k for k in m.get(champ, [])))
    inv.bibliotheque_variables.pop(absorber, None)
    # Les champs du catalogue restent disponibles dans les anciens types.
    inv.variables_fusionnees.append(absorber)
    return garder
