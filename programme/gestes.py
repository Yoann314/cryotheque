"""Le carnet des gestes : noter d'abord, mettre les classeurs à jour ensuite.

Mettre les classeurs à jour prend une dizaine de secondes sur le serveur d'une équipe. Ajouter une ligne à un fichier
déjà ouvert y prend deux dixièmes de seconde. Chaque geste est donc noté dans `historique/gestes/`, et il est alors à
l'abri. Les classeurs suivent, plusieurs gestes à la fois, quelques secondes après le dernier.

Ce qui reste vrai :
- un geste noté n'est jamais perdu : programme fermé, ordinateur éteint ou panne, l'ouverture suivante le reprend, sur
  n'importe quel poste. Il n'est jamais fait deux fois : son numéro est au journal dès qu'il est dans les classeurs ;
- on ne note et on n'écrit qu'en tenant le verrou de l'inventaire : deux postes ne rangent pas à la même place. Le
  poste le garde d'un geste à l'autre et le rend dès qu'un collègue le demande ;
- ce qui a changé dans Excel entre-temps n'est jamais écrasé : les gestes sont refaits sur l'inventaire tel qu'il est
  devenu. Un geste qui ne donne plus la même chose n'est pas appliqué, il est montré à la personne.
"""
import hashlib
import json
import os
import re
import sys
import threading
import time
import traceback
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from . import api, application, attente, avancement, fichiers, horloge, lecture_rapide, priorite, stockage
from .erreurs import Erreur

FORMAT = 1
CALME = 5               # s sans autre geste avant de mettre les classeurs à jour ; moins quand ils s'écrivent vite
PLAFOND = 30            # s ; retard des classeurs sur le premier geste en attente, mise à jour comprise
ESSAI = 5               # s avant de réessayer quand quelque chose empêche d'écrire (Excel ouvert, réseau coupé)
VERIFIER = 60           # s ; au-delà, l'ordinateur a pu dormir et un autre poste reprendre le verrou
RELAIS = 2              # s entre deux coups d'œil : un collègue attend-il ? Excel est-il ouvert ?
PATIENCE = 600          # s ; laissées aux classeurs avant de dire qu'ils ne se mettent pas à jour
LONGUEUR = 4_000_000    # octets ; un geste plus gros (une photo) s'écrit directement
VIDES = 24 * 3600       # s ; au-delà, un carnet vide laissé par un poste éteint est effacé
REFUS = "refuses.jsonl"
A_TOUS = 24 * 3600      # s ; une action refusée que son auteur n'a pas vue d'ici là est montrée à tout le monde
NOM = re.compile(r"[0-9a-f]+-[0-9a-f]{8}\.jsonl")
_carnets, _verrou = {}, threading.Lock()


class Geste:
    """Un geste noté : de quoi le refaire, ce qu'il a changé, et l'état de l'inventaire avant et après lui."""

    def __init__(self, demande, auteur, origine, operation, vise=None, quand=None):
        self.demande = {k: demande.get(k) for k in ("action", "parametres")}
        self.auteur, self.origine, self.operation = auteur, origine, operation
        self.vise = vise                        # pour Annuler et Rétablir : le numéro du geste concerné
        self.quand = quand or datetime.now().astimezone().isoformat(timespec="seconds")
        self.depuis = time.monotonic()
        self.reponse = self.avant = self.apres = self.attendu = self.source = None
        self.lignes, self.crees, self.titre = [], [], ""
        self.photos = None          # celles des boîtes et des appareils après ce geste, corbeille et archives comprises
        self.annonce = None         # ce que rend une annulation : le nom de l'action défaite, comme dans son aperçu

    @property
    def jour(self):
        return date.fromisoformat(self.quand[:10])

    @property
    def client(self):
        return self.operation.removeprefix("OP-CLIENT-")

    def ligne(self):
        return dict(v=FORMAT, operation=self.operation, quand=self.quand, auteur=self.auteur, origine=self.origine,
                    vise=self.vise, attendu=self.attendu, crees=self.crees, titre=self.titre, **self.demande)

    @classmethod
    def lu(cls, l, source=None):
        g = cls(l, str(l["auteur"]), str(l["origine"]), str(l["operation"]), l.get("vise"), str(l["quand"]))
        g.attendu, g.crees, g.titre, g.source = l.get("attendu"), l.get("crees") or [], str(l.get("titre") or ""), source
        return g

    def constater(self, reponse, lignes, inv):
        """Garde ce que ce geste a changé, et de quoi reconnaître plus tard qu'il change toujours la même chose."""
        self.reponse, self.lignes = reponse, lignes
        faits = sorted([str(l.get(k)) for k in ("objet", "champ", "avant", "apres")] for l in lignes
                       if l.get("origine") not in ("Excel", "catalogue"))
        resultat = None if self.vise else reponse["resultat"]
        self.attendu = hashlib.sha256(json.dumps([faits, resultat], ensure_ascii=False, sort_keys=True,
                                                 default=str).encode()).hexdigest()[:24]
        avant = set() if self.avant is None else _objets(self.avant.inv)
        self.crees = sorted(({str(l.get("objet")) for l in lignes} & _objets(inv)) - avant)
        self.titre = _titre(lignes, inv, self.avant and self.avant.inv) or self.titre


