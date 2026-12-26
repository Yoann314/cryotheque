"""Compare ce qui est dans Excel avec la dernière version écrite par le logiciel.

Règle (D2) : un seul côté a changé → on le reprend ; les deux ont changé
différemment → conflit. Le logiciel ne tranche jamais seul, et une case vidée
ou une ligne disparue ne suffit jamais à supprimer une boîte.
"""

import re
from dataclasses import dataclass, field

from modeles.generateur.schema import valeur as valeur_schema

from . import metier, objets_poses, piles, temperature
from .copie import copier
from .erreurs import Erreur
from .horloge import aujourdhui
from .lecture import boite_depuis_ligne, entier, normaliser, saisies_de_grille, texte
from .migration import plusieurs_boites


@dataclass
class Rapprochement:
    avant: object                # inventaire tel que le logiciel l'avait publié
    apres: object                # inventaire avec les saisies Excel reprises
    changements: list = field(default_factory=list)
    conflits: list = field(default_factory=list)
    avertissements: list = field(default_factory=list)
    retraits: list = field(default_factory=list)  # (boîte, données de corbeille) confirmés
    photo: dict = None           # metier.photo(apres), tant que rien n'y a touché : la prendre coûte cher

    def prendre_photo(self):
        photo, self.photo = self.photo, None    # une seule fois : elle pèse autant que l'inventaire
        return photo or metier.photo(self.apres)


def _choix(resolutions, *cles):
    """Résolution donnée pour l'une de ces désignations (ID, adresse, cellule)."""
    for cle, v in resolutions.items():
        if normaliser(cle) in (normaliser(c) for c in cles if c):
            resolutions.setdefault("_utilisees", set()).add(cle)
            return v
    return None


def _place(case):
    """Place désignée par une case de plan : (clé de place, champs de la boîte qui s'y range)."""
    chemin = tuple(int(p) for p in (x.strip() for x in texte(case.get("chemin")).split("›")) if p.isdigit())
    niveaux = tuple(entier(case.get(k)) for k in metier.NIVEAUX)
    champs = dict(zip(metier.NIVEAUX, (None, None, None, chemin[-1]) if chemin else niveaux), chemin=chemin)
    return chemin or niveaux, champs


def _deplacements(lot, ref):
    """Boîtes coupées d'une case et collées dans une autre : {boîte: case d'arrivée}, si aucun doute n'est possible."""
    parties, arrivees = {}, {}
    for c in lot.cases:
        ident = texte(c.get("boite"))
        if not c.get("onglet_present"):
            continue
        if ident in ref and not c.get("valeur_plan"):
            parties.setdefault(normaliser(ref[ident]["contenu"]), []).append(ident)
        elif not ident and c.get("valeur_plan"):
            arrivees.setdefault(normaliser(c["valeur_plan"]), []).append(c)
    return {boites[0]: arrivees[nom][0] for nom, boites in parties.items()
            if len(boites) == 1 and len(arrivees.get(nom, ())) == 1}


