"""retrait de demo_contact

rc.22, lot CF‑2 (#177) : les contacts et les liens personnels de démonstration sont repris par la
Console Setlines (table `contact` de sa base). Cette migration SUPPRIME la table `demo_contact`
de l'essai : elle ne se joue qu'après l'export signé (`python -m app.platform.platform_export`) et son
import vérifié dans la console (étude console-plateforme.md, § 4.5 bis). `downgrade` recrée la
table vide : les données ne reviennent que par la console.

Revision ID: d4e5f6a7b8c9
Revises: c22d1a2b3c4d
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c22d1a2b3c4d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index("ix_demo_contact_email", table_name="demo_contact")
    op.drop_index("ix_demo_contact_link_id", table_name="demo_contact")
    op.drop_table("demo_contact")


def downgrade() -> None:
    op.create_table(
        "demo_contact",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("organisation", sa.String(length=160), nullable=True),
        sa.Column("role", sa.String(length=120), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("link_id", sa.String(length=32), nullable=True),
        sa.Column("link_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("link_mailed", sa.Boolean(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_contact_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_demo_contact_email", "demo_contact", ["email"])
    op.create_index("ix_demo_contact_link_id", "demo_contact", ["link_id"])
