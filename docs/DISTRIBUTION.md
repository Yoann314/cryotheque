# Construire la distribution Cryothèque

La construction produit un dossier avec un inventaire vide, un jeu fictif séparé, les guides français et anglais en PDF, les licences des bibliothèques embarquées, le programme `cryotheque.pyz` et, avec `--executable`, un binaire autonome pour l'architecture de construction. Le `.pyz` fonctionne avec Python 3.9 ou plus récent, sans module à installer. Les binaires macOS Intel, Windows et Linux demandent une construction sur leurs systèmes et architectures respectifs.

## Inventaires français et anglais

Depuis la racine du dépôt, exécuter une fois par langue :

```sh
python3 outils/construire.py --inventaire modeles/vide-fr --vers "dist/Cryothèque-fr"
python3 outils/construire.py --inventaire modeles/vide-en --vers "dist/Cryothèque-en"
```

Chaque dossier contient son inventaire vide et ses trois lanceurs. Le mode normal écoute uniquement sur l'ordinateur local.

## Disposition livrée et Python portables (13/12/2026)

Le dossier livré contient la page d'entrée `Cryothèque.xlsx`, un dossier par pièce et `Cryothèque (logiciel)/` (`Cryothèque (software)/` en anglais). Ce dernier ne contient que les trois lanceurs et le dossier `logiciel/` : guides, programme, Python portables, licences, et `logiciel/inventaire/` pour `Détails.xlsx`, `Configuration.xlsx`, l'historique et les plans en PDF. Une installation d'avant est rangée ainsi à l'ouverture (`programme/installation.py`) : les fichiers changent de nom, rien n'est recopié. Un programme d'avant ce rangement ne trouve plus l'inventaire et s'arrête sans rien écrire.

Pour que les postes n'aient rien à installer, `--pythons DOSSIER` embarque dans `logiciel/python/<système>-<architecture>/` un Python portable par système. Le dossier doit contenir les archives `python-3.x.y-embed-amd64.zip` / `-embed-arm64.zip` de python.org, ainsi que les archives `cpython-…-install_only_stripped.tar.gz` de python-build-standalone pour `aarch64-apple-darwin`, `x86_64-apple-darwin`, `x86_64-unknown-linux-gnu` et `aarch64-unknown-linux-gnu`. Les liens symboliques sont remplacés par des copies, et terminfo, Tcl/Tk, pip et les tests sont écartés. Le Python Windows trouve `cryotheque.pyz` grâce à son fichier `._pth`. Les lanceurs utilisent d'abord ce Python portable, puis l'exécutable natif, puis un Python du poste. Le lanceur Windows utilise `pushd`, qui accepte un chemin `\\serveur\partage`.

```sh
.venv/bin/python outils/construire.py --inventaire INVENTAIRE --vers SORTIE --pythons ARCHIVES
```

## Lancement sans terminal (22/12/2026)

`Cryothèque (Mac).app`, `Cryothèque (Windows).vbs` et `Cryothèque (Linux).desktop` sont dans `Cryothèque (logiciel)/`, à côté du seul dossier `logiciel/`. Ils viennent des modèles de `programme/lancement/` et sont écrits par `programme/installation.py`, qui range aussi ceux des installations d'avant. Ils démarrent le programme avec `ouvrir --arret-auto --fenetre` : fenêtre sans barre d'adresse si un navigateur de la famille Chrome ou Edge est présent, onglet du navigateur habituel sinon, erreurs dans une boîte de dialogue. Les anciens lanceurs avec terminal sont dans `logiciel/depannage/`. Les lanceurs Windows et Linux sont vérifiés par les tests sur leur contenu et leurs arguments ; il reste à les essayer sur de vrais postes.

## Exécutable natif

Pour ajouter l'exécutable sans Python, installer PyInstaller dans l'environnement de construction, puis ajouter `--executable` à la commande. PyInstaller fabrique uniquement l'exécutable du système et de l'architecture sur lequel la construction est lancée. Construire séparément sur macOS Apple Silicon, macOS Intel, Windows et Linux avant de rassembler leurs dossiers `logiciel/mac`, `logiciel/windows` et `logiciel/linux`. Les lanceurs préfèrent l'exécutable natif lorsqu'il existe et gardent le `.pyz` comme solution de repli.

La compilation macOS peut demander une copie temporaire du dépôt : un bac à sable peut refuser l'opération `codesign` de PyInstaller dans le chemin du projet. Les binaires obtenus sont signés ad hoc, sans identité de développement de l'équipe. Le dossier `dist/` n'est pas versionné : les distributions sont reconstruites à partir de la version en cours.

## Inventaire de travail et publication

Pour livrer une copie de l'inventaire d'un laboratoire, fournir son dossier complet à `--inventaire`. La sortie doit être neuve ou vide.

La construction locale ne signe pas les exécutables. Documenter l'autorisation du premier lancement pour chaque système ou fournir des binaires signés selon les règles de l'établissement.

## Téléchargements et démonstration sur GitHub

`python -m outils.paquets DOSSIER` fabrique `Cryotheque-Mac.zip`, `Cryotheque-Windows.zip`, `Cryotheque-Linux.zip` et `Cryotheque-All-systems.zip` (les trois lanceurs dans un seul dossier, à partager dans une équipe) : le programme, son Python portable (empreinte vérifiée) et le laboratoire fictif. À chaque envoi sur `main`, `.github/workflows/publier.yml` lance les tests sur les trois systèmes, ouvre chaque paquet sur le sien, puis publie les paquets et la démonstration en ligne. Dans les réglages du dépôt, **Pages › Source** doit valoir **GitHub Actions**.

Deux publications contiennent les quatre paquets, `cryotheque.pyz` et `mise-a-jour.json` : `trial` reçoit chaque envoi qui passe les
tests ; `downloads` (stable, ce que tout le monde télécharge) ne change que si le numéro de version change.

Pour publier une version stable :

1. dans `programme/nouveautes.json`, donner le numéro à l'entrée en préparation (`"version": ""` jusque-là), dans les six langues ;
2. mettre le même numéro dans `programme/__init__.py` ;
3. envoyer sur `main`. Un test refuse un numéro sans nouveautés.
La fiche indique la date du commit, la taille et l'empreinte SHA-256 du programme. Elle est publiée en dernier.
L'onglet de mise à jour vérifie le téléchargement et ouvre l'inventaire à l'essai avant de remplacer
le programme ; il garde la version précédente dans `logiciel/`. Les classeurs restent en place.
Les installations antérieures à cet onglet doivent être téléchargées une fois à la main.
À l'ouverture qui suit une mise à jour, le programme refait lui-même les lanceurs, les guides et l'allure des classeurs
(`programme/installation.py`, `programme/excel.py`). Seul le Python portable demande un nouveau paquet.
