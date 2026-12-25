"""Code-barres externes : unicité, recherche, import, et fichier d'un lecteur de rack."""

import unittest

from programme import api, scan_rack
from programme.erreurs import Erreur
from .test_socle import Base


class Lecture(unittest.TestCase):
    def lus(self, texte, nom="scan.csv"):
        return scan_rack.lire(nom, texte.encode() if isinstance(texte, str) else texte)

    def test_formats_des_lecteurs(self):
        attendu = [("A01", "0123456789", "lu"), ("A02", "NOTUBE", "vide"), ("A03", "NOREAD", "illisible"), ("B01", "0123456790", "lu")]
        for texte in ("A01,0123456789\nA02,NOTUBE\nA03,NOREAD\nB01,0123456790\n",
                      "TubePosition;TubeID\r\nA01;0123456789\r\nA02;NOTUBE\r\nA03;NOREAD\r\nB01;0123456790\r\n",
                      "Rack ID,RK55\nWell,Barcode,Status\nA01,0123456789,OK\nA02,NOTUBE,\nA03,NOREAD,\nB01,0123456790,OK\n",
                      "0123456789\tA01\nNOTUBE\tA02\nNOREAD\tA03\n0123456790\tB01\n"):
            self.assertEqual(self.lus(texte), attendu, texte)
        self.assertEqual(self.lus("A01,FR1\nB01,FR2\n".encode("utf-16"))[1], ("B01", "FR2", "lu"))

    def test_grille_liste_et_numeros(self):
        self.assertEqual(self.lus(",1,2,3,4\nA,AA1x,,CC1x,\nB,,BB2x,,DD2x\n")[:3],
                         [("A1", "AA1x", "lu"), ("A2", "", "vide"), ("A3", "CC1x", "lu")])
        self.assertEqual(self.lus("FR0001\nFR0002\n"), [("", "FR0001", "lu"), ("", "FR0002", "lu")])
        self.assertEqual(self.lus("1;FR0001\n2;Empty\n"), [("1", "FR0001", "lu"), ("2", "Empty", "vide")])

    def test_grilles_decalees(self):
        """Une case vide en tête, une rangée courte ou absente ne décalent jamais les tubes."""
        def lu(texte):
            return {p: c for p, c, e in scan_rack.lire("s.csv", texte.encode()) if e == "lu"}
        voulu = dict(A1="0000000011", A4="0000000014", B2="0000000022")
        for sep in "\t;,":
            entete = sep.join(["", "1", "2", "3", "4"]) + "\n"
            a, b = sep.join(["0000000011", "", "EMPTY", "0000000014"]), sep.join(["", "0000000022", "", ""])
            self.assertEqual(lu(entete + f"A{sep}{a}\nB{sep}{b}\n"), voulu, sep)
            self.assertEqual(lu(entete + f"A{sep}{a}\nB{sep}{sep}0000000022\n"), voulu, sep)
            self.assertEqual(lu(f"{a}\n{b}\n"), voulu, sep)
            self.assertEqual(lu(entete[1:] + f"{a}\n{b}\n"), voulu, sep)
            self.assertEqual(lu(entete + f"A{sep}{a}\nD{sep}{a}\n")["D4"], "0000000014", sep)
            self.assertEqual(lu(f"{a}\n{sep * 3}\n{b}\n")["C2"], "0000000022", sep)

    def test_excel(self):
        import io
        from openpyxl import Workbook
        wb = Workbook()
        for l in (["Position", "Barcode"], ["A1", 4001], ["A2", 4002]):
            wb.active.append(l)
        s = io.BytesIO()
        wb.save(s)
        self.assertEqual(self.lus(s.getvalue(), "scan.xlsx"), [("A1", "4001", "lu"), ("A2", "4002", "lu")])

    def test_refus(self):
        for texte in ("", "bonjour tout le monde\nil n'y a rien ici", "A1,NOTUBE\nA2,NOTUBE"):
            with self.assertRaises(Erreur, msg=texte):
                self.lus(texte)


