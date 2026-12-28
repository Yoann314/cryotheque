"""Tout ce que fait l'interface doit pouvoir être demandé par une IA : catalogue, MCP, notes et vue Excel."""

import ast
import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from programme import actions, api, application, attente, gestes, mcp, stockage, vue_excel
from programme.erreurs import Erreur

from .test_socle import Base

_RACINE = Path(__file__).resolve().parents[1]
API = (_RACINE / "programme" / "api.py").read_text(encoding="utf-8")


def branches(fonction):
    """Noms testés par « if nom == … » dans une fonction de api.py, avec les champs exigés."""
    corps = next(f for f in ast.parse(API).body if isinstance(f, ast.FunctionDef) and f.name == fonction)
    res = {}
    for x in ast.walk(corps):
        if not (isinstance(x, ast.If) and isinstance(x.test, ast.Compare) and getattr(x.test.left, "id", "") == "nom"):
            continue
        c = x.test.comparators[0]
        noms = [c.value] if isinstance(c, ast.Constant) else [e.value for e in getattr(c, "elts", [])]
        exiges = {a.args[0].value for b in x.body for a in ast.walk(b) if isinstance(a, ast.Call)
                  and getattr(a.func, "id", "") == "exiger" and a.args and isinstance(a.args[0], ast.Constant)}
        for nom in noms:
            res.setdefault(nom, set()).update(exiges)
    return res


class Catalogue(unittest.TestCase):
    def test_chaque_action_est_decrite_avec_ses_parametres(self):
        code = branches("_operation")
        self.assertEqual(set(code) - set(actions.ACTIONS), set(), "action absente de programme/actions.py")
        self.assertEqual(set(actions.ACTIONS) - set(code), {"annuler", "retablir", "reprendre_sauvegarde"})
        for nom, exiges in code.items():
            obligatoires, facultatifs = actions.parametres(actions.ACTIONS[nom][2])
            self.assertLessEqual(exiges, set(obligatoires) | set(facultatifs), nom)

    def test_chaque_calcul_est_decrit(self):
        self.assertEqual(set(branches("calcul")), set(actions.CALCULS))

    def test_l_interface_n_utilise_que_des_actions_decrites(self):
        for fichier in (_RACINE / "interface").glob("*.js"):
            for nom in re.findall(r'\bagir\("([a-z_]+)"', fichier.read_text(encoding="utf-8")):
                self.assertIn(nom, actions.ACTIONS, fichier.name)


