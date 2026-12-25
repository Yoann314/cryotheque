"""Laboratoire fictif de la démonstration et des téléchargements : un −20 °C, un −80 °C et une cuve d'azote remplis.

    .venv/bin/python -m outils.site_demo.inventaire DOSSIER

Personnes, projets et échantillons sont inventés. Tout passe par les mêmes actions que l'interface.
"""
import json
import random
import sys
from datetime import date, timedelta

from modeles.generateur import catalogue
from programme import api, application, initialisation, metier

# Tout est en anglais de laboratoire : la démonstration se partage hors de France.
NOM = "Demo Lab"
PIECE, CHAMBRE = "Main lab", "Freezer room"      # un dossier par pièce, un Excel par appareil
PERSONNES = ("Ada", "Boris", "Chen", "Dalia")
PROJETS = ("Hippocampus Atlas", "Vaccine X", "CRISPR Screen")
MOINS_20, MOINS_80, CUVE = "Freezer −20", "Freezer −80", "Nitrogen tank"
TISSU, SERUM, ACIDES, PROTEINE = "Animal tissue", "Serum / plasma / fluid", "DNA / RNA / cDNA", "Protein / lysate"
PLASMIDE, AMORCE, VIRUS, CELLULES = "Plasmid / bacterial strain", "Primer / oligo", "Virus / lentivirus / AAV", "Cell line / pellet"
ANTICORPS, REACTIF, PCR, LIBRE = "Antibody", "Enzyme / reagent / chemical", "PCR product", "Free"

SERIES = 8  # nombre de boîtes de chaque sorte de SERIES_80 : assez pour garnir tous les racks

# Contenus d'une boîte détaillée : nom de boîte, format, type d'échantillon, tube, préfixe, nombre, variables.
DETAIL_80 = (
    ("Mouse hippocampus, cohort 12", "GB01", TISSU, "TT02", "M12", 54,
     dict(espece="Mouse", lignee="C57BL/6J", organe="Hippocampus")),
    ("Total RNA", "GB02", ACIDES, "TT01", "RNA", 72, dict(concentration="250", volume="40")),
    ("HEK293T lysates", "GB05", PROTEINE, "TT01", "LYS", 31, dict(tampon="RIPA", concentration="2.5")),
    ("Human serum (fictional)", "GB01", SERUM, "TT02", "SER", 40, dict(volume="100", anticoagulant="EDTA")),
    ("AAV and lentivirus", "GB03", VIRUS, "TT02", "AAV", 14, dict(serotype="AAV9")),
    ("E. coli strains", "GB04", PLASMIDE, "TT02", "EC", 33, dict(souche="DH5α", construction="pCMV-GFP")),
    ("Conditioned media", "GB10", LIBRE, "TT05", "CM", 3, {}),
    ("Viral supernatants", "GB10", VIRUS, "TT04", "VS", 4, {}),
    ("Brain sections", "GB11", TISSU, "TT08", "BS", 25, dict(organe="Brain")),
    ("Immunofluorescence slides", "GB11", TISSU, "TT08", "IF", 17, {}),
    ("Kidney sections", "GB11", TISSU, "TT08", "KS", 12, dict(organe="Kidney")),
)
# Dans les racks hauts : des Falcon debout.
FALCON_80 = (
    ("Bacterial pellets", "GB15", LIBRE, "TT05", "BP", 9, {}), ("PBMC", "GBF15", CELLULES, "TT04", "PBMC", 22, {}),
    ("Liver homogenates", "GB14", TISSU, "TT04", "LH", 13, dict(organe="Liver")),
    ("Lysis buffers", "GB15", REACTIF, "TT05", "LB", 6, {}), ("Cell media", "GB15", LIBRE, "TT05", "DMEM", 11, {}),
    ("Plasma pools", "GBF15", SERUM, "TT04", "PL", 18, {}),
)
SERIES_80 = (("Mouse liver", TISSU, "LIV"), ("Rat plasma", SERUM, "PLA"), ("Mouse cortex", TISSU, "CTX"),
             ("Genomic DNA", ACIDES, "gDNA"), ("HeLa pellets", CELLULES, "HeLa"), ("Mouse spleen", TISSU, "SPL"),
             ("Purified proteins", PROTEINE, "PROT"))
