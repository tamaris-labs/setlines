"""Analyses du Kanban et du cycle en V (lot CG), lues sur l'historique des tâches (TaskEvent).

Kanban : flux cumulé, débit par semaine, délai de traversée et temps de cycle (moyenne et 85ᵉ
centile), âge des cartes en cours, prévision probabiliste (Monte-Carlo sur le débit).
Cycle en V : courbe en S (avancement prévu par le planning face au réalisé), analyse de tendance
des jalons (date prévue au fil des semaines), charge consommée (temps passés) face au prévu.
"""

from __future__ import annotations

import random
import uuid
from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.agile.agile import Flow, cumulative_flow, flow_times
from app.core.auth import Ctx
from app.models import Project, Task, TaskEvent, TaskKind, TimeEntry
from app.projects.projects import forbidden, project_for

router = APIRouter(prefix="/api", tags=["analyse"])

WINDOW_DAYS = 60
WEEKS = 8
RUNS = 2000
#: Historique minimal pour annoncer une date (audit du 30 octobre, A11) : en deçà, le
#: rééchantillonnage tire presque toujours les mêmes semaines et la date n'a pas de sens. Quatre
#: semaines observées couvrent au moins un mois ; cinq cartes finies donnent un débit qui n'est
#: pas dicté par une seule carte. Sous ces seuils, la date est suspendue.
MIN_WEEKS = 4
MIN_FINISHED = 5


def _events(ctx, project: Project) -> dict[uuid.UUID, list[TaskEvent]]:
    rows = ctx.session.scalars(
        select(TaskEvent)
        .where(TaskEvent.tenant_id == ctx.tenant.id, TaskEvent.project_id == project.id)
        .order_by(TaskEvent.at)
    )
    out: dict[uuid.UUID, list[TaskEvent]] = {}
    for e in rows:
        out.setdefault(e.task_id, []).append(e)
    return out


def _guard(ctx, project_id):
    project, access = project_for(ctx, project_id, "read")
    if access.vendor_view:
        raise forbidden()
    return project


