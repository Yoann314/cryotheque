"""Statistiques de capacité, occupation par tag et tendances du journal."""

from collections import Counter, defaultdict
from datetime import date, timedelta

from openpyxl.styles import Font, PatternFill

from modeles.generateur import ecrivain
from modeles.generateur.texte_securise import sans_formule

from . import metier
from .lecture import normaliser

PERIODE_JOURS = 183


def stocks(inv):
    """Les boîtes suivies par une alerte de stock, celles à recommander d'abord."""
    lignes, restes = [], Counter(t.boite for t in inv.tubes if t.statut in metier.STATUTS_PRESENTS)
    for b in inv.boites:
        if b.stock_min:
            reste = restes[b.id]
            lignes.append(dict(boite=b.id, nom=b.contenu, adresse=metier.adresse(inv, b), reste=reste, seuil=b.stock_min,
                               a_commander=reste <= b.stock_min, lien=inv.liens_fournisseurs.get(f"contenu:{b.id}", "")))
    lignes.sort(key=lambda x: (x["reste"] / x["seuil"], normaliser(x["nom"])))
    return dict(a_commander=sum(x["a_commander"] for x in lignes), boites=lignes)


def _taux(occupees, capacite):
    return round(100 * occupees / capacite, 1) if capacite else None


def _tag_espace(inv, app, cle, contenant_par_parent=None):
    tags = list(app.tags)
    def ajouter(objet):
        nonlocal tags
        if not objet.heriter_tags:
            tags = list(objet.tags)
        else:
            tags.extend(objet.tags)

    if app.hierarchie_libre:
        parent = app.id
        for numero in cle[:-1]:
            contenant = contenant_par_parent.get((parent, numero)) if contenant_par_parent is not None else None
            if not contenant:
                break
            ajouter(contenant)
            parent = contenant.id
        return set(tags)
    etage, rack_num, tiroir_num, _place = cle
    if etage is not None:
        e = inv.etage(app.id, etage)
        if e:
            ajouter(e)
    rack = inv.rack_a(app.id, etage, rack_num) if rack_num is not None else None
    if rack:
        ajouter(rack)
    if tiroir_num is not None:
        parent = rack.id if rack else app.id
        tiroir = inv.tiroir(parent, tiroir_num)
        if tiroir:
            ajouter(tiroir)
    return set(tags)


def _statistiques_contenants(inv, boites_par_app):
    resultats = []
    par_app = defaultdict(list)
    for c in inv.contenants:
        par_app[c.appareil].append(c)
    for app in (a for a in inv.appareils if a.hierarchie_libre):
        contenants = par_app[app.id]
        par_parent = {(c.parent, c.numero): c for c in contenants}
        enfants = defaultdict(list)
        for c in contenants:
            enfants[c.parent].append(c)

        chemins, numerotation, ordre = {}, {}, []
        attente = [(c, "", 0, ()) for c in sorted(enfants[app.id], key=lambda x: x.numero, reverse=True)]
        while attente:
            c, prefixe, profondeur, numeros_prefixe = attente.pop()
            nom_niveau = (app.libelles_niveaux[profondeur] if profondeur < len(app.libelles_niveaux)
                          else "Contenant")
            chemin = f"{prefixe} › {nom_niveau} {c.numero}" if prefixe else f"{nom_niveau} {c.numero}"
            chemins[c.id] = chemin
            numerotation[c.id] = numeros_prefixe + (c.numero,)
            ordre.append(c)
            attente.extend((enfant, chemin, profondeur + 1, numerotation[c.id])
                           for enfant in sorted(enfants[c.id], key=lambda x: x.numero, reverse=True))

        places, boites = {}, defaultdict(int)
        for b in boites_par_app[app.id]:
            parent, feuille = app.id, None
            for numero in b.chemin[:-1]:
                feuille = par_parent.get((parent, numero))
                if not feuille:
                    break
                parent = feuille.id
            if feuille:
                boites[feuille.id] += 1
        for c in reversed(ordre):
            sous = enfants[c.id]
            places[c.id] = sum(places[x.id] for x in sous) if sous else c.capacite
            if sous:
                boites[c.id] = sum(boites[x.id] for x in sous)

        for c in ordre:
            capacite, nombre = places[c.id], boites[c.id]
            resultats.append(((normaliser(app.nom), numerotation[c.id]),
                              dict(appareil=app.nom, contenant=chemins[c.id], boites=nombre,
                                   places=capacite, libres=max(0, capacite - nombre),
                                   remplissage_pct=_taux(nombre, capacite))))
    return [ligne for _cle, ligne in sorted(resultats, key=lambda x: x[0])]


