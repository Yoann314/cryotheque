"""Audit du 29/12/2026 : ce qu'un copier-coller, un nom rare ou une demande malformée ne doit plus pouvoir casser."""
import io
import json
import os
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import IllegalCharacterError

from modeles.generateur import ecrivain
from programme import (api, application, fenetre_mac, fichiers, labguru, lecture, mcp, mouvements, placement, pont_labguru, saisie,
                       scan_rack, stockage, voisins)
from programme.erreurs import Erreur

from .test_audit_securite import ServeurLocal
from .test_socle import Base


class Textes(Base):
    def agir(self, action, **p):
        return api.agir(self.d, dict(action=action, appliquer=True, parametres=p), "Bob")["resultat"]

    def relu(self):
        """Comme au prochain lancement : l'inventaire se rouvre et se relit en entier."""
        return stockage.avec_reprise(self.d, "Bob", lambda: application.consulter(self.d))[1].apres

    def test_un_caractere_invisible_ne_rend_pas_l_inventaire_illisible(self):
        inv = self.relu()
        boite, tube, appareil = inv.boites[0].id, inv.tubes[0].id, inv.appareils[0].id
        self.agir("modifier", boite=boite, contenu="ARN\uffff foie\x0bsouris", remarques="a\x00b\ud800c")
        self.agir("modifier_tube", tube=tube, nom="S\ufffe1")
        self.agir("modifier_appareil", appareil=appareil, piece="Salle\ufffe 3")
        inv = self.relu()
        self.assertEqual((inv.boite(boite).contenu, inv.boite(boite).remarques), ("ARN foie souris", "abc"))
        self.assertEqual(next(t for t in inv.tubes if t.id == tube).nom, "S1")
        self.assertEqual(inv.appareils[0].piece, "Salle 3")

    def test_un_classeur_illisible_ne_part_jamais_sur_le_disque(self):
        for texte in ("a\ufffeb", "a\uffffb"):
            wb = Workbook()
            wb.active["A1"] = texte
            with self.assertRaises(IllegalCharacterError):
                ecrivain.enregistrer(wb, io.BytesIO())

    def test_un_texte_plus_long_qu_une_case_est_refuse_avant_d_ecrire(self):
        inv = self.relu()
        boite, tube = inv.boites[0], inv.tubes[0]
        for action, p in (("modifier", dict(boite=boite.id, remarques="A" * 33_000)),
                          ("modifier_tube", dict(tube=tube.id, nom="A" * 33_000)),
                          ("modifier_tube", dict(tube=tube.id, nom="🧊" * 16_500)),
                          ("modifier_tube", dict(tube=tube.id, champs={"Séquence": "A" * 33_000})),
                          ("modifier_tube", dict(tube=tube.id, champs={"Lot": "A" * 17_000, "Séquence": "C" * 17_000}))):
            with self.subTest(action=action, p=list(p)), self.assertRaisesRegex(Erreur, "trop long"):
                self.agir(action, **p)
        self.agir("modifier_tube", tube=tube.id, champs={"Séquence": "ACGT" * 7_000})      # une longue séquence passe
        inv = self.relu()
        self.assertEqual(inv.boites[0].remarques, boite.remarques)
        self.assertEqual(next(t for t in inv.tubes if t.id == tube.id).champs["sequence"], "ACGT" * 7_000)

    def test_une_variable_inconnue_est_refusee_au_lieu_de_se_perdre(self):
        """« id » remplaçait l'identifiant du tube ; « Lot 2 » était annoncé écrit, puis avait disparu."""
        tube = self.relu().tubes[0].id
        for cle in ("id", "nom", "Lot 2", "_x"):
            with self.subTest(cle=cle), self.assertRaisesRegex(Erreur, "Variable inconnue"):
                self.agir("modifier_tube", tube=tube, champs={cle: "valeur"})
        self.agir("modifier_tube", tube=tube, champs={"Séquence": "ACGT", "personnel_dessus": "x"})
        champs = next(t for t in self.relu().tubes if t.id == tube).champs
        self.assertEqual((champs["sequence"], champs["personnel_dessus"]), ("ACGT", "x"))

    def test_un_champ_tape_dans_excel_ne_prend_pas_une_colonne_existante(self):
        chemin = lecture.chemins(self.d)["configuration"]
        wb = load_workbook(chemin)
        ws = lecture.feuille(wb, "types_echantillons")
        titres, ligne = {c.value: c.column for c in ws[1]}, ws.max_row + 1
        ws.cell(ligne, titres["Type d'échantillon"], self.relu().tubes[0].type_echantillon)
        ws.cell(ligne, titres["Champ"], "Notes")
        wb.save(chemin)
        cles = [c["cle"] for ty in self.relu().types for c in ty["champs"] if c["libelle"] == "Notes"]
        self.assertEqual(cles, ["champ_notes"])

    def test_un_nom_que_le_disque_refuse_ne_bloque_pas_l_inventaire(self):
        """Un emoji plus récent que le système : macOS refuse le fichier, et l'écriture restait coincée pour toujours."""
        appareil = self.relu().appareils[0].id
        for nom in ("Froid \U0001fbff", "Froid \u0378", "Froid \U0010ffff"):
            self.agir("modifier_appareil", appareil=appareil, nom=nom, piece=nom)
            inv = self.relu()
            self.assertEqual((inv.appareils[0].nom, inv.appareils[0].piece), (nom, nom))
        self.assertEqual(fichiers.nettoyer("Salle 3 – 🧊 样品 é", "x"), "Salle 3 – 🧊 样品 é")

    def test_les_fichiers_recus_sont_nettoyes_et_lus_dans_tous_les_codages(self):
        for codage in ("utf-8-sig", "cp1252", "utf-16"):
            contenu = "Contenu;Tags\r\nARN été;Alice\r\n".encode(codage)
            with self.subTest(codage=codage):
                self.assertEqual(mouvements.lire_import("a.csv", contenu)[0]["contenu"], "ARN été")
                self.assertEqual(placement.lire_fichier("a.csv", contenu)[1][0], "ARN été")
        classeur, sortie = Workbook(), io.BytesIO()
        classeur.active.append(["A1", "FB0001"])
        classeur.save(sortie)
        self.assertEqual(scan_rack.lire("rack.xlsx", sortie.getvalue())[0][:2], ("A1", "FB0001"))

    def test_nettoyer_ne_touche_a_rien_d_autre(self):
        demande = {"a": ["ligne\nsuivante\tet tab", "é 样品 🧊 \u200b", 3, None, True], "b": {"c": 1.5}}
        self.assertIs(saisie.propre(demande), demande)


