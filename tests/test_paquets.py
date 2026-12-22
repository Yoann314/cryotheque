"""Téléchargements : noms accentués lisibles partout, droits d'exécution conservés."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from outils import paquets


class Paquets(unittest.TestCase):
    def test_accents_et_droits(self):
        with tempfile.TemporaryDirectory() as t:
            lanceur = Path(t) / "Cryotheque" / "Cryothèque (software)" / "Cryothèque.app" / "Cryotheque"
            lanceur.parent.mkdir(parents=True)
            lanceur.write_text("#!/bin/sh\n", encoding="utf-8")
            lanceur.chmod(0o755)
            with zipfile.ZipFile(paquets.archiver(Path(t) / "Cryotheque", Path(t) / "x.zip")) as z:
                self.assertEqual([i.filename for i in z.infolist()],
                                 ["Cryotheque/Cryothèque (software)/Cryothèque.app/Cryotheque"])
                self.assertTrue(z.infolist()[0].flag_bits & 0x800)  # nom en UTF-8
                if os.name == "posix":
                    self.assertTrue(z.infolist()[0].external_attr >> 16 & 0o100)

    def test_un_lanceur_par_systeme_et_les_trois_pour_une_equipe(self):
        def construire(labo, vers, pythons):
            for nom in paquets.LANCEURS.values():
                (vers / "logiciel").mkdir(parents=True, exist_ok=True)
                (vers / "logiciel" / nom).write_text("x", encoding="utf-8")
            return vers / "logiciel"

        with tempfile.TemporaryDirectory() as t, mock.patch.object(paquets.distribution, "construire", construire):
            for systeme, attendus in [*((s, {n}) for s, n in paquets.LANCEURS.items()),
                                      (paquets.TOUS, set(paquets.LANCEURS.values()))]:
                with zipfile.ZipFile(paquets.paquet(systeme, None, None, t)) as z:
                    self.assertEqual({Path(n).name for n in z.namelist()}, attendus)


if __name__ == "__main__":
    unittest.main()
