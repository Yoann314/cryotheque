"""Mesure le scénario V32 sur un inventaire fictif temporaire."""

import argparse
import json
import math
import platform
import statistics
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

from modeles.generateur.demos import Fabrique, inventaire_vide
from modeles.generateur.ecriture import ecrire_inventaire
from programme import accueil_differe, api, application, lecture, lecture_rapide, metier, pdf_differe, recherche


def scenario(appareils=10, boites_par_appareil=200, tubes_par_boite=25):
    if not (1 <= appareils and 1 <= boites_par_appareil <= 200 and 1 <= tubes_par_boite <= 100):
        raise ValueError("Dimensions du scénario invalides.")
    inv, _ = inventaire_vide()
    fab = Fabrique(inv)
    for i in range(appareils):
        app = fab.appareil_tiroirs(f"Banc {i + 1}", "-80 °C", [20] * 10, gabarit_boite="GB02")
        for j in range(boites_par_appareil):
            boite = fab.boite(app, (None, None, j // 20 + 1, j % 20 + 1),
                              f"Boîte {len(inv.boites) + 1}", detaillee=True)
            for k in range(tubes_par_boite):
                fab.tube(boite, k // 10 + 1, k % 10 + 1, f"Tube {len(inv.tubes) + 1}", "Fictif")
    return inv


def resume(valeurs):
    valeurs = sorted(valeurs)
    return dict(mediane_s=round(statistics.median(valeurs), 4),
                p95_s=round(valeurs[math.ceil(0.95 * len(valeurs)) - 1], 4))


def mesurer(appareils=10, boites=200, tubes=25, repetitions=3, memoire=False):
    if repetitions < 1:
        raise ValueError("Au moins une répétition est requise.")
    if memoire:
        tracemalloc.start()
    try:
        inv = scenario(appareils, boites, tubes)
        mesures = {k: [] for k in ("lecture_froide", "lecture_cache", "recherche", "recherche_service", "ecriture")}

        def chronometrer(nom, action):
            debut = perf_counter()
            resultat = action()
            mesures[nom].append(perf_counter() - debut)
            return resultat

        with TemporaryDirectory(prefix="cryo-recette-performance-") as dossier:
            ecrire_inventaire(inv, Path(dossier))
            for i in range(repetitions):
                lot = chronometrer("lecture_froide", lambda: lecture.lire(dossier))
                lecture_rapide.lire_lot(dossier)
                chronometrer("lecture_cache", lambda: lecture_rapide.lire_lot(dossier))
                chronometrer("recherche", lambda: recherche.chercher(lot.inv, "Tube 1"))
                api.chercher(dossier, "Tube 1")
                chronometrer("recherche_service", lambda: api.chercher(dossier, "Tube 1"))
                chronometrer("ecriture", lambda: application.executer(
                    dossier, lambda c: metier.ajouter_tubes(c.inv, inv.boites[0].id, [f"Témoin {i}"]) and None,
                    appliquer=True, auteur="Banc", pdf_en_arriere=True))
                while pdf_differe.statut(dossier)["en_cours"] or accueil_differe.en_attente():
                    sleep(0.05)
            resultat = dict(appareils=appareils, boites=len(inv.boites), tubes=len(inv.tubes),
                            repetitions=repetitions, systeme=platform.platform(),
                            python=platform.python_version(),
                            mesures={k: resume(v) for k, v in mesures.items()},
                            images_par_seconde=None)
            try:
                import resource
                pic = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                resultat["pic_memoire_processus_octets"] = pic if platform.system() == "Darwin" else pic * 1024
            except ImportError:
                pass
            if memoire:
                resultat["pic_memoire_python_octets"] = tracemalloc.get_traced_memory()[1]
                resultat["temps_avec_tracage_memoire"] = True
            return resultat
    finally:
        if memoire:
            tracemalloc.stop()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repetitions", type=int, default=3)
    p.add_argument("--memoire", action="store_true", help="mesurer aussi le pic Python, avec surcoût")
    a = p.parse_args()
    print(json.dumps(mesurer(repetitions=a.repetitions, memoire=a.memoire), ensure_ascii=False, indent=2))
