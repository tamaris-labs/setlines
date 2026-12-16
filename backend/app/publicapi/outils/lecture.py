"""Outils MCP : qui je suis, ma journée, le portefeuille (0.3.4, étude mcp-usages § 4)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from app.core.auth import Context
from app.governance.programme import RULE
from app.publicapi import v1
from app.publicapi.outils.base import (
    NONE,
    PROGRAMME,
    Refused,
    Tool,
    keep,
    limit_of,
    plain,
    programme_ids,
    table,
)

# --- Ma journée ---


def my_day(ctx: Context, _s, args: dict) -> dict:
    """Mon travail (tâches, stories, actions RIDA, actions de risques), mes séances, les
    arbitrages qui m'attendent et la météo de mon périmètre depuis lundi."""
    from app.arbitrage.escalation import my_arbitrations
    from app.collaboration.work import my_work
    from app.governance.instances import my_meetings
    from app.portfolio.week import portfolio_week

    try:
        days = max(1, min(int(args.get("days") or 7), 60))
    except (TypeError, ValueError) as error:
        raise Refused("`days` doit être un nombre de jours") from error
    horizon = ctx.today + timedelta(days=days)
    work = [w for w in my_work(ctx) if w.late or w.due is None or w.due <= horizon]
    meetings = [m for m in my_meetings(ctx) if m.scheduled_at.date() <= horizon]
    out: dict[str, Any] = {
        "today": ctx.today,
        "horizon": horizon,
        "work": table(
            [w.model_dump() for w in work],
            ["kind", "title", "project", "due", "late", "via"],
        ),
        "work_note": "kind : task (planning), story, subtask, action (RIDA), risk (action de "
        "réduction d'un risque dont la personne est porteuse ; via = le risque)",
        "meetings": table(
            [m.model_dump() for m in meetings],
            ["kind_label", "title", "project", "scheduled_at", "status"],
        ),
        "arbitrations_to_give": [
            keep(a.model_dump(), "project", "question", "requester", "due_date", "late")
            for a in my_arbitrations(ctx)
        ],
    }
    if ctx.actor.is_member:
        week = portfolio_week(ctx, "mine")
        out["my_perimeter_since_monday"] = {
            "since": week.since,
            "weather": plain(week.weather),
            "worse": [p.name for p in week.projects if p.change == "worse"],
            "better": [p.name for p in week.projects if p.change == "better"],
        }
    return out


# --- Portefeuille ---

COLUMNS = [
    "name",
    "code",
    "kind",
    "programme",
    "status",
    "weather",
    "progress",
    "end_date",
    "delay_days",
    "budget_planned",
    "budget_committed",
    "budget_spent",
    "annual_gain",
    "score",
    "scored_on",
    "payback_years",
    "value",
    "risk_max",
    "protected_milestone_at_risk",
    "stale_days",
]
SEA = {"rough": 0, "swell": 1, "calm": 2}
AMOUNTS = ("budget_planned", "budget_committed", "budget_spent")
SORTS = ("attention", "delay", "risk", "budget", "gain", "value", "name")


def _attention(r: dict) -> tuple:
    """Grosse mer et jalon protégé menacé d'abord, puis retard, pire risque, budget exposé."""
    return (
        SEA.get(str(r.get("weather")), 3),
        not r.get("protected_milestone_at_risk"),
        -(r.get("delay_days") or 0),
        -(r.get("risk_max") or 0),
        -(r.get("budget_planned") or 0),
        str(r.get("name")),
    )


SORT_KEYS: dict[str, Callable[[dict], Any]] = {
    "attention": _attention,
    "delay": lambda r: (-(r.get("delay_days") or -(10**6)), str(r["name"])),
    "risk": lambda r: (-(r.get("risk_max") or -1), str(r["name"])),
    "budget": lambda r: (-(r.get("budget_planned") or -1), str(r["name"])),
    "gain": lambda r: (-(r.get("annual_gain") or -1), str(r["name"])),
    "value": lambda r: (-(r.get("value") or -1), str(r["name"])),
    "name": lambda r: str(r["name"]),
}


