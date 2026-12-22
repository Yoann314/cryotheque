# Cryothèque · Incidents courants

En cas de doute sur les données, arrêtez les écritures. Fermez Excel, conservez le dossier et les sauvegardes. Demandez au responsable de vérifier la situation sur une copie.

| Symptôme | Action |
| --- | --- |
| Classeur ouvert | Fermez-le dans Excel ou LibreOffice, puis refaites l’aperçu. |
| Dossier désynchronisé | Attendez la fin de la synchronisation. Comparez les copies avec le responsable avant de reprendre. |
| Fichier absent ou ancien format | Vérifiez le dossier choisi. Restaurez une sauvegarde dans un dossier neuf ou demandez une mise à niveau sur copie. |
| Port occupé | Fermez l’autre session Cryothèque si elle vous appartient. Sinon lancez sur un port libre avec `ouvrir --port 8811`. |
| Import rejeté | Corrigez les lignes signalées dans l’aperçu. Conservez le fichier source. |
| Conflit | Comparez la valeur actuelle à votre proposition. Rouvrez la fiche avant de confirmer. |
| Verrou | Identifiez l’auteur affiché et vérifiez que personne n’écrit. Ne reprenez un verrou ancien qu’après accord du responsable. |
| PDF périmé | Vérifiez la révision du plan dans Excel. Attendez la fin de la mise à jour et imprimez de nouveau. |
| Écriture interrompue | Avec le responsable, lancez `cryotheque -d DOSSIER_TRAVAIL reparer` sur une copie conservée. Vérifiez ensuite l’inventaire et le journal. |

Pour signaler un incident, indiquez le système, la version, l’heure, l’action et le message sans noms d’échantillons, chemins personnels, photos ni identifiants. Ne transmettez aucun classeur sans accord du responsable.

# Cryothèque · Common incidents

If data integrity is uncertain, stop writing. Close Excel and retain the folder and backups. Ask the owner to investigate on a copy.

| Symptom | Action |
| --- | --- |
| Workbook open | Close it in Excel or LibreOffice, then preview again. |
| Unsynchronized folder | Wait for synchronization and compare copies with the owner before continuing. |
| Missing file or old format | Check the selected folder. Restore to a new folder or request an upgrade on a copy. |
| Port busy | Close your other Cryothèque session or use a free port with `ouvrir --port 8811`. |
| Rejected import | Correct the flagged rows in the preview and retain the source. |
| Conflict | Compare the current value and your proposal. Reopen the record before confirming. |
| Lock | Check the displayed author and verify that nobody is writing. Ask the owner before reclaiming an old lock. |
| Stale PDF | Check the Excel plan revision. Wait for the update and print again. |
| Interrupted write | With the owner, run `cryotheque -d DOSSIER_TRAVAIL reparer` on a retained copy. Check the inventory and journal afterward. |

Report the system, version, time, action and message. Remove sample names, personal paths, photos and identifiers. Obtain the owner’s approval before sharing workbooks.
