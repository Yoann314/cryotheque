"""Tournée : le téléphone emporte une copie de l'inventaire là où il n'y a pas de réseau, et rapporte ses mouvements.

Au départ, l'ordinateur prépare les trois classeurs. Le téléphone y fait tourner le même programme et note chaque
action (Journal). Au retour, l'ordinateur les refait dans l'ordre sur l'inventaire du jour (rejouer) : en une seule
écriture, après un aperçu où la personne voit ce qui a changé entre-temps.
Le chiffrement du trajet se fait dans les deux navigateurs (interface/tournee.js), avec la clé gardée ici.
"""
import base64
import copy
import io
import json
import re
import secrets
import zipfile
from datetime import datetime
from pathlib import Path

from . import lecture_rapide, metier, mise_a_jour, stockage
from .erreurs import Erreur

FICHIER = "tournees.json"
ADRESSE = re.sub(r"https://github\.com/([^/]+)/([^/]+)/.*", lambda m: f"https://{m[1].lower()}.github.io/{m[2]}/tournee/",
                 mise_a_jour.DEPOT)
# Ce qui remplace l'inventaire entier ne se refait pas sur un inventaire qui a vécu entre-temps.
INTERDITES = {"annuler", "retablir", "recevoir_tournee", "recevoir_labguru", "importer_donnees", "restaurer_historique",
              "synchroniser", "traiter_mouvements", "traiter_revue_annuelle"}
MAX_MOUVEMENTS = 2000
ENTETE = "CRYOTOURNEE1 "


# --- Le fichier qui voyage : une ligne d'en-tête puis du base64, qui survit à un mail ou à un copier-coller

def emballer(fiche, contenu=b""):
    """La version non chiffrée. L'interface chiffre la même charge : la fiche en JSON, un saut de ligne, le contenu."""
    charge = base64.b64encode(json.dumps(fiche, ensure_ascii=False).encode() + b"\n" + contenu).decode()
    return "\n".join(["Cryotheque", ENTETE + json.dumps({"id": fiche["id"]}),
                      *(charge[i:i + 76] for i in range(0, len(charge), 76))]) + "\n"


def deballer(texte):
    lignes = [l.strip() for l in str(texte).splitlines()]
    debut = next((n for n, l in enumerate(lignes) if l.startswith(ENTETE)), None)
    try:
        if json.loads(lignes[debut][len(ENTETE):]).get("iv"):
            raise Erreur("USAGE", "Ce fichier est chiffré : ouvrez-le dans Cryothèque, page Téléphone.")
        fiche, _, contenu = base64.b64decode("".join(lignes[debut + 1:]), validate=True).partition(b"\n")
        return json.loads(fiche), contenu
    except (TypeError, ValueError, AttributeError):
        raise Erreur("FICHIERS_INVALIDES", "Ce fichier n'est pas un retour de tournée.") from None


# --- Le carnet des tournées, avec l'inventaire : toute l'équipe peut recevoir ce qu'une personne a préparé

def _chemin(dossier):
    return Path(dossier) / "historique" / FICHIER


