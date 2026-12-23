"""Labguru de papier : les réponses décrites par sa documentation publique, sans réseau.

    python -m tests.faux_labguru 8899     (pour l'essayer à l'écran, avec CRYOTHEQUE_LABGURU_ESSAI=1)
"""
import html
import json
import re
import sys
from urllib.parse import parse_qsl, urlparse

from programme.labguru import _norme

JETON = "jeton-de-test-123"
PAR_PAGE = 10


class FauxLabguru:
    def __init__(self, moderne=True):
        self.moderne = moderne      # sait filtrer et choisir la taille des pages, comme CLÉ (vérifié le 23/12/2026)
        self.demandes = []
        self.experiences = {i: dict(id=i, uuid=f"u{i}", title=f"Expérience {i}", name=f"Expérience {i}",
                                    created_at=f"2026-{1 + i % 12:02d}-0{1 + i % 9} 10:00", owner=dict(name="Alice"),
                                    experiment_procedures=[dict(experiment_procedure=dict(id=1000 + i, name="Results",
                                                                                          elements=[]))])
                            for i in range(1, 36)}
        self.experiences[7]["title"] = "Congélation des hippocampes – cohorte 12"
        self.boites = {
            3: dict(id=3, name="Plasmides Cas9 =2+2", rows=4, cols=4, created_at="2026-03-01", stocks=[
                dict(id=31, name="pX330", location_in_box=1, volume="20", volume_to_display="20 µL",
                     description="<p>Lot&nbsp;<b>A</b></p>", stockable=dict(name="pX330-U6")),
                dict(id=32, name="=SOMME(A1)", location_in_box=6, barcode="LG-32", url="/storage/stocks/32"),
                dict(id=33, name="", location_in_box="C3", stockable=dict(name="lentiCRISPR v2")),
                dict(id=34, name="Hors grille", location_in_box=500)]),
            4: dict(id=4, name="Vide", rows=9, cols=9, created_at="2026-03-02", stocks=[]),
        }
        self.consommables = {1: dict(id=1, name="Tris")}
        self.panne_apres = None     # nombre de tubes acceptés avant une panne
        self.suivant = 5000

    def repondre(self, methode, adresse, corps=None):
        url = urlparse(adresse)
        q = dict(parse_qsl(url.query))
        donnees = json.loads(corps) if corps else {}
        self.demandes.append((methode, url.path, q, donnees))
        if (donnees if methode == "POST" else q).get("token") != JETON:
            return 401, dict(message="You are not authorized to perform this action")
        chemin = url.path.removeprefix("/api/v1/")
        for genre, contenu in (("experiments", self.experiences), ("boxes", self.boites), ("materials", self.consommables)):
            if methode == "GET" and chemin == genre:
                tous, page = list(contenu.values()), int(q.get("page", 1))
                par_page = int(q.get("page_size", PAR_PAGE)) if self.moderne else PAR_PAGE
                filtres = [(q[f"filter[filters][{i}][field]"], q[f"filter[filters][{i}][value]"]) for i in range(9)
                           if q.get("kendo") and f"filter[filters][{i}][field]" in q] if self.moderne else []
                if genre == "materials" and filtres:
                    tous = []       # comme CLÉ
                if filtres and filtres[0][0] == "barcode":
                    tous, filtres = [x for x in tous if x.get("barcode") == filtres[0][1]], []
                tous = [x for x in tous if all(_norme(v) in _norme(str(x.get(c) or x["name"])) for c, v in filtres)]
                court = [{k: v for k, v in x.items() if k not in ("stocks", "experiment_procedures")} for x in tous]
                return 200, dict(data=court[(page - 1) * par_page:page * par_page],
                                 meta=dict(page_size=par_page, page_count=-(-len(tous) // par_page), item_count=len(tous)))
            un = re.fullmatch(genre + r"/(\d+)", chemin)
            if methode == "GET" and un:
                x = contenu.get(int(un[1]))
                if genre == "experiments" and x:    # CLÉ ne donne que le numéro et le genre des éléments
                    x = json.loads(json.dumps(x))
                    for p in x["experiment_procedures"]:
                        p["experiment_procedure"]["elements"] = [dict(id=e["id"], element_type="text")
                                                                 for e in p["experiment_procedure"]["elements"]]
                    return 200, x
                return (200, contenu[int(un[1])]) if int(un[1]) in contenu else (404, dict(error="not found"))
        element = re.fullmatch(r"elements/(\d+)", chemin)
        if methode == "GET" and element:
            for x in self.experiences.values():
                for p in x["experiment_procedures"]:
                    for e in p["experiment_procedure"]["elements"]:
                        if e["id"] == int(element[1]):
                            return 200, e
            return 404, dict(error="not found")
        item, self.suivant = donnees.get("item") or {}, self.suivant + 1
        if chemin == "materials" and item.get("name") and item.get("produce_by"):
            self.consommables[self.suivant] = dict(id=self.suivant, name=item["name"])
            return 201, self.consommables[self.suivant]
        if chemin == "boxes" and item.get("name"):
            self.boites[self.suivant] = dict(item, id=self.suivant, url=f"/storage/boxes/{self.suivant}", stocks=[])
            return 201, self.boites[self.suivant]
        if (chemin == "stocks" and item.get("name") and item.get("storage_type") == "System::Storage::Box"
                and item.get("stockable_type") == "Catalog::Material" and item.get("stockable_id") in self.consommables):
            boite = self.boites[item["storage_id"]]
            if self.panne_apres is not None and len(boite["stocks"]) >= self.panne_apres:
                return 500, dict(error="panne")
            boite["stocks"].append(dict(item, id=self.suivant))
            return 201, dict(id=self.suivant)
        if chemin == "sections" and item.get("container_type") == "Projects::Experiment":
            section = dict(id=self.suivant, name=item["name"], elements=[])
            self.experiences[item["container_id"]]["experiment_procedures"].append(dict(experiment_procedure=section))
            return 201, section
        if chemin == "elements" and item.get("container_type") == "ExperimentProcedure":
            for x in self.experiences.values():
                for p in x["experiment_procedures"]:
                    if p["experiment_procedure"]["id"] == item["container_id"]:
                        p["experiment_procedure"]["elements"].append(dict(id=self.suivant, data=item["data"]))
                        return 201, dict(id=self.suivant)
        return 422, dict(error="invalid request")


def servir(port):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    faux = FauxLabguru()

    class Requete(BaseHTTPRequestHandler):
        def _rendre(self, methode):
            corps = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
            page = re.fullmatch(r"/knowledge/experiments/(\d+)", self.path)
            if page:    # la « page » d'une expérience, pour voir ce qui y a été écrit
                x = faux.experiences.get(int(page[1]), {})
                rendu = f"<meta charset=utf-8><h1>{html.escape(x.get('title', ''))}</h1>" + "".join(
                    f"<h2>{html.escape(p['experiment_procedure']['name'])}</h2>"
                    + "".join(e["data"] for e in p["experiment_procedure"]["elements"])
                    for p in x.get("experiment_procedures", []))
                statut, type_, octets = 200, "text/html", rendu.encode()
            else:
                statut, objet = faux.repondre(methode, self.path, corps)
                type_, octets = "application/json", json.dumps(objet).encode()
            self.send_response(statut)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(octets)))
            self.end_headers()
            self.wfile.write(octets)

        do_GET = lambda self: self._rendre("GET")
        do_POST = lambda self: self._rendre("POST")
        log_message = lambda self, *a: None

    HTTPServer(("127.0.0.1", port), Requete).serve_forever()


if __name__ == "__main__":
    servir(int(sys.argv[1]))
