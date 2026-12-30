"""Fenêtre de Cryothèque sur Mac : WebKit, livré avec le système. Aucun navigateur, rien à installer.

La fenêtre s'affiche tout de suite, avec le logo ; le programme démarre à côté, dans un second processus. Il peut
ainsi se relancer après une mise à jour, et finir copies et mise à jour une fois la fenêtre fermée.
AppKit et WebKit s'appellent en Objective-C : `Objet` en fait de simples appels Python.
"""

import base64
import ctypes
import json
import locale
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zlib
from pathlib import Path

from . import copies, noms_reseau, ressources

P = ctypes.c_void_p
CADRE = "org.cryotheque.fenetre"
TEXTES = {
    "fr": dict(attente="Ouverture de l'inventaire…", longue="Depuis un serveur, la première ouverture peut prendre quelques minutes.",
               echec="Cryothèque ne s'est pas ouverte. Montrez ce message à la personne qui l'a installée :",
               masquer="Masquer Cryothèque", autres="Masquer les autres", quitter="Quitter Cryothèque", fichier="Fichier",
               navigateur="Ouvrir dans le navigateur", fermer="Fermer la fenêtre", edition="Édition", annuler="Annuler",
               retablir="Rétablir", couper="Couper", copier="Copier", coller="Coller", tout="Tout sélectionner",
               presentation="Présentation", recharger="Recharger la page", agrandir="Agrandir", reduire="Réduire",
               taille="Taille réelle", ecran="Plein écran", fenetre="Fenêtre", placer="Placer dans le Dock"),
    "en": dict(attente="Opening the inventory…", longue="From a server, the first opening can take a few minutes.",
               echec="Cryothèque did not open. Show this message to the person who installed it:",
               masquer="Hide Cryothèque", autres="Hide Others", quitter="Quit Cryothèque", fichier="File",
               navigateur="Open in Browser", fermer="Close Window", edition="Edit", annuler="Undo", retablir="Redo",
               couper="Cut", copier="Copy", coller="Paste", tout="Select All", presentation="View",
               recharger="Reload Page", agrandir="Zoom In", reduire="Zoom Out", taille="Actual Size",
               ecran="Full Screen", fenetre="Window", placer="Minimize"),
}
ACCUEIL = """<!doctype html><meta charset="utf-8"><title>Cryothèque</title><style>
:root { color-scheme: light dark; --f: #eef4fa; --t: #14304c; --a: #2f74b5; --b: #cddae7; }
@media (prefers-color-scheme: dark) { :root { --f: #0a1238; --t: #e6eeff; --a: #8fb8ff; --b: #26356b; } }
body { margin: 0; height: 100vh; display: grid; place-content: center; justify-items: center; gap: 18px; cursor: default;
  background: var(--f); color: var(--t); font: 15px -apple-system, sans-serif; user-select: none; }
img { width: 132px; height: 132px; } strong { font-size: 24px; } p { margin: 0; min-height: 40px; text-align: center; opacity: .75; }
i { width: 180px; height: 4px; border-radius: 2px; overflow: hidden; background: var(--b); }
i::after { content: ""; display: block; width: 40%; height: 100%; background: var(--a); animation: a 1.4s ease-in-out infinite alternate; }
@keyframes a { to { transform: translateX(150%); } }
@media (prefers-reduced-motion: reduce) { i::after { animation: none; width: 100%; } }
</style><img src="data:image/png;base64,@LOGO@" alt=""><strong>Cryothèque</strong><i></i><p>@ATTENTE@</p>
<script>setTimeout(() => document.querySelector("p").append(document.createElement("br"), "@LONGUE@"), 6000)</script>"""
# La barre de titre prend la couleur de la page : la fenêtre est d'un seul tenant, en clair comme en sombre.
COULEUR = """(() => {
  let derniere = "";
  const dire = () => {
    const r = document.documentElement, fond = getComputedStyle(r).getPropertyValue("--carte").trim() || getComputedStyle(document.body).backgroundColor;
    const c = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d");
    c.fillStyle = fond; c.fillRect(0, 0, 1, 1);
    const [x, y, z] = c.getImageData(0, 0, 1, 1).data, m = JSON.stringify([x, y, z, r.dataset.theme === "sombre"]);
    if (m !== derniere) webkit.messageHandlers.cryotheque.postMessage(derniere = m);
  };
  if (window !== top || !document.documentElement.dataset.theme) return;
  dire();
  new MutationObserver(dire).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "data-palette"] });
})();"""


