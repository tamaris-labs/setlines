"""Modèles du domaine « requests » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid

# --- Demandes (lot L6b, cahier des charges section 8 sexies) ---


class RequestStatus(enum.StrEnum):
    submitted = "submitted"  # déposée
    review = "review"  # en instruction
    arbitration = "arbitration"  # à arbitrer
    accepted = "accepted"  # acceptée (devient un projet)
    rejected = "rejected"  # refusée
    on_hold = "on_hold"  # en attente
    withdrawn = "withdrawn"  # retirée par le demandeur


class Urgency(enum.StrEnum):
    low = "low"
    normal = "normal"
    high = "high"
    critical = "critical"  # obligation légale, sécurité


class Request(Coded, Base):
    """Idée ou expression de besoin, avant qu'elle devienne (ou non) un projet."""

    __tablename__ = "request"
    __code_kind__ = "request"
    __table_args__ = (UniqueConstraint("tenant_id", "number"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    # Numéro lisible, propre à l'organisation : D-12
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    need: Mapped[str] = mapped_column(Text)
    benefits: Mapped[str | None] = mapped_column(Text)
    requester_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    requester_name: Mapped[str] = mapped_column(String(120))
    # Direction qui porte le besoin, et portefeuille visé (qui instruit)
    org_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("org_unit.id"))
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("portfolio.id"), index=True)
    type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project_type.id"))
    theme_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("theme.id"))
    urgency: Mapped[Urgency] = mapped_column(
        Enum(Urgency, native_enum=False, length=20), default=Urgency.normal
    )
    desired_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[RequestStatus] = mapped_column(
        Enum(RequestStatus, native_enum=False, length=20), default=RequestStatus.submitted
    )
    # Estimation de l'instructeur : de quoi simuler dans Arbitrage
    estimate_budget: Mapped[float | None] = mapped_column(Numeric(14, 2))
    estimate_team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("team.id", ondelete="SET NULL")
    )
    estimate_days_per_month: Mapped[float | None] = mapped_column(Float)
    estimate_months: Mapped[int | None] = mapped_column(Integer)
    decision_note: Mapped[str | None] = mapped_column(Text)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    scores: Mapped[list["RequestScore"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )
    events: Mapped[list["RequestEvent"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="RequestEvent.created_at"
    )


class RequestCriterion(Base):
    """Critère de priorisation, réglable par organisation ; note de 0 à 5, poids relatif."""

    __tablename__ = "request_criterion"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))
    weight: Mapped[int] = mapped_column(Integer, default=1)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class RequestScore(Base):
    __tablename__ = "request_score"

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("request.id", ondelete="CASCADE"), primary_key=True
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("request_criterion.id", ondelete="CASCADE"), primary_key=True
    )
    value: Mapped[int] = mapped_column(Integer)


class ProjectScore(Base):
    """Note d'un projet en cours sur un critère (0.5.2, P27) : mêmes critères et même échelle que
    les demandes. Chaque notation ajoute une ligne par critère, avec le nom et le poids du critère
    ce jour-là : changer un poids ou retirer un critère ne réécrit pas l'historique."""

    __tablename__ = "project_score"
    __table_args__ = (Index("ix_project_score_project_scored_on", "project_id", "scored_on"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    #: Critère supprimé depuis : la note garde son nom et son poids
    criterion_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("request_criterion.id", ondelete="SET NULL")
    )
    criterion_name: Mapped[str] = mapped_column(String(120))
    weight: Mapped[int] = mapped_column(Integer)
    value: Mapped[int] = mapped_column(Integer)
    scored_on: Mapped[date] = mapped_column(Date)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class _EventColumns:
    """Colonnes d'un événement de demande, communes à l'historique et à la trace de reprise."""

    id: Mapped[uuid.UUID] = _uuid()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("request.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    author: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    status: Mapped[RequestStatus | None] = mapped_column(
        Enum(RequestStatus, native_enum=False, length=20)
    )
    comment: Mapped[str | None] = mapped_column(Text)


class RequestEvent(_EventColumns, Base):
    """Historique d'une demande : dépôt, changements de statut, commentaires d'instruction."""

    __tablename__ = "request_event"


class RequestEventMoved(_EventColumns, Base):
    """Trace de la reprise du fil (0.5.3) : les anciens commentaires d'instruction, copiés tels
    quels avant de devenir des messages du fil (même identifiant). Elle permet la descente de la
    migration et dit à l'écran quels messages sont « repris de l'ancien historique ». Rattachée à
    sa demande comme `request_event` (export et effacement par la table parente) ; retirée par la
    migration de la version suivante."""

    __tablename__ = "request_event_moved"
