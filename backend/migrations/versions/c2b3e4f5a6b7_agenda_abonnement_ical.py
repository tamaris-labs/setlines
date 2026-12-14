"""agenda : abonnement iCal personnel, réglage de l'organisation

Lot DL (rc.10). Purement additif :
- table neuve `calendar_feed` (une par personne et organisation ; seule l'empreinte du jeton
  est gardée, `token_hash`, exclue des exports) ;
- colonne `tenant.calendar_feeds` (abonnement permis, vrai par défaut).

Revision ID: c2b3e4f5a6b7
Revises: c3c4f5a6b7c8
Create Date: 2026-10-31 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c2b3e4f5a6b7"
down_revision: Union[str, Sequence[str], None] = "c3c4f5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("tenant", schema=None) as batch:
        batch.add_column(
            sa.Column("calendar_feeds", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
    op.create_table(
        "calendar_feed",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_calendar_feed_user"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_calendar_feed_tenant_id"), "calendar_feed", ["tenant_id"])
    op.create_index(op.f("ix_calendar_feed_user_id"), "calendar_feed", ["user_id"])
    rls.protect(op, "calendar_feed")


def downgrade() -> None:
    op.drop_index(op.f("ix_calendar_feed_user_id"), table_name="calendar_feed")
    op.drop_index(op.f("ix_calendar_feed_tenant_id"), table_name="calendar_feed")
    op.drop_table("calendar_feed")
    with op.batch_alter_table("tenant", schema=None) as batch:
        batch.drop_column("calendar_feeds")
