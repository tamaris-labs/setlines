"""Import Excel et CSV (lot L4, cahier des charges section 7). Module pur, sans base de données.

Une ligne par tâche ; seuls le nom et une date sont obligatoires, le reste est déduit :
- dates jj/mm/aaaa, aaaa-mm-jj ou date Excel ; durées en jours ouvrés (« 5 », « 3 sem. ») ;
- niveau (1, 2, 3), numéro WBS (1.2.3) ou retrait Excel pour la hiérarchie ;
- avancement 0–100, « 40 % » ou 0,4 ; prédécesseurs « 4 », « 4FS », « 4;7 » ;
- jalon : oui/non, x, ou durée nulle.
Le rapport dit ce qui a été importé, rejeté (avec motif) et corrigé.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.core.cells import safe
from app.core.tables import (
    MAX_ROWS,
    ImportError_,
    Table,
    blank,
    csv_table,
    finish,
    normalize,
)
from app.models import TaskKind
from app.planning.builder import PlanItem, add_business_days, sub_business_days

__all__ = ["MAX_ROWS", "ImportError_", "Table", "normalize"]
FIELDS = {
    "id": "Identifiant",
    "level": "Niveau ou WBS",
    "name": "Nom",
    "start": "Début",
    "end": "Fin",
    "duration": "Durée",
    "progress": "Avancement",
    "milestone": "Jalon",
    "predecessors": "Prédécesseurs",
    "team": "Équipe",
    "owner": "Responsable",
    "actual_start": "Début réel",
    "actual_end": "Fin réelle",
}
SYNONYMS = {
    "id": ["id", "n", "no", "num", "numero", "identifiant", "#", "ligne", "unique id"],
    "level": [
        "niveau",
        "wbs",
        "edt",
        "niveau hierarchique",
        "outline level",
        "outline number",
        "numero wbs",
        "hierarchie",
    ],
    "name": [
        "nom",
        "tache",
        "taches",
        "nom de la tache",
        "libelle",
        "intitule",
        "designation",
        "activite",
        "task",
        "task name",
        "name",
        "titre",
    ],
    "start": ["debut", "date de debut", "date debut", "start", "start date", "demarrage"],
    "end": ["fin", "date de fin", "date fin", "finish", "end", "end date", "echeance"],
    "duration": ["duree", "duration", "nb jours", "nombre de jours", "jours"],
    "progress": [
        "avancement",
        "% acheve",
        "acheve",
        "% complete",
        "percent complete",
        "progression",
        "pourcentage",
        "%",
    ],
    "milestone": ["jalon", "milestone", "est un jalon"],
    "predecessors": [
        "predecesseurs",
        "predecesseur",
        "predecessors",
        "dependances",
        "depend de",
        "antecedents",
    ],
    "team": ["equipe", "team", "service", "groupe"],
    "actual_start": ["debut reel", "date de debut reel", "actual start", "debut reel (date)"],
    "actual_end": ["fin reelle", "date de fin reelle", "actual finish", "actual end"],
    "owner": [
        "responsable",
        "owner",
        "ressources",
        "resource names",
        "noms ressources",
        "assigne a",
        "pilote",
        "porteur",
    ],
}


@dataclass
class Report:
    imported: int = 0
    phases: int = 0
    milestones: int = 0
    rejected: list[tuple[int, str]] = field(default_factory=list)
    corrected: list[tuple[int, str]] = field(default_factory=list)


# --- Lecture des fichiers ---


def read_table(content: bytes, filename: str) -> Table:
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        return _read_xlsx(content)
    if name.endswith((".csv", ".txt")):
        return _read_csv(content)
    if name.endswith(".xml"):
        from app.planning.msproject import read_msproject

        return read_msproject(content)
    if name.endswith(".mpp"):
        raise ImportError_(
            "Fichier .mpp : dans MS Project, faites Fichier › Enregistrer sous › Format XML, "
            "puis déposez le fichier .xml"
        )
    raise ImportError_("Format non pris en charge : déposez un fichier .xlsx, .csv ou .xml")


#: Taille décompressée d'une archive Excel au-delà de laquelle elle est refusée (bombe de
#: décompression : un petit fichier qui s'étend à des gigaoctets)
MAX_UNPACKED = 50 * 1024 * 1024


def _check_archive(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            total = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as error:
        raise ImportError_("Fichier Excel illisible : enregistrez-le au format .xlsx") from error
    if total > MAX_UNPACKED:
        raise ImportError_("Fichier Excel refusé : son contenu décompressé dépasse 50 Mo")


def _read_xlsx(content: bytes) -> Table:
    from openpyxl import load_workbook

    _check_archive(content)
    try:
        book = load_workbook(io.BytesIO(content), data_only=True)
    except Exception as error:  # fichier corrompu, chiffré, autre format
        raise ImportError_("Fichier Excel illisible : enregistrez-le au format .xlsx") from error
    sheet = book.active
    raw, numbers, cells = [], [], []
    for row in sheet.iter_rows(max_row=MAX_ROWS + 20):
        raw.append([c.value for c in row])
        numbers.append(row[0].row if row else len(raw))
        cells.append(row)
    if not raw:
        raise ImportError_("La feuille est vide")

    def indent(i: int) -> int:
        # Retrait Excel : celui de la cellule la plus en retrait de la ligne (la colonne du nom)
        row = cells[i]
        return max((int(c.alignment.indent or 0) for c in row if c.value is not None), default=0)

    return finish(raw, numbers, indent, sheet.title)


def _read_csv(content: bytes) -> Table:
    # Un export de Jira, Redmine ou OpenProject est reconnu à ses en-têtes et traduit
    from app.planning.sources import translate

    return translate(csv_table(content))


# --- Correspondance des colonnes ---


def suggest_mapping(headers: list[str]) -> dict[str, int]:
    """Colonne proposée pour chaque champ : synonyme exact d'abord, puis synonyme contenu."""
    normalized = [normalize(h) for h in headers]
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for exact in (True, False):
        for key, words in SYNONYMS.items():
            if key in mapping:
                continue
            for i, h in enumerate(normalized):
                if i in used or not h:
                    continue
                hit = h in words if exact else any(len(w) > 2 and w in h for w in words)
                if hit:
                    mapping[key] = i
                    used.add(i)
                    break
    return mapping


