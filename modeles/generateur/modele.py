"""Modèle en mémoire d'un inventaire, utilisé pour produire les classeurs.

Ce module ne connaît pas Excel. Il calcule adresses, héritage des tags,
positions et remplissage, à partir d'objets identifiés par un ID stable.
"""

from __future__ import annotations  # « X | None » avec Python 3.9

import json
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date

from . import catalogue

LARGEUR_MAX_TIROIR = 8   # en largeurs de boîte
COUCHES_MAX_TIROIR = 6
HAUTEUR_MAX_TIROIR = 8   # en hauteurs de boîte
HAUTEUR_BOITE_CM = 5.3


def couches_par_defaut(places):
    return 2 if places >= 4 else 1


def lire_facade(texte):
    """« 1=2x3, 2=1x3 / 3=1x2 » → [[(1, 2, 3), (2, 1, 3)], [(3, 1, 2)]] ; ValueError si illisible."""
    rangees = []
    for morceau in str(texte or "").split("/"):
        rangee = []
        for element in morceau.split(","):
            element = element.strip().replace("×", "x").replace("X", "x").replace(" ", "")
            if not element:
                continue
            numero, _, taille = element.partition("=")
            largeur, _, couches = taille.partition("x")
            rangee.append((int(numero.lstrip("Tt")), int(largeur or 1), int(couches or 1)))
        if rangee:
            rangees.append(rangee)
    return rangees


def ecrire_facade(rangees):
    return " / ".join(", ".join(f"{n}={l}x{c}" for n, l, c in r) for r in rangees)


def rangees_tiroirs(app, tiroirs):
    """Rangées de la façade d'un frigo à tiroirs, du haut vers le bas.

    Les tiroirs absents de la façade (ou une façade illisible) se rangent en grille régulière,
    avec les numéros les plus hauts en haut et le tiroir 1 en bas.
    """
    par_numero = {t.numero: t for t in tiroirs}
    rangees, places = [], set()
    try:
        lues = lire_facade(getattr(app, "facade_tiroirs", ""))
    except ValueError:
        lues = []
    for r in lues:
        rangee = []
        for n, l, c in r:
            t = par_numero.get(n)
            if t and n not in places:
                places.add(n)
                rangee.append((t, max(1, min(LARGEUR_MAX_TIROIR, l)), max(1, min(COUCHES_MAX_TIROIR, c))))
        if rangee:
            rangees.append(rangee)
    reste = sorted((t for t in tiroirs if t.numero not in places), key=lambda t: t.numero, reverse=True)
    colonnes = max(1, min(getattr(app, "colonnes_tiroirs", 1) or 1, len(reste) or 1))
    rangees_reste = []
    for debut in range(0, len(reste), colonnes):
        rangees_reste.append([(t, 1, couches_par_defaut(t.places)) for t in reste[debut:debut + colonnes]])
    rangees[0:0] = rangees_reste
    return rangees


def fiche_tiroir(t, largeur, couches):
    """Un tiroir de façade tel que l'interface et l'assistant le décrivent."""
    return dict(numero=t.numero, places=t.places, largeur=largeur, couches=couches, nom=t.nom, etagere=t.etagere, bac=t.bac,
                hauteur=t.hauteur_boites(2 if t.etagere else couches))


