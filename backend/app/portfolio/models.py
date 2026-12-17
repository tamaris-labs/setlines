"""Modèles du domaine « portfolio » (A3.4), sortis de `app/models.py`."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid


class Benefit(Coded, Base):
    """Bénéfice attendu (lot EC, rc.12) : posé sur une demande, il suit le projet que Take-off
    en crée (`project_id` renseigné, `request_id` gardé pour la trace) ; la valeur obtenue se
    mesure sur le projet, pendant ou après la clôture."""

    __tablename__ = "benefit"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_benefit_number"),)
    __code_kind__ = "benefit"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("request.id", ondelete="SET NULL"), index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(200))
    #: Ce qu'on mesure (« démarches faites en ligne ») et son unité, libre (« % », « €/an »)
    indicator: Mapped[str | None] = mapped_column(String(200))
    unit: Mapped[str | None] = mapped_column(String(40))
    baseline: Mapped[float | None] = mapped_column(Float)
    target: Mapped[float | None] = mapped_column(Float)
    target_date: Mapped[date | None] = mapped_column(Date)
    #: Résultat : valeur obtenue, date de la mesure, commentaire
    actual: Mapped[float | None] = mapped_column(Float)
    measured_on: Mapped[date | None] = mapped_column(Date)
    comment: Mapped[str | None] = mapped_column(Text)
    #: Retour sur investissement (lot RB, rc.21) : nature (`app.portfolio.roi.NATURES`), vide pour
    #: l'existant
    #: (financier si l'unité est un montant) ; pour un bénéfice financier, gain par an prévu et
    #: mesuré, en devise de l'organisation, et durée du gain en années (5 si vide)
    nature: Mapped[str | None] = mapped_column(String(20))
    annual_value: Mapped[float | None] = mapped_column(Float)
    annual_value_actual: Mapped[float | None] = mapped_column(Float)
    value_years: Mapped[int | None] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProjectDependency(Base):
    """Dépendance entre projets, fin → début : le successeur ne démarre qu'après la fin du
    prédécesseur (Arbitrage, priorité 3). Entre tâches, voir Dependency."""

    __tablename__ = "project_dependency"
    __table_args__ = (UniqueConstraint("predecessor_id", "successor_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    predecessor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    successor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    note: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[str | None] = mapped_column(String(120))


class ProjectSnapshot(Base):
    """Photo hebdomadaire d'un projet (lot CM) : sert au curseur temporel de Spot et au bilan
    de mi-mandat. Prise chaque lundi par la veille ; jamais modifiée ensuite. Les droits
    s'appliquent à la lecture, comme pour le projet lui-même."""

    __tablename__ = "project_snapshot"
    __table_args__ = (UniqueConstraint("project_id", "taken_on", name="uq_snapshot_week"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    taken_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20))
    weather: Mapped[str] = mapped_column(String(20))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    budget_planned: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    budget_committed: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    budget_spent: Mapped[float] = mapped_column(Numeric(14, 2), default=0)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)


class WeatherAlert(Base):
    """Alerte ciblée (P32, 0.3.0) : « prévenez-moi si un projet de ma direction passe en grosse
    mer ». Propre à la personne ; vide `org_unit_id` = tout ce qu'elle lit. `level` : `rough`
    (grosse mer seulement) ou `swell` (houle ou grosse mer). L'alerte ne part que si la personne
    lit le projet au moment où sa météo change, avec ses propres droits."""

    __tablename__ = "weather_alert"
    __table_args__ = (UniqueConstraint("user_id", "org_unit_id", name="uq_weather_alert_scope"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    org_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("org_unit.id", ondelete="CASCADE"), index=True
    )
    level: Mapped[str] = mapped_column(String(10), default="rough")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SavedView(Base):
    """Vue enregistrée de la grille des projets (0.4.3) : colonnes, tri et filtres.

    Personnelle (`owner_id`, lue par elle seule) ou partagée (`shared`, créée par le PMO ou
    l'administration, lue par toute l'organisation, que chacun peut copier pour lui). Une vue ne
    donne accès à rien : la grille n'affiche que les projets et montants que la personne lit déjà.
    """

    __tablename__ = "saved_view"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    name: Mapped[str] = mapped_column(String(80))
    #: Écran de la vue (aujourd'hui la grille des projets : « portfolio »)
    screen: Mapped[str] = mapped_column(String(20), default="portfolio")
    #: {"columns": [...], "sort": {"key", "dir"}, "filters": {...}}
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
