"""Schéma des trois classeurs Cryothèque (format de fichier, version 1).

Chaque onglet et chaque colonne a une clé interne stable et un libellé par
langue. Le programme reconnaît les colonnes par leur libellé (toutes langues,
casse et accents tolérés) et travaille ensuite avec les clés.
"""

VERSION_SCHEMA = 2          # un classeur par appareil, rangé par pièce
ANCIENNE_VERSION = 1        # un seul classeur pour tous les plans : lu, puis converti
LANGUES = ("fr", "en")


class Col:
    __slots__ = ("cle", "fr", "en", "largeur", "calculee")

    def __init__(self, cle, fr, en, largeur=14, calculee=False):
        self.cle, self.fr, self.en = cle, fr, en
        self.largeur, self.calculee = largeur, calculee

    def libelle(self, langue):
        return getattr(self, langue)


# --- Noms des onglets -------------------------------------------------------

ONGLETS = {
    # Cryothèque.xlsx, la page d'entrée
    "chercher": ("Chercher", "Search"),
    "pieces": ("Pièces", "Rooms"),
    "toutes_boites": ("Toutes les boîtes", "All boxes"),
    "tous_tubes": ("Tous les tubes", "All tubes"),
    # Un classeur par appareil
    "lisez_moi": ("LISEZ-MOI", "README"),
    "plan": ("Plan", "Map"),
    "boites": ("Boîtes", "Boxes"),
    "racks": ("Racks", "Racks"),
    "liste_tubes": ("Liste des tubes", "Tube list"),
    "legende": ("Aide", "Help"),
    # Détails.xlsx
    "tubes": ("Tubes", "Tubes"),
    "objets_poses": ("Objets posés", "Placed objects"),
    "mouvements": ("Mouvements", "Movements"),
    "a_verifier": ("À vérifier", "To check"),
    "emprunts": ("Emprunts", "Loans"),
    "entretiens": ("Entretien", "Upkeep"),
    "corbeille": ("Corbeille", "Trash"),
    "journal": ("Journal (récent)", "Log (recent)"),
    # Configuration.xlsx
    "inventaire": ("Inventaire", "Inventory"),
    "appareils": ("Appareils", "Devices"),
    "structure": ("Structure", "Structure"),
    "gabarits_racks": ("Gabarits racks", "Rack templates"),
    "gabarits_boites": ("Gabarits boîtes", "Box templates"),
    "types_tubes": ("Types de tubes", "Tube types"),
    "types_echantillons": ("Types d'échantillons", "Sample types"),
    "tags": ("Tags", "Tags"),
    "categories_tags": ("Catégories de tags", "Tag categories"),
    "glossaire": ("Glossaire", "Glossary"),
    "palettes": ("Palettes", "Palettes"),
    # Onglets techniques (masqués) présents dans chaque classeur
    "technique": ("_Cryotheque", "_Cryotheque"),
    "cases": ("_Cases", "_Cases"),
    "titres": ("_Titres", "_Titles"),
    "tubes_grilles": ("_Tubes", "_Tubes"),
    "listes": ("_Listes", "_Lists"),
    "fichiers": ("_Fichiers", "_Files"),
}


def onglet(cle, langue):
    fr, en = ONGLETS[cle]
    return fr if langue == "fr" else en


SUIVI = [
    Col("modifie_le", "Modifié le", "Modified on", 12),
    Col("modifie_par", "Modifié par", "Modified by", 12),
]

COLS_OBJETS_POSES = [
    Col("appareil", "Appareil", "Device"),
    Col("plateau", "Plateau", "Shelf"),
    Col("rangee", "Rangée", "Row"),
    Col("colonne", "Colonne", "Column"),
    Col("type", "Type d'objet", "Object type", 22),
    Col("nom", "Nom", "Name", 26),
    Col("largeur", "Largeur (cases)", "Width (cells)"),
    Col("profondeur", "Profondeur (cases)", "Depth (cells)"),
    Col("hauteur", "Hauteur (cases)", "Height (cells)"),
    Col("tags", "Tags", "Tags", 22),
    Col("quantite", "Quantité", "Quantity"),
    Col("champs", "Variables (JSON)", "Variables (JSON)", 28),
] + SUIVI + [Col("id", "ID", "ID", 10)]

