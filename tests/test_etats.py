"""Une page ne reçoit que ce qui a changé, et le recompose exactement."""
import json
import re
import subprocess
import unittest

from programme import api, application, lecture_rapide
from programme.etats import Etats

from .test_ecritures_croisees import APP, MOTEUR
from .test_socle import Base


def recomposer(base, recu):
    """Ce que fait assemblerEtat (interface/app.js)."""
    if "depuis" not in recu:
        return recu
    res = {**base, **recu["change"], **{k: v for k, v in recu.items() if k not in ("depuis", "change", "tubes", "boites")}}
    for nom in ("tubes", "boites"):
        fiches = {**base[nom], **recu[nom]["change"]}
        for k in recu[nom]["retire"]:
            del fiches[k]
        res[nom] = fiches
    return res


def textes(etat):
    """Partie par partie, ordre des fiches compris."""
    return {k: json.dumps(v, ensure_ascii=False, default=str) for k, v in etat.items() if k != "etat_id"}


class Ecarts(unittest.TestCase):
    def test_rien_ne_revient_quand_rien_ne_change(self):
        e, etat = Etats(), lambda **x: dict(tubes={"a": {"n": 1}}, boites={}, tags=["x"], revision=1, **x)
        premier = e.preparer(etat())
        self.assertEqual(premier["tubes"], {"a": {"n": 1}})
        suite = e.preparer(dict(etat(), revision=2), premier["etat_id"])
        self.assertEqual((suite["etat_id"], suite["change"], suite["tubes"]), (premier["etat_id"], {}, dict(change={}, retire=[])))
        self.assertEqual(suite["revision"], 2)

    def test_etat_oublie_ou_inconnu_renvoie_tout(self):
        e = Etats(garder=2)
        idents = [e.preparer(dict(tubes={str(i): {}}, boites={}))["etat_id"] for i in range(3)]
        self.assertNotIn("depuis", e.preparer(dict(tubes={}, boites={}), idents[0]))
        self.assertNotIn("depuis", e.preparer(dict(tubes={}, boites={}), "inventé"))

    def test_un_autre_ordre_renvoie_tout(self):
        e = Etats()
        a = e.preparer(dict(tubes={"a": 1, "b": 2}, boites={}))
        self.assertNotIn("depuis", e.preparer(dict(tubes={"b": 2, "a": 1}, boites={}), a["etat_id"]))


class Pages(Base):
    @unittest.skipUnless(MOTEUR, "aucun moteur JavaScript sur ce poste")
    def test_le_code_de_la_page_recompose_pareil(self):
        """assemblerEtat, tel qu'il est dans app.js, sur des écarts faits par le serveur."""
        e, envois, attendus = Etats(), [], []
        connu = None
        for tubes, tags in (({"a": {"n": 1}, "b": {"n": 2}}, ["x"]), ({"a": {"n": 9}, "b": {"n": 2}, "c": {"n": 3}}, ["x"]),
                            ({"b": {"n": 2}, "c": {"n": 3}}, ["x", "y"]), ({"c": {"n": 3}, "b": {"n": 2}}, [])):
            etat = dict(tubes=tubes, boites={"B": {}}, tags=tags, revision=len(envois))
            envois.append(e.preparer({**etat, "tubes": dict(tubes)}, connu))
            connu = envois[-1]["etat_id"]
            attendus.append(etat)
        self.assertEqual(["depuis" in x for x in envois], [False, True, True, False])
        source = APP.read_text(encoding="utf-8")
        code = re.search(r"const etatsRecus.*?\nconst etatConnu.*?\n", source, re.S)[0]
        script = ("const dire = typeof print === 'function' ? print : console.log; let etat;" + code
                  + f"const envois = {json.dumps(envois)}; dire(JSON.stringify([...envois.map((x) => (etat = assemblerEtat(x))),"
                    "assemblerEtat({ etat_id: 'z', depuis: 'oublié' })]));")
        p = subprocess.run([MOTEUR, "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        *recus, oublie = json.loads(p.stdout)
        self.assertIsNone(oublie)
        for recu, attendu in zip(recus, attendus):
            self.assertEqual({k: v for k, v in textes(recu).items()}, textes(attendu))

    def test_la_page_recompose_exactement_l_inventaire(self):
        e, session = Etats(), application.SessionAnnulation()
        lire = lambda connu=None: e.preparer(lecture_rapide.etat(self.d), connu)
        page = json.loads(json.dumps(lire(), default=str))
        tube = next(iter(page["tubes"]))
        gestes = [("modifier_tube", dict(tube=tube, nom="Nouveau nom", tags=["Alice"])),
                  ("placer_tubes", dict(texte="N1\nN2 ×2", boite="BX17")),
                  ("ranger", dict(contenu="Neuve", ou="FIFI-1-4-1-3")), ("retirer", dict(boite="BX17")),
                  ("annuler", {}), ("annuler", {}), ("retablir", {})]
        ecarts = 0
        for action, parametres in gestes:
            demande = dict(action=action, parametres=parametres, etat=True, connu=page["etat_id"])
            prevu = api.agir_session(self.d, demande, "Ada", session).get("etat")
            if prevu:       # la page montre l'état prévu, puis relit l'inventaire enregistré
                page = json.loads(json.dumps(recomposer(page, e.preparer(prevu, page["etat_id"])), default=str))
            api.agir_session(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada", session)
            recu = json.loads(json.dumps(lire(page["etat_id"]), default=str))
            ecarts += "depuis" in recu
            page = recomposer(page, recu)
            self.assertEqual(textes(page), textes(lecture_rapide.etat(self.d)), action)
        self.assertGreaterEqual(ecarts, 5)
