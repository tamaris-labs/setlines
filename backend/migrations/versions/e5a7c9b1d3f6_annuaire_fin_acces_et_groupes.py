"""Annuaire : fin d'accès sans SCIM, groupes lus à la connexion, externes par fournisseur (0.6.1)

Plan `docs/plan-0.6.1.md`, lot 3 ; découpage de la 0.6 § 6.

- `sso_provider` : `session_hours` (12 par défaut : une session ouverte par le fournisseur ne dure
  plus 30 jours), `account_type` (membre par défaut, comme aujourd'hui) et `company_id` (entreprise
  d'un prestataire), pour les comptes créés à la première connexion.
- `directory_group_map` : **table nouvelle**, groupe de l'annuaire relié à un rôle et, ou, à une
  équipe. RLS (`rls.protect`). Aucune donnée de personne.
- `role_assignment.from_directory` et `team_member.from_directory` : vrai pour ce qu'un groupe a
  donné ; faux pour tout l'existant.

Additive : aucune donnée transformée. Le retour arrière retire la table et les colonnes (les
correspondances réglées sont perdues, les rôles donnés par l'annuaire restent, comme donnés à la
main).

Revision ID: e5a7c9b1d3f6
Revises: d4f6a8c0e2b4
Create Date: 2026-11-30 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "e5a7c9b1d3f6"
down_revision: Union[str, Sequence[str], None] = "d4f6a8c0e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("sso_provider") as batch:
        batch.add_column(
            sa.Column("session_hours", sa.Integer(), server_default="12", nullable=False)
        )
        batch.add_column(
            sa.Column("account_type", sa.String(length=20), server_default="member", nullable=False)
        )
        batch.add_column(sa.Column("company_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_sso_provider_company_id", "company", ["company_id"], ["id"], ondelete="SET NULL"
        )
    for table in ("role_assignment", "team_member"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("from_directory", sa.Boolean(), server_default=sa.false(), nullable=False)
            )
    op.create_table(
        "directory_group_map",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.String(length=255), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=True),
        sa.Column("team_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["sso_provider.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "group_id"),
    )
    op.create_index(
        op.f("ix_directory_group_map_provider_id"),
        "directory_group_map",
        ["provider_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_directory_group_map_tenant_id"),
        "directory_group_map",
        ["tenant_id"],
        unique=False,
    )
    rls.protect(op, "directory_group_map")


def downgrade() -> None:
    op.drop_index(op.f("ix_directory_group_map_tenant_id"), table_name="directory_group_map")
    op.drop_index(op.f("ix_directory_group_map_provider_id"), table_name="directory_group_map")
    op.drop_table("directory_group_map")
    for table in ("team_member", "role_assignment"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("from_directory")
    with op.batch_alter_table("sso_provider") as batch:
        batch.drop_constraint("fk_sso_provider_company_id", type_="foreignkey")
        batch.drop_column("company_id")
        batch.drop_column("account_type")
        batch.drop_column("session_hours")
