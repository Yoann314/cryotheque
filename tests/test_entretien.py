"""Carnet d'entretien des appareils : lignes, rythmes, échéances, pannes, et leur retour en arrière."""
import unittest
from datetime import date, timedelta

from openpyxl import load_workbook

from programme import activite, api, application, entretien, stockage
from programme.erreurs import Erreur

from .test_configuration import appliquer as appliquer_tout
from .test_socle import Base

JOUR = date.today()


def appliquer(essai, action, **parametres):
    return appliquer_tout(essai, action, **parametres)["resultat"]


def il_y_a(jours):
    return (JOUR - timedelta(days=jours)).isoformat()


class Durees(unittest.TestCase):
    def test_une_duree_se_lit_comme_elle_s_ecrit(self):
        for dit, lu in (("7 jours", "1s"), ("10j", "10j"), ("2 semaines", "2s"), ("12 mois", "1a"), ("18 months", "18m"), ("1 an", "1a"), (45, "45j"), ("", ""), ("0", "")):
            self.assertEqual(entretien.lire_duree(dit), lu, dit)
        for faux in ("souvent", "20 ans", "-3 mois"):
            with self.assertRaises(Erreur):
                entretien.lire_duree(faux)

    def test_fin_de_mois_et_annee_bissextile(self):
        self.assertEqual(entretien.ajouter_duree(date(2027, 1, 31), "1m"), date(2027, 2, 28))
        self.assertEqual(entretien.ajouter_duree(date(2028, 2, 29), "1a"), date(2029, 2, 28))
        self.assertEqual(entretien.ajouter_duree(date(2026, 11, 30), "3m"), date(2027, 2, 28))
        self.assertEqual(entretien.ajouter_duree(date(2026, 12, 25), "2s"), date(2027, 1, 8))