class Demandes(ServeurLocal):
    def test_une_demande_malformee_recoit_toujours_une_reponse(self):
        entetes = {"X-Cryotheque": self.serveur.jeton}
        for corps in (b"[]", b"3", b"null", b'"x"', b"[" * 100_000, b'{"action":"modifier","parametres":[1]}',
                      b'{"action":"modifier","parametres":{"stock_min":NaN}}'):
            for chemin in ("/api/action", "/api/calcul", "/api/apercu", "/api/labguru", "/api/telephone"):
                with self.subTest(corps=corps[:30], chemin=chemin):
                    self.assertEqual(self.demander("POST", chemin, entetes, corps)[0], 400)
        for corps in (b'{"action":"\\ud800"}', b'{"action":"modifier","parametres":{"boite":"\\ud800"}}'):
            self.assertEqual(self.demander("POST", "/api/action", entetes, corps)[0], 409)

    def test_un_export_au_nom_chinois_se_telecharge(self):
        entetes = {"X-Cryotheque": self.serveur.jeton}
        boite = application.consulter(self.d)[1].apres.boites[0].id
        api.agir(self.d, dict(action="modifier", appliquer=True, parametres=dict(boite=boite, contenu="样品 냉동")), "Bob")
        statut, recus, _ = self.demander("GET", f"/api/export?format=csv&boite={boite}", entetes)
        self.assertEqual(statut, 200)
        self.assertIn("%E6%A0%B7%E5%93%81_%EB%83%89%EB%8F%99", recus["Content-Disposition"])
        recus["Content-Disposition"].encode("ascii")

    def test_un_autre_compte_de_l_ordinateur_ne_recoit_pas_le_jeton(self):
        boite = application.consulter(self.d)[1].apres.boites[0].id
        for chemin in ("/", f"/api/plan-boite-a4?id={boite}"):
            with mock.patch.object(voisins, "etranger", return_value=True):
                statut, _, corps = self.demander("GET", chemin, {}, b"")
            self.assertEqual(statut, 403)
            self.assertNotIn(self.serveur.jeton.encode(), corps)
            self.assertEqual(self.demander("GET", chemin, {}, b"")[0], 200)


