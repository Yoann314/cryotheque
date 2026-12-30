"""Ce qui entoure l'inventaire dans une installation : de quoi ouvrir l'application, et un seul dossier pour le reste.

    Cryothèque/
    ├── Cryothèque.xlsx            page d'entrée
    ├── <pièce>/<APPAREIL>.xlsx
    └── Cryothèque (logiciel)/     Cryothèque (Mac).app, (Windows).vbs, (Linux).desktop
        └── logiciel/              LISEZ-MOI.pdf, READ-ME.pdf, LIRE_MOI_IA.md, cryotheque.pyz, python/, LICENCES/
            └── inventaire/        Détails.xlsx, Configuration.xlsx, historique/, Plans (consultation).pdf

La mise à jour ne remplace que cryotheque.pyz : c'est lui qui remet ces fichiers à leur place à l'ouverture. Un
programme d'avant la version 0.5 ne trouve plus l'inventaire ainsi rangé : il s'arrête sans rien écrire.
"""
import os
import re
import shutil
from pathlib import Path

from modeles.generateur.ecriture import NOMS_FICHIERS

from . import __version__, fichiers, lecture, ressources, stockage

LANCEURS = {"Mac": "Cryothèque (Mac).app", "Windows": "Cryothèque (Windows).vbs", "Linux": "Cryothèque (Linux).desktop"}
ANCIEN_MAC = "Cryothèque.app"                                       # jusqu'à la version 0.4
ANCIENS_DOSSIERS = ("Ouvrir Cryothèque", "Open Cryothèque")         # à côté de celui du logiciel, à la version 0.4
SANS_VALEUR = (".DS_Store", "Thumbs.db", "desktop.ini")             # posés par le Finder et l'Explorateur
PLANS = ("Plans (consultation).pdf", "Plans (view only).pdf")
MESSAGES = {
    "fr": dict(DEMARRE="Cryothèque démarre… La première fois, depuis un serveur, cela peut prendre quelques minutes. "
                       "Sa fenêtre s'ouvrira toute seule, et ce message disparaîtra.",
               ECHEC="Cryothèque ne s'est pas ouverte. Montrez ce message à la personne qui l'a installée :",
               ABSENT="Aucun Python utilisable sur cet ordinateur. Voir LISEZ-MOI.pdf.",
               SEPARE="Laissez ce lanceur dans le dossier « Cryothèque (logiciel) » : il ne trouve plus le logiciel. Pour "
                      "l'ouvrir d'ailleurs, créez un raccourci. S'il y est déjà, voir « Premier lancement » dans LISEZ-MOI.pdf.",
               QUARANTAINE="Ce logiciel vient d'internet : macOS bloque le Python livré avec lui. Il n'est pas signé par Apple. "
                           "L'autoriser, si vous faites confiance à ce dossier ? Seul ce logiciel est concerné.",
               AUTORISER="Autoriser", ANNULER="Annuler"),
    "en": dict(DEMARRE="Cryothèque is starting… The first time, from a server, this can take a few minutes. "
                       "Its window will open by itself, and this message will go away.",
               ECHEC="Cryothèque did not open. Show this message to the person who installed it:",
               ABSENT="No usable Python on this computer. See READ-ME.pdf.",
               SEPARE="Keep this launcher in the “Cryothèque (software)” folder: it cannot find the software. To open it from "
                      "elsewhere, create a shortcut. If it is already there, see First launch in READ-ME.pdf.",
               QUARANTAINE="This software came from the internet: macOS blocks the Python supplied with it. It is not signed by Apple. "
                           "Allow it, if you trust this folder? Only this software is affected.",
               AUTORISER="Allow", ANNULER="Cancel"),
}
GUIDES = {"LISEZ-MOI.pdf": ("docs/GUIDE.md", "Cryothèque — mode d'emploi"),
          "READ-ME.pdf": ("docs/GUIDE-en.md", "Cryothèque — user guide"),
          "LIRE_MOI_IA.md": ("docs/LIRE_MOI_IA.md", None)}


def _poser(chemin, octets, mode=0o644):
    """N'écrit que ce qui change ; un collègue qui ouvre au même instant ne lit jamais un fichier à moitié écrit."""
    try:
        if chemin.read_bytes() == octets:
            return False
    except OSError:
        pass
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f".{chemin.name}.{os.getpid()}.tmp")
    try:
        temporaire.write_bytes(octets)
        temporaire.chmod(mode)
        stockage.remplacer(temporaire, chemin)
    finally:
        temporaire.unlink(missing_ok=True)
    return True


def _modele(nom):
    """Fins de ligne d'Unix, même si le programme a été construit sous Windows : /bin/sh refuserait les autres."""
    return ressources.lire(f"programme/lancement/{nom}").decode("utf-8").replace("\r\n", "\n")


