"""comité de portefeuille

0.1.10 (E4, E16) : une instance hors projet qui passe en revue plusieurs projets. Nouvelle
table ; rien ne change pour l'existant.

Revision ID: c8d9e0f1a2b4
Revises: b7c8d9e0f1a3
Create Date: 2026-11-12 20:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


revision: str = "c8d9e0f1a2b4"
down_revision: Union[str, Sequence[str], None] = "b7c8d9e0f1a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "committee",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("project_ids", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_committee_tenant_id"), "committee", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_committee_held_on"), "committee", ["held_on"], unique=False)
    rls.protect(op, "committee")


def downgrade() -> None:
    op.drop_index(op.f("ix_committee_held_on"), table_name="committee")
    op.drop_index(op.f("ix_committee_tenant_id"), table_name="committee")
    op.drop_table("committee")
