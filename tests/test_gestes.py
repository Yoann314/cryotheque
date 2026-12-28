"""Le carnet des gestes : notés d'abord, dans les classeurs ensuite, jamais perdus ni faits deux fois."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from openpyxl import load_workbook

from programme import api, application, attente, gestes, lecture_rapide, metier, serveur, stockage
from programme.erreurs import Erreur
from tests.test_fluidite import FauxReseau
from tests.test_socle import Base as Socle

RACINE = Path(__file__).resolve().parent.parent


class Base(Socle):
    def setUp(self):
        super().setUp()
        self.n = 0
        self.session = application.SessionAnnulation()
        api.agir(self.d, dict(action="renommer_inventaire", parametres=dict(nom="Labo"), appliquer=True), "Ana")
        self.carnet = gestes.Carnet(self.d)
        for nom, valeur in (("CALME", 60), ("PLAFOND", 90), ("ESSAI", .2), ("RELAIS", .1)):
            m = mock.patch.object(gestes, nom, valeur)
            m.start()
            self.addCleanup(m.stop)
        # Rien ne part tout seul : chaque test dit quand les classeurs se mettent à jour.
        m = mock.patch.object(gestes.Carnet, "_echeance", lambda c: 0 if c.presse else c.prochain if c.blocage else time.monotonic() + 60)
        m.start()
        self.addCleanup(m.stop)
        m = mock.patch("programme.pdf_differe.demander")
        m.start()
        self.addCleanup(m.stop)
        self.addCleanup(self.ranger)

    def ranger(self):
        self.carnet.gestes = []
        attente.poser(self.d, None)

    def noter(self, action, _auteur="Ana", _carnet=None, _client=None, **parametres):
        self.n += 1
        carnet = _carnet or self.carnet
        demande = dict(action=action, parametres=parametres, etat=True)
        demande["apercu"] = api.agir_session(self.d, demande, _auteur, self.session)["apercu"]
        return carnet.noter(dict(demande, appliquer=True, client_operation_id=_client or f"g{self.n}"), _auteur, self.session)

    def noms(self):
        with attente.sur_disque():
            return {b.id: b.contenu for b in lecture_rapide.consulter(self.d)[1].apres.boites}

    def boites(self):
        return [b.id for b in self.etat().apres.boites]

    def journal(self):
        return [l["operation"] for l in stockage.lire_journal(self.d)]

    def panne(self):
        """Le programme s'arrête net : rien n'est rangé, le verrou reste."""
        self.carnet.gestes, self.carnet.presse = [], False
        if self.carnet.fichier:         # le système ferme les fichiers d'un programme arrêté ; Windows n'efface pas un fichier ouvert
            self.carnet._fermer_fichier()
        attente.poser(self.d, None)
        self.carnet = gestes.Carnet(self.d)
        verrou = self.d / stockage.NOM_VERROU
        if verrou.exists():
            v = json.loads(verrou.read_text())
            verrou.write_text(json.dumps(dict(v, pid=2 ** 22 + 12345)))        # ce programme-là ne tourne plus


class Noter(Base):
    def test_note_tout_de_suite_et_ecrit_ensuite_en_une_fois(self):
        boite, avant = self.boites()[0], self.octets()
        for k in range(4):
            fait = self.noter("modifier", boite=boite, contenu=f"Nom {k}")
            self.assertTrue(fait["applique"])
        self.assertEqual(self.octets(), avant, "les classeurs n'ont pas encore bougé")
        self.assertEqual(self.boite(boite).contenu, "Nom 3", "l'inventaire, lui, a changé")
        self.assertEqual(lecture_rapide.etat(self.d)["boites"][boite]["contenu"], "Nom 3")
        self.assertEqual(self.carnet.etat()["actions"][0]["titre"], "Nom 0")
        with mock.patch("programme.stockage.publier", wraps=stockage.publier) as publier:
            self.carnet.vider()
        self.assertEqual(publier.call_count, 1)
        self.assertEqual(self.noms()[boite], "Nom 3")
        self.assertFalse((self.d / stockage.NOM_VERROU).exists())
        self.assertEqual([l for l in self.journal() if l.startswith("OP-CLIENT-")], [f"OP-CLIENT-g{k}" for k in range(1, 5)])
        self.assertEqual(self.etat().apres.revision, fait["revision"])
        self.assertEqual(self.carnet.chemin.stat().st_size, 0)
        self.assertEqual(self.carnet.etat()["actions"], [])
        self.assertEqual(self.carnet.etat()["derniere"]["nombre"], 4)

    def test_l_etat_annonce_est_celui_qui_se_relit(self):
        """Tout ce que le carnet annonce avant d'écrire se retrouve à l'identique dans les classeurs."""
        b = self.boites()
        self.noter("ajouter_tag", nom="Nouveau tag", categorie="Personne")
        self.noter("modifier", boite=b[0], contenu="Un", remarques="essai : à garder\nsur deux lignes ")
        self.noter("retirer", boite=b[1])
        self.noter("creer_appareil", description=dict(nom="Neuf", type="vertical", allure="frigo", temperature="+4 °C",
                                                      etages=[dict(disposition="ouverte", places=4)]))
        neuf = next(a.id for a in self.etat().apres.appareils if a.nom == "Neuf")
        self.noter("modifier_appareil", appareil=neuf, nom="Renommé", piece="Couloir")
        prevu = self.carnet.suite.instantane.empreinte
        etat_prevu = lecture_rapide.etat(self.d)
        self.carnet.vider()
        relu = api._instantane_session(self.d)
        for nom in ("corbeille", "mouvements", "a_verifier"):
            self.assertEqual(json.dumps(getattr(self.session.annulations[-1]["apres"], nom), default=str),
                             json.dumps(getattr(relu, nom), default=str), nom)
        self.assertEqual(relu.empreinte, prevu)
        etat = lecture_rapide.etat(self.d)
        for cle in etat:
            if cle not in ("verrou", "pdf_etat", "excel_ouvert", "annulation"):
                self.assertEqual(json.dumps(etat[cle], default=str), json.dumps(etat_prevu[cle], default=str), cle)

    def test_annuler_dans_le_carnet_puis_dans_les_classeurs(self):
        b, avant = self.boites()[0], api._instantane_session(self.d).empreinte
        self.noter("modifier", boite=b, contenu="Un")
        self.noter("modifier", boite=b, contenu="Deux")
        self.assertTrue(self.noter("annuler")["applique"])
        self.assertEqual(self.boite(b).contenu, "Un")
        self.assertTrue(self.noter("retablir")["applique"])
        self.assertTrue(self.noter("annuler")["applique"])
        self.carnet.vider()
        self.assertEqual(self.noms()[b], "Un")
        # Le geste suivant à annuler est déjà dans les classeurs : il se défait en les récrivant.
        self.assertIsNone(self.noter("annuler"))
        self.assertTrue(api.agir_session(self.d, dict(action="annuler", appliquer=True), "Ana", self.session)["applique"])
        self.assertEqual(api._instantane_session(self.d).empreinte, avant)
        for _ in range(2):
            api.agir_session(self.d, dict(action="retablir", appliquer=True), "Ana", self.session)
        self.assertEqual(self.noms()[b], "Deux")

    def test_une_ecriture_directe_passe_apres_les_gestes_notes(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Noté")
        fait = api.agir_session(self.d, dict(action="modifier", parametres=dict(boite=b[1], contenu="Direct"), appliquer=True),
                                "Ana", self.session)
        self.assertTrue(fait["applique"])
        self.assertEqual((self.noms()[b[0]], self.noms()[b[1]]), ("Noté", "Direct"))
        self.assertEqual(self.carnet.gestes, [])

    def test_un_geste_envoye_deux_fois_ne_se_fait_qu_une_fois(self):
        boite = self.boites()[0]
        un = self.noter("modifier", boite=boite, contenu="Un", _client="meme")
        demande = dict(action="modifier", parametres=dict(boite=boite, contenu="Un"), appliquer=True, client_operation_id="meme")
        self.assertEqual(self.carnet.noter(demande, "Ana", self.session)["operation"], un["operation"])
        self.carnet.vider()
        neuve = application.SessionAnnulation()        # le programme a redémarré entre-temps
        self.assertTrue(self.carnet.noter(demande, "Ana", neuve)["applique"])
        self.assertEqual(self.journal().count("OP-CLIENT-meme"), 1)
        self.assertIsNotNone(stockage.lire_operation_client(self.d, "meme"))
        self.assertIsNone(stockage.lire_operation_client(self.d, "jamais"))

    def test_deux_personnes_gardent_chacune_leur_nom(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="D'Ana")
        self.noter("modifier", _auteur="Bob", boite=b[1], contenu="De Bob")
        self.carnet.vider()
        qui = {l["operation"]: l["auteur"] for l in stockage.lire_journal(self.d)}
        self.assertEqual((qui["OP-CLIENT-g1"], qui["OP-CLIENT-g2"]), ("Ana", "Bob"))


class Pannes(Base):
    def test_programme_ferme_net_les_gestes_reviennent(self):
        b = self.boites()
        for k in range(3):
            self.noter("modifier", boite=b[k], contenu=f"Gardé {k}")
        self.noter("annuler")
        self.panne()
        self.assertNotEqual(self.noms()[b[0]], "Gardé 0")
        self.assertTrue(self.carnet.reprendre("Bob"))
        self.assertEqual(self.boite(b[0]).contenu, "Gardé 0", "montré avant même d'être écrit")
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:2]], ["Gardé 0", "Gardé 1"])
        self.assertNotEqual(self.noms()[b[2]], "Gardé 2")
        ligne = next(l for l in stockage.lire_journal(self.d) if l["operation"] == "OP-CLIENT-g1")
        self.assertEqual(ligne["auteur"], "Ana", "sous le nom de qui l'a fait")
        self.assertEqual([p.name for p in (self.d / "historique" / "gestes").glob("*.jsonl")], [self.carnet.chemin.name])

    def test_coupe_a_chaque_etape_de_l_ecriture(self):
        """Le programme meurt après chaque fichier posé : à la reprise, tout y est, une seule fois."""
        for coupure in range(1, 40):
            with self.subTest(coupure=coupure):
                b, nom = self.boites()[0], f"Coupé {coupure}"
                numero = f"coupe{coupure}"
                self.noter("modifier", boite=b, contenu=nom, _client=numero)
                self.noter("modifier", boite=self.boites()[1], contenu=nom + " bis", _client=numero + "b")
                compte, verrou, fini = [0], threading.Lock(), [True]

                def couper(vrai):
                    def geste(*a, **k):
                        with verrou:
                            compte[0] += 1
                            if compte[0] >= coupure:
                                fini[0] = False
                                raise KeyboardInterrupt
                        return vrai(*a, **k)
                    return geste
                with mock.patch("programme.stockage.remplacer", couper(stockage.remplacer)), \
                        mock.patch("programme.stockage._ecrire_sur", couper(stockage._ecrire_sur)), \
                        attente.sur_disque():
                    lot, lu = self.carnet._premiers()
                    try:
                        application.ecrire_ensemble(self.d, self.carnet.tenu, lu, lot[-1].apres,
                                                    [l for g in lot for l in g.lignes], "Ana", lot[0].operation,
                                                    lot[-1].reponse["revision"], lot[-1].photos)
                    except KeyboardInterrupt:
                        pass
                self.panne()
                stockage.avec_reprise(self.d, "Ana", lambda: application.consulter(self.d))
                self.carnet.reprendre("Ana")
                self.carnet.vider()
                self.assertEqual(self.noms()[b], nom)
                self.assertEqual(self.noms()[self.boites()[1]], nom + " bis")
                faites = [(l["operation"], l["effet"]) for l in stockage.lire_journal(self.d) if numero in l["operation"]]
                self.assertEqual(len(faites), len(set(faites)))
                self.assertEqual({o for o, _e in faites}, {f"OP-CLIENT-{numero}", f"OP-CLIENT-{numero}b"})
                self.assertFalse(stockage.interrompu(self.d))
            if fini[0]:
                break
        self.assertGreater(coupure, 8)
        self.assertTrue(fini[0], "toutes les étapes ont été coupées")

    def test_une_ligne_coupee_ne_compte_pas(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Entier")
        self.noter("modifier", boite=b[1], contenu="Coupé en route")
        chemin = self.carnet.chemin
        self.panne()
        chemin.write_bytes(chemin.read_bytes()[:-30])
        self.carnet.reprendre("Ana")
        self.carnet.vider()
        self.assertEqual(self.noms()[b[0]], "Entier")
        self.assertNotEqual(self.noms()[b[1]], "Coupé en route")

    def test_reseau_coupe_rien_n_est_annonce_enregistre(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Avant la coupure")
        with mock.patch("programme.gestes.os.fsync", side_effect=OSError("coupé")):
            with self.assertRaises(Erreur) as vu:
                self.noter("modifier", boite=b[1], contenu="Pendant")
        self.assertEqual(vu.exception.code, "RESEAU")
        self.assertNotEqual(self.boite(b[1]).contenu, "Pendant")
        self.noter("modifier", boite=b[2], contenu="Après")
        self.panne()
        self.carnet.reprendre("Ana")
        self.carnet.vider()
        self.assertEqual((self.noms()[b[0]], self.noms()[b[2]]), ("Avant la coupure", "Après"))

    def test_un_geste_impossible_n_arrete_pas_les_autres(self):
        self.un_geste_impossible(ZeroDivisionError("panne du programme"))

    def test_un_geste_refuse_a_l_ecriture_non_plus(self):
        self.un_geste_impossible(Erreur("FICHIERS_INVALIDES", "Cette boîte ne peut pas s'écrire."))

    def test_un_dossier_malade_ne_fait_perdre_aucun_geste(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Un")
        self.noter("modifier", boite=b[1], contenu="Deux")
        malade = Erreur("FICHIERS_INVALIDES", "Un journal d'opération est un lien symbolique.")
        with mock.patch.object(stockage, "octets_sains", side_effect=malade):
            for _ in range(4):
                with self.assertRaises(Erreur):
                    self.carnet.vider(20)
        self.assertEqual(self.carnet.etat("Ana")["refus"], [])
        self.assertEqual(len(self.carnet.gestes), 2)
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:2]], ["Un", "Deux"])

    def un_geste_impossible(self, panne):
        b, vraie = self.boites(), application.ecrire_ensemble

        def ecrire(dossier, verrou, lu, cible, lignes, *a):
            if any(l["apres"] == "Poison" for l in lignes):
                raise panne
            return vraie(dossier, verrou, lu, cible, lignes, *a)
        self.noter("modifier", boite=b[0], contenu="Un")
        self.noter("modifier", boite=b[1], contenu="Poison")
        self.noter("modifier", boite=b[2], contenu="Trois")
        with mock.patch("programme.application.ecrire_ensemble", ecrire):
            self.carnet.vider(60)
        self.assertEqual((self.noms()[b[0]], self.noms()[b[2]]), ("Un", "Trois"))
        self.assertNotEqual(self.noms()[b[1]], "Poison")
        refus = self.carnet.etat("Ana")["refus"]
        self.assertEqual([r["titre"] for r in refus], ["Poison"])
        autre = gestes.Carnet(self.d)       # montré aussi à la prochaine ouverture, jusqu'à ce qu'on l'ait vu
        autre.reprendre("Bob")
        self.assertEqual(len(autre.etat("Ana")["refus"]), 1)
        self.assertEqual(autre.etat("Bob")["refus"], [])        # celle d'une autre personne : à elle de la voir
        autre.oublier_refus("Bob")
        self.assertEqual(len(autre.etat("Ana")["refus"]), 1)
        self.assertEqual(autre.oublier_refus("Ana")["refus"], [])
        self.assertFalse((self.d / "historique" / "gestes" / gestes.REFUS).exists())


class Excel(Base):
    def test_une_saisie_faite_dans_excel_entre_temps_est_gardee(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Au logiciel")
        self.taper_plan(self.adresse(b[1]), "Dans Excel")
        self.noter("modifier", boite=b[2], contenu="Encore au logiciel")
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:3]], ["Au logiciel", "Dans Excel", "Encore au logiciel"])
        self.assertEqual(self.carnet.etat("Ana")["refus"], [])

    def test_le_meme_champ_change_dans_excel_n_est_pas_ecrase(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Au logiciel")
        self.noter("modifier", boite=b[1], contenu="Sans rapport")
        with attente.sur_disque():
            self.taper_plan(self.adresse(b[0]), "Dans Excel")
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:2]], ["Dans Excel", "Sans rapport"])
        self.assertEqual([r["titre"] for r in self.carnet.etat("Ana")["refus"]], ["Au logiciel"])

    def test_classeur_ouvert_les_gestes_attendent_sa_fermeture(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Attend")
        details = next(p for p in self.d.glob("D*tails.xlsx"))
        temoin = details.with_name("~$" + details.name)
        temoin.write_text("")
        with self.assertRaises(Erreur) as vu:
            self.carnet.vider()
        self.assertEqual(vu.exception.code, "EXCEL_OUVERT")
        self.assertEqual(self.carnet.etat()["blocage"]["code"], "EXCEL_OUVERT")
        self.assertFalse((self.d / stockage.NOM_VERROU).exists(), "un collègue peut travailler pendant ce temps")
        self.assertEqual(self.boite(b[0]).contenu, "Attend")
        with self.assertRaises(Erreur):
            self.noter("modifier", boite=b[1], contenu="Refusé tout de suite")
        temoin.unlink()
        fin = time.monotonic() + 20
        while self.carnet.gestes and time.monotonic() < fin:
            time.sleep(.05)
        self.assertEqual(self.noms()[b[0]], "Attend", "écrit tout seul dès la fermeture")

    def test_type_renomme_deux_fois_autour_d_une_ecriture(self):
        nom = self.etat().apres.types[0]["nom"]
        self.noter("renommer_type", type=nom, nom="Renommé une fois")
        premier = list(self.carnet.gestes)
        with attente.sur_disque():
            lot, lu = self.carnet._premiers()
            application.ecrire_ensemble(self.d, self.carnet.tenu, lu, lot[-1].apres, [l for g in lot for l in g.lignes],
                                        "Ana", lot[0].operation, lot[-1].reponse["revision"], lot[-1].photos)
            reel = lecture_rapide.consulter(self.d)
        self.noter("renommer_type", type="Renommé une fois", nom="Renommé deux fois")
        self.carnet._ranger(premier, reel, 1)
        self.carnet.en_route = 0
        self.carnet.vider()
        with attente.sur_disque():
            types = [t["nom"] for t in lecture_rapide.consulter(self.d)[1].apres.types]
        self.assertIn("Renommé deux fois", types)
        self.assertNotIn("Renommé une fois", types)
        self.assertNotIn(nom, types)


class DeuxPostes(Base):
    def autre(self, code):
        """Le même inventaire, ouvert par un autre programme."""
        return subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path\n"
                                 "from programme import api, application, gestes, metier, stockage\nd = Path(sys.argv[2])\n" + code,
                                 str(RACINE), str(self.d)], stdout=subprocess.PIPE, text=True)

    def test_un_collegue_obtient_la_main_sans_attendre_le_calme(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Le mien")
        self.assertTrue((self.d / stockage.NOM_VERROU).exists())
        debut = time.monotonic()
        p = self.autre(f"application.executer(d, lambda c: metier.modifier(c.inv, {b[1]!r}, contenu='Le sien'), appliquer=True, auteur='Bob')\nprint('fait')")
        self.assertIn("fait", p.communicate(timeout=40)[0])
        self.assertLess(time.monotonic() - debut, 20)
        self.assertEqual([self.noms()[i] for i in b[:2]], ["Le mien", "Le sien"])
        self.assertFalse((self.d / "historique" / "gestes" / stockage.DEMANDE).exists())
        self.noter("modifier", boite=b[2], contenu="La suite")
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:3]], ["Le mien", "Le sien", "La suite"])

    def test_tue_net_puis_repris_par_un_autre_poste(self):
        b = self.boites()
        p = self.autre("s = application.SessionAnnulation(); c = gestes.de(d)\nimport os, signal\n"
                       f"for k, i in enumerate({b[:3]!r}):\n"
                       "    c.noter(dict(action='modifier', parametres=dict(boite=i, contenu=f'Avant la panne {k}'), appliquer=True,"
                       " client_operation_id=f'p{k}'), 'Ana', s)\n"
                       "print('noté', flush=True)\nos.kill(os.getpid(), signal.SIGKILL)")
        self.assertIn("noté", p.communicate(timeout=40)[0])
        self.assertNotIn("Avant la panne 0", self.noms().values())
        self.assertTrue(self.carnet.reprendre("Bob"))
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:3]], [f"Avant la panne {k}" for k in range(3)])

    def test_verrou_repris_pendant_une_veille(self):
        b = self.boites()
        self.noter("modifier", boite=b[0], contenu="Avant la veille")
        (self.d / stockage.NOM_VERROU).unlink()
        with attente.sur_disque():
            application.executer(self.d, lambda c: metier.modifier(c.inv, b[1], contenu="Pendant la veille"), appliquer=True, auteur="Bob")
        self.carnet.vus = 0
        self.noter("modifier", boite=b[2], contenu="Au réveil")
        self.carnet.vider()
        self.assertEqual([self.noms()[i] for i in b[:3]], ["Avant la veille", "Pendant la veille", "Au réveil"])


class Photos(Base):
    """La photo d'un objet parti à la corbeille ou aux archives l'y attend, même si tout s'est fait d'un trait."""
    P = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    def photo(self, boite):
        self.assertTrue(self.noter("modifier_photo_boite", boite=boite, photo=self.P)["applique"])

    def gardees(self):
        with attente.sur_disque():
            return lecture_rapide.consulter(self.d)[0]

    def test_photo_puis_corbeille_dans_le_meme_groupe(self):
        ancienne = self.boites()[0]
        self.photo(ancienne)
        self.noter("retirer", boite=ancienne)
        inv = self.etat().apres
        appareil, cle = metier.places_libres(inv, None)[0]
        self.noter("ranger", contenu="Aussitôt jetée", ou=metier.adresse_de(inv, appareil.id, cle))
        neuve = next(b.id for b in self.etat().apres.boites if b.contenu == "Aussitôt jetée")
        self.photo(neuve)
        self.noter("retirer", boite=neuve)
        self.carnet.vider()
        self.assertEqual(set(self.gardees().photos_boites), {ancienne, neuve})
        for ident in (ancienne, neuve):
            self.assertTrue(self.noter("restaurer", id=ident)["applique"])
        self.carnet.vider()
        self.assertEqual(set(self.gardees().photos_boites), {ancienne, neuve})

    def test_photo_puis_archives_dans_le_meme_groupe(self):
        b = self.etat().apres.boites[0]
        self.photo(b.id)
        self.noter("modifier_photo_appareil", appareil=b.appareil, photo=self.P)
        self.assertTrue(self.noter("archiver_appareil", appareil=b.appareil, avec_contenu=True)["applique"])
        self.carnet.vider()
        lot = self.gardees()
        self.assertEqual((set(lot.photos_boites), set(lot.photos_appareils)), ({b.id}, {b.appareil}))


class MemeAdresse(Base):
    def test_tube_deplace_puis_boites_echangees(self):
        """Le tube retrouve l'adresse du départ, dans une autre boîte : les classeurs doivent le savoir."""
        inv = self.etat().apres
        tube = next(t for t in inv.tubes if t.boite)
        depart, arrivee = tube.boite, next(b.id for b in inv.boites if b.id != tube.boite and b.gabarit == next(
            x.gabarit for x in inv.boites if x.id == tube.boite))
        self.assertTrue(self.noter("deplacer_tube", tube=tube.id, boite=arrivee)["applique"])
        inv = self.etat().apres
        self.assertTrue(self.noter("deplacer", boite=arrivee, echanger=True, vers=metier.adresse(
            inv, next(b for b in inv.boites if b.id == depart)))["applique"])
        self.carnet.vider()
        with attente.sur_disque():
            self.assertEqual(next(t.boite for t in self.etat().apres.tubes if t.id == tube.id), arrivee)

    def test_variable_dont_le_nom_ressemble_a_une_formule(self):
        tube = self.etat().apres.tubes[0]
        self.noter("ajouter_type", nom="Essai")
        self.noter("ajouter_champ", type="Essai", libelle="=1+118", genre="texte")
        cle = next(t for t in self.etat().apres.types if t["nom"] == "Essai")["champs"][-1]["cle"]
        self.assertTrue(self.noter("modifier_tube", tube=tube.id, type="Essai", champs={cle: "Lysat"})["applique"])
        self.carnet.vider()
        with attente.sur_disque():
            self.assertEqual(next(t.champs.get(cle) for t in self.etat().apres.tubes if t.id == tube.id), "Lysat")


