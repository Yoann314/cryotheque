# Mode partagé sur le réseau local

Pour ouvrir l'inventaire à quelques téléphones pendant que Cryothèque est ouverte, utilisez plutôt **☰ › Téléphone** : même protection, sans terminal ni certificat à fournir (voir le [guide](GUIDE.md#utiliser-un-téléphone)). Cette page décrit le mode permanent, pour un ordinateur qui reste allumé.

## Démarrage

Le mode réseau est explicite et ne modifie pas le comportement de `cryotheque ouvrir` :

```sh
cryotheque --dossier /chemin/vers/Cryothèque partager --port 8765 \
  --certificat serveur.pem --cle-privee serveur-cle.pem
```

La console affiche les adresses disponibles et un code d'accès aléatoire valable pour ce processus. Chaque navigateur saisit ce code et un nom d'auteur déclaré. Le serveur reste actif jusqu'à `Ctrl+C`. Les sessions expirent après huit heures d'inactivité ; déconnexion et redémarrage invalident les cookies et les jetons en mémoire.

Le mode partagé exige HTTPS. Transmettez un certificat et sa clé privée :

```sh
cryotheque --dossier /chemin/vers/Cryothèque partager --port 8765 \
  --certificat serveur.pem --cle-privee serveur-cle.pem
```

Les navigateurs doivent faire confiance au certificat. La caméra des téléphones exige un contexte sécurisé ; utiliser HTTPS pour scanner depuis une adresse réseau.

## Chemin d'une écriture

```mermaid
flowchart LR
  B[Browser] --> N[Private network address check]
  N --> C[Session cookie and per-session token]
  C --> O[Same-origin API request]
  O --> S[Serialized server request]
  S --> A[Preview and source signature]
  A --> L[Existing Cryotheque.verrou]
  L --> P[Backups, workbook publish, journal]
```

Chaque session a son propre nom d'auteur et sa propre pile Annuler/Rétablir. Les requêtes d'un même serveur sont traitées une à la fois ; le verrou du dossier protège aussi contre un autre processus Cryothèque. Les aperçus et empreintes existants évitent d'appliquer une écriture à une source qui a changé entre-temps. Les clients ne lisent pas directement les fichiers : le poste hôte reste le seul à ouvrir les classeurs.

## Limites de sécurité

- Le mode partage est accessible seulement sur une adresse cliente privée, de boucle locale ou de lien local. Le mode normal écoute toujours sur `127.0.0.1`.
- Le code d'accès et les sessions sont gardés en mémoire ; aucun compte ni secret n'est inscrit dans les classeurs ou un fichier de configuration.
- Le nom présenté au journal est déclaré par la personne connectée et n'est pas une identité vérifiée. Le code est partagé entre les personnes présentes.
- Le mode partagé refuse de démarrer sans certificat TLS valide pour le serveur. Renouvelez le certificat avant son expiration et ne redirigez pas le port vers Internet. Déconnectez les sessions ou utilisez Ctrl+C pour fermer le service.
- Il n'y a pas de rôles ni d'autorisations par utilisateur. Chaque session autorisée peut utiliser les mêmes opérations que l'interface locale.

Une future diffusion au public, une authentification individuelle, des rôles et les mises à jour en temps réel nécessitent des décisions explicites et une revue de sécurité distincte.
