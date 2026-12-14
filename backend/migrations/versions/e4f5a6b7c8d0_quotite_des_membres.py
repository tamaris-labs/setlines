"""quotité des membres d'une équipe

0.1.9 (plan de charge par personne, docs/etudes/equipes.md) : une colonne ajoutée, 100 % par
défaut ; rien ne change pour l'existant.

Revision ID: e4f5a6b7c8d0
Revises: d3e4f5a6b7c9
Create Date: 2026-11-11 22:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4f5a6b7c8d0"
down_revision: Union[str, Sequence[str], None] = "d3e4f5a6b7c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "team_member",
        sa.Column("allocation_pct", sa.Integer(), server_default="100", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("team_member", "allocation_pct")
