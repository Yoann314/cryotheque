"""Défauts trouvés par l'audit du 23/12/2026 : chacun a son essai pour ne pas revenir."""

import http.client
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from openpyxl import Workbook, load_workbook

from programme import (api, application, classeur_recu, copies, importation, lecture, metier, mouvements, placement,
                       serveur, statistiques, stockage)
from programme.erreurs import Erreur

from .test_socle import Base

RACINE = Path(__file__).resolve().parents[1]


def classeur(lignes, dimension=True, etendue=None):
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Liste")
    for ligne in lignes:
        ws.append(ligne)
    tampon, sortie = io.BytesIO(), io.BytesIO()
    wb.save(tampon)
    with zipfile.ZipFile(tampon) as z, zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as w:
        for info in z.infolist():
            octets = z.read(info)
            if info.filename.startswith("xl/worksheets/"):
                octets = re.sub(rb"<dimension[^>]*/>", b"", octets)
                if etendue:
                    octets = octets.replace(b"<sheetData>", b'<dimension ref="%s"/><sheetData>' % etendue, 1)
            w.writestr(info.filename, octets)
    return sortie.getvalue()


class Prets(Base):
    def agir(self, action, **p):
        return api.agir(self.d, dict(action=action, appliquer=True, parametres=p), "Bob")["resultat"]

    def lignes_prets(self, changer):
        """Modifie l'onglet Emprunts comme le ferait quelqu'un dans Excel."""
        chemin = lecture.chemins(self.d)["details"]
        wb = load_workbook(chemin)
        changer(wb["Emprunts"])
        wb.save(chemin)

    def test_une_boite_pretee_laisse_l_inventaire_lisible(self):
        boite = application.consulter(self.d)[1].apres.boites[0]
        pret = self.agir("emprunter", objet=boite.id, emprunteur="Alice")
        etat = api.etat(self.d)
        self.assertEqual([e["objet"] for e in etat["emprunts"]], [boite.id])
        self.assertTrue(etat["boites"][boite.id])
        with self.assertRaises(Erreur):
            self.agir("retirer", objet=boite.id)
        self.agir("rendre_emprunt", emprunt=pret)
        self.assertTrue(application.consulter(self.d)[1].apres.emprunts[0]["rendu_le"])

    def test_une_adresse_tapee_dans_excel_designe_la_boite(self):
        inv = application.consulter(self.d)[1].apres
        boite, autre = inv.boites[0], inv.boites[1]
        pret = self.agir("emprunter", objet=boite.id, emprunteur="Alice")
        adresse = metier.adresse(inv, autre)
        self.lignes_prets(lambda ws: setattr(ws["A2"], "value", adresse))
        e = application.consulter(self.d)[1].apres.emprunts[0]
        self.assertEqual((e["id"], e["objet"]), (pret, autre.id))

    def test_un_objet_disparu_est_signale_et_son_pret_se_clot(self):
        boite = application.consulter(self.d)[1].apres.boites[0]
        pret = self.agir("emprunter", objet=boite.id, emprunteur="Alice")
        self.lignes_prets(lambda ws: setattr(ws["A2"], "value", "BX9999"))
        r = application.consulter(self.d)[1]
        self.assertEqual(r.conflits, [])
        self.assertTrue([a for a in r.avertissements if "BX9999" in a])
        self.assertTrue(api.etat(self.d)["boites"])
        self.agir("rendre_emprunt", emprunt=pret)
        self.assertFalse(metier.emprunt_actif(application.consulter(self.d)[1].apres, "BX9999"))


class Formules(Base):
    def test_un_nom_commencant_par_egal_reste_un_texte(self):
        def renommer(c):
            c.inv.nom = "=1+1"
            app = c.inv.appareils[0]
            app.nom, app.piece = "=2+2", "=3+3"
            c.inv.racks[0].nom = "=4+4"
            c.inv.tags[0].nom, c.inv.tags[0].categorie = "=5+5", c.inv.tags[0].categorie
            c.inv.boites[0].contenu = "=HYPERLINK(\"http://exemple.invalid\")"
        application.executer(self.d, renommer, appliquer=True)
        inv = application.consulter(self.d)[1].apres
        classeurs = {str(c.name): c.read_bytes() for c in lecture.chemins(self.d).values()}
        classeurs["export"] = api.exporter(self.d, "xlsx", {})[1]
        classeurs["statistiques"] = statistiques.en_excel(inv)
        for nom, octets in classeurs.items():
            for ws in load_workbook(io.BytesIO(octets)).worksheets:
                formules = [c.coordinate for ligne in ws.iter_rows() for c in ligne if c.data_type == "f"]
                self.assertEqual(formules, [], f"{nom} · {ws.title}")
        self.assertEqual(inv.appareils[0].nom, "=2+2")

    def test_les_formules_de_l_equipe_sont_gardees(self):
        chemin = lecture.chemins(self.d)["plans"]
        wb = load_workbook(chemin)
        wb.create_sheet("Calculs de l'équipe")["A1"] = "=1+1"
        wb.save(chemin)
        application.executer(self.d, lambda c: setattr(c.inv.appareils[0], "nom", "Autre nom"), appliquer=True)
        self.assertEqual(load_workbook(chemin)["Calculs de l'équipe"]["A1"].data_type, "f")


