# Cryothèque · Administration du laboratoire

1. Créez un dossier neuf avec `cryotheque initialiser --vers DOSSIER_NEUF --nom LABO`.
2. Configurez appareils, gabarits et tags dans **Configuration**. Vérifiez les aperçus avant validation.
3. Désignez un responsable des sauvegardes. Fermez Excel et synchronisez les saisies en attente.
4. Sur un support distinct, lancez `cryotheque -d DOSSIER_TRAVAIL sauvegarder-complet --vers SUPPORT/sauvegarde.zip`.
5. Pour vérifier la reprise, lancez `cryotheque restaurer-copie --fichier SUPPORT/sauvegarde.zip --vers DOSSIER_NEUF`. Comparez positions et journal. Gardez une seule copie active.

Le journal décrit les opérations et les auteurs déclarés. Consultez [Sauvegarde indépendante](SAUVEGARDE.md) pour la fréquence et la rotation, et [Incidents](INCIDENTS.md) avant toute réparation.

# Cryothèque · Laboratory administration

1. Create a new folder with `cryotheque initialiser --vers DOSSIER_NEUF --nom LABO`.
2. Configure equipment, templates and tags in **Configuration**. Review previews before confirming.
3. Assign a backup owner. Close Excel and synchronize pending edits.
4. On separate storage, run `cryotheque -d DOSSIER_TRAVAIL sauvegarder-complet --vers SUPPORT/sauvegarde.zip`.
5. Test recovery with `cryotheque restaurer-copie --fichier SUPPORT/sauvegarde.zip --vers DOSSIER_NEUF`. Compare positions and journal entries. Keep only one active copy.

The journal records operations and declared authors. See [Independent backup](SAUVEGARDE.md) for frequency and rotation, and [Incidents](INCIDENTS.md) before repairs.
