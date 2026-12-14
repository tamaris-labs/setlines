"""Référent métier (D10) : la personne qui a demandé un projet et le suit en contributeur.

Aucun marqueur dédié : le serveur le déduit de la demande d'origine (le demandeur de la demande
devenue ce projet) et de son rôle de contributeur sur le projet. Pas de migration.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Request, Role


def requested_projects(session: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> set:
    """Projets nés d'une demande de cette personne."""
    return set(
        session.scalars(
            select(Request.project_id).where(
                Request.tenant_id == tenant_id,
                Request.requester_id == user_id,
                Request.project_id.is_not(None),
            )
        )
    )


def is_referent(role: Role | None, project_id: uuid.UUID, requested: set) -> bool:
    return role == Role.contributor and project_id in requested