class Rangement(Base):
    """L'historique se range une fois l'enregistrement annoncé, sans rendre le verrou ni retenir les gestes suivants."""

    def test_apres_l_annonce_et_sans_perdre_le_geste_qui_arrive(self):
        b, vus = self.boites(), {}

        def ranger(*_a):
            if vus:
                return
            vus["annonce"], vus["tenu"] = self.carnet.etat()["actions"], bool(self.carnet.tenu)
            fil = threading.Thread(target=lambda: vus.update(note=self.noter("modifier", boite=b[1], contenu="Pendant")))
            fil.start()
            fil.join(10)
            vus["encore"] = bool(self.carnet.tenu)
        with mock.patch.object(stockage, "entretenir_historique", ranger):
            self.noter("modifier", boite=b[0], contenu="Avant")
            self.carnet.vider()
        self.assertEqual(vus["annonce"], [], "déjà annoncé comme enregistré")
        self.assertTrue(vus["tenu"] and vus["encore"] and vus["note"]["applique"])
        self.assertEqual([self.noms()[b[0]], self.noms()[b[1]]], ["Avant", "Pendant"])
        self.assertIsNone(self.carnet.tenu, "le verrou est rendu à la fin")

    def test_l_ecriture_directe_attend_la_fin_du_rangement(self):
        libre, ordre = threading.Event(), []

        def ranger(*_a):
            libre.wait(5)
            ordre.append("rangé")
        with mock.patch.object(stockage, "entretenir_historique", ranger):
            self.noter("modifier", boite=self.boites()[0], contenu="Un")
            fil = threading.Thread(target=self.carnet.vider)
            fil.start()
            while self.carnet.gestes:
                time.sleep(.01)
            threading.Timer(.2, libre.set).start()
            self.carnet.vider()
            ordre.append("suite")
            fil.join(5)
        self.assertEqual(ordre, ["rangé", "suite"])


