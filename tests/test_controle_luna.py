"""Contrôle du travail de Luna (Y19 à Y23) : un test par correction côté serveur et interface.

Les contrôles d'interface qui ne demandent pas de navigateur lisent les sources : ils vérifient
qu'un défaut constaté dans le navigateur ne peut pas revenir sans que ce test échoue.
"""

import re
from pathlib import Path

from programme import api, metier
from tests.test_socle import Base

RACINE = Path(__file__).resolve().parents[1]
INTERFACE = RACINE / "interface"


def source(nom):
    return (INTERFACE / nom).read_text(encoding="utf-8")


class PlacerALaSuite(Base):
    """Y21 : « Placer à la suite » range les copies juste après la boîte source."""

    def test_les_copies_suivent_la_boite_source(self):
        inv = self.etat().apres
        source_boite = metier.trouver_boite(inv, "BX17")
        ordre = list(metier.places_existantes(inv)[source_boite.appareil])
        rang_source = ordre.index(metier.cle_place(source_boite))
        apercu = api.calcul(self.d, dict(calcul="apercu_duplication_boites",
                                         parametres=dict(boite="BX17", nombre=2, nom="Copie {n}")))
        rangs = [ordre.index(tuple(b["cle"])) for b in apercu["boites"]]
        self.assertTrue(all(r > rang_source for r in rangs), (rang_source, rangs))
        libres_apres = [i for i, cle in enumerate(ordre) if i > rang_source
                        and not metier.occupant(inv, source_boite.appareil, cle)]
        self.assertEqual(rangs, libres_apres[:2])

    def test_retour_au_debut_quand_plus_de_place_apres(self):
        inv = self.etat().apres
        b = metier.trouver_boite(inv, "BX17")
        libres = metier.places_libres(inv, b.appareil)
        rotation = metier._a_la_suite(inv, b, libres)
        self.assertCountEqual(rotation, libres)  # aucune place perdue ni ajoutée


class FicheBoite2D(Base):
    """Y20 : la fiche 2D affichait « [object HTMLDivElement] » au lieu de la grille."""

    def test_la_fiche_aplatit_ses_groupes_d_elements(self):
        app = source("app.js")
        self.assertIn("function aplatirFiche(", app)
        self.assertIn("const neuf = [...croix, ...aplatirFiche(contenu)];", app)
        self.assertRegex(app, r'\$\("fiche"\)\.replaceChildren\(\.\.\.neuf\)')
        self.assertNotIn("...contenu.filter(Boolean)", app)


class TableauDesTubes(Base):
    """Y22 : les colonnes suivent les types présents dans la boîte, comme sur les photos."""

    def test_colonnes_limitees_aux_types_de_la_boite(self):
        tableau = source("tableau-boite.js")
        self.assertIn("const typesBoite = new Set(tubes.map((t) => t.type)", tableau)
        self.assertIn("if (!typesBoite.has(type.nom)) continue;", tableau)

    def test_colonne_pos_fixe_avec_case_tout_cocher(self):
        tableau = source("tableau-boite.js")
        self.assertIn('class: "tableau-boite-tout"', tableau)
        self.assertNotIn('traduire("Actions")', tableau)
        self.assertNotIn('traduire("Plan A4")', tableau)  # déplacé dans le menu 3D

    def test_panneau_colonnes_compteur_et_consigne(self):
        tableau = source("tableau-boite.js")
        self.assertIn('traduire("affichées")', tableau)
        self.assertIn("glissez ⠿ ou utilisez ↑ ↓", tableau)


class FantomesDuplication(Base):
    """Point 9 : une boîte fantôme par place choisie, déplaçable ; les places prises sont retirées."""

    def test_chaque_place_choisie_porte_un_fantome_glissable(self):
        app = source("app.js")
        self.assertIn("function fantomeDuplication(rang)", app)
        self.assertIn('glissable(attributs, { type: "fantome", adresse: place.adresse })', app)
        self.assertIn('o.type === "fantome" ? deplacerFantome(o.adresse, place.adresse)', app)
        self.assertIn(".fantome-boite {", source("style.css"))

    def test_deplacer_un_fantome_garde_l_ordre_et_refuse_une_place_deja_choisie(self):
        app = source("app.js")
        corps = app[app.index("function deplacerFantome("):app.index("function retirerPlacesOccupees(")]
        self.assertIn("d.destinations[rang] = vers;", corps)
        self.assertIn("d.destinations.includes(vers)", corps)
        self.assertIn("d.apercu = null;", corps)  # l'aperçu doit être recalculé

    def test_conflit_recharge_puis_retire_les_places_occupees(self):
        app = source("app.js")
        apercu = app[app.index("async function previsualiserDuplicationBoites("):]
        apercu = apercu[:apercu.index("\n}\n")]
        self.assertLess(apercu.index("await charger();"), apercu.index("retirerPlacesOccupees(duplication)"))
        creer = app[app.index("async function creerBoitesDupliquees("):]
        creer = creer[:creer.index("\n}\n")]
        self.assertLess(creer.index("await charger();"), creer.index("retirerPlacesOccupees(duplication)"))


