"""Une ancienne fiche de modèle ne doit pas écraser sa version courante."""

from copy import deepcopy

from programme import api, stockage
from programme.erreurs import Erreur
from tests.test_socle import Base


class ConflitsModeles(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "test")["resultat"]

    def test_modification_et_suppression_protegent_les_deux_types_de_modeles(self):
        for collection, enregistrer, supprimer in (
            ("modeles_tubes", "enregistrer_modele_tubes", "supprimer_modele_tubes"),
            ("vues_colonnes_boites", "enregistrer_vue_colonnes_boite", "supprimer_vue_colonnes_boite"),
        ):
            with self.subTest(collection=collection):
                ident = self.agir(enregistrer, nom="Premier", colonnes=["nom"], ordre=["nom"])
                ancien = deepcopy(next(m for m in api.etat(self.d)["configuration"][collection] if m["id"] == ident))
                self.agir(enregistrer, id=ident, nom="Version récente", colonnes=["nom"], ordre=["nom"], attendu=ancien)
                journal = stockage.lire_journal(self.d)
                for action, params in (
                    (enregistrer, dict(id=ident, nom="Ancienne version", colonnes=["nom"], ordre=["nom"])),
                    (supprimer, dict(id=ident)),
                ):
                    with self.assertRaises(Erreur) as erreur:
                        self.agir(action, **params, attendu=ancien)
                    self.assertEqual(erreur.exception.code, "SOURCE_MODIFIEE")
                    self.assertEqual(erreur.exception.details[0]["actuel"]["nom"], "Version récente")
                    self.assertEqual(stockage.lire_journal(self.d), journal)
                actuel = next(m for m in api.etat(self.d)["configuration"][collection] if m["id"] == ident)
                self.agir(supprimer, id=ident, attendu=actuel)
