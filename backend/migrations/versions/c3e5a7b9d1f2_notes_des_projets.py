"""notes des projets en cours

0.5.2, P27 : un projet en cours se note sur les critères des demandes. Chaque notation ajoute une
ligne par critère, avec le nom et le poids du critère ce jour-là (note figée). Table nouvelle,
protégée par RLS ; aucune donnée transformée.

Revision ID: c3e5a7b9d1f2
Revises: b2d4f6a8c0e1
Create Date: 2026-11-28 22:30:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c3e5a7b9d1f2"
down_revision: Union[str, Sequence[str], None] = "b2d4f6a8c0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "project_score",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("criterion_id", sa.Uuid(), nullable=True),
        sa.Column("criterion_name", sa.String(length=120), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("scored_on", sa.Date(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["criterion_id"], ["request_criterion.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_project_score_project_scored_on",
        "project_score",
        ["project_id", "scored_on"],
        unique=False,
    )
    op.create_index(
        op.f("ix_project_score_tenant_id"), "project_score", ["tenant_id"], unique=False
    )
    rls.protect(op, "project_score")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_project_score_tenant_id"), table_name="project_score")
    op.drop_index("ix_project_score_project_scored_on", table_name="project_score")
    op.drop_table("project_score")
