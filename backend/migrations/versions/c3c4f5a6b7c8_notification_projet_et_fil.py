"""notification : projet concerné et fil d'échanges où répondre

Lot DI (rc.10, « À traiter » : répondre sans quitter la liste, regrouper par projet ;
docs/etudes/mobile.md, P3.1). Trois colonnes nullables ajoutées à `notification`, aucune table
neuve (le cloisonnement RLS de `notification` reste celui d'origine).

Purement additive : les notifications existantes ne sont pas reprises, elles restent sans
référence (rangées dans « Général », sans « Répondre »).

Revision ID: c3c4f5a6b7c8
Revises: b7e4c1a9d2f3
Create Date: 2026-10-31 14:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3c4f5a6b7c8"
down_revision: Union[str, Sequence[str], None] = "b7e4c1a9d2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("notification", schema=None) as batch:
        batch.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("thread_type", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("thread_id", sa.Uuid(), nullable=True))
        batch.create_index(batch.f("ix_notification_project_id"), ["project_id"], unique=False)
        batch.create_foreign_key(
            "fk_notification_project_id_project",
            "project",
            ["project_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("notification", schema=None) as batch:
        batch.drop_constraint("fk_notification_project_id_project", type_="foreignkey")
        batch.drop_index(batch.f("ix_notification_project_id"))
        batch.drop_column("thread_id")
        batch.drop_column("thread_type")
        batch.drop_column("project_id")