class Coupures(Base):
    def couper(self):
        """Enregistrement arrêté net après le premier classeur, verrou resté en place."""
        vrai, vus = os.replace, []

        def coupe(source, cible):
            if str(cible).endswith(".xlsx"):
                vus.append(cible)
                if len(vus) == 2:
                    raise OSError("coupure")
            return vrai(source, cible)
        with mock.patch("programme.stockage.os.replace", coupe), self.assertRaises(OSError):
            application.executer(self.d, lambda c: setattr(c.inv, "nom", "Après la coupure"), appliquer=True)
        mort = subprocess.Popen([sys.executable, "-c", ""])
        mort.wait()
        (self.d / stockage.NOM_VERROU).write_text(json.dumps(dict(
            auteur="Alice", poste="ici", heure="tout à l'heure", session="x", machine=stockage._machine(), pid=mort.pid)))

    def test_l_enregistrement_interrompu_s_acheve_seul(self):
        self.couper()
        debut = time.monotonic()
        with self.assertRaises(Erreur) as e:
            stockage.exiger_aucune_transaction(self.d)
        self.assertEqual(e.exception.code, "REPRISE_REQUISE")
        self.assertLess(time.monotonic() - debut, 2, "on n'attend pas un programme mort")
        etat = stockage.avec_reprise(self.d, "Bob", lambda: api.etat(self.d))
        self.assertEqual(etat["nom"], "Après la coupure")
        self.assertFalse((self.d / stockage.NOM_VERROU).exists())
        self.assertFalse(stockage._manifeste(self.d).exists())

    def test_excel_ouvert_suspend_la_reprise(self):
        self.couper()
        (self.d / "~$Détails.xlsx").write_text("")
        with self.assertRaises(Erreur) as e:
            stockage.reprendre(self.d, "Bob")
        self.assertEqual(e.exception.code, "EXCEL_OUVERT")
        self.assertTrue(stockage._manifeste(self.d).exists())

    def test_verrou_d_un_programme_mort_repris_sans_attendre(self):
        self.couper()
        stockage.reparer(self.d)
        self.assertTrue((self.d / stockage.NOM_VERROU).exists())
        api.agir(self.d, dict(action="renommer_inventaire", appliquer=True, parametres={"nom": "Suite"}), "Bob")
        self.assertFalse((self.d / stockage.NOM_VERROU).exists())

    def test_verrou_vivant_ou_d_un_autre_poste_respecte(self):
        ici = dict(age_minutes=0, machine=stockage._machine(), pid=os.getpid())
        self.assertFalse(stockage.verrou_abandonne(ici, 15))
        self.assertFalse(stockage.verrou_abandonne(dict(ici, machine="autre", pid=2 ** 22 + 12345), 15))
        self.assertFalse(stockage.verrou_abandonne(dict(age_minutes=14), 15))
        self.assertTrue(stockage.verrou_abandonne(dict(age_minutes=15), 15))


class Imports(Base):
    LECTEURS = {"import": lambda c: importation._tableau("x.xlsx", c)["lignes"],
                "liste": lambda c: placement.lire_fichier("x.xlsx", c),
                "attente": lambda c: mouvements.lire_import("x.xlsx", c)}

    def test_etendue_absente_ou_demesuree(self):
        for etendue in (None, b"A1:XFD1048576"):
            contenu = classeur([["Nom", "Boîte"], ["a", "b"], ["c"]], etendue=etendue)
            for nom, lire in self.LECTEURS.items():
                with self.subTest(nom, etendue=etendue):
                    self.assertGreaterEqual(len(lire(contenu)), 2)

    def test_fichier_qui_gonfle_ou_tableau_trop_long(self):
        petit = classeur([["Nom"], ["a"]])
        longue = classeur([["Nom"]] + [["a"]] * (classeur_recu.LIGNES_MAX + 5))
        for nom, lire in self.LECTEURS.items():
            with self.subTest(nom):
                with mock.patch.object(classeur_recu, "DECOMPRESSE_MAX", 100), self.assertRaisesRegex(Erreur, "100 Mo"):
                    lire(petit)
                with self.assertRaisesRegex(Erreur, "20 000 lignes"):
                    lire(longue)

    def test_dates_lues_dans_un_seul_sens(self):
        def lues(*valeurs):
            sens = importation._mois_en_premier(valeurs)
            return [importation._date(v, sens) for v in valeurs]
        self.assertEqual(lues("03/04/2026", "12/25/2026"), ["2026-03-04", "2026-12-25"])
        self.assertEqual(lues("03/04/2026", "25/12/2026 10:30"), ["2026-04-03", "2026-12-25"])
        self.assertEqual(lues("3/4/2026", "2026-05-06"), ["2026-04-03", "2026-05-06"])
        with self.assertRaises(Erreur):
            lues("25/12/2026", "12/25/2026")


