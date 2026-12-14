"""limitation des connexions partagee

Audit T-06 : les demandes de lien de connexion sont aussi comptées dans la base, pour que la
limite vaille quel que soit le processus ou le serveur. Table sans organisation (clé hachée),
purgée chaque jour.

Revision ID: 912e2492b3cc
Revises: 49c86afeca32
Create Date: 2026-10-29 17:08:35.521611

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "912e2492b3cc"
down_revision: Union[str, Sequence[str], None] = "49c86afeca32"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "login_attempt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_login_attempt_at"), "login_attempt", ["at"], unique=False)
    op.create_index(op.f("ix_login_attempt_key_hash"), "login_attempt", ["key_hash"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_login_attempt_key_hash"), table_name="login_attempt")
    op.drop_index(op.f("ix_login_attempt_at"), table_name="login_attempt")
    op.drop_table("login_attempt")
