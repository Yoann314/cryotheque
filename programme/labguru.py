"""Lien avec Labguru (CLÉ à l'Inserm) : retrouver une expérience, y noter des tubes, importer une boîte.

La personne colle son jeton d'accès. Il reste sur cet ordinateur (~/.cryotheque/labguru.json, lisible par elle
seule), n'est jamais renvoyé à la page ni écrit dans le dossier de l'inventaire, et ne part que vers son Labguru.
Cryothèque lit, et ajoute un tableau à une expérience ; elle ne modifie ni n'efface rien dans Labguru.
"""
import base64
import csv
import hashlib
import html
import io
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlparse

from . import copies, lecture_rapide, metier, mise_a_jour, stockage
from .erreurs import Erreur

SERVEURS = ("https://my.labguru.com", "https://eu.labguru.com", "https://cle.inserm.fr")
REGLAGES = "labguru.json"
AFFICHES = 40
FICHE_COMMUNE = "Échantillons (Cryothèque)"
_QUANTITE = re.compile(r"\s*(\d+(?:[.,]\d+)?)\s*([a-zA-Zµμ]+)\s*")
_UNITES = {"l": ("volume", 6), "ml": ("volume", 7), "µl": ("volume", 8),     # numéros donnés par la documentation de Labguru
           "kg": ("weight", 1), "g": ("weight", 2), "mg": ("weight", 3), "µg": ("weight", 4), "ng": ("weight", 5)}
PAGES_MAX = 60          # au-delà, seules les plus récentes sont parcourues
GARDE = 300             # s : une liste déjà lue sert à plusieurs recherches de suite
REPONSE_MAX = 30_000_000
TEXTES = {
    "fr": dict(section="Échantillons (Cryothèque)", titre="Échantillons notés depuis Cryothèque le {date}",
               colonnes=("ID", "Tube", "Type", "Quantité", "Place")),
    "en": dict(section="Samples (Cryothèque)", titre="Samples recorded from Cryothèque on {date}",
               colonnes=("ID", "Tube", "Type", "Quantity", "Location")),
}


def adresse_serveur(texte):
    """Garde seulement https://serveur : ni chemin, ni identifiants, ni autre protocole."""
    texte = str(texte or "").strip()
    try:
        url = urlparse(texte if "://" in texte else f"https://{texte}")
        essai = (url.hostname == "127.0.0.1" and url.scheme == "http" and os.environ.get("CRYOTHEQUE_LABGURU_ESSAI"))
        correcte = (url.scheme == "https" or essai) and "." in (url.hostname or "") and url.username is None
        port = f":{url.port}" if url.port else ""
    except ValueError:
        correcte = False
    if not correcte:
        raise Erreur("USAGE", "Adresse de Labguru invalide. Exemple : https://my.labguru.com")
    return f"{url.scheme}://{url.hostname}{port}"


def _norme(texte):
    sans = unicodedata.normalize("NFD", str(texte or "")).encode("ascii", "ignore").decode()
    return " ".join(sans.casefold().split())


def _objet(x):
    """Certaines réponses emballent chaque objet : {"experiment_procedure": {…}}."""
    if isinstance(x, dict) and len(x) == 1 and isinstance(next(iter(x.values())), dict):
        return next(iter(x.values()))
    return x if isinstance(x, dict) else {}


def _nom(x):
    return str(x.get("title") or x.get("name") or "").strip()


def _personne(x):
    for cle in ("owner", "owner_name", "member", "created_by", "author"):
        v = x.get(cle)
        v = v.get("name") or v.get("full_name") if isinstance(v, dict) else v
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


class _MemeServeur(urllib.request.HTTPRedirectHandler):
    """Le jeton voyage dans l'adresse : aucune redirection ne l'emmène ailleurs."""
    def redirect_request(self, demande, fp, code, msg, entetes, nouvelle):
        return None


