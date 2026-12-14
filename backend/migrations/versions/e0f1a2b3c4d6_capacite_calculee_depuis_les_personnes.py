"""capacité d'équipe calculée depuis les personnes

0.1.17 (N1) : une équipe garde son forfait mensuel (« flat », la valeur par défaut) ou calcule sa
capacité depuis ses membres (« people ») : jours ouvrés hors fériés, quotités, absences. Une
colonne, valeur par défaut pour l'existant : aucun chiffre ne change.

Revision ID: e0f1a2b3c4d6
Revises: d9e0f1a2b3c5
Create Date: 2026-11-15 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e0f1a2b3c4d6"
down_revision: Union[str, Sequence[str], None] = "d9e0f1a2b3c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "team",
        sa.Column("capacity_source", sa.String(length=10), server_default="flat", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("team", "capacity_source")