def rapprocher(lot, resolutions=None):
    resolutions = dict(resolutions or {})
    inv = lot.inv
    conflits, avert, a_retirer = [], [], []

    def conflit(type_, objet, adr, message, choix=()):
        conflits.append(dict(type=type_, objet=objet, adresse=adr, message=message, choix=list(choix)))

    def avec_photo(boite, empreinte_actuelle=False):
        boite.photo = lot.photos_boites.get(boite.id, "")
        if empreinte_actuelle or not boite.photo_sha256:
            boite.photo_sha256 = metier.empreinte_photo(boite.photo)
        return boite

    # 1. Lignes de l'onglet Boîtes.
    lignes, sans_id = {}, []
    for n, l in lot.lignes_boites:
        ident = texte(l.get("id"))
        if not ident:
            sans_id.append((n, l))
        elif ident in lignes:
            conflit("ID_DOUBLE", ident, f"Boîtes ligne {n}",
                    f"L'identifiant {ident} apparaît deux fois (lignes {lignes[ident][0]} et {n}). "
                    "Effacez la colonne ID de la ligne recopiée dans Excel.")
        else:
            lignes[ident] = (n, l)

    cases_par_boite = {texte(c.get("boite")): c for c in lot.cases if texte(c.get("boite"))}

    # Classeurs d'appareil perdus, abîmés ou remplacés : leur dernière version écrite a été lue à la place.
    for role, (etat, message) in lot.ecarts.items():
        fichier = lot.registre[role]["chemin"]
        if etat == "absent":
            avert.append(message)
        elif _choix(resolutions, fichier, role) != "reparer":
            conflit("CLASSEUR_ABIME", fichier, fichier, message, ["reparer"])

    # 2. Référence : ce que le logiciel a publié.
    ref = {}
    if lot.reference:
        ref = lot.reference["boites"]
    else:
        for ident, (_n, l) in lignes.items():
            b = avec_photo(boite_depuis_ligne(inv, l, ident), True)
            case = cases_par_boite.get(ident)
            if case:
                b.contenu = texte(case.get("contenu_ecrit"))
            ref[ident] = metier.photo_boite(inv, b)
        # Une ligne effacée avant le premier enregistrement reste visible dans _Cases.
        for ident, case in cases_par_boite.items():
            if ident not in ref:
                gab = next((a.gabarit_boite for a in inv.appareils if a.id == texte(case.get("appareil"))), "GB01")
                app = next((a for a in inv.appareils if a.id == texte(case.get("appareil"))), None)
                if app and app.hierarchie_libre:
                    parties = [p.strip() for p in texte(case.get("chemin")).split("›")]
                    chemin = tuple(int(p) for p in parties if p.isdigit())
                    b = metier.Boite(ident, texte(case.get("appareil")), None, None, None, chemin[-1],
                                     texte(case.get("contenu_ecrit")), gabarit=gab, chemin=chemin,
                                     detaillee=any(t.boite == ident for t in inv.tubes))
                else:
                    b = metier.Boite(ident, texte(case.get("appareil")),
                                     *(entier(case.get(k)) for k in metier.NIVEAUX),
                                     texte(case.get("contenu_ecrit")), gabarit=gab,
                                     detaillee=any(t.boite == ident for t in inv.tubes))
                ref[ident] = metier.photo_boite(inv, avec_photo(b, True))

    avant = copier(inv)
    if lot.reference:
        avant.objets_poses = [objets_poses.ObjetPose(**p)
                              for p in lot.reference.get("objets_poses", {}).values()]
    avant.boites = [avec_photo(metier.boite_depuis_photo(p)) for p in ref.values()]
    if lot.reference:
        noms = set(lot.reference.get("tags", []))
        avant.tags = [t for t in avant.tags if t.nom in noms]

    ids_pris = set(ref) | set(lignes) | {texte(c.get("objet")) for c in lot.corbeille}
    apres = inv
    for appareil in apres.appareils:
        appareil.temperature = temperature.vers_celsius(appareil.temperature)
    apres.boites = []

    # 3. Chaque boîte connue.
    deplacees = {} if lot.ancien else _deplacements(lot, ref)
    arrivees = {id(c) for c in deplacees.values()}
    for ident, p in ref.items():
        case = cases_par_boite.get(ident)
        adr = p["adresse"]
        cellule = f"{case['onglet']}!{case['cellule']}" if case else None
        if ident not in lignes:
            choix = _choix(resolutions, ident, adr, cellule)
            if choix == "restaurer":
                apres.boites.append(avec_photo(metier.boite_depuis_photo(p)))
            elif choix == "retirer":
                a_retirer.append(ident)
                apres.boites.append(avec_photo(metier.boite_depuis_photo(p)))
            else:
                conflit("LIGNE_DISPARUE", ident, adr,
                        f"La ligne de {ident} « {p['contenu']} » a disparu de l'onglet Boîtes.",
                        ["restaurer", "retirer"])
                apres.boites.append(avec_photo(metier.boite_depuis_photo(p)))
            continue

        _n, ligne = lignes[ident]
        b = avec_photo(boite_depuis_ligne(inv, ligne, ident), True)
        temoin = p["contenu"]
        tableau = b.contenu
        plan = temoin
        if ident in deplacees:
            arrivee = deplacees[ident]
            b.appareil = texte(arrivee.get("appareil"))
            for cle, v in _place(arrivee)[1].items():
                setattr(b, cle, v)
            # La petite ligne n'est pas toujours collée avec le nom : sans elle, les tags restent ceux de la boîte.
            case = dict(case, valeur_tags=arrivee.get("valeur_tags") or case.get("bas_ecrit") or "")
        elif case and case["onglet_present"]:
            plan = case["valeur_plan"]
        elif case:
            avert.append(f"L'onglet « {case['onglet']} » a été renommé ou supprimé : il sera recréé.")

        if plan == tableau:
            valeur = tableau
        elif plan == temoin:
            valeur = tableau
        elif tableau == temoin:
            valeur = plan
        else:
            choix = _choix(resolutions, ident, adr, cellule)
            if choix in ("plan", "tableau"):
                valeur = plan if choix == "plan" else tableau
            elif choix != "retirer":
                conflit("CONTENU", ident, adr,
                        f"Contenu modifié des deux côtés : plan « {plan} », onglet Boîtes « {tableau} » "
                        f"(avant : « {temoin} »).", ["plan", "tableau"])
                valeur = temoin

        if plan != temoin or tableau != temoin:
            if not plan or not tableau:
                choix = _choix(resolutions, ident, adr, cellule)
                if choix == "retirer":
                    a_retirer.append(ident)
                    valeur = temoin
                elif choix == "restaurer":
                    valeur = temoin
                elif choix in ("plan", "tableau") and (plan if choix == "plan" else tableau):
                    valeur = plan if choix == "plan" else tableau
                else:
                    conflits[:] = [c for c in conflits if not (c["objet"] == ident and c["type"] == "CONTENU")]
                    conflit("CASE_VIDEE", ident, adr,
                            f"Le contenu de {ident} « {temoin} » a été effacé. Une case vidée ne supprime "
                            "jamais une boîte.", ["restaurer", "retirer"])
                    valeur = temoin
        b.contenu = valeur
        # La cellule inférieure contient les tags et parfois un indicateur calculé
        # (risque ou remplissage). Seuls les morceaux ajoutés par l'utilisateur
        # sont des tags ; comparer les deux éditions à la dernière publication.
        if case and case["onglet_present"] and case.get("cellule_tags"):
            coord = texte(case["cellule_tags"])
            if not lot.ancien:
                publie = texte(case.get("bas_ecrit"))
            elif lot.reference:
                publie = lot.reference.get("zones_plans", {}).get(case["onglet"], {}).get(coord, "")
            else:
                indicateurs = []
                if b.risque != "aucun":
                    indicateurs.append("⚠ " + valeur_schema("risque", b.risque, inv.langue))
                if b.detaillee:
                    indicateurs.append(inv.remplissage(b))
                publie = " · ".join(indicateurs + b.tags)
            saisi = case.get("valeur_tags") or ""
            if saisi != publie:
                anciens = p.get("tags", []) or []
                elements_publies = [x.strip() for x in publie.split(" · ") if x.strip()]
                calcules = [x for x in elements_publies if x not in anciens]
                tags_plan = [x.strip() for x in re.split(r"\s*·\s*|,", saisi) if x.strip() and x.strip() not in calcules]
                tags_tableau = b.tags
                if (lot.ancien and not lot.reference or tags_tableau != anciens) and tags_plan != tags_tableau:
                    ref_tags = f"{case['onglet']}!{coord}"
                    choix = _choix(resolutions, ref_tags)
                    if choix == "plan":
                        b.tags = tags_plan
                    elif choix != "tableau":
                        conflit("TAGS_PLAN", ident, ref_tags,
                                ("Première synchronisation : les tags du plan et du tableau diffèrent. Choisissez ceux à conserver."
                                 if not lot.reference else
                                 "Tags modifiés à la fois sur le plan et dans l'onglet Boîtes."), ["plan", "tableau"])
                else:
                    b.tags = tags_plan
        apres.boites.append(b)

    # 4. Nouvelles lignes (sans ID ou avec un ID inconnu).
    nouvelles = sans_id + [(n, l) for i, (n, l) in lignes.items() if i not in ref]
    for n, l in nouvelles:
        ident = texte(l.get("id")) or metier.nouvel_id("BX", ids_pris)
        ids_pris.add(ident)
        b = avec_photo(boite_depuis_ligne(inv, l, ident), True)
        if not b.contenu:
            conflit("LIGNE_INCOMPLETE", ident, f"Boîtes ligne {n}",
                    f"Ligne {n} de l'onglet Boîtes : le contenu est vide.")
        apres.boites.append(b)

    # 5. Texte tapé dans une case libre d'un plan.
    for case in lot.cases:
        if texte(case.get("boite")) or id(case) in arrivees:
            continue
        if not case.get("valeur_plan"):
            if case.get("valeur_tags"):
                ref_tags = f"{case['onglet']}!{case['cellule_tags']}"
                conflit("TAGS_SANS_BOITE", ref_tags, ref_tags,
                        "Un tag a été saisi sous une place vide. Ajoutez un nom de boîte avant de synchroniser.")
            continue
        app = texte(case.get("appareil"))
        cle, champs = _place(case)
        contenu = case["valeur_plan"]
        deja = metier.occupant(apres, app, cle)
        if deja:
            if deja.contenu != contenu:
                conflit("PLACE_OCCUPEE", deja.id, metier.adresse(apres, deja),
                        f"La case du plan indique « {contenu} » mais l'onglet Boîtes y place "
                        f"{deja.id} « {deja.contenu} ». Corrigez l'un des deux dans Excel.")
            continue
        ident = metier.nouvel_id("BX", ids_pris)
        ids_pris.add(ident)
        gab = next((a.gabarit_boite for a in apres.appareils if a.id == app), "GB01")
        tags = [x.strip() for x in re.split(r"\s*·\s*|,", case.get("valeur_tags") or "") if x.strip()]
        apres.boites.append(metier.Boite(ident, app, *(champs[k] for k in metier.NIVEAUX), contenu, gabarit=gab,
                                         tags=tags, chemin=champs["chemin"]))

    # 6. Saisies dans les zones calculées du plan (tags, cases hachurées…).
    if lot.reference or lot.zones:
        _verifier_zones_calculees(lot, resolutions, conflit)

    # 7. Tags écrits dans Excel.
    for b in apres.boites:
        noms, crees = metier.resoudre_tags(apres, b.tags)
        b.tags = noms
        for c in crees:
            avert.append(f"Nouveau tag « {c} » saisi dans Excel : créé dans la catégorie « Autre ».")

    # 8. Adresses : existantes et uniques.
    existantes = metier.places_existantes(apres)
    vues = {}
    for b in apres.boites:
        adr = metier.adresse(apres, b)
        cle = metier.cle_place(b)
        if cle not in existantes.get(b.appareil, []):
            conflit("ADRESSE_INVALIDE", b.id, adr,
                    f"{b.id} « {b.contenu} » est à une place qui n'existe pas ({adr}). "
                    "Corrigez la ligne dans Excel.")
        elif (b.appareil, cle) in vues:
            if not any(c["type"] == "PLACE_OCCUPEE" and c["adresse"] == adr for c in conflits):
                conflit("PLACE_OCCUPEE", b.id, adr,
                        f"Deux boîtes à la place {adr} : {vues[(b.appareil, cle)]} et {b.id}.")
        else:
            vues[(b.appareil, cle)] = b.id
        if plusieurs_boites(b.contenu):
            avert.append(f"{adr} « {b.contenu} » : plusieurs boîtes dans une case ? (« / »)")

    ids = {b.id for b in apres.boites}
    for t in apres.tubes:
        if t.statut != "corbeille" and t.boite not in ids and t.boite not in lignes:
            avert.append(f"Tube {t.id} « {t.nom} » : sa boîte {t.boite} est introuvable.")

    _rattacher_emprunts(avant, [])
    _rattacher_emprunts(apres, avert)
    _reprendre_grilles(lot, apres, avert, conflit, resolutions)
    if not conflits:
        piles.tout_tasser(apres)    # une boîte effacée dans Excel laisse descendre ce qu'elle portait
    objets_poses.rapprocher(apres, lot.reference, avert, conflits)

    # Changements = ce qu'Excel apporte par rapport à la publication.
    photo = metier.photo(apres)
    changements = metier.differences(metier.photo(avant), photo)

    # Retraits confirmés par l'utilisateur.
    retraits = []
    if not conflits:
        for ident in a_retirer:
            retraits.append(metier.retirer(apres, ident))

    inutiles = set(resolutions) - resolutions.get("_utilisees", set()) - {"_utilisees"}
    if inutiles:
        raise Erreur("USAGE", "--garder ne correspond à aucun conflit : " + ", ".join(sorted(inutiles)))

    return Rapprochement(avant=avant, apres=apres, changements=changements, conflits=conflits,
                         avertissements=avert, retraits=retraits, photo=None if retraits else photo)


