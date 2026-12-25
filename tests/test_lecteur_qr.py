"""Les codes QR dessinés sur les étiquettes sont relus par le lecteur de secours, à la finesse des imprimantes."""
import shutil
import subprocess
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]

ESSAI = r"""
globalThis.window = globalThis;
const lire = (n) => require('node:vm').runInThisContext(require('node:fs').readFileSync('interface/' + n, 'utf8'));
lire('codes.js'); lire('lecteur-qr.js');
const rates = [], versions = new Set();
CryoCodes.places.forEach((places, v) => {
  if (v < 2) return;
  const suite = v > 2 ? ' | CRYO2:04e2b421:tube:TU1' : '';
  let texte = 'é −80 ';
  while (Buffer.byteLength(texte + suite) < places) texte += 'abcXYZ09'[texte.length % 8];
  texte += suite;
  const m = CryoCodes.creerMatrice(texte), n = m.length;
  versions.add(n);
  // Points par module : 0,25 et 0,33 mm à 203 et 300 points par pouce, agrandis comme par l'appareil photo.
  for (const pas of [2, 2.64, 2.95, 3.9]) for (const angle of [0, 7, -12]) {
    const cote = Math.ceil((n + 8) * pas), L = 600, e = 400 / cote, gris = new Uint8ClampedArray(L * L).fill(210);
    const c = Math.cos(angle * Math.PI / 180), s = Math.sin(angle * Math.PI / 180);
    for (let y = 0; y < L; y++) for (let x = 0; x < L; x++) {
      const dx = x - L / 2, dy = y - L / 2, u = Math.floor((dx * c + dy * s) / e + cote / 2), w = Math.floor((dy * c - dx * s) / e + cote / 2);
      if (u < 0 || w < 0 || u >= cote || w >= cote) continue;
      const i = Math.floor((w + .5) / pas) - 4, j = Math.floor((u + .5) / pas) - 4;
      gris[y * L + x] = i >= 0 && j >= 0 && i < n && j < n && m[i][j] ? 25 : 245;
    }
    if (CryoLecteurQR.lire(gris, L, L) !== texte) rates.push(`version ${v}, pas ${pas}, angle ${angle}`);
  }
});
if (versions.size < 5) rates.push('versions : ' + [...versions]);
if (CryoLecteurQR.lire(new Uint8ClampedArray(90000).fill(200), 300, 300) !== null) rates.push('une image vide');
if (rates.length) { console.error(rates.join('\n')); process.exit(1); }
"""


class LecteurQR(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
    def test_les_etiquettes_se_relisent(self):
        r = subprocess.run([shutil.which("node")], input=ESSAI.encode(), cwd=RACINE, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode())


if __name__ == "__main__":
    unittest.main()
