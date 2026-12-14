"""Modèles du domaine « projects » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid
from app.organisation.models import ProjectType, Theme

if TYPE_CHECKING:
    from app.planning.models import Dependency, Task
    from app.risks.models import Risk


class Weather(enum.StrEnum):
    """Météo en état de la mer."""

    calm = "calm"  # calme : dans les temps
    swell = "swell"  # houle : à surveiller
    rough = "rough"  # grosse mer : en difficulté


class ProjectKind(enum.StrEnum):
    program = "program"
    project = "project"
    subproject = "subproject"


class Method(enum.StrEnum):
    waterfall = "waterfall"  # cycle en V
    scrum = "scrum"
    kanban = "kanban"


class TrackingMode(enum.StrEnum):
    detailed = "detailed"  # charge issue des tâches
    global_ = "global"  # charge issue du profil de charge


class Visibility(enum.StrEnum):
    """Qui voit un projet (cahier des charges, section 8 bis)."""

    open = "open"  # tous les membres de l'organisation
    restricted = "restricted"  # son équipe et les pilotes des niveaux supérieurs
    confidential = "confidential"  # son équipe déclarée ; ligne masquée pour les pilotes


class PlanTier(enum.StrEnum):
    """Place d'un projet dans le plan pluriannuel (plan de mandat, plan stratégique)."""

    flagship = "flagship"  # projet phare : visible des habitants ou des clients
    structural = "structural"  # projet interne ou structurant : il rend les autres possibles


class ProjectStatus(enum.StrEnum):
    #: En préparation (rc.27, option B) : monté librement, hors des totaux, lancé par un geste
    draft = "draft"
    active = "active"
    suspended = "suspended"
    stopped = "stopped"
    done = "done"


class Delivery(enum.StrEnum):
    """Bilan de clôture (lot EC) : ce qui devait être livré l'a-t-il été ?"""

    yes = "yes"
    partial = "partial"
    no = "no"


class Adoption(enum.StrEnum):
    """Bilan de clôture (lot EC) : ce qui a été livré est-il utilisé ?"""

    yes = "yes"
    partial = "partial"
    no = "no"
    too_early = "too_early"  # trop tôt pour le dire


class ProjectTheme(Base):
    __tablename__ = "project_theme"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), primary_key=True
    )
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("theme.id", ondelete="CASCADE"), primary_key=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

    theme: Mapped[Theme] = relationship(lazy="joined")


