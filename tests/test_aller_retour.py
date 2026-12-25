"""Tout ce qui est écrit doit se relire : chaque champ de chaque fiche, un par un, à travers les classeurs Excel.

Un champ écrit mais jamais relu se perd sans bruit, puis s'efface au prochain enregistrement (c'est arrivé au
risque des tubes). Un nouveau champ du modèle doit passer ce test, ou figurer dans SANS_OBJET avec sa raison.
"""

from dataclasses import fields
from datetime import date

from .test_socle import Base

# Place, identité et champs qui ont leurs propres règles (et leurs propres tests).
SANS_OBJET = {
    "tubes": {"id", "boite", "ligne", "colonne", "issu_de", "champs", "groupe", "date_ajout", "lien"},
    "boites": {"id", "appareil", "etage", "rack", "tiroir", "place", "chemin", "gabarit", "detaillee", "etat", "groupes_positions",
               "photo", "photo_sha256", "date_entree"},
    "appareils": {"id", "nom", "type", "libelles_niveaux", "hierarchie_libre", "gabarit_rack", "gabarit_boite", "colonnes_tiroirs",
                  "facade_tiroirs", "photo", "photo_sha256", "ordre"},
    "racks": {"id", "appareil", "etage", "position", "gabarit"},
    "etages": {"id", "appareil", "numero", "capacite", "disposition", "colonnes_plateau", "rangees_plateau", "hauteur_utile", "taille_carreau_cm"},
    "tags": {"id", "nom", "etat"},
}
CHOIX = {"statut": "sorti", "risque": "Prion", "type_tube": "TT02", "type_echantillon": None, "notation_positions": "numerique", "ordre_remplissage": "colonne",
         "sauter_i": True, "constat": "ecarts", "verifiee_le": date(2026, 3, 14), "couleur": "#AA3355", "temperature": "-81 °C", "allure": "placard",
         "dimensions": (60, 70, 80), "variables_modele": ["volume"], "tags": None, "bouchon": "vert", "categorie": None, "stock_min": 3}


def valeur(f, objet, tag):
    """Une valeur différente de celle d'avant, du bon genre."""
    avant = getattr(objet, f.name)
    if f.name == "tags":
        return [tag]
    if f.name in CHOIX:
        return CHOIX[f.name]
    if isinstance(avant, bool):
        return not avant
    if isinstance(avant, date) or "date" in str(f.type):
        return date(2026, 3, 14)
    if isinstance(avant, (int, float)) or "int" in str(f.type):
        return (avant or 0) + 2
    return f"Essai {f.name}"


class AllerRetour(Base):
    def essayer(self, liste):
        inv = self.etat().apres
        tag = next(t.nom for t in inv.tags if t.etat == "actif")
        objet = max(getattr(inv, liste), key=lambda x: x.id)
        if liste == "tubes":
            objet = next(t for t in inv.tubes if t.statut == "present" and not t.issu_de)
        attendus = {f.name: valeur(f, objet, tag) for f in fields(objet) if f.name not in SANS_OBJET[liste]}
        attendus = {k: v for k, v in attendus.items() if v is not None}
        self.assertTrue(attendus)

        def tout_changer(c):
            o = next(x for x in getattr(c.inv, liste) if x.id == objet.id)
            for nom, v in attendus.items():
                setattr(o, nom, v)
        self.appliquer(tout_changer)
        relu = next(x for x in getattr(self.etat().apres, liste) if x.id == objet.id)
        perdus = {k: (getattr(relu, k), v) for k, v in attendus.items() if getattr(relu, k) != v}
        self.assertEqual(perdus, {}, f"{liste} : écrits mais pas relus tels quels (relu, attendu)")

    def test_tubes(self):
        self.essayer("tubes")

    def test_boites(self):
        self.essayer("boites")

    def test_appareils(self):
        self.essayer("appareils")

    def test_racks(self):
        self.essayer("racks")

    def test_etages(self):
        self.essayer("etages")

    def test_tags(self):
        self.essayer("tags")
