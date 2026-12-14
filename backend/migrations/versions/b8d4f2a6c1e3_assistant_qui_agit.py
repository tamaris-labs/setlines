"""assistant qui agit : modules ouverts à l'écriture

rc.23 (#198). Purement additif : colonne `tenant.ai_actions` (liste des modules où l'assistant
propose des écritures validées par la personne). Vide : lecture seule, comme avant. Le journal
des propositions validées est celui du projet (`activity_log`, action « ai.apply ») : aucune
table neuve.

Revision ID: b8d4f2a6c1e3
Revises: d4e5f6a7b8c9
Create Date: 2026-11-06 12:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b8d4f2a6c1e3"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("tenant", sa.Column("ai_actions", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenant", "ai_actions")
