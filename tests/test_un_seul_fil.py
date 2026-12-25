"""La démonstration et la tournée du téléphone font tout dans un seul fil : aucun geste ne doit y attendre un autre travail."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

from programme import priorite

from .test_socle import Base

RACINE = Path(__file__).resolve().parents[1]
NAVIGATEUR = textwrap.dedent("""
    import json, sys, threading
    racine, labo = sys.argv[1:]
    sys.path.insert(0, racine)
    def refuse(fil): raise RuntimeError("can't start new thread")
    threading.Thread.start = refuse
    from programme import priorite, serveur          # lus avec la vraie plateforme : ils n'en dépendent qu'à l'usage
    sys.platform = "emscripten"
    amorce = open(racine + "/outils/site_demo/demo.py", encoding="utf-8").read().replace('"/labo"', repr(labo))
    page = {"AUTEUR": "Visitor"}
    exec(compile(amorce, "demo.py", "exec"), page)
    def demander(methode, chemin, corps=None):
        statut, _, contenu = page["repondre"](methode, chemin, "{}", json.dumps(corps) if corps else "")
        assert statut == 200, contenu
        return json.loads(contenu)
    etat = demander("GET", "/api/etat")
    boite = sorted(etat["boites"])[0]
    fait = demander("POST", "/api/action", dict(action="modifier", parametres=dict(boite=boite, contenu="Un seul fil"), appliquer=True))
    ecart = demander("GET", "/api/etat?connu=" + etat["etat_id"])
    defait = demander("POST", "/api/action", dict(action="annuler", parametres={}, appliquer=True))
    fin = demander("GET", "/api/etat?connu=" + ecart["etat_id"])
    print(json.dumps([fait["applique"], ecart["depuis"] == etat["etat_id"], ecart["boites"]["change"][boite]["contenu"],
                      defait["applique"], fin["boites"]["change"][boite]["contenu"] == etat["boites"][boite]["contenu"]]))
""")


class TestUnSeulFil(Base):
    def test_un_geste_puis_son_annulation(self):
        r = subprocess.run([sys.executable, "-P", "-c", NAVIGATEUR, str(RACINE), str(self.d)] if sys.version_info >= (3, 11)
                           else [sys.executable, "-c", NAVIGATEUR, str(RACINE), str(self.d)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(json.loads(r.stdout.splitlines()[-1]), [True, True, "Un seul fil", True, True])

    def test_un_travail_fait_sur_le_champ_ne_s_attend_pas_lui_meme(self):
        with priorite.niveau(priorite.ECRAN), priorite.niveau(priorite.ARRIERE):
            avant = priorite.time.monotonic()
            priorite.ceder()
            self.assertLess(priorite.time.monotonic() - avant, 0.5)
        self.assertEqual(priorite._en_cours, [0, 0, 0])
