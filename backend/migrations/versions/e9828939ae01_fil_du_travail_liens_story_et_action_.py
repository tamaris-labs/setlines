"""fil du travail : liens story et action vers tache

Décisions du 29 octobre : une story peut désigner la tâche du planning qu'elle fait avancer
(lien déclaré, sans calcul) ; une action RIDA garde la tâche créée à partir d'elle.

Revision ID: e9828939ae01
Revises: 912e2492b3cc
Create Date: 2026-10-29 18:10:29.812971

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e9828939ae01"
down_revision: Union[str, Sequence[str], None] = "912e2492b3cc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("action", sa.Column("task_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_action_task_id"), "action", ["task_id"], unique=False)
    op.create_foreign_key(
        "action_task_id_fkey", "action", "task", ["task_id"], ["id"], ondelete="SET NULL"
    )
    op.add_column("story", sa.Column("task_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_story_task_id"), "story", ["task_id"], unique=False)
    op.create_foreign_key(
        "story_task_id_fkey", "story", "task", ["task_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("story_task_id_fkey", "story", type_="foreignkey")
    op.drop_index(op.f("ix_story_task_id"), table_name="story")
    op.drop_column("story", "task_id")
    op.drop_constraint("action_task_id_fkey", "action", type_="foreignkey")
    op.drop_index(op.f("ix_action_task_id"), table_name="action")
    op.drop_column("action", "task_id")
