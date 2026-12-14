"""recettes et subventions ; lecture des demandeurs d'avant la 0.1.10

0.3.0. Deux changements, qui ajoutent sans rien effacer ni transformer :
- une table nouvelle `funding` : recettes et subventions d'un projet, en face des dépenses ;
- droits V6 (décision du propriétaire, 24/11) : le demandeur d'une demande devenue projet avant
  la 0.1.10 reçoit la lecture seule de ce projet, comme le reçoit depuis la 0.1.10 tout demandeur
  dont la demande est montée en projet. Une ligne `reader` est ajoutée seulement quand il n'a
  encore aucun rôle sur ce projet ; il n'est pas nommé commanditaire. Les droits existants ne
  changent pas. Le retour arrière laisse ces lectures en place : on ne sait plus les distinguer
  d'une lecture donnée à la main, et retirer un droit n'est pas sans risque.

Revision ID: b8d4f0a2c3e5
Revises: a7c3e9f1b2d4
Create Date: 2026-11-24 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "b8d4f0a2c3e5"
down_revision: Union[str, Sequence[str], None] = "a7c3e9f1b2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: V6 : une lecture pour chaque demandeur d'une demande montée en projet qui n'y a aucun rôle
READERS = """
INSERT INTO role_assignment (id, tenant_id, user_id, team_id, scope, scope_id, role, created_at)
SELECT {uuid}, r.tenant_id, r.requester_id, NULL, 'project', r.project_id, 'reader', {now}
FROM (
    SELECT DISTINCT tenant_id, requester_id, project_id FROM request
    WHERE project_id IS NOT NULL AND requester_id IS NOT NULL
) r
JOIN project p ON p.id = r.project_id AND p.tenant_id = r.tenant_id
WHERE NOT EXISTS (
    SELECT 1 FROM role_assignment g
    WHERE g.tenant_id = r.tenant_id AND g.user_id = r.requester_id
      AND g.scope = 'project' AND g.scope_id = r.project_id
)
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "funding",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("grant", "revenue", "other", name="fundingkind", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "expected",
                "granted",
                "received",
                name="fundingstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_funding_project_id"), "funding", ["project_id"], unique=False)
    op.create_index(op.f("ix_funding_tenant_id"), "funding", ["tenant_id"], unique=False)
    rls.protect(op, "funding")

    postgres = op.get_bind().dialect.name == "postgresql"
    op.execute(
        READERS.format(
            uuid="gen_random_uuid()" if postgres else "lower(hex(randomblob(16)))",
            now="now()" if postgres else "CURRENT_TIMESTAMP",
        )
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_funding_tenant_id"), table_name="funding")
    op.drop_index(op.f("ix_funding_project_id"), table_name="funding")
    op.drop_table("funding")
