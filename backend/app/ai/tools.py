"""Outils des assistants (lot L10) : les mêmes fonctions que l'API, avec l'identité de la personne.

Règle (cahier des charges, 8 quater) : un outil n'a aucun accès propre. Il appelle la fonction de
route correspondante avec le contexte de droits de la personne qui pose la question ; ce que
l'assistant lit est donc exactement ce que l'écran lui montrerait (projets invisibles
« introuvables », montants et risques retirés selon le rôle, vue prestataire). Aucune requête
directe en base ici.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from app.agile import sprints
from app.arbitrage import arbitrage, escalation
from app.core.auth import Context
from app.governance import instances
from app.planning import plan
from app.portfolio import api
from app.projects import projects

MAX_RESULT = 14_000  # caractères renvoyés au modèle par appel d'outil


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    run: Callable[[Context, dict], object]
    #: libellé lisible, affiché sous la réponse (« Planning lu »)
    label: str

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.schema}


@dataclass
class Proposal:
    payload: dict
    message: str = "Proposition présentée à la personne, qui la validera ou non."


class ToolRefused(Exception):
    """Refus lisible renvoyé au modèle (droits, projet introuvable, argument manquant)."""


# --- Mise en forme des résultats ---

DROP = {"access", "sources", "masked_reason"}


def compact(value):
    """Rend un résultat d'API lisible et court : sans champs vides ni blocs de droits."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in DROP:
                continue
            v = compact(v)
            if v is None or v == [] or v == {}:
                continue
            out[k] = v
        return out
    if isinstance(value, list | tuple):
        return [compact(v) for v in value]
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def dump(value) -> str:
    text = json.dumps(compact(value), ensure_ascii=False, default=str)
    if len(text) > MAX_RESULT:
        text = text[:MAX_RESULT] + " …(tronqué : demandez un projet ou un périmètre plus précis)"
    return text


# --- Projets visibles ---


def visible_projects(ctx: Context) -> list[dict]:
    """Projets visibles à plat, tels que la liste de l'écran les montre."""
    out: list[dict] = []

    def walk(items, depth):
        for p in items:
            row = p.model_dump(mode="json")
            row["depth"] = depth
            out.append(row)
            walk(p.children, depth + 1)

    walk(api.list_projects(ctx), 0)
    return out


def resolve_project(ctx: Context, ref: str | None) -> uuid.UUID:
    """Identifiant ou nom (même partiel) d'un projet visible ; jamais un projet masqué."""
    if not ref:
        raise ToolRefused("Précisez le projet (identifiant ou nom)")
    rows = [p for p in visible_projects(ctx) if not p["masked"]]
    for p in rows:
        if p["id"] == ref:
            return uuid.UUID(ref)
    needle = ref.strip().lower()
    exact = [p for p in rows if p["name"].lower() == needle]
    near = exact or [p for p in rows if needle in p["name"].lower()]
    if len(near) == 1:
        return uuid.UUID(near[0]["id"])
    if len(near) > 1:
        names = ", ".join(p["name"] for p in near[:8])
        raise ToolRefused(f"Plusieurs projets correspondent : {names}. Précisez lequel")
    raise ToolRefused(f"Aucun projet visible ne correspond à « {ref} »")


# --- Outils ---


#: Projets listés d'un coup à l'assistant (0.3.1, #383) : au-delà, un résumé borné par état et par
#: météo, et les projets qui demandent l'attention d'abord. Le reste se demande par recherche.
MAX_PROJECTS = 60
MAX_TASKS = 120

_SEA_ORDER = {"rough": 0, "swell": 1, "calm": 2}


def _attention(p: dict):
    """Tri des projets quand la liste est bornée : grosse mer, jalon protégé menacé, puis nom."""
    return (
        0 if p.get("protected_milestone_at_risk") else 1,
        _SEA_ORDER.get(str(p.get("weather")), 3),
        str(p.get("name")),
    )