# --- Lecture des valeurs ---

DATE_PATTERNS = (
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})"), ("d", "m", "y")),
    (re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})$"), ("d", "m", "yy")),
)
EXCEL_EPOCH = date(1899, 12, 30)


def parse_date(value: object) -> date | None:
    """Date ou None ; lève ValueError si la valeur n'est pas une date reconnue."""
    if blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, int | float):
        if 20000 <= value <= 80000:  # numéro de série Excel
            return EXCEL_EPOCH + timedelta(days=int(value))
        raise ValueError(str(value))
    text = str(value).strip()
    # Formats « lun 03/02/25 » de MS Project : on retire le jour de la semaine
    text = re.sub(r"^[^\d]+\s+", "", text)
    if re.fullmatch(r"\d{5}(\.\d+)?", text):
        return EXCEL_EPOCH + timedelta(days=int(float(text)))
    for pattern, order in DATE_PATTERNS:
        match = pattern.match(text)
        if match:
            parts = dict(zip(order, (int(g) for g in match.groups()), strict=True))
            year = parts.get("y") or 2000 + parts["yy"]
            return date(year, parts["m"], parts["d"])
    raise ValueError(text)


DURATION = re.compile(
    r"^(\d+(?:[.,]\d+)?)\s*(j|jo|jours?|d|days?|sem|semaines?|s|w|weeks?|mois|m|months?|h|heures?|hours?)?\.?\??$"
)


