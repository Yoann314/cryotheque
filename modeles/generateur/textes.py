"""Textes affichés dans les classeurs (français / anglais)."""

import json

from .schema import valeur

TEXTES = {
    "titre_plans": ("Cryothèque — Plans des appareils", "Cryothèque — Device maps"),
    "titre_details": ("Cryothèque — Détails (tubes et suivi)", "Cryothèque — Details (tubes and tracking)"),
    "titre_config": ("Cryothèque — Configuration", "Cryothèque — Configuration"),
    "maj": ("Mis à jour le {date} par {auteur}", "Updated on {date} by {auteur}"),
    "regle_plan": (
        "Une case = une boîte. Écrivez son nom dans une case vide, corrigez-le ou effacez-le. Sous le nom, choisissez ses tags avec ▾. "
        "Le nom d'un étage ou d'un rack se réécrit aussi. Le reste est protégé. Le numéro 1 est en bas, le rack 1 à gauche. "
        "Fermez le fichier quand vous avez fini.",
        "One cell = one box. Type its name in an empty cell, correct it or clear it. Under the name, pick its tags with ▾. "
        "The name of a shelf or rack can be retyped too. Everything else is locked. Number 1 is at the bottom, rack 1 on the left. "
        "Close the file when you are done."),
    "role_accueil": ("page d'entrée d'une version plus récente : fermez Cryothèque, puis rouvrez-la",
                     "start page of a newer version: close Cryotheque, then open it again"),
    "lien_accueil": ("← Chercher · Toutes les pièces", "← Search · All rooms"),
    "lien_plan": ("← Plan de l'appareil", "← Device map"),
    "lien_chercher": ("🔍 Chercher", "🔍 Search"),
    "poses_ici": ("Posé ici : ", "Placed here: "),
    "couche": ("Couche {n}", "Layer {n}"),
    "compte_objet": ("{n} objet posé", "{n} placed object"),
    "compte_objets": ("{n} objets posés", "{n} placed objects"),
    "places_libres": ("{n} places libres", "{n} free slots"),
    "sommaire_vide": ("Aucun appareil pour l'instant.", "No device yet."),
    "regle_chercher": (
        "Écrivez dans la case jaune : un nom de tube ou de boîte, une personne, un projet, une adresse… puis Entrée. "
        "Cliquez une réponse : le fichier de l'appareil s'ouvre au bon endroit.",
        "Type in the yellow cell: a tube or box name, a person, a project, an address… then Enter. "
        "Click an answer: the device's file opens at the right place."),
    "chercher_exemple": ("← Écrivez ici ce que vous cherchez. Plusieurs mots possibles : plasma alice",
                         "← Type here what you are looking for. Several words are fine: plasma alice"),
    "chercher_rien": ("Rien trouvé. Essayez avec moins de lettres.", "Nothing found. Try fewer letters."),
    "chercher_nombre": ("réponse(s).", "answer(s)."),
    "chercher_trop": ("Les premières sont affichées ; ajoutez un mot pour préciser.",
                      "The first ones are shown; add a word to narrow down."),
    "titre_pieces": ("Les pièces, appareil par appareil", "Rooms, device by device"),
    "regle_pieces": (
        "Chaque appareil est dessiné de face, porte ouverte : étage du haut en haut, rack 1 à gauche. Une case = boîtes rangées / places. "
        "Plus c'est bleu, plus c'est rempli ; orange = plein. Cliquez une case : le fichier de l'appareil s'ouvre à cet endroit.",
        "Each device is drawn from the front, door open: top shelf at the top, rack 1 on the left. A cell = boxes / slots. "
        "The bluer, the fuller; orange = full. Click a cell: the device's file opens at that place."),
    "titre_appareils": ("Les appareils", "Devices"),
    "regle_appareils": ("Cliquez un appareil pour ouvrir son fichier. Cette page se met à jour toute seule.",
                        "Click a device to open its file. This page updates itself."),
    "regle_toutes_boites": (
        "Toutes les boîtes de tous les appareils. Filtrez avec ▾, puis cliquez un nom : le plan s'ouvre au bon endroit. "
        "Pour corriger une boîte, écrivez sur le plan.",
        "Every box in every device. Filter with ▾, then click a name: the map opens at the right place. "
        "To correct a box, type on the map."),
    "regle_tous_tubes": (
        "Tous les tubes notés un par un. Filtrez avec ▾, puis cliquez un nom : la grille de sa boîte s'ouvre.",
        "Every tube recorded one by one. Filter with ▾, then click a name: the grid of its box opens."),
    "nature_boite": ("Boîte", "Box"),
    "nature_tube": ("Tube", "Tube"),
    "nature_objet": ("Objet", "Object"),
    "dans_boite": ("{boite} · position {position}", "{boite} · position {position}"),
    "col_nature": ("Quoi", "What"),
    "col_piece": ("Pièce", "Room"),
    "col_ou": ("Où", "Where"),
    "col_dans": ("Boîte ou adresse", "Box or address"),
    "col_type": ("Type", "Type"),
    "col_temperature": ("Température", "Temperature"),
    "col_boites": ("Boîtes", "Boxes"),
    "col_libres": ("Places libres", "Free slots"),
    "col_remplissage": ("Remplissage", "Fill level"),
    "col_tubes_notes": ("Tubes notés", "Tubes recorded"),
    "col_surtout": ("Surtout à", "Mostly"),
    "col_tube": ("Tube", "Tube"),
    "col_boite": ("Boîte", "Box"),
    "col_position": ("Position", "Position"),
    "col_congele": ("Congelé le", "Frozen on"),
    "col_quoi": ("Nom", "Name"),
    "col_adresse": ("Adresse", "Address"),
    "col_appareil": ("Appareil", "Device"),
    "col_tubes": ("Tubes", "Tubes"),
    "col_tags": ("Tags", "Tags"),
    "col_alerte": ("Attention", "Warning"),
    "col_date": ("Entrée le", "Stored on"),
    "col_notes": ("Notes", "Notes"),
    "objet_pose": ("Objet posé, rangée {rang}, colonne {col}", "Placed object, row {rang}, column {col}"),
    "rack_falcon": ("niveaux hauts (Falcon)", "tall levels (Falcon)"),
    "rack_etagere": ("étagère, sortie à gauche", "shelf, opens on the left"),
    "pas_de_rack": ("(pas de rack)", "(no rack)"),
    "boite_libre": ("Rangement libre, sans position. Pour ajouter ou sortir un tube, utilisez le logiciel.",
                    "Free layout, no positions. To add or take out a tube, use the software."),
    "devant": ("devant", "front"),
    "au_fond": ("au fond", "back"),
    "titre_tubes": ("les boîtes vues de dessus", "boxes seen from above"),
    "regle_tubes": (
        "Un carré = une place, à la couleur du bouchon du tube. Écrivez un nom dans une place libre pour ajouter un tube ; "
        "corrigez la première ligne pour le renommer. Pour sortir ou déplacer un tube, utilisez le logiciel.",
        "One square = one position, in the colour of the tube's cap. Type a name in a free position to add a tube; "
        "correct the first line to rename it. To take out or move a tube, use the software."),
    "leg_bouchon": ("couleur du bouchon", "cap colour"),
    "leg_sans_bouchon": ("bouchon non noté", "cap not recorded"),
    "leg_place_libre": ("place libre", "free position"),
    "leg_sorti": ("tube sorti", "taken out"),
    "leg_contamine": ("contaminé", "contaminated"),
    "sommaire_boites": ("{n} boîtes sur cette page. Cliquez un nom pour y descendre.",
                        "{n} boxes on this page. Click a name to jump to it."),
    "tubes_ranges": ("{n} tubes", "{n} tubes"),
    "falcon_dedans": ("▼ {n} tubes dedans", "▼ {n} tubes inside"),
    "dans_falcon": ("Dans {nom}{position} : {n} tubes", "Inside {nom}{position}: {n} tubes"),
    "titre_liste_tubes": ("tous les tubes, un par ligne", "all tubes, one per line"),
    "regle_liste_tubes": (
        "Filtrez avec ▾. Les cases blanches se corrigent ici : nom, tags, variables. Cliquez une position pour voir le tube dans sa boîte.",
        "Filter with ▾. White cells can be corrected here: name, tags, variables. Click a position to see the tube in its box."),
    "liste_couleur": ("", ""),
    "liste_nom": ("Nom", "Name"),
    "liste_boite": ("Boîte", "Box"),
    "liste_position": ("Position", "Position"),
    "liste_emplacement": ("Où", "Where"),
    "liste_type": ("Type", "Type"),
    "liste_congele": ("Congelé le", "Frozen on"),
    "liste_statut": ("État", "Status"),
    "liste_tags_boite": ("Tags de la boîte", "Box tags"),
    "liste_tags": ("Tags du tube", "Tube tags"),
    "liste_dans": ("{nom}, dans {boite}", "{nom}, in {boite}"),
    "liste_microtube": ("tube dans un Falcon", "tube inside a Falcon"),
    "aide_titre": ("Aide et couleurs", "Help and colours"),
    "legende_cases": ("Cases du plan", "Map cells"),
    "legende_tags": ("Couleurs des tags (catégorie Personne)", "Tag colours (Person category)"),
    "leg_inexistante": ("Emplacement qui n'existe pas (tiroir plus court, rack absent).",
                        "Location that does not exist (shorter drawer, missing rack)."),
    "leg_libre": ("Place libre.", "Free slot."),
    "leg_sans_tag": ("Boîte sans tag de personne.", "Box without a person tag."),
    "leg_precieuse": ("Bordure rouge : boîte précieuse. Couleur de fond : tag Personne.",
                      "Red border: precious box. Background colour: Person tag."),
    "leg_risque": ("Boîte biologique à risque (OGM, L2, MOT).", "Biohazard box (GMO, BSL2, MOT)."),
    "leg_remplissage": ("Boîte détaillée : tubes présents / capacité.", "Detailed box: tubes present / capacity."),
    "aucun_tag": ("Aucun tag pour l'instant.", "No tags yet."),
    "type_libre": ("Type sans champ particulier : nom et notes.", "Type without specific fields: name and notes."),
}


