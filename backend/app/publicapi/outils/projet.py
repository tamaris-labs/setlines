"""Outils MCP : un projet (ou plusieurs) et la gouvernance (0.3.4, étude mcp-usages § 4)."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException

from app.compliance.assistant import project_compliance
from app.core.auth import Context
from app.core.config import Settings
from app.core.extensions import hook
from app.publicapi import v1
from app.publicapi.outils.base import (
    PROGRAMME,
    PROJECT,
    UNTRUSTED,
    Refused,
    Tool,
    day,
    keep,
    plain,
    programme_ids,
    project_ids,
    table,
    visible,
)

#: Éléments du planning rendus au plus (phases et jalons d'abord, puis tâches non terminées)
MAX_TASKS = 60
INCLUDES = (
    "plan",
    "budget",
    "governance",
    "benefits",
    "projection",
    "dependencies",
    "children",
    "scores",
    "compliance",
)


def _plan(ctx: Context, pid: uuid.UUID) -> dict:
    from app.planning.plan import read_plan

    out = read_plan(pid, ctx).model_dump(mode="json")
    tasks = out.get("tasks") or []
    kept = [t for t in tasks if t["kind"] != "task"]
    open_tasks = sorted(
        (t for t in tasks if t["kind"] == "task" and (t.get("progress") or 0) < 100),
        key=lambda t: (t["end_date"], t["name"]),
    )
    kept += open_tasks[: max(0, MAX_TASKS - len(kept))]
    # Personnes affectées (0.4.2), avec leur pourcentage à partir de deux ; aucune charge calculée
    who = {p["id"]: p["name"] for p in out.get("people") or []}
    for t in kept:
        shares = t.get("assignments") or []
        if shares:
            t["people"] = ", ".join(
                f"{who.get(a['user_id'], '?')} {a['allocation_pct']} %" for a in shares
            )
        else:
            t["people"] = who.get(t.get("assignee_id")) if t.get("assignee_id") else None
    columns = [
        "kind",
        "code",
        "name",
        "start_date",
        "end_date",
        "progress",
        "owner",
        "people",
        "due_date",
        "actual_start",
        "actual_end",
    ]
    # Liens entre les éléments rendus (0.4.0) : type MS Project et décalage en jours ouvrés
    names = {t["id"]: t["name"] for t in kept}
    links = [
        {
            "predecessor": names[d["predecessor_id"]],
            "successor": names[d["successor_id"]],
            "type": d.get("link_type") or "FS",
            "lag_days": d["lag_days"],
        }
        for d in out.get("dependencies") or []
        if d["predecessor_id"] in names and d["successor_id"] in names
    ]
    return {
        **table(kept, columns),
        "links": table(links, ["predecessor", "successor", "type", "lag_days"]),
        "total": len(tasks),
        "omitted": len(tasks) - len(kept),
        "note": "phases, jalons et tâches non terminées les plus proches ; tâches terminées "
        "non listées ; liens : FS fin-début, SS début-début, FF fin-fin, SF début-fin, décalage "
        "en jours ouvrés (négatif : avance)",
    }


def _budget(ctx: Context, pid: uuid.UUID) -> dict:
    from app.budget.budget import read_budget

    out = read_budget(pid, ctx).model_dump(mode="json")
    # Comme l'assistant intégré : ni fournisseurs ni contrats
    out.pop("suppliers", None)
    out.pop("contracts", None)
    return out


def _governance(ctx: Context, pid: uuid.UUID) -> dict:
    from app.governance.instances import list_meetings, project_actions, register

    return {
        "meetings": table(
            [m.model_dump() for m in list_meetings(pid, ctx)],
            ["id", "kind_label", "title", "scheduled_at", "status", "decisions", "actions"],
        ),
        "decisions": table(
            [d.model_dump() for d in register(pid, ctx) if not d.replaced],
            ["code", "decided_on", "text", "meeting", "author"],
        ),
        "actions": table(
            [a.model_dump() for a in project_actions(pid, ctx) if not a.done],
            ["code", "text", "owner", "due_date", "late", "meeting", "risk_id"],
        ),
        "content": UNTRUSTED,
    }


def _benefits(ctx: Context, pid: uuid.UUID) -> dict:
    from app.portfolio.benefits import project_benefits, project_roi

    return {
        "benefits": plain(project_benefits(pid, ctx)),
        "roi": plain(project_roi(pid, ctx)),
    }


def _projection(ctx: Context, pid: uuid.UUID) -> Any:
    from app.projects.projection import read_projection

    return plain(read_projection(pid, ctx))


def _dependencies(ctx: Context, pid: uuid.UUID) -> Any:
    from app.portfolio.project_links import read_dependencies

    return plain(read_dependencies(pid, ctx))


def _children(ctx: Context, pid: uuid.UUID) -> Any:
    """Frise d'un programme : ses sous-projets lisibles, météo, référence, jalons protégés."""
    from app.projects.projects import programme_timeline

    return plain(programme_timeline(pid, ctx))