@dataclass
class Appareil:
    id: str
    nom: str
    type: str  # vertical | tiroirs | paillasse | azote | personnalise
    temperature: str
    libelles_niveaux: tuple = ()  # noms personnalisables des quatre segments d'adresse
    hierarchie_libre: bool = False  # type personnalisé à contenants parentés de profondeur variable
    piece: str = ""
    couleur: str = ""
    heriter_tags: bool = True
    notation_positions: str = ""  # vide = héritée de l'inventaire
    ordre_remplissage: str = ""  # vide = hérité de l'inventaire
    sauter_i: bool | None = None  # None = hérité de l'inventaire
    gabarit_rack: str = "GR04"
    gabarit_boite: str = "GB01"
    colonnes_tiroirs: int = 1  # congélateur à tiroirs : tiroirs côte à côte par rangée
    # Façade libre d'un frigo à tiroirs : « 1=2x3, 2=1x3 / 3=1x2 » — rangées de haut en bas
    # séparées par « / », chaque tiroir « numéro=largeur x couches ». Vide : grille régulière.
    facade_tiroirs: str = ""
    # Forme dessinée en 3D (étagère, paillasse, placard, armoire, incubateur, frigo…). Vide : selon le
    # type et la température. Ne change ni la structure ni les adresses.
    allure: str = ""
    dimensions: tuple = (None, None, None)
    tags: list = field(default_factory=list)
    remarques: str = ""
    marque: str = ""
    modele: str = ""
    numero_serie: str = ""
    numero_inventaire: str = ""
    date_achat: date | None = None
    contrat_maintenance: str = ""
    dernier_degivrage: date | None = None
    prochaine_maintenance: date | None = None
    contact_alarme: str = ""
    emplacement_cle: str = ""
    consigne_panne: str = ""
    photo: str = ""  # photo descriptive de l'appareil, en data URI JPEG/PNG/WebP
    photo_sha256: str = ""  # empreinte comparable ; l'image est conservée dans Cryothèque.xlsx
    decor_porte: str = ""  # « photo:50;65;60|nom:50;12;70|ecran:non » : centre et largeur en % de la porte (interface/3d/objets/decor-porte.js)
    rythmes_entretien: str = ""  # « degivrage=12m; azote=7j » : combien de temps entre deux gestes du même genre
    ordre: int = 0  # rang choisi parmi les appareils ; 0 = jamais rangé, à la suite des autres


@dataclass
class Etage:
    """Étage d'un appareil vertical, ou étagère d'une paillasse."""
    id: str
    appareil: str
    numero: int
    capacite: int  # racks (disposition « racks ») ou places (« ouverte »)
    disposition: str = "racks"
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    remarques: str = ""
    nom: str = ""  # nom libre affiché (« Haut », « Anticorps »…) ; vide = « Étage n »
    colonnes_plateau: int = 0
    rangees_plateau: int = 0
    hauteur_utile: float = 0
    taille_carreau_cm: float = 0


@dataclass
class Rack:
    id: str
    nom: str
    appareil: str
    etage: int
    position: int
    gabarit: str
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    couleur: str = ""
    remarques: str = ""


@dataclass
class Tiroir:
    """Tiroir d'un rack (parent = ID du rack) ou d'un congélateur à tiroirs (parent = ID de l'appareil).

    Dans un congélateur à tiroirs, il peut être plus haut que ses couches de boîtes (hauteur_utile, en cm),
    ou n'être qu'une étagère (disposition « ouverte ») où boîtes et objets s'empilent librement ; « bac » : la même
    chose dans un tiroir qui se tire."""
    id: str
    parent: str
    appareil: str
    numero: int
    places: int
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    remarques: str = ""
    nom: str = ""
    disposition: str = ""
    hauteur_utile: float = 0

    @property
    def etagere(self):
        """On y empile librement : étagère, ou tiroir libre."""
        return self.disposition in ("ouverte", "bac")

    @property
    def bac(self):
        """Tiroir libre : une façade de tiroir, l'intérieur d'une étagère."""
        return self.disposition == "bac"

    def hauteur_boites(self, defaut):
        """Hauteur intérieure, en boîtes empilées."""
        return max(1, round(self.hauteur_utile / HAUTEUR_BOITE_CM)) if self.hauteur_utile else defaut


@dataclass
class Contenant:
    """Nœud d'une hiérarchie personnalisée ; parent = appareil ou autre contenant."""
    id: str
    appareil: str
    parent: str
    numero: int
    capacite: int = 0  # nombre de places si c'est une feuille ; 0 si le nœud a des enfants
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    remarques: str = ""


@dataclass
class ObjetPose:
    id: str
    type: str
    appareil: str
    plateau: int
    colonne: int
    rangee: int
    largeur: int
    profondeur: int
    hauteur: int
    nom: str
    tags: list = field(default_factory=list)
    quantite: int = 1
    champs: dict = field(default_factory=dict)


