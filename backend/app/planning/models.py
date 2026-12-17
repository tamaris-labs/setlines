"""Modèles du domaine « planning » (A3.4), sortis de `app/models.py`."""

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
from app.projects.models import Project


class MilestoneKind(enum.StrEnum):
    internal = "internal"
    contractual = "contractual"  # date protégée
    regulatory = "regulatory"  # date protégée


class TaskKind(enum.StrEnum):
    phase = "phase"
    task = "task"
    milestone = "milestone"


class Task(Coded, Base):
    """Élément du planning : phase, tâche ou jalon (une seule donnée, plusieurs vues).

    Les dates sont inclusives : une tâche du 1er au 5 dure 5 jours ; un jalon a la même date de
    début et de fin. Pour un jalon protégé (contractuel ou réglementaire), `due_date` est la date
    due et `start_date` la date prévue, que le planning peut repousser.
    """

    __tablename__ = "task"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_task_number"),)
    __code_kind__ = "task"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[TaskKind] = mapped_column(Enum(TaskKind, native_enum=False, length=20))
    name: Mapped[str] = mapped_column(String(200))
    # Texte libre sous le titre (0.1.14) : ce qu'il faut faire, les précisions, les liens
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    milestone_kind: Mapped[MilestoneKind | None] = mapped_column(
        Enum(MilestoneKind, native_enum=False, length=20)
    )
    due_date: Mapped[date | None] = mapped_column(Date)
    vendor: Mapped[bool] = mapped_column(Boolean, default=False)
    #: Intervention exceptionnelle (1.1.8) : ses dates sont des jours calendaires, même un
    #: week-end ou un jour de fermeture ; sa charge est comptée hors capacité
    exceptional: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Faux : tâche à échéance seule (1.2.0, mode Petite équipe) ; son début suit sa fin, pour
    #: que le planning, la charge et le Gantt la placent sur son échéance
    has_start: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Personne responsable (texte libre ou courriel, venu d'un import) et équipe chargée de la tâche
    owner: Mapped[str | None] = mapped_column(String(120))
    # Effort en jours/homme ; vide : un jour/homme par jour ouvré de la tâche
    effort: Mapped[float | None] = mapped_column(Float)
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("team.id", ondelete="SET NULL"))
    # Entreprise à qui l'élément est confié : ses prestataires le voient et le mettent à jour
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company.id", ondelete="SET NULL"), index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Colonne du Kanban choisie (vide : rangée selon l'avancement), voir app/agile/board.py
    board_column: Mapped[str | None] = mapped_column(String(40))
    # Personne affectée (compte), en plus du responsable libre `owner` venu des imports
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    #: Étiquettes de l'organisation (identifiants de Label, lot CH)
    labels: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    #: Début et fin réels (0.4.0) : proposés quand l'avancement quitte 0 % ou atteint 100 %,
    #: modifiables ; jamais déduits des temps passés (décision du 25/11)
    actual_start: Mapped[date | None] = mapped_column(Date)
    actual_end: Mapped[date | None] = mapped_column(Date)
    #: Compétence demandée (0.4.3, module « skills ») : facultative ; une compétence retirée de
    #: la liste de l'organisation laisse la tâche sans compétence
    skill_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("skill.id", ondelete="SET NULL"), index=True
    )

    @property
    def protected(self) -> bool:
        return self.kind == TaskKind.milestone and self.milestone_kind not in (
            None,
            MilestoneKind.internal,
        )

    @property
    def duration(self) -> int:
        """Durée en jours ; zéro pour un jalon."""
        if self.kind == TaskKind.milestone:
            return 0
        return (self.end_date - self.start_date).days + 1


