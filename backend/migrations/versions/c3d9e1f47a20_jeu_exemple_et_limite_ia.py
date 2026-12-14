"""jeu d'exemple et limite d'IA par organisation

Deux colonnes neuves et vides : aucune donnée transformée, rien ne change pour les organisations
existantes tant que la console ne les renseigne pas.

Revision ID: c3d9e1f47a20
Revises: 025c2685664f
Create Date: 2026-11-02 13:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3d9e1f47a20"
down_revision: Union[str, Sequence[str], None] = "025c2685664f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("tenant", sa.Column("sample_dataset", sa.String(length=20), nullable=True))
    op.add_column("tenant", sa.Column("ai_monthly_questions", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenant", "ai_monthly_questions")
    op.drop_column("tenant", "sample_dataset")
