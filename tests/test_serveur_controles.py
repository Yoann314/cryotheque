import http.client
import json
import re
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from programme import serveur


class ControlesServeur(unittest.TestCase):
    def demarrer(self, partage=False):
        with patch.object(serveur.lecture, "lire", return_value=SimpleNamespace(inv=SimpleNamespace(id="test"))):
            httpd = serveur.creer("fictif", "test", partager=partage, securise=partage, code="code")
        fil = threading.Thread(target=httpd.serve_forever, daemon=True)
        fil.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd

    def requete(self, httpd, chemin, corps, entetes):
        connexion = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
        try:
            connexion.request("POST", chemin, body=corps, headers=entetes)
            reponse = connexion.getresponse()
            reponse.read()
            return reponse.status
        finally:
            connexion.close()

    def test_authentification_avant_lecture_et_tailles_invalides(self):
        httpd = self.demarrer()
        self.assertEqual(self.requete(httpd, "/api/action", b"", {"Content-Length": "-1"}), 401)
        jeton = {"X-Cryotheque": httpd.jeton}
        for taille, statut in (("-1", 400), ("0", 400), ("abc", 400), ("36000001", 413)):
            with self.subTest(taille=taille):
                self.assertEqual(self.requete(httpd, "/api/action", b"", {**jeton, "Content-Length": taille}), statut)
        self.assertEqual(self.requete(httpd, "/api/action", b"{}", {**jeton, "Transfer-Encoding": "chunked"}), 400)

    def test_origine_et_formulaire_de_partage(self):
        httpd = self.demarrer(partage=True)
        origine = f"https://127.0.0.1:{httpd.server_port}"
        self.assertEqual(self.requete(httpd, "/api/connexion", b"{}", {"Origin": "https://exemple.invalid"}), 403)
        self.assertEqual(self.requete(httpd, "/api/connexion", b"[]", {"Origin": origine}), 400)
        self.assertEqual(self.requete(httpd, "/api/action", b"{}", {"Origin": origine, "Cookie": "CryoSession=expiree"}), 401)

    def test_session_expiree_ne_lit_et_ne_modifie_plus(self):
        httpd = self.demarrer(partage=True)
        origine = f"https://127.0.0.1:{httpd.server_port}"
        instant = [100.0]
        with patch.object(serveur, "time", SimpleNamespace(monotonic=lambda: instant[0])):
            connexion = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
            self.addCleanup(connexion.close)
            connexion.request("POST", "/api/connexion", json.dumps({"nom": "Test", "code": "code"}), {"Origin": origine})
            reponse = connexion.getresponse()
            self.assertEqual(reponse.status, 200)
            cookie = reponse.getheader("Set-Cookie").split(";", 1)[0]
            reponse.read()
            connexion.request("GET", "/", headers={"Cookie": cookie})
            page = connexion.getresponse().read().decode()
            jeton = re.search(r'name="jeton" content="([^"]+)"', page).group(1)
            entetes = {"Cookie": cookie, "X-Cryotheque": jeton}
            with patch("programme.lecture_rapide.etat", return_value={"ok": True}):
                connexion.request("GET", "/api/etat", headers=entetes)
                reponse = connexion.getresponse()
                self.assertEqual(reponse.status, 200)
                reponse.read()
            instant[0] += 8 * 60 * 60 + 1
            connexion.request("GET", "/api/etat", headers=entetes)
            reponse = connexion.getresponse()
            self.assertEqual(reponse.status, 401)
            reponse.read()
            self.assertEqual(self.requete(httpd, "/api/action", b"{}", {**entetes, "Origin": origine}), 401)
