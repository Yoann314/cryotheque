"""Prête un jeton Labguru pour des essais sans le montrer à qui les mène (une personne ou une IA).

    .venv/bin/python -P outils/relais_labguru.py https://my.labguru.com --passage MOT

La personne lance ce relais elle-même et colle son jeton dans une fenêtre où il reste caché. Il ne vit que dans
la mémoire de ce programme : jamais écrit, jamais affiché, effacé des réponses. Cryothèque se relie alors à
http://127.0.0.1:8898 (avec CRYOTHEQUE_LABGURU_ESSAI=1) en donnant MOT à la place du jeton.
Lecture seule, sauf dans l'expérience dont la personne donne elle-même le numéro. S'arrête seul après 4 heures.
"""
import argparse
import getpass
import json
import re
import secrets
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlparse

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

LECTURES = re.compile(r"(experiments|boxes)(/\d+)?|sections/\d+")
REPONSE_MAX = 30_000_000
DUREE = 4 * 3600


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):    # une redirection emporterait le jeton ailleurs
        return None


class Relais:
    def __init__(self, serveur, jeton, passage, experience=None, contexte=None):
        self.serveur, self.passage, self.experience = serveur.rstrip("/"), passage, experience
        self._jeton, self._contexte = jeton, contexte
        self.sections = set()    # celles de l'expérience ouverte à l'écriture

    def _permis(self, methode, chemin, corps):
        if methode == "GET":
            return bool(LECTURES.fullmatch(chemin))
        objet = corps.get("item") if isinstance(corps.get("item"), dict) else {}
        if self.experience is None:
            return False
        if chemin == "sections":
            return objet.get("container_type") == "Projects::Experiment" and str(objet.get("container_id")) == self.experience
        return (chemin == "elements" and objet.get("container_type") == "ExperimentProcedure"
                and str(objet.get("container_id")) in self.sections)

    def _retenir(self, methode, chemin, reponse):
        """Numéros des sections de l'expérience choisie : les seules où écrire."""
        if self.experience is None or not isinstance(reponse, dict):
            return
        if methode == "POST" and chemin == "sections":
            trouvees = [reponse]
        elif chemin == f"experiments/{self.experience}":
            trouvees = next((reponse[c] for c in ("experiment_procedures", "sections", "procedures")
                             if isinstance(reponse.get(c), list)), [])
        else:
            return
        for s in trouvees:
            while isinstance(s, dict) and "id" not in s and len(s) == 1:
                s = next(iter(s.values()))
            if isinstance(s, dict) and s.get("id"):
                self.sections.add(str(s["id"]))

    def _sans_jeton(self, octets):
        for forme in {self._jeton, quote(self._jeton, safe=""), json.dumps(self._jeton)[1:-1]}:
            octets = octets.replace(forme.encode(), b"[masque]")
        return octets

    def repondre(self, methode, adresse, brut=b""):
        """(statut, octets JSON) à rendre à Cryothèque."""
        refus = lambda statut, texte: (statut, json.dumps(dict(message=texte), ensure_ascii=False).encode())
        url = urlparse(adresse)
        if not url.path.startswith("/api/v1/"):
            return refus(404, "Adresse inconnue du relais.")
        chemin, q = url.path[len("/api/v1/"):], dict(parse_qsl(url.query))
        try:
            corps = json.loads(brut) if brut else {}
        except ValueError:
            corps = None
        if not isinstance(corps, dict):
            return refus(400, "Demande illisible.")
        recu = str((corps if methode == "POST" else q).get("token") or "")
        if not secrets.compare_digest(recu.encode("utf-8", "surrogatepass"), self.passage.encode()):
            return refus(401, "Mot de passage refusé.")
        if not self._permis(methode, chemin, corps):
            return refus(422, "Le relais ne laisse pas passer cette demande.")
        entetes = {"User-Agent": "Cryotheque", "Accept": "application/json"}
        if methode == "GET":
            cible = f"{self.serveur}/api/v1/{chemin}?{urlencode({**q, 'token': self._jeton})}"
            demande = urllib.request.Request(cible, headers=entetes)
        else:
            demande = urllib.request.Request(f"{self.serveur}/api/v1/{chemin}", headers={
                **entetes, "Content-Type": "application/json"}, data=json.dumps({**corps, "token": self._jeton}).encode())
        outils = [_SansRedirection, urllib.request.HTTPSHandler(context=self._contexte) if self._contexte
                  else urllib.request.ProxyHandler({})]
        try:
            with urllib.request.build_opener(*outils).open(demande, timeout=30) as reponse:
                statut, octets = reponse.status, reponse.read(REPONSE_MAX)
        except urllib.error.HTTPError as e:
            statut, octets = e.code, e.read(REPONSE_MAX)
            e.close()
        except (OSError, ValueError):    # le détail pourrait contenir l'adresse, donc le jeton
            return refus(502, "Labguru ne répond pas.")
        try:
            self._retenir(methode, chemin, json.loads(octets))
        except ValueError:
            pass
        return statut, self._sans_jeton(octets)


