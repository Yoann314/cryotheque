"""Vérifie les coordonnées du plan 3D à partir de données comparables à l'API."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node.js indisponible")
class PlanPlateaux3D(unittest.TestCase):
    def test_positions_sur_quatre_plateaux_et_compatibilite_ancienne(self):
        interface = Path(__file__).resolve().parents[1] / "interface"
        with tempfile.TemporaryDirectory(prefix="cryo-plan3d-") as temporaire:
            cible = Path(temporaire)
            for dossier in ("3d", "lib"):
                for fichier in (interface / dossier).rglob("*.js"):
                    dest = cible / fichier.relative_to(interface)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(fichier, dest)
            (cible / "package.json").write_text('{"type":"module"}')
            essai = r'''
import assert from "node:assert/strict";
import { decrireAppareil } from "./3d/objets/plan-appareil.js";
import { PAS_PLACE, PLATEAU, UNITE_CM } from "./3d/dimensions.js";
const cases = Array.from({length: 18}, (_, i) => ({adresse: `X-1-${i+1}`}));
const bloc = () => ({titre:[""], lignes:[{libelle:"",groupes:[cases]}]});
const appareil = {id:"X", nom:"X", genre:"paillasse", type:"Paillasse", allure:"etagere",
  blocs:Array.from({length:4}, bloc), description:{dimensions:[], etages:Array.from({length:4}, () =>
    ({colonnes_plateau:6, rangees_plateau:3, hauteur_utile:26}))}};
const plan = decrireAppareil(appareil);
assert.equal(plan.etages.length, 4);
assert.ok(plan.etages.every((e, i, a) => i === 0 || e.y > a[i-1].y));
assert.ok(Math.abs((plan.etages[1].y - plan.etages[0].y) - (26/UNITE_CM + PLATEAU)) < 1e-10);
for (const e of plan.etages) {
  const rack = e.racks[0], positions = rack.tiroirs[0].places;
  assert.deepEqual(rack.grille, {colonnes:6, rangees:3});
  assert.equal(positions.length, 18);
  assert.equal(positions[5].x, 5*PAS_PLACE);
  assert.equal(positions[6].x, 0);
  assert.equal(positions[6].z, PAS_PLACE);
  assert.equal(positions[17].z, 2*PAS_PLACE);
}
appareil.description.etages = [];
const ancien = decrireAppareil(appareil).etages[0].racks[0];
assert.equal(ancien.grille, null);
assert.equal(ancien.tiroirs[0].places[17].z, 0);
'''
            (cible / "essai.mjs").write_text(essai)
            resultat = subprocess.run([shutil.which("node"), str(cible / "essai.mjs")],
                                      text=True, capture_output=True, cwd=cible)
            self.assertEqual(resultat.returncode, 0, resultat.stderr)
