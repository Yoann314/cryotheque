# Sauvegarde indépendante

L’export d’archive contient les trois classeurs. Pour conserver aussi le journal, les références et les sauvegardes précédentes, utilisez la sauvegarde complète. Les photos intégrées aux classeurs sont incluses. Les reçus de session sont exclus.

La commande `restaurer-copie` accepte aussi l’archive des trois classeurs, y compris au-delà de la limite d’import web de 25 Mo. Cet export ne contient pas l’historique.

Fermez Excel, synchronisez les saisies en attente, puis choisissez un support distinct du dossier de travail. Exemple dans un terminal

```sh
cryotheque -d DOSSIER_TRAVAIL sauvegarder-complet --vers SUPPORT/2026-12-16.zip
cryotheque restaurer-copie --fichier SUPPORT/2026-12-16.zip --vers DOSSIER_NEUF
```

Le dossier restauré garde l’identité de l’inventaire. Gardez une seule copie active. Vérifiez les positions, prêts et journal sur la copie avant toute remise en service. Les empreintes détectent une archive endommagée, sans garantir son authenticité.

Le laboratoire désigne un responsable et fixe la fréquence et le délai de reprise. Une sauvegarde quotidienne et une copie après une modification importante constituent un point de départ. Conservez plusieurs générations sur un support protégé avec accès limité. Contrôlez régulièrement l’espace disponible et la taille des archives, notamment après ajout de photos. Testez périodiquement une restauration sur un dossier neuf et notez le délai mesuré. Adaptez la rotation aux règles locales de conservation.

# Independent backup

The archive export contains the three workbooks. A complete backup also includes the journal, references and earlier backups. Embedded photos are included. Session receipts are excluded.

The `restaurer-copie` command also accepts the three-workbook export, including files above the 25 MB web import limit. That export excludes history.

Close Excel and synchronize pending edits. Choose a separate storage device and use the commands above with your own paths. The restored folder retains the inventory identity. Keep only one active copy. Check positions, loans and the journal before returning it to service. Checksums detect corruption and do not establish authenticity.

Assign an owner and agree on backup frequency and recovery time. Daily backups and a backup after major changes are a starting point. Keep multiple generations on protected storage with restricted access. Monitor free space and archive size, especially after adding photos. Periodically restore to a new folder and record the time taken. Follow local retention requirements.
