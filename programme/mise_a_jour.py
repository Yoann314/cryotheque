"""Mises à jour depuis GitHub : logiciel/cryotheque.pyz change, jamais les classeurs.

Le programme posé remet ensuite à jour ce qui l'entoure : lanceurs et guides à l'ouverture (installation.py), et le Python
de ce système (python_portable.py) quand il en connaît un plus récent.

Le programme et son interface tiennent dans ce fichier. GitHub publie à côté une fiche (mise-a-jour.json)
avec sa date et son empreinte. Une version est reçue et essayée sur le disque de ce poste ; elle n'est posée dans le
dossier partagé qu'après avoir ouvert l'inventaire. La précédente reste à côté, pour y revenir.

Quand une version change la forme des classeurs, elle les convertit elle-même à sa première ouverture, une fois
qu'elle répond : un démarrage manqué laisse l'inventaire tel que la version précédente sait le lire.
"""
import hashlib
import http.client
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from . import __version__, lecture, noms_reseau, python_portable, ressources, stockage
from .erreurs import Erreur

DEPOT = "https://github.com/Yoann314/cryotheque/releases/download/"
# stable : versions décidées une par une. essai : chaque enregistrement qui a passé les tests.
CANAUX = {"stable": "downloads/", "essai": "trial/"}
NOUVEAUTES = "programme/nouveautes.json"
LANGUES = ("fr", "en", "de", "es", "zh", "ko")
FICHE = "mise-a-jour.json"
PROGRAMME = "cryotheque.pyz"
PRECEDENT = "cryotheque.precedent.pyz"
REGLAGES = "mise-a-jour.json"
VERROU = "mise-a-jour.verrou"
TAILLE_MAX = 100_000_000
VERROU_PERIME = 15 * 60      # s : une installation interrompue ne bloque pas les suivantes
ESSAI_MAX = 180              # s : ouverture à l'essai, lente depuis un dossier du serveur
AU_DEMARRAGE = 4             # s : laisse d'abord la page s'afficher
ENTRE_RECHERCHES = 24 * 3600
FERMETURE_MAX = 2 * 60      # s : une mise à jour en cours se termine avant l'arrêt, sans le retenir pour toujours
CERTIFICATS = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def source(canal="stable"):
    """Adresse des publications ; une autre n'est acceptée que sur ce poste, pour les tests."""
    test = os.environ.get("CRYOTHEQUE_SOURCE_MAJ", "")
    prive = urlparse(test).scheme == "http" and urlparse(test).hostname == "127.0.0.1"
    return (test if prive else DEPOT) + CANAUX[canal]


def nettoyer_nouveautes(liste):
    """Ne garde que du texte court : la fiche vient du réseau et s'affiche telle quelle."""
    propres = []
    for entree in (liste if isinstance(liste, list) else [])[:12]:
        if not isinstance(entree, dict) or not isinstance(entree.get("notes"), list):
            continue
        notes = [{l: n[l][:400] for l in LANGUES if isinstance(n.get(l), str)}
                 for n in entree["notes"][:20] if isinstance(n, dict)]
        propres.append(dict(version=str(entree.get("version") or "")[:20], notes=[n for n in notes if n]))
    return propres


def nouveautes(archive=None):
    """Nouveautés inscrites dans un cryotheque.pyz, ou dans le programme en marche."""
    try:
        if archive:
            with zipfile.ZipFile(archive) as z:
                return nettoyer_nouveautes(json.loads(z.read(NOUVEAUTES)))
        return nettoyer_nouveautes(json.loads(ressources.lire(NOUVEAUTES)))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return []


def inedites(liste, connues):
    """Ce que cette liste annonce et que l'autre ne disait pas encore."""
    deja = {n.get("fr") for e in connues for n in e["notes"]}
    restes = [dict(e, notes=[n for n in e["notes"] if n.get("fr") not in deja]) for e in liste]
    return [e for e in restes if e["notes"]]