def _app_adresse(inv, adresse):
    n = normaliser(adresse)
    appareils = sorted(inv.appareils, key=lambda a: len(normaliser(a.nom)), reverse=True)
    return next((a.id for a in appareils
                 if n == normaliser(a.nom) or n.startswith(normaliser(a.nom) + "-")), None)


def _journal(inv, journal, aujourd_hui):
    limite = aujourd_hui - timedelta(days=PERIODE_JOURS)
    debut_annee = aujourd_hui.replace(day=1)
    for _ in range(11):
        debut_annee = (debut_annee - timedelta(days=1)).replace(day=1)
    mois = {}
    courant = debut_annee
    for _ in range(12):
        mois[courant.strftime("%Y-%m")] = dict(mois=courant.strftime("%Y-%m"),
                                               creations=0, retraits=0, net=0)
        courant = (courant.replace(day=28) + timedelta(days=4)).replace(day=1)
    net_app = defaultdict(int)
    observations_app = defaultdict(int)
    observations = 0
    for ligne in journal:
        date_texte = str(ligne.get("date") or "")[:10]
        try:
            quand = date.fromisoformat(date_texte)
        except ValueError:
            continue
        champ = normaliser(ligne.get("champ"))
        adresse = str(ligne.get("adresse") or "")
        cle_mois = quand.strftime("%Y-%m")
        evenement = 0
        if champ in ("creation", "nouveau tube"):
            # Seules les créations de boîtes changent le taux de remplissage des appareils.
            if champ == "creation":
                evenement = 1
                if cle_mois in mois:
                    mois[cle_mois]["creations"] += 1
                    mois[cle_mois]["net"] += 1
        elif champ == "retrait":
            evenement = -1
            if cle_mois in mois:
                mois[cle_mois]["retraits"] += 1
                mois[cle_mois]["net"] -= 1
        elif champ == "adresse":
            avant, apres = str(ligne.get("avant") or ""), str(ligne.get("apres") or "")
            old_app, new_app = _app_adresse(inv, avant), _app_adresse(inv, apres)
            if limite <= quand <= aujourd_hui and old_app and new_app and old_app != new_app:
                if old_app:
                    net_app[old_app] -= 1
                    observations_app[old_app] += 1
                if new_app:
                    net_app[new_app] += 1
                    observations_app[new_app] += 1
        if evenement and limite <= quand <= aujourd_hui:
            app_id = _app_adresse(inv, adresse)
            if app_id:
                net_app[app_id] += evenement
                observations_app[app_id] += 1
            observations += 1
    return dict(mois=list(mois.values()), net_app=dict(net_app),
                observations_app=dict(observations_app), observations=observations)


