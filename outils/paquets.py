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
from programme.installation import LANCEURS
from programme.python_portable import ARCHIVES

PREFIXES = {"Mac": "mac-", "Windows": "windows-", "Linux": "linux-"}
TOUS = "All-systems"   # un seul dossier à partager : chacun ouvre le lanceur de son ordinateur


def recuperer(systeme, vers):
    vers.mkdir(parents=True)
    for nom, (adresse, empreinte) in ARCHIVES.items():
        if not nom.startswith(PREFIXES[systeme]):
            continue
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
        distribution.construire(labo, Path(provisoire) / "Cryotheque", pythons=pythons,
                                systemes=tuple(LANCEURS) if systeme == TOUS else (systeme,))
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
        for systeme in PREFIXES:
            pythons = recuperer(systeme, Path(provisoire) / systeme)
            print(paquet(systeme, labo, pythons, vers), flush=True)
            shutil.copytree(pythons, tous, dirs_exist_ok=True)
        print(paquet(TOUS, labo, tous, vers), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