def t(cle, langue):
    fr, en = TEXTES[cle]
    return fr if langue == "fr" else en


def temperature(app, langue):
    """Ce que l'inventaire note, dit dans la langue de ses classeurs."""
    texte = str(app.temperature or "")
    return texte if langue == "fr" else texte.replace("azote", "nitrogen").replace("ambiante", "ambient")


AIDE = (
    ["Chercher une boîte ou un tube : ouvrez Cryothèque.xlsx (lien en haut à gauche du plan) et écrivez un mot dans la case jaune.",
     "Ranger une boîte : écrivez son nom dans une case blanche. La sortir : effacez son nom. La renommer : corrigez-le. "
     "Le logiciel relit tout à sa prochaine ouverture et montre ce qui a changé avant de l'accepter.",
     "Les tags (personne, projet…) se choisissent sous le nom, avec ▾. Pour en mettre plusieurs, séparez-les par « · ».",
     "Un tube : cliquez le nombre sous une boîte pour ouvrir sa grille. Chaque carré est une position, à la couleur du bouchon ; "
     "écrivez un nom dans un carré vide pour ajouter un tube.",
     "Un Falcon qui contient de petits tubes les montre juste sous sa boîte, un carré par tube.",
     "Liste des tubes : un tube par ligne, à trier et à filtrer. Les cellules blanches s'y corrigent : nom, tags, variables.",
     "Une case = une boîte : n'en notez pas deux dans la même.",
     "Tout le reste est protégé : une fausse manœuvre ne peut pas abîmer le fichier. S'il est perdu ou abîmé, le logiciel le refait."],
    ["Find a box or a tube: open Cryotheque.xlsx (link at the top left of the map) and type a word in the yellow cell.",
     "Store a box: type its name in a white cell. Take it out: clear the name. Rename it: correct the name. "
     "The software reads everything the next time it opens and shows what changed before accepting it.",
     "Tags (person, project…) are picked under the name, with ▾. For several tags, separate them with « · ».",
     "A tube: click the number under a box to open its grid. Each square is a position, in the colour of the cap; "
     "type a name in an empty square to add a tube.",
     "A Falcon that holds small tubes shows them right under its box, one square per tube.",
     "Tube list: one tube per line, to sort and filter. White cells can be corrected there: name, tags, variables.",
     "One cell = one box: do not write two in the same cell.",
     "Everything else is locked: a slip cannot damage the file. If it is lost or damaged, the software rebuilds it."])


