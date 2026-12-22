"""Construit le site de démonstration : la vraie interface et le vrai programme, sans serveur.

    .venv/bin/python -m outils.site_demo.construire DOSSIER

Le dossier obtenu se dépose tel quel sur un hébergement de pages statiques (GitHub Pages).
Le visiteur reçoit le laboratoire fictif d'inventaire.py ; ses essais restent dans son navigateur.
"""
import html
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

from outils import construire as distribution
from outils.site_demo import inventaire
from programme import lecture, serveur

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[1]
INUTILES = ("connexion.html", "connexion.js")


def page(inventaire_id):
    texte = (RACINE / "interface" / "index.html").read_text(encoding="utf-8")
    for repere, valeur in (("__JETON__", "demo"), ("__PARTAGE__", "non"), ("__INVENTAIRE_ID__", inventaire_id),
                           ("__CONTEXTE_UTILISATEUR__", serveur.contexte_utilisateur("local", "Visitor"))):
        if repere not in texte:
            raise SystemExit(f"interface/index.html ne contient plus {repere}")
        texte = texte.replace(repere, html.escape(str(valeur), quote=True))
    return texte.replace("<head>", '<head>\n  <meta name="robots" content="noindex">\n  <script src="demo.js"></script>', 1)


def construire(vers):
    vers = Path(vers).resolve()
    if vers.exists() and any(vers.iterdir()):
        raise SystemExit(f"{vers} n'est pas vide : choisissez un nouveau dossier.")
    shutil.copytree(RACINE / "interface", vers, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".*", "__pycache__", "galerie*", *INUTILES))
    with tempfile.TemporaryDirectory() as provisoire:
        labo = inventaire.creer(Path(provisoire) / "labo")
        with zipfile.ZipFile(vers / "inventaire.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(Path(labo).glob("*.xlsx")):
                z.write(f, f.name)
        (vers / "index.html").write_text(page(lecture.lire(labo).inv.id), encoding="utf-8")
        complet = distribution.construire_pyz(Path(provisoire) / "programme.pyz")
        with zipfile.ZipFile(complet) as source, zipfile.ZipFile(vers / "programme.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for nom in source.namelist():
                # Les pages sont déjà dans le site : le programme n'a besoin que du catalogue d'objets.
                if not nom.startswith("interface/") or nom == "interface/3d/catalogue.json":
                    z.writestr(nom, source.read(nom))
    for nom in ("demo.js", "demo-moteur.js", "demo.py"):
        shutil.copy(ICI / nom, vers / nom)
    distribution.licences(vers / "LICENCES")
    (vers / ".nojekyll").touch()  # GitHub Pages : servir les fichiers tels quels
    return vers


if __name__ == "__main__":
    print(construire(sys.argv[1]))
