"""Accès des téléphones : un second serveur, chiffré, ouvert sur le réseau privé à la demande.

Fermé par défaut. Il vit dans le même processus que l'application ouverte sur l'ordinateur : même inventaire,
même file d'écriture. Le code d'accès change à chaque ouverture et n'est gardé qu'en mémoire.
"""
import errno
import ipaddress
import json
import os
import secrets
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import certificat, copies, stockage
from .erreurs import Erreur

FICHIER = "telephone.pem"
SUIVI = "telephone.json"
PORTS = range(8790, 8800)
LETTRES = "abcdefghjkmnpqrstuvwxyz23456789"    # sans les caractères que l'on confond (0 o 1 l i)
VU_RECEMMENT = 90                              # s : la page du téléphone donne un signe de vie toutes les 20 s


PARTAGE_IPHONE = ipaddress.ip_network("172.20.10.0/28")
CARTES_VIRTUELLES = re.compile(r"(lo|utun|tun|tap|wg|docker|veth|virbr|br-|vmnet|vboxnet|zt|tailscale)", re.I)


def _adresses_des_cartes():
    """Toutes les cartes réseau : un poste câblé qui rejoint le partage de connexion d'un téléphone en a deux."""
    commandes = {"darwin": ["/sbin/ifconfig"], "linux": ["ip", "-4", "-o", "addr"]}
    if sys.platform not in commandes:
        return []       # Windows les donne déjà toutes avec le nom du poste
    try:
        sortie = subprocess.run(commandes[sys.platform], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    carte, trouvees = "", []
    for ligne in sortie.splitlines():
        tete = re.match(r"(?:\d+:\s+)?([\w.@-]+)(?::\s|\s+inet\s)", ligne)
        if tete:
            carte = tete[1]
        adresse = re.search(r"\binet (\d+\.\d+\.\d+\.\d+)", ligne)
        if adresse and not CARTES_VIRTUELLES.match(carte):
            trouvees.append(adresse[1])
    return trouvees


def adresses_privees():
    """Adresses de ce poste sur les réseaux privés : partage d'un iPhone, puis route habituelle, puis les autres."""
    trouvees = []
    try:    # aucun paquet n'est envoyé : le système dit seulement par quelle carte il passerait
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            trouvees.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        trouvees += [r[4][0] for r in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)]
    except OSError:
        pass
    trouvees += _adresses_des_cartes()
    privees = []
    for adresse in trouvees:
        ip = ipaddress.ip_address(adresse)
        if ip.is_private and not ip.is_loopback and not ip.is_unspecified and adresse not in privees:
            privees.append(adresse)
    return sorted(privees, key=lambda a: ipaddress.ip_address(a) not in PARTAGE_IPHONE)


class Telephones:
    def __init__(self, dossier, verrou, vie, partage=False):
        self.dossier, self.un_a_la_fois, self.vie = dossier, verrou, vie
        self.raison = "demo" if sys.platform == "emscripten" else "partage" if partage else None
        self.verrou = threading.Lock()
        self.serveur = None

    def etat(self):
        if self.raison:
            return dict(possible=False, raison=self.raison)
        with self.verrou:
            s = self.serveur
            if not s:
                return dict(possible=True, ouvert=False)
            return dict(possible=True, ouvert=True, code=s.code_partage,
                        adresses=[f"https://{a}:{s.server_address[1]}/" for a in adresses_privees()],
                        connectes=s.connectes(VU_RECEMMENT))

    def agir(self, demande):
        if self.raison:
            raise Erreur("USAGE", "L'accès des téléphones se règle sur l'ordinateur qui fait tourner Cryothèque.")
        action = demande.get("action")
        if action == "ouvrir":
            self.ouvrir()
        elif action == "fermer":
            self.fermer()
        else:
            raise Erreur("USAGE", "Action téléphone inconnue.")
        return self.etat()

    def _contexte(self, adresses):
        """Garde le même certificat tant qu'il vaut pour ces adresses : le téléphone ne prévient qu'une fois."""
        dossier = copies.dossier_personnel()
        fichier, suivi = dossier / FICHIER, dossier / SUIVI
        try:
            connu = json.loads(suivi.read_text(encoding="utf-8"))
            valable = (set(adresses) <= set(connu["adresses"])
                       and time.time() < connu["cree"] + (certificat.JOURS - 7) * 86400)
        except (OSError, ValueError, KeyError, TypeError):
            connu, valable = {}, False
        for essai in range(2):
            if not valable:
                provisoire = fichier.with_name(f".{FICHIER}.{os.getpid()}.tmp")
                with open(os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as f:
                    f.write(certificat.fabriquer(adresses))
                stockage.remplacer(provisoire, fichier)
                suivi.write_text(json.dumps(dict(adresses=adresses, cree=time.time())), encoding="utf-8")
            contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexte.minimum_version = ssl.TLSVersion.TLSv1_2
            try:
                contexte.load_cert_chain(fichier)
                return contexte
            except (OSError, ssl.SSLError):
                if essai:
                    raise
                valable = False    # fichier abîmé : on le refait une fois

    def ouvrir(self):
        from .serveur import creer, securiser
        with self.verrou:
            if self.serveur:
                return
            adresses = adresses_privees()
            if not adresses:
                raise Erreur("TELEPHONE", "Cet ordinateur n'est relié à aucun réseau privé. Connectez-le au partage de connexion du téléphone, ou au même Wi-Fi que lui.")
            try:
                contexte = self._contexte(adresses)
            except (OSError, ssl.SSLError) as e:
                raise Erreur("TELEPHONE", "Le certificat de chiffrement n'a pas pu être préparé sur cet ordinateur.", str(e)) from e
            code = "".join(secrets.choice(LETTRES) for _ in range(8))
            for port in PORTS:
                try:
                    serveur = creer(self.dossier, "", port, partager=True, code=code, securise=True,
                                    verrou=self.un_a_la_fois, vie=self.vie)
                    break
                except OSError as e:
                    if e.errno != errno.EADDRINUSE:
                        raise Erreur("TELEPHONE", "L'ordinateur refuse d'ouvrir l'accès aux téléphones. Vérifiez son pare-feu.",
                                     str(e)) from e
            else:
                raise Erreur("TELEPHONE", "Aucun port libre pour les téléphones. Fermez les autres fenêtres de Cryothèque.")
            securiser(serveur, contexte)
            threading.Thread(target=serveur.serve_forever, daemon=True).start()
            self.serveur = serveur

    def fermer(self):
        with self.verrou:
            serveur, self.serveur = self.serveur, None
        if serveur:
            serveur.shutdown()
            serveur.server_close()
