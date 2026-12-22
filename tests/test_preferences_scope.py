"""P13 : le contexte localStorage distingue inventaire et utilisateur."""

import unittest

from programme import api, application, serveur
from programme.erreurs import Erreur
from .test_socle import Base
from programme.serveur import contexte_utilisateur, scoper_index


class AnnulationPartagee(Base):
    def test_annuler_ne_remplace_pas_une_autre_session(self):
        session = application.SessionAnnulation()
        api.agir_session(self.d, dict(action="modifier_tube", appliquer=True,
                         parametres=dict(tube="TU42", nom="Alice")), "Alice", session)
        api.agir_session(self.d, dict(action="modifier_tube", appliquer=True,
                         parametres=dict(tube="TU41", nom="Bob")), "Bob", application.SessionAnnulation())
        avant = self.octets()
        with self.assertRaises(Erreur) as refus:
            api.agir_session(self.d, dict(action="annuler", appliquer=True), "Alice", session)
        self.assertEqual(refus.exception.code, "SOURCE_MODIFIEE")
        self.assertEqual(self.octets(), avant)

    def test_annuler_et_retablir_sans_concurrence(self):
        session = application.SessionAnnulation()
        api.agir_session(self.d, dict(action="modifier_tube", appliquer=True,
                         parametres=dict(tube="TU42", nom="Alice")), "Alice", session)
        for action in ("annuler", "retablir"):
            resultat = api.agir_session(self.d, dict(action=action, appliquer=True), "Alice", session)
            self.assertTrue(resultat["applique"])
        self.assertEqual(next(t for t in self.etat().apres.tubes if t.id == "TU42").nom, "Alice")


class PorteePreferences(unittest.TestCase):
    def test_contexte_local_stable_pour_le_meme_auteur(self):
        self.assertEqual(contexte_utilisateur("local", "alice"), contexte_utilisateur("local", "alice"))
        self.assertNotEqual(contexte_utilisateur("local", "alice"), contexte_utilisateur("local", "bob"))

    def test_session_partagee_isole_deux_connexions_meme_nom(self):
        self.assertNotEqual(contexte_utilisateur("partage", "alice", "session-1"),
                            contexte_utilisateur("partage", "alice", "session-2"))

    def test_injecte_identite_et_contexte_sans_interpreter_l_identifiant(self):
        html = (b'<meta name="inventaire" content="__INVENTAIRE_ID__">'
                b'<meta name="contexte-utilisateur" content="__CONTEXTE_UTILISATEUR__">')
        resultat = scoper_index(html, 'A"><script>alert(1)</script>', "contexte-1")
        self.assertIn(b'content="A&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"', resultat)
        self.assertIn(b'content="contexte-1"', resultat)
        self.assertNotIn(b"__INVENTAIRE_ID__", resultat)
        self.assertNotIn(b"__CONTEXTE_UTILISATEUR__", resultat)

    def test_bootstrap_scope_le_charge_avant_les_preferences_de_l_interface(self):
        index = scoper_index(serveur.lire_interface("index.html"), "inv-A", "utilisateur-A")
        self.assertIn("/preferences.js", serveur.FICHIERS)
        self.assertLess(index.index(b"preferences.js"), index.index(b"langues.js"))
        self.assertIn(b'content="inv-A"', index)
        self.assertIn(b'content="utilisateur-A"', index)


if __name__ == "__main__":
    unittest.main()
