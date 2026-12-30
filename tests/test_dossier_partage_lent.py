"""Sur le serveur de l'équipe, chaque aller-retour coûte : on les compte, et les gestes s'enchaînent sans attendre."""
import builtins
import io
import os
import threading
import time
import unittest
from unittest import mock

from programme import api, application, enchainement, lecture, lecture_rapide, stockage
from tests.test_socle import Base


class Compteur:
    """Compte ce que le programme demande au disque sous un dossier, et peut le ralentir."""
    NOMS = ("stat", "lstat", "listdir", "scandir", "mkdir", "unlink", "rmdir", "replace")

    def __init__(self, racine, attente=0):
        self.racine, self.attente, self.vus, self.verrou = str(racine), attente, [], threading.Lock()

    def _noter(self, nom, chemin):
        try:
            texte = os.fspath(chemin)
        except TypeError:
            return
        if isinstance(texte, str) and texte.startswith(self.racine):
            with self.verrou:
                self.vus.append((nom, texte[len(self.racine):]))
            if self.attente:
                time.sleep(self.attente)

    def __enter__(self):
        self.poses = []
        for module, noms in ((os, self.NOMS), (builtins, ("open",)), (io, ("open",))):
            for nom in noms:
                vrai = getattr(module, nom)

                def espion(chemin=".", *a, _vrai=vrai, _nom=nom, **k):
                    self._noter(_nom, chemin)
                    return _vrai(chemin, *a, **k)
                pose = mock.patch.object(module, nom, espion)
                pose.start()
                self.poses.append(pose)
        for ensemble in (os.supports_dir_fd, os.supports_fd, os.supports_follow_symlinks):
            ensemble.update(getattr(os, n) for n in self.NOMS)
        return self

    def __exit__(self, *_):
        for pose in reversed(self.poses):
            pose.stop()

    def nombre(self, *noms):
        return sum(1 for n, _c in self.vus if not noms or n in noms)


class DossierPartage(Base):
    def ecrire(self, action, session=None, **parametres):
        demande = dict(action=action, parametres=parametres)
        vu = api.agir(self.d, demande, "Ana")
        return api.agir_session(self.d, dict(demande, appliquer=True, apercu=vu["apercu"]), "Ana",
                                session or application.SessionAnnulation(), pdf_en_arriere=True)

    def test_un_enregistrement_fait_peu_d_allers_retours(self):
        """216 avant ce test, dont tout le journal et toutes les sauvegardes relus à chaque fois."""
        with mock.patch("programme.accueil_differe.demander", return_value=[]), mock.patch("programme.pdf_differe.demander"):
            self.ecrire("renommer_inventaire", nom="Premier")       # la première lecture remplit la mémoire
            for n in range(6):
                self.ecrire("renommer_inventaire", nom=f"Nom {n}")
            with Compteur(self.d) as peu:
                self.ecrire("renommer_inventaire", nom="Compté")
            for n in range(6):
                self.ecrire("renommer_inventaire", nom=f"Encore {n}")
            with Compteur(self.d) as plus_tard:
                self.ecrire("renommer_inventaire", nom="Compté aussi")
        self.assertLess(peu.nombre("open", "listdir", "scandir", "mkdir", "replace", "unlink", "rmdir"), 40)
        self.assertEqual(peu.nombre("mkdir", "rmdir"), 0)
        # Rien ne grandit avec le nombre d'enregistrements déjà faits.
        self.assertLessEqual(abs(plus_tard.nombre() - peu.nombre()), 3)

    def test_ce_qui_vient_d_etre_ecrit_n_est_pas_relu(self):
        self.ecrire("renommer_inventaire", nom="Un")
        with Compteur(self.d) as vu:
            _lot, r = lecture_rapide.consulter(self.d)
            self.assertEqual(r.apres.nom, "Un")
        self.assertEqual([c for n, c in vu.vus if n == "open"], [])

    def test_un_classeur_change_ailleurs_est_relu(self):
        """La mémoire ne cache jamais ce qu'un collègue ou Excel vient d'écrire."""
        self.ecrire("renommer_inventaire", nom="Avant")
        avant = lecture_rapide.signature(self.d)
        chemins = lecture.chemins(self.d)
        for role, chemin in chemins.items():
            os.utime(chemin, ns=(1, 10**18 + len(role)))
            apres = lecture_rapide.signature(self.d)
            self.assertNotEqual(apres, avant, role)
            avant = apres
        appareil = next(c for r, c in chemins.items() if r.startswith("appareil:"))
        appareil.rename(appareil.with_name("Renommé à la main.xlsx"))
        self.assertIn("Renommé à la main.xlsx", {c.name for c in lecture.chemins(self.d).values()})

    def test_journal_regroupe_sans_rien_perdre(self):
        with mock.patch("programme.stockage.JOURNAL_REGROUPE", 2):
            for n in range(4):
                self.ecrire("renommer_inventaire", nom=f"J{n}")
            avant = stockage.lire_journal(self.d)
            self.assertTrue(stockage.regrouper_journal(self.d))
        self.assertEqual(stockage._operations_ecrites(self.d), [])
        self.assertEqual(stockage.lire_journal(self.d), avant)
        self.ecrire("renommer_inventaire", nom="Après")
        self.assertEqual(stockage.lire_journal(self.d)[:len(avant)], avant)

    def test_regroupement_interrompu_ne_compte_rien_deux_fois(self):
        for n in range(3):
            self.ecrire("renommer_inventaire", nom=f"J{n}")
        avant = stockage.lire_journal(self.d)
        with mock.patch("programme.stockage.JOURNAL_REGROUPE", 1), \
             mock.patch("programme.stockage.insister", side_effect=lambda f, *a: f() if "remplacer" in f.__qualname__ else None):
            stockage.regrouper_journal(self.d)          # les fichiers réunis n'ont pas pu être effacés
        self.assertTrue(stockage._operations_ecrites(self.d))
        self.assertEqual(sorted(map(repr, stockage.lire_journal(self.d))), sorted(map(repr, avant)))