def t_list_projects(ctx: Context, args: dict):
    """Les projets que la personne voit (`api.list_projects`, ses droits), bornés sur un gros
    portefeuille : au plus MAX_PROJECTS lignes, avec le décompte de ce qui reste hors liste."""
    seen = visible_projects(ctx)
    needle = str(args.get("search") or "").strip().lower()
    if needle:
        seen = [p for p in seen if needle in str(p.get("name") or "").lower() and not p["masked"]]
    for key in ("status", "weather"):
        if args.get(key):
            seen = [p for p in seen if str(p.get(key)) == str(args[key])]
    total = len(seen)
    summary: dict[str, dict[str, int]] = {"status": {}, "weather": {}}
    for p in seen:
        for key in summary:
            label = str(p.get(key) or "inconnu")
            summary[key][label] = summary[key].get(label, 0) + 1
    limit = max(1, min(int(args.get("limit") or MAX_PROJECTS), MAX_PROJECTS))
    bounded = total > limit
    if bounded:
        seen = sorted(seen, key=_attention)[:limit]
    rows = []
    for p in seen:
        rows.append(
            {
                k: p.get(k)
                for k in (
                    "id",
                    "name",
                    "depth",
                    "masked",
                    "kind",
                    "status",
                    "weather",
                    "progress",
                    "manager",
                    "start_date",
                    "end_date",
                    "budget_planned",
                    "budget_committed",
                    "protected_milestone_at_risk",
                    "type_name",
                    "method",
                )
            }
            | {"portfolio": (p.get("portfolio") or {}).get("name")}
        )
    out: dict[str, Any] = {
        "today": ctx.today.isoformat(),
        "note": "« Projet confidentiel » : projet masqué, seuls ses montants comptent",
        "projects": rows,
    }
    if bounded:
        out["total"] = total
        out["by_status"], out["by_weather"] = summary["status"], summary["weather"]
        out["omitted"] = total - len(rows)
        out["note_bounded"] = (
            f"Liste bornée à {len(rows)} projets sur {total} (grosse mer et jalons protégés "
            "menacés d'abord) : filtrez avec `search`, `status` ou `weather` pour voir les autres"
        )
    return out


def t_portfolio_summary(ctx: Context, _: dict):
    from app.compliance.assistant import portfolio_gaps

    out = compact(api.portfolio_summary(ctx))
    gaps = portfolio_gaps(ctx)  # conformité (0.5.3) : projets lus en manque
    return {**out, "compliance": gaps} if gaps and isinstance(out, dict) else out


def t_project(ctx: Context, args: dict):
    from app.compliance.assistant import project_compliance

    pid = resolve_project(ctx, args.get("project"))
    sheet = compact(projects.read_project(pid, ctx))
    try:
        state = project_compliance(ctx, pid)  # conformité (0.5.3), sans auteur ni pièce
    except HTTPException:
        state = None  # prestataire ou projet confidentiel : rien
    if state and state.get("checklists") and isinstance(sheet, dict):
        sheet["compliance"] = state
    return sheet


def t_plan(ctx: Context, args: dict):
    pid = resolve_project(ctx, args.get("project"))
    out = plan.read_plan(pid, ctx).model_dump(mode="json")
    out.pop("board_columns", None)
    tasks = out.get("tasks") or []
    if len(tasks) > MAX_TASKS:
        # Gros planning (0.3.1, #383) : phases et jalons d'abord, puis les tâches non terminées par
        # date de fin ; le décompte dit ce qui reste hors réponse. Même lecture, mêmes droits.
        keep = [t for t in tasks if t["kind"] != "task"]
        room = max(0, MAX_TASKS - len(keep))
        open_tasks = sorted(
            (t for t in tasks if t["kind"] == "task" and (t.get("progress") or 0) < 100),
            key=lambda t: (t["end_date"], t["name"]),
        )[:room]
        kept = {t["id"] for t in keep + open_tasks}
        out["tasks"] = [t for t in tasks if t["id"] in kept]
        out["dependencies"] = [
            d
            for d in out.get("dependencies") or []
            if d["predecessor_id"] in kept and d["successor_id"] in kept
        ]
        out["omitted_tasks"] = len(tasks) - len(out["tasks"])
        out["note_bounded"] = (
            f"Planning borné à {len(out['tasks'])} éléments sur {len(tasks)} : phases, jalons et "
            "tâches non terminées les plus proches ; les tâches terminées ne sont pas listées"
        )
    return out


def t_multiyear_plan(ctx: Context, args: dict):
    """Plan pluriannuel (lot CN) : la vue Plan pluriannuel, avec les droits de la personne."""
    from app.portfolio.roadmap import read_plan

    compare = args.get("compare")
    when = date.fromisoformat(compare) if compare else None
    out = read_plan(ctx, compare=when).model_dump(mode="json")
    details = out.pop("details", {})
    rows = []

    def walk(items, depth):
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
                    "budget_by_year": d.get("budget_by_year"),
                    "then": d.get("then"),
                }
            )
            walk(p.get("children") or [], depth + 1)

    walk(out.pop("projects", []), 0)
    out.pop("compare_dates", None)
    out.pop("can_configure", None)
    out["projects"] = rows
    return out


