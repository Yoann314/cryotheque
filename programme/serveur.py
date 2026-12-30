"""Serveur d'interface : local par défaut, réseau privé seulement en mode partagé explicite."""

import contextlib
import json
import os
import errno
import functools
import gzip
import hashlib
import html
import re
import ipaddress
import secrets
import socket
import ssl
import sys
import threading
import time
import unicodedata
import urllib.request
import webbrowser
from pathlib import Path
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from . import accueil_differe, api, application, avis, copies, enchainement, etats, gestes, installation, labguru, lecture, lecture_rapide, mise_a_jour, noms_reseau, poste, presence, priorite, ressources, saisie, stockage, telephone, tournee, voisins
from .erreurs import Erreur
from .fenetre import ouvrir as fenetre_application

FICHIERS = {
    "/": ("index.html", "text/html"),
    "/chargement.js": ("chargement.js", "text/javascript"),
    "/mode-telephone.js": ("mode-telephone.js", "text/javascript"),
    "/lecteur-qr.js": ("lecteur-qr.js", "text/javascript"),
    "/telephone.js": ("telephone.js", "text/javascript"),
    "/presence.js": ("presence.js", "text/javascript"),
    "/preferences.js": ("preferences.js", "text/javascript"),
    "/importation.js": ("importation.js", "text/javascript"),
    "/scanner.js": ("scanner.js", "text/javascript"),
    "/piles.js": ("piles.js", "text/javascript"),
    "/deplacer.js": ("deplacer.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
    "/ecritures.js": ("ecritures.js", "text/javascript"),
    "/plan-a4.js": ("plan-a4.js", "text/javascript"),
    "/configuration.js": ("configuration.js", "text/javascript"),
    "/reglages.js": ("reglages.js", "text/javascript"),
    "/pages.js": ("pages.js", "text/javascript"),
    "/controle.js": ("controle.js", "text/javascript"),
    "/codes-externes.js": ("codes-externes.js", "text/javascript"),
    "/liste.js": ("liste.js", "text/javascript"),
    "/personnes.js": ("personnes.js", "text/javascript"),
    "/garde.js": ("garde.js", "text/javascript"),
    "/faire-place.js": ("faire-place.js", "text/javascript"),
    "/entretien.js": ("entretien.js", "text/javascript"),
    "/depart.js": ("depart.js", "text/javascript"),
    "/urgence.js": ("urgence.js", "text/javascript"),
    "/vue3d.js": ("vue3d.js", "text/javascript"),
    "/rangement.js": ("rangement.js", "text/javascript"),
    "/tableur.js": ("tableur.js", "text/javascript"),
    "/vue-excel.js": ("vue-excel.js", "text/javascript"),
    "/modeles-tubes.js": ("modeles-tubes.js", "text/javascript"),
    "/couleurs.js": ("couleurs.js", "text/javascript"),
    "/saisies.js": ("saisies.js", "text/javascript"),
    "/tableau-boite.js": ("tableau-boite.js", "text/javascript"),
    "/petits-tubes.js": ("petits-tubes.js", "text/javascript"),
    "/avis.js": ("avis.js", "text/javascript"),
    "/etiquettes.js": ("etiquettes.js", "text/javascript"),
    "/mise-a-jour.js": ("mise-a-jour.js", "text/javascript"),
    "/sauvegarde.js": ("sauvegarde.js", "text/javascript"),
    "/labguru.js": ("labguru.js", "text/javascript"),
    "/tournee.js": ("tournee.js", "text/javascript"),
    "/visite.js": ("visite.js", "text/javascript"),
    "/langues.js": ("langues.js", "text/javascript"),
    "/langues-v2.js": ("langues-v2.js", "text/javascript"),
    "/langues-complement.js": ("langues-complement.js", "text/javascript"),
    "/connexion.js": ("connexion.js", "text/javascript"),
    "/codes.js": ("codes.js", "text/javascript"),
    "/palettes.js": ("palettes.js", "text/javascript"),
    "/palettes.html": ("palettes.html", "text/html"),
    "/palettes-demo.js": ("palettes-demo.js", "text/javascript"),
    "/lib/three.module.min.js": ("lib/three.module.min.js", "text/javascript"),
    "/lib/RoundedBoxGeometry.js": ("lib/RoundedBoxGeometry.js", "text/javascript"),
    "/lib/RoomEnvironment.js": ("lib/RoomEnvironment.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/logo.png": ("logo.png", "image/png"),
    "/logo-sombre.png": ("logo-sombre.png", "image/png"),
    "/labguru.svg": ("labguru.svg", "image/svg+xml"),
    "/icone-ecran.png": ("icone-ecran.png", "image/png"),
}

TYPES_3D = {"js": "text/javascript", "json": "application/json", "html": "text/html"}

SANS_SIGNE_DE_VIE = 180  # s : onglet fermé, navigateur quitté (les onglets cachés battent au moins 1×/min)
APRES_FERMETURE = 12     # s : délai après la fermeture de l'onglet (laisse le temps de recharger)
FENETRE_FERMEE = 2       # s : la fenêtre du Mac n'existe plus, personne ne va recharger la page
FENETRE = "CRYOTHEQUE_FENETRE"      # numéro du programme qui montre la fenêtre du Mac
CLASSEURS_MAX = 240      # s : laissées aux classeurs à la fermeture ; le reste, noté, reprend à la prochaine ouverture
DERNIER_SOUFFLE = 10     # s : tout est fini ; au-delà, un fichier du serveur qui ne répond plus ne retient pas Python
APRES_CLASSEURS = 60     # s : classeurs à jour, la copie de sauvegarde et la mise à jour ont ce temps pour finir
ARRET_MAX = 300          # s après la fermeture de l'onglet : Python s'arrête, quoi qu'il attende encore


def contexte_utilisateur(mode, auteur, session=""):
    """Clé stable locale, ou propre à la connexion, sans exposer de nom d'utilisateur."""
    if mode == "partage":
        source = f"partage\0{session}"
    else:
        source = f"local\0{auteur}"
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:32]


def meme_secret(recu, attendu):
    """Comparaison à temps constant ; un accent dans le texte reçu ne la fait pas échouer."""
    return secrets.compare_digest(recu.encode("utf-8", "surrogatepass"), attendu.encode("utf-8"))


AUTRE_COMPTE = """<!doctype html><meta charset=utf-8><title>Cryothèque</title>
<p>Cryothèque est ouvert par une autre personne sur cet ordinateur. Ouvrez Cryothèque depuis votre propre session.</p>
<p>Someone else opened Cryothèque on this computer. Open Cryothèque from your own session.</p>"""


def _demande(corps):
    """La demande JSON d'une page, textes nettoyés (voir saisie.py) ; None si ce n'en est pas une."""
    def refuser(constante):
        raise ValueError(constante)     # NaN et Infinity ne sont pas du JSON
    try:
        lue = json.loads(corps, parse_constant=refuser)
        if isinstance(lue, dict) and isinstance(lue.get("parametres") or {}, dict):
            return saisie.propre(lue)
    except (ValueError, RecursionError):
        pass
    return None


def _en_octets(donnees):
    """Une réponse part toujours, même si un nom de fichier abîmé s'y trouve."""
    return json.dumps(donnees, ensure_ascii=False, default=str).encode("utf-8", "replace")


def scoper_index(contenu, inventaire_id, contexte):
    """Insère l'inventaire et le contexte de session dans les métadonnées de la page."""
    contenu = contenu.replace(b"__INVENTAIRE_ID__", html.escape(str(inventaire_id), quote=True).encode("utf-8"))
    return contenu.replace(b"__CONTEXTE_UTILISATEUR__", html.escape(str(contexte), quote=True).encode("utf-8"))


def lire_interface(nom):
    """Fichier de l'interface, sur le disque ou dans l'archive cryotheque.pyz."""
    return ressources.lire(f"interface/{nom}")


class Serveur(ThreadingHTTPServer):
    # La page demande une quarantaine de fichiers d'un coup : avec la file de 5 connexions prévue par
    # défaut, le système en refusait et la page restait parfois vide.
    request_queue_size = 128
    # Sous Windows, cette option laisserait deux programmes ouvrir le même port sans erreur.
    allow_reuse_address = os.name != "nt"
    ferme = False

    def shutdown(self):
        self.ferme = True       # une connexion gardée ouverte ne survit pas au partage que l'on arrête
        super().shutdown()


@functools.lru_cache(maxsize=256)
def _fichier_compresse(corps):
    """L'interface entière se compresse une fois, pas à chaque téléphone qui l'ouvre."""
    return gzip.compress(corps, 6)


def securiser(serveur, contexte):
    """Chiffre un serveur déjà créé. La négociation attend la première lecture, dans le fil de la demande :
    un client lent ou muet ne bloque pas les autres."""
    serveur.socket = contexte.wrap_socket(serveur.socket, server_side=True, do_handshake_on_connect=False)


def creer(dossier, auteur, port=0, partager=False, code=None, hote=None, securise=False, verrou=None, vie=None, vue=None):
    """verrou, vie : ceux de l'application ouverte sur ce poste, quand ce serveur la double pour les téléphones.
    vue : dernier état connu (poste.py), montré le temps que l'inventaire se lise."""
    if partager and not securise:
        raise Erreur("USAGE", "Le mode partagé exige HTTPS et un certificat approuvé.")
    inventaire_id = vue["inventaire"] if vue else lecture.lire(dossier).inv.id
    a_montrer = [vue["etat"]] if vue else []
    jeton = secrets.token_urlsafe(24)
    un_a_la_fois = verrou or threading.Lock()
    suite, connus = enchainement.Enchainement(dossier), etats.Etats()
    annulation = application.SessionAnnulation()
    double = vie is not None
    vie = vie if double else dict(derniere=None, fermeture=None)  # heure de la dernière requête, de la dernière fermeture
    sessions = {}
    verrou_sessions = threading.Lock()
    tentatives = {}
    verrou_tentatives = threading.Lock()
    delai_session = 8 * 60 * 60
    code = code or (secrets.token_urlsafe(12) if partager else "")
    # Le mode partagé répond à d'autres postes : la mise à jour se fait sur celui qui le fait tourner.
    maj = None if partager else mise_a_jour.Suivi(dossier, auteur)
    copie = copies.Copies(dossier, un_a_la_fois, partage=partager)
    cahier = labguru.Labguru(dossier, partage=partager)
    mobiles = telephone.Telephones(dossier, un_a_la_fois, vie, partage=partager)

    def suivre():
        """Vrai si l'inventaire a changé de place : il est parfois rangé (installation.py) pendant que des pages sont ouvertes."""
        nonlocal dossier
        nouveau = lecture.dossier_inventaire(lecture.dossier_logiciel(dossier))
        if nouveau == Path(dossier):
            return False
        gestes.oublier(dossier)
        dossier = suite.dossier = cahier.dossier = mobiles.dossier = copie.source = nouveau
        return True

    session_locale = dict(jeton=jeton, auteur=auteur, annulation=annulation,
                          contexte_stockage=contexte_utilisateur("local", auteur))

    class Requete(BaseHTTPRequestHandler):
        # Une connexion du réseau qui n'envoie rien est rendue au bout de ce délai.
        timeout = 120 if partager else None
        # La page demande 80 fichiers : sur le réseau, une connexion chiffrée par fichier lui coûtait trois
        # allers-retours à chaque fois. Le navigateur garde donc les siennes ouvertes.
        protocol_version = "HTTP/1.1" if partager else "HTTP/1.0"

        def parse_request(self):
            if not super().parse_request():
                return False
            # Le corps d'une demande refusée n'est pas toujours lu : ce qui suit ne doit pas passer pour une autre.
            ferme = getattr(self.server, "ferme", False)       # la démonstration n'a pas de vrai serveur
            if ferme or self.command != "GET" or self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):
                self.close_connection = True
            if ferme:
                self.send_error(503)
                return False
            return True

        def log_message(self, *args):
            pass

        def handle_one_request(self):
            debut = time.monotonic()
            super().handle_one_request()
            if getattr(self, "path", None) and not self.path.startswith("/api/fermer"):
                vie["derniere"] = time.monotonic()
                # Une demande partie avant la fermeture et finie après ne rouvre pas la page.
                if vie["fermeture"] is not None and debut > vie["fermeture"]:
                    vie["fermeture"] = None

        def _repondre(self, statut, corps, type_, entetes=(), reprise=False):
            """reprise : le navigateur peut garder ce fichier et demander seulement s'il a changé (304)."""
            if reprise:
                etiquette = f'"{hashlib.sha256(corps).hexdigest()[:32]}"'
                entetes = (*entetes, ("ETag", etiquette))
                if self.headers.get("If-None-Match", "").removeprefix("W/") == etiquette:
                    statut, corps = 304, b""
            # Compression en réseau seulement : sur le poste lui-même, elle coûterait plus qu'elle ne rapporte.
            if (partager and len(corps) > 2048 and type_ != "text/html"
                    and "gzip" in self.headers.get("Accept-Encoding", "")):
                corps = _fichier_compresse(corps) if reprise and type_ != "application/json" else gzip.compress(corps, 5)
                entetes = (*entetes, ("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding"))
            self.send_response(statut)
            if self.close_connection:
                self.send_header("Connection", "close")
            if statut != 304:
                self.send_header("Content-Type", f"{type_}; charset=utf-8")
                self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-cache" if reprise and type_ != "application/json" else "no-store")
            self.send_header("Content-Security-Policy", f"default-src 'self'; connect-src {avis.connexions()}; img-src 'self' data:; "
                             "style-src 'self' 'unsafe-inline'; "
                             "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
            self._proteger()
            for cle, valeur in entetes:
                self.send_header(cle, valeur)
            self.end_headers()
            self.wfile.write(corps)

        def _proteger(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")

        def _json(self, donnees, statut=200, entetes=()):
            self._repondre(statut, _en_octets(donnees), "application/json", entetes)

        def _local(self):
            hote = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return hote in ("127.0.0.1", "localhost")

        def _client_autorise(self):
            if not partager:
                return self._local()
            try:
                adresse = ipaddress.ip_address(self.client_address[0].split("%", 1)[0])
                return adresse.is_private or adresse.is_loopback or adresse.is_link_local
            except ValueError:
                return False

        def _origine_valide(self):
            origine = urlparse(self.headers.get("Origin", ""))
            hote = self.headers.get("Host", "").casefold()
            schema = "https" if securise else "http"
            return origine.scheme == schema and origine.netloc.casefold() == hote

        def _session(self):
            if not self._client_autorise():
                return None
            if not partager:
                return session_locale
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
                ident = cookie.get("CryoSession").value if cookie.get("CryoSession") else ""
            except Exception:
                return None
            if not ident:
                return None
            maintenant = time.monotonic()
            with verrou_sessions:
                session = sessions.get(ident)
                if not session or maintenant - session["derniere"] > delai_session:
                    sessions.pop(ident, None)
                    return None
                session["derniere"] = maintenant
                return session

        def _jeton_valide(self, session):
            return session is not None and meme_secret(self.headers.get("X-Cryotheque", ""), session["jeton"])

        def _api(self, fonction, reprise=False, attendre=True, niveau=priorite.ECRAN):
            """attendre : passe après les autres demandes ; inutile à ce qui ne touche pas aux classeurs."""
            session = self._session()
            if not self._jeton_valide(session):
                return self._json(dict(erreur="SESSION_EXPIREE", message="La session a expiré. Rechargez la page."), 401)
            self._envoyer(*self._obtenir(fonction, session, attendre, niveau), reprise)

        def _envoyer(self, statut, corps, reprise=False):
            # L'envoi se fait hors du verrou : un poste au réseau lent ne bloque pas les autres.
            self._repondre(statut, corps, "application/json", reprise=reprise and statut == 200)

        def _obtenir(self, fonction, session, attendre=True, niveau=priorite.ECRAN):
            """(statut, réponse prête à partir) : une erreur reçoit toujours une explication."""
            try:
                with un_a_la_fois if attendre else contextlib.nullcontext(), priorite.niveau(niveau):
                    try:
                        resultat = stockage.avec_reprise(dossier, session["auteur"], fonction)
                    except Exception:
                        if not suivre():        # rangé entre-temps par le programme d'un collègue ?
                            raise
                        resultat = stockage.avec_reprise(dossier, session["auteur"], fonction)
                    return 200, _en_octets(resultat)
            except Erreur as e:
                statut, reponse = 409, dict(erreur=e.code, message=e.message, details=e.details)
            except Exception as e:
                statut, reponse = 500, dict(erreur="ERREUR", message=f"Erreur inattendue : {e}")
            return statut, _en_octets(reponse)

        def _enregistrer(self, demande, session, allegee):
            """Note le geste dans le carnet, ou l'écrit tout de suite s'il ne peut pas y passer."""
            carnet = gestes.de(dossier)
            note = []

            def noter(ecrit):
                note.append(carnet.noter(demande, session["auteur"], session["annulation"], ecrit))
                return note[-1] and allegee(note[-1])

            def ecrire(ecrit):
                with carnet.directement(demande) as issue, priorite.sans_ramassage():
                    reponse = api.agir_session(dossier, demande, session["auteur"], session["annulation"],
                                               pdf_en_arriere=True, ecrit=ecrit)
                    issue["applique"] = reponse.get("applique")
                    return allegee(reponse)

            def faire(ecrit):
                carnet.attendre()       # un collègue finit d'enregistrer : la page, elle, reste libre
                obtenu = self._obtenir(lambda: noter(ecrit), session)
                if obtenu[0] != 200 or note[-1] is not None:
                    return obtenu
                try:
                    carnet.vider()      # ceux d'avant d'abord, sans retenir les autres demandes
                except Erreur:
                    pass                # l'écriture dira pourquoi
                return self._obtenir(lambda: ecrire(ecrit), session, niveau=priorite.ECRITURE)
            self._envoyer(*suite.enregistrer(demande, lambda: api.operation_de(dossier, demande), faire))

        def _exporter(self, q, fabriquer=None):
            session = self._session()
            if not self._jeton_valide(session):
                return self._json(dict(erreur="SESSION_EXPIREE", message="La session a expiré. Rechargez la page."), 401)
            un = {k: v[0] for k, v in q.items()}
            try:
                with un_a_la_fois:
                    nom, corps, type_ = fabriquer() if fabriquer else api.exporter(
                        dossier, un.pop("format", "xlsx"), {k: un.get(k) for k in ("appareil", "boite", "tag", "q")}
                        | {"tubes": [x for x in un.get("tubes", "").split(",") if x],
                           "unite": un.get("unite", "C")})
            except Erreur as e:
                return self._json(dict(erreur=e.code, message=e.message), 409)
            except Exception as e:
                return self._json(dict(erreur="ERREUR", message=f"Erreur inattendue : {e}"), 500)
            self.send_response(200)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(corps)))
            # Un en-tête ne transporte que des lettres latines : un nom chinois ou coréen y voyage en %XX.
            simple = re.sub(r'[^ -~]|["\\]', "_", nom)
            self.send_header("Content-Disposition", f"attachment; filename=\"{simple}\"; filename*=UTF-8''{quote(unicodedata.normalize('NFC', nom))}")
            if self.close_connection:
                self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-store")
            self._proteger()
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):
            if not self._client_autorise():
                return self._repondre(403, b"", "text/plain")
            url = urlparse(self.path)
            if not partager and url.path in ("/", "/api/plan-boite-a4") and voisins.etranger(self):
                return self._repondre(403, AUTRE_COMPTE.encode(), "text/html")
            if url.path == "/deconnexion" and partager:
                session = self._session()
                if session:
                    cookie = SimpleCookie()
                    cookie.load(self.headers.get("Cookie", ""))
                    ident = cookie.get("CryoSession").value if cookie.get("CryoSession") else ""
                    with verrou_sessions:
                        sessions.pop(ident, None)
                return self._repondre(303, b"", "text/plain", (("Location", "/"),
                    ("Set-Cookie", "CryoSession=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")))
            if url.path == "/" and partager and not self._session():
                return self._repondre(200, lire_interface("connexion.html"), "text/html")
            if url.path == "/api/etat":
                session, demande = self._session(), parse_qs(url.query)
                connu, connue = demande.get("connu", [None])[0], next(iter(a_montrer), None)
                if connue and "premier" in demande and self._jeton_valide(session):
                    return self._json(dict(connus.preparer(connue, connu), provisoire=True))
                return self._api(lambda: connus.preparer(lecture_rapide.etat(dossier, session["annulation"].etat()), connu), reprise=True)
            if url.path == "/api/photo-boite":
                ident = parse_qs(url.query).get("id", [""])[0]
                return self._api(lambda: api.photo_boite(dossier, ident))
            if url.path == "/api/plan-boite-a4":
                session = self._session()
                if session is None:
                    return self._repondre(401, "Session expirée".encode("utf-8"), "text/plain")
                ident = parse_qs(url.query).get("id", [""])[0]
                try:
                    with un_a_la_fois:
                        document = api.plan_boite_a4(dossier, ident)
                    return self._repondre(200, document.encode("utf-8"), "text/html")
                except Erreur as e:
                    return self._repondre(409, (f"<!doctype html><meta charset=utf-8><title>Plan indisponible</title>"
                                               f"<p>{html.escape(e.message)}</p>").encode("utf-8"), "text/html")
            if url.path == "/api/photo-appareil":
                ident = parse_qs(url.query).get("id", [""])[0]
                return self._api(lambda: api.photo_appareil(dossier, ident))
            if url.path == "/api/recherche":
                parametres = parse_qs(url.query)
                q = parametres.get("q", [""])[0]
                mode = parametres.get("mode", ["et"])[0]
                anciens = parametres.get("anciens", ["0"])[0] in ("1", "oui", "true")
                session = self._session()
                if self._jeton_valide(session):     # un enregistrement en cours ne fait pas attendre une recherche
                    prevue = suite.prevoir(lambda lu, avant: api.chercher_prevu(dossier, q, mode, anciens, session["auteur"], lu, avant))
                    if prevue is not None:
                        return self._json(prevue)
                return self._api(lambda: api.chercher(dossier, q, mode, inclure_anciens=anciens))
            if url.path == "/api/classeurs":
                from . import vue_excel
                return self._api(lambda: vue_excel.classeurs(dossier))
            if url.path == "/api/feuille":
                from . import vue_excel
                un = {k: v[0] for k, v in parse_qs(url.query).items()}
                return self._api(lambda: vue_excel.feuille(dossier, un.get("classeur", ""), un.get("feuille", ""),
                                                           un.get("debut", "1")))
            if url.path == "/api/export":
                return self._exporter(parse_qs(url.query))
            if url.path == "/api/consultation":
                parametres = parse_qs(url.query)
                unite = parametres.get("unite", ["C"])[0]
                return self._exporter(parametres, lambda: api.consultation(dossier, unite=unite))
            if url.path == "/api/mise-a-jour":
                return self._api(lambda: maj.etat() if maj else dict(possible=False, raison="partage"), attendre=False)
            if url.path == "/api/avis":
                return self._api(lambda: avis.etat(maj.en_marche if maj else None), attendre=False)
            if url.path == "/api/sauvegarde":
                return self._api(copie.etat, attendre=False)
            if url.path == "/api/labguru":
                return self._api(cahier.etat, attendre=False)
            if url.path == "/api/telephone":
                return self._api(mobiles.etat, attendre=False)
            if url.path == "/api/battement":
                q = {cle: valeurs[0] for cle, valeurs in parse_qs(url.query).items()}
                session = self._session()
                return self._api(lambda: dict(autres=presence.de(dossier).signaler(
                    (session["jeton"], q.get("page", "")[:20]), session["auteur"], q.get("appareil"), q.get("boite"),
                    q.get("modifie") == "1", q.get("discret") == "1")), attendre=False)
            if url.path == "/api/ecritures":
                session = self._session()
                return self._api(lambda: gestes.de(dossier).etat(session["auteur"]), attendre=False)
            objet_3d = re.fullmatch(r"/(3d/(?:[a-z0-9-]+/)*[a-z0-9-]+\.(js|json|html))", url.path)
            if objet_3d:
                # Objets 3D, styles et galerie : un fichier par objet, rangés dans interface/3d/.
                try:
                    corps = lire_interface(objet_3d.group(1))
                except (FileNotFoundError, KeyError):
                    return self._repondre(404, b"Introuvable", "text/plain")
                return self._repondre(200, corps, TYPES_3D[objet_3d.group(2)], reprise=True)
            if url.path not in FICHIERS:
                return self._repondre(404, b"Introuvable", "text/plain")
            nom, type_ = FICHIERS[url.path]
            corps = lire_interface(nom)
            if nom == "index.html":
                # Un navigateur n'envoie pas d'en-tête en ouvrant la page : en local, la page
                # reçoit le jeton de la session locale ; en partage, il faut une session ouverte.
                session = self._session()
                if session is None:
                    if partager:
                        return self._repondre(200, lire_interface("connexion.html"), "text/html")
                    return self._repondre(403, b"Rechargez la page", "text/plain")
                corps = corps.replace(b"__JETON__", session["jeton"].encode())
                corps = corps.replace(b"__PARTAGE__", b"oui" if partager else b"non")
                corps = scoper_index(corps, inventaire_id, session["contexte_stockage"])
            self._repondre(200, corps, type_, reprise=nom != "index.html")

        def do_POST(self):
            url = urlparse(self.path)
            chemin = url.path
            if not self._client_autorise():
                return self._repondre(403, b"", "text/plain")
            if partager and chemin == "/api/connexion":
                if not self._origine_valide():
                    return self._json(dict(erreur="ORIGINE_REFUSEE", message="Origine de connexion refusée."), 403)
                try:
                    taille = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    taille = 0
                if taille <= 0 or taille > 8192:
                    return self._json(dict(erreur="FICHIERS_INVALIDES", message="Requête de connexion invalide."), 413)
                donnees = _demande(self.rfile.read(taille))
                if donnees is None:
                    return self._json(dict(erreur="FICHIERS_INVALIDES", message="Formulaire de connexion invalide."), 400)
                nom = " ".join(str(donnees.get("nom") or "").split())
                saisi = str(donnees.get("code") or "")
                ip = self.client_address[0]
                maintenant = time.monotonic()
                with verrou_tentatives:
                    for autre in [a for a, essais in tentatives.items() if not any(maintenant - t < 300 for t in essais)]:
                        del tentatives[autre]
                    recentes = tentatives[ip] = [t for t in tentatives.get(ip, []) if maintenant - t < 300]
                    if len(recentes) >= 10:
                        return self._json(dict(erreur="TROP_ESSAIS", message="Trop d'essais. Attendez cinq minutes."), 429)
                    recentes.append(maintenant)    # compté avant la vérification : cent essais simultanés n'en font pas cent
                nom_valide = (bool(nom) and len(nom) <= 60
                              and all(ord(c) >= 32 and ord(c) != 127 for c in nom)
                              and not nom.lstrip().startswith(("=", "+", "-", "@")))
                if not nom_valide or not meme_secret(saisi, code):
                    return self._json(dict(erreur="CONNEXION_REFUSEE", message="Code ou nom invalide."), 403)
                with verrou_tentatives:
                    if maintenant in tentatives.get(ip, []):
                        tentatives[ip].remove(maintenant)
                with verrou_sessions:
                    for ident, session in list(sessions.items()):
                        if maintenant - session["derniere"] > delai_session:
                            sessions.pop(ident, None)
                    if len(sessions) >= 1000:
                        return self._json(dict(erreur="TROP_SESSIONS", message="Trop de sessions actives."), 429)
                    ident = secrets.token_urlsafe(32)
                    sessions[ident] = dict(jeton=secrets.token_urlsafe(24), auteur=nom,
                        contexte_stockage=contexte_utilisateur("partage", nom, ident),
                        annulation=application.SessionAnnulation(), derniere=maintenant)
                return self._json(dict(ok=True), 200, (("Set-Cookie",
                    f"CryoSession={ident}; Path=/; Max-Age={delai_session}; HttpOnly; SameSite=Strict"
                    + ("; Secure" if securise else "")),))
            if chemin == "/api/fermer":  # navigator.sendBeacon : pas d'en-tête possible, jeton dans l'adresse
                session = self._session()
                ok = session is not None and meme_secret(parse_qs(url.query).get("jeton", [""])[0], session["jeton"])
                if ok and not double:    # fermer la page du téléphone ne ferme pas celle de l'ordinateur
                    vie["fermeture"] = time.monotonic()
                return self._repondre(204 if ok else 403, b"", "text/plain")
            if chemin not in ("/api/action", "/api/apercu", "/api/calcul", "/api/mise-a-jour",
                              "/api/sauvegarde", "/api/labguru", "/api/telephone", "/api/tournee", "/api/ecritures"):
                return self._repondre(403, b"", "text/plain")
            if partager and not self._origine_valide():
                return self._json(dict(erreur="ORIGINE_REFUSEE", message="Origine de requête refusée."), 403)
            session = self._session()
            if not self._jeton_valide(session):
                return self._json(dict(erreur="SESSION_EXPIREE", message="La session a expiré. Rechargez la page."), 401)
            try:
                taille = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._json(dict(erreur="FICHIERS_INVALIDES", message="Taille de requête invalide."), 400)
            if taille <= 0 or self.headers.get("Transfer-Encoding"):
                return self._json(dict(erreur="FICHIERS_INVALIDES", message="Taille de requête invalide."), 400)
            if taille > 36_000_000:
                erreur = '{"erreur":"FICHIERS_INVALIDES","message":"La requête dépasse 36 Mo."}'.encode("utf-8")
                return self._repondre(413, erreur,
                                      "application/json")
            demande = _demande(self.rfile.read(taille))
            if demande is None:
                return self._json(dict(erreur="FICHIERS_INVALIDES", message="Requête JSON invalide."), 400)
            if chemin == "/api/mise-a-jour":
                return self._api(lambda: mettre_a_jour(demande), attendre=False)
            if chemin == "/api/sauvegarde":
                return self._api(lambda: copie.agir(demande), attendre=False)
            if chemin == "/api/labguru":
                return self._api(lambda: cahier.agir(demande), attendre=False)
            if chemin == "/api/telephone":
                return self._api(lambda: mobiles.agir(demande), attendre=False)
            if chemin == "/api/ecritures":
                return self._api(lambda: gestes.de(dossier).agir(demande, session["auteur"]), attendre=False)
            if chemin == "/api/tournee":
                return self._api(lambda: tournee.agir(dossier, demande))
            if chemin == "/api/calcul":
                return self._api(lambda: api.calcul(dossier, demande))
            if chemin == "/api/apercu":
                return self._api(lambda: api.apercu_appareil(dossier, demande))

            if demande.get("action") == "reprendre_sauvegarde":     # la page désigne une copie montrée, jamais un chemin
                try:
                    demande["parametres"] = dict(fichier=str(copie.designee((demande.get("parametres") or {}).get("copie"))))
                except Erreur as e:
                    return self._json(dict(erreur=e.code, message=e.message), 409)

            def allegee(reponse):
                """L'état prévu ne voyage que par ce qui change dans la page qui le demande."""
                if isinstance(reponse, dict) and isinstance(reponse.get("etat"), dict):
                    return dict(reponse, etat=connus.preparer(reponse["etat"], demande.get("connu")))
                return reponse

            def agir():
                with priorite.sans_ramassage():
                    return allegee(api.agir_session(dossier, demande, session["auteur"], session["annulation"],
                                                    pdf_en_arriere=True))
            if demande.get("appliquer"):
                return self._enregistrer(demande, session, allegee)
            if chemin == "/api/action" and not demande.get("recu"):
                with priorite.niveau(priorite.ECRAN):
                    prevu = suite.prevoir(lambda lot, avant: api.prevoir(dossier, demande, session["auteur"], lot, avant))
                if prevu is not None:
                    return self._json(allegee(prevu))
                suite.attendre()
            self._api(agir)

    def mettre_a_jour(demande):
        if not maj:
            raise Erreur("USAGE", "La mise à jour se fait sur l'ordinateur qui fait tourner Cryothèque.")
        if demande.get("action") != "relancer":
            return maj.agir(demande)
        if not maj.etat().get("a_relancer"):
            raise Erreur("USAGE", "Cette version est déjà en marche.")

        def arreter():
            time.sleep(0.3)  # laisse partir la réponse
            gestes.fermer()     # tout part dans les classeurs, sans retenir la page
            with un_a_la_fois:  # jamais au milieu d'un enregistrement
                gestes.fermer()
                serveur.relance = True
                serveur.shutdown()
        threading.Thread(target=arreter).start()
        return dict(relance=True)

    serveur = Serveur((hote or ("0.0.0.0" if partager else "127.0.0.1"), port), Requete)
    serveur.jeton = jeton
    serveur.suite = suite
    serveur.vie = vie
    serveur.partage = partager
    serveur.maj, serveur.relance, serveur.copie, serveur.suivre = maj, False, copie, suivre
    serveur.code_partage = code
    serveur.reprendre = lambda auteur: gestes.de(dossier).reprendre(auteur)

    def garder_vue():
        """Ce que la page montrerait maintenant, pour la prochaine ouverture sur cet ordinateur."""
        if poste.loin(dossier):
            with verrou:
                etat, signature = lecture_rapide.etat(dossier), lecture_rapide.signature(dossier)
            poste.garder_vue(dossier, inventaire_id, etat, signature, vue)
    serveur.lu, serveur.garder_vue = a_montrer.clear, garder_vue

    def connectes(depuis):
        """Noms des personnes dont la page a donné signe de vie depuis moins de `depuis` secondes."""
        limite = time.monotonic() - depuis
        with verrou_sessions:
            return sorted({s["auteur"] for s in sessions.values() if s["derniere"] > limite})
    serveur.connectes = connectes
    return serveur