class Enchainer(Base):
    """Le deuxième geste se voit pendant que le premier s'écrit."""

    def test_apercu_pendant_une_ecriture_puis_ecriture_dans_l_ordre(self):
        lecture_rapide.lire_lot(self.d)
        suite, sessions = enchainement.Enchainement(self.d), application.SessionAnnulation()
        parti, laisser = threading.Event(), threading.Event()

        def demander(action, **p):
            return dict(action=action, parametres=p, etat=True)
        creer = demander("creer_appareil", description=dict(nom="Neuf", type="vertical", allure="frigo", temperature="+4 °C",
                                                            etages=[dict(disposition="ouverte", places=4)]))
        renommer = lambda ident: demander("modifier_appareil", appareil=ident, nom="Renommé")

        def ecrire(demande, apercu, retenir):
            def faire(ecrit):
                if retenir:
                    parti.set()
                    laisser.wait(20)
                return api.agir_session(self.d, dict(demande, appliquer=True, apercu=apercu), "Ana", sessions,
                                        pdf_en_arriere=False, ecrit=ecrit)
            return suite.enregistrer(demande, lambda: api.operation_de(self.d, demande), faire)

        vu = api.agir(self.d, creer, "Ana")
        self.assertIsNone(suite.prevoir(lambda lot, avant: self.fail("rien n'est en route")))
        resultats = []
        premier = threading.Thread(target=lambda: resultats.append(ecrire(creer, vu["apercu"], True)))
        premier.start()
        self.assertTrue(parti.wait(20))
        self.assertTrue(suite.occupe())
        suivant = renommer(vu["resultat"])
        prevu = suite.prevoir(lambda lu, avant: api.prevoir(self.d, suivant, "Ana", lu, avant))
        self.assertIsNotNone(prevu, "l'aperçu ne doit pas attendre l'écriture en cours")
        self.assertIn("Renommé", [a["nom"] for a in prevu["etat"]["appareils"]])
        self.assertTrue(all("création" not in e["champ"] for e in prevu["effets"]), "seuls les effets de ce geste")
        boite = self.etat().apres.boites[0].id
        ranger = dict(action="modifier", parametres=dict(boite=boite, contenu="Boîte cherchée aussitôt"), etat=True)
        suite._file.append(enchainement._Geste(ranger, api.operation_de(self.d, ranger)))
        try:
            trouve = suite.prevoir(lambda lu, avant: api.chercher_prevu(self.d, "cherchée aussitôt", "et", False, "Ana", lu, avant))
        finally:
            suite._file.pop()
        self.assertIsNotNone(trouve, "une recherche n'attend pas l'écriture en cours")
        self.assertEqual([b["contenu"] for b in trouve["boites"]], ["Boîte cherchée aussitôt"])
        second = threading.Thread(target=lambda: resultats.append(ecrire(suivant, prevu["apercu"], False)))
        second.start()
        time.sleep(0.1)
        self.assertEqual(resultats, [])
        laisser.set()
        premier.join(30)
        second.join(30)
        self.assertEqual([r["applique"] for r in resultats], [True, True])
        self.assertFalse(suite.occupe())
        self.assertIn("Renommé", [a["nom"] for a in api.etat(self.d)["appareils"]])

    def test_un_apercu_devenu_faux_n_est_pas_ecrit(self):
        lu = lecture_rapide.lire_rapproche(self.d)
        demande = dict(action="renommer_inventaire", parametres=dict(nom="Autre"))
        prevu = api.prevoir(self.d, demande, "Ana", lu, [api.operation_de(self.d, dict(action="renommer_inventaire",
                                                                                      parametres=dict(nom="Entre")))])
        avec = lambda: api.agir(self.d, dict(demande, appliquer=True, apercu=prevu["apercu"]), "Ana")
        with self.assertRaises(application.Erreur) as refus:
            avec()          # le geste précédent n'a pas été écrit : le nom d'avant n'est pas celui qui était montré
        self.assertEqual(refus.exception.code, "SOURCE_MODIFIEE")


class EcritMalgreTout(Base):
    """Le partage réseau répond mal juste après une écriture : ce qui est enregistré reste un succès."""

    def test_relecture_impossible_et_recu(self):
        session, demande = application.SessionAnnulation(), dict(action="renommer_inventaire", parametres=dict(nom="Écrite"))
        recu = dict(demande, recu="geste-1")
        self.assertFalse(api.agir_session(self.d, recu, "Ana", session)["applique"])
        vu = api.agir_session(self.d, demande, "Ana", session)
        vrai, ecrite = api._instantane_session, []

        def instantane(*a, **k):
            if ecrite:
                raise OSError("partage occupé")
            return vrai(*a, **k)
        with mock.patch.object(api, "_instantane_session", instantane):
            fait = api.agir_session(self.d, dict(demande, appliquer=True, apercu=vu["apercu"], client_operation_id="geste-1"),
                                    "Ana", session, ecrit=ecrite.append)
        self.assertTrue(ecrite)
        self.assertTrue(fait["applique"])
        self.assertTrue(api.agir_session(self.d, recu, "Ana", session)["applique"])


if __name__ == "__main__":
    unittest.main()
