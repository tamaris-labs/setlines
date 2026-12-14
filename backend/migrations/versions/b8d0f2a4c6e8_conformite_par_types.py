"""Conformité par types de projet (0.9.0, `docs/plan-0.9.0.md` § 3)

Une check-list peut viser des types de projet choisis (portée « types »), à côté de « tous les
projets » et des « projets numériques ». Table de liaison seule, sous RLS : aucune donnée
existante n'est transformée, les check-lists gardent leur portée.

Revision ID: b8d0f2a4c6e8
Revises: a7c9e1b3d5f0
Create Date: 2026-12-07 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "b8d0f2a4c6e8"
down_revision: Union[str, Sequence[str], None] = "a7c9e1b3d5f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "compliance_template_type",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("project_type_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["compliance_template.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_type_id"], ["project_type.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "project_type_id"),
    )
    op.create_index(
        op.f("ix_compliance_template_type_tenant_id"), "compliance_template_type", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_compliance_template_type_template_id"), "compliance_template_type", ["template_id"]
    )
    op.create_index(
        op.f("ix_compliance_template_type_project_type_id"),
        "compliance_template_type",
        ["project_type_id"],
    )
    rls.protect(op, "compliance_template_type")


def downgrade() -> None:
    # Retour arrière : la version précédente ne connaît pas « types ». Une telle check-list passe
    # à « tous les projets », désactivée : elle reste visible au paramétrage sans viser ni
    # bloquer d'autres projets que les siens (seule écriture, au retour arrière).
    op.execute("UPDATE compliance_template SET scope = 'all', active = false WHERE scope = 'types'")
    op.drop_table("compliance_template_type")
