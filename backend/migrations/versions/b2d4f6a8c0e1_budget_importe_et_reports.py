"""Budget importé et reports de crédits (0.5.1)

Plan `docs/plan-0.5.1.md` § 5, décisions du propriétaire du 28/11.

- `external_ref` (texte de 80, facultatif) sur `budget_line`, `purchase_order` et `invoice` :
  la référence du fichier importé. Index unique partiel par organisation, là où elle est
  renseignée. Les éléments existants restent sans référence (saisis à la main, jamais touchés
  par un import).
- `credit_carryover` : **table nouvelle**, reports d'un CP non consommé d'un exercice au
  suivant. RLS (`rls.protect`) ; libellé « Reports de crédits » dans `core/privacy.py` ; son
  auteur (`created_by`, nom) se retrouve à l'export et à l'effacement.
- `program_authorisation` : aucun changement de structure (une AP par projet ; un programme
  porte la sienne).

Aucune donnée transformée. Le retour arrière retire la table et les trois colonnes (reports et
références importées perdus).

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5f7b9d2
Create Date: 2026-11-28 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "b2d4f6a8c0e1"
down_revision: Union[str, Sequence[str], None] = "a1c3e5f7b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("budget_line", "purchase_order", "invoice")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("external_ref", sa.String(length=80), nullable=True))
        where = sa.text("external_ref IS NOT NULL")
        op.create_index(
            f"uq_{table}_external_ref",
            table,
            ["tenant_id", "external_ref"],
            unique=True,
            postgresql_where=where,
            sqlite_where=where,
        )
    op.create_table(
        "credit_carryover",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("authorisation_id", sa.Uuid(), nullable=False),
        sa.Column("from_year", sa.Integer(), nullable=False),
        sa.Column("to_year", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authorisation_id"], ["program_authorisation.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_credit_carryover_authorisation_id"),
        "credit_carryover",
        ["authorisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_credit_carryover_tenant_id"), "credit_carryover", ["tenant_id"], unique=False
    )
    rls.protect(op, "credit_carryover")


def downgrade() -> None:
    op.drop_index(op.f("ix_credit_carryover_tenant_id"), table_name="credit_carryover")
    op.drop_index(op.f("ix_credit_carryover_authorisation_id"), table_name="credit_carryover")
    op.drop_table("credit_carryover")
    for table in reversed(TABLES):
        op.drop_index(f"uq_{table}_external_ref", table_name=table)
        with op.batch_alter_table(table) as batch:
            batch.drop_column("external_ref")
