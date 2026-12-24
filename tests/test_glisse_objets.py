"""Le glisser depuis le catalogue conserve la saisie et utilise les cibles 3D."""
from pathlib import Path
import unittest


class GlisseObjets(unittest.TestCase):
    def test_dialogue_et_vue_partagent_la_validation(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        app = (interface / "app.js").read_text(encoding="utf-8")
        vue = (interface / "vue3d.js").read_text(encoding="utf-8")
        dialogue = app.split("function ouvrirAjoutObjet(", 1)[1].split("function nouveauTypeObjet(", 1)[0]
        self.assertIn("setPointerCapture(e.pointerId)", dialogue)
        self.assertIn("placeObjetPossible(cible, depart.type)", dialogue)
        self.assertIn("ouvrirAjoutObjet(cible, { ...valeurs, type: depart.type })", dialogue)
        self.assertIn('cible?.userData.cible?.type === "plateau_case"', vue)
        # Pendant un dépôt, toute l'emprise de l'objet sous le pointeur est validée comme dans la fenêtre.
        self.assertIn("objetPosePorte ? etat.objets_poses[objetPosePorte]?.type : objetExterne", vue)
        self.assertIn("tientIci(vise)", vue)
        self.assertIn("Piles.essayer(etat, c, objetExterne ? { type: objetExterne } : port || {})", vue)
        self.assertIn("Piles.essayer(etat, c, ignorer ?", app)
        self.assertIn('indication.classList.toggle("invalide", !valide)', dialogue)
