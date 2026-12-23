"""Un tableau importé : tout ce qui est lu doit se retrouver dans les classeurs."""
from programme import api, importation, lecture

from .test_socle import Base


class ImportTableau(Base):
    def importer(self, texte):
        brut = importation.lire("liste.csv", texte.encode("utf-8"))
        demande = dict(action="importer_donnees", parametres=dict(
            nom="liste.csv", lignes=importation.canoniser(brut["lignes"], brut["correspondance"])))
        vu = api.agir(self.d, demande, "ia")
        return api.agir(self.d, dict(demande, appliquer=True, apercu=vu["apercu"]), "ia")["resultat"]

    def test_chaque_colonne_arrive_dans_les_classeurs(self):
        colonnes = {"Nom": "IMPORT-1", "Boîte": "Boîte importée", "Format de boîte": "10x10", "Position": "J10", "Type": "ADN",
                    "Tags": "Alice", "Date congélation": "2024-03-12", "Notes": "à vérifier", "Quantité": "50 µL",
                    "Provenance": "plans.xlsx › Feuil1!B4", "Lien": "https://exemple.org/1", "Cycles": "2", "Bouchon": "rouge"}
        texte = "\n".join(";".join(x) for x in (colonnes.keys(), colonnes.values()))
        self.assertEqual(self.importer(texte)["tubes_crees"], 1)
        t = next(x for x in lecture.lire(self.d).inv.tubes if x.nom == "IMPORT-1")
        self.assertEqual((t.ligne, t.colonne, t.type_echantillon, t.tags, t.date_congelation.isoformat(), t.notes, t.quantite,
                          t.provenance, t.lien, t.cycles, t.bouchon),
                         (10, 10, "ADN", ["Alice"], "2024-03-12", "à vérifier", "50 µL", "plans.xlsx › Feuil1!B4",
                          "https://exemple.org/1", 2, "rouge"))
        self.assertEqual(self.importer(texte)["tubes_crees"], 0, "relancer le même import ne crée pas de doublon")
