"""second facteur et réglage de l'organisation

Lot EK (rc.12). Colonnes facultatives sur `app_user` (secret TOTP chiffré, date d'activation,
dernier pas accepté, empreintes des codes de secours), le facteur passé par chaque session
(`user_session.factor`) et le réglage d'organisation `tenant.admin_second_factor` (vrai par
défaut, pour les organisations existantes comme pour les nouvelles). Purement additive : aucune
table neuve, aucune donnée existante transformée.

Revision ID: ea7f3c9b2d14
Revises: e1a7d2b9c4f0
Create Date: 2026-11-01 14:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "ea7f3c9b2d14"
down_revision: Union[str, Sequence[str], None] = "e1a7d2b9c4f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("totp_secret_enc", sa.String(length=300), nullable=True))
    op.add_column(
        "app_user", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("app_user", sa.Column("totp_last_step", sa.Integer(), nullable=True))
    op.add_column("app_user", sa.Column("totp_recovery_hash", sa.JSON(), nullable=True))
    op.add_column("user_session", sa.Column("factor", sa.String(length=20), nullable=True))
    op.add_column(
        "tenant",
        sa.Column("admin_second_factor", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("tenant", "admin_second_factor")
    op.drop_column("user_session", "factor")
    op.drop_column("app_user", "totp_recovery_hash")
    op.drop_column("app_user", "totp_last_step")
    op.drop_column("app_user", "totp_enabled_at")
    op.drop_column("app_user", "totp_secret_enc")
