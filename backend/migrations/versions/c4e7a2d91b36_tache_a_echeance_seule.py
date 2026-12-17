"""tâche à échéance seule

1.2.0 (docs/plan-1.2.0.md, lot 5 ; suivi « Tâche à échéance seule ») : `task.has_start` (vrai par
défaut). Faux : la tâche n'a que son échéance, sa date de début suit sa fin. Une colonne ajoutée :
aucune donnée transformée, les tâches existantes gardent leur début.

Revision ID: c4e7a2d91b36
Revises: 3e8c1a7f5d92
Create Date: 2026-12-16 23:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4e7a2d91b36"
down_revision: Union[str, Sequence[str], None] = "3e8c1a7f5d92"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "task",
        sa.Column("has_start", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("task", "has_start")
