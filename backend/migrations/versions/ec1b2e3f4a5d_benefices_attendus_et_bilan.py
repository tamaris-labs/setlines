"""bénéfices attendus et bilan de clôture

Lot EC (rc.12). Une table neuve, `benefit` (bénéfices attendus d'une demande, suivis sur le
projet), et quatre colonnes facultatives sur `project` (livré, adopté, commentaire et date du
bilan). Purement additive : aucune donnée existante n'est transformée.

Revision ID: ec1b2e3f4a5d
Revises: d1e2f3a4b5c6
Create Date: 2026-11-01 10:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "ec1b2e3f4a5d"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "benefit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("indicator", sa.String(length=200), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("baseline", sa.Float(), nullable=True),
        sa.Column("target", sa.Float(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("actual", sa.Float(), nullable=True),
        sa.Column("measured_on", sa.Date(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["request_id"], ["request.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_benefit_tenant_id"), "benefit", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_benefit_request_id"), "benefit", ["request_id"], unique=False)
    op.create_index(op.f("ix_benefit_project_id"), "benefit", ["project_id"], unique=False)
    rls.protect(op, "benefit")
    with op.batch_alter_table("project") as batch:
        batch.add_column(sa.Column("outcome_delivered", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("outcome_adopted", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("outcome_note", sa.Text(), nullable=True))
        batch.add_column(sa.Column("outcome_on", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("project") as batch:
        batch.drop_column("outcome_on")
        batch.drop_column("outcome_note")
        batch.drop_column("outcome_adopted")
        batch.drop_column("outcome_delivered")
    op.drop_index(op.f("ix_benefit_project_id"), table_name="benefit")
    op.drop_index(op.f("ix_benefit_request_id"), table_name="benefit")
    op.drop_index(op.f("ix_benefit_tenant_id"), table_name="benefit")
    op.drop_table("benefit")