@dataclass
class Boite:
    id: str
    appareil: str
    etage: int | None
    rack: int | None
    tiroir: int | None
    place: int
    contenu: str
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    notation_positions: str = ""  # vide = héritée de l'appareil / inventaire
    ordre_remplissage: str = ""
    sauter_i: bool | None = None
    gabarit: str = "GB01"
    detaillee: bool = False
    date_entree: date | None = None
    etat: str = "occupee"
    risque: str = "aucun"
    remarques: str = ""
    chemin: tuple = ()  # coordonnées variables pour un appareil à hiérarchie libre
    groupes_positions: list = field(default_factory=list)  # groupes nommés de positions, indépendants des groupes d'aliquots
    couleur: str = ""  # couleur d'affichage manuelle, distincte des tags
    photo: str = ""  # image du couvercle/de l'intérieur, en data URI JPEG/PNG/WebP
    photo_sha256: str = ""  # empreinte comparable ; l'image elle-même reste dans Cryothèque.xlsx
    verifiee_le: date | None = None  # dernier contrôle devant l'appareil (programme/controle.py)
    verifiee_par: str = ""
    constat: str = ""  # conforme, ecarts ou introuvable
    stock_min: int | None = None  # prévenir quand il reste ce nombre de tubes, ou moins
    code: str = ""  # code-barres déjà collé sur la boîte ou le rack
    garder_jusqu_au: date | None = None  # fin de garde écrite pour elle (programme/garde.py)

    @property
    def cle(self):
        """Clé de sa place : (étage, rack, tiroir, place), ou le chemin d'une hiérarchie libre."""
        return self.chemin or (self.etage, self.rack, self.tiroir, self.place)


@dataclass
class Tube:
    id: str
    boite: str
    ligne: int | None
    colonne: int | None
    nom: str
    type_echantillon: str
    type_tube: str = "TT01"
    tags: list = field(default_factory=list)
    heriter_tags: bool = True
    statut: str = "present"
    date_congelation: date | None = None
    provenance: str = ""
    bouchon: str = ""
    groupe: str = ""
    notes: str = ""
    lien: str = ""
    lien_b414: str = ""
    lien_cle: str = ""
    precieux: bool = False
    risque: str = "aucun"
    cycles: int | None = 0
    quantite: str = ""
    issu_de: str = ""
    date_ajout: date | None = None
    champs: dict = field(default_factory=dict)
    variables_modele: list = field(default_factory=list)
    code: str = ""  # code-barres du fabricant ou du laboratoire, unique
    garder_jusqu_au: date | None = None  # fin de garde écrite pour lui


CHAMP_MICROTUBES = "personnel_microtubes"


@dataclass
class Microtube:
    """Petit tube rangé dans un Falcon : une fiche de la liste gardée dans le champ du Falcon."""
    id: str
    nom: str
    bouchon: str = ""
    statut: str = "present"
    tags: list = field(default_factory=list)
    champs: dict = field(default_factory=dict)
    # Ce qu'une fiche de tube complète porte en plus.
    notes: str = ""
    provenance: str = ""
    date_congelation: date | None = None


def fiches_microtubes(tube):
    """Les fiches telles qu'elles sont gardées dans le champ du Falcon ; None si la liste ne se lit pas."""
    brut = tube.champs.get(CHAMP_MICROTUBES)
    if not brut:
        return []
    try:
        liste = json.loads(brut)
    except (TypeError, ValueError):
        return None
    if not isinstance(liste, list):
        return None
    return [{**m, "id": str(m.get("id") or i)} for i, m in enumerate(liste, 1) if isinstance(m, dict)]


def microtubes(tube):
    """Les petits tubes d'un Falcon, dans l'ordre ; une liste abîmée ne montre rien plutôt que d'arrêter le logiciel."""
    return [Microtube(id=m["id"], nom=str(m.get("nom") or ""), bouchon=str(m.get("bouchon") or ""),
                      statut="sorti" if m.get("statut") == "sorti" else "present",
                      tags=[str(x) for x in m["tags"]] if isinstance(m.get("tags"), list) else [],
                      champs=m["champs"] if isinstance(m.get("champs"), dict) else {})
            for m in fiches_microtubes(tube) or []]


@dataclass
class Tag:
    id: str
    nom: str
    categorie: str  # nom de catégorie (Personne, Projet, Équipe, Autre…)
    couleur: str
    synonymes: str = ""
    description: str = ""
    etat: str = "actif"


