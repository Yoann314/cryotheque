"""Laboratoire fictif de la démonstration et des téléchargements : un −20 °C, un −80 °C et une cuve d'azote remplis,
puis une paillasse où chaque sorte d'objet et de boîte est posée, triée par famille et par taille.

    .venv/bin/python -m outils.site_demo.inventaire DOSSIER

Personnes, projets et échantillons sont inventés. Tout passe par les mêmes actions que l'interface.
"""
import base64
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from modeles.generateur import catalogue
from programme import api, application, initialisation, metier, objets_poses

# Tout est en anglais de laboratoire : la démonstration se partage hors de France.
NOM = "Demo Lab"
PIECE, CHAMBRE = "Main lab", "Freezer room"      # un dossier par pièce, un Excel par appareil
PERSONNES = ("Ada", "Boris", "Chen", "Dalia")
PROJETS = ("Hippocampus Atlas", "Vaccine X", "CRISPR Screen")
MOINS_20, MOINS_80, CUVE, PAILLASSE = "Freezer −20", "Freezer −80", "Nitrogen tank", "Bench"
TISSU, SERUM, ACIDES, PROTEINE = "Animal tissue", "Serum / plasma / fluid", "DNA / RNA / cDNA", "Protein / lysate"
PLASMIDE, AMORCE, VIRUS, CELLULES = "Plasmid / bacterial strain", "Primer / oligo", "Virus / lentivirus / AAV", "Cell line / pellet"
ANTICORPS, REACTIF, PCR, LIBRE = "Antibody", "Enzyme / reagent / chemical", "PCR product", "Free"

SERIES = 8  # nombre de boîtes de chaque sorte de SERIES_80 : assez pour garnir tous les racks

# Contenus d'une boîte détaillée : nom de boîte, format, type d'échantillon, tube, préfixe, nombre, variables.
# Des cryotubes de 2 mL vissés (TT01) presque partout ; seules « Ligations » et « Mutagenesis » gardent des microtubes.
DETAIL_80 = (
    ("Mouse hippocampus, cohort 12", "GB01", TISSU, "TT01", "M12", 54,
     dict(espece="Mouse", lignee="C57BL/6J", organe="Hippocampus")),
    ("Total RNA", "GB01", ACIDES, "TT01", "RNA", 72, dict(concentration="250", volume="40")),
    ("HEK293T lysates", "GB05", PROTEINE, "TT01", "LYS", 31, dict(tampon="RIPA", concentration="2.5")),
    ("Human serum (fictional)", "GB01", SERUM, "TT01", "SER", 40, dict(volume="100", anticoagulant="EDTA")),
    ("AAV and lentivirus", "GB03", VIRUS, "TT01", "AAV", 14, dict(serotype="AAV9")),
    ("E. coli strains", "GB04", PLASMIDE, "TT01", "EC", 33, dict(souche="DH5α", construction="pCMV-GFP")),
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
    ("qPCR primers", "GB01", AMORCE, "TT01", "P", 64, {}),
    ("Plasmids", "GB01", PLASMIDE, "TT01", "pX", 45, dict(construction="pX458", concentration="500")),
    ("Antibody aliquots", "GB05", ANTICORPS, "TT01", "AB", 22, {}), ("cDNA", "GB06", ACIDES, "TT03", "cDNA", 48, dict(volume="20")),
    ("Stained slides", "GB11", TISSU, "TT08", "HE", 25, {}), ("Hippocampus slides", "GB11", TISSU, "TT08", "HC", 25, dict(organe="Hippocampus")),
    ("Cortex slides", "GB11", TISSU, "TT08", "CX", 25, dict(organe="Cortex")), ("Liver slides", "GB11", TISSU, "TT08", "LV", 25, dict(organe="Liver")),
    ("Spleen slides", "GB11", TISSU, "TT08", "SP", 25, dict(organe="Spleen")), ("FBS aliquots", "GB10", REACTIF, "TT05", "FBS", 4, {}),
    ("Peptides", "GB03", REACTIF, "TT01", "PEP", 9, {}), ("dNTP and buffers", "GB05", REACTIF, "TT01", "dNTP", 18, {}),
    ("Fluorescent probes", "GB03", REACTIF, "TT01", "FP", 12, {}), ("Restriction enzymes", "GB04", REACTIF, "TT01", "RE", 20, {}),
    ("siRNA", "GB01", AMORCE, "TT01", "siRNA", 27, {}), ("Ligations", "GB05", PLASMIDE, "TT02", "LIG", 10, {}),
    ("Mutagenesis", "GB02", PLASMIDE, "TT02", "MUT", 16, {}),
)
# D'autres boîtes à lames, toutes pleines.
DETAIL_20 += tuple((f"{organe} slides", "GB11", TISSU, "TT08", organe[:2].upper(), 25, dict(organe=organe)) for organe in (
    "Kidney", "Heart", "Lung", "Retina", "Cerebellum", "Muscle", "Skin", "Olfactory bulb", "Embryo"))