def _objets(inv):
    return {o.id for liste in (inv.appareils, inv.boites, inv.tubes) for o in liste}


def _titre(lignes, *inventaires):
    """Le nom de l'objet concerné, pour la liste des actions en cours."""
    for l in lignes:
        for inv in inventaires:
            for liste in (inv.boites, inv.tubes, inv.appareils) if inv else ():
                for o in liste:
                    if o.id == l.get("objet"):
                        return str(getattr(o, "contenu", None) or getattr(o, "nom", None) or o.id)
    return ""


# --- Les fichiers ---------------------------------------------------------------

def _dossier(dossier):
    return Path(dossier) / "historique" / "gestes"


def _coder(donnees):
    texte = json.dumps(donnees, ensure_ascii=False, default=str)
    return f"{hashlib.sha256(texte.encode()).hexdigest()[:16]} {texte}\n".encode()


def _decoder(octets):
    """Les lignes entières, dans l'ordre. Une ligne coupée n'a jamais été annoncée enregistrée : elle ne compte pas."""
    lues = []
    for brute in octets.split(b"\n"):
        somme, _, texte = brute.strip(b"\0\r ").partition(b" ")
        if texte and hashlib.sha256(texte).hexdigest()[:16].encode() == somme:
            lues.append(json.loads(texte))
    return lues


def _a_faire(chemin):
    """Ce qui est noté dans ce fichier et n'est pas encore soldé."""
    try:
        lignes = _decoder(Path(chemin).read_bytes())
    except FileNotFoundError:
        return []
    soldes = {op for l in lignes for op in l.get("soldes", ())}
    return [l for l in lignes if l.get("v") == FORMAT and l["operation"] not in soldes]


def _ajouter(chemin, lignes):
    with open(chemin, "ab") as f:
        f.write(b"".join(map(_coder, lignes)))
        f.flush()
        os.fsync(f.fileno())


# --- Le carnet --------------------------------------------------------------------

def de(dossier):
    """Le carnet de cet inventaire, le même pour l'ordinateur et pour les téléphones."""
    cle = attente.cle(str(dossier))
    with _verrou:
        if cle not in _carnets:
            _carnets[cle] = Carnet(dossier)
        return _carnets[cle]


def oublier(dossier):
    """L'inventaire a changé de place : son carnet l'a suivi, le nouveau y retrouvera ce qui reste à faire."""
    cle = attente.cle(str(dossier))
    with _verrou:
        carnet = _carnets.pop(cle, None)
    if carnet:
        with carnet.signal:
            carnet.gestes, carnet.tenu = [], None
            attente.poser(carnet.dossier, None)


def en_attente():
    """Vrai si un inventaire ouvert par ce programme a encore quelque chose à écrire."""
    return any(c.occupe() for c in list(_carnets.values()))


def fermer(delai=PATIENCE):
    """Avant d'arrêter le programme : tout part dans les classeurs ; ce qui ne peut pas y aller reste noté."""
    for carnet in list(_carnets.values()):
        carnet.fermer(delai)


