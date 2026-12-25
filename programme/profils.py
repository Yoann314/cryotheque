"""Types d'échantillons tout prêts, réunis par activité, et installation d'un inventaire neuf.

Un inventaire neuf contient les types courants. Chaque laboratoire garde ceux de son métier, et en reprend d'autres
quand il veut : rien d'autre qu'une liste de champs, modifiable ensuite comme n'importe quel type.
"""
from modeles.generateur import catalogue

from . import structure
from .erreurs import Erreur
from .lecture import normaliser

T = "texte"
RESISTANCES = "Ampicilline, Kanamycine, Chloramphénicol, Spectinomycine, Autre"
# Même écriture que catalogue.TYPES_ECHANTILLONS : (clé, (français, anglais), genre, unité, choix).
EN_PLUS = {
    "coupe": (("Lame / coupe histologique", "Slide / tissue section"), [
        ("id_animal", ("ID animal", "Animal ID"), T, None, None),
        ("organe", ("Organe / région", "Organ / region"), T, None, None),
        ("epaisseur", ("Épaisseur", "Thickness"), "nombre", "µm", None),
        ("niveau_coupe", ("Niveau de coupe", "Section level"), T, None, None),
        ("fixation", ("Fixation", "Fixation"), "liste", None, "PFA, Formol, Méthanol, Acétone, Aucun"),
        ("coloration", ("Coloration / marquage", "Stain / labelling"), T, None, None),
        ("date_coupe", ("Date de coupe", "Sectioning date"), "date", None, None)]),
    "microbe": (("Souche microbienne", "Microbial strain"), [
        ("organisme", ("Organisme", "Organism"), T, None, None),
        ("souche", ("Souche", "Strain"), T, None, None),
        ("num_collection", ("N° de collection", "Collection no."), T, None, None),
        ("genotype", ("Génotype", "Genotype"), T, None, None),
        ("milieu_culture", ("Milieu de culture", "Culture medium"), T, None, None),
        ("temperature_culture", ("Température de culture", "Growth temperature"), "nombre", "°C", None),
        ("resistance", ("Résistance", "Resistance"), "liste", None, RESISTANCES),
        ("classe_risque", ("Classe de risque", "Risk class"), "liste", None, "1, 2, 3"),
        ("ogm", ("OGM", "GMO"), "case", None, None)]),
    "souches": (("Cellules souches / organoïdes", "Stem cells / organoids"), [
        ("lignee_cellulaire", ("Lignée cellulaire", "Cell line"), T, None, None),
        ("origine_cellules", ("Donneur / origine", "Donor / origin"), T, None, None),
        ("passage", ("Passage", "Passage"), "nombre", None, None),
        ("milieu_congelation", ("Milieu de congélation", "Freezing medium"), T, None, None),
        ("nombre_cellules", ("Nombre de cellules", "Cell count"), "nombre", None, None),
        ("caryotype", ("Caryotype vérifié", "Karyotype checked"), "case", None, None),
        ("mycoplasme", ("Test mycoplasme", "Mycoplasma test"), "liste", None, "Négatif, Positif, Non fait")]),
    "patient": (("Échantillon de patient (codé)", "Patient sample (coded)"), [
        ("code_participant", ("Code du participant", "Participant code"), T, None, None),
        ("etude", ("Étude", "Study"), T, None, None),
        ("visite", ("Visite", "Visit"), T, None, None),
        ("nature_prelevement", ("Nature du prélèvement", "Specimen type"), "liste", None,
         "Sang total, Plasma, Sérum, PBMC, LCR, Urine, Biopsie, Autre"),
        ("date_prelevement", ("Date de prélèvement", "Collection date"), "date", None, None),
        ("delai_congelation", ("Délai avant congélation", "Time to freezing"), "nombre", "min", None),
        ("volume", ("Volume", "Volume"), "nombre", "µL", None),
        ("consentement", ("Consentement vérifié", "Consent checked"), "case", None, None)]),
    "purifiee": (("Protéine purifiée", "Purified protein"), [
        ("construction", ("Plasmide / construction", "Plasmid / construct"), T, None, None),
        ("etiquette_fusion", ("Étiquette de fusion", "Fusion tag"), T, None, None),
        ("tampon", ("Tampon", "Buffer"), T, None, None),
        ("concentration", ("Concentration", "Concentration"), "nombre", "µg/µL", None),
        ("volume", ("Volume", "Volume"), "nombre", "µL", None),
        ("purete", ("Pureté", "Purity"), "nombre", "%", None),
        ("date_purification", ("Date de purification", "Purification date"), "date", None, None)]),
    "plante": (("Plante / graines", "Plant / seeds"), [
        ("espece_vegetale", ("Espèce végétale", "Plant species"), T, None, None),
        ("ecotype", ("Écotype / variété", "Ecotype / variety"), T, None, None),
        ("genotype", ("Génotype", "Genotype"), T, None, None),
        ("generation", ("Génération", "Generation"), T, None, None),
        ("organe", ("Organe / région", "Organ / region"), T, None, None),
        ("stade", ("Stade", "Stage"), T, None, None),
        ("date_recolte", ("Date de récolte", "Harvest date"), "date", None, None)]),
    "terrain": (("Échantillon de terrain", "Field sample"), [
        ("site", ("Site", "Site"), T, None, None),
        ("coordonnees", ("Coordonnées GPS", "GPS coordinates"), T, None, None),
        ("milieu_preleve", ("Milieu prélevé", "Sampled medium"), "liste", None, "Eau, Sol, Sédiment, Air, Autre"),
        ("profondeur", ("Profondeur", "Depth"), "nombre", "m", None),
        ("date_prelevement", ("Date de prélèvement", "Collection date"), "date", None, None),
        ("preleveur", ("Prélevé par", "Collected by"), T, None, None)]),
}
AIDES = {"code_participant": ("Le code de l'étude, jamais le nom ni la date de naissance.",
                              "The study code, never the name or date of birth.")}