class Reglages(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "droits propres à Mac et Linux")
    def test_le_dossier_personnel_est_ferme_aux_autres_comptes(self):
        with tempfile.TemporaryDirectory() as maison, mock.patch("pathlib.Path.home", return_value=Path(maison)):
            (Path(maison) / copies.DOSSIER_PERSONNEL).mkdir(mode=0o755)
            self.assertEqual(stat.S_IMODE(copies.dossier_personnel().stat().st_mode), 0o700)

    def test_les_bibliotheques_livrees_sont_fixees(self):
        lignes = [l for l in (RACINE / "outils/dependances.txt").read_text(encoding="utf-8").splitlines()
                  if l and not l.startswith("#")]
        self.assertEqual(lignes.pop(0), "--only-binary :all:", "aucun code d'installation exécuté")
        self.assertTrue(all(re.search(r"==[\d.]+ --hash=sha256:[0-9a-f]{64}$", l) for l in lignes))
        flux = (RACINE / ".github/workflows/publier.yml").read_text(encoding="utf-8")
        self.assertNotIn("pip install openpyxl", flux)
        for ligne in flux.splitlines():    # « : » dans une commande sans guillemets : GitHub refuse tout le fichier
            commande = re.match(r"\s*-? ?run: (?![|>\"'])(.*)", ligne)
            if commande:
                self.assertNotRegex(commande[1], r": |:$", ligne)


class ServeurLocal(Base):
    """Le serveur de l'ordinateur, sans ouvrir de port : une demande passe directement au gestionnaire."""

    def setUp(self):
        super().setUp()
        self.port = None
        with mock.patch.object(serveur.Serveur, "__init__", self.sans_port), \
                mock.patch.object(serveur.Serveur, "server_close", lambda s: None):
            self.serveur = serveur.creer(self.d, "Bob")

    def sans_port(self, adresse, gestionnaire):
        self.gestionnaire = gestionnaire

    def demander(self, methode, chemin, entetes=None, corps=b""):
        recu, envoye = io.BytesIO(), io.BytesIO()
        lignes = [f"{methode} {chemin} HTTP/1.0", "Host: 127.0.0.1:8765", f"Content-Length: {len(corps)}"]
        lignes += [f"{k}: {v}" for k, v in (entetes or {}).items()]
        recu.write("\r\n".join(lignes).encode("latin-1") + b"\r\n\r\n" + corps)
        recu.seek(0)
        g = self.gestionnaire.__new__(self.gestionnaire)
        g.rfile, g.wfile, g.client_address, g.server = recu, envoye, ("127.0.0.1", 1), self.serveur
        g.close_connection = True
        g.handle_one_request()
        tete, _, reste = envoye.getvalue().partition(b"\r\n\r\n")
        lues = tete.decode("latin-1").split("\r\n")
        return int(lues[0].split()[1]), dict(l.split(": ", 1) for l in lues[1:]), reste

    def test_un_autre_site_ne_peut_pas_arreter_le_programme(self):
        self.serveur.vie["derniere"] = 1.0
        self.assertEqual(self.demander("POST", "/api/fermer")[0], 403)
        self.assertEqual(self.demander("POST", "/api/fermer?jeton=essai")[0], 403)
        self.assertIsNone(self.serveur.vie["fermeture"])
        self.assertEqual(self.demander("POST", f"/api/fermer?jeton={self.serveur.jeton}")[0], 204)
        self.assertIsNotNone(self.serveur.vie["fermeture"])
        self.demander("GET", "/app.js")
        self.assertIsNone(self.serveur.vie["fermeture"])

    def test_un_accent_dans_le_jeton_est_refuse_proprement(self):
        statut, _, corps = self.demander("GET", "/api/battement", {"X-Cryotheque": "é"})
        self.assertEqual((statut, json.loads(corps)["erreur"]), (401, "SESSION_EXPIREE"))
        self.assertFalse(serveur.meme_secret("éàü", "abc"))
        self.assertTrue(serveur.meme_secret("abc", "abc"))

    def test_les_fichiers_exportes_portent_aussi_les_protections(self):
        for chemin in ("/api/export?format=csv", "/api/battement", "/app.js"):
            _, entetes, _ = self.demander("GET", chemin, {"X-Cryotheque": self.serveur.jeton})
            self.assertEqual(entetes.get("X-Content-Type-Options"), "nosniff", chemin)
            self.assertEqual(entetes.get("Cross-Origin-Resource-Policy"), "same-origin", chemin)


if __name__ == "__main__":
    unittest.main()