def a_quitter(vie, maintenant, sans_vie=SANS_SIGNE_DE_VIE, apres=APRES_FERMETURE):
    """Vrai quand plus aucun onglet n'est ouvert (fermé depuis `apres` s, ou muet depuis `sans_vie` s)."""
    if vie["derniere"] is None:  # la page n'a pas encore été chargée
        return False
    if vie["fermeture"] is not None and maintenant - vie["fermeture"] > apres:
        return True
    return maintenant - vie["derniere"] > sans_vie


def _fenetre_fermee():
    """Vrai quand la fenêtre du Mac qui a démarré ce programme n'existe plus, même si la page n'a pas pu le dire."""
    try:
        os.kill(int(os.environ[FENETRE]), 0)
    except (KeyError, ValueError, PermissionError):
        return False
    except OSError:
        return True
    return False


def _vie_de_la_page(serveur):
    """Ce que la page a dit, complété par la fenêtre : partie avant d'avoir rien affiché, elle ne préviendra jamais."""
    vie, maintenant = serveur.vie, time.monotonic()
    if os.name != "nt" and _fenetre_fermee():
        if vie["derniere"] is None:
            return True
        return a_quitter(vie, maintenant, sans_vie=70, apres=FENETRE_FERMEE)    # une autre page peut être ouverte ailleurs
    return a_quitter(vie, maintenant)


