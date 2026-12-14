"""Schémas du domaine « requests » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.schemas import NamedRef, PortfolioRef
from app.models import (
    RequestStatus,
    Urgency,
    Visibility,
)

# --- Demandes (lot L6b) ---


class RequestIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    need: str = Field(min_length=10, max_length=10_000)
    benefits: str | None = Field(default=None, max_length=10_000)
    org_unit_id: uuid.UUID | None = None
    portfolio_id: uuid.UUID | None = None
    type_id: uuid.UUID | None = None
    theme_id: uuid.UUID | None = None
    urgency: Urgency = Urgency.normal
    desired_date: date | None = None


class RequestPatch(BaseModel):
    """Modification : le contenu par le demandeur tant que la demande est déposée ; l'orientation
    et l'estimation par l'instructeur."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    need: str | None = Field(default=None, min_length=10, max_length=10_000)
    benefits: str | None = Field(default=None, max_length=10_000)
    org_unit_id: uuid.UUID | None = None
    portfolio_id: uuid.UUID | None = None
    type_id: uuid.UUID | None = None
    theme_id: uuid.UUID | None = None
    urgency: Urgency | None = None
    desired_date: date | None = None
    # Jamais de valeur non finie (audit rc.17, U03) : NaN ou l'infini sont refusés, la valeur
    # enregistrée reste intacte
    estimate_budget: float | None = Field(default=None, ge=0, le=1e12, allow_inf_nan=False)
    estimate_team_id: uuid.UUID | None = None
    estimate_days_per_month: float | None = Field(
        default=None, gt=0, le=10_000, allow_inf_nan=False
    )
    estimate_months: int | None = Field(default=None, ge=1, le=36)


class RequestStatusIn(BaseModel):
    status: RequestStatus
    comment: str | None = Field(default=None, max_length=5000)


class RequestCommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=5000)


class RequestProjectIn(BaseModel):
    """Transformer une demande acceptée en projet (Take-off)."""

    template_id: str
    start_date: date
    end_date: date | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    team_id: uuid.UUID | None = None
    visibility: Visibility = Visibility.open
    #: D10 : responsable choisi (membre), à défaut l'instructeur qui crée le projet
    manager_id: uuid.UUID | None = None
    #: Le demandeur suit le projet en référent métier (contributeur : il écrit dans les échanges)
    #: ou en simple lecteur
    requester_role: Literal["contributor", "reader"] = "contributor"
    #: Le demandeur devient commanditaire : il garde la vue du budget et donne son accord
    requester_sponsor: bool = True


class CriterionOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    weight: int
    active: bool


class CriterionIn(BaseModel):
    id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    weight: int = Field(ge=0, le=10)
    active: bool = True


class RequestEventOut(BaseModel):
    created_at: datetime
    author: str | None
    status: RequestStatus | None
    comment: str | None


class RequestOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    number: int
    title: str
    requester_name: str
    mine: bool
    org_unit: NamedRef | None
    portfolio: NamedRef | None
    type: NamedRef | None
    theme: NamedRef | None
    urgency: Urgency
    desired_date: date | None
    status: RequestStatus
    #: Score de 0 à 100 sur les critères notés ; vide tant que rien n'est noté
    score: int | None
    scored: int
    estimate_budget: float | None
    project_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    can_instruct: bool
    #: À compléter (P2, 0.6.5) : Direction, Échéance, Bénéfice attendu encore vides ; vu du
    #: déposant et de l'instructeur, vide pour les autres et une fois la demande décidée
    missing: list[str] = []


class RequestDetail(RequestOut):
    need: str
    benefits: str | None
    estimate_team: NamedRef | None
    estimate_days_per_month: float | None
    estimate_months: int | None
    decision_note: str | None
    scores: dict[str, int]
    events: list[RequestEventOut]
    can_edit: bool
    can_withdraw: bool
    can_create_project: bool
    #: Pour le demandeur, tant que rien n'est décidé (E20) : qui instruit (trois noms au plus),
    #: et si c'est la direction faute de responsable du portefeuille
    instructed_by: list[str] = []
    instructed_by_direction: bool = False
    #: Délai habituel avant une décision, en jours (médiane des demandes tranchées)
    typical_delay_days: int | None = None


class LineupOptions(BaseModel):
    org_units: list[NamedRef]
    portfolios: list[PortfolioRef]
    types: list[NamedRef]
    themes: list[NamedRef]
    teams: list[NamedRef]
    criteria: list[CriterionOut]
    #: La personne instruit au moins un portefeuille
    instructs: bool
    can_configure: bool
    #: Sa direction, pour pré-remplir le dépôt (E21)
    my_org_unit_id: uuid.UUID | None = None
