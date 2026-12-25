"""Reprendre une sauvegarde complète depuis l'interface : l'inventaire, son journal et ses états d'avant."""
import contextlib
import io
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from programme import api, application, copies, historique, initialisation, lecture, metier, reprise, sauvegarde, stockage
from programme.cli import main
from programme.erreurs import Erreur

from .test_socle import Base


class Reprise(Base):
    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.appliquer(lambda c: metier.modifier(c.inv, "BX17", "Avant la panne") and None)
        self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None)
        self.disque = self.base / "disque"
        self.disque.mkdir()
        self.archive = sauvegarde.creer(self.d, self.disque / "2026-12-20 18h00.zip")
        self.journal = stockage.lire_journal(self.d)

    def reprendre(self, dossier, session=None, **suite):
        demande = dict(action="reprendre_sauvegarde", parametres=dict(fichier=str(self.archive)), **suite)
        return api.agir_session(dossier, demande, "Ada", session or application.SessionAnnulation())

    def neuf(self):
        return initialisation.creer(self.base / "neuf")

    def test_un_ordinateur_neuf_retrouve_tout(self):
        neuf = self.neuf()
        identite = lecture.lire(neuf).inv.id
        apercu = self.reprendre(neuf)
        self.assertFalse(apercu["applique"])
        self.assertEqual(stockage.lire_journal(neuf), [])
        self.assertEqual(apercu["resultat"]["operations"], len({l["operation"] for l in self.journal}))
        session = application.SessionAnnulation()
        fait = self.reprendre(neuf, session, appliquer=True, apercu=apercu["apercu"])
        self.assertTrue(fait["applique"])

        avant, apres = application.consulter(self.d)[1].apres, application.consulter(neuf)[1].apres
        self.assertEqual({b.id: b.contenu for b in avant.boites}, {b.id: b.contenu for b in apres.boites})
        self.assertEqual({t.id: t.nom for t in avant.tubes}, {t.id: t.nom for t in apres.tubes})
        self.assertEqual(apres.id, identite)
        self.assertEqual(application.consulter(neuf)[1].conflits, [])

        repris = stockage.lire_journal(neuf)
        cles = ("operation", "effet", "date", "auteur", "objet", "champ", "avant", "apres")
        self.assertEqual([[l[k] for k in cles] for l in repris][:len(self.journal)], [[l[k] for k in cles] for l in self.journal])
        # Tous les états d'avant se relisent, celui de la sauvegarde compris, sous l'identité de l'inventaire.
        etats = {x["id"] for x in historique.lister(neuf)}
        self.assertLess({x["id"] for x in historique.lister(self.d)}, etats)
        for etat in etats:
            with self.subTest(etat=etat):
                self.assertEqual(historique.lire(neuf, etat).inv.id, identite)
        noms = {b.contenu for e in etats for b in historique.lire(neuf, e).inv.boites if b.id == "BX17"}
        self.assertIn("Avant la panne", noms)
        self.assertGreater(len(noms), 1)

        # Une seconde reprise n'ajoute rien, et l'annulation rend la pièce vide.
        api.agir_session(neuf, dict(action="annuler", appliquer=True), "Ada", session)
        self.assertEqual(application.consulter(neuf)[1].apres.boites, [])

    def test_le_meme_inventaire_retrouve_son_journal_perdu(self):
        for perdu in ("journal-operations", "sauvegardes"):
            shutil.rmtree(self.d / "historique" / perdu)
        (self.d / "historique" / "journal.csv").unlink(missing_ok=True)
        fait = self.reprendre(self.d, appliquer=True)
        connues = {(l["operation"], l["effet"]) for l in stockage.lire_journal(self.d)}
        self.assertLessEqual({(l["operation"], l["effet"]) for l in self.journal}, connues)
        lignes = len(stockage.lire_journal(self.d))
        etats = len(historique.lister(self.d))
        self.assertFalse(fait["resultat"]["autre"])
        self.reprendre(self.d, appliquer=True)
        self.assertLessEqual(len(historique.lister(self.d)), etats + 1)
        self.assertEqual(len(stockage.lire_journal(self.d)), lignes)

    def test_deux_laboratoires_ne_melangent_pas_leurs_journaux(self):
        autre = self.neuf()
        api.agir(autre, dict(action="creer_appareil", appliquer=True, parametres=dict(description=dict(
            nom="Un frigo", type="vertical", temperature="+4 °C", piece="Salle 1", etages=[dict(disposition="ouverte", places=4)]))), "Bob")
        avant = stockage.lire_journal(autre)
        fait = self.reprendre(autre, appliquer=True)
        self.assertTrue(fait["resultat"]["autre"])
        self.assertEqual(fait["resultat"]["operations"], 0)
        operations = {l["operation"] for l in stockage.lire_journal(autre)}
        self.assertFalse(operations & {l["operation"] for l in self.journal})
        self.assertLessEqual({l["operation"] for l in avant}, operations)

    def test_la_page_designe_une_copie_montree_jamais_un_chemin(self):
        with patch.object(copies.Path, "home", return_value=self.base):
            c = copies.Copies(self.neuf())
            c.agir(dict(action="chercher", dossier=str(self.base)))
            c.fil.join(60)
            etat = c.etat()
            self.assertIsNone(etat["erreur"])
            trouvee, = etat["trouvees"]
            self.assertNotIn(str(self.disque), json.dumps(etat["trouvees"]))
            self.assertEqual((trouvee["date"], trouvee["boites"]), ("2026-12-20T18:00", len(application.consulter(self.d)[1].apres.boites)))
            self.assertEqual(c.designee(trouvee["id"]), self.archive)
            for faux in (None, "", str(self.archive), "0" * 16):
                with self.subTest(faux=faux), self.assertRaises(Erreur):
                    c.designee(faux)
            with self.assertRaises(Erreur):
                copies.Copies(self.d, partage=True).designee(trouvee["id"])

    def test_recherche_sans_resultat_et_fichiers_etrangers(self):
        (self.disque / "photos.zip").write_bytes(b"rien")
        self.assertEqual([x["nom"] for x in reprise.chercher(self.base)], [self.archive.name])
        self.assertEqual([x["nom"] for x in reprise.chercher(self.archive)], [self.archive.name])
        with self.assertRaises(Erreur):
            reprise.chercher("relatif")
        self.archive.write_bytes(self.archive.read_bytes()[:-400])
        with self.assertRaises(Erreur):
            self.reprendre(self.neuf())

    def test_en_ligne_de_commande(self):
        neuf, sortie = self.neuf(), io.StringIO()
        with contextlib.redirect_stdout(sortie):
            self.assertEqual(main(["-d", str(neuf), "reprendre-copie", "--fichier", str(self.archive), "--appliquer"]), 0)
        self.assertIn("Sauvegarde reprise", sortie.getvalue())
        self.assertTrue(application.consulter(neuf)[1].apres.boites)
