"""Configuration fournie par défaut avec tout nouvel inventaire.

Toutes les valeurs sont modifiables ensuite dans Configuration.xlsx ou dans le
logiciel. Les textes sont donnés en (français, anglais).
"""

# Gabarits de racks : (id, nom, tiroirs, places, largeur, hauteur, profondeur, hauteur boîte max)
# Dimensions indicatives pour des boîtes 2" (13,3 × 13,3 × 5 cm) ; chaque labo saisit les siennes.
GABARITS_RACKS = [
    ("GR01", "3 × 3", 3, 3, 14, 17, 42, 5.5),
    ("GR02", "4 × 3", 4, 3, 14, 22, 42, 5.5),
    ("GR03", "4 × 4", 4, 4, 14, 22, 56, 5.5),
    ("GR04", "4 × 5", 4, 5, 14, 22, 70, 5.5),
    ("GR05", "5 × 4", 5, 4, 14, 28, 56, 5.5),
    ("GR06", "5 × 5", 5, 5, 14, 28, 70, 5.5),
    ("GR07", "7 × 5", 7, 5, 14, 39, 70, 5.5),
    # Gabarit minimal à ajuster aux cannes réelles de la cuve ; aucune dimension physique supposée.
    ("GR08", "À définir (cuve d’azote)", 1, 1, None, None, None, None),
]

# Autres familles de racks : (id, (fr, en), genre, niveaux, places, largeur, hauteur, profondeur, hauteur boîte max)
# « etagere » : sans tiroir, les boîtes entrent et sortent par le côté gauche ; « falcon » : tiroirs hauts pour
# boîtes à Falcon ; « etagere_falcon » : étagère sans tiroir à niveaux hauts. Un niveau haut vaut deux niveaux de 5 cm.
# « pile » : aucun rack, des boîtes empilées à même l'étage, de toute hauteur.
RACKS_SPECIAUX = [
    ("GRE43", ("Étagère à boîtes 4 × 3", "Box shelf 4 × 3"), "etagere", 4, 3, 14, 22, 42, 5.5),
    ("GRE44", ("Étagère à boîtes 4 × 4", "Box shelf 4 × 4"), "etagere", 4, 4, 14, 22, 56, 5.5),
    ("GRE45", ("Étagère à boîtes 4 × 5", "Box shelf 4 × 5"), "etagere", 4, 5, 14, 22, 70, 5.5),
    ("GRE55", ("Étagère à boîtes 5 × 5", "Box shelf 5 × 5"), "etagere", 5, 5, 14, 28, 70, 5.5),
    ("GRF23", ("Tiroirs Falcon 2 × 3", "Falcon drawers 2 × 3"), "falcon", 2, 3, 14, 28, 42, 13),
    ("GRF24", ("Tiroirs Falcon 2 × 4", "Falcon drawers 2 × 4"), "falcon", 2, 4, 14, 28, 56, 13),
    ("GRF25", ("Tiroirs Falcon 2 × 5", "Falcon drawers 2 × 5"), "falcon", 2, 5, 14, 28, 70, 13),
    ("GRG23", ("Étagère à Falcon 2 × 3", "Falcon shelf 2 × 3"), "etagere_falcon", 2, 3, 14, 28, 42, 13),
    ("GRG24", ("Étagère à Falcon 2 × 4", "Falcon shelf 2 × 4"), "etagere_falcon", 2, 4, 14, 28, 56, 13),
    ("GRG25", ("Étagère à Falcon 2 × 5", "Falcon shelf 2 × 5"), "etagere_falcon", 2, 5, 14, 28, 70, 13),
    ("GRP53", ("Pile libre 5 × 3", "Free stack 5 × 3"), "pile", 5, 3, 14, 28, 42, None),
    ("GRP54", ("Pile libre 5 × 4", "Free stack 5 × 4"), "pile", 5, 4, 14, 28, 56, None),
    ("GRP55", ("Pile libre 5 × 5", "Free stack 5 × 5"), "pile", 5, 5, 14, 28, 70, None),
]