# Cuve d'azote : un canister par ligne, cinq boîtes de haut en bas.
CANISTERS = (
    ("HEK293T", "293T", CELLULES), ("HeLa", "HL", CELLULES), ("iPSC line 4", "iPS", CELLULES),
    ("Hybridoma 7D3", "7D3", CELLULES), ("Primary mouse neurons", "PMN", CELLULES), ("Mouse embryos", "EMB", TISSU),
)
NIVEAUX_CUVE = 5
DETAIL_20 = (
    ("qPCR primers", "GB02", AMORCE, "TT01", "P", 64, {}),
    ("Plasmids", "GB01", PLASMIDE, "TT01", "pX", 45, dict(construction="pX458", concentration="500")),
    ("Antibody aliquots", "GB05", ANTICORPS, "TT01", "AB", 22, {}), ("cDNA", "GB06", ACIDES, "TT03", "cDNA", 48, dict(volume="20")),
    ("PCR products", "GB17", PCR, "TT03", "PCR", 24, {}), ("Daily aliquots", "GB16", LIBRE, "TT01", "A", 24, {}),
    ("Stained slides", "GB11", TISSU, "TT08", "HE", 15, {}), ("FBS aliquots", "GB10", REACTIF, "TT05", "FBS", 4, {}),
    ("Peptides", "GB03", REACTIF, "TT01", "PEP", 9, {}), ("dNTP and buffers", "GB05", REACTIF, "TT01", "dNTP", 18, {}),
    ("Fluorescent probes", "GB03", REACTIF, "TT01", "FP", 12, {}), ("Restriction enzymes", "GB04", REACTIF, "TT01", "RE", 20, {}),
    ("siRNA", "GB01", AMORCE, "TT01", "siRNA", 27, {}), ("Ligations", "GB05", PLASMIDE, "TT01", "LIG", 10, {}),
    ("Mutagenesis", "GB02", PLASMIDE, "TT01", "MUT", 16, {}),
)
# Sachets et plaque : rien à y ranger tube par tube.
SIMPLES_20 = (("Oligo plate", "GB23"), ("Gels", "GB12"), ("Western blots", "GB12"), ("Tissue leftovers", "GB12"))


