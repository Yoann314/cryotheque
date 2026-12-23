"""P17 · Reprise après panne sur des copies fictives."""
import errno
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from programme import application, lecture, metier, stockage
from tests.test_socle import Base


class PannesPublication(Base):
    def test_interruption_a_chaque_remplacement_et_au_journal(self):
        remplacer = os.replace
        chemins = lecture.chemins(self.d)
        with tempfile.TemporaryDirectory() as temporaire:
            for etape in (*chemins, "journal"):
                with self.subTest(etape=etape):
                    dossier = Path(temporaire) / etape.replace(":", "-")
                    shutil.copytree(self.d, dossier)
                    cibles = lecture.chemins(dossier)

                    def interrompre(source, destination):
                        if etape != "journal" and Path(destination) == cibles[etape]:
                            raise OSError(errno.ENETDOWN, "réseau interrompu")
                        return remplacer(source, destination)

                    def journal(*args):
                        raise PermissionError("journal indisponible")

                    with mock.patch("programme.stockage.os.replace", side_effect=interrompre), \
                         mock.patch("programme.stockage.ajouter_journal",
                                    side_effect=journal if etape == "journal" else stockage.ajouter_journal):
                        with self.assertRaises(OSError):
                            application.executer(dossier, lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None,
                                                 appliquer=True, auteur="test")
                    self.assertTrue(stockage._manifeste(dossier).exists())
                    self.assertTrue(stockage.reparer(dossier))
                    self.assertIsNone(stockage.reparer(dossier))
                    _, resultat = application.consulter(dossier)
                    self.assertFalse(resultat.conflits)
                    boite = next(b for b in resultat.apres.boites if b.id == "BX17")
                    self.assertEqual(metier.adresse(resultat.apres, boite), "FIFI-2-4-1-2")
                    journal_lu = stockage.lire_journal(dossier)
                    cles = [(l["operation"], l["effet"]) for l in journal_lu]
                    self.assertTrue(cles)
                    self.assertEqual(len(cles), len(set(cles)))

    def test_disque_plein_avant_publication(self):
        avant = self.octets()
        with mock.patch("programme.stockage._ecrire_sur", side_effect=OSError(errno.ENOSPC, "disque plein")):
            with self.assertRaises(OSError):
                self.appliquer(lambda c: metier.deplacer(c.inv, "BX17", "FIFI-2-4-1-2") and None)
        self.assertEqual(avant, self.octets())
        self.assertFalse(stockage._manifeste(self.d).exists())