class Labguru:
    def __init__(self, dossier, partage=False):
        self.dossier = dossier
        self.raison = "demo" if sys.platform == "emscripten" else "partage" if partage else None
        self.verrou = threading.Lock()
        self.listes = {}        # (serveur, jeton haché, genre) → (heure, éléments, complète)

    # --- Réglages de cet ordinateur

    @staticmethod
    def _fichier():
        return Path.home() / copies.DOSSIER_PERSONNEL / REGLAGES

    def reglages(self):
        if self.raison:
            return {}
        try:
            lus = json.loads(self._fichier().read_text(encoding="utf-8"))
        except (OSError, ValueError, RuntimeError):
            return {}
        return lus if isinstance(lus, dict) else {}

    def _garder(self, reglages):
        copies.dossier_personnel()
        fichier = self._fichier()
        provisoire = fichier.with_name(f".{REGLAGES}.{os.getpid()}.tmp")
        # Créé lisible par la seule personne, avant d'y écrire quoi que ce soit.
        with open(os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(reglages, f, ensure_ascii=False)
        stockage.remplacer(provisoire, fichier)

    def etat(self):
        if self.raison:
            return dict(possible=False, raison=self.raison)
        r = self.reglages()
        return dict(possible=True, serveurs=SERVEURS, serveur=r.get("serveur", ""), relie=bool(r.get("jeton")))

    # --- Échanges avec Labguru

    def _demander(self, chemin, parametres=None, corps=None, acces=None):
        acces = acces or self.reglages()
        serveur, jeton = acces.get("serveur"), acces.get("jeton")
        if not serveur or not jeton:
            raise Erreur("LABGURU_REFUSE", "Cryothèque n'est pas encore reliée à Labguru sur cet ordinateur.")
        entetes = {"User-Agent": "Cryotheque", "Accept": "application/json"}
        if corps is None:
            adresse = f"{serveur}/api/v1/{chemin}?{urlencode(dict(parametres or {}, token=jeton))}"
            demande = urllib.request.Request(adresse, headers=entetes)
        else:
            demande = urllib.request.Request(f"{serveur}/api/v1/{chemin}",
                                             data=json.dumps(dict(token=jeton, item=corps)).encode(),
                                             headers={**entetes, "Content-Type": "application/json"})
        outils = [_MemeServeur]
        if serveur.startswith("https:"):
            outils.append(urllib.request.HTTPSHandler(context=mise_a_jour._contexte()))
        else:
            outils.append(urllib.request.ProxyHandler({}))
        try:
            with urllib.request.build_opener(*outils).open(demande, timeout=30) as reponse:
                octets = reponse.read(REPONSE_MAX + 1)
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (401, 403) or 300 <= e.code < 400:
                raise Erreur("LABGURU_REFUSE", "Labguru refuse ce jeton. Il a peut-être expiré : créez-en un nouveau "
                             "dans votre profil Labguru, puis collez-le ici.") from None
            if e.code == 404:
                raise Erreur("INTROUVABLE", "Labguru ne trouve pas cet élément.") from None
            raise Erreur("LABGURU_INJOIGNABLE", "Labguru a répondu par une erreur. Réessayez plus tard.",
                         [f"HTTP {e.code}"]) from None
        except (OSError, ValueError) as e:      # jamais l'adresse dans le détail : elle contient le jeton
            raise Erreur("LABGURU_INJOIGNABLE", "Labguru ne répond pas. Vérifiez la connexion et l'adresse du serveur.",
                         [str(e).replace(jeton, "…")]) from None
        try:
            if len(octets) > REPONSE_MAX:
                raise ValueError
            return json.loads(octets)
        except ValueError:
            raise Erreur("LABGURU_INJOIGNABLE", "Labguru a envoyé une réponse illisible. "
                         "Vérifiez l'adresse du serveur.") from None

    def _page(self, genre, page):
        lu = self._demander(genre, dict(page=page, meta="true"))
        if isinstance(lu, list):
            return [_objet(x) for x in lu], None
        lu = lu if isinstance(lu, dict) else {}
        elements = next((lu[c] for c in ("data", genre, "items") if isinstance(lu.get(c), list)), [])
        meta = lu.get("meta") if isinstance(lu.get("meta"), dict) else {}
        try:
            pages = int(meta.get("page_count"))
        except (TypeError, ValueError):
            pages = None
        return [_objet(x) for x in elements], pages

    def _demander_page(self, genre, page, taille, filtres):
        """Une page triée du plus ancien au plus récent, et le nombre d'éléments ; None si le serveur ne sait pas filtrer."""
        parametres = {"page": page, "page_size": taille, "meta": "true"}
        if filtres:
            parametres.update({"kendo": "true", "filter[logic]": "and"})
        for i, (champ, operateur, valeur) in enumerate(filtres):
            parametres.update({f"filter[filters][{i}][field]": champ, f"filter[filters][{i}][operator]": operateur,
                               f"filter[filters][{i}][value]": valeur})
        lu = self._demander(genre, parametres)
        meta = lu.get("meta") if isinstance(lu, dict) and isinstance(lu.get("meta"), dict) else {}
        elements = next((lu[c] for c in ("data", genre, "items") if isinstance(lu.get(c), list)), None) if meta else None
        if elements is None or meta.get("page_size") != taille or not isinstance(meta.get("item_count"), int):
            return None
        return [_objet(x) for x in elements], meta["item_count"]

    def _chercher_vite(self, genre, mots):
        """La recherche faite par Labguru lui-même : une seconde, contre une demi-minute pour tout parcourir."""
        taille = AFFICHES if mots else 15       # sans recherche, les derniers seulement : une expérience pèse lourd
        filtres = [("title", "contains", m) for m in mots]
        try:
            compte = self._demander_page(genre, 1, 1, filtres)
            if compte is None:
                return None
            nombre = compte[1]
            derniere = -(-nombre // taille)
            pages = [n for n in (derniere - 1, derniere) if n > 0]
            if derniere and nombre % taille == 0:
                pages = pages[-1:]
            trouves = []
            with ThreadPoolExecutor(2) as fils:
                for lu in fils.map(lambda n: self._demander_page(genre, n, taille, filtres), pages):
                    trouves += lu[0] if lu else []
            if len(mots) == 1 and mots[0].isdigit():        # le numéro de l'élément
                par_numero = self._demander_page(genre, 1, 1, [("id", "eq", mots[0])])
                nouveaux = [x for x in par_numero[0] if str(x.get("id")) == mots[0]] if par_numero else []
                nombre += len([x for x in nouveaux if x.get("id") not in {y.get("id") for y in trouves}])
                trouves += nouveaux
        except Erreur as e:
            if e.code == "LABGURU_INJOIGNABLE" and any(str(d).startswith("HTTP") for d in e.details or []):
                return None         # demande inconnue de ce serveur : on parcourt la liste
            raise
        normes = [_norme(m) for m in mots]
        if mots and trouves and not any(all(n in f"{_norme(_nom(x))} {x.get('id')}" for n in normes) for x in trouves):
            return None             # filtre ignoré par ce serveur
        return _recents({x.get("id"): x for x in trouves}.values()), nombre

    def lister(self, genre):
        """Tous les éléments, les plus récents d'abord ; gardés cinq minutes."""
        r = self.reglages()
        cle = (r.get("serveur"), hashlib.sha256(str(r.get("jeton")).encode()).hexdigest(), genre)
        with self.verrou:
            heure, elements, complete = self.listes.get(cle, (0, None, True))
            if elements is not None and time.monotonic() - heure < GARDE:
                return elements, complete
            premiers, pages = self._page(genre, 1)
            trouves, complete = {x.get("id"): x for x in premiers}, True
            if pages is not None:
                autres = range(2, pages + 1)
                complete = len(autres) < PAGES_MAX
                with ThreadPoolExecutor(4) as fils:     # la liste va du plus ancien au plus récent
                    for lus, _ in fils.map(lambda p: self._page(genre, p), list(autres)[-PAGES_MAX + 1:]):
                        trouves.update((x.get("id"), x) for x in lus)
            elif premiers:
                for page in range(2, PAGES_MAX + 1):
                    lus, _ = self._page(genre, page)
                    if not any(x.get("id") not in trouves for x in lus):
                        break
                    trouves.update((x.get("id"), x) for x in lus)
                else:
                    complete = False
            elements = _recents(trouves.values())
            self.listes = {k: v for k, v in self.listes.items() if k[:2] == cle[:2]}
            self.listes[cle] = (time.monotonic(), elements, complete)
            return elements, complete

    def chercher(self, genre, texte):
        vite = self._chercher_vite(genre, str(texte or "").split()[:8])
        if vite:
            (gardes, nombre), complete = vite, True
        else:
            elements, complete = self.lister(genre)
            mots = _norme(texte).split()
            gardes = [x for x in elements if all(m in f"{_norme(_nom(x))} {x.get('id')}" for m in mots)]
            nombre = len(gardes)
        return dict(elements=[dict(id=x["id"], titre=_nom(x) or f"n° {x['id']}", auteur=_personne(x),
                                   date=str(x.get("created_at") or "")[:10], lien=self.lien(genre, x))
                              for x in gardes[:AFFICHES]], total=nombre, complete=complete)

    def lien(self, genre, x):
        """Adresse de la page dans Labguru, à garder dans la fiche des tubes."""
        serveur = self.reglages().get("serveur", "")
        donnee = str(x.get("url") or "")
        if donnee.startswith("/") and not donnee.startswith(("//", "/api")):
            return serveur + donnee
        if donnee.startswith(serveur + "/") and "/api/" not in donnee:
            return donnee
        return f"{serveur}/{'knowledge/experiments' if genre == 'experiments' else 'storage/boxes'}/{x['id']}"

    # --- Noter des tubes dans une expérience

    def _sections(self, experience):
        for cle in ("experiment_procedures", "sections", "procedures"):
            if isinstance(experience.get(cle), list):
                return [_objet(s) for s in experience[cle]]
        return []

    def preparer(self, p):
        """Ce qui serait ajouté, sans rien envoyer."""
        ident = _numero(p.get("experience"))
        textes = TEXTES["fr" if p.get("langue") == "fr" else "en"]
        inv = lecture_rapide.consulter(self.dossier)[1].apres
        photos = metier.photo(inv)["tubes"]
        demandes = [str(t) for t in p.get("tubes") or []][:500]
        inconnus = [t for t in demandes if t not in photos]
        if inconnus or not demandes:
            raise Erreur("INTROUVABLE", "Aucun tube choisi." if not demandes else
                         f"Le tube « {inconnus[0]} » n'existe plus dans l'inventaire.")
        noms_boites = {b.id: b.contenu for b in inv.boites}
        lignes = []
        for t in demandes:
            x = photos[t]
            place = " · ".join(v for v in (noms_boites.get(x["boite"], ""), x["adresse"]) if v)
            lignes.append([t, x["nom"], x["type"], x["quantite"], place])
        experience = _objet(self._demander(f"experiments/{ident}"))
        noms = {_norme(v["section"]) for v in TEXTES.values()}
        section = next((s for s in self._sections(experience) if _norme(_nom(s)) in noms and s.get("id")), None)
        deja = json.dumps(section, ensure_ascii=False, default=str) if section else ""
        if section:     # CLÉ ne donne que le numéro des éléments : leur texte se lit un par un
            elements = [_objet(e) for e in section.get("elements") or []]
            numeros = [e["id"] for e in elements if e.get("id") and "data" not in e][-20:]
            with ThreadPoolExecutor(4) as fils:
                deja += "".join(str(_objet(e).get("data") or "") for e in fils.map(lambda n: self._demander(f"elements/{n}"), numeros))
        cellule = lambda v: html.escape(str(v or "").strip()) or "&nbsp;"
        rangees = "".join("<tr>" + "".join(f"<td>{cellule(v)}</td>" for v in l) + "</tr>" for l in lignes)
        aujourdhui = date.today()
        jour = aujourdhui.strftime("%d/%m/%Y") if p.get("langue") == "fr" else aujourdhui.isoformat()
        texte = (f"<p>{html.escape(textes['titre'].format(date=jour))}</p><table border=\"1\"><tbody><tr>"
                 + "".join(f"<th>{html.escape(c)}</th>" for c in textes["colonnes"]) + f"</tr>{rangees}</tbody></table>")
        plan = dict(experience=ident, titre=_nom(experience) or f"n° {ident}", auteur=_personne(experience),
                    lien=self.lien("experiments", dict(experience, id=ident)), colonnes=textes["colonnes"], lignes=lignes,
                    section=_nom(section) if section else textes["section"], section_id=section["id"] if section else None,
                    texte=texte,
                    # Le même tableau du même jour n'est pas ajouté deux fois.
                    deja_note=bool(deja) and all(_norme(html.escape(l[0])) in _norme(deja) for l in lignes)
                    and jour in deja.replace("\\/", "/"))
        plan["empreinte"] = hashlib.sha256(json.dumps(plan, sort_keys=True, default=str).encode()).hexdigest()
        return plan

    def ecrire(self, p):
        plan = self.preparer(p)
        if plan["empreinte"] != p.get("empreinte"):
            raise Erreur("SOURCE_MODIFIEE", "L'expérience ou les tubes ont changé depuis l'aperçu. Vérifiez-le de nouveau.")
        if plan["deja_note"]:
            return dict(plan, ecrit=False)
        section = plan["section_id"]
        if not section:
            cree = _objet(self._demander("sections", corps=dict(
                name=plan["section"], container_id=plan["experience"], container_type="Projects::Experiment")))
            section = cree.get("id")
            if not section:
                raise Erreur("LABGURU_INJOIGNABLE", "Labguru n'a pas confirmé la création de la section. "
                             "Regardez l'expérience avant de recommencer.")
        self._demander("elements", corps=dict(name="Cryothèque", container_id=section,
                                              container_type="ExperimentProcedure", element_type="text",
                                              data=plan["texte"]))
        return dict(plan, ecrit=True)

    # --- Envoyer une boîte

    def _boite_envoyee(self, code):
        """La boîte que Cryothèque a déjà créée pour celle-ci : son code-barres la désigne, jamais son nom."""
        page = self._demander_page("boxes", 1, 5, [("barcode", "eq", code)])
        connues = page[0] if page and page[0] else self.lister("boxes")[0]
        return next((_objet(self._demander(f"boxes/{x['id']}")) for x in connues if x.get("barcode") == code), None)

    def preparer_envoi(self, p):
        """Ce qu'une boîte de l'inventaire deviendrait dans Labguru, sans rien envoyer."""
        inv = lecture_rapide.consulter(self.dossier)[1].apres
        boite = metier.trouver_boite(inv, str(p.get("boite") or "").strip())
        g = inv.g_boite(boite.gabarit)
        if g["genre"] != "grille" or not (g.get("lignes") and g.get("colonnes")):
            raise Erreur("USAGE", "Seules les boîtes à grille peuvent être envoyées dans Labguru.")
        code = f"CRYO-{hashlib.sha256(str(inv.id).encode()).hexdigest()[:8]}-{boite.id}"
        existante = self._boite_envoyee(code)
        if existante and (_entier(existante.get("rows")), _entier(existante.get("cols"))) != (g["lignes"], g["colonnes"]):
            raise Erreur("USAGE", "Cette boîte a une autre taille dans Labguru. Corrigez-la d'abord dans Labguru.")
        photos = metier.photo(inv)["tubes"]
        la = {_entier(s.get("location_in_box")): _nom(s) for s in map(_objet, (existante or {}).get("stocks") or [])}
        tubes, occupees, deja = [], [], 0
        for t in sorted((t for t in inv.tubes if t.boite == boite.id and t.statut == "present" and t.ligne and t.colonne),
                        key=lambda t: (t.ligne, t.colonne)):
            rang, x = (t.ligne - 1) * g["colonnes"] + t.colonne, photos[t.id]
            if rang in la:
                if _norme(la[rang]) == _norme(t.nom or t.id):
                    deja += 1
                else:
                    occupees.append(f"{x['position']} : {la[rang]}")
                continue
            tubes.append(dict(id=t.id, nom=t.nom or t.id, position=x["position"], rang=rang, type=x["type"],
                              quantite=x["quantite"], notes=x["notes"]))
        homonymes = [] if existante else [x for x in self.chercher("boxes", boite.contenu)["elements"]
                                          if _norme(x["titre"]) == _norme(boite.contenu)]
        plan = dict(boite=boite.id, nom=boite.contenu, format=f"{g['lignes']} × {g['colonnes']}", lignes=g["lignes"],
                    colonnes=g["colonnes"], code=code, tubes=tubes, deja=deja, occupees=occupees,
                    labguru=existante["id"] if existante else None,
                    lien=self.lien("boxes", existante) if existante else "", homonyme=homonymes[0]["lien"] if homonymes else "")
        plan["empreinte"] = hashlib.sha256(json.dumps(plan, sort_keys=True, default=str).encode()).hexdigest()
        return plan

    def _echantillon_commun(self):
        """Labguru rattache chaque tube à une fiche de ses collections : une seule sert à tous ceux de Cryothèque."""
        r = self.reglages()
        connu = r.get("fiche")
        if isinstance(connu, list) and len(connu) == 2 and connu[0] == r.get("serveur"):
            try:
                if _nom(_objet(self._demander(f"materials/{int(connu[1])}"))) == FICHE_COMMUNE:
                    return int(connu[1])
            except (Erreur, ValueError, TypeError) as e:
                if isinstance(e, Erreur) and e.code != "INTROUVABLE":
                    raise
        # Le filtre des consommables de CLÉ ne trouve jamais rien (vérifié le 23/12/2026) : on parcourt la liste.
        for x in self.lister("materials")[0]:
            if _nom(x) == FICHE_COMMUNE:
                self._garder(dict(r, fiche=[r.get("serveur"), x["id"]]))
                return x["id"]
        cree = _objet(self._demander("materials", corps=dict(
            name=FICHE_COMMUNE, produce_by="Cryothèque",
            description="Fiche commune des tubes envoyés par Cryothèque. Le nom de chaque tube est sur le tube.")))
        self._garder(dict(r, fiche=[r.get("serveur"), self._confirme(cree)]))
        return cree["id"]

    @staticmethod
    def _confirme(cree):
        if not cree.get("id"):
            raise Erreur("LABGURU_INJOIGNABLE", "Labguru n'a pas confirmé l'envoi. Relancez : ce qui est déjà envoyé ne sera pas doublé.")
        return cree["id"]

    def envoyer(self, p):
        """Crée la boîte puis ses tubes. Une relance complète la même boîte ; rien n'est déplacé ni remplacé."""
        plan = self.preparer_envoi(p)
        if plan["empreinte"] != p.get("empreinte"):
            raise Erreur("SOURCE_MODIFIEE", "La boîte a changé depuis l'aperçu. Vérifiez-le de nouveau.")
        if plan["labguru"] and not plan["tubes"]:
            return dict(plan, ecrit=False, envoyes=0)
        fiche = self._echantillon_commun() if plan["tubes"] else None
        ident, lien = plan["labguru"], plan["lien"]
        if not ident:
            cree = _objet(self._demander("boxes", corps=dict(name=plan["nom"], rows=plan["lignes"], cols=plan["colonnes"],
                                                             barcode=plan["code"], shared=True)))
            ident = self._confirme(cree)
            lien = self.lien("boxes", cree)

        def un(t):
            quantite = _QUANTITE.fullmatch(t["quantite"] or "")
            genre, unite = _UNITES.get(quantite[2].replace("μ", "µ").replace("u", "µ").lower(), (None, None)) if quantite else (None, None)
            mesure = {genre: quantite[1].replace(",", "."), f"{genre}_unit_id": unite} if genre else {}
            details = [f"Cryothèque {t['id']}", t["type"], "" if genre else t["quantite"], t["notes"]]
            return t["id"], self._confirme(_objet(self._demander("stocks", corps=dict(
                name=t["nom"], storage_id=ident, storage_type="System::Storage::Box", location_in_box=t["rang"],
                stockable_type="Catalog::Material", stockable_id=fiche,
                description=" · ".join(x for x in details if x), **mesure))))
        envoyes, panne = {}, None
        with ThreadPoolExecutor(4) as fils:
            for tache in [fils.submit(un, t) for t in plan["tubes"]]:
                try:
                    tube, numero = tache.result()
                    envoyes[tube] = f"{self.reglages().get('serveur', '')}/storage/stocks/{numero}"
                except Erreur as e:
                    panne = panne or e
        if panne:
            raise Erreur(panne.code, "L'envoi s'est arrêté en route. Relancez : ce qui est déjà envoyé ne sera pas doublé.",
                         [f"{len(envoyes)} / {len(plan['tubes'])}", panne.message, *(panne.details or [])])
        return dict(plan, ecrit=True, labguru=ident, lien=lien, envoyes=len(envoyes), liens=envoyes)

    def transmettre(self, p):
        """Aperçu puis envoi avec son empreinte, pour un assistant ou un script."""
        if p.get("appliquer") is not True:
            plan = self.preparer_envoi(p)
            return dict(plan, ecrit=False, apercu=plan["empreinte"], instruction=(
                "Rien n'a été envoyé. Montrez cet aperçu à la personne ; pour créer la boîte dans Labguru, rappeler avec "
                "appliquer=true et cet apercu. Cryothèque ne peut pas l'effacer ensuite."))
        return self.envoyer(dict(p, empreinte=p.get("apercu")))

    # --- Importer une boîte

    def lire_boite(self, ident):
        """Nom d'une boîte Labguru et ses tubes, prêts pour l'import (« importer_donnees »)."""
        ident = _numero(ident)
        boite = _objet(self._demander(f"boxes/{ident}"))
        stocks = next((boite[c] for c in ("stocks", "items", "tubes") if isinstance(boite.get(c), list)), None)
        if stocks is None:
            raise Erreur("FICHIERS_INVALIDES", "Labguru ne donne pas le contenu de cette boîte.")
        nom = _nom(boite) or f"Labguru {ident}"
        cotes = [str(boite.get(c) or "") for c in ("rows", "cols")]
        format_ = "x".join(cotes) if all(re.fullmatch(r"\d+", c) and 1 <= int(c) <= 26 for c in cotes) else ""
        lignes = []
        for s in map(_objet, stocks):
            objet = _objet(s.get("stockable")) if isinstance(s.get("stockable"), dict) else {}
            notes = [_texte(s.get(c)) for c in ("description", "lot", "barcode")]
            lignes.append(dict(
                nom=_nom(s) or _nom(objet) or f"Stock {s.get('id')}", boite=nom, format_boite=format_,
                position=position(s, boite), quantite=_quantite(s),
                notes=" · ".join(x for x in (_nom(objet) if _nom(objet) != _nom(s) else "", *notes) if x),
                lien_cle=self.lien("stocks", s) if s.get("url") else self.lien("boxes", dict(id=ident))))
        if not lignes:
            raise Erreur("FICHIERS_INVALIDES", "Cette boîte Labguru est vide.")
        return nom, lignes

    def parametres_import(self, ident, appareil=""):
        """Paramètres de l'action « importer_donnees », pour un assistant ou un script."""
        nom, lignes = self.lire_boite(ident)
        return dict(mode="ajouter", nom=f"Labguru - {nom}", lignes=lignes, boite="", appareil=appareil or "",
                    creer_boites=True)

    def noter(self, p):
        """Aperçu, puis ajout avec son empreinte : la même règle que pour toute écriture de Cryothèque."""
        if p.get("appliquer") is not True:
            plan = self.preparer(p)
            return dict(plan, ecrit=False, apercu=plan["empreinte"], instruction=(
                "Rien n'a été envoyé. Montrez ce tableau à la personne ; pour l'ajouter à l'expérience, rappeler avec "
                "appliquer=true et cet apercu. Labguru ne permet pas à Cryothèque de l'effacer ensuite."))
        return self.ecrire(dict(p, empreinte=p.get("apercu")))

    def extraire_boite(self, p):
        """Contenu d'une boîte Labguru, sous forme de tableau pour la page d'import (aperçu puis confirmation)."""
        nom, lignes = self.lire_boite(p.get("boite"))
        sortie = io.StringIO()
        ecrire = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
        ecrire.writerow(["Nom", "Boîte", "Format de boîte", "Position", "Quantité", "Notes", "Lien Labguru"])   # reconnus par l'import
        ecrire.writerows(l.values() for l in lignes)
        propre = re.sub(r"[^\w .-]+", "_", nom).strip(" .")[:60] or str(p.get("boite"))
        return dict(nom=f"Labguru - {propre}.csv", tubes=len(lignes),
                    contenu=base64.b64encode(("\ufeff" + sortie.getvalue()).encode("utf-8")).decode())

    # --- Demandes de la page

    def agir(self, demande):
        if self.raison:
            raise Erreur("USAGE", "Labguru se règle sur l'ordinateur qui fait tourner Cryothèque.")
        action = demande.get("action")
        if action == "relier":
            acces = dict(serveur=adresse_serveur(demande.get("serveur")), jeton=str(demande.get("jeton") or "").strip())
            if not re.fullmatch(r"[\x21-\x7e]{8,4000}", acces["jeton"]):
                raise Erreur("USAGE", "Collez le jeton d'accès de votre profil Labguru.")
            self._demander("experiments", dict(page=1, meta="true"), acces=acces)
            self._garder(acces)
            return self.etat()
        if action == "oublier":
            self._garder({k: v for k, v in self.reglages().items() if k != "jeton"})
            self.listes = {}
            return self.etat()
        if action == "actualiser":
            self.listes = {}
            return self.etat()
        if action == "experiences":
            return self.chercher("experiments", demande.get("cherche"))
        if action == "boites":
            return self.chercher("boxes", demande.get("cherche"))
        if action == "preparer":
            return self.preparer(demande)
        if action == "ecrire":
            return self.ecrire(demande)
        if action == "preparer_boite":
            return self.preparer_envoi(demande)
        if action == "envoyer_boite":
            return self.envoyer(demande)
        if action == "extraire_boite":
            return self.extraire_boite(demande)
        raise Erreur("USAGE", "Action Labguru inconnue.")


def _recents(elements):
    return sorted((x for x in elements if x.get("id") is not None),
                  key=lambda x: (str(x.get("created_at") or ""), str(x["id"]).zfill(12)), reverse=True)


def _numero(valeur):
    if not re.fullmatch(r"\d{1,12}", str(valeur or "")):
        raise Erreur("USAGE", "Choisissez un élément de la liste Labguru.")
    return int(valeur)


def _entier(valeur):
    try:
        return int(float(valeur))
    except (TypeError, ValueError):
        return None


def _texte(valeur):
    """Texte court, sans balises : les descriptions de Labguru sont du HTML."""
    if isinstance(valeur, (dict, list)) or valeur is None:
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(valeur))).split())[:300]


def _quantite(s):
    for cle in ("volume_to_display", "weight_to_display", "volume", "weight", "concentration_to_display"):
        texte = _texte(s.get(cle))
        if texte and re.search(r"\d", texte):
            return texte
    return ""


def position(stock, boite):
    """« B4 » : donnée telle quelle, ou calculée depuis le rang dans la grille (de gauche à droite, puis en bas)."""
    brut = next((str(stock[c]).strip() for c in ("location_in_box", "position", "location") if stock.get(c)), "")
    if re.fullmatch(r"[A-Za-z]{1,2}\s?\d{1,2}", brut):
        return brut.replace(" ", "").upper()
    try:
        rang, lignes, colonnes = int(float(brut)), int(boite.get("rows") or 0), int(boite.get("cols") or 0)
    except ValueError:
        return ""
    if not (lignes and colonnes and 1 <= rang <= lignes * colonnes and lignes <= 26):
        return ""
    return f"{chr(65 + (rang - 1) // colonnes)}{(rang - 1) % colonnes + 1}"
