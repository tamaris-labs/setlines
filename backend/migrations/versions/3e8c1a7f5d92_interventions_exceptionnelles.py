"""interventions exceptionnelles un jour non travaillé

1.1.8 (docs/etudes/interventions-exceptionnelles.md, option B) : `time_entry.kind` (type du
temps, `normal` par défaut) et `task.exceptional` (faux par défaut). Deux colonnes ajoutées :
aucune donnée transformée, les temps déjà saisis restent `normal`.

Revision ID: 3e8c1a7f5d92
Revises: b7d24e91c5a8
Create Date: 2026-12-16 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3e8c1a7f5d92"
down_revision: Union[str, Sequence[str], None] = "b7d24e91c5a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "time_entry",
        sa.Column("kind", sa.String(length=20), server_default="normal", nullable=False),
    )
    op.add_column(
        "task",
        sa.Column("exceptional", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("task", "exceptional")
    op.drop_column("time_entry", "kind")