def racks_fournis(langue="fr"):
    """Tous les modèles de racks livrés avec le logiciel, sous forme de fiches."""
    i = 0 if langue == "fr" else 1
    cles = ("id", "nom", "genre", "tiroirs", "places", "largeur", "hauteur", "profondeur", "hauteur_boite_max")
    noms = {"GR08": "To be set (nitrogen tank)"} if i else {}
    fiches = [dict(zip(cles, (g[0], noms.get(g[0], g[1]), "tiroirs", *g[2:]))) for g in GABARITS_RACKS]
    return fiches + [dict(zip(cles, (g[0], g[1][i], *g[2:]))) for g in RACKS_SPECIAUX]


# Types de tubes : (id, (fr, en), volume mL, hauteur cm)
TYPES_TUBES = [
    ("TT01", ("Cryotube 2 mL à vis", "2 mL screw cryovial"), 2, 4.9),
    ("TT02", ("Microtube 1,5 mL", "1.5 mL microtube"), 1.5, 4.0),
    ("TT03", ("Tube 0,5 mL", "0.5 mL tube"), 0.5, 3.0),
    ("TT04", ("Tube 15 mL", "15 mL tube"), 15, 12.0),
    ("TT05", ("Tube 50 mL", "50 mL tube"), 50, 11.5),
    ("TT06", ("Personnalisé", "Custom"), None, None),
    ("TT07", ("Paillette (azote)", "Straw (nitrogen)"), None, None),
    ("TT08", ("Lame de microscope", "Microscope slide"), None, 0.1),
]

_PETITS = ["TT01", "TT02", "TT03", "TT06"]
_GROS = ["TT04", "TT05", "TT06"]

