# Cryothèque — mode d'emploi pour les IA

Dans l'interface, les boutons Annuler / Rétablir et les raccourcis `Ctrl/Cmd+Z`, `Ctrl/Cmd+Y` ou `Ctrl/Cmd+Maj+Z` gèrent la pile de la session locale. Une annulation est une nouvelle écriture journalisée ; la fermeture du logiciel termine la session.

Pour **lire**, tu peux ouvrir les classeurs (format : `format-fichiers.md`). Pour **écrire**, passe obligatoirement par la commande `cryotheque`, jamais en modifiant les fichiers toi-même.

## Règles

1. N'écris que sur demande de la personne responsable de l'inventaire.
2. Fais toujours l'essai à blanc d'abord, montre-le, puis applique avec l'empreinte `--apercu`.
3. Signe : `--auteur claude` (ou `codex`, `hermes`).
4. Un conflit Excel se tranche avec la personne : ne choisis pas `--garder` à sa place.

## Commandes

```bash
export CRYOTHEQUE_DOSSIER="/chemin/vers/inventaire"     # ou -d /chemin à chaque commande
./cryotheque verifier                                   # conflits, saisies Excel en attente, verrou
./cryotheque chercher "ELS468"                          # texte, @tag, #tag, -@tag exclu, motif FIFI-2-*
./cryotheque chercher --tag Alice --tag LEC2            # tous les tags (--ou : au moins un)
./cryotheque chercher --tag Neuro --sauf-tag archive    # Neuro, sauf les objets archivés
./cryotheque chercher "type:ARN date:<2024"             # filtres rapides par type et date
./cryotheque chercher --inclure-anciens "pET28"         # inclut aussi épuisés, jetés, perdus et corbeille
./cryotheque ou FIFI-2-3-1-4
./cryotheque plan FIFI
./cryotheque libres --appareil FIFI
./cryotheque stats
./cryotheque journal --depuis 2026-12-01 --objet BX17
./cryotheque historique                                    # sauvegardes avant les écritures
./cryotheque historique-voir ID_SAUVEGARDE --q ELS468      # consulte un état passé
```

Écritures (essai à blanc par défaut) :

```bash
./cryotheque ranger --contenu "Cerveaux PFA" --ou premiere-libre:FIFI --tags "Alice,LEC2"
./cryotheque deplacer BX17 --vers FIFI-2-4-1-2          # --echanger si la place est occupée
./cryotheque taguer "FIFI-2-3-*" --tag Neuro            # et detaguer
./cryotheque modifier BX17 --contenu "RB1 + RB2"
./cryotheque retirer BX17                               # corbeille ; restaurer BX17 [--vers …]
./cryotheque restaurer-historique ID_SAUVEGARDE --objet BX17 --type boite
./cryotheque restaurer-historique ID_SAUVEGARDE --objet TU42 --type tube
./cryotheque restaurer-historique ID_SAUVEGARDE --tout  # inventaire entier
./cryotheque synchroniser                               # intègre les saisies faites dans Excel
./cryotheque reparer                                    # après un enregistrement interrompu
```

Reprendre un ancien classeur de plans (jamais modifié ; écrit un inventaire neuf dans un dossier vide) :

```bash
./cryotheque importer-ancien "-80°C PLANS.xlsx" --vers "../Nouvel inventaire" --nom "Congélateurs -80 °C"
```

Le rapport est aussi écrit dans `historique/rapport-import.txt` ; le détail est dans `Détails.xlsx › À vérifier`.

Importer un tableau ou remplacer l'inventaire par un dossier/une archive Cryothèque :

```bash
./cryotheque importer --fichier tubes.xlsx --boite BX17                 # ajout, simulation
./cryotheque importer --fichier tubes.csv --appareil FIFI                # nouvelles boîtes à la première place libre de FIFI
./cryotheque importer --fichier cryotheque.zip --mode remplacer          # archive complète, simulation
./cryotheque importer --fichier ../Inventaire --mode remplacer           # dossier avec les 3 classeurs
./cryotheque reprendre-copie --fichier copie.zip                         # sauvegarde complète et son historique, simulation (action reprendre_sauvegarde)
./cryotheque exporter --format archive --sortie cryotheque.zip           # archive complète des classeurs courants
```