def _lanceur(systeme, langue, logiciel):
    """[(chemin dans le lanceur, octets, droits)] ; `logiciel` : nom du dossier du logiciel, où il se trouve."""
    def modele(nom):
        texte = _modele(nom)
        for cle, valeur in dict(MESSAGES[langue], VERSION=__version__, LOGICIEL=logiciel).items():
            texte = texte.replace(f"@{cle}@", valeur)
        return texte
    if systeme == "Mac":
        return [("Contents/MacOS/Cryotheque", modele("mac.sh").encode("utf-8"), 0o755),
                ("Contents/Resources/Cryotheque.icns", ressources.lire("programme/lancement/Cryotheque.icns"), 0o644),
                ("Contents/Info.plist", modele("Info.plist").encode("utf-8"), 0o644)]
    if systeme == "Windows":    # Windows Script Host ne lit les accents que dans un fichier UTF-16 avec sa marque d'ordre
        return [("", modele("windows.vbs").replace("\n", "\r\n").encode("utf-16"), 0o755)]
    return [("", modele("linux.desktop").encode("utf-8"), 0o755)]


def poser_lanceurs(logiciel, langue, systemes=tuple(LANCEURS)):
    """Écrit les lanceurs dans le dossier du logiciel, à côté de logiciel/."""
    logiciel = Path(logiciel)
    for systeme in systemes:
        for relatif, octets, mode in _lanceur(systeme, langue, logiciel.name):
            _poser(logiciel / LANCEURS[systeme] / relatif if relatif else logiciel / LANCEURS[systeme], octets, mode)


def poser_depannage(logiciel):
    """Les lanceurs avec un terminal que cette installation a déjà. Celui de Linux sert aussi à l'ouverture normale."""
    for systeme, nom in (("mac", "Ouvrir Cryothèque (Mac).command"), ("linux", "Ouvrir Cryothèque (Linux).sh")):
        chemin = Path(logiciel) / "logiciel" / "depannage" / nom
        if chemin.is_file():
            texte = _modele("depannage.sh")
            for cle, valeur in dict(CIBLE="", REMONTE="/../..", SYSTEME=systeme).items():
                texte = texte.replace(f"@{cle}@", valeur)
            _poser(chemin, texte.encode("utf-8"), 0o755)


def _est_lanceur(chemin):
    return (chemin / "Contents" / "MacOS" / "Cryotheque").is_file() if chemin.name.endswith(".app") else chemin.is_file()


def ranger_lanceurs(equipe, logiciel, langue):
    """Installation existante : les lanceurs qu'elle a déjà viennent dans le dossier du logiciel. Aucun n'est ajouté.

    Ils y sont déplacés, pas recopiés : un alias de Mac ou une icône du Dock retrouve un fichier déplacé."""
    equipe, logiciel = Path(equipe), Path(logiciel)
    avant = [(logiciel / ANCIEN_MAC, "Mac"), *((equipe / d / n, s) for d in ANCIENS_DOSSIERS for s, n in LANCEURS.items())]
    for ancien, systeme in avant:
        if not _est_lanceur(ancien):
            continue
        if not (logiciel / LANCEURS[systeme]).exists():
            os.rename(ancien, logiciel / LANCEURS[systeme])
        elif ancien.is_dir():
            shutil.rmtree(ancien, ignore_errors=True)
        else:
            ancien.unlink(missing_ok=True)
    poser_lanceurs(logiciel, langue, [s for s, n in LANCEURS.items() if (logiciel / n).exists()])
    poser_depannage(logiciel)
    for dossier in (equipe / d for d in ANCIENS_DOSSIERS):
        _retirer_si_vide(dossier)


def _retirer_si_vide(dossier):
    """Un dossier où quelqu'un a mis autre chose reste en place."""
    try:
        restes = [f for f in dossier.iterdir() if f.name not in SANS_VALEUR and not f.name.startswith("._")]
        if not restes:
            shutil.rmtree(dossier, ignore_errors=True)
    except OSError:
        pass


def a_ranger(logiciel):
    """[(d'où, vers où)] de ce qui est encore à côté des lanceurs, dans l'ordre : Configuration.xlsx dit où est l'inventaire."""
    logiciel = Path(logiciel)
    try:
        noms = {fichiers.plat(n): n for n in os.listdir(logiciel)}
    except OSError:
        return []
    interieur = logiciel.joinpath(*lecture.INTERIEUR)
    classeurs = [NOMS_FICHIERS[langue][i] for i in (2, 1) for langue in ("fr", "en")]
    attendus = [(n, interieur) for n in (*dict.fromkeys(classeurs[:2]), "historique", *classeurs[2:], *PLANS)]
    attendus += [(n, interieur.parent) for n in GUIDES]
    return [(logiciel / noms[fichiers.plat(n)], vers / n) for n, vers in attendus if fichiers.plat(n) in noms]


