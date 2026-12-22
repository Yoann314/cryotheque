# Objets 3D de Cryothèque

Tous les objets 3D sont rangés ici, séparés de la mise en scène (`interface/vue3d.js`).

| Fichier | Contenu |
|---|---|
| `dimensions.js` | Mesures communes (boîte, place, rack, étage…) |
| `outils.js` | Matières, pavés, étiquettes, textures, clics |
| `styles/actuel.js` | Style graphique actuel (à compléter : couleurs, matières) |
| `objets/*.js` | Un module par famille : tubes, boîte, rack, appareil, froid, cuve d'azote, salle, DASRI, plan d'appareil |
| `catalogue.json` | **Liste officielle** des objets, avec leur statut : fait, à refaire, à faire |
| `apercus.js` | Aperçus des objets existants pour la galerie |
| `exemples.json` | Données fictives de la galerie (produit par `outils/exemples_3d.py`) |
| `vignettes.js` | Vignettes pour les fenêtres d'ajout : moteur partagé, cache et repli fourni par l'appelant |
| `galerie.html`, `galerie.js` | La galerie : `http://localhost:<port>/3d/galerie.html` |

## Ajouter un objet (Claude, Astra ou autre)

1. Écrire le module dans `objets/`, sans dépendre de l'état de la scène.
2. Y exporter `apercus = { "<id>": (exemples) => objetThree }`.
3. Dans `catalogue.json`, passer l'objet en `"statut": "fait"` et indiquer `"module": "objets/<fichier>.js"`.

L'objet apparaît alors dans la galerie, sans autre changement.

Les fenêtres peuvent importer `placerVignette3d(id, repli, options)` : la zone affiche un squelette pendant le rendu et le pictogramme fourni si l'aperçu échoue. `vignette3d(id, options)` renvoie directement une image. Les aperçus utilisent les exemples fictifs, sans ajouter leurs cibles de clic à la scène interactive.

Les plateaux dont la grille est définie dans `Configuration.xlsx › Structure` utilisent ses colonnes et rangées pour répartir les places de gauche à droite puis de l'avant vers le fond. Leur hauteur utile règle l'espacement vertical ; un ancien plateau sans grille garde sa rangée de places. La grille dessinée ne gère pas encore l'encombrement des objets posés (Y12–Y14).

La forme `coffre` réutilise la coque de la galerie sans son contenu fictif : son intérieur est dimensionné sur le plan réel et ses racks sont ceux de l'inventaire. Le couvercle s'ouvre vers le haut ; le rack est d'abord soulevé puis avancé. Le mouvement complet reste à vérifier visuellement.

La forme `combine` dessine deux portes autour du plan réel ; l'assistant rapide crée des racks en bas et des plateaux ouverts en haut. Les portes s'ouvrent ensemble et l'appareil garde une seule température dans Excel.

## Styles

Plus tard, d'autres styles (rétrofuturiste, cartoon, réaliste) pourront remplacer `styles/actuel.js`, sans toucher aux objets.

## À prévoir dans l'interface

Avec toutes les variantes de boîtes, l'ajout se fera en deux étapes :

1. on choisit la famille (« boîte de tubes ») ;
2. un deuxième écran montre les modèles de cette famille, avec leur aperçu 3D, et on en choisit un.

Les aperçus de la galerie pourront servir à ce deuxième écran.

### Objets posés

Le catalogue décrit les règles `peutContenir` et les emprises `encombrement`
en cases. Le serveur et l’interface utilisent le même catalogue. Les variantes
peuvent préciser `modele` et `options` pour réutiliser une forme. Les objets
personnalisés sont enregistrés dans Configuration.xlsx et les objets posés dans
Détails.xlsx. Une plaque propose les positions de ses puits dans sa fiche.
