"""Classeurs Excel produits par le serveur (lot EF) : comparaison de scénarios Peak et planning.

Les classeurs partent des vues déjà filtrées par les droits (`arbitrage.view`, `plan.plan_out`) :
un projet non visible n'y est jamais nommé, les montants n'y sont que pour qui les voit. Mise en
forme sobre, lisible sans retouche : titre, en-têtes figés et filtrables, largeurs, formats de
date et de nombre (Excel les affiche selon la langue du poste : 01/03/2027, 1 234,5).
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.cells import workbook_bytes
from app.schemas import PeakView, PlanOut

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

DATE = "DD/MM/YYYY"
MONTH = "MMM YYYY"
DAYS = "#,##0.0"
INT = "#,##0"
EUROS = '#,##0 "€"'
PERCENT = "0%"

HEAD_FILL = PatternFill("solid", fgColor="E7F1FB")
HEAD_LINE = Border(bottom=Side(style="thin", color="9DB3C8"))
MUTED = Font(color="5B6B7B", italic=True)
OVER = Font(color="B42318", bold=True)

STATE = {
    "planned": "planifié",
    "protected": "dates protégées",
    "suspended": "suspendu",
    "stopped": "arrêté",
    "done": "terminé",
    "unplannable": "non planifiable",
}
KIND = {"phase": "Phase", "task": "Tâche", "milestone": "Jalon"}
MILESTONE = {"contractual": "contractuel", "regulatory": "réglementaire", "internal": "interne"}

#: Langue du classeur en cours (0.2.1, L2) : celle de l'écran qui l'exporte
_LANG: ContextVar[str] = ContextVar("workbook_lang", default="fr")

#: Textes des classeurs, du français vers l'anglais (le français est la clé)
EN: dict[str, str] = {
    "Couverture": "Coverage",
    "Sur quoi reposent les chiffres": "What the figures rest on",
    "{stamp} · projets actifs comptés par l'arbitrage": "{stamp} · active projects counted",
    "Vue": "View",
    "Projets comptés": "Projects counted",
    "dont non visibles": "of which not visible",
    "Avec une charge placée": "With a placed load",
    "Avec un budget": "With a budget",
    "Avec des dates": "With dates",
    "Chiffres": "Figures",
    "partiels (sous {n} %)": "partial (below {n} %)",
    "complets": "complete",
    "Demandes simulées sans budget": "Simulated requests without a budget",
    "Scénario en cours (non enregistré)": "Current scenario (not saved)",
    "planifié": "planned",
    "dates protégées": "protected dates",
    "suspendu": "suspended",
    "arrêté": "stopped",
    "terminé": "done",
    "non planifiable": "cannot be planned",
    "Phase": "Phase",
    "Tâche": "Task",
    "Jalon": "Milestone",
    "contractuel": "contractual",
    "réglementaire": "regulatory",
    "interne": "internal",
    "oui": "yes",
    "oui ({kind})": "yes ({kind})",
    "Exporté le {day} · chaque scénario recalculé sur les données du jour": (
        "Exported on {day} · each scenario recalculated on today's data"
    ),
    "Charge par équipe": "Load by team",
    "Projets décalés": "Moved projects",
    "Conflits": "Conflicts",
    "Retard cumulé (semaines)": "Cumulative delay (weeks)",
    "Gain cumulé (semaines)": "Cumulative gain (weeks)",
    "Conflits sur dates protégées": "Conflicts on protected dates",
    "Non planifiables": "Cannot be planned",
    "Renforts (j/h)": "Reinforcements (p-d)",
    "Synthèse": "Summary",
    "Arbitrage · comparaison des scénarios": "Prioritisation · scenario comparison",
    "Indicateur": "Indicator",
    "Coût des renforts": "Cost of reinforcements",
    "Budget {year}": "Budget {year}",
    "Plan validé": "Validated plan",
    "Plan validé : dernier arbitrage du {day}": "Validated plan: last decision of {day}",
    " par {author}": " by {author}",
    "Scénario : ": "Scenario: ",
    "Charge par équipe et par mois (j/h)": "Load by team and month (p-d)",
    "{stamp} · capacité nette de la réserve": "{stamp} · capacity net of the reserve",
    "Équipe": "Team",
    "Mois": "Month",
    "Capacité · {label}": "Capacity · {label}",
    "Charge · {label}": "Load · {label}",
    "Projets décalés et nouvelles dates": "Moved projects and new dates",
    "{stamp} · écart mesuré à la fin du dernier arbitrage validé": (
        "{stamp} · gap measured against the end at the last validated decision"
    ),
    "Scénario": "Scenario",
    "Rang": "Rank",
    "Projet": "Project",
    "État": "State",
    "Début prévu": "Planned start",
    "Fin prévue": "Planned end",
    "Nouveau début": "New start",
    "Nouvelle fin": "New end",
    "Écart (semaines)": "Gap (weeks)",
    "Fin au dernier arbitrage": "End at last decision",
    "{name} (inséré)": "{name} (inserted)",
    "Projet inséré": "Inserted project",
    "Aucun projet décalé dans les vues comparées": "No project moved in the compared views",
    "{stamp} · charge au-delà de la capacité": "{stamp} · load beyond capacity",
    "Dépassement (j/h)": "Overload (p-d)",
    "Projets en cause": "Projects involved",
    "Aucun conflit dans les vues comparées": "No conflict in the compared views",
    "Planning": "Schedule",
    "du {start} au {end} · ": "from {start} to {end} · ",
    "Planning · {span}{progress} % réalisé · exporté le {day}": (
        "Schedule · {span}{progress}% done · exported on {day}"
    ),
    " (+{days} j)": " (+{days} d)",
    "Niveau": "Level",
    "Type": "Type",
    "Nom": "Name",
    "Début": "Start",
    "Fin": "End",
    "Durée (jours)": "Duration (days)",
    "Avancement": "Progress",
    "Responsable": "Owner",
    "Entreprise": "Company",
    "Prédécesseurs": "Predecessors",
    "Date protégée": "Protected date",
    "Date due": "Due date",
    "Chemin critique": "Critical path",
    # Budget (1.0.3 : l'export du budget suit la langue, vérification des profils)
    "Budget : synthèse par exercice et section": "Budget: summary by financial year and section",
    "Exporté le {day}, selon les droits de la personne": (
        "Exported on {day}, as the person's rights allow"
    ),
    "Exercice": "Financial year",
    "Section": "Section",
    "Prévu (€ {unit})": "Planned (€ {unit})",
    "Engagé": "Committed",
    "Réalisé (facturé)": "Actual (invoiced)",
    "Mandaté (payé)": "Paid",
    "Reste à engager": "Left to commit",
    "Élément": "Item",
    "Libellé ou objet": "Label or purpose",
    "Fournisseur": "Supplier",
    "Statut": "Status",
    "Montant (€ {unit})": "Amount (€ {unit})",
    "Disponible": "Available",
    "Facture": "Invoice",
    "Date de facture": "Invoice date",
    "Payée le": "Paid on",
    "Ligne": "Line",
    "Commande {number}": "Order {number}",
    "en cours": "open",
    "soldée": "closed",
    "annulée": "cancelled",
    "Investissement": "Investment",
    "Fonctionnement": "Operating",
    "Non affecté": "Unassigned",
    "TTC": "incl. VAT",
    "HT": "excl. VAT",
}


def w(text: str, **values) -> str:
    """Un texte du classeur dans sa langue, rempli."""
    out = EN.get(text, text) if _LANG.get() == "en" else text
    return out.format(**values) if values else out


def slug(text: str) -> str:
    """Comme `fileName` côté navigateur : « Messagerie et agendas » → « migration-microsoft-365 »
    (sans accents ni ponctuation)."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def to_bytes(book: Workbook) -> bytes:
    """Le classeur enregistré par le point d'écriture commun, protégé des formules."""
    return workbook_bytes(book)


