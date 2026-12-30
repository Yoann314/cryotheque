# Cryothèque — guide de démarrage

Pour sauvegarder sur un support indépendant et tester une restauration, consultez [Sauvegarde indépendante](SAUVEGARDE.md).

## À quoi sert le logiciel

Cryothèque aide l'équipe à retrouver et gérer les boîtes et les tubes rangés dans les appareils du laboratoire. Les classeurs Excel restent les fichiers de référence. L'interface web locale facilite la recherche, la visualisation en 2D et 3D, la configuration des appareils et le rangement des échantillons.

Le sélecteur en haut de l'interface propose le français, l'anglais, l'allemand, l'espagnol, le chinois simplifié et le coréen. La langue du navigateur est reprise au premier lancement ; dates et séparateur décimal des quantités suivent la langue choisie. Les unités restent celles saisies dans l'inventaire. Le menu **Affichage** permet de choisir le thème système, clair ou sombre et trois tailles de texte ; ces choix restent dans le navigateur et ne modifient pas les classeurs. Les libellés répertoriés dans le catalogue et les messages variables recensés sont traduits en allemand, espagnol, chinois simplifié et coréen. Un texte sans correspondance utilise sa version anglaise si elle existe, sinon garde sa formulation source. Les noms, tags et valeurs des échantillons restent ceux de l'inventaire ; la relecture native et la vérification visuelle de chaque langue restent à faire.

## Créer un inventaire neuf

Depuis un terminal avec la commande Cryothèque installée, créez un dossier qui n'existe pas encore :

```sh
cryotheque initialiser --vers "/chemin/vers/Mon laboratoire" --langue fr --nom "Mon laboratoire"
```

Remplacez `fr` par `en` pour des classeurs anglais. Chaque initialisation reçoit un identifiant indépendant et une référence de départ. Pour créer un inventaire indépendant à partir d'un inventaire existant, utilisez la commande `dupliquer` ci-dessous plutôt que de copier le dossier avec le Finder ou l'Explorateur.

Pour une copie complète et indépendante d'un inventaire existant, utilisez `cryotheque dupliquer --dossier "/chemin/vers/Alpha" --vers "/chemin/vers/Beta" --nom "Beta"`. La commande copie les classeurs, les boîtes, les tubes, le journal et les sauvegardes historiques, puis attribue un nouvel identifiant à l'inventaire. Les IDs de boîtes et de tubes restent identiques : les QR déjà imprimés continuent donc à ouvrir ces objets dans chaque copie. La commande refuse une cible existante, des saisies Excel non synchronisées et un classeur ouvert.

Ces actions ont des effets différents : **Sauvegarder** copie le dossier d'inventaire complet quand l'application est fermée ; **Restaurer** depuis **Historique** revient dans le même inventaire, garde son identité et ses IDs ; **Dupliquer** conserve les données et les IDs dans un nouvel inventaire ; **Copier le profil** avec `cryotheque gabarits exporter` ne transfère que la structure de modèles, sans boîtes, tubes, IDs ni étiquettes. L'archive **Cryothèque** exportée depuis l'application ne contient que les classeurs, sans l'historique complet.

## Ouvrir un inventaire

1. Copiez le dossier Cryothèque livré par l'équipe vers l'emplacement où vous souhaitez conserver votre inventaire. Ne lancez pas plusieurs copies du même inventaire en même temps.
2. Dans ce dossier, ouvrez **Cryothèque (logiciel)** et double-cliquez sur le lanceur de votre système :
   - Mac : `Cryothèque (Mac).app` ;
   - Windows : `Cryothèque (Windows).vbs` ;
   - Linux : `Cryothèque (Linux).desktop` (clic droit, puis **Exécuter comme un programme** si le double-clic affiche du texte).
3. Cryothèque s'ouvre dans sa propre fenêtre, comme n'importe quelle application. Sur Mac, elle a son icône dans le Dock et ses menus (**Fichier › Ouvrir dans le navigateur** si vous préférez). Sous Windows, la fenêtre vient d'Edge, déjà installé ; sous Linux, de Chrome ou Chromium, sinon un onglet s'ouvre. Aucun terminal n'apparaît. La toute première ouverture depuis un serveur peut prendre quelques minutes : un message l'indique. Les suivantes, et celles des collègues, sont bien plus rapides. Fermez la fenêtre pour arrêter le programme.
4. Pour l'ouvrir depuis le bureau, créez un raccourci (Mac : un alias) du lanceur. Le lanceur lui-même reste dans son dossier.

### Premier lancement

Le logiciel n'est pas signé. Si le Mac refuse de l'ouvrir après un téléchargement, allez dans **Réglages Système › Confidentialité et sécurité** et choisissez **Ouvrir quand même**. Si l'application dit qu'elle ne trouve pas le logiciel alors qu'elle est dans **Cryothèque (logiciel)**, ou si macOS annonce que « python3.14 » n'a pas été ouvert, c'est que tout le dossier porte la marque des téléchargements. Si vous faites confiance à ce dossier, retirez-la une fois pour toute l'équipe : ouvrez le Terminal, tapez `xattr -dr com.apple.quarantine ` (avec une espace à la fin), faites glisser le dossier Cryothèque dans la fenêtre, puis Entrée. Certains établissements bloquent les fichiers `.vbs` sous Windows. Dans tous les cas, les lanceurs de `Cryothèque (logiciel)/logiciel/depannage` font la même chose avec un terminal, où l'erreur se lit.

Un inventaire encore vide s'ouvre sur les **premiers pas** : le nom du laboratoire et les personnes, ce que vous conservez (animaux, plasmides, cellules, microbes, protéines, patients, plantes, terrain), puis votre premier appareil ou votre liste Excel. Chaque activité prépare ses types d'échantillons et leurs champs. Vous en ajoutez d'autres plus tard dans **Configuration › Types d'échantillons › Types tout prêts…** ; le menu ⋯ d'un type le renomme, ou le retire s'il ne sert pas.

Ensuite, Cryothèque s'ouvre sur la vue 3D de la salle (le bouton 2D donne le plan à plat ; le choix est mémorisé). Une courte visite guidée vous fait ouvrir un appareil et sortir une boîte vous-même, puis montre le reste (tableau, recherche, noms, annulation). On peut la relancer à tout moment depuis le menu ☰ › **Visite guidée**.