def t_meetings(ctx: Context, args: dict):
    pid = resolve_project(ctx, args.get("project"))
    return {
        "meetings": instances.list_meetings(pid, ctx),
        "decisions": instances.register(pid, ctx),
        "actions": instances.project_actions(pid, ctx),
    }


def t_my_work(ctx: Context, _: dict):
    return {"my_actions": instances.my_actions(ctx), "my_meetings": instances.my_meetings(ctx)}


def t_arbitrations(ctx: Context, args: dict):
    if args.get("project"):
        pid = resolve_project(ctx, args.get("project"))
        return {"arbitrations": escalation.list_arbitrations(pid, ctx)}
    return {"arbitrations_to_give": escalation.my_arbitrations(ctx)}


def t_agile(ctx: Context, args: dict):
    pid = resolve_project(ctx, args.get("project"))
    return sprints.read_agile(pid, ctx)


def t_peak(ctx: Context, _: dict):
    view = arbitrage.read_peak(ctx).model_dump(mode="json")
    # Le détail mois par mois est long : l'essentiel suffit pour répondre
    for team in view.get("teams", []):
        for key in list(team):
            if isinstance(team[key], list) and len(team[key]) > 24:
                team[key] = team[key][:24]
    return view


def t_budget(ctx: Context, args: dict):
    from app.budget.budget import read_budget

    pid = resolve_project(ctx, args.get("project"))
    out = read_budget(pid, ctx).model_dump(mode="json")
    out.pop("suppliers", None)
    out.pop("contracts", None)
    return out


def t_discussion(ctx: Context, args: dict):
    from app.collaboration.discussion import read_thread
    from app.core.config import get_settings

    pid = resolve_project(ctx, args.get("project"))
    out = read_thread("project", pid, ctx, get_settings()).model_dump(mode="json")
    out["comments"] = [c for c in out["comments"] if not c["deleted"]][-30:]
    for c in out["comments"]:
        c.pop("mentions", None)
    out.pop("mentionable", None)
    out.pop("extensions", None)
    out["attachments"] = [
        {k: a[k] for k in ("filename", "author", "created_at")} for a in out["attachments"]
    ]
    return out


def _when(value, end: bool = False):
    if not value:
        return None
    d = date.fromisoformat(str(value)[:10])
    from datetime import UTC
    from datetime import time as _time

    return datetime.combine(d, _time.max if end else _time.min, tzinfo=UTC)


def t_search_exchanges(ctx: Context, args: dict):
    """Recherche dans les échanges : la même fonction que l'écran, fil par fil avec les droits."""
    from app.collaboration.discussion import search_messages

    query = str(args.get("query") or "").strip()
    person = str(args.get("person") or "").strip()
    if not (query or person or args.get("since") or args.get("until")):
        raise ToolRefused("Précisez un mot, une personne ou une période")
    project = resolve_project(ctx, args["project"]) if args.get("project") else None
    found = search_messages(
        ctx,
        query or None,
        person or None,
        _when(args.get("since")),
        _when(args.get("until"), end=True),
        project,
    )
    if not found:
        return "Aucun message lisible ne correspond."
    return found


def t_find_by_code(ctx: Context, args: dict):
    """L'objet d'un code lisible (0.8.4), par la recherche de l'écran, sous les droits de la
    personne : invisible ou inexistant, la réponse est la même."""
    from app.projects.codes import find_by_code

    found = find_by_code(ctx, str(args.get("code") or ""))
    if not found:
        return "Aucun objet lisible ne porte ce code."
    return [hit.model_dump(mode="json") for hit in found]


def t_read_document(ctx: Context, args: dict):
    """Texte d'un document joint à un projet, avec les droits de la personne."""
    from app.ai.documents import DocumentError
    from app.collaboration.discussion import read_attachment_text, read_thread
    from app.core.config import get_settings

    settings = get_settings()
    pid = resolve_project(ctx, args.get("project"))
    wanted = str(args.get("filename") or "").strip().lower()
    if not wanted:
        raise ToolRefused("Indiquez le nom du document (outil get_discussion pour la liste)")
    thread = read_thread("project", pid, ctx, settings)
    match = [a for a in thread.attachments if wanted in a.filename.lower()]
    if not match:
        names = ", ".join(a.filename for a in thread.attachments[:20]) or "aucun"
        raise ToolRefused(f"Aucun document de ce nom sur le projet. Documents : {names}")
    try:
        name, body = read_attachment_text(ctx, settings, match[0].id)
    except DocumentError as error:
        raise ToolRefused(str(error)) from error
    if len(body) > READ_LIMIT:
        body = body[:READ_LIMIT] + "\n…(document tronqué)"
    return {"document": name, "texte": body}


