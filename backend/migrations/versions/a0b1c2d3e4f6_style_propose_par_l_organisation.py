"""style proposé par l'organisation

0.1.2 (#164) : `tenant.proposed_style`, style d'affichage proposé par défaut aux personnes de
l'organisation (« registre », « pilotage », « editorial », « tech ») ; vide : le style par défaut
de l'application. Chacun garde le sien s'il l'a choisi. Purement additive : aucune donnée
existante transformée (l'ancienne colonne `default_style`, jamais lue, reste en place).

Revision ID: a0b1c2d3e4f6
Revises: f27a8c3e91d4
Create Date: 2026-11-09 01:30:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a0b1c2d3e4f6"
down_revision: Union[str, Sequence[str], None] = "f27a8c3e91d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenant", sa.Column("proposed_style", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant", "proposed_style")
