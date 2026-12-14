"""Reprise d'un export CSV de Jira, Redmine ou OpenProject (0.6.3, lot 1). Module pur.

L'outil d'origine est reconnu à ses en-têtes, en français et en anglais ; le fichier est traduit en
table au format commun (identifiant, niveau, nom, début, fin, avancement, responsable, statut),
comme `msproject.py` le fait pour MS Project. La suite de l'import ne change pas : correspondance
des colonnes, hiérarchie, liens, rapport.

- Niveau : calculé depuis la colonne « parent » ; les lignes sont rangées en arbre (un parent
  avant ses enfants), dans l'ordre du fichier à chaque étage. Un parent absent du fichier, ou une
  boucle, laisse la ligne à la racine.
- Avancement : celui de la colonne « % réalisé » s'il existe, sinon déduit du statut (terminé,
  fermé, résolu : 100 %).
- Dates : « 01/Dec/26 2:30 PM » (Jira), « 01/déc./26 », « 2026-12-01 » ramenées à une date.
- Jira n'a pas de date de début propre : « Début » (champ ajouté) sinon la date de création ; la
  fin est l'échéance, sinon la date de résolution.
"""

from __future__ import annotations

import re
from datetime import date

from app.core.tables import Table, blank, normalize
from app.planning.importer import parse_date

HEADERS = ["Identifiant", "Niveau", "Nom", "Début", "Fin", "Avancement", "Responsable", "Statut"]
SOURCES = ("jira", "redmine", "openproject")
#: Statuts d'un élément terminé (normalisés) : avancement 100 % quand la colonne manque
DONE = {
    "done",
    "closed",
    "resolved",
    "complete",
    "completed",
    "finished",
    "fixed",
    "termine",
    "terminee",
    "ferme",
    "fermee",
    "resolu",
    "resolue",
    "fini",
    "finie",
    "livre",
    "livree",
    "clos",
    "close",
    "cloture",
    "cloturee",
}
# Noms de colonnes (normalisés : sans accent, en minuscules) de chaque outil
SPECS = {
    "jira": {
        "id": ["issue key", "cle de ticket", "cle du ticket", "cle de l issue"],
        "alt_id": ["issue id", "id de ticket", "id du ticket", "id de l issue"],
        "name": ["summary", "resume"],
        "status": ["status", "statut"],
        "parent": [
            "parent",
            "parent id",
            "parent key",
            "id du parent",
            "cle du parent",
            "custom field epic link",
            "epic link",
        ],
        "assignee": ["assignee", "responsable", "assigne", "personne assignee", "assigne a"],
        "start": ["start date", "date de debut", "debut", "custom field start date"],
        "created": ["created", "cree", "date de creation", "creation"],
        "end": ["due date", "date d echeance", "echeance"],
        "resolved": ["resolved", "resolue", "date de resolution", "resolution date"],
        "progress": [],
    },
    "redmine": {
        "id": ["#"],
        "alt_id": [],
        "name": ["subject", "sujet"],
        "status": ["status", "statut"],
        "parent": ["parent task", "tache parente"],
        "assignee": ["assignee", "assigne a", "assigne"],
        "start": ["start date", "debut", "date de debut"],
        "created": ["created", "cree"],
        "end": ["due date", "echeance", "date d echeance", "date de fin"],
        "resolved": [],
        "progress": ["% done", "% realise", "% termine", "% acheve", "avancement"],
    },
    "openproject": {
        "id": ["id"],
        "alt_id": [],
        "name": ["subject", "sujet"],
        "status": ["status", "statut"],
        "parent": ["parent", "parent id", "id du parent"],
        "assignee": ["assignee", "assigne a", "assigne"],
        "start": ["start date", "date de debut", "debut"],
        "created": ["created on", "cree le", "created", "cree"],
        "end": ["finish date", "due date", "date de fin", "date d echeance", "echeance"],
        "resolved": [],
        "progress": ["% complete", "% realise", "% termine", "% acheve", "avancement"],
    },
}


def _index(headers: list[str]) -> dict[str, int]:
    """Nom de colonne normalisé → première colonne qui le porte."""
    found: dict[str, int] = {}
    for i, header in enumerate(headers):
        found.setdefault(normalize(header), i)
    return found


def detect(headers: list[str]) -> str | None:
    """L'outil d'origine d'un export d'après ses en-têtes, ou None."""
    names = _index(headers)

    def has(*options: str) -> bool:
        return any(option in names for option in options)

    if has(*SPECS["jira"]["id"]) and has(*SPECS["jira"]["name"]):
        return "jira"
    subject = has("subject", "sujet")
    if subject and has("#"):
        return "redmine" if has("tracker", "status", "statut") else None
    if subject and has("id") and has("type", "status", "statut"):
        return "openproject"
    return None


