"""J7 : onglet Mouvements (demandes écrites dans Excel depuis un téléphone) et PDF de consultation."""

import re
import zlib

from openpyxl import load_workbook

from programme import api, application, mouvements, pdf

from .test_configuration import appliquer
from .test_socle import Base


class Consultation(Base):
    def test_pdf_recree_a_chaque_enregistrement(self):
        chemin = self.d / "Plans (consultation).pdf"
        self.assertFalse(chemin.exists())
        appliquer(self, "modifier", boite="BX17", contenu="RB1 bis")
        octets = chemin.read_bytes()
        self.assertTrue(octets.startswith(b"%PDF-1.4"))
        # Table xref juste : chaque position pointe sur son objet.
        xref = int(re.search(rb"startxref\n(\d+)", octets).group(1))
        for i, p in enumerate(re.findall(rb"(\d{10}) 00000 n ", octets[xref:]), start=1):
            self.assertTrue(octets[int(p):].startswith(b"%d 0 obj" % i))
        texte = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", octets, re.S))
        for attendu in ("RB1 bis", "Boîtes de A à Z", "FIFI-2-3-1-4"):
            self.assertIn(pdf._chaine(attendu)[1:-1], texte)
        self.assertIn(b"/Outlines", octets)
        self.assertIn(b"/Subtype /Link", octets)

    def test_texte_coupe_sans_deborder(self):
        lignes = pdf.couper("Anticorps primaires dilués au 1/1000 lot ABCDEFGHIJKLMNOPQRSTUVWXYZ", 7, 40, 9)
        self.assertTrue(all(pdf.largeur(l, 7) <= 40 for l in lignes))
        self.assertEqual(len(pdf.couper("a " * 200, 7, 40, 3)), 3)

from .test_configuration import appliquer
from .test_socle import Base


class Mouvements(Base):
    def ajouter(self, *lignes):
        def f(wb):
            ws = wb["Mouvements"]
            titres = [c.value for c in ws[1]]
            for l in lignes:
                ws.append([l.get(t, "") for t in titres])
        self.excel("Détails.xlsx", f)

    def lignes(self):
        ws = load_workbook(self.d / "Détails.xlsx")["Mouvements"]
        titres = [c.value for c in ws[1]]
        return [dict(zip(titres, l)) for l in ws.iter_rows(min_row=2, values_only=True) if any(l)]

    def test_demande_appliquee_et_notee(self):
        inv = self.etat().apres
        tube = next(t for t in inv.tubes if t.statut == "present")
        self.ajouter({"Action": "sortir", "Objet (adresse ou ID)": inv.adresse_tube(tube), "Demandé par": "Chloé"})
        lot, _ = application.consulter(self.d)
        attente = mouvements.en_attente(lot)
        self.assertEqual(len(attente), 1)
        m = attente[0]
        self.assertEqual(m["action"], "sortir")
        r = appliquer(self, "traiter_mouvements")
        self.assertEqual(r["resultat"][0]["etat"], "applique")
        t = mouvements.trouver_tube(self.etat().apres, m["objet"])
        self.assertEqual(t.statut, "sorti")
        ligne = self.lignes()[0]
        self.assertEqual(ligne["État"], "appliqué")
        self.assertIsNotNone(ligne["Traité le"])
        self.assertEqual(api.etat(self.d)["mouvements"], [])

    def test_refus_motive_sans_rien_casser(self):
        self.ajouter({"Action": "déplacer", "Objet (adresse ou ID)": "BX17", "Destination": "FIFI-99-1-1-1",
                      "Demandé par": "Chloé"},
                     {"Action": "taguer", "Objet (adresse ou ID)": "BX17", "Valeur": "Urgent"},
                     {"Action": "danser", "Objet (adresse ou ID)": "BX17"})
        lot, _ = application.consulter(self.d)
        attente = mouvements.en_attente(lot)
        self.assertEqual(len(attente), 3)
        r = appliquer(self, "traiter_mouvements", refuser={str(attente[2]["ligne"]): "pas compris"})
        etats = [x["etat"] for x in r["resultat"]]
        self.assertEqual(etats, ["refuse", "applique", "refuse"])
        self.assertIn("Urgent", next(b for b in self.etat().apres.boites if b.id == "BX17").tags)
        motifs = [l["Motif"] for l in self.lignes()]
        self.assertTrue(motifs[0])  # adresse inexistante expliquée
        self.assertEqual(motifs[2], "pas compris")

    def test_que_des_refus_ecrit_quand_meme(self):
        self.ajouter({"Action": "épuiser", "Objet (adresse ou ID)": "TU999"})
        lot, _ = application.consulter(self.d)
        derniere = mouvements.en_attente(lot)[-1]["ligne"]
        r = appliquer(self, "traiter_mouvements", appliquer=[derniere])
        self.assertTrue(r["applique"])
        self.assertEqual(self.lignes()[-1]["État"], "refusé")
