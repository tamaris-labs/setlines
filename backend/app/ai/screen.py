"""Contexte de l'écran pour l'assistant (lot AC, rc.21, #163 point 7).

Décision du propriétaire du 3 novembre : « 1 question suivant l'écran et 1 sur le planning ».
L'interface propose une question selon l'écran ouvert ; sur le planning d'un projet, la
question reçoit en plus un résumé de ce planning (lots, tâches, jalons, chemin critique, retards).

Le résumé est lu par la même fonction que l'API (`plan.read_plan`), avec l'identité de la
personne : un projet qu'elle ne lit pas ne donne rien, et le résumé ne cite que les éléments
qu'elle voit (cahier des charges, 8 quater). Il n'est construit qu'à la question, jamais gardé.
"""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException

from app.core.auth import Context

#: Écrans dont le planning est joint à la question
PLANNING_VIEWS = {"project-plan", "project-lots"}
MAX_NAMES = 12


def _names(items, limit: int = MAX_NAMES) -> str:
    names = [t.name for t in items]
    more = len(names) - limit
    return ", ".join(names[:limit]) + (
        f" et {more} autre{'s' if more > 1 else ''}" if more > 0 else ""
    )


def planning_context(ctx: Context, view: str | None, project_id: str | None) -> str | None:
    """Résumé du planning ouvert à l'écran, ou rien (autre écran, projet illisible)."""
    if view not in PLANNING_VIEWS or not project_id:
        return None
    from app.arbitrage.workbooks import critical_path
    from app.planning.plan import read_plan

    try:
        plan = read_plan(uuid.UUID(project_id), ctx)
    except (ValueError, HTTPException):
        return None
    if not plan.has_plan or not plan.tasks:
        return (
            f"(Planning ouvert à l'écran, « {plan.project_name} » : aucun élément planifié "
            "pour l'instant.)"
        )
    today = ctx.today or date.today()
    phases = [t for t in plan.tasks if t.kind == "phase"]
    tasks = [t for t in plan.tasks if t.kind == "task"]
    milestones = sorted(
        (t for t in plan.tasks if t.kind == "milestone"), key=lambda t: t.start_date
    )
    # Pour une tâche, l'achèvement est l'avancement à 100 : `done` ne vaut que pour un jalon
    late = [t for t in tasks if (t.progress or 0) < 100 and t.end_date < today]
    critical = critical_path(plan)
    on_path = [t for t in plan.tasks if t.id in critical]
    lines = [
        f"(Planning ouvert à l'écran, « {plan.project_name} » : du {plan.start_date:%d/%m/%Y} "
        f"au {plan.end_date:%d/%m/%Y}, avancement {plan.progress} % ; {len(phases)} lot(s) ou "
        f"phase(s), {len(tasks)} tâche(s), {len(milestones)} jalon(s), "
        f"{len(plan.dependencies)} dépendance(s)."
    ]
    if phases:
        lines.append(f"Lots : {_names(phases)}.")
    if milestones:
        marks = [
            f"{m.name} ({m.start_date:%d/%m/%Y}"
            + (", date protégée" if m.protected else "")
            + (", atteint" if m.done else "")
            + ")"
            for m in milestones[:MAX_NAMES]
        ]
        lines.append("Jalons : " + ", ".join(marks) + ".")
    if on_path:
        lines.append(f"Chemin critique (sans marge) : {_names(on_path)}.")
    if late:
        lines.append(f"Tâches en retard au {today:%d/%m/%Y} : {_names(late)}.")
    lines.append("Pour le détail, l'outil Planning reste disponible.)")
    return "\n".join(lines)
