"""Modèles du domaine « resources » (A3.4), sortis de `app/models.py`."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import _now, _tenant, _uuid


class Absence(Base):
    """Absence d'une personne (0.1.8) : une période, sans motif. Elle retire ses jours ouvrés de
    la capacité de ses équipes, les mois sans ajustement saisi à la main (Arbitrage)."""

    __tablename__ = "absence"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    #: Une demi-journée seulement (début et fin le même jour)
    half_day: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Import (0.4.3, Pro) : identifiant dans le fichier ou le flux d'origine, et sa source (csv,
    #: ical) ; vide pour une absence saisie à la main, qu'un import ne touche jamais. Aucun motif
    #: n'est jamais importé
    external_id: Mapped[str | None] = mapped_column(String(200), index=True)
    source: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- Arbitrage (lot L5, cahier des charges section 5) ---


class LoadProfile(Base):
    """Charge d'un projet suivi en global : jours/homme par équipe et par mois."""

    __tablename__ = "load_profile"
    __table_args__ = (UniqueConstraint("project_id", "team_id", "month"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"))
    month: Mapped[date] = mapped_column(Date)  # premier jour du mois
    days: Mapped[float] = mapped_column(Float)


class TimeEntry(Base):
    """Temps passé sur une tâche, à la demi-journée (lot U, décidé le 29 octobre).

    Saisi par la personne elle-même, sans validation. Le « reste à faire », facultatif, met à
    jour l'avancement de la tâche (passé ÷ (passé + reste)). L'équipe est retenue à la saisie
    pour la valorisation au taux journalier ; le temps d'un prestataire n'est pas valorisé (son
    coût est dans les commandes).
    """

    __tablename__ = "time_entry"
    __table_args__ = (UniqueConstraint("task_id", "user_id", "day"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    person_name: Mapped[str] = mapped_column(String(120))
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("team.id", ondelete="SET NULL"))
    vendor: Mapped[bool] = mapped_column(Boolean, default=False)
    day: Mapped[date] = mapped_column(Date, index=True)
    half_days: Mapped[int] = mapped_column(Integer)
    remaining_half_days: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(String(300))
    #: Temps facturable au client (lot PB, rc.20) ; proposé par défaut sur un projet client
    billable: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Type du temps (1.1.8, docs/etudes/interventions-exceptionnelles.md) : `normal`, ou bien
    #: `on_call` (astreinte), `overtime` (heures supplémentaires), `intervention` (prestataire),
    #: exigé un jour non travaillé de l'organisation ; coûté au taux normal, sans majoration
    kind: Mapped[str] = mapped_column(String(20), default="normal", server_default="normal")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class DailyRate(Base):
    """Taux journalier standard chargé d'une équipe, à partir d'une date (lot U).

    Un changement de taux ne réécrit pas le passé : chaque temps est valorisé au taux en vigueur
    le jour où il a été passé. Visible seulement de qui voit les montants.
    """

    __tablename__ = "daily_rate"
    __table_args__ = (UniqueConstraint("team_id", "valid_from"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"))
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    valid_from: Mapped[date] = mapped_column(Date)
    updated_by: Mapped[str | None] = mapped_column(String(120))


class TeamCapacity(Base):
    """Capacité brute d'une équipe pour un mois donné (congés, renfort), au lieu de la valeur
    mensuelle habituelle (Arbitrage, priorité 3). La réserve s'applique ensuite."""

    __tablename__ = "team_capacity"
    __table_args__ = (UniqueConstraint("team_id", "month"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"))
    month: Mapped[date] = mapped_column(Date)  # premier jour du mois
    days: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(200))
    updated_by: Mapped[str | None] = mapped_column(String(120))


# --- Feuille de temps validée (0.4.3) ---


class TimesheetWeek(Base):
    """État de la semaine d'une personne sur un projet à temps validés (0.4.3).

    Une ligne par personne, projet et semaine (le lundi), créée à l'envoi : sans ligne, la
    semaine est un brouillon. `submitted` : envoyée, les temps ne changent plus jusqu'à la
    décision ; `approved` : validée par le responsable du projet, verrouillée pour de bon ;
    `returned` : renvoyée avec un motif, de nouveau modifiable. À l'effacement de la personne, la
    ligne reste, anonymisée (décision du 27/11 : le coût d'un projet reste juste).
    """

    __tablename__ = "timesheet_week"
    __table_args__ = (UniqueConstraint("project_id", "user_id", "week"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    person_name: Mapped[str] = mapped_column(String(120))
    #: Lundi de la semaine
    week: Mapped[date] = mapped_column(Date, index=True)
    #: submitted, approved ou returned
    status: Mapped[str] = mapped_column(String(12))
    #: Motif du renvoi, dit à la personne
    reason: Mapped[str | None] = mapped_column(String(300))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --- Compétences (0.4.3, module « skills ») ---


class Skill(Base):
    """Compétence de la liste de l'organisation : un nom, un domaine facultatif (un seul niveau,
    texte libre propre à l'organisation : Informatique, Finances…). Aucun catalogue imposé ; des
    listes de départ se chargent domaine par domaine (`app/pro/skills.py`, version Pro)."""

    __tablename__ = "skill"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(120))
    domain: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PersonSkill(Base):
    """Compétence d'une personne, niveau facultatif (1 débutant, 2 confirmé, 3 expert)."""

    __tablename__ = "person_skill"
    __table_args__ = (UniqueConstraint("user_id", "skill_id"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("skill.id", ondelete="CASCADE"), index=True
    )
    level: Mapped[int | None] = mapped_column(SmallInteger)