class Assistants(unittest.TestCase):
    def dialogue(self, *lignes):
        """Ce que le branchement MCP répond, ligne par ligne, avec une sortie qui n'accepte que l'UTF-8 correct."""
        sortie = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.object(mcp.sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"".join(l + b"\n" for l in lignes)))), \
                mock.patch.object(mcp.sys, "stdout", sortie):
            mcp._boucle("dossier-fictif", "test", {"mode": "legacy", "initialise": True})
        sortie.seek(0)
        return [json.loads(l) for l in sortie.read().splitlines()]

    def test_une_demande_malformee_n_arrete_pas_le_branchement(self):
        isole = b'{"jsonrpc":"2.0","id":2,"method":"x\\ud800"}'
        reponses = self.dialogue(b"[" * 200_000, b"\xff\xfe", b"[]", isole, b'{"jsonrpc":"2.0","id":3,"method":"ping"}')
        self.assertEqual([-32700, -32700, -32600, -32601], [r["error"]["code"] for r in reponses[:4]])
        self.assertEqual(3, reponses[4]["id"])
        self.assertIn("result", reponses[4])

    def test_une_place_impossible_venue_de_labguru(self):
        for valeur in ("inf", "1e999", "nan", [], None, "trois"):
            self.assertIsNone(pont_labguru._entier(valeur))
            self.assertEqual("", labguru.position({"position": valeur}, dict(rows=9, cols=9)))
        self.assertEqual("", labguru.position({"position": "3"}, dict(rows=[9], cols=9)))
        self.assertEqual("B2", labguru.position({"position": "11"}, dict(rows=9, cols=9)))

    def test_la_fenetre_du_mac_n_ouvre_dehors_que_le_web_et_le_courrier(self):
        with mock.patch.object(fenetre_mac, "classe") as classe:
            for adresse in ("file:///Applications/Calculator.app", "smb://ailleurs/partage", "ssh://x", "javascript:alert(1)", ""):
                fenetre_mac.Application._dehors(lambda _m, a=adresse: a.partition(":")[0])
            classe.assert_not_called()
            fenetre_mac.Application._dehors(lambda _m: "https")
            classe.assert_called_once()


class Voisins(unittest.TestCase):
    """Les tables du système, telles qu'il les donne ; un vrai second compte ne s'essaie pas dans une suite de tests."""

    def test_linux(self):
        table = Path(self.id() + ".txt")
        self.addCleanup(table.unlink)
        table.write_text("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
                         "   0: 0100007F:223D 0100007F:C001 01 00000000:00000000 00:00000000 00000000  1000        0 1 1\n"
                         "   1: 0100007F:C001 0100007F:223D 01 00000000:00000000 00:00000000 00000000  1002        0 2 1\n")
        self.assertEqual(voisins._proprietaire_linux(0xC001, 0x223D, table), 1002)
        self.assertIsNone(voisins._proprietaire_linux(0xC002, 0x223D, table))

    def test_windows(self):
        port = lambda p: (p & 0xFF) << 8 | p >> 8
        lignes = [(5, 1, port(8765), 1, port(49153), 400), (5, 1, port(49153), 1, port(8765), 812)]
        table = struct.pack("<I", 2) + b"".join(struct.pack("<6I", *l) for l in lignes)
        self.assertEqual(voisins._programme_windows(49153, 8765, table), 812)
        with mock.patch.object(voisins, "_seance", side_effect=lambda p: {812: 2, os.getpid(): 1}.get(p)):
            self.assertTrue(voisins._autre_seance(812))
            self.assertFalse(voisins._autre_seance(None))
        with mock.patch.object(voisins, "_seance", side_effect=lambda p: {812: 0, os.getpid(): 1}.get(p)):
            self.assertFalse(voisins._autre_seance(812))        # un service de l'ordinateur

    @unittest.skipUnless(hasattr(os, "getuid"), "comptes Unix")
    def test_mac(self):
        moi = os.getuid()
        ici, navigateur, page = (49153, 8765), (8765, 49153), (49153, 8765)

        def systeme(comptes, connexions):
            return SimpleNamespace(comptes=lambda: comptes, connexions=lambda p: connexions.get(p, ()))
        essayer = lambda *a: voisins._venu_d_ailleurs_mac(49153, 8765, systeme(*a))
        autre = 700_000 if moi != 700_000 else 700_001
        self.assertFalse(essayer({1: 0, 2: moi}, {2: [ici]}))                          # seul sur l'ordinateur
        self.assertFalse(essayer({1: 0, 2: moi, 3: moi, 4: autre}, {2: [ici], 3: [navigateur]}))
        self.assertTrue(essayer({1: 0, 2: moi, 3: moi, 4: autre}, {2: [page]}))
        self.assertFalse(essayer({1: 0, 2: moi, 4: autre}, {}))                        # recherche muette : on accepte

    def test_une_panne_n_empeche_jamais_d_ouvrir_la_page(self):
        self.assertFalse(voisins.etranger(SimpleNamespace(client_address=("127.0.0.1", 1), server=None)))
