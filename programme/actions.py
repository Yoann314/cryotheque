"""Catalogue des actions et des calculs : ce qu'une IA ou un script peut demander, avec les paramètres.

Une ligne par action : (groupe, ce qu'elle fait, paramètres). Un paramètre suivi de « * » est obligatoire.
tests/test_actions_ia.py compare ce catalogue au code de programme/api.py : une action ajoutée sans être
décrite ici fait échouer les tests.
"""

_REGLAGES = "notation_positions, ordre_remplissage, sauter_i"

ACTIONS = {
    # Boîtes
    "ranger": ("boîtes", "Crée une boîte à une adresse, ou à « premiere-libre:APPAREIL » ; empiler=true la pose sur ce qui est déjà à cette place d'une étagère.",
               "contenu*, ou*, tags, risque, gabarit, lignes, colonnes, types, empiler"),
    "deplacer": ("boîtes", "Déplace une boîte ; echanger=true permute avec la boîte en place ; sur une étagère, empiler=true la pose au-dessus et avec_dessus=true emporte ce qu'elle porte (sinon, ce qui était dessus descend).",
                 "boite*, vers*, echanger, empiler, avec_dessus"),
    "modifier": ("boîtes", "Change le nom, la note (remarques), les tags, le risque ou la couleur d'une boîte.",
                 "boite*, contenu, remarques, tags, risque, couleur, heriter_tags, " + _REGLAGES),
    "parametrer_boite": ("boîtes", "Change ensemble le format et les réglages d'une boîte (empreinte : calcul apercu_parametrage_boite).",
                         "boite*, contenu*, empreinte, gabarit, lignes, colonnes, types, remarques, tags, risque, couleur, heriter_tags, " + _REGLAGES),
    "changer_format_boite": ("boîtes", "Change le format d'une boîte (empreinte : calcul apercu_format_boite).", "boite*, gabarit*, empreinte"),
    "dupliquer_boites": ("boîtes", "Crée des copies vides d'une boîte ; « noms » donne un nom par copie, sinon {n} dans « nom » numérote (empreinte : calcul apercu_duplication_boites).",
                         "boite*, nombre, nom, noms, destinations, empreinte"),
    "trier_boite": ("boîtes", "Range les tubes d'une boîte dans l'ordre (empreinte : calcul plan_tri).",
                    "boite, critere, compacter, garder_groupes, empreinte"),
    "retirer": ("boîtes", "Met une boîte à la corbeille.", "boite*"),
    "modifier_photo_boite": ("boîtes", "Enregistre la photo d'une boîte (data:image/…;base64) ; vide : la retire.", "boite*, photo"),
    "creer_groupe_positions": ("boîtes", "Délimite un groupe de positions dans une boîte.", "boite*, titre*, positions, couleur"),
    "ajouter_positions_groupe": ("boîtes", "Ajoute des positions à un groupe.", "boite*, groupe*, positions"),
    "modifier_groupe_positions": ("boîtes", "Renomme ou recolore un groupe de positions.", "boite*, groupe*, titre, couleur"),
    "supprimer_groupe_positions": ("boîtes", "Supprime un groupe de positions (les tubes restent).", "boite*, groupe*"),
    "retirer_position_groupe": ("boîtes", "Retire une position d'un groupe.", "boite*, groupe*, position*"),
    # Tubes
    "ajouter_tubes": ("tubes", "Ajoute des tubes : un nom par ligne ; variables = {clé: valeur}.",
                      "boite*, noms, position, type, type_tube, bouchon, tags, notes, modele, variables, exiger_tag"),
    "placer_tubes": ("tubes", "Range une liste de tubes, dans une ou plusieurs boîtes (à prévoir avec le calcul plan_placement).",
                     "lignes, texte, boite, position, nouvelle_ligne, communs"),
    "modifier_tube": ("tubes", "Change un tube : note (notes), statut, quantité, variables (champs = {clé: valeur})…",
                      "tube*, nom, notes, statut, type, type_tube, bouchon, congele, quantite, precieux, risque, cycles, issu_de, tags, champs, lien_b414, lien_cle, heriter_tags"),
    "modifier_tubes": ("tubes", "Change plusieurs tubes d'un coup : modifications = [{tube, champ: valeur, position}].", "modifications"),
    "modifier_microtubes": ("tubes", "Petits tubes rangés dans un Falcon : modifications = [{microtube (nom ou ID), statut (sorti = pris, present = remis), nom, bouchon, tags, champs, retirer: true}] ; ajouts = [{nom, bouchon}] ou noms (un par ligne).",
                            "tube*, modifications, ajouts, noms, bouchon"),
    "deplacer_tube": ("tubes", "Déplace un tube, dans sa boîte ou vers une autre.", "tube*, boite*, position"),
    "deplacer_tubes": ("tubes", "Déplace plusieurs tubes (liste d'ID) vers une boîte, aux premières places libres.", "tubes*, boite*"),
    "coller_tubes": ("tubes", "Copie des tubes (liste d'ID) dans une boîte.", "boite*, tubes, position"),
    "consommer": ("tubes", "Retire une quantité utilisée, par exemple « 0,5 mL » ; epuiser=true si le tube est fini.", "tube*, quantite*, epuiser"),
    "creer_aliquots": ("tubes", "Crée des aliquots d'un tube ; {n} dans le nom numérote, vers = autre boîte.",
                       "tube*, nombre*, quantite, nom, vers, type_tube, epuiser"),
    "ajouter_variables_tube": ("tubes", "Ajoute des variables à la fiche d'un tube.", "tube*, variables"),
    "affecter_tube_groupe": ("tubes", "Place un tube dans un groupe de positions.", "tube*, groupe"),
    # Prêts, corbeille, historique
    "emprunter": ("prêts", "Note qu'une personne emprunte une boîte ou un tube.", "objet*, emprunteur*, retour_prevu, remarques"),
    "rendre_emprunt": ("prêts", "Enregistre le retour d'un emprunt.", "emprunt*"),
    "restaurer": ("corbeille", "Sort un objet de la corbeille, à sa place ou ailleurs.", "id*, vers, type_objet"),
    "supprimer_definitivement": ("corbeille", "Efface pour de bon un objet de la corbeille. Irréversible.", "type_objet*, objet*"),
    "vider_corbeille": ("corbeille", "Efface pour de bon toute la corbeille. Irréversible.", ""),
    "restaurer_historique": ("historique", "Reprend un objet (ou tout) dans une sauvegarde ; type_objet : tout, boite ou tube.",
                             "sauvegarde*, type_objet, objet, tout, empreinte"),
    "annuler": ("historique", "Annule la dernière action faite dans cette session.", ""),
    "retablir": ("historique", "Rétablit la dernière action annulée dans cette session.", ""),
    # Salle d'attente, Excel, imports
    "ajouter_attente": ("salle d'attente", "Ajoute des boîtes à ranger plus tard : elements = [{contenu, tags, origine}].", "elements, contenu, tags, origine"),
    "placer_attente": ("salle d'attente", "Donne une place à une boîte en attente.", "id, ligne, vers"),
    "ajouter_boite_attente": ("salle d'attente", "Donne une place à une boîte en attente, en précisant son format.",
                              "id, ligne, vers, contenu, tags, risque, gabarit, lignes, colonnes, types"),
    "retirer_attente": ("salle d'attente", "Retire une demande de la salle d'attente.", "id, ligne"),
    "synchroniser": ("Excel", "Intègre les saisies faites directement dans Excel.", ""),
    "traiter_mouvements": ("Excel", "Applique ou refuse les demandes de l'onglet Mouvements (numéros de lignes ; refuser = {ligne: motif}).", "appliquer, refuser"),
    "importer_donnees": ("imports", "Importe un tableau, ou remplace l'inventaire par une archive (contenu en base64 ; à lire d'abord avec le calcul lire_import).",
                         "nom, contenu, fichiers, lignes, correspondance, mode, boite, appareil, creer_boites"),
    "recevoir_tournee": ("imports", "Refait les mouvements rapportés par un téléphone parti sans réseau. Aperçu : l'état de chaque mouvement ; garder = [uid…] retient ceux-là.",
                         "retour*, garder"),
    "recevoir_labguru": ("imports", "Écrit dans une boîte ce que Labguru a de différent, en une fois (préparé par cryo_labguru_synchroniser, à préférer).",
                         "boite*, nom, modifications, deplaces, ajouts"),
    "importer_gabarits": ("imports", "Importe des modèles d'appareils, de racks ou de boîtes (JSON en base64).", "contenu"),
    "traiter_revue_annuelle": ("imports", "Applique les décisions d'une revue annuelle remplie (xlsx en base64).", "contenu, proprietaire"),
    # Appareils
    "creer_appareil": ("appareils", "Crée un appareil : description = {nom, type, temperature, piece, etages: [{disposition, racks, gabarit}]…}. Pour partir d'un exemple : cryo_configuration, partie « appareils » ; valeurs permises : partie « choix_appareils ».", "description"),
    "redefinir_appareil": ("appareils", "Refait la structure d'un appareil sans perdre ses boîtes ; ranger=true replace celles qui n'ont plus de place.", "appareil*, description, ranger"),
    "modifier_appareil": ("appareils", "Change le nom, la salle (piece), la température, les dimensions, la maintenance, la consigne de panne…",
                          "appareil*, nom, temperature, piece, dimensions, marque, modele, numero_serie, numero_inventaire, date_achat, contrat_maintenance, dernier_degivrage, prochaine_maintenance, contact_alarme, emplacement_cle, consigne_panne, libelles_niveaux, tags, heriter_tags, colonnes_tiroirs, allure, " + _REGLAGES),
    "modifier_hierarchie_appareil": ("appareils", "Change les niveaux d'un appareil à structure libre.", "appareil*, description"),
    "dupliquer_appareil": ("appareils", "Crée un appareil vide sur le même modèle.", "appareil*, nom*"),
    "archiver_appareil": ("appareils", "Retire un appareil ; avec_contenu=true met ses boîtes à la corbeille.", "appareil*, avec_contenu"),
    "modifier_photo_appareil": ("appareils", "Enregistre la photo d'un appareil (data:image/…;base64) ; vide : la retire.", "appareil*, photo"),
    "transfert_urgence": ("appareils", "Applique un plan de transfert en cas de panne (empreinte et transferts : calcul plan_urgence).", "empreinte*, deplacements"),
    "modifier_etage": ("appareils", "Nomme ou annote un étage.", "appareil*, etage*, nom, tags, remarques"),
    "ajouter_etage": ("appareils", "Ajoute un étage.", "appareil*, disposition, racks, gabarit, places"),
    "retirer_etage": ("appareils", "Retire un étage vide.", "appareil*, etage"),
    "ajouter_rack": ("appareils", "Ajoute un rack ; portee : etage ou appareil ; gabarit : tiroirs, étagère, Falcon… (cryo_configuration).", "appareil*, etage*, portee, gabarit, position"),
    "modifier_rack": ("appareils", "Nomme, recolore ou étiquette un rack.", "rack*, nom, couleur, tags, heriter_tags"),
    "retirer_rack": ("appareils", "Retire un rack ; avec_contenu=true met ses boîtes à la corbeille.", "rack*, avec_contenu"),
    "deplacer_rack": ("appareils", "Déplace un rack, une canne ou une pile avec ses boîtes, même vers un autre appareil ; place déjà prise : les deux sont échangés. vers = APPAREIL-étage-position ou l'ID d'un rack.", "rack*, vers*"),
    "echanger_etages": ("appareils", "Échange deux étages d'un appareil, ou deux canisters, avec tout leur contenu ; etage et avec = APPAREIL-étage.", "etage*, avec*"),
    "echanger_tiroirs": ("appareils", "Échange deux tiroirs avec leur contenu ; APPAREIL-tiroir (congélateur à tiroirs) ou APPAREIL-étage-rack-tiroir.", "tiroir*, avec*"),
    "ordonner_appareils": ("appareils", "Range des appareils dans cet ordre (ceux d'une salle, par exemple) ; les autres ne bougent pas.", "ordre*"),
    "ajouter_tiroir": ("appareils", "Ajoute un tiroir à un rack ou à un étage.", "parent*, places"),
    "retirer_tiroir": ("appareils", "Retire un tiroir vide.", "parent*, tiroir"),
    "changer_places": ("appareils", "Change le nombre de places d'un tiroir.", "parent*, tiroir*, places*"),
    "remodeler_tiroirs": ("appareils", "Change la façade d'un congélateur à tiroirs, de haut en bas : rangees = [[{numero, places, largeur (boîtes de front), couches (boîtes rangées l'une sur l'autre), hauteur (en boîtes : plus que couches pour des boîtes à Falcon), etagere: true (étagère où l'on empile), nom}]].", "appareil*, rangees"),
    "modifier_tiroir": ("appareils", "Nomme, étiquette ou annote un tiroir ou une étagère de congélateur à tiroirs.", "parent*, tiroir*, nom, tags, remarques, heriter_tags"),
    "renommer_salle": ("appareils", "Renomme une salle.", "ancien, nom*"),
    "supprimer_salle": ("appareils", "Supprime une salle ; ses appareils restent, sans salle.", "ancien*"),
    # Objets posés
    "ajouter_objet_pose": ("objets posés", "Pose un objet (portoir, plaque, flacon…) sur une étagère ou une paillasse.",
                           "appareil, plateau, colonne, rangee, niveau, empiler, type, nom, quantite, tags, champs"),
    "deplacer_objet_pose": ("objets posés", "Déplace un objet posé et ce qu'il porte ; avec_dessus=false : seul, ce qui était dessus descend ; empiler=true : au-dessus de ce qui est là.",
                            "id, appareil, plateau, colonne, rangee, niveau, empiler, avec_dessus"),
    "modifier_objet_pose": ("objets posés", "Change un objet posé ; champs contient aussi puits et puits_details.", "id, nom, quantite, tags, champs"),
    "retirer_objet_pose": ("objets posés", "Met un objet posé à la corbeille, avec les objets qu'il porte ; avec_dessus=false : seul.", "id, avec_dessus"),
    "enregistrer_type_objet": ("objets posés", "Crée un type d'objet pour l'équipe.", "nom, famille, modele, forme, couleur, largeur, profondeur, hauteur, lien"),
    "supprimer_type_objet": ("objets posés", "Supprime un type d'objet créé par l'équipe.", "id, avec_objets"),
    # Configuration
    "renommer_inventaire": ("configuration", "Renomme l'inventaire.", "nom*"),
    "modifier_regles_positions": ("configuration", "Règle la notation et l'ordre des positions ; portee : inventaire, appareil ou boite.", "portee, cible, notation, ordre, sauter_i"),
    "ajouter_gabarit_rack": ("configuration", "Crée un modèle de rack ; genre : tiroirs, etagere, falcon, etagere_falcon ou pile (boîtes empilées sans rack).", "tiroirs*, places*, nom, genre, largeur, hauteur, profondeur, lien"),
    "ajouter_gabarit_boite": ("configuration", "Crée un format de boîte ; genre : grille.", "nom_fr*, nom_en, genre, lignes, colonnes, hauteur, types, lien"),
    "modifier_gabarit_boite": ("configuration", "Change un format de boîte de l'équipe, tant qu'aucune boîte ne l'utilise.", "id, nom_fr, nom_en, genre, lignes, colonnes, hauteur, types, lien"),
    "modifier_lien_fournisseur": ("configuration", "Enregistre l'adresse web du fournisseur d'un modèle (vide : la retire) ; quoi = boite:GB01, rack:GR01, "
                                  "tube:TT01, objet:<type>, modele:MT01 ou appareil:<ID>. Liens actuels : cryo_configuration, partie « liens_fournisseurs ».",
                                  "quoi*, lien"),
    "supprimer_gabarit_boite": ("configuration", "Supprime un format de boîte inutilisé.", "gabarit*"),
    "ajouter_tag": ("configuration", "Crée un tag avant de le poser ; un tag nouveau se crée aussi en le posant sur un objet.", "nom*, categorie, couleur, synonymes, description"),
    "modifier_tag": ("configuration", "Renomme, recolore, classe ou archive un tag.", "tag*, nom, categorie, couleur, synonymes, description, etat"),
    "fusionner_tags": ("configuration", "Fusionne deux tags.", "garder*, absorber*"),
    "appliquer_palette": ("configuration", "Applique une palette de couleurs aux tags.", "palette*"),
    "reattribuer_proprietaire": ("configuration", "Donne à une personne tout ce qui porte le tag d'une autre.", "ancien*, nouveau*"),
    "ajouter_categorie": ("configuration", "Crée une catégorie de tags.", "nom*, icone, un_seul, obligatoire, description"),
    "ajouter_type": ("configuration", "Crée un type d'échantillon.", "nom*"),
    "ajouter_champ": ("configuration", "Ajoute une variable à un type d'échantillon.", "type*, libelle*, genre, unite, choix, obligatoire, aide"),
    "modifier_champ": ("configuration", "Change une variable d'un type d'échantillon.", "type*, cle*, libelle, visible, choix, aide, unite"),
    "modifier_seuil_cycles": ("configuration", "Fixe le nombre de décongélations qui déclenche une alerte.", "type*, seuil_cycles"),
    "enregistrer_variable": ("configuration", "Crée ou change une variable commune.", "cle, libelle, genre, unite, choix, aide"),
    "fusionner_variables": ("configuration", "Fusionne deux variables.", "garder, absorber"),
    "enregistrer_modele_tubes": ("configuration", "Crée ou change un modèle de tubes ; colonnes commence par « nom ».", "id, nom, colonnes"),
    "supprimer_modele_tubes": ("configuration", "Supprime un modèle de tubes.", "id"),
    "enregistrer_vue_colonnes_boite": ("configuration", "Enregistre une vue de colonnes du tableau des tubes.", "id, nom, colonnes, ordre, definitions"),
    "supprimer_vue_colonnes_boite": ("configuration", "Supprime une vue de colonnes.", "id*"),
    "ajouter_glossaire": ("configuration", "Ajoute des synonymes pour la recherche.", "termes*, groupe"),
    "modifier_glossaire": ("configuration", "Change ou désactive des synonymes.", "id*, groupe, termes, actif"),
    "retirer_glossaire": ("configuration", "Retire des synonymes.", "id*"),
}

