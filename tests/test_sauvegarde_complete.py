import json
import contextlib
import io
import os
import tempfile
import zipfile
from pathlib import Path

from programme import application, export, lecture, metier, sauvegarde, stockage
from programme.erreurs import Erreur
from programme.cli import main
from tests.test_socle import Base


class SauvegardeComplete(Base):
    def test_restaurer_export_des_trois_classeurs(self):
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            lot = lecture.lire(self.d)
            _, contenu, _ = export.archive(lot)
            archive = racine / "export.zip"
            archive.write_bytes(contenu)
            copie = sauvegarde.restaurer(archive, racine / "copie")
            self.assertEqual(lecture.lire(copie).octets, lot.octets)
            self.assertFalse(application.consulter(copie)[1].conflits)
            self.assertTrue((copie / "historique" / "reference.json").exists())

    def test_sauvegarde_au_dela_de_la_limite_web(self):
        rotations = self.d / "historique" / "rotations.csv"
        rotations.parent.mkdir(exist_ok=True)
        rotations.write_bytes(os.urandom(25_000_001))
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            archive = sauvegarde.creer(self.d, racine / "grand.zip")
            self.assertGreater(archive.stat().st_size, 25_000_000)
            copie = sauvegarde.restaurer(archive, racine / "copie")
            self.assertEqual((copie / "historique" / "rotations.csv").read_bytes(), rotations.read_bytes())

    def test_commandes_de_sauvegarde_et_restauration(self):
        with tempfile.TemporaryDirectory() as temporaire, contextlib.redirect_stdout(io.StringIO()):
            archive, copie = Path(temporaire) / "complet.zip", Path(temporaire) / "copie"
            self.assertEqual(main(["-d", str(self.d), "sauvegarder-complet", "--vers", str(archive)]), 0)
            self.assertEqual(main(["restaurer-copie", "--fichier", str(archive), "--vers", str(copie)]), 0)
            self.assertEqual(lecture.lire(copie).inv.id, lecture.lire(self.d).inv.id)

    def test_restaure_identite_historique_et_valeurs_sans_sessions(self):
        self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None)
        sessions = self.d / "historique" / "operations-client"
        sessions.mkdir(exist_ok=True)
        (sessions / "session.json").write_text("secret", encoding="utf-8")
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            archive, copie = racine / "complet.zip", racine / "restaure"
            sauvegarde.creer(self.d, archive)
            with zipfile.ZipFile(archive) as z:
                self.assertFalse(any("operations-client" in n for n in z.namelist()))
                self.assertIn("historique/journal.csv", z.namelist())
                self.assertTrue(any(n.startswith("historique/journal-operations/") for n in z.namelist()))
                self.assertIn("manifeste.json", z.namelist())
            sauvegarde.restaurer(archive, copie)
            original, restaure = lecture.lire(self.d), lecture.lire(copie)
            self.assertEqual(original.inv.id, restaure.inv.id)
            self.assertEqual(original.octets, restaure.octets)
            self.assertEqual(stockage.lire_journal(self.d), stockage.lire_journal(copie))
            self.assertEqual(application.consulter(copie)[1].conflits, [])
            with self.assertRaises(Erreur):
                sauvegarde.restaurer(archive, copie)
            with self.assertRaises(Erreur):
                sauvegarde.creer(self.d, archive)

    def test_refuse_chemin_traversant_et_empreinte_invalide(self):
        with tempfile.TemporaryDirectory() as temporaire:
            racine = Path(temporaire)
            for nom in ("../intrus", "Cryothèque.xlsx"):
                archive = racine / "incorrect.zip"
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(nom, "contenu")
                    z.writestr("manifeste.json", json.dumps(dict(format="CryothequeSauvegarde", version=1,
                                                                fichiers={nom: "incorrect"})))
                with self.assertRaises(Erreur):
                    sauvegarde.restaurer(archive, racine / "sortie")
                self.assertFalse((racine / "sortie").exists())