# Gabarits de boîtes : (id, (fr, en), genre, lignes, colonnes, capacité, types de tubes, hauteur)
GABARITS_BOITES = [
    ("GB01", ("Grille 9×9", "Grid 9×9"), "grille", 9, 9, 81, _PETITS, 5),
    ("GB02", ("Grille 10×10", "Grid 10×10"), "grille", 10, 10, 100, ["TT02", "TT03", "TT06"], 5),
    ("GB03", ("Grille 5×5", "Grid 5×5"), "grille", 5, 5, 25, _PETITS, 5),
    ("GB04", ("Grille 7×7", "Grid 7×7"), "grille", 7, 7, 49, _PETITS, 5),
    ("GB05", ("Grille 8×8", "Grid 8×8"), "grille", 8, 8, 64, _PETITS, 5),
    ("GB06", ("Plaque 8×12", "Plate 8×12"), "grille", 8, 12, 96, ["TT03", "TT06"], 4.5),
    ("GB07", ("Compartimentée 15/50 mL", "15/50 mL compartments"), "compartiments", None, 12, 12, _GROS, 13),
    ("GB08", ("Non ordonnée", "Unordered"), "libre", None, None, None, _PETITS + _GROS[:2], 5),
    # Un portoir à cannes est une boîte libre dont le contenu est une liste de paillettes.
    ("GB09", ("Portoir à cannes (azote)", "Straw cane rack (nitrogen)"), "libre",
     None, None, None, ["TT07"], None),
    # Quatre grands tubes sans position nominative, rangés horizontalement côte à côte.
    ("GB10", ("4 Falcon horizontaux", "4 horizontal Falcon tubes"), "libre",
     None, None, 4, ["TT04", "TT05"], 2.5),
    ("GB11", ("Boîte à lames · 25 lames", "Microscope slide box · 25 slides"),
     "grille", 5, 5, 25, ["TT08"], 3.2),
    ("GB12", ("Sac / sachet", "Bag / pouch"), "libre",
     None, None, None, [tt[0] for tt in TYPES_TUBES], None),
    ("GB13", ("Boîte à lames · 50 lames", "Microscope slide box · 50 slides"),
     "grille", 5, 10, 50, ["TT08"], 3.5),
    # Boîtes à Falcon debout : socle à cases, tubes droits, couvercle haut transparent.
    ("GBF15", ("Boîte Falcon 15 mL · 6×6", "15 mL Falcon box · 6×6"),
     "grille", 6, 6, 36, ["TT04"], 12.7),
    ("GB14", ("Boîte Falcon 15 mL · 5×5", "15 mL Falcon box · 5×5"),
     "grille", 5, 5, 25, ["TT04"], 12),
    ("GB15", ("Boîte Falcon 50 mL · 4×4", "50 mL Falcon box · 4×4"),
     "grille", 4, 4, 16, ["TT05"], 12.7),
    ("GB16", ("Portoir ouvert · 80 places", "Open rack · 80 positions"),
     "grille", 8, 10, 80, _PETITS, 5),
    ("GB17", ("Portoir PCR · 96 places", "PCR rack · 96 positions"),
     "grille", 8, 12, 96, ["TT03", "TT06"], 2),
    ("GB18", ("Boîte 3 pouces · 7×7", "3 inch box · 7×7"),
     "grille", 7, 7, 49, ["TT01", "TT06"], 7.6),
    ("GB19", ("Plaque 6 puits", "6-well plate"), "grille", 2, 3, 6, [], 1.5),
    ("GB20", ("Plaque 12 puits", "12-well plate"), "grille", 3, 4, 12, [], 1.5),
    ("GB21", ("Plaque 24 puits", "24-well plate"), "grille", 4, 6, 24, [], 1.5),
    ("GB22", ("Plaque 48 puits", "48-well plate"), "grille", 6, 8, 48, [], 1.5),
    ("GB23", ("Plaque 96 puits", "96-well plate"), "grille", 8, 12, 96, [], 1.5),
    ("GB24", ("Plaque 384 puits", "384-well plate"), "grille", 16, 24, 384, [], 1.5),
    ("GB25", ("Plaque deep-well 96 puits", "96 deep-well plate"), "grille", 8, 12, 96, [], 4),
    # Deux rangées de 50 lames côte à côte, comme deux boîtes de 50 accolées (A1…E10 puis F1…J10).
    # Identifiant hors de la suite numérotée GB1, GB2… : les gabarits sur mesure des équipes prennent
    # déjà GB26, GB27… et ne peuvent jamais tomber sur celui-ci.
    ("GBL100", ("Boîte à lames · 100 lames", "Microscope slide box · 100 slides"),
     "grille", 10, 10, 100, ["TT08"], 3.3),
    # Un Falcon de 50 mL qui sert de contenant à des microtubes de 0,5 mL, en vrac.
    ("GBF50", ("Falcon 50 mL · microtubes 0,5 mL", "50 mL Falcon · 0.5 mL microtubes"),
     "libre", None, None, 21, ["TT03"], 12),
]

# Ces formats représentent des portoirs et plaques, même si leurs grilles
# ont les mêmes dimensions qu'une boîte de tubes.
GABARITS_OBJETS = frozenset(f"GB{i:02d}" for i in range(16, 26))

CATEGORIES_TAGS = [
    # (fr, en), icône, un seul, obligatoire, (description fr, en)
    (("Personne", "Person"), "👤", "non", "non",
     ("Propriétaire ou utilisateur du matériel.", "Owner or user of the material.")),
    (("Projet", "Project"), "📁", "non", "non",
     ("Projet, cohorte ou financement.", "Project, cohort or grant.")),
    (("Équipe", "Team"), "👥", "non", "non",
     ("Équipe ou zone partagée.", "Team or shared area.")),
    (("Autre", "Other"), "🏷", "non", "non",
     ("Tout le reste. Les tags inconnus tapés dans Excel arrivent ici.",
      "Everything else. Unknown tags typed in Excel land here.")),
]

def couleur_libre(code):
    """Vrai pour une couleur choisie hors palette, notée « #rrggbb »."""
    code = str(code or "")
    return len(code) == 7 and code[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in code[1:])


def teintes_bouchons(palettes=None):
    """{nom français ou anglais d'une couleur de bouchon: code} de la palette du classeur."""
    bouchons = (palettes or PALETTES)["Bouchons"]
    return {**{c[0]: c[2] for c in bouchons}, **{c[1]: c[2] for c in bouchons}}


