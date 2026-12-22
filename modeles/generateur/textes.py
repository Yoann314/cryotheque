"""Textes affichés dans les classeurs (français / anglais)."""

import json

from .schema import valeur

TEXTES = {
    "titre_plans": ("Cryothèque — Plans des appareils", "Cryothèque — Device maps"),
    "titre_details": ("Cryothèque — Détails (tubes et suivi)", "Cryothèque — Details (tubes and tracking)"),
    "titre_config": ("Cryothèque — Configuration", "Cryothèque — Configuration"),
    "maj": ("Mis à jour le {date} par {auteur}", "Updated on {date} by {auteur}"),
    "regle_plan": (
        "Niveau 1 en bas ; les numéros augmentent vers le haut. En azote, ce sens s'applique aux niveaux de chaque canne. "
        "Une case = une boîte. Écrivez, modifiez ou effacez le nom de la boîte dans la grande case ; "
        "le titre d'un étage ou l'en-tête d'un rack se réécrivent aussi pour les renommer ; le reste est protégé. La petite ligne dessous (tags, ⚠ risque, remplissage) vient du logiciel "
        "Cryothèque. Fermez le classeur quand vous avez fini : le logiciel ne peut pas enregistrer tant qu'il est ouvert.",
        "Level 1 is at the bottom; numbers increase upwards. In nitrogen storage, this applies to levels inside each cane. "
        "One cell = one box. Type, change or clear the box name in the large cell; "
        "a shelf title or rack header can be retyped to rename it; everything else is protected. The small line below (tags, ⚠ hazard, fill level) comes from the "
        "Cryothèque software. Close the workbook when done: the software cannot save while it is open."),
    "regle_sommaire": (
        "Chaque dessin est un appareil vu de face : niveau 1 en bas, rack 1 à gauche. Boîtes rangées / places. "
        "Plus c'est bleu, plus c'est rempli ; orange = plein. Cliquez une case pour aller à cet endroit du plan.",
        "Each drawing is a device seen from the front: level 1 at the bottom, rack 1 on the left. Boxes / slots. "
        "The bluer, the fuller; orange = full. Click a cell to go to that place on the map."),
    "lien_trouver": ("🔍 Trouver une boîte", "🔍 Find a box"),
    "lien_sommaire": ("⌂ Sommaire", "⌂ Overview"),
    "lien_plan": ("← Plan {nom}", "← Map {nom}"),
    "compte_boites": ("{n} boîte(s) / {total} places", "{n} box(es) / {total} slots"),
    "compte_objets": ("{n} objet(s) posé(s)", "{n} placed object(s)"),
    "sommaire_vide": ("Aucun appareil pour l'instant.", "No device yet."),
    "titre_trouver": ("Trouver une boîte", "Find a box"),
    "regle_trouver": (
        "Ctrl+F (⌘F sur Mac) ou les flèches ▾ pour filtrer. Cliquez un nom pour voir la boîte sur le plan, un nombre de tubes "
        "pour ouvrir sa grille. Cette page se remplit seule : pour corriger une boîte, écrivez sur le plan.",
        "Ctrl+F (⌘F on Mac) or the ▾ arrows to filter. Click a name to see the box on the map, a tube count to open "
        "its grid. This page fills itself in: to correct a box, type on the map."),
    "col_quoi": ("Boîte", "Box"),
    "col_adresse": ("Adresse", "Address"),
    "col_appareil": ("Appareil", "Device"),
    "col_etage": ("Niveau", "Level"),
    "col_rack": ("Rack", "Rack"),
    "col_tiroir": ("Tiroir", "Drawer"),
    "col_place": ("Place", "Slot"),
    "col_tubes": ("Tubes", "Tubes"),
    "col_tags": ("Tags", "Tags"),
    "col_alerte": ("Attention", "Warning"),
    "col_date": ("Entrée le", "Stored on"),
    "col_notes": ("Notes", "Notes"),
    "objet_pose": ("Objet posé, rangée {rang}, colonne {col}", "Placed object, row {rang}, column {col}"),
    "rack_falcon": ("niveaux hauts (Falcon)", "tall levels (Falcon)"),
    "rack_etagere": ("étagère, sortie à gauche", "shelf, opens on the left"),
    "pas_de_rack": ("(pas de rack)", "(no rack)"),
    "sens_avant_fond": ("Avant -> fond", "Front -> back"),
    "regle_tubes": (
        "Une case = un tube. Écrivez le nom d'un nouveau tube dans une case vide, ou corrigez la première ligne "
        "(le nom) d'un tube : le logiciel les reprend. La ligne de détails (passage, date, cellules, initiales) "
        "vient du logiciel. Pour sortir ou déplacer un tube, utilisez le logiciel. Rouge = contaminé.",
        "One cell = one tube. Type a new tube name in an empty cell, or correct the first line (the name) of a "
        "tube: the software picks it up. The details line comes from the software. To take out or move a tube, "
        "use the software. Red = contaminated."),
    "legende_titre": ("Légende", "Legend"),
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


LISEZ_MOI = {
    "plans": (
        [
            "■ À quoi sert ce classeur",
            "Il montre où se trouve chaque boîte, appareil par appareil. Il suffit pour retrouver et noter une boîte sans le logiciel.",
            "■ Par où commencer",
            "Sommaire montre la façade de chaque appareil et son remplissage. Trouver liste toutes les boîtes, avec des filtres. Tout y est cliquable ; on écrit toujours sur le plan.",
            "■ Lire un plan (onglets « Plan … »)",
            "Étage 1 et tiroir 1 en bas ; rack 1 à gauche ; place P1 à l'avant, puis vers le fond (repère sur chaque tiroir). Dans une cuve d'azote, le niveau 1 est en bas de chaque canne. Adresse d'une boîte : FIFI-2-3-1-4 = FIFI, étage 2, rack 3, tiroir 1, place 4.",
            "Case blanche : place libre. Case hachurée grise : l'emplacement n'existe pas. Couleur : tag Personne de la boîte (voir Légende). Bordure rouge : boîte précieuse.",
            "■ Noter une boîte",
            "Écrivez son contenu dans la case du plan, ou dans l'onglet Boîtes. Le logiciel relit les deux à l'ouverture et vous montre ce qui a changé ; il ne choisit jamais seul en cas de désaccord.",
            "Une case = une boîte. N'écrivez pas plusieurs boîtes dans une même case (« RB1 / RB2 ») : ce sera signalé à vérifier.",
            "Les tags (personne, projet, équipe…) s'écrivent dans la colonne Tags de l'onglet Boîtes, séparés par des virgules : Mathilde, LEC2.",
            "■ Règle du verrou",
            "Si le fichier Cryotheque.verrou existe dans ce dossier, quelqu'un modifie l'inventaire avec le logiciel : ouvrez ce classeur en lecture seule.",
            "■ Ce que le logiciel réécrit",
            "Les plans, les colonnes grises (calculées) et les mises en forme sont recalculés à chaque enregistrement. Les colonnes que vous ajoutez à droite d'un tableau sont conservées.",
            "Ne supprimez pas la colonne ID : elle permet de suivre une boîte quand elle change de place.",
        ],
        [
            "■ What this workbook is for",
            "It shows where every box is, device by device. It is enough to find and record a box without the software.",
            "■ Where to start",
            "Overview shows the front of each device and how full it is. Find lists every box, with filters. Everything there is clickable; always type on the map.",
            "■ Reading a map (« Map … » sheets)",
            "Shelf 1 and drawer 1 are at the bottom; rack 1 is on the left; slot P1 is at the front, then positions go towards the back (marked on each drawer). In a nitrogen dewar, level 1 is at the bottom of each cane. Box address: FIFI-2-3-1-4 = FIFI, shelf 2, rack 3, drawer 1, slot 4.",
            "White cell: free slot. Hatched grey cell: the location does not exist. Colour: the box's Person tag (see Legend). Red border: precious box.",
            "■ Recording a box",
            "Type its contents in the map cell, or in the Boxes sheet. The software reads both when opened and shows you what changed; it never decides alone when they disagree.",
            "One cell = one box. Do not write several boxes in one cell (« RB1 / RB2 »): it will be flagged for checking.",
            "Tags (person, project, team…) go in the Tags column of the Boxes sheet, separated by commas: Mathilde, LEC2.",
            "■ Lock rule",
            "If the file Cryotheque.verrou exists in this folder, someone is editing the inventory with the software: open this workbook read-only.",
            "■ What the software rewrites",
            "Maps, grey (calculated) columns and formatting are recalculated at each save. Columns you add to the right of a table are kept.",
            "Do not delete the ID column: it keeps track of a box when it moves.",
        ],
    ),
    "details": (
        [
            "■ À quoi sert ce classeur",
            "Le détail des tubes rangés dans les boîtes « détaillées », et le suivi : mouvements demandés, points à vérifier, emprunts, corbeille, journal récent.",
            "■ Tubes",
            "Une ligne par tube. ID boîte relie le tube à sa boîte (onglet Boîtes de Cryothèque.xlsx). Ligne et Colonne donnent la position (A = 1) ; la colonne Position n'est qu'un affichage.",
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
            "One row per tube. Box ID links the tube to its box (Boxes sheet of Cryotheque.xlsx). Row and Column give the position (A = 1); the Position column is display only.",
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
        ("convention_niveaux", "Convention de numérotation des niveaux",
         "Level numbering convention", "bas_haut_v1", "bas_haut_v1"),
    ]
    return [dict(cle=k, parametre=pf if fr else pe, valeur=v, choix=c or None) for k, pf, pe, v, c in P]