# --- Mise en forme commune ---


def _title(sheet: Worksheet, title: str, subtitle: str) -> None:
    sheet["A1"] = title
    sheet["A1"].font = Font(bold=True, size=14)
    sheet["A2"] = subtitle
    sheet["A2"].font = MUTED


HEADER_ROW = 4


def _table(sheet: Worksheet, headers: list[str], widths: list[float], freeze_cols: int = 0) -> None:
    """En-têtes en ligne 4, figés (avec les `freeze_cols` premières colonnes), filtrables."""
    for col, (label, width) in enumerate(zip(headers, widths, strict=True), start=1):
        cell = sheet.cell(HEADER_ROW, col, label)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
        cell.border = HEAD_LINE
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(col)].width = width
    sheet.row_dimensions[HEADER_ROW].height = 30
    sheet.freeze_panes = sheet.cell(HEADER_ROW + 1, freeze_cols + 1)


def _filter(sheet: Worksheet, columns: int) -> None:
    last = max(sheet.max_row, HEADER_ROW + 1)
    sheet.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(columns)}{last}"


def _formats(sheet: Worksheet, row: int, formats: dict[int, str]) -> None:
    for col, fmt in formats.items():
        sheet.cell(row, col).number_format = fmt


def _day(value) -> date | None:
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


