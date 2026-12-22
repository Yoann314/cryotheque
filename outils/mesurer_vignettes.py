"""Mesure locale des 40 premières vignettes du catalogue, sans inventaire."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

INTERFACE = Path(__file__).resolve().parents[1] / "interface"
PAGE = '''<!doctype html><meta charset="utf-8"><title>Mesure des vignettes</title>
<h1>40 vignettes 3D</h1><p id="resultat" role="status">Mesure en cours…</p><div id="images"></div>
<script type="module">
import { vignette3d } from "/3d/vignettes.js";
const resultat = document.querySelector("#resultat"), zone = document.querySelector("#images");
globalThis.etat = await (await fetch("/3d/exemples.json")).json();
globalThis.traduire = texte => texte;
const catalogue = await (await fetch("/3d/catalogue.json")).json();
const objets = catalogue.objets.filter(o => o.statut === "fait").slice(0, 40);
const debut = performance.now();
const mesures = await Promise.all(objets.map(async o => {
  try { const image = await vignette3d(o.id, { miniature: true, contenu: true });
    await image.decode(); zone.append(image); return { id: o.id, ms: Math.round(performance.now()-debut) };
  } catch (e) { return { id: o.id, erreur: String(e) }; }
}));
const echecs = mesures.filter(m => m.erreur).length;
resultat.textContent = JSON.stringify({ nombre: objets.length, echecs,
  duree_ms: Math.round(performance.now()-debut), pixel_ratio: devicePixelRatio, mesures }, null, 2);
resultat.style.whiteSpace = "pre-wrap";
</script>'''


class Serveur(SimpleHTTPRequestHandler):
    def do_GET(self):
        chemin = urlparse(self.path).path
        if chemin == "/":
            contenu = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(contenu)))
            self.end_headers()
            self.wfile.write(contenu)
        elif chemin.startswith(("/3d/", "/lib/")):
            super().do_GET()
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8820)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(Serveur, directory=str(INTERFACE))) as serveur:
        print(f"Ouvrir http://127.0.0.1:{serveur.server_port}/ puis arrêter avec Ctrl+C.", flush=True)
        try:
            serveur.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