class ParMcp(Base):
    def appeler(self, nom, session=None, masques=(), **args):
        self.session = session or {"mode": "legacy", "initialise": True, "ecriture": True, "masques": masques}
        r = mcp.traiter({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nom, "arguments": args}},
                        self.d, "ia", self.session)["result"]
        self.assertFalse(r["isError"], r["content"][0]["text"])
        return json.loads(r["content"][0]["text"])

    def ecrire(self, nom, session=None, **args):
        apercu = self.appeler(nom, session, **args)["apercu"]
        return self.appeler(nom, session, appliquer=True, apercu=apercu, **args)

    def test_noter_une_boite_et_un_tube_puis_annuler(self):
        session = {"mode": "legacy", "initialise": True, "ecriture": True, "annulation": application.SessionAnnulation()}
        etat = api.etat(self.d)
        tube = next(t for t in etat["tubes"].values() if t["statut"] == "present")
        for objet in (tube["boite"], tube["id"]):
            self.ecrire("cryo_noter", session, objet=objet, note="Couvercle fendu\nà changer")
        self.assertEqual(self.appeler("cryo_ou", adresse=tube["boite"])["remarques"], "Couvercle fendu\nà changer")
        self.assertEqual(self.appeler("cryo_ou", adresse=tube["id"])["notes"], "Couvercle fendu\nà changer")
        self.ecrire("cryo_action", session, action="annuler")
        self.assertEqual(self.appeler("cryo_ou", adresse=tube["id"])["notes"], tube["notes"] or "")
        self.assertEqual(self.appeler("cryo_ou", adresse=tube["boite"])["remarques"], "Couvercle fendu\nà changer")

    def test_enchainer_tout_ou_rien(self):
        avant = api.etat(self.d)
        etapes = [{"action": "ranger", "parametres": {"contenu": f"Lot {i}", "ou": f"premiere-libre:{avant['appareils'][0]['nom']}"}} for i in (1, 2)]
        etapes.append({"action": "ajouter_tubes", "parametres": {"boite": "$1", "noms": "a\nb"}})
        etapes.append({"action": "modifier_tube", "parametres": {"tube": "$3.2", "notes": "ok"}})
        self.ecrire("cryo_enchainer", actions=etapes)
        apres = api.etat(self.d)
        neuves = {b["contenu"]: i for i, b in apres["boites"].items() if i not in avant["boites"]}
        self.assertEqual(set(neuves), {"Lot 1", "Lot 2"})
        self.assertEqual({t["nom"]: t["notes"] or "" for t in apres["tubes"].values() if t["boite"] == neuves["Lot 1"]}, {"a": "", "b": "ok"})
        for faux in ([etapes[0], {"action": "modifier_tube", "parametres": {"tube": "TU999999"}}], [{"action": "annuler"}], []):
            with self.assertRaises(Erreur):
                api.agir(self.d, {"action": "enchainer", "parametres": {"actions": faux}, "appliquer": True}, "ia")
        self.assertEqual(api.etat(self.d)["revision"], apres["revision"])

    def test_une_ia_note_ses_gestes_sans_attendre_les_classeurs(self):
        annulation = application.SessionAnnulation()
        annulation.carnet = True
        session = {"mode": "legacy", "initialise": True, "ecriture": True, "annulation": annulation}
        boites = list(api.etat(self.d)["boites"])[:3]
        with mock.patch.object(gestes, "CALME", 60), mock.patch.object(gestes.Carnet, "_echeance", lambda c: 0 if c.presse else time.monotonic() + 60):
            for n, b in enumerate(boites):
                self.ecrire("cryo_noter", session, objet=b, note=f"note {n}")
            self.ecrire("cryo_action", session, action="annuler")
            carnet = gestes.de(self.d)
            self.assertTrue(carnet.gestes)
            self.assertEqual(self.appeler("cryo_ou", session, adresse=boites[1])["remarques"], "note 1")
            carnet.fermer()
            gestes.oublier(self.d)
        with attente.sur_disque():
            fiches = api.etat(self.d)["boites"]
        self.assertEqual([fiches[b]["remarques"] or "" for b in boites[:2]], ["note 0", "note 1"])
        self.assertNotEqual(fiches[boites[2]]["remarques"], "note 2")
        self.assertIn("MCP", {l["origine"] for l in stockage.lire_journal(self.d)})

    def test_decouverte_sans_lire_le_code(self):
        self.assertIn("ranger", [a["nom"] for a in self.appeler("cryo_actions")["actions"]])
        self.assertTrue(self.appeler("cryo_appareils")["appareils"])
        self.assertIn("gabarits_racks", self.appeler("cryo_configuration")["parties"])
        self.assertIn("etages", self.appeler("cryo_configuration", partie="appareils")["contenu"][0])
        self.assertIn("vertical", self.appeler("cryo_configuration", partie="choix_appareils")["contenu"]["type"])
        genres = {g["genre"] for g in self.appeler("cryo_configuration", partie="gabarits_racks")["contenu"]}
        self.assertLessEqual({"tiroirs", "etagere", "falcon", "etagere_falcon"}, genres)
        self.assertIn("suggestions", self.appeler("cryo_calcul", calcul="suggestions", parametres={"nombre": 2}))

    def test_vue_excel(self):
        classeurs = self.appeler("cryo_excel")["classeurs"]
        self.assertEqual([c["id"] for c in classeurs], ["accueil", "appareil:AP1", "details", "configuration"])
        self.assertTrue(self.appeler("cryo_excel", classeur="FIFI", feuille="Plan")["cellules"])

    def test_vue_excel_refusee_si_des_champs_sont_masques(self):
        noms = lambda masques: {o["name"] for o in mcp._outils_autorises({"masques": masques})}
        self.assertIn("cryo_excel", noms([]))
        self.assertNotIn("cryo_excel", noms(["remarques"]))


class VueExcel(Base):
    def test_toutes_les_feuilles_se_lisent(self):
        for c in vue_excel.classeurs(self.d)["classeurs"]:
            for f in c["feuilles"]:
                page = vue_excel.feuille(self.d, c["id"], f["nom"])
                self.assertLessEqual(len(page["lignes"]), vue_excel.LIGNES_MAX)
                for ligne in page["lignes"]:
                    for cellule in ligne["cellules"]:
                        self.assertLess(cellule[2], len(page["styles"]))

    def test_refus_et_pages(self):
        for classeur, nom in (("../etc", "x"), ("appareil:AP1", "absente"), ("appareil:absent", "Plan")):
            with self.assertRaises(Erreur):
                vue_excel.feuille(self.d, classeur, nom)
        c = vue_excel.classeurs(self.d)["classeurs"][1]
        self.assertEqual(vue_excel.feuille(self.d, c["id"], c["feuilles"][0]["nom"], "2")["debut"], 2)


if __name__ == "__main__":
    unittest.main()