# Palettes : nom → liste de (nom de couleur fr, en, code)
PALETTES = {
    "Cryotech": [
        ("Azur", "Azure", "#4A9BEF"), ("Glace", "Ice", "#A9D6FB"),
        ("Bleu roi", "Royal blue", "#2459C4"), ("Lavande", "Lavender", "#A89DF5"),
        ("Lagon", "Lagoon", "#35B5C4"), ("Nuit", "Midnight", "#182C7A"),
        ("Améthyste", "Amethyst", "#6F52CC"), ("Rose givré", "Frosted pink", "#E79CCB"),
    ],
    "Okabe-Ito": [
        ("Orange", "Orange", "#E69F00"), ("Bleu ciel", "Sky blue", "#56B4E9"),
        ("Vert", "Bluish green", "#009E73"), ("Jaune", "Yellow", "#F0E442"),
        ("Bleu", "Blue", "#0072B2"), ("Vermillon", "Vermillion", "#D55E00"),
        ("Pourpre", "Reddish purple", "#CC79A7"), ("Noir", "Black", "#000000"),
    ],
    "Sobre": [
        ("Ardoise", "Slate", "#8DA0B3"), ("Sauge", "Sage", "#A3B899"),
        ("Sable", "Sand", "#D8C9A3"), ("Rose poudré", "Dusty rose", "#D2A6A6"),
        ("Lavande", "Lavender", "#B3A8C9"), ("Gris", "Grey", "#B0B0B0"),
    ],
    "Vive": [
        ("Rouge", "Red", "#E6194B"), ("Vert", "Green", "#3CB44B"),
        ("Jaune", "Yellow", "#FFE119"), ("Bleu", "Blue", "#4363D8"),
        ("Orange", "Orange", "#F58231"), ("Violet", "Purple", "#911EB4"),
        ("Cyan", "Cyan", "#42D4F4"), ("Magenta", "Magenta", "#F032E6"),
    ],
    "Bouchons": [
        ("orange", "orange", "#F5A66B"), ("rouge", "red", "#D9466F"),
        ("jaune", "yellow", "#F3D67A"), ("vert", "green", "#35A98C"),
        ("bleu", "blue", "#2459C4"), ("violet", "purple", "#7457D1"),
        ("rose", "pink", "#EC9CCB"), ("turquoise", "turquoise", "#45C5D6"),
        ("marron", "brown", "#8C6B66"), ("blanc", "white", "#FFFFFF"),
        ("gris", "grey", "#9AA9C8"), ("noir", "black", "#101A3F"),
    ],
}
# Anciennes teintes d'usine des bouchons (nom français → code) : un classeur qui les porte encore, sans
# les avoir changées, reçoit les teintes accordées au thème. Une couleur personnalisée n'est jamais touchée.
ANCIENS_BOUCHONS = {
    "orange": "#F28C28", "rouge": "#D62828", "jaune": "#F4D35E", "vert": "#3A9D23", "bleu": "#1D4ED8",
    "violet": "#7E3FBF", "rose": "#F08CC0", "turquoise": "#2EC4B6", "marron": "#8B5A2B", "gris": "#9CA3AF", "noir": "#111111",
}

# Couleurs claires utilisées pour remplir les cases des plans (lisibles avec un texte noir).
# Dérivées de la palette Okabe-Ito, éclaircies.
COULEURS_TAGS = [
    "#F9D9A0", "#BFE3F7", "#A6DCC9", "#F7F2A8", "#A9C9E6",
    "#F2BFA0", "#EBC6DC", "#D6D6D6", "#C8E6A0", "#E0C8F0",
]

