"""stockage des fichiers dans le stockage de l'entreprise

1.0.2 : source de documents d'une organisation (Nextcloud au socle, Microsoft 365 en Pro), compte
de chaque personne chez elle (jetons chiffrés), connexion en cours, dossier d'un projet chez la
source ou chemin Samba, et référence chez la source d'une pièce jointe. Tables nouvelles et deux
colonnes vides : aucune donnée transformée.

Revision ID: c3fe6a288700
Revises: b8d0f2a4c6e8
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c3fe6a288700"
down_revision: Union[str, Sequence[str], None] = "b8d0f2a4c6e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "document_source",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("base_url", sa.String(length=300), nullable=True),
        sa.Column("directory", sa.String(length=100), nullable=True),
        sa.Column("client_id", sa.String(length=200), nullable=False),
        sa.Column("client_secret_enc", sa.Text(), nullable=True),
        sa.Column("root_ref", sa.String(length=300), nullable=True),
        sa.Column("root_name", sa.String(length=255), nullable=True),
        sa.Column("root_url", sa.String(length=500), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id"),
    )
    rls.protect(op, "document_source")
    op.create_table(
        "document_account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_name", sa.String(length=200), nullable=False),
        sa.Column("refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("access_token_enc", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["document_source.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "user_id"),
    )
    op.create_index(
        op.f("ix_document_account_source_id"), "document_account", ["source_id"], unique=False
    )
    op.create_index(
        op.f("ix_document_account_tenant_id"), "document_account", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_document_account_user_id"), "document_account", ["user_id"], unique=False
    )
    rls.protect(op, "document_account")
    op.create_table(
        "document_state",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["document_source.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_hash"),
    )
    op.create_index(
        op.f("ix_document_state_tenant_id"), "document_state", ["tenant_id"], unique=False
    )
    rls.protect(op, "document_state")
    op.create_table(
        "folder_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("ref", sa.String(length=300), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("web_url", sa.String(length=500), nullable=True),
        sa.Column("path", sa.String(length=500), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["document_source.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "kind"),
    )
    op.create_index(op.f("ix_folder_link_project_id"), "folder_link", ["project_id"], unique=False)
    op.create_index(op.f("ix_folder_link_tenant_id"), "folder_link", ["tenant_id"], unique=False)
    rls.protect(op, "folder_link")
    op.add_column("attachment", sa.Column("source_ref", sa.String(length=300), nullable=True))
    op.add_column("attachment", sa.Column("source_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("attachment", "source_url")
    op.drop_column("attachment", "source_ref")
    op.drop_index(op.f("ix_folder_link_tenant_id"), table_name="folder_link")
    op.drop_index(op.f("ix_folder_link_project_id"), table_name="folder_link")
    op.drop_table("folder_link")
    op.drop_index(op.f("ix_document_state_tenant_id"), table_name="document_state")
    op.drop_table("document_state")
    op.drop_index(op.f("ix_document_account_user_id"), table_name="document_account")
    op.drop_index(op.f("ix_document_account_tenant_id"), table_name="document_account")
    op.drop_index(op.f("ix_document_account_source_id"), table_name="document_account")
    op.drop_table("document_account")
    op.drop_table("document_source")