def _rows(ctx: Context) -> tuple[list[dict], int]:
    """Lignes de la carte du portefeuille (droits de la carte), croisées avec les gains et la
    valeur des demandes d'origine ; renvoie aussi le nombre de lignes confidentielles."""
    from app.governance.committee import consolidated
    from app.governance.programme import shared_figures
    from app.portfolio.benefits import roi_summary
    from app.portfolio.indicators import project_rows
    from app.portfolio.priorities import priorities

    # Un programme porte le cumul de ses sous-projets lus, par la règle de la liste (0.5.0) ;
    # un montant retiré au programme le reste, comme à l'écran
    own = {r["id"]: r for r in project_rows(ctx)}
    rows = [
        {**r, **{k: None for k in AMOUNTS if own[r["id"]][k] is None}}
        for r in consolidated(list(own.values()), shared_figures(ctx)).values()
    ]
    masked = sum(1 for r in rows if r["masked"])
    names = {r["id"]: r["name"] for r in rows if not r["masked"]}
    gains = {g.id: g for g in roi_summary(ctx).projects}
    values = {i.id: i.value for i in priorities(ctx).items if i.kind == "project"}
    # Note des projets en cours (0.5.2) : score et date, jamais l'auteur ; ni prestataire ni invité
    from app.requests.project_scores import latest

    shown = [r["id"] for r in rows if not r["masked"] and not ctx.access(r["id"]).vendor_view]
    scores = latest(ctx, shown) if ctx.actor.is_member else {}
    out = []
    for r in rows:
        if r["masked"]:
            continue
        g = gains.get(r["id"])
        out.append(
            {
                **r,
                "kind": str(r["kind"]),
                "status": str(r["status"]),
                "programme": names.get(r["parent_id"]) if r["parent_id"] else None,
                "delay_days": r.get("delta_days"),
                "annual_gain": g.annual_gain if g else None,
                "payback_years": g.payback_years_planned if g else None,
                "value": values.get(r["id"]),
                "score": (scores.get(r["id"]) or {}).get("score"),
                "scored_on": (scores.get(r["id"]) or {}).get("scored_on"),
                "protected_milestone_at_risk": r["protected_risk"],
            }
        )
    return out, masked


def _counts(ctx: Context, listed: int, masked: int) -> dict:
    from app.portfolio.api import portfolio_summary

    s = portfolio_summary(ctx)
    return {
        "listed": listed,
        "in_progress": s.projects,
        "masked": s.masked,
        "hidden": s.hidden,
        "preparing": s.preparing,
        "closed": s.closed,
        "confidential_lines": masked,
        "totals": {
            "weather": plain(s.weather),
            "budget_planned": s.budget_planned,
            "budget_committed": s.budget_committed,
            "budget_spent": s.budget_spent,
            "amounts_on_projects": s.amounts_projects,
            "progress_weighted": s.progress_weighted,
            "protected_milestones_at_risk": s.protected_milestones_at_risk,
        },
        "rule": "listed = projets et programmes lisibles, tous états, confidentiels exclus ; "
        "in_progress = projets (sans les programmes) lancés ou suspendus, confidentiels masqués "
        "compris (masked) : le chiffre des totaux du portefeuille ; hidden = projets en cours "
        "que la personne ne lit pas alors qu'elle lit toute l'organisation (total partiel)",
    }


def portfolio(ctx: Context, _s, args: dict) -> dict:
    view = args.get("view") or "projects"
    if view == "roadmap":
        return _roadmap(ctx)
    sort = args.get("sort") or "attention"
    if sort not in SORTS:
        raise Refused(f"`sort` : {', '.join(SORTS)}")
    rows, masked = _rows(ctx)
    listed = len(rows)
    within = programme_ids(ctx, args.get("programme"))
    if within is not None:
        rows = [r for r in rows if r["id"] in within]
    for key in ("weather", "status"):
        if args.get(key):
            rows = [r for r in rows if r[key] == str(args[key])]
    if args.get("search"):
        needle = str(args["search"]).strip().lower()
        rows = [r for r in rows if needle in str(r["name"]).lower()]
    if args.get("portfolio"):
        needle = str(args["portfolio"]).strip().lower()
        ports = {p.id: p.portfolio for p in _flat_projects(ctx)}
        rows = [r for r in rows if needle in str(ports.get(r["id"]) or "").lower()]
    if view == "programmes":
        rows = [r for r in rows if r["kind"] == "programme"]
    elif view != "projects":
        raise Refused("`view` : projects, programmes ou roadmap")
    rows.sort(key=SORT_KEYS[sort])
    limit = limit_of(args, 25, 60)
    shown = rows[:limit]
    out: dict[str, Any] = {
        "today": ctx.today,
        "sort": sort,
        **table(shown, COLUMNS),
        "matching": len(rows),
        "counts": _counts(ctx, listed, masked),
        "notes": "delay_days : écart en jours de la fin prévue sur la référence figée du "
        "portefeuille (vide sans référence) ; risk_max : pire criticité ouverte, de 1 à 16 (vide "
        "si la personne ne voit pas les risques) ; annual_gain, payback_years : bénéfices "
        "financiers saisis (payback_years vide aussi quand le gain ne couvre pas le coût sur la "
        "période : délai non atteint) ; value : note de la demande d'origine sur 100 ; "
        "score, scored_on : "
        "dernière note du projet en cours sur 100 (mêmes critères que les demandes) et sa date ; "
        "montants vides si la "
        "personne ne les voit pas. Aucune note de risque n'est calculée : raisonner sur les "
        "composantes et citer les projets. Programme : " + RULE,
    }
    from app.compliance.assistant import portfolio_gaps

    # Conformité (0.5.3) : les projets lus en manque, jamais un projet invisible
    if gaps := portfolio_gaps(ctx):
        out["compliance"] = gaps
    if len(rows) > len(shown):
        out["omitted"] = len(rows) - len(shown)
        out["more"] = "augmenter `limit` (60 au plus) ou filtrer (programme, status, weather)"
    return out