class Rectangle(ctypes.Structure):
    _fields_ = [(n, ctypes.c_double) for n in ("x", "y", "largeur", "hauteur")]


class Taille(ctypes.Structure):
    _fields_ = [("largeur", ctypes.c_double), ("hauteur", ctypes.c_double)]


class Bloc(ctypes.Structure):
    """Bloc Objective-C : la réponse que WebKit attend, à appeler une fois."""
    _fields_ = [("isa", P), ("options", ctypes.c_int), ("reserve", ctypes.c_int), ("appeler", P)]


def _charger():
    global objc, systeme
    objc, systeme = ctypes.CDLL("/usr/lib/libobjc.A.dylib"), ctypes.CDLL(None)
    for cadre in ("AppKit", "WebKit"):
        ctypes.CDLL(f"/System/Library/Frameworks/{cadre}.framework/{cadre}")
    for nom, retour, *types in (("objc_getClass", P, ctypes.c_char_p), ("sel_registerName", P, ctypes.c_char_p),
                                ("objc_allocateClassPair", P, P, ctypes.c_char_p, ctypes.c_size_t),
                                ("objc_registerClassPair", None, P),
                                ("class_addMethod", ctypes.c_bool, P, P, P, ctypes.c_char_p)):
        f = getattr(objc, nom)
        f.restype, f.argtypes = retour, types
    for nom in ("_Block_copy", "_Block_release"):
        f = getattr(systeme, nom)
        f.restype, f.argtypes = P if nom == "_Block_copy" else None, [P]


class Objet:
    """Un objet d'AppKit. `fenetre("setTitle:", "Cryothèque")` lui envoie ce message."""

    def __init__(self, adresse):
        self.adresse = adresse

    def __bool__(self):
        return bool(self.adresse)

    def __call__(self, message, *valeurs, retour=P):
        types, envoyees = [], []
        for v in valeurs:
            if isinstance(v, str):
                v = texte(v)
            if isinstance(v, Objet) or v is None:
                types.append(P)
                envoyees.append(v.adresse if v else None)
            else:
                types.append(ctypes.c_bool if isinstance(v, bool) else ctypes.c_long if isinstance(v, int)
                             else ctypes.c_double if isinstance(v, float) else type(v))
                envoyees.append(v)
        f = ctypes.CFUNCTYPE(retour, P, P, *types)(("objc_msgSend", objc))
        r = f(self.adresse, objc.sel_registerName(message.encode()), *envoyees)
        return Objet(r) if retour is P else r

    def sait(self, message):
        return self("respondsToSelector:", P(objc.sel_registerName(message.encode())), retour=ctypes.c_bool)

    def __str__(self):
        return (self("UTF8String", retour=ctypes.c_char_p) or b"").decode("utf-8", "replace") if self else ""


def classe(nom):
    return Objet(objc.objc_getClass(nom.encode()))


def texte(x):
    return Objet(ctypes.CFUNCTYPE(P, P, P, ctypes.c_char_p)(("objc_msgSend", objc))(
        classe("NSString").adresse, objc.sel_registerName(b"stringWithUTF8String:"), x.encode()))


def nouveau(nom):
    return classe(nom)("alloc")("init")


def tableau(objets):
    t = classe("NSMutableArray")("array")
    for o in objets:
        t("addObject:", o)
    return t


