"""J6 : placement de plusieurs tubes (collage Excel), suggestions, tableur, exports."""

import csv
import io

from openpyxl import load_workbook

from programme import api, export, placement, stockage
from programme.erreurs import Erreur

from .test_configuration import appliquer
from .test_socle import Base

COLLAGE = "Nom\tType\tTags\tCongelé le\tNotes\n" + "\n".join(
    f"MUR-{n:03d}\tTissu animal\tAlice\t{n % 28 + 1:02d}/11/2026\tcohorte 2" for n in range(1, 41))


class Placement(Base):
    def test_quarante_tubes_colles_depuis_excel(self):
        plan = api.calcul(self.d, dict(calcul="plan_placement", parametres=dict(texte=COLLAGE, boite="BX17")))
        self.assertEqual(plan["erreurs"], [])
        self.assertEqual(len(plan["tubes"]), 40)
        self.assertEqual(set(plan["colonnes"]), {"nom", "type_echantillon", "tags", "date_congelation", "notes"})
        avant = self.octets()
        r = appliquer(self, "placer_tubes", texte=COLLAGE, boite="BX17")
        self.assertNotEqual(self.octets(), avant)
        self.assertEqual(len(r["resultat"]), 40)
        inv = self.etat().apres
        crees = [t for t in inv.tubes if t.nom.startswith("MUR-")]
        self.assertEqual(len(crees), 40)
        # Le plan montré avant d'enregistrer est exactement celui qui a été écrit.
        ecrits = {t.nom: api.metier.texte_position(inv, "GB01", t.ligne, t.colonne) for t in crees}
        self.assertEqual(ecrits, {x["nom"]: x["position"] for x in plan["tubes"]})
        t = next(t for t in crees if t.nom == "MUR-001")
        self.assertEqual((t.type_echantillon, t.tags, t.notes), ("Tissu animal", ["Alice"], "cohorte 2"))
        self.assertEqual(t.date_congelation.isoformat(), "2026-11-02")
        self.assertEqual(sum(1 for l in stockage.lire_journal(self.d) if l["champ"] == "nouveau tube"), 40)

    def test_aliquots_et_nouvelle_ligne_par_groupe(self):
        texte = "Sérum A ×3\nSérum B x2\nSérum C"
        plan = placement.planifier(self.etat().apres, placement.tableau(texte), "BX17", "A1", nouvelle_ligne=True)
        self.assertEqual([x["nom"] for x in plan["tubes"]], ["Sérum A"] * 3 + ["Sérum B"] * 2 + ["Sérum C"])
        lignes = [x["position"][0] for x in plan["tubes"]]
        # Chaque groupe commence une nouvelle rangée.
        self.assertEqual(lignes[3], chr(ord(lignes[0]) + 1))
        self.assertEqual(lignes[5], chr(ord(lignes[3]) + 1))

    def test_les_aliquots_d_un_meme_echantillon_ont_le_meme_bouchon(self):
        bouchons = lambda nom: [t.bouchon for t in self.etat().apres.tubes if t.nom == nom]
        appliquer(self, "placer_tubes", texte="Sérum A ×3\nSérum B ×2", boite="BX17", communs=dict(bouchon="auto"))
        self.assertEqual((len(bouchons("Sérum A")), len(set(bouchons("Sérum A"))), len(set(bouchons("Sérum B")))), (3, 1, 1))
        self.assertNotEqual(bouchons("Sérum A")[0], bouchons("Sérum B")[0])
        # Un aliquot de plus, un autre jour, reprend la couleur des siens.
        appliquer(self, "ajouter_tubes", boite="BX17", noms="Sérum A", bouchon="auto")
        self.assertEqual(len(set(bouchons("Sérum A"))), 1)

    def test_places_libres_ou_ranger_une_boite(self):
        toutes = api.calcul(self.d, dict(calcul="places_libres", parametres={}))["places"]
        self.assertIn("FIFI-1-4-1-3", toutes)
        appliquer(self, "ranger", contenu="Neuve", ou="FIFI-1-4-1-3")
        siennes = api.calcul(self.d, dict(calcul="places_libres", parametres=dict(appareil="FIFI")))["places"]
        self.assertNotIn("FIFI-1-4-1-3", siennes)
        self.assertTrue(siennes and all(p.startswith("FIFI-") for p in siennes))

    def test_une_ligne_fausse_bloque_tout_et_est_signalee(self):
        texte = "Nom\tBoîte\tPosition\nOK1\tBX17\tI9\nKO\tBX999\t\nKO2\tBX17\tZ42"
        plan = placement.planifier(self.etat().apres, placement.tableau(texte))
        self.assertEqual([e["ligne"] for e in plan["erreurs"]], [3, 4])
        avant = self.octets()
        with self.assertRaises(Erreur):
            appliquer(self, "placer_tubes", texte=texte)
        self.assertEqual(self.octets(), avant)

    def test_suggestions_expliquees(self):
        s = api.calcul(self.d, dict(calcul="suggestions", parametres=dict(nombre=5, tags="LEC2", noms=["RB1-9"])))
        premiere = s["suggestions"][0]
        self.assertEqual(premiere["boite"], "BX17")
        self.assertTrue(any("LEC2" in r for r in premiere["raisons"]))
        # Sans boîte choisie, le plan suit la meilleure suggestion.
        plan = api.calcul(self.d, dict(calcul="plan_placement",
                                       parametres=dict(texte="RB1-9\nRB1-10", communs=dict(tags="LEC2"))))
        self.assertEqual({x["boite"] for x in plan["tubes"]}, {"BX17"})

    def test_position_sans_boite_est_celle_de_la_boite_choisie(self):
        texte = "Nom\tPosition\nEn I9\tI9\nOù c'est libre\t\nEncore I9\tI9"
        plan = placement.planifier(self.etat().apres, placement.tableau(texte), "BX17")
        self.assertEqual({x["nom"]: x["position"] for x in plan["tubes"]}["En I9"], "I9")
        self.assertEqual([(e["ligne"], "I9" in e["message"]) for e in plan["erreurs"]], [(4, True)])

    def test_le_trop_plein_va_dans_la_boite_de_la_suite(self):
        inv = self.etat().apres
        libres = len(api.metier.positions_libres(inv, api.metier.trouver_boite(inv, "BX17")))
        lignes = [[f"T{n:03d}"] for n in range(libres + 3)]
        plan = placement.planifier(inv, lignes, "BX17")
        self.assertEqual((plan["manque"], len(plan["erreurs"]), len(plan["tubes"])), (3, 3, libres))
        self.assertTrue(all(e["place"] for e in plan["erreurs"]))
        self.assertNotIn("BX17", [s["boite"] for s in plan["suggestions"]])
        autre = next(b for b in inv.boites if b.id != "BX17" and len(api.metier.positions_libres(inv, b)) >= 3)
        r = appliquer(self, "placer_tubes", lignes=lignes, boite="BX17", suite=autre.id, exiger_tag=False)
        boites = [t.boite for t in self.etat().apres.tubes if t.id in r["resultat"]]
        self.assertEqual((boites.count("BX17"), boites.count(autre.id)), (libres, 3))

    def test_colonnes_reconnues_et_laissees_de_cote(self):
        code = "FR0123456789"
        texte = f"Sample\tBarcode\tKeep until\tHazard\tMachin\nP1\t{code}\t2031-05-01\tBSL2\tAcme"
        plan = placement.planifier(self.etat().apres, placement.tableau(texte), "BX17")
        self.assertEqual((plan["erreurs"], plan["ignorees"]), ([], ["Machin"]))
        r = appliquer(self, "placer_tubes", texte=texte, boite="BX17", communs=dict(bouchon="auto"))
        t = next(t for t in self.etat().apres.tubes if t.id == r["resultat"][0])
        self.assertEqual((t.code, t.garder_jusqu_au.isoformat()), (code, "2031-05-01"))
        self.assertTrue(t.bouchon)
        # Un code-barres ne sert qu'une fois : ni celui d'un tube rangé, ni deux fois dans la liste.
        plan = placement.planifier(self.etat().apres, placement.tableau(f"Nom\tCode-barres\nA\t{code}\nB\tX1\nC\tX1"), "BX17")
        self.assertEqual([e["ligne"] for e in plan["erreurs"]], [2, 4])

    def test_un_tag_au_moins_quand_il_est_exige(self):
        inv = self.etat().apres
        b = api.metier.trouver_boite(inv, "BX17")
        b.tags, b.heriter_tags = [], False
        with self.assertRaises(Erreur):
            placement.placer(inv, [["Seul"]], "BX17", exiger_tag=True)
        self.assertEqual(len(placement.placer(inv, [["Seul"]], "BX17", exiger_tag=True, communs=dict(tags="Alice"))), 1)

    def test_fichier_csv_windows(self):
        contenu = "Nom;Notes\nTubé 1;é\n".encode("cp1252")
        self.assertEqual(placement.lire_fichier("liste.csv", contenu), [["Nom", "Notes"], ["Tubé 1", "é"]])


