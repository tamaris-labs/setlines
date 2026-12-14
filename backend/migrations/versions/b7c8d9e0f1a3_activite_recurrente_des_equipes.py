"""activité récurrente des équipes

0.1.10, E11 : la maintenance et les demandes récurrentes des progiciels se déclarent en jours
par mois, à part de la réserve. Une colonne ajoutée, 0 par défaut ; rien ne change pour
l'existant.

Revision ID: b7c8d9e0f1a3
Revises: a6b7c8d9e0f2
Create Date: 2026-11-12 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c8d9e0f1a3"
down_revision: Union[str, Sequence[str], None] = "a6b7c8d9e0f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "team", sa.Column("recurring_days", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("team", "recurring_days")
