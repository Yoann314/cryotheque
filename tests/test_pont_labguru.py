"""Le pont avec Labguru : chaque différence va dans le bon sens, rien ne se double, rien ne se perd."""
import json
import unittest

from programme import api, labguru, metier, pont_labguru
from programme.erreurs import Erreur
from tests.test_labguru import AvecLabguru


class Pont(AvecLabguru):
    def setUp(self):
        super().setUp()
        self.relier()
        photo = metier.photo(self.etat().apres)
        presents = lambda b: [i for i, t in photo["tubes"].items() if t["boite"] == b and t["statut"] == "present" and t["position"]]
        self.boite = max((b for b in photo["boites"] if self._grille(b)), key=lambda b: len(presents(b)))
        self.faire("ajouter_tubes", boite=self.boite, noms="P1\nP2\nP3\nP4")
        photo = metier.photo(self.etat().apres)
        self.ids = presents(self.boite)

    def faire(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "test")["resultat"]

    def comparer(self, **p):
        return self.cahier.agir(dict(action="comparer", boite=self.boite, **p))

    def mettre_d_accord(self, choix=None, **p):
        """Ce que fait l'écran : comparer, écrire dans Labguru, puis dans l'inventaire."""
        plan = self.comparer(**p)
        fait = self.cahier.agir(dict(action="synchroniser", boite=self.boite, empreinte=plan["empreinte"], choix=choix or {}, **p))
        if fait["recevoir"]:
            self.faire("recevoir_labguru", **fait["recevoir"])
        return fait

    def jumelle(self):
        return next(b for b in self.faux.boites.values() if b.get("barcode"))

    def stock(self, tube):
        numero = pont_labguru.lire(self.d)["boites"][self.boite]["tubes"][tube]["stock"]
        return next(s for b in self.faux.boites.values() for s in b["stocks"] if s["id"] == numero)

    def tube(self, ident):
        return metier.photo(self.etat().apres)["tubes"][ident]

    def lignes(self, plan):
        return {(x["genre"], x["champ"], x["defaut"]): x for x in plan["lignes"]}

    def ecritures(self):
        return len([d for d in self.faux.demandes if d[0] != "GET"])

    def test_creer_puis_reprendre_apres_une_panne(self):
        plan = self.comparer()
        self.assertEqual((plan["a_creer"], len(plan["lignes"]), self.ecritures()), (True, len(self.ids), 0))
        self.assertEqual({x["genre"] for x in plan["lignes"]}, {"nouveau_ici"})
        with self.assertRaises(Erreur):
            self.cahier.agir(dict(action="synchroniser", boite=self.boite))
        self.faux.panne_apres = 2
        with self.assertRaisesRegex(Erreur, "Relancez"):
            self.mettre_d_accord(lieu=40)
        self.faux.panne_apres = None
        fait = self.mettre_d_accord()
        self.assertEqual(fait["envoyes"], len(self.ids) - 2)
        b = self.jumelle()
        self.assertEqual(b["storage_id"], 40)
        self.assertEqual({labguru.position(s, b): s["name"] for s in b["stocks"]},
                         {self.tube(i)["position"]: self.tube(i)["nom"] or i for i in self.ids})
        self.assertEqual(len(self.faux.consommables), 2, "une seule fiche commune")
        plan = self.comparer()
        self.assertEqual((plan["lignes"], plan["pareils"], plan["reliee"]), ([], len(self.ids), True))
        avant = self.ecritures()
        self.assertEqual(self.mettre_d_accord()["envoyes"], 0)
        self.assertEqual(self.ecritures(), avant)
        self.assertEqual(self.cahier.etat()["pont"]["boites"][self.boite]["changes"], 0)
        self.assertNotIn("jeton", (self.d / "historique" / "labguru.json").read_text())

    def test_chaque_cote_garde_ses_changements(self):
        self.mettre_d_accord()
        a, b, c, d, e = self.ids[:5]
        # Ici : un nom, une quantité, un tube fini.
        self.faire("modifier_tubes", modifications=[dict(tube=a, nom="Nouveau nom"), dict(tube=b, quantite="250 µL")])
        self.faire("modifier_tube", tube=c, statut="epuise")
        self.assertEqual(self.cahier.etat()["pont"]["boites"][self.boite]["changes"], 3)
        # Là : un nom, un tube consommé, un tube ajouté.
        self.stock(d)["name"] = "Renommé là-bas"
        fini = self.stock(e)
        self.jumelle()["stocks"].remove(fini)
        self.faux.sortis[fini["id"]] = fini
        self.jumelle()["stocks"].append(dict(id=900, name="Ajouté là-bas", location_in_box=fini["location_in_box"], volume=2,
                                             volume_unit_id=7, url="/storage/stocks/900"))
        plan = self.comparer()
        self.assertEqual({k[:3] for k in self.lignes(plan)}, {
            ("champ", "nom", "ici"), ("champ", "quantite", "ici"), ("parti_ici", "", "ici"),
            ("champ", "nom", "la"), ("parti_la", "", "la"), ("nouveau_la", "", "la")})
        # Sans la personne, un tube disparu ne se retire jamais tout seul.
        fait = self.cahier.agir(dict(action="synchroniser", boite=self.boite, auto=True))
        self.assertEqual((fait["envoyes"], fait["recus"]), (2, 2))
        self.assertNotIn("statut", json.dumps(fait["recevoir"]))
        self.assertEqual((self.stock(a)["name"], self.stock(b)["volume"], self.stock(b)["volume_unit_id"]), ("Nouveau nom", "250", 8))
        plan = self.comparer()
        self.mettre_d_accord()
        self.assertEqual(self.tube(d)["nom"], "Renommé là-bas")
        self.assertEqual(self.tube(e)["statut"], "epuise")
        ajoute = next(t for t in self.etat().apres.tubes if t.nom == "Ajouté là-bas")
        self.assertEqual((ajoute.boite, ajoute.quantite, ajoute.lien_cle),
                         (self.boite, "2 mL", "https://cle.inserm.fr/storage/stocks/900"))
        self.assertEqual(self.comparer()["lignes"], [])

    def test_change_des_deux_cotes(self):
        self.mettre_d_accord()
        a, b = self.ids[:2]
        for t in (a, b):
            self.faire("modifier_tube", tube=t, nom=f"{t} ici")
            self.stock(t)["name"] = f"{t} là"
        plan = self.comparer()
        self.assertEqual([x["defaut"] for x in plan["lignes"]], ["", ""], "à la personne de choisir")
        self.assertEqual(self.mettre_d_accord()["envoyes"], 0)
        self.mettre_d_accord({f"{a}:nom": "ici", f"{b}:nom": "la"})
        self.assertEqual((self.stock(a)["name"], self.tube(b)["nom"]), (f"{a} ici", f"{b} là"))
        self.assertEqual(self.comparer()["lignes"], [])

    def test_echange_de_places_sans_jamais_superposer(self):
        self.mettre_d_accord()
        a, b = self.ids[:2]
        pa, pb = self.tube(a)["position"], self.tube(b)["position"]
        self.faire("modifier_tubes", modifications=[dict(tube=a, position=pb), dict(tube=b, position=pa)])
        ra, rb = self.stock(a)["location_in_box"], self.stock(b)["location_in_box"]
        self.mettre_d_accord()
        self.assertEqual((self.stock(a)["location_in_box"], self.stock(b)["location_in_box"]), (rb, ra))
        # Et dans l'autre sens.
        self.stock(a)["location_in_box"], self.stock(b)["location_in_box"] = ra, rb
        self.mettre_d_accord()
        self.assertEqual((self.tube(a)["position"], self.tube(b)["position"]), (pa, pb))
        self.assertEqual(self.comparer()["lignes"], [])

    def test_places_impossibles(self):
        etapes, refus = pont_labguru._ordonner({1: "a", 2: "b"}, {"a": 2}, 4)
        self.assertEqual((etapes, refus), ([], ["a"]))
        etapes, refus = pont_labguru._ordonner({1: "a", 2: "b"}, {"a": 2, "b": 1}, 2)
        self.assertEqual((etapes, sorted(refus)), ([], ["a", "b"]))
        etapes, refus = pont_labguru._ordonner({1: "a", 2: "b", 3: "c"}, {"a": 2, "b": 3, "c": 1}, 4)
        places = {"a": 1, "b": 2, "c": 3}
        for tube, rang in etapes:
            self.assertNotIn(rang, places.values())
            places[tube] = rang
        self.assertEqual((places, refus), ({"a": 2, "b": 3, "c": 1}, []))

    def test_meme_place_autre_nom(self):
        """Sans mémoire commune, deux noms à la même place se confirment ; rien n'est décidé seul."""
        inv = self.etat().apres
        b = pont_labguru.Boite(inv, self.boite)
        self.faux.boites[4].update(name=b.nom, rows=b.lignes, cols=b.colonnes, stocks=[
            dict(id=701, name="Autre", location_in_box=b.tubes()[self.ids[0]]["rang"]), dict(id=702, name="Perdu")])
        plan = self.comparer(labguru=4)
        a_decider = {x["cle"]: x["etat"] for x in plan["lignes"] if not x["defaut"]}
        self.assertEqual(a_decider, {f"{self.ids[0]}:nom": "meme_place", "s702:nouveau": "sans_place"})
        self.mettre_d_accord({f"{self.ids[0]}:nom": "ici", "s702:nouveau": "la"}, labguru=4)
        self.assertEqual(self.faux.boites[4]["stocks"][0]["name"], self.tube(self.ids[0])["nom"])
        self.assertTrue([t for t in self.etat().apres.tubes if t.nom == "Perdu" and t.boite == self.boite and t.ligne])
        self.mettre_d_accord()
        self.assertEqual(self.comparer()["lignes"], [])

    def test_boite_importee_reste_reliee(self):
        apercu = self._outil("cryo_labguru_importer", boite=3)
        self._outil("cryo_labguru_importer", boite=3, appliquer=True, apercu=apercu["apercu"])
        boites = self._outil("cryo_labguru_liens")["boites"]
        self.assertEqual([x["id"] for x in boites.values()], [3])
        self.boite = next(iter(boites))
        plan = self.comparer()
        self.assertEqual([(x["nom"], x["champ"], x["defaut"]) for x in plan["lignes"]], [("Hors grille", "rang", "ici")])
        self.mettre_d_accord()
        self.assertEqual(self.comparer()["lignes"], [])
        with self.assertRaisesRegex(Erreur, "déjà reliée"):
            self.cahier.agir(dict(action="comparer", boite=self.ids and metier.photo(self.etat().apres)["tubes"][self.ids[0]]["boite"],
                                  labguru=3))

    def test_relier_une_boite_existante_et_autre_taille(self):
        with self.assertRaisesRegex(Erreur, "taille"):
            self.comparer(labguru=3)
        inv = self.etat().apres
        g = inv.g_boite(next(b.gabarit for b in inv.boites if b.id == self.boite))
        a = self.tube(self.ids[0])
        b = pont_labguru.Boite(inv, self.boite)
        self.faux.boites[4].update(rows=g["lignes"], cols=g["colonnes"], stocks=[
            dict(id=700, name=a["nom"], location_in_box=b.tubes()[self.ids[0]]["rang"])])
        plan = self.comparer(labguru=4)
        self.assertFalse(plan["reliee"], "comparer ne relie pas")
        self.assertEqual(pont_labguru.suivre(self.cahier)["boites"], {})
        self.mettre_d_accord(labguru=4)
        self.assertEqual(len(self.faux.boites[4]["stocks"]), len(self.ids))
        # Le nom diffère : rien n'est remplacé sans choix.
        self.assertEqual([x["cle"] for x in self.comparer()["lignes"]], ["boite:nom"])
        self.mettre_d_accord({"boite:nom": "ici"})
        self.assertEqual(self.comparer()["lignes"], [])
        self.cahier.agir(dict(action="separer", boite=self.boite))
        self.assertEqual(pont_labguru.suivre(self.cahier)["boites"], {})

    def test_un_tube_neuf_prend_la_place_d_un_tube_epuise(self):
        self.mettre_d_accord()
        epuise, renomme = self.ids[0], self.ids[1]
        place, ancien = self.tube(epuise)["position"], self.stock(epuise)["id"]
        self.faire("modifier_tube", tube=epuise, statut="epuise")
        self.faire("ajouter_tubes", boite=self.boite, noms="Remplaçant", position=place)
        self.stock(renomme)["name"] = "Renommé dans Labguru"
        self.comparer()
        attend = lambda: tuple(self.cahier.etat()["pont"]["boites"][self.boite][k] for k in ("changes", "reste"))
        self.assertEqual(attend(), (2, 1), "deux changements à synchroniser, une disparition à confirmer")
        auto = self.cahier.agir(dict(action="synchroniser", boite=self.boite, auto=True))
        self.assertEqual((auto["envoyes"], len(auto["refus"]), auto["recus"]), (0, 1, 1), "la place n'est pas encore libre")
        self.faire("recevoir_labguru", **auto["recevoir"])
        self.mettre_d_accord()
        self.assertEqual((self.comparer()["lignes"], attend()), ([], (0, 0)))
        b = self.jumelle()
        self.assertEqual([s["name"] for s in b["stocks"] if labguru.position(s, b) == place], ["Remplaçant"])
        self.assertIn(ancien, self.faux.sortis)

    def test_tube_change_de_boite(self):
        self.mettre_d_accord()
        premiere, tube = self.boite, self.ids[0]
        self.faire("ranger", contenu="Seconde", ou="premiere-libre")
        self.boite = next(b.id for b in self.etat().apres.boites if b.contenu == "Seconde")
        self.mettre_d_accord()
        numero = pont_labguru.lire(self.d)["boites"][premiere]["tubes"][tube]["stock"]
        self.faire("deplacer_tube", tube=tube, boite=self.boite)
        self.boite, seconde = premiere, self.boite
        plan = self.comparer()
        self.assertEqual([(x["genre"], x["defaut"]) for x in plan["lignes"]], [("deplace_ici", "ici")])
        self.mettre_d_accord()
        self.assertEqual(self.comparer()["lignes"], [])
        self.boite = seconde
        self.assertEqual(self.comparer()["lignes"], [])
        self.assertEqual(self.stock(tube)["id"], numero, "le même tube, déplacé et non recréé")

    def test_rangement_sous_une_fiche_du_meme_nom(self):
        self.faire("modifier_tube", tube=self.ids[0], nom="anti-gfap")
        plan = self.comparer()
        self.assertEqual([x["fiche"] for x in plan["lignes"] if x["nom"] == "anti-gfap"], ["Anti-GFAP"])
        self.mettre_d_accord()
        self.assertEqual(self.stock(self.ids[0])["stockable_type"], "Biocollections::Antibody")
        self.assertEqual(self.stock(self.ids[1])["stockable_type"], "Catalog::Material")

    def test_assistant_et_ligne_de_commande(self):
        apercu = self._outil("cryo_labguru_synchroniser", boite=self.boite)
        self.assertEqual((apercu["applique"], self.ecritures()), (False, 0))
        fait = self._outil("cryo_labguru_synchroniser", boite=self.boite, appliquer=True, apercu=apercu["apercu"])
        self.assertEqual((fait["applique"], fait["envoyes"], fait["reste"]), (True, len(self.ids), []))
        self.stock(self.ids[0])["name"] = "Vu en ligne de commande"
        plan = self.lancer("labguru-synchroniser", self.boite)
        fait = self.lancer("labguru-synchroniser", self.boite, "--appliquer", "--apercu", plan["apercu"],
                           "--choix", f"{self.ids[0]}:nom=ici")
        self.assertEqual((fait["envoyes"], fait["reste"]), (1, []))
        self.assertEqual(list(self.lancer("labguru-liens")["boites"]), [self.boite])


if __name__ == "__main__":
    unittest.main()