class Codes(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def setUp(self):
        super().setUp()
        self.b = self.agir("ranger", contenu="Scan", ou="premiere-libre:FIFI", gabarit="GB01")
        self.b = next(b for b in self.etat().apres.boites if b.contenu == "Scan")
        self.agir("ajouter_tubes", boite=self.b.id, noms="T1\nT2\nT3")
        self.t = [next(t for t in self.etat().apres.tubes if t.nom == n and t.boite == self.b.id).id for n in ("T1", "T2", "T3")]

    def tube(self, ident):
        return next(t for t in self.etat().apres.tubes if t.id == ident)

    def ou(self, ident):
        inv = self.etat().apres
        t = next(t for t in inv.tubes if t.id == ident)
        return t.boite, inv.position_texte(t), t.statut

    def scan(self, texte):
        return api.calcul(self.d, dict(calcul="lire_scan_rack", parametres=dict(boite=self.b.id, texte=texte)))

    def test_code_unique_et_cherche(self):
        self.agir("modifier_tube", tube=self.t[0], code="  FR 0001 ")
        self.assertEqual(self.tube(self.t[0]).code, "FR 0001")            # relu dans Excel
        with self.assertRaises(Erreur):
            self.agir("modifier_tube", tube=self.t[1], code="fr 0001")
        with self.assertRaises(Erreur):
            self.agir("modifier", boite=self.b.id, code="FR 0001")
        self.agir("modifier", boite=self.b.id, code="RACK-9")
        from programme import recherche
        inv = self.etat().apres
        self.assertEqual([t["id"] for t in recherche.chercher(inv, "0001")[1]][:1], [self.t[0]])
        self.assertEqual([b["id"] for b in recherche.chercher(inv, "RACK-9")[0]], [self.b.id])
        self.agir("modifier_tube", tube=self.t[0], code="")
        self.assertEqual(self.tube(self.t[0]).code, "")

    def test_scan_complet(self):
        r = self.scan("A1,C1\nA2,C2\nA3,C3\n")
        self.assertEqual(r["compte"], dict(associe=3))
        self.agir("ranger_scan_rack", boite=self.b.id, lectures=r["lectures"])
        self.assertEqual([self.tube(t).code for t in self.t], ["C1", "C2", "C3"])
        self.assertEqual(self.etat().apres.boite(self.b.id).constat, "conforme")
        # T1 et T2 ont échangé leurs places, T3 a disparu, un inconnu est arrivé ; une place vide hors de la boîte ne gêne pas.
        r = self.scan("A1,C2\nA2,C1\nA3,NOTUBE\nB4,C9\nH12,NOTUBE\n")
        self.assertEqual(r["compte"], dict(deplace=2, nouveau=1, manque=1))
        self.agir("ranger_scan_rack", boite=self.b.id, lectures=r["lectures"])
        self.assertEqual([self.ou(t)[1:] for t in self.t[:2]], [("A2", "present"), ("A1", "present")])
        self.assertEqual(self.ou(self.t[2])[2], "perdu")
        neuf = next(t for t in self.etat().apres.tubes if t.code == "C9")
        self.assertEqual((neuf.nom, self.ou(neuf.id)), ("C9", (self.b.id, "B4", "present")))
        self.assertEqual(self.etat().apres.boite(self.b.id).constat, "ecarts")
        # Le perdu réapparaît, puis un tube arrive d'une autre boîte.
        self.agir("ranger_scan_rack", boite=self.b.id, lectures=[dict(position="A3", code="C3")])
        self.assertEqual(self.ou(self.t[2]), (self.b.id, "A3", "present"))
        autre = next(t for t in self.etat().apres.tubes if t.boite != self.b.id and t.statut == "present")
        self.agir("modifier_tube", tube=autre.id, code="LOIN")
        self.assertEqual(self.scan("A5,LOIN\n")["compte"].get("arrive"), 1)
        self.agir("ranger_scan_rack", boite=self.b.id, lectures=[dict(position="A5", code="LOIN")], manquants="laisser")
        self.assertEqual(self.ou(autre.id), (self.b.id, "A5", "present"))

    def test_inventaire_cree_avant_les_codes(self):
        """La feuille des tubes n'avait pas cette colonne : elle arrive au premier code, sans rien perdre."""
        from openpyxl import load_workbook
        trouve = 0
        for f in self.d.rglob("*.xlsx"):
            if "historique" in f.parts:
                continue
            wb = load_workbook(f)
            for ws in wb.worksheets:
                j = next((c.column for c in ws[1] if c.value in ("Code-barres", "Barcode")), None)
                if j and any(c.value in ("Cycles",) for c in ws[1]):
                    ws.delete_cols(j)
                    wb.save(f)
                    trouve += 1
        self.assertEqual(trouve, 1)
        self.agir("ranger_scan_rack", boite=self.b.id, lectures=[dict(position="A1", code="V1"), dict(position="B7", code="V2")])
        self.assertEqual(self.tube(self.t[0]).code, "V1")
        self.assertEqual(self.tube(self.t[1]).nom, "T2")
        self.assertTrue(any(t.code == "V2" for t in self.etat().apres.tubes))

    def test_douchette_dans_l_ordre(self):
        r = self.scan("D1\nD2\nD3\n")
        self.assertEqual([(l["position"], l["constat"], l["code"]) for l in r["lignes"]],
                         [("A1", "associe", "D1"), ("A2", "associe", "D2"), ("A3", "associe", "D3")])

    def test_illisible_et_erreurs(self):
        r = self.scan("A1,NOREAD\nA2,C2\nA3,C3")
        self.assertEqual(r["compte"], dict(illisible=1, associe=2))
        for texte in ("A1,C1\nA1,C2", "A1,C1\nA2,C1", "Z9,C1"):
            with self.assertRaises(Erreur, msg=texte):
                self.scan(texte)


if __name__ == "__main__":
    unittest.main()
