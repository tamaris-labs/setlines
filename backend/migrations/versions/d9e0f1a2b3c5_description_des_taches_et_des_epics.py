"""description des tâches et des épics

0.1.14 : un texte libre sous le titre d'une tâche (et d'une carte Kanban) et d'un épic. Deux
colonnes vides ; rien ne change pour l'existant.

Revision ID: d9e0f1a2b3c5
Revises: c8d9e0f1a2b4
Create Date: 2026-11-14 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9e0f1a2b3c5"
down_revision: Union[str, Sequence[str], None] = "c8d9e0f1a2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("task", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("epic", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("epic", "description")
    op.drop_column("task", "description")