def calculer(inv, journal=(), aujourd_hui=None):
    aujourd_hui = aujourd_hui or date.today()
    places = metier.places_existantes(inv)
    boites_par_app = defaultdict(list)
    boites_par_place = {}
    for b in inv.boites:
        cle = metier.cle_place(b)
        boites_par_app[b.appareil].append(b)
        boites_par_place[(b.appareil, cle)] = b

    hist = _journal(inv, journal, aujourd_hui)
    appareils = []
    mois = PERIODE_JOURS / 30.4375
    for app in inv.appareils:
        total, nombre = len(places.get(app.id, [])), len(boites_par_app[app.id])
        net = hist["net_app"].get(app.id, 0)
        par_mois = round(net / mois, 2) if hist["observations_app"].get(app.id) else None
        libres = max(0, total - nombre)
        estime = round(libres / par_mois, 1) if par_mois and par_mois > 0 else None
        appareils.append(dict(id=app.id, appareil=app.nom, boites=nombre, places=total, libres=libres,
                              remplissage_pct=_taux(nombre, total), net_6_mois=net,
                              net_par_mois=par_mois, mois_avant_plein=estime,
                              estimation=("déjà plein" if total and libres == 0 else
                                          f"environ {estime} mois" if estime is not None else "")))
    appareils.sort(key=lambda x: normaliser(x["appareil"]))

    etages = []
    for e in inv.etages:
        app = inv.appareil(e.appareil)
        places_e = [cle for cle in places.get(app.id, []) if cle[0] == e.numero]
        nombre = sum(1 for b in boites_par_app[app.id] if b.etage == e.numero)
        etages.append(dict(appareil=app.nom, etage=e.numero, boites=nombre, places=len(places_e),
                           libres=max(0, len(places_e) - nombre),
                           remplissage_pct=_taux(nombre, len(places_e))))
    etages.sort(key=lambda x: (normaliser(x["appareil"]), x["etage"]))

    racks = []
    for r in inv.racks:
        app = inv.appareil(r.appareil)
        places_r = [cle for cle in places.get(app.id, [])
                    if cle[0] == r.etage and cle[1] == r.position]
        nombre = sum(1 for b in boites_par_app[app.id] if b.etage == r.etage and b.rack == r.position)
        racks.append(dict(appareil=app.nom, rack=inv.adresse_rack(r), nom=r.nom, boites=nombre,
                          places=len(places_r), libres=max(0, len(places_r) - nombre),
                          remplissage_pct=_taux(nombre, len(places_r))))
    racks.sort(key=lambda x: (normaliser(x["appareil"]), normaliser(x["rack"])))

    contenants_stats = _statistiques_contenants(inv, boites_par_app)

    espaces_tags = defaultdict(int)
    boites_espaces_tags = defaultdict(int)
    for app in inv.appareils:
        contenant_par_parent = ({(c.parent, c.numero): c for c in inv.contenants if c.appareil == app.id}
                                if app.hierarchie_libre else None)
        for cle in places.get(app.id, []):
            tags = _tag_espace(inv, app, cle, contenant_par_parent)
            for tag in tags:
                espaces_tags[tag] += 1
                if (app.id, cle) in boites_par_place:
                    boites_espaces_tags[tag] += 1
    boites_tag, tubes_tag = defaultdict(int), defaultdict(int)
    for b in inv.boites:
        for tag in set(b.tags + inv.tags_herites_boite(b)):
            boites_tag[tag] += 1
    for t in inv.tubes:
        if t.statut == "corbeille":
            continue
        for tag in set(t.tags + inv.tags_herites_tube(t)):
            tubes_tag[tag] += 1
    tags = []
    for tag in inv.tags:
        if normaliser(tag.categorie) not in ("personne", "person", "projet", "project", "equipe", "team"):
            continue
        total = espaces_tags[tag.nom]
        nombre = boites_espaces_tags[tag.nom]
        tags.append(dict(tag=tag.nom, categorie=tag.categorie, boites=boites_tag[tag.nom],
                         tubes=tubes_tag[tag.nom], places_affectees=total,
                         places_occupees=nombre, remplissage_pct=_taux(nombre, total),
                         remplissage_defini=bool(total)))
    tags.sort(key=lambda x: (normaliser(x["categorie"]), normaliser(x["tag"])))

    return dict(date=aujourd_hui.isoformat(), periode_jours=PERIODE_JOURS, appareils=appareils,
                etages=etages, racks=racks, contenants=contenants_stats, tags=tags, evolution=hist["mois"],
                evenements_6_mois=hist["observations"])


