"""relevé d'une boîte aux lettres : réponses aux mentions par IMAP

Lot DN (rc.10). Une table neuve, une ligne au plus par organisation ; aucune donnée existante
n'est transformée. Le mot de passe est chiffré (`password_enc`), exclu des exports.

Revision ID: c5e6b7c8d9e0
Revises: c4d5a6b7c8d9
Create Date: 2026-10-31 14:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c5e6b7c8d9e0"
down_revision: Union[str, Sequence[str], None] = "c4d5a6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mailbox_setting",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("address", sa.String(length=254), nullable=False),
        sa.Column("host", sa.String(length=253), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=254), nullable=False),
        sa.Column("password_enc", sa.Text(), nullable=True),
        sa.Column("folder", sa.String(length=200), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.String(length=120), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_polled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_summary", sa.String(length=200), nullable=True),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_mailbox_setting_tenant_id"), "mailbox_setting", ["tenant_id"], unique=True
    )
    rls.protect(op, "mailbox_setting")


def downgrade() -> None:
    op.drop_index(op.f("ix_mailbox_setting_tenant_id"), table_name="mailbox_setting")
    op.drop_table("mailbox_setting")
