"""Affectation en pourcentage et calendrier par personne (0.4.2, lot 1)

Plan `docs/plan-0.4.2.md` § 4, décisions du propriétaire du 26/11.

Ajouts :
- table `task_assignment` (tâche, personne, pourcentage), protégée par la RLS ;
- `membership.work_pct`, `membership.work_days` : quotité et jours travaillés de la personne,
  facultatifs (vides : comme avant) ;
- `tenant.load_alert_pct` : seuil d'alerte de surcharge, 100 % par défaut.

Reprise, sans rien supprimer ni modifier : chaque tâche qui a une personne (`task.assignee_id`)
reçoit une affectation à 100 % pour elle. `assignee_id` reste le responsable de la tâche.

Le retour arrière retire la table et les trois colonnes (les affectations multiples et les
calendriers saisis sont perdus ; `assignee_id` n'a pas bougé).

Revision ID: e4b6d8f0a2c3
Revises: d2f4a6c8e0b1
Create Date: 2026-11-26 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "e4b6d8f0a2c3"
down_revision: Union[str, Sequence[str], None] = "d2f4a6c8e0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Une affectation à 100 % par tâche qui a une personne, dans l'organisation de la tâche
COPY = """
INSERT INTO task_assignment (id, tenant_id, task_id, user_id, allocation_pct, created_at)
SELECT {uuid}, t.tenant_id, t.id, t.assignee_id, 100, {now}
FROM task t
WHERE t.assignee_id IS NOT NULL
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "task_assignment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("allocation_pct", sa.Integer(), server_default="100", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "user_id"),
    )
    op.create_index(
        op.f("ix_task_assignment_task_id"), "task_assignment", ["task_id"], unique=False
    )
    op.create_index(
        op.f("ix_task_assignment_tenant_id"), "task_assignment", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_task_assignment_user_id"), "task_assignment", ["user_id"], unique=False
    )
    rls.protect(op, "task_assignment")

    op.add_column("membership", sa.Column("work_pct", sa.Integer(), nullable=True))
    op.add_column("membership", sa.Column("work_days", sa.String(length=7), nullable=True))
    op.add_column(
        "tenant",
        sa.Column("load_alert_pct", sa.Integer(), server_default="100", nullable=False),
    )

    postgres = op.get_bind().dialect.name == "postgresql"
    op.execute(
        COPY.format(
            uuid="gen_random_uuid()" if postgres else "lower(hex(randomblob(16)))",
            now="now()" if postgres else "CURRENT_TIMESTAMP",
        )
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenant", "load_alert_pct")
    op.drop_column("membership", "work_days")
    op.drop_column("membership", "work_pct")
    op.drop_index(op.f("ix_task_assignment_user_id"), table_name="task_assignment")
    op.drop_index(op.f("ix_task_assignment_tenant_id"), table_name="task_assignment")
    op.drop_index(op.f("ix_task_assignment_task_id"), table_name="task_assignment")
    op.drop_table("task_assignment")