def _flat_projects(ctx: Context) -> list:
    from app.publicapi.outils.base import visible

    return visible(ctx)


def _roadmap(ctx: Context) -> dict:
    """Plan pluriannuel (plan de mandat ou stratégique), avec les droits de la personne."""
    from app.portfolio.roadmap import read_plan

    plan = read_plan(ctx).model_dump(mode="json")
    details = plan.pop("details", {})
    rows: list[dict] = []

    def walk(items: list, depth: int) -> None:
        for p in items:
            d = details.get(p["id"], {})
            rows.append(
                {
                    "name": p["name"],
                    "level": depth,
                    "tier": p.get("plan_tier"),
                    "status": p.get("status"),
                    "weather": p.get("weather"),
                    "progress": p.get("progress"),
                    "start": p.get("start_date"),
                    "end": p.get("end_date"),
                    "budget_planned": p.get("budget_planned"),
                    "confidence": d.get("confidence"),
                }
            )
            walk(p.get("children") or [], depth + 1)

    walk(plan.pop("projects", []), 0)
    for key in ("compare_dates", "can_configure"):
        plan.pop(key, None)
    columns = ["name", "level", "tier", "status", "weather", "progress", "start", "end"]
    return {
        **plan,
        **table(rows, [*columns, "budget_planned", "confidence"]),
    }


TOOLS = [
    Tool(
        "whoami",
        "La personne au nom de qui l'assistant agit, son organisation, la portée de l'accès et "
        "la date du jour.",
        NONE,
        lambda ctx, s, a: v1.who_am_i(ctx),
    ),
    Tool(
        "my_day",
        "Ma journée en un appel : mon travail à faire (tâches du planning, stories, actions RIDA "
        "et actions de réduction des risques dont je suis porteur, en retard d'abord), mes "
        "prochaines séances, les arbitrages qui m'attendent, et la météo de mon périmètre "
        "depuis lundi.",
        {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Horizon en jours (7 par défaut)"}
            },
        },
        my_day,
    ),
    Tool(
        "portfolio",
        "Le portefeuille en un appel, croisé : pour chaque projet ou programme lisible, météo, "
        "avancement, retard en jours sur la référence, budget prévu, engagé et réalisé, gain "
        "annuel et délai de retour, valeur de la demande d'origine, pire risque ouvert, jalon "
        "protégé menacé ; tri « attention » (grosse mer, jalon menacé, retard, risque, budget). "
        "Répond aux questions du type « projets les plus risqués selon budget, gains et "
        "retards ». Comptes du portefeuille avec leur définition. view=roadmap : le plan "
        "pluriannuel.",
        {
            "type": "object",
            "properties": {
                "view": {"type": "string", "enum": ["projects", "programmes", "roadmap"]},
                "sort": {"type": "string", "enum": list(SORTS)},
                "programme": PROGRAMME,
                "weather": {"type": "string", "enum": ["calm", "swell", "rough"]},
                "status": {
                    "type": "string",
                    "description": "draft, active, suspended, stopped, done",
                },
                "search": {"type": "string", "description": "Morceau du nom"},
                "portfolio": {"type": "string", "description": "Morceau du nom du portefeuille"},
                "limit": {"type": "integer", "description": "25 par défaut, 60 au plus"},
            },
        },
        portfolio,
    ),
]
