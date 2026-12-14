"""Agile à l'échelle, option du programme, et date butoir (0.6.6)

Consigne `docs/etudes/preparation-0.6.md`, section 0.6.6 ; décisions `decoupage-0.6.md` § 12.32
à 12.34.

- `project` : `agile_scale` (faux pour tout l'existant), la cadence (`cadence_start`,
  `iteration_count`, `iteration_weeks`, `ip_iteration`), `cadence_excluded` (un enfant retiré de
  la cadence, faux pour tout l'existant) et `deadline` (date butoir d'un programme, vide).
- `program_increment` : **table nouvelle**, les incréments datés d'un programme et leurs
  réglages (nombre et durée des itérations, itération d'innovation), figés une fois commencés. RLS
  (`rls.protect`). Aucune donnée de personne.

Additive : aucune donnée transformée. Le retour arrière retire la table et les colonnes (les
réglages de cadence et les incréments sont perdus ; sprints et stories ne sont jamais touchés).

Revision ID: f1a3c5e7b9d2
Revises: e5a7c9b1d3f6
Create Date: 2026-12-02 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "f1a3c5e7b9d2"
down_revision: Union[str, Sequence[str], None] = "e5a7c9b1d3f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("project") as batch:
        batch.add_column(
            sa.Column("agile_scale", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch.add_column(sa.Column("cadence_start", sa.Date(), nullable=True))
        batch.add_column(sa.Column("iteration_count", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("iteration_weeks", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("ip_iteration", sa.Boolean(), nullable=True))
        batch.add_column(
            sa.Column("cadence_excluded", sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        batch.add_column(sa.Column("deadline", sa.Date(), nullable=True))
    op.create_table(
        "program_increment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        # Réglages figés de l'incrément : changer la cadence ne redécoupe pas un incrément commencé
        sa.Column("iteration_count", sa.Integer(), server_default="5", nullable=False),
        sa.Column("iteration_weeks", sa.Integer(), server_default="2", nullable=False),
        sa.Column("ip_iteration", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_program_increment_project_id"), "program_increment", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_program_increment_tenant_id"), "program_increment", ["tenant_id"], unique=False
    )
    rls.protect(op, "program_increment")


def downgrade() -> None:
    op.drop_index(op.f("ix_program_increment_tenant_id"), table_name="program_increment")
    op.drop_index(op.f("ix_program_increment_project_id"), table_name="program_increment")
    op.drop_table("program_increment")
    with op.batch_alter_table("project") as batch:
        for column in (
            "deadline",
            "cadence_excluded",
            "ip_iteration",
            "iteration_weeks",
            "iteration_count",
            "cadence_start",
            "agile_scale",
        ):
            batch.drop_column(column)
