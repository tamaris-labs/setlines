"""Modèles du domaine « platform » (A3.4), sortis de `app/models.py`."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import _now, _uuid


class SecurityNote(Base):
    """Journal de sécurité et de conformité publié par l'équipe Setlines (lot CK) : ce qui a été
    appliqué, quand et pourquoi. Commun à toutes les organisations (pas de tenant_id)."""

    __tablename__ = "security_note"

    id: Mapped[uuid.UUID] = _uuid()
    published_on: Mapped[date] = mapped_column(Date)
    version: Mapped[str | None] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(20))  # securite, conformite, mise-a-jour
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RoadmapItem(Base):
    """Feuille de route du produit Setlines (lot CO), tenue par les opérateurs de la plateforme
    et lisible par toute personne connectée : ce qui arrive, ce qui est en cours, ce qui est
    livré. Commune à toutes les organisations (pas de tenant_id)."""

    __tablename__ = "roadmap_item"

    id: Mapped[uuid.UUID] = _uuid()
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(Text)
    #: planned (prévu), in_progress (en cours), released (livré)
    status: Mapped[str] = mapped_column(String(20), default="planned")
    #: Échéance indicative (« T1 2027 ») ou version de livraison (« 0.1.0-rc.3 »)
    horizon: Mapped[str | None] = mapped_column(String(40))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MaintenanceNotice(Base):
    """Bandeau de maintenance (rc.21.1, lot SF de #172) : un message daté, créé par un opérateur
    de la plateforme et affiché en haut de l'application dans toutes les organisations, de sa
    création à sa fin. Table de plateforme, sans tenant_id ; la démonstration en reçoit une copie
    par le dossier partagé avec l'essai."""

    __tablename__ = "maintenance_notice"

    id: Mapped[uuid.UUID] = _uuid()
    message: Mapped[str] = mapped_column(String(300))
    #: Traduction anglaise ; vide : le message français est montré à tous
    message_en: Mapped[str | None] = mapped_column(String(300))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    author: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