def aide(langue):
    return AIDE[langue != "fr"]


LISEZ_MOI = {
    "details": (
        [
            "■ À quoi sert ce classeur",
            "Le détail des tubes rangés dans les boîtes « détaillées », et le suivi : mouvements demandés, points à vérifier, emprunts, corbeille, journal récent.",
            "■ Tubes",
            "Une ligne par tube. ID boîte relie le tube à sa boîte (fichier de l'appareil, dans le dossier de sa pièce). Ligne et Colonne donnent la position (A = 1) ; la colonne Position n'est qu'un affichage.",
            "Les colonnes à droite des champs communs dépendent du type d'échantillon : laissez vides celles qui ne concernent pas le tube.",
            "■ Mouvements",
            "Pour demander un changement sans le logiciel (depuis un téléphone, par exemple) : ajoutez une ligne. Le logiciel l'appliquera à la prochaine ouverture, après confirmation.",
            "■ À vérifier, Corbeille, Journal",
            "Remplis par le logiciel. Rien n'est jamais supprimé directement : tout passe par la corbeille, et chaque modification est inscrite dans historique/journal.csv.",
            "■ Règle du verrou",
            "Si le fichier Cryotheque.verrou existe dans ce dossier, ouvrez ce classeur en lecture seule.",
        ],
        [
            "■ What this workbook is for",
            "Details of tubes stored in « detailed » boxes, and tracking: requested movements, items to check, loans, trash, recent log.",
            "■ Tubes",
            "One row per tube. Box ID links the tube to its box (in the device's file, in its room folder). Row and Column give the position (A = 1); the Position column is display only.",
            "Columns to the right of the common fields depend on the sample type: leave blank those that do not apply.",
            "■ Movements",
            "To request a change without the software (from a phone, for instance): add a row. The software applies it at the next opening, after confirmation.",
            "■ To check, Trash, Log",
            "Filled by the software. Nothing is ever deleted directly: everything goes through the trash, and every change is written to historique/journal.csv.",
            "■ Lock rule",
            "If the file Cryotheque.verrou exists in this folder, open this workbook read-only.",
        ],
    ),
    "configuration": (
        [
            "■ À quoi sert ce classeur",
            "L'organisation de l'inventaire : appareils et leur structure, gabarits de racks et de boîtes, types d'échantillons et leurs champs, tags, palettes.",
            "■ Structure",
            "Une ligne par étage (parent = appareil) et par tiroir (parent = rack, ou appareil pour un congélateur à tiroirs). Capacité = racks de l'étage, places du tiroir ou places d'une étagère ouverte. C'est ici que se décrivent les exceptions (étage à 3 racks, tiroir plus court).",
            "■ Types d'échantillons",
            "Une ligne par champ. Ajouter un champ ne touche pas les tubes existants. Pour retirer un champ, passez Visible à « non » : ses valeurs sont conservées.",
            "■ Tags",
            "Nom, catégorie, couleur (code #RRGGBB), synonymes séparés par des virgules. Un tag archivé reste sur les objets mais n'est plus proposé.",
            "■ Conseil",
            "Préférez l'assistant du logiciel pour décrire un nouvel appareil : il vérifie la cohérence et montre un aperçu.",
        ],
        [
            "■ What this workbook is for",
            "How the inventory is organised: devices and their structure, rack and box templates, sample types and their fields, tags, palettes.",
            "■ Structure",
            "One row per shelf (parent = device) and per drawer (parent = rack, or device for a drawer freezer). Capacity = racks on the shelf, slots in the drawer or slots on an open shelf. Exceptions are described here (3-rack shelf, shorter drawer).",
            "■ Sample types",
            "One row per field. Adding a field does not touch existing tubes. To remove a field, set Visible to « no »: its values are kept.",
            "■ Tags",
            "Name, category, colour (#RRGGBB code), synonyms separated by commas. An archived tag stays on objects but is no longer suggested.",
            "■ Tip",
            "Prefer the software's wizard to describe a new device: it checks consistency and shows a preview.",
        ],
    ),
}


