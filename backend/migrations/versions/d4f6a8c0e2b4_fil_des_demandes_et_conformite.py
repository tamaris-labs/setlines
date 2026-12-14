"""fil des demandes et conformité

0.5.3 (plan § 5) :
- trois tables nouvelles de conformité (`compliance_template`, `compliance_item`,
  `project_compliance`), protégées par RLS ;
- trois colonnes nouvelles sans donnée transformée : `tenant.nis2_status`,
  `membership.compliance_referent`, `project_type.digital` ;
- instances de décision (décision du 29/11) : table `governing_body` (un nom par instance, sans
  donnée personnelle), protégée par RLS ; `committee.body_id`, `arbitration_request.body_id` et
  `tenant.bodies_enabled` (faux), sans donnée transformée ;
- **reprise du fil des demandes (transforme des données)** : chaque `request_event` sans statut
  et avec un commentaire (hors « Projet créé : … », qui reste un événement) devient un message du
  fil (`comment`, même identifiant, auteur, personne et date ; texte brut échappé et mis en
  paragraphes), après copie dans la table de trace `request_event_moved` ; l'événement est retiré.
  Descente : les événements sont rendus depuis la trace, les seuls messages repris retirés (une
  modification faite à l'un d'eux après la montée est perdue, décision du 29/11, question 7).

À ne jouer sur une base partagée qu'avec l'accord du propriétaire (plan § 5).

Revision ID: d4f6a8c0e2b4
Revises: c3e5a7b9d1f2
Create Date: 2026-11-29 18:00:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core import rls


# revision identifiers, used by Alembic.
revision: str = "d4f6a8c0e2b4"
down_revision: Union[str, Sequence[str], None] = "c3e5a7b9d1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Événements sans statut qui restent des événements (création du projet, lot 1 du plan)
KEPT = "Projet créé : %"
STATUSES = ("submitted", "review", "arbitration", "accepted", "rejected", "on_hold", "withdrawn")


def _html(text: str) -> str:
    """Copie figée de `core.richtext.text_to_html` : une migration ne suit pas le code."""
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    blocks = [b.strip("\n") for b in text.replace("\r\n", "\n").strip().split("\n\n")]
    return "".join("<p>" + "<br>".join(esc(x) for x in b.split("\n")) + "</p>" for b in blocks if b)


def _bypass(conn) -> None:
    # `comment` et `request` sont sous RLS forcée : la reprise lit et écrit toutes les
    # organisations, le temps de la transaction seulement
    if conn.dialect.name == "postgresql":
        conn.execute(sa.text("select set_config('setline.bypass', 'on', true)"))


def move_up(conn) -> int:
    """Reprend les anciens commentaires d'instruction dans le fil ; rend le nombre repris."""
    _bypass(conn)
    rows = conn.execute(
        sa.text(
            "select e.id, e.request_id, e.created_at, e.author, e.user_id, e.comment, "
            "r.tenant_id from request_event e join request r on r.id = e.request_id "
            "where e.status is null and e.comment is not null and e.comment not like :kept"
        ),
        {"kept": KEPT},
    ).all()
    if not rows:
        return 0
    trace = sa.table(
        "request_event_moved",
        *(sa.column(c) for c in ("id", "request_id", "created_at", "author", "user_id")),
        sa.column("status"),
        sa.column("comment"),
    )
    conn.execute(
        trace.insert(),
        [
            {
                "id": r.id, "request_id": r.request_id, "created_at": r.created_at,
                "author": r.author, "user_id": r.user_id, "status": None, "comment": r.comment,
            }
            for r in rows
        ],
    )  # fmt: skip
    comment = sa.table(
        "comment",
        *(
            sa.column(c)
            for c in ("id", "tenant_id", "project_id", "target_type", "target_id", "user_id")
        ),
        sa.column("author"),
        sa.column("body"),
        sa.column("mentions", sa.JSON),
        sa.column("created_at"),
    )
    conn.execute(
        comment.insert(),
        [
            {
                "id": r.id, "tenant_id": r.tenant_id, "project_id": None,
                "target_type": "request", "target_id": r.request_id, "user_id": r.user_id,
                "author": r.author or "—", "body": _html(r.comment), "mentions": [],
                "created_at": r.created_at,
            }
            for r in rows
        ],
    )  # fmt: skip
    conn.execute(
        sa.text("delete from request_event where id in (select id from request_event_moved)")
    )
    return len(rows)


