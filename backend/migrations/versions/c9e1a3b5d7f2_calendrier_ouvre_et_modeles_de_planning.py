"""calendrier ouvré et modèles de planning de l'organisation

0.3.1 (PR B). Deux ajouts, sans rien transformer ni supprimer :
- deux colonnes sur `tenant` : `work_region` (« metropole » par défaut, ou « alsace-moselle ») et
  `work_days_off` (jours non travaillés réglés, vide par défaut) : le calendrier ouvré du planning
  (P15). Une organisation existante garde le calendrier de métropole, sans jour non travaillé ;
- une table nouvelle `plan_template` : les projets enregistrés comme modèles de planning (A3),
  vide à la création, protégée par la RLS.

Revision ID: c9e1a3b5d7f2
Revises: b8d4f0a2c3e5
Create Date: 2026-11-25 09:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c9e1a3b5d7f2"
down_revision: Union[str, Sequence[str], None] = "b8d4f0a2c3e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "tenant",
        sa.Column("work_region", sa.String(length=20), server_default="metropole", nullable=False),
    )
    op.add_column(
        "tenant", sa.Column("work_days_off", sa.JSON(), server_default="[]", nullable=True)
    )
    op.create_table(
        "plan_template",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("method", sa.String(length=20), server_default="waterfall", nullable=False),
        sa.Column("span_days", sa.Integer(), server_default="1", nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_plan_template_tenant_id"), "plan_template", ["tenant_id"], unique=False
    )
    rls.protect(op, "plan_template")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_plan_template_tenant_id"), table_name="plan_template")
    op.drop_table("plan_template")
    op.drop_column("tenant", "work_days_off")
    op.drop_column("tenant", "work_region")
