"""Comité de portefeuille (E4, 0.1.10) et son dossier (E16).

Une instance hors projet : le comité du numérique, le comité de direction ou la revue de
portefeuille passent en revue plusieurs projets à une date. Le comité porte sa date, son lieu, la
liste des projets examinés et son compte rendu ; le dossier, lui, se calcule à chaque lecture avec
les droits de qui le lit (`indicators.project_rows`) : un projet qu'elle ne lit pas reste
« Projet non visible », un projet confidentiel montre combien, jamais quoi (#301), les montants
n'apparaissent que si elle les voit.

Lire : membres de l'organisation avec un rôle sur toute l'organisation ou une direction (DSI, DGS,
élus) et pilotes. Préparer, modifier, clore : les pilotes (comme Arbitrage)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Response, status
from openpyxl import Workbook
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.arbitrage.arbitrage import can_simulate
from app.compliance.committee import CommitteeCompliance, CompliancePointLine, annotate
from app.core.auth import Context, Ctx, now
from app.core.described import WeatherName
from app.core.richtext import plain
from app.governance.pending import PendingDecision, pending_text
from app.governance.programme import progress_of, shared_figures
from app.models import (
    ArbitrationRequest,
    ArbitrationStatus,
    Committee,
    OrgUnit,
    Portfolio,
    Project,
    ProjectStatus,
    Role,
    Scope,
)

router = APIRouter(prefix="/api/committees", tags=["comités"])

MAX_PROJECTS = 200


# --- Droits ---


def can_read(ctx: Context) -> bool:
    if not ctx.actor.is_member:
        return False
    wide = any(g.scope in (Scope.tenant, Scope.org_unit) for g in ctx.actor.grants)
    return wide or can_simulate(ctx)


def can_prepare(ctx: Context) -> bool:
    return can_simulate(ctx)


def can_change(ctx: Context, row: Committee) -> bool:
    """Modifier, tenir ou supprimer un comité : son auteur, l'administration, un pilote de toute
    l'organisation, ou un pilote qui pilote chacun de ses projets ; les autres pilotes le lisent
    (audit DSI 0.1.10, M1)."""
    from app.core.access import LEVEL as ROLE_LEVEL

    if not can_prepare(ctx):
        return False
    if ctx.actor.is_admin or (row.user_id is not None and row.user_id == ctx.user.id):
        return True
    if any(
        g.scope == Scope.tenant and ROLE_LEVEL[g.role] >= ROLE_LEVEL[Role.pilot]
        for g in ctx.actor.grants
    ):
        return True
    ids = [uuid.UUID(str(i)) for i in row.project_ids or []]
    return bool(ids) and all(ctx.access(i).can_edit for i in ids)


def visible_to(ctx: Context, row: Committee) -> bool:
    """Un comité se liste pour qui le prépare, ou qui y lit au moins un projet (N32) : les
    autres n'y trouveraient que des « Projets non visibles »."""
    if can_change(ctx, row):
        return True
    for i in row.project_ids or []:
        try:
            pid = uuid.UUID(str(i))
        except ValueError:
            continue
        if ctx.access(pid).can_read:
            return True
    return False


def _require_change(ctx: Context, row: Committee) -> None:
    if not can_change(ctx, row):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Ce comité se modifie par son auteur, l'administration "
            "ou un pilote de tous ses projets",
        )


def _require_read(ctx: Context) -> None:
    if not can_read(ctx):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Les comités sont réservés à la direction et aux pilotes",
        )


def _require_prepare(ctx: Context) -> None:
    if not can_prepare(ctx):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Préparer un comité est réservé aux pilotes")


def _get(ctx: Context, committee_id: uuid.UUID) -> Committee:
    row = ctx.session.get(Committee, committee_id)
    if row is None or row.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comité introuvable")
    return row


# --- Schémas ---


class CommitteeIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    held_on: date
    location: str | None = Field(default=None, max_length=200)
    #: Vide : les projets en cours qui demandent attention (météo, date menacée, décision attendue)
    project_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_PROJECTS)
    #: Sans liste : limite l'inscription d'office aux projets de cette direction (N38)
    org_unit_id: uuid.UUID | None = None
    body_id: uuid.UUID | None = None  # instance dont le comité est une séance (0.5.3)


class TakenIn(BaseModel):
    project_id: uuid.UUID
    text: str = Field(min_length=1, max_length=2000)
    replaces_id: uuid.UUID | None = None  # correction d'une décision du comité (0.5.3)


class CommitteePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    held_on: date | None = None
    location: str | None = Field(default=None, max_length=200)
    project_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_PROJECTS)
    notes: str | None = Field(default=None, max_length=20_000)
    closed: bool | None = None
    body_id: uuid.UUID | None = None  # instance (0.5.3) ; null la détache
    #: Décisions prises, une par projet, inscrites au registre dès la saisie (0.5.3)
    decisions: list[TakenIn] | None = Field(default=None, max_length=MAX_PROJECTS)


class Taken(BaseModel):
    """Décision prise par le comité, inscrite au registre d'un projet que la personne lit."""

    id: uuid.UUID
    code: str | None = None  # code court de la décision, « DC-12 » (1.2.0)
    project_id: uuid.UUID
    project: str
    text: str
    #: Qui l'a inscrite et à quelle date (saisie en séance : le jour de la saisie, 0.5.2)
    author: str | None = None
    decided_on: date | None = None


class CommitteeRow(BaseModel):
    id: uuid.UUID
    title: str
    held_on: date
    location: str | None
    projects: int
    closed: bool


class DossierLine(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4) ; aucun pour un projet confidentiel ou non visible
    code: str | None = None
    name: str
    #: Projet non lisible (« Projet non visible ») ou confidentiel (#301)
    masked: bool
    hidden: bool
    org_unit: str | None
    status: str | None
    weather: WeatherName | None
    progress: int | None
    start_date: date | None
    end_date: date | None
    delta_weeks: int | None
    #: Recul de la fin depuis la référence de lancement, en semaines (raison d'une inscription)
    slip_weeks: int | None
    protected_risk: bool
    risk_max: int | None
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None
    pending: list[PendingDecision]
    link: str | None
    #: Pourquoi le projet est inscrit (N38) : `rough`, `swell`, `protected`, `slipped`, `late`,
    #: `pending`, ou `chosen` (choisi à la main). Tiré de ce que la personne lit de la ligne.
    reasons: list[str] = []
    #: Fin au rythme constaté, quand elle dépasse la fin prévue (N12) ; vide pour un programme
    forecast_end: date | None = None
    forecast_slip_days: int | None = None
    #: Pire risque ouvert, à qui voit les risques du projet (N12)
    worst_risk: str | None = None
    #: La personne peut noter une décision en séance sur ce projet (0.5.2) : elle tient le
    #: comité, encore ouvert, et fait avancer le projet
    can_decide: bool = False
    compliance: list[CompliancePointLine] = []  # points obligatoires manquants (0.5.3)


class Totals(BaseModel):
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None
    #: Des montants manquent (projets non visibles ou montants retirés) : total partiel
    partial: bool


class CommitteeOut(BaseModel):
    id: uuid.UUID
    title: str
    held_on: date
    location: str | None
    notes: str | None
    closed: bool
    closed_at: datetime | None
    author: str | None
    can_edit: bool
    lines: list[DossierLine]
    totals: Totals
    #: Date à laquelle le dossier a été figé (clôture) ; vide tant qu'il se calcule à la lecture
    frozen_on: date | None = None
    decisions: list[Taken] = []
    compliance: CommitteeCompliance | None = None  # projets en manque du dossier (0.5.3)
    body: str | None = None  # instance dont le comité est une séance (0.5.3)


# --- Dossier ---

#: Météo consolidée d'un programme : part du budget en grosse mer (mêmes seuils que weather.ts)
ROUGH_SHARE, SWELL_SHARE = 0.25, 0.10


def consolidated(rows: list[dict], shared: dict | None = None) -> dict[uuid.UUID, dict]:
    """Les lignes de `project_rows`, un programme portant le cumul de ses sous-projets, comme la
    Vue d'ensemble (`portfolio.ts`) : budgets additionnés (vides si l'un est masqué), avancement
    pondéré par le budget, météo selon la part du budget en grosse mer, pires risques et reculs.
    Un sous-projet en préparation n'entre pas dans le cumul d'un programme lancé (audit 0.1.10) ;
    `shared` : météo et avancement communs d'un programme (`programme.shared_figures`, 1.0.0)."""
    by_id = {r["id"]: r for r in rows}
    parents = {r["parent_id"] for r in rows if r["parent_id"] is not None}
    out: dict[uuid.UUID, dict] = {}
    for r in rows:
        if r["id"] not in parents:
            out[r["id"]] = r
            continue
        # Un sous-programme vide (0.8.2) n'est pas une feuille
        leaves = [
            x
            for x in rows
            if x["id"] not in parents and x.get("kind") != "program" and _under(x, r["id"], by_id)
        ]
        if r["status"] != ProjectStatus.draft:
            leaves = [x for x in leaves if x["status"] != ProjectStatus.draft]
        common = shared.get(r["id"], {}) if shared and not r.get("masked") else {}
        out[r["id"]] = {**r, **(_rollup(r, leaves) if leaves else {}), **common}
    return out


