"""Fabrique les téléchargements : un par système, et un seul dossier pour toute une équipe (All-systems).

Chacun contient le programme, son Python et le labo fictif.

    .venv/bin/python -m outils.paquets DOSSIER

Les Python portables viennent de python.org (Windows) et de python-build-standalone (Mac, Linux) ;
chacun est comparé à son empreinte avant usage. GitHub lance cette commande à chaque mise à jour.
"""
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from outils import construire as distribution
from outils.site_demo import inventaire
from programme import mise_a_jour as maj

VERSION, EDITION = "3.14.11", "20261215"
WINDOWS = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embeddable-"
AUTRES = f"https://github.com/astral-sh/python-build-standalone/releases/download/{EDITION}/cpython-{VERSION}%2B{EDITION}-"
FIN = "-install_only_stripped.tar.gz"
# système → [(adresse, nom local attendu par construire.py, empreinte SHA-256)]
PYTHONS = {
    "Mac": [
        (AUTRES + "aarch64-apple-darwin" + FIN, "aarch64-apple-darwin" + FIN,
         "31560ea435133f1f81691492e56a84471e618ce242a835eb87e24c79c57c993c"),
        (AUTRES + "x86_64-apple-darwin" + FIN, "x86_64-apple-darwin" + FIN,
         "9e108fdb39f20ebcd1e618c3ece8d34e9b98731429e5f81729c867e94604b191")],
    "Windows": [
        (WINDOWS + "amd64.zip", "embed-amd64.zip", "516a66eb4ac3e0ae7d3ec16ae637f7857b4e7e50bfd7655a66a3c483cfbc8c47"),
        (WINDOWS + "arm64.zip", "embed-arm64.zip", "1ee103a939207ca6a08889709bdb9b671cad97e15b41a67100794fcdac8cf915")],
    "Linux": [
        (AUTRES + "x86_64-unknown-linux-gnu" + FIN, "x86_64-unknown-linux-gnu" + FIN,
         "af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19")],
}
LANCEURS = {"Mac": "Cryothèque.app", "Windows": "Cryothèque (Windows).vbs", "Linux": "Cryothèque (Linux).desktop"}
TOUS = "All-systems"   # un seul dossier à partager : chacun ouvre le lanceur de son ordinateur


def recuperer(systeme, vers):
    vers.mkdir(parents=True)
    for adresse, nom, empreinte in PYTHONS[systeme]:
        with urllib.request.urlopen(adresse, timeout=120) as reponse:
            octets = reponse.read()
        if hashlib.sha256(octets).hexdigest() != empreinte:
            raise SystemExit(f"Empreinte inattendue : {adresse}")
        (vers / nom).write_bytes(octets)
    return vers


def archiver(dossier, cible):
    """Fichiers seulement : Python marque mal les accents des entrées de dossier, et le Mac en crée alors deux."""
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dossier.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(dossier.parent))
    return cible


def paquet(systeme, labo, pythons, vers):
    """Cryotheque-<système>.zip : un dossier « Cryotheque » prêt à ouvrir, avec les seuls lanceurs utiles."""
    with tempfile.TemporaryDirectory() as provisoire:
        logiciel = distribution.construire(labo, Path(provisoire) / "Cryotheque", pythons=pythons)
        for autre, lanceur in LANCEURS.items():
            if systeme not in (autre, TOUS):
                chemin = logiciel / lanceur
                shutil.rmtree(chemin) if chemin.is_dir() else chemin.unlink()
        return archiver(Path(provisoire) / "Cryotheque", Path(vers) / f"Cryotheque-{systeme}.zip")


def mise_a_jour(vers):
    """Le programme seul et sa fiche : ce que lit l'onglet « Mise à jour » des installations existantes."""
    pyz = distribution.construire_pyz(Path(vers) / maj.PROGRAMME)
    octets = pyz.read_bytes()
    fiche = dict(format=1, **maj.edition(pyz), taille=len(octets), sha256=hashlib.sha256(octets).hexdigest(),
                 nouveautes=maj.nouveautes(pyz)[:5])
    (Path(vers) / maj.FICHE).write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return pyz


def main(vers):
    vers = Path(vers).resolve()
    vers.mkdir(parents=True, exist_ok=True)
    print(mise_a_jour(vers), flush=True)
    with tempfile.TemporaryDirectory() as provisoire:
        labo = inventaire.creer(Path(provisoire) / "labo")
        tous = Path(provisoire) / TOUS
        for systeme in PYTHONS:
            pythons = recuperer(systeme, Path(provisoire) / systeme)
            print(paquet(systeme, labo, pythons, vers), flush=True)
            shutil.copytree(pythons, tous, dirs_exist_ok=True)
        print(paquet(TOUS, labo, tous, vers), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
