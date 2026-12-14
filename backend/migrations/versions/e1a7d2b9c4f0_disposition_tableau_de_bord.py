"""tableau de bord composable : disposition de chacun

Lot EI (rc.12). Purement additif : colonne `membership.dashboard` (JSON, vide par défaut), la
disposition des cartes d'une personne dans une organisation. Pas de table neuve : l'appartenance
est déjà cloisonnée par organisation et exportée ou effacée avec les données personnelles.

Revision ID: e1a7d2b9c4f0
Revises: ec1b2e3f4a5d
Create Date: 2026-11-01 10:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e1a7d2b9c4f0"
down_revision: Union[str, Sequence[str], None] = "ec1b2e3f4a5d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("membership", sa.Column("dashboard", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("membership", "dashboard")
