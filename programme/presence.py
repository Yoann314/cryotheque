"""Qui regarde ou modifie quoi en ce moment, parmi les personnes qui ont ouvert le même inventaire.

Chaque programme ouvert tient un petit fichier dans historique/presence. Rien n'attend jamais ce dossier : la page reçoit
ce qu'on en savait, et un fil le relit à côté. Une présence informe ; elle ne réserve et ne bloque rien.
"""
import atexit
import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path

from . import attente, poste

DOSSIER = "presence"
NOM = re.compile(r"[0-9a-f]{32}\.json")
ENTRE_PASSAGES, APRES_UN_GESTE = 12, 4      # s : au calme, et quand la personne vient de changer de boîte
RAFRAICHIR = 40             # s : un fichier inchangé est réécrit, pour dire « toujours là »
MUET = 100                  # s sans nouvelle : la personne est partie (un onglet caché ne parle qu'une fois par minute)
OUBLI = 86400               # s : un fichier laissé par un ordinateur éteint est effacé
TAILLE, PERSONNES = 8192, 30

_ici, _verrou = {}, threading.Lock()


@atexit.register
def fermer():
    """À l'arrêt du programme : les collègues ne nous voient plus tout de suite."""
    with _verrou:
        presences = list(_ici.values())
        _ici.clear()
    for p in presences:
        p.fermer()


def de(dossier):
    """La présence de cet inventaire, la même pour l'ordinateur et pour ses téléphones."""
    cle = attente.cle(str(dossier))
    with _verrou:
        if cle not in _ici:
            _ici[cle] = Presence(dossier)
        return _ici[cle]


def _texte(x, longueur):
    return "".join(c for c in x if c.isprintable()).strip()[:longueur] if isinstance(x, str) else ""


def _personne(x):
    """Une personne lue dans un fichier que n'importe qui a pu écrire : rien d'autre que ces quatre champs n'en sort."""
    if not isinstance(x, dict) or not _texte(x.get("nom"), 60):
        return None
    return dict(nom=_texte(x["nom"], 60), appareil=_texte(x.get("appareil"), 40), boite=_texte(x.get("boite"), 40),
                modifie=x.get("modifie") is True)


class Presence:
    def __init__(self, dossier):
        self.racine = Path(dossier) / "historique" / DOSSIER
        self.nom = uuid.uuid4().hex + ".json"
        self.loin = poste.loin(dossier)
        self.verrou = threading.Lock()
        self.pages = {}         # page ouverte ici → (personne, heure)
        self.autres = {}        # fichier d'un autre programme → [repère, personnes, heure où on l'a vu bouger]
        self.ecrit, self.ecrit_le = None, None
        self.passage, self.pause, self.fil, self.ferme = None, ENTRE_PASSAGES, None, False

    def signaler(self, page, nom, appareil="", boite="", modifie=False, discret=False):
        """Note où en est une page ouverte par ce programme. Renvoie les autres personnes, sans rien attendre."""
        maintenant = time.monotonic()
        moi = None if discret else _personne(dict(nom=nom, appareil=appareil, boite=boite, modifie=modifie))
        with self.verrou:
            avant = self.pages.get(page, (None, 0))[0]
            self.pages[page] = (moi, maintenant)
            self.pages = {k: v for k, v in self.pages.items() if maintenant - v[1] < MUET}
            attendre = max(APRES_UN_GESTE, self.pause / 3) if moi != avant else self.pause
            if (not self.ferme and self.fil is None and sys.platform != "emscripten"
                    and (self.passage is None or maintenant - self.passage >= attendre)):
                self.fil = threading.Thread(target=self._passer, daemon=True)
                self.fil.start()
            vus = [p for p, _quand in self.pages.values() if p]
            vus += [p for _repere, gens, quand in self.autres.values() if maintenant - quand < MUET for p in gens]
        res = []
        for p in vus:
            if p["nom"].casefold() != _texte(nom, 60).casefold() and p not in res:
                res.append(p)
        return sorted(res, key=lambda p: (not p["modifie"], p["nom"].casefold()))[:PERSONNES]

    def _passer(self):
        debut = time.monotonic()
        try:
            self.passer()
        except OSError:         # dossier absent, en lecture seule, serveur débranché : on réessaiera
            pass
        finally:
            fin = time.monotonic()
            with self.verrou:
                self.passage, self.fil = fin, None
                self.pause = max(ENTRE_PASSAGES, 10 * (fin - debut))     # serveur lent : on le dérange moins

    def passer(self):
        """Un aller-retour avec le dossier commun : lire les autres, dire où nous en sommes."""
        self._lire()
        with self.verrou:
            gens = [p for p, _quand in self.pages.values() if p]
            seul = not any(time.monotonic() - quand < MUET for _r, _g, quand in self.autres.values())
        # Un dossier de cet ordinateur (ou synchronisé) : on ne s'y annonce que si quelqu'un d'autre s'y annonce.
        if not self.loin and seul:
            gens = []
        maintenant = time.monotonic()
        if not gens:
            if self.ecrit:
                (self.racine / self.nom).unlink(missing_ok=True)
                self.ecrit = None
        elif gens != self.ecrit or maintenant - self.ecrit_le > RAFRAICHIR:
            octets = json.dumps(dict(version=1, personnes=gens[:PERSONNES]), ensure_ascii=False).encode("utf-8")
            try:
                (self.racine / self.nom).write_bytes(octets)
            except FileNotFoundError:
                self.racine.mkdir(parents=True, exist_ok=True)
                (self.racine / self.nom).write_bytes(octets)
            self.ecrit, self.ecrit_le = gens, maintenant
            if self.ferme:      # le programme s'est arrêté pendant l'écriture
                (self.racine / self.nom).unlink(missing_ok=True)

    def _lire(self):
        try:
            with os.scandir(self.racine) as entrees:
                fichiers = {e.name: e.stat() for e in entrees if NOM.fullmatch(e.name) and e.name != self.nom
                            and e.is_file(follow_symlinks=False)}
        except (FileNotFoundError, NotADirectoryError):
            fichiers = {}
        maintenant, horloge, autres = time.monotonic(), time.time(), {}
        for nom, s in fichiers.items():
            repere, connu = (s.st_mtime_ns, s.st_size), self.autres.get(nom)
            if connu and connu[0] == repere:
                autres[nom] = connu
                if horloge - s.st_mtime > OUBLI and maintenant - connu[2] > MUET:
                    (self.racine / nom).unlink(missing_ok=True)
                continue
            # Les horloges de deux ordinateurs diffèrent parfois : ce qui compte est de voir le fichier bouger.
            # Au premier regard seulement, on croit sa date.
            vivant = connu is not None or abs(horloge - s.st_mtime) < MUET
            gens = connu[1] if connu else []
            if vivant and s.st_size <= TAILLE:
                try:
                    lu = json.loads((self.racine / nom).read_bytes().decode("utf-8"))
                    gens = [p for p in map(_personne, lu["personnes"][:PERSONNES]) if p]
                except (OSError, ValueError, KeyError, TypeError):
                    # Lu au milieu de son écriture : on garde ce qu'on savait, et on relira.
                    autres[nom] = [None, gens, connu[2] if connu else maintenant - MUET]
                    continue
            autres[nom] = [repere, gens, maintenant if vivant else maintenant - MUET]
        with self.verrou:
            self.autres = autres

    def fermer(self):
        self.ferme = True
        fil = self.fil
        if fil:
            fil.join(2)
        if self.ecrit:
            try:
                (self.racine / self.nom).unlink(missing_ok=True)
            except OSError:
                pass
