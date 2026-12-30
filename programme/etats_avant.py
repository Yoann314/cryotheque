"""Un état d'avant : ce que l'inventaire était juste avant un enregistrement (historique/sauvegardes).

Depuis la 0.6.6, un seul fichier .zip ; avant, un dossier. Les deux se lisent pareil. Le .zip garde aussi la nouvelle
version des classeurs d'appareil (« suite ») : elle répare un classeur abîmé sans qu'il faille en écrire une copie de
plus à chaque enregistrement. Sur le serveur d'un laboratoire, c'est le nombre de fichiers écrits qui coûte.
"""
import io
import json
import os
import re
import shutil
import threading
import uuid
import zipfile
import zlib
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

MANIFESTE = "manifeste.json"
REFERENCE = "reference.json"
SUITE = ".suite/"           # aucune pièce ne peut porter ce nom : fichiers.nettoyer retire le point du début
_connus, _verrou = OrderedDict(), threading.Lock()      # manifestes déjà lus : un état ne change presque jamais


def coder(fichiers, manifeste, suite=()):
    """Octets d'un état : {nom: octets}, son manifeste, et {rôle: octets} de ce que l'enregistrement va écrire."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_STORED) as z:     # les classeurs sont déjà compressés
        for nom, octets in fichiers.items():
            z.writestr(nom, octets, zipfile.ZIP_DEFLATED if nom.endswith(".json") else zipfile.ZIP_STORED)
        for role, octets in dict(suite).items():
            z.writestr(_dans_la_suite(role), octets)
        z.writestr(MANIFESTE, json.dumps(manifeste, ensure_ascii=False), zipfile.ZIP_DEFLATED)
    return tampon.getvalue()


def _dans_la_suite(role):
    return SUITE + role.replace(":", "-") + ".xlsx"


class Etat:
    def __init__(self, chemin):
        self.chemin = Path(chemin)
        self.reuni = self.chemin.suffix == ".zip"
        self.nom = self.chemin.name[:-4] if self.reuni else self.chemin.name
        self._ouvert = None

    @property
    def date(self):
        trouvee = re.match(r"^(\d{4}-\d{2}-\d{2})_(\d{6})_", self.nom)
        try:
            return datetime.strptime("_".join(trouvee.groups()), "%Y-%m-%d_%H%M%S") if trouvee else None
        except ValueError:
            return None

    def existe(self):
        return not self.chemin.is_symlink() and (self.chemin.is_file() if self.reuni else self.chemin.is_dir())

    def _archive(self):
        if self._ouvert is None:
            try:
                self._ouvert = zipfile.ZipFile(io.BytesIO(self.chemin.read_bytes()))
            except zipfile.BadZipFile as e:
                raise ValueError(f"« {self.nom} » est illisible") from e
        return self._ouvert

    def lire(self, nom):
        """Octets d'un fichier de cet état ; FileNotFoundError s'il n'y est pas, ValueError s'il est abîmé."""
        if self.reuni:
            try:
                return self._archive().read(nom)
            except KeyError:
                raise FileNotFoundError(nom) from None
            except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as e:
                raise ValueError(f"« {nom} » est abîmé") from e
        fichier = self.chemin / nom
        if fichier.is_symlink() or self.chemin.resolve() not in fichier.resolve().parents:
            raise ValueError(f"« {nom} » est un lien vers un autre dossier")
        return fichier.read_bytes()

    def contient(self, nom):
        if self.reuni:
            return nom in self._archive().namelist()
        fichier = self.chemin / nom
        return fichier.is_file() and not fichier.is_symlink() and self.chemin.resolve() in fichier.resolve().parents

    def noms(self):
        """Les fichiers de l'état d'avant, sans la suite."""
        if self.reuni:
            return [n for n in self._archive().namelist() if not n.startswith(SUITE)]
        return [p.relative_to(self.chemin).as_posix() for p in self.chemin.rglob("*") if p.is_file() and not p.is_symlink()]

    def manifeste(self):
        """Son manifeste ; None pour un état complet d'avant les manifestes."""
        with _verrou:
            if str(self.chemin) in _connus:
                _connus.move_to_end(str(self.chemin))
                return _connus[str(self.chemin)]
        try:
            lu = json.loads(self._manifeste_seul().decode("utf-8"))
        except FileNotFoundError:
            if self.reuni or not self.chemin.is_dir():
                raise ValueError(f"« {self.nom} » est incomplet") from None
            return None
        if self.reuni:
            self._retenir(lu)
        return lu

    def _manifeste_seul(self):
        """Sans charger les classeurs : le ménage relit des centaines d'états d'affilée."""
        if not self.reuni or self._ouvert is not None:
            return self.lire(MANIFESTE)
        try:
            with zipfile.ZipFile(self.chemin) as z:
                return z.read(MANIFESTE)
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, KeyError) as e:
            raise ValueError(f"« {self.nom} » est illisible") from e

    def _retenir(self, lu):
        with _verrou:
            _connus[str(self.chemin)] = lu
            while len(_connus) > 2000:
                _connus.popitem(last=False)

    def suite(self, role):
        return self.lire(_dans_la_suite(role))

    def completer(self, fichiers, manifeste):
        """Lui rend des classeurs qui n'étaient gardés que par un autre état, d'un seul coup."""
        from . import stockage
        if not self.reuni:
            for nom, octets in fichiers.items():
                stockage._ecrire_dans(self.chemin / nom, octets)
            stockage._remplacer_texte(self.chemin / MANIFESTE, json.dumps(manifeste, ensure_ascii=False, indent=1))
            return
        z = self._archive()
        gardes = {n: z.read(n) for n in z.namelist() if n != MANIFESTE and not n.startswith(SUITE)}
        suite = {r: self.suite(r) for r in manifeste.get("suite") or {}}
        provisoire = self.chemin.with_name(f".{uuid.uuid4().hex}")
        try:
            stockage._ecrire_sur(provisoire, coder({**gardes, **fichiers}, manifeste, suite))
            stockage.remplacer(provisoire, self.chemin)
        finally:
            provisoire.unlink(missing_ok=True)
        self._ouvert = None
        self._retenir(manifeste)

    def supprimer(self):
        if self.reuni:
            self.chemin.unlink()
            with _verrou:
                _connus.pop(str(self.chemin), None)
        else:
            shutil.rmtree(self.chemin)


def racine(dossier):
    return Path(dossier) / "historique" / "sauvegardes"


def noms(dossier):
    """{nom de l'état: Etat}, d'après les seuls noms de fichiers : aucun n'est ouvert."""

    try:
        with os.scandir(racine(dossier)) as entrees:
            trouves = [Etat(racine(dossier) / e.name) for e in entrees if not e.name.startswith(".") and not e.is_symlink()
                       and (e.is_file() if e.name.endswith(".zip") else e.is_dir())]
    except (FileNotFoundError, NotADirectoryError):
        return {}
    return {e.nom: e for e in trouves if e.date}


def oublier(dossier):
    """Relire les manifestes de cet inventaire : un collègue a pu compléter un état."""
    with _verrou:
        for chemin in [c for c in _connus if Path(c).parent == racine(dossier)]:
            _connus.pop(chemin)


def dates(dossier):
    """Les états, du plus ancien au plus récent."""
    return [e for _nom, e in sorted(noms(dossier).items())]
