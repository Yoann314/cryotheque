"""P39 · Les ressources de démarrage et les modules sont servis localement."""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit


class Ressources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chemins = []

    def handle_starttag(self, tag, attrs):
        attributs = dict(attrs)
        if tag in ("script", "link", "img"):
            chemin = attributs.get("src") if tag != "link" else attributs.get("href")
            if chemin:
                self.chemins.append(chemin)


class HorsLigne(unittest.TestCase):
    def test_ressources_initiales_locales(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        lecteur = Ressources()
        lecteur.feed((interface / "index.html").read_text(encoding="utf-8"))
        self.assertTrue(lecteur.chemins)
        for chemin in lecteur.chemins:
            with self.subTest(chemin=chemin):
                self.assertFalse(urlsplit(chemin).scheme or chemin.startswith("//"))
                self.assertTrue((interface / chemin).is_file())

    def test_imports_statiques_et_requetes_litterales(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        for fichier in interface.glob("*.js"):
            if fichier.name.endswith(".min.js"):
                continue
            source = fichier.read_text(encoding="utf-8")
            for chemin in re.findall(r"""(?:fetch\(|import\(|from\s+)[\s]*["']([^"']+)["']""", source):
                with self.subTest(fichier=fichier.name, chemin=chemin):
                    self.assertFalse(urlsplit(chemin).scheme or chemin.startswith("//"))
