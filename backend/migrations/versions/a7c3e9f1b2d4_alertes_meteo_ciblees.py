"""alertes de météo ciblées

P32 (0.3.0) : « prévenez-moi si un projet de ma direction passe en grosse mer ». Une table
nouvelle, propre à chaque personne ; rien d'existant ne change.

Revision ID: a7c3e9f1b2d4
Revises: d3e4f5a6b7c8
Create Date: 2026-11-24 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "a7c3e9f1b2d4"
down_revision: Union[str, Sequence[str], None] = "d3e4f5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "weather_alert",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("org_unit_id", sa.Uuid(), nullable=True),
        sa.Column("level", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_unit_id"], ["org_unit.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "org_unit_id", name="uq_weather_alert_scope"),
    )
    op.create_index(
        op.f("ix_weather_alert_org_unit_id"), "weather_alert", ["org_unit_id"], unique=False
    )
    op.create_index(
        op.f("ix_weather_alert_tenant_id"), "weather_alert", ["tenant_id"], unique=False
    )
    op.create_index(op.f("ix_weather_alert_user_id"), "weather_alert", ["user_id"], unique=False)
    rls.protect(op, "weather_alert")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_weather_alert_user_id"), table_name="weather_alert")
    op.drop_index(op.f("ix_weather_alert_tenant_id"), table_name="weather_alert")
    op.drop_index(op.f("ix_weather_alert_org_unit_id"), table_name="weather_alert")
    op.drop_table("weather_alert")