def lisez_moi(classeur, langue):
    fr, en = LISEZ_MOI[classeur]
    return fr if langue == "fr" else en


def parametres(inv, langue):
    fr = langue == "fr"
    oui, non = valeur("oui_non", "oui", langue), valeur("oui_non", "non", langue)
    P = [
        ("nom", "Nom de l'inventaire", "Inventory name", inv.nom, ""),
        ("labo", "Laboratoire", "Laboratory", inv.labo, ""),
        ("langue", "Langue", "Language", langue, "fr, en"),
        ("format_date", "Format de date", "Date format", "JJ/MM/AAAA" if fr else "DD/MM/YYYY",
         "JJ/MM/AAAA, AAAA-MM-JJ, MM/JJ/AAAA" if fr else "DD/MM/YYYY, YYYY-MM-DD, MM/DD/YYYY"),
        ("notation", "Notation des positions", "Position notation",
         valeur("notation_positions", inv.notation_positions, langue),
         "alphanumérique (A1), numérique (1)" if fr else "alphanumeric (A1), numeric (1)"),
        ("sauter_i", "Sauter la lettre I", "Skip the letter I", oui if inv.sauter_i else non, f"{oui}, {non}"),
        ("ordre_remplissage", "Ordre de remplissage", "Filling order",
         valeur("ordre_remplissage", inv.ordre_remplissage, langue),
         "par ligne, par colonne, en serpentin" if fr else "by row, by column, serpentine"),
        ("palette", "Palette", "Palette", "Cryotech", "Cryotech, Okabe-Ito, Sobre, Vive"),
        ("coloration", "Colorer les plans selon la catégorie", "Colour maps by category",
         "Personne" if fr else "Person", "Personne, Projet, Équipe, Autre" if fr else "Person, Project, Team, Other"),
        ("tags_sur_plan", "Tags sur le plan", "Tags on the map", "ligne sous le contenu" if fr else "line under contents",
         "ligne sous le contenu, non" if fr else "line under contents, no"),
        ("noms_niveaux", "Noms des niveaux", "Level names",
         "Étage, Rack, Tiroir, Place" if fr else "Shelf, Rack, Drawer, Slot", ""),
        ("delai_verrou", "Reprise d'un verrou inactif après (minutes)", "Take over an idle lock after (minutes)", 15, ""),
        ("journal_recent", "Lignes du journal récent", "Recent log rows", 500, ""),
        ("sauvegardes_journalieres_jours", "Sauvegardes quotidiennes conservées (jours)",
         "Daily backups kept (days)", 30, ""),
        ("sauvegardes_hebdomadaires_semaines", "Sauvegardes hebdomadaires conservées (semaines)",
         "Weekly backups kept (weeks)", 52, ""),
        ("vues_colonnes_boites", "Vues de colonnes des boîtes", "Box table column views",
         json.dumps(inv.vues_colonnes_boites, ensure_ascii=False, sort_keys=True), "JSON"),
        ("bibliotheque_variables", "Bibliothèque de variables", "Variable library",
         json.dumps(inv.bibliotheque_variables, ensure_ascii=False, sort_keys=True), "JSON"),
        ("variables_fusionnees", "Variables fusionnées", "Merged variables",
         json.dumps(inv.variables_fusionnees, ensure_ascii=False), "JSON"),
        ("modeles_tubes", "Modèles de tubes", "Tube templates",
         json.dumps(inv.modeles_tubes, ensure_ascii=False), "JSON"),
        ("catalogue_objets", "Catalogue des objets", "Object catalogue",
         json.dumps(inv.catalogue_objets, ensure_ascii=False, sort_keys=True), "JSON"),
        ("liens_fournisseurs", "Liens des fournisseurs", "Supplier links",
         json.dumps(inv.liens_fournisseurs, ensure_ascii=False, sort_keys=True), "JSON"),
        ("convention_niveaux", "Convention de numérotation des niveaux",
         "Level numbering convention", "bas_haut_v1", "bas_haut_v1"),
    ]
    return [dict(cle=k, parametre=pf if fr else pe, valeur=v, choix=c or None) for k, pf, pe, v, c in P]