def _lire(dossier):
    try:
        lu = json.loads(_chemin(dossier).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lu = {}
    lu = lu if isinstance(lu, dict) else {}
    return dict(cle=lu.get("cle") if isinstance(lu.get("cle"), str) else "",
                tournees=lu["tournees"] if isinstance(lu.get("tournees"), dict) else {})


def _garder(dossier, carnet):
    chemin = _chemin(dossier)
    chemin.parent.mkdir(exist_ok=True)
    provisoire = chemin.with_name(f".{FICHIER}.{secrets.token_hex(4)}.tmp")
    provisoire.write_text(json.dumps(carnet, ensure_ascii=False, indent=1), encoding="utf-8")
    stockage.remplacer(provisoire, chemin)


def etat(dossier):
    carnet = _lire(dossier)
    if not carnet["cle"]:       # une clé par inventaire : un téléphone ne la scanne qu'une fois
        carnet["cle"] = secrets.token_urlsafe(32)
        _garder(dossier, carnet)
    return dict(adresse=ADRESSE, cle=carnet["cle"], tournees=sorted(
        (dict(id=i, prepare=t.get("prepare", ""), recus=len(t.get("recus", [])), dernier=t.get("dernier", ""), auteur=t.get("auteur", ""))
         for i, t in carnet["tournees"].items()), key=lambda t: t["prepare"], reverse=True)[:10])


def _archive(fichiers):
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, octets in fichiers:
            z.writestr(nom, octets)
    return sortie.getvalue()


def preparer(dossier):
    """Les trois classeurs, relus sans écriture en cours, et le numéro de la tournée."""
    stockage.exiger_aucune_transaction(dossier)
    inv = lecture_rapide.consulter(dossier)[1].apres
    ident = f"{datetime.now():%Y%m%d}-{secrets.token_hex(4)}"
    maintenant = datetime.now().astimezone().isoformat(timespec="seconds")
    classeurs = [(p.name, p.read_bytes()) for p in sorted(Path(dossier).glob("*.xlsx")) if not p.name.startswith(("~$", "."))]
    fiche = dict(id=ident, inventaire=inv.id, nom=inv.nom or "Cryothèque", prepare=maintenant)
    contenu = _archive(classeurs)
    etat(dossier)
    carnet = _lire(dossier)
    carnet["tournees"][ident] = dict(prepare=maintenant, recus=[], ids={})
    _garder(dossier, carnet)
    return dict(fiche, contenu=base64.b64encode(contenu).decode())


# --- Sur le téléphone : noter ce qui se fait

def _photo(inv):
    p = metier.photo(inv)
    return {"tubes": p["tubes"], "boites": p["boites"]}


def _place(photo, ident):
    """Où est l'objet : [boîte, position] pour un tube, l'adresse pour une boîte."""
    t = photo["tubes"].get(ident)
    return [t["boite"], t["position"]] if t else (photo["boites"].get(ident) or {}).get("adresse")


def _simple(valeur):
    return json.loads(json.dumps(valeur, ensure_ascii=False, default=str))


class Journal:
    """Les actions faites depuis le départ ; « annuler » retire la dernière, elle ne partira pas."""

    def __init__(self, dossier, actions=()):
        self.dossier, self.actions, self.retirees, self._photo = dossier, list(actions), [], None

    def photo(self):
        """L'état présent ; gardé d'une action à l'autre, car personne d'autre n'écrit dans cette copie."""
        if self._photo is None:
            self._photo = _photo(lecture_rapide.consulter(self.dossier)[1].apres)
        return self._photo

    def noter(self, demande, avant, auteur=""):
        action, self._photo = demande.get("action"), None
        if action == "annuler":
            if self.actions:
                self.retirees.append(self.actions.pop())
            return
        if action == "retablir":
            if self.retirees:
                self.actions.append(self.retirees.pop())
            return
        apres = self.photo()
        touches, crees = {}, []
        for genre in ("boites", "tubes"):
            for i, x in apres[genre].items():
                y = avant[genre].get(i)
                if y is None:
                    crees.append(i)
                elif y is not x and y != x:
                    # L'adresse d'un tube suit celle de sa boîte : ce n'est pas lui qui a bougé.
                    champs = {k: y.get(k) for k in x if y.get(k) != x[k] and not (genre == "tubes" and k == "adresse")}
                    if champs:
                        touches[i] = champs
            nom = "nom" if genre == "tubes" else "contenu"
            touches.update({i: {nom: y[nom]} for i, y in avant[genre].items() if i not in apres[genre]})
        places = {i: _place(apres, i) for i in [*crees, *touches] if _place(apres, i) and _place(apres, i) != _place(avant, i)}
        uid = demande.get("client_operation_id") or secrets.token_hex(8)
        if any(a["uid"] == uid for a in self.actions):
            return      # la même demande, renvoyée par la page
        vus = {*touches, *crees}
        noms = {i: (apres["tubes"].get(i) or avant["tubes"].get(i) or {}).get("nom")
                or (apres["boites"].get(i) or avant["boites"].get(i) or {}).get("contenu") for i in list(vus)[:20]}
        self.retirees.clear()
        self.actions.append(_simple(dict(
            uid=uid, quand=datetime.now().astimezone().isoformat(timespec="seconds"), auteur=auteur,
            action=action, parametres=demande.get("parametres") or {}, avant=touches, crees=crees, places=places, noms=noms,
            effets=[e for e in metier.differences(dict(avant, tags=[]), dict(apres, tags=[])) if e["objet"] in vus][:200])))


def reprendre(dossier):
    """Tout ce qu'il faut pour rouvrir la tournée telle quelle, si le téléphone recharge la page."""
    racine = Path(dossier)
    return _archive((p.relative_to(racine).as_posix(), p.read_bytes()) for p in sorted(racine.rglob("*"))
                    if p.is_file() and "sauvegardes" not in p.parts and "temporaire" not in p.parts and not p.name.startswith("~$"))


# --- Au retour : refaire les mouvements sur l'inventaire du jour

def _traduire(valeur, ids):
    """Un tube créé au congélateur reçoit ici un autre numéro : les mouvements suivants le suivent."""
    if isinstance(valeur, dict):
        return {ids.get(k, k): _traduire(v, ids) for k, v in valeur.items()}
    if isinstance(valeur, list):
        return [_traduire(v, ids) for v in valeur]
    if isinstance(valeur, str):
        tete, deux_points, suite = valeur.partition(":")
        return ids.get(valeur) or (ids[tete] + deux_points + suite if tete in ids else valeur)
    return valeur


def _cite(valeur, ids):
    if isinstance(valeur, dict):
        return any(_cite(k, ids) or _cite(v, ids) for k, v in valeur.items())
    if isinstance(valeur, list):
        return any(_cite(v, ids) for v in valeur)
    return isinstance(valeur, str) and valeur.partition(":")[0] in ids


def _verifier(dossier, p):
    retour = p.get("retour")
    if not isinstance(retour, dict) or not isinstance(retour.get("mouvements"), list) or not isinstance(retour.get("id"), str):
        raise Erreur("FICHIERS_INVALIDES", "Ce fichier n'est pas un retour de tournée.")
    connue = _lire(dossier)["tournees"].get(retour["id"])
    if connue is None:
        raise Erreur("INTROUVABLE", "Cette tournée n'a pas été préparée depuis cet inventaire.")
    if len(retour["mouvements"]) > MAX_MOUVEMENTS:
        raise Erreur("FICHIERS_INVALIDES", "Ce retour contient trop de mouvements.")
    for m in retour["mouvements"]:
        if not isinstance(m, dict) or not all(isinstance(m.get(c), t) for c, t in (
                ("uid", str), ("action", str), ("parametres", dict), ("avant", dict), ("crees", list), ("effets", list))):
            raise Erreur("FICHIERS_INVALIDES", "Ce fichier n'est pas un retour de tournée.")
    return retour, connue


def rejouer(ctx, dossier, p):
    """Refait les mouvements retenus. Sans « garder » : tous, sauf ceux déjà reçus et ceux à décider."""
    from . import api
    retour, connue = _verifier(dossier, p)
    recus, garder = set(connue.get("recus", [])), p.get("garder")
    garder = set(garder) if isinstance(garder, list) else None
    crees_la_bas = {i for m in retour["mouvements"] for i in m["crees"]}
    impossibles, ailleurs = {}, {}

    def passe(c):
        """Une passe complète ; rend le rapport, ou le premier mouvement impossible."""
        ids, rapport, avant = dict(connue.get("ids", {})), [], _photo(c.inv)
        for m in retour["mouvements"]:
            uid, etat_, raison, ecarts = m["uid"], "fait", "", []
            if uid in recus:
                etat_ = "deja"
            elif uid in impossibles:
                etat_, raison = "impossible", impossibles[uid]
            elif m["action"] in INTERDITES:
                etat_, raison = "impossible", "Cette action ne se rapporte pas d'une tournée."
            elif _cite(m["parametres"], crees_la_bas - set(ids)):
                etat_, raison = "impossible", "Ce mouvement dépend d'un autre, qui n'est pas repris."
            else:
                for i, champs in m["avant"].items():
                    actuel = avant["tubes"].get(ids.get(i, i)) or avant["boites"].get(ids.get(i, i))
                    if actuel is None:
                        etat_, raison = "conflit", "Cet objet n'existe plus dans l'inventaire."
                        continue
                    differe = {k: (_traduire(v, ids), _simple(actuel.get(k))) for k, v in champs.items()}
                    ecarts += [dict(objet=ids.get(i, i), champ=k, attendu=a, actuel=b) for k, (a, b) in differe.items() if a != b]
                if ecarts and etat_ == "fait":
                    etat_, raison = "conflit", "Changé entre-temps sur l'ordinateur."
                if uid in ailleurs and etat_ == "fait":
                    etat_, raison, ecarts = "conflit", "Cette place a été prise entre-temps sur l'ordinateur.", ailleurs[uid]
            retenu = etat_ in ("fait", "conflit") and (uid in garder if garder is not None else etat_ == "fait")
            if retenu:
                try:
                    api._operation(m["action"], _traduire(m["parametres"], ids), dossier=dossier)(c)
                except Erreur as e:
                    impossibles[uid] = e.message
                    return None
                apres = _photo(c.inv)
                nouveaux = [i for genre in ("boites", "tubes") for i in apres[genre] if i not in avant[genre]]
                ids.update(zip(m["crees"], nouveaux))
                if uid not in ailleurs:     # le tube est là où la personne l'a posé, pas à la première place libre d'ici
                    voulues = {ids.get(i, i): _traduire(p, ids) for i, p in (m.get("places") or {}).items()}
                    differe = [dict(objet=i, champ="place", attendu=p, actuel=_simple(_place(apres, i)))
                               for i, p in voulues.items() if _simple(_place(apres, i)) != p]
                    if differe:
                        ailleurs[uid] = differe
                        return None
                avant = apres
            rapport.append(dict(uid=uid, quand=m.get("quand", ""), auteur=m.get("auteur", ""), action=m["action"], noms=m.get("noms") or {},
                                effets=m["effets"], etat=etat_, raison=raison, ecarts=ecarts[:20], retenu=retenu))
        return dict(rapport=rapport, ids=ids)

    # Répétition sur une copie : un mouvement refusé en route ne doit rien laisser dans l'inventaire.
    while True:
        essai = copy.copy(ctx)
        for nom, valeur in vars(ctx).items():
            if nom == "inv":
                essai.inv = copy.deepcopy(valeur)
            elif isinstance(valeur, (list, dict, set)):
                setattr(essai, nom, copy.copy(valeur))
        if passe(essai) is not None:
            break
    fait = passe(ctx)
    return dict(fait, id=retour["id"], auteur=retour.get("auteur", ""), uids=[x["uid"] for x in fait["rapport"] if x["retenu"]])


def signature(p, auteur):
    """Qui a fait les mouvements, puis qui les a reçus : l'historique garde les deux."""
    retour = p.get("retour")
    nom = " ".join(str((retour if isinstance(retour, dict) else {}).get("auteur") or "").split())
    if not nom or nom == auteur or len(nom) > 60 or not nom.isprintable() or nom.startswith(("=", "+", "-", "@")):
        return auteur
    return f"{nom} / {auteur}"


def noter_recue(dossier, resultat):
    """Après l'écriture : ces mouvements ne seront pas refaits, même si le téléphone renvoie tout."""
    carnet = _lire(dossier)
    t = carnet["tournees"].setdefault(resultat["id"], dict(prepare="", recus=[], ids={}))
    t.update(recus=sorted(set(t.get("recus", [])) | set(resultat["uids"])), ids=resultat["ids"], auteur=resultat["auteur"],
             dernier=datetime.now().astimezone().isoformat(timespec="seconds"))
    _garder(dossier, carnet)


def agir(dossier, demande):
    if demande.get("action") == "etat":
        return etat(dossier)
    if demande.get("action") == "preparer":
        return preparer(dossier)
    raise Erreur("USAGE", "Action de tournée inconnue.")
