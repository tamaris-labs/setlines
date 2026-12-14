"""Date butoir d'un programme (0.6.6, programme à échéance) : les projets qui la dépassent."""

from __future__ import annotations

from app.core.auth import Context
from app.projects.models import Project


def overrun(ctx: Context, project: Project) -> list[str]:
    """Projets enfants, visibles, qui finissent après la date butoir du programme."""
    if project.deadline is None:
        return []
    return [
        c.name
        for c in project.children
        if c.end_date and c.end_date > project.deadline and ctx.access(c.id).can_read
    ]