def _dernier_souffle(delai=DERNIER_SOUFFLE):
    """Tout est enregistré : Python attend encore ses lectures en cours, parfois pour toujours sur un serveur coupé."""
    def partir():
        sys.stdout.flush()
        os._exit(0)
    minuteur = threading.Timer(delai, partir)
    minuteur.daemon = True
    minuteur.start()


def _couperet(serveur, limite=ARRET_MAX, pas=5):
    """Onglet fermé depuis trop longtemps : un disque ou un serveur qui ne répond plus ne garde pas Python en vie.

    Rien n'est perdu : les gestes qui n'ont pas rejoint les classeurs sont notés, et repris à la prochaine ouverture.
    """
    depuis = None
    while not serveur.relance:
        if not _vie_de_la_page(serveur):
            depuis = None           # rouverte entre-temps
        elif depuis is None:
            depuis = time.monotonic()
        elif time.monotonic() - depuis > limite:
            _dernier_souffle(0)
            return
        time.sleep(pas)


def _surveiller(serveur):
    while True:
        time.sleep(1)
        if _vie_de_la_page(serveur) and not serveur.suite.occupe():
            if gestes.en_attente():
                print("Onglet fermé : Cryothèque finit de mettre les classeurs à jour.", flush=True)
            gestes.fermer(CLASSEURS_MAX)    # ce qui ne peut pas y aller (Excel ouvert) reste noté pour la prochaine ouverture
            if not _vie_de_la_page(serveur) or serveur.suite.occupe():
                continue            # rouverte entre-temps
            print("Onglet fermé : Cryothèque s'arrête.", flush=True)
            serveur.shutdown()
            return


