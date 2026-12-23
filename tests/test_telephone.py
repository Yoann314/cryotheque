"""Accès des téléphones : certificat fait sur place, ouverture et fermeture, échange chiffré complet."""

import http.client
import json
import os
import re
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from modeles.generateur import demos
from modeles.generateur.ecriture import ecrire_inventaire
from programme import certificat, lecture, serveur, telephone
from programme.erreurs import Erreur


class Certificat(unittest.TestCase):
    def test_accepte_par_ssl_avec_ses_adresses_et_ses_dates(self):
        with tempfile.TemporaryDirectory() as d:
            fichier = Path(d) / "c.pem"
            fichier.write_text(certificat.fabriquer(["192.168.1.20", "10.0.0.4"]), encoding="ascii")
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(fichier)    # la clé correspond au certificat
            lu = ssl._ssl._test_decode_cert(str(fichier))
        adresses = {valeur for genre, valeur in lu["subjectAltName"] if genre == "IP Address"}
        self.assertLessEqual({"192.168.1.20", "10.0.0.4"}, adresses)
        debut, fin = (ssl.cert_time_to_seconds(lu[c]) for c in ("notBefore", "notAfter"))
        self.assertLess(debut, time.time())
        self.assertLessEqual(fin - debut, 398 * 86400)    # au-delà, Safari refuse sans laisser continuer

    def test_jamais_deux_fois_la_meme_cle(self):
        self.assertNotEqual(certificat.fabriquer(["10.0.0.4"]), certificat.fabriquer(["10.0.0.4"]))


