"""applications OAuth enregistrées seules : approbation par l'organisation

1.0.4 (test d'intrusion 0.8.1, M4) : table `oauth_approval` (tenant_id, RLS). Une application
enregistrée seule n'est plus autorisée par une personne avant que l'administration de son
organisation l'ait approuvée.

**Aucune donnée transformée ni supprimée** : les applications déjà autorisées par une personne
d'une organisation sont inscrites comme approuvées par celle-ci, pour que rien ne change pour ses
accès en cours. Le retour arrière retire la table.

Revision ID: e2bdcdb5973c
Revises: c3fe6a288700
Create Date: 2026-12-11 02:00:00.000000

"""

import uuid
from datetime import UTC, datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "e2bdcdb5973c"
down_revision: Union[str, Sequence[str], None] = "c3fe6a288700"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "oauth_approval",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["oauth_client.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "client_id"),
    )
    op.create_index(
        op.f("ix_oauth_approval_client_id"), "oauth_approval", ["client_id"], unique=False
    )
    op.create_index(
        op.f("ix_oauth_approval_tenant_id"), "oauth_approval", ["tenant_id"], unique=False
    )
    rls.protect(op, "oauth_approval")

    # Applications déjà autorisées dans une organisation : approuvées par elle (rien ne change)
    bind = op.get_bind()
    pairs = bind.execute(
        sa.text(
            "SELECT DISTINCT g.tenant_id, g.client_id FROM oauth_grant g "
            "JOIN oauth_client c ON c.id = g.client_id WHERE c.kind = 'dynamic'"
        )
    ).all()
    table = sa.table(
        "oauth_approval",
        sa.column("id", sa.Uuid()),
        sa.column("tenant_id", sa.Uuid()),
        sa.column("client_id", sa.Uuid()),
        sa.column("requested_at", sa.DateTime(timezone=True)),
        sa.column("approved_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    if pairs:
        op.bulk_insert(
            table,
            [
                {
                    "id": uuid.uuid4(),
                    "tenant_id": tenant,
                    "client_id": client,
                    "requested_at": now,
                    "approved_at": now,
                }
                for tenant, client in pairs
            ],
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_oauth_approval_tenant_id"), table_name="oauth_approval")
    op.drop_index(op.f("ix_oauth_approval_client_id"), table_name="oauth_approval")
    op.drop_table("oauth_approval")