Quand un exécutable autonome est présent dans `logiciel`, le lanceur l'utilise sans demander d'installation de Python. Le paquet de secours `logiciel/cryotheque.pyz` demande Python 3.9 ou plus récent. Si le navigateur ou le système bloque le lancement, vérifiez d'abord que le dossier vient de la source prévue par votre équipe et suivez la procédure informatique de votre établissement.

## Se repérer dans l'inventaire

### Regarder

- La vue **2D** présente l'appareil de face, comme on le voit porte ouverte : étages du haut vers le bas, racks, tiroirs, boîtes et objets posés sur les étagères. On y glisse une boîte ou un objet vers une autre place, on clique une place libre pour y ajouter quelque chose, et dans un réfrigérateur **Ajouter un tiroir** complète un étage. Ouvrez une boîte pour voir son contenu.
- La vue **3D** permet d'explorer la pièce et les appareils à la souris. Ouvrez un appareil froid pour voir l'effet de buée, puis cliquez sur la façade d'un tiroir pour faire coulisser le rack et cadrer son intérieur. **Rentrer le tiroir** ou Échap revient au rack ; le fil d'Ariane permet aussi de remonter.
- Pour ranger une boîte neuve, cliquez une place libre, en 3D ou en 2D. Sur téléphone, **Ajouter** › « Ranger plutôt une nouvelle boîte » : le rangement et la place se choisissent dans des listes.
- Les noms se changent là où ils sont écrits : en 3D, cliquez le nom d'un rack, le scotch d'un tiroir ou l'étiquette d'un étage, tapez, puis Entrée. Échap annule. Chaque boîte porte son nom sur le dessus ; toutes ces étiquettes grandissent avec la **taille du texte** du menu ☰.
- Pour déplacer une boîte en 3D, faites-la glisser : elle suit le pointeur. Maintenez-la près du bord de la vue pour revenir à l'appareil, puis attendez sur un rack et un tiroir pour les ouvrir. Déposez-la sur une place libre ou une autre boîte pour proposer un échange. La corbeille 3D en bas à droite demande confirmation ; Échap annule le port.
- Pour changer une boîte de congélateur sans la glisser : fiche de la boîte › **Plus** › **Déplacer ailleurs…**, puis choisissez le rangement et la place dans une liste.
- À la première ouverture, les gestes utiles s'affichent ; le bouton **?** relance la **Visite guidée**. Faites glisser une boîte ou un tube vers la corbeille de la scène, puis confirmez pour le mettre à la corbeille. Le bouton **Mode économie** réduit la résolution et désactive les ombres ; il est activé automatiquement sur les appareils détectés comme modestes. La bascule **2D** reste disponible dans la barre générale.
- La vue **Excel** montre les classeurs tels qu'ils sont, sans les ouvrir ni les modifier.
- Le sélecteur **Coloration des tubes** propose le bouchon manuel, les tags par catégorie, la souche, la résistance, le groupe, le plasmide, la provenance, le mois de congélation et le type d'échantillon. La légende compte les tubes par valeur. Dans le menu ☰, le **thème** (clair, sombre ou celui de l'ordinateur) et la **palette** se choisissent séparément : chaque palette existe en clair et en sombre (**Cryotech**, tirée du logo, est proposée par défaut), et ces préférences restent sur le poste ; à l'ajout, choisissez une couleur, le défilement automatique ou la couleur du tube précédent. Dans **Configuration › Palettes**, modifiez les jeux dans `Configuration.xlsx › Palettes` (une ligne par couleur, ordre unique dans chaque palette, nom et code `#RRGGBB`), puis actualisez l'inventaire. Les nouveaux tags, racks et boîtes prennent une couleur de la première palette. **Appliquer à tout l'existant** montre les changements avant confirmation ; les bouchons prennent la couleur disponible la plus proche et vous pouvez annuler l'opération pendant la session. La couleur d'une boîte et l'étiquette d'un rack restent modifiables depuis leurs fiches.
- Dans le menu ☰, choisissez l'unité d'affichage **°C** ou **°F**. Les données de l'inventaire restent en °C ; les formulaires convertissent les valeurs saisies, tandis que le plan de porte, les exports CSV/Excel et le PDF de consultation suivent votre préférence.

### Trouver