class Acces(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.maison = Path(dossier.name)
        self.adresses = ["192.168.1.20"]
        for cible, valeur in ((mock.patch.object(telephone.Path, "home", return_value=self.maison), None),
                              (mock.patch.object(telephone, "adresses_privees", side_effect=lambda: self.adresses), None)):
            cible.start()
            self.addCleanup(cible.stop)

    def telephones(self, **options):
        return telephone.Telephones("fictif", threading.Lock(), dict(derniere=None, fermeture=None), **options)

    def ouvrir(self, t, creer=None):
        faux = SimpleNamespace(code_partage="", server_address=("0.0.0.0", 8790), connectes=lambda _d: ["Ada"],
                               serve_forever=lambda: None, shutdown=mock.Mock(), server_close=mock.Mock())

        def fabrique(_dossier, _auteur, port, **options):
            faux.options, faux.code_partage, faux.server_address = options, options["code"], ("0.0.0.0", port)
            return faux
        with mock.patch.object(serveur, "creer", side_effect=creer or fabrique), mock.patch.object(serveur, "securiser") as chiffrer:
            etat = t.agir({"action": "ouvrir"})
            chiffrer.assert_called_once()
        return faux, etat

    def test_ferme_par_defaut_et_code_neuf_a_chaque_ouverture(self):
        t = self.telephones()
        self.assertEqual(t.etat(), dict(possible=True, ouvert=False))
        faux, etat = self.ouvrir(t)
        self.assertTrue(faux.options["partager"] and faux.options["securise"])
        self.assertIs(faux.options["verrou"], t.un_a_la_fois)    # une seule écriture à la fois, téléphone compris
        self.assertRegex(etat["code"], r"^[a-hjkmnp-z2-9]{8}$")
        self.assertEqual((etat["adresses"], etat["connectes"]), (["https://192.168.1.20:8790/"], ["Ada"]))
        self.assertEqual(t.agir({"action": "fermer"}), dict(possible=True, ouvert=False))
        faux.shutdown.assert_called_once()
        faux.server_close.assert_called_once()
        self.assertNotEqual(self.ouvrir(t)[1]["code"], etat["code"])

    def test_le_code_n_est_pas_garde_sur_le_disque(self):
        etat = self.ouvrir(self.telephones())[1]
        for fichier in self.maison.rglob("*"):
            if fichier.is_file():
                self.assertNotIn(etat["code"], fichier.read_text(encoding="utf-8"))

    def test_certificat_garde_puis_refait_si_l_adresse_change(self):
        pem = self.maison / ".cryotheque" / telephone.FICHIER
        self.ouvrir(self.telephones())
        premier = pem.read_text()
        if os.name == "posix":
            self.assertEqual(pem.stat().st_mode & 0o777, 0o600)
        self.ouvrir(self.telephones())
        self.assertEqual(pem.read_text(), premier)
        self.adresses = ["10.1.2.3"]
        self.ouvrir(self.telephones())
        self.assertNotEqual(pem.read_text(), premier)
        pem.write_text("abîmé", encoding="utf-8")
        self.ouvrir(self.telephones())
        self.assertIn("BEGIN CERTIFICATE", pem.read_text())

    def test_refus_expliques(self):
        for options in (dict(partage=True),):
            t = self.telephones(**options)
            self.assertFalse(t.etat()["possible"])
            with self.assertRaises(Erreur):
                t.agir({"action": "ouvrir"})
        with self.assertRaises(Erreur):
            self.telephones().agir({"action": "autre"})
        self.adresses = []
        with self.assertRaisesRegex(Erreur, "réseau privé"):
            self.telephones().agir({"action": "ouvrir"})

    def test_poste_cable_relie_au_partage_du_telephone(self):
        mac = ("lo0: flags=8049<UP>\n\tinet 127.0.0.1 netmask 0xff000000\nen0: flags=8863<UP>\n\tinet 10.4.2.9 netmask 0xffffff00\n"
               "utun4: flags=8051<UP>\n\tinet 10.31.70.81 --> 10.31.70.81 netmask 0xffffffff\nen1: flags=8863<UP>\n\tinet 172.20.10.3 netmask 0xfffffff0\n")
        linux = ("1: lo    inet 127.0.0.1/8 scope host lo\n2: eno1    inet 10.4.2.9/24 brd 10.4.2.255 scope global eno1\n"
                 "3: docker0    inet 172.17.0.1/16 scope global docker0\n4: wlp2s0    inet 172.20.10.3/28 scope global wlp2s0\n")
        for systeme, sortie in (("darwin", mac), ("linux", linux)):
            with self.subTest(systeme), mock.patch.object(telephone.sys, "platform", systeme), \
                    mock.patch.object(telephone.subprocess, "run", return_value=SimpleNamespace(stdout=sortie)):
                self.assertEqual(telephone._adresses_des_cartes(), ["10.4.2.9", "172.20.10.3"])

    def test_port_occupe_passe_au_suivant(self):
        essayes = []

        def creer(_dossier, _auteur, port, **options):
            essayes.append(port)
            if port < 8792:
                raise OSError(telephone.errno.EADDRINUSE, "occupé")
            return SimpleNamespace(code_partage=options["code"], server_address=("0.0.0.0", port), connectes=lambda _d: [],
                                   serve_forever=lambda: None)
        etat = self.ouvrir(self.telephones(), creer)[1]
        self.assertEqual((essayes, etat["adresses"]), ([8790, 8791, 8792], ["https://192.168.1.20:8792/"]))


class ServeurSansPort(serveur.Serveur):
    """Le même serveur, sans port ouvert : chaque connexion passe par une paire de prises reliées."""

    def __init__(self, adresse, gestionnaire):
        super().__init__(adresse, gestionnaire, bind_and_activate=False)

    def serve_forever(self, poll_interval=0.5):
        pass

    def shutdown(self):
        pass

    def relier(self):
        ici, la_bas = socket.socketpair()
        prise = self.socket.context.wrap_socket(la_bas, server_side=True, do_handshake_on_connect=False)

        def servir():
            try:
                self.finish_request(prise, ("127.0.0.1", 1))
            except OSError:
                pass
            finally:
                self.shutdown_request(prise)
        threading.Thread(target=servir, daemon=True).start()
        return ici


class Echange(unittest.TestCase):
    """Le parcours chiffré d'un téléphone, de la page de connexion à l'inventaire."""

    def test_sans_port(self):
        with mock.patch.object(serveur, "Serveur", ServeurSansPort):
            self.essayer(lambda t: t.serveur.relier())

    def test_port_ouvert_puis_ferme(self):
        try:
            with socket.socket() as s:
                s.bind(("0.0.0.0", 0))
        except PermissionError:
            self.skipTest("ouvrir un port est interdit ici")
        port = self.essayer(lambda _t: socket.create_connection(("127.0.0.1", self.port), timeout=20))
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=5).close()

    def essayer(self, relier):
        with tempfile.TemporaryDirectory() as d:
            maison, labo = Path(d) / "maison", Path(d) / "labo"
            maison.mkdir()
            ecrire_inventaire(demos.exemple_fifi()[0], str(labo))
            vie = dict(derniere=time.monotonic(), fermeture=None)
            t = telephone.Telephones(str(labo), threading.Lock(), vie)
            with mock.patch.object(telephone.Path, "home", return_value=maison), \
                    mock.patch.object(telephone, "adresses_privees", return_value=["127.0.0.1"]):
                etat = t.agir({"action": "ouvrir"})
                self.relier = lambda: relier(t)
                try:
                    self.parcours(t, etat, labo, vie, (maison / ".cryotheque" / telephone.FICHIER).read_text())
                finally:
                    t.agir({"action": "fermer"})
            return self.port

    def demander(self, methode, chemin, corps=None, **entetes):
        c = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=20)
        c.sock = self.contexte.wrap_socket(self.relier(), server_hostname="127.0.0.1")
        try:
            c.request(methode, chemin, json.dumps(corps) if corps is not None else None,
                      {"Origin": f"https://127.0.0.1:{self.port}", **self.cookie, **entetes})
            r = c.getresponse()
            return r.status, r.headers, r.read().decode()
        finally:
            c.close()

    def parcours(self, t, etat, labo, vie, pem):
        self.cookie, self.port = {}, int(re.search(r":(\d+)/", etat["adresses"][0])[1])
        # Le téléphone vérifie l'adresse et le certificat, et rien d'autre ne passe.
        self.contexte = ssl.create_default_context(cadata=pem[pem.index("-----BEGIN CERTIFICATE"):])
        with self.relier():    # un client muet ne bloque personne
            statut, _, page = self.demander("GET", "/")
        self.assertEqual(statut, 200)
        self.assertNotIn("X-Cryotheque", page)
        self.assertEqual(self.demander("GET", "/api/etat")[0], 401)
        self.assertEqual(self.demander("POST", "/api/connexion", dict(nom="Ada", code="faux"))[0], 403)
        statut, entetes, _ = self.demander("POST", "/api/connexion", dict(nom="Ada", code=etat["code"]))
        self.assertEqual(statut, 200)
        biscuit = entetes["Set-Cookie"]
        self.assertTrue("Secure" in biscuit and "HttpOnly" in biscuit)
        self.cookie = {"Cookie": biscuit.split(";")[0]}
        jeton = re.search(r'name="jeton" content="([^"]+)"', self.demander("GET", "/")[2])[1]
        cle = {"X-Cryotheque": jeton}
        tube = next(x for x in lecture.lire(str(labo)).inv.tubes if x.statut == "present")
        lu = json.loads(self.demander("GET", "/api/etat", **cle)[2])
        self.assertIn(tube.id, json.dumps(lu))
        self.assertEqual(t.etat()["connectes"], ["Ada"])
        # Le téléphone n'ouvre ni ne ferme l'accès : c'est l'affaire de l'ordinateur.
        self.assertFalse(json.loads(self.demander("GET", "/api/telephone", **cle)[2])["possible"])
        self.assertEqual(self.demander("POST", "/api/telephone", {"action": "fermer"}, **cle)[0], 409)
        self.demander("POST", f"/api/fermer?jeton={jeton}")
        self.assertIsNone(vie["fermeture"])    # la page de l'ordinateur reste ouverte


if __name__ == "__main__":
    unittest.main()