class AnimationRestauration(Base):
    """Point 15 : la restauration depuis la corbeille se voit en 3D et se saute d'un clic."""

    def corps(self):
        vue3d = source("vue3d.js")
        debut = vue3d.index("async function animerRestauration(")
        return vue3d, vue3d[debut:vue3d.index("window.Vue3D = ", debut)]

    def test_les_etapes_dans_l_ordre(self):
        _, corps = self.corps()
        etapes = ["pointCollecteur()", "aller(place.d.id)", "tirerRack(place.rack)", "tirerTiroir(place.t.cle)",
                  "trajetRestauration(volant, cible", "rentrerTiroir()", "rentrerRack()"]
        rangs = [corps.index(e) for e in etapes]
        self.assertEqual(rangs, sorted(rangs), etapes)

    def test_sautable_et_respecte_le_mouvement_reduit(self):
        vue3d, corps = self.corps()
        self.assertIn('canvas.addEventListener("pointerdown", sauterRestauration)', corps)
        self.assertIn('e.key === "Escape"', corps)
        self.assertIn('traduire("Passer l\'animation")', corps)
        self.assertIn("mouvementReduit()", corps)
        self.assertIn("finally {\n    finirRestauration(r);", corps)  # sauter laisse tout refermé
        self.assertIn("animerRestauration,", vue3d)

    def test_la_vraie_boite_reste_cachee_pendant_le_vol(self):
        vue3d, _ = self.corps()
        self.assertIn("b.id !== idBoitePortee && !portees.has(b.id) && b.id !== idBoiteEnVol", vue3d)

    def test_branchee_sur_les_boutons_restaurer_de_la_corbeille(self):
        app = source("app.js")
        self.assertIn("async function restaurerDepuisCorbeille(type, id, restaurer)", app)
        self.assertIn("window.Vue3D?.animerRestauration?.(type, id)", app)
        self.assertIn("restaurerDepuisCorbeille(x.type, x.id, x.restaurer)", app)   # tout ce que la corbeille garde


