"""récifs · risques : jalon menacé, problème suivi en action, risques transverses

Lots DG et DH (rc.10, lots R2 et R4 de l'étude docs/etudes/risques.md). Purement additive :
- `risk.task_id` : jalon ou tâche menacé, facultatif (FK task, SET NULL) ;
- `action.risk_id` : risque survenu dont l'action suit le problème (FK risk, SET NULL) ;
- table `cross_risk` : risque transverse d'une direction ou d'un portefeuille, cloisonnée (RLS).
Aucune donnée existante n'est transformée.

Revision ID: c1a2d3e4f5a6
Revises: c2b3e4f5a6b7
Create Date: 2026-10-31 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "c1a2d3e4f5a6"
down_revision: Union[str, Sequence[str], None] = "c2b3e4f5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("risk", schema=None) as batch:
        batch.add_column(sa.Column("task_id", sa.Uuid(), nullable=True))
        batch.create_index(batch.f("ix_risk_task_id"), ["task_id"], unique=False)
        batch.create_foreign_key(
            "fk_risk_task_id_task", "task", ["task_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("action", schema=None) as batch:
        batch.add_column(sa.Column("risk_id", sa.Uuid(), nullable=True))
        batch.create_index(batch.f("ix_action_risk_id"), ["risk_id"], unique=False)
        batch.create_foreign_key(
            "fk_action_risk_id_risk", "risk", ["risk_id"], ["id"], ondelete="SET NULL"
        )
    op.create_table(
        "cross_risk",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "scope",
            sa.Enum("direction", "portfolio", name="crossriskscope", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("org_unit_id", sa.Uuid(), nullable=True),
        sa.Column("portfolio_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column(
            "severity",
            sa.Enum("low", "medium", "high", name="riskseverity", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("probability", sa.Integer(), nullable=False),
        sa.Column("impact", sa.Integer(), nullable=False),
        sa.Column("residual_probability", sa.Integer(), nullable=True),
        sa.Column("residual_impact", sa.Integer(), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=20), nullable=True),
        sa.Column("strategy", sa.String(length=20), nullable=True),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("action", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("closed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["org_unit_id"], ["org_unit.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolio.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cross_risk_tenant_id"), "cross_risk", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_cross_risk_org_unit_id"), "cross_risk", ["org_unit_id"], unique=False)
    op.create_index(
        op.f("ix_cross_risk_portfolio_id"), "cross_risk", ["portfolio_id"], unique=False
    )
    op.create_index(op.f("ix_cross_risk_owner_id"), "cross_risk", ["owner_id"], unique=False)
    rls.protect(op, "cross_risk")


def downgrade() -> None:
    op.drop_index(op.f("ix_cross_risk_owner_id"), table_name="cross_risk")
    op.drop_index(op.f("ix_cross_risk_portfolio_id"), table_name="cross_risk")
    op.drop_index(op.f("ix_cross_risk_org_unit_id"), table_name="cross_risk")
    op.drop_index(op.f("ix_cross_risk_tenant_id"), table_name="cross_risk")
    op.drop_table("cross_risk")
    with op.batch_alter_table("action", schema=None) as batch:
        batch.drop_constraint("fk_action_risk_id_risk", type_="foreignkey")
        batch.drop_index(batch.f("ix_action_risk_id"))
        batch.drop_column("risk_id")
    with op.batch_alter_table("risk", schema=None) as batch:
        batch.drop_constraint("fk_risk_task_id_task", type_="foreignkey")
        batch.drop_index(batch.f("ix_risk_task_id"))
        batch.drop_column("task_id")
