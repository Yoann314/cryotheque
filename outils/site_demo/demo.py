"""Amorce de la démonstration et de la tournée, lue par demo-moteur.js : le vrai serveur de Cryothèque, sans réseau."""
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
_serveur = serveur.creer("/labo", globals().get("AUTEUR", "Visitor"))
_journal = None         # en tournée : les mouvements à rapporter
_garder = False


def partir(mouvements):
    """En tournée, chaque action enregistrée est notée : l'ordinateur la refera au retour."""
    global _journal
    from programme import tournee
    _journal = tournee.Journal("/labo", json.loads(mouvements))


def a_garder():
    """Après une action : de quoi rouvrir la tournée telle quelle, à mettre en poche avant de répondre."""
    global _garder
    if not _garder:
        return None
    from programme import tournee
    _garder = False
    return tournee.reprendre("/labo"), json.dumps(_journal.actions, ensure_ascii=False), len(_journal.actions)


def refaire(geste):
    """Un geste que la page avait demandé, et qu'elle a été fermée sans attendre. Vrai s'il est fait, une seule fois."""
    demande = json.loads(geste)
    demande.pop("apercu", None)     # calculé pour la page d'avant
    recu = dict(action=demande["action"], parametres=demande.get("parametres"), recu=demande["client_operation_id"])
    if json.loads(repondre("POST", "/api/action", "{}", json.dumps(recu))[2]).get("applique"):
        return True                 # déjà en poche : seule la réponse s'était perdue
    return repondre("POST", "/api/action", "{}", json.dumps(demande))[0] == 200


def repondre(methode, chemin, entetes, corps):
    global _garder
    if _journal is None or methode != "POST" or chemin != "/api/action":
        return _repondre(methode, chemin, entetes, corps)
    from programme import tournee
    demande = json.loads(corps)
    if demande.get("action") in tournee.INTERDITES - {"annuler", "retablir"}:
        return 400, json.dumps({"Content-Type": "application/json"}), json.dumps(
            dict(erreur="USAGE", message="Cette action se fait sur l'ordinateur, pas en tournée."), ensure_ascii=False).encode()
    avant = _journal.photo() if demande.get("appliquer") else None
    reponse = _repondre(methode, chemin, entetes, corps)
    if avant is not None and reponse[0] == 200 and json.loads(reponse[2]).get("applique"):
        _journal.noter(demande, avant, AUTEUR)  # noqa: F821 (donné par demo-moteur.js)
        _garder = True
    return reponse


def _repondre(methode, chemin, entetes, corps):
    corps = corps.encode("utf-8")
    entetes = json.loads(entetes) | {"host": "localhost", "x-cryotheque": _serveur.jeton, "content-length": len(corps)}
    lignes = [f"{methode} {chemin} HTTP/1.0", *(f"{k}: {v}" for k, v in entetes.items()), "", ""]
    prise = Prise("\r\n".join(lignes).encode("latin-1") + corps)
    _serveur.requete(prise, ("127.0.0.1", 0), _serveur)
    tete, _, contenu = bytes(prise.sortie).partition(b"\r\n\r\n")
    statut, *champs = tete.decode("latin-1").split("\r\n")
    return int(statut.split()[1]), json.dumps(dict(c.split(": ", 1) for c in champs)), contenu