def luminance(hexa):
    canaux = [int(hexa.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    canaux = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canaux]
    return 0.2126 * canaux[0] + 0.7152 * canaux[1] + 0.0722 * canaux[2]


def contraste(a, b):
    clair, sombre = sorted((luminance(a), luminance(b)), reverse=True)
    return (clair + 0.05) / (sombre + 0.05)


class PalettesInterface(Base):
    """Cinq palettes, chacune en clair et en sombre, toutes au niveau WCAG AA."""

    def modes(self):
        js = source("palettes.js")
        blocs = re.findall(r'\{ ("--fond".*?)fond3d', js, re.S)
        return [dict(re.findall(r'"(--[a-z-]+)": "(#[0-9a-fA-F]{6})"', b)) for b in blocs]

    def test_six_palettes_et_cryotech_par_defaut(self):
        js = source("palettes.js")
        self.assertEqual(len(re.findall(r'\{ id: "', js)), 6)
        self.assertIn('const DEFAUT = "cryotech";', js)
        self.assertRegex(js, r'id: "cryotech", nom: "Cryotech", recommandee: true')
        self.assertEqual(len(self.modes()), 12)

    def test_clair_et_sombre_sont_un_theme_pas_des_palettes(self):
        js = source("palettes.js")
        self.assertNotRegex(js, r'id: "(clair|sombre)"')
        for palette in re.split(r'\{ id: "', js)[1:]:
            with self.subTest(palette=palette.split('"', 1)[0]):
                self.assertRegex(palette, r"\bclair: \{")
                self.assertRegex(palette, r"\bsombre: \{")
        self.assertIn("window.CryoPalettes?.changerTheme();", source("app.js"))

    def test_contrastes_aa(self):
        for c in self.modes():
            with self.subTest(fond=c["--fond"]):
                self.assertGreaterEqual(contraste(c["--encre"], c["--fond"]), 4.5)
                self.assertGreaterEqual(contraste(c["--encre"], c["--carte"]), 4.5)
                self.assertGreaterEqual(contraste(c["--gris"], c["--carte"]), 4.5)
                self.assertGreaterEqual(contraste(c["--accent-encre"], c["--accent"]), 4.5)
                self.assertGreaterEqual(contraste(c["--danger"], c["--carte"]), 4.5)

    def test_reglage_page_de_demo_et_3d(self):
        index = source("index.html")
        self.assertIn('id="palette-interface"', index)
        self.assertLess(index.index('src="preferences.js"'), index.index('src="palettes.js"'))
        self.assertLess(index.index('src="palettes.js"'), index.index('src="app.js"'))
        self.assertIn("window.CryoPalettes?.fond3d?.()", source("3d/lumiere.js"))
        self.assertIn("ui.paletteCouleurs = bouchons;", source("app.js"))  # bouchons conseillés appliqués
        demo = source("palettes-demo.js")
        self.assertIn("boite2d(bouchons)", demo)
        self.assertIn("scene3d(x.toile", demo)
        serveur = (RACINE / "programme" / "serveur.py").read_text(encoding="utf-8")
        for fichier in ("palettes.js", "palettes.html", "palettes-demo.js"):
            self.assertIn(f'"/{fichier}": ("{fichier}"', serveur)


def source_3d():
    """La vue 3D complète : la mise en scène (vue3d.js) et les objets rangés dans interface/3d/."""
    fichiers = [INTERFACE / "vue3d.js", *sorted((INTERFACE / "3d").rglob("*.js"))]
    return "\n".join(f.read_text(encoding="utf-8") for f in fichiers)


class PanneauBoiteRefondu(Base):
    """Panneau d'une boîte ouverte : en-tête, barre d'outils, onglets ; plus d'épingle dans le tableau."""

    def fiche(self):
        app = source("app.js")
        return app.split("function ficheBoite(b) {", 1)[1].split("function reglagesBoite(b) {", 1)[0]

    def test_onglets_et_barre_d_outils(self):
        app = source("app.js")
        self.assertIn('const ONGLETS_BOITE = [["tubes", "≡", "Tubes"], ["ajout", "➕", "Ajout en série"], '
                      '["reglages", "⚙", "Réglages"], ["photo", "📷", "Photo"]];', app)
        fiche = self.fiche()
        for outil in ('"Déplacer"', '"Dupliquer"', '"Plan"', '"Corbeille"', "rangTags("):   # les tags s'ouvrent sur eux-mêmes
            self.assertIn(outil, fiche)
        self.assertIn('role: "tablist"', fiche)
        self.assertNotIn('rubrique("Autres actions"', app)  # l'ancien fourre-tout a disparu

    def test_actions_individuelles_du_tableau_y22(self):
        tableau = source("tableau-boite.js")
        # L'épingle a été retirée ; « Sortir » est une pastille de couleur.
        self.assertNotIn("Épingler", tableau)
        self.assertIn("tableau-boite-sortir", tableau)
        self.assertIn('tube.statut === "sorti" ? "Remettre" : "Sortir"', tableau)

    def test_selection_multiple_et_position_qui_ouvre_la_fiche(self):
        tableau = source("tableau-boite.js")
        self.assertIn('agir("modifier_tubes", { modifications })', tableau)
        self.assertIn("function barreSelection(b, lignes, config, rendre, source = null)", tableau)
        self.assertIn("ui.tube = ui.tube === tube.id ? null : tube.id;", tableau)
        self.assertIn("globalThis.dessiner()", tableau)  # le dessiner local du tableau ne redessine pas l'app

    def test_mobile_garde_la_fiche_positionnee(self):
        css = source("style.css")
        self.assertIn("@media (min-width: 901px) { #fiche.fiche-boite { position: relative; } }", css)
        self.assertIn("#fiche.fiche-boite > * { flex-shrink: 0; }", css)

    def test_ajout_ramene_a_l_onglet_tubes(self):
        self.assertIn('ui.ongletBoite = "tubes"; dessiner(); }', source("app.js"))


def bloc_menu_3d(vue3d):
    debut = vue3d.index("const rubriques = [")
    return vue3d[debut:vue3d.index("];", debut)]


class Vue3DControle(Base):
    """Y19, Y23 et point 12, constatés dans le navigateur sur la 3D."""

    def test_y23_etages_et_tiroirs_numerotes_du_bas_vers_le_haut(self):
        vue3d = source_3d()
        self.assertIn("const numero = k + 1;", vue3d)
        self.assertNotIn("a.blocs.length - k", vue3d)
        self.assertNotRegex(vue3d, r"blocs\]\.reverse\(\)")

    def test_y19_la_3d_affiche_l_unite_choisie(self):
        vue3d = source_3d()
        self.assertIn("function temperatureAffichee(", vue3d)
        self.assertIn("CryoTemperature?.afficher", vue3d)
        self.assertNotRegex(vue3d, r"`\$\{[^}]*temperature\}\s*°C`")
        # changer d'unité reconstruit la scène (sinon la console garde l'ancienne valeur)
        self.assertIn("window.Vue3D?.invalider?.()", source("app.js"))

    def test_menu_3d_sans_plan_a4_ni_dessin_des_tiroirs(self):
        vue3d = source("vue3d.js")
        self.assertNotIn("Plan de porte A4", vue3d)
        self.assertNotIn("Dessiner les tiroirs", vue3d)
        # Imprimer et exporter sont des icônes toujours visibles dans la barre de la vue boîte.
        self.assertIn('onclick: imprimerBoite3d, title: "Imprimer le plan de la boîte (A4)"', vue3d)
        self.assertIn('onclick: exporterBoite3d, title: "Exporter la boîte et ses tubes (Excel)"', vue3d)

    def test_menu_3d_sans_doublon_visible(self):
        """Chaque entrée du menu qui existe aussi dans la barre ne s'affiche que si la barre la cache."""
        vue3d, css = source("vue3d.js"), source("style.css")
        menu = bloc_menu_3d(vue3d)
        for libelle in ("Vue de dessus", "Lire le couvercle", "Rentrer le tiroir",
                        "Zoomer", "Dézoomer", "Mode économie"):
            ligne = next(l for l in menu.splitlines() if f'"{libelle}"' in l)
            self.assertRegex(ligne, r'"(moyen|etroit)"\]', libelle)  # classe seulement-moyen / -etroit
        self.assertIn('[[traduire(rentrer), rentrerRack, "moyen"]]', menu)     # rack, étage ou portoir selon l'appareil
        self.assertIn("class: largeur ? `seulement-${largeur}` : null", vue3d)
        self.assertRegex(css, r"\.menu-outils3d-contenu \.seulement-moyen, \.menu-outils3d-contenu \.seulement-etroit \{ display: none !important; \}")
        self.assertRegex(css, r"@container scene3d \(max-width: 960px\) \{[^}]*option-large3d \{ display: none; \}\s*\.menu-outils3d-contenu \.seulement-moyen")

    def test_mode_economie_limite_a_30_images_et_couvre_l_apercu(self):
        """Point 13 : mesuré à 116 images/s en économie pendant une animation ; attendu 30 au plus."""
        vue3d = source("vue3d.js")
        self.assertIn("const INTERVALLE_ECONOMIE = 1000 / 30;", vue3d)
        image = vue3d[vue3d.index("function image(t) {"):]
        self.assertLess(image.index("INTERVALLE_ECONOMIE"), image.index("const dt ="))
        atelier, scene = source("3d/atelier/atelier.js"), source("3d/atelier/scene.js")
        self.assertIn("if (theatre.economie && this.dernier && t - this.dernier < 32) return;", atelier)
        self.assertIn("this.rendu.shadowMap.enabled = !economie;", scene)
        self.assertIn("Math.min(economie ? 1 : 2, window.devicePixelRatio || 1)", scene)
        self.assertIn("title: traduire(TEXTE_ECONOMIE)", vue3d)
        self.assertIn("function reglerDefinition(", vue3d)  # allégée en mouvement, nette à l'arrêt

    def test_poignee_centree_et_sans_bouton_agrandir(self):
        css, app = source("style.css"), source("app.js")
        self.assertIn("#poignee-fiche { flex: none; width: 12px; margin: 0 -12px 0 -12px;", css)
        self.assertRegex(css, r"#poignee-fiche::before \{[^}]*left: 50%;[^}]*margin: -22px 0 0 -2px;")
        self.assertNotIn("boutonAgrandirFiche", app)
        self.assertNotIn(".agrandir-fiche", css)