CALCULS = {
    "plan_placement": ("Prévoit où iraient les tubes d'une liste, sans rien écrire.", "lignes, texte, boite, position, nouvelle_ligne, communs"),
    "suggestions": ("Propose des boîtes pour ranger des tubes, avec les raisons.", "nombre, tags, type, noms, appareil, temperature"),
    "plan_tri": ("Prévoit le tri d'une boîte et donne l'empreinte à fournir à trier_boite.", "boite, critere, compacter, garder_groupes"),
    "apercu_format_boite": ("Prévoit un changement de format.", "boite, gabarit"),
    "apercu_parametrage_boite": ("Prévoit un changement de réglages.", "boite, gabarit, lignes, colonnes, types"),
    "apercu_duplication_boites": ("Prévoit la copie d'une boîte.", "boite, nombre, nom, noms, destinations"),
    "plan_urgence": ("Prépare le transfert des boîtes d'un appareil en panne.", "appareil"),
    "previsualiser_revue": ("Lit une revue annuelle remplie (xlsx en base64).", "contenu, proprietaire"),
    "lire_fichier": ("Lit un tableau (csv ou xlsx en base64).", "nom, contenu"),
    "lire_import": ("Analyse un fichier à importer (base64).", "nom, contenu, feuille, fichiers"),
    "lire_import_attente": ("Lit une liste de boîtes à mettre en attente (base64).", "nom, contenu"),
    "exporter_gabarit": ("Exporte un modèle ; type : appareil, rack ou boite.", "type, id"),
    "etiquettes": ("Tableau d'étiquettes pour une imprimante de laboratoire (Brady, Zebra, Dymo…), une ligne par étiquette. quoi : tubes, petits ou "
                   "boites ; colonnes : nom, adresse, appareil, boite, position, date, type, quantite, bouchon, tags, notes, id, qr, champ:<variable> ; "
                   "excel : ajoute le classeur (base64).", "quoi, boite, appareil, ids, colonnes, exemplaires, excel"),
    "statistiques": ("Remplissage, tags et évolution.", ""),
    "historique_liste": ("Liste les sauvegardes.", ""),
    "historique_apercu": ("Consulte une sauvegarde.", "sauvegarde, empreinte, debut, limite, q"),
}


def parametres(texte):
    """« boite*, vers » → (["boite"], ["vers"])."""
    noms = [x.strip() for x in texte.split(",") if x.strip()]
    return [x[:-1] for x in noms if x.endswith("*")], [x for x in noms if not x.endswith("*")]


def decrire(groupe=None):
    """Le catalogue, en clair, éventuellement pour un seul groupe."""
    def fiche(nom, texte, params):
        obligatoires, facultatifs = parametres(params)
        return dict(nom=nom, description=texte, obligatoires=obligatoires, facultatifs=facultatifs)
    return dict(
        actions=[dict(groupe=g, **fiche(nom, texte, params)) for nom, (g, texte, params) in ACTIONS.items()
                 if not groupe or groupe.casefold() == g.casefold()],
        groupes=list(dict.fromkeys(g for g, _t, _p in ACTIONS.values())),
        calculs=[] if groupe else [fiche(nom, texte, params) for nom, (texte, params) in CALCULS.items()])
