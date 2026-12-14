"""fonctions de l'organisation

Lot V (29 octobre) : modules masqués par l'organisation (préréglages Équipe, Structure,
Portefeuille). Vide : tout est affiché, comme avant.

Revision ID: 7e43da4c1ec3
Revises: f8542a691f28
Create Date: 2026-10-29 18:34:38.177332

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7e43da4c1ec3"
down_revision: Union[str, Sequence[str], None] = "f8542a691f28"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("tenant", sa.Column("hidden_modules", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenant", "hidden_modules")