def forecast_weeks(throughput: list[int], remaining: int, runs: int = 2000, seed: int = 7):
    """Semaines nécessaires pour finir `remaining` cartes, à 50 % et 85 % de confiance."""
    if remaining <= 0:
        return 0, 0
    if not any(throughput):
        return None, None
    rng = random.Random(seed)
    results = []
    for _ in range(runs):
        left, weeks = remaining, 0
        while left > 0 and weeks < 520:
            left -= rng.choice(throughput)
            weeks += 1
        results.append(weeks)
    results.sort()
    return results[len(results) // 2], results[int(len(results) * 0.85)]


def forecast_summary(observed: list[int], remaining: int, today: date) -> dict:
    """Prévision « tout fini » et ce qui la fonde : semaines observées, cartes finies dans
    l'échantillon, cartes restantes. `status` : done (rien à finir), no_throughput (aucune carte
    finie), insufficient (historique trop court : date suspendue), ok."""
    finished = sum(observed)
    base = {
        "remaining": remaining,
        "observed_weeks": len(observed),
        "finished": finished,
        "runs": RUNS,
        "min_weeks": MIN_WEEKS,
        "min_finished": MIN_FINISHED,
        "p50": None,
        "p85": None,
    }
    if remaining <= 0:
        return {**base, "status": "done", "p50": today.isoformat(), "p85": today.isoformat()}
    if finished == 0:
        return {**base, "status": "no_throughput"}
    if len(observed) < MIN_WEEKS or finished < MIN_FINISHED:
        return {**base, "status": "insufficient"}
    p50, p85 = forecast_weeks(observed, remaining, runs=RUNS)
    return {
        **base,
        "status": "ok",
        "p50": (today + timedelta(weeks=p50)).isoformat(),
        "p85": (today + timedelta(weeks=p85)).isoformat(),
    }


@router.get("/projects/{project_id}/flow")
def kanban_flow(project_id: uuid.UUID, ctx: Ctx) -> dict:
    project = _guard(ctx, project_id)
    today = ctx.today
    start = today - timedelta(days=WINDOW_DAYS)
    history = _events(ctx, project)
    flows, rows, aging = [], [], []
    for t in project.tasks:
        if t.kind != TaskKind.task:
            continue
        ev = [e for e in history.get(t.id, []) if e.stage]
        created = ev[0].at.date() if ev else t.start_date
        changes = [(e.at.date(), e.stage) for e in ev]
        flows.append(Flow(created=created, changes=changes))
        started = next((d for d, s in changes if s == "doing"), None)
        done = next((d for d, s in reversed(changes) if s == "done"), None)
        if done and changes[-1][1] != "done":
            done = None
        rows.append((created, started, done))
        if (t.progress or 0) > 0 and (t.progress or 0) < 100:
            since = next((d for d, s in reversed(changes) if s == "doing"), started) or t.start_date
            # Une date de début future (planning) ne donne pas un âge négatif (retour du 30 octobre)
            if since > today:
                since = changes[0][0] if changes else today
            age = max(0, (today - since).days)
            aging.append({"id": str(t.id), "code": t.code, "name": t.name, "days": age})
    weeks = []
    for k in range(WEEKS, 0, -1):
        a, b = today - timedelta(days=7 * k), today - timedelta(days=7 * (k - 1))
        weeks.append(
            {
                "week": a.isoformat(),
                "done": sum(1 for _, _, d in rows if d and a < d <= b),
            }
        )
    remaining = sum(1 for t in project.tasks if t.kind == TaskKind.task and (t.progress or 0) < 100)
    # Semaines observées : celles qui suivent l'arrivée de la première carte ; les semaines
    # d'avant ne sont pas un débit nul, elles ne sont simplement pas observées.
    first = min((f.created for f in flows), default=today)
    # Une semaine couvre ]début ; début + 7 j] : elle est observée si sa fin atteint `first`
    observed = [
        w["done"] for w in weeks if date.fromisoformat(w["week"]) + timedelta(days=7) >= first
    ]
    return {
        "cumulative_flow": cumulative_flow(flows, start, today),
        "throughput": weeks,
        "flow_times": flow_times(rows),
        "aging": sorted(aging, key=lambda x: -x["days"]),
        "forecast": forecast_summary(observed, remaining, today),
    }


def _weight(t: Task) -> int:
    return max(1, (t.end_date - t.start_date).days + 1)


def planned_share(tasks: list[Task], d: date) -> float:
    """Avancement prévu à la date d : part écoulée de chaque tâche, pondérée par sa durée."""
    total = sum(_weight(t) for t in tasks)
    if not total:
        return 0.0
    got = 0.0
    for t in tasks:
        if d >= t.end_date:
            got += _weight(t)
        elif d >= t.start_date:
            got += (d - t.start_date).days + 1
    return round(100 * got / total, 1)


@router.get("/projects/{project_id}/v-metrics")
def v_metrics(project_id: uuid.UUID, ctx: Ctx) -> dict:
    project = _guard(ctx, project_id)
    today = ctx.today
    tasks = [t for t in project.tasks if t.kind == TaskKind.task]
    history = _events(ctx, project)
    if not tasks:
        return {"s_curve": [], "milestones": [], "charge": None}
    first = min(t.start_date for t in tasks)
    last = max(t.end_date for t in tasks)
    total = sum(_weight(t) for t in tasks)
    curve = []
    d = first - timedelta(days=first.weekday())
    while d <= last + timedelta(days=7):
        actual = None
        if d <= today:
            got = 0.0
            for t in tasks:
                ev = [
                    e for e in history.get(t.id, []) if e.progress is not None and e.at.date() <= d
                ]
                got += _weight(t) * (ev[-1].progress if ev else 0) / 100
            actual = round(100 * got / total, 1)
        curve.append({"date": d.isoformat(), "planned": planned_share(tasks, d), "actual": actual})
        d += timedelta(days=7)
    milestones = []
    for m in project.tasks:
        if m.kind != TaskKind.milestone:
            continue
        points = [
            {"at": e.at.date().isoformat(), "planned": e.planned.isoformat()}
            for e in history.get(m.id, [])
            if e.planned
        ]
        if points:
            milestones.append(
                {
                    "id": str(m.id),
                    "code": m.code,
                    "name": m.name,
                    "protected": m.protected,
                    "due": m.due_date.isoformat() if m.due_date else None,
                    "points": points,
                }
            )
    spent = ctx.session.scalars(select(TimeEntry).where(TimeEntry.project_id == project.id)).all()
    effort = sum(
        t.effort if t.effort is not None else len_business(t.start_date, t.end_date) for t in tasks
    )
    consumed = sum(e.half_days for e in spent) / 2
    return {
        "s_curve": curve,
        "milestones": milestones,
        "charge": {
            "planned_days": round(effort, 1),
            "consumed_days": consumed,
            "earned_days": round(
                sum(
                    (t.effort if t.effort is not None else len_business(t.start_date, t.end_date))
                    * (t.progress or 0)
                    / 100
                    for t in tasks
                ),
                1,
            ),
        },
    }


def len_business(a: date, b: date) -> int:
    n, d = 0, a
    while d <= b:
        if d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n
