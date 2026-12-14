"""langue du compte

Lot LA (rc.21) : `app_user.language`, langue choisie par la personne (« fr », « en »), vide
tant qu'elle n'a pas été choisie. Purement additive : aucune donnée existante transformée.

Revision ID: e21a0b1c2d3e
Revises: d20a1b2c3e4f
Create Date: 2026-11-03 19:30:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e21a0b1c2d3e"
down_revision: Union[str, Sequence[str], None] = "d20a1b2c3e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("language", sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column("app_user", "language")