# --- Cryothèque.xlsx (plans) ---------------------------------------------------------------

COLS_BOITES = [
    Col("adresse", "Adresse", "Address", 15, calculee=True),
    Col("appareil", "Appareil", "Device", 11),
    Col("etage", "Étage", "Shelf", 7),
    Col("rack", "Rack", "Rack", 7),
    Col("tiroir", "Tiroir", "Drawer", 7),
    Col("place", "Place", "Slot", 7),
    Col("chemin", "Chemin hiérarchique", "Hierarchy path", 24),
    Col("contenu", "Contenu", "Contents", 28),
    Col("tags", "Tags", "Tags", 20),
    Col("couleur", "Couleur de boîte", "Box colour", 14),
    Col("tags_herites", "Tags hérités", "Inherited tags", 18, calculee=True),
    Col("heriter_tags", "Hériter les tags", "Inherit tags", 13),
    Col("notation_positions", "Notation des positions", "Position notation", 18),
    Col("ordre_remplissage", "Ordre de remplissage", "Filling order", 18),
    Col("sauter_i", "Sauter la lettre I", "Skip letter I", 14),
    Col("gabarit", "Type de boîte", "Box type", 16),
    Col("groupes_positions", "Groupes de positions", "Position groups", 28),
    Col("niveau", "Niveau", "Level", 10),
    Col("tubes", "Tubes", "Tubes", 8, calculee=True),
    Col("date_entree", "Date d'entrée", "Date in", 12),
    Col("etat", "État", "State", 12),
    Col("risque", "Risque", "Hazard", 9),
    Col("remarques", "Remarques", "Notes", 28),
    Col("code", "Code-barres", "Barcode", 14),
    Col("stock_min", "Alerte stock", "Low-stock alert", 10),
    Col("garder_jusqu_au", "À garder jusqu'au", "Keep until", 13),
    Col("verifiee_le", "Contrôlée le", "Checked on", 12),
    Col("verifiee_par", "Contrôlée par", "Checked by", 14),
    Col("constat", "Constat", "Finding", 12),
] + SUIVI + [Col("id", "ID", "ID", 8)]

COLS_RACKS = [
    Col("nom", "Nom", "Name", 12),
    Col("appareil", "Appareil", "Device", 11),
    Col("etage", "Étage", "Shelf", 7),
    Col("position", "Position", "Position", 8),
    Col("gabarit", "Gabarit", "Template", 14),
    Col("tags", "Tags", "Tags", 20),
    Col("tags_herites", "Tags hérités", "Inherited tags", 18, calculee=True),
    Col("heriter_tags", "Hériter les tags", "Inherit tags", 13),
    Col("couleur", "Couleur d'étiquette", "Label colour", 14),
    Col("remarques", "Remarques", "Notes", 24),
] + SUIVI + [Col("id", "ID", "ID", 8)]

# --- Détails.xlsx -------------------------------------------------------------

COLS_TUBES_COMMUNES = [
    Col("adresse", "Adresse", "Address", 18, calculee=True),
    Col("boite", "ID boîte", "Box ID", 9),
    Col("position", "Position", "Position", 8),
    Col("ligne", "Ligne", "Row", 6),
    Col("colonne", "Colonne", "Column", 7),
    Col("nom", "Nom", "Name", 18),
    Col("type_echantillon", "Type d'échantillon", "Sample type", 18),
    Col("type_tube", "Type de tube", "Tube type", 15),
    Col("tags", "Tags", "Tags", 18),
    Col("tags_herites", "Tags hérités", "Inherited tags", 18, calculee=True),
    Col("heriter_tags", "Hériter les tags", "Inherit tags", 13),
    Col("statut", "Statut", "Status", 10),
    Col("date_congelation", "Date de congélation", "Freezing date", 12),
    Col("provenance", "Provenance", "Source", 14),
    Col("bouchon", "Couleur du bouchon", "Cap colour", 10),
    Col("groupe", "Groupe", "Group", 10),
    Col("notes", "Notes", "Notes", 26),
    Col("lien", "Lien", "Link", 14),
    Col("lien_b414", "Lien B414", "B414 link", 24),
    Col("lien_cle", "Lien CLÉ / Labguru", "CLÉ / Labguru link", 24),
    Col("precieux", "Précieux", "Precious", 8),
    Col("risque", "Risque", "Hazard", 8),
    Col("cycles", "Cycles", "Cycles", 7),
    Col("quantite", "Quantité restante", "Remaining", 9),
    Col("issu_de", "Issu de", "Derived from", 9),
    Col("date_ajout", "Date d'ajout", "Date added", 12),
    Col("variables_modele", "Variables du modèle", "Template variables", 20),
    Col("code", "Code-barres", "Barcode", 16),
    Col("garder_jusqu_au", "À garder jusqu'au", "Keep until", 13),
]

