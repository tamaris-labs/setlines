"""Pilotage du programme : notes de priorité, bilan et rétrospective d'incrément (0.6.8)

Consigne `docs/etudes/preparation-0.6.md`, section 0.6.8 ; décisions `decoupage-0.6.md` § 12.39.

- `feature` : `value`, `urgency`, `risk_reduction`, `size` (notes de 1 à 10, vides pour
  l'existant). Leur écriture est ouverte par la licence (« scale_priority »).
- `program_increment` : `conclusion` et `closing_snapshot` (ce que la clôture fige), vides pour
  l'existant ; un incrément déjà clos n'a pas de bilan figé.
- `increment_retro_item` : **table nouvelle**, la rétrospective d'un incrément, calquée sur
  `retro_item` (inchangée). RLS. `author_id` et `author` désignent une personne : l'export et
  l'effacement des données personnelles les parcourent (`tests/test_program_steering.py`).

Additive : aucune donnée transformée. Le retour arrière retire la table et les colonnes (notes,
conclusions, bilans figés et rétrospectives d'incrément sont perdus ; le reste demeure).

Revision ID: b3d5f7a9c1e2
Revises: a2c4e6f8b0d1
Create Date: 2026-12-02 20:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "b3d5f7a9c1e2"
down_revision: Union[str, Sequence[str], None] = "a2c4e6f8b0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("feature") as batch:
        batch.add_column(sa.Column("value", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("urgency", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("risk_reduction", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("size", sa.Integer(), nullable=True))
    with op.batch_alter_table("program_increment") as batch:
        batch.add_column(sa.Column("conclusion", sa.Text(), nullable=True))
        batch.add_column(sa.Column("closing_snapshot", sa.JSON(), nullable=True))

    op.create_table(
        "increment_retro_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("increment_id", sa.Uuid(), nullable=False),
        sa.Column("column", sa.String(length=10), nullable=False),
        sa.Column("text", sa.String(length=500), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["increment_id"], ["program_increment.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_increment_retro_item_increment_id"),
        "increment_retro_item",
        ["increment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_increment_retro_item_tenant_id"),
        "increment_retro_item",
        ["tenant_id"],
        unique=False,
    )
    rls.protect(op, "increment_retro_item")


def downgrade() -> None:
    op.drop_index(op.f("ix_increment_retro_item_tenant_id"), table_name="increment_retro_item")
    op.drop_index(op.f("ix_increment_retro_item_increment_id"), table_name="increment_retro_item")
    op.drop_table("increment_retro_item")
    with op.batch_alter_table("program_increment") as batch:
        batch.drop_column("closing_snapshot")
        batch.drop_column("conclusion")
    with op.batch_alter_table("feature") as batch:
        batch.drop_column("size")
        batch.drop_column("risk_reduction")
        batch.drop_column("urgency")
        batch.drop_column("value")
