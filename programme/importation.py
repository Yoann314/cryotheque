"""Import tabulaire et archives Cryothèque (§ 16.1).

Le lecteur ne dépend pas du logiciel qui a produit le tableau : il travaille avec
des en-têtes et une correspondance choisie par l'utilisateur. Aucune source de
Cryobox Labeler n'est lue ici ; ses exports sont traités comme des tableurs.
"""

import csv
import hashlib
import io
import json
import re
import tempfile
import zipfile
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from modeles.generateur.schema import ONGLETS
from modeles.generateur.texte_securise import lire_csv

from . import classeur_rapide, classeur_recu, gabarits, lecture, metier, saisie
from .classeur_recu import COLONNES_MAX, LIGNES_MAX
from .erreurs import Erreur
from .lecture import normaliser, texte

TAILLE_MAX = 25_000_000

CHAMPS = {
    "id": ("id", "tube id", "sample id", "identifiant", "identifiant du tube"),
    "nom": ("nom", "name", "tube", "tube name", "nom du tube", "sample", "sample name",
            "echantillon", "nom echantillon", "sample identifier"),
    "type_echantillon": ("type", "sample type", "type echantillon", "type d echantillon"),
    "type_tube": ("tube type", "type de tube", "type tube"),
    "boite": ("boite", "box", "box name", "box id", "id boite", "id de boite", "boite id",
              "nom de boite", "nom boite", "container"),
    "contenu_boite": ("contenu boite", "box contents", "box label", "contenu de la boite", "box content"),
    "format_boite": ("format boite", "format de boite", "box format", "box size", "box dimensions"),
    "adresse": ("adresse", "address", "location", "emplacement", "box address", "adresse boite"),
    "position": ("position", "pos", "well", "puits", "tube position"),
    "appareil": ("appareil", "equipment", "freezer", "congelateur", "instrument"),
    "rack": ("rack", "rack id", "rack name", "rack position", "etagere", "position du rack"),
    "tags": ("tags", "tag", "labels", "etiquettes"),
    "notes": ("notes", "note", "comment", "comments", "commentaires", "remarques"),
    "date_congelation": ("date congelation", "congele le", "freezing date", "frozen on", "date frozen"),
    "bouchon": ("bouchon", "cap", "cap color", "couleur bouchon"),
    "quantite": ("quantite", "quantity", "remaining quantity", "volume restant"),
    "risque": ("risque", "hazard", "biosafety risk", "risque biologique"),
    "cycles": ("cycles", "freeze thaw cycles", "cycles congelation"),
    "precieux": ("precieux", "precious", "critical sample"),
    "statut": ("statut", "status", "etat", "state"),
    "provenance": ("provenance", "source", "origin"),
    "lien": ("lien", "link", "url"),
    "lien_b414": ("lien b414", "b414 link", "b414 url", "url b414"),
    "lien_cle": ("lien cle", "lien labguru", "lien cle labguru", "cle link", "cle labguru link",
                 "labguru link", "cle url", "labguru url"),
    "issu_de": ("issu de", "parent tube", "parent id", "derived from"),
    "code": ("code barres", "code barre", "code", "barcode", "2d barcode", "tube barcode", "code 2d", "datamatrix"),
}


_JOUR_MOIS = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)")


def _empreinte(contenu):
    return hashlib.sha256(contenu).hexdigest()


def _empreinte_fichiers(fichiers):
    h = hashlib.sha256()
    for nom, contenu in sorted(fichiers, key=lambda x: str(x[0])):
        h.update(str(nom).encode("utf-8"))
        h.update(b"\0")
        h.update(contenu)
    return h.hexdigest()