_CLES = ("tissu", "serum", "adn", "proteine", "plasmide", "amorce", "virus", "cellules", "anticorps", "reactif", "pcr", "libre")
TYPES = {**dict(zip(_CLES, catalogue.TYPES_ECHANTILLONS)), **EN_PLUS}
# Modèle de colonnes livré avec un type d'origine : il part et revient avec lui.
MODELES = {"adn": "MT01", "plasmide": "MT02", "tissu": "MT03", "anticorps": "MT04", "cellules": "MT05", "serum": "MT06"}
PROFILS = [
    dict(id="animal", icone="🐭", types=["tissu", "coupe", "serum", "adn", "proteine", "anticorps"]),
    dict(id="moleculaire", icone="🧬", types=["adn", "plasmide", "amorce", "pcr", "reactif"]),
    dict(id="culture", icone="🧫", types=["cellules", "souches", "virus", "reactif", "anticorps"]),
    dict(id="microbiologie", icone="🦠", types=["microbe", "plasmide", "adn", "reactif"]),
    dict(id="proteines", icone="⚗", types=["proteine", "purifiee", "anticorps", "reactif"]),
    dict(id="clinique", icone="🩸", types=["patient", "serum", "adn", "cellules"]),
    dict(id="plantes", icone="🌱", types=["plante", "adn", "proteine", "plasmide"]),
    dict(id="terrain", icone="🏞", types=["terrain", "adn", "microbe"]),
]


def _present(inv, cle):
    """Le type tout prêt déjà dans l'inventaire, quel que soit la langue où il a été créé."""
    noms = {normaliser(n) for n in TYPES[cle][0]}
    return next((ty for ty in inv.types if normaliser(ty["nom"]) in noms), None)


def _champs(cle, langue):
    i = 0 if langue == "fr" else 1
    return [dict(cle=c, cle_lue=None, libelle=libelles[i], libelle_lu=None, genre=genre, unite=unite or "",
                 choix=catalogue.choix_en_langue(choix, langue) or "", obligatoire=False, defaut="",
                 aide=AIDES.get(c, ("", ""))[i], visible=True, ordre=n)
            for n, (c, libelles, genre, unite, choix) in enumerate(TYPES[cle][1], start=1)]


def catalogue_types(inv):
    """Ce que l'interface propose : les activités, et chaque type tout prêt, présent ou non."""
    i = 0 if inv.langue == "fr" else 1
    return dict(profils=[dict(p) for p in PROFILS],
                types=[dict(id=cle, nom=noms[i], champs=[c[1][i] for c in champs], present=bool(_present(inv, cle)))
                       for cle, (noms, champs) in TYPES.items() if cle != "libre"])