def _scores(ctx: Context, pid: uuid.UUID) -> dict:
    """Notation d'un projet en cours (0.5.2) : notes par critère, score, évolution ; jamais
    l'auteur, qui ne se lit que sur la fiche."""
    from app.requests.project_scores import read_scores

    out = read_scores(pid, ctx).model_dump(mode="json")
    for n in out["notations"]:
        n.pop("author", None)
    out.pop("can_rate", None)
    out.pop("criteria", None)
    out["notations"] = out["notations"][:3]
    return out


PARTS = {
    "plan": _plan,
    "budget": _budget,
    "governance": _governance,
    "benefits": _benefits,
    "projection": _projection,
    "dependencies": _dependencies,
    "children": _children,
    "scores": _scores,
    "compliance": project_compliance,
}


def project(ctx: Context, _s: Settings, args: dict) -> dict:
    include = args.get("include") or []
    if isinstance(include, str):
        include = [x.strip() for x in include.split(",") if x.strip()]
    unknown = [x for x in include if x not in PARTS]
    if unknown:
        raise Refused(f"`include` inconnu : {', '.join(unknown)} ; possibles : {INCLUDES}")
    out = []
    for pid in project_ids(ctx, args):
        sheet: dict[str, Any] = plain(v1.read_project(pid, ctx))
        sheet["weather_history"] = sheet.get("weather_history", [])[:5]
        # Avancement venu de Jira (Pro, 0.6.3), source dite ; rien au socle
        jira = hook("jira_progress")
        if jira and (lines := jira(ctx, pid)):
            sheet["jira"] = lines
        for part in include:
            try:
                sheet[part] = PARTS[part](ctx, pid)
            except HTTPException as error:
                # Une partie que le rôle ne voit pas (montants, risques) : refusée seule
                sheet[part] = {"refused": str(error.detail)}
        out.append(sheet)
    return out[0] if len(out) == 1 else {"projects": out}


# --- Gouvernance du portefeuille ---


def _scope(ctx: Context, args: dict) -> list:
    rows = visible(ctx)
    if args.get("project") or args.get("projects"):
        wanted = set(project_ids(ctx, args))
        return [p for p in rows if p.id in wanted]
    within = programme_ids(ctx, args.get("programme"))
    if within is not None:
        rows = [p for p in rows if p.id in within]
    return [p for p in rows if p.status in ("active", "suspended")]


def _meeting(ctx: Context, projects: list, ref: str) -> dict:
    from app.governance.instances import list_meetings, read_meeting

    needle = ref.strip().lower()
    found = [
        m
        for p in projects
        for m in list_meetings(p.id, ctx)
        if str(m.id) == ref.strip() or needle in m.title.lower()
    ]
    if not found:
        raise Refused(f"Aucune séance lisible ne correspond à « {ref} »")
    found.sort(key=lambda m: m.scheduled_at, reverse=True)
    m = read_meeting(found[0].id, ctx)
    return {
        **keep(m.model_dump(mode="json"), "title", "project", "kind_label", "scheduled_at"),
        **keep(m.model_dump(mode="json"), "status", "location", "agenda", "summary"),
        "participants": [p.name for p in m.participants],
        "notes": [n.text for n in m.notes],
        "decisions": [d.text for d in m.decisions_list],
        "actions": table(
            [a.model_dump() for a in m.actions_list], ["code", "text", "owner", "due_date", "done"]
        ),
        "content": UNTRUSTED,
        "others": len(found) - 1,
    }