@dataclass
class Inventaire:
    id: str
    nom: str
    labo: str = ""
    langue: str = "fr"
    auteur: str = "Cryothèque"
    date: date = field(default_factory=date.today)
    appareils: list = field(default_factory=list)
    etages: list = field(default_factory=list)
    racks: list = field(default_factory=list)
    tiroirs: list = field(default_factory=list)
    contenants: list = field(default_factory=list)
    boites: list = field(default_factory=list)
    objets_poses: list = field(default_factory=list)
    catalogue_objets: dict = field(default_factory=dict)
    tubes: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    emprunts: list = field(default_factory=list)  # historique de prêts conservé dans Détails.xlsx
    entretiens: list = field(default_factory=list)  # carnet d'entretien des appareils, dans Détails.xlsx
    sauter_i: bool = False
    notation_positions: str = "alphanumerique"
    ordre_remplissage: str = "ligne"
    # Gabarits lus dans Configuration.xlsx ; ceux du catalogue servent de repli.
    gabarits_racks: dict = field(default_factory=dict)
    gabarits_boites: dict = field(default_factory=dict)
    # Lus dans Configuration.xlsx par le programme (le générateur part du catalogue).
    types: list = field(default_factory=list)       # [{nom, champs: [{cle, libelle, genre…}]}]
    categories: list = field(default_factory=list)  # [{nom, icone, un_seul, obligatoire, description}]
    # Palettes lues depuis Configuration.xlsx ; chaque entrée est une liste de
    # (nom français, nom anglais, code hexadécimal). Le catalogue sert de repli.
    palettes: dict = field(default_factory=dict)
    bibliotheque_variables: dict = field(default_factory=dict)
    variables_fusionnees: list = field(default_factory=list)
    modeles_tubes: list = field(default_factory=lambda: __import__("programme.variables", fromlist=["modeles_depart"]).modeles_depart())
    liens_fournisseurs: dict = field(default_factory=dict)    # « boite:GB01 » → adresse web (programme/fournisseurs.py)
    vues_colonnes_boites: list = field(default_factory=list)  # vues partagées du mini tableur des boîtes
    glossaire: list = field(default_factory=lambda: [
        dict(id=f"GL{i:04d}", groupe=g, termes=t, actif=True, fourni=True)
        for i, (g, t) in enumerate(catalogue.GLOSSAIRE, start=1)])
    archives: list = field(default_factory=list)    # ID des appareils archivés
    ids_reserves: list = field(default_factory=list)  # IDs encore conservés dans la corbeille
    revision: int = 0

    # --- gabarits ----------------------------------------------------------
    def g_rack(self, ident):
        return self.gabarits_racks.get(ident) or gabarit_rack(ident)

    def format_cherchable(self, b):
        """Ce qu'on tape pour retrouver une boîte à sa forme : « falcon », « lames », « sachet ». Vide pour une grille banale."""
        nom = self.g_boite(b.gabarit)["noms"][0 if self.langue == "fr" else 1] or ""
        return "" if nom.startswith(("Grille ", "Grid ")) else nom

    def g_boite(self, ident):
        return self.gabarits_boites.get(ident) or gabarit_boite(ident)

    # --- recherche ---------------------------------------------------------
    def de_appareil(self, ident):
        """Vue réduite à un seul appareil. Les objets sont partagés : ne rien y modifier."""
        boites = [b for b in self.boites if b.appareil == ident]
        ids = {b.id for b in boites}
        return replace(self, appareils=[a for a in self.appareils if a.id == ident], boites=boites,
                       tubes=[t for t in self.tubes if t.boite in ids],
                       **{k: [o for o in getattr(self, k) if o.appareil == ident]
                          for k in ("etages", "racks", "tiroirs", "contenants", "objets_poses")})

    @contextmanager
    def fige(self):
        """Rien ne bouge dans l'inventaire pendant ce bloc : chercher un objet ne parcourt plus toute une liste."""
        if "_index" in self.__dict__:
            yield self
            return
        index = {}
        for genre, objets, cle in (("appareil", self.appareils, lambda x: x.id), ("boite", self.boites, lambda x: x.id),
                                   ("etage", self.etages, lambda x: (x.appareil, x.numero)), ("tag", self.tags, lambda x: x.nom),
                                   ("rack", self.racks, lambda x: (x.appareil, x.etage, x.position)),
                                   ("tiroir", self.tiroirs, lambda x: (x.parent, x.numero))):
            place = index[genre] = {}
            for x in objets:
                place.setdefault(cle(x), x)     # le premier, comme en parcourant la liste
        self._index = index
        try:
            yield self
        finally:
            del self._index

    def __getstate__(self):
        """L'index ne sort jamais du bloc où il vaut : une copie n'en hérite pas."""
        return {k: v for k, v in self.__dict__.items() if k != "_index"}

    def _indexe(self, genre, cle):
        """(trouvé dans l'index ?, objet ou None)"""
        index = self.__dict__.get("_index")
        return (False, None) if index is None else (True, index[genre].get(cle))

    def appareil(self, ident):
        su, trouve = self._indexe("appareil", ident)
        return trouve if su and trouve else next(a for a in self.appareils if a.id == ident)

    def etage(self, appareil, numero):
        su, trouve = self._indexe("etage", (appareil, numero))
        return trouve if su else next((e for e in self.etages if e.appareil == appareil and e.numero == numero), None)

    def rack_a(self, appareil, etage, position):
        su, trouve = self._indexe("rack", (appareil, etage, position))
        return trouve if su else next((r for r in self.racks
                     if r.appareil == appareil and r.etage == etage and r.position == position), None)

    def tiroirs_de(self, parent):
        return sorted((t for t in self.tiroirs if t.parent == parent), key=lambda t: t.numero)

    def tiroir(self, parent, numero):
        su, trouve = self._indexe("tiroir", (parent, numero))
        return trouve if su else next((t for t in self.tiroirs if t.parent == parent and t.numero == numero), None)

    def contenant(self, ident):
        return next((c for c in self.contenants if c.id == ident), None)

    def boite(self, ident):
        su, trouve = self._indexe("boite", ident)
        return trouve if su and trouve else next(b for b in self.boites if b.id == ident)

    def tag(self, nom):
        su, trouve = self._indexe("tag", nom)
        return trouve if su else next((t for t in self.tags if t.nom == nom), None)

    # --- adresses ----------------------------------------------------------
    def adresse_boite(self, b):
        nom = self.appareil(b.appareil).nom
        niveaux = b.chemin or tuple(n for n in (b.etage, b.rack, b.tiroir, b.place) if n is not None)
        return "-".join([nom] + [str(n) for n in niveaux])

    def adresse_rack(self, r):
        return f"{self.appareil(r.appareil).nom}-{r.etage}-{r.position}"

    def position_texte(self, tube):
        from programme import metier
        boite = self.boite(tube.boite)
        return metier.texte_position(self, boite.gabarit, tube.ligne, tube.colonne, boite)

    def adresse_tube(self, tube):
        b = self.boite(tube.boite)
        pos = self.position_texte(tube)
        return self.adresse_boite(b) + (f":{pos}" if pos else "")

    # --- tags ---------------------------------------------------------------
    def chaine_boite(self, b):
        """Contenants d'une boîte, du plus grand au plus petit : [(objet, libellé)]."""
        res = []
        app = self.appareil(b.appareil)
        res.append((app, app.nom))
        if app.hierarchie_libre and b.chemin:
            par = app.id
            chemin = []
            for numero in b.chemin[:-1]:
                c = next((x for x in self.contenants if x.appareil == app.id and x.parent == par
                          and x.numero == numero), None)
                if not c:
                    break
                chemin.append(c)
                par = c.id
            for profondeur, c in enumerate(chemin):
                libelle = (app.libelles_niveaux[profondeur] if profondeur < len(app.libelles_niveaux)
                           else ("Container" if self.langue == "en" else "Contenant"))
                res.append((c, f"{libelle} {c.numero}"))
            return res
        if b.etage is not None:
            e = self.etage(b.appareil, b.etage)
            if e:
                res.append((e, f"{etiquette('etage', self.langue, app.type)} {e.numero}"))
        rack = None
        if b.rack is not None:
            rack = self.rack_a(b.appareil, b.etage, b.rack)
            if rack:
                res.append((rack, rack.nom))
        if b.tiroir is not None:
            parent = rack.id if rack else app.id
            t = self.tiroir(parent, b.tiroir)
            if t:
                res.append((t, self.nom_tiroir(app, t)))
        return res

    def nom_tiroir(self, app, t):
        """« Tiroir 3 », « Étagère 2 — Anticorps » : le numéro reste l'adresse."""
        quoi = etiquette("etagere" if t.etagere and not t.bac else "tiroir", self.langue, app.type)
        return f"{quoi} {t.numero}" + (f" — {t.nom}" if t.nom else "")

    def chaine_rack(self, r):
        app = self.appareil(r.appareil)
        res = [(app, app.nom)]
        e = self.etage(r.appareil, r.etage)
        if e:
            res.append((e, f"{etiquette('etage', self.langue, app.type)} {e.numero}"))
        return res

    @staticmethod
    def _herites(chaine, directs, heriter=True):
        vus, res = set(directs), []
        if not heriter:
            return res
        # La chaîne arrive du plus grand contenant au plus petit. Le dernier
        # contenant qui coupe l'héritage devient la nouvelle racine.
        debut = max((i for i, (objet, _lib) in enumerate(chaine)
                     if not getattr(objet, "heriter_tags", True)), default=0)
        for objet, _lib in chaine[debut:]:
            for t in objet.tags:
                if t not in vus:
                    vus.add(t)
                    res.append(t)
            if not getattr(objet, "heriter_tags", True):
                break
        return res

    def tags_herites_boite(self, b):
        return self._herites(self.chaine_boite(b), b.tags, b.heriter_tags)

    def tags_herites_rack(self, r):
        return self._herites(self.chaine_rack(r), r.tags, r.heriter_tags)

    def tags_herites_tube(self, tube):
        b = self.boite(tube.boite)
        return self._herites(self.chaine_boite(b) + [(b, b.contenu)], tube.tags, tube.heriter_tags)

    def tag_principal(self, b, categorie="Personne"):
        for nom in b.tags + self.tags_herites_boite(b):
            t = self.tag(nom)
            if t and t.categorie == categorie:
                return t
        return None

    # --- remplissage --------------------------------------------------------
    def remplissage(self, b, nombre=None):
        if not b.detaillee:
            return ""
        n = nombre if nombre is not None else sum(
            1 for t in self.tubes if t.boite == b.id and t.statut in ("present", "sorti"))
        cap = self.g_boite(b.gabarit)["capacite"]
        return f"{n} / {cap}" if cap else str(n)


