from unittest.mock import patch

from programme import api, rapprochement
from tests.test_socle import Base


class RechercheCache(Base):
    def test_recherches_reutilisent_le_rapprochement_et_voient_excel(self):
        with patch.object(rapprochement, "rapprocher", wraps=rapprochement.rapprocher) as rapprocher:
            premier = api.chercher(self.d, "FIFI")
            api.chercher(self.d, "RB1")
            self.assertEqual(rapprocher.call_count, 1)
            if premier["boites"]:
                premier["boites"][0]["tags"].append("Modification locale")
                self.assertNotIn("Modification locale", api.chercher(self.d, "FIFI")["boites"][0]["tags"])
            self.taper_plan("FIFI-2-3-1-4", "Nom recherché unique")
            avant = rapprocher.call_count
            trouve = api.chercher(self.d, "Nom recherché unique")
            self.assertTrue(trouve["boites"])
            self.assertEqual(rapprocher.call_count, avant + 1)
