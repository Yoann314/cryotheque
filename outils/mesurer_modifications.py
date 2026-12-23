"""Mesure les écritures sur des inventaires synthétiques temporaires."""

import argparse
from collections import defaultdict
from contextlib import ExitStack
import json
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

from modeles.generateur.demos import Fabrique
from modeles.generateur.ecriture import ecrire_inventaire
from programme import accueil_differe, application, excel, metier, pdf_differe, stockage
from outils.mesurer_inventaire import construire


def mesurer(nombre):
    inv = construire(nombre)
    fab = Fabrique(inv)
    fab.pris.update(o.id for groupe in (inv.appareils, inv.etages, inv.racks, inv.tiroirs, inv.boites, inv.tubes)
                    for o in groupe)
    app = fab.appareil_tiroirs("Banc opérations", "-80 °C", [2], gabarit_boite="GB02")
    source = fab.boite(app, (None, None, 1, 1), "Source", detaillee=True)
    cible = fab.boite(app, (None, None, 1, 2), "Destination", detaillee=True)
    tube = fab.tube(source, 1, 1, "Tube témoin", "Fictif", type_tube=inv.g_boite("GB02")["types"][0])
    mesures = []
    with TemporaryDirectory(prefix="cryo-mesure-operations-") as dossier:
        ecrire_inventaire(inv, dossier)
        for nom, action in (
            ("création", lambda i: metier.ajouter_tubes(i, source.id, ["Tube ajouté"])),
            ("renommage", lambda i: metier.modifier_tube(i, tube.id, nom="Tube renommé")),
            ("déplacement", lambda i: metier.deplacer_tube(i, tube.id, cible.id)),
        ):
            etapes = defaultdict(float)

            def chronometrer(fonction, nom_etape):
                def appel(*args, **kwargs):
                    debut = perf_counter()
                    try:
                        return fonction(*args, **kwargs)
                    finally:
                        etapes[nom_etape] += perf_counter() - debut
                return appel

            with ExitStack() as pile:
                for module, fonctions in (
                    (application, ("lire", "rapprocher")),
                    (excel, ("construire_appareils", "construire_details", "construire_configuration")),
                    (stockage, ("publier",)),
                ):
                    for f in fonctions:
                        pile.enter_context(patch.object(module, f, chronometrer(getattr(module, f), f)))
                debut = perf_counter()
                application.executer(dossier, lambda ctx: action(ctx.inv) and None,
                                     appliquer=True, auteur="Banc Terra", pdf_en_arriere=True)
                duree = perf_counter() - debut
            while pdf_differe.statut(dossier)["en_cours"] or accueil_differe.en_attente():
                sleep(0.05)
            mesures.append(dict(operation=nom, secondes=round(duree, 4),
                                etapes_secondes={k: round(v, 4) for k, v in etapes.items()}))
    return dict(tubes=nombre, mesures=mesures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nombres", nargs="*", type=int, default=[3300, 50000])
    args = parser.parse_args()
    if any(n < 1 for n in args.nombres):
        parser.error("Les nombres doivent être positifs.")
    for n in args.nombres:
        print(json.dumps(mesurer(n), ensure_ascii=False), flush=True)
