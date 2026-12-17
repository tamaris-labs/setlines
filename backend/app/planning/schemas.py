"""Schémas du domaine « planning » (A3.4), sortis de `app/schemas.py`."""

import uuid
from datetime import date
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.described import one_of, shaped
from app.core.schemas import AccessOut, NamedRef
from app.models import (
    MilestoneKind,
    TaskKind,
    Visibility,
)
from app.planning.importer import FIELDS

#: Types de lien de MS Project (0.4.0), écrits FD, DD, FF, DF à l'écran
LinkTypeName = Literal["FS", "SS", "FF", "SF"]


class AssignmentIn(BaseModel):
    """Une personne de la tâche et la part de son temps qu'elle y passe (0.4.2)."""

    user_id: uuid.UUID
    allocation_pct: int = Field(default=100, ge=5, le=100, multiple_of=5)


class AssignmentOut(BaseModel):
    user_id: uuid.UUID
    allocation_pct: int


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    #: Code lisible (0.8.4, app/core/codes.py) : « P-12 », « T-4 »…
    code: str | None = None
    version: int = 1
    parent_id: uuid.UUID | None
    kind: TaskKind
    name: str
    #: Texte libre sous le titre (0.1.14)
    description: str | None = None
    start_date: date
    end_date: date
    progress: int
    done: bool
    milestone_kind: MilestoneKind | None
    due_date: date | None
    vendor: bool
    #: Intervention exceptionnelle (1.1.8) : dates en jours calendaires, charge hors capacité
    exceptional: bool = False
    #: Faux : tâche à échéance seule (1.2.0) ; `start_date` vaut alors `end_date`
    has_start: bool = True
    company_id: uuid.UUID | None
    owner: str | None = None
    team_id: uuid.UUID | None = None
    #: Charge prévue (j/h) ; vide : la règle du tiers s'applique (D4)
    effort: float | None = None
    sort_order: int
    protected: bool
    board_column: str | None = None
    assignee_id: uuid.UUID | None = None
    labels: list[uuid.UUID] = []
    #: Risques ouverts qui menacent l'élément (vide pour qui ne voit pas les risques)
    open_risks: int | None = None
    #: Dates de la référence figée au lancement (N17) : barre fantôme du Gantt ; vide sinon
    ref_start: date | None = None
    ref_end: date | None = None
    #: Début et fin réels (0.4.0) : vides tant que non saisis
    actual_start: date | None = None
    actual_end: date | None = None
    #: Personnes de la tâche et leur pourcentage (0.4.2), seulement à partir de deux
    assignments: list[AssignmentOut] = []
    #: Compétence demandée (0.4.3)
    skill_id: uuid.UUID | None = None


class DependencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    predecessor_id: uuid.UUID
    successor_id: uuid.UUID
    #: Décalage en jours ouvrés, négatif pour une avance (0.4.0)
    lag_days: int
    #: Fin-début (par défaut), début-début, fin-fin, début-fin (0.4.0)
    link_type: LinkTypeName


class BoardColumn(BaseModel):
    key: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=60)
    stage: Literal["todo", "doing", "done"]
    #: Limite d'en-cours (Kanban) : au-delà, la colonne n'accepte plus de carte tirée
    limit: int | None = Field(default=None, ge=1, le=99)


class BoardIn(BaseModel):
    columns: list[BoardColumn]


class PlanOut(BaseModel):
    project_id: uuid.UUID
    project_name: str
    has_plan: bool
    start_date: date | None
    end_date: date | None
    progress: int
    tasks: list[TaskOut]
    dependencies: list[DependencyOut]
    #: Ce que la personne connectée peut faire dans ce planning
    access: AccessOut
    #: Colonnes du Kanban (écran E4)
    board_columns: list["BoardColumn"] = Field(default_factory=list)
    #: Sprints et Lull d'un projet agile (bande du planning, lot L9)
    sprints: list[dict] = Field(default_factory=list)
    #: Équipes et entreprises citées par les tâches affichées
    teams: list[NamedRef] = Field(default_factory=list)
    companies: list[NamedRef] = Field(default_factory=list)
    people: list[NamedRef] = Field(default_factory=list)
    #: Équipes que la personne dirige → leurs membres : elle y affecte les tâches (D3)
    assignable: dict[str, list[NamedRef]] = Field(default_factory=dict)
    #: À qui un contributeur confie sa tâche (rôle personnel ou d'équipe, 0.2.1)
    colleagues: list[NamedRef] = Field(default_factory=list)
    #: Réponse partielle d'un enregistrement (0.1.16) : `tasks` ne porte que les éléments que
    #: l'enregistrement a changés (saisis ou recalculés) ; liens, sprints et équipes dirigées
    #: sont ceux que l'écran a déjà (listes vides ici)
    partial: bool = False


