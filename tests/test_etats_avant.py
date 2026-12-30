"""Un état d'avant tient dans un seul fichier, et ce qui était écrit avant la 0.6.6 se lit et se reprend toujours."""
import errno
import json
import os
import shutil
import zipfile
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
        ecrits = {c for n, c in vu.vus if n == "open" and "/historique/sauvegardes/" in c.replace(os.sep, "/")}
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

    def test_un_etat_coupe_n_arrete_pas_la_rotation_et_ne_remplace_pas_un_bon(self):
        ordre = []      # le vrai : dans la même seconde, celui des noms est tiré au sort
        for nom in ("Un", "Deux", "Trois"):
            self.renommer(nom)
            ordre += [e for e in etats.dates(self.d) if e.nom not in {x.nom for x in ordre}]
        debut, noms = datetime.now() - timedelta(days=60), []
        debut -= timedelta(days=debut.weekday())        # les trois la même semaine
        for n, etat in enumerate(ordre):
            noms.append(f"{debut + timedelta(seconds=n):%Y-%m-%d_%H%M%S}_" + etat.nom.split("_", 2)[2])
            etat.chemin.rename(etat.chemin.with_name(noms[-1] + ".zip"))
        coupe = etats.racine(self.d) / f"{noms[2]}.zip"       # le plus récent de la semaine
        coupe.write_bytes(coupe.read_bytes()[:500])
        etats._connus.clear()
        self.assertEqual(stockage._rotation_sauvegardes(self.d / "historique", lecture.lire(self.d).parametres), [])
        self.assertEqual([x["id"] for x in historique.lister(self.d)], [noms[1]])
        self.assertTrue(coupe.exists())
        self.assertTrue(historique.lire(self.d, noms[1]).inv.boites)

    def test_un_etat_aux_octets_abimes_est_ecarte(self):
        """Le .zip est entier, mais le disque en a changé quelques octets."""
        self.renommer("Un")
        self.renommer("Deux")
        etat = etats.dates(self.d)[-1]
        with zipfile.ZipFile(etat.chemin) as z:
            m = z.getinfo(etats.MANIFESTE)
        octets = bytearray(etat.chemin.read_bytes())
        debut = m.header_offset + 30 + len(etats.MANIFESTE)
        octets[debut:debut + m.compress_size] = b"\xff" * m.compress_size
        etat.chemin.write_bytes(octets)
        etats._connus.clear()
        self.assertEqual(len(historique.lister(self.d)), 1)
        self.assertTrue(stockage._abime(etats.Etat(etat.chemin)))

    def restaurables(self):
        """{état: noms de ses boîtes}, relu comme au démarrage."""
        etats._connus.clear()
        return {x["id"]: sorted(b.contenu for b in historique.lire(self.d, x["id"]).inv.boites) for x in historique.lister(self.d)}

    def test_effacer_n_importe_lesquels_n_abime_jamais_ceux_qui_restent(self):
        """Quel que soit l'ordre des départs, et même si les copies de contrôle sont réécrites entre-temps."""
        for nom in ("Un", "Deux", "Un", "Trois"):
            self.renommer(nom)
            application.executer(self.d, lambda c: setattr(c.inv, "nom", f"Labo {nom}{len(etats.dates(self.d))}"), appliquer=True, auteur="Ana")
        attendus = self.restaurables()
        self.assertEqual(len(attendus), 8)
        for rang in (3, 0, 4, 1, 2, 1):
            parti = etats.dates(self.d)[rang]
            stockage._mettre_a_l_abri(self.d, [parti])
            parti.supprimer()
            fichiers.copie(self.d, self.role()).unlink(missing_ok=True)
            attendus.pop(parti.nom)
            self.assertEqual(self.restaurables(), attendus)

    def test_un_etat_complete_par_un_collegue_est_relu(self):
        self.renommer("Un")
        self.renommer("Deux")
        role = self.role()
        premier, second = etats.dates(self.d)
        if second.manifeste()["fichiers"][role]["empreinte"] != premier.manifeste()["suite"][role]:
            premier, second = second, premier       # deux gestes de la même seconde
        voulue = premier.manifeste()["suite"][role]
        self.assertTrue(second.manifeste()["fichiers"][role]["ici"])
        vieux = json.loads(json.dumps(second.manifeste()))
        vieux["fichiers"][role]["ici"] = False
        second._retenir(vieux)          # ce que ce poste en savait avant que le collègue le complète
        premier.supprimer()
        fichiers.copie(self.d, role).unlink(missing_ok=True)
        self.assertIsNotNone(stockage.retrouver_octets(self.d, role, voulue))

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