class Carnet(Base):
    def setUp(self):
        super().setUp()
        self.app = self.etat().apres.appareils[0].id

    def fiche(self):
        return next(a for a in api.etat(self.d)["appareils"] if a["id"] == self.app)

    def echeance(self, genre):
        return next((e for e in self.fiche()["echeances"] if e["genre"] == genre), None)

    def test_une_ligne_notee_se_relit_dans_excel(self):
        ident = appliquer(self, "noter_entretien", appareil=self.app, genre="azote", date=il_y_a(3), mesure="24 cm", par="Bruno", remarques="Plein complet")
        ligne = api.etat(self.d)["entretiens"][0]
        self.assertEqual((ligne["id"], ligne["genre"], ligne["mesure"], ligne["par"], ligne["date"]), (ident, "azote", "24 cm", "Bruno", il_y_a(3)))
        wb = load_workbook(next(self.d.rglob("Détails.xlsx")), read_only=True)
        lignes = list(wb["Entretien"].iter_rows(values_only=True))
        wb.close()
        self.assertEqual(lignes[0][:4], ("Appareil", "Date", "Entretien", "Mesure"))
        self.assertEqual(lignes[1][2:5], ("azote liquide", "24 cm", "Bruno"))

    def test_rythme_echeance_et_alerte(self):
        self.assertEqual(self.fiche()["echeances"], [])
        appliquer(self, "regler_entretien", appareil=self.app, genre="degivrage", tous_les="12 mois")
        self.assertEqual((self.echeance("degivrage")["alerte"], self.echeance("degivrage")["dernier"]), ("bientot", ""))   # jamais noté : à faire
        appliquer(self, "noter_entretien", appareil=self.app, genre="degivrage", date=il_y_a(400))
        self.assertEqual(self.echeance("degivrage")["alerte"], "en_retard")
        self.assertEqual(self.fiche()["alerte_entretien"], "en_retard")
        ident = appliquer(self, "noter_entretien", appareil=self.app, genre="degivrage")
        self.assertEqual(self.echeance("degivrage")["alerte"], "")
        self.assertEqual(self.fiche()["dernier_degivrage"], JOUR.isoformat())
        appliquer(self, "retirer_entretien", entretien=ident)
        self.assertEqual(self.fiche()["dernier_degivrage"], il_y_a(400))
        appliquer(self, "regler_entretien", appareil=self.app, genre="degivrage", tous_les="")
        self.assertIsNone(self.echeance("degivrage"))

    def test_visite_fixee_puis_faite(self):
        prevue = (JOUR + timedelta(days=10)).isoformat()
        appliquer(self, "modifier_appareil", appareil=self.app, prochaine_maintenance=prevue)
        self.assertEqual((self.echeance("maintenance")["prochain"], self.echeance("maintenance")["alerte"]), (prevue, "bientot"))
        suivante = (JOUR + timedelta(days=300)).isoformat()
        appliquer(self, "noter_entretien", appareil=self.app, genre="maintenance", prochaine=suivante)
        self.assertEqual(self.echeance("maintenance")["prochain"], suivante)
        appliquer(self, "modifier_appareil", appareil=self.app, prochaine_maintenance=prevue)
        appliquer(self, "noter_entretien", appareil=self.app, genre="maintenance")
        self.assertIsNone(self.echeance("maintenance"))

    def test_une_panne_reste_ouverte_jusqu_a_sa_fin(self):
        ident = appliquer(self, "noter_entretien", appareil=self.app, genre="panne", date=il_y_a(2), remarques="Compresseur")
        self.assertTrue(self.fiche()["panne"])
        with self.assertRaises(Erreur):
            appliquer(self, "modifier_entretien", entretien=ident, termine_le=il_y_a(5))
        appliquer(self, "modifier_entretien", entretien=ident, termine_le=il_y_a(1))
        self.assertFalse(self.fiche()["panne"])
        self.assertEqual(api.etat(self.d)["entretiens"][0]["remarques"], "Compresseur")

    def test_refus(self):
        for p in (dict(genre="cafe"), dict(genre="azote", date=(JOUR + timedelta(days=1)).isoformat()), dict(genre="azote", date="hier")):
            with self.assertRaises(Erreur):
                appliquer(self, "noter_entretien", appareil=self.app, **p)
        with self.assertRaises(Erreur):
            appliquer(self, "regler_entretien", appareil=self.app, genre="panne", tous_les="1 an")

    def test_annuler_efface_la_ligne(self):
        session = application.SessionAnnulation()
        r = api.agir_session(self.d, dict(action="noter_entretien", parametres=dict(appareil=self.app, genre="nettoyage"), appliquer=True), "Ada", session)
        self.assertTrue(r["applique"])
        api.agir_session(self.d, dict(action="annuler", appliquer=True), "Ada", session)
        self.assertEqual(api.etat(self.d)["entretiens"], [])
        api.agir_session(self.d, dict(action="retablir", appliquer=True), "Ada", session)
        self.assertEqual([e["genre"] for e in api.etat(self.d)["entretiens"]], ["nettoyage"])

    def test_le_carnet_ne_reecrit_pas_le_classeur_de_l_appareil(self):
        appliquer(self, "noter_entretien", appareil=self.app, genre="autre")      # la première écriture met les classeurs à jour
        appareils = {p: p.read_bytes() for p in self.d.rglob("*.xlsx") if "historique" not in p.parts and p.name not in ("Détails.xlsx", "Configuration.xlsx", "Cryothèque.xlsx")}
        appliquer(self, "noter_entretien", appareil=self.app, genre="nettoyage")
        appliquer(self, "regler_entretien", appareil=self.app, genre="nettoyage", tous_les="1 mois")
        self.assertTrue(appareils)
        self.assertEqual([p.name for p in appareils if p.read_bytes() != appareils[p]], [])

    def test_l_histoire_le_raconte(self):
        appliquer(self, "noter_entretien", appareil=self.app, genre="nettoyage")
        lot, r = application.consulter(self.d)
        fait = activite.raconter(self.d, r.apres, stockage.lire_journal(self.d), genre="controles")["entrees"][0]["faits"][0]
        self.assertEqual((fait["geste"], fait["sujet"], fait["objets"][0]["id"]), ("entretien", "appareil", self.app))

    def test_un_inventaire_plus_ancien_recoit_l_onglet_au_premier_besoin(self):
        chemin = next(self.d.rglob("Détails.xlsx"))
        wb = load_workbook(chemin)
        del wb["Entretien"]
        wb.save(chemin)
        self.assertEqual(api.etat(self.d)["entretiens"], [])
        appliquer(self, "noter_entretien", appareil=self.app, genre="autre", remarques="Joint changé")
        self.assertEqual(api.etat(self.d)["entretiens"][0]["remarques"], "Joint changé")

    def test_appareil_parti_son_carnet_reste(self):
        ident = appliquer(self, "creer_appareil", description=dict(nom="Vieux", type="vertical", temperature="-80 °C", piece="Cave", etages=[dict(disposition="ouverte", places=4)]))
        ident = ident if isinstance(ident, str) else next(a["id"] for a in api.etat(self.d)["appareils"] if a["nom"] == "Vieux")
        appliquer(self, "noter_entretien", appareil=ident, genre="panne", remarques="Fin de vie")
        appliquer(self, "archiver_appareil", appareil=ident)
        ligne = api.etat(self.d)["entretiens"][0]
        self.assertEqual((ligne["nom"], ligne["parti"]), ("Vieux", True))


if __name__ == "__main__":
    unittest.main()
