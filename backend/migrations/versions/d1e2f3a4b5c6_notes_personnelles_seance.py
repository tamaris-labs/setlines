"""séances : notes personnelles (« Mes notes »)

Lot EG (rc.12). Purement additif : table neuve `meeting_personal_note`, une par personne et par
séance, visible de son seul auteur.

Revision ID: d1e2f3a4b5c6
Revises: c5e6b7c8d9e0
Create Date: 2026-11-01 02:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "c5e6b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "meeting_personal_note",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("meeting_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["meeting_id"], ["meeting.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("meeting_id", "user_id", name="uq_meeting_personal_note_user"),
    )
    for column in ("tenant_id", "meeting_id", "user_id"):
        op.create_index(
            op.f(f"ix_meeting_personal_note_{column}"), "meeting_personal_note", [column]
        )
    rls.protect(op, "meeting_personal_note")


def downgrade() -> None:
    for column in ("user_id", "meeting_id", "tenant_id"):
        op.drop_index(
            op.f(f"ix_meeting_personal_note_{column}"), table_name="meeting_personal_note"
        )
    op.drop_table("meeting_personal_note")
