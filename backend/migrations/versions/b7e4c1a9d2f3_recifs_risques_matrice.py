"""récifs · risques : probabilité × impact, porteur, catégorie, stratégie, état

Lot DB (rc.7, lots R1 et R3 de l'étude docs/etudes/risques.md). Colonnes ajoutées à `risk`,
aucune table neuve (le cloisonnement RLS de `risk` reste celui d'origine).

Reprise de l'existant, gravité inchangée pour chaque risque :
- faible → probabilité 1 × impact 2 (criticité 2, faible) ;
- moyenne → 3 × 2 (criticité 6, moyenne) ;
- élevée → 3 × 4 (criticité 12, élevée, zone critique).
État « identifié » pour tous ; porteur, catégorie, stratégie et résiduel vides.

Revision ID: b7e4c1a9d2f3
Revises: d44c482e7d14
Create Date: 2026-10-31 10:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e4c1a9d2f3"
down_revision: Union[str, Sequence[str], None] = "d44c482e7d14"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("risk", schema=None) as batch:
        batch.add_column(sa.Column("probability", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("impact", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("residual_probability", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("residual_impact", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("owner_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("category", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("strategy", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("state", sa.String(length=20), nullable=True))
        batch.create_index(batch.f("ix_risk_owner_id"), ["owner_id"], unique=False)
        batch.create_foreign_key(
            "fk_risk_owner_id_app_user", "app_user", ["owner_id"], ["id"], ondelete="SET NULL"
        )
    # Reprise : chaque gravité reçoit sa case, sans changer de gravité
    op.execute("UPDATE risk SET probability = 1, impact = 2 WHERE severity = 'low'")
    op.execute("UPDATE risk SET probability = 3, impact = 4 WHERE severity = 'high'")
    op.execute("UPDATE risk SET probability = 3, impact = 2 WHERE probability IS NULL")
    op.execute("UPDATE risk SET state = 'identified'")
    with op.batch_alter_table("risk", schema=None) as batch:
        batch.alter_column("probability", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("impact", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("state", existing_type=sa.String(length=20), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("risk", schema=None) as batch:
        batch.drop_constraint("fk_risk_owner_id_app_user", type_="foreignkey")
        batch.drop_index(batch.f("ix_risk_owner_id"))
        batch.drop_column("state")
        batch.drop_column("strategy")
        batch.drop_column("category")
        batch.drop_column("owner_id")
        batch.drop_column("residual_impact")
        batch.drop_column("residual_probability")
        batch.drop_column("impact")
        batch.drop_column("probability")