Partager des gabarits (modèles d'appareils vides, racks, boîtes) :

```bash
./cryotheque gabarits exporter --type appareil --id AP01 --sortie modele.json
./cryotheque gabarits exporter --type rack --id GR04 --sortie rack.json
./cryotheque gabarits importer --fichier modele.json                    # aperçu uniquement

Mode partagé V2 (serveur allumé par une personne, appareils du réseau privé) :

./cryotheque partager --port 8765
# La console affiche les adresses et un code d'accès temporaire ; Ctrl+C arrête le serveur.
# Pour utiliser la webcam d'un téléphone, fournir un certificat TLS de confiance :
./cryotheque partager --port 8765 --certificat serveur.pem --cle-privee serveur-cle.pem
```

L'import suit le même circuit que les autres écritures : refaire la commande avec `--appliquer --apercu <empreinte>`. Les IDs du fichier sont locaux et remappés ; aucune boîte ni aucun tube n'est transporté.

Comme les autres écritures, l'import n'est enregistré qu'avec `--appliquer --apercu <empreinte>`. La grille de l'interface accepte le collage Excel, permet de corriger les colonnes et les lignes, puis affiche les créations, les éléments ignorés et les erreurs. Une boîte peut être identifiée par son nom/ID ou son adresse ; les nouvelles boîtes utilisent l'adresse indiquée, le rack choisi, ou la première place libre de l'appareil sélectionné. Les placements automatiques, erreurs et boîtes créées sont ajoutés à `Détails.xlsx › À vérifier`. Le format de Cryobox Labeler est lu comme un tableur ordinaire, avec correspondance automatique ou manuelle des colonnes ; aucun code de cet outil n'est intégré.

Le mode `remplacer` exige une archive ou un dossier complet : les dossiers des pièces (un Excel par appareil), `Détails.xlsx` et `Configuration.xlsx`. Un ancien inventaire (`Cryothèque.xlsx` ou `Plans.xlsx` avec tous les plans) est aussi accepté. Les classeurs en place sont sauvegardés avant publication ; l'interface peut annuler le remplacement pendant la session. L'export `archive` contient seulement ces classeurs et la page d'entrée, sans jeton, session ni historique externe.

Demandes écrites dans `Détails.xlsx › Mouvements` (téléphone, ordinateur sans le logiciel) et PDF :

```bash
./cryotheque mouvements                                  # demandes en attente (n° de ligne Excel)
./cryotheque traiter-mouvements                          # toutes ; ou --ligne 3 --ligne 5 --refuser "4=tube introuvable"
./cryotheque salle-attente                               # demandes de rangement de boîtes
./cryotheque --dossier /chemin/vers/inventaire mcp       # serveur MCP local sur stdio
./cryotheque attendre --contenu "FIFI boîte ARN" --tags "LEC2,Alice" # simulation, puis --appliquer --apercu <empreinte>
./cryotheque attendre --fichier boites-a-ranger.xlsx --origine import # CSV ou Excel, mêmes options d'écriture
./cryotheque pdf                                         # recrée « Plans (consultation).pdf » (fait aussi à chaque écriture)
```

Ranger plusieurs tubes, suggestions, exports :

```bash
./cryotheque suggerer --nombre 12 --tags Alice --type Sérum     # boîtes proposées et pourquoi
./cryotheque placer --fichier liste.xlsx --tags Alice           # 1re ligne = en-têtes (Nom, Type, Boîte, Position…)
./cryotheque placer --liste 'LEC2-S1 ×3\nLEC2-S2' --boite BX17 --position A1 --nouvelle-ligne
./cryotheque exporter --format xlsx --sortie export.xlsx --tag Alice    # ou --appareil, --boite, --q
./cryotheque exporter --format revue --sortie revue-Alice.xlsx --tag Alice
./cryotheque traiter-revue-annuelle --fichier revue-Alice-remplie.xlsx # essai à blanc, puis --appliquer --apercu <empreinte>
./cryotheque stats --sortie statistiques.xlsx
./cryotheque plan-tri --boite BX17 --critere souche --resserrer
./cryotheque trier-boite --boite BX17 --critere souche --resserrer   # essai à blanc, puis après les mouvements physiques : --appliquer --apercu <empreinte>
./cryotheque action modifier_tubes --parametres '{"modifications": [{"tube": "TU4", "notes": "ok", "position": "B2"}]}'
./cryotheque action deplacer_tubes --parametres '{"tubes": ["TU4", "TU5"], "boite": "BX17"}'   # aux premières places libres
# Petits tubes rangés dans un Falcon : par nom ou ID ; « sorti » = pris, « present » = remis
./cryotheque action modifier_microtubes --parametres '{"tube": "TU9", "modifications": [{"microtube": "ALQ-01.02", "statut": "sorti"}], "noms": "ALQ-01.15\nALQ-01.16", "bouchon": "bleu"}'
```

Configuration (appareils, racks, tiroirs, gabarits, tags, types d'échantillons) : `configuration --json` décrit tout, et `action NOM --parametres '{…}'` exécute n'importe quelle action de l'interface, avec le même essai à blanc :

```bash
./cryotheque actions                                    # toutes les actions et leurs paramètres (* = obligatoire)
./cryotheque configuration --json                       # descriptions d'appareils, modèles prêts, tags, types…
./cryotheque action creer_appareil --parametres '{"description": {"nom": "ALASKA", "type": "vertical",
    "temperature": "-80 °C", "etages": [{"disposition": "racks", "racks": 4, "gabarit": "GR04"}]}}'
./cryotheque action creer_appareil --parametres '{"description": {"nom": "ARMOIRE", "type": "personnalise",
    "temperature": "-20 °C", "hierarchie_libre": true, "libelles_niveaux": ["Zone", "Module"],
    "contenants": [{"chemin": [1], "capacite": 0}, {"chemin": [1, 1], "capacite": 4}],
    "etages": []}}' # adresse d'une boîte : ARMOIRE-1-1-1
./cryotheque action dupliquer_appareil --parametres '{"appareil": "FIFI", "nom": "FIFI 2"}'
./cryotheque action ajouter_rack --parametres '{"appareil": "FIFI", "etage": 2}'
./cryotheque action retirer_rack --parametres '{"rack": "FIFI-2-5"}'   # refusé s'il contient des boîtes
./cryotheque action ajouter_tag --parametres '{"nom": "Alice Martin", "categorie": "Personne", "synonymes": "AM"}'
./cryotheque action modifier_tag --parametres '{"tag": "Alice M", "nom": "Alice Martin"}'
./cryotheque action fusionner_tags --parametres '{"garder": "Alice Martin", "absorber": "AM"}'
./cryotheque action ajouter_champ --parametres '{"type": "Tissu animal", "libelle": "Poids", "genre": "nombre", "unite": "g"}'
./cryotheque action modifier_tube --parametres '{"tube": "TU42", "champs": {"lignee": "ELS 381"}}'
./cryotheque action changer_format_boite --parametres '{"boite": "BX17", "gabarit": "GB02"}'
./cryotheque action dupliquer_boites --parametres '{"boite": "BX17", "nombre": 3, "nom": "Cerveaux {n}"}'
./cryotheque action consommer --parametres '{"tube": "TU42", "quantite": "0,5 mL"}'
./cryotheque action creer_aliquots --parametres '{"tube": "TU42", "nombre": 3, "quantite": "0,2 mL", "nom": "ARN TU42 aliquot {n}"}'
./cryotheque action reattribuer_proprietaire --parametres '{"ancien": "Alice Martin", "nouveau": "Bob Petit"}'
```

Autres actions : `modifier_appareil`, `archiver_appareil`, `ajouter_etage`, `retirer_etage`, `modifier_rack`, `ajouter_tiroir`, `retirer_tiroir`, `changer_places`, `ajouter_gabarit_rack`, `ajouter_categorie`, `ajouter_type`, `modifier_champ` (voir `programme/api.py`, fonction `_operation`).

Pour appliquer : la même commande avec `--appliquer --apercu <empreinte> --auteur claude`. Toute écriture intègre aussi les saisies Excel en attente : elles figurent dans l'essai à blanc avec la mention `[Excel]`.

La sortie JSON de `historique-voir` contient une `empreinte` de sauvegarde. Pour lier l'écriture à ce fichier précis, passe-la avec `--empreinte-source`. La restauration demande ensuite son propre aperçu `--apercu`. Elle crée une nouvelle sauvegarde et journalise les différences ; elle ne réécrit jamais le journal. Restaurer une boîte rétablit sa fiche et son adresse, sans changer l'état courant de ses tubes.

## Serveur MCP

`cryotheque --dossier /chemin/vers/inventaire mcp` démarre un serveur MCP local sur les flux standard, sans ouvrir de port réseau. Il expose les outils de recherche, localisation, plan, places libres, vérification, statistiques, historique, salle d'attente, rangement, déplacement, tags, lecture d'une photo enregistrée via `cryo_photo` et toutes les actions de l'interface. Un assistant capable de vision peut alors lire le plan manuscrit ; toute saisie proposée passe par l'aperçu d'une action d'écriture. Les clients modernes utilisent le cycle sans poignée de main `2026-07-28` ; les clients antérieurs négocient une version à poignée de main jusqu'à `2025-11-25`. Pour toute écriture, appeler d'abord avec `appliquer=false`, puis confirmer le même appel avec `appliquer=true` et la valeur `apercu` reçue. Le serveur ne contacte aucun modèle.

**Vitesse.** Sur le serveur d'une équipe, mettre les classeurs à jour prend 10 à 30 s. Garde donc **un seul serveur MCP ouvert** pour tout ton travail : une écriture y est à l'abri en une fraction de seconde et les classeurs suivent derrière, plusieurs à la fois. Relancer le programme à chaque action, ou passer par la ligne de commande, fait payer cette durée à chaque fois ; en ligne de commande, réunis tout dans une seule action `enchainer`.

Pour découvrir l'inventaire sans rien connaître du logiciel, dans cet ordre :

| Outil | À quoi il sert |
|---|---|
| `cryo_appareils` | les appareils, leur salle et leur remplissage |
| `cryo_configuration` | formats de boîtes, racks, tags, types d'échantillons, variables, modèles (sans `partie` : la liste des parties) |
| `cryo_chercher`, `cryo_ou` | trouver, puis lire la fiche complète d'une boîte (avec ses tubes), d'un tube ou d'un objet posé, notes comprises. Rien trouvé : `pistes` donne des demandes voisines qui, elles, trouvent quelque chose |
| `cryo_excel` | une feuille d'un classeur, telle qu'elle est dans Excel |
| `cryo_actions` | toutes les actions et tous les calculs, avec leurs paramètres |
| `cryo_calcul` | préparer sans rien écrire : placement, suggestions, tri, plan d'urgence, lecture d'un fichier |
| `cryo_noter` | écrire la note d'une boîte ou d'un tube |
| `cryo_controle` | où en est le contrôle de l'inventaire : par appareil, les boîtes vues et celles à revoir |
| `cryo_stocks` | les boîtes suivies, ce qu'il en reste et ce qui est à recommander |
| `cryo_a_eliminer` | ce dont la durée de garde est passée, boîte par boîte |
| calcul `places_libres` (par `cryo_calcul`) | toutes les adresses libres, dans l'ordre du plan ; `appareil` pour n'en regarder qu'un |
| `cryo_faire_place` | boîtes vides à retirer et boîtes peu remplies à réunir ; s'enregistre avec `regrouper_boites` |
| `cryo_enchainer` | **plusieurs actions en un seul enregistrement**, toutes ou aucune : à préférer dès la deuxième. `$1` vaut l'ID créé par l'étape 1 (`ranger` une boîte, puis `ajouter_tubes` avec `boite: "$1"`) |
| `cryo_action` | faire n'importe quelle action, y compris `annuler` et `retablir` pour la session MCP en cours |

`cryo_mises_a_jour` (avec `--autoriser-ecriture`) choisit les mises à jour automatiques du logiciel. En ligne de commande : `mises-a-jour --automatique stable|essai|non`, et `--installer` pour installer tout de suite. Ce choix vaut pour toute l'équipe : ne le changer que sur demande.

Avec `--labguru` en plus, le Labguru relié à cet ordinateur (**☰ › Labguru**) devient accessible. Le jeton n'est jamais montré à l'assistant.

| Outil | Même chose en ligne de commande | À quoi il sert |
|---|---|---|
| `cryo_labguru_chercher` | `labguru-chercher experiences TEXTE` ou `boites` | trouver le numéro d'une expérience ou d'une boîte |
| `cryo_labguru_boite` | `labguru-boite NUMÉRO` | lire les tubes d'une boîte |
| `cryo_labguru_importer` | `labguru-importer NUMÉRO` | créer cette boîte dans l'inventaire, à sa taille |
| `cryo_labguru_noter` | `labguru-noter EXPÉRIENCE TUBE…` | ajouter un tableau de tubes à une expérience ; Cryothèque ne peut pas l'effacer ensuite |
| `cryo_labguru_liens` | `labguru-liens` | lister les boîtes reliées et ce qui a changé ici depuis la dernière comparaison |
| `cryo_labguru_comparer` | `labguru-synchroniser BOÎTE` (sans `--appliquer`) | voir ce qui diffère entre une boîte et sa jumelle dans Labguru ; `labguru` donne le numéro d'une boîte à relier |
| `cryo_labguru_synchroniser` | `labguru-synchroniser BOÎTE --choix CLÉ=ici` | mettre les deux boîtes d'accord, ou créer celle de Labguru |

`cryo_labguru_importer`, `cryo_labguru_noter` et `cryo_labguru_synchroniser` demandent aussi `--autoriser-ecriture` dans le MCP. Tous donnent d'abord un aperçu. Dans une comparaison, chaque ligne a une clé et un `defaut` : `ici` (l'inventaire a raison, on écrit dans Labguru), `la` (Labguru a raison, on écrit ici) ou vide (à décider par la personne). Ne tranchez pas une ligne vide sans demander.

## Tournée sans réseau

Un téléphone emporte une copie de l'inventaire, travaille sans réseau et rapporte un fichier de mouvements.

| Outil | Même chose en ligne de commande | À quoi il sert |
|---|---|---|
| `cryo_tournees` | — | lister les tournées préparées et ce qui en est revenu |
| — | `tournee-preparer FICHIER.txt` | préparer la copie à emporter, non chiffrée |
| `cryo_tournee_recevoir` | `tournee-recevoir FICHIER.txt --retenir UID` | refaire les mouvements rapportés, avec aperçu |

Chaque mouvement est `fait`, `conflit` (l'objet a changé entre-temps), `impossible` ou `deja` (reçu auparavant). Sans choix, seuls ceux sans conflit sont refaits. Les fichiers de l'interface sont chiffrés par le navigateur : ils s'ouvrent dans **☰ › Téléphone**, pas en ligne de commande.

`tests/test_actions_ia.py` vérifie que chaque action du programme est décrite dans `cryo_actions`.
Les racks sont de quatre genres : `tiroirs`, `etagere` (boîtes sorties par le côté), `falcon` et `etagere_falcon` (niveaux deux fois plus hauts, seuls à recevoir les boîtes de Falcon debout).

`--json` donne une sortie structurée.

## Codes de retour

| Code | Nom | Que faire |
|---|---|---|
| 0 | — | réussi |
| 3 | INTROUVABLE | vérifier l'ID ou l'adresse (`chercher`) |
| 4 | ADRESSE_INVALIDE | la place n'existe pas (`libres`) |
| 5 | PLACE_OCCUPEE | choisir une autre place, ou `--echanger` |
| 6 | VERROUILLE | quelqu'un modifie : attendre |
| 7 | EXCEL_OUVERT | faire fermer le classeur |
| 8 | SOURCE_MODIFIEE | refaire l'essai à blanc |
| 9 | CONFLIT | montrer le conflit à la personne, puis `--garder "OBJET=choix"` |
| 10 | REPRISE_REQUISE | `reparer` |
| 11 | FICHIERS_INVALIDES | dossier ou classeur incorrect |
| 12 | NON_VIDE | le rack, l'étage, le tiroir ou l'appareil contient des boîtes : les déplacer d'abord |

### Profil de connexion MCP

Par défaut, le branchement est en consultation seule et ne transmet aucune photo. Pour exposer les outils d’écriture, ajouter `--autoriser-ecriture` à la commande `mcp`. Le client doit présenter l’aperçu à une personne et obtenir son accord avant de renvoyer `appliquer=true` et `apercu`. L’empreinte vérifie la fraîcheur de l’aperçu, elle ne prouve pas l’identité de la personne.

`--photo ID` autorise la photo de cette boîte uniquement. Répéter l’option pour plusieurs boîtes. `--masquer-champ NOM` retire les clés correspondantes des réponses structurées, par exemple `remarques`. Cette option ne filtre pas le texte libre ni les informations présentes dans une image. Quand un champ est masqué, `cryo_excel` n'est plus proposé : une feuille n'a pas de champs à retirer. Vérifier les réponses et le périmètre avant de connecter un fournisseur externe. Le serveur local transmet les résultats au client MCP, qui peut ensuite les envoyer au fournisseur du modèle selon sa configuration.