def installer(inv, cles):
    """Ajoute les types tout prêts qui manquent, avec leur modèle de colonnes. Rend leurs noms."""
    from . import variables
    from .metier import nouvel_id
    cles = [str(c) for c in cles or []]
    inconnu = next((c for c in cles if c not in TYPES), None)
    if inconnu:
        raise Erreur("INTROUVABLE", f"Type tout prêt « {inconnu} » inconnu.")
    ajoutes = []
    for cle in dict.fromkeys(cles):
        if not _present(inv, cle):
            nom = TYPES[cle][0][0 if inv.langue == "fr" else 1]
            structure.ajouter_type(inv, nom)["champs"] = _champs(cle, inv.langue)
            ajoutes.append(nom)
        fourni = next((m for m in variables.modeles_depart() if m["id"] == MODELES.get(cle)), None)
        noms = {variables.normaliser(m["nom"]) for m in inv.modeles_tubes}
        if fourni and fourni["id"] not in {m["id"] for m in inv.modeles_tubes} and variables.normaliser(fourni["nom"]) not in noms:
            inv.modeles_tubes.append(fourni)
        elif cle in EN_PLUS and (nom := TYPES[cle][0][0 if inv.langue == "fr" else 1]) in ajoutes and variables.normaliser(nom) not in noms:
            colonnes = ["nom"] + [c[0] for c in TYPES[cle][1]]
            inv.modeles_tubes.append(dict(id=nouvel_id("MT", [m["id"] for m in inv.modeles_tubes] + list(MODELES.values())), nom=nom,
                                          colonnes=colonnes, ordre=colonnes, definitions=[]))
    return ajoutes


def premiers_pas(inv, nom="", personnes=(), profils=()):
    """Règle un inventaire neuf d'un seul geste : son nom, son équipe et les types de son activité."""
    if inv.tubes:
        raise Erreur("USAGE", "Cet inventaire contient déjà des tubes : ajoutez les types un par un dans Configuration.")
    connus = {p["id"]: p for p in PROFILS}
    choisis = [str(p) for p in profils or []]
    if any(p not in connus for p in choisis):
        raise Erreur("INTROUVABLE", "Activité inconnue.")
    if str(nom or "").strip():
        inv.nom = str(nom).strip()[:80]
    for personne in personnes or []:
        personne = str(personne).strip()
        if personne and not structure.tag_connu(inv, personne):
            structure.ajouter_tag(inv, personne, categorie="Personne" if inv.langue == "fr" else "Person")
    if choisis:
        voulus = list(dict.fromkeys(cle for p in choisis for cle in connus[p]["types"])) + ["libre"]
        for cle in TYPES:
            ty = _present(inv, cle)
            if ty and cle not in voulus:
                inv.types.remove(ty)
        inv.modeles_tubes[:] = [m for m in inv.modeles_tubes if m["id"] not in MODELES.values()
                                or next(c for c, i in MODELES.items() if i == m["id"]) in voulus]
        installer(inv, voulus)
        rang = {id(_present(inv, cle)): n for n, cle in enumerate(voulus)}
        inv.types.sort(key=lambda ty: rang.get(id(ty), len(rang)))
    return inv.nom


def renommer_type(inv, type_, nom):
    ty = structure.trouver_type(inv, type_)
    nom = str(nom or "").strip()
    if not nom or len(nom) > 80:
        raise Erreur("USAGE", "Donnez un nom au type.")
    if any(x is not ty and normaliser(x["nom"]) == normaliser(nom) for x in inv.types):
        raise Erreur("USAGE", f"Le type « {nom} » existe déjà.")
    ancien = ty["nom"]
    ty["nom"] = nom
    for t in inv.tubes:
        if normaliser(t.type_echantillon) == normaliser(ancien):
            t.type_echantillon = nom
    return nom


def supprimer_type(inv, type_):
    """Retire un type que plus aucun tube n'utilise ; ses champs restent dans la bibliothèque de variables."""
    ty = structure.trouver_type(inv, type_)
    n = sum(normaliser(t.type_echantillon) == normaliser(ty["nom"]) for t in inv.tubes)
    if n:
        raise Erreur("USAGE", f"Le type « {ty['nom']} » est utilisé par {n} tube(s) : changez d'abord leur type.")
    if len(inv.types) < 2:
        raise Erreur("USAGE", "Gardez au moins un type d'échantillon.")
    inv.types.remove(ty)
    return ty["nom"]
