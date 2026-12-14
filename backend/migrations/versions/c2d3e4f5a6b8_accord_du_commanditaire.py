"""accord du commanditaire

0.1.2 (#164, option A) : commanditaire du projet (`project.sponsor_id`, vide par défaut), dernier
écart qui lui a été soumis (`project.sponsor_gap`), et réglage de l'organisation
(`tenant.sponsor_check`, désactivé par défaut ; seuils `sponsor_days` et `sponsor_budget_pct`).
Purement additive : aucune donnée existante transformée.

Revision ID: c2d3e4f5a6b8
Revises: b1c2d3e4f5a7
Create Date: 2026-11-09 06:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c2d3e4f5a6b8"
down_revision: Union[str, Sequence[str], None] = "b1c2d3e4f5a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column("sponsor_check", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "tenant", sa.Column("sponsor_days", sa.Integer(), nullable=False, server_default="30")
    )
    op.add_column(
        "tenant",
        sa.Column("sponsor_budget_pct", sa.Integer(), nullable=False, server_default="10"),
    )
    with op.batch_alter_table("project", schema=None) as batch_op:
        batch_op.add_column(sa.Column("sponsor_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("sponsor_gap", sa.JSON(), nullable=True))
        batch_op.create_foreign_key(
            "fk_project_sponsor_id_app_user",
            "app_user",
            ["sponsor_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("project", schema=None) as batch_op:
        batch_op.drop_constraint("fk_project_sponsor_id_app_user", type_="foreignkey")
        batch_op.drop_column("sponsor_gap")
        batch_op.drop_column("sponsor_id")
    op.drop_column("tenant", "sponsor_budget_pct")
    op.drop_column("tenant", "sponsor_days")
    op.drop_column("tenant", "sponsor_check")
