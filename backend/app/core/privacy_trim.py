"""Export des données d'une personne : colonnes JSON réduites à ce qui la concerne (0.6.8).

Certaines colonnes JSON portent, à côté du nom de la personne, des données d'autres équipes :
l'export d'une personne n'en garde que ce qui la concerne. Le bilan figé à la clôture d'un
incrément couvre toutes les équipes, y compris celles qu'elle ne lit pas : seul `closed_by` sort.
"""

from __future__ import annotations

#: (table, colonne JSON) -> clés gardées dans l'export d'une personne
PERSON_TRIM = {("program_increment", "closing_snapshot"): ("closed_by",)}


def trimmed(table: str, row: dict) -> dict:
    out = dict(row)
    for (t, column), keep in PERSON_TRIM.items():
        if t == table and isinstance(out.get(column), dict):
            out[column] = {k: v for k, v in out[column].items() if k in keep}
    return out
