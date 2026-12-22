"""Erreurs à code stable, communes à la commande et à la future interface."""

CODES_RETOUR = {
    "ERREUR": 1,
    "USAGE": 2,
    "INTROUVABLE": 3,
    "ADRESSE_INVALIDE": 4,
    "PLACE_OCCUPEE": 5,
    "VERROUILLE": 6,
    "EXCEL_OUVERT": 7,
    "SOURCE_MODIFIEE": 8,
    "CONFLIT": 9,
    "REPRISE_REQUISE": 10,
    "FICHIERS_INVALIDES": 11,
    "NON_VIDE": 12,
}


class Erreur(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or []

    @property
    def code_retour(self):
        return CODES_RETOUR.get(self.code, 1)