def ranger_inventaire(pyz, dossier, auteur=""):
    """Classeurs du logiciel, historique et guides quittent la vue de l'équipe pour logiciel/. Vrai si c'est fait.

    Seuls des noms changent, sur le même disque : rien n'est recopié. Interrompu, le rangement reprend à l'ouverture
    suivante ; refusé pour un seul fichier, tout revient à sa place."""
    logiciel = Path(pyz).parent.parent
    if Path(pyz).parent.name != "logiciel" or stockage.absolu(logiciel) != stockage.absolu(lecture.dossier_logiciel(dossier)):
        return False        # le programme d'une installation, sur l'inventaire d'une autre
    inventaire = logiciel.joinpath(*lecture.INTERIEUR)
    gestes = a_ranger(logiciel)
    if not gestes:
        return False
    if any(vers.exists() for _de, vers in gestes if vers.parent == inventaire and vers.name not in PLANS):
        print("Deux inventaires dans ce dossier : aucun n'est déplacé.", flush=True)
        return False
    with stockage.Verrou(logiciel, auteur or "Cryothèque", reprendre=True):
        gestes = a_ranger(logiciel)
        stockage.exiger_aucune_transaction(logiciel)
        stockage.exiger_excel_ferme({de.name: de for de, _vers in gestes if de.suffix == ".xlsx"})
        inventaire.mkdir(exist_ok=True)
        faits = []
        try:
            for de, vers in gestes:
                stockage.remplacer(de, vers)
                faits.append((de, vers))
        except OSError:
            for de, vers in reversed(faits):
                stockage.remplacer(vers, de)
            raise
    print("Dossier rangé : les lanceurs, et un seul dossier pour tout le reste.", flush=True)
    return True


def poser_guides(logiciel, pyz=None):
    """Refait les guides plus anciens que le programme `pyz` ; tous, sans `pyz`."""
    for nom, (source, titre) in GUIDES.items():
        cible = Path(logiciel) / "logiciel" / nom
        try:
            if pyz and cible.stat().st_mtime + 5 > Path(pyz).stat().st_mtime:
                continue
        except OSError:
            pass
        texte = ressources.lire(source)
        if not _poser(cible, guide_pdf(texte.decode("utf-8"), titre) if titre else texte):
            os.utime(cible)     # déjà le bon : on ne le recalcule pas à chaque ouverture


def entretenir(pyz):
    """À l'ouverture d'une installation. Jamais bloquant : un fichier tenu ouvert sera repris la fois suivante."""
    logiciel = Path(pyz).parent.parent
    classeurs, _registre, equipe = lecture.disposition(lecture.dossier_inventaire(logiciel))
    langue = "fr" if classeurs["details"].name in NOMS_FICHIERS["fr"] else "en"
    ranger_lanceurs(equipe, logiciel, langue)
    poser_guides(logiciel, pyz)


def guide_pdf(source, titre):
    """Petit rendu Markdown → PDF (titres, paragraphes, listes, code) avec le générateur maison."""
    from . import pdf
    doc = pdf.Document(titre)
    y = None
    marge, largeur = pdf.MARGE, pdf.LARGEUR - 2 * pdf.MARGE

    def nouvelle_page():
        doc.page()
        doc.rect(0, 0, pdf.LARGEUR, 46, fond="#1f5f99", trait=None)
        doc.texte(marge, 28, titre, 15, gras=True, couleur="#ffffff")
        return 66

    # Créer la première page avant de traiter les titres et les lignes vides.
    # Sans cela, un guide qui commence par un titre Markdown appelle doc.texte
    # avec une coordonnée définie mais sans page PDF ouverte.
    y = nouvelle_page()

    def ecrire(texte, taille=9, gras=False, retrait=0, couleur="#1c2430", interligne=1.35, marque=""):
        nonlocal y
        for i, ligne in enumerate(pdf.couper(texte, taille, largeur - retrait - (8 if gras else 0), 999)):
            if y is None or y > pdf.HAUTEUR - 30:
                y = nouvelle_page()
            if i == 0 and marque:
                doc.texte(marge + 2, y, marque, taille)
            doc.texte(marge + retrait, y, ligne, taille, gras=gras, couleur=couleur)
            y += taille * interligne

    code = False
    for brut in source.splitlines():
        ligne = brut.rstrip()
        if ligne.startswith("```"):
            code = not code
            continue
        if code:
            ecrire(ligne or " ", 8, retrait=10, couleur="#444444")
            continue
        texte = re.sub(r"\*\*(.+?)\*\*|`(.+?)`|\[(.+?)\]\(.+?\)", lambda m: next(g for g in m.groups() if g), ligne)
        if not texte.strip():
            y = (y or 66) + 4
        elif texte.startswith("# "):
            continue  # le titre est dans le bandeau
        elif texte.startswith("## "):
            y = (y or 66) + 6
            if y > pdf.HAUTEUR - 70:
                y = None
            ecrire(texte[3:], 11.5, gras=True, couleur="#1f5f99")
        elif texte.startswith("### "):
            ecrire(texte[4:], 10, gras=True)
        elif re.match(r"^\s*([-*]|\d+\.)\s", texte):
            puce = re.match(r"^\s*([-*]|\d+\.)\s+", texte)
            ecrire(texte[puce.end():], retrait=14, marque="•" if puce.group(1) in "-*" else puce.group(1))
        else:
            ecrire(texte)
    return doc.octets()
