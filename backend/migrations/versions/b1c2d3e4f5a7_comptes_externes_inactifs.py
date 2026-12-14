"""comptes externes inactifs

0.1.2 (#164) : effacement automatique des comptes externes (invités, prestataires) sans
connexion depuis un délai réglable par l'organisation. `tenant.external_cleanup` (désactivé par
défaut), `tenant.external_warn_days` (inactivité avant l'avertissement), `tenant.external_erase_days`
(délai entre l'avertissement et l'effacement), `membership.inactive_warned_at` (avertissement
envoyé). Purement additive : aucune donnée existante transformée, rien ne s'efface tant que
l'administration n'a pas activé la fonction.

Revision ID: b1c2d3e4f5a7
Revises: a0b1c2d3e4f6
Create Date: 2026-11-09 03:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b1c2d3e4f5a7"
down_revision: Union[str, Sequence[str], None] = "a0b1c2d3e4f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column("external_cleanup", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "tenant",
        sa.Column("external_warn_days", sa.Integer(), nullable=False, server_default="365"),
    )
    op.add_column(
        "tenant",
        sa.Column("external_erase_days", sa.Integer(), nullable=False, server_default="30"),
    )
    op.add_column(
        "membership", sa.Column("inactive_warned_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("membership", "inactive_warned_at")
    op.drop_column("tenant", "external_erase_days")
    op.drop_column("tenant", "external_warn_days")
    op.drop_column("tenant", "external_cleanup")
