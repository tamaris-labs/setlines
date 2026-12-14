"""dossiers partagés avec les prestataires

1.0.4 (choix « A » du 11/12) : table `vendor_folder`, les dossiers d'un projet (de Setlines ou
du stockage de l'entreprise) qu'un prestataire voit et où il dépose. Table neuve, vide, protégée
par organisation (RLS) : aucune donnée transformée.

Revision ID: f3a91c7d2b40
Revises: e867414480ee
Create Date: 2026-12-11 04:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "f3a91c7d2b40"
down_revision: Union[str, Sequence[str], None] = "e867414480ee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "vendor_folder",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("folder_id", sa.Uuid(), nullable=True),
        sa.Column("source_ref", sa.String(length=300), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["folder_id"], ["folder.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "folder_id"),
        sa.UniqueConstraint("project_id", "source_ref"),
    )
    op.create_index(
        op.f("ix_vendor_folder_folder_id"), "vendor_folder", ["folder_id"], unique=False
    )
    op.create_index(
        op.f("ix_vendor_folder_project_id"), "vendor_folder", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_vendor_folder_tenant_id"), "vendor_folder", ["tenant_id"], unique=False
    )
    rls.protect(op, "vendor_folder")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_vendor_folder_tenant_id"), table_name="vendor_folder")
    op.drop_index(op.f("ix_vendor_folder_project_id"), table_name="vendor_folder")
    op.drop_index(op.f("ix_vendor_folder_folder_id"), table_name="vendor_folder")
    op.drop_table("vendor_folder")
