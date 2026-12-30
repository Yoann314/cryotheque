"""L'historique raconté en gestes, le même geste sur plusieurs objets, les prêts groupés."""

import unittest
from unittest import mock

from programme import api, application
from programme.erreurs import Erreur
from .test_socle import Base


class Commune(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def activite(self, **parametres):
        return api.calcul(self.d, dict(calcul="activite", parametres=parametres))

    def dernier(self, **parametres):
        return [(f["geste"], f["sujet"], f["nombre"]) for f in self.activite(**parametres)["entrees"][0]["faits"]]

    def pleine(self):
        """Une boîte qui contient au moins deux tubes, et deux autres boîtes."""
        inv = self.etat().apres
        b = next(b for b in inv.boites if sum(t.boite == b.id and t.statut == "present" for t in inv.tubes) > 1)
        return b, [t for t in inv.tubes if t.boite == b.id], [x for x in inv.boites if x is not b]


class Recit(Commune):
    def test_un_enregistrement_devient_un_geste(self):
        b, tubes, _autres = self.pleine()
        self.agir("modifier_tube", tube=tubes[0].id, statut="sorti")
        entree = self.activite()["entrees"][0]
        self.assertEqual(entree["auteur"], "Ada")
        self.assertTrue(entree["sauvegarde"])
        self.assertEqual(self.dernier(), [("sortie", "tube", 1)])
        self.assertEqual(entree["faits"][0]["objets"][0]["nom"], tubes[0].nom)

    def test_une_boite_emporte_ses_tubes(self):
        b, tubes, _autres = self.pleine()
        self.agir("retirer", boite=b.id)
        self.assertEqual(self.dernier(), [("corbeille", "boite", 1)])
        self.agir("restaurer", id=b.id, type_objet="boite")
        self.assertEqual(self.dernier(), [("restauration", "boite", 1)])

    def test_annuler_une_creation_l_efface(self):
        session = application.SessionAnnulation()
        demande = dict(action="ranger", appliquer=True, parametres=dict(contenu="Essai", ou=f"premiere-libre:{self.etat().apres.appareils[0].id}"))
        api.agir_session(self.d, demande, "Ada", session)
        self.assertEqual(self.dernier(), [("ajout", "boite", 1)])
        api.agir_session(self.d, dict(action="annuler", appliquer=True), "Ada", session)
        self.assertEqual(self.dernier(), [("suppression", "boite", 1)])
        self.assertEqual(self.activite()["entrees"][0]["origine"], "annulation")

    def test_serveur_coupe_en_listant_les_sauvegardes(self):
        self.agir("modifier_tube", tube=self.pleine()[1][0].id, statut="sorti")
        with mock.patch("programme.activite.etats.noms", side_effect=PermissionError("coupé")):
            entree = self.activite()["entrees"][0]
        self.assertEqual(entree["sauvegarde"], "")

    def test_filtres_et_histoire_d_une_boite(self):
        b, tubes, autres = self.pleine()
        avant = self.activite(objet=b.id)["total"]
        self.agir("modifier_tube", tube=tubes[0].id, statut="sorti")
        self.agir("modifier", boite=autres[0].id, remarques="vue")
        self.assertEqual([f["geste"] for e in self.activite(genre="sorties")["entrees"] for f in e["faits"]], ["sortie"])
        self.assertEqual(self.activite(objet=b.id)["total"], avant + 1)
        self.assertEqual(self.activite(q="introuvable-xyz")["total"], 0)
        self.assertEqual(self.activite(auteur="Personne")["total"], 0)


class Lot(Commune):
    def test_tags_et_valeurs_en_une_seule_fois(self):
        b, tubes, _autres = self.pleine()
        ids, avant = [t.id for t in tubes[:2]], self.activite()["total"]
        self.agir("modifier_lot", objets=[b.id, *ids], ajouter_tags=["Projet Lune"], valeurs=dict(notes="commun"))
        inv = self.etat().apres
        self.assertIn("Projet Lune", inv.boite(b.id).tags)
        for t in inv.tubes:
            if t.id in ids:
                self.assertIn("Projet Lune", t.tags)
                self.assertEqual(t.notes, "commun")
        self.assertEqual(self.activite()["total"], avant + 1)
        self.agir("modifier_lot", objets=[b.id, *ids], retirer_tags=["projet lune"])
        inv = self.etat().apres
        self.assertNotIn("Projet Lune", inv.boite(b.id).tags)
        self.assertFalse([t for t in inv.tubes if t.id in ids and "Projet Lune" in t.tags])

    def test_corbeille_groupee(self):
        b, tubes, autres = self.pleine()
        self.agir("ajouter_tubes", boite=autres[0].id, noms=["Isolé"])
        isole = next(t for t in self.etat().apres.tubes if t.nom == "Isolé")
        self.agir("modifier_lot", objets=[b.id, tubes[0].id, isole.id], corbeille=True)
        inv = self.etat().apres
        self.assertIsNone(next((x for x in inv.boites if x.id == b.id), None))
        self.assertEqual({t.statut for t in inv.tubes if t.id in (tubes[0].id, isole.id)}, {"corbeille"})

    def test_refus(self):
        b, _tubes, _autres = self.pleine()
        for parametres in (dict(objets=[]), dict(objets=["BX9999"], ajouter_tags=["A"]), dict(objets=[b.id]),
                           dict(objets=[b.id], ajouter_tags=3)):
            with self.assertRaises(Erreur):
                self.agir("modifier_lot", **parametres)


class Prets(Commune):
    def test_plusieurs_objets_pretes_puis_rendus(self):
        b, tubes, autres = self.pleine()
        ids = [autres[0].id, tubes[0].id]
        self.agir("emprunter", objets=ids, emprunteur="Boris")
        inv = self.etat().apres
        actifs = [e for e in inv.emprunts if not e["rendu_le"]]
        self.assertEqual({e["objet"] for e in actifs}, set(ids))
        self.assertEqual(sum(f["nombre"] for f in self.activite()["entrees"][0]["faits"] if f["geste"] == "pret"), 2)
        with self.assertRaises(Erreur):
            self.agir("emprunter", objets=[ids[0]], emprunteur="Chloé")
        self.agir("rendre_emprunt", emprunts=[e["id"] for e in actifs])
        inv = self.etat().apres
        self.assertFalse([e for e in inv.emprunts if not e["rendu_le"]])
        self.assertEqual(next(t for t in inv.tubes if t.id == tubes[0].id).statut, "present")


if __name__ == "__main__":
    unittest.main()
