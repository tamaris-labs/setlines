"""taille déclarée de l'organisation

0.3.1. Une colonne ajoutée à `tenant`, sans rien transformer ni supprimer : `size` (equipe,
structure ou portefeuille), demandée à la création et modifiable dans Réglages. Elle est vide
pour toute organisation existante : rien n'y est masqué ni changé, sa taille continue de se lire
dans les modules masqués.

Revision ID: e3a7b9c1d5f8
Revises: c9e1a3b5d7f2
Create Date: 2026-11-24 20:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e3a7b9c1d5f8"
down_revision: Union[str, Sequence[str], None] = "c9e1a3b5d7f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenant", sa.Column("size", sa.String(length=12), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant", "size")