def parse_duration(value: object) -> int | None:
    """Durée en jours ouvrés (arrondie au jour supérieur) ; ValueError si illisible."""
    if blank(value):
        return None
    if isinstance(value, int | float):
        return max(0, -int(-float(value) // 1))
    match = DURATION.match(normalize(value).replace(" ", "") or "")
    if not match:
        raise ValueError(str(value))
    number = float(match.group(1).replace(",", "."))
    unit = (match.group(2) or "j")[0]
    factor = {"j": 1, "d": 1, "s": 5, "w": 5, "m": 20, "h": 1 / 8}[unit]
    days = number * factor
    return int(days) if days == int(days) else int(days) + 1


def parse_progress(value: object) -> int | None:
    if blank(value):
        return None
    if isinstance(value, int | float):
        number = float(value)
        return (
            round(number * 100) if 0 < number <= 1 and isinstance(value, float) else round(number)
        )
    text = str(value).strip().replace(",", ".").replace(" ", "")
    percent = text.endswith("%")
    number = float(text.rstrip("%"))
    if not percent and "." in text and 0 <= number <= 1:
        number *= 100
    return round(number)


TRUE = {"oui", "o", "x", "yes", "y", "vrai", "true", "1", "jalon"}
FALSE = {"non", "n", "no", "faux", "false", "0", "-"}


def parse_flag(value: object) -> bool | None:
    if blank(value):
        return None
    text = normalize(value)
    if text in TRUE:
        return True
    if text in FALSE:
        return False
    raise ValueError(str(value))


def parse_level(value: object, wbs: bool = False) -> int | None:
    """Niveau 1, 2, 3… ; en numérotation WBS (« 1.2.3 »), le nombre de segments."""
    if blank(value):
        return None
    if isinstance(value, int | float) and float(value) == int(value) and not wbs:
        return max(1, int(value))
    text = str(value).strip().rstrip(".")
    if isinstance(value, float) and wbs:
        text = repr(value).rstrip("0").rstrip(".")
    if re.fullmatch(r"\d+(\.\d+)*", text):
        return text.count(".") + 1 if wbs else max(1, int(float(text)))
    raise ValueError(text)


def is_wbs(values: list[object]) -> bool:
    """Une colonne est une numérotation WBS si l'une de ses valeurs contient un point."""
    return any(isinstance(v, str) and "." in v.strip().rstrip(".") for v in values)


PREDECESSOR = re.compile(
    r"^(\d+)\s*(FS|FD|SS|DD|FF|SF|DF)?\s*(?:([+-])\s*(\d+)\s*(?:j|jo|jours?|d|days?)?)?$", re.I
)


def parse_predecessors(value: object) -> list[tuple[str, str, int]]:
    """[(référence, type de lien, décalage en jours)] ; ValueError sur un élément illisible."""
    if blank(value):
        return []
    if isinstance(value, int | float):
        return [(str(int(value)), "FS", 0)]
    out = []
    for token in re.split(r"[;,]", str(value)):
        token = token.strip()
        if not token:
            continue
        match = PREDECESSOR.match(token)
        if not match:
            raise ValueError(token)
        ref, kind, sign, lag = match.groups()
        days = int(lag) * (-1 if sign == "-" else 1) if lag else 0
        out.append((ref, (kind or "FS").upper(), days))
    return out


# --- Construction du planning ---


@dataclass
class Row:
    number: int  # ligne du fichier
    index: int  # rang parmi les lignes de données (1, 2, 3…)
    ref: str  # identifiant (colonne Identifiant, sinon rang)
    level: int
    name: str
    start: date | None
    end: date | None
    duration: int | None
    progress: int
    milestone: bool
    preds: list[tuple[str, str, int]]
    team: str | None
    owner: str | None
    actual_start: date | None = None
    actual_end: date | None = None


def build(
    table: Table,
    mapping: dict[str, int],
    teams: dict[str, object] | None = None,
) -> tuple[list[PlanItem], Report]:
    """Éléments du planning et rapport. `teams` : nom normalisé → identifiant d'équipe."""
    report = Report()
    teams = teams or {}
    if "name" not in mapping:
        raise ImportError_("Indiquez la colonne du nom des tâches")
    if "start" not in mapping and "end" not in mapping:
        raise ImportError_("Indiquez au moins une colonne de date (début ou fin)")

    def cell(values, key):
        i = mapping.get(key)
        return values[i] if i is not None and i < len(values) else None

    wbs = "level" in mapping and is_wbs([cell(v, "level") for v in table.rows])
    rows: list[Row] = []
    for index, (values, number, indent) in enumerate(
        zip(table.rows, table.row_numbers, table.indents, strict=True), start=1
    ):
        name = cell(values, "name")
        if blank(name):
            report.rejected.append((number, "nom manquant"))
            continue
        # Une formule de tableur n'est jamais reprise telle quelle (« =… » devient « '=… »)
        name = safe(str(name).strip())
        problems = []

        def read(key, parser, issues=problems, values=values):
            try:
                return parser(cell(values, key))
            except (ValueError, TypeError):
                # Libellé tel quel (« Début illisible (…) ») : l'anglais le reconnaît (1.2.1)
                issues.append(f"{FIELDS[key]} illisible ({cell(values, key)})")
                return None

        start, end = read("start", parse_date), read("end", parse_date)
        duration = read("duration", parse_duration)
        progress = read("progress", parse_progress)
        flag = read("milestone", parse_flag)
        actual_start, actual_end = read("actual_start", parse_date), read("actual_end", parse_date)
        level = read("level", lambda v: parse_level(v, wbs)) if "level" in mapping else None
        if level is None:
            level = indent + 1 if "level" not in mapping else 1
        try:
            preds = parse_predecessors(cell(values, "predecessors"))
        except ValueError as error:
            problems.append(f"prédécesseur illisible ({error}), liens ignorés")
            preds = []
        for problem in problems:
            report.corrected.append((number, problem))
        if progress is not None and not 0 <= progress <= 100:
            report.corrected.append((number, f"avancement {progress} ramené entre 0 et 100"))
            progress = min(100, max(0, progress))
        ref = cell(values, "id")
        rows.append(
            Row(
                number=number,
                index=index,
                ref=str(int(ref))
                if isinstance(ref, float) and ref == int(ref)
                else str(ref).strip()
                if not blank(ref)
                else str(index),
                level=level,
                name=name,
                start=start,
                end=end,
                duration=duration,
                progress=progress or 0,
                milestone=bool(flag) if flag is not None else duration == 0,
                preds=preds,
                team=None if blank(cell(values, "team")) else str(cell(values, "team")).strip(),
                owner=None if blank(cell(values, "owner")) else str(cell(values, "owner")).strip(),
                actual_start=actual_start,
                actual_end=actual_end,
            )
        )

    # Hiérarchie : une ligne de niveau 1 qui a des enfants devient une phase ; un regroupement
    # plus profond est retiré, ses tâches rejoignent la phase (Setlines : phases → tâches)
    has_children = {
        r.number: i + 1 < len(rows) and rows[i + 1].level > r.level for i, r in enumerate(rows)
    }
    items: list[PlanItem] = []
    key_of: dict[str, str] = {}  # référence → clé de l'élément
    pending: dict[str, list[tuple[str, str, int]]] = {}  # liens lus, résolus plus bas
    group_members: dict[str, list[str]] = {}  # référence d'un regroupement retiré → clés
    open_groups: list[tuple[int, str]] = []  # (niveau, référence) des regroupements ouverts
    phase_key: str | None = None
    for r in rows:
        while open_groups and open_groups[-1][0] >= r.level:
            open_groups.pop()
        if r.level == 1:
            phase_key = None
        if has_children[r.number]:
            if r.level == 1:
                phase_key = f"r{r.number}"
                items.append(PlanItem(phase_key, TaskKind.phase, r.name, row=r.number))
                key_of[r.ref] = phase_key
                report.phases += 1
            else:
                report.corrected.append(
                    (
                        r.number,
                        f"regroupement de niveau {r.level} retiré, ses tâches rejoignent la phase",
                    )
                )
                group_members[r.ref] = []
            open_groups.append((r.level, r.ref))
            continue

        start, end = r.start, r.end
        if start is None and end is None:
            report.rejected.append((r.number, "aucune date (début ou fin)"))
            continue
        if r.milestone:
            when = start or end
            item = PlanItem(f"r{r.number}", TaskKind.milestone, r.name, when, when, row=r.number)
            report.milestones += 1
        else:
            days = r.duration
            if start is None:
                start = sub_business_days(end, days or 5)
                if days is None:
                    report.corrected.append((r.number, "début déduit : fin moins 5 jours ouvrés"))
            if end is None:
                end = add_business_days(start, days or 5)
                if days is None:
                    report.corrected.append((r.number, "fin déduite : début plus 5 jours ouvrés"))
            if end < start:
                report.corrected.append((r.number, "fin avant le début : fin ramenée au début"))
                end = start
            item = PlanItem(
                f"r{r.number}", TaskKind.task, r.name, start, end, progress=r.progress, row=r.number
            )
            report.imported += 1
        if r.level > 1 and phase_key:
            item.parent = phase_key
        if r.owner:
            item.owner = r.owner[:120]
        item.actual_start, item.actual_end = r.actual_start, r.actual_end
        if r.team:
            team = teams.get(normalize(r.team))
            if team is not None:
                item.team_id = team
            else:
                report.corrected.append((r.number, f"équipe « {r.team} » inconnue, laissée vide"))
        items.append(item)
        key_of[r.ref] = item.key
        for _, group in open_groups:
            if group in group_members:
                group_members[group].append(item.key)
        pending[item.key] = list(r.preds)

    report.imported += report.milestones
    # Liens : référence → clé ; un regroupement retiré compte pour ses tâches. Le type du lien est
    # gardé (0.4.0) : FD, DD, DF de la notation française deviennent FS, SS, SF
    by_key = {i.key: i for i in items}
    for item in items:
        item.deps = []
        for ref, code, lag in pending.get(item.key, []):
            kind = FRENCH_LINKS.get(code, code)
            other = by_key.get(key_of.get(ref, ""))
            if (
                kind == "FS"
                and item.kind == TaskKind.milestone
                and other is not None
                and lag == 0
                and item.start is not None
                and item.start == (other.end or other.start)
            ):
                # Jalon posé le jour où finit son prédécesseur (usage MS Project) : même jour
                lag = -1
            if ref in group_members:
                members = group_members[ref]
                if members:
                    # Un regroupement : sa première tâche pour un lien depuis son début, sa
                    # dernière pour un lien depuis sa fin
                    if kind[0] == "S":
                        anchor = min(members, key=lambda k: by_key[k].start or date.max)
                    else:
                        anchor = max(
                            members, key=lambda k: by_key[k].end or by_key[k].start or date.min
                        )
                    item.deps.append(_link(anchor, lag, kind))
                continue
            key = key_of.get(ref)
            if key is None or by_key[key].kind == TaskKind.phase:
                report.corrected.append((item.row, f"prédécesseur {ref} introuvable, lien ignoré"))
                continue
            item.deps.append(_link(key, lag, kind))
    return items, report


#: Notation française des liens (FD, DD, FF, DF) → codes de MS Project
FRENCH_LINKS = {"FD": "FS", "DD": "SS", "DF": "SF"}


def _link(key: str, lag: int, kind: str) -> tuple[str, int] | tuple[str, int, str]:
    """Lien d'un élément construit : le type n'est écrit que s'il n'est pas fin-début."""
    return (key, lag) if kind == "FS" else (key, lag, kind)
