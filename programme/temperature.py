"""Conversions d'affichage Celsius/Fahrenheit ; le modèle garde toujours les degrés Celsius."""

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_CELSIUS = re.compile(r"(?P<nombre>(?:[+\-−]\s*)?\d+(?:[.,]\d+)?)(?:\s*(?:°\s*)?C\b|$)", re.IGNORECASE)
_SAISIE = re.compile(r"^\s*(?P<nombre>[+\-−]?\s*\d+(?:[.,]\d+)?)\s*(?P<unite>(?:°\s*)?[CF]\b)?(?P<reste>.*)$", re.IGNORECASE)
_CELSIUS_EXPLICITE = re.compile(r"(?:[+\-−]\s*)?\d+(?:[.,]\d+)?\s*°\s*C\b", re.IGNORECASE)
_FAHRENHEIT_EXPLICITE = re.compile(r"(?:[+\-−]\s*)?\d+(?:[.,]\d+)?\s*°\s*F\b", re.IGNORECASE)


def _decimal(texte):
    return Decimal(texte.replace("−", "-").replace(" ", "").replace(",", "."))


def _arrondir(valeur):
    if not isinstance(valeur, Decimal):
        valeur = _decimal(str(valeur))
    return valeur.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _nombre(texte, langue):
    valeur = _arrondir(texte)
    rendu = format(valeur, "f").rstrip("0").rstrip(".")
    if rendu in ("", "-0"):
        rendu = "0"
    if texte.strip().startswith("+") and not rendu.startswith("-"):
        rendu = "+" + rendu
    return rendu.replace(".", ",") if langue == "fr" else rendu


def _afficher_simple(temperature, unite="C", langue="fr"):
    """Formate une température stockée en °C selon la préférence d'affichage."""
    texte = "" if temperature is None else str(temperature)
    if str(unite).upper() != "F":
        return texte
    correspondance = _CELSIUS.search(texte)
    if not correspondance or ("°" not in correspondance.group() and correspondance.start() != 0):
        return texte
    try:
        celsius = _decimal(correspondance.group("nombre"))
    except InvalidOperation:
        return texte
    fahrenheit = (celsius * Decimal(9) / Decimal(5)) + Decimal(32)
    try:
        nombre = _nombre(format(fahrenheit, "f"), langue)
    except InvalidOperation:
        return texte
    if correspondance.group("nombre").startswith("+") and not nombre.startswith("-"):
        nombre = "+" + nombre
    return texte[:correspondance.start()] + nombre + " °F" + texte[correspondance.end():]


def afficher(temperature, unite="C", langue="fr"):
    texte = "" if temperature is None else str(temperature)
    if str(unite).upper() == "F" and _CELSIUS_EXPLICITE.search(texte):
        return _CELSIUS_EXPLICITE.sub(lambda m: _afficher_simple(m.group(), unite, langue), texte)
    return _afficher_simple(temperature, unite, langue)


def _vers_celsius_simple(saisie, unite="C"):
    """Convertit la saisie en °C. Une unité explicite dans le champ prévaut sur la préférence."""
    texte = "" if saisie is None else str(saisie).strip()
    if not texte:
        return texte
    correspondance = _SAISIE.match(texte)
    if not correspondance:
        return texte
    unite_saisie = (correspondance.group("unite") or "").upper().replace("°", "").strip()
    if unite_saisie == "C":
        return texte
    if unite_saisie != "F" and str(unite).upper() != "F":
        return texte
    try:
        valeur = _decimal(correspondance.group("nombre"))
    except InvalidOperation:
        return texte
    celsius = (valeur - Decimal(32)) * Decimal(5) / Decimal(9)
    try:
        nombre = format(_arrondir(celsius), "f").rstrip("0").rstrip(".")
    except InvalidOperation:
        return texte
    if nombre in ("", "-0"):
        nombre = "0"
    if correspondance.group("nombre").strip().startswith("+") and not nombre.startswith("-"):
        nombre = "+" + nombre
    return nombre + " °C" + correspondance.group("reste")


def vers_celsius(saisie, unite="C"):
    texte = "" if saisie is None else str(saisie).strip()
    if _FAHRENHEIT_EXPLICITE.search(texte):
        return _FAHRENHEIT_EXPLICITE.sub(lambda m: _vers_celsius_simple(m.group(), "F"), texte)
    return _vers_celsius_simple(texte, unite)