def move_down(conn) -> int:
    """Rend les événements depuis la trace et retire les seuls messages repris."""
    _bypass(conn)
    count = conn.execute(sa.text("select count(*) from request_event_moved")).scalar_one()
    conn.execute(
        sa.text(
            "insert into request_event (id, request_id, created_at, author, user_id, status, "
            "comment) select id, request_id, created_at, author, user_id, status, comment "
            "from request_event_moved"
        )
    )
    conn.execute(
        sa.text(
            "delete from comment where target_type = 'request' "
            "and id in (select id from request_event_moved)"
        )
    )
    conn.execute(sa.text("delete from request_event_moved"))
    return count


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "tenant",
        sa.Column("nis2_status", sa.String(length=20), server_default="unknown", nullable=False),
    )
    op.add_column(
        "membership",
        sa.Column("compliance_referent", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "project_type",
        sa.Column("digital", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "compliance_template",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("standard", sa.String(length=40), nullable=True),
        sa.Column("gate", sa.String(length=10), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("scope", sa.String(length=10), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_compliance_template_tenant_id"), "compliance_template", ["tenant_id"])
    rls.protect(op, "compliance_template")
    op.create_table(
        "compliance_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("help", sa.Text(), nullable=True),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("needs_document", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["compliance_template.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_compliance_item_template_id"), "compliance_item", ["template_id"])
    op.create_index(op.f("ix_compliance_item_tenant_id"), "compliance_item", ["tenant_id"])
    rls.protect(op, "compliance_item")
    op.create_table(
        "project_compliance",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("template_name", sa.String(length=160), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("attachment_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attachment_id"], ["attachment.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["item_id"], ["compliance_item.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "item_id"),
    )
    op.create_index(op.f("ix_project_compliance_project_id"), "project_compliance", ["project_id"])
    op.create_index(op.f("ix_project_compliance_tenant_id"), "project_compliance", ["tenant_id"])
    rls.protect(op, "project_compliance")
    op.create_table(
        "request_event_moved",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author", sa.String(length=120), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(*STATUSES, name="requeststatus", native_enum=False, length=20),
            nullable=True,
        ),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["request_id"], ["request.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_request_event_moved_request_id"), "request_event_moved", ["request_id"]
    )
    op.create_table(
        "governing_body",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_governing_body_tenant_id"), "governing_body", ["tenant_id"])
    rls.protect(op, "governing_body")
    op.add_column(
        "tenant",
        sa.Column("bodies_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    for table in ("committee", "arbitration_request"):
        op.add_column(table, sa.Column("body_id", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_body_id", table, "governing_body", ["body_id"], ["id"], ondelete="SET NULL"
        )
    op.create_index(op.f("ix_arbitration_request_body_id"), "arbitration_request", ["body_id"])
    move_up(op.get_bind())


def downgrade() -> None:
    """Downgrade schema."""
    move_down(op.get_bind())
    op.drop_index(op.f("ix_arbitration_request_body_id"), table_name="arbitration_request")
    for table in ("committee", "arbitration_request"):
        op.drop_constraint(f"fk_{table}_body_id", table, type_="foreignkey")
        op.drop_column(table, "body_id")
    op.drop_column("tenant", "bodies_enabled")
    op.drop_index(op.f("ix_governing_body_tenant_id"), table_name="governing_body")
    op.drop_table("governing_body")
    op.drop_index(op.f("ix_request_event_moved_request_id"), table_name="request_event_moved")
    op.drop_table("request_event_moved")
    op.drop_index(op.f("ix_project_compliance_tenant_id"), table_name="project_compliance")
    op.drop_index(op.f("ix_project_compliance_project_id"), table_name="project_compliance")
    op.drop_table("project_compliance")
    op.drop_index(op.f("ix_compliance_item_tenant_id"), table_name="compliance_item")
    op.drop_index(op.f("ix_compliance_item_template_id"), table_name="compliance_item")
    op.drop_table("compliance_item")
    op.drop_index(op.f("ix_compliance_template_tenant_id"), table_name="compliance_template")
    op.drop_table("compliance_template")
    op.drop_column("project_type", "digital")
    op.drop_column("membership", "compliance_referent")
    op.drop_column("tenant", "nis2_status")
