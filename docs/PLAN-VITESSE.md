# Plan : Cryothèque rapide sur le serveur

Écrit le 26/12/2026. **Rien de ce plan n'est codé** : il attend l'accord de Yoann.

## En bref

- L'écran est déjà fluide. Toute la lenteur vient du nombre de fichiers écrits sur le serveur à chaque geste.
- Un enregistrement mesuré sur le vrai serveur prend **11,3 s** et fait 171 demandes au serveur, presque toutes l'une après l'autre. Le calcul lui-même prend 1,1 s.
- Ajouter une ligne à un fichier **gardé ouvert** prend **0,18 s**, écriture garantie sur le disque comprise.
- **Idée centrale** : noter chaque geste dans un journal ouvert (0,2 s, le geste est à l'abri), puis mettre les classeurs Excel à jour derrière, plusieurs gestes à la fois.

La version 0.5.2 ferme déjà la fenêtre dès que le geste est accepté. L'enregistrement complet, lui, dure toujours autant. Ce plan le raccourcit.

## Ce qui a été mesuré (26/12/2026, serveur de l'équipe)

| Geste élémentaire | Durée médiane |
| --- | --- |
| Ajouter 2 Ko à un fichier gardé ouvert, garanti sur le disque | **182 ms** |
| Réécrire 30 Ko dans un fichier gardé ouvert | 330 ms |
| Lire un fichier de 30 Ko | 241 ms |
| Supprimer un fichier | 279 ms |
| Créer un dossier | 441 ms |
| Remplacer un fichier par un autre | 582 ms |
| Créer un petit fichier | 580 à 730 ms |
| Écrire 30 Ko à côté puis remplacer | 1 020 ms |
| Écrire 12 fichiers en même temps | 4 350 ms (le serveur les traite presque un par un) |

Peu de mesures par ligne (3 à 8), un seul jour, depuis un seul ordinateur : à refaire avant de coder.

Où passent les 11,3 s d'un renommage de boîte :

| Étape | Durée environ |
| --- | --- |
| Poser le verrou, regarder les dossiers | 1,3 s |
| Créer les dossiers de sauvegarde et de préparation | 1,8 s |
| Écrire 7 fichiers (sauvegardes, classeurs, copie de contrôle) | 3,1 s |
| Relire pour contrôler | 0,4 s |
| Écrire la fiche de reprise après panne | 1,4 s |
| Mettre les classeurs en place | 0,9 s |
| Écrire la référence, le reçu et le journal | 1,7 s |
| Nettoyer, rendre le verrou, tout revérifier | 1,2 s |

Autres lenteurs : le premier enregistrement d'une session a pris 22 s, avec 96 petits fichiers de journal relus ; l'ouverture, 4 s ; le PDF et la page d'entrée s'écrivent parfois en même temps qu'un geste et le ralentissent ; pendant un enregistrement, toute lecture attend sa fin.

À l'écran (inventaire d'essai de 122 boîtes et 2 071 tubes) : 8,3 ms par image, soit 120 images par seconde ; changer d'appareil, moins de 20 ms ; ouvrir une boîte, 123 ms ; redessiner une boîte ouverte, 59 ms.

## Étape 1 : enlever les attentes inutiles

Petits changements indépendants. Aucun fichier ne change de forme.

1. **Lire sans attendre.** État, recherche, calculs et battement répondent depuis la mémoire pendant une écriture (`serveur.py`, `_api` et `un_a_la_fois`). Le verrou interne ne protège plus que l'écriture.
2. **Relire le journal à l'ouverture**, en arrière-plan, et le réunir dès 40 petits fichiers au lieu de 150 (`stockage.regrouper_journal`). Le premier enregistrement rejoint les suivants.
3. **PDF et page d'entrée après le calme** : 30 s sans geste, au lieu de 3 et 4 s, et jamais pendant une écriture.
4. **Garder le verrou entre deux gestes** : il est rendu après 20 s sans geste, ou dès qu'un collègue le demande.

Gain attendu : premier enregistrement de 22 à environ 11 s ; suivants de 11 à environ 9 s ; plus aucune lecture bloquée.

## Étape 2 : le journal des gestes, le grand gain

À chaque geste :

1. L'aperçu est calculé en mémoire, comme aujourd'hui (environ 0,1 s).
2. Une ligne est ajoutée à `historique/gestes/<poste>.jsonl`, gardé ouvert : le geste, ses paramètres, son auteur, l'heure, la révision de départ et l'effet attendu (environ 0,2 s).
3. L'écran affiche « Enregistré » : le geste survit à une panne.
4. Après 5 s de calme, ou au plus tard toutes les 30 s, tous les gestes en attente partent dans **une seule** écriture des classeurs. Dix rangements coûtent alors une écriture au lieu de dix.

