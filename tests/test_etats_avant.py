"""Un état d'avant tient dans un seul fichier, et ce qui était écrit avant la 0.6.6 se lit et se reprend toujours."""
import errno
import json
import os
import shutil
from datetime import datetime, timedelta
from unittest import mock

from programme import application, etats_avant as etats, fichiers, historique, lecture, metier, stockage
from tests.test_dossier_partage_lent import Compteur
from tests.test_socle import Base


class UnSeulFichier(Base):
    def renommer(self, nom):
        return application.executer(self.d, lambda c: metier.modifier(c.inv, "BX17", contenu=nom) and None, appliquer=True, auteur="Ana")

    def nom(self):
        return next(b.contenu for b in application.consulter(self.d)[1].apres.boites if b.id == "BX17")

    def role(self):
        inv = application.consulter(self.d)[1].apres
        return "appareil:" + next(b.appareil for b in inv.boites if b.id == "BX17")

    def en_dossier(self, etat):
        """Le même état, tel que la 0.6.5 l'écrivait."""
        cible = etat.chemin.with_suffix("")
        for nom in etat.noms():
            stockage._ecrire_dans(cible / nom, etat.lire(nom))
        for role in etat.manifeste()["suite"]:      # elle, écrivait une copie de contrôle à chaque fois
            if not fichiers.copie(self.d, role).exists():
                stockage._ecrire_dans(fichiers.copie(self.d, role), etat.suite(role))
        etat.supprimer()
        return etats.Etat(cible)

    def test_un_enregistrement_un_fichier(self):
        self.renommer("Un")
        with Compteur(self.d) as vu:
            self.renommer("Deux")
        ecrits = {c for n, c in vu.vus if n == "open" and "/historique/sauvegardes/" in c}
        self.assertEqual(len(ecrits), 1)
        self.assertEqual(vu.nombre("mkdir", "rmdir"), 0)
        self.assertEqual([e.chemin.suffix for e in etats.dates(self.d)], [".zip", ".zip"])
        self.assertEqual(list((self.d / "historique" / stockage.PREPARATION).iterdir()), [])

    def test_les_deux_formes_se_restaurent(self):
        for nom in ("Un", "Deux", "Trois"):
            self.renommer(nom)
        avant = {x["id"]: [b.contenu for b in historique.lire(self.d, x["id"]).inv.boites] for x in historique.lister(self.d)}
        self.assertEqual(len(avant), 3)
        self.en_dossier(etats.dates(self.d)[1])
        self.assertEqual({x["id"]: [b.contenu for b in historique.lire(self.d, x["id"]).inv.boites] for x in historique.lister(self.d)}, avant)

    def test_la_suite_repare_un_classeur_abime(self):
        self.renommer("Seulement dans la suite")
        role = self.role()
        copie = fichiers.copie(self.d, role)
        copie.unlink(missing_ok=True)
        lecture.chemins(self.d)[role].write_bytes(b"coupure au milieu")
        self.assertEqual(self.nom(), "Seulement dans la suite")

    def test_etat_coupe_en_plein_milieu_ignore(self):
        self.renommer("Un")
        self.renommer("Deux")
        dernier = etats.dates(self.d)[-1].chemin
        dernier.write_bytes(dernier.read_bytes()[:500])
        self.assertEqual(len(historique.lister(self.d)), 2 if str(dernier) in etats._connus else 1)
        etats._connus.clear()
        self.assertEqual(len(historique.lister(self.d)), 1)
        self.renommer("Trois")
        self.assertEqual(self.nom(), "Trois")

    def test_la_rotation_garde_la_derniere_version_d_un_appareil_delaisse(self):
        self.renommer("Version à garder")
        role, voulue = self.role(), lecture.lire(self.d).registre[self.role()]["empreinte"]
        fichiers.copie(self.d, role).unlink(missing_ok=True)
        vieux = etats.dates(self.d)
        for n, etat in enumerate(vieux):        # deux mois plus tard, la même semaine
            quand = datetime.now() - timedelta(days=60, seconds=-n)
            etat.chemin.rename(etat.chemin.with_name(f"{quand:%Y-%m-%d_%H%M%S}_" + etat.nom.split("_", 2)[2] + ".zip"))
        stockage._mettre_a_l_abri(self.d, etats.dates(self.d))
        self.assertEqual(stockage.empreinte_fichier(fichiers.copie(self.d, role)), voulue)

    def test_les_copies_de_controle_se_mettent_a_jour_au_menage(self):
        self.renommer("Au ménage")
        lot = lecture.lire(self.d)
        stockage._entretenus.clear()
        stockage.entretenir_historique(self.d, lot.parametres, lot)
        self.assertEqual(stockage.empreinte_fichier(fichiers.copie(self.d, self.role())), lot.registre[self.role()]["empreinte"])

    def interrompre(self, nom):
        with mock.patch("programme.stockage._terminer", side_effect=OSError(errno.ENETDOWN, "réseau interrompu")):
            with self.assertRaises(OSError):
                self.renommer(nom)
        self.assertTrue(stockage._manifeste(self.d).exists())

    def test_reprise_d_un_enregistrement_interrompu(self):
        self.interrompre("Repris")
        self.assertTrue(stockage.reparer(self.d))
        self.assertEqual(self.nom(), "Repris")
        self.assertEqual(list((self.d / "historique" / stockage.PREPARATION).iterdir()), [])

    def test_reprise_d_un_enregistrement_interrompu_par_la_version_precedente(self):
        self.interrompre("Repris de la 0.6.5")
        chemin = stockage._manifeste(self.d)
        m = json.loads(chemin.read_text(encoding="utf-8"))
        commune, ancienne = chemin.parent / m.pop("preparation"), chemin.parent / stockage.PREPARATION / m["operation"]
        m.pop("copies")
        ancienne.mkdir()
        for role, f in m["fichiers"].items():
            nouveau = role.replace(":", "-") + ".xlsx"
            if role not in ("plans", "details"):
                shutil.copy(commune / f["temp"], stockage._copie_preparee(chemin.parent, role, m["operation"]))
            (commune / f["temp"]).rename(ancienne / nouveau)
            f["temp"] = nouveau
        chemin.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        self.assertTrue(stockage.reparer(self.d))
        self.assertEqual(self.nom(), "Repris de la 0.6.5")
        self.assertFalse(ancienne.exists())
        self.assertEqual(stockage.empreinte_fichier(fichiers.copie(self.d, self.role())),
                         lecture.lire(self.d).registre[self.role()]["empreinte"])

    def test_preparation_oubliee_effacee_apres_un_jour(self):
        reste = self.d / "historique" / stockage.PREPARATION / "OP-x.details.xlsx"
        stockage._ecrire_dans(reste, b"x")
        stockage._ranger_preparation(self.d)
        self.assertTrue(reste.exists())
        os.utime(reste, (1, 1))
        stockage._ranger_preparation(self.d)
        self.assertFalse(reste.exists())