# --- Arbitrage : comparaison de scénarios ---


@dataclass
class Column:
    """Une vue comparée : son libellé, le résultat du moteur, le nom des projets insérés."""

    label: str
    view: PeakView
    extras: dict[str, str] = field(default_factory=dict)

    def __iter__(self):  # « for label, view in columns »
        return iter((self.label, self.view))


def peak_workbook(
    columns: list[Column],
    scenarios: list[dict],
    today: date,
    lang: str = "fr",
) -> Workbook:
    """Une colonne par vue : le plan validé, puis chaque scénario recalculé sur les données du jour.

    `scenarios` décrit les scénarios comparés (nom, auteur, date, note) pour la synthèse."""
    token = _LANG.set(lang)
    try:
        book = Workbook()
        stamp = w(
            "Exporté le {day} · chaque scénario recalculé sur les données du jour",
            day=today.strftime("%d/%m/%Y"),
        )
        _peak_summary(book.active, columns, scenarios, stamp)
        _peak_load(book.create_sheet(w("Charge par équipe")), columns, stamp)
        _peak_shifted(book.create_sheet(w("Projets décalés")), columns, stamp)
        _peak_conflicts(book.create_sheet(w("Conflits")), columns, stamp)
        _peak_coverage(book.create_sheet(w("Couverture")), columns, stamp)
        return book
    finally:
        _LANG.reset(token)


KPIS = [
    ("Projets décalés", "shifted", INT),
    ("Retard cumulé (semaines)", "delay_weeks", INT),
    ("Gain cumulé (semaines)", "gain_weeks", INT),
    ("Conflits sur dates protégées", "conflicts", INT),
    ("Non planifiables", "unplannable", INT),
    ("Renforts (j/h)", "boost_days", DAYS),
]


def _peak_summary(sheet: Worksheet, columns, scenarios, stamp: str) -> None:
    sheet.title = w("Synthèse")
    _title(sheet, w("Arbitrage · comparaison des scénarios"), stamp)
    labels = [label for label, _ in columns]
    _table(sheet, [w("Indicateur"), *labels], [36] + [22] * len(labels), freeze_cols=1)
    row = HEADER_ROW + 1
    for label, key, fmt in KPIS:
        sheet.cell(row, 1, w(label))
        for col, (_, view) in enumerate(columns, start=2):
            sheet.cell(row, col, view.summary.get(key)).number_format = fmt
        row += 1
    # Montants : seulement si la personne les voit pour tous les projets (sinon None partout)
    if any(view.summary.get("boost_cost") is not None for _, view in columns):
        sheet.cell(row, 1, w("Coût des renforts"))
        for col, (_, view) in enumerate(columns, start=2):
            sheet.cell(row, col, view.summary.get("boost_cost")).number_format = EUROS
        row += 1
    if all(view.budget is not None for _, view in columns):
        years = sorted({b["year"] for _, view in columns for b in view.budget or []})
        for year in years:
            sheet.cell(row, 1, w("Budget {year}", year=year))
            for col, (_, view) in enumerate(columns, start=2):
                amount = next((b["scenario"] for b in view.budget or [] if b["year"] == year), 0)
                sheet.cell(row, col, amount).number_format = EUROS
            row += 1
    base = columns[0].view.baseline if columns else None
    row += 1
    if base:
        when = base["created_at"].strftime("%d/%m/%Y")
        text = w("Plan validé : dernier arbitrage du {day}", day=when)
        text += w(" par {author}", author=base["author"]) if base.get("author") else ""
        text += f" ({base['reason']})" if base.get("reason") else ""
        sheet.cell(row, 1, text).font = MUTED
        row += 1
    for s in scenarios:
        parts = [s["name"], s["created_at"].strftime("%d/%m/%Y")]
        parts += [s["author"]] if s.get("author") else []
        parts += [s["note"]] if s.get("note") else []
        sheet.cell(row, 1, w("Scénario : ") + " · ".join(parts)).font = MUTED
        row += 1


