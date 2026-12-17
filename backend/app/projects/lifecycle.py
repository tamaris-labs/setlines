"""Cycle de vie d'un projet (rc.27, option B) : « En préparation », puis lancé.

Un projet en préparation se monte librement : il n'entre pas dans les totaux du portefeuille et
n'est visible que de son équipe, des pilotes et de l'administration (comme un projet restreint,
voir `auth.Directory.place`). Le lancement est un geste explicite, par le responsable du projet
(« Lancer le projet ») ou par un arbitrage validé qui le planifie ; il fige la référence du
projet : début, fin, budget prévu et date de chaque jalon. Les écarts se mesurent ensuite par
rapport à elle (option C).
"""

from __future__ import annotations

from app.core.auth import Context, now
from app.models import Project, ProjectStatus


def reference_of(project: Project) -> dict:
    """La référence du projet au moment présent : ce que le lancement fige."""
    return {
        "start_date": project.start_date.isoformat() if project.start_date else None,
        "end_date": project.end_date.isoformat() if project.end_date else None,
        "budget_planned": float(project.budget_planned or 0),
        "milestones": {
            str(m.id): {
                "name": m.name,
                "date": (m.due_date or m.start_date).isoformat()
                if (m.due_date or m.start_date)
                else None,
            }
            for m in project.milestones
        },
        # Dates de chaque tâche au lancement (N17) : le Gantt montre l'écart, barre par barre
        "tasks": task_dates(project),
    }


def task_dates(project: Project) -> dict:
    from app.models import TaskKind

    return {
        str(t.id): {"start": t.start_date.isoformat(), "end": t.end_date.isoformat()}
        for t in project.tasks
        if t.kind == TaskKind.task and t.start_date and t.end_date
    }


def reference_dates(project: Project) -> dict[str, tuple]:
    """Début et fin de référence de chaque élément, par identifiant : les tâches figées au
    lancement, et les jalons (une date). Vide pour un projet non lancé."""
    from datetime import date

    ref = project.reference or {}
    out: dict[str, tuple] = {}
    for key, entry in (ref.get("tasks") or {}).items():
        if entry.get("start") and entry.get("end"):
            out[key] = (date.fromisoformat(entry["start"]), date.fromisoformat(entry["end"]))
    for key, entry in (ref.get("milestones") or {}).items():
        if entry.get("date"):
            day = date.fromisoformat(entry["date"])
            out[key] = (day, day)
    return out


def is_draft(project: Project) -> bool:
    return project.status == ProjectStatus.draft


def launch(ctx: Context, project: Project, by: str) -> None:
    """Fait passer un projet (et ses sous-projets en préparation) à « Actif », en figeant sa
    référence. `by` dit qui lance, pour le journal : « le responsable » ou « l'arbitrage »."""
    from app.compliance.service import launch_gate, warned
    from app.projects.projects import log

    # Porte de conformité (0.5.3) : refus en mode bloquer, avant tout changement ; en mode
    # avertir, le journal garde les manques de chaque projet lancé
    missing = launch_gate(ctx, project).by_project()
    for item in [project, *project.children]:
        if item.status != ProjectStatus.draft:
            continue
        item.status = ProjectStatus.active
        item.launched_at = now()
        item.reference = reference_of(item)
        log(
            ctx,
            item,
            "launch",
            f"Projet lancé par {by}{warned(missing.get(item.id, []))} : référence figée",
            {"status": ProjectStatus.draft.value},
            {"status": ProjectStatus.active.value},
        )


def check_status(ctx: Context, project: Project, target: ProjectStatus) -> None:
    """Un changement de statut par la fiche (et donc l'assistant) ou l'import en masse.

    Cycle de vie (rc.27, option B) : un projet lancé ne revient pas en préparation ; un projet en
    préparation se lance par son geste, qui fige sa référence, ou s'abandonne. Porte de clôture
    (0.5.3) : le passage à « terminé » est refusé en mode bloquer ; en mode avertir, le journal
    garde les manques."""
    from fastapi import HTTPException, status

    from app.compliance.service import closeout_gate, warned
    from app.projects.projects import log

    if target == ProjectStatus.draft:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un projet lancé ne revient pas en préparation"
        )
    if project.status == ProjectStatus.draft and target != ProjectStatus.stopped:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ce projet est en préparation : lancez-le par « Lancer le projet »",
        )
    if target == ProjectStatus.done:
        result = closeout_gate(ctx, project)
        if result.missing:
            log(ctx, project, "compliance", f"Projet clos{warned(result.missing)}")


def launch_or_hold(ctx: Context, project: Project, by: str) -> bool:
    """Lancement par un arbitrage validé (0.5.3, question 4) : une porte de conformité bloquante
    laisse le projet en préparation, et l'arbitrage le dit ; rend vrai si le projet est lancé."""
    from fastapi import HTTPException

    try:
        launch(ctx, project, by)
    except HTTPException as refusal:
        if refusal.status_code != 409:
            raise
        return False
    return True


# Écarts à la référence (rc.27, option C)
#
# Une fois le projet lancé, changer son début, sa fin, son budget prévu ou la date d'un jalon de
# la référence demande un motif ; le journal garde l'écart et le motif. La référence, elle, ne
# bouge pas. L'accord du commanditaire au-delà d'un seuil est prévu pour la 0.1.1, désactivé par
# défaut (étude `parametrage-et-execution.md`, § 7) : fait en 0.1.2, accord après coup
# (`app/projects/sponsor.py`, appelé après chaque écart écrit au journal).

REFERENCED = ("start_date", "end_date", "budget_planned")
REASON_HEADER = "X-Setline-Reason"
NEEDS_REASON = "Indiquez le motif : le projet est lancé, sa référence est figée"


