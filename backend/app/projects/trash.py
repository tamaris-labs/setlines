"""Corbeille du projet (lot CA, décision du 30 octobre : « Annuler » plutôt que confirmer).

Avant une suppression, on fige l'élément et tout ce que la base supprimerait avec lui (clés
étrangères en cascade), ainsi que les liens qu'elle viderait (clés « SET NULL »). La
suppression se fait ensuite comme avant. Restaurer réinsère les lignes telles quelles, mêmes
identifiants, puis rétablit les liens. Générique : toute table rattachée est couverte sans
code propre.

La réponse d'une suppression porte l'en-tête `X-Setline-Trash` (identifiant) : l'interface
propose « Annuler » à chaque suppression. La corbeille du projet garde 30 jours ; la lire et
restaurer demandent de pouvoir modifier le projet.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import Date, DateTime, Numeric, Table, Uuid, delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import Context, Ctx
from app.core.codes import TABLE_ATTRS, TABLE_KINDS, format_code, next_number
from app.core.db import Base
from app.models import TrashItem
from app.planning.schedule import sync_project
from app.projects.projects import log, project_for

router = APIRouter(prefix="/api", tags=["corbeille"])

KEEP_DAYS = 30
HEADER = "X-Setline-Trash"


def _table(name: str) -> Table:
    return Base.metadata.tables[name]


def _plain(value):
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if hasattr(value, "value") and not isinstance(value, str | int | float | bool):
        return value.value  # énumération
    return value


def _typed(table: Table, row: dict) -> dict:
    out = {}
    for key, value in row.items():
        column = table.c[key]
        if value is None:
            out[key] = None
        elif isinstance(column.type, Uuid):
            out[key] = uuid.UUID(value)
        elif isinstance(column.type, DateTime):
            out[key] = datetime.fromisoformat(value)
        elif isinstance(column.type, Date):
            out[key] = date.fromisoformat(value)
        elif isinstance(column.type, Numeric) and column.type.asdecimal:
            out[key] = Decimal(value) if isinstance(value, str) else value
        else:
            out[key] = value
    return out


def snapshot(session: Session, table_name: str, ids: list[uuid.UUID]) -> dict:
    """Les lignes à supprimer (racine et cascades) et les liens à rétablir."""
    rows: dict[str, list[dict]] = {}
    links: list[dict] = []
    order: list[str] = []
    seen: set[tuple[str, str]] = set()
    todo = [(table_name, list(ids))]
    while todo:
        name, keys = todo.pop()
        keys = [k for k in keys if (name, str(k)) not in seen]
        if not keys:
            continue
        table = _table(name)
        found = session.execute(select(table).where(table.c.id.in_(keys))).mappings().all()
        for r in found:
            seen.add((name, str(r["id"])))
            rows.setdefault(name, []).append({k: _plain(v) for k, v in r.items()})
        if name not in order:
            order.append(name)
        for other in Base.metadata.sorted_tables:
            for fk in other.foreign_keys:
                if fk.column.table.name != name or fk.column.name != "id":
                    continue
                col = fk.parent
                if "id" not in other.c:
                    continue
                hits = session.execute(select(other.c.id, col).where(col.in_(keys))).all()
                if fk.ondelete == "CASCADE" and hits:
                    todo.append((other.name, [h[0] for h in hits]))
                elif fk.ondelete == "SET NULL":
                    for rid, value in hits:
                        links.append(
                            {
                                "table": other.name,
                                "id": str(rid),
                                "column": col.name,
                                "value": str(value),
                            }
                        )
    # Parents avant enfants à la restauration
    ranking = {t.name: i for i, t in enumerate(Base.metadata.sorted_tables)}
    return {
        "order": sorted(order, key=lambda n: ranking[n]),
        "rows": rows,
        "links": links,
        "root": {"table": table_name, "ids": [str(i) for i in ids]},
    }


def put_in_trash(
    ctx: Context,
    project_id: uuid.UUID,
    table_name: str,
    ids: list[uuid.UUID],
    label: str,
    response: Response | None = None,
) -> TrashItem:
    """À appeler avant de supprimer : fige le contenu et prépare « Annuler »."""
    item = TrashItem(
        tenant_id=ctx.tenant.id,
        project_id=project_id,
        kind=table_name,
        label=label[:300],
        payload=snapshot(ctx.session, table_name, ids),
        deleted_by=ctx.user.name,
    )
    ctx.session.add(item)
    ctx.session.flush()
    if response is not None:
        response.headers[HEADER] = str(item.id)
        response.headers[HEADER + "-Label"] = quote(label[:120])
    return item


def restore(session: Session, item: TrashItem) -> None:
    payload = item.payload
    for name in payload["order"]:
        table = _table(name)
        rows = list(payload["rows"].get(name, []))
        # Une table qui se référence (tâche dans une phase, sous-tâche) : parents d'abord
        own = [fk.parent.name for fk in table.foreign_keys if fk.column.table is table]
        pending = {r["id"] for r in rows}
        while rows:
            ready = [r for r in rows if not any(r.get(c) in pending for c in own)]
            if not ready:
                ready = rows  # boucle impossible en pratique : on laisse la base trancher
            for row in ready:
                exists = session.execute(
                    select(table.c.id).where(table.c.id == uuid.UUID(row["id"]))
                ).first()
                if exists is None:
                    values = _typed(table, row)
                    # Élément mis à la corbeille avant son code lisible (0.8.4, 1.2.1) : numéro neuf
                    attr = TABLE_ATTRS.get(name, "number")
                    if attr in table.c and values.get(attr) is None and name in TABLE_KINDS:
                        values[attr] = next_number(session.connection(), item.tenant_id, name)
                    session.execute(insert(table).values(**values))
                pending.discard(row["id"])
            rows = [r for r in rows if r not in ready]
    for link in payload["links"]:
        table = _table(link["table"])
        session.execute(
            update(table)
            .where(table.c.id == uuid.UUID(link["id"]), table.c[link["column"]].is_(None))
            .values({link["column"]: uuid.UUID(link["value"])})
        )


def purge(session: Session, tenant_id: uuid.UUID) -> None:
    limit = datetime.now(UTC) - timedelta(days=KEEP_DAYS)
    session.execute(
        delete(TrashItem).where(TrashItem.tenant_id == tenant_id, TrashItem.created_at < limit)
    )


class TrashOut(BaseModel):
    id: uuid.UUID
    kind: str
    #: Code de l'élément supprimé (T-45, S-3…), lu dans la ligne figée (1.2.1)
    code: str | None = None
    label: str
    deleted_by: str
    created_at: datetime
    count: int


KIND_LABEL = {
    "task": "Planning",
    "story": "Story",
    "sprint": "Sprint",
    "epic": "Épic",
    "work_item": "Sous-tâche",
    "risk": "Risque",
}


def _code(t: TrashItem) -> str | None:
    """Code de la racine supprimée, d'après son numéro figé ; aucun pour plusieurs racines, ou
    une ligne figée avant les codes."""
    root = t.payload.get("root") or {}
    table, ids = root.get("table"), root.get("ids") or []
    if table not in TABLE_KINDS or len(ids) != 1:
        return None
    attr = TABLE_ATTRS.get(table, "number")
    row = next((r for r in t.payload["rows"].get(table, []) if r.get("id") == ids[0]), None)
    number = row.get(attr) if row else None
    return format_code(TABLE_KINDS[table], number) if isinstance(number, int) else None


def _out(t: TrashItem) -> TrashOut:
    return TrashOut(
        id=t.id,
        kind=KIND_LABEL.get(t.kind, t.kind),
        code=_code(t),
        label=t.label,
        deleted_by=t.deleted_by,
        created_at=t.created_at,
        count=sum(len(r) for r in t.payload["rows"].values()),
    )


@router.get("/projects/{project_id}/trash", response_model=list[TrashOut])
def list_trash(project_id: uuid.UUID, ctx: Ctx):
    project, _ = project_for(ctx, project_id, "edit")
    purge(ctx.session, ctx.tenant.id)
    ctx.session.commit()
    rows = ctx.session.scalars(
        select(TrashItem)
        .where(TrashItem.tenant_id == ctx.tenant.id, TrashItem.project_id == project.id)
        .order_by(TrashItem.created_at.desc())
    )
    return [_out(t) for t in rows]


@router.post("/trash/{trash_id}/restore", response_model=TrashOut)
def restore_item(trash_id: uuid.UUID, ctx: Ctx):
    t = ctx.session.get(TrashItem, trash_id)
    if t is None or t.tenant_id != ctx.tenant.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable dans la corbeille")
    project, _ = project_for(ctx, t.project_id, "edit")
    out = _out(t)
    try:
        with ctx.session.begin_nested():
            restore(ctx.session, t)
    except IntegrityError as e:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Restauration impossible : l'élément dont il dépendait a été supprimé depuis. "
            "Restaurez-le d'abord.",
        ) from e
    ctx.session.delete(t)
    # L'avancement et les dates du projet suivent son planning restauré (0.2.1, C7)
    ctx.session.flush()
    ctx.session.expire(project)
    sync_project(project)
    log(ctx, project, "update", f"Restauré : {t.label}")
    ctx.session.commit()
    ctx.session.expire_all()
    return out