class Project(Coded, Base):
    __tablename__ = "project"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_project_number"),)
    __code_kind__ = "project"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    #: Concurrence (B-17, rc.26) : augmentée à chaque modification, voir app/core/concurrency.py
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("portfolio.id"), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project.id"), index=True)
    type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project_type.id"))
    kind: Mapped[ProjectKind] = mapped_column(Enum(ProjectKind, native_enum=False, length=20))
    method: Mapped[Method] = mapped_column(
        Enum(Method, native_enum=False, length=20), default=Method.waterfall
    )
    tracking_mode: Mapped[TrackingMode] = mapped_column(
        Enum(
            TrackingMode,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        ),
        default=TrackingMode.detailed,
    )
    status: Mapped[ProjectStatus] = mapped_column(
        Enum(ProjectStatus, native_enum=False, length=20), default=ProjectStatus.active
    )
    rank: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    icon: Mapped[str | None] = mapped_column(String(40))
    objective: Mapped[str | None] = mapped_column(Text)
    manager: Mapped[str | None] = mapped_column(String(120))
    weather: Mapped[Weather] = mapped_column(
        Enum(Weather, native_enum=False, length=20), default=Weather.calm
    )
    progress: Mapped[int] = mapped_column(Integer, default=0)
    budget_planned: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    budget_committed: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    # Réalisé : somme des factures (lot budget et achats) ; prévu et engagé sont alors calculés
    # depuis les lignes de budget et les commandes, s'il y en a
    budget_spent: Mapped[float] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    #: Coût de fonctionnement après le projet, par an (rc.21.1, lot SH) : maintenance, licences ;
    #: déduit du gain dans le retour sur investissement. Vide : non estimé
    running_maintenance: Mapped[float | None] = mapped_column(Numeric(14, 2))
    running_licences: Mapped[float | None] = mapped_column(Numeric(14, 2))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    # Projet suspendu : date de reprise prévue (vide : suspendu sans date)
    suspended_until: Mapped[date | None] = mapped_column(Date)
    #: Lancement (rc.27, option B) : quand le projet a quitté « En préparation », et sa référence
    #: figée à ce moment (début, fin, budget prévu, jalons), base des écarts de l'option C
    launched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reference: Mapped[dict | None] = mapped_column(JSON)
    #: Commanditaire (0.1.2) : la personne qui a demandé le projet et en répond
    sponsor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    #: Dernier écart soumis au commanditaire : {"days", "pct", "request"} (app/projects/sponsor.py)
    sponsor_gap: Mapped[dict | None] = mapped_column(JSON)
    plan_tier: Mapped[PlanTier | None] = mapped_column(Enum(PlanTier, native_enum=False, length=20))
    # Saisie des temps obligatoire sur ce projet (rappel des jours manquants) ; sinon facultative
    time_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Temps validés (0.4.3) : la semaine s'envoie, le responsable du projet la valide ou la
    #: renvoie avec un motif ; un temps validé ne change plus. Coupé par défaut
    time_validation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    visibility: Mapped[Visibility] = mapped_column(
        Enum(Visibility, native_enum=False, length=20),
        default=Visibility.open,
        server_default=Visibility.open.value,
    )
    # Colonnes du Kanban propres au projet (vide : à faire, en cours, terminé)
    board_columns: Mapped[list | None] = mapped_column(JSON)
    # Agilité (lot L9) : définitions du prêt et du fini, {"dor": [{id, text}], "dod": [...]}
    agile: Mapped[dict | None] = mapped_column(JSON)
    # Bilan de clôture (lot EC, rc.12) : livré, adopté, commentaire et date du bilan ; les
    # bénéfices obtenus se mesurent un par un (`Benefit`), éventuellement après la clôture
    outcome_delivered: Mapped[Delivery | None] = mapped_column(
        Enum(Delivery, native_enum=False, length=20)
    )
    outcome_adopted: Mapped[Adoption | None] = mapped_column(
        Enum(Adoption, native_enum=False, length=20)
    )
    outcome_note: Mapped[str | None] = mapped_column(Text)
    outcome_on: Mapped[date | None] = mapped_column(Date)
    #: Archivé (CL, 0.1.20) : un projet clos sorti des listes par défaut
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Projet client (lot PB, rc.20) : client, contrat, chiffre d'affaires et marge prévus et
    # réalisés, saisis ou importés (pas une comptabilité). Montants : mêmes droits que le budget.
    client_name: Mapped[str | None] = mapped_column(String(200))
    contract_ref: Mapped[str | None] = mapped_column(String(120))
    revenue_planned: Mapped[float | None] = mapped_column(Numeric(14, 2))
    revenue_actual: Mapped[float | None] = mapped_column(Numeric(14, 2))
    margin_planned: Mapped[float | None] = mapped_column(Numeric(14, 2))
    margin_actual: Mapped[float | None] = mapped_column(Numeric(14, 2))
    #: Marge (0.5.0, lot 6) : `entered` (saisie, par défaut) ou `computed` (CA − achats réalisés −
    #: temps valorisés au taux d'équipe), au choix du chef de projet
    margin_mode: Mapped[str] = mapped_column(
        String(10), default="entered", server_default="entered"
    )
    #: Jours vendus au client (décision 4 du 27/11), face aux jours facturables consommés
    sold_days: Mapped[float | None] = mapped_column(Numeric(8, 1))
    #: Agile à l'échelle (0.6.6, § 12.32) : option d'un programme, coupée par défaut. Ses enfants
    #: directs Scrum et Kanban suivent la cadence : début du premier incrément, itérations par
    #: incrément, durée d'une itération en semaines, itération « innovation et planification »
    agile_scale: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    cadence_start: Mapped[date | None] = mapped_column(Date)
    iteration_count: Mapped[int | None] = mapped_column(Integer)
    iteration_weeks: Mapped[int | None] = mapped_column(Integer)
    ip_iteration: Mapped[bool | None] = mapped_column(Boolean)
    #: Enfant d'un programme à l'échelle retiré de la cadence (reste dans le programme)
    cadence_excluded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Date butoir d'un programme (0.6.6, programme à échéance) : vide le plus souvent
    deadline: Mapped[date | None] = mapped_column(Date)

    project_type: Mapped[ProjectType | None] = relationship(lazy="joined")
    themes: Mapped[list[ProjectTheme]] = relationship(lazy="selectin", cascade="all, delete-orphan")
    children: Mapped[list["Project"]] = relationship(lazy="selectin", order_by="Project.name")
    tasks: Mapped[list["Task"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="Task.sort_order",
    )
    dependencies: Mapped[list["Dependency"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )
    risks: Mapped[list["Risk"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Risk.created_at"
    )

    @property
    def is_leaf(self) -> bool:
        """Feuille des consolidations : un projet sans sous-projet. Un programme vide (créé
        vide, ou vidé, 0.8.2) n'en est pas une : il ne compte ni comme projet, ni à 0 %."""
        return not self.children and self.kind != ProjectKind.program


class WeatherReport(Base):
    """Météo datée et commentée : l'historique d'un projet."""

    __tablename__ = "weather_report"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    weather: Mapped[Weather] = mapped_column(Enum(Weather, native_enum=False, length=20))
    comment: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class ActivityLog(Base):
    """Journal des modifications et des décisions (qui, quoi, avant, après, quand)."""

    __tablename__ = "activity_log"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(String(300))
    before: Mapped[dict] = mapped_column(JSON, default=dict)
    after: Mapped[dict] = mapped_column(JSON, default=dict)
    author: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    account_type: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class TrashItem(Base):
    """Corbeille d'un projet : un élément supprimé, figé avec ce qui partait avec lui (lot CA)."""

    __tablename__ = "trash_item"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(300))
    payload: Mapped[dict] = mapped_column(JSON)
    deleted_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProjectLocation(Base):
    """Lien entre un projet et un site (lot CO)."""

    __tablename__ = "project_location"
    __table_args__ = (UniqueConstraint("project_id", "location_id", name="uq_project_location"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("location.id", ondelete="CASCADE"), index=True
    )


class ObjectLink(Base):
    """Lien « relié à » entre deux objets (E32, 0.1.10) : tâche, risque, décision, action, demande
    ou story. Sans sens : il se lit des deux côtés. Une personne ne le voit que si elle lit les deux
    objets (`app.projects.relations`) ; il disparaît avec l'organisation, et l'objet supprimé ne se
    montre
    plus."""

    __tablename__ = "object_link"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    a_kind: Mapped[str] = mapped_column(String(20))
    a_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    b_kind: Mapped[str] = mapped_column(String(20))
    b_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
