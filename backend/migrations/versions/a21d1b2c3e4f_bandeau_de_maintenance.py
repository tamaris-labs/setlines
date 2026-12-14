"""bandeau de maintenance

Lot SF de la rc.21.1 (#172). Une table de plateforme, sans tenant_id : `maintenance_notice`, le
message daté affiché en haut de l'application. Purement additive : aucune donnée existante
transformée ni supprimée.

Revision ID: a21d1b2c3e4f
Revises: f21b2c3d4e5f
Create Date: 2026-11-04 00:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a21d1b2c3e4f"
down_revision: Union[str, Sequence[str], None] = "f21b2c3d4e5f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "maintenance_notice",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False),
        sa.Column("message_en", sa.String(length=300), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_maintenance_notice_ends_at", "maintenance_notice", ["ends_at"])


def downgrade() -> None:
    op.drop_index("ix_maintenance_notice_ends_at", table_name="maintenance_notice")
    op.drop_table("maintenance_notice")
