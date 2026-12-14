"""Agile à l'échelle, contenu : features, objectifs d'incrément, clôture (0.6.7)

Consigne `docs/etudes/preparation-0.6.md`, section 0.6.7 ; décisions `decoupage-0.6.md` § 12.38.

- `feature` : **table nouvelle**, les features d'un programme (catalyseur, motif, itération
  visée, responsable). RLS. `owner_id` désigne une personne : l'export et l'effacement des
  données personnelles le parcourent (`tests/test_features.py`).
- `increment_objective` : **table nouvelle**, les objectifs d'une équipe pour un incrément
  (engagé, valeurs prévue et obtenue). RLS. Aucune donnée de personne.
- `program_increment` : `closed_at` (vide pour l'existant) et `demo_task_id`, le jalon de
  démonstration (une tâche du planning, `SET NULL` si elle est supprimée).
- `story` : `feature_id`, vide pour l'existant, `SET NULL` quand la feature est supprimée.

Additive : aucune donnée transformée. Le retour arrière retire les tables et les colonnes (les
features, objectifs et clôtures sont perdus ; stories, sprints et incréments restent).

Revision ID: a2c4e6f8b0d1
Revises: f1a3c5e7b9d2
Create Date: 2026-12-02 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "a2c4e6f8b0d1"
down_revision: Union[str, Sequence[str], None] = "f1a3c5e7b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "feature",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("increment_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("benefit", sa.Text(), nullable=True),
        sa.Column("enabler", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=True),
        sa.Column("iteration", sa.Integer(), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("owner_name", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["increment_id"], ["program_increment.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_feature_increment_id"), "feature", ["increment_id"], unique=False)
    op.create_index(op.f("ix_feature_project_id"), "feature", ["project_id"], unique=False)
    op.create_index(op.f("ix_feature_tenant_id"), "feature", ["tenant_id"], unique=False)
    rls.protect(op, "feature")

    op.create_table(
        "increment_objective",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("increment_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=300), nullable=False),
        sa.Column("committed", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("planned_value", sa.Integer(), nullable=True),
        sa.Column("actual_value", sa.Integer(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["increment_id"], ["program_increment.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_increment_objective_increment_id"),
        "increment_objective",
        ["increment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_increment_objective_project_id"),
        "increment_objective",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_increment_objective_tenant_id"),
        "increment_objective",
        ["tenant_id"],
        unique=False,
    )
    rls.protect(op, "increment_objective")

    with op.batch_alter_table("program_increment") as batch:
        batch.add_column(sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("demo_task_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_program_increment_demo_task_id_task",
            "task",
            ["demo_task_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("story") as batch:
        batch.add_column(sa.Column("feature_id", sa.Uuid(), nullable=True))
        batch.create_index(batch.f("ix_story_feature_id"), ["feature_id"], unique=False)
        batch.create_foreign_key(
            "fk_story_feature_id_feature", "feature", ["feature_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("story") as batch:
        batch.drop_constraint("fk_story_feature_id_feature", type_="foreignkey")
        batch.drop_index(batch.f("ix_story_feature_id"))
        batch.drop_column("feature_id")
    with op.batch_alter_table("program_increment") as batch:
        batch.drop_constraint("fk_program_increment_demo_task_id_task", type_="foreignkey")
        batch.drop_column("demo_task_id")
        batch.drop_column("closed_at")
    op.drop_index(op.f("ix_increment_objective_tenant_id"), table_name="increment_objective")
    op.drop_index(op.f("ix_increment_objective_project_id"), table_name="increment_objective")
    op.drop_index(op.f("ix_increment_objective_increment_id"), table_name="increment_objective")
    op.drop_table("increment_objective")
    op.drop_index(op.f("ix_feature_tenant_id"), table_name="feature")
    op.drop_index(op.f("ix_feature_project_id"), table_name="feature")
    op.drop_index(op.f("ix_feature_increment_id"), table_name="feature")
    op.drop_table("feature")
