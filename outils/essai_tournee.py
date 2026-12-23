"""Fait une tournée sans réseau entière dans un vrai navigateur, puis reçoit son retour comme le fait l'ordinateur.

    .venv/bin/python -m outils.essai_tournee [chrome | firefox | safari | iphone]

Sans nom de navigateur, l'adresse à ouvrir est affichée. « iphone » ouvre Safari dans un iPhone simulé (Mac avec Xcode).
Le site répond jusqu'à ce que la copie soit en poche ; ensuite, plus rien : la page doit se suffire.
"""
import base64
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from pathlib import Path

from outils.site_demo import construire, inventaire
from programme import api, lecture_rapide, metier, tournee

ICI = Path(__file__).resolve().parent
PATIENCE = 420


def site_d_essai(vers):
    """Le site publié, avec le script qui tient lieu de personne. Son service ne connaît plus aucun autre réseau."""
    site = construire.construire(vers)
    page, service = site / "tournee" / "index.html", site / "tournee" / "service.js"
    (site / "tournee" / "essai.js").write_text((ICI / "essai_tournee.js").read_text(encoding="utf-8"), encoding="utf-8")
    for fichier, avant, apres in (
            (page, "</body>", '<script src="essai.js"></script></body>'),
            (service, "const FICHIERS = [", 'const FICHIERS = ["essai.js", '),
            (service, "|| fetch(e.request)", '|| (url.pathname.startsWith("/essai/") ? fetch(e.request) : Response.error())')):
        texte = fichier.read_text(encoding="utf-8")
        assert texte.count(avant) == 1, (fichier.name, avant)
        fichier.write_text(texte.replace(avant, apres), encoding="utf-8")
    return site


class Reponses(http.server.SimpleHTTPRequestHandler):
    essai = None

    def do_GET(self):
        if self.path == "/essai/depart":
            return self._rendre(self.essai["depart"].encode("utf-8"))
        if self.essai["coupe"]:
            self.close_connection = True        # aucune réponse : comme un serveur éteint
            return None
        return super().do_GET()

    def do_POST(self):
        corps, quoi = self.rfile.read(int(self.headers["Content-Length"] or 0)).decode("utf-8"), self.path.rsplit("/", 1)[-1]
        self._rendre(b"")
        if quoi == "dire":
            print(corps, flush=True)
        elif quoi == "couper":
            self.essai["coupe"] = True
        elif quoi == "retour":
            self.essai["retour"] = json.loads(corps)
            print("navigateur :", self.headers.get("User-Agent"), flush=True)
        elif quoi in ("echec", "fini"):
            self.essai["echec"] = corps if quoi == "echec" else ""
            self.essai["fin"].set()

    def _rendre(self, octets):
        self.send_response(200)
        self.send_header("Content-Length", str(len(octets)))
        self.end_headers()
        self.wfile.write(octets)

    def log_message(self, *_):
        pass


def ouvrir(navigateur, adresse, provisoire):
    if navigateur == "chrome":
        return subprocess.Popen(["google-chrome", "--headless=new", "--no-first-run", f"--user-data-dir={provisoire}/profil", adresse])
    if navigateur == "firefox":
        (Path(provisoire) / "profil").mkdir()
        return subprocess.Popen(["firefox", "--headless", "--profile", f"{provisoire}/profil", adresse])
    if navigateur == "safari":
        return subprocess.run(["open", "-a", "Safari", adresse], check=True)
    if navigateur == "iphone":
        appareils = json.loads(subprocess.run(["xcrun", "simctl", "list", "devices", "available", "--json"], check=True, capture_output=True).stdout)
        iphone = [a for systeme in sorted(appareils["devices"]) if "iOS" in systeme for a in appareils["devices"][systeme] if "iPhone" in a["name"]][-1]
        print("iPhone simulé :", iphone["name"], flush=True)
        for essai in range(4):      # un simulateur à peine démarré refuse parfois sa première adresse
            subprocess.run(["xcrun", "simctl", "bootstatus", iphone["udid"], "-b"], check=True, stdout=subprocess.DEVNULL)
            if subprocess.run(["xcrun", "simctl", "openurl", iphone["udid"], adresse]).returncode == 0:
                return None
            time.sleep(15)
        raise OSError("le simulateur d'iPhone n'ouvre pas l'adresse")
    return print("À ouvrir :", adresse, flush=True)


def recevoir(labo, retour):
    """L'ordinateur refait les deux gestes du téléphone."""
    fiche = retour["fiche"]
    assert b"modifier_tube" not in base64.b64decode("".join(retour["chiffre"].split("\n")[2:])), "le retour voyage en clair"
    demande = dict(action="recevoir_tournee", parametres=dict(retour=fiche))
    vu = api.agir(labo, demande, "Bob")
    assert [x["etat"] for x in vu["resultat"]["rapport"]] == ["fait", "fait"], vu["resultat"]["rapport"]
    api.agir(labo, dict(demande, appliquer=True, apercu=vu["apercu"]), "Bob")
    tubes = metier.photo(lecture_rapide.consulter(labo)[1].apres)["tubes"]
    assert tubes[retour["tube"]]["statut"] == "sorti"
    assert [t["nom"] for t in tubes.values()].count("Tube de tournée") == 1


def main(navigateur="", port=0):
    signaler = (lambda genre, texte: print(f"::{genre} title=Offline round, {navigateur}::{texte}", flush=True)) if os.environ.get("GITHUB_ACTIONS") else (
        lambda genre, texte: print(texte, flush=True))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as provisoire:
        labo = inventaire.creer(Path(provisoire) / "labo")
        depart = tournee.preparer(labo)
        essai = dict(coupe=False, fin=threading.Event(), echec="", retour=None,
                     depart=tournee.emballer({k: v for k, v in depart.items() if k != "contenu"}, base64.b64decode(depart["contenu"])))
        gestion = type("Gestion", (Reponses,), dict(essai=essai))
        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", int(port)), partial(gestion, directory=str(site_d_essai(Path(provisoire) / "site"))))
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        try:
            lance = ouvrir(navigateur, f"http://localhost:{serveur.server_port}/tournee/#c={tournee.etat(labo)['cle']}", provisoire)
        except (OSError, subprocess.SubprocessError) as e:
            signaler("error", f"navigateur non lancé : {type(e).__name__} {e}")
            return 1
        try:
            if not essai["fin"].wait(PATIENCE):
                essai["echec"] = f"rien de plus après {PATIENCE} s"
        finally:
            if isinstance(lance, subprocess.Popen):
                lance.terminate()
                lance.wait(20)
        if not essai["echec"]:
            try:
                recevoir(labo, essai["retour"])
            except Exception as e:
                essai["echec"] = f"retour sur l'ordinateur : {type(e).__name__} {e}"
        serveur.shutdown()
        if essai["echec"]:
            signaler("error", essai["echec"])
            return 1
        r = essai["retour"]
        signaler("notice", f"tournée entière sans réseau ; programme gardé en {r['garde']} ms, page rouverte en {r['ouverture']} ms, "
                           f"un geste en {r['geste']} ms, partage de fichier : {'oui' if r['partage'] else 'non'}")
        return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(*sys.argv[1:]))
