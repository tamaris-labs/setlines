"""Schémas du domaine « portfolio » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel

from app.core.described import WeatherCount, one_of, shaped
from app.core.schemas import AccessOut, PortfolioRef, ThemeRef
from app.models import (
    Method,
    PlanTier,
    ProjectKind,
    ProjectStatus,
    RiskCategory,
    RiskState,
    Visibility,
    Weather,
)
from app.risks.schemas import CrossRiskTarget, RiskZone


class ProjectOut(BaseModel):
    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    parent_id: uuid.UUID | None
    portfolio: PortfolioRef | None
    kind: ProjectKind
    method: Method
    status: ProjectStatus
    #: Archivé (CL, 0.1.20) : hors des listes par défaut, retrouvé par le filtre « Archivés »
    archived_at: datetime | None = None
    rank: int | None
    name: str
    objective: str | None
    manager: str | None
    #: Vides pour une ligne masquée (projet confidentiel vu d'au-dessus)
    weather: Weather | None
    #: « better » ou « worse » par rapport à la déclaration précédente (#311) ; vide sinon
    weather_trend: Literal["better", "worse"] | None = None
    progress: int | None
    #: Vide quand la personne connectée n'a pas à voir les montants
    budget_planned: float | None
    budget_committed: float | None
    #: Réalisé (factures) ; vide comme les autres montants
    budget_spent: float | None = None
    start_date: date | None
    end_date: date | None
    protected_milestone_at_risk: bool
    visibility: Visibility
    #: Ligne « Projet confidentiel » : seuls les montants et l'état restent visibles
    masked: bool
    access: AccessOut
    type_id: uuid.UUID | None
    type_name: str | None
    has_plan: bool
    themes: list[ThemeRef]
    #: Place dans le plan pluriannuel ; vide = hors plan (et pour une ligne masquée)
    plan_tier: PlanTier | None = None
    #: Saisie des temps obligatoire sur ce projet
    time_required: bool = False
    #: Temps validés (0.4.3) : la semaine s'envoie et le responsable la valide
    time_validation: bool = False
    #: Icône facultative (Tabler Icons), avant le nom
    icon: str | None = None
    #: Projet client (lot PB, rc.20) : client et contrat ; montants vides comme le budget
    client_name: str | None = None
    contract_ref: str | None = None
    revenue_planned: float | None = None
    revenue_actual: float | None = None
    margin_planned: float | None = None
    margin_actual: float | None = None
    #: Marge (0.5.0, lot 6) : `entered` (saisie) ou `computed` (CA − achats − temps valorisés)
    margin_mode: Literal["entered", "computed"] = "entered"
    #: Marge calculée : coût des temps valorisés, et jours sans taux (non valorisés)
    margin_time_cost: float | None = None
    unrated_days: float | None = None
    #: Jours « à valider » (0.5.0) : saisis, pas encore validés, hors de la marge calculée
    pending_days: float | None = None
    #: Jours vendus, et jours facturables consommés ; vides sans les montants
    sold_days: float | None = None
    consumed_days: float | None = None
    #: Charge totale en jours/homme : elle pondère l'avancement d'un programme (0.5.0)
    effort_total: float | None = None
    #: Règle de calcul d'un programme, dite à l'écran (0.5.0, lot 5) ; vide pour un projet
    programme_rule: str | None = None
    #: Sous-projets du programme, quand la personne n'en lit qu'une partie : ses chiffres sont
    #: partiels et l'écran le dit (« 1 sous-projet sur 8 », audit 0.1.18, P5)
    children_total: int | None = None
    #: Dernière note du projet en cours (0.5.2, P27), sur 100, et la précédente ; vides pour un
    #: projet non noté, une ligne masquée, un prestataire ou un invité
    score: int | None = None
    score_previous: int | None = None
    children: list["ProjectOut"]


class PortfolioSummary(BaseModel):
    #: Projets en cours, confidentiels compris (règle unique D-22, `portfolio_count.py`)
    projects: int
    #: Dont confidentiels masqués ; laissés de côté et dits à côté du chiffre
    masked: int = 0
    #: Projets en cours que la personne ne lit pas, alors qu'elle lit toute l'organisation :
    #: les totaux sont partiels (P5)
    hidden: int = 0
    preparing: int = 0
    closed: int = 0
    #: Nombre de projets par météo, les trois toujours présentes
    weather: Annotated[dict[Weather, int], shaped(WeatherCount)]
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None = None
    #: Projets dont les montants sont totalisés : tous, ou ceux que la personne voit (USA-06)
    amounts_projects: int = 0
    progress_weighted: int
    protected_milestones_at_risk: int
    #: Projets clients (lot PB) : nombre, chiffre d'affaires et marge (vides sans les montants)
    client_projects: int = 0
    revenue_planned: float | None = None
    revenue_actual: float | None = None
    margin_planned: float | None = None
    margin_actual: float | None = None


# --- Carte et tableau de bord (lot L6) ---


class MapOutlook(BaseModel):
    phase: Annotated[str, one_of("not_started", "running", "done", "frozen")]
    basis: Annotated[str, one_of("pace", "plan", "stalled", "none", "frozen")]
    planned_pct: float | None
    forecast_end: date | None
    slip_days: int | None


class MapProject(BaseModel):
    id: uuid.UUID
    #: Code lisible (P-12) ; aucun pour une ligne masquée (project_rows)
    code: str | None = None
    name: str
    masked: bool
    kind: ProjectKind
    parent_id: uuid.UUID | None
    top_id: uuid.UUID
    rank: int | None
    portfolio_id: uuid.UUID | None
    org_unit_id: uuid.UUID | None
    type_id: uuid.UUID | None
    theme_ids: list[uuid.UUID]
    status: ProjectStatus
    #: CL (0.1.20) : projet clos rangé aux archives, masqué sauf filtre « Archivés »
    archived: bool = False
    #: Vides pour une ligne masquée
    weather: Weather | None
    progress: int | None
    budget_planned: float | None
    budget_committed: float | None
    budget_spent: float | None = None
    effort_total: float
    effort_left: float
    delta_weeks: int | None
    protected_risk: bool
    #: Pire criticité ouverte (1 à 16 ; 0 sans risque ouvert) ; vide si les risques ne sont
    #: pas visibles pour la personne
    risk_max: int | None = None
    stale_days: int | None
    start_date: date | None
    end_date: date | None
    has_plan: bool
    #: Lentilles de Spot (lot AF) ; vides pour une ligne masquée
    method: Annotated[str, one_of(Method)] | None = None
    team_id: uuid.UUID | None = None  # équipe qui porte le plus de charge
    fiscal_year: int | None = None  # exercice du portefeuille
    #: Projection à une date future (lot EJ) : phase, base, avancement prévu, fin projetée,
    #: retard en jours ; vide aujourd'hui, dans le passé et pour une ligne masquée
    outlook: MapOutlook | None = None


class MapOut(BaseModel):
    tenant: str
    org_units: list[dict]
    portfolios: list[dict]
    themes: list[dict]
    types: list[dict]
    teams: list[dict] = []
    projects: list[MapProject]
    #: Projets en cours que ne lit pas qui lit toute l'organisation : totaux partiels (P5)
    hidden: int = 0
    today: date
    #: Date de la photo affichée (curseur temporel) ou de la projection ; vide : aujourd'hui
    at: date | None = None
    #: Date future : projection au rythme constaté, et ses hypothèses
    projection: bool = False
    hypotheses: list[str] = []


class DashboardOut(BaseModel):
    #: direction, pilot, manager, contributor, reader, guest, vendor
    profile: str
    my_projects: list[dict]
    deadlines: list[dict]
    watch: list[dict]
    #: Charge des équipes sur 6 mois (pilotes et direction)
    teams: list[dict] | None
    counts: dict
    #: Projets du périmètre à date protégée menacée (identifiants seulement, tous lisibles) :
    #: le lien vers l'atelier de décision les transmet, l'atelier les relit avec les droits
    protected_risk_ids: list[uuid.UUID] = []
    #: « Récifs les plus critiques » (direction et pilotes) : dix risques ouverts au plus
    top_risks: list["PortfolioRisk"] | None = None
    #: Arbitrages en attente du périmètre (direction et pilotes, lot ED) : « pending », « late »
    #: (échéance dépassée) et « items » (les douze premiers, les plus en retard d'abord)
    arbitrations: dict | None = None


class PortfolioRisk(BaseModel):
    """Un risque ouvert d'un projet lisible, dans une consolidation du portefeuille. Un risque
    transverse (rc.10, lot R4) n'a pas de projet : `scope` et `target` disent où il est posé."""

    id: uuid.UUID
    #: Code lisible (0.8.4), une seule suite R- pour les risques de projet et transverses
    code: str | None = None
    label: str
    project_id: uuid.UUID | None = None
    project: str | None = None
    project_code: str | None = None
    #: « project », ou « direction » / « portfolio » pour un risque transverse
    scope: Literal["project", "direction", "portfolio"] = "project"
    target: str | None = None
    owner: str | None
    action: str | None
    due_date: date | None
    probability: int
    impact: int
    criticality: int
    zone: RiskZone
    category: RiskCategory | None
    state: RiskState


