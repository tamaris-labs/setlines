"""coût de fonctionnement, VAN et TRI

Lot SH de la rc.21.1 (#172). Projet : coût de fonctionnement après le projet, par an
(maintenance, licences), vide pour l'existant. Organisation : VAN et TRI activés (non par
défaut) et taux d'actualisation, vide. Purement additive : aucune donnée existante transformée
ni supprimée.

Revision ID: b21e2c3d4f5a
Revises: a21d1b2c3e4f
Create Date: 2026-11-04 01:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b21e2c3d4f5a"
down_revision: Union[str, Sequence[str], None] = "a21d1b2c3e4f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("project", sa.Column("running_maintenance", sa.Numeric(14, 2), nullable=True))
    op.add_column("project", sa.Column("running_licences", sa.Numeric(14, 2), nullable=True))
    op.add_column(
        "tenant",
        sa.Column("roi_npv", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("tenant", sa.Column("roi_discount_rate", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenant", "roi_discount_rate")
    op.drop_column("tenant", "roi_npv")
    op.drop_column("project", "running_licences")
    op.drop_column("project", "running_maintenance")