COLS_MOUVEMENTS = [
    Col("numero", "N°", "No.", 5),
    Col("date", "Date de la demande", "Requested on", 14),
    Col("demandeur", "Demandé par", "Requested by", 13),
    Col("action", "Action", "Action", 12),
    Col("objet", "Objet (adresse ou ID)", "Object (address or ID)", 20),
    Col("destination", "Destination", "Destination", 18),
    Col("valeur", "Valeur", "Value", 16),
    Col("commentaire", "Commentaire", "Comment", 26),
    Col("etat", "État", "State", 11, calculee=True),
    Col("traite_le", "Traité le", "Processed on", 12, calculee=True),
    Col("motif", "Motif", "Reason", 24, calculee=True),
    Col("id", "ID", "ID", 8),
]

COLS_A_VERIFIER = [
    Col("gravite", "Gravité", "Severity", 9),
    Col("fichier", "Fichier", "File", 14),
    Col("onglet", "Onglet", "Sheet", 14),
    Col("cellule", "Cellule", "Cell", 8),
    Col("objet", "Objet", "Object", 10),
    Col("probleme", "Problème", "Problem", 34),
    Col("valeur", "Valeur trouvée", "Value found", 18),
    Col("proposition", "Proposition", "Suggestion", 30),
    Col("detecte_le", "Détecté le", "Detected on", 12),
    Col("resolu", "Résolu", "Resolved", 8),
]

COLS_EMPRUNTS = [
    Col("objet", "Objet (adresse ou ID)", "Object (address or ID)", 20),
    Col("nom", "Nom", "Name", 18),
    Col("emprunteur", "Emprunté par", "Borrowed by", 14),
    Col("sorti_le", "Sorti le", "Out on", 12),
    Col("retour_prevu", "Retour prévu", "Due back", 12),
    Col("rendu_le", "Rendu le", "Returned on", 12),
    Col("remarques", "Motif / remarques", "Purpose / notes", 26),
    Col("id", "ID", "ID", 8),
    Col("adresse_origine", "Emplacement d'origine", "Original location", 24),
    Col("boite_origine", "Boîte d'origine", "Original box", 14),
    Col("position_origine", "Position d'origine", "Original position", 14),
]

COLS_ENTRETIENS = [
    Col("nom", "Appareil", "Device", 18),
    Col("date", "Date", "Date", 12),
    Col("genre", "Entretien", "Upkeep", 24),
    Col("mesure", "Mesure", "Reading", 12),
    Col("par", "Fait par", "Done by", 14),
    Col("remarques", "Remarques", "Notes", 40),
    Col("termine_le", "Réparé le", "Repaired on", 12),
    Col("id", "ID", "ID", 8),
    Col("appareil", "ID appareil", "Device ID", 10),
]

COLS_CORBEILLE = [
    Col("objet", "ID objet", "Object ID", 9),
    Col("type_objet", "Type d'objet", "Object type", 11),
    Col("nom", "Nom", "Name", 22),
    Col("origine", "Emplacement d'origine", "Original location", 20),
    Col("retire_le", "Retiré le", "Removed on", 12),
    Col("retire_par", "Retiré par", "Removed by", 12),
    Col("motif", "Motif", "Reason", 22),
    Col("operation", "Opération", "Operation", 12),
    Col("donnees", "Données (technique)", "Data (technical)", 30),
]