def _premiere_ligne(txt):
    lignes = [l.strip() for l in texte(txt).replace("\r\n", "\n").split("\n") if l.strip()]
    return lignes[0] if lignes else ""


def _rattacher_emprunts(inv, avert):
    """Une adresse tapée dans Excel désigne l'objet qui s'y trouve ; un objet disparu est signalé, sans rien bloquer."""
    tubes, boites = {t.id: t for t in inv.tubes}, {b.id: b for b in inv.boites}
    for e in inv.emprunts:
        if e.get("rendu_le"):
            continue
        cle = normaliser(e["objet"])
        if e["objet"] not in tubes and e["objet"] not in boites:
            trouve = (next((b for b in inv.boites if normaliser(metier.adresse(inv, b)) == cle), None)
                      or next((t for t in inv.tubes if t.boite in boites and normaliser(inv.adresse_tube(t)) == cle), None))
            if not trouve:
                avert.append(f"Emprunt {e['id']} : « {e['objet']} » n'est plus dans l'inventaire.")
                continue
            e["objet"] = trouve.id
        if e["adresse_origine"]:
            continue
        if e["objet"] in boites:
            e["adresse_origine"] = metier.adresse(inv, boites[e["objet"]])
        elif tubes[e["objet"]].boite in boites:
            t = tubes[e["objet"]]
            e.update(adresse_origine=inv.adresse_tube(t), boite_origine=e["boite_origine"] or t.boite,
                     position_origine=e["position_origine"] or inv.position_texte(t))


