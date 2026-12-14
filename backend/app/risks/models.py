"""Modèles du domaine « risks » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid

if TYPE_CHECKING:
    from app.governance.models import Action
    from app.identity.models import User
    from app.planning.models import Task


class RiskSeverity(enum.StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class RiskCategory(enum.StrEnum):
    planning = "planning"
    budget = "budget"
    technical = "technical"
    vendor = "vendor"  # prestataire
    legal = "legal"  # juridique
    security = "security"  # sécurité
    organisation = "organisation"


class RiskStrategy(enum.StrEnum):
    reduce = "reduce"
    avoid = "avoid"
    transfer = "transfer"
    accept = "accept"


class RiskState(enum.StrEnum):
    identified = "identified"
    treating = "treating"  # en traitement
    controlled = "controlled"  # maîtrisé
    occurred = "occurred"  # survenu


class Risk(Coded, Base):
    """Risques (rc.7, lot R1) : probabilité × impact sur une échelle 4 × 4. La gravité
    est calculée depuis la criticité (`app.risks.risk_matrix`) à chaque écriture, jamais saisie."""

    __tablename__ = "risk"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_risk_number"),)
    __code_kind__ = "risk"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(300))
    # Calculée (faible ≤ 3, moyenne 4 à 8, élevée ≥ 9) ; gardée pour la synthèse, les supports
    # de séance figés et les exports
    severity: Mapped[RiskSeverity] = mapped_column(
        Enum(RiskSeverity, native_enum=False, length=20), default=RiskSeverity.medium
    )
    probability: Mapped[int] = mapped_column(Integer)
    impact: Mapped[int] = mapped_column(Integer)
    # Après l'action de réduction : facultatifs, saisis ensemble
    residual_probability: Mapped[int | None] = mapped_column(Integer)
    residual_impact: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    category: Mapped[RiskCategory | None] = mapped_column(
        Enum(RiskCategory, native_enum=False, length=20)
    )
    strategy: Mapped[RiskStrategy | None] = mapped_column(
        Enum(RiskStrategy, native_enum=False, length=20)
    )
    state: Mapped[RiskState] = mapped_column(
        Enum(RiskState, native_enum=False, length=20), default=RiskState.identified
    )
    action: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Jalon ou tâche menacé, du même projet (rc.10, lot R2) ; facultatif
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="SET NULL"), index=True
    )

    owner: Mapped["User | None"] = relationship(lazy="selectin")
    task: Mapped["Task | None"] = relationship(lazy="selectin", viewonly=True)
    #: Actions « Problème » ouvertes quand le risque est survenu (rc.10, lot R2)
    problems: Mapped[list["Action"]] = relationship(
        lazy="selectin", viewonly=True, order_by="Action.created_at"
    )

    @property
    def problem(self) -> "Action | None":
        """L'action qui suit le problème : la dernière ouverte, sinon la dernière."""
        if not self.problems:
            return None
        open_ = [a for a in self.problems if not a.done]
        return (open_ or self.problems)[-1]

    @property
    def criticality(self) -> int:
        from app.risks.risk_matrix import criticality, legacy_place

        if self.probability is None or self.impact is None:
            return criticality(*legacy_place(self.severity))
        return criticality(self.probability, self.impact)

    @property
    def zone(self) -> str:
        from app.risks.risk_matrix import zone_of

        return zone_of(self.criticality)

    @property
    def residual_criticality(self) -> int | None:
        if self.residual_probability is None or self.residual_impact is None:
            return None
        return self.residual_probability * self.residual_impact

    @property
    def residual_zone(self) -> str | None:
        from app.risks.risk_matrix import zone_of

        value = self.residual_criticality
        return None if value is None else zone_of(value)


@event.listens_for(Risk, "before_insert")
@event.listens_for(Risk, "before_update")
def _risk_severity(_mapper, _connection, risk: Risk) -> None:
    """Gravité calculée depuis probabilité × impact. Un risque créé avec sa seule gravité
    (modèles de projet, assistant de création, anciens clients) reçoit la place qui lui
    correspond (`risk_matrix.LEGACY`)."""
    from app.risks.risk_matrix import clamp, legacy_place, severity_of

    if risk.probability is None or risk.impact is None:
        p, i = legacy_place(risk.severity)
        risk.probability = risk.probability or p
        risk.impact = risk.impact or i
    risk.probability, risk.impact = clamp(risk.probability), clamp(risk.impact)
    risk.severity = RiskSeverity(severity_of(risk.probability * risk.impact))
    if risk.state is None:
        risk.state = RiskState.identified


class CrossRiskScope(enum.StrEnum):
    direction = "direction"  # org_unit
    portfolio = "portfolio"


class CrossRisk(Coded, Base):
    """Risque transverse (rc.10, lot R4) : rattaché à une direction ou à un portefeuille, pas à
    un projet (fournisseur unique, réglementation, compétences rares). Mêmes champs de cotation
    que `Risk`, gravité calculée de la même façon. Table à part : `risk.project_id` reste
    obligatoire, et tous les invariants du risque de projet avec lui."""

    __tablename__ = "cross_risk"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_cross_risk_number"),)
    __code_kind__ = "risk"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    scope: Mapped[CrossRiskScope] = mapped_column(
        Enum(CrossRiskScope, native_enum=False, length=20)
    )
    org_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("org_unit.id", ondelete="CASCADE"), index=True
    )
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("portfolio.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(300))
    severity: Mapped[RiskSeverity] = mapped_column(
        Enum(RiskSeverity, native_enum=False, length=20), default=RiskSeverity.medium
    )
    probability: Mapped[int] = mapped_column(Integer)
    impact: Mapped[int] = mapped_column(Integer)
    residual_probability: Mapped[int | None] = mapped_column(Integer)
    residual_impact: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    category: Mapped[RiskCategory | None] = mapped_column(
        Enum(RiskCategory, native_enum=False, length=20)
    )
    strategy: Mapped[RiskStrategy | None] = mapped_column(
        Enum(RiskStrategy, native_enum=False, length=20)
    )
    state: Mapped[RiskState] = mapped_column(
        Enum(RiskState, native_enum=False, length=20), default=RiskState.identified
    )
    action: Mapped[str | None] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    owner: Mapped["User | None"] = relationship(lazy="selectin")

    @property
    def target_id(self) -> uuid.UUID | None:
        return self.portfolio_id if self.scope == CrossRiskScope.portfolio else self.org_unit_id

    @property
    def criticality(self) -> int:
        from app.risks.risk_matrix import criticality

        return criticality(self.probability, self.impact)

    @property
    def zone(self) -> str:
        from app.risks.risk_matrix import zone_of

        return zone_of(self.criticality)

    @property
    def residual_criticality(self) -> int | None:
        if self.residual_probability is None or self.residual_impact is None:
            return None
        return self.residual_probability * self.residual_impact

    @property
    def residual_zone(self) -> str | None:
        from app.risks.risk_matrix import zone_of

        value = self.residual_criticality
        return None if value is None else zone_of(value)


@event.listens_for(CrossRisk, "before_insert")
@event.listens_for(CrossRisk, "before_update")
def _cross_risk_severity(_mapper, _connection, risk: CrossRisk) -> None:
    from app.risks.risk_matrix import clamp, severity_of

    risk.probability, risk.impact = clamp(risk.probability or 2), clamp(risk.impact or 2)
    risk.severity = RiskSeverity(severity_of(risk.probability * risk.impact))
    if risk.state is None:
        risk.state = RiskState.identified