def _under(row: dict, ancestor: uuid.UUID, by_id: dict[uuid.UUID, dict]) -> bool:
    parent = row["parent_id"]
    while parent is not None:
        if parent == ancestor:
            return True
        parent = by_id[parent]["parent_id"] if parent in by_id else None
    return False


def _rollup(programme: dict, leaves: list[dict]) -> dict:
    def total(key: str) -> float | None:
        values = [x[key] for x in leaves]
        return None if any(v is None for v in values) else sum(values)

    # Règle d'un programme (0.5.0) : avancement pondéré par la charge, terminés à 100 %
    progress = progress_of(leaves, programme["progress"])
    known = [x for x in leaves if x["weather"] is not None]
    if len(known) == 1:
        weather = known[0]["weather"]
    elif known:
        hidden = any(x["budget_planned"] is None for x in known)
        w = [1.0 if hidden else float(x["budget_planned"] or 0) for x in known]
        bad = sum(wi for wi, x in zip(w, known, strict=True) if x["weather"] == "rough")
        rough = bad / (sum(w) or 1)
        weather = "rough" if rough > ROUGH_SHARE else "swell" if rough > SWELL_SHARE else "calm"
    else:
        weather = programme["weather"]
    deltas = [x["delta_weeks"] for x in leaves if x["delta_weeks"] is not None]
    risks = [x["risk_max"] for x in leaves if x["risk_max"] is not None]
    return {
        "budget_planned": total("budget_planned"),
        "budget_committed": total("budget_committed"),
        "budget_spent": total("budget_spent"),
        "progress": progress,
        "weather": weather,
        "delta_weeks": max(deltas) if deltas else programme["delta_weeks"],
        "protected_risk": any(x["protected_risk"] for x in leaves),
        "risk_max": max(risks) if risks else programme["risk_max"],
    }


def programme_rollup(programme, children: list) -> dict | None:
    """Le cumul d'un programme dans l'API (N31), par la logique du comité (`_rollup`).

    `programme` et `children` sont des `ProjectOut` déjà filtrés par les droits : un sous-projet
    que la personne ne lit pas n'y figure pas, un sous-projet confidentiel n'apporte que ses
    montants, comme à la Vue d'ensemble. Rien n'est donc révélé de plus que ce qu'elle lit. Vide
    si le programme n'a aucune feuille visible ; un montant retiré au programme le reste."""

    def leaves_of(nodes: list) -> list:
        out: list = []
        for n in nodes:
            # Un sous-programme vide (0.8.2) n'est pas une feuille
            out.extend(leaves_of(n.children) if n.children else [n] * (n.kind != "program"))
        return out

    def as_row(n) -> dict:
        return {
            "status": n.status,
            "progress": n.progress,
            "effort_total": getattr(n, "effort_total", None),
            "weather": None if n.weather is None else str(n.weather),
            "budget_planned": n.budget_planned,
            "budget_committed": n.budget_committed,
            "budget_spent": n.budget_spent,
            "delta_weeks": None,
            "risk_max": None,
            "protected_risk": False,
        }

    leaves = leaves_of(children)
    if programme.status != ProjectStatus.draft:
        leaves = [x for x in leaves if x.status != ProjectStatus.draft]
    if not leaves:
        return None
    own = as_row(programme)
    out = _rollup(own, [as_row(x) for x in leaves])
    # Les montants que la personne ne voit pas sur le programme restent retirés
    for key in ("budget_planned", "budget_committed", "budget_spent"):
        if own[key] is None:
            out[key] = None
    return {
        "progress": out["progress"],
        "weather": out["weather"],
        "budget_planned": out["budget_planned"],
        "budget_committed": out["budget_committed"],
        "budget_spent": out["budget_spent"],
    }


def _attention(row: dict, pending: set[uuid.UUID]) -> bool:
    return (
        row["weather"] in ("swell", "rough")
        or row["protected_risk"]
        or (row["delta_weeks"] or 0) > 0
        or row["id"] in pending
    )