def _tableau(nom, contenu, nom_feuille=None):
    extension = str(nom or "").lower().rsplit(".", 1)[-1]
    if len(contenu) > TAILLE_MAX:
        raise Erreur("FICHIERS_INVALIDES", "Le fichier d'import dépasse 25 Mo.")
    feuilles = []
    feuille_lue = ""
    try:
        if extension == "csv":
            brut = classeur_recu.texte_recu(contenu)
            try:
                separateur = csv.Sniffer().sniff(brut[:8192], delimiters=";,\t|").delimiter
            except csv.Error:
                separateur = ";" if brut.count(";") > brut.count(",") else ","
            lignes = [[lire_csv(v) for v in ligne] for ligne in csv.reader(io.StringIO(brut), delimiter=separateur)]
        elif extension in ("xlsx", "xlsm"):
            classeur = classeur_recu.ouvrir(contenu, data_only=False)
            feuilles = list(classeur.sheetnames)
            if nom_feuille and nom_feuille not in feuilles:
                classeur.close()
                raise Erreur("FICHIERS_INVALIDES", f"Feuille « {nom_feuille} » introuvable dans le classeur.")
            feuille = classeur[nom_feuille] if nom_feuille else classeur.active
            lignes = []
            for ligne in classeur_recu.lignes(feuille):
                for cellule in ligne:
                    if cellule.data_type == "f":
                        classeur.close()
                        raise Erreur("FICHIERS_INVALIDES", f"Formule à vérifier dans « {feuille.title} » "
                                     f"en {cellule.coordinate}. Remplacez-la par une valeur avant l’import.")
                lignes.append([c.value for c in ligne])
            largeur = max(map(len, lignes), default=0)
            lignes = [ligne + [None] * (largeur - len(ligne)) for ligne in lignes]
            feuille_lue = feuille.title
            classeur.close()
        else:
            raise Erreur("FICHIERS_INVALIDES", "Choisissez un fichier .xlsx, .xlsm ou .csv.")
    except Erreur:
        raise
    except Exception as e:
        raise Erreur("FICHIERS_INVALIDES", f"Le tableur est illisible : {e}")
    lignes = [[v.date().isoformat() if isinstance(v, datetime) else
               v.isoformat() if isinstance(v, date) else saisie.propre(texte(v)) for v in ligne] for ligne in lignes]
    lignes = [l for l in lignes if any(x.strip() for x in l)]
    if not lignes:
        raise Erreur("FICHIERS_INVALIDES", "Le tableau ne contient aucune donnée.")
    if len(lignes) > LIGNES_MAX + 1 or max(map(len, lignes), default=0) > COLONNES_MAX:
        raise Erreur("FICHIERS_INVALIDES", "Le tableau dépasse 20 000 lignes ou 100 colonnes.")

    entetes = lignes[0]
    connus = {normaliser(a) for synonymes in CHAMPS.values() for a in synonymes}
    reconnaissables = sum(normaliser(x) in connus for x in entetes)
    if reconnaissables:
        donnees = lignes[1:]
        colonnes = [dict(index=i, nom=(x or f"Colonne {i + 1}")) for i, x in enumerate(entetes)]
    else:
        largeur = max(map(len, lignes), default=1)
        colonnes = [dict(index=i, nom=f"Colonne {i + 1}") for i in range(largeur)]
        donnees = lignes
    correspondance = {}
    for champ, synonymes in CHAMPS.items():
        variantes = {normaliser(x) for x in synonymes}
        index = next((i for i, c in enumerate(colonnes) if normaliser(c["nom"]) in variantes), None)
        if index is not None:
            correspondance[champ] = index
    if len(colonnes) == 1 and "nom" not in correspondance:
        correspondance["nom"] = 0
    return dict(colonnes=colonnes, lignes=donnees, correspondance=correspondance,
                feuille=feuille_lue, feuilles=feuilles)