def _peak_load(sheet: Worksheet, columns, stamp: str) -> None:
    _title(
        sheet,
        w("Charge par équipe et par mois (j/h)"),
        w("{stamp} · capacité nette de la réserve", stamp=stamp),
    )
    headers = [w("Équipe"), w("Mois")]
    for label, _ in columns:
        headers += [w("Capacité · {label}", label=label), w("Charge · {label}", label=label)]
    _table(sheet, headers, [24, 12] + [16] * (2 * len(columns)), freeze_cols=2)
    base = columns[0].view
    months = [_day(m) for m in base.months]
    by_team = [{t["id"]: t for t in view.teams} for _, view in columns]
    row = HEADER_ROW + 1
    for team in base.teams:
        for m, month in enumerate(months):
            sheet.cell(row, 1, team["name"])
            sheet.cell(row, 2, month).number_format = MONTH
            for k, teams in enumerate(by_team):
                t = teams.get(team["id"], {})
                capacity = (t.get("months_capacity") or [None] * len(months))[m]
                load = (t.get("load") or [None] * len(months))[m]
                cap_cell = sheet.cell(row, 3 + 2 * k, capacity)
                load_cell = sheet.cell(row, 4 + 2 * k, load)
                cap_cell.number_format = load_cell.number_format = DAYS
                if capacity is not None and load is not None and load > capacity + 1e-6:
                    load_cell.font = OVER
            row += 1
    _filter(sheet, len(headers))


def _peak_shifted(sheet: Worksheet, columns, stamp: str) -> None:
    _title(
        sheet,
        w("Projets décalés et nouvelles dates"),
        w("{stamp} · écart mesuré à la fin du dernier arbitrage validé", stamp=stamp),
    )
    headers = [
        w("Scénario"),
        w("Rang"),
        w("Code"),
        w("Projet"),
        w("État"),
        w("Début prévu"),
        w("Fin prévue"),
        w("Nouveau début"),
        w("Nouvelle fin"),
        w("Écart (semaines)"),
        w("Fin au dernier arbitrage"),
    ]
    _table(sheet, headers, [24, 7, 9, 40, 18, 13, 13, 14, 13, 11, 14], freeze_cols=0)
    base = {p["id"]: p for p in columns[0].view.projects}
    row = HEADER_ROW + 1
    for k, (label, view) in enumerate(columns):
        for p in view.projects:
            if p["masked"]:
                continue  # jamais nommé, jamais daté
            ref = base.get(p["id"], {})
            moved = bool(p.get("delta_weeks"))
            changed = k > 0 and (p.get("end") != ref.get("end") or p["state"] != ref.get("state"))
            if not (moved or changed):
                continue
            values = [
                label,
                p["rank"],
                p.get("code"),
                p["name"],
                w(STATE.get(p["state"], p["state"])),
                _day(p.get("planned_start")),
                _day(p.get("planned_end")),
                _day(p.get("start")),
                _day(p.get("end")),
                p.get("delta_weeks"),
                _day(p.get("baseline_end")),
            ]
            for col, value in enumerate(values, start=1):
                sheet.cell(row, col, value)
            _formats(sheet, row, {6: DATE, 7: DATE, 8: DATE, 9: DATE, 10: "+0;-0;0", 11: DATE})
            row += 1
        for extra, inserted in _extras(columns[k]):
            values = [
                label,
                None,
                None,
                w("{name} (inséré)", name=extra),
                w(STATE.get(inserted["state"], "")),
            ]
            values += [None, None, _day(inserted.get("start")), _day(inserted.get("end"))]
            for col, value in enumerate(values, start=1):
                sheet.cell(row, col, value)
            _formats(sheet, row, {8: DATE, 9: DATE})
            row += 1
    if row == HEADER_ROW + 1:
        sheet.cell(row, 1, w("Aucun projet décalé dans les vues comparées")).font = MUTED
    _filter(sheet, len(headers))


def _extras(column: Column):
    for e in column.view.extras:
        yield column.extras.get(e["key"], w("Projet inséré")), e


