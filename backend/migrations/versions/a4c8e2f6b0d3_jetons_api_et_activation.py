"""jetons d'accès personnels à l'API et aux assistants extérieurs, triple activation

0.3.2, PR 1. Ajouts seulement, aucune donnée transformée ni supprimée :
- `tenant.api_enabled` : API et assistants extérieurs, **faux** par défaut ;
- `membership.api_allowed_until` (autorisation de l'administrateur, qui expire) et
  `membership.api_charter_at` (charte acceptée par la personne), vides par défaut ;
- table `api_token` (empreinte seule, portée, expiration, révocation) ;
- table `api_usage` (journal de chaque usage).
Les deux tables portent `tenant_id` et sont protégées par RLS. Le retour arrière retire tout ce qui
précède.

Revision ID: a4c8e2f6b0d3
Revises: d2f6a8c0e4b7
Create Date: 2026-11-25 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "a4c8e2f6b0d3"
down_revision: Union[str, Sequence[str], None] = "d2f6a8c0e4b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "tenant",
        sa.Column("api_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("membership", sa.Column("api_allowed_until", sa.Date(), nullable=True))
    op.add_column(
        "membership", sa.Column("api_charter_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        "api_token",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("prefix", sa.String(length=12), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_api_token_tenant_id"), "api_token", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_api_token_user_id"), "api_token", ["user_id"], unique=False)
    rls.protect(op, "api_token")

    op.create_table(
        "api_usage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("token_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("channel", sa.String(length=8), nullable=False),
        sa.Column("method", sa.String(length=8), nullable=False),
        sa.Column("path", sa.String(length=200), nullable=False),
        sa.Column("tool", sa.String(length=60), nullable=True),
        sa.Column("refused", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["token_id"], ["api_token.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_api_usage_at"), "api_usage", ["at"], unique=False)
    op.create_index(op.f("ix_api_usage_tenant_id"), "api_usage", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_api_usage_token_id"), "api_usage", ["token_id"], unique=False)
    op.create_index(op.f("ix_api_usage_user_id"), "api_usage", ["user_id"], unique=False)
    rls.protect(op, "api_usage")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_api_usage_user_id"), table_name="api_usage")
    op.drop_index(op.f("ix_api_usage_token_id"), table_name="api_usage")
    op.drop_index(op.f("ix_api_usage_tenant_id"), table_name="api_usage")
    op.drop_index(op.f("ix_api_usage_at"), table_name="api_usage")
    op.drop_table("api_usage")
    op.drop_index(op.f("ix_api_token_user_id"), table_name="api_token")
    op.drop_index(op.f("ix_api_token_tenant_id"), table_name="api_token")
    op.drop_table("api_token")
    op.drop_column("membership", "api_charter_at")
    op.drop_column("membership", "api_allowed_until")
    op.drop_column("tenant", "api_enabled")
