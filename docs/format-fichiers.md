# Format des fichiers Cryothèque — version de schéma 2

Ce document est le contrat que le programme (J2) et les IA doivent respecter. Les libellés FR et EN de chaque onglet et de chaque colonne sont définis dans `modeles/generateur/schema.py`. On reconnaît une colonne par son libellé, quelle que soit la langue, en tolérant la casse et les accents ; on la manipule ensuite par sa clé.

## Dossier d'un inventaire

```
Cryothèque.xlsx                      page d'entrée, calculée, jamais relue
<pièce>/<APPAREIL>.xlsx              un classeur par appareil : là où l'équipe écrit
Cryothèque (logiciel)/logiciel/inventaire/
  Détails.xlsx · Configuration.xlsx
  historique/journal.csv · historique/sauvegardes/ · historique/copies/ · historique/rotations.csv
  historique/gestes/ · historique/operations-client/ · historique/labguru.json · historique/tournees.json
```

En anglais : `Cryotheque.xlsx`, `Details.xlsx`, `Cryothèque (software)`. L'option `-d` accepte le dossier de l'équipe, celui du logiciel ou `inventaire` lui-même. Jusqu'à la version 0.4, ces fichiers étaient directement dans `Cryothèque (logiciel)/`. Dans une archive, une sauvegarde ou un inventaire créé en ligne de commande, tout est dans un même dossier, avec les pièces à côté de `Détails.xlsx`.

**Registre.** L'onglet masqué `_Fichiers` de `Détails.xlsx` dit, pour chaque rôle (`configuration`, `appareil:<ID>`), le chemin, la révision de la dernière écriture, l'empreinte SHA-256 et l'empreinte du contenu. Un classeur d'appareil n'est réécrit que si son contenu change. Un fichier renommé ou déplacé est reconnu à l'`appareil_id` de son onglet `_Cryotheque` ; un fichier disparu ou abîmé est relu depuis `historique/copies/`, puis refait (choix `reparer` quand le fichier du disque est illisible). Les noms de fichiers sont uniques dans tout l'inventaire ; un appareil sans pièce va dans « Sans pièce ». Un fichier étranger n'est jamais remplacé.