COLS_JOURNAL = [
    Col("date", "Date", "Date", 17),
    Col("auteur", "Auteur", "Author", 12),
    Col("origine", "Origine", "Origin", 10),
    Col("operation", "Opération", "Operation", 12),
    Col("effet", "N° d'effet", "Effect no.", 6),
    Col("objet", "Objet", "Object", 9),
    Col("adresse", "Adresse", "Address", 18),
    Col("champ", "Champ", "Field", 14),
    Col("avant", "Avant", "Before", 20),
    Col("apres", "Après", "After", 20),
]

# --- Configuration.xlsx --------------------------------------------------------

COLS_INVENTAIRE = [
    Col("parametre", "Paramètre", "Setting", 30),
    Col("valeur", "Valeur", "Value", 26),
    Col("choix", "Choix possibles", "Possible values", 40),
    Col("cle", "Clé", "Key", 22),
]

COLS_APPAREILS = [
    Col("nom", "Nom", "Name", 12),
    Col("type", "Type", "Type", 22),
    Col("libelles_niveaux", "Libellés des niveaux personnalisés", "Custom level labels", 44),
    Col("hierarchie_libre", "Hiérarchie libre", "Free hierarchy", 12),
    Col("temperature", "Température", "Temperature", 12),
    Col("piece", "Pièce", "Room", 12),
    Col("couleur", "Couleur", "Colour", 10),
    Col("etages", "Étages", "Shelves", 8),
    Col("racks_par_etage", "Racks par étage", "Racks per shelf", 10),
    Col("colonnes_tiroirs", "Tiroirs par rangée", "Drawers per row", 10),
    Col("facade_tiroirs", "Façade des tiroirs", "Drawer layout", 26),
    Col("gabarit_rack", "Gabarit de rack", "Rack template", 14),
    Col("gabarit_boite", "Type de boîte par défaut", "Default box type", 18),
    Col("notation_positions", "Notation des positions", "Position notation", 18),
    Col("ordre_remplissage", "Ordre de remplissage", "Filling order", 18),
    Col("sauter_i", "Sauter la lettre I", "Skip letter I", 14),
    Col("largeur", "Largeur (cm)", "Width (cm)", 9),
    Col("hauteur", "Hauteur (cm)", "Height (cm)", 9),
    Col("profondeur", "Profondeur (cm)", "Depth (cm)", 9),
    Col("tags", "Tags", "Tags", 18),
    Col("heriter_tags", "Hériter les tags", "Inherit tags", 13),
    Col("remarques", "Remarques", "Notes", 26),
    Col("marque", "Marque", "Manufacturer", 14),
    Col("modele", "Modèle", "Model", 14),
    Col("numero_serie", "N° de série", "Serial number", 16),
    Col("numero_inventaire", "N° d'inventaire", "Inventory number", 16),
    Col("date_achat", "Date d'achat", "Purchase date", 12),
    Col("contrat_maintenance", "Contrat de maintenance", "Maintenance contract", 22),
    Col("dernier_degivrage", "Dernier dégivrage", "Last defrost", 14),
    Col("prochaine_maintenance", "Prochaine maintenance", "Next maintenance", 16),
    Col("contact_alarme", "Contact alarme", "Alarm contact", 20),
    Col("emplacement_cle", "Emplacement de la clé", "Key location", 18),
    Col("consigne_panne", "Consigne en cas de panne", "Failure instructions", 36),
    Col("allure", "Forme 3D", "3D shape", 14),
    Col("rythmes_entretien", "Rythmes d'entretien", "Upkeep schedule", 24),
    Col("decor_porte", "Façade", "Door layout", 24),
    Col("ordre", "Ordre", "Order", 8),
    Col("archive", "Archivé", "Archived", 8),
] + SUIVI + [Col("id", "ID", "ID", 8)]

COLS_STRUCTURE = [
    Col("niveau", "Niveau", "Level", 9),
    Col("appareil", "Appareil", "Device", 11),
    Col("parent", "Parent (ID)", "Parent (ID)", 10),
    Col("numero", "Numéro", "Number", 8),
    Col("nom", "Nom (étage)", "Name (shelf)", 16),
    Col("capacite", "Capacité", "Capacity", 9),
    Col("disposition", "Disposition", "Layout", 18),
    Col("tags", "Tags", "Tags", 18),
    Col("heriter_tags", "Hériter les tags", "Inherit tags", 13),
    Col("remarques", "Remarques", "Notes", 26),
] + SUIVI + [Col("id", "ID", "ID", 8),
             Col("colonnes_plateau", "Colonnes du plateau", "Shelf columns", 12),
             Col("rangees_plateau", "Rangées du plateau", "Shelf rows", 12),
             Col("hauteur_utile", "Hauteur utile (cm)", "Usable height (cm)", 12),
             Col("taille_carreau_cm", "Côté du carreau (cm)", "Grid cell side (cm)", 14)]

