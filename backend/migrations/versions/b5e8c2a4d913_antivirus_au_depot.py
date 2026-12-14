"""antivirus au dépôt

Lot RE (rc.18). Réglage d'organisation `tenant.file_scan` (faux par défaut, pour les
organisations existantes comme pour les nouvelles) et date d'analyse d'un document
(`attachment.scanned_at`, vide pour les documents déjà déposés). Purement additive : aucune
table neuve, aucune donnée existante transformée.

Revision ID: b5e8c2a4d913
Revises: d7a2e4b19c63
Create Date: 2026-11-03 10:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b5e8c2a4d913"
down_revision: Union[str, Sequence[str], None] = "d7a2e4b19c63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column("file_scan", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("attachment", sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("attachment", "scanned_at")
    op.drop_column("tenant", "file_scan")
