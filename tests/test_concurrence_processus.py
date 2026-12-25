"""P18 · Deux sessions distinctes sur un inventaire fictif."""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

from programme import api, application, lecture, lecture_rapide, stockage
from programme.erreurs import Erreur
from tests.test_socle import Base


class ConcurrenceProcessus(Base):
    def test_deux_auteurs_modifient_le_meme_tube(self):
        tube = self.etat().apres.tubes[0]
        script = """
import json, sys
from programme import api
from programme.erreurs import Erreur
dossier, ident, ancien, auteur = sys.argv[1:]
sys.stdin.readline()
try:
    api.agir(dossier, dict(action="modifier_tubes", appliquer=True, parametres=dict(
        modifications=[dict(tube=ident, nom=auteur, attendu=dict(nom=ancien))])), auteur)
    print(json.dumps({"resultat": "ok"}))
except Erreur as e:
    print(json.dumps({"resultat": e.code}))
"""
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        processus = [subprocess.Popen([sys.executable, "-P", "-c", script, str(self.d), tube.id, tube.nom, auteur],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, env=env) for auteur in ("Alice", "Bob")]
        try:
            for p in processus:
                p.stdin.write("go\n")
                p.stdin.flush()
            resultats = []
            for p in processus:
                sortie, erreur = p.communicate(timeout=40)
                self.assertEqual(p.returncode, 0, erreur)
                resultats.append(json.loads(sortie)["resultat"])
        finally:
            for p in processus:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        self.assertEqual(resultats.count("ok"), 1, resultats)
        self.assertTrue(any(r in ("VERROUILLE", "SOURCE_MODIFIEE") for r in resultats), resultats)
        actuel = api.etat(self.d)["tubes"][tube.id]["nom"]
        self.assertEqual(actuel, ("Alice", "Bob")[resultats.index("ok")])
        with self.assertRaises(Erreur) as conflit:
            api.agir(self.d, dict(action="modifier_tubes", appliquer=True, parametres=dict(
                modifications=[dict(tube=tube.id, nom="Proposition", attendu=dict(nom=tube.nom))])), "autre")
        self.assertEqual(conflit.exception.code, "SOURCE_MODIFIEE")
        self.assertEqual(api.etat(self.d)["tubes"][tube.id]["nom"], actuel)

    def test_lecture_pendant_l_enregistrement_d_un_collegue(self):
        """Un mélange de classeurs d'avant et d'après ne passe pas pour des saisies faites dans Excel."""
        tube = self.etat().apres.tubes[0]
        vraie, passages = lecture.lire, []

        def lire(dossier):
            passages.append(1)
            lot = vraie(dossier)
            if len(passages) == 1:  # le collègue enregistre pendant cette première lecture
                with mock.patch.object(lecture, "lire", vraie):
                    api.agir(self.d, dict(action="modifier_tubes", appliquer=True, parametres=dict(
                        modifications=[dict(tube=tube.id, nom="Collègue")])), "Alice")
                lot.reference = vraie(dossier).reference
            return lot

        with (mock.patch.dict(lecture_rapide._lots, clear=True), mock.patch.dict(lecture_rapide._rapproches, clear=True),
              mock.patch.object(lecture, "lire", lire)):
            essai = application.executer(self.d, lambda c: None)
        self.assertEqual(essai["effets"], [])
        self.assertGreater(len(passages), 1)

    def test_transaction_en_cours_attendue_mais_panne_refusee(self):
        manifeste = stockage._manifeste(self.d)
        manifeste.write_text("{}")
        with self.assertRaises(Erreur) as panne:
            stockage.exiger_aucune_transaction(self.d)
        self.assertEqual(panne.exception.code, "REPRISE_REQUISE")
        with stockage.Verrou(self.d, "Alice"):
            fin = threading.Timer(0.3, manifeste.unlink)
            fin.start()
            stockage.exiger_aucune_transaction(self.d)
            fin.join()