COLS_GABARITS_RACKS = [
    Col("nom", "Nom", "Name", 14),
    Col("tiroirs", "Tiroirs", "Drawers", 8),
    Col("places", "Places par tiroir", "Slots per drawer", 10),
    Col("largeur", "Largeur (cm)", "Width (cm)", 9),
    Col("hauteur", "Hauteur (cm)", "Height (cm)", 9),
    Col("profondeur", "Profondeur (cm)", "Depth (cm)", 9),
    Col("hauteur_boite_max", "Hauteur de boîte max (cm)", "Max box height (cm)", 11),
    Col("remarques", "Remarques", "Notes", 26),
    Col("id", "ID", "ID", 8),
    Col("genre", "Type de rack", "Rack type", 16),
]

COLS_GABARITS_BOITES = [
    Col("nom", "Nom", "Name", 22),
    Col("nom_fr", "Nom français", "French name", 22),
    Col("nom_en", "Nom anglais", "English name", 22),
    Col("genre", "Genre", "Kind", 16),
    Col("lignes", "Lignes", "Rows", 7),
    Col("colonnes", "Colonnes", "Columns", 8),
    Col("capacite", "Capacité", "Capacity", 9),
    Col("types_tubes", "Types de tubes acceptés", "Accepted tube types", 34),
    Col("hauteur", "Hauteur (cm)", "Height (cm)", 9),
    Col("id", "ID", "ID", 8),
]

COLS_TYPES_TUBES = [
    Col("nom", "Nom", "Name", 22),
    Col("volume", "Volume (mL)", "Volume (mL)", 10),
    Col("hauteur", "Hauteur (cm)", "Height (cm)", 9),
    Col("id", "ID", "ID", 8),
]

COLS_TYPES_ECHANTILLONS = [
    Col("type", "Type d'échantillon", "Sample type", 30),
    Col("ordre", "Ordre", "Order", 6),
    Col("libelle", "Champ", "Field", 26),
    Col("genre", "Genre de champ", "Field kind", 16),
    Col("unite", "Unité", "Unit", 8),
    Col("choix", "Choix", "Choices", 30),
    Col("obligatoire", "Obligatoire", "Required", 9),
    Col("defaut", "Valeur par défaut", "Default", 14),
    Col("aide", "Aide", "Help", 30),
    Col("visible", "Visible", "Visible", 8),
    Col("cle", "Clé du champ", "Field key", 20),
    Col("seuil_cycles", "Seuil d'alerte cycles", "Cycle alert threshold", 16),
    Col("garde_mois", "Durée de garde (mois)", "Retention (months)", 16),
]

COLS_TAGS = [
    Col("nom", "Nom", "Name", 18),
    Col("categorie", "Catégorie", "Category", 12),
    Col("couleur", "Couleur", "Colour", 10),
    Col("synonymes", "Synonymes", "Synonyms", 24),
    Col("description", "Description", "Description", 30),
    Col("etat", "État", "State", 9),
    Col("id", "ID", "ID", 8),
]

COLS_CATEGORIES_TAGS = [
    Col("nom", "Nom", "Name", 14),
    Col("icone", "Icône", "Icon", 7),
    Col("un_seul", "Un seul par objet", "One per object", 12),
    Col("obligatoire", "Obligatoire sur les boîtes", "Required on boxes", 14),
    Col("description", "Description", "Description", 40),
]

COLS_GLOSSAIRE = [
    Col("groupe", "Groupe", "Group", 18),
    Col("termes", "Termes équivalents", "Equivalent terms", 60),
    Col("actif", "Actif", "Active", 8),
    Col("fourni", "Fourni", "Provided", 9),
    Col("id", "ID", "ID", 10),
]

