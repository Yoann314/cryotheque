"""Recherche : tirets ignorés, et pistes quand rien ne correspond."""
from programme import api, application, pistes, recherche
from .test_socle import Base


class Pistes(Base):
    def setUp(self):
        super().setUp()
        s = application.SessionAnnulation()
        def faire(action, **p):
            return api.agir_session(self.d, dict(action=action, parametres=p, appliquer=True), "Ada", s)
        faire("modifier", boite="BX17", contenu="Mouse liver HEK 293T")
        faire("ajouter_tubes", boite="BX17", noms=["pX458-GFP", "anti-Iba1"])
        self.faire = faire

    def trouve(self, q, **plus):
        with_inv = self.etat().apres
        boites, tubes = recherche.chercher(with_inv, q, **plus)
        return {b["id"] for b in boites} | {t["nom"] for t in tubes}

    def test_tirets_et_espaces_ne_comptent_pas(self):
        for q in ("px-458", "PX_458", "px458gfp"):
            self.assertIn("pX458-GFP", self.trouve(q), q)
        self.assertIn("BX17", self.trouve("hek293t"))
        self.assertIn("anti-Iba1", self.trouve("antiiba1"))
        self.assertEqual(self.trouve("px459"), set())
        # une adresse en 1-4-1 n'est pas le nombre 141
        self.assertNotIn("BX17", self.trouve("1413"))

    def test_pistes(self):
        def dites(q, **p):
            return [(x["demande"], x["raison"]) for x in api.calcul(self.d, dict(calcul="pistes_recherche", parametres=dict(q=q, **p)))["pistes"]]
        self.assertEqual(self.trouve("souris foie"), set())
        self.assertIn(("mouse liver", "langue"), dites("souris foie"))
        self.assertIn(("mouse liver", "langue"), dites("souris de foie"))
        self.assertIn(("px458", "sans"), dites("px458 introuvable"))
        self.assertEqual(dites("zzzzzz"), [])
        self.assertEqual(dites(""), [])
        tube = next(t for t in self.etat().apres.tubes if t.nom == "pX458-GFP")
        self.faire("modifier_tube", tube=tube.id, statut="epuise")
        self.assertEqual(self.trouve("px458"), set())
        self.assertEqual(dites("px458"), [("px458", "anciens")])
        self.assertEqual(dites("px458", inclure_anciens=True), [])

    def test_vocabulaire(self):
        self.assertTrue(all(len(g) == 6 and all(g) for g in pistes.VOCABULAIRE))
        self.assertIn("brain", pistes.autres_langues("cerveaux"))      # pluriel
        self.assertEqual(pistes.autres_langues("ELS468 @Alice"), [])