def needs_reason(project: Project, fields) -> list[str]:
    """Les champs de la référence que ce changement touche, si le projet est lancé."""
    if not project.reference:
        return []
    return [f for f in REFERENCED if f in fields]


def reason_text(reason: str | None) -> str:
    """Le motif nettoyé, ou un refus s'il manque."""
    from fastapi import HTTPException, status

    text = (reason or "").strip()
    if len(text) < 3:
        # L'en-tête dit à l'écran de demander le motif puis de renvoyer la même requête
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, NEEDS_REASON, headers={REASON_HEADER: "1"}
        )
    return text


def _days(reference: str | None, value) -> str | None:
    if not reference or value is None:
        return None
    from datetime import date

    gap = (value - date.fromisoformat(reference)).days
    return "conforme à la référence" if gap == 0 else f"{gap:+d} j par rapport à la référence"


def gap_summary(project: Project, changed: list[str], reason: str) -> str:
    """Ligne du journal : ce qui s'écarte de la référence, et pourquoi. Aucun montant n'y figure,
    le journal étant lu par des personnes qui ne voient pas les montants."""
    ref = project.reference or {}
    parts = []
    for field in changed:
        if field == "budget_planned":
            parts.append("budget prévu modifié")
        else:
            word = {"start_date": "début", "end_date": "fin prévue"}[field]
            parts.append(f"{word} {_days(ref.get(field), getattr(project, field))}")
    return f"Écart à la référence — {', '.join(parts)} ; motif : {reason}"


def milestone_reference(project: Project, milestone_id) -> str | None:
    """Date de référence d'un jalon, s'il existait au lancement."""
    entry = ((project.reference or {}).get("milestones") or {}).get(str(milestone_id))
    return entry.get("date") if entry else None


def milestone_gap(project: Project, milestone, reason: str) -> str:
    when = milestone.due_date or milestone.start_date
    gap = _days(milestone_reference(project, milestone.id), when)
    return f"Écart à la référence — jalon {milestone.name} : {gap} ; motif : {reason}"


# Valeurs recalculées par le serveur (planning, lignes de budget) : le motif est demandé une fois
# par enregistrement, si l'une des valeurs de la référence a vraiment changé.


def watch(project: Project) -> dict | None:
    """Les valeurs de la référence telles qu'elles sont maintenant ; None si le projet n'est pas
    lancé. À prendre avant une écriture qui recalcule, à passer ensuite à `settle`."""
    if not project.reference:
        return None
    return {
        "start_date": project.start_date,
        "end_date": project.end_date,
        "budget_planned": round(float(project.budget_planned or 0), 2),
        "milestones": [
            (m, m.due_date or m.start_date)
            for m in project.milestones
            if milestone_reference(project, m.id)
        ],
    }


def settle(ctx: Context, project: Project, before: dict | None, reason: str | None) -> None:
    """Après un recalcul : si le début, la fin, le budget prévu ou la date d'un jalon de la
    référence a changé, exige le motif (422, avec l'en-tête `X-Setline-Reason`) et l'écrit au
    journal, écart par écart et sans montant. La référence ne bouge pas."""
    if before is None:
        return
    now_budget = round(float(project.budget_planned or 0), 2)
    moved = [
        f
        for f in REFERENCED
        if (now_budget if f == "budget_planned" else getattr(project, f)) != before[f]
    ]
    shifted = [m for m, was in before["milestones"] if (m.due_date or m.start_date) != was]
    if not moved and not shifted:
        return
    from app.projects.projects import log

    reason = reason_text(reason)
    if moved:
        log(ctx, project, "gap", gap_summary(project, moved, reason), None, {"reason": reason})
    for milestone in sorted(shifted, key=lambda m: m.name):
        summary = milestone_gap(project, milestone, reason)
        log(ctx, project, "gap", summary, None, {"reason": reason})
    if "end_date" in moved:
        end_slipped(ctx, project, before["end_date"], reason)
    from app.projects.sponsor import after_gap

    after_gap(ctx, project, reason)


def end_slipped(ctx: Context, project: Project, was, reason: str) -> None:
    """La fin du projet recule au-delà de sa référence (E2) : ses responsables et son
    commanditaire sont prévenus, une fois par nouvelle date, sans attendre le seuil d'accord."""
    from datetime import date

    from sqlalchemy import select

    from app.arbitrage.escalation import can_receive
    from app.collaboration.notify import notify
    from app.core.config import get_settings
    from app.models import Role, RoleAssignment, Scope

    ref = (project.reference or {}).get("end_date")
    if not ref or not project.end_date or not was or project.end_date <= was:
        return
    days = (project.end_date - date.fromisoformat(ref)).days
    if days <= 0:
        return
    people = set(
        ctx.session.scalars(
            select(RoleAssignment.user_id).where(
                RoleAssignment.tenant_id == ctx.tenant.id,
                RoleAssignment.scope == Scope.project,
                RoleAssignment.scope_id == project.id,
                RoleAssignment.role == Role.manager,
                RoleAssignment.user_id.is_not(None),
            )
        )
    )
    if project.sponsor_id:
        people.add(project.sponsor_id)
    for uid in people - {ctx.user.id}:
        if not can_receive(ctx, uid, project.id):
            continue
        notify(
            ctx.session,
            get_settings(),
            ctx.tenant.id,
            uid,
            key=f"end-slip:{project.id}:{project.end_date.isoformat()}",
            kind="milestone",
            title=f"Fin reculée : {project.name}",
            body=f"{days} jours après la référence, par {ctx.user.name}. Motif : {reason}"[:300],
            link=f"#/projets/{project.id}",
            project_id=project.id,
            thread=("project", project.id),
            code=project.code,
        )