def servir(relais, port, duree=DUREE):
    class Requete(BaseHTTPRequestHandler):
        def _traiter(self, methode):
            if methode == "GET" and not self.path.startswith("/api/"):    # lien vers une page : la vraie s'ouvre
                self.send_response(302)
                self.send_header("Location", relais.serveur + "/" + self.path.lstrip("/"))
                return self.end_headers()
            taille = min(int(self.headers.get("Content-Length") or 0), 5_000_000)
            statut, octets = relais.repondre(methode, self.path, self.rfile.read(taille) if taille else b"")
            print(f"{methode} {urlparse(self.path).path} → {statut}", flush=True)
            self.send_response(statut)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(octets)))
            self.end_headers()
            self.wfile.write(octets)

        do_GET = lambda self: self._traiter("GET")
        do_POST = lambda self: self._traiter("POST")
        log_message = lambda self, *a: None

    serveur = ThreadingHTTPServer(("127.0.0.1", port), Requete)
    minuterie = threading.Timer(duree, serveur.shutdown)
    minuterie.daemon = True
    minuterie.start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()
    print("Relais arrêté : le jeton est oublié.")


def demander(texte, cache=False):
    """Fenêtre du Mac (texte caché si demandé) ; ailleurs, question dans le terminal, sans écho pour un jeton."""
    if sys.platform == "darwin":
        script = (f'text returned of (display dialog {json.dumps(texte, ensure_ascii=False)} default answer "" '
                  f'with title "Relais Labguru" buttons {{"Annuler", "OK"}} default button "OK" cancel button "Annuler"'
                  f'{" with hidden answer" if cache else ""})')
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if not r.returncode:
            return r.stdout.strip()
        if "-128" in r.stderr:
            sys.exit("Annulé : rien n'a été gardé.")
        # Pas de fenêtre possible ici (session à distance) : la question se pose dans le terminal.
    return (getpass.getpass if cache else input)(texte + " ").strip()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("serveur")
    p.add_argument("--passage", required=True)
    p.add_argument("--port", type=int, default=8898)
    a = p.parse_args()
    url = urlparse(a.serveur)
    if url.scheme != "https" or not url.hostname or url.username or url.path.strip("/"):
        sys.exit("Donnez l'adresse du serveur, par exemple https://my.labguru.com")
    if len(a.passage) < 16:
        sys.exit("Le mot de passage doit avoir au moins 16 caractères.")
    jeton = demander("Collez votre jeton Labguru. Il reste caché et n'est écrit nulle part.", cache=True)
    if not re.fullmatch(r"[\x21-\x7e]{8,4000}", jeton):
        sys.exit("Ce n'est pas un jeton. Relancez la commande et collez-le de nouveau.")
    experience = demander("Numéro d'une de VOS expériences de test, la seule où écrire sera possible. "
                          "Laissez vide pour rester en lecture seule.")
    if experience and not re.fullmatch(r"\d{1,12}", experience):
        sys.exit("Le numéro d'expérience ne contient que des chiffres.")
    from programme.mise_a_jour import _contexte
    print(f"Relais prêt pour {a.serveur}. " + (f"Écriture possible dans l'expérience {experience} seulement."
          if experience else "Lecture seule.") + "\nLaissez cette fenêtre ouverte. Pour tout arrêter : Ctrl + C.", flush=True)
    servir(Relais(a.serveur, jeton, a.passage, experience or None, _contexte()), a.port)


if __name__ == "__main__":
    main()
