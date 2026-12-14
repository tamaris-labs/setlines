"""Modèles du domaine « ai » (A3.4), sortis de `app/models.py`."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import _now, _uuid

# --- Assistants IA (lot L10, cahier des charges 8 quater) ---


class AiSettings(Base):
    """Fournisseur d'IA choisi par l'organisation ; l'IA est désactivable."""

    __tablename__ = "ai_settings"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), unique=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str] = mapped_column(String(20), default="none")  # none, anthropic, openai
    base_url: Mapped[str | None] = mapped_column(String(300))
    model: Mapped[str | None] = mapped_column(String(120))
    # Clé chiffrée (SETLINE_SECRET_KEY) ; jamais renvoyée par l'API
    api_key_enc: Mapped[str | None] = mapped_column(Text)
    #: Recherche web proposée par les experts (Anthropic seulement, rc.14) : désactivée par défaut
    web_search: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    updated_by: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class Expert(Base):
    """Expert de l'assistant (rc.14) : des consignes, un référentiel et des outils autorisés.

    Une ligne sert à deux choses :
    - ``key`` renseigné : complément apporté par l'organisation à un expert de l'éditeur (dsi,
      dgs…). Les consignes et le référentiel de l'éditeur restent dans le code, jamais ici ;
    - ``key`` vide : expert créé par l'organisation dans le paramétrage.
    Un expert n'a aucun droit propre : il lit avec l'identité de la personne qui pose la question.
    """

    __tablename__ = "expert"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str | None] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    #: Consignes de l'organisation (ajoutées à celles de l'éditeur pour un expert de l'éditeur)
    instructions: Mapped[str | None] = mapped_column(Text)
    #: Outils autorisés (noms) ; vide pour un expert de l'éditeur : ceux de l'éditeur
    tools: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    #: Plafond de jetons par question ; vide : celui de l'éditeur ou la valeur par défaut
    token_cap: Mapped[int | None] = mapped_column(Integer)
    #: Modèle de cet expert (rc.17) ; vide : celui de l'organisation
    model: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    documents: Mapped[list["ExpertDocument"]] = relationship(
        back_populates="expert", cascade="all, delete-orphan", order_by="ExpertDocument.title"
    )


class ExpertDocument(Base):
    """Document de référence apporté par l'organisation à un expert (texte, cherché en plein
    texte). Le référentiel de l'éditeur n'est pas en base : il est livré avec l'application."""

    __tablename__ = "expert_document"

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True
    )
    expert_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expert.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expert: Mapped["Expert"] = relationship(back_populates="documents")


class AiUsage(Base):
    """Consommation de l'assistant par personne, par jour et par expert : jetons et questions.

    Sert au suivi des coûts et à la limite de questions par jour (démo sur invitation)."""

    __tablename__ = "ai_usage"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", "day", "expert"),)

    id: Mapped[uuid.UUID] = _uuid()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    expert: Mapped[str] = mapped_column(String(60), default="general")
    questions: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0)
    web_searches: Mapped[int] = mapped_column(Integer, default=0)