class Fermer(Base):
    def test_fermer_ecrit_tout_et_ne_laisse_rien(self):
        b = self.boites()[0]
        self.noter("modifier", boite=b, contenu="Fermé aussitôt")
        self.carnet.fermer()
        self.assertEqual(self.noms()[b], "Fermé aussitôt")
        self.assertEqual(list((self.d / "historique" / "gestes").iterdir()), [])
        self.assertFalse((self.d / stockage.NOM_VERROU).exists())

    def test_fermer_quand_excel_bloque_garde_les_gestes_pour_la_prochaine_fois(self):
        b = self.boites()[0]
        self.noter("modifier", boite=b, contenu="Pour demain")
        details = next(self.d.glob("D*tails.xlsx"))
        temoin = details.with_name("~$" + details.name)
        temoin.write_text("")
        self.carnet.fermer()
        self.carnet.gestes = []
        attente.poser(self.d, None)
        temoin.unlink()
        self.carnet = gestes.Carnet(self.d)
        self.assertTrue(self.carnet.reprendre("Ana"))
        self.carnet.vider()
        self.assertEqual(self.noms()[b], "Pour demain")


class Serveur(Base):
    """Par les demandes de la page, telles que le navigateur les envoie."""

    def setUp(self):
        super().setUp()
        gestes._carnets.clear()
        self.addCleanup(gestes._carnets.clear)
        self.ordinateur = self.ouvrir()

    def disque(self, boite):
        return self.noms()[boite]

    def ouvrir(self, **p):
        recu = {}

        def faux(_adresse, gestionnaire):
            recu["gestionnaire"] = gestionnaire
            return SimpleNamespace(server_port=8000, server_address=("127.0.0.1", 8000), ferme=False, shutdown=lambda: None)
        with mock.patch.object(serveur, "Serveur", faux):
            httpd = serveur.creer(self.d, "Ana", **p)
        httpd.gestionnaire = recu["gestionnaire"]
        return httpd

    def demander(self, chemin, corps=None, httpd=None):
        httpd = httpd or self.ordinateur
        octets = b"" if corps is None else json.dumps(corps).encode()
        lignes = [f"{'GET' if corps is None else 'POST'} {chemin} HTTP/1.0", "Host: 127.0.0.1:8000",
                  f"X-Cryotheque: {httpd.jeton}", *([f"Content-Length: {len(octets)}"] if octets else [])]
        reseau = FauxReseau(("\r\n".join(lignes) + "\r\n\r\n").encode() + octets)
        httpd.gestionnaire(reseau, ("127.0.0.1", 1), httpd)
        tete, _, recu = reseau.sortie.getvalue().partition(b"\r\n\r\n")
        return int(tete.split()[1]), json.loads(recu) if recu else None

    def modifier(self, boite, contenu, ident, httpd=None):
        return self.demander("/api/action", dict(action="modifier", parametres=dict(boite=boite, contenu=contenu),
                                                 appliquer=True, client_operation_id=ident), httpd)

    def test_repond_avant_les_classeurs_et_la_page_montre_tout(self):
        b = self.boites()[0]
        avant = self.demander("/api/etat")[1]["revision"]
        statut, r = self.modifier(b, "Par la page", "p1")
        self.assertEqual((statut, r["applique"]), (200, True))
        self.assertNotEqual(self.disque(b), "Par la page")
        etat = self.demander("/api/etat")[1]
        self.assertEqual(etat["boites"][b]["contenu"], "Par la page")
        self.assertGreater(etat["revision"], avant)
        suivi = self.demander("/api/ecritures")[1]
        self.assertEqual([(a["id"], a["titre"]) for a in suivi["actions"]], [("p1", "Par la page")])
        self.assertGreater(suivi["reste"], 0)
        self.assertTrue(self.demander("/api/action", dict(recu="p1"))[1]["applique"])
        self.assertFalse(self.demander("/api/action", dict(recu="jamais"))[1]["applique"])
        self.assertEqual(self.modifier(b, "Par la page", "p1")[1]["operation"], r["operation"])      # envoyé deux fois
        gestes.fermer()
        self.assertEqual(self.disque(b), "Par la page")
        self.assertEqual(self.demander("/api/ecritures")[1]["actions"], [])
        self.assertTrue(self.demander("/api/action", dict(recu="p1"))[1]["applique"])

    def test_annuler_aussitot_vise_le_dernier_geste_parti(self):
        b, vrai, fils = self.boites(), gestes.Carnet.noter, []

        def lent(*a, **p):
            time.sleep(.3)          # le serveur de l'équipe
            return vrai(*a, **p)
        with mock.patch.object(gestes.Carnet, "noter", lent):
            for k in range(3):
                fils.append(threading.Thread(target=self.modifier, args=(b[k], f"Vite {k}", f"v{k}")))
                fils[-1].start()
                time.sleep(.05)
            essai = self.demander("/api/action", dict(action="annuler", parametres={}))[1]
        for f in fils:
            f.join(20)
        statut, r = self.demander("/api/action", dict(action="annuler", parametres={}, appliquer=True, apercu=essai["apercu"],
                                                      client_operation_id="v-annuler"))
        self.assertEqual((statut, r.get("applique")), (200, True), r)
        noms = self.demander("/api/etat")[1]["boites"]
        self.assertEqual([noms[i]["contenu"].startswith("Vite") for i in b[:3]], [True, True, False])

    def test_annuler_par_la_page(self):
        b = self.boites()[0]
        avant = self.disque(b)
        self.modifier(b, "Un", "a1")
        self.modifier(b, "Deux", "a2")
        for k, attendu in enumerate(("Un", avant)):
            self.assertEqual(self.demander("/api/action", dict(action="annuler", appliquer=True, client_operation_id=f"z{k}"))[0], 200)
            self.assertEqual(self.demander("/api/etat")[1]["boites"][b]["contenu"], attendu)
        gestes.fermer()
        self.assertEqual(self.disque(b), avant)

    def test_le_telephone_partage_le_carnet(self):
        b = self.boites()
        self.modifier(b[0], "De l'ordinateur", "o1")
        telephone = self.ouvrir(verrou=threading.Lock(), vie=dict(derniere=None, fermeture=None))
        self.assertEqual(self.demander("/api/etat", httpd=telephone)[1]["boites"][b[0]]["contenu"], "De l'ordinateur")
        self.modifier(b[1], "Du téléphone", "t1", telephone)
        self.assertEqual(self.demander("/api/etat")[1]["boites"][b[1]]["contenu"], "Du téléphone")
        gestes.fermer()
        self.assertEqual([self.disque(x) for x in b[:2]], ["De l'ordinateur", "Du téléphone"])

    def test_page_fermee_aussitot_le_programme_finit_avant_de_s_arreter(self):
        b, arrets = self.boites()[0], []
        self.modifier(b, "Fermé aussitôt", "f1")
        self.ordinateur.shutdown = lambda: arrets.append(self.disque(b))
        self.ordinateur.vie.update(derniere=1.0, fermeture=1.0)
        with mock.patch.object(serveur.time, "sleep"), mock.patch("builtins.print"):
            serveur._surveiller(self.ordinateur)
        self.assertEqual(arrets, ["Fermé aussitôt"])
        self.assertEqual(list((self.d / "historique" / "gestes").iterdir()), [])

    def test_ordinateur_eteint_puis_rouvert(self):
        b = self.boites()[0]
        self.modifier(b, "Avant la coupure", "e1")
        self.carnet = gestes.de(self.d)
        self.panne()
        gestes._carnets.clear()
        self.assertNotEqual(self.disque(b), "Avant la coupure")
        rouvert = self.ouvrir()
        rouvert.reprendre("Ana")
        self.assertEqual(self.demander("/api/etat", httpd=rouvert)[1]["boites"][b]["contenu"], "Avant la coupure")
        gestes.fermer()
        self.assertEqual(self.disque(b), "Avant la coupure")

    def test_une_action_directe_passe_apres_celles_du_carnet(self):
        b = self.boites()[0]
        self.modifier(b, "D'abord", "d1")
        with mock.patch.object(gestes.Carnet, "noter", return_value=None):
            self.assertTrue(self.modifier(b, "Ensuite", "d2")[1]["applique"])
        self.assertEqual(self.disque(b), "Ensuite")
        self.assertEqual(self.demander("/api/ecritures")[1]["derniere"]["ids"], ["d2"])

    def test_vu_et_maintenant(self):
        b = self.boites()[0]
        self.modifier(b, "Tout de suite", "m1")
        self.assertEqual(self.demander("/api/ecritures", dict(action="maintenant"))[0], 200)
        fin = time.monotonic() + 20
        while self.demander("/api/ecritures")[1]["actions"] and time.monotonic() < fin:
            time.sleep(.05)
        self.assertEqual(self.disque(b), "Tout de suite")
        self.assertEqual(self.demander("/api/ecritures", dict(action="vu"))[1]["refus"], [])
        self.assertEqual(self.demander("/api/ecritures", dict(action="autre"))[0], 409)


if __name__ == "__main__":
    unittest.main()
