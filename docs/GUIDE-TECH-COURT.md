# Cryothèque · Contribution technique

1. Travaillez sur une branche dédiée et un inventaire fictif neuf. Ne manipulez jamais les stocks réels.
2. Lisez [Architecture des fichiers](format-fichiers.md) et [Instructions](LIRE_MOI_IA.md).
3. Lancez les tests depuis la racine

   ```sh
   PYTHONPATH="$PWD" .venv/bin/python -P -m unittest discover -s tests -t .
   ```

4. Reproduisez le défaut avec `modeles.generateur.demos.labo_fictif()`. Vérifiez le refus sans écriture et la relecture après correction.
5. Si une correction doit être annulée, créez un commit de réversion avec `git revert ID_DU_COMMIT` sur votre branche. Pour les données, restaurez une sauvegarde dans un dossier neuf.

Les clés techniques identifient les objets. Les libellés sont traduits. Les fichiers Excel restent la source de vérité.

# Cryothèque · Technical contribution

1. Work on a dedicated branch and a new fictitious inventory. Never use real stocks.
2. Read [File format](format-fichiers.md) and [Instructions](LIRE_MOI_IA.md).
3. Run the tests from the root using the command above.
4. Reproduce the issue with `modeles.generateur.demos.labo_fictif()`. Verify that rejection leaves files unchanged and that corrected data reloads.
5. To undo a code change, use `git revert COMMIT_ID` on your branch. Restore data backups to a new folder.

Technical keys identify objects. Labels are translated. Excel workbooks remain the source of truth.
