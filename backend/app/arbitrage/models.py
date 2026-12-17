"""Modèles du domaine « arbitrage » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid


class SavedScenario(Base):
    """Scénario Peak enregistré pour être rouvert et comparé (priorité 3). Ce n'est pas un plan :
    seule la validation d'un arbitrage change les projets et crée une Baseline."""

    __tablename__ = "saved_scenario"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    name: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(String(1000))
    author: Mapped[str | None] = mapped_column(String(120))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    # Le scénario tel que l'API le reçoit : {"order", "actions", "extras"}
    content: Mapped[dict] = mapped_column(JSON, default=dict)


# --- Demande d'arbitrage hiérarchique ---


class ArbitrationStatus(enum.StrEnum):
    pending = "pending"  # en attente
    decided = "decided"  # tranchée : une décision est au registre
    deferred = "deferred"  # renvoyée en instance : à l'ordre du jour du prochain Copil
    withdrawn = "withdrawn"  # retirée par le demandeur


class ArbitrationRequest(Coded, Base):
    """Décision demandée à un supérieur hors séance : question, options, recommandation, réponse."""

    __tablename__ = "arbitration_request"
    __table_args__ = (
        UniqueConstraint("tenant_id", "number", name="uq_arbitration_request_number"),
    )
    __code_kind__ = "arbitration"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    requester_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    requester_name: Mapped[str] = mapped_column(String(120))
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    recipient_name: Mapped[str] = mapped_column(String(120))
    #: Adressé à une instance (0.5.3) : sans personne destinataire, rendu en séance d'un comité de
    #: cette instance, au nom de l'instance ; `recipient_name` en garde le nom
    body_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("governing_body.id", ondelete="SET NULL"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    #: Demande d'investissement (0.8.2) : « investment », options engager, différer, refuser, et
    #: le montant demandé ; sinon « decision », l'arbitrage ordinaire
    kind: Mapped[str] = mapped_column(String(20), default="decision", server_default="decision")
    amount: Mapped[float | None] = mapped_column(Numeric(14, 2))
    # Deux à quatre options : [{"label", "delay", "cost", "load"}], impacts en texte
    options: Mapped[list] = mapped_column(JSON, default=list)
    recommended: Mapped[int | None] = mapped_column(Integer)  # rang de l'option recommandée
    rationale: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[ArbitrationStatus] = mapped_column(
        Enum(ArbitrationStatus, native_enum=False, length=20), default=ArbitrationStatus.pending
    )
    chosen: Mapped[int | None] = mapped_column(Integer)  # rang de l'option retenue
    answer: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("decision.id", ondelete="SET NULL")
    )
    # Copil à l'ordre du jour duquel la question a été inscrite (renvoi en instance)
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("meeting.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
