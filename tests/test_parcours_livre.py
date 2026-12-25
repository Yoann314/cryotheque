import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from modeles.generateur.demos import labo_fictif
from modeles.generateur.ecriture import ecrire_inventaire
from outils.construire import SOUS_DOSSIER, construire
from programme import lecture


class ParcoursLivre(unittest.TestCase):
    def test_paquet_autonome_sauvegarde_et_restauration(self):
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            source = racine / "source"
            source.mkdir()
            inv, _ = labo_fictif()
            ecrire_inventaire(inv, source)
            construire(source, racine / "livraison")
            dossier = racine / "livraison" / SOUS_DOSSIER[inv.langue]
            paquet = dossier / "logiciel" / "cryotheque.pyz"

            def commande(*args):
                resultat = subprocess.run([sys.executable, "-I", str(paquet), *map(str, args)],
                                          cwd=racine, text=True, capture_output=True, timeout=60)
                self.assertEqual(resultat.returncode, 0, resultat.stderr + resultat.stdout)
                return resultat.stdout

            resultats = json.loads(commande("-d", dossier, "--json", "chercher", inv.boites[0].contenu))
            self.assertTrue(resultats)
            with socket.socket() as reserve:
                reserve.bind(("127.0.0.1", 0))
                port = reserve.getsockname()[1]
            serveur = subprocess.Popen([sys.executable, "-I", str(paquet), "-d", str(dossier),
                                       "ouvrir", "--port", str(port), "--sans-navigateur", "--auteur", "Terra"],
                                      cwd=racine, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    try:
                        with urlopen(f"http://127.0.0.1:{port}/3d/catalogue.json", timeout=1) as reponse:
                            self.assertTrue(json.load(reponse)["objets"])
                        break
                    except URLError:
                        if serveur.poll() is not None:
                            self.fail("Le serveur du paquet s'est arrêté.")
                        time.sleep(0.1)
                else:
                    self.fail("Le serveur du paquet ne répond pas.")
            finally:
                serveur.terminate()
                serveur.wait(timeout=10)
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-11-25"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": "cryo_verifier", "arguments": {}}},
            ]
            mcp = subprocess.run([sys.executable, "-I", str(paquet), "-d", str(dossier), "mcp"],
                                 input="".join(json.dumps(m) + "\n" for m in messages),
                                 cwd=racine, text=True, capture_output=True, check=True, timeout=60)
            reponses = [json.loads(l) for l in mcp.stdout.splitlines()]
            self.assertFalse(reponses[-1]["result"].get("isError", False))
            csv = racine / "tubes.csv"
            csv.write_text("Nom\nTube recette\n", encoding="utf-8")
            boite = next(b for b in inv.boites if b.detaillee)
            args = ("-d", dossier, "--json", "importer", "--fichier", csv, "--boite", boite.id)
            apercu = json.loads(commande(*args))
            commande(*args, "--appliquer", "--apercu", apercu["apercu"])
            archive, restauration = racine / "complet.zip", racine / "restaure"
            commande("-d", dossier, "sauvegarder-complet", "--vers", archive)
            commande("restaurer-copie", "--fichier", archive, "--vers", restauration)
            original, copie = (lecture.lire(lecture.dossier_inventaire(d)).inv for d in (dossier, restauration))
            self.assertEqual(original.id, copie.id)
            self.assertEqual({b.id for b in original.boites}, {b.id for b in copie.boites})
            self.assertEqual({t.id for t in original.tubes}, {t.id for t in copie.tubes})
            self.assertIn("Tube recette", {t.nom for t in copie.tubes})
