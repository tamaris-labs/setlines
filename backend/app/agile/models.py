"""Modèles du domaine « agile » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid

# --- Agilité (lot L9, cahier des charges 8 quater) ---


class SprintKind(enum.StrEnum):
    sprint = "sprint"
    lull = "lull"  # Inter-sprint : hors vélocité
    kickoff = "kickoff"  # Amorçage (sprint 0) : cadrage avant la cadence, hors vélocité


class SprintStatus(enum.StrEnum):
    planned = "planned"
    active = "active"
    closed = "closed"


class Sprint(Coded, Base):
    """Sprint daté d'un projet agile, ou Inter-sprint (accalmie entre deux séries)."""

    __tablename__ = "sprint"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_sprint_number"),)
    __code_kind__ = "sprint"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[SprintKind] = mapped_column(
        Enum(SprintKind, native_enum=False, length=20), default=SprintKind.sprint
    )
    name: Mapped[str] = mapped_column(String(120))
    goal: Mapped[str | None] = mapped_column(Text)
    # Lull : ce qu'on y fait (finaliser, préparer, se former, run)
    notes: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[SprintStatus] = mapped_column(
        Enum(SprintStatus, native_enum=False, length=20), default=SprintStatus.planned
    )
    # Engagement au démarrage et points finis à la clôture (pour la vélocité)
    committed_points: Mapped[int | None] = mapped_column(Integer)
    done_points: Mapped[int | None] = mapped_column(Integer)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sprint Planning (lot CJ) : heures disponibles par personne (identifiant → heures) ;
    # absente : jours ouvrés × 6 h
    capacity: Mapped[dict | None] = mapped_column(JSON)
    committed_hours: Mapped[float | None] = mapped_column(Float)
    #: Product owner du sprint (0.3.1, E28) : compté hors capacité de l'équipe
    product_owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    #: Clôture (0.3.1, E28) : stories reportées, et vers quel sprint (vide : carnet)
    carried_count: Mapped[int | None] = mapped_column(Integer)
    carried_to_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sprint.id", ondelete="SET NULL")
    )
    #: Rétrospective : conclusion écrite, enregistrée avec le sprint (les points sont des RetroItem)
    retro_summary: Mapped[str | None] = mapped_column(Text)


class ProgramIncrement(Coded, Base):
    """Incrément d'un programme à l'échelle (0.6.6) : une période datée, découpée en itérations
    par la cadence du programme (`app/agile/cadence.py`)."""

    __tablename__ = "program_increment"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_program_increment_number"),)
    __code_kind__ = "increment"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    #: Réglages de l'incrément, pris à la cadence quand il est planifié ; un incrément commencé
    #: les garde quand la cadence change (seuls les incréments à venir suivent)
    iteration_count: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    iteration_weeks: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    ip_iteration: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: Clôture (0.6.7) : fige les valeurs obtenues des objectifs, donc la prévisibilité
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Démonstration de fin d'incrément (0.6.7) : un jalon du planning du programme
    demo_task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="SET NULL")
    )
    #: Bilan (0.6.8) : conclusion du programme, et ce que la clôture a figé (résultat par équipe,
    #: dépendances, classes de risques), relu ensuite sans recalcul
    conclusion: Mapped[str | None] = mapped_column(Text)
    closing_snapshot: Mapped[dict | None] = mapped_column(JSON)


class Feature(Coded, Base):
    """Feature d'un programme à l'échelle (0.6.7, § 12.38) : regroupe des stories de plusieurs
    équipes, qui la choisissent depuis leur fiche (`Story.feature_id`). Un catalyseur
    (`enabler`) est un travail technique sans valeur directe pour l'usager."""

    __tablename__ = "feature"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_feature_number"),)
    __code_kind__ = "feature"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    #: Le programme
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    increment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("program_increment.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    benefit: Mapped[str | None] = mapped_column(Text)
    enabler: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Motif du catalyseur (architecture, sécurité, exploitation, dette…)
    reason: Mapped[str | None] = mapped_column(String(60))
    #: Itération visée dans l'incrément (1 à n)
    iteration: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    owner_name: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    #: Notes de priorité (0.6.8, Pro « scale_priority ») : de 1 à 10, vides tant que non saisies
    value: Mapped[int | None] = mapped_column(Integer)
    urgency: Mapped[int | None] = mapped_column(Integer)
    risk_reduction: Mapped[int | None] = mapped_column(Integer)
    size: Mapped[int | None] = mapped_column(Integer)


class IncrementObjective(Base):
    """Objectif d'une équipe (projet enfant) pour un incrément (0.6.7) : engagé ou non, avec la
    valeur prévue puis obtenue (1 à 10), saisies par le responsable du programme."""

    __tablename__ = "increment_objective"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    increment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("program_increment.id", ondelete="CASCADE"), index=True
    )
    #: L'équipe : un projet enfant du programme
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String(300))
    committed: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    planned_value: Mapped[int | None] = mapped_column(Integer)
    actual_value: Mapped[int | None] = mapped_column(Integer)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class StoryStatus(enum.StrEnum):
    todo = "todo"
    doing = "doing"
    done = "done"


class StoryKind(enum.StrEnum):
    """Type d'un élément du backlog (E27)."""

    story = "story"
    bug = "bug"  # anomalie
    tech = "tech"  # tâche technique