def _peak_conflicts(sheet: Worksheet, columns, stamp: str) -> None:
    _title(
        sheet,
        w("Conflits sur dates protégées"),
        w("{stamp} · charge au-delà de la capacité", stamp=stamp),
    )
    headers = [
        w(x) for x in ("Scénario", "Équipe", "Mois", "Dépassement (j/h)", "Projets en cause")
    ]
    _table(sheet, headers, [24, 24, 12, 14, 70])
    row = HEADER_ROW + 1
    for label, view in columns:
        for c in view.conflicts:
            values = [label, c["team"], _day(c["month"]), c["overflow"], ", ".join(c["projects"])]
            for col, value in enumerate(values, start=1):
                sheet.cell(row, col, value)
            _formats(sheet, row, {3: MONTH, 4: DAYS})
            row += 1
    if row == HEADER_ROW + 1:
        sheet.cell(row, 1, w("Aucun conflit dans les vues comparées")).font = MUTED
    _filter(sheet, len(headers))


def _peak_coverage(sheet: Worksheet, columns, stamp: str) -> None:
    """Sur quoi reposent les chiffres de chaque vue (0.5.2) : charge, budget, dates."""
    _title(
        sheet,
        w("Sur quoi reposent les chiffres"),
        w("{stamp} · projets actifs comptés par l'arbitrage", stamp=stamp),
    )
    headers = [
        w(x)
        for x in (
            "Vue",
            "Projets comptés",
            "dont non visibles",
            "Avec une charge placée",
            "Avec un budget",
            "Avec des dates",
            "Chiffres",
            "Demandes simulées sans budget",
        )
    ]
    _table(sheet, headers, [30, 14, 14, 18, 16, 16, 22, 40])
    row = HEADER_ROW + 1
    for label, view in columns:
        c = view.coverage or {}
        n = c.get("projects", 0)

        def part(key: str, share: str, c=c, n=n) -> str:
            return f"{c.get(key, 0)} / {n} ({c.get(share, 100)} %)"

        values = [
            label,
            n,
            c.get("hidden", 0),
            part("with_load", "share"),
            part("with_budget", "budget_share"),
            part("with_dates", "dates_share"),
            w("partiels (sous {n} %)", n=c.get("threshold", 80))
            if c.get("partial")
            else w("complets"),
            ", ".join(e["name"] for e in c.get("extras", []) if not e.get("budgeted")),
        ]
        for col, value in enumerate(values, start=1):
            sheet.cell(row, col, value)
        row += 1
    _filter(sheet, len(headers))


# --- Planning ---


def ordered(plan: PlanOut) -> list[tuple[object, int]]:
    """Lignes dans l'ordre du Gantt : chaque élément de premier niveau suivi de ses enfants."""
    ids = {t.id for t in plan.tasks}
    children: dict[uuid.UUID, list] = {}
    for t in plan.tasks:
        if t.parent_id and t.parent_id in ids:
            children.setdefault(t.parent_id, []).append(t)
    out: list[tuple[object, int]] = []

    def visit(task, depth: int) -> None:
        out.append((task, depth))
        for child in children.get(task.id, []):
            visit(child, depth + 1)

    for t in plan.tasks:
        if not t.parent_id or t.parent_id not in ids:
            visit(t, 0)
    return out


def duration(task) -> int:
    """Durée en jours calendaires ; zéro pour un jalon (comme le Gantt)."""
    if task.kind == "milestone":
        return 0
    return (task.end_date - task.start_date).days + 1


def critical_path(plan: PlanOut) -> set[uuid.UUID]:
    """Tâches et jalons sans marge, même calcul que le Gantt (`criticalPath`) : tout retard sur
    eux retarde la fin du projet. Calculé sur les seuls éléments montrés."""
    work = [t for t in plan.tasks if t.kind != "phase"]
    if not work:
        return set()
    by_id = {t.id: t for t in work}
    preds: dict[uuid.UUID, list[uuid.UUID]] = {t.id: [] for t in work}
    succs: dict[uuid.UUID, list[uuid.UUID]] = {t.id: [] for t in work}
    for d in plan.dependencies:
        if d.predecessor_id in by_id and d.successor_id in by_id:
            preds[d.successor_id].append(d.predecessor_id)
            succs[d.predecessor_id].append(d.successor_id)
    origin = min(t.start_date for t in work)
    start = {t.id: (t.start_date - origin).days for t in work}
    finish = max(start[t.id] + duration(t) for t in work)
    order: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()

    def visit(tid: uuid.UUID, stack: set[uuid.UUID]) -> None:
        if tid in seen or tid in stack:
            return
        stack.add(tid)
        for p in preds[tid]:
            visit(p, stack)
        stack.discard(tid)
        seen.add(tid)
        order.append(tid)

    for t in work:
        visit(t.id, set())
    late: dict[uuid.UUID, int] = {}
    for tid in reversed(order):
        after = [late[s] for s in succs[tid] if s in late]
        late[tid] = (min(after) if after else finish) - duration(by_id[tid])
    return {tid for tid in order if late[tid] == start[tid]}