def repondre(bloc, *valeurs):
    """Appelle la réponse attendue par WebKit : un choix (entier) ou un objet."""
    types = [ctypes.c_long if isinstance(v, int) else P for v in valeurs]
    f = ctypes.CFUNCTYPE(None, P, *types)(Bloc.from_address(bloc).appeler)
    f(bloc, *(v.adresse if isinstance(v, Objet) else v for v in valeurs))


def locale_francaise():
    langues = classe("NSLocale")("preferredLanguages")
    premiere = str(langues("firstObject")) if langues else (locale.getlocale()[0] or "")
    return premiere.lower().startswith("fr")


def _nommer(nom):
    """Le menu et le Dock disent « Cryothèque », même quand macOS n'a vu démarrer que Python."""
    infos = classe("NSBundle")("mainBundle")("infoDictionary")
    if infos.sait("setObject:forKey:"):
        for cle, valeur in (("CFBundleName", nom), ("CFBundleDisplayName", nom), ("CFBundleIdentifier", CADRE),
                            ("NSCameraUsageDescription", "Scanner l'étiquette d'une boîte ou d'un tube.")):
            infos("setObject:forKey:", texte(valeur), texte(cle))
        # La page vient de cet ordinateur (127.0.0.1), sans chiffrement.
        local = classe("NSDictionary")("dictionaryWithObject:forKey:", classe("NSNumber")("numberWithBool:", True),
                                       texte("NSAllowsLocalNetworking"))
        infos("setObject:forKey:", local, texte("NSAppTransportSecurity"))


