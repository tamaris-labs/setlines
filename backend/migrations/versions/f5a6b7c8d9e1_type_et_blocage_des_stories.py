"""type et blocage des stories

0.1.10 (audit Scrum, E25 et E27) : le type d'un élément du backlog (story, anomalie, tâche
technique ; story par défaut) et la raison d'un blocage signalé. Deux colonnes ajoutées ; rien ne
change pour l'existant.

Revision ID: f5a6b7c8d9e1
Revises: e4f5a6b7c8d0
Create Date: 2026-11-12 14:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f5a6b7c8d9e1"
down_revision: Union[str, Sequence[str], None] = "e4f5a6b7c8d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "story",
        sa.Column("kind", sa.String(length=20), server_default="story", nullable=False),
    )
    op.add_column("story", sa.Column("blocked_reason", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("story", "blocked_reason")
    op.drop_column("story", "kind")