def edition(archive):
    """Version, date et enregistrement git inscrits dans un cryotheque.pyz à sa fabrication."""
    try:
        with zipfile.ZipFile(archive) as z:
            return json.loads(z.read("programme/edition.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return dict(version=__version__, date="", commit="")


def _contexte():
    contexte = ssl.create_default_context()
    if sys.platform != "win32" and not contexte.cert_store_stats()["x509_ca"]:
        for chemin in CERTIFICATS:  # Python portable : les certificats du système ne sont pas toujours trouvés
            if os.path.exists(chemin):
                contexte.load_verify_locations(cafile=chemin)
                break
    return contexte


def _ouvrir(nom, canal="stable"):
    return _ouvrir_adresse(source(canal) + nom)


def _ouvrir_adresse(adresse):
    prive = adresse.startswith("http://127.0.0.1")
    demande = urllib.request.Request(adresse, headers={"User-Agent": "Cryotheque", "Cache-Control": "no-cache"})
    try:
        if prive:
            return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(demande, timeout=20)
        reponse = urllib.request.urlopen(demande, timeout=20, context=_contexte())
    except (OSError, ValueError) as e:  # URLError et HTTPError sont des OSError
        raise Erreur("MAJ_INJOIGNABLE", "GitHub ne répond pas. Vérifiez la connexion à Internet, puis réessayez.",
                     [str(e)]) from e
    if urlparse(reponse.url).scheme != "https":
        reponse.close()
        raise Erreur("MAJ_REFUSEE", "La mise à jour ne vient pas d'une adresse sûre : elle est refusée.")
    return reponse


def lire_fiche(canal="stable"):
    with _ouvrir(FICHE, canal) as reponse:
        try:
            fiche = json.loads(reponse.read(100_000))
            correcte = (fiche["format"] == 1 and isinstance(fiche["version"], str)
                        and isinstance(fiche["commit"], str) and isinstance(fiche["date"], str)
                        and len(fiche["date"]) == 20 and isinstance(fiche["sha256"], str)
                        and len(fiche["sha256"]) == 64 and type(fiche["taille"]) is int
                        and 0 < fiche["taille"] <= TAILLE_MAX)
        except (ValueError, KeyError, TypeError):
            correcte = False
        except (OSError, http.client.HTTPException) as e:
            raise Erreur("MAJ_INJOIGNABLE", "GitHub ne répond pas. Vérifiez la connexion à Internet, puis réessayez.",
                         [str(e)]) from e
    if not correcte:
        raise Erreur("MAJ_REFUSEE", "La fiche de mise à jour publiée est illisible. Réessayez plus tard.")
    return dict({k: fiche[k] for k in ("version", "date", "commit", "taille", "sha256")}, canal=canal,
                nouveautes=nettoyer_nouveautes(fiche.get("nouveautes")))


def telecharger(fiche, cible, avancer=lambda part: None):
    empreinte, recu = hashlib.sha256(), 0
    try:
        with _ouvrir(PROGRAMME, fiche.get("canal", "stable")) as reponse, open(cible, "wb") as f:
            while True:
                bloc = reponse.read(1 << 16)
                if not bloc:
                    break
                recu += len(bloc)
                if recu > fiche["taille"]:
                    break
                empreinte.update(bloc)
                f.write(bloc)
                avancer(recu / fiche["taille"])
            f.flush()
            os.fsync(f.fileno())
    except PermissionError:
        raise
    except (OSError, http.client.HTTPException) as e:
        raise Erreur("MAJ_INJOIGNABLE", "Le téléchargement s'est interrompu. Rien n'a été changé.", [str(e)]) from e
    if recu != fiche["taille"] or empreinte.hexdigest() != fiche["sha256"]:
        raise Erreur("MAJ_REFUSEE", "Le fichier reçu n'est pas celui qui est annoncé : il est refusé. Rien n'a été changé.")


def commande(pyz, dossier, *suite, python=None):
    return [str(python or sys.executable), "-I", str(noms_reseau.natif(pyz)), "-d", str(noms_reseau.natif(dossier)), "ouvrir", *suite]


def essayer(pyz, dossier, refus="La nouvelle version n'a pas réussi à ouvrir cet inventaire : elle n'est pas installée.",
            python=None):
    """Ce programme doit savoir ouvrir cet inventaire, avec le Python de ce poste, avant d'être posé."""
    try:
        essai = subprocess.run(commande(pyz, dossier, "--essai", python=python), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=ESSAI_MAX, creationflags=SANS_FENETRE)
        code, sortie = essai.returncode, essai.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as e:
        code, sortie = 1, str(e)
    if code:
        raise Erreur("MAJ_REFUSEE", refus, [sortie[-800:]])


def copier(source, cible, empreinte):
    """Copie vers le dossier partagé, relue : un réseau qui coupe ne laisse pas un programme tronqué."""
    shutil.copyfile(source, cible)
    if hashlib.sha256(cible.read_bytes()).hexdigest() != empreinte:
        raise Erreur("MAJ_REFUSEE", "La copie vers le dossier du logiciel est incomplète. Rien n'a été changé ; réessayez.")


class Suivi:
    """Mises à jour d'une installation, vues par le programme en marche."""

    def __init__(self, dossier, auteur=""):
        archive = ressources.posee()
        # Celui du logiciel, jamais logiciel/inventaire : une version d'avant ce rangement doit s'y arrêter sans rien lire.
        self.dossier, self.auteur = lecture.dossier_logiciel(dossier), auteur
        self.pyz = noms_reseau.lisible(Path(archive).resolve()) if archive and Path(archive).name == PROGRAMME else None
        self.raison = ("demo" if sys.platform == "emscripten" else None if self.pyz else "source")
        self.en_marche = edition(Path(ressources.archive() or self.pyz)) if self.pyz else dict(version=__version__, date="", commit="")
        self.verrou = threading.Lock()
        self.fil = None
        self.travail = None         # « recherche », « telechargement », « essai », « pose »
        self.part = 0
        self.publiee = None
        self.verifiee = None        # heure de la dernière recherche réussie
        self.erreur = None
        self.fige = False
        self.lus = {}               # fichier → (repère, version, nouveautés) : relu seulement s'il a changé
        self.connues = nouveautes()

    # --- Réglages, communs à toute l'équipe qui partage ce dossier

    @property
    def base(self):
        return self.pyz.parent

    def reglages(self):
        try:
            lus = json.loads((self.base / REGLAGES).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lus = {}
        lus = lus if isinstance(lus, dict) else {}
        return dict(automatique=lus.get("automatique") is not False, ignorer=str(lus.get("ignorer") or ""),
                    echec=str(lus.get("echec") or ""), python_echec=str(lus.get("python_echec") or ""), canal=lus["canal"] if lus.get("canal") in CANAUX else "stable")

    def regler(self, **changements):
        temporaire = self.base / f".{REGLAGES}.{os.getpid()}.tmp"
        temporaire.write_text(json.dumps({**self.reglages(), **changements}, ensure_ascii=False, indent=1),
                              encoding="utf-8")
        stockage.remplacer(temporaire, self.base / REGLAGES)

    # --- État montré par l'onglet

    def installee(self):
        """Version du fichier posé : un collègue a pu le mettre à jour pendant que ce programme tournait."""
        return self._lire(self.pyz)[0]

    def _lire(self, archive):
        try:
            s = archive.stat()
        except OSError:
            return None, []
        repere = (s.st_mtime_ns, s.st_size, s.st_ino)
        if self.lus.get(archive, (None,))[0] != repere:
            self.lus[archive] = (repere, edition(archive), nouveautes(archive))
        return self.lus[archive][1:]

    def etat(self):
        if not self.pyz:
            return dict(possible=False, raison=self.raison, version=self.en_marche, connues=self.connues)
        (installee, posees), reglages = self._lire(self.pyz), self.reglages()
        installee = installee or self.en_marche
        publiee = self.publiee
        ecartee = bool(publiee and publiee["commit"] and publiee["commit"] in (reglages["ignorer"], reglages["echec"]))
        nouvelle = bool(publiee and publiee["date"] > installee["date"])
        a_relancer = installee != self.en_marche
        return dict(possible=True, version=self.en_marche, installee=installee, canal=reglages["canal"],
                    connues=self.connues, nouveautes=inedites(publiee["nouveautes"] if nouvelle else
                                                              posees if a_relancer else [], self.connues),
                    a_relancer=a_relancer, automatique=reglages["automatique"],
                    echec=bool(reglages["echec"]), publiee=publiee and {k: publiee[k] for k in ("version", "date", "commit")},
                    nouvelle=nouvelle, ecartee=ecartee, verifiee=self.verifiee,
                    precedente=self._lire(self.base / PRECEDENT)[0],
                    python=python_portable.installee(self.base / "python", python_portable.systeme()),
                    travail=self.travail, part=round(self.part, 3), erreur=self.erreur)

    # --- Recherche et installation

    def rechercher(self):
        self.publiee = lire_fiche(self.reglages()["canal"])
        self.verifiee = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return self.publiee["date"] > self.installee()["date"]

    def _reserver(self):
        """Un seul poste installe à la fois dans un dossier partagé."""
        chemin = self.base / VERROU
        for _ in range(2):
            try:
                os.close(os.open(chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return chemin
            except FileExistsError:
                try:
                    if time.time() - chemin.stat().st_mtime < VERROU_PERIME:
                        break
                    chemin.unlink()
                except FileNotFoundError:
                    pass
        raise Erreur("MAJ_EN_COURS", "Une autre personne installe déjà la mise à jour. Réessayez dans quelques minutes.")

    def figer(self):
        """Charge tout le programme en mémoire : remplacer le fichier ne gêne plus celui qui tourne."""
        if not self.fige:
            ressources.figer()
            self.fige = True

    def installer(self):
        fiche = self.publiee
        verrou = self._reserver()
        nouveau = self.base / f".{PROGRAMME}.{os.getpid()}.nouveau"
        try:
            if fiche["date"] <= self.installee()["date"]:
                return
            self.travail, self.part = "telechargement", 0
            with tempfile.TemporaryDirectory(prefix="cryotheque-") as local:
                # Sur ce poste : l'essai n'attend pas le serveur, et le dossier partagé ne reçoit qu'un programme éprouvé.
                recu = Path(local) / PROGRAMME
                telecharger(fiche, recu, lambda part: setattr(self, "part", part))
                self.travail = "essai"
                essayer(recu, self.dossier)
                self.travail = "pose"
                copier(recu, nouveau, fiche["sha256"])
            self.figer()
            self._poser(nouveau)
            self.regler(ignorer="", echec="")
        finally:
            for reste in (nouveau, verrou):
                try:
                    stockage.insister(lambda chemin=reste: chemin.unlink())
                except OSError:
                    pass

    def poser_python(self):
        """Le Python de ce système, s'il en existe un plus récent. Il servira à l'ouverture suivante."""
        pythons, sys_ = self.base / "python", python_portable.systeme()
        # Une autre version du programme est déjà posée : c'est elle qui dira quel Python il lui faut.
        if (not python_portable.a_poser(pythons, sys_) or self.installee() != self.en_marche
                or self.reglages()["python_echec"] == f"{sys_} {python_portable.voulue()}"):
            return False
        verrou = self._reserver()

        def avancer(etape, part=0):
            self.travail, self.part = etape, part

        def ouvrir_avec(pyz, python):
            try:
                essayer(pyz, self.dossier, "Le nouveau Python n'a pas réussi à ouvrir cet inventaire : il n'est pas installé.",
                        python)
            except Erreur:      # inutile de le télécharger de nouveau chaque jour
                self.regler(python_echec=f"{sys_} {python_portable.voulue()}")
                raise
        try:
            python_portable.installer(self.pyz, sys_, _ouvrir_adresse, ouvrir_avec, avancer)
            return True
        finally:
            verrou.unlink(missing_ok=True)

    def _poser(self, nouveau):
        """L'ancien programme est d'abord copié à côté : à aucun moment le dossier n'est sans programme."""
        copie = self.base / f".{PROGRAMME}.{os.getpid()}.ancien"
        shutil.copy2(self.pyz, copie)
        shutil.copymode(self.pyz, nouveau)
        stockage.remplacer(copie, self.base / PRECEDENT)
        stockage.remplacer(nouveau, self.pyz)

    def revenir(self):
        """Échange le programme avec le précédent, et n'installe plus seul celui qu'on vient de quitter."""
        precedent = self.base / PRECEDENT
        if not precedent.exists():
            raise Erreur("INTROUVABLE", "Aucune version précédente n'est gardée.")
        verrou = self._reserver()
        try:
            self.travail = "essai"
            essayer(precedent, self.dossier, "La version précédente ne sait pas lire les classeurs d'aujourd'hui : "
                                             "elle n'est pas remise. Rien n'a été changé.")
            self.figer()
            quittee = self.installee()["commit"]
            copie = self.base / f".{PROGRAMME}.{os.getpid()}.retour"
            shutil.copy2(precedent, copie)
            self._poser(copie)
            self.regler(ignorer=quittee)
        finally:
            verrou.unlink()

    # --- Travail en arrière-plan

    def _lancer(self, fonction):
        with self.verrou:
            if self.travail:
                return
            self.travail, self.erreur = "recherche", None

        def faire():
            try:
                fonction()
            except PermissionError:
                self.erreur = "Le dossier du logiciel est protégé : ce poste ne peut pas le mettre à jour."
            except Erreur as e:
                self.erreur = e.message
                print(f"Mise à jour : {e.message} {' '.join(map(str, e.details))}", flush=True)
            except Exception as e:  # l'onglet doit toujours recevoir une explication
                self.erreur = "Une erreur inattendue a interrompu la mise à jour. Réessayez."
                print(f"Mise à jour : {e}", flush=True)
            finally:
                self.travail = None
        self.fil = threading.Thread(target=faire, daemon=True)
        self.fil.start()
        return self.fil

    def agir(self, demande):
        if not self.pyz:
            raise Erreur("USAGE", "Cette copie de Cryothèque ne se met pas à jour depuis cet onglet.")
        action = demande.get("action")
        if action == "rechercher":
            self._lancer(self.rechercher)
        elif action == "installer":
            self._lancer(lambda: self.installer() if self.rechercher() else self.poser_python())
        elif action == "revenir":
            self._lancer(self.revenir)
        elif action == "automatique":
            self.choisir(demande.get("canal") if demande.get("actif") else None)
            if demande.get("actif"):
                self._lancer(self.suivre)
        elif action == "canal" and demande.get("canal") in CANAUX:
            try:
                self.regler(canal=demande["canal"])
            except OSError as e:
                raise Erreur("USAGE", "Le dossier du logiciel est protégé : ce poste ne peut pas le mettre à jour.") from e
            self.publiee = None
            self._lancer(self.rechercher)
        else:
            raise Erreur("USAGE", "Action de mise à jour inconnue.")
        return self.etat()

    def choisir(self, canal):
        """Mises à jour automatiques de ce canal, ou aucune (None). Le choix vaut pour tout le dossier partagé."""
        reglages = self.reglages()
        if canal and canal not in CANAUX:
            raise Erreur("USAGE", "Action de mise à jour inconnue.")
        try:
            self.regler(automatique=bool(canal), canal=canal or reglages["canal"])
        except OSError as e:
            raise Erreur("USAGE", "Le dossier du logiciel est protégé : ce poste ne peut pas le mettre à jour.") from e
        if canal and canal != reglages["canal"]:
            self.publiee = None

    def suivre(self):
        """Installe la dernière version du canal, sauf celle qu'on a quittée ou qui n'a pas démarré."""
        reglages = self.reglages()
        if self.rechercher() and self.publiee["commit"] not in (reglages["ignorer"], reglages["echec"]):
            self.installer()
        else:
            self.poser_python()

    def au_demarrage(self):
        """Recherche à l'ouverture, puis une fois par jour ; installe si le réglage le permet."""
        if not self.pyz:
            return

        def veiller():
            time.sleep(AU_DEMARRAGE)
            self.figer()
            if sys.platform != "win32":
                python_portable.ranger_cet_ordinateur(
                    noms_reseau._cache() if sys.platform == "darwin" else
                    Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cryotheque")
            while True:
                if self.reglages()["automatique"]:
                    self._lancer(self.suivre)
                    # Sans réseau, un poste de labo n'a pas à voir une erreur qu'il n'a pas demandée.
                    while self.travail:
                        time.sleep(0.5)
                    self.erreur = None
                time.sleep(ENTRE_RECHERCHES)
        threading.Thread(target=veiller, daemon=True).start()

    def a_la_fermeture(self):
        """La fenêtre est fermée : la dernière version est posée, et prépare l'ouverture suivante en arrière-plan.

        Un poste sans réseau s'arrête aussitôt ; rien ne s'affiche, l'onglet des mises à jour dit où l'on en est."""
        if not self.pyz:
            return
        try:
            if self.fil:
                self.fil.join(FERMETURE_MAX)
            if self.reglages()["automatique"] and self._lancer(self.suivre):
                self.fil.join(FERMETURE_MAX)
            posee = self.installee()
            if posee and posee["date"] > self.en_marche["date"]:
                subprocess.Popen(commande(self.pyz, self.dossier, "--entretien"), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SANS_FENETRE,
                                 start_new_session=True)
        except Exception as e:      # le programme doit s'arrêter dans tous les cas
            print(f"Mise à jour à la fermeture : {e}", flush=True)

    # --- Relance

    def relancer(self, port, arret_auto):
        """Démarre le programme posé sur le même port ; s'il ne répond pas, remet le précédent."""
        if self._demarrer(port, arret_auto):
            return True
        precedent = self.base / PRECEDENT
        if not precedent.exists():
            return False
        print("La nouvelle version ne démarre pas : retour à la précédente.", flush=True)
        try:
            essayer(precedent, self.dossier)
            echec = self.installee()["commit"]
            copie = self.base / f".{PROGRAMME}.{os.getpid()}.retour"
            shutil.copy2(precedent, copie)
            stockage.remplacer(copie, self.pyz)
            self.regler(echec=echec)
        except (OSError, Erreur) as e:
            print(f"Retour impossible : {e}", flush=True)
            return False
        return self._demarrer(port, arret_auto)

    def _demarrer(self, port, arret_auto):
        suite = ["--port", str(port), "--sans-navigateur", "--fenetre", "--auteur", self.auteur]
        try:
            fils = subprocess.Popen(commande(self.pyz, self.dossier, *suite, *(["--arret-auto"] if arret_auto else [])),
                                    stdin=subprocess.DEVNULL, creationflags=SANS_FENETRE)
        except OSError:
            return False
        fin = time.monotonic() + ESSAI_MAX
        ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.monotonic() < fin and fils.poll() is None:
            try:
                with ouvreur.open(f"http://127.0.0.1:{port}/logo.png", timeout=5):
                    return True
            except OSError:
                time.sleep(0.3)
        if fils.poll() is None:
            fils.kill()
            fils.wait()
        return False