COLS_PALETTES = [
    Col("palette", "Palette", "Palette", 16),
    Col("ordre", "Ordre", "Order", 6),
    Col("nom", "Nom de la couleur", "Colour name", 18),
    Col("code", "Code", "Code", 10),
]

COLS_CASES = [
    Col("onglet", "Onglet", "Sheet", 16),
    Col("cellule", "Cellule", "Cell", 8),
    Col("cellule_tags", "Cellule tags", "Tags cell", 8),
    Col("appareil", "Appareil (ID)", "Device (ID)", 10),
    Col("etage", "Étage", "Shelf", 6),
    Col("rack", "Rack", "Rack", 6),
    Col("tiroir", "Tiroir", "Drawer", 6),
    Col("place", "Place", "Slot", 6),
    Col("chemin", "Chemin hiérarchique", "Hierarchy path", 24),
    Col("boite", "Boîte (ID)", "Box (ID)", 10),
    Col("contenu_ecrit", "Contenu écrit", "Written contents", 24),
    Col("bas_ecrit", "Ligne du bas écrite", "Written bottom line", 24),
]

# Registre des classeurs (Détails.xlsx) : quel fichier porte quel appareil, tel que le logiciel l'a écrit.
COLS_FICHIERS = [
    Col("role", "Rôle", "Role", 20),
    Col("chemin", "Fichier", "File", 40),
    Col("revision", "Révision", "Revision", 9),
    Col("empreinte", "Empreinte", "Fingerprint", 66),
    Col("contenu", "Empreinte du contenu", "Content fingerprint", 20),
]

# Titres d'étage et en-têtes de rack des plans : cases modifiables dans Excel. Le texte écrit
# par le logiciel sert de témoin ; une case différente renomme l'étage ou le rack.
COLS_TITRES = [
    Col("onglet", "Onglet", "Sheet", 16),
    Col("cellule", "Cellule", "Cell", 8),
    Col("genre", "Genre", "Kind", 8),
    Col("appareil", "Appareil (ID)", "Device (ID)", 10),
    Col("etage", "Étage", "Shelf", 6),
    Col("rack", "Rack (ID)", "Rack (ID)", 10),
    Col("texte_ecrit", "Texte écrit", "Written text", 30),
]

# Feuilles de tubes : une ligne par place des grilles, et par tube des boîtes sans positions.
# « tableau » et « valeurs_tableau » : liste à droite des grilles dans les classeurs d'avant, jamais plus écrits.
COLS_TUBES_GRILLES = [
    Col("onglet", "Onglet", "Sheet", 16),
    Col("cellule", "Cellule", "Cell", 8),
    Col("boite", "Boîte (ID)", "Box (ID)", 10),
    Col("ligne", "Ligne", "Row", 6),
    Col("colonne", "Colonne", "Column", 6),
    Col("tube", "Tube (ID)", "Tube (ID)", 10),
    Col("texte_ecrit", "Texte écrit", "Written text", 40),
    Col("tableau", "Cellules tableau", "Table cells", 40),
    Col("valeurs_tableau", "Valeurs tableau", "Table values", 40),
    Col("onglet_liste", "Onglet de la liste", "List sheet", 16),
    Col("cellules_liste", "Cellules de la liste", "List cells", 40),
    Col("valeurs_liste", "Valeurs de la liste", "List values", 40),
    Col("cellules_contenu", "Cellules du contenu", "Contents cells", 40),
]

# --- Listes de valeurs (clé interne → libellés) ------------------------------

