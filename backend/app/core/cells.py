"""Cellules protégées des formules (0.5.3, lot 4, a) : le point d'écriture commun de chaque
classeur et de chaque CSV produits par le serveur.

Une cellule texte qui commence par `=`, `+`, `-`, `@`, une tabulation ou un retour à la ligne
est préfixée d'une apostrophe, pour qu'un tableur ne l'exécute pas comme une formule ; sauf si
elle se lit comme un nombre (`-12,5`, `+3 %`, un écart déjà mis en forme). Les nombres et les
dates ne bougent pas. `tests/test_cells.py` refuse, dans tout `app/`, un classeur enregistré ou
un CSV écrit hors d'ici.
"""

from __future__ import annotations

import csv
import io
import re

from openpyxl import Workbook
from openpyxl.cell.cell import Cell

#: Premiers caractères qu'un tableur lit comme le début d'une formule
DANGER = ("=", "+", "-", "@", "\t", "\r", "\n")
NUMBER = re.compile(r"^[+-]?\d+([.,]\d+)?( ?%)?$")


def safe(value):
    """La valeur telle qu'elle doit sortir dans un tableur."""
    if isinstance(value, str) and value.startswith(DANGER) and not NUMBER.match(value):
        return "'" + value
    return value


def workbook_bytes(book: Workbook) -> bytes:
    """Le classeur enregistré, chaque cellule texte protégée (titres et en-têtes compris)."""
    for sheet in book.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell, Cell) and isinstance(cell.value, str):
                    protected = safe(cell.value)
                    cell.value = protected
                    cell.data_type = "s"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def csv_text(rows, delimiter: str = ";") -> str:
    """Un CSV dont chaque cellule texte est protégée, avant la mise entre guillemets."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter)
    for row in rows:
        writer.writerow([safe(v) for v in row])
    return buffer.getvalue()