**Sauvegardes.** Chaque fichier `historique/sauvegardes/AAAA-MM-JJ_HHMMSS_OPERATION.zip` (un dossier du même nom jusqu'à la version 0.6.5, toujours lu) contient les seuls classeurs touchés par l'opération, tels qu'ils étaient juste avant, avec `manifeste.json` (chemin et empreinte de tous les autres, à retrouver dans les sauvegardes voisines ou les copies) et `reference.json`. Son dossier `.suite/` garde aussi ce que les classeurs d'appareil sont devenus : c'est la copie de contrôle, sans fichier de plus. `historique/copies/` n'est remis à jour qu'au ménage (une fois par séance, puis toutes les six heures). `historique/temporaire/` est permanent et vide entre deux enregistrements. La rotation garde les instantanés quotidiens récents, un par semaine, puis un par mois, et n'efface jamais un fichier dont une sauvegarde gardée a besoin ; les durées sont réglées par `sauvegardes_journalieres_jours` et `sauvegardes_hebdomadaires_semaines` dans `Configuration.xlsx › Inventaire`. `historique/rotations.csv` conserve les noms des dossiers supprimés. `historique/operations-client/` garde les identifiants des écritures de navigateur, pour qu'une reprise ne répète pas une opération. Une restauration produit une nouvelle publication ; `journal.csv` est uniquement complété.

**Présence.** `historique/presence/<32 caractères>.json` : un petit fichier par programme ouvert, avec le nom de la personne, l'appareil, la boîte et « modifie ». Muet depuis 100 s, il est ignoré ; après un jour, il est effacé. Rien d'autre ne le lit.

`historique/labguru.json` garde les liens entre les boîtes et Labguru, avec leur dernier état commun, sans jeton. `historique/tournees.json` garde la clé des tournées sans réseau et les mouvements déjà reçus : qui lit ce dossier peut ouvrir ces fichiers, comme il peut lire l'inventaire.

## Règles communes

La version de schéma actuelle est 2. La version 1 (tous les plans dans `Cryothèque.xlsx`, ou `Plans.xlsx`) se lit toujours ; elle est convertie à l'ouverture du logiciel ou à la première écriture, après une copie complète. Le lecteur contrôle le rôle et l’UUID d’inventaire de chaque classeur. Une version inconnue ou un UUID incompatible bloque l’ouverture. Une colonne ajoutée à `Détails.xlsx` est conservée ; une colonne ou un onglet ajouté à l'ancien `Cryothèque.xlsx` est noté dans « À vérifier ».

**Protection.** Toutes les feuilles et la structure des classeurs sont verrouillées avec la clé `cryotheque`, publique : elle évite les fausses manœuvres. Restent ouverts : le contenu et les tags des cases du plan, les titres d'étage et de rack, les cases de tubes, les lignes de l'onglet `Mouvements` et la case de recherche de la page d'entrée.

La convention spatiale `bas_haut_v1` est enregistrée dans les paramètres. Un inventaire ancien sans marqueur est converti au premier enregistrement protégé. Une transaction interrompue est reprise à partir de `historique/transaction.json` avec la commande de réparation. En cas d’empreinte inattendue, conserver les fichiers et la sauvegarde pour rapprochement manuel.

Les repères `_Cases`, `_Titres` et `_Tubes` relient les cellules modifiables aux objets. Une feuille absente ou un repère ambigu bloque la réécriture. Une colonne ajoutée dans un tableau de tubes est conservée dans « À vérifier » pour rapprochement. Les variables et modèles de colonnes partagés sont enregistrés dans `Configuration.xlsx`.

- En-têtes en ligne 1, figés, avec filtres automatiques. Les colonnes grises sont calculées, réécrites par le logiciel et ignorées en lecture.
- Aucune macro. Aucune formule, sauf dans la page d'entrée, que le logiciel ne relit pas.
- Les dates sont de vraies dates Excel (affichage JJ/MM/AAAA).
- Une quantité de tube est un texte associant un nombre et l'unité saisie. Les valeurs à virgule ou à point sont acceptées ; l'interface et le tableur affichent le séparateur décimal de la langue choisie sans convertir l'unité. Un changement de langue n'écrit pas dans les classeurs.
- Les tags sont des noms séparés par des virgules. `Tags` contient les tags directs, modifiables ; `Tags hérités` est calculé à partir des contenants (appareil → étage → rack → tiroir ou appareil → contenant parenté → boîte).
- Onglets masqués : `_Cryotheque` (clé/valeur : `format`, `version_schema`, `classeur`, `inventaire_id`, `inventaire_nom`, `langue`, `revision`, `enregistre_le`, `enregistre_par`) et `_Listes` (menus déroulants). Tous les classeurs d'un même inventaire partagent le même `inventaire_id`.

## Adresses

`APPAREIL-étage-rack-tiroir-place`, en omettant les niveaux absents :

| Appareil | Niveaux | Exemple |
|---|---|---|
| Congélateur vertical | Étage, Rack (position), Tiroir, Place | `FIFI-2-3-1-4` |
| Étage en étagère ouverte | Étage, Place | `FIFI-3-2` |
| Congélateur à tiroirs | Tiroir, Place | `BORÉAL-2-5` |
| Paillasse | Étagère (colonne Étage), Place | `Paillasse B2-1-3` |
| Cuve d’azote | Canister, Canne/portoir, Niveau, Position | `CUVE-1-2-1-1` |
| Personnalisé libre | Numéros des contenants parentés, puis place dans la feuille | `ARMOIRE-1-2-3-4-1` |

Pour un tube, on ajoute `:position` : `FIFI-2-3-1-4:B7`, ou `:#3` pour un compartiment.
Dans une cuve d’azote, l’étage correspond au canister, le rack à la canne ou au portoir, le tiroir au niveau de la canne et la place à la position de boîte. Le gabarit `GR08` démarre à 1 niveau × 1 position et ne suppose aucune dimension physique ; créez un gabarit adapté à la cuve réelle. Le gabarit `GB09` (« Portoir à cannes ») accepte les paillettes (`TT07`) sans position individuelle dans le portoir.

Dans `Configuration.xlsx › Structure`, un plateau ouvert peut préciser `Colonnes du plateau`, `Rangées du plateau` et `Hauteur utile (cm)`. Les deux premières valeurs définissent une grille (jusqu'à 40 par dimension) dont le produit correspond à la capacité ; des cellules vides conservent le comportement des anciens plateaux. Ces colonnes sont ajoutées à droite lors d'une écriture sur un ancien classeur.

## <pièce>/<APPAREIL>.xlsx

- `Plan` : ligne 1, titre ; ligne 2, règle d'usage ; ligne 3, retour à la page d'entrée. Ensuite, un bloc par étage : une ligne avec le nom et les tags des racks, puis deux lignes par tiroir (contenu modifiable, puis tags et remplissage). Une case hachurée n'existe pas ; « (pas de rack) » signale un emplacement de rack libre.
- `Tubes …` : un onglet par étage, tiroir ou canister qui contient des boîtes détaillées ; une grille par boîte. `Aide` : mode d'emploi et légende des tags.
- `_Cases` (masqué) : une ligne par case existante, avec `Onglet`, `Cellule`, `Cellule tags`, `Appareil (ID)`, les coordonnées standard ou `Chemin hiérarchique`, `Boîte (ID)` et `Contenu écrit`, la valeur publiée par le logiciel. Ce dernier champ sert de témoin pour la comparaison à trois voies (D2).
- `Boîtes`, `Racks` (masqués, calculés) : voir `schema.py`. `Niveau` vaut `simple` (contenu texte seul) ou `détaillée` (tubes dans `Détails.xlsx`). `Tubes` vaut « n / capacité ». `Groupes de positions` est un JSON compact contenant les groupes nommés (`id`, `titre`, `couleur`, `positions`) ; une position ne peut apparaître que dans un seul groupe de sa boîte. `Code-barres` (celui du fabricant ou du laboratoire, unique dans l'inventaire), `Alerte stock` (nombre de tubes à partir duquel prévenir), `À garder jusqu'au` (date qui passe avant la durée du type d'échantillon), `Contrôlée le`, `Contrôlée par` et `Constat` (`conforme`, `écarts corrigés` ou `introuvable`) sont facultatives.
- `media_boites` (très masqué, facultatif) : photo JPEG, PNG ou WebP du couvercle/de l'intérieur, découpée en fragments de 30 000 caractères et rattachée à l'ID de boîte. La taille d'une image est limitée à 1,5 Mo ; sa signature est vérifiée à la lecture. `reference.json` ne garde que son empreinte SHA-256 pour détecter les changements sans recopier l'image dans le journal. Les sauvegardes et archives la conservent dans `Plans.xlsx` ; une photo de corbeille reste récupérable jusqu'à la suppression définitive de la boîte.
- `media_appareils` (très masqué, facultatif) : photo JPEG, PNG ou WebP de chaque appareil, selon le même découpage et la même limite que `media_boites`, rattachée à l'ID de l'appareil. `reference.json` conserve seulement son empreinte SHA-256 ; les sauvegardes et archives gardent l'image, y compris pendant le passage par la corbeille.

## Cryothèque.xlsx, la page d'entrée

`Chercher` (une case, quatre mots au plus, réponses calculées par Excel), `Pièces`, `Appareils`, `Toutes les boîtes`, `Tous les tubes`. Refaite après chaque écriture, sans la retarder ; ouverte dans Excel, elle attend sa fermeture. L'onglet masqué `_Cryotheque` porte sa révision.

## Détails.xlsx

- `Tubes` : les champs communs (§ 8.1), dont `Lien B414`, `Lien CLÉ / Labguru` et `Code-barres`, puis les champs des types d'échantillons (une colonne par clé de champ), puis `Modifié le`, `Modifié par` et `ID`. `ID boîte` pointe vers `Boîtes.ID`. Ces trois colonnes sont facultatives à la lecture des classeurs antérieurs ; `Code-barres` et `À garder jusqu'au` leur sont ajoutées au premier usage. La durée de garde d'un type d'échantillon est dans `Configuration.xlsx`, colonne `Durée de garde (mois)`.
- `Mouvements` : demandes en attente, appliquées après confirmation (V1.x). `Emprunts` conserve les prêts et retours, leurs dates, l'emprunteur et l'emplacement d'origine du tube ou de la boîte. `Corbeille` garde des snapshots JSON des appareils vides, boîtes, étages, racks et tiroirs retirés ; un appareil ou étage inclut sa structure, un rack ses tiroirs. Les IDs de ces objets restent réservés tant que l'entrée est dans la corbeille. La suppression définitive retire l'entrée technique et, pour un appareil, sa ligne de `Configuration.xlsx` ; elle s'inscrit au journal. Les lignes des tubes associés à une boîte retirée sont supprimées en même temps. `À vérifier`, `Corbeille` et `Journal (récent)` contiennent au plus 500 lignes.
- `Entretien` : le carnet des appareils, une ligne par geste (`Appareil`, `Date`, `Entretien`, `Mesure`, `Fait par`, `Remarques`, `Réparé le`, `ID`, `ID appareil`). Facultatif : l'onglet est ajouté à la première ligne d'un inventaire plus ancien. Les lignes d'un appareil supprimé sont gardées.
- `Configuration.xlsx › Appareils` conserve les identifiants techniques, la date du dernier dégivrage, la prochaine visite de maintenance, le contact d'alarme, l'emplacement de la clé et les consignes de panne. `Rythmes d'entretien` s'écrit `degivrage=1a; azote=1s` (`j` jours, `s` semaines, `m` mois, `a` ans).

## Configuration.xlsx

- `Inventaire` : paramètres en clé/valeur (la colonne `Clé` est stable).
- `Appareils` : une ligne par appareil. `Personnalisé` avec `Hiérarchie libre = Non` conserve les quatre coordonnées classiques ; sans cette colonne, les anciens classeurs restent dans ce mode. Avec `Hiérarchie libre = Oui`, les libellés définissent les niveaux de contenants (séparés par ` › `), jusqu'à 32 niveaux.
- `Appareils › Tiroirs par rangée` (facultative) : pour un congélateur à tiroirs, nombre de tiroirs côte à côte. Vide = 1, soit une colonne. La colonne n'est ajoutée en fin d'onglet que lorsqu'un appareil en a besoin. Elle ne change que la disposition du plan et de la 3D : les tiroirs restent numérotés de gauche à droite puis de haut en bas, et les adresses ne bougent pas.
- `Appareils › Façade des tiroirs` (facultative) : façade dessinée d'un frigo à tiroirs, par exemple `1=2x3, 2=1x2 / 3=1x1`. Les rangées vont de haut en bas et sont séparées par `/`. Chaque tiroir s'écrit `numéro=largeur x couches` : la largeur compte les boîtes côte à côte, les couches les boîtes empilées et séparées par des plateaux. Quand elle est remplie, elle prime sur `Tiroirs par rangée`. Un tiroir absent de la façade se range à la suite. Le nombre de places de chaque tiroir reste dans l'onglet Structure. Comme la précédente, la colonne n'est ajoutée qu'au premier besoin.
- Le nom du labo (`Inventaire › Nom de l'inventaire`) se modifie depuis l'application (✎ en haut à gauche). La salle d'un appareil est la colonne `Appareils › Pièce`.
- Un rack « T tiroirs × B boîtes » créé depuis la fenêtre « Nouvel appareil » réutilise un gabarit de rack identique, s'il existe. Sinon, il en ajoute un, nommé « Rack T tiroirs × B boîtes », dans `Configuration.xlsx › Gabarits de racks`.
- `Structure` : une ligne par étage (parent = ID de l'appareil, `Capacité` = racks ou places, `Disposition` = racks à tiroirs, étagère ouverte ou vide), par tiroir (parent = ID du rack ou de l'appareil, `Capacité` = places) ou par contenant libre (parent = ID de l'appareil ou d'un autre contenant, `Numéro` = ordre parmi les enfants, `Capacité` = 0 s'il a des sous-contenants, de 1 à 40 s'il termine par des places). Chaque contenant a un ID stable ; une hiérarchie contient au plus 10 000 nœuds, 32 niveaux et 40 enfants par parent. Les parents absents, cycles, numéros de fratrie dupliqués et feuilles sans place rendent le classeur invalide.
- `Boîtes` ajoute `Chemin hiérarchique`, les numéros séparés par ` › `, pour les appareils en hiérarchie libre. `Étage`, `Rack` et `Tiroir` restent vides dans ces lignes ; `Place` répète le dernier numéro pour faciliter le tri. `Couleur de boîte` est facultative et accepte un code `#RRGGBB`; elle est conservée au journal et dans les restaurations. Les classeurs anciens sans cette colonne restent lisibles. Les colonnes de coordonnées standard restent utilisées partout ailleurs.
- `Gabarits racks`, `Gabarits boîtes`, `Types de tubes`. Un gabarit de boîte stocke son nom d'affichage, ses noms français et anglais (`Nom français`, `Nom anglais`), son genre, ses dimensions ou sa capacité, les types de tubes acceptés et sa hauteur. Les deux colonnes de noms sont facultatives dans les classeurs anciens ; le nom historique ou le catalogue fournit le repli. L'interface permet de créer un gabarit, de copier une variante et de modifier un gabarit sans boîte en service. Les gabarits en usage restent immuables pour les boîtes existantes.
  Un changement de format d'une boîte conserve ses coordonnées. Il est refusé si des tubes seraient hors grille, si la capacité est dépassée ou si le nouveau gabarit n'accepte pas un type de tube présent. Une empreinte de l'aperçu évite d'appliquer un plan devenu périmé. La création de boîtes identiques réutilise le gabarit source, les tags, la couleur et les réglages, mais les boîtes restent vides.
  Le catalogue comprend `GB10` (« 4 Falcon horizontaux ») : boîte libre de capacité 4, compatible avec les tubes de 15 et 50 mL (`TT04` et `TT05`). Ses tubes n'ont pas de coordonnées nominatives ; le logiciel limite le nombre de tubes actifs à quatre.
- `Types d'échantillons` : une ligne par champ, avec la clé stable `Clé du champ` et un seuil facultatif de cycles de congélation / décongélation par type.
- `Tags`, `Catégories de tags`, `Glossaire`, `Palettes`. Chaque ligne de `Palettes` porte le nom du jeu, un ordre positif unique dans ce jeu, le nom de couleur et un code hexadécimal `#RRGGBB`. Une palette absente est conservée depuis le catalogue ; des lignes personnalisées sont relues et réécrites par Cryothèque, et leurs changements sont journalisés.
- `Glossaire` : une ligne par groupe d'équivalences, avec un identifiant stable, un nom, des termes séparés par `=`, un état actif et l'indication d'un groupe fourni ou défini par le laboratoire. La recherche traite les termes d'un groupe actif comme équivalents ; les groupes fournis peuvent seulement être activés ou désactivés, tandis que les groupes du laboratoire sont modifiables et supprimables.

La bibliothèque JSON de gabarits partageables accepte aussi les appareils personnalisés en hiérarchie libre ; elle conserve leur arbre et leurs capacités, sans reprendre les tags ni remarques des contenants du laboratoire source.

## historique/gestes/

Les actions acceptées mais pas encore écrites dans les classeurs (depuis la version 0.6). Un fichier par ouverture du programme, `<instant>-<hasard>.jsonl`, une ligne par action : 16 caractères de contrôle (début du SHA-256), une espace, puis l'action en JSON (numéro, date, auteur, origine, paramètres, effet attendu). Une ligne `{"soldes": [...]}` donne les actions sorties de la liste. Une ligne incomplète est ignorée : son action n'a jamais été annoncée enregistrée.

Les classeurs suivent en 30 s au plus. Tant que le programme est ouvert et qu'une action attend, il tient le verrou de l'inventaire. Après une coupure, la première ouverture venue, sur n'importe quel ordinateur, reprend ces actions ; une action déjà au journal n'est pas refaite, une action qui ne donne plus le même effet est écartée et montrée à la personne (`refuses.jsonl`). **Ne pas supprimer ce dossier** : des actions peuvent n'être que là.

## historique/journal.csv et journal-operations/

Les textes susceptibles d’être interprétés comme des formules reçoivent un préfixe de protection dans les CSV et journaux. Le lecteur retire ce préfixe à la réimportation. Dans les cellules XLSX écrites par le logiciel, les textes commençant par `=` restent du texte.

UTF-8 avec BOM, séparateur `;`. Colonnes : `date;auteur;origine;operation;effet;objet;adresse;champ;avant;apres`. La clé `(operation, effet)` est unique. Le fichier historique `journal.csv` est conservé en lecture. Chaque nouvelle opération est publiée dans un fichier de `journal-operations/`, avec un nom ordonné et une empreinte de son identifiant. Une reprise identique ne crée pas de doublon. Les sauvegardes complètes incluent ces fichiers.

Les nouvelles dates du journal incluent le décalage horaire. L’auteur est le nom déclaré dans le canal utilisé, sans vérification d’identité. Pour une saisie d’origine Excel, ce nom désigne la personne qui l’a validée. L’auteur de la saisie dans Excel reste inconnu. L’origine distingue Excel, interface, CLI et MCP.

## Import et archive

- Les tableaux d'ajout sont des fichiers `.csv`, `.xlsx` ou `.xlsm`. Un classeur Excel peut contenir plusieurs feuilles : l'interface permet de choisir celle à importer. Le CSV est lu en UTF-8 (avec ou sans BOM) ; le séparateur est détecté parmi `;`, `,`, tabulation et `|`.
- Les en-têtes sont proposés par synonymes français/anglais, dont `Lien B414` / `B414 link` et `Lien CLÉ / Labguru` / `CLÉ / Labguru link`, puis corrigés dans la correspondance des colonnes. Si aucune ligne d'en-tête n'est reconnue, toutes les lignes sont importées et les colonnes reçoivent des noms génériques.
- `Format de boîte` / `Box format` (lignes × colonnes, par exemple `9x9`) fixe la taille des boîtes créées ; sans lui, elles prennent le format habituel de l'appareil.
- Limites d'import : 25 Mo par demande, 20 000 lignes et 100 colonnes. Les données restent dans le traitement local du programme.
- L'archive de remplacement est un `.zip` contenant un seul `Détails.xlsx`, un seul `Configuration.xlsx` et les classeurs des appareils, dans leurs dossiers de pièces. Un dossier non compressé et une archive de l'ancien format sont aussi acceptés. Les chemins traversants et les doublons d'un même rôle sont refusés ; les fichiers annexes ne sont pas repris.
- Le remplacement passe par la publication normale : sauvegarde préalable, nouvelle révision, journal append-only et possibilité d'annulation dans la session d'interface. L'export d'archive contient uniquement les classeurs, sans `historique/`, jeton ni donnée de session.
- Les imports tabulaires ne prétendent pas reproduire le format propriétaire d'un autre logiciel. Ils lisent les cellules et laissent l'utilisateur mapper les colonnes ; les champs inconnus peuvent être ignorés sans perdre les lignes du fichier source.

## Bibliothèque de gabarits partageables

- Un fichier JSON UTF-8 utilise `format: "CryothequeTemplates"`, `version: 1` et un tableau `modeles`. Chaque entrée a un type (`appareil`, `rack` ou `boite`), un ID local au fichier, un nom, un indicateur `dependance` et ses données structurelles. Les fichiers acceptés font au plus 1 Mo et contiennent au plus 60 entrées.
- L'export d'un appareil vide inclut ses gabarits de rack et de boîte dépendants. Il exclut tags, pièce, ID Cryothèque, boîtes/tubes, série, maintenance et consignes de panne. Les IDs partagés sont neutres (`APPAREIL-1`, `RACK-1`, `BOITE-1`) et sont remappés à l'import.
- Si un même étage contient plusieurs formes de racks, l'export d'appareil est refusé avec un message explicite : le modèle de structure d'appareil actuel décrit un seul gabarit de rack par étage.
- L'import ne remplace jamais un gabarit existant : un ID/nom de même structure est réutilisé ; une collision de nom avec une structure différente est renommée avec « importé ». Un appareil de nom déjà pris reçoit également un nom unique. L'import écrit les nouveaux gabarits dans `Configuration.xlsx` et les appareils vides dans les classeurs normaux, après aperçu et confirmation.