REPRISE_CONVERSION = 30      # s, quand un classeur à convertir est ouvert dans Excel


def preparer_classeurs(dossier, verrou, pyz=None, suivre=lambda: None, ensuite=lambda: None, lire=None):
    """Met les classeurs à niveau pendant que la page s'affiche déjà : ses lectures attendent sous le même verrou.

    Répondre d'abord, convertir ensuite : la mise à jour ne remet la version précédente que si celle-ci n'a pas
    répondu, et l'inventaire est alors encore dans la forme que cette précédente sait lire.
    lire : la page montre déjà le dernier état connu ; le vrai se lit d'abord, et passe avant le reste.
    """
    pris = threading.Event()

    def faire():
        if lire:
            with verrou:
                pris.set()
                try:
                    lire()
                except Exception as e:      # la page recevra la même explication en demandant l'inventaire
                    print(f"Lecture de l'inventaire : {e}", flush=True)
            time.sleep(.3)                  # la page, qui attendait cette lecture, passe avant la suite
        while True:
            with verrou:
                pris.set()
                try:
                    mettre_a_niveau(dossier)
                    if pyz:
                        installation.ranger_inventaire(pyz, dossier)
                        suivre()
                    break
                except Exception as e:      # jamais bloquant : la prochaine écriture les mettra à niveau
                    print(f"Mise à niveau des classeurs reportée : {e}", flush=True)
                    if getattr(e, "code", "") not in ("EXCEL_OUVERT", "VERROUILLE"):
                        break
            time.sleep(REPRISE_CONVERSION)
        try:
            ensuite()
        except Exception as e:
            print(f"Préparation à finir plus tard : {e}", flush=True)
        if pyz:
            try:
                installation.entretenir(pyz)
            except Exception as e:          # un lanceur ou un guide tenu ouvert : la prochaine fois
                print(f"Rangement des lanceurs reporté : {e}", flush=True)
    threading.Thread(target=faire, name="mise-a-niveau", daemon=True).start()
    pris.wait()