def plan_workbook(plan: PlanOut, today: date, lang: str = "fr") -> Workbook:
    """Une ligne par phase, tâche et jalon montrés par le planning de la personne, dans la
    langue de l'écran (0.2.1, L2)."""
    token = _LANG.set(lang)
    try:
        return _plan_workbook(plan, today)
    finally:
        _LANG.reset(token)


def _plan_workbook(plan: PlanOut, today: date) -> Workbook:
    book = Workbook()
    sheet = book.active
    sheet.title = w("Planning")
    span = ""
    if plan.start_date and plan.end_date:
        span = w(
            "du {start} au {end} · ",
            start=plan.start_date.strftime("%d/%m/%Y"),
            end=plan.end_date.strftime("%d/%m/%Y"),
        )
    _title(
        sheet,
        plan.project_name,
        w(
            "Planning · {span}{progress} % réalisé · exporté le {day}",
            span=span,
            progress=plan.progress,
            day=today.strftime("%d/%m/%Y"),
        ),
    )
    teams = {t.id: t.name for t in plan.teams}
    companies = {c.id: c.name for c in plan.companies}
    people = {p.id: p.name for p in plan.people}
    names = {t.id: t.name for t in plan.tasks}
    preds: dict[uuid.UUID, list[str]] = {}
    for d in plan.dependencies:
        if d.predecessor_id in names:
            lag = w(" (+{days} j)", days=d.lag_days) if d.lag_days else ""
            preds.setdefault(d.successor_id, []).append(names[d.predecessor_id] + lag)
    critical = critical_path(plan) if plan.dependencies else set()
    headers = [
        w("Niveau"),
        w("Type"),
        w("Code"),
        w("Nom"),
        w("Début"),
        w("Fin"),
        w("Durée (jours)"),
        w("Avancement"),
        w("Responsable"),
        w("Équipe"),
        w("Entreprise"),
        w("Prédécesseurs"),
        w("Date protégée"),
        w("Date due"),
        w("Chemin critique"),
    ]
    widths = [8, 9, 9, 44, 12, 12, 9, 11, 22, 20, 20, 40, 15, 12, 10]
    _table(sheet, headers, widths, freeze_cols=0)
    sheet.freeze_panes = sheet.cell(HEADER_ROW + 1, 5)  # code et nom restent à l'écran
    row = HEADER_ROW + 1
    for task, depth in ordered(plan):
        kind = task.kind.value if hasattr(task.kind, "value") else str(task.kind)
        protected = ""
        if task.protected:
            protected = (
                w("oui ({kind})", kind=w(MILESTONE[task.milestone_kind]))
                if task.milestone_kind
                else w("oui")
            )
        responsible = people.get(task.assignee_id) if task.assignee_id else None
        values = [
            depth + 1,
            w(KIND.get(kind, kind)),
            getattr(task, "code", None),
            task.name,
            task.start_date,
            task.end_date,
            duration(task),
            (100 if task.done else task.progress) / 100,
            responsible or task.owner,
            teams.get(task.team_id) if task.team_id else None,
            companies.get(task.company_id) if task.company_id else None,
            ", ".join(preds.get(task.id, [])) or None,
            protected or None,
            task.due_date,
            (w("oui") if task.id in critical else None) if kind != "phase" else None,
        ]
        for col, value in enumerate(values, start=1):
            sheet.cell(row, col, value)
        _formats(sheet, row, {5: DATE, 6: DATE, 7: INT, 8: PERCENT, 14: DATE})
        name = sheet.cell(row, 4)
        name.alignment = Alignment(indent=depth * 2)
        if kind == "phase":
            for col in range(1, len(headers) + 1):
                sheet.cell(row, col).font = Font(bold=True)
        row += 1
    _filter(sheet, len(headers))
    return book
