"""retour sur investissement

Lot RB (rc.21, #161) : nature du bénéfice et gain financier par an, prévu et mesuré, avec sa
durée. Quatre colonnes de `benefit`, toutes vides pour l'existant. Purement additive : aucune
donnée existante transformée ni supprimée.

Revision ID: f21b2c3d4e5f
Revises: e21a0b1c2d3e
Create Date: 2026-11-03 20:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f21b2c3d4e5f"
down_revision: Union[str, Sequence[str], None] = "e21a0b1c2d3e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("benefit", sa.Column("nature", sa.String(length=20), nullable=True))
    op.add_column("benefit", sa.Column("annual_value", sa.Float(), nullable=True))
    op.add_column("benefit", sa.Column("annual_value_actual", sa.Float(), nullable=True))
    op.add_column("benefit", sa.Column("value_years", sa.Integer(), nullable=True))


def downgrade() -> None:
    for name in ("value_years", "annual_value_actual", "annual_value", "nature"):
        op.drop_column("benefit", name)
