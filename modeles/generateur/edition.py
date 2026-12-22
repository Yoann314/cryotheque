"""Repère de publication commun aux plans Excel et aux documents imprimés."""

from datetime import datetime

from programme import __version__


def marque(revision, instant=None):
    instant = instant or datetime.now().astimezone()
    return f"Cryothèque {__version__} · r{revision} · {instant.isoformat(timespec='minutes')}"


def marquer_feuille(ws, revision, instant=None):
    ws.oddFooter.left.text = marque(revision, instant)
    ws.oddFooter.left.size = 8
