"""Construit le site de démonstration : la vraie interface et le vrai programme, sans serveur.

    .venv/bin/python -m outils.site_demo.construire DOSSIER

Le dossier obtenu se dépose tel quel sur un hébergement de pages statiques (GitHub Pages).
Le visiteur reçoit le laboratoire fictif d'inventaire.py ; ses essais restent dans son navigateur.
Le sous-dossier « tournee » est la page que le téléphone garde pour travailler sans réseau (programme/tournee.py).
"""
import hashlib
import html
import json
import re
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
# Les fichiers de Pyodide que le téléphone garde. Leur empreinte est vérifiée : ce qui lit un inventaire réel n'est
# jamais autre chose que ce que nous avons essayé. À refaire quand la version change dans demo-moteur.js.
EMPREINTES = {
    "pyodide.mjs": "sha384-37wxVGo7MBryEjut3Wf4qHDxWQY7/9bFQsoJWkHb47/epwO3+PR7FCzBPMCKQv7u",
    "pyodide.asm.mjs": "sha384-YeRhAyBAGbSzchLhpX+ybWe+W+Jo1VPerE6kWkqdGPdTzZhG7Ys3iYYcss8vS/hW",
    "pyodide.asm.wasm": "sha384-w9RzCfsk2Qf16WCSIlnWrpL19cYFkE3gzNS9lHgHbYnrEzptSJK+wVQidhpdPbDL",
    "python_stdlib.zip": "sha384-x/zEaHRF8kG/Ap+4oxfjQZLUo6R7UvX1DKAkGe4Kgw31Yr8Ik8CTloNhhyLC3Tzx",
    "pyodide-lock.json": "sha384-TtZ9cnX+bwqZ/VjrwMf3rNo77t30rxSe99MYWHjIXxQ8wPxPf7Bfgq3absXMLTOo",
}
# La page de tournée ne peut parler à personne d'autre que son propre site et la réserve du moteur.
SECURITE = ("default-src 'self'; connect-src 'self' https://cdn.jsdelivr.net/pyodide/; worker-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net/pyodide/ 'wasm-unsafe-eval'; img-src 'self' data: blob:; "
            "media-src 'self' blob: mediastream:; style-src 'self' 'unsafe-inline'; form-action 'self'; object-src 'none'")


def page(inventaire_id, tournee=False):
    texte = (RACINE / "interface" / "index.html").read_text(encoding="utf-8")
    for repere, valeur in (("__JETON__", "demo"), ("__PARTAGE__", "non"), ("__INVENTAIRE_ID__", inventaire_id),
                           ("__CONTEXTE_UTILISATEUR__", serveur.contexte_utilisateur("local", "Visitor"))):
        if repere not in texte:
            raise SystemExit(f"interface/index.html ne contient plus {repere}")
        texte = texte.replace(repere, html.escape(str(valeur), quote=True))
    if tournee:     # après les « meta », que tournee-poche.js complète
        scripts = "".join(f'  <script src="{nom}"></script>\n' for nom in ("poche.js", "tournee-poche.js", "demo.js"))
        return (texte.replace('<meta charset="utf-8">', f"""<meta charset="utf-8">
  <meta name="robots" content="noindex">
  <meta http-equiv="Content-Security-Policy" content="{SECURITE}">""", 1).replace("  <title>", scripts + "  <title>", 1))
    return (texte.replace("<head>", '<head>\n  <meta name="robots" content="noindex">', 1)
            .replace("  <title>", '  <script src="demo.js"></script>\n  <title>', 1))


def tournee(site):
    """La même page, sans inventaire, et le service qui la garde entière dans le téléphone."""
    vers = site / "tournee"
    shutil.copytree(site, vers, ignore=lambda dossier, noms: {"tournee", "inventaire.zip", "index.html", "LICENCES", "LISEZMOI.md"} & set(noms))
    (vers / "index.html").write_text(page("", tournee=True), encoding="utf-8")
    for nom in ("poche.js", "tournee-poche.js", "tournee-moteur.js", "controle.js"):
        shutil.copy(ICI / nom, vers / nom)
    fichiers = sorted(f for f in vers.rglob("*") if f.is_file())
    version = hashlib.sha256(b"".join(hashlib.sha256(f.read_bytes()).digest() for f in fichiers)).hexdigest()[:12]
    pyodide = re.search(r'PYODIDE = "([^"]+)"', (ICI / "demo-moteur.js").read_text(encoding="utf-8"))[1]
    service = (ICI / "service.js").read_text(encoding="utf-8")
    for repere, valeur in (("__VERSION__", version), ("__FICHIERS__", [f.relative_to(vers).as_posix() for f in fichiers]),
                           ("__MOTEUR__", [[pyodide + nom, empreinte] for nom, empreinte in EMPREINTES.items()])):
        service = service.replace(f'"{repere}"', json.dumps(valeur))
    (vers / "service.js").write_text(service, encoding="utf-8")


def construire(vers):
    vers = Path(vers).resolve()
    if vers.exists() and any(vers.iterdir()):
        raise SystemExit(f"{vers} n'est pas vide : choisissez un nouveau dossier.")
    shutil.copytree(RACINE / "interface", vers, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".*", "__pycache__", "galerie*", *INUTILES))
    with tempfile.TemporaryDirectory() as provisoire:
        labo = inventaire.creer(Path(provisoire) / "labo")
        with zipfile.ZipFile(vers / "inventaire.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(f for m in ("*.xlsx", "*/*.xlsx") for f in Path(labo).glob(m)):
                z.write(f, f.relative_to(labo).as_posix())
        (vers / "index.html").write_text(page(lecture.lire(labo).inv.id), encoding="utf-8")
        complet = distribution.construire_pyz(Path(provisoire) / "programme.pyz", compiles=False)
        with zipfile.ZipFile(complet) as source, zipfile.ZipFile(vers / "programme.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for nom in source.namelist():
                # Les pages sont déjà dans le site : le programme n'a besoin que du catalogue d'objets.
                if not nom.startswith(("interface/", "programme/lancement/", "docs/")) or nom == "interface/3d/catalogue.json":
                    z.writestr(nom, source.read(nom))
    for nom in ("demo.js", "demo-moteur.js", "demo.py"):
        shutil.copy(ICI / nom, vers / nom)
    tournee(vers)
    distribution.licences(vers / "LICENCES")
    (vers / ".nojekyll").touch()  # GitHub Pages : servir les fichiers tels quels
    return vers


if __name__ == "__main__":
    print(construire(sys.argv[1]))
