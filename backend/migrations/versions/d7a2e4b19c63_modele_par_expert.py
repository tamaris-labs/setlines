"""modèle par expert

Une colonne neuve et vide : aucune donnée transformée, chaque expert garde le modèle de son
organisation tant que le paramétrage n'en choisit pas un autre.

Revision ID: d7a2e4b19c63
Revises: c3d9e1f47a20
Create Date: 2026-11-02 20:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d7a2e4b19c63"
down_revision: Union[str, Sequence[str], None] = "c3d9e1f47a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("expert", sa.Column("model", sa.String(length=120), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("expert", "model")