def en_excel(inv, journal=()):
    stats = calculer(inv, journal)
    anglais = inv.langue != "fr"
    wb = ecrivain.classeur_neuf()
    ws = wb.active
    ws.title = "Equipment" if anglais else "Appareils"
    colonnes = [
        ("Equipment", "Appareil"), ("Boxes", "Boîtes"), ("Places", "Places"),
        ("Free", "Libres"), ("Fill (%)", "Remplissage (%)"), ("Net additions / 6 months", "Solde sur 6 mois"),
        ("Net / month", "Solde / mois"), ("Estimated months to full", "Estimation avant saturation"),
    ]
    _feuille(ws, colonnes, [[x["appareil"], x["boites"], x["places"], x["libres"], x["remplissage_pct"],
                             x["net_6_mois"], x["net_par_mois"], x["estimation"]] for x in stats["appareils"]], anglais)
    ws = wb.create_sheet("Shelves" if anglais else "Étages")
    _feuille(ws, [("Equipment", "Appareil"), ("Shelf", "Étage"), ("Boxes", "Boîtes"), ("Places", "Places"),
                  ("Free", "Libres"), ("Fill (%)", "Remplissage (%)")],
             [[x["appareil"], x["etage"], x["boites"], x["places"], x["libres"], x["remplissage_pct"]]
              for x in stats["etages"]], anglais)
    ws = wb.create_sheet("Racks")
    _feuille(ws, [("Equipment", "Appareil"), ("Rack", "Rack"), ("Name", "Nom"), ("Boxes", "Boîtes"),
                  ("Places", "Places"), ("Free", "Libres"), ("Fill (%)", "Remplissage (%)")],
             [[x["appareil"], x["rack"], x["nom"], x["boites"], x["places"], x["libres"], x["remplissage_pct"]]
              for x in stats["racks"]], anglais)
    ws = wb.create_sheet("Containers" if anglais else "Contenants")
    _feuille(ws, [("Equipment", "Appareil"), ("Container", "Contenant"), ("Boxes", "Boîtes"),
                  ("Positions", "Places"), ("Free", "Libres"), ("Fill (%)", "Remplissage (%)")],
             [[x["appareil"], x["contenant"], x["boites"], x["places"], x["libres"], x["remplissage_pct"]]
              for x in stats["contenants"]], anglais)
    ws = wb.create_sheet("Tags")
    _feuille(ws, [("Tag", "Tag"), ("Category", "Catégorie"), ("Boxes", "Boîtes"), ("Tubes", "Tubes"),
                  ("Assigned places", "Places affectées"), ("Occupied places", "Places occupées"),
                  ("Fill (%)", "Remplissage (%)")],
             [[x["tag"], x["categorie"], x["boites"], x["tubes"], x["places_affectees"],
               x["places_occupees"], x["remplissage_pct"]] for x in stats["tags"]], anglais)
    ws = wb.create_sheet("Evolution" if anglais else "Évolution")
    _feuille(ws, [("Month", "Mois"), ("New boxes", "Nouvelles boîtes"), ("Removed boxes", "Retraits"),
                  ("Net change", "Solde")],
             [[x["mois"], x["creations"], x["retraits"], x["net"]] for x in stats["evolution"]], anglais)
    return ecrivain.enregistrer(sans_formule(wb))


def _feuille(ws, colonnes, lignes, anglais):
    ws.append([x[0 if anglais else 1] for x in colonnes])
    for ligne in lignes:
        ws.append(ligne)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="245B73")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        lettre = col[0].column_letter
        largeur = max((len(str(c.value or "")) for c in col), default=8)
        ws.column_dimensions[lettre].width = min(38, max(10, largeur + 2))
