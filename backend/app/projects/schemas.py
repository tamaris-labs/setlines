"""Schémas du domaine « projects » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.described import one_of, shaped
from app.core.schemas import NamedRef, PortfolioRef
from app.models import (
    AccountType,
    Method,
    MilestoneKind,
    PlanTier,
    ProjectStatus,
    Visibility,
    Weather,
)
from app.portfolio.schemas import ProjectOut
from app.risks.schemas import RiskOut


class TimelineMilestone(BaseModel):
    name: str
    date: date
    done: bool
    #: Date prévue au-delà de la date due (`milestone_late`)
    late: bool


class TimelineRow(BaseModel):
    """Un sous-projet sur la frise de son programme (0.1.16, #381)."""

    id: uuid.UUID
    code: str | None = None
    name: str
    kind: str
    status: str
    weather: Weather | None
    progress: int
    start_date: date | None
    end_date: date | None
    #: Dates de la référence figée au lancement ; vides pour un projet en préparation
    ref_start: date | None = None
    ref_end: date | None = None
    #: Jalons protégés seuls : les engagements que le programme doit tenir
    milestones: list[TimelineMilestone] = Field(default_factory=list)


class ProgrammeTimeline(BaseModel):
    rows: list[TimelineRow]
    #: Sous-projets confidentiels de la personne qui ne les voit que masqués : comptés, pas montrés
    hidden: int = 0


class MilestoneOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    name: str
    #: Date due pour un jalon protégé, date prévue sinon
    due_date: date
    #: Date prévue par le planning
    planned_date: date
    kind: MilestoneKind
    done: bool
    protected: bool
    #: Date protégée menacée : le planning (ou, sans planning, la fin du projet) place le jalon
    #: après sa date due. Ne dit rien de la date du jour.
    late: bool
    #: Non atteint, date passée : la date prévue (ou la date due, si elle est plus tôt) est
    #: antérieure à la date du jour de l'organisation.
    overdue: bool = False
    #: Risques ouverts qui menacent ce jalon (vide pour qui ne voit pas les risques)
    open_risks: int | None = None


class WeatherReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    weather: Weather
    comment: str | None
    author: str | None
    created_at: datetime


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    summary: str
    author: str | None
    account_type: AccountType | None = None
    project_id: uuid.UUID | None = None
    created_at: datetime


class AttentionAction(BaseModel):
    """Action RIDA ouverte et échue, telle que l'onglet Gouvernance la montre."""

    id: uuid.UUID
    code: str | None = None
    text: str
    owner: str | None
    due_date: date
    meeting_id: uuid.UUID | None


class AttentionArbitration(BaseModel):
    """Arbitrage en attente de réponse sur le projet."""

    id: uuid.UUID
    code: str | None = None
    question: str
    recipient: str
    due_date: date
    late: bool


class ProjectAttention(BaseModel):
    """Bloc « À traiter » de la synthèse (audit du 30 octobre, A03) : ce qui a été vérifié, à
    quelle date, et ce qui attend. Calculé dans les droits de la personne."""

    #: Date du jour de l'organisation, celle des contrôles
    today: date
    #: Contrôles effectués pour cette personne : risks, milestones, actions, arbitrations
    checked: list[Annotated[str, one_of("risks", "milestones", "actions", "arbitrations")]]
    overdue_actions: list[AttentionAction]
    pending_arbitrations: list[AttentionArbitration]


class ChildAttention(BaseModel):
    """Ce qui attend dans un sous-projet, pour la fiche de son programme (0.1.18) : les mêmes
    éléments que sa propre fiche, calculés dans les droits de la personne sur ce sous-projet."""

    id: uuid.UUID
    code: str | None = None
    name: str
    status: ProjectStatus
    can_see_risks: bool
    milestones: list[MilestoneOut]
    risks: list[RiskOut]
    attention: ProjectAttention
    #: Dernière météo déclarée, ou à défaut le lancement : pour « Sans nouvelles »
    last_news: datetime | None = None


class ReferenceMilestone(TypedDict):
    name: str
    date: str | None


class ReferenceOut(TypedDict):
    """Référence figée au lancement (rc.27), telle que stockée (`lifecycle.reference_of`)."""

    start_date: str | None
    end_date: str | None
    #: Retiré sans le droit de voir les montants
    budget_planned: NotRequired[float]
    milestones: dict[str, ReferenceMilestone]
    #: Numéro de la référence : 2 et plus quand elle a été reposée (P1)
    number: NotRequired[int]
    #: Dates de chaque tâche au lancement (N17)
    tasks: NotRequired[dict[str, Any]]


class BreadcrumbRef(NamedRef):
    """Niveau du fil d'Ariane, avec son code (1.2.0, codes courts partout)."""

    code: str | None = None


class ProjectDetail(ProjectOut):
    #: Une fiche n'est jamais masquée : météo et avancement toujours présents (contrat A3.2)
    weather: Annotated[Weather | None, shaped(Weather)]
    progress: Annotated[int | None, shaped(int)]
    #: Concurrence (B-17) : à renvoyer en If-Match pour modifier la fiche
    version: int = 1
    #: Agile à l'échelle (0.6.6) : option du programme
    agile_scale: bool = False
    #: Date butoir d'un programme (0.6.6), et ses projets visibles qui finissent après
    deadline: date | None = None
    deadline_overrun: list[str] = Field(default_factory=list)
    breadcrumb: list[BreadcrumbRef]
    milestones: list[MilestoneOut]
    risks: list[RiskOut]
    weather_history: list[WeatherReportOut]
    attention: ProjectAttention | None = None
    #: Programme : ce qui attend dans chacun de ses sous-projets lisibles (0.1.18)
    children_attention: list[ChildAttention] = []
    #: Mes notifications non lues sur le fil du projet (onglet Échanges), lues à son ouverture
    unread_exchange_ids: list[uuid.UUID] = []
    #: Lancement (rc.27, option B) : date, et référence figée (budget retiré sans les montants)
    launched_at: datetime | None = None
    reference: Annotated[dict, shaped(ReferenceOut)] | None = None
    #: Commanditaire (0.1.2) : reçoit la demande d'accord au-delà du seuil d'écart
    sponsor_id: uuid.UUID | None = None
    sponsor_name: str | None = None
    #: Projet par phases en une seule étape (modèle « Projet simple ») : la fiche ne dit pas
    #: « Par phases » (rejeu du 18/11)
    simple: bool = False


class ProjectPatch(BaseModel):
    """Champs modifiables en place ; seuls ceux envoyés sont changés."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    objective: str | None = Field(default=None, max_length=10_000)
    manager: str | None = Field(default=None, max_length=120)
    progress: int | None = Field(default=None, ge=0, le=100)
    budget_planned: float | None = Field(default=None, ge=0)
    budget_committed: float | None = Field(default=None, ge=0)
    start_date: date | None = None
    end_date: date | None = None
    method: Method | None = None
    status: ProjectStatus | None = None
    type_id: uuid.UUID | None = None
    visibility: Visibility | None = None
    plan_tier: PlanTier | None = None
    time_required: bool | None = None
    time_validation: bool | None = None
    #: Nom d'icône Tabler ; vide pour la retirer
    icon: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")
    #: Projet client (lot PB) ; vide pour retirer. Les montants demandent de voir les montants.
    client_name: str | None = Field(default=None, max_length=200)
    contract_ref: str | None = Field(default=None, max_length=120)
    revenue_planned: float | None = Field(default=None, ge=0)
    revenue_actual: float | None = Field(default=None, ge=0)
    margin_planned: float | None = None
    margin_actual: float | None = None
    #: Marge (0.5.0, lot 6) : saisie ou calculée ; jours vendus (facultatif, vide pour retirer)
    margin_mode: Literal["entered", "computed"] | None = None
    sold_days: float | None = Field(default=None, ge=0, le=100_000)
    #: Date butoir d'un programme (0.6.6) ; vide pour la retirer
    deadline: date | None = None
    #: Motif d'un écart à la référence (rc.27, option C) : demandé dès que le projet est lancé
    #: et que son début, sa fin ou son budget prévu change
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("La fin prévue ne peut pas précéder le début")
        return self


class WeatherIn(BaseModel):
    weather: Weather
    comment: str | None = Field(default=None, max_length=1000)
    author: str | None = Field(default=None, max_length=120)


class RankIn(BaseModel):
    rank: int = Field(ge=1)


class ReasonIn(BaseModel):
    """Corps facultatif d'une écriture sans autre corps : le motif d'un écart à la référence."""

    reason: str | None = Field(default=None, max_length=300)


class MilestoneIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    due_date: date
    kind: MilestoneKind = MilestoneKind.internal


class MilestonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    due_date: date | None = None
    kind: MilestoneKind | None = None
    done: bool | None = None
    #: Motif, si la date d'un jalon de la référence change (rc.27, option C)
    reason: str | None = Field(default=None, max_length=300)


# --- Création de projets et import (lot L4) ---


class OutlinePhase(TypedDict):
    phase: str
    steps: list[str]


class TemplateOut(BaseModel):
    id: str
    name: str
    method: Method
    description: str
    weeks: int
    #: Faux pour un suivi global (Kanban) : jalons seuls
    detailed: bool
    outline: Annotated[list[dict], shaped(list[OutlinePhase])]
    #: Modèle proposé à l'organisation par son statut NIS 2 (0.5.3) : « essential » ou « important »
    suggested_for: Literal["essential", "important"] | None = None


class CreateOptions(BaseModel):
    templates: list[TemplateOut]
    #: Portefeuilles où la personne peut créer un projet de premier niveau
    portfolios: list[PortfolioRef]
    #: Projets dont la personne peut créer un sous-projet
    parents: list[NamedRef]
    teams: list[NamedRef]
    types: list[NamedRef]
    themes: list[NamedRef]
    today: date


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    template_id: str
    start_date: date
    #: Vide : durée proposée par le modèle
    end_date: date | None = None
    portfolio_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    type_id: uuid.UUID | None = None
    theme_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    team_id: uuid.UUID | None = None
    objective: str | None = Field(default=None, max_length=10_000)
    manager: str | None = Field(default=None, max_length=120)
    budget_planned: float | None = Field(default=None, ge=0)
    visibility: Visibility = Visibility.open
    #: En préparation (rc.27, option B) : monté d'abord, lancé ensuite par « Lancer le projet »
    draft: bool = False
    #: Programme créé directement (0.8.2) : sans planning propre, il accueille des projets
    program: bool = False


class TemplateApply(BaseModel):
    template_id: str
    start_date: date | None = None
    end_date: date | None = None
    #: Motif d'un écart à la référence (rc.27), si le modèle déplace début ou fin d'un projet lancé
    reason: str | None = Field(default=None, max_length=300)
