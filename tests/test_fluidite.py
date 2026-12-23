"""Ce qui rend le logiciel fluide sans rien changer aux données : réponses 304, textes des plans retenus."""

import gzip
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openpyxl import load_workbook

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import application, lecture, metier, rapprochement, serveur


class FauxReseau:
    """Remplace la prise réseau : le test n'ouvre aucun port."""
    def __init__(self, requete):
        self.entree, self.sortie = io.BytesIO(requete), io.BytesIO()

    def makefile(self, *_args, **_kw):
        return self.entree

    def sendall(self, octets):
        self.sortie.write(octets)

    def settimeout(self, _delai):
        pass


class Reponses(unittest.TestCase):
    def requete(self, chemin, partager=False, **entetes):
        recu = {}

        def faux_serveur(_adresse, gestionnaire):
            recu["gestionnaire"] = gestionnaire
            return SimpleNamespace(server_port=8000)
        with patch.object(serveur.lecture, "lire", return_value=SimpleNamespace(inv=SimpleNamespace(id="test"))), \
                patch.object(serveur, "Serveur", faux_serveur):
            httpd = serveur.creer("fictif", "test", partager=partager, securise=partager, code="code")
        lignes = [f"GET {chemin} HTTP/1.0", "Host: 127.0.0.1:8000", f"X-Cryotheque: {httpd.jeton}"]
        lignes += [f"{cle.replace('_', '-')}: {valeur}" for cle, valeur in entetes.items()]
        reseau = FauxReseau(("\r\n".join(lignes) + "\r\n\r\n").encode())
        recu["gestionnaire"](reseau, ("127.0.0.1", 1), httpd)
        tete, _, corps = reseau.sortie.getvalue().partition(b"\r\n\r\n")
        premiere, *reste = tete.decode().split("\r\n")
        return int(premiere.split()[1]), dict(l.split(": ", 1) for l in reste), corps

    def test_etat_inchange_non_renvoye(self):
        with patch("programme.lecture_rapide.etat", return_value={"revision": 1}):
            statut, entetes, corps = self.requete("/api/etat")
            self.assertEqual((statut, corps), (200, b'{"revision": 1}'))
            self.assertEqual(entetes["Cache-Control"], "no-store")
            statut, _, corps = self.requete("/api/etat", If_None_Match=entetes["ETag"])
            self.assertEqual((statut, corps), (304, b""))
        with patch("programme.lecture_rapide.etat", return_value={"revision": 2}):
            statut, _, corps = self.requete("/api/etat", If_None_Match=entetes["ETag"])
            self.assertEqual((statut, corps), (200, b'{"revision": 2}'))

    def test_fichiers_revalides_et_page_jamais_gardee(self):
        statut, entetes, corps = self.requete("/app.js")
        self.assertEqual((statut, entetes["Cache-Control"]), (200, "no-cache"))
        self.assertEqual(self.requete("/app.js", If_None_Match=entetes["ETag"])[0], 304)
        statut, entetes, _ = self.requete("/")
        self.assertEqual((statut, entetes["Cache-Control"]), (200, "no-store"))   # elle contient le jeton
        self.assertNotIn("ETag", entetes)

    def test_compression_en_reseau_seulement(self):
        _, entetes, clair = self.requete("/style.css", Accept_Encoding="gzip")
        self.assertNotIn("Content-Encoding", entetes)
        statut, entetes, corps = self.requete("/style.css", partager=True, Accept_Encoding="gzip")
        self.assertEqual((statut, entetes["Content-Encoding"]), (200, "gzip"))
        self.assertEqual(gzip.decompress(corps), clair)
        self.assertLess(len(corps), len(clair) / 2)


class TextesDesPlans(unittest.TestCase):
    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp(prefix="cryo-fluidite-"))
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        inv, details = demos.exemple_fifi()
        ecrire_inventaire(inv, self.dossier, **details)
        rapprochement._textes_plans.clear()

    def ajouter(self, nom):
        inv = application.consulter(self.dossier)[1].apres
        appareil, cle = metier.places_libres(inv)[0]
        adresse = metier.adresse_de(inv, appareil.id, cle)

        def op(c):
            return metier.ranger(c.inv, nom, adresse, [], c.ids_pris()).id
        apercu = application.executer(self.dossier, op, appliquer=False, auteur="test")
        return application.executer(self.dossier, op, appliquer=True, auteur="test", apercu=apercu["apercu"])

    def conflits(self):
        return [c["type"] for c in application.consulter(self.dossier)[1].conflits]

    def test_retenus_identiques_a_une_relecture(self):
        self.ajouter("Essai fluidité")
        self.assertTrue(rapprochement._textes_plans)
        lot = lecture.lire(self.dossier)
        onglets = lot.reference["zones_plans"]
        retenus = rapprochement._textes_des_plans(lot, onglets)
        rapprochement._textes_plans.clear()
        self.assertEqual(retenus, rapprochement._textes_des_plans(lecture.lire(self.dossier), onglets))

    def test_texte_tape_dans_le_plan_toujours_vu(self):
        self.ajouter("Essai fluidité")
        self.assertNotIn("ZONE_CALCULEE", self.conflits())
        chemin = lecture.chemins(self.dossier)["plans"]
        onglet = next(iter(lecture.lire(self.dossier).reference["zones_plans"]))
        wb = load_workbook(chemin)
        wb[onglet].cell(row=wb[onglet].max_row + 3, column=2, value="note tapée à la main")
        wb.save(chemin)
        self.assertIn("ZONE_CALCULEE", self.conflits())


if __name__ == "__main__":
    unittest.main()