def remplir(ctx, dossier):
    alea = random.Random(12)
    inv = ctx.inv
    palette = [c[1] for c in catalogue.PALETTES["Bouchons"]][:8]

    def agir(action, **parametres):
        return api._operation(action, parametres, dossier=dossier)(ctx)

    for nom in PERSONNES:
        metier.resoudre_tags(inv, [nom], "Person")
    for nom in PROJETS:
        metier.resoudre_tags(inv, [nom], "Project")

    def etage(*racks):
        return dict(disposition="racks", racks=len(racks), gabarit=racks[0],
                    poses=[dict(position=i, gabarit=g) for i, g in enumerate(racks, 1)])

    clayette = dict(disposition="ouverte", places=18, colonnes_plateau=6, rangees_plateau=3, taille_carreau_cm=10)
    tiroirs = dict(disposition="racks", racks=2, tiroirs=1, places_tiroir=12, colonnes_plateau=2, rangees_plateau=3)
    agir("creer_appareil", description=dict(nom=MOINS_20, type="vertical", allure="frigo", temperature="-20 °C",
                                            piece=PIECE, etages=[tiroirs, tiroirs, clayette, clayette, clayette]))
    agir("creer_appareil", description=dict(
        nom=MOINS_80, type="vertical", allure="congelateur", temperature="-80 °C", piece=CHAMBRE, etages=[
            etage("GRF25", "GRG25", "GR04", "GR04"), etage("GR04", "GR04", "GRE45", "GR04"),
            etage("GRE45", "GR04", "GR04", "GR04"), etage("GR04", "GR04", "GR04", "GRE45")]))
    portoir = dict(disposition="racks", racks=1, gabarit="GR08", tiroirs=NIVEAUX_CUVE, places_tiroir=1)
    agir("creer_appareil", description=dict(nom=CUVE, type="azote", temperature="-196 °C (azote)", piece=CHAMBRE,
                                            gabarit_boite="GB01", etages=[portoir] * len(CANISTERS)))
    froid20, froid80, cuve = (metier.trouver_appareil(inv, n) for n in (MOINS_20, MOINS_80, CUVE))
    hauts = {(r.etage, r.position) for r in inv.racks if r.appareil == froid80.id and r.gabarit in ("GRF25", "GRG25")}

    def places(app, haut=False):
        # Les clayettes restent aux objets posés un par un, plus bas.
        clayettes = {e.numero for e in inv.etages if e.appareil == app.id and e.disposition == "ouverte"}
        libres = [c for a, c in metier.places_libres(inv, app.nom) if a.id == app.id and c[0] not in clayettes]
        if app is froid80:
            libres = [c for c in libres if ((c[0], c[1]) in hauts) == haut]
        alea.shuffle(libres)
        # Un tour de tous les racks (ou bacs) avant de revenir au premier : il y a des boîtes partout.
        rang = {}
        ordre = []
        for c in libres:
            rang[c[:2]] = rang.get(c[:2], 0) + 1
            ordre.append((-rang[c[:2]], c))
        return [c for _, c in sorted(ordre, key=lambda x: x[0])]

    def ranger(app, cle, contenu, gabarit):
        return agir("ranger", contenu=contenu, ou=metier.adresse_de(inv, app.id, cle), gabarit=gabarit,
                    tags=f"{alea.choice(PERSONNES)},{alea.choice(PROJETS)}")

    pleins = set()

    def garnir(boite, prefixe, n, type_, tube, variables=None):
        acceptes = inv.g_boite(metier.trouver_boite(inv, boite).gabarit)["types"]
        tube = tube if tube in acceptes else acceptes[0]
        for i, ident in enumerate(agir("ajouter_tubes", boite=boite, type=type_, type_tube=tube, variables=variables or {},
                                       noms="\n".join(f"{prefixe}-{k:02d}" for k in range(1, n + 1)))):
            t = metier.trouver_tube(inv, ident)
            t.congele = True
            t.bouchon = palette[(i // 9) % len(palette)]
            if boite in pleins:  # un Falcon de 50 mL plein de microtubes
                t.champs["personnel_microtubes"] = json.dumps([
                    dict(id=f"m{i}-{k}", nom=f"{t.nom}.{k:02d}", bouchon=palette[k % len(palette)], champs={})
                    for k in range(1, alea.randint(14, 21))])

    # Des boîtes détaillées partout, puis de quoi garnir tous les racks du −80 °C.
    basses, hautes, bacs = places(froid80), places(froid80, haut=True), places(froid20)
    for app, libres, boites in ((froid80, basses, DETAIL_80), (froid80, hautes, FALCON_80), (froid20, bacs, DETAIL_20)):
        for nom, format_, type_, tube, prefixe, n, variables in boites:
            garnir(ranger(app, libres.pop(), nom, format_), prefixe, n, type_, tube, variables)
    pleins.add(ranger(froid80, hautes.pop(), "50 mL tubes full of aliquots", "GB15"))
    garnir(next(iter(pleins)), "ALQ", 16, LIBRE, "TT05")
    for k in range(SERIES * len(SERIES_80)):
        nom, type_, prefixe = SERIES_80[k % len(SERIES_80)]
        serie = k // len(SERIES_80) + 1
        garnir(ranger(froid80, basses.pop(), f"{nom} {serie}", ("GB01", "GB02", "GB05")[k % 3]), f"{prefixe}{serie}",
               alea.randint(5, 16), type_, ("TT02", "TT01")[k % 2])
    for nom, format_ in SIMPLES_20:
        ranger(froid20, bacs.pop(), nom, format_)

    for canister, (nom, prefixe, type_) in enumerate(CANISTERS, 1):
        for niveau in range(1, NIVEAUX_CUVE + 1):
            garnir(ranger(cuve, (canister, 1, niveau, 1), f"{nom}, bank {niveau}", "GB01"), f"{prefixe}-{niveau}",
                   alea.randint(12, 45), type_, "TT02")

    def poser(app, plateau, colonne, rangee, type_, nom, **plus):
        agir("ajouter_objet_pose", appareil=app.id, plateau=plateau, colonne=colonne, rangee=rangee, type=type_, nom=nom, **plus)

    poser(froid20, 3, 1, 1, "kit-moyen", "IL-6 ELISA kit", tags=["Dalia"])
    poser(froid20, 3, 3, 1, "kit-petit", "Anti-GFAP", quantite=2)
    poser(froid20, 3, 5, 1, "kit-grand", "RNA extraction kit", tags=["Ada"])
    poser(froid20, 3, 1, 3, "flacon-ambre", "Taq polymerase")
    poser(froid20, 3, 2, 3, "vial-2", "DTT 1 M")
    poser(froid20, 3, 3, 3, "vial-lyophilisat", "Peptide Aβ42")
    poser(froid20, 4, 1, 1, "serum-trapu", "FBS", quantite=2, tags=["Boris"])
    poser(froid20, 4, 4, 1, "schott-250", "NEB buffer 10×")
    poser(froid20, 4, 5, 1, "schott-100", "50% glycerol")
    poser(froid20, 4, 1, 3, "plaque-96", "qPCR plate", champs=dict(puits={"A1": "Blank", "A2": "Std 1", "A3": "Std 2", "B1": "KO 1"}))
    poser(froid20, 4, 2, 3, "deep-well", "Glycerol stocks")
    poser(froid20, 4, 3, 3, "petri-90", "LB agar + Amp")
    poser(froid20, 5, 1, 1, "portoir-ouvert", "Working aliquots", champs=dict(nx=8, nz=4, puits={"A1": "Control", "A2": "KO", "B1": "WT"}))
    poser(froid20, 5, 3, 1, "carton-petit", "New delivery")
    poser(froid20, 5, 5, 1, "bidon-2-5", "Cold ethanol")

    # Des noms écrits sur les étages, les racks et les tiroirs, comme dans un vrai labo.
    for app, etage_, nom in ((froid20, 3, "Kits"), (froid20, 4, "Media"), (froid20, 5, "Daily use")):
        agir("modifier_etage", appareil=app.id, etage=etage_, nom=nom)
    for app, etage_, position, nom in ((froid80, 1, 1, "Falcon A"), (froid80, 1, 2, "Falcon B"), (froid20, 1, 1, "Shared"),
                                       (froid20, 1, 2, "Backups"), (froid20, 2, 1, "Ada & Chen"), (froid20, 2, 2, "This week")):
        agir("modifier_rack", rack=next(r.id for r in inv.racks if (r.appareil, r.etage, r.position) == (app.id, etage_, position)), nom=nom)

    # Le carnet d'entretien : une cuve suivie, un dégivrage qui approche (le site n'est refait qu'à chaque version).
    il_y_a = lambda jours: (date.today() - timedelta(days=jours)).isoformat()    # noqa: E731
    cuve = next(a for a in ctx.inv.appareils if a.nom == CUVE)
    agir("regler_entretien", appareil=cuve.id, genre="azote", tous_les="1m")
    for jours, niveau in ((45, 21), (38, 26.5), (31, 22), (24, 25), (17, 19), (10, 27), (4, 24)):
        agir("noter_entretien", appareil=cuve.id, genre="azote", date=il_y_a(jours), mesure=f"{niveau:g} cm", par="Boris")
    agir("regler_entretien", appareil=froid20.id, genre="degivrage", tous_les="1a")
    agir("noter_entretien", appareil=froid20.id, genre="degivrage", date=il_y_a(325), par="Dalia", remarques="Boxes kept on dry ice for 3 hours")


def creer(destination):
    dossier = initialisation.creer(destination, "en", NOM)
    application.executer(dossier, lambda ctx: remplir(ctx, dossier), appliquer=True, auteur="Demo")
    return dossier


if __name__ == "__main__":
    print(creer(sys.argv[1]))