class Tableur(Base):
    def test_modifications_en_lot_et_echange_de_positions(self):
        inv = self.etat().apres
        a, b = [t for t in inv.tubes if t.boite == "BX17"][:2]
        pa = api.metier.texte_position(inv, "GB01", a.ligne, a.colonne)
        pb = api.metier.texte_position(inv, "GB01", b.ligne, b.colonne)
        appliquer(self, "modifier_tubes", modifications=[
            dict(tube=a.id, nom="Nouveau nom", position=pb, champs=dict(lignee="ELS 381")),
            dict(tube=b.id, position=pa, notes="échangé")])
        inv = self.etat().apres
        a2, b2 = (next(t for t in inv.tubes if t.id == x.id) for x in (a, b))
        self.assertEqual((a2.nom, a2.ligne, a2.colonne, a2.champs.get("lignee")),
                         ("Nouveau nom", b.ligne, b.colonne, "ELS 381"))
        self.assertEqual((b2.ligne, b2.colonne, b2.notes), (a.ligne, a.colonne, "échangé"))

    def test_position_occupee_refusee(self):
        inv = self.etat().apres
        a, b = [t for t in inv.tubes if t.boite == "BX17"][:2]
        pb = api.metier.texte_position(inv, "GB01", b.ligne, b.colonne)
        with self.assertRaises(Erreur):
            appliquer(self, "modifier_tubes", modifications=[dict(tube=a.id, position=pb)])


class Exports(Base):
    def test_csv_et_excel(self):
        inv = self.etat().apres
        nom, corps, _ = export.exporter(inv, "csv", boite="BX17")
        self.assertTrue(nom.endswith(".csv"))
        lignes = list(csv.reader(io.StringIO(corps.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(lignes[0][0], "Adresse")
        self.assertEqual(len(lignes), 1 + 4)
        nom, corps, _ = export.exporter(inv, "xlsx", tag="LEC2")
        wb = load_workbook(io.BytesIO(corps))
        self.assertEqual(wb.sheetnames[0], "Échantillons")
        self.assertEqual(len(wb.sheetnames), 2)  # la liste + le plan de BX17
        self.assertEqual(wb.worksheets[0].max_row, 1 + 4)
        with self.assertRaises(Erreur):
            export.exporter(inv, "pdf")
