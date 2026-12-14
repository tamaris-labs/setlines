"""temps passes et taux journaliers

Lot U (29 octobre) : temps passés à la demi-journée sur les tâches, taux journaliers par
équipe avec date d'effet, saisie obligatoire réglable par projet. Tables protégées (RLS).

Revision ID: f8542a691f28
Revises: e9828939ae01
Create Date: 2026-10-29 18:22:49.179574

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "f8542a691f28"
down_revision: Union[str, Sequence[str], None] = "e9828939ae01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "daily_rate",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("updated_by", sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("team_id", "valid_from"),
    )
    op.create_index(op.f("ix_daily_rate_tenant_id"), "daily_rate", ["tenant_id"], unique=False)
    rls.protect(op, "daily_rate")
    op.create_table(
        "time_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("person_name", sa.String(length=120), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=True),
        sa.Column("vendor", sa.Boolean(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("half_days", sa.Integer(), nullable=False),
        sa.Column("remaining_half_days", sa.Integer(), nullable=True),
        sa.Column("comment", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "user_id", "day"),
    )
    op.create_index(op.f("ix_time_entry_day"), "time_entry", ["day"], unique=False)
    op.create_index(op.f("ix_time_entry_project_id"), "time_entry", ["project_id"], unique=False)
    op.create_index(op.f("ix_time_entry_task_id"), "time_entry", ["task_id"], unique=False)
    op.create_index(op.f("ix_time_entry_tenant_id"), "time_entry", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_time_entry_user_id"), "time_entry", ["user_id"], unique=False)
    rls.protect(op, "time_entry")
    op.add_column(
        "project",
        sa.Column("time_required", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("project", "time_required")
    op.drop_index(op.f("ix_time_entry_user_id"), table_name="time_entry")
    op.drop_index(op.f("ix_time_entry_tenant_id"), table_name="time_entry")
    op.drop_index(op.f("ix_time_entry_task_id"), table_name="time_entry")
    op.drop_index(op.f("ix_time_entry_project_id"), table_name="time_entry")
    op.drop_index(op.f("ix_time_entry_day"), table_name="time_entry")
    op.drop_table("time_entry")
    op.drop_index(op.f("ix_daily_rate_tenant_id"), table_name="daily_rate")
    op.drop_table("daily_rate")
