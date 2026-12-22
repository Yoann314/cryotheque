"""Amorce de la démonstration, lue par demo-moteur.js : le vrai serveur de Cryothèque, sans réseau."""
import io
import json
import sys
import types

sys.path.insert(0, "/programme.zip")
sys.modules.setdefault("ssl", types.ModuleType("ssl"))  # absent du navigateur ; ne sert qu'au mode partagé

from programme import pdf_differe, serveur  # noqa: E402


class SansReseau:
    def __init__(self, adresse, requete):
        self.requete = requete


class Prise:
    def __init__(self, contenu):
        self.entree, self.sortie = io.BytesIO(contenu), bytearray()

    def makefile(self, *args, **kwargs):
        return self.entree

    def sendall(self, donnees):
        self.sortie += donnees


serveur.Serveur = SansReseau
# Le PDF déposé à côté des classeurs après chaque écriture : personne ne voit ce dossier ici.
# « Exporter les plans » le fabrique toujours à la demande.
pdf_differe.demander = lambda dossier, inv: None
_serveur = serveur.creer("/labo", "Visitor")


def repondre(methode, chemin, entetes, corps):
    corps = corps.encode("utf-8")
    entetes = json.loads(entetes) | {"host": "localhost", "x-cryotheque": _serveur.jeton, "content-length": len(corps)}
    lignes = [f"{methode} {chemin} HTTP/1.0", *(f"{k}: {v}" for k, v in entetes.items()), "", ""]
    prise = Prise("\r\n".join(lignes).encode("latin-1") + corps)
    _serveur.requete(prise, ("127.0.0.1", 0), _serveur)
    tete, _, contenu = bytes(prise.sortie).partition(b"\r\n\r\n")
    statut, *champs = tete.decode("latin-1").split("\r\n")
    return int(statut.split()[1]), json.dumps(dict(c.split(": ", 1) for c in champs)), contenu
