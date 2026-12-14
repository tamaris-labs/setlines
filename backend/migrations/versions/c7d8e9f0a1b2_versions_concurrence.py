"""versions pour la concurrence

rc.26 (B-17) : un numéro de version sur les projets, les tâches et les lignes de budget. Une
écriture qui part d'un état ancien reçoit 409 au lieu d'écraser la modification d'un autre.
Ajout de colonnes avec valeur par défaut 1, aucune donnée transformée.

Revision ID: c7d8e9f0a1b2
Revises: e5f6a7b8c9d0
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("project", "task", "budget_line")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("version", sa.Integer(), nullable=False, server_default="1"))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "version")