# Choix proposés dans un inventaire en anglais (les autres s'écrivent pareil dans les deux langues).
_CHOIX_EN = {"Souris": "Mouse", "Humain": "Human", "Autre": "Other", "Sec": "Dry", "sec": "dry",
             "Héparine": "Heparin", "Aucun": "None", "Ampicilline": "Ampicillin", "Kanamycine": "Kanamycin",
             "Chloramphénicol": "Chloramphenicol", "Spectinomycine": "Spectinomycin", "Formol": "Formalin", "Méthanol": "Methanol",
             "Acétone": "Acetone", "Négatif": "Negative", "Positif": "Positive", "Non fait": "Not done", "Sang total": "Whole blood",
             "Sérum": "Serum", "LCR": "CSF", "Biopsie": "Biopsy", "Eau": "Water", "Sol": "Soil", "Sédiment": "Sediment"}


def choix_en_langue(choix, langue="fr"):
    """« Souris, Rat » → « Mouse, Rat » pour un inventaire en anglais."""
    if not choix or langue == "fr":
        return choix
    return ", ".join(_CHOIX_EN.get(c.strip(), c.strip()) for c in choix.split(","))


# Types d'échantillons. Chaque champ : (clé, (fr, en), genre, unité, choix)
T = "texte"
TYPES_ECHANTILLONS = [
    (("Tissu animal", "Animal tissue"), [
        ("id_animal", ("ID animal", "Animal ID"), T, None, None),
        ("espece", ("Espèce", "Species"), "liste", None, "Souris, Rat, Humain, Autre"),
        ("lignee", ("Lignée", "Strain / line"), T, None, None),
        ("genotype", ("Génotype", "Genotype"), T, None, None),
        ("sexe", ("Sexe", "Sex"), "liste", None, "M, F, ?"),
        ("age", ("Âge", "Age"), T, None, None),
        ("cohorte", ("Cohorte", "Cohort"), T, None, None),
        ("date_sacrifice", ("Date de sacrifice", "Sacrifice date"), "date", None, None),
        ("organe", ("Organe / région", "Organ / region"), T, None, None),
        ("conditionnement", ("Conditionnement", "Preservation"), "liste", None,
         "PFA, Sec, RNAlater, OCT, Autre"),
        ("traitement", ("Traitement", "Treatment"), T, None, None),
    ]),
    (("Sérum / plasma / liquide", "Serum / plasma / fluid"), [
        ("id_animal", ("ID animal", "Animal ID"), T, None, None),
        ("date_prelevement", ("Date de prélèvement", "Collection date"), "date", None, None),
        ("volume", ("Volume", "Volume"), "nombre", "µL", None),
        ("anticoagulant", ("Anticoagulant", "Anticoagulant"), "liste", None, "EDTA, Héparine, Citrate, Aucun"),
    ]),
    (("ADN / ARN / ADNc", "DNA / RNA / cDNA"), [
        ("methode_extraction", ("Méthode d'extraction", "Extraction method"), T, None, None),
        ("concentration", ("Concentration", "Concentration"), "nombre", "ng/µL", None),
        ("ratio_260_280", ("Ratio 260/280", "260/280 ratio"), "nombre", None, None),
        ("volume", ("Volume", "Volume"), "nombre", "µL", None),
        ("date_preparation", ("Date de préparation", "Preparation date"), "date", None, None),
    ]),
    (("Protéine / lysat", "Protein / lysate"), [
        ("tampon", ("Tampon", "Buffer"), T, None, None),
        ("concentration", ("Concentration", "Concentration"), "nombre", "µg/µL", None),
        ("volume", ("Volume", "Volume"), "nombre", "µL", None),
    ]),
    (("Plasmide / souche bactérienne", "Plasmid / bacterial strain"), [
        ("souche", ("Souche", "Strain"), T, None, None),
        ("construction", ("Plasmide / construction", "Plasmid / construct"), T, None, None),
        ("resistance", ("Résistance", "Resistance"), "liste", None,
         "Ampicilline, Kanamycine, Chloramphénicol, Spectinomycine, Autre"),
        ("colonie", ("N° de colonie", "Colony no."), T, None, None),
        ("sequence_verifiee", ("Séquence vérifiée", "Sequence verified"), "case", None, None),
        ("carte", ("Carte", "Map"), "lien", None, None),
    ]),
    (("Amorce / oligo", "Primer / oligo"), [
        ("sequence", ("Séquence", "Sequence"), T, None, None),
        ("tm", ("Tm", "Tm"), "nombre", "°C", None),
        ("concentration", ("Concentration", "Concentration"), "nombre", "µM", None),
        ("fournisseur", ("Fournisseur", "Supplier"), T, None, None),
    ]),
    (("Virus / lentivirus / AAV", "Virus / lentivirus / AAV"), [
        ("serotype", ("Sérotype", "Serotype"), T, None, None),
        ("titre", ("Titre", "Titre"), T, "vg/mL", None),
        ("lot", ("Lot", "Batch"), T, None, None),
        ("date_production", ("Date de production", "Production date"), "date", None, None),
        ("classe_risque", ("Classe de risque", "Risk class"), "liste", None, "1, 2, 3"),
        ("ogm", ("OGM", "GMO"), "case", None, None),
    ]),
    (("Lignée cellulaire / culot", "Cell line / pellet"), [
        ("lignee_cellulaire", ("Lignée cellulaire", "Cell line"), T, None, None),
        ("passage", ("Passage", "Passage"), "nombre", None, None),
        ("milieu_congelation", ("Milieu de congélation", "Freezing medium"), T, None, None),
        ("nombre_cellules", ("Nombre de cellules", "Cell count"), "nombre", None, None),
    ]),
    (("Anticorps", "Antibody"), [
        ("cible", ("Cible", "Target"), T, None, None),
        ("hote", ("Espèce hôte", "Host species"), T, None, None),
        ("clone", ("Clone", "Clone"), T, None, None),
        ("conjugue", ("Fluorochrome / conjugué", "Fluorophore / conjugate"), T, None, None),
        ("fournisseur", ("Fournisseur", "Supplier"), T, None, None),
        ("reference", ("Référence", "Catalogue no."), T, None, None),
        ("lot", ("Lot", "Batch"), T, None, None),
        ("dilution", ("Dilution", "Dilution"), T, None, None),
    ]),
    (("Enzyme / réactif / produit", "Enzyme / reagent / chemical"), [
        ("fournisseur", ("Fournisseur", "Supplier"), T, None, None),
        ("reference", ("Référence", "Catalogue no."), T, None, None),
        ("lot", ("Lot", "Batch"), T, None, None),
        ("concentration", ("Concentration", "Concentration"), "nombre", None, None),
        ("solvant", ("Solvant / tampon", "Solvent / buffer"), T, None, None),
        ("date_ouverture", ("Date d'ouverture", "Opening date"), "date", None, None),
        ("date_peremption", ("Date de péremption", "Expiry date"), "date", None, None),
    ]),
    (("Produit PCR", "PCR product"), [
        ("amorces", ("Amorces", "Primers"), T, None, None),
        ("matrice", ("Matrice", "Template"), T, None, None),
        ("taille_attendue", ("Taille attendue", "Expected size"), "nombre", "pb", None),
    ]),
    (("Libre", "Free"), []),
]

GLOSSAIRE = [
    ("Hippocampe", "hippocampe = hippo = HPC = hippocampus"),
    ("Cortex préfrontal", "cortex préfrontal = PFC = prefrontal cortex"),
    ("Paraformaldéhyde", "PFA = paraformaldéhyde = paraformaldehyde"),
]


def colonnes_champs(langue="fr"):
    """Colonnes de champs propres aux types, dans l'ordre, sans doublon de clé."""
    unites, ordre, libelles = {}, [], {}
    for _type, champs in TYPES_ECHANTILLONS:
        for cle, lib, _genre, unite, _choix in champs:
            if cle not in libelles:
                ordre.append(cle)
                libelles[cle] = lib[0] if langue == "fr" else lib[1]
            unites.setdefault(cle, set()).add(unite)
    res = []
    for cle in ordre:
        texte = libelles[cle]
        # L'unité n'apparaît dans l'en-tête que si elle est la même pour tous les types.
        if len(unites[cle]) == 1 and None not in unites[cle]:
            texte += f" ({next(iter(unites[cle]))})"
        res.append((cle, texte))
    return res
