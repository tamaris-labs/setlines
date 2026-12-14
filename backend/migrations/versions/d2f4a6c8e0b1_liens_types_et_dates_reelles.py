"""Liens typés et dates réelles du planning (0.4.0, lot 1)

Plan `docs/plan-0.4.0.md` § 5, décisions du propriétaire du 25/11.

Ajouts, sans transformation de données :
- `dependency.link_type` : FS (fin-début, par défaut), SS, FF, SF ; les liens existants restent
  fin-début. Le décalage (`lag_days`, en jours ouvrés) peut désormais être négatif (avance) : la
  colonne ne portait aucune contrainte, seul le schéma de l'API change ;
- `task.actual_start`, `task.actual_end` : début et fin réels, vides par défaut.

Le retour arrière retire les trois colonnes (les types et dates réelles saisis sont perdus).

Revision ID: d2f4a6c8e0b1
Revises: b7d1e3f5a9c2
Create Date: 2026-11-26 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d2f4a6c8e0b1"
down_revision: Union[str, Sequence[str], None] = "b7d1e3f5a9c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "dependency",
        sa.Column("link_type", sa.String(length=2), server_default="FS", nullable=False),
    )
    op.add_column("task", sa.Column("actual_start", sa.Date(), nullable=True))
    op.add_column("task", sa.Column("actual_end", sa.Date(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("task", "actual_end")
    op.drop_column("task", "actual_start")
    op.drop_column("dependency", "link_type")
