"""L'interface montre le résultat dès la simulation : il doit être celui que donnera l'écriture."""
import json

from programme import api, application
from tests.test_socle import Base


class EtatPrevu(Base):
    def verifier(self, action, **parametres):
        session = self.__dict__.setdefault("session", application.SessionAnnulation())
        demande = dict(action=action, parametres=parametres)
        prevu = api.agir_session(self.d, dict(demande, etat=True), "test", session)["etat"]
        self.assertTrue(api.agir_session(self.d, dict(demande, appliquer=True), "test", session)["applique"])
        reel = api.etat(self.d)
        for cle in prevu:
            if cle != "revision":
                self.assertEqual(json.dumps(prevu[cle], default=str), json.dumps(reel[cle], default=str), f"{action} : {cle}")
        return reel

    def test_gestes_courants_annuler_et_retablir(self):
        tubes = self.etat().apres.tubes
        self.verifier("modifier_tube", tube=tubes[0].id, nom="Terra", notes="à  revoir\n<ici> & là")
        self.verifier("modifier_tube", tube=tubes[1].id, statut="corbeille")
        reel = self.verifier("retirer", boite=tubes[2].boite)
        self.assertNotIn(tubes[2].boite, reel["boites"])
        self.assertIn(tubes[2].boite, [x["id"] for x in reel["corbeille"]])
        self.verifier("restaurer", id=tubes[2].boite)
        self.verifier("annuler")
        self.verifier("retablir")

    def test_sans_demande_la_simulation_reste_legere(self):
        tube = self.etat().apres.tubes[0]
        r = api.agir(self.d, dict(action="modifier_tube", parametres=dict(tube=tube.id, nom="Terra")), "test")
        self.assertNotIn("etat", r)
        self.assertEqual(api.etat(self.d)["tubes"][tube.id]["nom"], tube.nom)