class TaskAssignment(Base):
    """Affectation d'une personne à une tâche, à un pourcentage de son temps (0.4.2).

    Plusieurs personnes par tâche, comme dans MS Project. `Task.assignee_id` reste le
    responsable de la tâche et figure parmi les affectations dès qu'il y en a. La charge d'une
    tâche se partage entre ses affectations au prorata de leur pourcentage."""

    __tablename__ = "task_assignment"
    __table_args__ = (UniqueConstraint("task_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    #: Part de son temps sur la tâche, de 5 à 100 %
    allocation_pct: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


#: Types de lien de MS Project (0.4.0), écrits FD, DD, FF, DF à l'écran : fin-début (par défaut),
#: début-début, fin-fin, début-fin
LINK_TYPES = ("FS", "SS", "FF", "SF")


class Dependency(Base):
    """Lien entre deux éléments : fin-début par défaut, ou début-début, fin-fin, début-fin
    (0.4.0). `lag_days` compte des jours ouvrés avec le calendrier de l'organisation, négatif
    pour une avance."""

    __tablename__ = "dependency"
    __table_args__ = (UniqueConstraint("predecessor_id", "successor_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    predecessor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"))
    successor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"))
    lag_days: Mapped[int] = mapped_column(Integer, default=0)
    link_type: Mapped[str] = mapped_column(String(2), default="FS", server_default="FS")

    # Déclarées pour que l'ORM insère toujours les tâches avant les liens qui les visent
    predecessor: Mapped["Task"] = relationship(foreign_keys=[predecessor_id], lazy="raise")
    successor: Mapped["Task"] = relationship(foreign_keys=[successor_id], lazy="raise")


# Méthodes de lecture sur Project, ajoutées après la définition de Task
def _milestones(self: Project) -> list[Task]:
    return sorted(
        (t for t in self.tasks if t.kind == TaskKind.milestone), key=lambda t: t.start_date
    )


def _has_plan(self: Project) -> bool:
    """Suivi détaillé : au moins une tâche (les jalons seuls ne font pas un planning)."""
    return any(t.kind == TaskKind.task for t in self.tasks)


Project.milestones = property(_milestones)


Project.has_plan = property(_has_plan)


class Baseline(Base):
    """Plan validé figé : référence des écarts. Chaque arbitrage validé en crée une."""

    __tablename__ = "baseline"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    author: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(String(1000))
    # {"projects": {id: {"rank", "status", "start", "end"}}}
    content: Mapped[dict] = mapped_column(JSON, default=dict)


class TaskEvent(Base):
    """Historique d'une tâche du planning (lot CG) : étape du flux, avancement, date prévue d'un
    jalon. Base du flux cumulé Kanban, de la courbe en S et de l'analyse de tendance des jalons."""

    __tablename__ = "task_event"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    stage: Mapped[str | None] = mapped_column(String(10))  # todo, doing, done
    progress: Mapped[int | None] = mapped_column(Integer)
    planned: Mapped[date | None] = mapped_column(Date)  # date prévue d'un jalon

    task: Mapped["Task"] = relationship()


class PlanTemplate(Base):
    """Modèle de planning de l'organisation (0.3.1, A3) : un projet enregistré comme modèle.

    Les éléments sont rangés relativement au début du projet (jours ouvrés), sans personne ni
    montant : seuls les noms, les types, les durées, les jalons et les liens. Proposé à la création
    d'un projet et à l'onglet Planning, au même titre que les modèles standard (identifiant
    « org: » suivi de celui du modèle).
    """

    __tablename__ = "plan_template"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(300))
    #: Méthode du projet d'origine (waterfall, scrum, kanban)
    method: Mapped[str] = mapped_column(String(20), default="waterfall", server_default="waterfall")
    #: Durée du projet d'origine en jours calendaires : base de la durée proposée
    span_days: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    #: [{"key", "kind", "name", "parent", "start", "length", "vendor", "milestone_kind",
    #:   "deps"}] ; `start` et `length` en jours ouvrés depuis le début du projet
    items: Mapped[list] = mapped_column(JSON, default=list)
    author: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