def _slipped(ctx: Context) -> dict[uuid.UUID, int]:
    """Projets dont la fin a reculé au-delà de leur référence de lancement (comme E2), avec le
    recul en semaines, arrondi au-dessus."""
    out: dict[uuid.UUID, int] = {}
    for p in ctx.session.scalars(
        select(Project).where(
            Project.tenant_id == ctx.tenant.id,
            Project.reference.is_not(None),
            Project.end_date.is_not(None),
        )
    ):
        ref = (p.reference or {}).get("end_date")
        if ref and p.end_date > date.fromisoformat(ref):
            out[p.id] = -(-(p.end_date - date.fromisoformat(ref)).days // 7)
    return out


def _slips_by_line(ctx: Context, top_of: dict) -> dict[uuid.UUID, int]:
    """Recul de chaque projet, et pour un programme le plus fort de ses sous-projets : la raison
    d'une inscription d'office, dite sur la ligne du dossier (audit pilote 0.1.11, M2)."""
    out: dict[uuid.UUID, int] = {}
    for i, weeks in _slipped(ctx).items():
        for key in {i, top_of.get(i, i)}:
            out[key] = max(out.get(key, 0), weeks)
    return out


def _unit_of(ctx: Context) -> Callable[[dict], uuid.UUID | None]:
    """Direction d'un projet (la sienne, sinon celle de son portefeuille)."""
    portfolios = {
        p.id: p.org_unit_id
        for p in ctx.session.scalars(select(Portfolio).where(Portfolio.tenant_id == ctx.tenant.id))
    }
    return lambda r: r["org_unit_id"] or portfolios.get(r["portfolio_id"])


def reasons_of(row: dict, slip: int | None, pending: bool) -> list[str]:
    """Pourquoi un projet est inscrit, d'après ce que sa ligne montre (N38)."""
    out = []
    if row["weather"] == "rough":
        out.append("rough")
    elif row["weather"] == "swell":
        out.append("swell")
    if row["protected_risk"]:
        out.append("protected")
    if slip:
        out.append("slipped")
    if (row["delta_weeks"] or 0) > 0:
        out.append("late")
    if pending:
        out.append("pending")
    return out


def default_projects(ctx: Context, org_unit_id: uuid.UUID | None = None) -> list[uuid.UUID]:
    """Les projets en cours qui demandent attention ; à défaut, tous les projets en cours. Un
    programme compte pour ce qui arrive à ses sous-projets (audit 0.1.10, DSI A1). Avec
    `org_unit_id`, seulement ceux de cette direction (N38)."""
    from app.portfolio.indicators import project_rows

    every = project_rows(ctx)
    top_of = {r["id"]: r["top_id"] for r in every}
    unit_of = _unit_of(ctx)
    rows = [
        r
        for r in consolidated(every, shared_figures(ctx)).values()
        if not r["masked"]
        and r["status"] == ProjectStatus.active
        and r["parent_id"] is None
        and (org_unit_id is None or unit_of(r) == org_unit_id)
    ]
    flagged = {top_of[i] for i in _slipped(ctx) if i in top_of}
    pending = flagged | {
        top_of.get(i, i)
        for i in ctx.session.scalars(
            select(ArbitrationRequest.project_id).where(
                ArbitrationRequest.tenant_id == ctx.tenant.id,
                ArbitrationRequest.status.in_(
                    [ArbitrationStatus.pending, ArbitrationStatus.deferred]
                ),
            )
        )
    }
    chosen = [r for r in rows if _attention(r, pending)] or rows
    chosen.sort(key=lambda r: (r["rank"] or 10_000, r["name"]))
    return [r["id"] for r in chosen][:MAX_PROJECTS]


def _lookahead(ctx: Context, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple]:
    """Fin au rythme constaté et pire risque ouvert de chaque projet lu (N12) : ce qu'un comité
    demande avant de trancher. Par les mêmes fonctions que la fiche du projet, avec ses droits."""
    from app.projects.projection import projection_of

    out: dict[uuid.UUID, tuple] = {}
    if not ids:
        return out
    for p in ctx.session.scalars(
        select(Project).where(Project.tenant_id == ctx.tenant.id, Project.id.in_(ids))
    ):
        access = ctx.access(p.id)
        if not access.can_read or not p.is_leaf:
            continue
        end = slip = None
        if p.status == ProjectStatus.active:
            proj = projection_of(ctx, p, access)
            if proj.slip_days and proj.slip_days > 0:
                end, slip = proj.forecast_end, proj.slip_days
        worst = None
        if access.can_see_risks:
            opened = [r for r in p.risks if not r.closed]
            if opened:
                worst = plain(max(opened, key=lambda r: r.criticality).label)
        out[p.id] = (end, slip, worst)
    return out


def dossier(ctx: Context, committee: Committee) -> tuple[list[DossierLine], Totals]:
    from app.portfolio.indicators import project_rows

    every = project_rows(ctx)
    rows = consolidated(every, shared_figures(ctx))
    slips = _slips_by_line(ctx, {r["id"]: r["top_id"] for r in every})
    units = {
        u.id: u.name
        for u in ctx.session.scalars(select(OrgUnit).where(OrgUnit.tenant_id == ctx.tenant.id))
    }
    portfolios = {
        p.id: p.org_unit_id
        for p in ctx.session.scalars(select(Portfolio).where(Portfolio.tenant_id == ctx.tenant.id))
    }
    ids = [uuid.UUID(str(i)) for i in committee.project_ids or []]
    readable = [i for i in ids if i in rows and not rows[i]["masked"]]
    ahead = _lookahead(ctx, readable)
    pending: dict[uuid.UUID, list[PendingDecision]] = {}
    if readable:
        for a in ctx.session.scalars(
            select(ArbitrationRequest)
            .where(
                ArbitrationRequest.tenant_id == ctx.tenant.id,
                ArbitrationRequest.project_id.in_(readable),
                ArbitrationRequest.status.in_(
                    [ArbitrationStatus.pending, ArbitrationStatus.deferred]
                ),
            )
            .order_by(ArbitrationRequest.due_date)
        ):
            pending.setdefault(a.project_id, []).append(
                PendingDecision(
                    id=a.id, question=a.question, due_date=a.due_date, recipient=a.recipient_name,
                    options=[o["label"] for o in a.options],
                    mine=a.recipient_id == ctx.user.id and a.status == ArbitrationStatus.pending,
                    body_id=a.body_id,
                    investment=a.kind == "investment",
                    amount=float(a.amount)
                    if a.amount is not None and ctx.access(a.project_id).can_see_amounts
                    else None,
                )
            )  # fmt: skip
    lines: list[DossierLine] = []
    sums = {"budget_planned": 0.0, "budget_committed": 0.0, "budget_spent": 0.0}
    partial = False
    # Un sous-projet inscrit avec son programme est déjà dans le cumul du programme : le total ne
    # le compte pas deux fois (0.5.0, lot 5)
    inside = {
        n
        for n, i in enumerate(ids)
        if i in rows and any(j != i and j in rows and _under(rows[i], j, rows) for j in ids)
    }
    for n, i in enumerate(ids):
        r = rows.get(i)
        if r is None:
            # Projet supprimé, ou que la personne ne lit pas : sa place, sans rien de lui
            partial = True
            lines.append(
                DossierLine(
                    # Identifiant neutre : le vrai ne sort pas (audit droits 0.1.10, A3)
                    id=uuid.uuid5(committee.id, str(n)),
                    name="Projet non visible",
                    masked=True,
                    hidden=True,
                    org_unit=None,
                    status=None,
                    weather=None,
                    progress=None,
                    start_date=None,
                    end_date=None,
                    delta_weeks=None,
                    slip_weeks=None,
                    protected_risk=False,
                    risk_max=None,
                    budget_planned=None,
                    budget_committed=None,
                    budget_spent=None,
                    pending=[],
                    link=None,
                )
            )
            continue
        for key in sums if n not in inside else ():
            if r[key] is None:
                partial = True
            else:
                sums[key] += r[key]
        unit = r["org_unit_id"] or portfolios.get(r["portfolio_id"])
        lines.append(
            DossierLine(
                id=uuid.uuid5(committee.id, str(n)) if r["masked"] else i,
                code=None if r["masked"] else r.get("code"),
                name=r["name"],
                masked=r["masked"],
                hidden=False,
                org_unit=units.get(unit) if unit else None,
                status=str(r["status"]) if r["status"] else None,
                weather=str(r["weather"]) if r["weather"] else None,
                progress=r["progress"],
                start_date=r["start_date"],
                end_date=r["end_date"],
                delta_weeks=r["delta_weeks"],
                slip_weeks=None if r["masked"] else slips.get(i),
                protected_risk=r["protected_risk"],
                risk_max=r["risk_max"],
                budget_planned=r["budget_planned"],
                budget_committed=r["budget_committed"],
                budget_spent=r["budget_spent"],
                pending=pending.get(i, []),
                link=None if r["masked"] else f"#/projets/{i}",
                # Un projet confidentiel ne dit pas pourquoi : on n'en lit que le montant
                reasons=[]
                if r["masked"]
                else reasons_of(r, slips.get(i), i in pending) or ["chosen"],
                forecast_end=ahead.get(i, (None,) * 3)[0],
                forecast_slip_days=ahead.get(i, (None,) * 3)[1],
                worst_risk=ahead.get(i, (None,) * 3)[2],
            )
        )
    if committee.frozen:
        lines = [_as_frozen(ctx, line, committee.frozen) for line in lines]
        counted = [x for n, x in enumerate(lines) if not x.hidden and n not in inside]
        sums = {key: sum(getattr(x, key) or 0.0 for x in counted) for key in sums}
        partial = any(
            line.hidden or any(getattr(line, key) is None for key in sums) for line in lines
        )
    any_amount = any(line.budget_planned is not None for line in lines)
    totals = Totals(
        budget_planned=round(sums["budget_planned"], 2) if any_amount else None,
        budget_committed=round(sums["budget_committed"], 2) if any_amount else None,
        budget_spent=round(sums["budget_spent"], 2) if any_amount else None,
        partial=partial,
    )
    return lines, totals


AMOUNTS = ("budget_planned", "budget_committed", "budget_spent")


def _as_frozen(ctx: Context, live: DossierLine, frozen: dict) -> DossierLine:
    """La ligne telle qu'à la séance (N5), pour un projet que la personne lit encore, avec ses
    droits d'aujourd'hui : sans montants ni risques si elle ne les voit pas. Un projet qu'elle ne
    lit pas, ou confidentiel, garde sa place neutre de la lecture du jour."""
    if live.hidden or live.masked:
        return live
    then = (frozen.get("lines") or {}).get(str(live.id))
    if then is None:
        return live
    line = DossierLine.model_validate(then)
    access = ctx.access(live.id)
    if not access.can_see_amounts:
        for key in AMOUNTS:
            setattr(line, key, None)
    if not access.can_see_risks:
        line.risk_max, line.worst_risk = None, None
    line.link = live.link
    return line


def freeze(ctx: Context, row: Committee) -> dict:
    """Le dossier tel que le lit qui tient le comité, pour ses projets lisibles (N5)."""
    lines, _ = dossier(ctx, row)
    return {
        "on": ctx.today.isoformat(),
        "lines": {
            str(line.id): line.model_dump(mode="json")
            for line in lines
            if not line.hidden and not line.masked
        },
    }


def committee_out(ctx: Context, row: Committee) -> CommitteeOut:
    lines, totals = dossier(ctx, row)
    editable = can_change(ctx, row)
    if editable and row.closed_at is None:
        for line in lines:
            line.can_decide = not line.hidden and not line.masked and ctx.access(line.id).can_edit
            for p in line.pending:  # adressé à l'instance du comité : rendu en séance (0.5.3)
                p.mine = p.mine or bool(line.can_decide and p.body_id and p.body_id == row.body_id)
    from app.governance.bodies import body_name
    from app.governance.committee_session import taken

    return CommitteeOut(
        id=row.id,
        title=row.title,
        held_on=row.held_on,
        location=row.location,
        notes=row.notes,
        closed=row.closed_at is not None,
        closed_at=row.closed_at,
        author=row.author,
        can_edit=editable,
        lines=lines,
        totals=totals,
        frozen_on=date.fromisoformat(row.frozen["on"]) if row.frozen else None,
        decisions=taken(ctx, row),
        compliance=annotate(ctx, row, lines),
        body=body_name(ctx, row),
    )


def _known_projects(ctx: Context, ids: list[uuid.UUID]) -> list[str]:
    """Seuls des projets que la personne voit (lisibles ou confidentiels) entrent au comité."""
    from app.portfolio.indicators import project_rows

    seen = {r["id"] for r in project_rows(ctx)}
    unknown = [i for i in ids if i not in seen]
    if unknown:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable")
    return [str(i) for i in dict.fromkeys(ids)]


# --- Routes ---


@router.get("", response_model=list[CommitteeRow])
def list_committees(ctx: Ctx) -> list[CommitteeRow]:
    _require_read(ctx)
    rows = ctx.session.scalars(
        select(Committee)
        .where(Committee.tenant_id == ctx.tenant.id)
        .order_by(Committee.held_on.desc(), Committee.created_at.desc())
    )
    return [
        CommitteeRow(
            id=r.id,
            title=r.title,
            held_on=r.held_on,
            location=r.location,
            projects=len(r.project_ids or []),
            closed=r.closed_at is not None,
        )
        for r in rows
        if visible_to(ctx, r)
    ]


@router.post("", response_model=CommitteeOut, status_code=status.HTTP_201_CREATED)
def create_committee(body: CommitteeIn, ctx: Ctx) -> CommitteeOut:
    _require_prepare(ctx)
    if body.org_unit_id is not None:
        unit = ctx.session.get(OrgUnit, body.org_unit_id)
        if unit is None or unit.tenant_id != ctx.tenant.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Direction introuvable")
    ids = (
        _known_projects(ctx, body.project_ids)
        if body.project_ids
        else [str(i) for i in default_projects(ctx, body.org_unit_id)]
    )
    row = Committee(
        tenant_id=ctx.tenant.id,
        title=body.title.strip(),
        held_on=body.held_on,
        location=(body.location or "").strip() or None,
        project_ids=ids,
        user_id=ctx.user.id,
        author=ctx.user.name,
    )
    if body.body_id:
        from app.governance.bodies import set_committee_body

        set_committee_body(ctx, row, body.body_id)
    ctx.session.add(row)
    ctx.log("committee", f"Comité préparé : {row.title}")
    ctx.session.flush()
    out = committee_out(ctx, row)
    ctx.session.flush()
    return out


@router.get("/{committee_id}", response_model=CommitteeOut)
def read_committee(committee_id: uuid.UUID, ctx: Ctx) -> CommitteeOut:
    _require_read(ctx)
    return committee_out(ctx, _get(ctx, committee_id))


@router.patch("/{committee_id}", response_model=CommitteeOut)
def change_committee(committee_id: uuid.UUID, body: CommitteePatch, ctx: Ctx) -> CommitteeOut:
    _require_prepare(ctx)
    row = _get(ctx, committee_id)
    _require_change(ctx, row)
    fields = body.model_dump(exclude_unset=True)
    if fields.get("title"):
        row.title = fields["title"].strip()
    if fields.get("held_on"):
        row.held_on = fields["held_on"]
    if "location" in fields:
        row.location = (fields["location"] or "").strip() or None
    if fields.get("project_ids") is not None:
        # Les projets qu'elle ne voit pas, déjà inscrits par un autre pilote, restent inscrits
        from app.portfolio.indicators import project_rows

        # Un projet confidentiel (masqué) reste au comité : le pilote ne le choisit pas (M7)
        seen = {str(r["id"]) for r in project_rows(ctx) if not r["masked"]}
        kept = [i for i in row.project_ids or [] if i not in seen]
        row.project_ids = kept + _known_projects(ctx, fields["project_ids"])
    if "notes" in fields:
        row.notes = fields["notes"] or None
    if "body_id" in fields:
        from app.governance.bodies import set_committee_body

        set_committee_body(ctx, row, fields["body_id"])
    if body.decisions:  # une décision saisie est au registre, comme en séance (0.5.3)
        from app.governance.committee_session import record_decisions

        record_decisions(ctx, row, body.decisions, decided_on=ctx.today, open_only=True)
    if fields.get("closed") is not None:
        row.closed_at = now() if fields["closed"] else None
        # Tenu : le dossier se fige tel qu'à la séance ; rouvert, il se recalcule (N5)
        row.frozen = None
        if fields["closed"]:
            ctx.session.flush()
            row.frozen = freeze(ctx, row)
    ctx.log("committee", f"Comité modifié : {row.title}")
    ctx.session.flush()
    out = committee_out(ctx, row)
    ctx.session.flush()
    return out


@router.delete("/{committee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_committee(committee_id: uuid.UUID, ctx: Ctx) -> Response:
    _require_prepare(ctx)
    row = _get(ctx, committee_id)
    _require_change(ctx, row)
    ctx.log("committee", f"Comité supprimé : {row.title}")
    ctx.session.delete(row)
    ctx.session.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Dossier de comité en Excel (E16) ---

WEATHER = {"calm": "Calme", "swell": "Houle", "rough": "Grosse mer"}
STATUS = {
    "draft": "En préparation",
    "active": "En cours",
    "suspended": "Suspendu",
    "done": "Terminé",
    "stopped": "Arrêté",
}


REASON = {
    "rough": "Grosse mer",
    "swell": "Houle",
    "protected": "Date protégée menacée",
    "slipped": "Fin reculée depuis le lancement",
    "late": "Écart au plan validé",
    "pending": "Décision attendue",
    "chosen": "Choisi par le pilote",
}


def dossier_workbook(out: CommitteeOut, today: date) -> Workbook:
    from app.arbitrage.workbooks import (
        DATE,
        EUROS,
        HEADER_ROW,
        PERCENT,
        _filter,
        _formats,
        _table,
        _title,
    )

    book = Workbook()
    sheet = book.active
    sheet.title = "Dossier"
    place = f" · {out.location}" if out.location else ""
    _title(
        sheet,
        out.title,
        f"Comité du {out.held_on.strftime('%d/%m/%Y')}{place} · {len(out.lines)} projets · "
        f"édité le {today.strftime('%d/%m/%Y')}",
    )
    headers = [
        "Code",
        "Projet",
        "Direction",
        "État",
        "Météo",
        "Avancement",
        "Début",
        "Fin prévue",
        "Écart au plan validé (sem., + = retard)",
        "Recul depuis le lancement (sem.)",
        "Date protégée menacée",
        "Budget prévu",
        "Engagé",
        "Facturé",
        "Demandé au comité (décisions attendues)",
        "Pourquoi inscrit",
        "Fin au rythme constaté",
        "Pire risque ouvert",
    ]
    _table(sheet, headers, [9, 34, 22, 14, 12, 11, 12, 12, 11, 13, 12, 14, 14, 14, 60, 34, 14, 40])
    # Imprimable tel quel : A4 paysage, une page de large, en-tête répété (audit pilote, M3)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = f"{HEADER_ROW}:{HEADER_ROW}"
    row = HEADER_ROW + 1
    for line in out.lines:
        values = [
            line.code,
            line.name,
            line.org_unit,
            STATUS.get(line.status or "", line.status),
            WEATHER.get(line.weather or "", line.weather),
            None if line.progress is None else line.progress / 100,
            line.start_date,
            line.end_date,
            line.delta_weeks,
            line.slip_weeks,
            "oui" if line.protected_risk else None,
            line.budget_planned,
            line.budget_committed,
            line.budget_spent,
            " · ".join(
                f"{pending_text(p)} ({'échue le' if p.due_date < today else 'le'} "
                f"{p.due_date.strftime('%d/%m')}, décision de {p.recipient})"
                for p in line.pending
            )
            or None,
            ", ".join(REASON.get(r, r) for r in line.reasons) or None,
            line.forecast_end,
            line.worst_risk,
        ]
        for col, value in enumerate(values, start=1):
            sheet.cell(row, col, value)
        money = {12: EUROS, 13: EUROS, 14: EUROS}
        _formats(sheet, row, {6: PERCENT, 7: DATE, 8: DATE, **money, 17: DATE})
        row += 1
    # Filtre posé sur les seules lignes de projets : un tri ne mêle pas le total aux projets
    # (audit 0.1.18, contrôleur A10)
    _filter(sheet, len(headers))
    if out.totals.budget_planned is not None:
        label = "Total (partiel)" if out.totals.partial else "Total"
        sheet.cell(row, 2, label)  # sous « Projet » : la colonne 1 porte le code (0.8.4)
        sheet.cell(row, 12, out.totals.budget_planned)
        sheet.cell(row, 13, out.totals.budget_committed)
        sheet.cell(row, 14, out.totals.budget_spent)
        _formats(sheet, row, {12: EUROS, 13: EUROS, 14: EUROS})
    if out.notes:
        notes = book.create_sheet("Compte rendu")
        notes.column_dimensions["A"].width = 120
        for i, text in enumerate(plain(out.notes).splitlines() or [out.notes], start=1):
            notes.cell(i, 1, text)
    return book


@router.get("/{committee_id}/dossier.xlsx")
def dossier_xlsx(committee_id: uuid.UUID, ctx: Ctx) -> Response:
    from app.arbitrage.workbooks import slug, to_bytes
    from app.core.exports import _file, trace

    _require_read(ctx)
    out = committee_out(ctx, _get(ctx, committee_id))
    content = to_bytes(dossier_workbook(out, ctx.today))
    trace(ctx, "committee-xlsx")
    ctx.session.flush()
    return _file(content, f"comite-{slug(out.title) or 'portefeuille'}-{out.held_on.isoformat()}")