def _reprendre_grilles(lot, inv, avert, conflit, resolutions):
    """Saisies faites dans les onglets « Tubes … » des cuves d'azote.

    Case vide remplie → nouveau tube à cette position ; première ligne d'un tube corrigée → son nom.
    Une case vidée demande confirmation avant de mettre le tube à la corbeille.
    """
    if not lot.grilles:
        return
    boites = {b.id: b for b in inv.boites}
    tubes = {t.id: t for t in inv.tubes}
    pris = ([t.id for t in inv.tubes] + [texte(l.get("objet")) for l in lot.corbeille]
            + list(getattr(inv, "ids_reserves", []) or []))
    for g in lot.grilles:
        if not g.get("onglet_present"):
            continue
        if g.get("colonnes_inconnues"):
            avert.append(f"{g['onglet_inconnues']} : colonne ajoutée dans le tableau de tubes. "
                         "Les valeurs seront conservées dans « À vérifier » à la synchronisation.")
        if "intacte" in g and g["intacte"] == g["valeur"]:
            continue
        lieu = f"{g.get('onglet')} {g.get('cellule')}"
        tube = tubes.get(texte(g.get("tube")))
        try:
            ecrit, saisi, avant_table, changements = saisies_de_grille(g)
        except (ValueError, TypeError):
            raise Erreur("FICHIERS_INVALIDES", f"Tableau illisible : {lieu}.")
        nom_grille = _premiere_ligne(saisi)
        if "nom" in changements:
            if saisi != ecrit and nom_grille != changements["nom"]:
                conflit("CONFLIT", texte(g.get("tube")), lieu, "Le nom diffère entre la grille et le tableau.")
                continue
            nom_grille = changements["nom"]
        if saisi == ecrit and not changements:
            continue
        nom = nom_grille
        if tube is not None:
            if not nom:
                if (tube.boite, tube.ligne, tube.colonne) != (
                        texte(g.get("boite")), entier(g.get("ligne")), entier(g.get("colonne"))):
                    conflit("CONFLIT", tube.id, lieu, "Le tube a changé de position depuis la publication de la grille.")
                    continue
                ancien_nom = texte(avant_table.get("nom")) or _premiere_ligne(ecrit)
                if tube.nom != ancien_nom:
                    conflit("CONFLIT", tube.id, lieu, "Le nom du tube a aussi été modifié dans Détails.")
                    continue
                choix = _choix(resolutions, tube.id, lieu)
                if choix == "retirer":
                    metier.modifier_tube(inv, tube.id, statut="corbeille")
                    continue
                if choix != "restaurer":
                    conflit("CASE_TUBE_VIDEE", tube.id, lieu,
                            f"{lieu} : la valeur du tube {tube.id} « {tube.nom} » a été effacée. "
                            "Remettre le tube ou le mettre à la corbeille ?",
                            ["restaurer", "retirer"])
                    continue
            elif (saisi != ecrit or "nom" in changements) and nom != tube.nom:
                if tube.nom not in (texte(avant_table.get("nom")) or _premiere_ligne(ecrit), nom):
                    conflit("CONFLIT", tube.id, lieu, "Le nom a aussi été modifié dans Détails.")
                else:
                    tube.nom = nom[:120]
            for cle, valeur in changements.items():
                if cle == "tags":
                    actuels = ", ".join(tube.tags)
                    if actuels not in (texte(avant_table.get(cle)), valeur):
                        conflit("CONFLIT", tube.id, lieu, "Les tags ont aussi été modifiés dans Détails.")
                    else:
                        tube.tags, _ = metier.resoudre_tags(inv, valeur.split(","))
                elif cle.startswith("champ:"):
                    variable = cle[6:]
                    actuel = texte(tube.champs.get(variable))
                    if actuel not in (texte(avant_table.get(cle)), valeur):
                        conflit("CONFLIT", tube.id, lieu, f"La variable {variable} a aussi été modifiée dans Détails.")
                    elif valeur:
                        tube.champs[variable] = valeur
                    else:
                        tube.champs.pop(variable, None)
            continue
        if not nom:
            continue
        b = boites.get(texte(g.get("boite")))
        ligne, colonne = entier(g.get("ligne")), entier(g.get("colonne"))
        if b is None:
            avert.append(f"{lieu} : « {nom} » est dans une boîte qui n'existe plus ; non repris.")
            continue
        if metier.tube_en(inv, b.id, (ligne, colonne)):
            avert.append(f"{lieu} : « {nom} » est écrit sur une position déjà occupée ; non repris.")
            continue
        voisins = [t for t in inv.tubes if t.boite == b.id]
        commun = lambda attr, defaut: (max({getattr(t, attr) for t in voisins},
                                           key=[getattr(t, attr) for t in voisins].count) if voisins else defaut)
        acceptes = metier.types_acceptes_boite(inv, b)
        t = metier.Tube(metier.nouvel_id("TU", pris), b.id, ligne, colonne, nom[:120],
                        commun("type_echantillon", ""),
                        type_tube=commun("type_tube", metier.nom_type_tube(inv, acceptes[0]) if acceptes else "TT01"),
                        notes=f"Saisi dans Excel ({lieu})."
                              + (f" Texte d'origine : « {' · '.join(l.strip() for l in saisi.split(chr(10)) if l.strip())} »."
                                 if "\n" in saisi else ""),
                        date_ajout=aujourdhui())
        if "tags" in changements:
            t.tags, _ = metier.resoudre_tags(inv, changements["tags"].split(","))
        t.champs.update({k[6:]: v for k, v in changements.items() if k.startswith("champ:") and v})
        pris.append(t.id)
        inv.tubes.append(t)
        tubes[t.id] = t
        b.detaillee = True


