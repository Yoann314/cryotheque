"""Plan d'urgence : températures écrites autrement, appareils choisis, hauteurs, personnes à prévenir, transferts partiels."""

from types import SimpleNamespace

from programme import api, metier, urgence

from .test_socle import Base


class PlanUrgence(Base):
    def agir(self, action, **parametres):
        return api.agir(self.d, dict(action=action, parametres=parametres, appliquer=True), "Alice")

    def plan(self, **parametres):
        return api.calcul(self.d, dict(calcul="plan_urgence", parametres=dict(appareil=self.source, **parametres)))

    def setUp(self):
        super().setUp()
        self.source = metier.trouver_appareil(self.etat().apres, "FIFI").id
        self.agir("modifier_appareil", appareil=self.source, temperature="-80 °C")
        self.agir("dupliquer_appareil", appareil=self.source, nom="SECOURS")
        self.secours = metier.trouver_appareil(self.etat().apres, "SECOURS").id

    def test_degres(self):
        for texte, attendu in (("−86 °C", -86), ("-80", -80), ("− 20 °C", -20), ("4 °C", 4), ("−196 °C (azote)", -196), ("azote liquide", -190), ("ambiante", 20), ("LN2", -190), ("LN2 -196", -196), ("CO2 37 °C", 37), ("", None)):
            self.assertEqual(urgence.degres(SimpleNamespace(temperature=texte, type="")), attendu, texte)

    def test_meme_temperature_ecrite_autrement(self):
        self.agir("modifier_appareil", appareil=self.secours, temperature="−86 °C")
        p = self.plan()
        self.assertEqual([c["ecart"] for c in p["candidats"] if c["id"] == self.secours], ["meme"])
        self.assertTrue(p["transferts"])
        self.assertEqual(len(p["transferts"]) + len(p["sans_place"]) + p["empruntees"], p["boites"])
        self.assertEqual(len({x["destination"] for x in p["transferts"]}), len(p["transferts"]))

    def test_plus_chaud_seulement_si_choisi(self):
        self.agir("modifier_appareil", appareil=self.secours, temperature="-20 °C")
        ecarts = {c["id"]: c for c in self.plan()["candidats"]}
        self.assertEqual((ecarts[self.secours]["ecart"], ecarts[self.secours]["retenu"]), ("plus_chaud", False))
        self.assertFalse([x for x in self.plan()["transferts"] if x["appareil"] == "SECOURS"])
        self.assertTrue([x for x in self.plan(accepter=[self.secours])["transferts"] if x["appareil"] == "SECOURS"])
        self.assertTrue([x for x in self.plan(accepter="SECOURS")["transferts"] if x["appareil"] == "SECOURS"])

    def test_transferts_partiels_sans_changer_la_suite(self):
        p = self.plan()
        premier, reste = p["transferts"][0], p["transferts"][1:]
        self.agir("transfert_urgence", empreinte=p["empreinte"], deplacements=[dict(boite=premier["boite"], vers=premier["destination"])])
        self.assertEqual(metier.adresse(self.etat().apres, metier.trouver_boite(self.etat().apres, premier["boite"])), premier["destination"])
        self.assertEqual([(x["boite"], x["destination"]) for x in self.plan()["transferts"]], [(x["boite"], x["destination"]) for x in reste])

    def test_precieuses_d_abord_et_personnes(self):
        inv = self.etat().apres
        derniere = [b for b in inv.boites if b.appareil == self.source][-1]
        tube = next((t for t in inv.tubes if t.boite == derniere.id and t.statut == "present"), None)
        if not tube:
            self.agir("ajouter_tubes", boite=derniere.id, noms=["Unique"])
            tube = next(t for t in self.etat().apres.tubes if t.boite == derniere.id)
        self.agir("modifier_tube", tube=tube.id, precieux=True, risque="OGM")
        self.agir("ajouter_tag", nom="Zoé", categorie="Personne")
        self.agir("modifier_lot", objets=[derniere.id], ajouter_tags=["Zoé"])
        p = self.plan()
        priorites = [x["prioritaire"] for x in p["transferts"] + p["sans_place"]]
        self.assertEqual(priorites, sorted(priorites, reverse=True))
        ligne = next(x for x in p["transferts"] if x["boite"] == derniere.id)
        self.assertEqual((ligne["prioritaire"], ligne["risque"]), (True, "OGM"))
        self.assertIn(dict(nom="Zoé", boites=1, prioritaires=1), p["prevenir"])
