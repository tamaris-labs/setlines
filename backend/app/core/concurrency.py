"""Concurrence (B-17, rc.26) : une écriture qui part d'un état ancien reçoit 409.

Projets, tâches et lignes de budget portent un numéro `version`, augmenté une fois par
transaction qui les modifie. L'écran renvoie la version qu'il affiche ; si elle n'est plus la
bonne, la route refuse (409) au lieu d'écraser la modification de quelqu'un d'autre. L'écran
recharge alors les données et garde la saisie de la personne, qui la renvoie en connaissance
de cause. Sans version envoyée (ancien écran, assistant, import), rien ne change.

Sur PostgreSQL, la version est relue sous verrou (`FOR UPDATE`) : deux écritures parties du
même état ne passent pas toutes les deux, la seconde attend la première puis reçoit 409.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session

from app.models import BudgetLine, Project, Task

VERSIONED = (Project, Task, BudgetLine)

#: Champs d'un projet tirés de son planning : leur recalcul ne change pas la version de la fiche
#: (sinon chaque glissement dans le Gantt rendrait la fiche « ancienne » pour qui la modifie)
DERIVED = {Project: {"start_date", "end_date", "progress"}}
#: Rang dans le portefeuille : renuméroté par l'arbitrage, il n'est pas saisi dans la fiche
IGNORED = {Project: {"rank"}}

RELOAD = " : l'écran est rechargé, votre saisie est gardée. Vérifiez-la puis renvoyez-la."
STALE = {
    Project: "Ce projet a été modifié par quelqu'un d'autre depuis que vous l'avez ouvert" + RELOAD,
    Task: "Cette tâche a été modifiée par quelqu'un d'autre depuis que vous l'avez ouverte"
    + RELOAD,
    BudgetLine: "Cette ligne de budget a été modifiée par quelqu'un d'autre entre-temps" + RELOAD,
}

_BUMPED = "setline.bumped"


def stale(obj) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT, STALE[type(obj)], headers={"X-Setline-Stale": "1"}
    )


def current_version(session: Session, obj) -> int:
    """Version enregistrée, relue sous verrou sur PostgreSQL (la ligne est tenue jusqu'à la fin
    de la requête)."""
    model = type(obj)
    stmt = select(model.version).where(model.id == obj.id)
    if session.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    value = session.scalar(stmt)
    return obj.version if value is None else value


def expect(session: Session, obj, seen: int | None) -> None:
    """Refuse (409) si l'écran a vu une autre version que celle enregistrée."""
    if seen is None:
        return
    if current_version(session, obj) != seen:
        raise stale(obj)


def expect_all(session: Session, pairs) -> None:
    """Plusieurs éléments (lot du Gantt) : verrous pris dans un ordre fixe, contre l'étreinte."""
    for obj, seen in sorted(pairs, key=lambda p: str(p[0].id)):
        expect(session, obj, seen)


def _changed(obj) -> bool:
    state = inspect(obj)
    skip = DERIVED.get(type(obj), set()) if getattr(obj, "has_plan", False) else set()
    for attr in state.mapper.column_attrs:
        if attr.key in skip or attr.key == "version" or attr.key in IGNORED.get(type(obj), ()):
            continue
        if state.attrs[attr.key].history.has_changes():
            return True
    return False


@event.listens_for(Session, "before_flush")
def _bump(session: Session, _context, _instances) -> None:
    """Une modification augmente la version, une seule fois par transaction et par élément."""
    bumped: set = session.info.setdefault(_BUMPED, set())
    for obj in session.dirty:
        if not isinstance(obj, VERSIONED):
            continue
        key = (type(obj).__name__, obj.id)
        if key in bumped or not _changed(obj):
            continue
        obj.version = (obj.version or 1) + 1
        bumped.add(key)


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_rollback")
def _reset(session: Session, *_args) -> None:
    session.info.pop(_BUMPED, None)


def if_match(if_match: Annotated[str | None, Header()] = None) -> int | None:
    """Version vue par l'écran, en-tête `If-Match` (« 3 », « "3" » ou « W/"3" ») ; absente :
    pas de contrôle."""
    if not if_match:
        return None
    value = if_match.strip().removeprefix("W/").strip('"')
    if not value.isdigit():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "En-tête If-Match illisible")
    return int(value)


#: Version vue par l'écran, à passer à `expect`
Seen = Annotated[int | None, Depends(if_match)]


def lock_ranking(session: Session, tenant_id) -> None:
    """Renumérotation du portefeuille : les projets de premier niveau sont tenus jusqu'à la fin
    de la requête, deux classements simultanés ne se mélangent pas (PostgreSQL)."""
    session.execute(
        select(Project.id)
        .where(Project.tenant_id == tenant_id, Project.parent_id.is_(None))
        .order_by(Project.id)
        .with_for_update()
    ).all()
