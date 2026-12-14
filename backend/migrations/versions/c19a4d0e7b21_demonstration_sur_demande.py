"""démonstration sur demande

Lots SF à SI (rc.19). Deux tables de plateforme, sans tenant_id :
- `demo_contact` (essai) : demandes du formulaire du site et contacts invités depuis la console ;
- `demo_visit` (démonstration) : visites par lien personnel, relevées chaque nuit.
Purement additive : aucune donnée existante transformée ni supprimée.

Revision ID: c19a4d0e7b21
Revises: b5e8c2a4d913
Create Date: 2026-11-03 12:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c19a4d0e7b21"
down_revision: Union[str, Sequence[str], None] = "b5e8c2a4d913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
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
    op.create_table(
        "demo_visit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("link_id", sa.String(length=32), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("profile", sa.String(length=120), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("first_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("link_id", "day", "profile"),
    )


def downgrade() -> None:
    op.drop_table("demo_visit")
    op.drop_index("ix_demo_contact_link_id", table_name="demo_contact")
    op.drop_index("ix_demo_contact_email", table_name="demo_contact")
    op.drop_table("demo_contact")