def governance(ctx: Context, _s: Settings, args: dict) -> dict:
    from app.governance.agenda import my_agenda
    from app.governance.instances import project_actions, register

    projects = _scope(ctx, args)
    if args.get("meeting"):
        return _meeting(ctx, projects, str(args["meeting"]))
    since = day(args.get("since")) or ctx.today - timedelta(days=30)
    until = day(args.get("until")) or ctx.today + timedelta(days=30)
    if until < since or (until - since).days > 62:
        raise Refused("Période de deux mois au plus (`since`, `until`)")
    ids = {p.id for p in projects}
    events = [
        e
        for e in my_agenda(ctx, since, until, "projects")
        if e.kind == "meeting" and e.project_id in ids
    ]
    decisions, actions = [], []
    for p in projects:
        decisions += [
            {**d.model_dump(), "project": p.name}
            for d in register(p.id, ctx)
            if since <= d.decided_on <= until and not d.replaced
        ]
        actions += [
            a.model_dump()
            for a in project_actions(p.id, ctx)
            if not a.done and (a.late or not args.get("late_only"))
        ]
    actions.sort(key=lambda a: (not a["late"], a["due_date"] or date.max))
    by_owner: dict[str, int] = {}
    for a in actions:
        if a["late"]:
            by_owner[a["owner"] or "sans porteur"] = (
                by_owner.get(a["owner"] or "sans porteur", 0) + 1
            )
    return {
        "period": {"since": since, "until": until},
        "projects": len(projects),
        "meetings": table([e.model_dump() for e in events], ["title", "start", "project", "mine"]),
        "decisions": table(decisions, ["code", "decided_on", "project", "text", "meeting"]),
        "actions": table(
            actions[:80], ["code", "text", "project", "owner", "due_date", "late", "risk_id"]
        ),
        "actions_total": len(actions),
        "late_by_owner": by_owner,
        "content": UNTRUSTED,
        "note": "`meeting` (titre ou identifiant) donne une séance : ordre du jour, compte "
        "rendu, participants, décisions, actions",
    }


TOOLS = [
    Tool(
        "project",
        "Un projet ou un programme (ou jusqu'à cinq, pour comparer) : fiche, jalons, risques "
        "avec leur action de réduction, météo récente ; selon `include` : plan (Gantt borné), "
        "budget (par exercice et section), governance (séances, décisions, actions), "
        "benefits (bénéfices et retour sur investissement), projection (valeur acquise), "
        "dependencies (liens entre projets), children (sous-projets d'un programme), "
        "scores (notation du projet en cours : notes par critère, score sur 100, évolution), "
        "compliance (check-lists de conformité : points faits, manquants, sans objet, porte).",
        {
            "type": "object",
            "properties": {
                "project": PROJECT,
                "projects": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
                "include": {"type": "array", "items": {"type": "string", "enum": list(INCLUDES)}},
            },
        },
        project,
    ),
    Tool(
        "governance",
        "Comités et suivi sur le portefeuille ou un programme : séances sur la période, "
        "décisions prises, actions RIDA ouvertes ou en retard avec leur porteur (et le nombre "
        "d'actions en retard par porteur). `meeting` : une séance, avec son ordre du jour, son "
        "compte rendu, ses décisions et actions.",
        {
            "type": "object",
            "properties": {
                "project": PROJECT,
                "projects": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
                "programme": PROGRAMME,
                "since": {"type": "string", "description": "AAAA-MM-JJ (30 jours avant)"},
                "until": {"type": "string", "description": "AAAA-MM-JJ (30 jours après)"},
                "late_only": {"type": "boolean"},
                "meeting": {"type": "string", "description": "Titre ou identifiant de séance"},
            },
        },
        governance,
    ),
]
