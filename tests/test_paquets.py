"""Téléchargements : noms accentués lisibles partout, droits d'exécution conservés."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
