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
        self.consommables = {1: dict(id=1, name="Tris", class_name="Catalog::Material")}
        self.anticorps = {5: dict(id=5, name="Anti-GFAP", class_name="Biocollections::Antibody")}
        self.lieux = {40: dict(id=40, name="Freezer 1", name_with_hierarchy="Room ➞ Freezer 1", archived=False)}
        self.sortis = {}            # tubes marqués consommés : hors de toute boîte, mais encore lisibles
        self.panne_apres = None     # nombre de tubes acceptés avant une panne
        self.suivant = 5000

    def repondre(self, methode, adresse, corps=None):
        url = urlparse(adresse)
        q = dict(parse_qsl(url.query))
        donnees = json.loads(corps) if corps else {}
        self.demandes.append((methode, url.path, q, donnees))
        if (q if methode == "GET" else donnees).get("token") != JETON:
            return 401, dict(message="You are not authorized to perform this action")
        chemin = url.path.removeprefix("/api/v1/")
        tubes = self.tubes()
        for genre, contenu in (("experiments", self.experiences), ("boxes", self.boites), ("materials", self.consommables),
                               ("antibodies", self.anticorps), ("storages", self.lieux), ("stocks", tubes)):
            if methode == "GET" and chemin == genre:
                tous, page = list(contenu.values()), int(q.get("page", 1))
                par_page = int(q.get("page_size", PAR_PAGE)) if self.moderne else PAR_PAGE
                filtres = [(q[f"filter[filters][{i}][field]"], q[f"filter[filters][{i}][value]"]) for i in range(9)
                           if q.get("kendo") and f"filter[filters][{i}][field]" in q] if self.moderne else []
                if genre == "materials" and filtres:
                    tous = []       # comme CLÉ
                if filtres and filtres[0][0] == "barcode":
                    tous, filtres = [x for x in tous if x.get("barcode") == filtres[0][1]], []
                if filtres and filtres[0][0] == "storage_id":
                    tous, filtres = [x for x in tous if str(x.get("storage_id")) == filtres[0][1]], []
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
        if methode in ("PUT", "POST") and (un := re.fullmatch(r"(boxes|stocks)/(\d+)(/mark_as_consumed)?", chemin)):
            return self.modifier(un[1], int(un[2]), item, bool(un[3]), tubes)
        if methode != "POST":
            return 404, dict(error="not found")
        if chemin == "materials" and item.get("name") and item.get("produce_by"):
            self.consommables[self.suivant] = dict(id=self.suivant, name=item["name"], class_name="Catalog::Material")
            return 201, self.consommables[self.suivant]
        if chemin == "boxes" and item.get("name"):
            self.boites[self.suivant] = dict(item, id=self.suivant, url=f"/storage/boxes/{self.suivant}", stocks=[])
            return 201, self.boites[self.suivant]
        if (chemin == "stocks" and item.get("name") and item.get("storage_type") == "System::Storage::Box"
                and item.get("stockable_id") in {"Catalog::Material": self.consommables, "Biocollections::Antibody":
                                                 self.anticorps}.get(item.get("stockable_type"), {})):
            boite = self.boites[item["storage_id"]]
            if self.panne_apres is not None and len(boite["stocks"]) >= self.panne_apres:
                return 500, dict(error="panne")
            if any(s.get("location_in_box") == item.get("location_in_box") for s in boite["stocks"]):
                return 422, dict(error="location taken")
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


    UNITES = {6: "L", 7: "mL", 8: "µL", 1: "Kg", 2: "g", 3: "mg", 4: "µg", 5: "ng"}

    def tubes(self):
        """Tous les tubes, tels que « stocks » les rend."""
        def rendu(s, **place):
            x = dict({k: v for k, v in s.items() if not k.endswith("_unit_id")}, **place)
            for genre in ("volume", "weight"):
                if s.get(genre) and s.get(f"{genre}_unit_id"):
                    x[f"{genre}_to_display"] = f"{s[genre]} {self.UNITES[s[f'{genre}_unit_id']]} "
            return x
        return {**{s["id"]: rendu(s, storage_id=b["id"], storage_type="System::Storage::Box")
                   for b in self.boites.values() for s in b["stocks"]},
                **{i: rendu(s, storage_id=None, storage_type=None, location_in_box=None, archived_at="2026-12-23")
                   for i, s in self.sortis.items()}}

    def modifier(self, genre, ident, item, consomme, tubes):
        if genre == "boxes":
            if ident not in self.boites:
                return 404, dict(error="not found")
            self.boites[ident].update(item)
            return 200, self.boites[ident]
        if ident not in tubes:
            return 404, dict(error="not found")
        ancienne = next((b for b in self.boites.values() if any(s["id"] == ident for s in b["stocks"])), None)
        s = next(s for s in ancienne["stocks"] if s["id"] == ident) if ancienne else self.sortis[ident]
        if consomme:
            ancienne["stocks"].remove(s)
            self.sortis[ident] = s
            return 200, {}
        cible = self.boites.get(item.get("storage_id")) or ancienne
        prise = "location_in_box" in item and any(x.get("location_in_box") == item["location_in_box"] and x is not s
                                               for x in cible["stocks"])
        s.update({k: v for k, v in item.items() if k not in ("storage_id", "storage_type", "archived_at")})
        if cible is not ancienne:
            (ancienne["stocks"].remove(s) if ancienne else self.sortis.pop(ident))
            cible["stocks"].append(s)
        if prise:       # comme CLÉ : « erreur », alors que les deux tubes sont maintenant l'un sur l'autre
            return 422, dict(error="location taken")
        return 200, self.tubes()[ident]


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
        do_PUT = lambda self: self._rendre("PUT")
        log_message = lambda self, *a: None

    HTTPServer(("127.0.0.1", port), Requete).serve_forever()


if __name__ == "__main__":
    servir(int(sys.argv[1]))