def _pick(names: dict[str, int], options: list[str]) -> int | None:
    for option in options:
        if option in names:
            return names[option]
    return None


MONTHS = {
    "jan": 1,
    "janv": 1,
    "january": 1,
    "janvier": 1,
    "feb": 2,
    "fev": 2,
    "fevr": 2,
    "february": 2,
    "fevrier": 2,
    "mar": 3,
    "mars": 3,
    "march": 3,
    "apr": 4,
    "avr": 4,
    "april": 4,
    "avril": 4,
    "may": 5,
    "mai": 5,
    "jun": 6,
    "juin": 6,
    "june": 6,
    "jul": 7,
    "juil": 7,
    "july": 7,
    "juillet": 7,
    "aug": 8,
    "aout": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "septembre": 9,
    "oct": 10,
    "october": 10,
    "octobre": 10,
    "nov": 11,
    "november": 11,
    "novembre": 11,
    "dec": 12,
    "december": 12,
    "decembre": 12,
}
NAMED_MONTH = re.compile(r"^(\d{1,2})[/ .\-]+([^\W\d_]+)\.?[/ .\-]+(\d{2,4})(?!\d)", re.U)


def export_date(value: object) -> object:
    """Date d'un export (« 01/Dec/26 2:30 PM », « 2026-12-01 14:30 », « 01/12/2026 ») ; la valeur
    d'origine si elle n'est pas lisible, pour que le rapport l'annonce."""
    if blank(value):
        return None
    text = str(value).strip()
    match = NAMED_MONTH.match(text)
    if match:
        day, month, year = match.groups()
        number = MONTHS.get(normalize(month))
        if number:
            full = int(year) + (2000 if len(year) == 2 else 0)
            try:
                return date(full, number, int(day))
            except ValueError:
                return text
    try:
        return parse_date(text)
    except ValueError:
        return text


def _ref(value: object) -> str:
    """Référence d'une ligne : « 12 », « #12 », « Tâche #12: sujet » → « 12 » ; une clé Jira telle
    quelle."""
    text = str(value).strip()
    found = re.search(r"#\s*(\d+)", text) or re.match(r"(\d+)\s*$", text)
    return found.group(1) if found else text


def translate(table: Table) -> Table:
    """La table d'un export reconnu, au format commun ; la table donnée sinon."""
    source = detect(table.headers)
    if source is None:
        return table
    spec = SPECS[source]
    names = _index(table.headers)
    col = {key: _pick(names, options) for key, options in spec.items()}

    def cell(values: list[object], key: str) -> object:
        i = col.get(key)
        return values[i] if i is not None and i < len(values) else None

    def text(values: list[object], key: str) -> str | None:
        value = cell(values, key)
        return None if blank(value) else str(value).strip()

    # Références d'une ligne : son identifiant, et pour Jira son numéro interne (le parent d'un
    # export récent est un numéro, celui d'un ancien une clé)
    refs: dict[str, int] = {}
    for i, values in enumerate(table.rows):
        for key in ("id", "alt_id"):
            ref = text(values, key)
            if ref:
                refs.setdefault(_ref(ref), i)
                refs.setdefault(ref, i)

    parent: dict[int, int] = {}
    for i, values in enumerate(table.rows):
        raw = text(values, "parent")
        target = refs.get(_ref(raw)) if raw else None
        if target is not None and target != i:
            parent[i] = target
    children: dict[int, list[int]] = {}
    for child, up in parent.items():
        children.setdefault(up, []).append(child)
    for kids in children.values():
        kids.sort()

    order: list[tuple[int, int]] = []  # (ligne, niveau)
    seen: set[int] = set()

    def walk(root: int) -> None:
        stack = [(root, 1)]
        while stack:
            i, level = stack.pop()
            if i in seen:
                continue
            seen.add(i)
            order.append((i, level))
            stack.extend((k, level + 1) for k in reversed(children.get(i, [])))

    for i in range(len(table.rows)):
        if i not in parent:
            walk(i)
    for i in range(len(table.rows)):  # boucle de parents : ses lignes passent à la racine
        if i not in seen:
            walk(i)

    rows: list[list[object]] = []
    numbers: list[int] = []
    for i, level in order:
        values = table.rows[i]
        status = text(values, "status")
        progress: object = cell(values, "progress")
        if blank(progress):
            progress = 100 if status and normalize(status) in DONE else None
        start = export_date(cell(values, "start")) or export_date(cell(values, "created"))
        end = export_date(cell(values, "end")) or export_date(cell(values, "resolved"))
        rows.append(
            [
                text(values, "id") or str(table.row_numbers[i]),
                level,
                text(values, "name"),
                start,
                end,
                progress,
                text(values, "assignee"),
                status,
            ]
        )
        numbers.append(table.row_numbers[i])
    return Table(list(HEADERS), rows, numbers, [0] * len(rows), table.sheet, source)