class Epic(Coded, Base):
    """Scrum : grand ensemble du backlog qui regroupe des stories (lot BB)."""

    __tablename__ = "epic"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_epic_number"),)
    __code_kind__ = "epic"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    # Objectif de l'épic, en quelques phrases (0.1.14)
    description: Mapped[str | None] = mapped_column(Text)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    # Livraison visée (lot CD) : un jalon du planning (MVP, démonstration, mise en ligne)
    release_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class WorkItem(Coded, Base):
    """Tâche d'une story (Scrum) ou sous-tâche d'une carte ou d'une tâche (Kanban, cycle en V).

    Un seul objet pour une seule façon de créer, quelle que soit la méthode (lot BB) : rattaché
    soit à une story, soit à une tâche du planning ; `parent_id` en fait une sous-tâche. Ces
    éléments ne sont pas planifiés : le Gantt montre stories, cartes et tâches, pas eux.

    Code T- dans la suite des tâches du planning (1.2.1, propriétaire, 17/12 : « code T- pour les
    tâches de story ») : un même compteur, donc jamais deux T-45 dans une organisation.
    """

    __tablename__ = "work_item"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_work_item_number"),)
    __code_kind__ = "task"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible, donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    story_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("story.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("work_item.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[StoryStatus] = mapped_column(
        Enum(StoryStatus, native_enum=False, length=20), default=StoryStatus.todo
    )
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    assignee_name: Mapped[str | None] = mapped_column(String(120))
    estimate_hours: Mapped[float | None] = mapped_column(Float)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Story(Coded, Base):
    """Élément du backlog : récit utilisateur avec points, critères du prêt et du fini."""

    __tablename__ = "story"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_story_number"),)
    __code_kind__ = "story"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    sprint_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sprint.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    points: Mapped[int | None] = mapped_column(Integer)
    labels: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    rank: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[StoryStatus] = mapped_column(
        Enum(StoryStatus, native_enum=False, length=20), default=StoryStatus.todo
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    owner_name: Mapped[str | None] = mapped_column(String(120))
    epic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("epic.id", ondelete="SET NULL"), index=True
    )
    # Tâche du planning que la story fait avancer : lien déclaré, facultatif, sans calcul
    # d'avancement (décision du 29 octobre, A4)
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="SET NULL"), index=True
    )
    #: Feature du programme (0.6.7) ; la story la garde si elle change d'équipe
    feature_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("feature.id", ondelete="SET NULL"), index=True
    )
    # Identifiants des critères cochés (définitions du projet)
    dor_checked: Mapped[list] = mapped_column(JSON, default=list)
    dod_checked: Mapped[list] = mapped_column(JSON, default=list)
    #: Type d'élément (E27) ; story par défaut
    kind: Mapped[StoryKind] = mapped_column(
        Enum(StoryKind, native_enum=False, length=20),
        default=StoryKind.story,
        server_default="story",
    )
    #: Blocage signalé par l'équipe (E25) : la raison ; vide quand rien ne bloque
    blocked_reason: Mapped[str | None] = mapped_column(String(300))
    #: Échéance posée par qui porte la story (D1, 0.1.20)
    due_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    events: Mapped[list["StoryEvent"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="StoryEvent.at"
    )


class StoryEvent(Base):
    """Changement de statut d'une story : base du flux cumulé et du délai de traversée."""

    __tablename__ = "story_event"

    id: Mapped[uuid.UUID] = _uuid()
    story_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("story.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    status: Mapped[StoryStatus] = mapped_column(Enum(StoryStatus, native_enum=False, length=20))


class RetroItem(Base):
    """Rétrospective : garder, arrêter, commencer ; chacun vote pour ce qui compte."""

    __tablename__ = "retro_item"

    id: Mapped[uuid.UUID] = _uuid()
    sprint_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sprint.id", ondelete="CASCADE"), index=True
    )
    column: Mapped[str] = mapped_column(String(10))  # keep, stop, start
    text: Mapped[str] = mapped_column(String(500))
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    voters: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class IncrementRetroItem(Base):
    """Rétrospective d'un incrément (0.6.8) : mêmes colonnes que celle d'un sprint (`RetroItem`,
    inchangée), attachée à l'incrément du programme."""

    __tablename__ = "increment_retro_item"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    increment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("program_increment.id", ondelete="CASCADE"), index=True
    )
    column: Mapped[str] = mapped_column(String(10))  # keep, stop, start
    text: Mapped[str] = mapped_column(String(500))
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PokerRound(Base):
    """Planning poker en séance partagée : votes cachés jusqu'à la révélation."""

    __tablename__ = "poker_round"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    story_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("story.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open, revealed, closed
    # {user_id: {"name": ..., "value": ...}}
    votes: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Lien avec le dépôt de code (0.3.1, E26) : connecteur Pro, lecture seule ---


class CodeRepo(Base):
    """Dépôt de code déclaré par l'administration (GitLab, GitHub ou Gitea).

    Le jeton d'accès, en lecture seule, est chiffré (`token_enc`) et ne ressort jamais.
    `allow_private` : appel permis vers le réseau interne (Gitea hébergé chez soi) ; sans effet
    si le serveur l'interdit (SETLINE_OUTBOUND_ALLOW_PRIVATE).
    """

    __tablename__ = "code_repo"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    kind: Mapped[str] = mapped_column(String(10))  # gitlab, github, gitea
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(300))
    token_enc: Mapped[str | None] = mapped_column(String(600))
    allow_private: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    last_error: Mapped[str | None] = mapped_column(String(200))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CodeLink(Base):
    """Le dépôt auquel un projet est relié (un seul par projet)."""

    __tablename__ = "code_link"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), unique=True
    )
    repo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("code_repo.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CodeRef(Base):
    """Commit, demande de fusion ou ticket qui cite une tâche (copie lue du dépôt)."""

    __tablename__ = "code_ref"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    repo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("code_repo.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # commit, merge_request, issue
    external_id: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(500))
    state: Mapped[str | None] = mapped_column(String(20))  # open, merged, closed
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