def mettre_a_niveau(dossier):
    """Classeurs d'une version précédente : convertis une fois, après sauvegarde. Refait la page d'entrée au besoin."""
    from . import accueil_differe
    from .excel import convertir_ancien, mettre_a_niveau_numerotation, redessiner
    inventaire = lecture.dossier_inventaire(dossier)
    if mettre_a_niveau_numerotation(inventaire):
        print("Numérotation des niveaux migrée du bas vers le haut (sauvegarde créée).", flush=True)
    if convertir_ancien(inventaire):
        print("Classeurs rangés : un dossier par pièce, un Excel par appareil (anciens classeurs sauvegardés).", flush=True)
    if redessiner(inventaire):
        print("Classeurs refaits avec l'allure de cette version (anciens classeurs sauvegardés).", flush=True)
    accueil_differe.verifier(inventaire)


def entretenir(dossier, auteur):
    """Une version posée à la fermeture prépare classeurs, lanceurs et guides : l'ouverture suivante n'attend rien."""
    stockage.avec_reprise(dossier, auteur, lambda: api.etat(dossier))
    mettre_a_niveau(dossier)
    pyz = mise_a_jour.Suivi(dossier).pyz
    if pyz:
        installation.ranger_inventaire(pyz, dossier, auteur)
        installation.entretenir(pyz)
    noms_reseau.garder_python_ensuite(attendre=True)


