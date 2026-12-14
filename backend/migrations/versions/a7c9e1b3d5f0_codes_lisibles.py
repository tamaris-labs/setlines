"""Codes lisibles des objets (0.8.4, `docs/plan-0.8.4.md` § 3)

Migration **transformante, acceptée par le propriétaire** le 05/12 (« Oui fait chiffrer puis
classer dans une version », puis « A ») : les objets existants reçoivent un numéro, par
organisation et par type, dans l'ordre de leur création.

1. Table `tenant_counter(tenant_id, kind, last)`, sous RLS, supprimée avec l'organisation.
2. Colonne `number` ajoutée **vide** sur `project`, `task`, `story`, `epic`, `feature`, `risk`,
   `cross_risk`, `decision`, `action` ; `created_at` sur `project` et `task`, qui n'en avaient pas
   (« A », 06/12).
3. Remplissage, `row_number()` par organisation :
   - stories, epics, features, décisions, actions : `created_at`, puis `id` ;
   - risques de projet et transverses ensemble (une seule suite R-, « A », 06/12) : `created_at`,
     puis `id` ;
   - projets (sans date de création, « A », 06/12) : date de lancement, puis de début, puis nom ;
   - tâches, phases et jalons (une seule suite T-) : dans l'ordre de leur projet, puis du
     planning (`sort_order`, début).
   Compteurs initialisés au plus grand numéro de chaque type, demandes comprises. Les lignes
   figées de la corbeille (`trash_item.payload`) sont numérotées à la suite : leur restauration
   réinsère la ligne telle quelle.
4. PostgreSQL : `number` et `created_at` passent en NOT NULL, puis contrainte
   `UNIQUE (tenant_id, number)`, construite après le remplissage. SQLite (poste de
   développement) : index unique seulement, sans reconstruire `project` ni `task` (tables très
   référencées, clés étrangères actives : une reconstruction pourrait effacer des lignes filles).

Les demandes gardent leur numéro (`request.number`, depuis la 0.1). Le retour arrière retire
colonnes, contraintes et table : aucune donnée d'origine perdue (les numéros, eux, le sont).

Revision ID: a7c9e1b3d5f0
Revises: e6a8c0d2f4b5
Create Date: 2026-12-06 08:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.core import rls

# revision identifiers, used by Alembic.
revision: str = "a7c9e1b3d5f0"
down_revision: Union[str, Sequence[str], None] = "e6a8c0d2f4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Table → type de compteur (`app/core/codes.py`, PREFIXES)
TABLES = {
    "project": "project",
    "task": "task",
    "story": "story",
    "epic": "epic",
    "feature": "feature",
    "risk": "risk",
    "cross_risk": "risk",
    "decision": "decision",
    "action": "action",
}
#: Ordre des tables dont la date de création suffit
BY_CREATION = ("story", "epic", "feature", "decision", "action")


def _number_from(select_sql: str, tables: tuple[str, ...]) -> None:
    """`select_sql` rend (id, n) ; chaque table de `tables` prend le `n` de ses lignes."""
    for table in tables:
        op.execute(
            f'UPDATE "{table}" SET number = numbered.n FROM ({select_sql}) AS numbered '
            f'WHERE "{table}".id = numbered.id'
        )


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"

    # 1. Compteurs
    op.create_table(
        "tenant_counter",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("last", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tenant_id", "kind"),
    )
    rls.protect(op, "tenant_counter")

    # 2. Colonnes vides
    for table in TABLES:
        op.add_column(table, sa.Column("number", sa.Integer(), nullable=True))
    for table in ("project", "task"):
        op.add_column(
            table,
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=True,
            ),
        )
    # Un projet créé par l'écran a sa ligne « create » au journal : c'est sa vraie date
    op.execute(
        "UPDATE project SET created_at = first_log.at FROM ("
        " SELECT project_id, min(created_at) AS at FROM activity_log"
        " WHERE action = 'create' AND project_id IS NOT NULL GROUP BY project_id"
        ") AS first_log WHERE project.id = first_log.project_id"
    )

    # 3. Numéros, par organisation
    for table in BY_CREATION:
        _number_from(
            f"SELECT id, row_number() OVER (PARTITION BY tenant_id ORDER BY created_at, id) AS n"
            f' FROM "{table}"',
            (table,),
        )
    _number_from(
        "SELECT id, row_number() OVER (PARTITION BY tenant_id ORDER BY created_at, id) AS n"
        " FROM (SELECT id, tenant_id, created_at FROM risk"
        " UNION ALL SELECT id, tenant_id, created_at FROM cross_risk) AS all_risks",
        ("risk", "cross_risk"),
    )
    _number_from(
        "SELECT id, row_number() OVER (PARTITION BY tenant_id"
        " ORDER BY launched_at ASC NULLS LAST, start_date ASC NULLS LAST, name, id) AS n"
        " FROM project",
        ("project",),
    )
    _number_from(
        "SELECT task.id AS id, row_number() OVER (PARTITION BY task.tenant_id"
        " ORDER BY project.number, task.sort_order, task.start_date, task.id) AS n"
        " FROM task JOIN project ON project.id = task.project_id",
        ("task",),
    )

    # Compteurs : le plus grand numéro de chaque type, demandes comprises
    kinds: dict[str, list[str]] = {}
    for table, kind in {**TABLES, "request": "request"}.items():
        kinds.setdefault(kind, []).append(table)
    for kind, tables in kinds.items():
        union = " UNION ALL ".join(f'SELECT tenant_id, number FROM "{t}"' for t in tables)
        op.execute(
            "INSERT INTO tenant_counter (tenant_id, kind, last)"
            f" SELECT tenant_id, '{kind}', max(number) FROM ({union}) AS numbers"
            " WHERE number IS NOT NULL GROUP BY tenant_id"
        )

    _number_trash(bind)

    # 4. Non nul, puis unique
    if postgres:
        for table in TABLES:
            op.alter_column(table, "number", nullable=False)
            op.create_unique_constraint(f"uq_{table}_number", table, ["tenant_id", "number"])
        for table in ("project", "task"):
            op.alter_column(table, "created_at", nullable=False, server_default=None)
    else:
        for table in TABLES:
            op.create_index(f"uq_{table}_number", table, ["tenant_id", "number"], unique=True)


def _number_trash(bind) -> None:
    """Lignes figées dans la corbeille, mises à la corbeille avant cette migration : numérotées à
    la suite du compteur de leur organisation, pour que leur restauration (insertion telle
    quelle, `projects/trash.py`) respecte la colonne non nulle."""
    trash = sa.table(
        "trash_item",
        sa.column("id", sa.Uuid()),
        sa.column("tenant_id", sa.Uuid()),
        sa.column("payload", sa.JSON()),
    )
    counter = sa.table(
        "tenant_counter",
        sa.column("tenant_id", sa.Uuid()),
        sa.column("kind", sa.String()),
        sa.column("last", sa.Integer()),
    )
    last: dict[tuple, int] = {
        (row.tenant_id, row.kind): row.last for row in bind.execute(sa.select(counter))
    }
    touched: set[tuple] = set()
    for item in bind.execute(
        sa.select(trash.c.id, trash.c.tenant_id, trash.c.payload).order_by(trash.c.id)
    ).all():
        payload = item.payload or {}
        changed = False
        for table, rows in (payload.get("rows") or {}).items():
            kind = TABLES.get(table)
            if kind is None:
                continue
            for row in rows:
                if row.get("number") is None:
                    key = (item.tenant_id, kind)
                    last[key] = last.get(key, 0) + 1
                    row["number"] = last[key]
                    touched.add(key)
                    changed = True
        if changed:
            bind.execute(trash.update().where(trash.c.id == item.id).values(payload=payload))
    for tenant_id, kind in sorted(touched, key=lambda k: (str(k[0]), k[1])):
        exists = bind.execute(
            sa.select(counter.c.last).where(
                counter.c.tenant_id == tenant_id, counter.c.kind == kind
            )
        ).first()
        if exists is None:
            bind.execute(
                counter.insert().values(
                    tenant_id=tenant_id, kind=kind, last=last[(tenant_id, kind)]
                )
            )
        else:
            bind.execute(
                counter.update()
                .where(counter.c.tenant_id == tenant_id, counter.c.kind == kind)
                .values(last=last[(tenant_id, kind)])
            )


def downgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    for table in TABLES:
        if postgres:
            op.drop_constraint(f"uq_{table}_number", table, type_="unique")
        else:
            op.drop_index(f"uq_{table}_number", table_name=table)
    for table in ("project", "task"):
        op.drop_column(table, "created_at")
    for table in TABLES:
        op.drop_column(table, "number")
    op.drop_table("tenant_counter")
