"""Modèles du domaine « governance » (A3.4), sortis de `app/models.py`."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.codes import Coded
from app.core.db import Base
from app.core.models import _now, _tenant, _uuid

# --- Instances, RIDA, décisions et notifications (lot L8, cahier des charges 8 ter) ---


class MeetingKind(enum.StrEnum):
    copil = "copil"  # comité de pilotage
    coproj = "coproj"  # comité de projet
    team = "team"  # point d'équipe


class MeetingStatus(enum.StrEnum):
    planned = "planned"  # en préparation : le support est en direct
    held = "held"  # tenue : le support est figé, le RIDA se saisit
    closed = "closed"  # compte rendu validé et diffusé : plus rien ne change


class Meeting(Coded, Base):
    """Séance d'une instance, rattachée à un projet ou à un programme."""

    __tablename__ = "meeting"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_meeting_number"),)
    __code_kind__ = "meeting"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[MeetingKind] = mapped_column(Enum(MeetingKind, native_enum=False, length=20))
    title: Mapped[str] = mapped_column(String(200))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    location: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[MeetingStatus] = mapped_column(
        Enum(MeetingStatus, native_enum=False, length=20), default=MeetingStatus.planned
    )
    # Ordre du jour : [{"title", "kind": "point" | "decision"}], pré-rempli depuis le projet
    agenda: Mapped[list] = mapped_column(JSON, default=list)
    # Support figé à la séance (toutes les données ; filtré selon le lecteur à la lecture)
    snapshot: Mapped[dict | None] = mapped_column(JSON)
    frozen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str | None] = mapped_column(Text)  # compte rendu
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[str | None] = mapped_column(String(120))
    # Conservation de l'audio : "validation" (supprimé à la validation), "30", "90" jours, "keep"
    audio_retention: Mapped[str] = mapped_column(String(20), default="validation")
    created_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    participants: Mapped[list["MeetingParticipant"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="MeetingParticipant.name"
    )
    notes: Mapped[list["MeetingNote"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="MeetingNote.sort_order"
    )


class MeetingParticipant(Base):
    __tablename__ = "meeting_participant"

    id: Mapped[uuid.UUID] = _uuid()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meeting.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(120))
    present: Mapped[bool | None] = mapped_column(Boolean)
    # Accord pour l'enregistrement audio, daté (traçabilité)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MeetingNote(Base):
    """Information du RIDA (les décisions et les actions ont leurs propres tables)."""

    __tablename__ = "meeting_note"

    id: Mapped[uuid.UUID] = _uuid()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meeting.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class MeetingPersonalNote(Base):
    """Mes notes d'une séance (rc.12, lot EG) : visibles de leur seul auteur, invité ou pilote,
    pour préparer la séance puis noter pendant. Rien n'en sort sans un geste de l'auteur (verser
    une ligne dans le RIDA partagé). Une par personne et par séance."""

    __tablename__ = "meeting_personal_note"
    __table_args__ = (
        UniqueConstraint("meeting_id", "user_id", name="uq_meeting_personal_note_user"),
    )

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meeting.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Decision(Coded, Base):
    """Registre des décisions : daté, avec son instance d'origine. Jamais modifié après la séance ;
    une décision se remplace par une autre."""

    __tablename__ = "decision"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_decision_number"),)
    __code_kind__ = "decision"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("meeting.id", ondelete="SET NULL"), index=True
    )
    #: Décision prise en comité de portefeuille (N5), inscrite au registre du projet
    committee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("committee.id", ondelete="SET NULL"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    decided_on: Mapped[date] = mapped_column(Date)
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("decision.id", ondelete="SET NULL")
    )
    replaced: Mapped[bool] = mapped_column(Boolean, default=False)
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Action(Coded, Base):
    """Action issue d'une instance (ou ajoutée au fil de l'eau) : porteur, échéance, statut."""

    __tablename__ = "action"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_action_number"),)
    __code_kind__ = "action"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (0.8.4), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("meeting.id", ondelete="SET NULL"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True
    )
    owner_name: Mapped[str | None] = mapped_column(String(120))
    due_date: Mapped[date | None] = mapped_column(Date)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Tâche du planning créée à partir de l'action (« en faire une tâche », 29 octobre)
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("task.id", ondelete="SET NULL"), index=True
    )
    # Risque survenu dont l'action suit le problème (rc.10, lot R2)
    risk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("risk.id", ondelete="SET NULL"), index=True
    )


class Recording(Base):
    """Enregistrement audio d'une séance ; le fichier est hors base (storage_dir)."""

    __tablename__ = "recording"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meeting.id", ondelete="CASCADE"), index=True
    )
    storage_key: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    # Noms des participants qui ont donné leur accord, au moment de l'enregistrement
    consents: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CalendarFeed(Base):
    """Abonnement à l'agenda d'une personne (lot DL) : un lien secret, en lecture seule, que
    Outlook, Google Agenda ou Apple Calendrier relisent seuls. Seule l'empreinte du jeton est
    gardée ; le contenu est recalculé à chaque lecture avec les droits de la personne."""

    __tablename__ = "calendar_feed"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_calendar_feed_user"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    #: mine (mes échéances seulement) ou projects (tous mes projets)
    scope: Mapped[str] = mapped_column(String(10), default="mine")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GoverningBody(Base):
    """Instance de décision (0.5.3) : un organe permanent (« Bureau municipal », « Comité de
    direction ») dont un comité est une séance. Un nom, sans personne : un arbitrage qui lui est
    adressé se rend en séance, au nom de l'instance."""

    __tablename__ = "governing_body"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Committee(Coded, Base):
    """Comité de portefeuille (E4, 0.1.10) : une instance hors projet qui passe en revue plusieurs
    projets à une date. Le dossier (E16) se calcule à la lecture, avec les droits de qui le lit
    (`app.governance.committee`) ; le comité ne garde que sa date, ses projets et son compte
    rendu."""

    __tablename__ = "committee"
    __table_args__ = (UniqueConstraint("tenant_id", "number", name="uq_committee_number"),)
    __code_kind__ = "committee"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = _tenant()
    #: Numéro du code lisible (1.2.1), donné à l'écriture en base : app/core/codes.py
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    held_on: Mapped[date] = mapped_column(Date, index=True)
    location: Mapped[str | None] = mapped_column(String(200))
    #: Projets examinés, dans l'ordre du dossier (identifiants en texte)
    project_ids: Mapped[list] = mapped_column(JSON, default=list)
    #: Compte rendu et décisions, en texte libre
    notes: Mapped[str | None] = mapped_column(Text)
    #: Instance dont le comité est une séance (0.5.3), facultative
    body_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("governing_body.id", ondelete="SET NULL")
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Dossier figé à la clôture (N5) : les lignes des projets lus par qui l'a tenu, telles
    #: qu'à la séance. Chaque lecteur n'en voit que ce que ses droits lui ouvrent aujourd'hui.
    frozen: Mapped[dict | None] = mapped_column(JSON)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
