"""Essaie la mise à jour et la relance avec le Python et le programme du paquet livré.

    python-portable -I outils/essai_mise_a_jour.py DOSSIER-LOGICIEL
"""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch


class SansJournal(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main(logiciel):
    logiciel = Path(logiciel).resolve()
    original = logiciel / "logiciel" / "cryotheque.pyz"
    sys.path.insert(0, str(original))
    from programme import mise_a_jour as maj

    with tempfile.TemporaryDirectory() as temporaire:
        racine = Path(temporaire)
        labo, installation, publication = (racine / n for n in ("labo", "installation", "publication/downloads"))
        for dossier in (labo, installation, publication):
            dossier.mkdir(parents=True)
        interieur = logiciel / "logiciel" / "inventaire"
        for fichier in [*logiciel.parent.glob("*.xlsx"), *logiciel.parent.glob("*/*.xlsx"), *interieur.glob("*.xlsx")]:
            piece = "" if fichier.parent in (interieur, logiciel.parent) else fichier.parent.name
            (labo / piece).mkdir(exist_ok=True)
            shutil.copy2(fichier, labo / piece / fichier.name)
        nouveau = publication / maj.PROGRAMME
        shutil.copy2(original, nouveau)
        pyz = installation / maj.PROGRAMME
        with zipfile.ZipFile(original) as entree, zipfile.ZipFile(pyz, "w", zipfile.ZIP_DEFLATED) as sortie:
            for nom in entree.namelist():
                contenu = entree.read(nom)
                if nom == "programme/edition.json":
                    contenu = json.dumps(dict(version="essai", date="1970-01-01T00:00:00Z", commit="essai")).encode()
                sortie.writestr(nom, contenu)
        donnees = nouveau.read_bytes()
        fiche = dict(format=1, **maj.edition(nouveau), taille=len(donnees), sha256=hashlib.sha256(donnees).hexdigest())
        (publication / maj.FICHE).write_text(json.dumps(fiche), encoding="utf-8")
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SansJournal, directory=str(publication.parent)))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        os.environ["CRYOTHEQUE_SOURCE_MAJ"] = f"http://127.0.0.1:{httpd.server_port}/"
        enfants = []
        lancer = subprocess.Popen

        def garder(*args, **kwargs):
            enfant = lancer(*args, **kwargs)
            enfants.append(enfant)
            return enfant

        def empreintes():
            return {p.relative_to(labo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for motif in ("*.xlsx", "*/*.xlsx") for p in labo.glob(motif)}

        try:
            avant = empreintes()
            assert len(avant) > 3, "Détails, Configuration, la page d'entrée et un classeur par appareil sont nécessaires."
            suivi = maj.Suivi(labo)
            suivi.pyz = pyz
            suivi.en_marche = maj.edition(pyz)
            suivi.regler(automatique=False)
            assert suivi.rechercher(), "La nouvelle version doit être détectée."
            suivi.installer()
            assert maj.edition(pyz) == maj.edition(nouveau)
            assert avant == empreintes(), "La mise à jour a modifié les classeurs."
            with socket.socket() as prise:
                prise.bind(("127.0.0.1", 0))
                port = prise.getsockname()[1]
            with patch.object(maj.subprocess, "Popen", side_effect=garder):
                assert suivi.relancer(port, False), "La nouvelle version n'a pas démarré."
            print("Mise à jour et relance du paquet réussies.", flush=True)
        finally:
            for enfant in enfants:
                if enfant.poll() is None:
                    enfant.terminate()
                enfant.wait(timeout=15)
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    main(sys.argv[1])
