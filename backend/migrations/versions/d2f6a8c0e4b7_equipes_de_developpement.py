"""équipes de développement : sprints, lien avec le dépôt de code, comptes de stagiaires

0.3.1, PR C (E28, E26, E39). Ajouts seulement, aucune donnée transformée ni supprimée :
- `sprint` : product owner (hors capacité), reste reporté à la clôture (nombre et sprint
  d'arrivée), conclusion de la rétrospective ; tout est facultatif ;
- `tenant.code_link_enabled` : lien avec le dépôt de code, **faux** par défaut (connecteur Pro) ;
- tables `code_repo` (jeton chiffré), `code_link` (un dépôt par projet) et `code_ref` (commits,
  demandes de fusion et tickets qui citent une tâche) ;
- table `training_account` : comptes de stagiaires d'une session de formation.
Les trois dernières tables portent `tenant_id` et sont protégées par RLS. Le retour arrière retire
tout ce qui précède (les colonnes et tables sont neuves, rien d'existant n'est touché).

Revision ID: d2f6a8c0e4b7
Revises: e3a7b9c1d5f8
Create Date: 2026-11-25 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "d2f6a8c0e4b7"
down_revision: Union[str, Sequence[str], None] = "e3a7b9c1d5f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("sprint", sa.Column("product_owner_id", sa.Uuid(), nullable=True))
    op.add_column("sprint", sa.Column("carried_count", sa.Integer(), nullable=True))
    op.add_column("sprint", sa.Column("carried_to_id", sa.Uuid(), nullable=True))
    op.add_column("sprint", sa.Column("retro_summary", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_sprint_product_owner_id",
        "sprint",
        "app_user",
        ["product_owner_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_sprint_carried_to_id",
        "sprint",
        "sprint",
        ["carried_to_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "tenant",
        sa.Column("code_link_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )

    op.create_table(
        "code_repo",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("url", sa.String(length=300), nullable=False),
        sa.Column("token_enc", sa.String(length=600), nullable=True),
        sa.Column("allow_private", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("last_error", sa.String(length=200), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_code_repo_tenant_id"), "code_repo", ["tenant_id"], unique=False)
    rls.protect(op, "code_repo")

    op.create_table(
        "code_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("repo_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["repo_id"], ["code_repo.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
    )
    op.create_index(op.f("ix_code_link_repo_id"), "code_link", ["repo_id"], unique=False)
    op.create_index(op.f("ix_code_link_tenant_id"), "code_link", ["tenant_id"], unique=False)
    rls.protect(op, "code_link")

    op.create_table(
        "code_ref",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("repo_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("external_id", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["repo_id"], ["code_repo.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_code_ref_repo_id"), "code_ref", ["repo_id"], unique=False)
    op.create_index(op.f("ix_code_ref_task_id"), "code_ref", ["task_id"], unique=False)
    op.create_index(op.f("ix_code_ref_tenant_id"), "code_ref", ["tenant_id"], unique=False)
    rls.protect(op, "code_ref")

    op.create_table(
        "training_account",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("session_name", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_training_account_session_name"), "training_account", ["session_name"], unique=False
    )
    op.create_index(
        op.f("ix_training_account_tenant_id"), "training_account", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_training_account_user_id"), "training_account", ["user_id"], unique=False
    )
    rls.protect(op, "training_account")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_training_account_user_id"), table_name="training_account")
    op.drop_index(op.f("ix_training_account_tenant_id"), table_name="training_account")
    op.drop_index(op.f("ix_training_account_session_name"), table_name="training_account")
    op.drop_table("training_account")
    op.drop_index(op.f("ix_code_ref_tenant_id"), table_name="code_ref")
    op.drop_index(op.f("ix_code_ref_task_id"), table_name="code_ref")
    op.drop_index(op.f("ix_code_ref_repo_id"), table_name="code_ref")
    op.drop_table("code_ref")
    op.drop_index(op.f("ix_code_link_tenant_id"), table_name="code_link")
    op.drop_index(op.f("ix_code_link_repo_id"), table_name="code_link")
    op.drop_table("code_link")
    op.drop_index(op.f("ix_code_repo_tenant_id"), table_name="code_repo")
    op.drop_table("code_repo")
    op.drop_column("tenant", "code_link_enabled")
    op.drop_constraint("fk_sprint_carried_to_id", "sprint", type_="foreignkey")
    op.drop_constraint("fk_sprint_product_owner_id", "sprint", type_="foreignkey")
    op.drop_column("sprint", "retro_summary")
    op.drop_column("sprint", "carried_to_id")
    op.drop_column("sprint", "carried_count")
    op.drop_column("sprint", "product_owner_id")
