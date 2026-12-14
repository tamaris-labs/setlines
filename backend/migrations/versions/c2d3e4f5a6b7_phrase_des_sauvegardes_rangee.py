"""phrase des sauvegardes confirmée rangée

0.2.3 (S5) : l'administrateur confirme avoir rangé la phrase de chiffrement des sauvegardes.
Une date, jamais la phrase. Une colonne vide ; rien ne change pour l'existant.

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-11-18 12:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2d3e4f5a6b7"
down_revision: Union[str, Sequence[str], None] = "b1c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant", sa.Column("backup_phrase_confirmed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("tenant", "backup_phrase_confirmed_at")