class Application:
    def __init__(self, dossier, auteur=""):
        self.dossier, self.auteur = dossier, auteur
        self.adresse, self.programme, self.fermeture, self.essais = None, None, False, 0
        self.prete, self.sans_reponse = False, None     # la page est affichée ; ce qui ferme si elle ne répond pas
        self.gardes, self.annexes, self.telechargements = [], [], {}
        self.temoin = copies.dossier_personnel() / "fenetre-en-essai"
        _charger()
        self.reserve = nouveau("NSAutoreleasePool")
        _nommer("Cryothèque")
        self.app = classe("NSApplication")("sharedApplication")
        self.mots = TEXTES["fr" if locale_francaise() else "en"]
        self.app("setActivationPolicy:", 0)
        self.app("setApplicationIconImage:", self._image("programme/lancement/Cryotheque.icns"))
        self.delegue = self._delegue()
        self.app("setDelegate:", self.delegue)
        self._menus()
        self.config = nouveau("WKWebViewConfiguration")
        prefs = self.config("preferences")
        if prefs.sait("setInactiveSchedulingPolicy:"):
            prefs("setInactiveSchedulingPolicy:", 2)      # derrière une autre fenêtre, la page continue de donner signe de vie
        if prefs.sait("setElementFullscreenEnabled:"):
            prefs("setElementFullscreenEnabled:", True)
        self._script(COULEUR)
        self.page = self._page(self.config)
        self.fenetre = self._fenetre(self.page, "Cryothèque")
        if not self.fenetre("setFrameUsingName:", "Cryotheque", retour=ctypes.c_bool):
            self.fenetre("center")
        self.fenetre("setFrameAutosaveName:", "Cryotheque")
        self.attendre()
        self.fenetre("makeKeyAndOrderFront:", None)
        self.app("activateIgnoringOtherApps:", True)

    # --- Construction

    def _image(self, nom):
        octets = ressources.lire(nom)
        donnees = classe("NSData")("dataWithBytes:length:", ctypes.create_string_buffer(octets, len(octets)), len(octets))
        return classe("NSImage")("alloc")("initWithData:", donnees)

    def _script(self, source):
        contenus = self.config("userContentController")
        contenus("addScriptMessageHandler:name:", self.delegue, "cryotheque")
        script = classe("WKUserScript")("alloc")("initWithSource:injectionTime:forMainFrameOnly:", source, 1, True)
        contenus("addUserScript:", script)

    def _page(self, config):
        page = classe("WKWebView")("alloc")("initWithFrame:configuration:", Rectangle(0, 0, 1280, 820), config)
        page("setUIDelegate:", self.delegue)
        page("setNavigationDelegate:", self.delegue)
        page("setAllowsBackForwardNavigationGestures:", False)
        page("addObserver:forKeyPath:options:context:", self.delegue, "title", 1, None)
        return page

    def _fenetre(self, page, titre):
        f = classe("NSWindow")("alloc")("initWithContentRect:styleMask:backing:defer:", Rectangle(0, 0, 1280, 820), 15, 2, False)
        f("setReleasedWhenClosed:", False)
        f("setTitle:", titre)
        f("setMinSize:", Taille(420, 480))
        f("setContentView:", page)
        f("setDelegate:", self.delegue)
        return f

    def _menus(self):
        m, barre = self.mots, nouveau("NSMenu")
        for titre, entrees in (
            ("Cryothèque", [(m["masquer"], "hide:", "h"), (m["autres"], "hideOtherApplications:", "h", 1 << 19), None,
                            (m["quitter"], "demanderFermeture:", "q")]),
            (m["fichier"], [(m["navigateur"], "versNavigateur:", ""), None, (m["fermer"], "performClose:", "w")]),
            (m["edition"], [(m["annuler"], "undo:", "z"), (m["retablir"], "redo:", "Z"), None, (m["couper"], "cut:", "x"),
                            (m["copier"], "copy:", "c"), (m["coller"], "paste:", "v"), (m["tout"], "selectAll:", "a")]),
            (m["presentation"], [(m["recharger"], "recharger:", "r"), None, (m["agrandir"], "agrandir:", "+"),
                                 (m["reduire"], "reduire:", "-"), (m["taille"], "tailleReelle:", "0"), None,
                                 (m["ecran"], "toggleFullScreen:", "f", 1 << 18)]),
            (m["fenetre"], [(m["placer"], "performMiniaturize:", "m")]),
        ):
            menu = classe("NSMenu")("alloc")("initWithTitle:", titre)
            for e in entrees:
                if e is None:
                    menu("addItem:", classe("NSMenuItem")("separatorItem"))
                    continue
                item = menu("addItemWithTitle:action:keyEquivalent:", e[0], P(objc.sel_registerName(e[1].encode())), e[2])
                if len(e) > 3:
                    item("setKeyEquivalentModifierMask:", (1 << 20) | e[3])
            porte = nouveau("NSMenuItem")
            porte("setSubmenu:", menu)
            barre("addItem:", porte)
        self.app("setMainMenu:", barre)

    def _delegue(self):
        """L'objet qui répond à AppKit et à WebKit : une méthode Python par question."""
        o, b, v = P, ctypes.c_bool, None
        methodes = {
            "demanderFermeture:": (self._demander_fermeture, v, [o]), "fermerSansAttendre:": (self._quitter_seul, v, [o]),
            "charger:": (self._charger_page, v, [o]), "echouer:": (self._echouer, v, [o]),
            "versNavigateur:": (self._vers_navigateur, v, [o]), "recharger:": (self._recharger, v, [o]),
            "agrandir:": (lambda _: self._zoom(1.1), v, [o]), "reduire:": (lambda _: self._zoom(1 / 1.1), v, [o]),
            "tailleReelle:": (lambda _: self._zoom(0), v, [o]),
            "applicationShouldTerminateAfterLastWindowClosed:": (lambda _: False, b, [o]),
            "applicationShouldTerminate:": (self._quitter, ctypes.c_long, [o]),
            "applicationShouldHandleReopen:hasVisibleWindows:": (self._rouvrir, b, [o, b]),
            "windowShouldClose:": (self._fermer, b, [o]),
            "observeValueForKeyPath:ofObject:change:context:": (self._titre, v, [o, o, o, o]),
            "userContentController:didReceiveScriptMessage:": (self._message, v, [o, o]),
            "webView:didFailProvisionalNavigation:withError:": (self._page_absente, v, [o, o, o]),
            "webViewWebContentProcessDidTerminate:": (lambda page: Objet(page)("reload"), v, [o]),
            "webView:decidePolicyForNavigationAction:decisionHandler:": (self._navigation, v, [o, o, o]),
            "webView:decidePolicyForNavigationResponse:decisionHandler:": (self._reponse, v, [o, o, o]),
            "webView:navigationAction:didBecomeDownload:": (self._telecharger, v, [o, o, o]),
            "webView:navigationResponse:didBecomeDownload:": (self._telecharger, v, [o, o, o]),
            "download:decideDestinationUsingResponse:suggestedFilename:completionHandler:": (self._destination, v, [o, o, o, o]),
            "webView:createWebViewWithConfiguration:forNavigationAction:windowFeatures:": (self._nouvelle_page, o, [o, o, o, o]),
            "webViewDidClose:": (self._page_fermee, v, [o]),
            "webView:runOpenPanelWithParameters:initiatedByFrame:completionHandler:": (self._choisir_fichiers, v, [o, o, o, o]),
            "webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:":
                (lambda _p, _o, _f, _t, bloc: repondre(bloc, 1), v, [o, o, o, ctypes.c_long, o]),
            "_webView:printFrame:pdfFirstPageSize:completionHandler:": (self._imprimer, v, [o, o, Taille, o]),
            "impression:reussie:contexte:": (self._imprimee, v, [o, b, o]),
        }
        encodages = {P: "@", b: "B", v: "v", ctypes.c_long: "q", Taille: "{CGSize=dd}"}
        c = objc.objc_allocateClassPair(classe("NSObject").adresse, b"CryothequeFenetre", 0)
        for message, (fonction, retour, types) in methodes.items():
            appel = ctypes.CFUNCTYPE(retour, P, P, *types)(lambda _soi, _msg, *a, f=fonction: f(*a))
            self.gardes.append(appel)
            objc.class_addMethod(c, objc.sel_registerName(message.encode()), ctypes.cast(appel, P),
                                 "".join([encodages[retour], "@:", *(encodages[t] for t in types)]).encode())
        objc.objc_registerClassPair(c)
        return nouveau("CryothequeFenetre")

    def _bientot(self, message, valeur=None):
        """Depuis un autre fil : seul le fil principal touche à la fenêtre."""
        self.delegue("performSelectorOnMainThread:withObject:waitUntilDone:", P(objc.sel_registerName(message.encode())),
                     texte(valeur or ""), False)

    # --- Le programme

    def attendre(self):
        """Affiche le logo et démarre le programme."""
        self.prete = False
        page = ACCUEIL.replace("@LOGO@", base64.b64encode(ressources.lire("interface/logo.png")).decode())
        for cle in ("attente", "longue"):
            page = page.replace(f"@{cle.upper()}@", self.mots[cle])
        self.page("loadHTMLString:baseURL:", page, None)
        threading.Thread(target=self._demarrer, daemon=True).start()

    def _demarrer(self):
        from .serveur import deja_ouverte
        adresse = deja_ouverte(self.dossier)
        if adresse:
            return self._bientot("charger:", adresse)
        journal = Path(tempfile.gettempdir()) / f"cryotheque-{zlib.crc32(str(self.dossier).encode()):08x}.log"
        with open(journal, "wb") as sortie:
            copie = dict(CRYOTHEQUE_LOGICIEL=ressources.origine) if ressources.origine else {}
            self.programme = subprocess.Popen(commande(self.dossier, self.auteur), env=dict(os.environ, CRYOTHEQUE_FENETRE=str(os.getpid()), **copie),
                                              stdin=subprocess.DEVNULL, stdout=sortie,
                                              stderr=sortie, start_new_session=True)
        while True:
            fini = self.programme.poll() is not None
            lu = journal.read_text(encoding="utf-8", errors="replace")
            trouve = re.search(r"http://127\.0\.0\.1:\d+/", lu)
            if trouve:
                self._bientot("charger:", trouve[0])
                break
            if fini:
                # Le programme montre lui-même ses propres erreurs ; pas celles de Python.
                self._bientot("echouer:", "" if re.search(r"^Erreur |programme/cli", lu, re.M) else lu[-400:] or "?")
                break
            time.sleep(0.1)
        if trouve:
            self._surveiller(trouve[0])

    def _surveiller(self, adresse):
        """Le programme s'est arrêté sans que la fenêtre se ferme (et sans se relancer) : le redémarrer."""
        self.programme.wait()
        for _ in range(20):
            if self.fermeture:
                return
            try:
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{adresse}logo.png", timeout=5).close()
                return
            except OSError:
                time.sleep(0.5)
        self._bientot("recharger:")

    def _charger_page(self, adresse):
        self.adresse = str(Objet(adresse))
        print(f"Cryothèque est ouverte : {self.adresse}", flush=True)
        self.page("loadRequest:", classe("NSURLRequest")("requestWithURL:", classe("NSURL")("URLWithString:", self.adresse)))

    def _echouer(self, detail):
        detail = str(Objet(detail))
        if detail:
            alerte = nouveau("NSAlert")
            alerte("setMessageText:", self.mots["echec"])
            alerte("setInformativeText:", detail)
            alerte("runModal")
        self._partir()

    def _page_absente(self, page, _navigation, erreur):
        # Le programme ne répond plus (ordinateur resté en veille…) : on le redémarre, sans insister s'il échoue encore.
        code = Objet(erreur)("code", retour=ctypes.c_long)
        if page == self.page.adresse and code in (-1004, -1005, -1001) and not self.fermeture and self.essais < 3:
            self.essais += 1
            self.attendre()

    def _recharger(self, _envoyeur):
        if self.adresse:
            self._charger_page(texte(self.adresse).adresse)

    # --- La fenêtre

    def _titre(self, _cle, page, _change, _contexte):
        titre = str(Objet(page)("title"))
        fenetre = Objet(page)("window")
        if titre and fenetre:
            fenetre("setTitle:", titre)

    def _message(self, _contenus, message):
        try:
            recu = json.loads(str(Objet(message)("body")))
            if isinstance(recu, dict):
                return self._repondue(recu)
            rouge, vert, bleu, sombre = recu
        except (ValueError, TypeError):
            return
        self.essais, self.prete = 0, True
        self.temoin.unlink(missing_ok=True)      # la page s'est affichée : cette fenêtre fonctionne sur ce Mac
        couleur = classe("NSColor")("colorWithSRGBRed:green:blue:alpha:", rouge / 255, vert / 255, bleu / 255, 1.0)
        for f in [self.fenetre, *(f for f, _p in self.annexes)]:
            f("setTitlebarAppearsTransparent:", True)
            f("setBackgroundColor:", couleur)
            f("setAppearance:", classe("NSAppearance")("appearanceNamed:", "NSAppearanceNameDarkAqua" if sombre else "NSAppearanceNameAqua"))

    def _zoom(self, facteur):
        cle = self.app("keyWindow")("contentView") if self.app("keyWindow") else self.page
        page = cle if cle and cle.sait("setPageZoom:") else self.page
        actuel = page("pageZoom", retour=ctypes.c_double)
        page("setPageZoom:", float(min(3, max(0.5, actuel * facteur))) if facteur else 1.0)

    def _vers_navigateur(self, _envoyeur):
        if self.adresse:
            classe("NSWorkspace")("sharedWorkspace")("openURL:", classe("NSURL")("URLWithString:", self.adresse))

    def _rouvrir(self, _app, _visibles):
        if not self.fermeture:
            self.fenetre("makeKeyAndOrderFront:", None)
        return True

    def _fermer(self, fenetre):
        if fenetre != self.fenetre.adresse:
            self.annexes = [(f, p) for f, p in self.annexes if f.adresse != fenetre]
            return True
        self._demander_fermeture(None)
        return False

    def _demander_fermeture(self, _envoyeur):
        """La page répond aussitôt, ou montre d'abord ce qui finit de s'enregistrer (interface/ecritures.js)."""
        if not self.prete or self.sans_reponse:
            return self._quitter_seul(None)
        self.sans_reponse = threading.Timer(1.5, lambda: self._bientot("fermerSansAttendre:"))
        self.sans_reponse.start()
        self.page("evaluateJavaScript:completionHandler:", "CryoEcritures.avantFermeture()", None)

    def _repondue(self, reponse):
        if self.sans_reponse:
            self.sans_reponse.cancel()
            self.sans_reponse = None
        if reponse.get("fermer"):
            self._quitter_seul(None)

    def _quitter_seul(self, _envoyeur):
        self._quitter(None)

    def _quitter(self, _app):
        """La page dit au programme qu'elle se ferme, puis tout disparaît : une seconde, fenêtre déjà cachée.
        Le programme, lui, finit ses enregistrements derrière. C'est aussi ce qui se passe quand la session du Mac se ferme."""
        if self.fermeture:
            return 1
        self.fermeture = True
        self.app("hide:", None)
        self.page("loadHTMLString:baseURL:", "", None)
        classe("NSUserDefaults")("standardUserDefaults")("synchronize")
        threading.Timer(1, self._partir).start()
        return 2        # « bientôt » : la fermeture de la session du Mac attend aussi cette seconde

    def _partir(self):
        self.temoin.unlink(missing_ok=True)
        sys.stdout.flush()
        os._exit(0)

    # --- Liens, fichiers, impression

    @staticmethod
    def _locale(url):
        return str(url("scheme")) in ("about", "blob", "data", "") or str(url("host")) in ("127.0.0.1", "localhost")

    @staticmethod
    def _dehors(url):
        """Fournisseur, Labguru, GitHub, courrier : dans l'application habituelle. Jamais « file: » ni un autre genre de
        lien, que macOS ouvrirait en lançant une application."""
        if str(url("scheme")).lower() in ("https", "http", "mailto"):
            classe("NSWorkspace")("sharedWorkspace")("openURL:", url)

    def _navigation(self, _page, action, bloc):
        action = Objet(action)
        url = action("request")("URL")
        if action.sait("shouldPerformDownload") and action("shouldPerformDownload", retour=ctypes.c_bool):
            return repondre(bloc, 2)
        if url and not self._locale(url):
            self._dehors(url)
            return repondre(bloc, 0)
        repondre(bloc, 1)

    def _reponse(self, _page, reponse, bloc):
        reponse = Objet(reponse)
        http, jointe = reponse("response"), False
        if http.sait("valueForHTTPHeaderField:"):
            jointe = str(http("valueForHTTPHeaderField:", "Content-Disposition")).lower().startswith("attachment")
        montrable = reponse("canShowMIMEType", retour=ctypes.c_bool)
        repondre(bloc, 2 if jointe or not montrable else 1)

    def _telecharger(self, _page, _origine, telechargement):
        Objet(telechargement)("setDelegate:", self.delegue)

    def _destination(self, _telechargement, _reponse, nom, bloc):
        choix = classe("NSSavePanel")("savePanel")
        choix("setNameFieldStringValue:", Objet(nom))
        choix("setCanCreateDirectories:", True)
        if choix("runModal", retour=ctypes.c_long) != 1:
            return repondre(bloc, Objet(None))
        url = choix("URL")
        Path(str(url("path"))).unlink(missing_ok=True)      # remplacer a été confirmé dans la fenêtre ; WebKit refuse sinon
        repondre(bloc, url)

    def _nouvelle_page(self, _page, config, action, _options):
        url = Objet(action)("request")("URL")
        if url and str(url("absoluteString")) and not self._locale(url):
            self._dehors(url)
            return None
        page = self._page(Objet(config))
        fenetre = self._fenetre(page, "Cryothèque")
        fenetre("center")
        fenetre("makeKeyAndOrderFront:", None)
        self.annexes.append((fenetre, page))
        return page.adresse

    def _page_fermee(self, page):
        for f, p in list(self.annexes):
            if p.adresse == page:
                f("close")
                self._fermer(f.adresse)

    def _choisir_fichiers(self, _page, options, _cadre, bloc):
        options, choix = Objet(options), classe("NSOpenPanel")("openPanel")
        dossiers = options.sait("allowsDirectories") and options("allowsDirectories", retour=ctypes.c_bool)
        choix("setAllowsMultipleSelection:", options("allowsMultipleSelection", retour=ctypes.c_bool))
        choix("setCanChooseDirectories:", dossiers)
        choix("setCanChooseFiles:", not dossiers)
        repondre(bloc, choix("URLs") if choix("runModal", retour=ctypes.c_long) == 1 else Objet(None))

    def _impression(self, page, cadre):
        infos = classe("NSPrintInfo")("sharedPrintInfo")("copy")
        for marge in ("setTopMargin:", "setBottomMargin:", "setLeftMargin:", "setRightMargin:"):
            infos(marge, 0.0)       # chaque feuille porte ses propres marges
        if page.sait("_printOperationWithPrintInfo:forFrame:"):
            operation = page("_printOperationWithPrintInfo:forFrame:", infos, cadre)
        else:
            operation = page("printOperationWithPrintInfo:", infos)
        operation("view")("setFrame:", Rectangle(0, 0, 595, 842))
        return operation

    def _imprimer(self, page, cadre, _taille, bloc):
        """La page attend la fin de l'impression pour retirer ce qu'elle avait préparé."""
        page = Objet(page)
        self._impression(page, Objet(cadre))(
            "runOperationModalForWindow:delegate:didRunSelector:contextInfo:", page("window"), self.delegue,
            P(objc.sel_registerName(b"impression:reussie:contexte:")), Objet(systeme._Block_copy(bloc)))

    def _imprimee(self, _operation, _reussie, bloc):
        repondre(bloc)
        systeme._Block_release(bloc)

    def tourner(self):
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        self.app("run")


