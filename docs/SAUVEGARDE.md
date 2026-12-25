# Sauvegarde indépendante

## Automatique, depuis le logiciel

Ouvrez **☰ › Sauvegarde** et choisissez un dossier sur un autre disque ou un serveur. La copie part à l'ouverture, toutes les quatre heures et à la fermeture, seulement si un classeur a changé. Elle prend les classeurs tels qu'ils sont enregistrés, même ouverts dans Excel. Les archives vont dans un sous-dossier « Cryotheque … » : une par jour pendant 30 jours, puis une par mois pendant un an. Les états d'avant chaque enregistrement sont rangés à côté, dans « historique » : chacun ne part qu'une fois. Gardez ce dossier avec les archives. Les autres fichiers du dossier ne sont jamais touchés.

Si le disque est absent, la copie est retentée tous les quarts d'heure ; un point rouge apparaît dans le menu quand l'échec dure plus de trois jours. Le réglage est propre à chaque ordinateur : une personne de l'équipe suffit.

## Reprendre une copie

Dans **☰ › Sauvegarde**, **Reprendre…** montre ce que contient la copie, puis remplace l'inventaire. Son journal et ses états d'avant reviennent avec elle si elle vient du même inventaire, ou si celui-ci est encore vide. L'état remplacé reste dans l'historique.

Le dossier de l'équipe est perdu, ou l'ordinateur est neuf : installez Cryothèque, ouvrez-la, puis choisissez **Reprendre une sauvegarde** en bas de la première page et désignez le dossier des copies. En ligne de commande : `cryotheque -d DOSSIER reprendre-copie --fichier ARCHIVE.zip --appliquer`.

## Complète, à la main

L’export d’archive contient tous les classeurs, un dossier par pièce. Pour conserver aussi le journal, les références et les sauvegardes précédentes, utilisez la sauvegarde complète. Les photos intégrées aux classeurs sont incluses. Les reçus de session sont exclus.

La commande `restaurer-copie` accepte aussi l’archive des classeurs, y compris au-delà de la limite d’import web de 25 Mo. Cet export ne contient pas l’historique.

Fermez Excel, synchronisez les saisies en attente, puis choisissez un support distinct du dossier de travail. Exemple dans un terminal

```sh
cryotheque -d DOSSIER_TRAVAIL sauvegarder-complet --vers SUPPORT/2026-12-16.zip
cryotheque restaurer-copie --fichier SUPPORT/2026-12-16.zip --vers DOSSIER_NEUF
```

Le dossier restauré garde l’identité de l’inventaire. Gardez une seule copie active. Vérifiez les positions, prêts et journal sur la copie avant toute remise en service. Les empreintes détectent une archive endommagée, sans garantir son authenticité.

Le laboratoire désigne un responsable et fixe la fréquence et le délai de reprise. Une sauvegarde quotidienne et une copie après une modification importante constituent un point de départ. Conservez plusieurs générations sur un support protégé avec accès limité. Contrôlez régulièrement l’espace disponible et la taille des archives, notamment après ajout de photos. Testez périodiquement une restauration sur un dossier neuf et notez le délai mesuré. Adaptez la rotation aux règles locales de conservation.

# Independent backup

## Automatic, from the program

Open **☰ › Backup** and choose a folder on another disk or a server. Copies are made on opening, every four hours and on closing, only if a workbook has changed, even while it is open in Excel. One archive per day is kept for 30 days, then one per month for a year. The states before each save sit next to them, in “historique”: each one is copied only once. Keep that folder with the archives. Other files in the folder are never touched. If the disk is missing, the copy is retried every 15 minutes; a red dot appears in the menu after three days of failure. The setting belongs to each computer: one person in the team is enough.

## Restore a copy

In **☰ › Backup**, **Restore…** shows what the copy contains, then replaces the inventory. Its journal and earlier states come back with it if it comes from the same inventory, or if the current one is still empty. The replaced state stays in the history.

The team folder is lost, or the computer is new: install Cryothèque, open it, then choose **Restore a backup** at the bottom of the first page and point to the folder of the copies. On the command line: `cryotheque -d FOLDER reprendre-copie --fichier ARCHIVE.zip --appliquer`.

## Complete, by hand

The archive export contains all the workbooks, one folder per room. A complete backup also includes the journal, references and earlier backups. Embedded photos are included. Session receipts are excluded.

The `restaurer-copie` command also accepts the three-workbook export, including files above the 25 MB web import limit. That export excludes history.

Close Excel and synchronize pending edits. Choose a separate storage device and use the commands above with your own paths. The restored folder retains the inventory identity. Keep only one active copy. Check positions, loans and the journal before returning it to service. Checksums detect corruption and do not establish authenticity.

Assign an owner and agree on backup frequency and recovery time. Daily backups and a backup after major changes are a starting point. Keep multiple generations on protected storage with restricted access. Monitor free space and archive size, especially after adding photos. Periodically restore to a new folder and record the time taken. Follow local retention requirements.