class Carnet:
    """Les gestes en attente d'un inventaire, pour ce programme."""

    def __init__(self, dossier):
        self.dossier = Path(dossier)
        self.signal = threading.Condition(threading.RLock())
        self.gestes, self.en_route = [], 0      # les premiers, en route, sont en train d'entrer dans les classeurs
        self.suite = None                       # l'inventaire tel qu'ils le laissent (attente.Suite)
        self.tenu, self.vus = None, 0           # le verrou, et quand on l'a su à nous pour la dernière fois
        self.fichier, self.abime = None, False  # le nôtre, ouvert ; vrai si sa dernière ligne est peut-être coupée
        self.chemin = _dossier(dossier) / f"{time.time_ns() // 10**6:x}-{uuid.uuid4().hex[:8]}.jsonl"
        self.signature = None                   # les classeurs sur lesquels s'appuie la suite
        self.connues = set()                    # opérations déjà au journal quand on a pris le verrou
        self.ouverture = False                  # la reprise de ce qu'une fois précédente a laissé reste à faire
        self.marques = []                       # classeurs ouverts dans Excel, au dernier coup d'œil
        self.fil, self.presse, self.essais, self.prochain = None, False, 0, 0
        self.menage = False                     # range l'historique, tout étant enregistré ; il tient encore le verrou
        self.cede = False                       # un collègue attend : plus de nouveau geste avant qu'il ait la main
        self.attend = None                      # la personne dont on attend la main
        self.blocage, self.echecs = None, {}
        self.direct, self.derniere = None, None
        self.refus = []
        cle = attente.cle(str(dossier))
        self.rythme, self.rythme_direct = avancement.Avancement(cle), avancement.Avancement(cle + "|direct", 6.0)

    def occupe(self):
        return bool(self.gestes or self.direct)

    # --- Noter

    def noter(self, demande, auteur, session, ecrit=None):
        """Note un geste et rend sa réponse. None : celui-là s'écrit directement dans les classeurs.
        ecrit(révision) : prévenu avant que l'inventaire ne le montre."""
        action, client = demande.get("action"), demande.get("client_operation_id")
        if sys.platform == "emscripten" or demande.get("resolutions") or not api.identifiant_client(client):
            return None
        annule = action in ("annuler", "retablir")
        if action in api.SEULES and not annule:
            return None
        numero = f"OP-CLIENT-{client}"
        with self.signal:
            self.signal.wait_for(lambda: not self.cede, stockage.PATIENCE_GESTES)
            connu = session.resultat_client(client) or next((g.reponse for g in self.gestes if g.operation == numero), None)
            if connu:
                return connu
            entree = session.prochain(action) if annule else None
            geste = Geste(demande, auteur, dict(annuler="annulation", retablir="rétablissement").get(
                action, demande.get("origine") or "interface"),
                          numero, entree and entree.get("geste"))
            geste.annonce = entree and entree["description"]
            try:
                self._prendre_la_main(auteur)
                if numero in self.connues:      # envoyé une seconde fois : le programme s'était arrêté entre-temps
                    return dict(applique=True, effets=[], avertissements=[], apercu="", operation=numero, resultat=None,
                                restauration=None)
                if not self._a_noter(geste, entree):
                    return None
                suite = self._faire(geste, self.suite, entree and {entree["geste"]: (entree["avant"], entree["apres"])},
                                    demande.get("apercu"))
                if suite is None:               # rien à changer
                    return geste.reponse
                self._exiger_ferme(geste, suite)
                ligne = _coder(geste.ligne())
                if len(ligne) > LONGUEUR:
                    return None
                self._ecrire_ligne(ligne)
                geste.source = self.chemin
                if ecrit:
                    ecrit(geste.reponse["revision"])
                self.gestes.append(geste)
                self._montrer(suite)
            except application.Imprevisible:
                return None
            finally:
                if self.gestes:
                    self._lancer()
                else:
                    self._rendre_la_main()
            if annule:
                session.confirmer(action)
            else:
                champs = [str(l.get("champ") or "modification") for l in geste.lignes[:2]]
                session.enregistrer(geste.avant, geste.apres, f"{action.replace('_', ' ')} — {', '.join(champs)}", numero)
                geste.avant = session.annulations[-1]["avant"]
            geste.session = session
            session.noter_resultat_client(client, geste.reponse)
            self.signal.notify_all()
            return geste.reponse

    def _a_noter(self, geste, entree):
        """Faux pour ce que seuls les classeurs savent faire."""
        lot, r = self.suite.lu
        if entree:
            attendu = entree["apres"] if geste.demande["action"] == "annuler" else entree["avant"]
            # Déjà dans les classeurs, ou d'autres gestes sont venus après : l'annuler les récrit, comme toujours.
            return self.suite.instantane is attendu and geste.vise in [g.operation for g in self.gestes[self.en_route:]]
        if self.gestes:
            return True
        from .numerotation import convention_lot
        return bool(lot.reference and convention_lot(lot) and not (
            lot.ancien or lot.ecarts or r.conflits or fichiers.a_redessiner(lot.registre)))

    def _operation(self, geste, vus):
        """(ce qu'il faut refaire, l'état que ça remet s'il s'agit d'annuler)."""
        if not geste.vise:
            return api.operation_de(self.dossier, geste.demande), None
        if geste.vise not in (vus or {}):
            raise Erreur("INTROUVABLE", "Le geste à annuler ou à rétablir est déjà dans les classeurs.")
        cible = vus[geste.vise][0 if geste.demande["action"] == "annuler" else 1]

        def remettre(ctx):
            application.restaurer(ctx, cible)
            return geste.annonce
        return remettre, cible

    def _faire(self, geste, suite, vus=None, apercu=None):
        """L'inventaire une fois ce geste fait, ou None s'il ne change rien."""
        with horloge.le(geste.jour), priorite.niveau(priorite.ECRAN):
            operation, cible = self._operation(geste, vus)
            reponse, lu, lignes = application.enchainer(suite.tirer(), operation, geste.auteur, geste.origine,
                                                        geste.operation, apercu, geste.quand)
        geste.avant = suite.instantane
        if lu is None:
            geste.reponse = reponse
            return None
        geste.constater(reponse, lignes, lu[1].apres)
        suite = self._suite(lu, cible)
        geste.apres, geste.photos = suite.instantane, (suite.lu[0].photos_boites, suite.lu[0].photos_appareils)
        return suite

    def _suite(self, lu, instantane=None):
        lot, r = lu
        return attente.Suite(lu, instantane or application.InstantaneSession(
            r.apres, lot.corbeille, lot.mouvements, lot.a_verifier, lot), self.vider,
            lambda: [l for g in list(self.gestes) for l in g.lignes], self.marques)

    def _montrer(self, suite):
        """À partir d'ici, tout ce qui lit l'inventaire voit cet état."""
        self.suite = suite
        attente.poser(self.dossier, suite if self.gestes else None)

    def _exiger_ferme(self, geste, suite):
        """Refuse, comme toujours, de changer un classeur que quelqu'un a sous les yeux dans Excel."""
        if not self.marques:
            return
        chemins, touches = suite.lu[0].chemins, {"details", "configuration"}
        objets = {str(l.get("objet")) for l in geste.lignes}
        for inv in (geste.avant.inv, suite.lu[1].apres):
            appareils = {b.id: b.appareil for b in inv.boites}
            touches |= {fichiers.role(a.id) for a in inv.appareils if a.id in objets}
            touches |= {fichiers.role(a) for i, a in appareils.items() if i in objets}
            touches |= {fichiers.role(appareils.get(t.boite)) for t in inv.tubes if t.id in objets and t.boite in appareils}
        stockage.exiger_excel_ferme({role: c for role, c in chemins.items() if role in touches})

    # --- Tenir la main

    def attendre(self):
        """À appeler avant de noter, sans rien bloquer : un collègue finit peut-être d'enregistrer."""
        fin = time.monotonic() + stockage.PATIENCE_GESTES
        try:
            while not self.tenu and time.monotonic() < fin:
                self.attend = stockage.garde_pour_des_gestes(self.dossier)
                if not self.attend:
                    return
                stockage.demander_la_main(self.dossier)
                time.sleep(0.5)
        except OSError:
            pass            # l'écriture dira pourquoi
        finally:
            self.attend = None

    def _prendre_la_main(self, auteur):
        """Le verrou de l'inventaire, et une suite de gestes qui part bien de ce que disent les fichiers."""
        if self.tenu and time.time() - self.vus < VERIFIER:
            return
        if self.tenu:
            try:
                self.tenu.prolonger()
                self.vus = time.time()
                return
            except (Erreur, OSError):       # l'ordinateur a dormi, un autre poste a pris la suite
                self.tenu = None
                if self.en_route:
                    raise Erreur("VERROUILLE", "L'inventaire a changé de main pendant une mise à jour. Recommencez.")
        verrou = stockage.Verrou(self.dossier, auteur, self._delai(), reprendre=True, gestes=True, patience=10)
        debut = time.monotonic()
        verrou.__enter__()
        try:
            self._reprendre_le_fil()
        except BaseException:
            verrou.__exit__(None, None, None)
            raise
        self.tenu, self.vus = verrou, time.time()
        self.rythme.supposer(1.5 + 8 * (time.monotonic() - debut))
        self.rythme_direct.supposer(2 + 8 * (time.monotonic() - debut))

    def _delai(self):
        from .lecture import entier, lire_parametres_configuration, texte
        delai = entier({texte(p.get("cle")): p.get("valeur")
                        for p in lire_parametres_configuration(self.dossier)}.get("delai_verrou"))
        return delai if isinstance(delai, int) and delai > 0 else 15

    def _rendre_la_main(self):
        if self.tenu and not self.menage:
            tenu, self.tenu = self.tenu, None
            try:
                if self.cede:
                    stockage.oublier_la_demande(self.dossier)
                tenu.__exit__(None, None, None)
            except OSError:
                pass        # injoignable : ce poste le reprendra, ou il passera pour abandonné

    def _reprendre_le_fil(self):
        """Vient de prendre le verrou : que disent les fichiers, et reste-t-il des gestes à reprendre ?"""
        vus = {}

        def noter(cle, geste):
            vus[cle] = geste()
        fichiers.ensemble(lambda x: noter(*x), [("carnets", self._carnets), ("marques", self._regarder_excel)])
        # À part : ses fichiers se lisent eux-mêmes tous ensemble, ce qu'un des gestes ci-dessus ne pourrait pas faire.
        self.connues = {l.get("operation") for l in stockage.lire_journal(self.dossier)} | {l["operation"] for l in self.refus}
        restes = [g for g in vus["carnets"] if g.operation not in self.connues]
        en_cours = {g.operation for g in restes}
        gestes = restes + [g for g in self.gestes if g.operation not in self.connues | en_cours]
        with attente.sur_disque():
            base = lecture_rapide.consulter(self.dossier)
            signature = lecture_rapide.signature_lue(self.dossier)
        if gestes and (restes or signature != self.signature or len(gestes) != len(self.gestes) or not self.suite):
            self._refaire(gestes, base)
        elif not gestes:
            self.gestes = []
            self._montrer(self._suite(base))
        self.signature = signature

    def _carnets(self):
        """Gestes laissés par d'autres (poste éteint, programme arrêté net), du plus ancien au plus récent. Ouvre le nôtre."""
        dossier, trouves, laisses = _dossier(self.dossier), {}, []
        try:
            with os.scandir(dossier) as entrees:
                for e in entrees:
                    if e.name == REFUS or NOM.fullmatch(e.name):
                        s = e.stat()
                        trouves[e.name] = (s.st_size, s.st_mtime)
        except FileNotFoundError:
            dossier.mkdir(parents=True, exist_ok=True)
        if self.fichier and self.chemin.name not in trouves:    # un autre poste l'a soldé et effacé
            self._fermer_fichier()
        if not self.fichier:
            self.fichier, self.abime = open(self.chemin, "ab", buffering=0), False
            if self.chemin.name not in trouves:
                for g in self.gestes:       # ceux qui n'étaient que dans celui qui a disparu
                    if g.source == self.chemin:
                        self._ecrire_ligne(_coder(g.ligne()))
        self.refus = _a_faire(dossier / REFUS) if REFUS in trouves else []
        for nom, (taille, quand) in sorted(trouves.items()):
            if nom in (REFUS, self.chemin.name):
                continue
            if taille:
                laisses += [Geste.lu(l, dossier / nom) for l in _a_faire(dossier / nom)]
            elif time.time() - quand > VIDES:
                self._effacer(dossier / nom)
        return laisses

    @staticmethod
    def _effacer(chemin):
        try:
            chemin.unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def _fermer_fichier(self):
        try:
            self.fichier.close()
        except OSError:
            pass
        self.fichier = None

    def _ecrire_ligne(self, ligne):
        """Ajoute une ligne au carnet et ne revient qu'une fois qu'elle est sur le serveur."""
        for essai in range(2):
            try:
                if not self.fichier:        # la connexion a été coupée : le fichier s'ouvre de nouveau
                    self.fichier = open(self.chemin, "ab", buffering=0)
                a_ecrire = b"\n" + ligne if self.abime else ligne
                self.abime = True
                if self.fichier.write(a_ecrire) != len(a_ecrire):
                    raise OSError("Le carnet n'a pas été écrit en entier.")
                os.fsync(self.fichier.fileno())
                self.abime = False
                return
            except (OSError, ValueError) as e:
                self._fermer_fichier() if self.fichier else None
                if essai:
                    raise Erreur("RESEAU", f"Le dossier de l'inventaire ne répond pas : rien n'a été enregistré ({e}).")

    def _regarder_excel(self):
        chemins = self.suite.lu[0].chemins if self.suite else dict(enumerate(
            lecture_rapide._chemins.get(self.dossier, ())))
        self.marques[:] = stockage.marques_excel(chemins) if chemins else []

    # --- Refaire

    def _refaire(self, gestes, base):
        """Refait ces gestes sur l'inventaire tel qu'il est dans les fichiers. Celui qui ne donne plus la même chose
        n'est pas appliqué : il est noté à part, pour être montré."""
        if base[1].conflits:
            self._montrer_sans_les_gestes()
            raise Erreur("CONFLIT", f"{len(base[1].conflits)} point(s) à trancher avant de pouvoir écrire. "
                         "Rien n'a été modifié.", base[1].conflits)
        suite, vus, gardes, perdus, refuses, faits = self._suite(base), {}, [], set(), [], []
        for g in gestes:
            attendu, crees, vieux, titre = g.attendu, g.crees, (g.avant, g.apres), g.titre
            try:
                if g.vise and g.vise not in vus:
                    raise Erreur("INTROUVABLE", "Le geste à annuler ou à rétablir est déjà dans les classeurs.")
                nouvelle = self._faire(g, suite, vus)
                if nouvelle is None:            # l'inventaire est déjà comme ce geste le demandait
                    faits.append(g)
                    continue
                if attendu and g.attendu != attendu or perdus & {str(l.get("objet")) for l in g.lignes}:
                    raise Erreur("SOURCE_MODIFIEE", "L'inventaire a changé entre-temps : ce geste ne donnerait plus la même chose.")
            except application.Imprevisible:
                g.attendu, g.titre = attendu, titre
                refuses.append((g, "Ce geste ne peut pas être refait tout seul."))
                perdus |= set(crees)
                continue
            except Erreur as e:
                g.attendu, g.titre = attendu, titre
                refuses.append((g, e.message))
                perdus |= set(crees)
                continue
            vus[g.operation] = (g.avant, g.apres)
            session = getattr(g, "session", None)
            if session:
                session.remplacer(vieux[0], g.avant)
                session.remplacer(vieux[1], g.apres)
            suite = nouvelle
            gardes.append(g)
        self.gestes = gardes
        self._montrer(suite)
        if refuses:
            self._refuser(refuses)
        if refuses or faits:
            self._solder([*faits, *(g for g, _r in refuses)])

    def _montrer_sans_les_gestes(self):
        """Une saisie faite dans Excel attend un choix : la page doit la montrer telle quelle."""
        self.suite = None
        attente.poser(self.dossier, None)

    def _refuser(self, refuses):
        lignes = [dict(g.ligne(), raison=raison) for g, raison in refuses]
        _ajouter(_dossier(self.dossier) / REFUS, lignes)
        self.refus = [*self.refus, *lignes]
        self.connues |= {l["operation"] for l in lignes}

    def _refus_pour(self, auteur):
        limite = time.time() - A_TOUS
        return [l for l in list(self.refus)
                if l.get("auteur") == auteur or datetime.fromisoformat(l["quand"]).timestamp() < limite]

    def oublier_refus(self, auteur):
        """La personne les a vus : ils n'ont plus à être montrés."""
        with self.signal:
            self._prendre_la_main(auteur)
            try:
                vus = [l["operation"] for l in self._refus_pour(auteur)]
                restent = [l for l in self.refus if l["operation"] not in vus]
                chemin = _dossier(self.dossier) / REFUS
                if vus and (restent or not self._effacer(chemin)):
                    _ajouter(chemin, [dict(soldes=vus)])
                self.refus = restent
            finally:
                if not self.gestes:
                    self._rendre_la_main()
        return self.etat(auteur)

    def agir(self, demande, auteur):
        """Ce que la page demande au carnet lui-même."""
        if demande.get("action") == "vu":
            return self.oublier_refus(auteur)
        if demande.get("action") != "maintenant":
            raise Erreur("USAGE", "Action inconnue.")
        with self.signal:       # sans attendre le calme ni l'essai suivant
            self.presse, self.prochain = True, 0
            self._lancer()
            self.signal.notify_all()
        return self.etat(auteur)

    # --- Mettre les classeurs à jour

    def _lancer(self):
        if self.gestes and (self.fil is None or not self.fil.is_alive()):
            self.fil = threading.Thread(target=self._travailler, name="classeurs", daemon=True)
            self.fil.start()

    def _echeance(self):
        """Quand la prochaine mise à jour doit partir."""
        if self.presse:
            return 0
        if self.blocage:
            return self.prochain
        gestes, duree = self.gestes[self.en_route:] or self.gestes, self.rythme.duree()
        calme = min(CALME, max(.5, duree / 2))
        return min(gestes[-1].depuis + calme, gestes[0].depuis + max(calme, PLAFOND - duree))

    def _travailler(self):
        coup_d_oeil = time.monotonic()
        with attente.sur_disque():
            while True:
                with self.signal:
                    if not self.gestes:
                        self.fil = None
                        return
                    reste = self._echeance() - time.monotonic()
                    if reste > 0:
                        self.signal.wait(min(reste, RELAIS))
                if reste <= 0:
                    self._mettre_a_jour()
                elif self.tenu and time.monotonic() - coup_d_oeil >= RELAIS:
                    coup_d_oeil = time.monotonic()
                    try:
                        if stockage.main_demandee(self.dossier):
                            self.cede = self.presse = True
                        self._regarder_excel()
                    except OSError:
                        pass

    def _excel_encore_ouvert(self):
        """Inutile de tout préparer si le classeur qui retenait la mise à jour est toujours ouvert."""
        if not self.blocage or self.blocage["code"] != "EXCEL_OUVERT" or not self.blocage["details"]:
            return False
        try:
            self._regarder_excel()
        except OSError:
            return False        # la mise à jour dira pourquoi
        if not set(self.blocage["details"]) & set(self.marques):
            return False
        with self.signal:
            self.prochain, self.presse = time.monotonic() + ESSAI, False
            self.essais += 1
            self.signal.notify_all()
        return True

    def _mettre_a_jour(self):
        if self._excel_encore_ouvert():
            return
        self.rythme.commencer()
        lot, reel = [], None
        try:
            with priorite.sans_ramassage(), priorite.niveau(priorite.ECRITURE):
                if stockage.interrompu(self.dossier):       # la fois d'avant, le réseau a coupé en plein milieu
                    self._rendre_la_main()
                    stockage.reprendre(self.dossier, self.gestes[0].auteur)
                with self.signal:
                    lot, lu = self._premiers()
                if lot:
                    self.blocage = None         # le dossier répond : la page suit de nouveau l'avancement
                    application.ecrire_ensemble(self.dossier, self.tenu, lu, lot[-1].apres,
                                                [l for g in lot for l in g.lignes], lot[0].auteur, lot[0].operation,
                                                lot[-1].reponse["revision"], lot[-1].photos)
                    reel = lecture_rapide.consulter(self.dossier)
                    lecture_rapide.etat(self.dossier)       # prêt pour la page, qui va le demander
        except Exception as e:
            self.rythme.finir(False)
            return self._bloquer(e, lot)
        duree = self.rythme.finir(bool(lot))
        with self.signal:
            if lot:
                self._ranger(lot, reel, duree)
            self.en_route, self.blocage, self.echecs = 0, None, {}
            if not self.gestes:
                self.presse = False
                self._montrer(self.suite)
                self.menage = bool(lot and self.tenu and not self.cede)
                self._rendre_la_main()
            self.signal.notify_all()
        if self.menage:
            try:
                stockage.entretenir_historique(self.dossier, reel[0].parametres, reel[0])
            except (OSError, Erreur):
                pass            # la prochaine fois
            with self.signal:
                self.menage = False
                if not self.gestes:
                    self._rendre_la_main()
                self.signal.notify_all()
        if self.cede and not self.gestes:
            time.sleep(1.5)         # le collègue essaie toutes les demi-secondes : son tour d'abord
            with self.signal:
                self.cede = False
                self.signal.notify_all()

    def _premiers(self):
        """Les gestes à écrire ensemble (ceux de suite d'une même personne), et l'inventaire tel qu'il est lu."""
        self._prendre_la_main(self.gestes[0].auteur)
        lu = lecture_rapide.lire_rapproche(self.dossier)
        signature = lecture_rapide.signature_lue(self.dossier)
        if self.gestes and signature != self.signature:     # quelqu'un a enregistré dans Excel
            self._refaire(self.gestes, lecture_rapide.consulter(self.dossier))
            self.signature = signature
        lot = []
        for g in self.gestes[:1] if self.echecs else self.gestes:
            if lot and g.auteur != lot[0].auteur:
                break
            lot.append(g)
        self.en_route = len(lot)
        return lot, lu

    def _ranger(self, lot, reel, duree):
        """Ces gestes sont dans les classeurs."""
        ecrit = lot[-1].apres
        self.gestes = self.gestes[len(lot):]
        self.signature = lecture_rapide.signature_lue(self.dossier)
        self.connues |= {g.operation for g in lot}
        relu = application.InstantaneSession(reel[1].apres, reel[0].corbeille, reel[0].mouvements, reel[0].a_verifier, reel[0])
        for session in {id(s): s for s in (getattr(g, "session", None) for g in lot) if s}.values():
            session.remplacer(ecrit, relu)
        if self.gestes:
            for g in self.gestes:
                if g.avant is ecrit:
                    g.avant = relu
                application.suivre_les_noms(g.apres.inv, ecrit.inv)
        else:
            self._montrer(self._suite(reel, relu))
        self.derniere = dict(nombre=len(lot), duree=round(duree, 1), fin=time.monotonic(), ids=[g.client for g in lot])
        try:
            self._solder(lot)
        except (OSError, Erreur):
            pass            # leur numéro est au journal : ils ne seront pas refaits

    def _solder(self, gestes):
        """Ces gestes n'ont plus à être repris : leur ligne quitte le carnet où elle était notée."""
        restent = {g.source for g in self.gestes}
        for source in {g.source for g in gestes if g.source}:
            soldes = [g.operation for g in gestes if g.source == source]
            if source == self.chemin:
                if source in restent or not self.fichier:
                    self._ecrire_ligne(_coder(dict(soldes=soldes)))
                else:
                    self.fichier.truncate(0)
                    self.abime = False
            elif source in restent or not self._effacer(source):
                _ajouter(source, [dict(soldes=soldes)])

    def _bloquer(self, e, lot):
        """Quelque chose empêche d'écrire. Les gestes restent notés ; on réessaie."""
        code, message = getattr(e, "code", ""), getattr(e, "message", "") or str(e)
        with self.signal:
            self.en_route = 0
            if code == "SOURCE_MODIFIEE" and self.echecs.get(code, 0) < 3:      # enregistré dans Excel pile à ce moment
                self.echecs[code] = self.echecs.get(code, 0) + 1
                return
            if lot and not isinstance(e, OSError) and (not code or self._vient_du_geste(e)):
                # Un geste qui ne peut pas s'écrire ne doit pas retenir les autres : un par un, puis sans lui.
                print(f"Mise à jour des classeurs : {type(e).__name__} {e}", flush=True)
                if len(lot) == 1:
                    ident = lot[0].operation
                    self.echecs[ident] = self.echecs.get(ident, 0) + 1
                    if self.echecs[ident] < 2:
                        return
                    if self.echecs[ident] == 2:
                        try:
                            self._ecarter(lot[0], message)
                            return
                        except Exception as autre:
                            message = getattr(autre, "message", "") or str(autre)
                else:
                    self.echecs[""] = 1
                    return
            if isinstance(e, OSError):
                code, message = "RESEAU", "Le dossier de l'inventaire ne répond pas."
            elif code == "EXCEL_OUVERT":
                noms = ", ".join(sorted({n.removeprefix("~$").removeprefix(".~lock.").removesuffix("#") for n in e.details}))
                message = f"Ouvert dans Excel : {noms}. Fermez ce fichier : l'enregistrement reprendra tout seul."
            self.blocage = dict(code=code or "ERREUR", message=message, details=getattr(e, "details", None) or [])
            self.prochain, self.presse = time.monotonic() + ESSAI, False
            self.essais += 1
            # Pendant ce temps, un collègue peut écrire ; à la reprise, les gestes repartent de ce qu'il a laissé.
            self._rendre_la_main()
            if code == "CONFLIT":
                self._montrer_sans_les_gestes()
            self.cede = False
            self.signal.notify_all()

    def _vient_du_geste(self, e):
        """Ce refus ne tient ni au dossier (verrou, Excel, journal) ni à des classeurs illisibles."""
        if any(cadre.f_globals.get("__name__") == stockage.__name__ for cadre, _ligne in traceback.walk_tb(e.__traceback__)):
            return False
        try:
            with attente.sur_disque():
                lecture_rapide.consulter(self.dossier)
            return True
        except Exception:
            return False

    def _ecarter(self, geste, message):
        """Ce geste fait échouer l'écriture : les autres se font sans lui."""
        self._refuser([(geste, message)])
        self._solder([geste])
        self.echecs = {}
        self._refaire([g for g in self.gestes if g is not geste], lecture_rapide.consulter(self.dossier))

    # --- Attendre, fermer, reprendre, montrer

    def vider(self, delai=PATIENCE):
        """Revient une fois les classeurs à jour, ou dit ce qui l'empêche."""
        with self.signal:
            self.signal.wait_for(lambda: self.gestes or not self.menage, delai)
            if not self.gestes:
                return
            essais, self.presse, self.blocage = self.essais, True, None
            self._lancer()
            self.signal.notify_all()

            def fini():
                self.presse = bool(self.gestes)     # ceux qui arrivent entre-temps partent aussi sans attendre le calme
                return not (self.gestes or self.menage) or self.essais > essais
            self.signal.wait_for(fini, delai)
            if self.gestes:
                b = self.blocage or dict(code="RESEAU", message="Les classeurs ne sont pas encore à jour. Recommencez dans un instant.")
                raise Erreur(b["code"], b["message"], b.get("details"))

    def fermer(self, delai=PATIENCE):
        try:
            self.vider(delai)
        except Erreur as e:
            print(f"Reste noté pour la prochaine ouverture : {len(self.gestes)} ({e.message})", flush=True)
        with self.signal:
            if self.fichier:
                self._fermer_fichier()
                if not self.gestes:
                    self._effacer(self.chemin)
            self._rendre_la_main()

    def reprendre(self, auteur):
        """À l'ouverture : les gestes laissés par une panne ou une fermeture pressée entrent dans les classeurs."""
        dossier = _dossier(self.dossier)
        try:
            with os.scandir(dossier) as entrees:
                laisses = [e.name for e in entrees if NOM.fullmatch(e.name) and e.name != self.chemin.name and e.stat().st_size]
            with self.signal:
                self.refus = self.refus or _a_faire(dossier / REFUS)
        except OSError:
            return False
        # Le journal se relit ici, en arrière-plan : la première action n'aura pas à l'attendre.
        stockage.lire_journal(self.dossier)
        if not laisses or stockage.garde_pour_des_gestes(self.dossier):     # vides, ou ceux d'un poste allumé
            return False
        with self.signal:
            try:
                self._prendre_la_main(auteur)
            finally:
                if self.gestes:
                    self._lancer()
                else:
                    self._rendre_la_main()
        return bool(self.gestes)

    @contextmanager
    def directement(self, demande):
        """Une écriture qui ne passe pas par le carnet se suit de la même façon. Rend de quoi dire qu'elle a abouti."""
        self.vider()
        issue = {}
        self.direct = dict(id=demande.get("client_operation_id"), action=demande.get("action"), depuis=time.monotonic())
        self.rythme_direct.commencer()
        try:
            yield issue
        finally:
            duree, direct = self.rythme_direct.finir(bool(issue.get("applique"))), self.direct
            self.direct = None
            if issue.get("applique"):
                self.derniere = dict(nombre=1, duree=round(duree, 1), fin=time.monotonic(), ids=[direct["id"]])

    def etat(self, auteur=""):
        """Ce qui s'enregistre en ce moment : combien d'actions, depuis quand, pour combien de temps encore.
        Ne lit rien sur le serveur et n'attend personne."""
        maintenant, gestes, direct, route = time.monotonic(), list(self.gestes), self.direct, self.en_route
        actions = [dict(id=g.client, action=g.demande["action"], titre=g.titre, auteur=g.auteur, en_route=k < route)
                   for k, g in enumerate(gestes)]
        suivi, reste, depuis = self.rythme_direct if direct else self.rythme, 0.0, None
        ecriture = suivi.debut is not None
        if direct:
            actions.append(dict(id=direct["id"], action=direct["action"], titre="", auteur="", en_route=True))
            depuis, reste = direct["depuis"], suivi.reste()[1]
        elif gestes:
            depuis, reste = gestes[0].depuis, suivi.reste()[1]
            try:
                attendre = max(0.0, self._echeance() - maintenant)
            except IndexError:      # le dernier vient d'être rangé
                attendre = 0.0
            if ecriture and 0 < route < len(gestes):        # ceux-ci sont arrivés trop tard pour la mise à jour en route
                reste = max(reste, attendre) + suivi.duree()
            elif not ecriture:
                reste += attendre
        fini, duree = self.derniere, self.rythme.duree()
        return dict(
            attendu=round(min(CALME, max(.5, duree / 2)) + duree, 1),       # ce que prendra une action de plus
            actions=actions, ecriture=ecriture, etape=suivi.etape if ecriture else None,
            faits=suivi.faits, sur=suivi.total, ecoule=round(maintenant - depuis, 1) if depuis else 0,
            reste=round(reste, 1), attend=self.attend, blocage=self.blocage if gestes and self.blocage else None,
            refus=[{k: l.get(k) for k in ("operation", "quand", "auteur", "action", "titre", "raison")}
                   for l in self._refus_pour(auteur)],
            ouverture=self.ouverture,
            derniere=fini and dict(nombre=fini["nombre"], duree=fini["duree"], ids=fini["ids"],
                                   il_y_a=round(maintenant - fini["fin"], 1)))