def commande(dossier, auteur=""):
    """Le programme seul, sans navigateur : il s'arrête de lui-même après la fenêtre."""
    if getattr(sys, "frozen", False):
        debut = [sys.executable]
    elif Path(sys.argv[0]).suffix == ".pyz":
        debut = [sys.executable, "-I", noms_reseau.natif(ressources.archive() or sys.argv[0])]
    else:       # depuis les sources
        debut = [sys.executable, "-c", f"import sys; sys.path[:] = {sys.path!r}; sys.argv[0] = 'cryotheque'; "
                                       "from programme.cli import main; sys.exit(main())"]
    return [*debut, "-d", str(noms_reseau.natif(dossier)), "ouvrir", "--arret-auto", "--sans-navigateur", "--fenetre",
            *(["--auteur", auteur] if auteur else [])]


def montrer(dossier, auteur=""):
    """Ouvre la fenêtre et ne revient plus. Rend faux si ce Mac ne le permet pas : à l'appelant de prendre un navigateur."""
    temoin = copies.dossier_personnel() / "fenetre-en-essai"
    if temoin.exists():     # la dernière fenêtre s'est arrêtée brutalement avant d'afficher la page
        temoin.unlink(missing_ok=True)
        return False
    try:
        temoin.touch()
        application = Application(dossier, auteur)
        print("Fenêtre affichée.", flush=True)
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError) as e:
        temoin.unlink(missing_ok=True)
        print(f"Fenêtre impossible sur ce Mac : {e}", flush=True)
        return False
    application.tourner()
    return True