SIMPLES_20 = (("Oligo plate", "GB23"),)      # rien à y ranger tube par tube
# Les deux tiroirs libres du −20 °C : des boîtes à Falcon debout à côté de boîtes 9 × 9 empilées. (tiroir, case au sol), puis comme ci-dessus.
LIBRES_20 = (
    ((5, 1), "Bacterial media", "GB15", LIBRE, "TT05", "LB", 13, {}),
    ((5, 2), "Mouse tails", "GB01", TISSU, "TT01", "MT", 62, {}), ((5, 2), "Genotyping DNA", "GB01", ACIDES, "TT01", "GT", 71, {}),
    ((5, 2), "Miniprep DNA", "GB01", PLASMIDE, "TT01", "MP", 38, {}),
    ((5, 3), "Column eluates", "GB14", PROTEINE, "TT04", "CE", 17, {}), ((5, 4), "Serum pools", "GBF15", SERUM, "TT04", "SP", 24, {}),
    ((6, 1), "Primary antibodies", "GB01", ANTICORPS, "TT01", "Ab1", 55, {}), ((6, 1), "Secondary antibodies", "GB01", ANTICORPS, "TT01", "Ab2", 29, {}),
    ((6, 2), "Staining buffers", "GBF15", REACTIF, "TT04", "SB", 21, {}),
    ((6, 3), "Cytokines", "GB01", REACTIF, "TT01", "CY", 44, {}), ((6, 3), "Growth factors", "GB01", REACTIF, "TT01", "GF", 19, {}),
    ((6, 4), "Digestion buffers", "GB15", REACTIF, "TT05", "DB", 9, {}),
)
# Les deux piles libres du −80 °C : (étage, position), case au sol, puis comme ci-dessus.
PILES_80 = (
    ((1, 4), 1, "Mouse kidney", "GB01", TISSU, "TT01", "KID", 38, {}), ((1, 4), 1, "Rat brain", "GB01", TISSU, "TT01", "RB", 52, {}),
    ((1, 4), 1, "Cohort 9 slides", "GB13", TISSU, "TT08", "C9", 44, {}), ((1, 4), 1, "RNA backups", "GB05", ACIDES, "TT01", "RNAb", 30, {}),
    ((1, 4), 2, "Bone marrow", "GB15", CELLULES, "TT05", "BM", 9, {}), ((1, 4), 2, "Yeast strains", "GB04", PLASMIDE, "TT01", "Y", 25, {}),
    ((1, 4), 3, "Mouse lung", "GB01", TISSU, "TT01", "LUN", 33, {}), ((1, 4), 3, "Mouse heart", "GB01", TISSU, "TT01", "HRT", 47, {}),
    ((3, 4), 1, "Cerebellum", "GB05", TISSU, "TT01", "CB", 22, {}), ((3, 4), 1, "Exosomes", "GB03", PROTEINE, "TT01", "EXO", 12, {}),
    ((3, 4), 1, "Urine", "GB10", SERUM, "TT04", "U", 4, {}), ((3, 4), 2, "Cell supernatants", "GB14", LIBRE, "TT04", "SN", 16, {}),
    ((3, 4), 3, "Mouse muscle", "GB01", TISSU, "TT01", "MUS", 19, {}), ((3, 4), 3, "Organoids", "GB05", CELLULES, "TT01", "ORG", 28, {}),
)
# La paillasse : (plateau, rangée, première colonne), puis les objets de gauche à droite, du plus petit au plus grand de chaque famille.
OBJETS_PAILLASSE = (
    ((3, 1, 1), (("vial-2", "Trypsin"), ("vial-lyophilisat", "Insulin"), ("flacon-ambre", "DAPI"), ("kit-petit", "Anti-NeuN"),
                 ("kit-moyen", "TNF-α ELISA kit"), ("kit-grand", "Maxiprep kit"), ("carton-petit", "Pipette tips"), ("carton-moyen", "Gloves, size M"))),
    ((2, 1, 1), (("schott-100", "SDS 10%"), ("schott-250", "EDTA 0.5 M"), ("schott-500", "Tris-HCl 1 M"), ("schott-1000", "TAE 1×"), ("schott-2000", "PBS 1×"),
                 ("erlen-250", "Overnight culture"), ("erlen-500", "Agarose 1%"), ("erlen-1000", "LB medium"),
                 ("milieu-trapu", "DMEM"), ("milieu-elance", "RPMI 1640"), ("serum-trapu", "FBS"), ("serum-elance", "Horse serum"),
                 ("bidon-2-5", "Wash buffer 10×"), ("bidon-5", "Ethanol 70%"))),
    ((1, 1, 1), (("plaque-384", "Compound screen"), ("plaque-96", "ELISA, plate 4"), ("deep-well", "Yeast library"), ("plaque-48", "Dose response"),
                 ("plaque-24", "Migration assay"), ("plaque-12", "Transfection test"), ("plaque-6", "Colony counts"))),
    ((1, 1, 14), (("petri-35", "Explants"), ("petri-60", "Primary culture"), ("petri-90", "LB agar + Kan"), ("petri-150", "Dissection dish"))),
    ((1, 4, 1), (("flasque-t25", "Spare cells"), ("flasque-t75", "HeLa, passage 9"), ("flasque-t175", "HEK293T, passage 12"), ("flasque-multicouche", "AAV production"))),
    ((1, 3, 14), (("classeur", "Slide folder 2026"), ("carton-grand", "New delivery"))),
)
# Au bout de l'étagère du haut, les objets à dessiner soi-même : une forme, un nom, une couleur.
FORMES_PAILLASSE = (("pot", "Stir bars", "#D9466F"), ("bouteille", "Squeeze bottle", "#35A98C"), ("boite", "Tip box", "#F5A66B"),
                    ("bac", "Ice bucket", "#4A9BEF"), ("instrument", "Mini centrifuge", "#7457D1"))
