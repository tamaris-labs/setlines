"""Compétences, temps validés, import des absences et vues (0.4.3, lot 1)

Plan `docs/plan-0.4.3.md` § 4, décisions et ajouts du propriétaire du 27/11.

Ajouts seuls, aucune donnée transformée ni supprimée :
- table `skill` (liste de l'organisation, domaine facultatif) et `person_skill` (compétence
  d'une personne, niveau facultatif), protégées par la RLS ; `task.skill_id`, compétence
  demandée par une tâche ;
- table `timesheet_week` (état de la semaine d'une personne sur un projet : envoyée, validée,
  renvoyée), protégée par la RLS ; `project.time_validation`, coupé par défaut ;
- `absence.external_id` et `absence.source` (import CSV ou iCal, Pro) ;
- table `saved_view` (vues de la grille des projets), protégée par la RLS ;
- `membership.notify_timesheet` (rappel du lundi, actif par défaut) ;
- `tenant.shown_modules` (modules coupés par défaut hors Portefeuille que l'administration a
  montrés ; vide : la taille décide).
- `tenant.absence_feed_url_enc` (chiffrée), `absence_feed_read_at`, `absence_feed_status` : flux iCal des absences
  relu chaque nuit (adresse, date et état de la dernière lecture).

Le retour arrière retire tables et colonnes (compétences, états de semaine, vues et identifiants
d'import sont perdus ; les temps et les absences eux-mêmes restent).

Revision ID: f7c9e1a3b5d7
Revises: e4b6d8f0a2c3
Create Date: 2026-11-27 20:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "f7c9e1a3b5d7"
down_revision: Union[str, Sequence[str], None] = "e4b6d8f0a2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tenant() -> sa.Column:
    return sa.Column("tenant_id", sa.Uuid(), nullable=False)


def _tenant_fk() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE")


def _index(table: str, *columns: str) -> None:
    for column in columns:
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column], unique=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "skill",
        sa.Column("id", sa.Uuid(), nullable=False),
        _tenant(),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("domain", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _tenant_fk(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "name"),
    )
    _index("skill", "tenant_id")
    rls.protect(op, "skill")

    op.create_table(
        "person_skill",
        sa.Column("id", sa.Uuid(), nullable=False),
        _tenant(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("skill_id", sa.Uuid(), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=True),
        sa.ForeignKeyConstraint(["skill_id"], ["skill.id"], ondelete="CASCADE"),
        _tenant_fk(),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "skill_id"),
    )
    _index("person_skill", "skill_id", "tenant_id", "user_id")
    rls.protect(op, "person_skill")

    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("skill_id", sa.Uuid(), nullable=True))
        batch_op.create_index(batch_op.f("ix_task_skill_id"), ["skill_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_task_skill_id_skill", "skill", ["skill_id"], ["id"], ondelete="SET NULL"
        )

    op.create_table(
        "timesheet_week",
        sa.Column("id", sa.Uuid(), nullable=False),
        _tenant(),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("person_name", sa.String(length=120), nullable=False),
        sa.Column("week", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.String(length=120), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        _tenant_fk(),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "user_id", "week"),
    )
    _index("timesheet_week", "project_id", "tenant_id", "user_id", "week")
    rls.protect(op, "timesheet_week")
    op.add_column(
        "project",
        sa.Column("time_validation", sa.Boolean(), server_default=sa.false(), nullable=False),
    )

    op.add_column("absence", sa.Column("external_id", sa.String(length=200), nullable=True))
    op.add_column("absence", sa.Column("source", sa.String(length=10), nullable=True))
    op.create_index(op.f("ix_absence_external_id"), "absence", ["external_id"], unique=False)

    op.create_table(
        "saved_view",
        sa.Column("id", sa.Uuid(), nullable=False),
        _tenant(),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("shared", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("screen", sa.String(length=20), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["app_user.id"], ondelete="CASCADE"),
        _tenant_fk(),
        sa.PrimaryKeyConstraint("id"),
    )
    _index("saved_view", "owner_id", "tenant_id")
    rls.protect(op, "saved_view")

    op.add_column(
        "membership",
        sa.Column("notify_timesheet", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("tenant", sa.Column("shown_modules", sa.JSON(), nullable=True))
    op.add_column("tenant", sa.Column("absence_feed_url_enc", sa.Text(), nullable=True))
    op.add_column(
        "tenant",
        sa.Column("absence_feed_read_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("tenant", sa.Column("absence_feed_status", sa.String(length=200), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenant", "absence_feed_status")
    op.drop_column("tenant", "absence_feed_read_at")
    op.drop_column("tenant", "absence_feed_url_enc")
    op.drop_column("tenant", "shown_modules")
    op.drop_column("membership", "notify_timesheet")
    op.drop_table("saved_view")
    op.drop_index(op.f("ix_absence_external_id"), table_name="absence")
    op.drop_column("absence", "source")
    op.drop_column("absence", "external_id")
    op.drop_column("project", "time_validation")
    op.drop_table("timesheet_week")
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_constraint("fk_task_skill_id_skill", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_task_skill_id"))
        batch_op.drop_column("skill_id")
    op.drop_table("person_skill")
    op.drop_table("skill")
