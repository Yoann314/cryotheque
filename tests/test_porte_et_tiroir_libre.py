"""Photo collée sur la porte et tiroir libre : enregistrés, relus dans Excel, refusés quand il le faut."""
import base64
import struct
import zlib

from programme import api
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base


def photo():
    """Un vrai PNG bleu de 30 × 20, écrit à la main : Pillow n'est pas installé partout."""
    def bloc(nom, donnees):
        return struct.pack(">I", len(donnees)) + nom + donnees + struct.pack(">I", zlib.crc32(nom + donnees))
    image = (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", 30, 20, 8, 2, 0, 0, 0))
             + bloc(b"IDAT", zlib.compress((b"\0" + b"\x24\x59\xc4" * 30) * 20)) + bloc(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(image).decode()


class PorteEtTiroirLibre(Base):
    def appareil(self, nom):
        return next(a for a in api.etat(self.d)["appareils"] if a["nom"] == nom)

    def creer(self):
        appliquer(self, "creer_appareil", description=dict(
            nom="M20", type="tiroirs", allure="congelateur", temperature="-20 °C", gabarit_boite="GB01", rangees_tiroirs=[
                [dict(places=4, largeur=2, couches=1, hauteur=3, etagere=True, bac=True)],
                [dict(places=4, largeur=2, couches=1, hauteur=2, etagere=True)], [dict(places=4, largeur=2, couches=1)]]))
        return self.appareil("M20")

    def test_photo_sur_la_porte(self):
        ident = self.creer()["id"]
        appliquer(self, "modifier_photo_appareil", appareil=ident, photo=photo(), porte="photo:50;62.5;40|ecran:non")
        a = self.appareil("M20")
        self.assertEqual((a["decor_porte"], a["photo_disponible"]), ("photo:50;62.5;40|ecran:non", True))
        # La photo rendue dit sa version : la page reconnaît celle d'avant et ne la colle pas à la place de la nouvelle.
        self.assertEqual(api.photo_appareil(self.d, ident)["version"], a["photo_version"])
        appliquer(self, "modifier_photo_appareil", appareil=ident, porte="photo:20;30;250|nom:50;10;30")       # la photo déborde
        self.assertEqual((self.appareil("M20")["decor_porte"], self.appareil("M20")["photo_disponible"]), ("photo:20;30;250|nom:50;10;30", True))
        for mauvaise in ("50;62;60", "photo:50;62;900", "nom:a;b;c", "nom:non|nom:non", "toit:non"):
            with self.assertRaisesRegex(Erreur, "façade"):
                appliquer(self, "modifier_photo_appareil", appareil=ident, porte=mauvaise)
        appliquer(self, "modifier_photo_appareil", appareil=ident, photo="")
        self.assertEqual((self.appareil("M20")["decor_porte"], self.appareil("M20")["photo_disponible"]), ("nom:50;10;30", False))

    def test_tiroir_libre_empile_comme_une_etagere(self):
        a = self.creer()
        formes = {t["numero"]: (t["etagere"], t["bac"], t["hauteur"]) for r in a["rangees_tiroirs"] for t in r}
        self.assertEqual(formes, {3: (True, True, 3), 2: (True, False, 2), 1: (False, False, 1)})
        for nom, place in (("Bas", 1), ("Milieu", 5), ("Haut", 9)):       # trois l'une sur l'autre, sur quatre places au sol
            appliquer(self, "ranger", contenu=nom, ou=f"M20-3-{place}")
        with self.assertRaises(Erreur):
            appliquer(self, "ranger", contenu="Trop haut", ou="M20-3-13")
        # Redevenu une étagère, puis un tiroir libre : rien ne bouge.
        rangees = [[dict(t, places=t["places"]) for t in r] for r in a["rangees_tiroirs"]]
        for bac in (False, True):
            rangees[0][0]["bac"] = bac
            appliquer(self, "remodeler_tiroirs", appareil=a["id"], rangees=rangees)
            self.assertEqual(self.appareil("M20")["rangees_tiroirs"][0][0]["bac"], bac)
            self.assertEqual({b["adresse"] for b in api.etat(self.d)["boites"].values() if b["contenu"] in ("Bas", "Milieu", "Haut")},
                             {"M20-3-1", "M20-3-5", "M20-3-9"})
