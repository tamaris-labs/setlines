"""échéance d'une story

0.1.20 (D1) : un membre de l'équipe pose une échéance sur ce qu'il porte. Une colonne vide ; rien
ne change pour l'existant.

Revision ID: a0b1c2d3e4f5
Revises: f1a2b3c4d5e7
Create Date: 2026-11-17 20:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a0b1c2d3e4f5"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("story", sa.Column("due_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("story", "due_date")
