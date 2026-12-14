"""Outils MCP : capacité et « et si », demandes et arbitrages, recherche, sécurité, aide (0.3.4,
étude mcp-usages § 4). La charge se lit par équipe et par mois, jamais par personne (décision 4)."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.auth import Context
from app.core.codes import parse_code
from app.core.config import Settings
from app.core.extensions import hook, licence_allows
from app.publicapi.outils.base import (
    NONE,
    PROGRAMME,
    PROJECT,
    UNTRUSTED,
    Refused,
    Tool,
    keep,
    limit_of,
    plain,
    programme_ids,
    project_id,
    table,
    visible,
)

# --- Capacité et « et si » ---


def _team_id(ctx: Context, ref: Any, teams: list) -> uuid.UUID:
    text = str(ref or "").strip().lower()
    found = [t for t in teams if str(t.id) == text or text in t.name.lower()]
    if len(found) != 1:
        names = ", ".join(t.name for t in teams[:12])
        raise Refused(f"Équipe à préciser parmi : {names}")
    return found[0].id


def _scenario(ctx: Context, args: dict, teams: list):
    from app.arbitrage.schemas import PeakAction, PeakExtra, PeakScenario

    rows = visible(ctx)
    actions = {}
    for item in args.get("what_if") or []:
        pid = project_id(ctx, item.get("project"), rows)
        actions[pid] = PeakAction(action=item.get("action") or "stop", until=item.get("until"))
    extras = [
        PeakExtra(
            key=f"x{n}",
            name=str(e.get("name") or "Projet envisagé"),
            team_id=_team_id(ctx, e.get("team"), teams),
            days_per_month=float(e.get("days_per_month") or 0),
            months=int(e.get("months") or 0),
            start=e.get("start"),
            # Rang parmi les projets de premier niveau ; au-delà du dernier : en fin de file
            rank=int(e.get("rank") or 10_000),
            budget=float(e["budget"]) if e.get("budget") is not None else None,
        )
        for n, e in enumerate(args.get("new_projects") or [])
    ]
    return PeakScenario(actions=actions, extras=extras)


def capacity(ctx: Context, _s: Settings, args: dict) -> dict:
    from app.arbitrage.arbitrage import read_peak, simulate_scenario
    from app.resources.charge import team_figures
    from app.resources.teams import list_teams

    teams = list_teams(ctx)
    out: dict[str, Any] = {
        "teams": table(
            [t.model_dump() for t in teams],
            ["name", "org_unit", "members", "load", "capacity", "late", "due_soon"],
        ),
        "teams_note": "load et capacity en jours-homme sur la période de l'écran Équipes ; "
        "jamais par personne",
    }
    # Les trois chiffres (0.4.2), par équipe et par mois seulement : jamais par personne
    out["figures_by_team"] = [
        {"team": t.name, "months": [m.model_dump(mode="json") for m in t.months]}
        for t in team_figures(ctx)
    ]
    out["figures_note"] = (
        "j/h par équipe et par mois : requested, demandé par les projets à leurs dates ; "
        "arbitrated, après arbitrage ; assigned, tâches confiées nommément aux membres "
        "(vide sous trois membres) ; capacity, capacité nette"
    )
    # Compétences (0.4.3, Pro depuis la 0.6.0) : capacité et besoin par domaine et compétence,
    # en agrégat seulement, si la licence ouvre les compétences (point d'extension du socle)
    capacity = hook("skill_capacity") if licence_allows("skills", ctx.tenant) else None
    skills = capacity(ctx) if capacity else None
    if skills is not None and skills.domains:
        out["skills_by_month"] = {
            "months": [m.isoformat() for m in skills.months],
            "domains": [
                {
                    "domain": d.domain or "Sans domaine",
                    "capacity": d.capacity,
                    "skills": [
                        {"skill": s.name, "capacity": s.capacity, "need": s.need} for s in d.skills
                    ],
                }
                for d in skills.domains
            ],
        }
        out["skills_note"] = (
            "j/h par compétence et par mois : capacity, celle des personnes qui ont la "
            "compétence (vide sous trois personnes : comptée au domaine seulement) ; need, reste à "
            "faire des tâches qui la demandent. Jamais nominatif"
        )
    asked = args.get("what_if") or args.get("new_projects")
    try:
        view = simulate_scenario(_scenario(ctx, args, teams), ctx) if asked else read_peak(ctx)
    except HTTPException as error:
        if asked:
            raise
        out["arbitrage"] = str(error.detail)
        return out
    except ValidationError as error:
        detail = "; ".join(e["msg"] for e in error.errors()[:3])
        raise Refused(f"Scénario invalide : {detail}") from error
    peak = view.model_dump(mode="json")
    months = peak["months"][: limit_of(args, 12, 24)]
    out.update(
        {
            "simulated": bool(asked),
            "months": months,
            "load_by_team": [
                {
                    "team": t["name"],
                    "capacity_per_month": t["capacity"],
                    "load": t["load"][: len(months)],
                }
                for t in peak["teams"]
            ],
            "conflicts": peak["conflicts"][:30],
            "summary": peak["summary"],
            "projects": table(
                [p for p in peak["projects"] if not p["masked"]][:60],
                ["name", "state", "start", "end", "baseline_end", "delta_weeks"],
            ),
            "note": "Calcul seul : rien n'est enregistré. Enregistrer ou valider un scénario "
            "se fait à l'écran Arbitrage.",
        }
    )
    return out


# --- Demandes et arbitrages ---


def requests(ctx: Context, _s: Settings, args: dict) -> dict:
    from app.arbitrage.escalation import list_arbitrations, my_arbitrations
    from app.collaboration.request_thread import thread_for_assistant
    from app.portfolio.benefits import request_benefits
    from app.portfolio.priorities import priorities
    from app.requests.lineup import list_requests, read_request

    rows = list_requests(ctx)
    if args.get("request"):
        ref = str(args["request"]).strip().lower().lstrip("#")
        found = [r for r in rows if str(r.id) == ref or str(r.number) == ref]
        found = found or [r for r in rows if ref in r.title.lower()]
        if len(found) != 1:
            names = ", ".join(f"#{r.number} {r.title}" for r in found[:8]) or "aucune"
            raise Refused(f"Demande à préciser ({names})")
        detail = read_request(found[0].id, ctx).model_dump(mode="json")
        detail.pop("events", None)
        return {
            **detail,
            "thread": thread_for_assistant(ctx, found[0].id),
            "expected_benefits": plain(request_benefits(found[0].id, ctx)),
            "content": UNTRUSTED,
        }
    if args.get("status"):
        rows = [r for r in rows if str(r.status) == str(args["status"])]
    if args.get("mine"):
        rows = [r for r in rows if r.mine]
    values = {i.id: i for i in priorities(ctx).items if i.kind == "request"}
    listed = [
        {
            **r.model_dump(),
            "value": values[r.id].value if r.id in values else None,
            "effort_days": values[r.id].effort if r.id in values else None,
        }
        for r in rows
    ]
    shown = listed[: limit_of(args, 40, 80)]
    out: dict[str, Any] = {
        **table(
            shown,
            [
                "number",
                "title",
                "status",
                "urgency",
                "requester_name",
                "desired_date",
                "score",
                "value",
                "effort_days",
                "estimate_budget",
                "created_at",
            ],
        ),
        "total": len(listed),
        "arbitrations_to_give": [
            keep(a.model_dump(), "project", "question", "requester", "due_date", "late")
            for a in my_arbitrations(ctx)
        ],
    }
    if args.get("project"):
        pid = project_id(ctx, args["project"])
        out["project_arbitrations"] = [
            keep(a.model_dump(), "question", "status", "recipient", "due_date", "answer")
            for a in list_arbitrations(pid, ctx)
        ]
    return out


# --- Recherche transverse (titres seulement) ---


def search(ctx: Context, _s: Settings, args: dict) -> dict:
    from app.projects.relations import search as find

    query = str(args.get("query") or "").strip()
    if len(query) < 2:
        raise Refused("Deux caractères au moins")
    needle = query.lower()
    within = programme_ids(ctx, args.get("programme"))
    if parse_code(query) is not None:
        # Un code (« P-12 », « DC 7 ») désigne un seul objet, cherché sous les droits de la
        # personne : invisible ou inexistant, la réponse est la même (0.8.4)
        from app.projects.codes import find_by_code

        inside = None if within is None else {p.name for p in visible(ctx) if p.id in within}
        hits = [
            h.model_dump()
            for h in find_by_code(ctx, query)
            if inside is None or (h.project or h.title) in inside
        ]
        return {**table(hits, ["kind", "code", "title", "project"]), "note": "objet de ce code"}
    projects = [
        {"kind": "project", "title": p.name, "project": p.name, "status": p.status}
        for p in visible(ctx)
        if needle in p.name.lower() and (within is None or p.id in within)
    ]
    inside = None if within is None else {p.name for p in visible(ctx) if p.id in within}
    found = [
        ref.model_dump() for ref in find(ctx, q=query) if inside is None or ref.project in inside
    ]
    kinds = args.get("kinds")
    rows = projects + found
    if kinds:
        rows = [r for r in rows if r.get("kind") in set(kinds)]
    return {
        **table(rows[:60], ["kind", "code", "title", "project", "status"]),
        "note": "titres (ou code lisible, « P-12 ») seulement (projets, tâches, risques, "
        "décisions, actions, demandes, stories), six au plus par sorte",
    }


# --- Sécurité : ce qui concerne la personne ---


def security(ctx: Context, _s: Settings, _a: dict) -> dict:
    from app.identity.account import security_journal
    from app.identity.api_access import read_my_api
    from app.identity.security import my_sessions

    mine = read_my_api(ctx)
    sessions = my_sessions(SimpleNamespace(cookies={}), ctx)  # type: ignore[arg-type]
    journal = security_journal(ctx)[:5]
    return {
        "my_sessions": [plain(s) for s in sessions],
        "my_access": {
            "allowed_until": mine.allowed_until,
            "charter_accepted": mine.charter_at,
            "write_allowed": mine.write_allowed,
            "tokens": [
                keep(plain(t), "name", "scope", "expires_at", "last_used_at") for t in mine.tokens
            ],
            "applications": [plain(g) for g in mine.grants],
        },
        "organisation_policy": {
            "level": ctx.tenant.api_policy,
            "meaning": {
                "off": "aucun accès",
                "internal": "outils de l'entreprise : applications déclarées par l'organisation ; "
                "échanges et documents lisibles",
                "external": "outils externes permis : applications publiques non bloquées ; "
                "échanges et documents non lisibles",
            }.get(ctx.tenant.api_policy),
        },
        "security_journal": [keep(n, "published_on", "kind", "title", "detail") for n in journal],
        "note": "Le journal de l'organisation, les sessions des autres, le registre et les "
        "exports de données restent à l'écran, réservés à l'administration : un accès par "
        "assistant n'administre jamais.",
    }


def search_help(ctx: Context, _s: Settings, args: dict) -> list:
    from app.collaboration.help import articles_for
    from app.collaboration.help import search as find

    found = find(str(args.get("query") or ""), articles_for(ctx), limit=3)
    return [{"title": a.title, "body": a.body, "link": a.link} for a in found]


TOOLS = [
    Tool(
        "capacity",
        "Équipes et charge : composition et charge de chaque équipe ; pour les pilotes, "
        "responsables d'équipe et l'administration, l'arbitrage de capacité (charge et capacité "
        "par équipe et par mois, conflits, glissements). « Et si » : `what_if` (suspendre, "
        "arrêter, ralentir, reprendre un projet) et `new_projects` (projet envisagé) recalculent "
        "sans rien enregistrer. Capacité et besoin par compétence et par mois, en agrégat. "
        "Jamais de charge par personne.",
        {
            "type": "object",
            "properties": {
                "what_if": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "project": PROJECT,
                            "action": {
                                "type": "string",
                                "enum": ["suspend", "stop", "resume", "slow"],
                            },
                            "until": {"type": "string", "description": "Reprise AAAA-MM-JJ"},
                        },
                        "required": ["project", "action"],
                    },
                },
                "new_projects": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "team": {"type": "string", "description": "Équipe qui porte"},
                            "days_per_month": {"type": "number"},
                            "months": {"type": "integer"},
                            "start": {"type": "string", "description": "AAAA-MM-JJ"},
                            "budget": {
                                "type": "number",
                                "description": "Budget estimé, réparti par exercice (facultatif)",
                            },
                            "rank": {
                                "type": "integer",
                                "description": "Rang parmi les projets (dernier par défaut)",
                            },
                        },
                        "required": ["name", "team", "days_per_month", "months"],
                    },
                },
                "limit": {"type": "integer", "description": "Mois rendus (12 par défaut)"},
            },
        },
        capacity,
    ),
    Tool(
        "requests",
        "Demandes de projet (état, urgence, note, valeur, effort et budget estimés si la "
        "personne les voit) et arbitrages : ceux qui attendent la personne, ceux d'un projet. "
        "`request` (numéro, titre ou identifiant) : le détail d'une demande, ses bénéfices "
        "attendus et son fil (événements et 20 derniers messages).",
        {
            "type": "object",
            "properties": {
                "request": {"type": "string"},
                "status": {"type": "string"},
                "mine": {"type": "boolean", "description": "Mes demandes seulement"},
                "project": PROJECT,
                "limit": {"type": "integer"},
            },
        },
        requests,
    ),
    Tool(
        "search",
        "Recherche transverse par le titre dans ce que la personne lit : projets, tâches, "
        "risques, décisions, actions, demandes, stories ; ou par code lisible (P-12 projet, "
        "T- tâche, S- story, R- risque, DC- décision, A- action, E- epic, F- feature, D- demande).",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "kinds": {"type": "array", "items": {"type": "string"}},
                "programme": PROGRAMME,
            },
            "required": ["query"],
        },
        search,
    ),
    Tool(
        "security",
        "Sécurité de la personne : ses sessions ouvertes, ses accès par assistant (jetons et "
        "applications autorisées), la politique de son organisation envers les assistants, les "
        "dernières mesures publiées au journal de sécurité.",
        NONE,
        security,
    ),
    Tool(
        "search_help",
        "Aide de Setlines : comment faire telle chose, où trouver un écran.",
        {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        search_help,
    ),
]
