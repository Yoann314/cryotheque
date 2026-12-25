"""Annuler efface vraiment ce qui vient d'être créé, et une suite de gestes au hasard se défait jusqu'au départ."""

import datetime
import json
import random

from programme import api, application, lecture_rapide
from programme.erreurs import Erreur
from .test_socle import Base

NOMS = ["Cortex", "=1+1", "ARN 'x'", "Zoé;b", "a/b\\c", "日本", "Tube | 3", "-5", "#REF", "0012", "@Ada", "1e5", "TRUE", "12/03/2025", "'quote"]


def comparable(etat):
    """L'inventaire tel qu'il s'affiche, sans ce qui change à chaque enregistrement."""
    e = json.loads(json.dumps(etat, default=str))
    for cle in ("revision", "verrou", "annulation", "excel_ouvert", "avertissements"):
        e.pop(cle, None)
    e["tags"].sort(key=lambda t: t["nom"])
    e["configuration"]["tags"].sort(key=lambda t: t["nom"])
    for type_ in e["configuration"]["types"]:
        for champ in type_["champs"]:
            champ.pop("cle_lue", None), champ.pop("libelle_lu", None)
    return e


class Annulation(Base):
    def setUp(self):
        super().setUp()
        self.session = application.SessionAnnulation()

    def faire(self, action, **parametres):
        return api.agir_session(self.d, dict(action=action, parametres=parametres, appliquer=True), "Ada", self.session)

    def voir(self):
        lecture_rapide._lots.clear(), lecture_rapide._partage.clear(), lecture_rapide._rapproches.clear()
        return comparable(api.etat(self.d))

    def test_ce_qui_est_cree_disparait(self):
        for action, parametres in (
                ("dupliquer_appareil", dict(appareil="FIFI", nom="Copie")),
                ("emprunter", dict(objets=["BX1", "BX2"], emprunteur="Ada")),
                ("ajouter_champ", dict(type="Libre", libelle="Couleur", genre="texte")),
                ("ajouter_champ", dict(type="Tissu animal", libelle="Couleur", genre="texte")),
                ("ajouter_categorie", dict(nom="Financeur")), ("ajouter_type", dict(nom="Neuf")),
                ("ajouter_glossaire", dict(termes=["a", "b"])), ("ajouter_etage", dict(appareil="FIFI", disposition="racks", racks=2, gabarit="GR01"))):
            with self.subTest(action):
                avant = self.voir()
                self.faire(action, **parametres)
                apres = self.voir()
                self.assertNotEqual(avant, apres)
                self.faire("annuler")
                self.assertEqual(self.voir(), avant)
                self.faire("retablir")
                self.assertEqual(self.voir(), apres)

    def test_reglages_d_une_variable_enregistres_un_par_un(self):
        for cle, valeur in (("aide", "Une aide"), ("unite", "mg"), ("choix", "M, F, X")):
            self.assertTrue(self.faire("modifier_champ", type="Tissu animal", cle="sexe", **{cle: valeur})["applique"], cle)
            champ = next(c for t in self.voir()["configuration"]["types"] if t["nom"] == "Tissu animal" for c in t["champs"] if c["cle"] == "sexe")
            self.assertEqual(champ[cle], valeur)

    def test_date_de_congelation_saisie_comme_variable(self):
        tube = next(iter(self.voir()["tubes"]))
        self.faire("modifier_tube", tube=tube, champs=dict(date_congelation="2024-05-06"))
        self.assertEqual(self.voir()["tubes"][tube]["congele"], "2024-05-06")
        cle = self.faire("enregistrer_variable", libelle="Quantité", genre="texte")["resultat"]
        self.assertNotEqual(cle, "quantite")        # la colonne commune garde la sienne

    def test_gestes_au_hasard(self):
        """Après chaque geste, l'écran prévu est celui des fichiers relus ; à la fin, tout s'annule."""
        for graine in (4, 21):
            with self.subTest(graine=graine):
                self._au_hasard(random.Random(graine), 24)

    def _au_hasard(self, hasard, nombre):
        self.session = application.SessionAnnulation()
        depart = e = self.voir()
        faits = 0
        for n in range(nombre):
            action, parametres = hasard.choice(self._gestes(hasard, e))
            try:
                prevu = api.agir(self.d, dict(action=action, parametres=parametres, appliquer=False, etat=True), "Ada").get("etat")
                self.faire(action, **parametres)
            except Erreur as x:         # un refus motivé est une bonne réponse, sauf ces deux-là
                self.assertNotIn(x.code, ("SOURCE_MODIFIEE", "FICHIERS_INVALIDES"), f"{n} {action} {parametres}")
                continue
            faits += 1
            e = self.voir()
            if prevu:
                self.assertEqual(comparable(prevu), e, f"{n} {action} {parametres}")
            places = [(t["boite"], t["ligne"], t["colonne"]) for t in e["tubes"].values() if t["statut"] in ("present", "sorti") and t["ligne"]]
            self.assertEqual(len(places), len(set(places)), f"{n} {action} : deux tubes à la même place")
        self.assertGreater(faits, nombre // 3)
        while self.session.annulations:
            self.faire("annuler")
        self.assertEqual(self.voir(), depart)

    @staticmethod
    def _gestes(hasard, e):
        def un(liste):
            liste = list(liste)
            return hasard.choice(liste) if liste else ""

        def ids(objets, n=3):
            objets = list(objets)
            return hasard.sample(objets, min(len(objets), hasard.randint(1, n)))
        tube, boite, autre, nom = un(e["tubes"]), un(e["boites"]), un(e["boites"]), un(NOMS)
        appareil, tag, type_ = un(a["nom"] for a in e["appareils"]), un(t["nom"] for t in e["tags"]), un(t["nom"] for t in e["configuration"]["types"])
        place, code = un(["A1", "B3", "H9", "", "10"]), f"BC{hasard.randint(1, 40):04d}"
        jour = (datetime.date.today() + datetime.timedelta(days=hasard.randint(1, 900))).isoformat()
        en_pret = [x["id"] for x in e["emprunts"] if not x["rendu_le"]]
        return [
            ("ranger", dict(contenu=nom, ou=f"premiere-libre:{appareil}", tags=[tag])), ("retirer", dict(boite=boite)),
            ("deplacer", dict(boite=boite, vers=e["boites"].get(autre, {}).get("adresse", ""), echanger=True)),
            ("modifier", dict(boite=boite, remarques=nom, stock_min=3)), ("dupliquer_boites", dict(boite=boite, nombre=2, nom="Copie {n}")),
            ("ajouter_tubes", dict(boite=boite, noms="\n".join(ids(NOMS)), position=place, type=type_)),
            ("modifier_tube", dict(tube=tube, statut=un(["present", "sorti", "jete", "perdu", "corbeille"]))),
            ("modifier_tube", dict(tube=tube, nom=nom, quantite="1,5 mL", risque="biologique", tags=[tag])), ("modifier_tube", dict(tube=tube, code=code)),
            ("modifier_lot", dict(objets=ids(e["tubes"]) + [boite], ajouter_tags=[tag])), ("modifier_lot", dict(objets=ids(e["tubes"]), corbeille=True)),
            ("ranger_scan_rack", dict(boite=boite, lectures=[dict(position=place or "A2", code=code)], manquants="laisser")),
            ("deplacer_tube", dict(tube=tube, boite=autre, position=place)), ("coller_tubes", dict(boite=autre, tubes=ids(e["tubes"]))),
            ("consommer", dict(tube=tube, quantite="0,5 mL")), ("creer_aliquots", dict(tube=tube, nombre=2, quantite="1 µL", nom="Aliquot {n}")),
            ("controler_boite", dict(boite=boite, trouves=[dict(position=place, tube=tube)])), ("eliminer", dict(objets=ids(e["tubes"]))),
            ("emprunter", dict(objets=ids(e["tubes"], 2), emprunteur="Équipe =B", retour_prevu=jour)), ("rendre_emprunt", dict(emprunts=en_pret[:2])),
            ("restaurer", dict(id=un(x["id"] for x in e["corbeille"]))), ("dupliquer_appareil", dict(appareil=appareil, nom=f"Copie {hasard.randint(1, 5)}")),
            ("archiver_appareil", dict(appareil=appareil, avec_contenu=hasard.random() < .3)), ("modifier_appareil", dict(appareil=appareil, piece="B : 12", consigne_panne=nom)),
            ("modifier_etage", dict(appareil=appareil, etage=1, nom=nom)), ("ajouter_etage", dict(appareil=appareil, disposition="racks", racks=2, gabarit="GR01")),
            ("ajouter_tag", dict(nom=nom, categorie="Projet")), ("fusionner_tags", dict(garder=tag, absorber=un(t["nom"] for t in e["tags"]))),
            ("installer_types", dict(types=[un(["coupe", "microbe", "plante"])])), ("renommer_type", dict(type=type_, nom=f"Type {hasard.randint(1, 9)}")),
            ("supprimer_type", dict(type=type_)), ("ajouter_champ", dict(type=type_, libelle=f"Champ {hasard.randint(1, 5)}", genre="texte")),
            ("modifier_duree_garde", dict(type=type_, mois=12)), ("renommer_inventaire", dict(nom=nom))]
