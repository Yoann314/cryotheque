"""L'icône du Mac a la forme d'une application : coins transparents, dans le lanceur comme dans le Dock."""
from pathlib import Path
import struct
import unittest
import zlib

RACINE = Path(__file__).resolve().parents[1]


class Icone(unittest.TestCase):
    def test_coins_transparents_et_meme_image_une_fois_ouverte(self):
        octets, place, tailles = (RACINE / "programme/lancement/Cryotheque.icns").read_bytes(), 8, []
        while place < len(octets):
            image = octets[place + 8:place + struct.unpack(">I", octets[place + 4:place + 8])[0]]
            place += len(image) + 8
            largeur, _, profondeur, couleurs = struct.unpack(">IIBB", image[16:26])
            self.assertEqual((profondeur, couleurs), (8, 6))        # avec transparence
            debut = image.index(b"IDAT")
            donnees = image[debut + 4:debut + 4 + struct.unpack(">I", image[debut - 4:debut])[0]]
            self.assertEqual(zlib.decompressobj().decompress(donnees, 5)[1:5], b"\0\0\0\0")     # le premier point
            tailles.append(largeur)
        self.assertGreaterEqual(max(tailles), 512)
        self.assertLess(len(octets), 400_000)                       # lue depuis le serveur du laboratoire
        self.assertIn('_image("programme/lancement/Cryotheque.icns")', (RACINE / "programme/fenetre_mac.py").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