LISTES = {
    "type_appareil": {
        "vertical": ("Congélateur vertical", "Upright freezer"),
        "tiroirs": ("Congélateur à tiroirs", "Drawer freezer"),
        "paillasse": ("Paillasse / étagère", "Bench / shelf"),
        "azote": ("Cuve d’azote", "Liquid nitrogen tank"),
        "personnalise": ("Personnalisé", "Custom"),
    },
    "disposition": {
        "racks": ("racks à tiroirs", "drawer racks"),
        "ouverte": ("étagère ouverte", "open shelf"),
        "vide": ("vide", "empty"),
        "bac": ("tiroir libre", "free-stacking drawer"),
    },
    "niveau_structure": {
        "etage": ("Étage", "Shelf"),
        "tiroir": ("Tiroir", "Drawer"),
        "contenant": ("Contenant", "Container"),
    },
    "niveau_boite": {
        "simple": ("simple", "simple"),
        "detaillee": ("détaillée", "detailed"),
    },
    "etat_boite": {
        "occupee": ("occupée", "in use"),
        "a_verifier": ("à vérifier", "to check"),
        "a_jeter": ("à jeter", "to discard"),
        "precieuse": ("précieuse", "precious"),
    },
    "risque": {
        "aucun": ("—", "—"),
        "ogm": ("OGM", "GMO"),
        "l2": ("L2", "BSL2"),
        "mot": ("MOT", "MOT"),
    },
    "constat": {
        "conforme": ("conforme", "as expected"),
        "ecarts": ("écarts corrigés", "differences fixed"),
        "introuvable": ("introuvable", "not found"),
    },
    "statut_tube": {
        "present": ("présent", "present"),
        "sorti": ("sorti", "out"),
        "epuise": ("épuisé", "used up"),
        "jete": ("jeté", "discarded"),
        "perdu": ("perdu", "lost"),
        "corbeille": ("dans la corbeille", "in trash"),
    },
    "genre_rack": {
        "tiroirs": ("Tiroirs", "Drawers"),
        "etagere": ("Étagère à boîtes", "Box shelf"),
        "falcon": ("Tiroirs Falcon", "Falcon drawers"),
        "etagere_falcon": ("Étagère à Falcon", "Falcon shelf"),
        "pile": ("Pile libre", "Free stack"),
    },
    "genre_boite": {
        "grille": ("Grille", "Grid"),
        "compartiments": ("Compartimentée", "Compartments"),
        "libre": ("Non ordonnée", "Unordered"),
    },
    "genre_champ": {
        "texte": ("texte court", "short text"),
        "texte_long": ("texte long", "long text"),
        "nombre": ("nombre", "number"),
        "date": ("date", "date"),
        "liste": ("liste de choix", "choice list"),
        "multi": ("choix multiples", "multiple choice"),
        "case": ("case à cocher", "checkbox"),
        "lien": ("lien", "link"),
        "reference": ("référence à un tube", "tube reference"),
        "tag": ("tag", "tag"),
    },
    "entretien": {
        "degivrage": ("dégivrage", "defrosting"),
        "nettoyage": ("nettoyage", "cleaning"),
        "maintenance": ("visite de maintenance", "maintenance visit"),
        "azote": ("azote liquide", "liquid nitrogen"),
        "temperature": ("relevé de température", "temperature reading"),
        "panne": ("panne ou alarme", "failure or alarm"),
        "autre": ("autre", "other"),
    },
    "action_mouvement": {
        "ranger": ("ranger", "store"),
        "deplacer": ("déplacer", "move"),
        "sortir": ("sortir", "take out"),
        "remettre": ("remettre", "put back"),
        "epuiser": ("épuiser", "use up"),
        "jeter": ("jeter", "discard"),
        "taguer": ("taguer", "tag"),
        "noter": ("noter", "note"),
    },
    "etat_mouvement": {
        "attente": ("en attente", "pending"),
        "applique": ("appliqué", "applied"),
        "refuse": ("refusé", "refused"),
    },
    "etat_tag": {
        "actif": ("actif", "active"),
        "archive": ("archivé", "archived"),
    },
    "oui_non": {
        "oui": ("oui", "yes"),
        "non": ("non", "no"),
    },
    "notation_positions": {
        "alphanumerique": ("alphanumérique", "alphanumeric"),
        "numerique": ("numérique", "numeric"),
    },
    "ordre_remplissage": {
        "ligne": ("par ligne", "by row"),
        "colonne": ("par colonne", "by column"),
        "serpentin": ("en serpentin", "serpentine"),
    },
}


def valeur(liste, cle, langue):
    libelles = LISTES[liste].get(cle)
    if libelles is None and liste == "risque":
        return str(cle)
    fr, en = libelles
    return fr if langue == "fr" else en


def valeurs(liste, langue):
    return [valeur(liste, c, langue) for c in LISTES[liste]]