def compter_tubes(inv):
    """Nombre de tubes présents ou sortis par boîte pour le rendu des plans."""
    return Counter(t.boite for t in inv.tubes if t.statut in ("present", "sorti"))


ETIQUETTES = {
    "etage": ("Étage", "Shelf"), "rack": ("Rack", "Rack"),
    "tiroir": ("Tiroir", "Drawer"), "place": ("Place", "Slot"),
    "etagere": ("Étagère", "Shelf"),
}


ETIQUETTES_AZOTE = {
    "etage": ("Canister", "Canister"), "rack": ("Canne / portoir", "Cane / rack"),
    "tiroir": ("Niveau", "Level"), "place": ("Position", "Position"),
    "etagere": ("Canister", "Canister"),
}


def etiquette(cle, langue, type_appareil=None, libelles_niveaux=()):
    if len(libelles_niveaux) == 4:
        index = {"etage": 0, "etagere": 0, "rack": 1, "tiroir": 2, "place": 3}[cle]
        if libelles_niveaux[index]:
            return libelles_niveaux[index]
    fr, en = (ETIQUETTES_AZOTE if type_appareil == "azote" else ETIQUETTES)[cle]
    return fr if langue == "fr" else en


def lettre_ligne(n, sauter_i=False):
    lettres = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if not (sauter_i and c == "I")]
    return lettres[n - 1]


def gabarit_boite(ident):
    for gid, noms, genre, lignes, colonnes, cap, types, hauteur in catalogue.GABARITS_BOITES:
        if gid == ident:
            return dict(id=gid, noms=noms, genre=genre, lignes=lignes, colonnes=colonnes,
                        capacite=cap, types=types, hauteur=hauteur)
    raise KeyError(ident)


def gabarit_rack(ident):
    for g in catalogue.racks_fournis():
        if g["id"] == ident:
            return g
    raise KeyError(ident)
