"""identites SSO et connexion obligatoire

Audit T-01 : les personnes connectées par un fournisseur sont reconnues par (fournisseur, sujet)
après une première liaison sur adresse vérifiée. Deux réglages du fournisseur : il garantit les
adresses (trust_email), la connexion unique est obligatoire pour ses domaines (required).

Revision ID: 49c86afeca32
Revises: 6775abb6b579
Create Date: 2026-10-29 15:52:23.470576

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "49c86afeca32"
down_revision: Union[str, Sequence[str], None] = "6775abb6b579"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "sso_identity",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["sso_provider.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "subject"),
    )
    op.create_index(op.f("ix_sso_identity_tenant_id"), "sso_identity", ["tenant_id"], unique=False)
    rls.protect(op, "sso_identity")
    op.add_column(
        "sso_provider",
        sa.Column("trust_email", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "sso_provider",
        sa.Column("required", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sso_provider", "required")
    op.drop_column("sso_provider", "trust_email")
    op.drop_index(op.f("ix_sso_identity_tenant_id"), table_name="sso_identity")
    op.drop_table("sso_identity")
