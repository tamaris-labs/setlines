"""Une personne a-t-elle un accès dans une autre organisation du serveur (1.0.0) ?

Lecture système (`SYSTEM_USES`) : ce qui est à elle, comme sa fonction, n'est pas changé par une
organisation qui l'importe (test d'intrusion 0.8.1, droits F4 ; même règle que l'annuaire SCIM).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import system_scope


def elsewhere(session: Session, user_id: uuid.UUID, tenant_id: uuid.UUID) -> bool:
    from app.identity.models import Membership

    with system_scope(session):
        others = session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.user_id == user_id, Membership.tenant_id != tenant_id)
        )
    return bool(others)