def _archive(nom, contenu):
    if len(contenu) > TAILLE_MAX:
        raise Erreur("FICHIERS_INVALIDES", "L'archive d'import dépasse 25 Mo.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(contenu))
    except Exception as e:
        raise Erreur("FICHIERS_INVALIDES", f"L'archive ne peut pas être ouverte : {e}")
    fichiers = []
    total = 0
    for info in archive.infolist():
        if info.is_dir() or not _utile(info.filename):
            continue
        total += info.file_size
        if total > TAILLE_MAX:
            archive.close()
            raise Erreur("FICHIERS_INVALIDES", "Le contenu décompressé de l'archive dépasse 25 Mo.")
        try:
            fichiers.append((info.filename, archive.read(info)))
        except Exception as e:
            archive.close()
            raise Erreur("FICHIERS_INVALIDES", f"Un classeur de l'archive ne peut pas être lu : {e}")
    archive.close()
    return _archive_fichiers(fichiers)


def _utile(nom):
    """Classeurs de l'inventaire, à toute profondeur, sans l'historique ni les fichiers cachés."""
    morceaux = str(nom).replace("\\", "/").split("/")
    return (len(morceaux) <= 5 and morceaux[-1].lower().endswith(".xlsx")
            and all(m and m != ".." and ":" not in m and not m.startswith((".", "~$")) for m in morceaux)
            and "historique" not in morceaux and "__MACOSX" not in morceaux)


def classeurs_du_dossier(dossier):
    """Chemins relatifs des classeurs d'un inventaire rangé sur ce disque."""
    dossier = Path(dossier)
    noms = [p.relative_to(dossier).as_posix() for motif in ("*.xlsx", "*/*.xlsx") for p in dossier.glob(motif)
            if p.is_file() and not p.is_symlink()]
    return [n for n in noms if _utile(n)]


def _disposer(fichiers, dossier):
    """Écrit un dossier à un classeur par appareil tel qu'il a été fourni. Renvoie son dossier du logiciel, ou None
    si c'est un inventaire d'avant, aux plans réunis."""
    noms = {normaliser(NOMS[1]) for NOMS in lecture.NOMS_FICHIERS.values()}
    for nom, octets in fichiers:
        if normaliser(PurePosixPath(nom).name) in noms:
            try:
                if classeur_rapide.lignes_d_un_onglet(octets, ONGLETS["fichiers"]) is None:
                    return None
            except Exception:
                return None
            for autre, contenu in fichiers:
                cible = dossier / autre
                cible.parent.mkdir(parents=True, exist_ok=True)
                cible.write_bytes(contenu)
            return (dossier / nom).parent
    return None


def _archive_fichiers(fichiers):
    fichiers = [(str(n).replace("\\", "/"), o) for n, o in fichiers if _utile(n)]
    if sum(len(o) for _n, o in fichiers) > TAILLE_MAX:
        raise Erreur("FICHIERS_INVALIDES", "Le contenu décompressé de l'archive dépasse 25 Mo.")
    for _nom, octets in fichiers:
        try:
            classeur_recu.verifier_taille(octets)
        except zipfile.BadZipFile as e:
            raise Erreur("FICHIERS_INVALIDES", f"Le tableur est illisible : {e}") from e
    if sum(normaliser(PurePosixPath(n).name) in {normaliser(x[1]) for x in lecture.NOMS_FICHIERS.values()}
           for n, _o in fichiers) > 1:
        raise Erreur("FICHIERS_INVALIDES", "Plusieurs classeurs « Détails.xlsx » ont été fournis.")
    with tempfile.TemporaryDirectory(prefix="cryo-import-") as temp:
        dossier = _disposer(fichiers, Path(temp)) or _disposer_ancien(fichiers, Path(temp))
        return lire_dossier(dossier)


def _disposer_ancien(fichiers, dossier):
    attendus = {normaliser(n): (role, n) for langue in ("fr", "en")
                for role, n in zip(lecture.ROLES, lecture.NOMS_FICHIERS[langue])}
    for i, anciens in lecture.NOMS_ANCIENS.items():
        for n in anciens:
            attendus.setdefault(normaliser(n), (lecture.ROLES[i], n))
    trouves = {}
    for chemin, octets in fichiers:
        role_couple = attendus.get(normaliser(PurePosixPath(chemin).name))
        if role_couple:
            role, canonique = role_couple
            if role in trouves:
                raise Erreur("FICHIERS_INVALIDES", f"Plusieurs classeurs « {canonique} » ont été fournis.")
            trouves[role] = (canonique, octets)
    if set(trouves) != set(lecture.ROLES):
        raise Erreur("FICHIERS_INVALIDES", "Fournissez tout le dossier de l'inventaire : les dossiers des pièces, "
                     "Détails.xlsx et Configuration.xlsx.")
    for canonique, octets in trouves.values():
        (dossier / canonique).write_bytes(octets)
    return dossier


def lire_dossier(dossier):
    from .numerotation import convertir_source
    from .rapprochement import rapprocher
    lot = lecture.lire(dossier)
    rapprochement = rapprocher(lot)
    if rapprochement.conflits:
        raise Erreur("CONFLIT", "Résolvez les conflits dans l’archive avant de l’importer.",
                     rapprochement.conflits)
    lot.inv = rapprochement.apres
    convertir_source(lot)
    return lot


def lire_fichiers(nom, fichiers):
    """Lit un dossier Cryothèque envoyé par navigateur sous forme de liste de fichiers."""
    if not isinstance(fichiers, list) or not fichiers:
        raise Erreur("FICHIERS_INVALIDES", "Le dossier sélectionné est vide.")
    contenus = []
    total = 0
    for fichier in fichiers:
        if not isinstance(fichier, dict) or not fichier.get("nom") or not isinstance(fichier.get("contenu"), bytes):
            raise Erreur("FICHIERS_INVALIDES", "Un fichier du dossier transmis est invalide.")
        total += len(fichier["contenu"])
        if total > TAILLE_MAX:
            raise Erreur("FICHIERS_INVALIDES", "Le dossier d'import dépasse 25 Mo.")
        contenus.append((str(fichier["nom"]), fichier["contenu"]))
    lot = _archive_fichiers(contenus)
    return dict(type="archive", source_hash=_empreinte_fichiers(contenus), nom=lot.inv.nom,
                appareils=len(lot.inv.appareils), boites=len(lot.inv.boites), tubes=len(lot.inv.tubes))


def lire(nom, contenu, feuille=None):
    """Retourne les colonnes/lignes et leur correspondance proposée, ou décrit une archive."""
    extension = str(nom or "").lower().rsplit(".", 1)[-1]
    if extension == "zip":
        lot = _archive(nom, contenu)
        return dict(type="archive", source_hash=_empreinte(contenu), nom=lot.inv.nom,
                    appareils=len(lot.inv.appareils), boites=len(lot.inv.boites), tubes=len(lot.inv.tubes))
    tableau = _tableau(nom, contenu, feuille)
    return dict(type="tableau", source_hash=_empreinte(contenu), **tableau)


def _valeur_ligne(ligne, correspondance, champ):
    indice = correspondance.get(champ)
    if indice is None:
        return ""
    try:
        return texte(ligne[int(indice)]).strip()
    except (IndexError, TypeError, ValueError):
        return ""


def canoniser(lignes, correspondance):
    """Applique une correspondance de colonnes à une grille ou à des lignes brutes."""
    if not isinstance(lignes, list) or not isinstance(correspondance, dict):
        raise Erreur("FICHIERS_INVALIDES", "La grille ou la correspondance des colonnes est invalide.")
    if len(lignes) > LIGNES_MAX:
        raise Erreur("FICHIERS_INVALIDES", "L'import dépasse 20 000 lignes.")
    return [{champ: _valeur_ligne(ligne, correspondance, champ) for champ in CHAMPS}
            for ligne in lignes if isinstance(ligne, (list, tuple))]


def _bool(v):
    return normaliser(v) in {"oui", "yes", "true", "vrai", "1", "x"}


def _mois_en_premier(valeurs):
    """Dates à l'américaine (12/25/2026) : décidé pour toute la colonne. Ligne par ligne, 03/04/2026 et
    12/25/2026 seraient lus dans deux sens différents."""
    paires = [(int(m[1]), int(m[2])) for m in (_JOUR_MOIS.match(texte(v).strip()) for v in valeurs) if m]
    return any(b > 12 for _, b in paires) and not any(a > 12 for a, _ in paires)


def _date(v, mois_en_premier=False):
    valeur = texte(v).strip()
    if not valeur:
        return ""
    jour_mois = _JOUR_MOIS.match(valeur)
    try:
        if jour_mois:
            a, b, annee = map(int, jour_mois.groups())
            return (date(annee, a, b) if mois_en_premier else date(annee, b, a)).isoformat()
        return datetime.strptime(valeur[:10], "%Y-%m-%d").date().isoformat()
    except ValueError:
        pass
    raise Erreur("USAGE", f"Date de congélation invalide : « {valeur} » (utilisez JJ/MM/AAAA ou AAAA-MM-JJ).")


def _trouver_boite(inv, ref):
    ref = texte(ref).strip()
    if not ref:
        return None
    try:
        return metier.trouver_boite(inv, ref)
    except Erreur:
        pass
    n = normaliser(ref)
    trouvees = [b for b in inv.boites if normaliser(b.contenu) == n]
    if len(trouvees) == 1:
        return trouvees[0]
    if len(trouvees) > 1:
        raise Erreur("INTROUVABLE", f"Plusieurs boîtes portent le contenu « {ref} » : indiquez leur adresse.")
    return None


def _destination(inv, ligne):
    adresse = texte(ligne.get("adresse")).strip()
    position = texte(ligne.get("position")).strip()
    if adresse and ":" in adresse:
        adresse, sep, pos = adresse.rpartition(":")
        if sep and not position:
            position = pos
    return adresse, position


def _premiere_place_rack(inv, rack_ref, appareil):
    choix = [r for r in inv.racks
             if (normaliser(r.id) == normaliser(rack_ref) or normaliser(r.nom) == normaliser(rack_ref)
                 or str(r.position) == str(rack_ref).strip())
             and (not appareil or r.appareil == metier.trouver_appareil(inv, appareil).id)]
    if len(choix) != 1:
        raise Erreur("INTROUVABLE", f"Rack « {rack_ref} » introuvable ou ambigu ; précisez l'appareil.")
    rack = choix[0]
    libres = metier.places_libres(inv, rack.appareil)
    place = next((cle for _, cle in libres if cle[0] == rack.etage and cle[1] == rack.position), None)
    if place is None:
        raise Erreur("PLACE_OCCUPEE", f"Aucune place libre dans le rack « {rack_ref} ».")
    return metier.adresse_de(inv, rack.appareil, place)


def _ajouter_ligne(ctx, inv, ligne, p, num, boites_creees, mois_en_premier=False):
    nom = texte(ligne.get("nom")).strip()
    ref = texte(ligne.get("boite")).strip() or texte(p.get("boite")).strip()
    adresse, position = _destination(inv, ligne)
    appareil = texte(ligne.get("appareil")).strip() or texte(p.get("appareil")).strip()
    rack = texte(ligne.get("rack")).strip()
    contenu = texte(ligne.get("contenu_boite")).strip() or ref
    if not nom and not contenu:
        return dict(etat="ignore", ligne=num, motif="ligne vide ou sans nom de tube/boîte")

    boite = None
    boite_creee = False
    if adresse:
        boite = _trouver_boite(inv, adresse)
    boite_ref = _trouver_boite(inv, ref) if ref else None
    boite_contenu = _trouver_boite(inv, contenu) if contenu and not boite else None
    if boite and boite_ref and boite.id != boite_ref.id:
        raise Erreur("USAGE", "Le nom de boîte et l'adresse désignent deux boîtes différentes.")
    if boite and boite_contenu and boite.id != boite_contenu.id:
        raise Erreur("USAGE", "L'étiquette de boîte et l'adresse désignent deux boîtes différentes.")
    if boite and ref and not boite_ref and normaliser(ref) != normaliser(boite.contenu):
        raise Erreur("USAGE", f"À l'adresse {metier.adresse(inv, boite)}, la boîte s'appelle « {boite.contenu} », pas « {ref} ».")
    if boite and texte(ligne.get("contenu_boite")).strip() and normaliser(contenu) != normaliser(boite.contenu):
        raise Erreur("USAGE", f"À l'adresse {metier.adresse(inv, boite)}, l'étiquette diffère de « {contenu} ».")
    if not boite and boite_ref:
        boite = boite_ref
    if not boite and boite_contenu:
        boite = boite_contenu
        if adresse and normaliser(metier.adresse(inv, boite)) != normaliser(adresse):
            raise Erreur("USAGE", f"La boîte « {boite.contenu} » existe à {metier.adresse(inv, boite)}, pas à {adresse}.")
    if not boite and ref and not contenu:
        contenu = ref

    if not boite and contenu:
        cle = normaliser(adresse or (f"{appareil}::{contenu}" if appareil else contenu))
        ident_cree = boites_creees.get(cle)
        boite = next((b for b in inv.boites if b.id == ident_cree), None) if ident_cree else None
        nouvelle = False
        if not boite and p.get("creer_boites", True):
            ou = (adresse or _premiere_place_rack(inv, rack, appareil) if rack else
                  adresse or (f"premiere-libre:{appareil}" if appareil else "premiere-libre"))
            taille = re.fullmatch(r"\s*(\d{1,2})\s*[x×*]\s*(\d{1,2})\s*", texte(ligne.get("format_boite")).lower())
            if texte(ligne.get("format_boite")).strip() and not taille:
                raise Erreur("USAGE", "Écrivez le format de la boîte en lignes × colonnes, par exemple 9x9.")
            gabarit = gabarits.gabarit_sur_mesure(inv, dict(lignes=int(taille[1]), colonnes=int(taille[2]))) if taille else None
            boite = metier.ranger(inv, contenu, ou, [x.strip() for x in texte(ligne.get("tags")).split(",") if x.strip()],
                                 ctx.ids_pris(), risque=texte(ligne.get("risque")) or "aucun",
                                 gabarit=gabarit)
            nouvelle = True
        if boite and nouvelle:
            boite_creee = True
            ctx.ajouts_a_verifier.append(dict(
                gravite="info", fichier="Import", onglet="", cellule=str(num), objet=boite.id,
                probleme=(f"Boîte créée à l'emplacement {metier.adresse(inv, boite)}." if adresse else
                          f"Boîte créée à la première place libre ({metier.adresse(inv, boite)})."),
                valeur=contenu, proposition="Confirmer l'étiquette et l'emplacement", detecte_le=date.today()))
        if boite and cle not in boites_creees:
            boites_creees[cle] = boite.id
        if not boite:
            raise Erreur("INTROUVABLE", f"Boîte « {ref or contenu} » introuvable ; activez la création des boîtes manquantes.")
    if not boite:
        raise Erreur("USAGE", "La ligne doit indiquer une boîte ou une adresse, ou choisir une boîte/appareil cible.")

    ident = texte(ligne.get("id")).strip()
    if ident and any(normaliser(t.id) == normaliser(ident) for t in inv.tubes):
        return dict(etat="ignore", ligne=num, motif=f"ID déjà présent : {ident}")
    if ident and any(normaliser(b.id) == normaliser(ident) for b in inv.boites):
        raise Erreur("USAGE", f"L'ID « {ident} » est déjà utilisé par une boîte.")
    if nom and position:
        try:
            cle = metier.lire_position(inv, boite, position)
            deja = metier.tube_en(inv, boite.id, cle)
            if deja and normaliser(deja.nom) == normaliser(nom):
                return dict(etat="ignore", ligne=num, motif="tube déjà présent à cette position")
        except Erreur:
            pass
    if not nom:
        return dict(etat="cree" if boite_creee else "ignore", ligne=num, objet=boite.id, nom=boite.contenu,
                    adresse=metier.adresse(inv, boite), type_objet="boite",
                    motif="boîte déjà présente" if not boite_creee else "")

    tags = [x.strip() for x in texte(ligne.get("tags")).split(",") if x.strip()]
    type_tube = texte(ligne.get("type_tube")).strip() or None
    type_echantillon = texte(ligne.get("type_echantillon")).strip()
    detaillee_avant = boite.detaillee
    tags_avant = len(inv.tags)
    tubes = metier.ajouter_tubes(inv, boite.id, [nom], position or None, type_echantillon, tags,
                                texte(ligne.get("notes")), type_tube)
    tube = tubes[0]
    if ident:
        tube.id = ident
    try:
        metier.modifier_tube(inv, tube.id,
                             statut=(lecture.cle_valeur("statut_tube", ligne.get("statut"), "present")
                                     if ligne.get("statut") else None),
                             congele=_date(ligne.get("date_congelation"), mois_en_premier) if ligne.get("date_congelation") else None,
                             bouchon=texte(ligne.get("bouchon")) if ligne.get("bouchon") else None,
                             quantite=texte(ligne.get("quantite")) if ligne.get("quantite") else None,
                             risque=texte(ligne.get("risque")) if ligne.get("risque") else None,
                             cycles=ligne.get("cycles") if ligne.get("cycles") not in (None, "") else None,
                             precieux=_bool(ligne.get("precieux")) if ligne.get("precieux") else None,
                             issu_de=texte(ligne.get("issu_de")) if ligne.get("issu_de") else None,
                             lien_b414=texte(ligne.get("lien_b414")) if ligne.get("lien_b414") else None,
                             lien_cle=texte(ligne.get("lien_cle")) if ligne.get("lien_cle") else None,
                             code=texte(ligne.get("code")) if ligne.get("code") else None)
        tube.provenance = texte(ligne.get("provenance"))
        tube.lien = texte(ligne.get("lien"))
    except Erreur:
        inv.tubes.remove(tube)
        boite.detaillee = detaillee_avant
        del inv.tags[tags_avant:]
        raise
    return dict(etat="cree", ligne=num, objet=tube.id, nom=tube.nom, adresse=inv.adresse_tube(tube), type_objet="tube")


def remplacer(ctx, lot, empreinte_source):
    """L'inventaire lu ailleurs prend la place de celui-ci, qui garde son identité."""
    nouvel = deepcopy(lot.inv)
    nouvel.id = ctx.inv.id
    ctx.inv.__dict__.clear()
    ctx.inv.__dict__.update(nouvel.__dict__)
    ctx.remplacer_corbeille = deepcopy(lot.corbeille)
    ctx.remplacer_mouvements = deepcopy(lot.mouvements)
    ctx.remplacer_a_verifier = deepcopy(lot.a_verifier)
    ctx.remplacer_parametres = deepcopy(lot.parametres)
    ctx.remplacer_tubes = True
    ctx.source_lot = lot
    ctx.signature_details.append(dict(mode="remplacer", empreinte=empreinte_source))
    return dict(mode="remplacer", cree=dict(appareils=len(nouvel.appareils), boites=len(nouvel.boites), tubes=len(nouvel.tubes)),
                ignores=0, erreurs=[], a_verifier=len(lot.a_verifier), inventaire=nouvel.nom)


def appliquer(ctx, parametres):
    """Ajoute des lignes ou remplace l'inventaire par une archive Cryothèque validée."""
    mode = str(parametres.get("mode") or "ajouter")
    nom_fichier = str(parametres.get("nom") or "import.csv")
    contenu = parametres.get("contenu") or b""
    if mode == "remplacer":
        lot = (_archive_fichiers([(f["nom"], f["contenu"]) for f in parametres["fichiers"]])
               if parametres.get("fichiers")
               else _archive(nom_fichier, contenu))
        return remplacer(ctx, lot, _empreinte_fichiers([(f["nom"], f["contenu"]) for f in parametres["fichiers"]])
                         if parametres.get("fichiers") else _empreinte(contenu))

    lignes = parametres.get("lignes")
    if not isinstance(lignes, list):
        brut = _tableau(nom_fichier, contenu)
        lignes = canoniser(brut["lignes"], parametres.get("correspondance") or brut["correspondance"])
    if len(lignes) > LIGNES_MAX:
        raise Erreur("FICHIERS_INVALIDES", "L'import dépasse 20 000 lignes.")
    donnees = [{k: texte(v).strip() if v is not None else "" for k, v in ligne.items()}
               for ligne in lignes if isinstance(ligne, dict)]
    empreinte_donnees = hashlib.sha256(json.dumps(
        [nom_fichier, donnees, parametres.get("boite"), parametres.get("appareil"),
         bool(parametres.get("creer_boites", True))], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    ctx.signature_details.append(dict(mode=mode, empreinte=empreinte_donnees))

    mois_en_premier = _mois_en_premier(ligne.get("date_congelation") for ligne in donnees)
    travail = deepcopy(ctx.inv)
    boites_initiales = len(travail.boites)
    boites_creees = {}
    rapport = []
    for num, ligne in enumerate(donnees, start=2):
        nb_boites, nb_tubes, nb_tags = len(travail.boites), len(travail.tubes), len(travail.tags)
        temporaire = type("ContexteImport", (), {})()
        temporaire.inv = travail
        temporaire.lot = ctx.lot
        temporaire.ajouts_a_verifier = []
        temporaire.ids_pris = ctx.ids_pris
        try:
            resultat = _ajouter_ligne(temporaire, travail, ligne, parametres, num, boites_creees, mois_en_premier)
            ctx.ajouts_a_verifier.extend(temporaire.ajouts_a_verifier)
            rapport.append(resultat)
        except Erreur as e:
            del travail.boites[nb_boites:]
            del travail.tubes[nb_tubes:]
            del travail.tags[nb_tags:]
            for cle, ident_boite in list(boites_creees.items()):
                if ident_boite not in {b.id for b in travail.boites}:
                    boites_creees.pop(cle, None)
            rapport.append(dict(etat="erreur", ligne=num, motif=e.message))

    ctx.inv.__dict__.clear()
    ctx.inv.__dict__.update(travail.__dict__)
    ctx.ajouts_a_verifier.extend(dict(
        gravite="attention", fichier=nom_fichier, onglet="Import", cellule=str(ligne["ligne"]),
        probleme=ligne["motif"], valeur=donnees[ligne["ligne"] - 2].get("nom", ""),
        proposition="Corriger la ligne dans la grille d'import puis relancer")
        for ligne in rapport if ligne["etat"] == "erreur")
    cree = [x for x in rapport if x["etat"] == "cree"]
    return dict(mode=mode, lignes=len(donnees), cree=cree,
                boites_creees=len(travail.boites) - boites_initiales,
                tubes_crees=sum(1 for x in cree if x.get("type_objet") == "tube"),
                ignores=[x for x in rapport if x["etat"] == "ignore"],
                erreurs=[x for x in rapport if x["etat"] == "erreur"],
                a_verifier=len(ctx.ajouts_a_verifier), resultat=rapport)
