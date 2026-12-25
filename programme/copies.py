"""Sauvegarde automatique dans un autre dossier (disque externe, serveur), choisi sur chaque ordinateur.

Les états gardés dans « historique » disparaissent avec le dossier de l'inventaire : ces copies, non.
Une copie part à l'ouverture, toutes les quatre heures et à la fermeture, seulement si l'inventaire a changé.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from . import lecture, noms_reseau, reprise, sauvegarde, stockage
from .erreurs import Erreur

DOSSIER_PERSONNEL = ".cryotheque"   # dans le dossier de la personne : chaque ordinateur a ses propres chemins
REGLAGES = "copies.json"
NOM = re.compile(r"\d{4}-\d\d-\d\d \d\dh\d\d\.zip")
JOURS, MOIS = 30, 12            # une copie gardée par jour, puis par mois
ENTRE_COPIES = 4 * 3600
ENTRE_VERIFICATIONS = 15 * 60
AU_DEMARRAGE = 20
ALERTE = 3 * 24 * 3600          # s : au-delà, un échec qui dure est signalé dans le menu
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TITRE = "Cryothèque"

WINDOWS = """[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$choix = New-Object System.Windows.Forms.FolderBrowserDialog
$choix.Description = 'Cryotheque'
$devant = New-Object System.Windows.Forms.Form -Property @{TopMost = $true}
if ($choix.ShowDialog($devant) -eq 'OK') { $choix.SelectedPath }"""


def a_garder(noms):
    """La dernière copie de chacun des 30 derniers jours, puis de chacun des 12 mois précédents."""
    gardees, jours, mois = set(), set(), set()
    for nom in sorted(noms, reverse=True):
        if nom[:10] in jours or (len(jours) >= JOURS and nom[:7] in mois):
            continue
        if len(jours) < JOURS:
            jours.add(nom[:10])
        elif len(mois) < MOIS:
            mois.add(nom[:7])
        else:
            continue
        gardees.add(nom)
    return gardees


def demander_dossier():
    """Fenêtre du système pour choisir un dossier ; vide si la personne renonce."""
    if sys.platform == "darwin":
        commandes = [["osascript", "-e", "activate", "-e", f'POSIX path of (choose folder with prompt "{TITRE}")']]
    elif sys.platform == "win32":
        commandes = [["powershell", "-NoProfile", "-STA", "-Command", WINDOWS]]
    else:
        commandes = [["zenity", "--file-selection", "--directory", f"--title={TITRE}"],
                     ["kdialog", "--getexistingdirectory", str(Path.home())]]
    for commande in commandes:
        try:
            fait = subprocess.run(commande, stdin=subprocess.DEVNULL, capture_output=True, timeout=600,
                                  creationflags=SANS_FENETRE)
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            return ""
        return fait.stdout.decode("utf-8", "replace").strip() if fait.returncode == 0 else ""
    raise Erreur("USAGE", "La fenêtre de choix n'existe pas sur ce poste. Collez le chemin du dossier.")


def dossier_personnel():
    """~/.cryotheque, fermé aux autres comptes : il contient le jeton Labguru et la clé du certificat."""
    base = Path.home() / DOSSIER_PERSONNEL
    base.mkdir(mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):
        base.chmod(0o700)
    return base


class Copies:
    def __init__(self, dossier, seul=None, partage=False):
        self.racine = Path(dossier).resolve()
        self.source = lecture.dossier_inventaire(self.racine)
        noms_reseau.preparer(self.reglages().get("dossier"))
        self.seul = seul or contextlib.nullcontext()    # passe après les demandes en cours de l'interface
        self.raison = "demo" if sys.platform == "emscripten" else "partage" if partage else None
        self.verrou = threading.Lock()
        self.travail = None
        self.fil = None
        self.erreur = None
        self.trouvees = {}

    # --- Réglages de cet ordinateur, un par inventaire

    @staticmethod
    def _tous():
        try:
            lus = json.loads((Path.home() / DOSSIER_PERSONNEL / REGLAGES).read_text(encoding="utf-8"))
        except (OSError, ValueError, RuntimeError):
            return {}
        return lus if isinstance(lus, dict) else {}

    @property
    def cle(self):
        """Le chemin de l'inventaire, écrit comme la première fois : ni un accent codé autrement ni son rangement dans
        logiciel/inventaire/ ne perdent les réglages."""
        dossier = str(lecture.dossier_logiciel(self.source))
        ancienne = unicodedata.normalize("NFD", dossier)
        return ancienne if ancienne in self._tous() else dossier

    def reglages(self):
        lus = self._tous().get(self.cle)
        return lus if isinstance(lus, dict) else {}

    def regler(self, **changements):
        base = dossier_personnel()
        temporaire = base / f".{REGLAGES}.{os.getpid()}.tmp"
        temporaire.write_text(json.dumps({**self._tous(), self.cle: {**self.reglages(), **changements}},
                                         ensure_ascii=False, indent=1), encoding="utf-8")
        stockage.remplacer(temporaire, base / REGLAGES)

    def rangement(self, dossier=None):
        """Un sous-dossier par inventaire : deux copies du même labo ne se mélangent jamais."""
        marque = hashlib.sha256(self.cle.encode()).hexdigest()[:6]
        return Path(dossier or self.reglages()["dossier"]) / f"Cryotheque {marque}"

    def archives(self):
        try:
            return sorted((p for p in self.rangement().iterdir() if NOM.fullmatch(p.name)),
                          key=lambda p: p.name, reverse=True)
        except (OSError, KeyError):
            return []

    # --- État montré par la page

    def etat(self):
        if self.raison:
            return dict(possible=False, raison=self.raison)
        r = self.reglages()
        dossier = r.get("dossier") or ""
        archives, meme_disque = self.archives(), False
        with contextlib.suppress(OSError):
            meme_disque = bool(dossier) and os.stat(dossier).st_dev == os.stat(self.source).st_dev
        liste = []
        for p in archives:
            with contextlib.suppress(OSError):
                liste.append(dict(id=reprise.identifiant(p), nom=p.name, date=f"{p.name[:10]}T{p.name[11:13]}:{p.name[14:16]}",
                                  taille=p.stat().st_size))
        erreur = self.erreur or r.get("erreur") or None
        depuis = time.time() - (r.get("faite") or r.get("choisi") or 0)
        trouvees = [dict({k: v for k, v in x.items() if k != "chemin"}, id=i) for i, x in self.trouvees.items()]
        return dict(possible=True, dossier=dossier, meme_disque=meme_disque, copies=liste, travail=self.travail, trouvees=trouvees,
                    erreur=erreur, alerte=bool(dossier and r.get("erreur") and depuis > ALERTE))

    # --- Copie

    def signature(self):
        """Change dès qu'un classeur est enregistré, par Cryothèque ou par Excel ; ne lit pas leur contenu."""
        def etat(p):
            try:
                s = p.stat()
                return f"{s.st_mtime_ns}:{s.st_size}"
            except FileNotFoundError:
                return "absent"
        # Une empreinte courte : avec un classeur par appareil, la liste complète gonflerait les réglages.
        return hashlib.sha256("|".join(etat(p) for _, p in sorted(lecture.chemins(self.source).items()))
                              .encode()).hexdigest()

    def a_faire(self):
        r = self.reglages()
        return bool(r.get("dossier")) and r.get("signature") != self.signature()

    def copier(self, delai=None):
        r = self.reglages()
        if not r.get("dossier"):
            raise Erreur("USAGE", "Choisissez d'abord un dossier de sauvegarde.")
        if not Path(r["dossier"]).is_dir():
            raise Erreur("INTROUVABLE", "Le dossier de sauvegarde est introuvable. Branchez le disque ou "
                         "reconnectez le serveur ; la copie sera retentée.")
        signature = self.signature()
        with self.seul:
            contenu = sauvegarde.rassembler(self.source, telle_quelle=True, etats=False)
        rangement = self.rangement()
        rangement.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cryo-copie-") as provisoire:
            locale = Path(provisoire) / "copie.zip"
            sauvegarde.ecrire(locale, *contenu)
            arrivee = rangement / f"{datetime.now():%Y-%m-%d %Hh%M}.zip"
            partielle = rangement / f".{os.getpid()}.partiel"
            try:
                shutil.copyfile(locale, partielle)
                if stockage.empreinte_fichier(partielle) != stockage.empreinte_fichier(locale):
                    raise Erreur("ERREUR", "La copie relue n'est pas identique à l'original. Elle n'a pas été gardée.")
                stockage.remplacer(partielle, arrivee)
            finally:
                partielle.unlink(missing_ok=True)
        sauvegarde.copier_etats(self.source, rangement, contenu[1]["etats"], delai)
        self.regler(signature=signature, faite=time.time(), erreur="")
        noms = {p.name for p in self.archives()}
        for nom in noms - a_garder(noms):
            with contextlib.suppress(OSError):
                (rangement / nom).unlink()
        return arrivee

    def choisir(self, dossier):
        dossier = noms_reseau.preparer(Path(str(dossier).strip().strip('"')).expanduser())
        if not dossier.is_absolute() or not dossier.is_dir():
            raise Erreur("INTROUVABLE", "Ce dossier n'existe pas sur cet ordinateur.")
        dossier = dossier.resolve()
        for interdit in {self.racine, lecture.dossier_logiciel(self.source.resolve())}:
            if dossier == interdit or interdit in dossier.parents:
                raise Erreur("USAGE", "Choisissez un dossier hors de celui de l'inventaire : une copie rangée au même "
                             "endroit se perdrait avec lui.")
        self.regler(dossier=str(dossier), signature="", choisi=time.time(), faite=0, erreur="")

    # --- Reprise d'une copie, de cet ordinateur ou d'un autre

    def chercher(self, dossier):
        """Les sauvegardes d'un autre dossier : un ordinateur neuf n'en connaît aucune."""
        lues = reprise.chercher(dossier)
        self.trouvees = {reprise.identifiant(x["chemin"]): x for x in lues}
        if not lues:
            raise Erreur("INTROUVABLE", "Aucune sauvegarde de Cryothèque dans ce dossier.")

    def designee(self, ident):
        """Le fichier d'une copie que la page a montrée."""
        if self.raison:
            raise Erreur("USAGE", "La sauvegarde se règle sur l'ordinateur qui fait tourner Cryothèque.")
        connues = {reprise.identifiant(p): p for p in self.archives()} | {i: Path(x["chemin"]) for i, x in self.trouvees.items()}
        if ident not in connues:
            raise Erreur("INTROUVABLE", "Cette copie n'existe plus.")
        return connues[ident]

    # --- Travail en arrière-plan

    def _lancer(self, travail, fonction):
        with self.verrou:
            if self.travail:
                return
            self.travail, self.erreur = travail, None

        def faire():
            try:
                fonction()
            except Exception as e:  # la page doit toujours recevoir une explication
                self.erreur = (e.message if isinstance(e, Erreur) else "Ce dossier ne peut pas être lu." if "recherche" in (travail, self.travail) else
                               "Le dossier de sauvegarde refuse l'écriture ou n'a plus de place.")
                print(f"Sauvegarde : {e}", flush=True)
                if travail == "copie":
                    with contextlib.suppress(OSError):
                        self.regler(erreur=self.erreur)
            finally:
                self.travail = None
        self.fil = threading.Thread(target=faire, daemon=True)
        self.fil.start()

    def agir(self, demande):
        if self.raison:
            raise Erreur("USAGE", "La sauvegarde se règle sur l'ordinateur qui fait tourner Cryothèque.")
        action = demande.get("action")
        if action == "parcourir":
            def parcourir():
                choix = demander_dossier()
                if choix:
                    self.choisir(choix)
                    self.travail = "copie"
                    self.copier()
            self._lancer("choix", parcourir)
        elif action == "dossier":
            self.erreur = None
            self.choisir(demande.get("dossier") or "")
            self._lancer("copie", self.copier)
        elif action == "copier":
            self._lancer("copie", self.copier)
        elif action == "arreter":   # les copies déjà faites restent où elles sont
            self.erreur = None
            self.regler(dossier="", erreur="")
        elif action == "parcourir_reprise":
            def parcourir_reprise():
                choix = demander_dossier()
                if choix:
                    self.travail = "recherche"
                    self.chercher(choix)
            self._lancer("choix", parcourir_reprise)
        elif action == "chercher":
            self._lancer("recherche", lambda: self.chercher(demande.get("dossier")))
        else:
            raise Erreur("USAGE", "Action de sauvegarde inconnue.")
        return self.etat()

    def au_demarrage(self):
        if self.raison == "demo":
            return

        def veiller():
            time.sleep(AU_DEMARRAGE)
            while True:
                with contextlib.suppress(Exception):    # jamais bloquant : la prochaine vérification recommence
                    if time.time() - (self.reglages().get("faite") or 0) >= ENTRE_COPIES and self.a_faire():
                        self._lancer("copie", self.copier)
                time.sleep(ENTRE_VERIFICATIONS)
        threading.Thread(target=veiller, daemon=True).start()

    def a_la_fermeture(self):
        """Le travail du jour part avant l'arrêt ; un disque absent ne retient pas le programme."""
        with contextlib.suppress(Exception):
            if self.fil:
                self.fil.join(120)
            if self.a_faire() and Path(self.reglages()["dossier"]).is_dir():
                self._lancer("copie", lambda: self.copier(delai=20))
                self.fil.join(120)
