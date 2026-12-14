"""lien du retour

rc.23 (#196) : un retour écrit sur la démonstration garde l'identifiant du lien personnel de la
session, pour que la Console Setlines le rattache au prospect. Ajout d'une colonne facultative,
aucune donnée transformée.

Revision ID: e5f6a7b8c9d0
Revises: b8d4f2a6c1e3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "b8d4f2a6c1e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("feedback", sa.Column("link_id", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("feedback", "link_id")