| | Aujourd'hui | Après l'étape 2 (estimation) |
| --- | --- | --- |
| Un geste à l'abri sur le serveur | 11 s | 0,3 à 0,5 s |
| Dix gestes de suite | près de 2 min | 3 à 5 s, puis une écriture derrière |

Ce qui doit rester vrai :

- **Panne ou ordinateur fermé** : au démarrage suivant, sur n'importe quel poste, les gestes notés mais absents des classeurs sont rejoués par le même code. Chaque geste a un numéro : jamais deux fois. Si l'effet obtenu n'est pas celui attendu, il est montré à la personne au lieu d'être appliqué.
- **Ligne coupée en plein milieu** : chaque ligne porte sa somme de contrôle ; une ligne incomplète est ignorée et le geste n'a jamais été annoncé enregistré.
- **Deux personnes à la fois** : tant que des gestes attendent, le poste garde le verrou. Un collègue qui veut écrire dépose une demande ; le premier poste vide son journal et passe la main. Ses propres gestes attendent, affichés « En attente de la main ».
- **Collègues qui regardent** : chaque poste lit aussi les journaux des autres, donc voit un geste avant que l'Excel change.
- **Excel ouvert directement** : le classeur peut avoir jusqu'à 30 s de retard. Une modification faite dans Excel entre-temps est détectée comme aujourd'hui, avant toute écriture.
- **Poste resté sur une ancienne version** : le verrou l'empêche d'écrire par-dessus.
- **Fermer le logiciel** : il écrit d'abord tout ce qui attend, avec un message.
- **Annuler** : un geste encore en attente s'annule dans le journal, sans toucher aux classeurs.

Fichiers concernés : `enchainement.py` (la file existe déjà), `stockage.py`, `application._derouler` (qui sait déjà empiler des gestes pour l'aperçu), `reprise` au démarrage, `app.js` pour le témoin.

## Étape 3 : moins de fichiers par écriture

L'écriture se fait alors derrière, mais plus courte elle passe plus vite la main à un collègue.

1. **Une sauvegarde = un seul fichier**, au lieu d'un dossier et de trois ou quatre fichiers.
2. **La copie de contrôle devient la sauvegarde suivante** par simple changement de nom, au lieu d'être réécrite.
3. **La fiche de reprise contient déjà** la référence, le reçu et le journal : la garder une fois l'écriture finie, au lieu d'écrire trois fichiers de plus.
4. **Dossier de préparation permanent**, au lieu de deux créations et deux suppressions.

Gain attendu : 11 s à environ 4 ou 5 s par écriture. L'historique et « Restaurer » doivent continuer à lire les anciennes sauvegardes.

## Étape 4 : l'ouverture et l'écran

1. Afficher aussitôt le dernier état connu, gardé sur l'ordinateur, en lecture seule, puis le mettre à jour. Attendu : moins de 1 s au lieu de 4 s. À ne faire que si le dossier de l'équipe l'accepte : une copie locale de l'inventaire reste sur le poste.
2. Boîte ouverte : ne redessiner que les lignes changées du tableau (59 ms à moins de 15 ms).
3. Mesurer sur un ordinateur du laboratoire plus ancien : les chiffres de fluidité viennent d'un Mac récent.

## Ce qui est écarté

| Piste | Pourquoi |
| --- | --- |
| Base SQLite posée sur le dossier partagé | Ses verrous ne sont pas fiables sur un partage réseau : risque de base abîmée |
| Tout garder sur l'ordinateur et synchroniser plus tard | Deux personnes rangeraient à la même place sans le savoir |
| Un ordinateur du laboratoire comme serveur | Le plus rapide, mais il doit rester allumé et le service informatique doit l'accepter. À garder pour plus tard |
| Écrire plus de fichiers en même temps | Mesuré : le serveur les traite presque un par un |

## Comment vérifier chaque étape

1. **Compter** : `test_dossier_partage_lent.py` limite déjà le nombre de demandes ; baisser cette limite à chaque étape.
2. **Simuler** : le même programme avec les délais mesurés ci-dessus, sans toucher au serveur.
3. **Couper partout** : arrêter le programme après chaque écriture de fichier, redémarrer, vérifier qu'aucun geste annoncé n'est perdu ni fait deux fois.
4. **À deux** : deux programmes qui rangent en même temps, 200 gestes, même résultat que dans l'ordre.
5. **Sur le serveur**, dans un dossier d'essai effacé ensuite, avant et après.

## Ordre conseillé

Étape 1, puis étape 2, chacune dans sa version et essayée quelques jours sur une copie avant l'inventaire réel. L'étape 3 ensuite, selon ce qui reste gênant. L'étape 4 à part.

**À décider par Yoann** : accepter que les fichiers Excel aient jusqu'à 30 s de retard sur le logiciel. Sans cet accord, l'étape 2 n'est pas possible ; les étapes 1 et 3 le restent, pour environ 4 à 5 s par enregistrement.
