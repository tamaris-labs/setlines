"""Matrice de priorisation du portefeuille (lot EB, rc.12) : valeur × effort, valeur × risque.

On ne crée aucune donnée : chaque axe vient d'une source existante.

- **Valeur** : le score de la notation des demandes (Lineup, `lineup.score_of`, sur 100). Un
  projet prend le score de sa demande d'origine (la meilleure s'il en a plusieurs) ; sans
  demande notée, il est « valeur non notée », listé à part et jamais placé au hasard.
- **Effort** : le reste à faire en jours-homme d'un projet (`indicators._efforts`, tâches
  suivies en détail ou profil de charge) ; pour une demande, son estimation (jours par mois ×
  mois). Zéro ou rien : « effort non estimé ».
- **Risque** : la pire criticité des risques ouverts du projet (1 à 16, `risk_matrix`) ; aucun
  risque ouvert compte pour zéro. Une demande n'a pas encore de registre : « risque non évalué ».
- **Budget prévu** : affiché à titre d'information, seulement à qui voit les montants.

Le classement en quadrants se fait dans le navigateur (module pur
`frontend/src/lib/priorities.ts`), sur les valeurs données ici, déjà filtrées par les droits :

- un projet invisible n'apparaît pas ; un projet confidentiel vu d'en haut est **compté**
  (`masked`), jamais nommé ni placé ;
- une demande n'apparaît que pour qui la voit dans Lineup (`lineup.can_see`) : son demandeur, son
  instructeur, la direction ; seules les demandes notées, pas encore décidées ni devenues projet ;
- réservé aux membres de l'organisation (ni invités ni prestataires).
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import lazyload, selectinload

from app.core.auth import Ctx
from app.core.described import WeatherName
from app.core.switches import module_off
from app.models import Project, ProjectStatus, Request, RequestStatus
from app.portfolio.indicators import _efforts, _profiles
from app.portfolio.load import load_facts
from app.requests.lineup import DECIDED, _criteria, can_see, score_of
from app.risks.risk_matrix import worst

router = APIRouter(prefix="/api/portfolio", tags=["portefeuille"])

#: Statuts de projet qu'on priorise encore : en cours ou suspendu (pas terminé, pas arrêté)
OPEN = {ProjectStatus.active, ProjectStatus.suspended}
#: Demandes closes : refusées ou retirées (une demande acceptée, pas encore projet, reste)
CLOSED = DECIDED - {RequestStatus.accepted}


class PriorityItem(BaseModel):
    kind: Literal["project", "request"]
    id: uuid.UUID
    name: str
    #: Numéro de la demande (D-12) ; vide pour un projet
    number: int | None = None
    #: Score de valeur sur 100 ; vide : valeur non notée
    value: int | None
    #: Effort restant (projet) ou estimé (demande), en jours-homme ; vide : non estimé
    effort: float | None
    #: Pire criticité ouverte (0 : aucun risque ouvert) ; vide : non évalué ou non visible
    risk: int | None
    #: Budget prévu (projet) ou estimé (demande) ; vide si l'on ne voit pas les montants
    budget: float | None
    weather: WeatherName | None = None
    status: str


class PrioritiesOut(BaseModel):
    items: list[PriorityItem]
    #: Projets confidentiels du périmètre, comptés sans être nommés ni placés
    masked: int


def best_value(values: list[int | None]) -> int | None:
    """Valeur d'un projet : le meilleur score de ses demandes d'origine notées (pur)."""
    scored = [v for v in values if v is not None]
    return max(scored) if scored else None


def request_effort(days_per_month: float | None, months: int | None) -> float | None:
    """Effort estimé d'une demande, en jours-homme (pur) ; vide s'il manque un terme."""
    if not days_per_month or not months:
        return None
    return round(days_per_month * months, 1)


@router.get("/priorities", response_model=PrioritiesOut)
def priorities(ctx: Ctx) -> PrioritiesOut:
    ctx.require_member()
    session, today = ctx.session, ctx.today
    criteria = _criteria(ctx)
    # Notation coupée (0.5.3, lot 4) : mêmes lignes, sans leur note
    hide = module_off(ctx.tenant, "scoring")
    # Notes, tâches, risques et profils de charge lus d'avance (0.2.2) : avant, deux à quatre
    # requêtes par projet et une par demande
    requests = list(
        session.scalars(
            select(Request)
            .where(Request.tenant_id == ctx.tenant.id)
            .options(selectinload(Request.scores))
        )
    )
    origins: dict[uuid.UUID, list[int | None]] = {}
    for r in requests:
        if r.project_id is not None:
            score, _ = score_of({s.criterion_id: s.value for s in r.scores}, criteria)
            origins.setdefault(r.project_id, []).append(None if hide else score)

    projects = list(
        session.scalars(
            select(Project)
            .where(Project.tenant_id == ctx.tenant.id)
            .options(
                lazyload(Project.tasks),  # la charge vient de `load_facts` (#383)
                selectinload(Project.risks),
                lazyload(Project.dependencies),
                lazyload(Project.children),
                lazyload(Project.themes),
            )
        )
    )
    parents = {p.parent_id for p in projects if p.parent_id}
    profiles = _profiles(session, ctx.tenant.id)
    facts = load_facts(session, ctx.tenant.id)
    items: list[PriorityItem] = []
    masked = 0
    for p in projects:
        if p.id in parents or p.status not in OPEN:
            continue
        access = ctx.access(p.id)
        if access.masked:
            masked += 1
            continue
        if not access.can_read or access.vendor_view:
            continue
        _, left = _efforts(session, p, today, profiles, facts)
        items.append(
            PriorityItem(
                kind="project",
                id=p.id,
                name=p.name,
                value=best_value(origins.get(p.id, [])),
                effort=round(left, 1) if left > 0 else None,
                risk=worst(r.criticality for r in p.risks if not r.closed)
                if access.can_see_risks
                else None,
                budget=float(p.budget_planned or 0) if access.can_see_amounts else None,
                weather=p.weather.value,
                status=p.status.value,
            )
        )

    for r in requests:
        if r.project_id is not None or r.status in CLOSED:
            continue
        if not can_see(ctx, r):
            continue
        score, _ = score_of({s.criterion_id: s.value for s in r.scores}, criteria)
        if score is None:
            continue  # une demande pas encore notée reste dans Lineup
        items.append(
            PriorityItem(
                kind="request",
                id=r.id,
                name=r.title,
                number=r.number,
                value=None if hide else score,
                effort=request_effort(r.estimate_days_per_month, r.estimate_months),
                risk=None,
                budget=float(r.estimate_budget) if r.estimate_budget is not None else None,
                status=r.status.value,
            )
        )
    items.sort(key=lambda i: (i.value is None, -(i.value or 0), i.name))
    return PrioritiesOut(items=items, masked=masked)