def _verifier_zones_calculees(lot, resolutions, conflit):
    if lot.ancien:
        publiees = lot.reference.get("zones_plans", {})
        textes_plans = _textes_des_plans(lot, publiees) if publiees else {}
    else:
        publiees = {onglet: ecrits for onglet, (ecrits, _lus) in lot.zones.items()}
        textes_plans = {onglet: lus for onglet, (_ecrits, lus) in lot.zones.items()}
    cases = {}
    for c in lot.cases:
        cases.setdefault(texte(c.get("onglet")), set()).update(
            texte(c.get(cle)) for cle in ("cellule", "cellule_tags") if texte(c.get(cle)))
    # Une colonne ajoutée à un tableau de tubes a déjà sa place : l'onglet « À vérifier ».
    ajoutees = {(g["onglet_inconnues"], c["cellule"].rstrip("0123456789"))
                for g in lot.grilles for c in g.get("colonnes_inconnues", ())}
    for onglet, cellules in publiees.items():
        if onglet not in textes_plans:
            continue
        actuelles, exclues = textes_plans[onglet], cases.get(onglet, set())
        for coord in sorted((set(actuelles) | set(cellules)) - exclues):
            a, b = cellules.get(coord, ""), actuelles.get(coord, "")
            if a == b or not b or (onglet, coord.rstrip("0123456789")) in ajoutees:
                continue
            ref = f"{onglet}!{coord}"
            if _choix(resolutions, ref) == "ignorer":
                continue
            conflit("ZONE_CALCULEE", ref, ref,
                    f"« {b} » a été tapé en {ref}, une zone réécrite par le "
                    "logiciel. Déplacez ce texte, ou confirmez qu'il peut être effacé.",
                    ["ignorer"])


def _textes_des_plans(lot, onglets):
    """Textes des plans d'un inventaire d'avant, où tous sont dans Cryothèque.xlsx."""
    wb = lot.classeur("plans")
    return {onglet: zones_calculees(wb[onglet], ()) for onglet in onglets if onglet in wb.sheetnames}


def zones_calculees(ws, cases):
    """Texte des cellules d'un plan que le logiciel réécrit (tout sauf titre et cases)."""
    res = {}
    for ligne in ws.iter_rows(min_row=3):
        for c in ligne:
            v = texte(c.value)
            if v and c.coordinate not in cases:
                res[c.coordinate] = v
    return res