class RiskCell(BaseModel):
    probability: int
    impact: int
    criticality: int
    zone: RiskZone
    #: Risques ouverts dans la case, tous projets comptés
    count: int
    #: Dont ceux d'un projet que la personne ne lit pas en détail : comptés, jamais listés
    hidden: int


class RiskMatrixOut(BaseModel):
    scale: int
    cells: list[RiskCell]
    risks: list[PortfolioRisk]
    total: int
    hidden: int
    #: Projets qui ont au moins un risque ouvert compté
    projects: int
    #: Risques transverses comptés (rc.10, lot R4), listés avec les autres
    cross: int = 0
    #: Directions et portefeuilles où la personne peut poser un risque transverse
    cross_targets: list[CrossRiskTarget] = []


class WeekProject(BaseModel):
    """Un projet lu, et sa météo comparée à la semaine dernière (passe de design 0.3.0, § 4)."""

    id: uuid.UUID
    code: str | None = None
    name: str
    weather: Weather
    #: Dernière météo déclarée avant lundi ; vide sans déclaration (le projet est « inchangé »)
    before: Weather | None
    change: Annotated[str, one_of("worse", "better", "same")]
    #: Premier jour de la série de « grosse mer » en cours (date de l'organisation)
    rough_since: date | None = None
    portfolio: str | None = None
    protected_milestone_at_risk: bool = False