- La **recherche** retrouve les boîtes et tubes par leur nom, leur adresse ou leurs tags ; `type:ARN` et `date:<2024` filtrent aussi par type d'échantillon et date. Les majuscules, les accents, les tirets et une petite faute de frappe ne comptent pas : `px-458` trouve pX458. Si rien ne correspond, elle propose une demande voisine : le même mot dans une autre langue (« souris » → « mouse »), un mot de moins, ou les tubes déjà utilisés. **Voir en 3D**, à côté d'un résultat, ouvre l'appareil et montre la boîte à sa place. Le bouton **Filtres** ouvre un panneau sous le bouton : cliquez un tag pour le garder, ⊘ pour l'exclure ; le mode ET/OU règle leur combinaison. Le panneau combine aussi appareil, température, catégorie de tag, type, souche, résistance, lignée, statut, tube précieux, lien et date de congélation. Le filtre de risque biologique est disponible à part. Activez **Inclure les tubes épuisés, jetés, perdus et à la corbeille** pour les retrouver avec les statuts historiques.
- **Au clavier** : `/` ou `Ctrl/Cmd+K` va à la recherche, Entrée ouvre la réponse quand il n'y en a qu'une, `↓` et `↑` parcourent les réponses, `Alt+↑` et `Alt+↓` (ou les flèches **‹ ›** en haut d'une boîte) passent à la boîte voisine, Échap referme.
- **Scanner** ouvre la fiche de l'étiquette, avec la caméra en direct ou une photo. **Sortir** et **Remettre** enregistrent chaque tube scanné, l'un après l'autre. L'ID se tape aussi au clavier. Une douchette branchée à l'ordinateur marche directement dans la recherche : l'objet s'ouvre.
- Dans **Configuration › Glossaire**, activez les équivalences proposées ou ajoutez vos termes de laboratoire (par exemple `terme long = abréviation`). La recherche les traite comme des synonymes.

### Ouvrir une boîte

- Dans le panneau d'une boîte, cliquez son **nom** pour le modifier. **Dupliquer** propose le nombre de copies, leurs noms et leurs places ; **Plan** imprime la boîte sur une feuille A4 en portrait.
- La fiche d'une boîte ou d'un tube affiche ses champs, sa localisation et les tags associés. Dans une fiche boîte, **Photo du couvercle ou de l'intérieur** permet d'ajouter, afficher, remplacer ou retirer une photo ; elle est compressée à 1,5 Mo maximum puis conservée dans le classeur de l'appareil, donc suit les sauvegardes et l'historique. La fiche de chaque appareil dans **Configuration › Appareils** offre les mêmes actions pour sa photo descriptive. Un assistant IA connecté au serveur MCP peut demander `cryo_photo` pour lire le plan d'une boîte comme une image ; toute proposition de tubes passe ensuite par un aperçu à valider. Pour un tube, ajoutez si besoin les URL de B414 et de CLÉ / Labguru ; elles sont aussi acceptées par la grille d'import. Cryothèque les conserve et les ouvre seulement après un clic explicite.
- En cliquant sur une place vide pour créer une boîte, choisissez son format dans la fenêtre avec pictogrammes. Le format de l'appareil est présélectionné ; vous pouvez choisir une grille (9 × 9, 10 × 10 et autres), une boîte libre ou quatre tubes Falcon de 15/50 mL couchés côte à côte, sans position nominative. Dans la vue 3D, l'intérieur du couvercle montre le plan des positions, les noms et couleurs des tubes ; A1 se trouve en haut à gauche.
- Depuis une fiche boîte, **Changer le format** propose seulement les gabarits du même genre. L'aperçu liste les coordonnées avant/après ; une réduction qui ferait sortir une position de la grille, ou un format incompatible avec les types/capacités, est refusée. **Ajouter plusieurs boîtes identiques** montre les places libres et les noms avant création ; les boîtes sont vides et reprennent le format, la couleur, les tags et les réglages de la boîte source.
- Dans la grille d'une boîte, sélectionnez des positions avec Maj-clic ou Ctrl/Cmd-clic, puis créez un groupe nommé ou ajoutez la sélection à un groupe existant. Les contours, titres, positions et nombres de tubes restent visibles ; vous pouvez retirer une position, modifier ou supprimer un groupe, ou affecter la position d'un tube depuis sa fiche.
- Dans une boîte détaillée, **Trier intelligemment** organise les tubes par noms, souche, plasmide, date ou tag. Vérifiez l'aperçu et imprimez l'ordre des déplacements ; faites les mouvements physiques, puis confirmez pour mettre à jour l'inventaire. Le compactage et le maintien des groupes sont optionnels.

### Ajouter et importer

- **Ajout en série** (onglet d'une boîte) accepte une liste de noms, ou un tableau copié dans Excel avec ses titres : nom, position, type, date, tags, quantité, code-barres… L'aperçu montre où ira chaque tube, les titres non reconnus et les lignes à corriger. Il n'y a plus assez de place ? Choisissez la boîte qui recevra la suite. Un fichier `.xlsx` ou `.csv` se charge ou se dépose au même endroit ; **Colonnes reconnues** donne les titres à copier.
- **Importer** ouvre une grille pour coller des cellules Excel ou charger un CSV/classeur. Dans un classeur à plusieurs feuilles, choisissez la feuille à lire. Vérifiez la correspondance des colonnes, corrigez les lignes, choisissez une boîte ou un appareil, puis prévisualisez l'import. Les boîtes inconnues peuvent être créées à l'adresse indiquée, dans un rack choisi ou à la première place libre ; les créations automatiques et les erreurs sont inscrites dans `Détails.xlsx › À vérifier`.
- Une archive `.zip` ou un dossier contenant tous les classeurs Cryothèque permet de **remplacer l'inventaire**. Les classeurs actuels sont sauvegardés et le remplacement peut être annulé pendant la session. Depuis la vue d'ensemble, **Archive Cryothèque** télécharge une copie complète des classeurs, un dossier par pièce, sans jeton ni session.
- La **Salle d'attente** rassemble les demandes de rangement de l'onglet Mouvements, de la commande IA et des imports CSV/Excel. Prenez un élément pour choisir une place libre, ou ouvrez le formulaire d'ajout pour préciser ses tags et ses risques ; les demandes terminées restent tracées dans Mouvements.

### Utiliser les tubes

- Sur une fiche tube, **Utiliser ou aliquoter** a deux modes. **Utiliser** retire une quantité (par exemple `200 µL` d'un tube de `1,5 mL`) et montre ce qu'il restera. **Aliquoter** répartit le tube en plusieurs, dans sa boîte ou dans une autre, avec le type de tube choisi ; le tube d'origine est décompté et chaque aliquot lui est relié dans la généalogie. Si sa quantité n'est pas renseignée, rien n'est décompté. Quand il ne reste rien, **Tube fini** libère la place.
- Chaque action **Sortir** incrémente les cycles de congélation / décongélation. Réglez un seuil dans Configuration, sous Types d'échantillons, pour afficher une alerte sur la fiche du tube.
- **Petits tubes d'un Falcon** : la fiche du Falcon les montre en carrés de la couleur de leur bouchon. Touchez-en un ou plusieurs, puis **Sortir**, **Remettre** ou **Étiquettes**. La recherche les trouve par leur nom.
- La fiche d'un tube affiche son parent et ses enfants. Une recherche correspondant à un parent ou à ses champs (par exemple un ID animal ou une cohorte) affiche aussi les descendants présents.
- **Note** : depuis la fiche d'une boîte ou d'un tube, écrivez un pense-bête (« couvercle fendu »). Les boîtes qui en ont une portent un coin jaune en 2D.
- Le filtre **Risques biologiques** affiche les boîtes et les tubes signalés ; **Registre biosécurité** exporte leurs localisations, quantités et responsables en CSV.

### Travailler à plusieurs

- **Voir qui est là** : quand des collègues ont ouvert le même inventaire, leurs initiales apparaissent sur l'appareil et la boîte où ils sont. Un anneau orange veut dire qu'ils modifient. En ouvrant la même boîte, une ligne vous prévient ; rien n'est jamais bloqué. L'affichage a une dizaine de secondes de retard, un peu plus sur un serveur lent. Pour rester discret : **☰ › Affichage et langue › Montrer où je suis › Non**.
- **Prêter** (fiche d'une boîte ou d'un tube, ou plusieurs lignes cochées dans une liste) note la personne, le motif et le retour prévu. **☰ › Prêts** montre ce qui est sorti chez quelqu'un ; l'accueil signale les retards. Le retour remet l'objet à sa place d'origine. Une boîte prêtée ne peut pas être déplacée ni retirée.
- **☰ › Personnes** montre qui possède quoi. Ouvrez une personne pour voir toutes ses boîtes, cochez-en et choisissez **Donner à…**. Quelqu'un quitte l'équipe ? **Tout donner…** passe d'un coup ses appareils, boîtes et tubes à une autre personne. **Revue annuelle** prépare une liste Excel où écrire Garder, Jeter ou Transférer, puis applique les décisions.
- Dans Configuration › Tags, **Rapport** sur un tag Personne liste ses boîtes et tubes par appareil et s'exporte en Excel/CSV. La réattribution en lot remplace ce propriétaire sur les appareils, la structure, les boîtes et les tubes, puis archive son ancien tag.
- Depuis ce rapport, **Télécharger la revue annuelle Excel** prépare une ligne par boîte ou tube associé à la personne. Choisissez Garder, Jeter ou Transférer ; pour un transfert, indiquez le nom exact d'un autre tag Personne actif dans « Nouveau propriétaire ». Chargez le classeur pour vérifier les décisions, puis confirmez leur application. Les propriétaires hérités sont signalés ; transférez-les depuis le contenant qui porte le tag et recréez la revue. Les boîtes jetées vont à la corbeille ; les tubes jetés restent tracés dans l'inventaire.
- **Un appareil en panne** : ouvrez-le, puis **Plan d'urgence** (aussi sur téléphone). La page dit qui prévenir, propose une place pour chaque boîte dans les appareils à la même température (les autres au choix), les boîtes précieuses d'abord, et s'imprime. Cochez les boîtes à mesure que vous les déplacez, puis enregistrez leur nouvelle place.
- **Avant qu'une panne arrive** : dans la fiche de l'appareil, **🖨 Affiche pour la porte** imprime une page à coller dessus : qui prévenir, où est la clé, la consigne, et les boîtes à sauver en premier. Ce qui n'est pas renseigné laisse des lignes à remplir à la main.

### Décrire les appareils et les formats

- Un nouvel appareil se compose **directement en 3D**, dans l'atelier : choisissez sa forme, puis glissez-y des étagères, des tiroirs ou des racks. Touchez une pièce pour la régler, glissez-la pour la déplacer, lâchez-la dehors pour la retirer, et tirez les poignées pour agrandir l'appareil. **Copier l'intérieur d'un appareil** reprend un aménagement existant. **Modifier** rouvre le même atelier : les boîtes suivent les pièces déplacées, et celles qui n'ont plus de place sont signalées avant l'enregistrement.
- L'assistant propose les **cuves d'azote** à −196 °C. Leur adresse suit le canister, la canne ou le portoir, le niveau et la position. Le gabarit **Portoir à cannes (azote)** accepte les paillettes ; celles-ci sont proposées par défaut lors de l'ajout de tubes dans ce gabarit et restent modifiables sur chaque fiche tube. Le gabarit de canne initial est un point de départ 1 × 1, à adapter à la cuve réelle.
- La section **Configuration** sert à décrire les appareils, leur structure, les tags, les types d'échantillons et leurs champs.
- L'assistant **Appareil personnalisé** permet de nommer les quatre niveaux numériques d'adresse et de choisir les dispositions de rangement existantes. Les adresses numériques restent compatibles avec les classeurs antérieurs.
- Pour un matériel qui ne suit pas ces quatre niveaux, choisissez **Hiérarchie libre (V2)** : ajoutez des contenants parents et enfants, donnez un nom à chaque niveau, une capacité aux contenants terminaux et des tags aux zones. Les chemins peuvent avoir des profondeurs différentes. Modifier l'arborescence conserve les adresses des boîtes ; une suppression ou une réduction qui toucherait une boîte, ou des informations portées par un contenant, est refusée.
- Dans Configuration, la fiche d'un appareil conserve la date d'achat, le contrat, le contact d'alarme, l'emplacement de la clé et les consignes, qui s'impriment.
- **Entretien** (menu ☰) est le carnet des appareils : dégivrage, nettoyage, visite, azote liquide, température, panne. Choisissez un rythme (« chaque semaine », « chaque année »…) : le délai se compte depuis la dernière ligne notée, et l'accueil prévient à temps. Une panne reste signalée tant que vous ne notez pas la réparation. Le niveau d'azote et la température dessinent une courbe. **Feuille à afficher** imprime le carnet avec des lignes vides, à scotcher sur l'appareil. Sur téléphone, le bouton est au bas de la liste des boîtes.
- Dans Configuration › Gabarits, **Exporter** crée un petit fichier JSON pour un appareil vide, un rack ou une boîte ; **Importer** montre les créations et les modèles réutilisés avant confirmation. L'appareil exporté ne contient ni tags, ni pièce, ni données d'inventaire ou de maintenance ; les gabarits dont il dépend sont inclus.
- Dans Configuration › Formats de boîtes, vous pouvez créer un gabarit bilingue ou copier et modifier un modèle sans boîte en service. Les modifications d'un format déjà utilisé sont bloquées ; copiez-le pour créer une variante.

### Revenir en arrière

- Les boutons **Annuler** et **Rétablir**, ou les raccourcis `Ctrl/Cmd+Z`, `Ctrl/Cmd+Y` et `Ctrl/Cmd+Maj+Z`, reviennent sur les écritures de la session en cours. Chaque annulation est enregistrée dans le journal ; la pile est réinitialisée quand le logiciel est fermé.
- **☰ › Historique** raconte ce qui a changé, du plus récent au plus ancien : qui, quand, quoi, où. Filtrez par geste ou par personne, ou cherchez une boîte. Le menu ⋯ d'une ligne ouvre l'inventaire tel qu'il était juste avant : vous pouvez y reprendre une boîte, un tube ou tout l'inventaire, après un aperçu. Rien n'est effacé : revenir en arrière est aussi noté, et peut s'annuler. Reprendre une boîte remet sa fiche et son adresse ; ses tubes gardent leur état actuel.

### Imprimer, compter, exporter

- **Étiquettes** (menu ☰, fiche d'une boîte ou d'un tube, sélection de tubes) ouvre l'atelier : choisissez les tubes, le format et ce qui est écrit dessus ; la feuille est montrée telle qu'elle sortira. Formats prêts : cryotube 25,4 × 10 mm (planche L4731), microtube 35,6 × 16,9 mm (L4732), tube 38,1 × 21,2 mm (L7651), tube large 45,7 × 21,2 mm (L7636), Falcon ou boîte 63,5 × 38,1 mm (L7160), grande boîte 99,1 × 38,1 mm (L7163). La largeur et la hauteur se changent juste dessous. **Étiquette du bouchon** : sans, avec celle du tube, ou seule ; choisissez son diamètre et ce qu'on y lit (nom, place ou les deux). Sur une planche, le bouchon prend l'étiquette suivante. Imprimez à l'échelle 100 %, sans marges, sur une planche autocollante, sur du papier à découper ou sur une imprimante à étiquettes. Si la planche est déjà entamée, touchez la première place libre. Le code QR se lit avec n'importe quel téléphone : il donne le nom, l'adresse et la date, puis la référence qu'utilise Cryothèque. Pour une imprimante à étiquettes, choisissez sa marque (Brady, Zebra, SATO, Brother, Dymo, Epson ou autre), puis « Imprimer d'ici » ou « Fichier pour son logiciel » : un tableau Excel ou CSV à importer, avec la marche à suivre. Dans ce fichier, la colonne « Code QR » est un texte : placez-la comme code-barres QR, l'imprimante dessinera le code.
- **PDF de consultation** produit un plan imprimable et consultable depuis un téléphone.
- La **vue tableur** permet de modifier plusieurs lignes et de vérifier les changements avant de les enregistrer.
- **☰ › Statistiques** montre le remplissage de chaque appareil, qui occupe la place, ce qui entre et sort chaque mois, et la date à laquelle un appareil sera plein. Cette date utilise les six derniers mois ; elle reste vide quand l'historique est trop court. Le rapport s'exporte en Excel.

### Et aussi

- **☰ › Téléphone** ouvre l'inventaire aux téléphones du labo : voir [Utiliser un téléphone](#utiliser-un-téléphone). Pour un ordinateur qui reste allumé, avec un certificat du service informatique, `cryotheque partager` fait la même chose sans fenêtre : voir [Mode partagé](partage-reseau.md).
- **Un bug, une idée ? Écrivez-moi.** Le bouton du même nom, en haut de l'écran (ou **☰ › Écrire à l'auteur**), envoie un message directement à l'auteur, sans compte à créer. C'est ainsi que Cryothèque s'améliore : deux lignes suffisent. Rien de votre inventaire n'est envoyé.
- Le serveur **MCP** relie un assistant compatible au même inventaire : lancez `cryotheque --dossier "/chemin/vers/inventaire" mcp` et configurez l'assistant comme serveur local `stdio`. Les outils `cryo_chercher`, `cryo_ou`, `cryo_plan`, `cryo_libres`, `cryo_verifier`, `cryo_stats`, `cryo_ranger`, `cryo_deplacer` et `cryo_taguer` sont disponibles. Chaque écriture commence par `appliquer=false` ; relisez l'aperçu, puis confirmez en renvoyant son empreinte avec `appliquer=true`. L'auteur du journal peut être choisi avec `CRYOTHEQUE_AUTEUR`.

Les intitulés et les options visibles peuvent varier selon la version installée et le type d'appareil ou de boîte.

## Contrôler, suivre les stocks, codes-barres

- **Contrôler ce qui est vraiment là** : ☰ › **Contrôle**. Devant l'appareil, ouvrez chaque boîte à l'écran. Tout correspond : **Tout est là**. Sinon, touchez un tube qui manque, ou une place vide qui ne l'est pas. Les manquants sont notés perdus, les tubes trouvés sont ajoutés ou déplacés. Chaque boîte garde la date, la personne et le constat, aussi dans Excel. Choisissez tous les combien de mois revoir une boîte ; la page dit lesquelles sont à voir. Cela marche aussi sur un téléphone : scanner une étiquette ouvre le contrôle de cette boîte.
- **Être prévenu quand il en reste peu** : fiche d'une boîte › **Réglages** › **Prévenir quand elle se vide**, ou ☰ › **Stocks**. Indiquez le nombre de tubes à partir duquel prévenir. L'accueil signale ce qui est à recommander ; ☰ › Stocks donne la liste à copier et le lien du fournisseur.
- **Savoir quoi jeter, et quand** : ☰ › **À éliminer**. Donnez une durée de garde à chaque type d'échantillon (par exemple 10 ans pour les plasmides) ; elle se compte depuis la congélation. Vous pouvez aussi écrire une date **À garder jusqu'au** sur une boîte (**Réglages**) ou un tube : elle passe avant. Un tube « précieux » n'est jamais proposé sans date. La page liste ce qui est dépassé, boîte par boîte, ou ce qui le sera bientôt. Cochez, puis **Garder encore** (6 mois, 1 an…) ou **Éliminer** une fois les échantillons détruits. **Imprimer la liste** donne une feuille à cocher et à signer. L'historique garde la trace de chaque élimination.
- **Faire de la place** : ☰ › **Faire de la place**, ou clic droit sur un appareil. La page montre les boîtes vides et propose de réunir les boîtes peu remplies : même appareil, mêmes propriétaires, même risque, et un projet ou un nom en commun. Le chevron montre chaque tube et le plan de la boîte d'arrivée. **Imprimer la feuille**, déplacez les tubes, cochez ce qui est fait, puis **C'est fait : enregistrer**. Chaque lot garde ses tags et forme, dans sa nouvelle boîte, un groupe au nom de l'ancienne. La boîte vidée va à la corbeille ; tout s'annule d'un clic. Une plaque, une boîte prêtée ou suivie par une alerte de stock n'est jamais proposée.
- **Codes-barres du fabricant** (tubes à code 2D, étiquettes préimprimées) : fiche d'un tube › **＋ Code-barres**, puis scannez avec une douchette ou la caméra. Une boîte peut aussi en avoir un (**Plus › Code-barres…**). Le code retrouve l'objet dans la recherche, avec le scanner, et à l'import (colonne « Code-barres »). Un code ne sert qu'une fois.
- **Lire tout un rack d'un coup** : fiche d'une boîte › **Plus › Scan de rack…**. Déposez le fichier de votre lecteur (Micronic, Thermo, Ziath, FluidX… : CSV, texte ou Excel, une ligne par tube, sa position puis son code). Le plan montre ce qui est à sa place, ce qui a bougé, ce qui est nouveau, illisible ou manquant. Rien n'est enregistré avant votre accord. Sans lecteur, scannez les tubes un par un, dans l'ordre des places.

## Mettre le logiciel à jour

Dans **☰ › Mise à jour**, recherchez une version, installez-la puis relancez Cryothèque.
**Mises à jour automatiques** propose trois choix, valables pour toute l'équipe qui partage le dossier :

- **Versions stables** (par défaut) : essayées avant d'être publiées ;
- **Dernières versions** : les nouveautés tout de suite, après les tests automatiques seulement ;
- **Aucune** : vous cherchez et installez vous-même.

Quand vous fermez Cryothèque, elle installe la dernière version : elle vous attend à l'ouverture suivante. La recherche
se fait aussi à l'ouverture, puis une fois par jour. Un point rouge sur le menu signale une version disponible.
L'onglet montre ce qui change dans chaque version, et permet de revenir à la précédente.
GitHub reçoit une demande de téléchargement, sans données du laboratoire.

Les anciennes copies doivent être téléchargées une fois à la main pour obtenir cet onglet.
Une mise à jour refait aussi les lanceurs, les guides et l'allure des fichiers Excel. Quand un Python plus récent est
nécessaire, il est reçu de python.org (Windows) ou de GitHub (Mac, Linux), vérifié, essayé sur votre inventaire, puis posé
à côté de l'ancien, qui reste prêt à servir. En mode partagé, effectuez la mise à jour sur l'ordinateur qui lance Cryothèque.

## Enregistrer sans perdre de données

- Dans **☰ › Sauvegarde**, choisissez un dossier sur un autre disque ou un serveur. Cryothèque y copie l'inventaire et son historique à l'ouverture, toutes les quatre heures et à la fermeture, si quelque chose a changé. **Reprendre…** montre ce que contient une copie, puis remplace l'inventaire et rend son historique. Sur un ordinateur neuf ou après une panne, **Chercher dans un dossier…** retrouve les copies faites ailleurs. Ce réglage est propre à chaque ordinateur.
- Avant une première utilisation, faites une copie complète du dossier d'inventaire.
- **Chaque action est à l'abri tout de suite**, notée à côté de l'inventaire. Les fichiers Excel suivent derrière, en 30 secondes au plus, plusieurs actions à la fois. La barre en bas de l'écran montre ce qui s'enregistre, le temps passé et le temps qu'il reste ; cliquez dessus pour voir la liste ou pour lancer la mise à jour maintenant.
- **Vous pouvez fermer Cryothèque à tout moment.** Une fenêtre montre la fin de l'enregistrement, puis tout se ferme seul. Si l'ordinateur s'éteint avant la fin, l'ouverture suivante termine le travail, sur n'importe quel ordinateur de l'équipe.
- **Un fichier est ouvert dans Excel ?** Vos actions attendent, à l'abri, et la barre devient orange. Fermez le fichier : l'enregistrement reprend tout seul.
- Si un collègue a changé la même place entre-temps, l'action qui ne peut plus se faire n'est pas appliquée : un bandeau vous dit laquelle et pourquoi.
- Une seule personne écrit à la fois ; Cryothèque passe la main toute seule. Attendez que la barre ait disparu avant de modifier les mêmes classeurs dans Excel.
- **Ouverture depuis un serveur** : Cryothèque montre d'abord le dernier état connu, puis le vrai dès qu'il est lu, en quelques secondes. Pour cela, une copie de ce qui s'affiche reste sur votre ordinateur, dans le dossier caché `.cryotheque/vues` de votre session. Elle s'efface après 60 jours sans ouvrir l'inventaire.
- **Un dossier par pièce, un Excel par appareil.** Dans le dossier de l'équipe, chaque pièce a son dossier, et chaque appareil son fichier : `B414/FIFI.xlsx`. À côté, `Cryothèque.xlsx` sert à trouver. Le dossier « Cryothèque (logiciel) » contient de quoi ouvrir l'application, et un dossier `logiciel` pour tout ce qui lui est propre (guides, `inventaire/Détails.xlsx`, `inventaire/Configuration.xlsx`, historique) : n'y déplacez rien. Déplacez ou sauvegardez toujours le dossier complet.
- **Trouver sans le logiciel** : ouvrez `Cryothèque.xlsx` et tapez un ou plusieurs mots dans la case jaune (contenu, personne, tag, pièce…). Les boîtes et les tubes trouvés s'affichent dessous ; un clic ouvre le bon fichier sur la bonne case. L'onglet **Pièces** montre chaque appareil de face, **Appareils** donne la place libre, **Toutes les boîtes** et **Tous les tubes** se filtrent. Ce fichier est recalculé par le logiciel : rien ne s'y écrit, sauf la recherche.
- **Écrire sans le logiciel** : ouvrez le fichier de l'appareil. Le plan montre les boîtes à leur place réelle, étage par étage. Écrivez le nom d'une boîte dans une case vide, ou ses tags juste dessous. Les boîtes dont les tubes sont notés ont leur grille dans les onglets **Tubes…** ; un clic sur le remplissage d'une boîte y mène.
- **Rien ne se casse par erreur** : seules les cases prévues s'écrivent, le reste est verrouillé. La clé est `cryotheque` : ce n'est pas un secret, elle évite les fausses manœuvres. Un fichier renommé ou déplacé est retrouvé et remis à sa place à l'enregistrement suivant. Un fichier supprimé ou abîmé est refait d'après la dernière version enregistrée, et l'original abîmé est gardé dans les sauvegardes.
- **À plusieurs** : un fichier ouvert dans Excel n'empêche de modifier que cet appareil. Les autres restent modifiables.
- **Changer la pièce ou le nom d'un appareil** dans le logiciel déplace ou renomme son fichier.
- **Venir d'une version précédente** : à la première ouverture, un inventaire dont tous les plans sont dans un seul `Cryothèque.xlsx` (ou `Plans.xlsx`) est rangé par pièce, sans changer aucune valeur. Les anciens classeurs restent entiers dans `historique/sauvegardes`. Une colonne ou un onglet que vous aviez ajouté est noté dans **À vérifier**.
- Dans un plan, les tiroirs vides sont dessinés plus fins. Dans `Détails.xlsx`, onglet Tubes, les colonnes sans aucune donnée sont repliées ; le bouton **+** au-dessus des colonnes les rouvre.
- **Cuves d'azote** : chaque canister a son onglet « Tubes … », dans le fichier de la cuve, après son plan, où chaque boîte est dessinée en grille comme dans les anciens classeurs « Azote storage » : une case = un tube, avec son nom puis la ligne de détails (passage, date, cellules, initiales). On peut écrire un nouveau tube dans une case vide ou corriger le nom d'un tube (première ligne) : le logiciel les reprend à la prochaine écriture. Vider une case ne sort pas le tube : le logiciel le signale ; pour sortir ou déplacer un tube, passer par le logiciel.
- Dans un plan, on peut réécrire le titre d'un étage (« Étage 3 — Anticorps », ou simplement « Anticorps ») et l'en-tête d'un rack (« Rack de Florent ») : le logiciel renomme l'étage ou le rack et reporte le nom partout.
- **Modifier un appareil** : « Modifier cet appareil » ouvre sa fiche (le bouton « ← Retour » ramène au plan). « Rouvrir l'assistant » permet de changer après coup le type (par exemple étagère → frigo), les étages, les racks et les dimensions ; les boîtes gardent leur adresse. Si l'une d'elles n'avait plus de place, l'assistant la signale et propose de la ranger automatiquement dans la première place libre du même appareil (case à cocher à l'étape « Vérifier ») ; s'il n'y a pas assez de places libres, rien ne change.
- **Mesures et noms** : dans l'assistant 3D, cliquez une mesure grise (✎) pour la taper, ou une pièce pour la nommer. En vue 3D, le ✎ du fil d'Ariane renomme l'étage, le rack, le tiroir ou le canister ouvert.
- **Affiche pour la porte** (qui prévenir, quoi sauver en cas de panne) : vue 2D de l'appareil, ou menu ☰ de la vue 3D.
- Chaque étage peut porter un nom (« Anticorps », « Haut »…) : dans la fiche de l'appareil, en cliquant sur l'étiquette numérotée (avec un crayon) de la vue 3D, ou dans le titre de l'étage du plan Excel, ou dans `Configuration.xlsx` › Structure, colonne « Nom (étage) ». Un étage, un rack ou un tiroir vide se retire avec 🗑 ; s'il contient des boîtes, le logiciel demande de le vider d'abord.
- Avant chaque écriture, Cryothèque sauvegarde les classeurs qu'elle va modifier. Par défaut, toutes les sauvegardes de 30 jours sont gardées, puis la plus récente de chaque semaine pendant 52 semaines, puis une par mois. Vous pouvez ajuster ces deux durées dans `Configuration.xlsx` › `Inventaire` ; `historique/rotations.csv` indique quelles anciennes sauvegardes ont été retirées.
- Une action d'écriture affiche d'abord un aperçu. Vérifiez le contenu et l'emplacement avant de confirmer.
- Si la connexion au serveur local tombe après votre confirmation, la demande reste sur cet ordinateur et est réessayée avec le même identifiant pour éviter un doublon. Si la coupure arrive avant l'aperçu, Cryothèque prépare un nouvel aperçu au retour du serveur et attend votre confirmation. Si les classeurs ont changé entre-temps, la demande n'est pas appliquée ; vérifiez l'aperçu avant de la reprendre. Le jeton de session n'est pas stocké dans la demande.
- La file hors ligne, les préférences d'affichage et la salle mémorisée sont isolées par inventaire et par contexte utilisateur. Après une reconnexion au même contexte, une écriture confirmée n'est reprise que si son aperçu correspond encore aux classeurs actuels ; sinon elle reste à revoir. En mode partagé, une nouvelle connexion crée un contexte distinct et ne reprend pas la file de la session précédente.
- Si l'interface signale un conflit avec une modification Excel, ne choisissez pas seule une version : comparez les deux changements avec la personne responsable de l'inventaire.
- Les appareils vides, boîtes, étages, racks et tiroirs vides retirés vont dans la corbeille avec leur structure enfant. Vous pouvez les restaurer ; si l'adresse d'origine a été reprise, Cryothèque propose une place libre et demande confirmation. Une boîte entraîne aussi la suppression définitive de ses tubes uniquement si vous choisissez cette action.
- **Supprimer définitivement** est irréversible mais reste inscrit au journal. **Vider la corbeille** demande deux confirmations. Un appareil vide va à la corbeille avec sa structure et peut être restauré.
- Ne supprimez pas manuellement les fichiers de l'historique ou les fichiers techniques.

## Relier Labguru

Dans **☰ › Labguru**, indiquez l'adresse de votre Labguru et collez le jeton d'accès de votre profil. Le jeton reste sur votre ordinateur, jamais dans le dossier partagé.

### Une boîte, deux endroits

Une boîte **reliée** existe dans Cryothèque et dans Labguru. Ouvrez-la, puis cliquez sur **Labguru** dans sa fiche :

- **Elle n'est pas encore dans Labguru** : Cryothèque l'y crée avec ses tubes à la même place. Vous pouvez choisir le lieu Labguru et la fiche sous laquelle ranger les tubes.
- **Elle y est déjà** : choisissez-la dans la liste. Cryothèque compare les deux avant d'écrire.
- **Elle est déjà reliée** : vous voyez seulement ce qui diffère.

Sur chaque ligne, la flèche dit où écrire : vers Labguru ou vers ici. Cliquez dessus pour changer de sens ou ne rien faire. Ce qui n'a changé que d'un côté est déjà choisi. Un tube disparu, ou changé des deux côtés, attend toujours votre décision.

La page **☰ › Labguru** liste les boîtes reliées et leur état. **Tout synchroniser** fait les cas simples de toutes les boîtes ; le reste attend. Une boîte importée de Labguru est reliée dès l'import.

Passent d'un côté à l'autre : le nom de la boîte, le nom des tubes, leur place, leur quantité, les tubes ajoutés et les tubes épuisés. Dans Labguru, un tube épuisé est marqué « consommé ». Cryothèque ne supprime jamais rien dans Labguru.

### Noter dans une expérience

Choisissez des tubes dans une boîte, puis **Noter dans Labguru** et l'expérience. Le texte s'affiche avant d'être ajouté. L'ajout est définitif.

## Utiliser un téléphone

Cryothèque s'ouvre dans le navigateur du téléphone (Safari, Chrome, Firefox…). Il n'y a aucune application à installer. Il y a deux façons de s'en servir, dans **☰ › Téléphone** :

- **sans réseau** : le téléphone emporte une copie et rapporte vos mouvements ;
- **en direct** : le téléphone et l'ordinateur sont sur le même réseau.

Au téléphone aussi, tout se déplace : gardez le doigt appuyé sur un appareil, un rack, un tiroir, une pile, une boîte ou un tube, puis glissez. La flèche en haut à droite annule.

### Au congélateur, sans réseau

**Une seule fois**, avec du réseau : scannez le code affiché sur l'ordinateur. Le téléphone garde le programme (environ 10 Mo) et la clé de votre inventaire. Attendez les deux coches vertes.

**Avant de partir** : cliquez sur **Préparer la copie**, envoyez-vous le fichier (mail ou messagerie), enregistrez-le sur le téléphone, puis touchez **Ouvrir le fichier de tournée**.

**Devant les congélateurs** : sortez, rangez, déplacez, notez, sans aucun réseau. Chaque geste est gardé dans le téléphone, même si la page se ferme.

**Au retour** : touchez **Rapporter**, envoyez-vous le petit fichier, puis cliquez sur **Ouvrir le retour** sur l'ordinateur. Vous pouvez aussi coller son texte. Chaque mouvement est montré avant d'être enregistré, au nom de la personne qui l'a fait.

- Si un tube a changé sur l'ordinateur pendant votre absence, la ligne dit « À décider » : cochez-la pour refaire le mouvement quand même.
- Envoyer deux fois la même tournée ne compte rien en double.
- Les fichiers sont chiffrés. Seuls votre ordinateur et les téléphones qui ont scanné le code peuvent les lire. Toute personne qui a le code peut donc les ouvrir : ne le publiez pas.
- Rapportez la tournée dans la semaine : Safari peut effacer les données d'un site qui n'a pas été ouvert depuis sept jours.
- Gardez toujours la même façon d'ouvrir la page : sur iPhone, une icône posée sur l'écran d'accueil ne partage pas ses données avec Safari.
- Importer un fichier, synchroniser Labguru et restaurer une sauvegarde se font sur l'ordinateur.

### En direct, sur le même réseau

1. Sur l'ordinateur, ouvrez **☰ › Téléphone**, puis **Autoriser les téléphones**.
2. Scannez le code affiché avec l'appareil photo du téléphone, puis ouvrez le lien.
3. Le premier jour, le téléphone affiche un avertissement : le certificat vient de votre ordinateur, pas d'un organisme. Choisissez de continuer.
4. Écrivez votre nom. Il signe vos actions dans l'historique.

Les pages sont en bas de l'écran, autour du bouton **Scanner** :

- **Appareils** : vos boîtes récentes, puis chaque appareil, en 3D ou en liste par étage ;
- **Sortis** : tout ce qui attend d'être remis, boîte par boîte ;
- **Scanner** : ouvrir une étiquette, ou sortir et remettre des tubes à la chaîne ;
- **Ajouter** : ranger un nouveau tube ;
- **Plus** : étiquettes, langue, thème, et la version complète.

Dans une boîte, chaque tube est un carré de la couleur de son bouchon. Pour en prendre plusieurs, touchez **Choisir** ou gardez le doigt sur un tube ; le nom d'une ligne ou d'une colonne la prend en entier. Chaque sortie peut être annulée aussitôt.

- Ordinateur câblé, eduroam ou Wi-Fi d'invités : le téléphone ne voit en général pas l'ordinateur. Partez plutôt [sans réseau](#au-congélateur-sans-réseau).
- L'accès dure tant que Cryothèque reste ouverte sur l'ordinateur, ou jusqu'à **Fermer l'accès**. Le code change à chaque ouverture.
- L'échange est chiffré et seules les adresses du réseau privé sont acceptées.

### Sans ordinateur ouvert

Depuis l'application Fichiers ou le partage de l'équipe, ouvrez `Plans (consultation).pdf` : chaque appareil y est dessiné sur une page, aux couleurs des propriétaires. Les boîtes et les tubes sont listés de A à Z ; touchez une lettre pour y aller, une ligne pour voir la boîte sur le plan. Le téléphone consulte le dossier partagé ; il ne lance pas le programme de bureau.

## Si le lanceur ne s'ouvre pas

- Vérifiez que le dossier a été entièrement copié et que `Détails.xlsx`, `Configuration.xlsx` et les dossiers des pièces sont présents.
- Sur macOS ou Windows, suivez les consignes de sécurité de votre établissement avant d'autoriser un logiciel téléchargé.
- Si aucun exécutable autonome n'est fourni, le lanceur de secours a besoin de Python 3.9 ou plus récent. Demandez à l'équipe informatique avant d'installer un logiciel.
- Si la page affiche une erreur, fermez la fenêtre, attendez quelques secondes puis relancez le programme. Ne lancez pas une seconde copie si le premier programme est toujours ouvert.
- Pour les erreurs de classeur, de conflit ou de verrou, notez le message affiché et contactez la personne qui gère l'inventaire. Ne modifiez pas les fichiers techniques à la main.

## Pour les assistants IA

Les commandes destinées aux assistants, les options d'aperçu et les règles de signature sont décrites dans `LIRE_MOI_IA.md`. Les assistants ne doivent jamais modifier directement les classeurs.
