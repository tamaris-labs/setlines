"""Schémas du domaine « arbitrage » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, NotRequired, TypedDict

from pydantic import BaseModel, Field

from app.core.described import shaped
from app.models import ProjectKind, ProjectStatus

# --- Arbitrage (lot L5) ---


class PeakAction(BaseModel):
    action: Literal["suspend", "stop", "resume", "slow"]
    #: Reprise d'un projet suspendu (vide : suspendu sans date)
    until: date | None = None


class PeakExtra(BaseModel):
    """Projet hypothétique inséré dans le scénario pour mesurer son impact."""

    key: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=200)
    team_id: uuid.UUID
    days_per_month: float = Field(gt=0, le=10_000)
    months: int = Field(ge=1, le=36)
    start: date | None = None
    #: Rang souhaité parmi les projets de premier niveau
    rank: int = Field(ge=1)
    #: Budget estimé de la demande (0.5.1, P14), facultatif : réparti par exercice au prorata de
    #: sa charge dans « Besoin par exercice » ; vide, la demande pèse sur la charge seule
    budget: float | None = Field(default=None, ge=0, le=1e12)
    #: Projet que la demande remplace (0.5.2, « Remplacer par… ») : arrêté dans le scénario, la
    #: demande placée à son rang ; dans le contenu JSON du scénario, sans colonne
    replaces: uuid.UUID | None = None


class PeakBoost(BaseModel):
    """Renfort de capacité propre à un scénario (prestataire, intérim, prêt d'une autre équipe) :
    des j/h en plus pour une équipe pendant quelques mois, entièrement disponibles pour les
    projets (pas de réserve). Le taux, facultatif, chiffre son coût."""

    key: str = Field(min_length=1, max_length=40)
    team_id: uuid.UUID
    start: date
    months: int = Field(ge=1, le=24)
    days_per_month: float = Field(gt=0, le=10_000)
    daily_rate: float | None = Field(default=None, ge=0, le=100_000)
    label: str | None = Field(default=None, max_length=120)


class PeakScenario(BaseModel):
    #: Projets de premier niveau dans l'ordre voulu (les absents gardent leur place relative)
    order: list[uuid.UUID] = Field(default_factory=list, max_length=2000)
    actions: dict[uuid.UUID, PeakAction] = Field(default_factory=dict)
    extras: list[PeakExtra] = Field(default_factory=list, max_length=20)
    boosts: list[PeakBoost] = Field(default_factory=list, max_length=10)


class DecisionOption(BaseModel):
    """Option comparée au moment de la décision (atelier), gardée pour la relire plus tard."""

    name: str = Field(min_length=1, max_length=120)
    text: str | None = Field(default=None, max_length=600)
    chosen: bool = False


class PeakValidate(PeakScenario):
    reason: str | None = Field(default=None, max_length=1000)
    #: Nom de l'option validée (scénario) et options comparées, pour la décision rejouable
    name: str | None = Field(default=None, max_length=120)
    options: list[DecisionOption] = Field(default_factory=list, max_length=4)


# Forme des lignes de la vue (contrat A3.2) : décrite pour l'interface, construite en dict par
# `arbitrage.view` ; la changer avec lui.
PeakState = Literal["planned", "protected", "suspended", "stopped", "done", "unplannable"]


class PeakAdjusted(TypedDict):
    days: float
    note: str | None
    by: str | None


class PeakTeam(TypedDict):
    id: str
    name: str
    capacity: float
    gross: float
    reserve_pct: float
    recurring_days: NotRequired[float]
    load: list[float]
    months_gross: NotRequired[list[float]]
    months_capacity: NotRequired[list[float]]
    adjusted: NotRequired[dict[str, PeakAdjusted]]
    aggregate: NotRequired[int]


class PeakAfter(TypedDict):
    id: uuid.UUID
    name: str


class PeakProject(TypedDict):
    id: uuid.UUID
    after: NotRequired[list[PeakAfter]]
    rank: int
    #: Code lisible (0.8.4) ; aucun pour un projet non visible
    code: NotRequired[str | None]
    name: str
    masked: bool
    kind: ProjectKind
    children: int
    status: ProjectStatus
    suspended_until: date | None
    planned_start: date | None
    planned_end: date | None
    start: date | None
    end: date | None
    baseline_start: date | None
    baseline_end: date | None
    delta_weeks: int | None
    state: PeakState
    protected: bool
    no_load: bool
    placed_until: NotRequired[str | None]
    beyond_days: NotRequired[int | None]
    protected_risk: NotRequired[bool]


class PeakExtraOut(TypedDict):
    key: str
    state: PeakState
    start: date | None
    end: date | None


class PeakConflict(TypedDict):
    team: str
    month: str
    overflow: float
    projects: list[str]
    project_ids: NotRequired[list[str | None]]


class PeakSummary(TypedDict):
    shifted: int
    delay_weeks: int
    gain_weeks: int
    conflicts: int
    unplannable: int
    unplannable_extras: NotRequired[int]
    boost_days: NotRequired[float]
    boost_cost: NotRequired[float | None]


class PeakDependency(TypedDict):
    project: str
    #: Codes des deux projets (1.2.1), vides pour un projet que la personne ne lit pas
    project_code: NotRequired[str | None]
    after: str
    after_code: NotRequired[str | None]
    reason: Literal["blocked", "overlap", "cycle", "undetermined"]
    text: str


class PeakHypothesis(TypedDict):
    key: str
    text: str
    warn: NotRequired[bool]


class PeakCoverageExtra(TypedDict):
    name: str
    budgeted: bool
    budget: float | None


class PeakCoverage(TypedDict):
    projects: int
    with_load: int
    share: int
    #: Couverture de bout en bout (0.5.2) : budget, dates, projets non visibles, seuil de 80 %
    with_budget: NotRequired[int]
    budget_share: NotRequired[int]
    with_dates: NotRequired[int]
    dates_share: NotRequired[int]
    hidden: NotRequired[int]
    threshold: NotRequired[int]
    partial: NotRequired[bool]
    extras: NotRequired[list[PeakCoverageExtra]]


class PeakBudget(TypedDict):
    year: str
    baseline: float
    scenario: float
    #: Dont le budget des demandes simulées (0.5.1, P14)
    extras: NotRequired[float]


class PeakBaseline(TypedDict):
    created_at: datetime
    author: str | None
    reason: str | None


class PeakView(BaseModel):
    months: list[str]
    teams: Annotated[list[dict], shaped(list[PeakTeam])]
    projects: Annotated[list[dict], shaped(list[PeakProject])]
    extras: Annotated[list[dict], shaped(list[PeakExtraOut])]
    conflicts: Annotated[list[dict], shaped(list[PeakConflict])]
    summary: Annotated[dict, shaped(PeakSummary)]
    #: Vide quand la personne connectée n'a pas à voir tous les montants
    budget: Annotated[list[dict], shaped(list[PeakBudget])] | None
    baseline: Annotated[dict, shaped(PeakBaseline)] | None
    can_simulate: bool
    can_validate: bool
    #: Dépendances entre projets non tenues (boucle, blocage, chevauchement)
    dependencies: Annotated[list[dict], shaped(list[PeakDependency])] = []
    #: Ce que le calcul suppose, et la part des projets dont la charge est déclarée
    hypotheses: Annotated[list[dict], shaped(list[PeakHypothesis])] = []
    coverage: Annotated[dict, shaped(PeakCoverage)] = {}
