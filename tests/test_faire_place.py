"""Faire de la place : boîtes vides, boîtes à réunir, regroupement enregistré en un geste annulable."""

from collections import Counter

from programme import api, application, faire_place, metier
from programme.erreurs import Erreur
from .test_socle import Base


class FairePlace(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada")

    def calcul(self, **parametres):
        return api.calcul(self.d, dict(calcul="faire_place", parametres=parametres))

    def boite(self, contenu, tubes=0, tags=("Alice",), gabarit="GB01", **plus):
        ident = self.agir("ranger", ou=f"premiere-libre:{self.appareil}", contenu=contenu, gabarit=gabarit, tags=list(tags), **plus)["resultat"]
        if tubes:
            self.agir("ajouter_tubes", boite=ident, noms=[f"{contenu} t{i + 1}" for i in range(tubes)])
        return ident

    def setUp(self):
        super().setUp()
        inv = self.etat().apres
        libres = Counter(a.nom for a, _cle in metier.places_libres(inv))
        self.appareil = libres.most_common(1)[0][0]
        self.personnes = [t.nom for t in inv.tags if t.categorie in ("Personne", "Person")]
        self.projets = [t.nom for t in inv.tags if t.categorie in ("Projet", "Project")]

    def test_propose_la_boite_la_plus_proche(self):
        moi, autre = self.personnes[:2]
        projet = self.projets[0]
        grande = self.boite("Foie essai 1", 20, (moi, projet))
        petite = self.boite("Foie essai 2", 4, (moi, projet))
        etrangere = self.boite("Foie essai 3", 3, (autre, projet))
        r = next(x for x in self.calcul(personne=moi)["regroupements"] if x["de"] == petite)
        self.assertEqual((r["vers"], r["avant"], r["apres"], r["raisons"]["nom"]), (grande, 20, 24, True))
        self.assertIn(projet, r["raisons"]["projets"])
        # 20 tubes prennent A1…C2 : les nouveaux commencent une ligne neuve.
        self.assertEqual([t["vers"] for t in r["tubes"]], ["D1", "D2", "D3", "D4"])
        self.assertFalse(any(etrangere in (x["de"], x["vers"]) for x in self.calcul(personne=moi)["regroupements"]))

    def test_regroupe_en_un_geste_annulable(self):
        moi, projet = self.personnes[0], self.projets[0]
        grande = self.boite("Foie essai 1", 5, (moi,))
        petite = self.boite("Foie essai 2", 4, (moi, projet))
        epuise = next(t.id for t in self.etat().apres.tubes if t.boite == petite)
        self.agir("modifier_tube", tube=epuise, statut="epuise")
        r = next(x for x in self.calcul()["regroupements"] if x["de"] == petite)
        self.assertEqual(r["vers"], grande)
        session, avant = application.SessionAnnulation(), self.etat().apres
        api.agir_session(self.d, dict(action="regrouper_boites", appliquer=True, parametres=dict(
            regroupements=[dict(de=petite, vers=grande, tubes=r["tubes"])])), "Ada", session)
        inv = self.etat().apres
        self.assertNotIn(petite, {b.id for b in inv.boites})
        venus = [t for t in inv.tubes if t.nom.startswith("Foie essai 2")]
        self.assertEqual({t.boite for t in venus}, {grande})
        self.assertEqual(sorted(t.statut for t in venus), ["epuise", "present", "present", "present"])
        self.assertTrue(all(projet in t.tags for t in venus if t.statut == "present"))      # tag de l'ancienne boîte, gardé en propre
        self.assertTrue(all(moi not in t.tags for t in venus))                              # celui-là s'hérite toujours
        groupe, = inv.boite(grande).groupes_positions
        self.assertEqual((groupe["titre"], groupe["positions"]), ("Foie essai 2", [t["vers"] for t in r["tubes"]]))
        self.assertFalse(any(petite in (x["de"], x["vers"]) for x in self.calcul()["regroupements"]))
        api.agir_session(self.d, dict(action="annuler", parametres={}, appliquer=True), "Ada", session)
        inv = self.etat().apres
        self.assertEqual({t.id for t in inv.tubes if t.boite == petite}, {t.id for t in avant.tubes if t.boite == petite})
        self.assertEqual(inv.boite(grande).groupes_positions, [])

    def test_ce_qui_ne_se_regroupe_pas(self):
        moi = self.personnes[0]
        self.boite("Pellet essai 1", 6, (moi,))
        sortie, stock, plaque = (self.boite(f"Pellet essai {i}", 3, (moi,), **({"gabarit": "GB23"} if i == 4 else {})) for i in (2, 3, 4))
        tube = next(t.id for t in self.etat().apres.tubes if t.boite == sortie)
        self.agir("modifier_tube", tube=tube, statut="sorti")
        self.agir("modifier", boite=stock, stock_min=2)
        sources = {x["de"] for x in self.calcul()["regroupements"]}
        self.assertFalse(sources & {sortie, stock, plaque})
        with self.assertRaisesRegex(Erreur, "sortis ou prêtés"):
            self.agir("regrouper_boites", regroupements=[dict(de=sortie, vers=stock)])
        with self.assertRaisesRegex(Erreur, "plaque"):
            self.agir("regrouper_boites", regroupements=[dict(de=stock, vers=plaque)])
        with self.assertRaisesRegex(Erreur, "différentes"):
            self.agir("regrouper_boites", regroupements=[dict(de=stock, vers=stock)])

    def test_places_demandees_et_places_a_choisir(self):
        """Une IA peut donner les places d'un lot et laisser choisir celles d'un autre : aucun ne prend la place de l'autre."""
        dest, un, deux = self.boite("Rate 1", 9), self.boite("Rate 2", 3), self.boite("Rate 3", 2)
        demandes = [t.id for t in self.etat().apres.tubes if t.boite == deux]
        self.agir("regrouper_boites", regroupements=[dict(de=un, vers=dest),
                                                     dict(de=deux, vers=dest, tubes=[dict(tube=t, vers=v) for t, v in zip(demandes, ("B1", "B2"))])])
        inv = self.etat().apres
        boite = inv.boite(dest)
        ou = {t.nom: metier.texte_position(inv, boite.gabarit, t.ligne, t.colonne, boite) for t in inv.tubes if t.boite == dest}
        self.assertEqual([ou[f"Rate 3 t{i}"] for i in (1, 2)], ["B1", "B2"])
        self.assertEqual([ou[f"Rate 2 t{i}"] for i in (1, 2, 3)], ["C1", "C2", "C3"])

    def test_contenu_change_depuis_la_proposition(self):
        a, b = self.boite("Sérum essai 1", 6), self.boite("Sérum essai 2", 2)
        r = next(x for x in self.calcul()["regroupements"] if x["de"] == b)
        self.agir("ajouter_tubes", boite=b, noms=["ajouté depuis"])
        with self.assertRaisesRegex(Erreur, "a changé depuis"):
            self.agir("regrouper_boites", regroupements=[dict(de=b, vers=a, tubes=r["tubes"])])

    def test_boite_vide(self):
        vide = self.boite("Ancienne boîte", 1)
        tube = next(t.id for t in self.etat().apres.tubes if t.boite == vide)
        self.assertNotIn(vide, [v["boite"] for v in self.calcul()["vides"]])
        self.agir("modifier_tube", tube=tube, statut="jete")
        r = self.calcul()
        self.assertIn(vide, [v["boite"] for v in r["vides"]])
        ici = next(a for a in r["appareils"] if a["nom"] == self.appareil)
        self.assertGreaterEqual(ici["gain"], 1)
        self.agir("regrouper_boites", vides=[vide])
        self.assertNotIn(vide, [v["boite"] for v in self.calcul()["vides"]])
        with self.assertRaisesRegex(Erreur, "plus vide"):
            self.agir("regrouper_boites", vides=[self.boite("Pas vide", 2)])
        # Une boîte jamais détaillée n'est pas « vide » : on n'en sait rien.
        self.assertNotIn(self.boite("Boîte non détaillée"), [v["boite"] for v in self.calcul()["vides"]])

    def test_places(self):
        inv = self.etat().apres
        b = next(b for b in inv.boites if inv.g_boite(b.gabarit)["genre"] == "grille" and not b.groupes_positions)
        toutes = metier.positions_boite(inv, b)
        self.assertEqual(faire_place.places_pour(inv, b, 3, set()), toutes[:3])
        self.assertEqual(faire_place.places_pour(inv, b, len(toutes) - 1, {toutes[0]}), toutes[1:])
        self.assertEqual(faire_place.places_pour(inv, b, 2, set(toutes) - {toutes[1], toutes[5]}), [toutes[1], toutes[5]])
        self.assertEqual(faire_place.places_pour(inv, b, 2, set(toutes[1:])), [])