# Une boîte de chaque format : les portoirs au premier rang (places 9 et 10) avec les plaques, les boîtes au deuxième (à partir de 19).
BOITES_PAILLASSE = (
    ("PCR rack", "GB17", PCR, "TT03", 40), ("Open rack", "GB16", LIBRE, "TT01", 34),
    ("5 × 5 box", "GB03", REACTIF, "TT01", 11), ("7 × 7 box", "GB04", CELLULES, "TT01", 24), ("8 × 8 box", "GB05", PROTEINE, "TT01", 35),
    ("9 × 9 box", "GB01", ACIDES, "TT01", 58), ("10 × 10 box", "GB02", PLASMIDE, "TT02", 73), ("3 inch box", "GB18", CELLULES, "TT01", 20),
    ("25 slides", "GB11", TISSU, "TT08", 25), ("50 slides", "GB13", TISSU, "TT08", 50), ("100 slides", "GBL100", TISSU, "TT08", 100),
    ("Falcon tubes, flat", "GB10", LIBRE, "TT05", 4), ("15 mL tubes, 5 × 5", "GB14", SERUM, "TT04", 18), ("15 mL tubes, 6 × 6", "GBF15", SERUM, "TT04", 27),
    ("50 mL tubes", "GB15", LIBRE, "TT05", 12), ("Loose tubes", "GB08", LIBRE, "TT01", 15), ("Gel bag", "GB12", None, None, 0),
)


