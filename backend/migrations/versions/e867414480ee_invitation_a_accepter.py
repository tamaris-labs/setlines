"""invitation à accepter

1.0.4 (test d'intrusion 0.8.1, C1 bis) : `membership.invited_at`, `membership.invited_name` et
`membership.awaiting_consent` (faux par défaut).
Une personne déjà inscrite dans une autre organisation n'est rattachée qu'après son accord ;
l'administration ne voit que le nom qu'elle a saisi. Colonnes vides ou fausses : aucune donnée
transformée.

Revision ID: e867414480ee
Revises: e2bdcdb5973c
Create Date: 2026-12-11 03:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e867414480ee"
down_revision: Union[str, Sequence[str], None] = "e2bdcdb5973c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("membership", sa.Column("invited_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("membership", sa.Column("invited_name", sa.String(length=120), nullable=True))
    op.add_column(
        "membership",
        sa.Column("awaiting_consent", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("membership", "awaiting_consent")
    op.drop_column("membership", "invited_name")
    op.drop_column("membership", "invited_at")
