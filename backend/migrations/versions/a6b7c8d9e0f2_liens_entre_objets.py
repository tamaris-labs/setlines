"""liens entre objets

0.1.10 (E32) : « relié à » entre une tâche, un risque, une décision, une action, une demande et une
story. Nouvelle table ; rien ne change pour l'existant.

Revision ID: a6b7c8d9e0f2
Revises: f5a6b7c8d9e1
Create Date: 2026-11-12 16:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


revision: str = "a6b7c8d9e0f2"
down_revision: Union[str, Sequence[str], None] = "f5a6b7c8d9e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "object_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("a_kind", sa.String(length=20), nullable=False),
        sa.Column("a_id", sa.Uuid(), nullable=False),
        sa.Column("b_kind", sa.String(length=20), nullable=False),
        sa.Column("b_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_object_link_tenant_id"), "object_link", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_object_link_a_id"), "object_link", ["a_id"], unique=False)
    op.create_index(op.f("ix_object_link_b_id"), "object_link", ["b_id"], unique=False)
    rls.protect(op, "object_link")


def downgrade() -> None:
    op.drop_index(op.f("ix_object_link_b_id"), table_name="object_link")
    op.drop_index(op.f("ix_object_link_a_id"), table_name="object_link")
    op.drop_index(op.f("ix_object_link_tenant_id"), table_name="object_link")
    op.drop_table("object_link")