def photo(nom):
    return "data:image/jpeg;base64," + base64.b64encode((Path(__file__).resolve().parent / nom).read_bytes()).decode()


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

    # De haut en bas : trois clayettes (9 à 7), deux tiroirs libres (6 et 5), quatre tiroirs classiques (4 à 1).
    clayette = [dict(places=18, largeur=6, couches=1, hauteur=4, etagere=True)]
    libres = [dict(places=6, largeur=3, couches=1, hauteur=3, etagere=True, bac=True) for _ in range(2)]
    classiques = [dict(places=12, largeur=3, couches=2) for _ in range(2)]
    agir("creer_appareil", description=dict(nom=MOINS_20, type="tiroirs", allure="frigo", temperature="-20 °C", piece=PIECE, gabarit_boite="GB01",
                                            rangees_tiroirs=[clayette, clayette, clayette, libres, classiques, classiques]))
    agir("creer_appareil", description=dict(
        nom=MOINS_80, type="vertical", allure="congelateur", temperature="-80 °C", piece=CHAMBRE, etages=[
            etage("GRF25", "GRG25", "GR04", "GRP55"), etage("GR04", "GR04", "GRE45", "GR04"),
            etage("GRE45", "GR04", "GR04", "GRP55"), etage("GR04", "GR04", "GR04", "GRE45")]))
    portoir = dict(disposition="racks", racks=1, gabarit="GR08", tiroirs=NIVEAUX_CUVE, places_tiroir=1)
    agir("creer_appareil", description=dict(nom=CUVE, type="azote", temperature="-196 °C (azote)", piece=CHAMBRE,
                                            gabarit_boite="GB01", etages=[portoir] * len(CANISTERS)))
    plan = lambda rangees: dict(disposition="ouverte", places=18 * rangees, colonnes_plateau=18, rangees_plateau=rangees, taille_carreau_cm=10)    # noqa: E731
    agir("creer_appareil", description=dict(nom=PAILLASSE, type="paillasse", allure="paillasse", temperature="ambiante", piece=CHAMBRE,
                                            etages=[plan(5), plan(2), plan(2)]))
    froid20, froid80, cuve = (metier.trouver_appareil(inv, n) for n in (MOINS_20, MOINS_80, CUVE))
    hauts = {(r.etage, r.position) for r in inv.racks if r.appareil == froid80.id and r.gabarit in ("GRF25", "GRG25")}

    def places(app, haut=False):
        # Clayettes, tiroirs libres et piles libres se remplissent à la main, plus bas.
        clayettes = {t.numero for t in inv.tiroirs if t.parent == app.id and t.etagere}
        piles = {(r.etage, r.position) for r in inv.racks if r.appareil == app.id and inv.g_rack(r.gabarit).get("genre") == "pile"}
        libres = [c for a, c in metier.places_libres(inv, app.nom) if a.id == app.id and c[:2] not in piles and c[2] not in clayettes]
        if app is froid80:
            libres = [c for c in libres if ((c[0], c[1]) in hauts) == haut]
        alea.shuffle(libres)
        # Un tour de tous les racks (ou bacs) avant de revenir au premier : il y a des boîtes partout.
        rang = {}
        ordre = []
        for c in libres:
            bac = c[:2] if c[0] else c[2]
            rang[bac] = rang.get(bac, 0) + 1
            ordre.append((-rang[bac], c))
        return [c for _, c in sorted(ordre, key=lambda x: x[0])]

    def ranger(app, cle, contenu, gabarit, **plus):
        return agir("ranger", contenu=contenu, ou=metier.adresse_de(inv, app.id, cle), gabarit=gabarit,
                    tags=f"{alea.choice(PERSONNES)},{alea.choice(PROJETS)}", **plus)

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
        garnir(ranger(froid80, basses.pop(), f"{nom} {serie}", ("GB01", "GB05")[k % 2]), f"{prefixe}{serie}",
               alea.randint(5, 16), type_, "TT01")
    for nom, format_ in SIMPLES_20:
        ranger(froid20, bacs.pop(), nom, format_)

    for canister, (nom, prefixe, type_) in enumerate(CANISTERS, 1):
        for niveau in range(1, NIVEAUX_CUVE + 1):
            garnir(ranger(cuve, (canister, 1, niveau, 1), f"{nom}, bank {niveau}", "GB01"), f"{prefixe}-{niveau}",
                   alea.randint(12, 45), type_, "TT01")

    for (tiroir, case), nom, format_, type_, tube, prefixe, n, variables in LIBRES_20:
        garnir(ranger(froid20, (None, None, tiroir, case), nom, format_, empiler=True), prefixe, n, type_, tube, variables)
    for (etage_, position), case, nom, format_, type_, tube, prefixe, n, variables in PILES_80:
        garnir(ranger(froid80, (etage_, position, 1, case), nom, format_, empiler=True), prefixe, n, type_, tube, variables)
    paillasse = metier.trouver_appareil(inv, PAILLASSE)
    for place, (nom, format_, type_, tube, n) in zip((9, 10, *range(19, 37)), BOITES_PAILLASSE):
        boite = ranger(paillasse, (1, None, None, place), nom, format_)
        if n:
            garnir(boite, "T", n, type_, tube)
            for t in inv.tubes:
                t.congele = t.congele and t.boite != boite      # rien n'est gelé sur une paillasse

    def poser(app, plateau, colonne, rangee, type_, nom, **plus):
        agir("ajouter_objet_pose", appareil=app.id, plateau=plateau, colonne=colonne, rangee=rangee, type=type_, nom=nom, **plus)

    poser(froid20, 7, 1, 1, "kit-moyen", "IL-6 ELISA kit", tags=["Dalia"])
    poser(froid20, 7, 3, 1, "kit-petit", "Anti-GFAP", quantite=2)
    poser(froid20, 7, 5, 1, "kit-grand", "RNA extraction kit", tags=["Ada"])
    poser(froid20, 7, 1, 3, "flacon-ambre", "Taq polymerase")
    poser(froid20, 7, 2, 3, "vial-2", "DTT 1 M")
    poser(froid20, 7, 3, 3, "vial-lyophilisat", "Peptide Aβ42")
    poser(froid20, 8, 1, 1, "serum-trapu", "FBS", quantite=2, tags=["Boris"])
    poser(froid20, 8, 4, 1, "schott-250", "NEB buffer 10×")
    poser(froid20, 8, 5, 1, "schott-100", "50% glycerol")
    poser(froid20, 8, 1, 3, "plaque-96", "qPCR plate", champs=dict(puits={"A1": "Blank", "A2": "Std 1", "A3": "Std 2", "B1": "KO 1"}))
    poser(froid20, 8, 2, 3, "deep-well", "Glycerol stocks")
    poser(froid20, 8, 3, 3, "petri-90", "LB agar + Amp")
    poser(froid20, 9, 1, 1, "portoir-ouvert", "Working aliquots", champs=dict(nx=8, nz=4, puits={"A1": "Control", "A2": "KO", "B1": "WT"}))
    poser(froid20, 9, 3, 1, "carton-petit", "New delivery")
    poser(froid20, 9, 5, 1, "bidon-2-5", "Cold ethanol")

    for colonne, (forme, nom, couleur) in enumerate(FORMES_PAILLASSE, 13):
        type_ = agir("enregistrer_type_objet", modele=objets_poses.GENERIQUE, nom=nom, forme=forme, couleur=couleur, largeur=1, profondeur=1, hauteur=1)
        poser(paillasse, 3, colonne, 1, type_, nom)
    catalogue_objets = objets_poses.catalogue(inv)
    for (plateau, rangee, colonne), objets in OBJETS_PAILLASSE:
        for type_, nom in objets:
            poser(paillasse, plateau, colonne, rangee, type_, nom)
            colonne += int(catalogue_objets[type_]["encombrement"]["largeur"])

    # Un carré « Your photo » à la place où chacun mettra la sienne.
    agir("modifier_photo_appareil", appareil=froid20.id, photo=photo("your-photo.jpg"), porte="photo:50;50;58|nom:50;12;50|ecran:non")

    # Des noms écrits sur les étages, les racks et les tiroirs, comme dans un vrai labo.
    for tiroir, nom in ((1, "Shared"), (2, "Backups"), (3, "Ada & Chen"), (4, "This week"), (5, "DNA"), (6, "Antibodies"),
                        (7, "Kits"), (8, "Media"), (9, "Daily use")):
        agir("modifier_tiroir", parent=froid20.id, tiroir=tiroir, nom=nom)
    for etage_, position, nom in ((1, 1, "Falcon A"), (1, 2, "Falcon B"), (1, 4, "Free stack"), (3, 4, "Free stack")):
        agir("modifier_rack", rack=next(r.id for r in inv.racks if (r.appareil, r.etage, r.position) == (froid80.id, etage_, position)), nom=nom)
    for etage_, nom in ((2, "Bottles"), (3, "Vials, kits and cartons")):
        agir("modifier_etage", appareil=paillasse.id, etage=etage_, nom=nom)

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