class WeekReason(BaseModel):
    """« Pourquoi ces N ? » : d'où vient chaque projet du périmètre, et combien."""

    label: str
    count: int


class WeekDecision(BaseModel):
    id: uuid.UUID
    #: Code lisible de la demande d'arbitrage (DA-3) et du projet (1.2.1)
    code: str | None = None
    project_id: uuid.UUID
    project: str
    project_code: str | None = None
    question: str
    recipient: str
    #: Attendue de la personne elle-même
    mine: bool
    due_date: date
    late: bool


class WeekOut(BaseModel):
    """La semaine d'un décideur : son périmètre (A1) ou tout ce qu'il lit (B2)."""

    scope: Annotated[str, one_of("mine", "all")]
    #: delegation (élu, public), perimeter (dirigeant, pilote…), organisation (scope=all)
    kind: Annotated[str, one_of("delegation", "perimeter", "organisation")]
    #: Directions et portefeuilles qui nomment le périmètre (vide : nommé « Mes projets »)
    names: list[str]
    organisation: str
    #: Lundi de la semaine en cours : la comparaison porte sur la météo d'avant ce jour
    since: date
    projects: list[WeekProject]
    weather: Annotated[dict[Weather, int], shaped(WeatherCount)]
    worse: int
    better: int
    reasons: list[WeekReason]
    #: Laissés hors du compte : en préparation, terminés ou arrêtés, confidentiels masqués,
    #: projets que ne lit pas qui lit toute l'organisation (même règle que le portefeuille)
    preparing: int
    closed: int
    masked: int
    hidden: int
    #: Projets en cours du périmètre, et de tout ce que la personne lit
    perimeter: int
    organisation_total: int
    #: Décisions en attente, les plus urgentes d'abord (cinq au plus) ; les nombres comptent tout
    decisions: list[WeekDecision]
    decisions_pending: int
    decisions_late: int
    #: Décisions prises depuis lundi
    decisions_taken: int
