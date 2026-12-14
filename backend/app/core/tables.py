"""Tableaux lus dans un fichier (CSV, Excel, XML) : la forme commune des imports.

Module pur, sans base de données. Il sert à plusieurs domaines (planning, backlog, annuaire) :
la lecture d'un CSV (encodage, séparateur, ligne d'en-tête) et la table qui en sort vivent donc
ici, dans le commun, pour qu'aucun domaine n'en importe un autre.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass

MAX_ROWS = 5000


class ImportError_(ValueError):
    """Fichier illisible : le message est montré tel quel."""


@dataclass
class Table:
    headers: list[str]
    rows: list[list[object]]  # valeurs brutes, une liste par ligne de données
    row_numbers: list[int]  # numéro de ligne dans le fichier (en-tête = 1 en général)
    indents: list[int]  # retrait Excel de la cellule du nom, 0 en CSV
    sheet: str | None = None
    #: Outil d'origine reconnu à ses en-têtes (« jira », « redmine », « openproject »)
    source: str | None = None


def blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[_\-./()°:]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def header_index(rows: list[list[object]]) -> int:
    """Première ligne avec au moins deux cellules remplies, parmi les dix premières."""
    for i, row in enumerate(rows[:10]):
        if sum(not blank(v) for v in row) >= 2:
            return i
    raise ImportError_(
        "Aucune ligne d'en-tête trouvée : la première ligne doit nommer les colonnes"
    )


def finish(raw: list[list[object]], numbers: list[int], indents_by_row, sheet=None) -> Table:
    h = header_index(raw)
    headers = [str(v).strip() if not blank(v) else "" for v in raw[h]]
    width = len(headers)
    rows, row_numbers, indents = [], [], []
    for i in range(h + 1, len(raw)):
        values = (list(raw[i]) + [None] * width)[:width]
        if all(blank(v) for v in values):
            continue
        rows.append(values)
        row_numbers.append(numbers[i])
        indents.append(indents_by_row(i))
        if len(rows) > MAX_ROWS:
            raise ImportError_(f"Fichier trop long : au plus {MAX_ROWS} lignes")
    if not rows:
        raise ImportError_("Le fichier ne contient aucune ligne sous l'en-tête")
    return Table(headers, rows, row_numbers, indents, sheet)


def csv_table(content: bytes) -> Table:
    """Table d'un fichier CSV : UTF-8 ou Windows-1252, séparateur `;`, `,` ou tabulation."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1252 décode presque tout
        raise ImportError_("Encodage du fichier non reconnu")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    raw: list[list[object]] = [list(r) for r in csv.reader(io.StringIO(text), delimiter=delimiter)]
    if not raw:
        raise ImportError_("Le fichier est vide")
    return finish(raw, list(range(1, len(raw) + 1)), lambda i: 0)
