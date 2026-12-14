"""dossier réseau au nom de chaque personne

1.0.8 « Samba » : `tenant.network_folder` (désactivé par défaut) et `membership.kerberos_name`
(nom Windows de la personne, vide). Deux colonnes ajoutées : aucune donnée transformée.

Revision ID: b7d24e91c5a8
Revises: f3a91c7d2b40
Create Date: 2026-12-12 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7d24e91c5a8"
down_revision: Union[str, Sequence[str], None] = "f3a91c7d2b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "tenant",
        sa.Column("network_folder", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("membership", sa.Column("kerberos_name", sa.String(length=256), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("membership", "kerberos_name")
    op.drop_column("tenant", "network_folder")
