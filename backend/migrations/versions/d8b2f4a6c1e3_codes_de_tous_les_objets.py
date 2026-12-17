"""Codes de tous les objets cités (1.2.1)

Décision du propriétaire, 17/12 : à « dans la 1.2.1 ou au suivi ? », « 1.2.1 », puis « Tout en
1.2.1 » ; liste des préfixes : « Oui retiens cette liste », puis « DA » pour la demande
d'arbitrage. Migration qui **ajoute** un numéro et **numérote l'existant**, comme celle des codes
lisibles de la 0.8.4 (`a7c9e1b3d5f0`) : rien n'est supprimé ni transformé.

1. Colonne du numéro ajoutée **vide** sur `portfolio` (PF), `benefit` (B), `committee` (CO),
   `meeting` (SE), `arbitration_request` (DA), `sprint` (SP), `program_increment` (PI),
   `contract` (M), et `code_number` sur `purchase_order` (BC) et `invoice` (FA), dont `number`
   est déjà le numéro du fournisseur.
2. Remplissage, `row_number()` par organisation : date de création puis identifiant ; les
   portefeuilles (sans date de création) par exercice puis nom ; sprints et incréments par date
   de début. Compteurs (`tenant_counter`) initialisés au plus grand numéro de chaque type. Les
   lignes figées de la corbeille sont numérotées à la suite.
3. PostgreSQL : colonne non nulle, puis contrainte `UNIQUE (tenant_id, numéro)`. SQLite (poste de
   développement) : index unique seulement.
4. Tâches de story et sous-tâches (`work_item`, propriétaire, 17/12 : « code T- pour les tâches
   de story ») : numérotées **à la suite du compteur des tâches** de leur organisation (T-), qui
   avance d'autant ; un même compteur, donc aucun numéro en double avec le planning.

Le retour arrière retire colonnes, contraintes et compteurs de ces types : aucune donnée
d'origine perdue (les numéros, eux, le sont). Le compteur des tâches est gardé : les numéros
donnés aux tâches de story restent simplement sautés.

Revision ID: d8b2f4a6c1e3
Revises: c4e7a2d91b36
Create Date: 2026-12-17 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8b2f4a6c1e3"
down_revision: Union[str, Sequence[str], None] = "c4e7a2d91b36"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Table → (type de compteur, colonne du numéro, ordre de numérotation)
TABLES: dict[str, tuple[str, str, str]] = {
    "portfolio": ("portfolio", "number", "fiscal_year, name, id"),
    "benefit": ("benefit", "number", "created_at, id"),
    "committee": ("committee", "number", "created_at, id"),
    "meeting": ("meeting", "number", "created_at, id"),
    "arbitration_request": ("arbitration", "number", "created_at, id"),
    "sprint": ("sprint", "number", "start_date, id"),
    "program_increment": ("increment", "number", "start_date, id"),
    "contract": ("contract", "number", "created_at, id"),
    "purchase_order": ("purchase_order", "code_number", "created_at, id"),
    "invoice": ("invoice", "code_number", "created_at, id"),
}
#: Tables numérotées dans une suite qui existe déjà (compteur gardé à la descente)
SHARED: dict[str, tuple[str, str, str]] = {
    "work_item": ("task", "number", "created_at, id"),
}
ALL = {**TABLES, **SHARED}


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"

    # 1. Colonnes vides
    for table, (_kind, column, _order) in ALL.items():
        op.add_column(table, sa.Column(column, sa.Integer(), nullable=True))

    # 2. Numéros, par organisation, puis compteurs
    for table, (kind, column, order) in TABLES.items():
        op.execute(
            f'UPDATE "{table}" SET {column} = numbered.n FROM ('
            f"SELECT id, row_number() OVER (PARTITION BY tenant_id ORDER BY {order}) AS n"
            f' FROM "{table}") AS numbered WHERE "{table}".id = numbered.id'
        )
        op.execute(
            "INSERT INTO tenant_counter (tenant_id, kind, last)"
            f" SELECT tenant_id, '{kind}', max({column}) FROM \"{table}\""
            f" WHERE {column} IS NOT NULL GROUP BY tenant_id"
        )
    # À la suite d'un compteur existant : numéro = rang + dernier numéro donné, puis le compteur
    # monte au plus grand (ou se crée, pour une organisation sans tâche)
    for table, (kind, column, order) in SHARED.items():
        cols = ", ".join(f"w.{c.strip()}" for c in order.split(","))
        op.execute(
            f'UPDATE "{table}" SET {column} = numbered.n FROM ('
            f"SELECT w.id, row_number() OVER (PARTITION BY w.tenant_id ORDER BY {cols})"
            f' + COALESCE(c.last, 0) AS n FROM "{table}" w LEFT JOIN tenant_counter c'
            f" ON c.tenant_id = w.tenant_id AND c.kind = '{kind}') AS numbered"
            f' WHERE "{table}".id = numbered.id'
        )
        op.execute(
            f'UPDATE tenant_counter SET last = (SELECT max(w.{column}) FROM "{table}" w'
            " WHERE w.tenant_id = tenant_counter.tenant_id)"
            f" WHERE kind = '{kind}' AND EXISTS (SELECT 1 FROM \"{table}\" w"
            f" WHERE w.tenant_id = tenant_counter.tenant_id AND w.{column} > tenant_counter.last)"
        )
        op.execute(
            "INSERT INTO tenant_counter (tenant_id, kind, last)"
            f" SELECT tenant_id, '{kind}', max({column}) FROM \"{table}\""
            f" WHERE {column} IS NOT NULL AND tenant_id NOT IN"
            f" (SELECT tenant_id FROM tenant_counter WHERE kind = '{kind}') GROUP BY tenant_id"
        )
    _number_trash(bind)

    # 3. Non nul, puis unique
    for table, (_kind, column, _order) in ALL.items():
        name = f"uq_{table}_{column}"
        if postgres:
            op.alter_column(table, column, nullable=False)
            op.create_unique_constraint(name, table, ["tenant_id", column])
        else:
            op.create_index(name, table, ["tenant_id", column], unique=True)


def _number_trash(bind) -> None:
    """Lignes figées dans la corbeille (un projet supprimé emporte ses séances, sprints,
    bénéfices, commandes…) : numérotées à la suite du compteur de leur organisation, pour que leur
    restauration (insertion telle quelle, `projects/trash.py`) respecte la colonne non nulle."""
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
    kinds = {kind for kind, _column, _order in ALL.values()}
    last: dict[tuple, int] = {
        (row.tenant_id, row.kind): row.last
        for row in bind.execute(sa.select(counter)).all()
        if row.kind in kinds
    }
    touched: set[tuple] = set()
    for item in bind.execute(
        sa.select(trash.c.id, trash.c.tenant_id, trash.c.payload).order_by(trash.c.id)
    ).all():
        payload = item.payload or {}
        changed = False
        for table, rows in (payload.get("rows") or {}).items():
            if table not in ALL:
                continue
            kind, column, _order = ALL[table]
            for row in rows:
                if row.get(column) is None:
                    key = (item.tenant_id, kind)
                    last[key] = last.get(key, 0) + 1
                    row[column] = last[key]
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


def _unnumber_trash(bind) -> None:
    """Descente : la corbeille perd les numéros ajoutés, sans quoi la restauration d'un objet
    sous la version précédente insérerait une colonne qui n'existe plus (relecture de la 1.2.1).
    Commande et facture gardent leur `number`, le numéro du fournisseur."""
    trash = sa.table("trash_item", sa.column("id", sa.Uuid()), sa.column("payload", sa.JSON()))
    for item in bind.execute(sa.select(trash.c.id, trash.c.payload)).all():
        payload = item.payload or {}
        changed = False
        for table, rows in (payload.get("rows") or {}).items():
            if table not in ALL:
                continue
            column = ALL[table][1]
            for row in rows:
                if column in row:
                    del row[column]
                    changed = True
        if changed:
            bind.execute(trash.update().where(trash.c.id == item.id).values(payload=payload))


def downgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    _unnumber_trash(op.get_bind())
    for table, (_kind, column, _order) in ALL.items():
        name = f"uq_{table}_{column}"
        if postgres:
            op.drop_constraint(name, table, type_="unique")
        else:
            op.drop_index(name, table_name=table)
        op.drop_column(table, column)
    kinds = ", ".join(f"'{kind}'" for kind, _column, _order in TABLES.values())
    op.execute(f"DELETE FROM tenant_counter WHERE kind IN ({kinds})")