def _ouvertes():
    return copies.dossier_personnel() / "ouvertes.json"


def _cle_ouverte(dossier):
    return str(lecture.dossier_logiciel(Path(dossier).resolve()))


def deja_ouverte(dossier):
    """Adresse de Cryothèque si elle est déjà ouverte sur cet inventaire et cet ordinateur, sinon None."""
    try:
        adresse = json.loads(_ouvertes().read_text(encoding="utf-8")).get(_cle_ouverte(dossier))
        if not re.fullmatch(r"http://127\.0\.0\.1:\d+/", adresse or ""):
            return None
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(adresse, timeout=5) as r:
            return adresse if b"Cryoth" in r.read() else None
    except (OSError, ValueError, AttributeError):
        return None


def noter_ouverte(dossier, adresse):
    try:
        try:
            lues = json.loads(_ouvertes().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lues = {}
        lues = {d: a for d, a in (lues.items() if isinstance(lues, dict) else ()) if a != adresse}
        _ouvertes().write_text(json.dumps({**lues, _cle_ouverte(dossier): adresse}, ensure_ascii=False),
                               encoding="utf-8")
    except OSError:
        pass            # sans cette note, un second double-clic ouvre un second programme, comme avant


def _montrer(adresse, fenetre):
    if not (fenetre and fenetre_application(adresse)):
        webbrowser.open(adresse)


def ouvrir(dossier, auteur, port=0, navigateur=True, arret_auto=False, fenetre=False, essai=False):
    if fenetre and navigateur and not (port or essai):
        adresse = deja_ouverte(dossier)
        if adresse:
            print(f"Cryothèque est déjà ouverte : {adresse}", flush=True)
            _montrer(adresse, fenetre)
            return
    vue = None if port or essai else poste.derniere_vue(dossier)
    lire = lambda: api.etat(dossier)  # échoue tout de suite si le dossier n'est pas un inventaire
    if not vue:
        print("Lecture de l'inventaire…", flush=True)
        lire() if essai else stockage.avec_reprise(dossier, auteur, lire)
    if essai:  # demandé par la mise à jour avant de poser cette version : rien n'est ouvert ni modifié
        for nom in ("index.html", "app.js", "3d/catalogue.json"):
            lire_interface(nom)
        print("Cette version sait ouvrir l'inventaire.")
        return
    verrou = threading.Lock()
    if port:
        serveur = creer(dossier, auteur, port, verrou=verrou)
    else:
        # Une origine stable permet au navigateur de retrouver une écriture
        # mise en attente si le serveur local doit être relancé.
        serveur = None
        for port_local in range(8765, 8800):
            try:
                serveur = creer(dossier, auteur, port_local, verrou=verrou, vue=vue)
                break
            except OSError as e:
                if e.errno != errno.EADDRINUSE:
                    raise
        if serveur is None:
            serveur = creer(dossier, auteur, 0, verrou=verrou, vue=vue)

    def lire_enfin():
        try:
            stockage.avec_reprise(dossier, auteur, lambda: lecture_rapide.etat(dossier))
        finally:
            serveur.lu()

    def ensuite():
        try:
            serveur.reprendre(auteur)
        finally:
            gestes.de(dossier).ouverture = False
        serveur.garder_vue()
    gestes.de(dossier).ouverture = True     # la page redemande jusqu'à savoir ce qui a été repris ou écarté
    preparer_classeurs(dossier, verrou, serveur.maj.pyz, serveur.suivre, ensuite, lire_enfin if vue else None)
    adresse = f"http://127.0.0.1:{serveur.server_address[1]}/"
    print(f"Cryothèque est ouverte : {adresse}")
    print("Elle s'arrêtera seule quand vous fermerez l'onglet." if arret_auto
          else "Laissez cette fenêtre ouverte. Pour quitter : Ctrl + C.", flush=True)
    if navigateur:
        _montrer(adresse, fenetre)
    noter_ouverte(dossier, adresse)
    if arret_auto:
        threading.Thread(target=_surveiller, args=(serveur,), daemon=True).start()
        threading.Thread(target=_couperet, args=(serveur,), daemon=True).start()
    serveur.maj.au_demarrage()
    serveur.copie.au_demarrage()
    noms_reseau.garder_python_ensuite()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nFermé.")
    finally:
        serveur.server_close()
        gestes.fermer(CLASSEURS_MAX if arret_auto else gestes.PATIENCE)
        with contextlib.suppress(Exception):
            serveur.garder_vue()
    if not serveur.relance:
        if arret_auto:
            _dernier_souffle(APRES_CLASSEURS)       # copie et mise à jour se finissent, ou se refont la prochaine fois
        accueil_differe.vider()
        serveur.copie.a_la_fermeture()
        serveur.maj.a_la_fermeture()
        if arret_auto:
            _dernier_souffle()
    if serveur.relance and not serveur.maj.relancer(serveur.server_address[1], arret_auto):
        raise Erreur("ERREUR", "Cryothèque n'a pas pu se relancer. Rouvrez-la par son icône.")


def partager(dossier, port=8765, certificat=None, cle_privee=None):
    """Sert explicitement l'application aux clients du réseau privé, jusqu'à Ctrl+C."""
    if not certificat or not cle_privee:
        raise Erreur("USAGE", "Le mode partagé exige --certificat et --cle-privee.")
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        contexte.load_cert_chain(certfile=certificat, keyfile=cle_privee)
    except (OSError, ssl.SSLError) as e:
        raise Erreur("USAGE", f"Certificat HTTPS invalide : {e}") from e
    stockage.avec_reprise(dossier, "Cryothèque", lambda: api.etat(dossier))
    mettre_a_niveau(dossier)
    serveur = creer(dossier, "", port, partager=True, securise=True)
    try:
        securiser(serveur, contexte)
    except (OSError, ssl.SSLError):
        serveur.server_close()
        raise
    adresse_port = serveur.server_address[1]
    adresses = set()
    try:
        resultats = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        resultats = []
    for resultat in resultats:
        adresse = resultat[4][0]
        try:
            ip = ipaddress.ip_address(adresse)
            if (ip.is_private or ip.is_link_local) and not ip.is_loopback:
                adresses.add(adresse)
        except ValueError:
            continue
    print("Mode partagé local démarré. Laissez cette fenêtre ouverte ; Ctrl+C arrête le serveur.", flush=True)
    for adresse in sorted(adresses):
        print(f"Adresse : https://{adresse}:{adresse_port}/", flush=True)
    if not adresses:
        print("Aucune adresse privée détectée automatiquement ; consultez la configuration réseau de ce poste.",
              flush=True)
    print(f"Code d'accès temporaire : {serveur.code_partage}", flush=True)
    print("HTTPS actif ; les navigateurs doivent faire confiance au certificat présenté.", flush=True)
    print("Le code et les sessions ne sont gardés qu'en mémoire.", flush=True)
    serveur.copie.au_demarrage()
    serveur.reprendre("Cryothèque")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nMode partagé arrêté.", flush=True)
    finally:
        serveur.server_close()
        gestes.fermer()
    serveur.copie.a_la_fermeture()
