"""comité tenu : dossier figé et décisions inscrites aux registres

0.1.17 (N5) : à la clôture d'un comité de portefeuille, son dossier est figé (colonne JSON) et
les décisions prises par projet rejoignent le registre des décisions du projet (lien vers le
comité). Deux colonnes vides ; rien ne change pour l'existant.

Revision ID: f1a2b3c4d5e7
Revises: e0f1a2b3c4d6
Create Date: 2026-11-15 20:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2b3c4d5e7"
down_revision: Union[str, Sequence[str], None] = "e0f1a2b3c4d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("committee", sa.Column("frozen", sa.JSON(), nullable=True))
    op.add_column("decision", sa.Column("committee_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_decision_committee_id"), "decision", ["committee_id"])
    op.create_foreign_key(
        "decision_committee_id_fkey",
        "decision",
        "committee",
        ["committee_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("decision_committee_id_fkey", "decision", type_="foreignkey")
    op.drop_index(op.f("ix_decision_committee_id"), table_name="decision")
    op.drop_column("decision", "committee_id")
    op.drop_column("committee", "frozen")