READ_LIMIT = 12_000


def t_help(ctx: Context, args: dict):
    from app.collaboration.help import articles_for, search

    found = search(str(args.get("query") or ""), articles_for(ctx), limit=3)
    return [{"title": a.title, "body": a.body, "link": a.link} for a in found]


def t_projection(ctx: Context, args: dict):
    from app.projects.projection import read_projection

    pid = resolve_project(ctx, args.get("project"))
    return read_projection(pid, ctx)


PROJECT_ARG = {
    "type": "object",
    "properties": {
        "project": {"type": "string", "description": "Identifiant ou nom du projet"},
    },
    "required": ["project"],
}
NO_ARG = {"type": "object", "properties": {}}

TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool(
            "list_projects",
            "Liste des projets que la personne peut voir, avec météo, avancement, dates et, si "
            "elle a le droit de les voir, les montants. Point de départ de presque toute question. "
            "Sur un gros portefeuille la liste est bornée (les plus à surveiller d'abord) : "
            "`search`, `status` ou `weather` donnent les autres.",
            {
                "type": "object",
                "properties": {
                    "search": {"type": "string", "description": "Morceau du nom du projet"},
                    "status": {"type": "string", "description": "État du projet"},
                    "weather": {
                        "type": "string",
                        "enum": ["calm", "swell", "rough"],
                        "description": "État de la mer : calme, houle ou grosse mer",
                    },
                },
            },
            t_list_projects,
            "Liste des projets",
        ),
        Tool(
            "portfolio_summary",
            "Indicateurs consolidés du portefeuille visible : nombre de projets, météo, budget, "
            "avancement pondéré, jalons protégés menacés.",
            NO_ARG,
            t_portfolio_summary,
            "Synthèse du portefeuille",
        ),
        Tool(
            "get_project",
            "Fiche d'un projet : objectif, responsable, jalons, risques (si visibles), historique "
            "de météo.",
            PROJECT_ARG,
            t_project,
            "Fiche projet",
        ),
        Tool(
            "get_plan",
            "Planning (Gantt) d'un projet : tâches, phases, jalons, dépendances, avancement.",
            PROJECT_ARG,
            t_plan,
            "Planning",
        ),
        Tool(
            "get_multiyear_plan",
            "Plan pluriannuel : plan de mandat ou stratégique (période, jalons du mandat), "
            "projets phares et structurants avec dates, météo, avancement, niveau de confiance, "
            "budget par exercice si visible, préprojets. Avec `compare` (AAAA-MM-JJ, un lundi "
            "passé), chaque projet porte aussi son état à cette date : bilan de mi-mandat.",
            {
                "type": "object",
                "properties": {
                    "compare": {
                        "type": "string",
                        "description": "Date passée pour le bilan (facultatif), AAAA-MM-JJ",
                    }
                },
            },
            t_multiyear_plan,
            "Plan pluriannuel",
        ),
        Tool(
            "get_meetings",
            "Instances d'un projet (Copil, Coproj) : séances, registre des décisions et actions.",
            PROJECT_ARG,
            t_meetings,
            "Instances et actions",
        ),
        Tool(
            "my_work",
            "Mes actions ouvertes et mes prochaines séances, tous projets confondus.",
            NO_ARG,
            t_my_work,
            "Mes actions et séances",
        ),
        Tool(
            "get_arbitrations",
            "Demandes d'arbitrage hiérarchique : celles d'un projet (question, options et impacts, "
            "recommandation, échéance, statut, réponse) ou, sans projet, celles que la personne "
            "doit rendre.",
            {
                "type": "object",
                "properties": {
                    "project": {
                        "type": "string",
                        "description": "Projet (nom ou identifiant) ; vide : mes arbitrages",
                    },
                },
            },
            t_arbitrations,
            "Arbitrages",
        ),
        Tool(
            "get_agile",
            "Sprints, backlog et stories d'un projet agile.",
            PROJECT_ARG,
            t_agile,
            "Sprints et backlog",
        ),
        Tool(
            "get_peak",
            "Arbitrage : charge des équipes par mois, conflits de capacité et scénario "
            "courant (réservé aux pilotes et à l'administration).",
            NO_ARG,
            t_peak,
            "Arbitrage",
        ),
        Tool(
            "get_projection",
            "Projection calculée d'un projet (valeur acquise) : avancement prévu et réel, SPI, "
            "fin projetée, CPI et coût à terminaison si les montants sont visibles, hypothèses. "
            "Explique ces chiffres, ne les recalcule pas.",
            PROJECT_ARG,
            t_projection,
            "Projection",
        ),
        Tool(
            "get_budget",
            "Budget d'un projet : prévu, engagé (commandes) et réalisé (factures, payées ou "
            "non) par exercice et par section (investissement et fonctionnement, ou CAPEX et "
            "OPEX), commandes, "
            "factures et marchés. Refusé si la personne ne voit pas les montants.",
            PROJECT_ARG,
            t_budget,
            "Budget et achats",
        ),
        Tool(
            "get_discussion",
            "Fil d'échanges d'un projet (derniers messages) et liste de ses documents joints "
            "(noms seulement ; read_document lit un document).",
            PROJECT_ARG,
            t_discussion,
            "Échanges et documents",
        ),
        Tool(
            "search_exchanges",
            "Recherche dans tous les échanges que la personne peut lire (projets, tâches, "
            "séances, demandes), au-delà des derniers messages : par mots, auteur et période. "
            "Messages supprimés exclus.",
            {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Mots recherchés"},
                    "person": {"type": "string", "description": "Auteur (nom, même partiel)"},
                    "since": {"type": "string", "description": "Depuis le AAAA-MM-JJ"},
                    "until": {"type": "string", "description": "Jusqu'au AAAA-MM-JJ"},
                    "project": {"type": "string", "description": "Limiter à un projet"},
                },
            },
            t_search_exchanges,
            "Recherche dans les échanges",
        ),
        Tool(
            "read_document",
            "Lit le texte d'un document joint à un projet (texte, Word, PDF), si la personne "
            "peut le télécharger. Le nom peut être partiel.",
            {
                "type": "object",
                "properties": {
                    "project": {"type": "string", "description": "Identifiant ou nom du projet"},
                    "filename": {"type": "string", "description": "Nom du document"},
                },
                "required": ["project", "filename"],
            },
            t_read_document,
            "Document lu",
        ),
        Tool(
            "find_by_code",
            "Retrouve un objet par son code lisible : P-12 projet, T- tâche, phase ou jalon, "
            "S- story, R- risque, DC- décision, A- action, E- epic, F- feature, D- demande.",
            {
                "type": "object",
                "properties": {"code": {"type": "string", "description": "Code, par ex. P-12"}},
                "required": ["code"],
            },
            t_find_by_code,
            "Objet retrouvé par son code",
        ),
        Tool(
            "search_help",
            "Aide de Setlines : comment faire telle chose dans l'outil, où trouver un écran.",
            {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Mots-clés"}},
                "required": ["query"],
            },
            t_help,
            "Aide",
        ),
    ]
}


@dataclass
class Outcome:
    text: str
    ok: bool
    #: proposition à valider par la personne (créer une action…), jamais appliquée ici
    proposal: dict | None = None


def run_tool(ctx: Context, name: str, args: dict | None) -> Outcome:
    """Exécute un outil. Un refus (droits, projet introuvable) n'est pas une erreur."""
    from app.ai.action_modules import reason_of
    from app.core.extensions import proposal_tools

    tool = TOOLS.get(name) or next((t for t in proposal_tools(ctx) if t.name == name), None)
    if tool is None:
        return Outcome(f"Outil inconnu : {name}", False)
    try:
        value = tool.run(ctx, args or {})
    except ToolRefused as refusal:
        return Outcome(str(refusal), False)
    except HTTPException as error:
        # Même réponse que l'API : « introuvable » pour un projet invisible, refus sinon
        return Outcome(str(error.detail), False)
    except ValidationError as error:
        return Outcome(reason_of(error), False)
    except (ValueError, KeyError, TypeError) as error:
        return Outcome(f"Argument invalide : {error}", False)
    if isinstance(value, Proposal):
        return Outcome(value.message, True, value.payload)
    return Outcome(dump(value), True)
