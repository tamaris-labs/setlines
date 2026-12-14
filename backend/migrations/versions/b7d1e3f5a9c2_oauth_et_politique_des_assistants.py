"""OAuth des assistants et politique de l'organisation (0.3.3)

Étude `docs/etudes/oauth-assistants.md`, décisions du propriétaire du 25/11 (plan-0.3.3.md).

Ajouts :
- `tenant` : politique (`api_policy`, « off » par défaut) et réglages communs (lecture seule,
  confidentiels exclus, durée maximale, réseaux, outil interne sans OAuth) ;
- `oauth_client` : applications de l'instance (sans `tenant_id`, aucune donnée d'organisation ni
  personnelle ; une application déclarée porte l'organisation qui l'a déclarée) ;
- `oauth_grant`, `oauth_code`, `oauth_block` : consentements, codes d'autorisation, applications
  bloquées ; `tenant_id` et RLS ;
- `api_token` : nature du jeton, consentement, audience, renouvellement.

**Une transformation de données** (décision 5 du propriétaire, 25/11) : une organisation dont
l'API était ouverte passe en « Outils externes permis » (rien ne change pour elle, ses jetons
personnels restent valables) ; les autres restent « Interdit ». `api_enabled` est gardé une
version, tenu en accord avec la politique. Le retour arrière retire tout ce qui précède ;
`api_enabled` n'ayant pas changé, il n'y a rien à rétablir.

Revision ID: b7d1e3f5a9c2
Revises: a4c8e2f6b0d3
Create Date: 2026-11-26 09:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "b7d1e3f5a9c2"
down_revision: Union[str, Sequence[str], None] = "a4c8e2f6b0d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "tenant",
        sa.Column("api_policy", sa.String(length=10), server_default="off", nullable=False),
    )
    op.add_column(
        "tenant",
        sa.Column("api_read_only", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "tenant",
        sa.Column(
            "api_exclude_confidential", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "tenant", sa.Column("api_max_days", sa.Integer(), server_default="90", nullable=False)
    )
    op.add_column("tenant", sa.Column("api_networks", sa.String(length=500), nullable=True))
    op.add_column(
        "tenant",
        sa.Column("api_internal_tokens", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Décision 5 : API ouverte → « Outils externes permis » ; fermée → « Interdit » (défaut)
    op.execute("UPDATE tenant SET api_policy = 'external' WHERE api_enabled")

    op.create_table(
        "oauth_client",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("redirect_uris", sa.JSON(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("secret_hash", sa.String(length=64), nullable=True),
        sa.Column("owner_tenant_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id"),
    )
    op.create_index(
        op.f("ix_oauth_client_owner_tenant_id"), "oauth_client", ["owner_tenant_id"], unique=False
    )

    op.create_table(
        "oauth_grant",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["client_id"], ["oauth_client.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_oauth_grant_client_id"), "oauth_grant", ["client_id"], unique=False)
    op.create_index(op.f("ix_oauth_grant_tenant_id"), "oauth_grant", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_oauth_grant_user_id"), "oauth_grant", ["user_id"], unique=False)
    rls.protect(op, "oauth_grant")

    op.create_table(
        "oauth_code",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("grant_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("challenge", sa.String(length=128), nullable=False),
        sa.Column("redirect_uri", sa.String(length=500), nullable=False),
        sa.Column("resource", sa.String(length=300), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["grant_id"], ["oauth_grant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash"),
    )
    op.create_index(op.f("ix_oauth_code_grant_id"), "oauth_code", ["grant_id"], unique=False)
    op.create_index(op.f("ix_oauth_code_tenant_id"), "oauth_code", ["tenant_id"], unique=False)
    rls.protect(op, "oauth_code")

    op.create_table(
        "oauth_block",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["oauth_client.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "client_id"),
    )
    op.create_index(op.f("ix_oauth_block_client_id"), "oauth_block", ["client_id"], unique=False)
    op.create_index(op.f("ix_oauth_block_tenant_id"), "oauth_block", ["tenant_id"], unique=False)
    rls.protect(op, "oauth_block")

    op.add_column(
        "api_token",
        sa.Column("kind", sa.String(length=10), server_default="personal", nullable=False),
    )
    op.add_column("api_token", sa.Column("grant_id", sa.Uuid(), nullable=True))
    op.add_column("api_token", sa.Column("audience", sa.String(length=300), nullable=True))
    op.add_column("api_token", sa.Column("refresh_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "api_token", sa.Column("previous_refresh_hash", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "api_token", sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("api_token", sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "api_token_grant_id_fkey",
        "api_token",
        "oauth_grant",
        ["grant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_api_token_grant_id"), "api_token", ["grant_id"], unique=False)
    op.create_index(
        op.f("ix_api_token_previous_refresh_hash"),
        "api_token",
        ["previous_refresh_hash"],
        unique=False,
    )
    op.create_unique_constraint("api_token_refresh_hash_key", "api_token", ["refresh_hash"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("api_token_refresh_hash_key", "api_token", type_="unique")
    op.drop_index(op.f("ix_api_token_previous_refresh_hash"), table_name="api_token")
    op.drop_index(op.f("ix_api_token_grant_id"), table_name="api_token")
    op.drop_constraint("api_token_grant_id_fkey", "api_token", type_="foreignkey")
    for column in (
        "rotated_at",
        "refresh_expires_at",
        "previous_refresh_hash",
        "refresh_hash",
        "audience",
        "grant_id",
        "kind",
    ):
        op.drop_column("api_token", column)
    op.drop_index(op.f("ix_oauth_block_tenant_id"), table_name="oauth_block")
    op.drop_index(op.f("ix_oauth_block_client_id"), table_name="oauth_block")
    op.drop_table("oauth_block")
    op.drop_index(op.f("ix_oauth_code_tenant_id"), table_name="oauth_code")
    op.drop_index(op.f("ix_oauth_code_grant_id"), table_name="oauth_code")
    op.drop_table("oauth_code")
    op.drop_index(op.f("ix_oauth_grant_user_id"), table_name="oauth_grant")
    op.drop_index(op.f("ix_oauth_grant_tenant_id"), table_name="oauth_grant")
    op.drop_index(op.f("ix_oauth_grant_client_id"), table_name="oauth_grant")
    op.drop_table("oauth_grant")
    op.drop_index(op.f("ix_oauth_client_owner_tenant_id"), table_name="oauth_client")
    op.drop_table("oauth_client")
    for column in (
        "api_internal_tokens",
        "api_networks",
        "api_max_days",
        "api_exclude_confidential",
        "api_read_only",
        "api_policy",
    ):
        op.drop_column("tenant", column)