class TaskUpdate(BaseModel):
    id: uuid.UUID
    #: Version affichée par l'écran (B-17) : 409 si la tâche a changé depuis ; vide : sans contrôle
    version: int | None = Field(default=None, ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    #: Texte libre sous le titre (0.1.14) ; une chaîne vide le retire
    description: str | None = Field(default=None, max_length=10_000)
    start_date: date | None = None
    end_date: date | None = None
    #: Faux : la tâche passe à échéance seule (son début suit sa fin) ; une date de début donnée
    #: la remet à deux dates (1.2.0)
    has_start: bool | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    done: bool | None = None
    vendor: bool | None = None
    #: Intervention exceptionnelle (1.1.8) : qui modifie le planning du projet
    exceptional: bool | None = None
    #: Colonne du Kanban ; l'avancement suit l'étape de la colonne
    board_column: str | None = Field(default=None, min_length=1, max_length=40)
    #: Personne affectée (cycle en V : le chef de projet affecte) ; `unassign` la retire
    assignee_id: uuid.UUID | None = None
    unassign: bool = False
    #: Étiquettes de la tâche (liste complète, remplace la précédente)
    labels: list[uuid.UUID] | None = Field(default=None, max_length=10)
    #: Charge prévue en jours/homme (D4) ; 0 la retire
    effort: float | None = Field(default=None, ge=0, le=10_000)
    #: Début et fin réels (0.4.0) ; `null` les retire. Proposés par l'écran quand l'avancement
    #: quitte 0 % ou atteint 100 %, jamais déduits des temps passés
    actual_start: date | None = None
    actual_end: date | None = None
    #: Personnes de la tâche et leur pourcentage (0.4.2), liste complète : chef de projet seul
    assignments: list[AssignmentIn] | None = Field(default=None, max_length=20)
    #: Compétence demandée (0.4.3) ; `null` la retire
    skill_id: uuid.UUID | None = None


class DependencyIn(BaseModel):
    predecessor_id: uuid.UUID
    successor_id: uuid.UUID
    lag_days: int = Field(default=0, ge=-365, le=365)
    link_type: LinkTypeName = "FS"


class PlanChanges(BaseModel):
    """Lot de modifications du Gantt, appliqué d'un bloc puis recalé par le serveur."""

    updates: list[TaskUpdate] = Field(default_factory=list, max_length=2000)
    add_dependencies: list[DependencyIn] = Field(default_factory=list, max_length=500)
    remove_dependencies: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    label: str | None = Field(default=None, max_length=200)
    #: Motif d'un écart à la référence (rc.27) : exigé si, le projet étant lancé, le recalcul
    #: déplace son début, sa fin ou la date d'un jalon de la référence
    reason: str | None = Field(default=None, max_length=300)


class TaskIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: TaskKind = TaskKind.task
    parent_id: uuid.UUID | None = None
    #: Vide pour une tâche à échéance seule (1.2.0) : `end_date` est alors son échéance
    start_date: date | None = None
    end_date: date | None = None
    milestone_kind: MilestoneKind | None = None
    vendor: bool = False
    exceptional: bool = False
    #: Colonne du Kanban où la carte est créée (l'avancement suit son étape)
    board_column: str | None = Field(default=None, max_length=40)
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def end_after_start(self):
        if self.start_date is None:
            if self.end_date is None:
                raise ValueError("Une date de début ou une échéance est demandée")
            if self.kind != TaskKind.task:
                raise ValueError("Seule une tâche peut n'avoir qu'une échéance")
        elif self.end_date and self.end_date < self.start_date:
            raise ValueError("La fin ne peut pas précéder le début")
        return self


class ImportFieldOut(TypedDict):
    key: Annotated[str, one_of(*FIELDS)]
    label: str
    required: bool


class RejectedRow(TypedDict):
    row: int
    reason: str


class CorrectedRow(TypedDict):
    row: int
    note: str


class ImportPreview(BaseModel):
    filename: str
    sheet: str | None
    headers: list[str]
    #: Dix premières lignes, valeurs affichables
    rows: list[list[str]]
    row_count: int
    #: Champ Setlines → numéro de colonne proposé
    mapping: dict[str, int]
    fields: Annotated[list[dict], shaped(list[ImportFieldOut])]
    #: Outil d'origine reconnu à ses en-têtes (export CSV) ; vide pour un fichier ordinaire
    source: Annotated[str, one_of("jira", "redmine", "openproject")] | None = None


class ImportProject(BaseModel):
    """Projet créé par l'import : mêmes champs que la création, sans modèle ni dates."""

    name: str = Field(min_length=2, max_length=200)
    portfolio_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    type_id: uuid.UUID | None = None
    theme_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    team_id: uuid.UUID | None = None
    objective: str | None = Field(default=None, max_length=10_000)
    manager: str | None = Field(default=None, max_length=120)
    visibility: Visibility = Visibility.open


class ImportTarget(BaseModel):
    #: Projet existant sans planning, ou nouveau projet
    project_id: uuid.UUID | None = None
    project: ImportProject | None = None


class ImportResult(BaseModel):
    #: Absent d'un rapport à blanc : rien n'a été écrit, aucun projet n'existe
    project_id: uuid.UUID | None = None
    project_name: str
    created: bool
    #: Rapport à blanc (`dry_run`) : mêmes comptes que l'import, rien d'écrit
    dry_run: bool = False
    imported: int
    phases: int
    milestones: int
    rejected: Annotated[list[dict], shaped(list[RejectedRow])]
    corrected: Annotated[list[dict], shaped(list[CorrectedRow])]
